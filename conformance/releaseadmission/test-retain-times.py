#!/usr/bin/env python3
"""Exercise the offline timing boundaries on private in-memory copies of a completed run."""
import copy
from datetime import timedelta
import io
import json
from pathlib import Path
import runpy
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
PACKET = HERE / "testdata/retain-times-2026-11-27.zip"
PUBLISHED = HERE.parents[1] / "docs/secureworkload-retain-times-2026-11-27.json"
STDOUT_PACKET = HERE / "testdata/retain-stdout-2026-11-27.zip"
STDOUT_PUBLISHED = HERE.parents[1] / "docs/secureworkload-retain-stdout-2026-11-27.json"
timing = runpy.run_path(str(HERE / "measure-retain-times.py"))


def with_changed_files(packet, edit):
    """Re-evaluate one private copy while preserving the original capture bytes."""
    with zipfile.ZipFile(packet) as original, zipfile.ZipFile(io.BytesIO(), "w") as modified:
        folder = next(zipfile.Path(original, "captures/").iterdir())
        reference = timing["measure"](folder)
        files = {item.name: item.read_bytes() for item in folder.iterdir()}
        edit(files, reference)
        for name, raw in files.items():
            modified.writestr("run/" + name, raw)
        return reference, timing["measure"](zipfile.Path(modified, "run/"))


def with_changed_audit(edit):
    def change(files, reference):
        events = list(map(json.loads, files["audit.jsonl"].splitlines()))
        get = next(e for e in events if e["auditID"] == reference["returning_get_audit_id"])
        edit(events, get, reference)
        files["audit.jsonl"] = b"".join(json.dumps(e).encode() + b"\n" for e in events)
    return with_changed_files(PACKET, change)


class RetainTimesTest(unittest.TestCase):
    """Check timing derived from completed lifecycle reads and recorded recovery
    samples.

    Duplicate captures, inconsistent ordering and incomplete observations must be
    rejected.
    """
    def test_published_values(self):
        result = timing["report"]([PACKET])
        self.assertEqual(result, json.loads(PUBLISHED.read_bytes()))
        self.assertEqual({k: v["count"] for k, v in result["by_case"].items()}, {"pair": 3, "failover": 2})

    def test_duplicate_capture_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "same UID and plan"):
            timing["report"]([PACKET, PACKET])

    def test_read_completed_after_recovery_sample_is_rejected(self):
        def late(_events, get, reference):
            sample_time = timing["timestamp"](reference["timestamps"]["recovered_sample"])
            get["stageTimestamp"] = (sample_time + timedelta(microseconds=1)).isoformat()
        with self.assertRaisesRegex(ValueError, "no completed returning GET"):
            with_changed_audit(late)

    def test_first_completed_read_wins_regardless_of_file_and_request_order(self):
        def another(events, get, _reference):
            other = copy.deepcopy(get)
            other["auditID"] = "00000000-0000-4000-8000-000000000001"
            other["requestReceivedTimestamp"] = (timing["timestamp"](get["requestReceivedTimestamp"]) - timedelta(microseconds=1)).isoformat()
            other["stageTimestamp"] = (timing["timestamp"](get["stageTimestamp"]) + timedelta(milliseconds=1)).isoformat()
            events.insert(0, other)
        original, measured = with_changed_audit(another)
        self.assertEqual(original, measured)


class RetainReceiptTest(unittest.TestCase):
    """Check which measured receipt intervals may be counted across the selected
    archives.

    Source identity and actual recorded timing are required for attributing the
    published values.
    """
    def test_published_receipt_intervals(self):
        actual = timing["report"]([STDOUT_PACKET])
        self.assertEqual(actual, json.loads(STDOUT_PUBLISHED.read_bytes()))
        for summary in actual["by_case"].values():
            self.assertEqual(summary["timed_restart_count"], summary["count"])

    def test_mixed_archives_count_only_measured_receipts(self):
        mixed = timing["report"]([PACKET, STDOUT_PACKET])
        self.assertEqual(mixed, timing["report"]([STDOUT_PACKET, PACKET]))
        timed = timing["report"]([STDOUT_PACKET])["by_case"]
        old = timing["report"]([PACKET])["by_case"]
        for mode, row in mixed["by_case"].items():
            self.assertEqual(row["count"], timed[mode]["count"] + old[mode]["count"])
            self.assertEqual(row["timed_restart_count"], timed[mode]["count"])
            for metric in ("restart_to_receipt", "receipt_to_sample"):
                self.assertEqual(row["observed_range_us"][metric], timed[mode]["observed_range_us"][metric])

    def test_missing_or_changed_source_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "capture profile"):
            with_changed_files(STDOUT_PACKET, lambda files, _: files.pop("restart-stdout.json"))

        def change_bytes(files, _):
            files["restarted.jsonl"] = b" " + files["restarted.jsonl"]

        with self.assertRaisesRegex(ValueError, "first-line digest"):
            with_changed_files(STDOUT_PACKET, change_bytes)

    def test_receipt_belongs_to_returning_process_and_recovery_window(self):
        for label, diagnostic in (("another PID", "PID"), ("before GET", "named GET"), ("after recovery", "recovery sample")):
            with self.subTest(change=label):
                def change(files, reference):
                    stamp = json.loads(files["restart-stdout.json"])
                    if label == "another PID":
                        stamp["pid"] = -1
                    elif label == "before GET":
                        stamp["received_at"] = reference["timestamps"]["restart_started"]
                    else:
                        recovered = timing["timestamp"](reference["timestamps"]["recovered_sample"])
                        stamp["received_at"] = (recovered + timedelta(microseconds=1)).isoformat()
                    files["restart-stdout.json"] = json.dumps(stamp).encode()
                with self.assertRaisesRegex(ValueError, diagnostic):
                    with_changed_files(STDOUT_PACKET, change)


if __name__ == "__main__":
    unittest.main()
