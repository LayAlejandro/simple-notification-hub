"""Independent segmented logs, protection reservations and consistent downloads."""
from contextlib import contextmanager
from datetime import datetime
import json
import logging
import math
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from uuid import uuid4

from .const import (DEFAULT_DUPLICATE_SECONDS, DEFAULT_RUNAWAY_MINUTES,
                    DEFAULT_RUNAWAY_THRESHOLD, DUPLICATE, FAILED, INTERRUPTED, PENDING,
                    PROTECTION_HISTORY_LIMIT, PROTECTION_HISTORY_SECONDS, RECEIVED,
                    RUNAWAY, SEGMENT_BYTES, SUBMITTED)
from .model import fingerprint, protection, render_record

_LOGGER = logging.getLogger(__name__)
_SEGMENT = re.compile(r"seg-[0-9]{20}-[0-9a-f]{12}\.sqlite3\Z")
_ERRORS = (OSError, sqlite3.Error, RuntimeError, ValueError, TypeError)


@contextmanager
def database(path: Path, *, readonly=False):
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) if readonly else sqlite3.connect(path)
    try:
        with con:
            yield con
    finally:
        con.close()


def encoded(record):
    return json.dumps(record, ensure_ascii=True, separators=(",", ":"))


class DownloadBusy(RuntimeError):
    """Another download is in progress."""


class DamagedSegment(sqlite3.DatabaseError):
    """A segment contains invalid records or fails its integrity check."""


def decode_record(data):
    try:
        value = json.loads(data)
        if not isinstance(value, dict) or not isinstance(value.get("timestamp"), str):
            raise ValueError("Invalid record")
        return value
    except (TypeError, ValueError) as exc:
        raise DamagedSegment("Invalid stored record") from exc


