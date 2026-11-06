#!/usr/bin/env python3
"""Reject broken gate reference models via overlays; never edit repo Go files."""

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


MODEL = "conformance/dispatchgate/model_test.go"
ROOT_TEST = "TestReferenceModel/"
# Each mutation needs its own named semantic failure, not merely a nonzero exit.
MUTANTS = [
    ("marker-ignores-close", "c.records.Gate.Stage != app.GateOpen || c.records.Gate.Generation != in.Generation ||\n\t\t", "",
     "DG02-close-before-marker", "marker admitted after close"),
    ("marker-ignores-lease", "!slices.Contains(c.work, in) || !c.live(in.Key)", "!slices.Contains(c.work, in)",
     "DG07-claim-revalidation/replaced=false/marker", "stale/expired claim committed marker"),
    ("consume-ignores-close", "in.Generation != c.records.Gate.Generation ||\n\t\tc.records.Gate.Stage != app.GateOpen ||", "",
     "DG26-close-before-consume-refuse", "closed gate admitted unused marker consumption"),
    ("consume-replays-grant", "marker := c.marker(in.Marker)\n\tif marker == nil || marker.Use != app.DispatchUnused || in.InvocationID",
     "marker := c.marker(in.Marker)\n\tif marker != nil && marker.Use == app.DispatchUseAuthorized { return nil }\n\tif marker == nil || marker.Use != app.DispatchUnused || in.InvocationID",
     "DG25-consume-once", "consume replay reissued permission"),
    ("consume-lost-response-grants", "if fault {\n\t\treturn errInjected\n\t}\n\treturn nil\n}",
     "if fault {\n\t\treturn nil\n\t}\n\treturn nil\n}",
     "DG09-10-25-ambiguous-commit/consume/committed=true", "ambiguous commit reported success"),
    ("refuse-consumed-marker", "if marker == nil || marker.Use != app.DispatchUnused ||\n\t\tc.records.Gate.UseLedgerVersion",
     "if marker == nil ||\n\t\tc.records.Gate.UseLedgerVersion",
     "DG26-consume-before-close-never-refused", "consumed marker became Refused"),
    ("forget-superseded-claim", " ||\n\t\tc.superseded(marker.Command.Key)", "",
     "DG28-superseded-claim-refusal", "unused marker could not be permanently refused"),
    ("expiry-implies-supersession", "if old == key && claim.key.Epoch > key.Epoch {",
     "if old == key && (claim.key.Epoch > key.Epoch || claim.expired) {",
     "DG28-live-or-expired-current-claim-not-refused/expired=true", "current claim was treated as superseded"),
    ("refusal-releases-hold", "marker.Use, marker.Proof = app.DispatchRefused, proof",
     "marker.Use, marker.Proof = app.DispatchRefused, proof\n\tmarker.Hold = false",
     "DG26-close-before-consume-refuse", "refusal erased marker/hold or lost typed proof"),
    ("abort-reuses-admission-epoch", "\tg.Generation.AdmissionEpoch++\n", "",
     "DG27-abort-preserves-late-set/quiescing", "abort lost late-set/hold or failed to advance generations"),
    ("abort-after-changing", "stage := g.Stage == app.GateQuiescing || g.Stage == app.GateDraining || g.Stage == app.GateDrained",
     "stage := g.Stage == app.GateQuiescing || g.Stage == app.GateDraining || g.Stage == app.GateDrained || g.Stage == app.GateChanging",
     "DG27-abort-binding-rejection/changing", "abort accepted invalid stage/basis"),
    ("abort-trust-cache", "abortAssumption{request: in, gate: *g, trust: c.trust}",
     "abortAssumption{request: in, gate: *g, trust: 1}",
     "DG27-abort-binding-rejection/trust", "abort accepted invalid stage/basis"),
    ("abort-without-basis", "!slices.Contains(c.bases, abortAssumption{request: in, gate: *g, trust: c.trust})", "false",
     "DG27-abort-binding-rejection/no-proof", "abort accepted invalid stage/basis"),
    ("abort-clears-late-set", "\tg.Stage = app.GateOpen\n", "\tg.Stage = app.GateOpen\n\tc.records.Markers = nil\n",
     "DG27-abort-preserves-late-set/quiescing", "abort lost late-set/hold or failed to advance generations"),
    ("marker-without-use-journal", '\tc.appendUse(r.Marker, app.DispatchUnused, "", "")\n', "",
     "DG09-10-25-ambiguous-commit/marker/committed=true", "marker fault left partial commit"),
    ("inspection-aliases-use-journal", "r.Markers, r.UseJournal = slices.Clone(r.Markers), slices.Clone(r.UseJournal)",
     "r.Markers = slices.Clone(r.Markers)",
     "detached-reads", "detached read edited authoritative records"),
]


def hashes(root):
    paths = sorted((root / "internal/aprime").rglob("*.go")) + sorted((root / "conformance/dispatchgate").glob("*.go"))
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
        baseline, output = run(root, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "./conformance/dispatchgate"])
        report["baseline"] = baseline
        if baseline["exit_code"] != 0 or baseline["host_suspended"] or "--- PASS: TestReferenceModel " not in output:
            raise RuntimeError("baseline is not uninterrupted green evidence")
        original = (root / MODEL).read_text()
        for name, needle, replacement, case, diagnostic in MUTANTS:
            if original.count(needle) != 1:
                raise RuntimeError("mutation anchor is not unique: " + name)
            mutated = original.replace(needle, replacement, 1)
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=MODEL, tofile=MODEL + " (overlay)")))
            with tempfile.TemporaryDirectory(prefix="aprime-dispatch-gate-") as temporary:
                folder = Path(temporary)
                altered, overlay = folder / "model_test.go", folder / "overlay.json"
                altered.write_text(mutated)
                overlay.write_text(json.dumps({"Replace": {str(root / MODEL): str(altered)}}))
                test = ROOT_TEST + case
                pattern = "/".join("^" + re.escape(part) + "$" for part in test.split("/"))
                record, output = run(root, out, name, ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                    "-overlay=" + str(overlay), "-run=" + pattern, "./conformance/dispatchgate"])
                record.update(name=name, named_test=test, diagnostic=diagnostic,
                    killed=record["exit_code"] == 1 and not record["host_suspended"]
                    and "[build failed]" not in output and "WARNING: DATA RACE" not in output
                    and "--- FAIL: " + test + " " in output and diagnostic in output)
                report["mutants"].append(record)
                if not record["killed"]:
                    raise RuntimeError("mutant did not fail for its named semantic reason: " + name)
                print(name + ": expected semantic failure", flush=True)
        if hashes(root) != before:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report["sources_after"] = hashes(root)
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(report['mutants'])} broken model variants rejected; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
