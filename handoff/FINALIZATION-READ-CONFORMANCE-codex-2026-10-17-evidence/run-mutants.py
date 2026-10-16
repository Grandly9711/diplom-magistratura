#!/usr/bin/env python3
"""Exercise finalization-read fixture contracts with temporary Go overlays.

Only the test model changes; this validates suite sensitivity, not a SQL adapter,
credentials, clock or durable COMMIT. Named semantic failures are mandatory;
build/setup errors, panics, races, skips and timeouts never count as kills.
The output directory must be new. Repository Go/SQL files are never edited.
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
SOURCE = ROOT / "conformance/finalizationstore/model_test.go"
PACKAGE = "./conformance/finalizationstore"
TEST = "TestReferenceModelSatisfiesFinalizationReadContract"
REJECT = "raw rejected read exposed data or succeeded"
EXACT = "raw read lost exact historical context"
UNCHANGED = "read changed independent raw inventory, journal, record or lease"
ANCHOR = "\tsnapshot := cloneSnapshot(state.Snapshot)\n"
MUTANTS = [
    ("principal_not_checked", "ExactAuthority", REJECT,
     [(" || c.principal != key.WorkerID", "")]),
    ("epoch_not_checked", "CurrentClaim", REJECT,
     [("state.Snapshot.Work.Key != key ||", "state.Snapshot.Work.Key.WorkerID != key.WorkerID ||")]),
    ("expired_read_rejected", "CurrentClaim", EXACT,
     [(ANCHOR, "\tif !state.LeaseLive { return app.WitnessFinalizationSnapshot{}, app.ErrConflict }\n" + ANCHOR)]),
    ("lease_renewed_on_read", "CurrentClaim", UNCHANGED,
     [(ANCHOR, "\tstate.LeaseLive = true\n\tstate.LeaseExpiresAt = state.LeaseExpiresAt.Add(time.Hour)\n\tm.rows[workKey(key)] = state\n" + ANCHOR)]),
    ("closed_gate_hides_history", "ClosedWork", EXACT,
     [(ANCHOR, "\tif state.Snapshot.Gate.Stage != app.GateOpen { return app.WitnessFinalizationSnapshot{}, app.ErrConflict }\n" + ANCHOR)]),
    ("inactive_work_hides_history", "ClosedWork", EXACT,
     [(ANCHOR, "\tif state.Snapshot.Work.Operation.State != app.OperationActive { return app.WitnessFinalizationSnapshot{}, app.ErrConflict }\n" + ANCHOR)]),
    ("unknown_attempt_exposes_other_record", "ReopenOutcomes", EXACT,
     [("if snapshot.Record.Command.AttemptID != id {", "if false {")]),
    ("read_error_leaks_snapshot", "ReadErrors", REJECT,
     [("\t\tm.readErr = nil\n\t\treturn app.WitnessFinalizationSnapshot{}, err",
       "\t\tm.readErr = nil\n\t\treturn cloneSnapshot(m.rows[workKey(key)].Snapshot), err")]),
    ("read_error_suppressed", "ReadErrors", REJECT,
     [("if m.readErr != nil {", "if false && m.readErr != nil {")]),
    ("journal_not_checked", "AuthoritativeJournal", REJECT,
     [("if err != nil || !reflect.DeepEqual(replayed, state.Snapshot.Work.Effect) {",
       "if false && (err != nil || !reflect.DeepEqual(replayed, state.Snapshot.Work.Effect)) {")]),
    ("returned_journal_aliases_store", "DetachedSnapshots", UNCHANGED,
     [(ANCHOR, "\tsnapshot := state.Snapshot\n")]),
    ("historical_actor_rewritten", "CurrentClaim", EXACT,
     [(ANCHOR, ANCHOR + "\tif snapshot.Record.Command.ID != \"\" { snapshot.Record.WorkerID, snapshot.Record.Epoch = key.WorkerID, key.Epoch }\n")]),
    ("historical_operation_cas_rebased", "ClosedWork", EXACT,
     [(ANCHOR, ANCHOR + "\tsnapshot.Record.Command.ExpectedOperationVersion = snapshot.Work.Operation.Version\n")]),
    ("parent_not_checked", "ExactAuthority", REJECT,
     [(" || state.Snapshot.Gate.Key != gate", "")]),
    ("scope_ignored", "ExactAuthority", REJECT,
     [("\tstate, found := m.rows[workKey(key)]\n\tif !found || state.Snapshot.Work.Key != key ||",
       "\tstate, found := m.rows[workKey(key)]\n\tif !found { for _, candidate := range m.rows { if candidate.Snapshot.Work.Key.Identity == key.Identity { state, found = candidate, true; break } } }\n"
       "\tif !found || state.Snapshot.Work.Key.WorkerID != key.WorkerID || state.Snapshot.Work.Key.Epoch != key.Epoch ||")]),
    ("cancelled_read_accepted", "Cancellation", REJECT,
     [("\tif err := ctx.Err(); err != nil {\n\t\treturn app.WitnessFinalizationSnapshot{}, err\n\t}\n", "")]),
]


def sources():
    paths = [ROOT / "go.mod", Path(__file__).resolve(), Path(__file__).with_name("audit.py")]
    for directory in ["internal/aprime", "conformance/attemptstore", "conformance/finalizationstore"]:
        paths.extend(sorted((ROOT / directory).rglob("*.go")))
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def variant(source, edits):
    changed = source
    for needle, replacement in edits:
        assert changed.count(needle) == 1, "missing or ambiguous anchor: " + needle
        changed = changed.replace(needle, replacement)
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    environment = dict(os.environ, GOCACHE="/tmp/diplom-go-cache")
    before = sources()
    report = {"accepted": False, "sources_before": before, "mutants": [],
              "go_version": subprocess.check_output(["go", "version"], cwd=ROOT, text=True).strip()}
    wall, mono = time.time(), time.monotonic()
    source = SOURCE.read_text()

    def execute(command, filename):
        result = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, text=True, timeout=120)
        output = result.stdout + result.stderr
        (out / filename).write_text(output)
        return result.returncode, output

    def run_variant(item, temporary, prefix=""):
        name, group, diagnostic, edits = item
        changed = variant(source, edits)
        target = temporary / (name + ".go")
        target.write_text(changed)
        overlay = temporary / (name + ".json")
        overlay.write_text(json.dumps({"Replace": {str(SOURCE): str(target)}}))
        selection = "^" + TEST + "$/^" + group + "$"
        command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "-overlay", str(overlay), "-run", selection, PACKAGE]
        code, output = execute(command, prefix + name + ".log")
        diff = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True),
                    fromfile=str(SOURCE.relative_to(ROOT)), tofile=name + ".go"))
        (out / (prefix + name + ".diff")).write_text(diff)
        killed = code == 1 and diagnostic in output and ("--- FAIL: " + TEST + "/" + group) in output
        killed = killed and not any(token in output for token in ["[build failed]", "WARNING: DATA RACE", "panic:", "test timed out", "fixture setup:", "--- SKIP:"])
        return {"name": name, "group": group, "command": command, "diagnostic": diagnostic,
                "exit_code": code, "killed": killed, "changed_sha256": hashlib.sha256(changed.encode()).hexdigest()}

    try:
        with tempfile.TemporaryDirectory(prefix="aprime-final-read-overlays-") as directory:
            temporary = Path(directory)
            # A semantic RED control precedes the complete green run. Repository
            # sources remain intact; restoring the check means using no overlay.
            report["red_control"] = run_variant(MUTANTS[0], temporary, "red-")
            assert report["red_control"]["killed"], "RED control failed for a wrong reason"
            command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", PACKAGE]
            code, output = execute(command, "baseline.log")
            report["baseline"] = {"command": command, "exit_code": code}
            assert code == 0 and "--- SKIP:" not in output, "baseline is not fully green"
            for item in MUTANTS:
                checked = run_variant(item, temporary)
                report["mutants"].append(checked)
                print(checked["name"] + (": expected failure" if checked["killed"] else ": NOT KILLED"), flush=True)
                assert checked["killed"], "survived or wrong failure: " + checked["name"]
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
