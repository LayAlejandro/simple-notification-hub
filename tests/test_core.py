"""Standalone tests for text handling, duplicate protection and log persistence."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import importlib
from pathlib import Path
import tempfile
import time
import types
import unittest
from unittest.mock import patch
from uuid import uuid4
import sys

# Load the pure modules without importing the Home Assistant integration entry point.
PACKAGE = "snh_test_modules"
module = types.ModuleType(PACKAGE)
module.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "simple_notification_hub")]
sys.modules[PACKAGE] = module
const = importlib.import_module(PACKAGE + ".const")
model = importlib.import_module(PACKAGE + ".model")
LogStore = importlib.import_module(PACKAGE + ".notification_log").LogStore


def record(epoch=None, title="Door open", message="Door remains open.", targets=("notify.phone",)):
    epoch = time.time() if epoch is None else epoch
    return {"id": uuid4().hex, "timestamp": datetime.fromtimestamp(epoch, timezone.utc).isoformat(),
            "epoch": epoch, "title": title, "message": message, "warnings": [],
            "destinations": [{"entity": entity, "status": const.PENDING, "device_id": "device-a"} for entity in targets]}


class TextTests(unittest.TestCase):
    def test_unicode_and_truncation(self):
        self.assertEqual(model.truncate("a" * 40, 40), "a" * 40)
        self.assertEqual(model.truncate("🚨" * 41, 40), "🚨" * 39 + "…")
        self.assertEqual(model.truncate("x\n" * 81, 160), ("x\n" * 81)[:159] + "…")
        self.assertEqual(len("⚠️"), 2)
        self.assertEqual(len("👨‍👩‍👧‍👦"), 7)

    def test_protection_windows_and_suppressed_count(self):
        state = []
        for timestamp, expected in [(1000, None), (1020, const.DUPLICATE), (1040, const.RUNAWAY), (1280, const.RUNAWAY), (1580, None)]:
            outcome, state = model.protection(state, timestamp)
            self.assertEqual(outcome, expected)
        self.assertEqual(model.protection([1000], 1060)[0], None)
        self.assertEqual(model.protection([1000, 1060], 1300)[0], None)
        self.assertNotEqual(model.fingerprint("A", "B", "notify.a"), model.fingerprint("A", "B", "notify.b"))
        self.assertNotEqual(model.fingerprint("A", "B", "notify.a"), model.fingerprint("A", "b", "notify.a"))

    def test_commands(self):
        for command in ("command_webview", "request_location_update", "clear_notification", "TTS"):
            self.assertTrue(model.reserved(command))
        self.assertFalse(model.reserved("Please request_location_update later."))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "snh"
        self.store = LogStore(self.path, 0, 256)
        self.store.start()

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def text(self):
        with self.store.snapshot() as f:
            return f.read().decode()

    def test_receipt_before_submission_result_and_clear(self):
        item = record()
        segment = self.store.prepare(item)
        tag = item["destinations"][0]["tag"]
        self.assertLessEqual(len(tag), 64)
        self.store.receipt(tag, "wrong device", "device-b")
        self.assertNotIn("wrong device", self.text())
        self.store.receipt(tag, "2026-12-14T01:00:01-06:00", "device-a")
        self.store.result(segment, item["id"], tag, const.SUBMITTED)
        self.assertIn(const.RECEIVED, self.text())
        self.assertIn("2026-12-14T01:00:01-06:00", self.text())
        self.store.receipt(tag, "second receipt", "device-a")
        self.assertNotIn("second receipt", self.text())
        self.store.clear()
        self.store.receipt(tag, "late receipt", "device-a")
        self.store.result(segment, item["id"], tag, const.SUBMITTED)
        self.assertNotIn(item["id"], self.text())

    def test_failure_not_overwritten_by_earlier_submission(self):
        item = record()
        segment = self.store.prepare(item)
        tag = item["destinations"][0]["tag"]
        self.store.result(segment, item["id"], tag, const.FAILED, "failure")
        self.store.result(segment, item["id"], tag, const.SUBMITTED)
        text = self.text()
        self.assertIn(const.FAILED, text)
        self.assertIn("failure", text)

    def test_protection_persists_and_per_destination(self):
        now = time.time()
        a = record(now)
        self.store.prepare(a, now)
        self.store.close()
        self.store = LogStore(self.path, 0, 256)
        self.store.start()
        b = record(now + 10, targets=("notify.phone", "notify.other"))
        self.store.prepare(b, now + 10)
        self.assertEqual([d["status"] for d in b["destinations"]], [const.DUPLICATE, const.PENDING])
        c = record(now + 20)
        self.store.prepare(c, now + 20)
        self.assertEqual(c["destinations"][0]["status"], const.RUNAWAY)
        self.assertIn(const.INTERRUPTED, self.text())

    def test_simultaneous_reservations(self):
        now = time.time()
        items = [record(now) for _ in range(12)]
        with ThreadPoolExecutor(max_workers=6) as workers:
            list(workers.map(lambda item: self.store.prepare(item, now), items))
        outcomes = [item["destinations"][0]["status"] for item in items]
        self.assertEqual(outcomes.count(const.PENDING), 1)
        self.assertEqual(outcomes.count(const.DUPLICATE), 1)
        self.assertEqual(outcomes.count(const.RUNAWAY), 10)
        snapshot = self.text()
        for item in items:
            self.assertIn(item["id"], snapshot)

    def test_download_does_not_clean_and_is_consistent(self):
        now = time.time()
        first = record(now - 7200)
        self.store.prepare(first, now - 7200)
        # Change in-memory setting only to simulate time passing before cleanup.
        self.store.retention = 1
        snapshot = self.store.snapshot()
        self.assertIn(first["id"], snapshot.read().decode())
        new = record(now, title="New notification")
        self.store.prepare(new, now)
        self.assertNotIn(first["id"], self.text())
        self.assertIn(new["id"], self.text())
        snapshot.seek(0)
        self.assertIn(first["id"], snapshot.read().decode())
        snapshot.close()

    def test_rotation_removes_oldest_segments(self):
        self.store.max_bytes = 260_000  # Small test-only cap.
        first = record(title="First", message="a" * 100_000)
        self.store.prepare(first)
        for i in range(6):
            latest = record(title=f"Latest {i}", message="b" * 100_000)
            self.store.prepare(latest)
        retained = self.text()
        self.assertNotIn(first["id"], retained)
        self.assertIn(latest["id"], retained)
        self.assertLessEqual(sum(p.stat().st_size for p in self.store._segments()), self.store.max_bytes)

    def test_clear_preserves_protection_and_removal_deletes_all(self):
        now = time.time()
        self.store.prepare(record(now), now)
        self.store.clear()
        second = record(now + 1)
        self.store.prepare(second, now + 1)
        self.assertEqual(second["destinations"][0]["status"], const.DUPLICATE)
        self.store.close()
        self.store.remove(self.path)
        self.assertFalse(self.path.exists())

    def test_storage_failure_uses_in_memory_protection(self):
        now = time.time()
        with patch.object(self.store, "_ready", side_effect=OSError("disk unavailable")):
            with self.assertLogs(level="ERROR"):
                a = record(now)
                self.assertIsNone(self.store.prepare(a, now))
                self.assertEqual(a["destinations"][0]["status"], const.PENDING)
                self.assertTrue(a["destinations"][0]["tag"].startswith("snh:unlogged:"))
                b = record(now + 1)
                self.store.prepare(b, now + 1)
                self.assertEqual(b["destinations"][0]["status"], const.DUPLICATE)


if __name__ == "__main__":
    unittest.main()
