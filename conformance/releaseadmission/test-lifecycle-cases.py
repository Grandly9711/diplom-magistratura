"""Check the local runner's supported scenarios and the evidence reported for both v2 replicas."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
RUNNER = HERE / "check-lifecycle-finalizer.py"
runner = runpy.run_path(str(RUNNER))
CASES = set(runner["CASES"])
ARCHIVED = set(runner["ARCHIVED_REPLICA_CASES"])
evidence = runpy.run_path(str(HERE / "check-lifecycle-evidence.py"))
CHECKED = set(evidence["STAGES"]) & set(evidence["PROCESSES"])


def cli(*args):
    # A CLI argument check must finish before looking for any container tools.
    return subprocess.run([sys.executable, "-I", "-B", RUNNER, *args], capture_output=True,
                          text=True, env={**os.environ, "PATH": ""}, timeout=10)


class LifecycleCases(unittest.TestCase):
    """Check selection of the supported Retain lifecycle scenarios, including the
    command's advertised cases and refusal of an unverified case before an output
    directory is created.
    """
    def test_help_lists_checked_scenarios(self):
        help_text = cli("--help")
        self.assertEqual(help_text.returncode, 0, help_text.stderr)
        self.assertLessEqual(CHECKED, CASES)
        for name in CHECKED:
            self.assertIn(name, help_text.stdout)
        for name in (CASES - CHECKED) | ARCHIVED:
            self.assertNotIn(name, help_text.stdout)

    def test_unverified_case_stops_before_output_creation(self):
        scratch = HERE.parents[1] / "tmp"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            for name in sorted((CASES - CHECKED) | ARCHIVED):
                with self.subTest(name=name):
                    out = Path(tmp) / name
                    result = cli("--case", name, "--output", out)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("NOT_RUN", result.stderr)
                    self.assertIn(name, result.stderr)
                    if name in ARCHIVED:
                        self.assertIn("archived source and schema", result.stderr)
                    self.assertFalse(out.exists())


class ReplicaEvidence(unittest.TestCase):
    """Validate replica evidence by matching receipts with completed reads and the
    primary database.

    Contradictory phase records must prevent the experiment from claiming a confirmed
    lifecycle step.
    """
    packet = HERE / "testdata/retain-sessions-2026-11-27.zip"

    def test_retry_requires_an_older_observation(self):
        versions = evidence["retry_versions"]
        valid = dict(Action="retry", ObservationVersion=1, PhaseVersion=3)
        self.assertEqual(versions(valid), (1, 3))
        for change in (dict(ObservationVersion=3), dict(PhaseVersion=0), dict(ObservationVersion=True),
                       dict(ObservationVersion=None), dict(PhaseVersion="3"), dict(Action="released")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "invalid versions"):
                versions(valid | change)

    def test_receipts_link_to_completed_reads_and_primary(self):
        with zipfile.ZipFile(self.packet) as z:
            for folder in zipfile.Path(z, "captures/").iterdir():
                with self.subTest(capture=folder.name):
                    result = evidence["verify"](folder, require_sessions=True)
                    events = {e["auditID"]: e for e in evidence["lines"](folder / "audit.jsonl")}
                    for phase, expected in (("pinned", "active"), ("released", "cancelled")):
                        sample = result["phase_evidence"][phase]
                        self.assertEqual(sample["operation"], expected)
                        reads = sample["get_audit_ids"]
                        if phase == "pinned":
                            self.assertEqual(set(reads), {"first", "second"})
                        else:
                            self.assertIn("restarted", reads)
                        for audit_id in reads.values():
                            event = events[audit_id]
                            meta = event["responseObject"]["metadata"]
                            self.assertEqual((event["verb"], event["responseStatus"]["code"], meta["uid"],
                                              meta["resourceVersion"], meta["finalizers"]),
                                             ("get", 200, result["uid"], sample["resource_version"], sample["finalizers"]))

    def test_contradictory_phase_evidence(self):
        timing = runpy.run_path(str(HERE / "test-retain-times.py"))
        controls = runpy.run_path(str(HERE / "test-lifecycle-evidence.py"))
        for name, change, diagnostic in (("primary.jsonl", controls["cancel_at_pin"], "at pin"),
                                         ("second.jsonl", controls["release_before_pin"], "out-of-order")):
            with self.subTest(file=name):
                def edit(files, _reference):
                    rows = [json.loads(line) for line in files[name].splitlines()]
                    files[name] = b"".join(json.dumps(row).encode() + b"\n" for row in change(rows))
                with self.assertRaisesRegex(ValueError, diagnostic):
                    timing["with_changed_files"](self.packet, edit)


if __name__ == "__main__":
    unittest.main(verbosity=2)
