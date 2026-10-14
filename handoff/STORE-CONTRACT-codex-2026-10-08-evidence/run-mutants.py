#!/usr/bin/env python3
"""Check that reusable store tests reject broken adapters via Go overlays.

Only the test model is mutated; production/application sources are untouched.
Require a green race baseline, an exact named semantic failure per mutant, stable
source hashes and no host suspension. This validates the suite, never a DB adapter.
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


SOURCE = "conformance/attemptstore/suite_test.go"
TOP = "TestReferenceModelSatisfiesAttemptStoreContract"
# Name, exact source edits, targeted contract case, semantic failure text.
MUTANTS = [
    ("ignore-operation-state", [("record.Operation.State != app.OperationActive", "false")],
     "operation-gates-at-commit/completed", "store admitted work through closed operation gate"),
    ("ignore-cancellation", [(" || record.Operation.CancelRequested", "")],
     "operation-gates-at-commit/cancel-requested", "store admitted work through pending cancellation or supersession gate"),
    ("ignore-supersession", [(" || record.Operation.Superseded", "")],
     "operation-gates-at-commit/supersede-requested", "store admitted work through pending cancellation or supersession gate"),
    ("ignore-operation-cas", [("record.Operation.Version != c.ExpectedOperationVersion", "false")],
     "operation-cas", "store admitted work through stale operation version gate"),
    ("ignore-effect-cas", [("record.Effect.Version() != c.ExpectedEffectVersion", "false")],
     "effect-cas", "store admitted work through stale effect version gate"),
    ("ignore-worker", [("record.Key.WorkerID != c.Key.WorkerID || ", "")],
     "store-and-scoped-identity/worker", "store admitted work through foreign store/scope/identity/claim gate"),
    ("ignore-epoch", [(" || record.Key.Epoch != c.Key.Epoch", "")],
     "replaced-claim/controller-1", "store admitted work through replaced worker epoch gate"),
    ("ignore-expired-lease", [(" || s.expired[index]", "")],
     "expired-lease", "store admitted work through expired lease gate"),
    ("ignore-store-identity", [("record.Key.Store != c.Key.Store", "false")],
     "store-and-scoped-identity/store-uuid", "store admitted work through foreign store/scope/identity/claim gate"),
    ("ignore-plan-identity", [("record.Key.Identity != c.Key.Identity", "false")],
     "store-and-scoped-identity/plan", "store admitted work through foreign store/scope/identity/claim gate"),
    ("bare-ids-without-domain-scope", [
        ("scope: key.Scope,", "scope: app.Scope{},"),
        ("record.Key.Scope != c.Key.Scope || ", "")],
     "independent-composite-scopes", "store admitted work through cross-domain operation gate"),
    ("acknowledge-without-write", [("\ts.records[index] = record\n", "\t// No durable write.\n")],
     "commit-preserves-records", "commit lost history or changed immutable context/authority"),
    ("forget-history", [
        ('app "pipeline-tool/internal/aprime/application"',
         'app "pipeline-tool/internal/aprime/application"\n\t"pipeline-tool/internal/aprime/effect"'),
        ("next, err := record.Effect.BeginAttempt(c.AttemptID)",
         "fresh, _ := effect.New(record.Effect.Identity())\n\tnext, err := fresh.BeginAttempt(c.AttemptID)")],
     "retry-preserves-history", "commit lost history or changed immutable context/authority"),
    ("blind-unknown-retry", [
        ('app "pipeline-tool/internal/aprime/application"',
         'app "pipeline-tool/internal/aprime/application"\n\t"pipeline-tool/internal/aprime/effect"'),
        ("next, err := record.Effect.BeginAttempt(c.AttemptID)",
         "fresh, _ := effect.New(record.Effect.Identity())\n\tnext, err := fresh.BeginAttempt(c.AttemptID)")],
     "retry-gates-at-commit/unknown", "store admitted work through retry without NO_EFFECT or pre-dispatch cancellation gate"),
    ("ignore-context-cancellation", [("\tif err := ctx.Err(); err != nil {\n\t\treturn err\n\t}\n", "")],
     "cancelled-context", "cancelled commit was not rejected"),
    ("load-ignores-exact-key", [("record.Key != key", "false")],
     "store-and-scoped-identity/worker", "load admitted foreign store/scope/identity/claim"),
    ("attempt-id-only-local-to-effect", [("previous.ID == c.AttemptID", "previous.ID == c.AttemptID && false")],
     "attempt-id-unique-across-effects", "store admitted work through store-wide attempt ID gate"),
    ("concurrent-attempt-id-only-local", [("previous.ID == c.AttemptID", "previous.ID == c.AttemptID && false")],
     "concurrent-attempt-id-across-effects", "concurrent duplicate attempt ID has 2 winners"),
    ("forget-no-effect-dispatch-history", [
        ('app "pipeline-tool/internal/aprime/application"',
         'app "pipeline-tool/internal/aprime/application"\n\t"pipeline-tool/internal/aprime/effect"'),
        ("next, err := record.Effect.BeginAttempt(c.AttemptID)",
         "fresh, _ := effect.New(record.Effect.Identity())\n\tnext, err := fresh.BeginAttempt(c.AttemptID)")],
     "no-effect-retry-preserves-dispatch-history", "commit lost history or changed immutable context/authority"),
]

# Remove each accepted field check separately; all foreign values are well formed.
for name, field, case in [
    ("target", "Target", "target-container"),
    ("intent-ref", "IntentRef", "intent-ref"),
    ("intent-revision", "IntentRevision", "intent-revision"),
    ("principal", "PrincipalRef", "principal"),
    ("client-request", "ClientRequestID", "client-request"),
    ("transport", "Transport", "transport"),
    ("owner", "OwnerRef", "owner"),
    ("authorization", "ArtifactAuthorizationRef", "authorization"),
    ("desired-state", "DesiredStateRef", "desired-state"),
]:
    MUTANTS.append(("ignore-accepted-" + name,
                    [(f"intent.{field} != metadata.{field}", "false")],
                    "accepted-context-at-commit/" + case,
                    "store admitted work through accepted context gate"))


def hashes(root):
    paths = sorted((root / "internal/aprime").rglob("*.go")) + sorted((root / "conformance/attemptstore").glob("*.go"))
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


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
        original = (root / SOURCE).read_text()
        for name, edits, case, diagnostic in MUTANTS:
            mutated = original
            for needle, replacement in edits:
                # Replay now imports effect in the model itself. Older source
                # versions still need this import; never add it twice.
                effect_import = '\n\t"pipeline-tool/internal/aprime/effect"'
                if replacement == needle + effect_import and effect_import in mutated:
                    continue
                if mutated.count(needle) != 1:
                    raise RuntimeError("mutation anchor is not unique: " + name)
                mutated = mutated.replace(needle, replacement, 1)
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=SOURCE, tofile=SOURCE + " (overlay)")))
            with tempfile.TemporaryDirectory(prefix="aprime-store-contract-overlay-") as temporary:
                folder = Path(temporary)
                altered, overlay = folder / "suite_test.go", folder / "overlay.json"
                altered.write_text(mutated)
                overlay.write_text(json.dumps({"Replace": {str(root / SOURCE): str(altered)}}))
                test = TOP + "/" + case
                # Anchor each component so a similarly named sibling cannot hide a survivor.
                pattern = "/".join("^" + re.escape(part) + "$" for part in test.split("/"))
                record, output = run(root, out, name, ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                    "-overlay=" + str(overlay), "-run=" + pattern, "./conformance/attemptstore"])
                record.update(name=name, named_test=test, diagnostic=diagnostic,
                              killed=record["exit_code"] == 1 and not record["host_suspended"]
                              and "[build failed]" not in output and "WARNING: DATA RACE" not in output
                              and "--- FAIL: " + test + " " in output and diagnostic in output)
                report["mutants"].append(record)
                if not record["killed"]:
                    raise RuntimeError("mutant did not fail for its named semantic reason: " + name)
                print(name + ": expected contract failure", flush=True)
        report["sources_after"] = hashes(root)
        if report["sources_after"] != before:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report.setdefault("sources_after", hashes(root))
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print(f"{len(report['mutants'])} broken-model variants rejected; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
