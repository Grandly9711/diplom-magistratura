#!/usr/bin/env python3
"""Reject broken commit-recovery behavior with temporary Go overlays.

Requires a green race baseline and a named semantic failure for every mutation.
No repository Go source is overwritten; model faults do not prove DB durability.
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


TOP = "TestReferenceModelSatisfiesCommitRecoveryContract"
CLIENT = "conformance/attemptstore/commit_recovery_test.go"
STORE = "conformance/attemptstore/suite_test.go"
SERVICE = "internal/aprime/application/attempts.go"
LOST = "response_lost/transport/first"
BEFORE = "before_commit/transport/first"
LOST_RETURN = "if fault == contracts.LoseCommitResponse {\n\t\treturn failure\n\t}"
COMMIT_ERROR = 'if err := s.store.CommitAttempt(ctx, commit); err != nil {\n\t\treturn effect.Effect{}, fmt.Errorf("commit attempt: %w", err)\n\t}'
MUTANTS = [
    ("lost-response-becomes-success", CLIENT,
     [(LOST_RETURN, "if fault == contracts.LoseCommitResponse {\n\t\treturn nil\n\t}")],
     LOST, "commit failure became success or a known rejection"),
    ("lost-response-becomes-known-conflict", CLIENT,
     [(LOST_RETURN, "if fault == contracts.LoseCommitResponse {\n\t\treturn app.ErrConflict\n\t}")],
     LOST, "commit failure became success or a known rejection"),
    ("committed-record-is-dropped", CLIENT,
     [("if err := s.AttemptStore.CommitAttempt(ctx, c); err != nil {",
       "if fault == contracts.LoseCommitResponse { return failure }; if err := s.AttemptStore.CommitAttempt(ctx, c); err != nil {")],
     LOST, "commit recovery changed stored outcome/history/context"),
    ("unapplied-fault-writes", CLIENT,
     [("if fault == contracts.FailBeforeCommit {\n\t\treturn failure\n\t}",
       "if fault == contracts.FailBeforeCommit {\n\t\t_ = s.AttemptStore.CommitAttempt(ctx, c)\n\t\treturn failure\n\t}")],
     BEFORE, "commit recovery changed stored outcome/history/context"),
    ("lost-response-retried-inside-adapter", CLIENT,
     [(LOST_RETURN, "if fault == contracts.LoseCommitResponse {\n\t\treturn s.AttemptStore.CommitAttempt(ctx, c)\n\t}")],
     LOST, "commit failure became success or a known rejection"),
    ("failed-recovery-read-is-ignored", CLIENT,
     [("if failure != nil {\n\t\treturn app.AttemptSnapshot{}, failure\n\t}",
       "if failure != nil {\n\t\treturn s.AttemptStore.LoadAttempt(ctx, key)\n\t}")],
     BEFORE, "failed recovery read admitted or retried work"),
    ("reopen-resets-records", CLIENT,
     [("return &recoveryClient{AttemptStore: backing, faults: faults}, nil",
       "return &recoveryClient{AttemptStore: modelFixture(t, records).Store, faults: faults}, nil")],
     LOST, "fresh recovery load did not observe actual commit outcome"),
    ("load-hides-committed-proposal", CLIENT,
     [('app "pipeline-tool/internal/aprime/application"',
       'app "pipeline-tool/internal/aprime/application"\n\t"pipeline-tool/internal/aprime/effect"'),
      ("return s.AttemptStore.LoadAttempt(ctx, key)\n}",
       "loaded, err := s.AttemptStore.LoadAttempt(ctx, key)\n\tif err == nil { loaded.Effect, _ = effect.New(loaded.Effect.Identity()) }\n\treturn loaded, err\n}")],
     LOST, "fresh recovery load did not observe actual commit outcome"),
    ("lost-response-erases-old-dispatch-history", STORE,
     [('app "pipeline-tool/internal/aprime/application"',
       'app "pipeline-tool/internal/aprime/application"\n\t"pipeline-tool/internal/aprime/effect"'),
      ("next, err := record.Effect.BeginAttempt(c.AttemptID)",
       "empty, _ := effect.New(record.Effect.Identity())\n\tnext, err := empty.BeginAttempt(c.AttemptID)")],
     "response_lost/transport/no-effect-child", "commit recovery changed stored outcome/history/context"),
    ("service-exposes-unconfirmed-proposal", SERVICE,
     [(COMMIT_ERROR, COMMIT_ERROR.replace("return effect.Effect{},", "return next,"))],
     LOST, "unconfirmed proposal exposed a usable result"),
    ("service-automatically-repeats-commit", SERVICE,
     [(COMMIT_ERROR, COMMIT_ERROR.replace("return effect.Effect{},", "_ = s.store.CommitAttempt(ctx, commit)\n\t\treturn effect.Effect{},"))],
     BEFORE, "ambiguous proposal automatically retried"),
    ("service-automatically-repeats-failed-load", SERVICE,
     [('if err != nil {\n\t\treturn effect.Effect{}, fmt.Errorf("load attempt: %w", err)\n\t}',
       'if err != nil {\n\t\t_, _ = s.store.LoadAttempt(ctx, key)\n\t\treturn effect.Effect{}, fmt.Errorf("load attempt: %w", err)\n\t}')],
     BEFORE, "failed recovery read admitted or retried work"),
]


def hashes(root):
    paths = sorted((root / "internal/aprime").rglob("*.go")) + sorted((root / "conformance/attemptstore").glob("*.go"))
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def run(root, out, name, command):
    wall, mono = time.time(), time.monotonic()
    result = subprocess.run(command, cwd=root, env=dict(os.environ, GOCACHE="/tmp/diplom-resume-go-cache"),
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
        baseline, _ = run(root, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                                                     "./conformance/attemptstore", "./internal/aprime/..."])
        report["baseline"] = baseline
        if baseline["exit_code"] != 0 or baseline["host_suspended"]:
            raise RuntimeError("baseline is not green uninterrupted evidence")
        for name, source, edits, case, diagnostic in MUTANTS:
            original = (root / source).read_text()
            mutated = original
            for needle, replacement in edits:
                # Keep historical mutants valid when replay already imports
                # effect in the current model. Their semantic edits stay intact.
                effect_import = '\n\t"pipeline-tool/internal/aprime/effect"'
                if replacement == needle + effect_import and effect_import in mutated:
                    continue
                if mutated.count(needle) != 1:
                    raise RuntimeError("mutation anchor is not unique: " + name)
                mutated = mutated.replace(needle, replacement, 1)
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=source, tofile=source + " (overlay)")))
            with tempfile.TemporaryDirectory(prefix="aprime-store-recovery-") as temporary:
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
                print(name + ": expected recovery failure", flush=True)
        report["sources_after"] = hashes(root)
        if report["sources_after"] != before:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report.setdefault("sources_after", hashes(root))
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print(f"{len(report['mutants'])} broken recovery variants rejected; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
