#!/usr/bin/env python3
"""Check read-only recovery invariants with temporary Go source overlays.

Run from the repository root with a new --output directory. Only a named test
failure with its semantic diagnostic counts as a kill; compilation errors,
data races, source changes and detected host suspension do not. This exercises
in-memory port fixtures, not SQL durability, authenticated reads or live I/O.
"""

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


QUERY = "internal/aprime/application/queries.go"
SHARED = "internal/aprime/application/attempts.go"
FOREIGN = "TestAttemptQueryRejectsForeignSnapshots"
INTENT = "TestAttemptQueryMatchesAcceptedContext"
CLOSED = "TestAttemptQueryReadsClosedOperationsAndHistoricalIDs"
INVALID = "TestAttemptQueryInvalidRequestsDoNotLoad"
ERRORS = "TestAttemptQueryErrorsNeverBecomeAbsence"
EXACT = "TestAttemptQueryForwardsTheExactKeyAndContext"
RECOVERY = "TestAttemptQueryRecoversTheStoredProposalWithoutWriting"

# Each mutation has one or more unique anchors in one file, plus a named oracle.
MUTANTS = [
    ("skip-loaded-validation", QUERY,
     [("if err := validateAttemptSnapshot(key, snapshot); err != nil {", "if false {")],
     FOREIGN, "query exposed foreign snapshot"),
    ("ignore-loaded-store-binding", SHARED,
     [("if snapshot.Key.Store != key.Store {", "if false {"),
      ("if snapshot.Key != key ||", "loadedKey := snapshot.Key\n\tloadedKey.Store = key.Store\n\tif loadedKey != key ||")],
     FOREIGN + "/store-uuid", "query exposed foreign snapshot"),
    ("ignore-scope-claim-key", SHARED,
     [("snapshot.Key != key || ", "")], FOREIGN, "query exposed foreign snapshot"),
    ("ignore-operation-link", SHARED,
     [("snapshot.Operation.ID != key.Identity.OperationID ||", "false ||")],
     FOREIGN + "/operation-link", "query exposed foreign snapshot"),
    ("ignore-operation-version", SHARED,
     [("snapshot.Operation.Version < 0 ||", "false ||")],
     FOREIGN + "/negative-version", "query exposed foreign snapshot"),
    ("ignore-effect-link", SHARED,
     [("snapshot.Effect.Identity() != key.Identity", "false")],
     FOREIGN + "/coherent-foreign-effect", "query exposed foreign snapshot"),
    ("ignore-plan-link", SHARED,
     [("if err := snapshot.Plan.MatchesEffect(snapshot.Effect); err != nil {", "if false {"),
      ('fmt.Errorf("stored plan: %w", err)', 'fmt.Errorf("stored plan: %w", ErrSnapshot)')],
     FOREIGN + "/plan-link", "query exposed foreign snapshot"),
    ("ignore-placement-target", SHARED,
     [("snapshot.Placement != (Placement{ClusterIdentity: targetFields.ClusterIdentity,\n\t\tNamespace: targetFields.Namespace, Deployment: targetFields.Name})",
       'targetFields.Name == ""')], FOREIGN, "query exposed foreign snapshot"),
    ("ignore-pinned-store", QUERY, [("if key.Store != s.expected {", "if false {")],
     INVALID, "invalid query request touched reader"),
    ("ignore-request-validity", QUERY, [("if !key.valid() || !reference(id) {", "if false {")],
     INVALID, "query accepted malformed attempt ID"),
    ("gate-closed-read", QUERY,
     [("result := AttemptReadResult{", "if snapshot.Operation.State != OperationActive || snapshot.Operation.CancelRequested || snapshot.Operation.Superseded {\n\t\treturn AttemptReadResult{}, ErrOperationInactive\n\t}\n\tresult := AttemptReadResult{")],
     CLOSED, "query hid closed operation or substituted latest attempt"),
    ("substitute-other-id", QUERY, [("if recorded.ID == id {", "if recorded.ID != id {")],
     CLOSED, "query hid closed operation or substituted latest attempt"),
    ("classify-missing-as-recorded", QUERY,
     [("Presence: AttemptNotRecorded}", "Presence: AttemptRecorded}")],
     RECOVERY + "/unapplied", "query did not report actual scoped commit outcome"),
    ("erase-dispatch-marker", QUERY,
     [("return result, nil", "if result.Presence == AttemptRecorded {\n\t\tresult.Attempt.Dispatch = effect.NotCommitted\n\t}\n\treturn result, nil")],
     "TestAttemptQueryMissingIDDoesNotEraseUnknownHistory", "query lost the existing UNKNOWN marker"),
    ("drop-full-snapshot", QUERY, [("Snapshot: snapshot, AttemptID:", "Snapshot: AttemptSnapshot{}, AttemptID:")],
     RECOVERY, "query did not report actual scoped commit outcome"),
    ("load-error-as-absence", QUERY,
     [('return AttemptReadResult{}, fmt.Errorf("read attempt: %w", err)',
       '_ = fmt.Sprint(err)\n\t\treturn AttemptReadResult{AttemptID: id, Presence: AttemptNotRecorded}, nil')],
     ERRORS + "/load", "query error became absence or automatically retried"),
    ("expose-rejected-snapshot", QUERY,
     [("if err := validateAttemptSnapshot(key, snapshot); err != nil {\n\t\treturn AttemptReadResult{}, err",
       "if err := validateAttemptSnapshot(key, snapshot); err != nil {\n\t\treturn AttemptReadResult{Snapshot: snapshot}, err")],
     FOREIGN, "query error exposed a usable observation"),
    ("ignore-pre-load-cancel", QUERY,
     [("if err := ctx.Err(); err != nil {\n\t\treturn AttemptReadResult{}, err\n\t}\n\tif key.Store",
       "if key.Store")], ERRORS + "/cancel-before-load", "query error became absence or automatically retried"),
    ("ignore-post-load-cancel", QUERY,
     [("if err := ctx.Err(); err != nil {\n\t\treturn AttemptReadResult{}, err\n\t}\n\tif err := validateAttemptSnapshot",
       "if err := validateAttemptSnapshot")],
     ERRORS + "/cancel-after-load", "query error became absence or automatically retried"),
    ("drop-reader-context", QUERY,
     [("s.reader.LoadAttempt(ctx, key)", "s.reader.LoadAttempt(context.Background(), key)")],
     EXACT, "query changed the read scope or cancellation context"),
    ("drop-reader-key", QUERY,
     [("s.reader.LoadAttempt(ctx, key)", "s.reader.LoadAttempt(ctx, AttemptKey{})")],
     EXACT, "query changed the read scope or cancellation context"),
    ("repeat-read", QUERY,
     [("result := AttemptReadResult{", "_, _ = s.reader.LoadAttempt(ctx, key)\n\tresult := AttemptReadResult{")],
     EXACT, "query did not perform one exact scoped read"),
]

