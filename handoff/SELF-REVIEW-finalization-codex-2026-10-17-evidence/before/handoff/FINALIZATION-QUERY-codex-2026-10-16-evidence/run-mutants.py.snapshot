#!/usr/bin/env python3
"""Check finalization-query denial/recovery branches with temporary Go overlays.

The operator supplies a new output directory. Require a green baseline and a
named semantic failure for every variant; build/setup errors, timeouts and data
races never count as kills. Only temporary overlay files change executable
inputs; repository source hashes must remain identical. This checks application
metadata behavior, not PostgreSQL, caller authentication or cryptography.
"""

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "internal/aprime/application/finalization_queries.go"
PACKAGE = "./internal/aprime/application"
CHECK = "foreign or missing selected signature check accepted"
CONTEXT = "new current key lost historical command or actor"


def case(name, selection, diagnostic, *edits):
    return name, "^TestWitnessFinalization" + selection + "$", diagnostic, edits


MUTANTS = [
    case("foreign_check", "CheckBinding/foreign-proof", CHECK,
         ("r.CheckedVerificationRef != c.VerificationRef || ", "")),
    case("foreign_digest", "CheckBinding/foreign-digest", CHECK,
         (" || r.CheckedContentDigest != r.ContentDigest", "")),
    case("scope_not_bound", "RejectsForeignRecordAndVersions/domain", "foreign or inconsistent historical finalization accepted",
         ("c.Scope != key.Scope || ", "")),
    case("work_key_not_checked", "RequiresFullMatchingJournal/foreign-work", "incomplete journal or mismatched read context accepted",
         ("\tif err := validateAttemptSnapshot(key, snapshot.Work); err != nil {\n\t\treturn WitnessFinalizationReadResult{}, err\n\t}\n", "")),
    case("parent_not_checked", "RequiresFullMatchingJournal/foreign-parent", "incomplete journal or mismatched read context accepted",
         ("if snapshot.Gate.Key != gate {", "if false {")),
    case("pin_checked_after_read", "ConfigurationAndRequestBeforeLoad", "invalid request called finalization reader",
         ("\tif key.Store != s.expected || gate.Store != s.expected {\n\t\treturn WitnessFinalizationReadResult{}, ErrStoreIdentity\n\t}\n", "")),
    case("journal_not_replayed", "RequiresFullMatchingJournal/extra-tail", "incomplete journal or mismatched read context accepted",
         ("\treplayed, err := effect.Replay(key.Identity, snapshot.Journal, snapshot.Work.Effect.Version())\n"
          "\tif err != nil {\n\t\treturn WitnessFinalizationReadResult{}, fmt.Errorf(\"read finalization journal: %w\", err)\n\t}\n",
          "\treplayed := snapshot.Work.Effect\n")),
    case("projection_not_compared", "RequiresFullMatchingJournal/projection", "incomplete journal or mismatched read context accepted",
         ("if !slices.Equal(replayed.Attempts(), snapshot.Work.Effect.Attempts()) {", "if false {")),
    case("predecessor_state_not_checked", "RejectsForeignRecordAndVersions/wrong-predecessor", "foreign or inconsistent historical finalization accepted",
         (" || previous.State != c.ExpectedAttemptState", "")),
    case("terminal_without_record", "RejectsPartialAtomicRecord/missing-record", "partial terminal state/journal/proof accepted",
         ("if result.Attempt.State == attempt.Succeeded || result.Attempt.State == attempt.ReconciledAbsent {", "if false {")),
    case("actor_rewritten", "ReadsClosedWorkWithNewCurrentKey/closed", CONTEXT,
         ("\tsnapshot.Journal = slices.Clone(snapshot.Journal)\n",
          "\tsnapshot.Record.WorkerID, snapshot.Record.Epoch = key.WorkerID, key.Epoch\n\tsnapshot.Journal = slices.Clone(snapshot.Journal)\n")),
    case("current_operation_cas_required", "ReadsClosedWorkWithNewCurrentKey/closed", CONTEXT,
         ("c.ExpectedOperationVersion > snapshot.Work.Operation.Version", "c.ExpectedOperationVersion != snapshot.Work.Operation.Version")),
    case("closed_gate_hides_history", "ReadsClosedWorkWithNewCurrentKey/closed", CONTEXT,
         ("\tsnapshot.Journal = slices.Clone(snapshot.Journal)\n",
          "\tif snapshot.Gate.Stage != GateOpen { return WitnessFinalizationReadResult{}, ErrSnapshot }\n\tsnapshot.Journal = slices.Clone(snapshot.Journal)\n")),
    case("error_leaks_snapshot", "ErrorsHaveZeroResultAndNoRetry/port-error", "read error exposed finalization metadata",
         ("return WitnessFinalizationReadResult{}, fmt.Errorf(\"read witness finalization: %w\", err)",
          "return WitnessFinalizationReadResult{Snapshot: snapshot}, fmt.Errorf(\"read witness finalization: %w\", err)")),
    case("cancelled_read_exposed", "ErrorsHaveZeroResultAndNoRetry/cancel-after", "read error changed into success or automatically retried",
         ("\tif err := ctx.Err(); err != nil {\n\t\treturn WitnessFinalizationReadResult{}, err\n\t}\n\tif err := validateAttemptSnapshot",
          "\tif err := validateAttemptSnapshot"),
         ("\tif err := ctx.Err(); err != nil {\n\t\treturn WitnessFinalizationReadResult{}, err\n\t}\n\treturn result, nil",
          "\treturn result, nil")),
    case("journal_alias", "ReadsAfreshWithDetachedJournal", "caller changed backing finalization/history through read result",
         ("snapshot.Journal = slices.Clone(snapshot.Journal)", "snapshot.Journal = snapshot.Journal")),
]