class SegmentedLog:
    """Reusable bounded storage. Metadata is cached; only affected files are opened."""

    def __init__(self, path, days, size_mb, report):
        self.path = path
        self.days = days
        self.max_bytes = size_mb * 1_000_000
        self.report = report
        self.lock = threading.RLock()
        self.segments = {}  # Path -> (oldest epoch, newest epoch, physical bytes)
        self.closed = False
        self.loaded = False

    def _ready(self):
        if self.closed:
            raise RuntimeError("Log closed")
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.loaded:
            self._load()

    @staticmethod
    def _schema(con):
        con.execute("CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, ts REAL NOT NULL, data TEXT NOT NULL)")
        con.execute("CREATE INDEX IF NOT EXISTS records_time ON records(ts)")

    def _refresh(self, path, con):
        first, last = con.execute("SELECT min(ts),max(ts) FROM records").fetchone()
        self.segments[path] = (first, last, path.stat().st_size)

    def _quarantine(self, path, exc):
        self.segments.pop(path, None)
        # Preserve damaged files for manual recovery, outside the active log.
        folder = self.path / "quarantine"
        try:
            folder.mkdir(exist_ok=True)
            target = folder / (path.name + "." + uuid4().hex[:8])
            path.rename(target)
            for suffix in ("-journal", "-wal", "-shm"):
                artifact = Path(str(path) + suffix)
                if artifact.exists():
                    artifact.rename(Path(str(target) + suffix))
        except OSError:
            self.report(f"{self.path.name}: unable to move damaged segment {path.name}; excluded from active log")
        else:
            self.report(f"{self.path.name}: damaged segment {path.name} isolated from active log ({type(exc).__name__})")

    @staticmethod
    def _verify(con):
        if con.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise DamagedSegment("SQLite integrity check failed")
        # Validate the shape needed by the text renderer, without loading all rows.
        if con.execute("""SELECT 1 FROM records WHERE CASE WHEN json_valid(data)
            THEN coalesce(json_type(data), '') != 'object'
              OR coalesce(json_type(data, '$.timestamp'), '') != 'text'
            ELSE 1 END LIMIT 1""").fetchone():
            raise DamagedSegment("Invalid stored record")

    def _load(self):
        self.segments.clear()
        for path in sorted(self.path.glob("seg-*.sqlite3")):
            if not _SEGMENT.fullmatch(path.name):
                continue
            try:
                # A writable connection lets SQLite recover a hot rollback journal.
                with database(path) as con:
                    self._verify(con)
                    self._refresh(path, con)
            except sqlite3.DatabaseError as exc:
                if self._damaged(exc):
                    self._quarantine(path, exc)
                else:
                    raise
        self.loaded = True

    @staticmethod
    def _damaged(exc):
        return isinstance(exc, DamagedSegment) or ((getattr(exc, "sqlite_errorcode", 0) or 0) & 255) in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB) or any(text in str(exc).lower() for text in ("malformed", "no such table: records"))

    def _remove(self, path):
        path.unlink(missing_ok=True)
        self.segments.pop(path, None)
        for suffix in ("-journal", "-wal", "-shm"):
            Path(str(path) + suffix).unlink(missing_ok=True)

    def cleanup(self, now=None, *, age=True):
        with self.lock:
            self._ready()
            now = time.time() if now is None else now
            if age and self.days:
                cutoff = now - self.days * 86400
                for path, (first, last, _) in list(self.segments.items()):
                    if last is None or last <= cutoff:
                        self._remove(path)
                    elif first <= cutoff:
                        try:
                            with database(path) as con:
                                con.execute("DELETE FROM records WHERE ts<=?", (cutoff,))
                            with database(path) as con:
                                con.execute("VACUUM")
                                self._refresh(path, con)
                        except sqlite3.DatabaseError as exc:
                            if not self._damaged(exc):
                                raise
                            self._quarantine(path, exc)
            total = sum(meta[2] for meta in self.segments.values())
            for path in sorted(self.segments, key=lambda p: (self.segments[p][0] or 0, p.name)):
                if total <= self.max_bytes:
                    break
                total -= self.segments[path][2]
                self._remove(path)

    def append(self, record, *, retry=True):
        with self.lock:
            self._ready()
            data = encoded(record)
            estimate = len(data.encode()) + 65_536
            if estimate > self.max_bytes:
                raise ValueError("Individual record exceeds log capacity")
            path = max(self.segments, default=None)
            if path is None or self.segments[path][2] + estimate > min(SEGMENT_BYTES, self.max_bytes):
                path = self.path / f"seg-{time.time_ns():020d}-{uuid4().hex[:12]}.sqlite3"
            try:
                with database(path) as con:
                    self._schema(con)
                    con.execute("INSERT INTO records VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                                (record["id"], record["epoch"], data))
                with database(path, readonly=True) as con:
                    self._refresh(path, con)
            except sqlite3.DatabaseError as exc:
                if not self._damaged(exc):
                    raise
                self._quarantine(path, exc)
                if not retry:
                    raise
                return self.append(record, retry=False)
            self.cleanup(age=False)
            return path if path in self.segments else None

    def change(self, key, transform):
        """Find a row, update or remove it; never recreate a deleted row."""
        with self.lock:
            self._ready()
            for path in sorted(self.segments, reverse=True):
                try:
                    with database(path) as con:
                        row = con.execute("SELECT data FROM records WHERE id=?", (key,)).fetchone()
                        if row is None:
                            continue
                        record = decode_record(row[0])
                        new = transform(record)
                        if new is None:
                            con.execute("DELETE FROM records WHERE id=?", (key,))
                        else:
                            con.execute("UPDATE records SET data=? WHERE id=?", (encoded(new), key))
                    with database(path, readonly=True) as con:
                        self._refresh(path, con)
                    if self.segments[path][0] is None:
                        self._remove(path)
                    self.cleanup(age=False)
                    return True
                except sqlite3.DatabaseError as exc:
                    if not self._damaged(exc):
                        raise
                    self._quarantine(path, exc)
            return False

    def copy(self, directory):
        """Housekeep, then copy only this log under its own lock."""
        with self.lock:
            self.cleanup()
            for path in sorted(self.segments):
                try:
                    with database(path, readonly=True) as source, database(directory / path.name) as target:
                        source.backup(target)
                        self._verify(target)
                except sqlite3.DatabaseError as exc:
                    (directory / path.name).unlink(missing_ok=True)
                    if not self._damaged(exc):
                        raise
                    self._quarantine(path, exc)

    def clear(self):
        with self.lock:
            self._ready()
            # Include recognized segments excluded from the index when isolation failed.
            for path in self.path.glob("seg-*.sqlite3"):
                if _SEGMENT.fullmatch(path.name):
                    self._remove(path)
            for artifact in self.path.glob("seg-*.sqlite3-*"):
                base, _, suffix = artifact.name.rpartition("-")
                if suffix in ("journal", "wal", "shm") and _SEGMENT.fullmatch(base):
                    artifact.unlink(missing_ok=True)
            self.segments.clear()
            quarantine = self.path / "quarantine"
            if quarantine.exists():
                shutil.rmtree(quarantine)


class Snapshot:
    """Read private copies, rendering bounded chunks without a second full file."""

    def __init__(self, directory, kind, release):
        self.directory, self.release = directory, release
        self.paths = iter(sorted(directory.glob("seg-*.sqlite3")))
        self.connection = None
        self.cursor = None
        self.buffer = f"Simple Notification Hub - {kind.capitalize()} log\n\n".encode()
        self.offset = 0
        self.closed = False
        self.lock = threading.Lock()

    def read(self, size=262144):
        with self.lock:
            if self.closed:
                return b""
            output = bytearray()
            while len(output) < size:
                if self.offset < len(self.buffer):
                    end = min(len(self.buffer), self.offset + size - len(output))
                    output.extend(self.buffer[self.offset:end])
                    self.offset = end
                    continue
                self.buffer = b""
                self.offset = 0
                if self.cursor is None:
                    path = next(self.paths, None)
                    if path is None:
                        break
                    self.connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False)
                    self.cursor = self.connection.execute("SELECT data FROM records ORDER BY ts,rowid")
                row = self.cursor.fetchone()
                if row is None:
                    self.connection.close()
                    self.connection = self.cursor = None
                    continue
                self.buffer = render_record(decode_record(row[0])).encode("utf-8", errors="backslashreplace")
            return bytes(output)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            try:
                if self.connection is not None:
                    self.connection.close()
                try:
                    shutil.rmtree(self.directory)
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    _LOGGER.error("SNH: unable to remove temporary download snapshot (%s)", type(exc).__name__)
            finally:
                self.release()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class LogStore:
    """Coordinate protection, successful submissions and diagnostic events."""

    def __init__(self, path, retention, size_mb, diagnostic_size=10, clock=None, *,
                 duplicate_seconds=DEFAULT_DUPLICATE_SECONDS,
                 runaway_minutes=DEFAULT_RUNAWAY_MINUTES,
                 runaway_threshold=DEFAULT_RUNAWAY_THRESHOLD):
        self.path = path
        self.state_lock = threading.RLock()
        self.clock = clock or (lambda: datetime.now().astimezone())
        self.download_lock = threading.Lock()
        self.active_snapshot = None
        self.closed = False
        self.pending = {}
        self.history = {}
        self.dirty = set()
        self.duplicate_seconds = duplicate_seconds
        self.runaway_minutes = runaway_minutes
        self.runaway_threshold = runaway_threshold
        self.diagnostics = SegmentedLog(path / "diagnostics", 0, diagnostic_size, self._native_error)
        self.notifications = SegmentedLog(path / "notifications", retention, size_mb, self._storage_error)

    @staticmethod
    def _native_error(details):
        _LOGGER.error("SNH: %s", details)

    def _storage_error(self, details):
        self._native_error(details)
        self.diagnostic("STORAGE_ERROR", details)

    def diagnostic(self, event, details, record=None, dest=None, severity="ERROR", *, identity=None, original_time=False):
        if self.closed:
            return False
        now = self.clock()
        item = {"id": identity or uuid4().hex, "epoch": now.timestamp(), "timestamp": now.isoformat(timespec="seconds"),
                "severity": severity, "event": event, "details": str(details)}
        if record:
            item.update(request_id=record.get("id"), source=record.get("source"))
            if original_time:
                item.update(epoch=record["epoch"], timestamp=record["timestamp"])
        if dest:
            item.update(entity=dest.get("entity"), platform=dest.get("platform"))
        try:
            # Preserve the original diagnostic text unless a single entry cannot fit.
            budget = min(self.diagnostics.max_bytes, 50_000_000) - 100_000
            if len(encoded(item).encode()) > budget:
                text = item["details"]
                lo, hi = 0, len(text)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    item["details"] = text[:mid] + "… [diagnostic capacity limit]"
                    if len(encoded(item).encode()) <= budget:
                        lo = mid
                    else:
                        hi = mid - 1
                item["details"] = text[:lo] + "… [diagnostic capacity limit]"
            if self.diagnostics.append(item) is None:
                raise OSError("Diagnostic entry could not be retained")
            return True
        except _ERRORS as exc:
            self._native_error(f"Diagnostic log unavailable ({type(exc).__name__}); {event}")
            return False

    def _history_schema(self, con):
        con.execute("CREATE TABLE IF NOT EXISTS history (key TEXT PRIMARY KEY, last REAL NOT NULL, times TEXT NOT NULL)")
        con.execute("CREATE INDEX IF NOT EXISTS history_last ON history(last)")

    @staticmethod
    def _events(key, raw):
        # Convert old numeric timestamps into stable IDs; new reservations have unique IDs.
        try:
            values = json.loads(raw)
            if not isinstance(values, list):
                raise ValueError("Invalid protection history")
            events = [(float(v), f"legacy:{key}:{i}:{v}") if isinstance(v, (int, float)) else (float(v[0]), str(v[1]))
                      for i, v in enumerate(values)]
            if any(not math.isfinite(stamp) for stamp, _ in events):
                raise ValueError("Invalid protection timestamp")
            return events
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            raise ValueError("Invalid protection history") from exc

    @staticmethod
    def _merge(a, b, now):
        return sorted({token: (stamp, token) for stamp, token in [*a, *b]
                       if now - PROTECTION_HISTORY_SECONDS < stamp <= now}.values())[-PROTECTION_HISTORY_LIMIT:]

    def _prune_history(self, now):
        self.history = {k: v for k, v in self.history.items() if v and now - PROTECTION_HISTORY_SECONDS < v[-1][0] <= now}
        self.dirty.intersection_update(self.history)

    def _reserve(self, record, now):
        self._prune_history(now)
        keys = [(dest, fingerprint(record["title"], record["message"], dest["entity"]))
                for dest in record["destinations"] if dest["status"] == PENDING]
        # Read persisted history before deciding, including after storage recovery.
        readable = True
        try:
            self.path.mkdir(parents=True, exist_ok=True)
            with database(self.path / "protection.sqlite3") as con:
                self._history_schema(con)
                for key in set(k for _, k in keys) | self.dirty:
                    row = con.execute("SELECT times FROM history WHERE key=?", (key,)).fetchone()
                    if row:
                        self.history[key] = self._merge(self.history.get(key, []), self._events(key, row[0]), now)
        except _ERRORS:
            readable = False
            self._storage_error("Protection history unavailable; using in-memory reservations")
        for dest, key in keys:
            previous = self.history.get(key, [])
            status, _ = protection([t for t, _ in previous], now, self.duplicate_seconds,
                                   self.runaway_minutes, self.runaway_threshold)
            self.history[key] = self._merge(previous, [(now, uuid4().hex)], now)
            self.dirty.add(key)
            if status:
                dest["status"] = status
                details = (f"Identical request within {self.duplicate_seconds} seconds" if status == DUPLICATE
                           else f"At least {self.runaway_threshold} identical requests within {self.runaway_minutes * 60} seconds")
                self.diagnostic(status, details, record, dest, "WARNING" if status == DUPLICATE else "ERROR")
        if not readable:
            return
        try:
            with database(self.path / "protection.sqlite3") as con:
                self._history_schema(con)
                con.execute("DELETE FROM history WHERE last<=? OR last>?", (now - PROTECTION_HISTORY_SECONDS, now))
                for key in self.dirty:
                    events = self.history[key]
                    if events:
                        con.execute("INSERT OR REPLACE INTO history VALUES (?,?,?)", (key, events[-1][0], json.dumps(events)))
            self.dirty.clear()
        except _ERRORS:
            self._storage_error("Unable to persist protection reservations; in-memory protection remains active")

    def prepare(self, record, now=None):
        with self.state_lock:
            if self.closed:
                return
            now = time.time() if now is None else now
            try:
                self.notifications.cleanup(now)
            except _ERRORS as exc:
                self._storage_error(f"Notification log housekeeping failed ({type(exc).__name__})")
            self._reserve(record, now)
            for dest in record["destinations"]:
                if dest["status"] != PENDING:
                    continue
                tag = "snh:" + record["id"] + ":" + uuid4().hex[:16]
                dest["tag"] = tag
                item = {"id": tag, "request_id": record["id"], "epoch": record["epoch"], "timestamp": record["timestamp"],
                        "source": record.get("source"), "entity": dest["entity"], "platform": dest.get("platform"),
                        "device_id": dest.get("device_id"), "registration_id": dest.get("registration_id"),
                        "title": record["sent_title"], "message": record["sent_message"], "status": PENDING}
                self.pending[tag] = item

    def discard_pending(self, record):
        """Finalize reservations abandoned by a cancelled or interrupted request."""
        with self.state_lock:
            if self.closed:
                return
            for dest in record["destinations"]:
                tag = dest.get("tag")
                if tag in self.pending:
                    self.result(tag, FAILED, "Submission interrupted", record, dest)

    def result(self, tag, status, error=None, context=None, destination=None):
        with self.state_lock:
            if self.closed:
                return
            item = self.pending.pop(tag, None)
            try:
                if status == FAILED:
                    if item:
                        context = {"id": item["request_id"], "source": item.get("source")}
                        destination = item
                    self.diagnostic(FAILED, error or "Submission failed", context, destination)
                    if item:
                        if item.get("receipt_at"):
                            self._append_notification(item)
                    else:
                        # A delayed local push failure invalidates an unconfirmed submission.
                        self.notifications.change(tag, lambda row: row if row.get("receipt_at") else None)
                elif item:
                    if item["status"] != RECEIVED:
                        item["status"] = SUBMITTED
                    self._append_notification(item)
            except _ERRORS as exc:
                self._storage_error(f"Notification result could not be recorded ({type(exc).__name__})")

    def _append_notification(self, item):
        with self.notifications.lock:
            days = self.notifications.days
            if not days or item["epoch"] > time.time() - days * 86400:
                self.notifications.append(item)

    def receipt(self, tag, receipt_at, device_id):
        def received(row):
            if device_id and device_id not in (row.get("device_id"), row.get("registration_id")) and (row.get("device_id") or row.get("registration_id")):
                return row
            if not row.get("receipt_at"):
                row.update(status=RECEIVED, receipt_at=receipt_at)
            return row
        with self.state_lock:
            if self.closed:
                return
            if tag in self.pending:
                received(self.pending[tag])
                return
            try:
                self.notifications.change(tag, received)
            except _ERRORS as exc:
                self._storage_error(f"Receipt could not be recorded ({type(exc).__name__})")

    def _migrate(self):
        """Import older single-log records; keep the original segment on failure."""
        paths = [p for p in sorted(self.path.glob("seg-*.sqlite3")) if _SEGMENT.fullmatch(p.name)]
        if not paths:
            return
        known = []
        for log in (self.notifications, self.diagnostics):
            with log.lock:
                log._ready()
                ids = set()
                for segment in log.segments:
                    with database(segment, readonly=True) as con:
                        ids.update(row[0] for row in con.execute("SELECT id FROM records"))
                known.append(ids)
        cutoff = time.time() - self.notifications.days * 86400 if self.notifications.days else None
        for path in paths:
            try:
                with database(path, readonly=True) as con:
                    for (data,) in con.execute("SELECT data FROM records ORDER BY ts,rowid"):
                        old = json.loads(data)
                        ordinal = 0

                        def diagnostic(event, details, dest=None, severity="ERROR"):
                            nonlocal ordinal
                            identity = f"legacy:{old['id']}:{ordinal}"
                            ordinal += 1
                            if identity in known[1]:
                                return
                            if not self.diagnostic(event, details, old, dest, severity, identity=identity, original_time=True):
                                raise OSError("Unable to import diagnostic entry")
                            known[1].add(identity)

                        for index, dest in enumerate(old.get("destinations", [])):
                            status = dest.get("status")
                            if status in (SUBMITTED, RECEIVED):
                                identity = dest.get("tag") or f"legacy:{old['id']}:{index}"
                                if identity not in known[0] and (cutoff is None or old["epoch"] > cutoff):
                                    self.notifications.append({"id": identity,
                                        "request_id": old["id"], "epoch": old["epoch"], "timestamp": old["timestamp"],
                                        "source": old.get("source"), "entity": dest["entity"], "platform": dest.get("platform"),
                                        "device_id": dest.get("device_id"), "registration_id": dest.get("registration_id"),
                                        "title": old.get("sent_title", old.get("title")), "message": old.get("sent_message", old.get("message")),
                                        "status": status, "receipt_at": dest.get("receipt_at")})
                                    known[0].add(identity)
                                if dest.get("error"):
                                    diagnostic(FAILED, dest["error"], dest)
                            elif status is not None:
                                diagnostic(INTERRUPTED if status == PENDING else status, dest.get("error") or "Prior notification outcome", dest, dest.get("severity", "ERROR"))
                        if old.get("cancelled"):
                            diagnostic("INVALID_REQUEST", old["cancelled"])
                        for warning in old.get("warnings", []):
                            if warning.startswith(("Title truncated", "Message truncated")):
                                continue
                            diagnostic("LEGACY_WARNING", warning, severity="WARNING")
                        for key in ("title", "message"):
                            if old.get("sent_" + key, old.get(key)) != old.get(key):
                                diagnostic(key.upper() + "_TRUNCATED", old.get(key), severity="WARNING")
                path.unlink()
            except _ERRORS as exc:
                # Keep an unsuccessful import recoverable, but outside automatic imports.
                # Otherwise clearing either new log could be undone by the next restart.
                folder = self.path / "legacy_quarantine"
                try:
                    folder.mkdir(exist_ok=True)
                    path.rename(folder / (path.name + "." + uuid4().hex[:8]))
                except OSError:
                    self._storage_error(f"Unable to import or isolate old log segment {path.name} ({type(exc).__name__}); original retained")
                else:
                    self._storage_error(f"Unable to import old log segment {path.name} ({type(exc).__name__}); original isolated for recovery")

    def start(self):
        with self.state_lock:
            try:
                self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
                self.path.chmod(0o700)
                temporary = self.path / "temporary"
                if temporary.exists():
                    shutil.rmtree(temporary)
            except OSError as exc:
                self._storage_error(f"Storage initialization failed ({type(exc).__name__})")
            for log in (self.diagnostics, self.notifications):
                try:
                    log.cleanup()
                except _ERRORS as exc:
                    self._storage_error(f"{log.path.name} initialization failed ({type(exc).__name__})")
            try:
                self._migrate()
                self.notifications.cleanup()
            except _ERRORS as exc:
                self._storage_error(f"Previous log import failed ({type(exc).__name__})")
            try:
                now = time.time()
                with database(self.path / "protection.sqlite3") as con:
                    self._history_schema(con)
                    con.execute("DELETE FROM history WHERE last<=? OR last>?", (now - PROTECTION_HISTORY_SECONDS, now))
                    for key, raw in con.execute("SELECT key,times FROM history WHERE last>? AND last<=?", (now - PROTECTION_HISTORY_SECONDS, now)):
                        self.history[key] = self._merge([], self._events(key, raw), now)
            except _ERRORS as exc:
                self._storage_error(f"Protection history initialization failed ({type(exc).__name__})")

    def configure(self, retention, size_mb, diagnostic_size,
                  duplicate_seconds=DEFAULT_DUPLICATE_SECONDS,
                  runaway_minutes=DEFAULT_RUNAWAY_MINUTES,
                  runaway_threshold=DEFAULT_RUNAWAY_THRESHOLD):
        with self.state_lock:
            if self.closed:
                return
            self.duplicate_seconds = duplicate_seconds
            self.runaway_minutes = runaway_minutes
            self.runaway_threshold = runaway_threshold
            now = time.time()
            self._prune_history(now)
            try:
                with database(self.path / "protection.sqlite3") as con:
                    self._history_schema(con)
                    con.execute("DELETE FROM history WHERE last<=? OR last>?", (now - PROTECTION_HISTORY_SECONDS, now))
            except _ERRORS as exc:
                self._storage_error(f"Protection housekeeping failed ({type(exc).__name__})")
            for log, days, size in ((self.notifications, retention, size_mb), (self.diagnostics, 0, diagnostic_size)):
                with log.lock:
                    log.days, log.max_bytes = days, size * 1_000_000
                    try:
                        log.cleanup()
                    except _ERRORS as exc:
                        self._storage_error(f"Unable to apply {log.path.name} limits ({type(exc).__name__})")

    def clear(self, kind):
        if kind == "notifications":
            with self.state_lock:
                self.notifications.clear()
                self.pending.clear()
        elif kind == "diagnostics":
            self.diagnostics.clear()
        else:
            raise ValueError("Unknown log")

    def snapshot(self, kind):
        if kind not in ("notifications", "diagnostics"):
            raise ValueError("Unknown log")
        if not self.download_lock.acquire(blocking=False):
            raise DownloadBusy("A log download is already in progress")
        directory = None
        try:
            with self.state_lock:
                if self.closed:
                    raise RuntimeError("SNH closed")
                temp = self.path / "temporary"
                temp.mkdir(parents=True, exist_ok=True)
                directory = Path(tempfile.mkdtemp(prefix=kind + "-", dir=temp))
            log = self.notifications if kind == "notifications" else self.diagnostics
            log.copy(directory)
            with self.state_lock:
                if self.closed:
                    raise RuntimeError("SNH closed")
                self.active_snapshot = Snapshot(directory, kind, self.download_lock.release)
                return self.active_snapshot
        except BaseException:
            try:
                if directory is not None:
                    try:
                        shutil.rmtree(directory)
                    except FileNotFoundError:
                        pass
                    except OSError as exc:
                        self._native_error(f"Unable to remove incomplete download snapshot ({type(exc).__name__})")
            finally:
                self.download_lock.release()
            raise

    def close(self):
        with self.state_lock:
            self.closed = True
            self.pending.clear()
            for log in (self.notifications, self.diagnostics):
                with log.lock:
                    log.closed = True
            if self.active_snapshot:
                self.active_snapshot.close()

    @staticmethod
    def remove(path):
        if path.exists():
            shutil.rmtree(path)
        try:
            path.parent.rmdir()
        except OSError:
            pass