for field in ["Target", "IntentRef", "IntentRevision", "PrincipalRef", "ClientRequestID",
              "Transport", "OwnerRef", "ArtifactAuthorizationRef", "DesiredStateRef"]:
    MUTANTS.append(("ignore-intent-" + field, SHARED,
                    [("if snapshot.Operation.Intent != acceptedIntent(metadata) {",
                      "expectedIntent := acceptedIntent(metadata)\n"
                      f"\texpectedIntent.{field} = snapshot.Operation.Intent.{field}\n"
                      "\tif snapshot.Operation.Intent != expectedIntent {")],
                    INTENT, "query exposed mismatched accepted context"))


def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for prefix in ["internal/aprime", "conformance/attemptstore"]
            for p in sorted((root / prefix).rglob("*.go"))}


def run(root, out, name, command, env):
    wall, mono = time.time(), time.monotonic()
    result = subprocess.run(command, cwd=root, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, timeout=180)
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
    env = dict(os.environ, GOCACHE=os.environ.get("GOCACHE", "/tmp/diplom-go-cache"))
    report = {"sources_before": before, "go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "baseline": None, "mutants": [], "accepted": False}
    try:
        baseline, _ = run(root, out, "baseline-query-race",
                          ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                           "-run=^TestAttemptQuery", "./internal/aprime/application"], env)
        report["baseline"] = baseline
        if baseline["exit_code"] != 0 or baseline["host_suspended"]:
            raise RuntimeError("baseline is not green, uninterrupted evidence")
        for name, source, replacements, test, diagnostic in MUTANTS:
            original = (root / source).read_text()
            mutated = original
            for needle, replacement in replacements:
                if mutated.count(needle) != 1:
                    raise RuntimeError("mutation anchor is not unique: " + name)
                mutated = mutated.replace(needle, replacement, 1)
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=source, tofile=source + " (overlay)")))
            with tempfile.TemporaryDirectory(prefix="aprime-query-overlay-") as temporary:
                folder = Path(temporary)
                altered = folder / Path(source).name
                altered.write_text(mutated)
                overlay = folder / "overlay.json"
                overlay.write_text(json.dumps({"Replace": {str(root / source): str(altered)}}))
                command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "-overlay=" + str(overlay),
                           "-run=^" + test + "$", "./internal/aprime/application"]
                record, output = run(root, out, name, command, env)
                top_test = test.split("/")[0]
                record.update(name=name, named_test=test, diagnostic=diagnostic,
                              killed=record["exit_code"] == 1 and not record["host_suspended"]
                              and "[build failed]" not in output and "WARNING: DATA RACE" not in output
                              and re.search(r"--- FAIL: " + re.escape(top_test) + r"[ (]", output) is not None
                              and diagnostic in output)
                report["mutants"].append(record)
                if not record["killed"]:
                    raise RuntimeError("mutant did not fail for its expected semantic reason: " + name)
                print(name + ": expected test failure", flush=True)
        report["sources_after"] = hashes(root)
        if before != report["sources_after"]:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report.setdefault("sources_after", hashes(root))
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print(f"{len(report['mutants'])} query mutants killed on unchanged green sources", flush=True)


if __name__ == "__main__":
    main()
