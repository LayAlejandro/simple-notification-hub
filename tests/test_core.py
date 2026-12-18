"""Standalone regression tests for text, protection and both rotating logs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import tempfile
import time
import types
import unittest
from unittest.mock import patch
from uuid import uuid4
import sys

PACKAGE = "snh_test_modules"
module = types.ModuleType(PACKAGE)
module.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "simple_notification_hub")]
sys.modules[PACKAGE] = module
const = importlib.import_module(PACKAGE + ".const")
model = importlib.import_module(PACKAGE + ".model")
storage = importlib.import_module(PACKAGE + ".notification_log")
LogStore = storage.LogStore


def record(epoch=None, title="Door open", message="Door remains open.", targets=("notify.phone",)):
    epoch = time.time() if epoch is None else epoch
    return {"id": uuid4().hex, "timestamp": datetime.fromtimestamp(epoch, timezone.utc).isoformat(),
            "epoch": epoch, "title": title, "message": message,
            "sent_title": model.truncate(title, 40), "sent_message": model.truncate(message, 160),
            "destinations": [{"entity": entity, "status": const.PENDING, "device_id": "device-a", "platform": "Android"} for entity in targets]}


class TextTests(unittest.TestCase):
    def test_unicode_and_truncation(self):
        self.assertEqual(model.truncate("a" * 40, 40), "a" * 40)
        self.assertEqual(model.truncate("🚨" * 41, 40), "🚨" * 39 + "…")
        self.assertEqual(model.truncate("x\n" * 81, 160), ("x\n" * 81)[:159] + "…")
        self.assertEqual(len("⚠️"), 2)
        self.assertEqual(len("👨‍👩‍👧‍👦"), 7)

    def test_protection_windows(self):
        state = []
        for timestamp, expected in [(1000, None), (1020, const.DUPLICATE), (1040, const.RUNAWAY), (1280, const.RUNAWAY), (1580, None)]:
            outcome, state = model.protection(state, timestamp)
            self.assertEqual(outcome, expected)
        self.assertIsNone(model.protection([1000], 1060)[0])
        self.assertIsNone(model.protection([1000, 1060], 1300)[0])
        self.assertNotEqual(model.fingerprint("A", "B", "notify.a"), model.fingerprint("A", "B", "notify.b"))
        self.assertNotEqual(model.fingerprint("A", "B", "notify.a"), model.fingerprint("A", "b", "notify.a"))

    def test_independent_intervals_and_boundaries(self):
        self.assertEqual(model.protection([1000], 1599, 600, 1, 2)[0], const.DUPLICATE)
        self.assertIsNone(model.protection([1000], 1600, 600, 1, 2)[0])
        self.assertEqual(model.protection([1000], 1059, 0, 1, 2)[0], const.RUNAWAY)
        self.assertIsNone(model.protection([1000], 1060, 0, 1, 2)[0])
        self.assertEqual(model.protection([1000], 1001, 600, 0, 2)[0], const.DUPLICATE)
        self.assertIsNone(model.protection([1000], 1001, 0, 0, 2)[0])
        self.assertEqual(model.protection([1000], 1001, 600, 1, 2)[0], const.RUNAWAY)
        self.assertEqual(model.protection([1000], 4599, 0, 60, 2)[0], const.RUNAWAY)
        self.assertIsNone(model.protection([1000], 4600, 0, 60, 2)[0])

    def test_commands(self):
        for command in ("command_webview", "request_location_update", "clear_notification", "TTS", "kiosk_reload", "kiosk_hide_camera", "kiosk_default"):
            self.assertTrue(model.reserved(command))
        self.assertFalse(model.reserved("Please request_location_update later."))

    def test_single_line(self):
        for sep in "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029":
            self.assertFalse(model.single_line("A" + sep + "B"))
        self.assertTrue(model.single_line("A B"))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "snh"
        self.store = LogStore(self.path, 0, 10, 1)
        self.store.start()

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def text(self, kind="notifications"):
        with self.store.snapshot(kind) as snapshot:
            return b"".join(iter(lambda: snapshot.read(8192), b"")).decode()

    def send(self, item):
        self.store.prepare(item)
        for dest in item["destinations"]:
            if dest["status"] == const.PENDING:
                self.store.result(dest["tag"], const.SUBMITTED)
        return item["destinations"][0].get("tag")

    def test_only_successes_and_independent_diagnostics(self):
        item = record(targets=("notify.a", "notify.b"), title="X" * 45)
        self.store.prepare(item)
        a, b = [d["tag"] for d in item["destinations"]]
        self.assertNotIn(item["id"], self.text())
        self.store.diagnostic("TITLE_TRUNCATED", item["title"], item, severity="WARNING")
        self.store.result(a, const.SUBMITTED)
        self.store.result(b, const.FAILED, "network failure")
        notification, diagnostic = self.text(), self.text("diagnostics")
        self.assertIn("X" * 39 + "…", notification)
        self.assertNotIn("X" * 45, notification)
        self.assertIn("notify.a", notification)
        self.assertNotIn("notify.b", notification)
        self.assertIn("notify.b", diagnostic)
        self.assertIn("network failure", diagnostic)
        self.assertIn("X" * 45, diagnostic)

    def test_receipt_before_result_and_clear(self):
        item = record()
        self.store.prepare(item)
        tag = item["destinations"][0]["tag"]
        self.assertLessEqual(len(tag), 64)
        self.store.receipt(tag, "wrong", "device-b")
        self.store.receipt(tag, "correct", "device-a")
        self.store.result(tag, const.SUBMITTED)
        self.assertIn(const.RECEIVED, self.text())
        self.assertIn("correct", self.text())
        self.store.receipt(tag, "second", "device-a")
        self.assertNotIn("Receipt timestamp: second", self.text())
        self.store.clear("notifications")
        self.store.receipt(tag, "late", "device-a")
        self.assertNotIn(item["id"], self.text())

    def test_failure_after_submission_and_receipt(self):
        item = record()
        tag = self.send(item)
        self.store.result(tag, const.FAILED, "fallback failed", item, item["destinations"][0])
        self.assertNotIn(item["id"], self.text())
        self.assertIn("fallback failed", self.text("diagnostics"))
        other = record(title="Other")
        tag = self.send(other)
        self.store.receipt(tag, "confirmed", "device-a")
        self.store.result(tag, const.FAILED, "late error", other, other["destinations"][0])
        self.assertIn(const.RECEIVED, self.text())
        self.assertIn("late error", self.text("diagnostics"))

    def test_clear_during_submission_does_not_recreate(self):
        item = record()
        self.store.prepare(item)
        self.store.clear("notifications")
        self.store.result(item["destinations"][0]["tag"], const.SUBMITTED)
        self.assertNotIn(item["id"], self.text())

    def test_protection_persists_and_independent_destinations(self):
        now = time.time()
        self.store.prepare(record(now), now)
        self.store.close()
        self.store = LogStore(self.path, 0, 10, 1)
        self.store.start()
        b = record(now + 10, targets=("notify.phone", "notify.other"))
        self.store.prepare(b, now + 10)
        self.assertEqual([d["status"] for d in b["destinations"]], [const.DUPLICATE, const.PENDING])
        c = record(now + 20)
        self.store.prepare(c, now + 20)
        self.assertEqual(c["destinations"][0]["status"], const.RUNAWAY)

    def test_max_threshold_and_suppressed_requests_count(self):
        self.store.configure(0, 10, 1, 60, 60, 20)
        now = time.time()
        outcomes = []
        for i in range(21):
            item = record(now + i)
            self.store.prepare(item, now + i)
            outcomes.append(item["destinations"][0]["status"])
        self.assertEqual(outcomes, [const.PENDING] + [const.DUPLICATE] * 18 + [const.RUNAWAY] * 2)
        self.assertIn("At least 20 identical requests within 3600 seconds", self.text("diagnostics"))
        self.assertTrue(all(len(events) <= 19 for events in self.store.history.values()))

    def test_live_settings_use_history_when_protection_disabled(self):
        self.store.configure(0, 10, 1, 0, 0, 3)
        now = time.time() - 1800
        for i in range(4):
            item = record(now + i)
            self.store.prepare(item, now + i)
            self.assertEqual(item["destinations"][0]["status"], const.PENDING)
        self.store.configure(0, 10, 1, 0, 60, 5)
        item = record(now + 1800)
        self.store.prepare(item, now + 1800)
        self.assertEqual(item["destinations"][0]["status"], const.RUNAWAY)
        self.store.configure(0, 10, 1, 0, 0, 5)
        item = record(now + 1801)
        self.store.prepare(item, now + 1801)
        self.assertEqual(item["destinations"][0]["status"], const.PENDING)

    def test_extended_history_survives_restart_and_expires(self):
        now = time.time() - 3500
        self.store.configure(0, 10, 1, 0, 0, 3)
        for i in range(19):
            self.store.prepare(record(now + i), now + i)
        self.store.close()
        self.store = LogStore(self.path, 0, 10, 1, duplicate_seconds=0, runaway_minutes=60, runaway_threshold=20)
        self.store.start()
        item = record(now + 3500)
        self.store.prepare(item, now + 3500)
        self.assertEqual(item["destinations"][0]["status"], const.RUNAWAY)
        item = record(now + 7100)
        self.store.prepare(item, now + 7100)
        self.assertEqual(item["destinations"][0]["status"], const.PENDING)

    def test_recovery_at_custom_threshold(self):
        self.store.configure(0, 10, 1, 0, 60, 4)
        original = storage.database
        @contextmanager
        def failing(path, **kwargs):
            if path.name == "protection.sqlite3":
                raise OSError("disk unavailable")
            with original(path, **kwargs) as con:
                yield con
        now = time.time()
        self.store.prepare(record(now), now)
        with patch.object(storage, "database", failing), self.assertLogs(level="ERROR"):
            item = record(now + 1)
            self.store.prepare(item, now + 1)
            self.assertEqual(item["destinations"][0]["status"], const.PENDING)
        item = record(now + 2)
        self.store.prepare(item, now + 2)
        self.assertEqual(item["destinations"][0]["status"], const.PENDING)
        item = record(now + 3)
        self.store.prepare(item, now + 3)
        self.assertEqual(item["destinations"][0]["status"], const.RUNAWAY)

    def test_simultaneous_reservations(self):
        now = time.time()
        items = [record(now) for _ in range(12)]
        with ThreadPoolExecutor(max_workers=6) as workers:
            list(workers.map(lambda item: self.store.prepare(item, now), items))
        outcomes = [item["destinations"][0]["status"] for item in items]
        self.assertEqual(outcomes.count(const.PENDING), 1)
        self.assertEqual(outcomes.count(const.DUPLICATE), 1)
        self.assertEqual(outcomes.count(const.RUNAWAY), 10)
        self.assertEqual(self.text("diagnostics").count("Event: SUPPRESSED_RUNAWAY"), 10)

    def test_storage_recovery_merges_reservations_without_double_counting(self):
        original = storage.database

        @contextmanager
        def failing(path, **kwargs):
            if path.name == "protection.sqlite3":
                raise OSError("disk unavailable")
            with original(path, **kwargs) as con:
                yield con
        now = time.time()
        a = record(now)
        with patch.object(storage, "database", failing), self.assertLogs(level="ERROR"):
            self.store.prepare(a, now)
        self.assertEqual(a["destinations"][0]["status"], const.PENDING)
        b = record(now + 1)
        self.store.prepare(b, now + 1)
        self.assertEqual(b["destinations"][0]["status"], const.DUPLICATE)
        c = record(now + 2)
        self.store.prepare(c, now + 2)
        self.assertEqual(c["destinations"][0]["status"], const.RUNAWAY)

    def test_storage_failure_still_prepares_eligible_send(self):
        item = record()
        with patch.object(self.store.notifications, "_ready", side_effect=OSError("disk unavailable")), self.assertLogs(level="ERROR"):
            self.store.prepare(item)
            self.store.result(item["destinations"][0]["tag"], const.SUBMITTED)
        self.assertEqual(item["destinations"][0]["status"], const.PENDING)
        self.assertIn("STORAGE_ERROR", self.text("diagnostics"))

    def test_housekeeping_and_global_download_lock(self):
        first = record(time.time() - 172800)
        self.send(first)
        self.store.notifications.days = 1
        self.store.diagnostic("TEST", "diagnostic entry", first)
        with self.store.snapshot("notifications") as snap:
            with self.assertRaises(storage.DownloadBusy):
                self.store.snapshot("diagnostics")
            self.assertNotIn(first["id"], snap.read().decode())
            newer = record(title="New")
            self.send(newer)
            self.assertNotIn(newer["id"], snap.read().decode())
        self.assertIn(newer["id"], self.text())
        self.assertIn("diagnostic entry", self.text("diagnostics"))
        self.assertFalse(list((self.path / "temporary").iterdir()))

    def test_snapshot_copy_survives_clear(self):
        item = record()
        self.send(item)
        with self.store.snapshot("notifications") as snap:
            self.store.clear("notifications")
            self.assertIn(item["id"], snap.read().decode())
        self.assertNotIn(item["id"], self.text())

    def test_failed_snapshot_releases_global_slot(self):
        with patch.object(self.store.notifications, "copy", side_effect=OSError("copy failed")):
            with self.assertRaises(OSError):
                self.store.snapshot("notifications")
        self.assertIn("Diagnostic", self.text("diagnostics"))

    def test_corrupted_segment_isolated_on_start(self):
        old = record(title="Healthy")
        self.send(old)
        corrupt = self.path / "notifications" / "seg-99999999999999999999-aaaaaaaaaaaa.sqlite3"
        corrupt.write_bytes(b"not a database")
        self.store.close()
        self.store = LogStore(self.path, 0, 10, 1)
        with self.assertLogs(level="ERROR"):
            self.store.start()
        self.assertTrue(list((corrupt.parent / "quarantine").iterdir()))
        new = record(title="New")
        self.send(new)
        self.assertIn(old["id"], self.text())
        self.assertIn(new["id"], self.text())
        self.assertIn("damaged segment", self.text("diagnostics"))

    def test_diagnostic_rotation_no_entry_count_limit(self):
        for i in range(55):
            self.store.diagnostic("TEST", f"entry {i}")
        self.assertEqual(self.text("diagnostics").count("Event: TEST"), 55)
        for i in range(12):
            self.store.diagnostic("LARGE", f"large {i}: " + "x" * 100_000)
        self.assertLessEqual(sum(p.stat().st_size for p in self.store.diagnostics.segments), 1_000_000)
        self.assertNotIn("Details: entry 0\n", self.text("diagnostics"))
        self.assertIn("large 11:", self.text("diagnostics"))

    def test_notification_rotation(self):
        self.store.notifications.max_bytes = 100_000  # Small test cap, not a user setting.
        first = record(title="First")
        self.send(first)
        for i in range(110):
            latest = record(title=f"Latest {i}")
            self.send(latest)
        self.assertNotIn(first["id"], self.text())
        self.assertIn(latest["id"], self.text())
        self.assertLessEqual(sum(p.stat().st_size for p in self.store.notifications.segments), 100_000)

    def test_clear_independently_and_remove(self):
        now = time.time()
        item = record(now)
        self.send(item)
        self.store.diagnostic("TEST", "diagnostic entry")
        self.store.clear("diagnostics")
        self.assertIn(item["id"], self.text())
        self.assertNotIn("diagnostic entry", self.text("diagnostics"))
        self.store.clear("notifications")
        second = record(now + 1)
        self.store.prepare(second, now + 1)
        self.assertEqual(second["destinations"][0]["status"], const.DUPLICATE)
        self.store.close()
        self.store.remove(self.path)
        self.assertFalse(self.path.exists())

    def test_legacy_log_import(self):
        item = record(title="X" * 45, targets=("notify.a", "notify.b"))
        item["destinations"][0].update(status=const.SUBMITTED, tag="snh:legacy:abc:123")
        item["destinations"][1].update(status=const.FAILED, error="old failure")
        item["warnings"] = ["Title truncated to 40 Unicode code points"]
        path = self.path / "seg-00000000000000000001-aaaaaaaaaaaa.sqlite3"
        with storage.database(path) as con:
            con.execute("CREATE TABLE records (id TEXT PRIMARY KEY, ts REAL, pending INTEGER, data TEXT)")
            con.execute("INSERT INTO records VALUES (?,?,?,?)", (item["id"], item["epoch"], 0, json.dumps(item)))
        self.store.start()
        self.assertFalse(path.exists())
        self.assertIn("X" * 39 + "…", self.text())
        self.assertNotIn("notify.b", self.text())
        self.assertIn("old failure", self.text("diagnostics"))
        self.assertIn("X" * 45, self.text("diagnostics"))
        self.store.receipt("snh:legacy:abc:123", "received", "device-a")
        self.assertIn(const.RECEIVED, self.text())

    def test_logical_corruption_isolated_before_download(self):
        item = record(title="Damaged")
        self.send(item)
        path = next(iter(self.store.notifications.segments))
        with storage.database(path) as con:
            con.execute("UPDATE records SET data='not json'")
        self.store.notifications.segments[path] = (time.time(), time.time(), 999999)
        other = record(title="Healthy")
        self.send(other)
        output = self.text()
        self.assertIn("Healthy", output)
        self.assertNotIn("Damaged", output)
        self.assertTrue(list((self.store.notifications.path / "quarantine").iterdir()))
        self.assertIn("damaged segment", self.text("diagnostics"))

    def test_abandoned_preparation_keeps_protection_history(self):
        item = record()
        self.store.prepare(item)
        self.store.discard_pending(item)
        self.assertFalse(self.store.pending)
        self.assertIn("Submission interrupted", self.text("diagnostics"))
        repeated = record()
        self.store.prepare(repeated)
        self.assertEqual(repeated["destinations"][0]["status"], const.DUPLICATE)

    def test_expired_pending_result_is_not_appended(self):
        item = record(epoch=time.time() - 2 * 86400)
        self.store.prepare(item)
        self.store.configure(1, 10, 1)
        self.store.result(item["destinations"][0]["tag"], const.SUBMITTED)
        self.assertFalse(self.store.notifications.segments)

    def test_clear_includes_excluded_segments_and_sidecars(self):
        self.send(record())
        path = next(iter(self.store.notifications.segments))
        self.store.notifications.segments.clear()
        sidecar = Path(str(path) + "-journal")
        sidecar.write_bytes(b"stale")
        self.store.clear("notifications")
        self.assertFalse(path.exists())
        self.assertFalse(sidecar.exists())

    def test_disk_full_during_snapshot_releases_slot(self):
        import errno
        self.send(record())
        def fail(directory):
            (directory / "partial").write_bytes(b"partial snapshot")
            raise OSError(errno.ENOSPC, "No space left on device")
        with patch.object(self.store.notifications, "copy", side_effect=fail):
            with self.assertRaises(OSError):
                self.store.snapshot("notifications")
        self.assertFalse(self.store.download_lock.locked())
        self.assertEqual(list((self.path / "temporary").iterdir()), [])
        with self.store.snapshot("diagnostics"):
            pass

    def test_sqlite_recovers_interrupted_write_on_start(self):
        import subprocess
        item = record()
        self.send(item)
        path = next(iter(self.store.notifications.segments))
        self.store.close()
        # Simulate a process dying after dirty pages were spilled but before commit.
        code = """import sqlite3, os, sys
