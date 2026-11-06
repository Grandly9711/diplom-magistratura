#!/usr/bin/env python3
"""Check query-recovery oracles using temporary Go overlays, never source edits."""

import argparse
import datetime
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time


TOP = "TestReferenceModelSatisfiesQueryRecoveryContract"
QUERY = "internal/aprime/application/queries.go"
CLIENT = "conformance/attemptstore/commit_recovery_test.go"
MODEL = "conformance/attemptstore/suite_test.go"
BEFORE = "ambiguous-proposal/before_commit/transport/first"
LOST = "ambiguous-proposal/response_lost/transport/first"
LOAD_ERROR = 'return AttemptReadResult{}, fmt.Errorf("read attempt: %w", err)'
VALIDATE = "if err := validateAttemptSnapshot(key, snapshot); err != nil {\n\t\treturn AttemptReadResult{}, err\n\t}"
MODEL_RETURN = "if record.Key != key {\n\t\treturn app.AttemptSnapshot{}, app.ErrSnapshot\n\t}\n\treturn record, nil"
MUTANTS = [
    ("failed-read-is-retried", QUERY,
     [(LOAD_ERROR, "_, _ = s.reader.LoadAttempt(ctx, key)\n\t\t" + LOAD_ERROR)],
     BEFORE, "query retried or wrote through the runtime port"),
    ("failed-read-exposes-result", QUERY,
     [(LOAD_ERROR, LOAD_ERROR.replace("AttemptReadResult{}", "AttemptReadResult{AttemptID: id}"))],
     BEFORE, "query failure exposed a usable result"),
    ("failed-read-loses-error-identity", QUERY,
     [(LOAD_ERROR, LOAD_ERROR.replace("%w", "%s"))],
     BEFORE, "query converted a failed read into presence/absence"),
    ("missing-id-drops-context", QUERY,
     [("AttemptReadResult{Snapshot: snapshot, AttemptID: id, Presence: AttemptNotRecorded}",
       "AttemptReadResult{AttemptID: id, Presence: AttemptNotRecorded}")],
     BEFORE, "query lost stored presence/history/context"),
    ("recorded-id-is-reported-missing", QUERY,
     [("result.Presence, result.Attempt = AttemptRecorded, recorded",
       "result.Presence, result.Attempt = AttemptNotRecorded, recorded")],
     LOST, "query lost stored presence/history/context"),
    ("query-requires-active-operation", QUERY,
     [(VALIDATE, VALIDATE + "\n\tif snapshot.Operation.State != OperationActive { return AttemptReadResult{}, ErrOperationInactive }")],
     "closed-work/completed", "query refused inspectable records"),
    ("query-erases-unknown-marker", QUERY,
     [("result.Presence, result.Attempt = AttemptRecorded, recorded",
       "result.Presence, result.Attempt = AttemptRecorded, recorded\n\t\t\tresult.Attempt.Dispatch = effect.NotCommitted")],
     "closed-work/completed", "query lost stored presence/history/context"),
    ("query-skips-snapshot-validation", QUERY,
     [(VALIDATE, "// Mutation: expose unchecked store metadata.")],
     "inconsistent-context", "query exposed inconsistent accepted context"),
    ("reopen-resets-records", CLIENT,
     [("return &recoveryClient{AttemptStore: backing, faults: faults}, nil",
       "return &recoveryClient{AttemptStore: modelFixture(t, records).Store, faults: faults}, nil")],
     LOST, "query lost stored presence/history/context"),
    ("runtime-read-ignores-injected-error", CLIENT,
     [("if failure != nil {\n\t\treturn app.AttemptSnapshot{}, failure\n\t}",
       "if failure != nil {\n\t\treturn s.AttemptStore.LoadAttempt(ctx, key)\n\t}")],
     BEFORE, "query converted a failed read into presence/absence"),
    ("runtime-read-requires-active-operation", MODEL,
     [(MODEL_RETURN, MODEL_RETURN.replace("return record, nil",
       "if record.Operation.State != app.OperationActive { return app.AttemptSnapshot{}, app.ErrOperationInactive }; return record, nil"))],
     "closed-work/completed", "query refused inspectable records"),
    ("runtime-read-hides-lifecycle-change", MODEL,
     [(MODEL_RETURN, MODEL_RETURN.replace("return record, nil",
       "if record.Operation.State != app.OperationActive { record.Operation.State = app.OperationActive; record.Operation.Version-- }; return record, nil"))],
     "closed-work/completed", "query lost stored presence/history/context"),
]


def hashes(root):
    paths = sorted((root / "internal/aprime").rglob("*.go")) + sorted((root / "conformance/attemptstore").glob("*.go"))
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def run(root, out, name, command):
    wall, mono = time.time(), time.monotonic()
    result = subprocess.run(command, cwd=root, env=dict(os.environ, GOCACHE="/tmp/diplom-go-cache"),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180)
    elapsed, wall_elapsed = time.monotonic() - mono, time.time() - wall
    (out / (name + ".txt")).write_text(result.stdout)
    return {"command": command, "exit_code": result.returncode,
            "started_at": datetime.datetime.fromtimestamp(wall, datetime.timezone.utc).isoformat(),
            "monotonic_seconds": elapsed, "wall_seconds": wall_elapsed,
            "host_suspended": abs(wall_elapsed - elapsed) > 60}, result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root, out = Path.cwd(), Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = hashes(root)
    report = {"go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "sources_before": before, "mutants": [], "accepted": False}
    try:
        baseline, output = run(root, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
            "-run=^" + TOP + "$", "./conformance/attemptstore"])
        report["baseline"] = baseline
        if baseline["exit_code"] != 0 or baseline["host_suspended"] or "--- PASS: " + TOP + " " not in output:
            raise RuntimeError("baseline is not green uninterrupted evidence")
        for name, source, edits, case, diagnostic in MUTANTS:
            original = (root / source).read_text()
            mutated = original
            for needle, replacement in edits:
                if mutated.count(needle) != 1:
                    raise RuntimeError("mutation anchor is not unique: " + name)
                mutated = mutated.replace(needle, replacement, 1)
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=source, tofile=source + " (overlay)")))
            with tempfile.TemporaryDirectory(prefix="aprime-query-recovery-") as temporary:
                folder = Path(temporary)
                altered, overlay = folder / Path(source).name, folder / "overlay.json"
                altered.write_text(mutated)
                overlay.write_text(json.dumps({"Replace": {str(root / source): str(altered)}}))
                test = TOP + "/" + case
                pattern = "/".join("^" + re.escape(part) + "$" for part in test.split("/"))
                record, output = run(root, out, name, ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                    "-overlay=" + str(overlay), "-run=" + pattern, "./conformance/attemptstore"])
                record.update(name=name, source=source, named_test=test, diagnostic=diagnostic,
                              killed=record["exit_code"] == 1 and not record["host_suspended"]
                              and "[build failed]" not in output and "WARNING: DATA RACE" not in output
                              and "--- FAIL: " + test + " " in output and diagnostic in output)
                report["mutants"].append(record)
                if not record["killed"]:
                    raise RuntimeError("mutant did not fail for its named semantic reason: " + name)
                print(name + ": expected query failure", flush=True)
        if hashes(root) != before:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report["sources_after"] = hashes(root)
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print(f"{len(report['mutants'])} broken query variants rejected; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
