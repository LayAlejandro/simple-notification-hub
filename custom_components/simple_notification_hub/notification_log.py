"""Local segmented log. All disk work runs in an executor under a single lock."""
from contextlib import contextmanager
from datetime import datetime
import json
import logging
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from uuid import uuid4

from .const import (DUPLICATE, FAILED, INTERRUPTED, PENDING, RECEIVED, RUNAWAY,
                    RUNAWAY_SECONDS, SEGMENT_BYTES)
from .model import fingerprint, protection, render_record

_LOGGER = logging.getLogger(__name__)
_SEGMENT = re.compile(r"seg-[0-9]{20}-[0-9a-f]{12}\.sqlite3\Z")


@contextmanager
def database(path: Path):
    con = sqlite3.connect(path)
    try:
        with con:
            yield con
    finally:
        con.close()


class LogStore:
    """Rotate complete records; retain a separate short-lived protection history."""

    def __init__(self, path: Path, retention: int, size_mb: int):
        self.path = path
        self.retention = retention
        self.max_bytes = size_mb * 1_000_000
        self.lock = threading.RLock()
        self.closed = False
        self.fallback_history = {}

    def _ready(self):
        if self.closed:
            raise RuntimeError("SNH log is closed")
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _segments(self):
        return sorted(p for p in self.path.glob("seg-*.sqlite3") if _SEGMENT.fullmatch(p.name))

    @staticmethod
    def _size(path):
        return path.stat().st_size

    @staticmethod
    def _open_segment(con):
        con.execute("CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, ts REAL NOT NULL, pending INTEGER NOT NULL, data TEXT NOT NULL)")
        con.execute("CREATE INDEX IF NOT EXISTS records_time ON records(ts)")
        con.execute("CREATE INDEX IF NOT EXISTS records_pending ON records(pending)")

    @staticmethod
    def _write(con, record):
        pending = any(d["status"] == PENDING for d in record["destinations"])
        con.execute("INSERT INTO records VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET pending=excluded.pending,data=excluded.data",
                    (record["id"], record["epoch"], int(pending), json.dumps(record, ensure_ascii=True)))

    def _cleanup(self, now, *, age=True):
        if age and self.retention:
            cutoff = now - min(self.retention, 10**12) * 3600
            for path in self._segments():
                remove = compact = False
                with database(path) as con:
                    self._open_segment(con)
                    first, last = con.execute("SELECT min(ts),max(ts) FROM records").fetchone()
                    if last is None or last <= cutoff:
                        remove = True
                    elif first <= cutoff:
                        con.execute("DELETE FROM records WHERE ts<=?", (cutoff,))
                        compact = True
                if remove:
                    path.unlink()
                elif compact:
                    with database(path) as con:
                        con.execute("VACUUM")
        sizes = [(p, self._size(p)) for p in self._segments()]
        total = sum(s for _, s in sizes)
        for path, size in sizes:
            if total <= self.max_bytes:
                break
            # Whole oldest segments are discarded first, even under size pressure.
            path.unlink()
            total -= size

    def _history(self, record, now):
        path = self.path / "protection.sqlite3"
        decisions = []
        # A transaction keeps the history reservation atomic for all destinations.
        with database(path) as con:
            con.execute("CREATE TABLE IF NOT EXISTS history (key TEXT PRIMARY KEY, last REAL NOT NULL, times TEXT NOT NULL)")
            con.execute("CREATE INDEX IF NOT EXISTS history_last ON history(last)")
            con.execute("DELETE FROM history WHERE last<=? OR last>?", (now - RUNAWAY_SECONDS, now))
            for dest in record["destinations"]:
                if dest["status"] != PENDING:
                    continue
                key = fingerprint(record["title"], record["message"], dest["entity"])
                row = con.execute("SELECT times FROM history WHERE key=?", (key,)).fetchone()
                previous = json.loads(row[0]) if row else []
                result, times = protection(previous, now)
                con.execute("INSERT OR REPLACE INTO history VALUES (?,?,?)", (key, now, json.dumps(times)))
                decisions.append((dest, key, result, times))
        for dest, key, result, times in decisions:
            self.fallback_history[key] = times
            self._apply_protection(dest, result)

    @staticmethod
    def _apply_protection(dest, result):
        if result:
            dest["status"] = result
            dest["severity"] = "ERROR" if result == RUNAWAY else "WARNING"

    def prepare(self, record, now=None):
        """Reserve protection and persist a pending request before sending."""
        with self.lock:
            now = time.time() if now is None else now
            # Timestamp the admission under the same lock that orders records.
            record["epoch"] = now
            timezone = datetime.fromisoformat(record["timestamp"]).tzinfo
            record["timestamp"] = datetime.fromtimestamp(now, timezone).isoformat(timespec="seconds")
            self.fallback_history = {k: v for k, v in self.fallback_history.items() if v and now - RUNAWAY_SECONDS < v[-1] <= now}
            try:
                self._ready()
                self._history(record, now)
            except (OSError, sqlite3.Error, RuntimeError, ValueError):
                _LOGGER.error("SNH could not persist protection history; using in-memory history")
                for dest in record["destinations"]:
                    if dest["status"] != PENDING:
                        continue
                    key = fingerprint(record["title"], record["message"], dest["entity"])
                    result, times = protection(self.fallback_history.get(key, []), now)
                    self.fallback_history[key] = times
                    self._apply_protection(dest, result)
            path = None
            try:
                self._ready()
                self._cleanup(time.time())
                files = self._segments()
                estimate = len(json.dumps(record, ensure_ascii=True)) + 65_536
                if estimate > self.max_bytes:
                    raise OSError("Individual record exceeds log capacity")
                if files and self._size(files[-1]) + estimate <= min(SEGMENT_BYTES, self.max_bytes):
                    path = files[-1]
                else:
                    path = self.path / f"seg-{time.time_ns():020d}-{uuid4().hex[:12]}.sqlite3"
                for dest in record["destinations"]:
                    if dest["status"] == PENDING:
                        dest["tag"] = f"snh:{path.stem.rsplit('-', 1)[-1]}:{record['id']}:{uuid4().hex[:12]}"
                with database(path) as con:
                    self._open_segment(con)
                    self._write(con, record)
                self._cleanup(time.time())
                return path.name
            except (OSError, sqlite3.Error, RuntimeError, ValueError):
                _LOGGER.error("SNH could not write notification log; notification submission continues")
                # No record to attach a receipt to; still request confirmation.
                for dest in record["destinations"]:
                    if dest["status"] == PENDING and not dest.get("tag"):
                        dest["tag"] = "snh:unlogged:" + uuid4().hex
                return None

    def _update(self, name, request_id, tag, *, status=None, error=None, receipt_at=None, device_id=None):
        if not name or not _SEGMENT.fullmatch(name):
            return
        with self.lock:
            if self.closed:
                return
            path = self.path / name
            if not path.is_file():
                return
            try:
                with database(path) as con:
                    row = con.execute("SELECT data FROM records WHERE id=?", (request_id,)).fetchone()
                    if not row:
                        return
                    record = json.loads(row[0])
                    for dest in record["destinations"]:
                        if dest.get("tag") != tag:
                            continue
                        if receipt_at:
                            if device_id and dest.get("device_id") and device_id not in (dest["device_id"], dest.get("registration_id")):
                                return
                            if dest.get("receipt_at"):
                                return
                            dest.update(status=RECEIVED, receipt_at=receipt_at)
                        else:
                            if dest["status"] != RECEIVED and not (dest["status"] == FAILED and status != FAILED):
                                dest["status"] = status
                            if error:
                                dest.update(error=error, severity="ERROR")
                        self._write(con, record)
                        break
                # Only enforce size on updates; time cleanup remains tied to approved triggers.
                self._cleanup(time.time(), age=False)
            except (OSError, sqlite3.Error, ValueError):
                _LOGGER.error("SNH could not update a notification log record")

    def result(self, name, request_id, tag, status, error=None):
        self._update(name, request_id, tag, status=status, error=error)

    def receipt(self, tag, receipt_at, device_id):
        parts = tag.split(":")
        if len(parts) != 4 or parts[0] != "snh" or not re.fullmatch(r"[0-9a-f]{12}", parts[1]):
            return
        with self.lock:
            if self.closed:
                return
            for path in self.path.glob(f"seg-*-{parts[1]}.sqlite3"):
                self._update(path.name, parts[2], tag, receipt_at=receipt_at, device_id=device_id)

    def start(self):
        with self.lock:
            try:
                self._ready()
                self._cleanup(time.time())
                for path in self._segments():
                    with database(path) as con:
                        self._open_segment(con)
                        for (data,) in con.execute("SELECT data FROM records WHERE pending=1").fetchall():
                            record = json.loads(data)
                            for dest in record["destinations"]:
                                if dest["status"] == PENDING:
                                    dest.update(status=INTERRUPTED, severity="WARNING")
                            self._write(con, record)
                self._cleanup(time.time(), age=False)
            except (OSError, sqlite3.Error, ValueError, RuntimeError):
                _LOGGER.error("SNH log initialization failed; notification submission remains available")

    def configure(self, retention, size_mb):
        with self.lock:
            self.retention, self.max_bytes = retention, size_mb * 1_000_000
            self._ready()
            self._cleanup(time.time())

    def clear(self):
        with self.lock:
            self._ready()
            for path in self._segments():
                path.unlink()
                # Normally absent; remove only artifacts belonging to this segment.
                for suffix in ("-journal", "-wal", "-shm"):
                    (self.path / (path.name + suffix)).unlink(missing_ok=True)

    def snapshot(self):
        """Create a consistent TXT snapshot; no retention or size cleanup here."""
        with self.lock:
            if self.closed:
                raise RuntimeError("SNH log is closed")
            output = tempfile.TemporaryFile(mode="w+b", dir=self.path.parent)
            try:
                output.write(b"Simple Notification Hub - Notification log\n\n")
                for path in self._segments():
                    with database(path) as con:
                        for (data,) in con.execute("SELECT data FROM records ORDER BY ts,rowid"):
                            output.write(render_record(json.loads(data)).encode("utf-8", errors="backslashreplace"))
                output.seek(0)
                return output
            except BaseException:
                output.close()
                raise

    def close(self):
        with self.lock:
            self.closed = True

    @staticmethod
    def remove(path):
        if path.exists():
            shutil.rmtree(path)
        # Remove the parent only if empty; a newly configured entry may already exist.
        try:
            path.parent.rmdir()
        except OSError:
            pass