def sources():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [ROOT / "go.mod", Path(__file__).resolve(), *sorted((ROOT / "internal/aprime").rglob("*.go"))]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = sources()
    report = {"accepted": False, "sources_before": before, "mutants": []}
    environment = dict(os.environ, GOCACHE="/tmp/diplom-go-cache")
    wall, mono = time.time(), time.monotonic()
    try:
        baseline_command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", PACKAGE]
        baseline = subprocess.run(baseline_command, cwd=ROOT, env=environment, capture_output=True, text=True, timeout=120)
        (out / "baseline.log").write_text(baseline.stdout + baseline.stderr)
        report["baseline"] = {"command": baseline_command, "exit_code": baseline.returncode}
        assert baseline.returncode == 0, "baseline not green"
        source = SOURCE.read_text()
        with tempfile.TemporaryDirectory(prefix="aprime-finalization-overlays-") as temporary:
            temporary = Path(temporary)
            for name, selection, diagnostic, edits in MUTANTS:
                changed = source
                for needle, replacement in edits:
                    assert changed.count(needle) == 1, "ambiguous anchor: " + name
                    changed = changed.replace(needle, replacement)
                variant = temporary / (name + ".go")
                variant.write_text(changed)
                overlay = temporary / (name + ".json")
                overlay.write_text(json.dumps({"Replace": {str(SOURCE): str(variant)}}))
                command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "-overlay", str(overlay), "-run", selection, PACKAGE]
                result = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, text=True, timeout=120)
                output = result.stdout + result.stderr
                (out / (name + ".log")).write_text(output)
                (out / (name + ".diff")).write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile=str(SOURCE.relative_to(ROOT)), tofile=name + ".go")))
                killed = result.returncode == 1 and diagnostic in output and "--- FAIL: TestWitnessFinalization" in output
                killed = killed and not any(text in output for text in ["[build failed]", "WARNING: DATA RACE", "panic:", "test timed out"])
                report["mutants"].append({"name": name, "command": command, "diagnostic": diagnostic, "exit_code": result.returncode, "killed": killed})
                print(name + (": expected failure" if killed else ": NOT KILLED"), flush=True)
                assert killed, "surviving or wrong-reason variant: " + name
        report["accepted"] = True
    except Exception as exc:
        report["failure"] = str(exc)
    finally:
        report["sources_after"] = sources()
        report["sources_unchanged"] = before == report["sources_after"]
        report["wall_seconds"], report["monotonic_seconds"] = time.time() - wall, time.monotonic() - mono
        report["host_suspended"] = abs(report["wall_seconds"] - report["monotonic_seconds"]) > 60
        report["accepted"] = report["accepted"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(0 if report["accepted"] else 1)


if __name__ == "__main__":
    main()