c = sqlite3.connect(sys.argv[1])
c.execute('PRAGMA cache_size=4')
c.execute('BEGIN IMMEDIATE')
c.execute('UPDATE records SET data=?', ('x' * 500000,))
os._exit(0)
"""
        subprocess.run([sys.executable, "-c", code, str(path)], check=True, timeout=10)
        self.assertTrue(Path(str(path) + "-journal").exists())
        self.store = LogStore(self.path, 0, 10, 1)
        self.store.start()
        self.assertIn(item["id"], self.text())
        self.assertFalse(Path(str(path) + "-journal").exists())

    def test_backup_copy_preserves_records_and_protection(self):
        import shutil
        item = record()
        self.send(item)
        self.store.diagnostic("TEST", "diagnostic")
        self.store.close()
        backup = Path(self.tmp.name) / "backup"
        shutil.copytree(self.path, backup)
        restored = LogStore(backup, 0, 10, 1)
        restored.start()
        try:
            for kind, expected in (("notifications", item["id"]), ("diagnostics", "diagnostic")):
                with restored.snapshot(kind) as snap:
                    self.assertIn(expected, b"".join(iter(lambda: snap.read(), b"")).decode())
            repeated = record()
            restored.prepare(repeated)
            self.assertEqual(repeated["destinations"][0]["status"], const.DUPLICATE)
        finally:
            restored.close()

    def test_diagnostic_uses_configured_clock(self):
        from datetime import timedelta
        self.store.clock = lambda: datetime(2026, 12, 16, 9, 30, tzinfo=timezone(timedelta(hours=-6)))
        self.store.diagnostic("TEST", "clock")
        self.assertIn("2026-12-16T09:30:00-06:00", self.text("diagnostics"))


if __name__ == "__main__":
    unittest.main()
