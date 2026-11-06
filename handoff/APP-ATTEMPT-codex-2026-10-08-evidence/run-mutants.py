#!/usr/bin/env python3
"""Verify proposal guards on a green core baseline using temporary Go overlays.

Run from the repository root with --output naming a new directory. Sources are
never edited. A compilation error, unrelated failure, changed source or host
suspension is not a mutant kill. Mutex-backed fixtures are port contract tests,
not PostgreSQL/lease-clock or Kubernetes evidence.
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


SOURCE = "internal/aprime/application/attempts.go"
CLOSED = "TestClosedOperationCannotStartOrRetryAnAttempt"
FOREIGN = "TestForeignSnapshotNeverReachesCommit"
INTENT = "TestPlanMustMatchEveryAcceptedIntentField"
SUCCESS = "TestActiveOperationCommitsOnlyAnUnreservedProposal"
RETRY = "TestActiveOperationRetainsEffectRetryRestrictions"
ERRORS = "TestPortErrorsAndCancellationNeverExposeAProposal"

# One exact replacement, named test, and semantic failure diagnostic per mutant.
MUTANTS = [
    ("ignore-closed-operation", "snapshot.Operation.State != OperationActive", "false",
     CLOSED, "closed operation admitted new work"),
    ("ignore-cancel-request", " || snapshot.Operation.CancelRequested", "",
     CLOSED, "pending cancellation/supersession admitted work"),
    ("ignore-supersession", " || snapshot.Operation.Superseded", "",
     CLOSED, "pending cancellation/supersession admitted work"),
    ("ignore-scope-claim-key", "snapshot.Key != key || ", "",
     FOREIGN, "foreign snapshot admitted work"),
    ("ignore-operation-link", "snapshot.Operation.ID != key.Identity.OperationID ||", "false ||",
     FOREIGN, "foreign snapshot admitted work"),
    ("ignore-effect-link", "snapshot.Effect.Identity() != key.Identity", "false",
     FOREIGN + "/coherent-foreign-effect", "foreign snapshot admitted work"),
    ("ignore-pinned-store", "if key.Store != s.expected {", "if false {",
     "TestInvalidConfigurationAndRequestsDoNotTouchStore", "invalid request touched store"),
    ("ignore-plan-link", "if err := snapshot.Plan.MatchesEffect(snapshot.Effect); err != nil {", "if false {",
     FOREIGN + "/foreign-plan", "foreign snapshot admitted work"),
    ("ignore-placement-target",
     "snapshot.Placement != (Placement{ClusterIdentity: targetFields.ClusterIdentity,\n\t\tNamespace: targetFields.Namespace, Deployment: targetFields.Name})",
     "targetFields.Name == \"\"", FOREIGN, "foreign snapshot admitted work"),
    ("lose-operation-version", "ExpectedOperationVersion: snapshot.Operation.Version", "ExpectedOperationVersion: 0",
     SUCCESS, "application: attempt commit conflict"),
    ("lose-effect-version", "ExpectedEffectVersion: snapshot.Effect.Version()", "ExpectedEffectVersion: 0",
     RETRY, "eligible retry refused"),
    ("skip-conditional-commit", "if err := s.store.CommitAttempt(ctx, commit); err != nil {", "if err := skipCommit(commit); err != nil {",
     SUCCESS, "proposal was not committed exactly once"),
    ("ignore-commit-error",
     'return effect.Effect{}, fmt.Errorf("commit attempt: %w", err)', "return next, nil",
     ERRORS, "error hidden or automatically retried"),
    ("bypass-effect-retry",
     "next, err := snapshot.Effect.BeginAttempt(id)",
     "fresh, _ := effect.New(key.Identity)\n\tnext, err := fresh.BeginAttempt(id)",
     RETRY + "/unknown", "active operation bypassed effect retry gate"),
]

for field in ["Target", "IntentRef", "IntentRevision", "PrincipalRef", "ClientRequestID",
              "Transport", "OwnerRef", "ArtifactAuthorizationRef", "DesiredStateRef"]:
    MUTANTS.append(("ignore-intent-" + field,
                    "if snapshot.Operation.Intent != acceptedIntent(metadata) {",
                    "expectedIntent := acceptedIntent(metadata)\n"
                    f"\texpectedIntent.{field} = snapshot.Operation.Intent.{field}\n"
                    "\tif snapshot.Operation.Intent != expectedIntent {",
                    INTENT, "foreign accepted context admitted work"))


def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((root / "internal/aprime").rglob("*.go"))}


def run(root, out, name, args, env):
    wall, mono = time.time(), time.monotonic()
    result = subprocess.run(args, cwd=root, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, timeout=180)
    elapsed, wall_elapsed = time.monotonic() - mono, time.time() - wall
    (out / (name + ".txt")).write_text(result.stdout)
    record = {"command": args, "exit_code": result.returncode,
              "started_at": datetime.datetime.fromtimestamp(wall, datetime.timezone.utc).isoformat(),
              "monotonic_seconds": elapsed, "wall_seconds": wall_elapsed,
              "host_suspended": abs(wall_elapsed - elapsed) > 60}
    return record, result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path.cwd()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = hashes(root)
    env = dict(os.environ, GOCACHE=os.environ.get("GOCACHE", "/tmp/diplom-resume-go-cache"))
    report = {"sources_before": before, "go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "baseline": None, "mutants": [], "accepted": False}
    try:
        baseline, _ = run(root, out, "baseline-race",
                          ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "./internal/aprime/..."], env)
        report["baseline"] = baseline
        if baseline["exit_code"] != 0 or baseline["host_suspended"]:
            raise RuntimeError("baseline is not green, uninterrupted evidence")
        original = (root / SOURCE).read_text()
        for name, needle, replacement, test, diagnostic in MUTANTS:
            if original.count(needle) != 1:
                raise RuntimeError("mutation anchor is not unique: " + name)
            mutated = original.replace(needle, replacement, 1)
            if name == "skip-conditional-commit":
                mutated += "\nfunc skipCommit(AttemptCommit) error { return nil }\n"
            if name == "ignore-plan-link":
                # Keep the original error branch well typed; the guard alone is removed.
                mutated = mutated.replace('fmt.Errorf("stored plan: %w", err)', 'fmt.Errorf("stored plan: %w", ErrSnapshot)')
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=SOURCE, tofile=SOURCE + " (overlay)")))
            with tempfile.TemporaryDirectory(prefix="aprime-attempt-overlay-") as temporary:
                folder = Path(temporary)
                altered = folder / "attempts.go"
                altered.write_text(mutated)
                overlay = folder / "overlay.json"
                overlay.write_text(json.dumps({"Replace": {str(root / SOURCE): str(altered)}}))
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
    print(f"{len(report['mutants'])} mutants killed on unchanged green sources", flush=True)


if __name__ == "__main__":
    main()
