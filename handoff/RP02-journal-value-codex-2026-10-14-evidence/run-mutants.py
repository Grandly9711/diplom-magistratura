#!/usr/bin/env python3
"""Check that runtime load/commit use journal facts, not just its validity."""

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
BASE_PATH = ROOT / "handoff/AP02-event-replay-codex-2026-10-14-evidence/run-mutants.py"
PROBES_PATH = ROOT / "handoff/RECHECK-claude-rp01-2026-10-14-evidence/probes.py"
BASE = runpy.run_path(str(BASE_PATH))
PROBES = runpy.run_path(str(PROBES_PATH))
MODEL = "conformance/attemptstore/suite_test.go"
TOP = "TestReferenceModelSatisfiesAttemptStoreContract/substituted-journal-at-use"
LOAD, COMMIT = PROBES["LOAD"], PROBES["COMMIT"]
LOAD_DIAG = "load returned projection facts absent from the valid journal"
CASES = ["cancelled-vs-dispatched", "no-effect-vs-uncertain"]
MUTANTS = []
for case in CASES:
    for key in ["g1", "g2", "g2l", "g2c"]:
        MUTANTS.append((key + "-" + case, PROBES["MODELS"][key], case,
                        "store admitted work through substituted journal gate" if key == "g2c" else LOAD_DIAG))
PARTIAL = LOAD + ('\tif history := replayed.Attempts(); len(history) > 0 && '
                  '(history[len(history)-1].State == "executing" || history[len(history)-1].State == "indeterminate") {\n'
                  '\t\treturn record, effect.ErrJournal\n\t}\n')
MUTANTS.append(("failed-load-exposes-result", [(LOAD, PARTIAL)], CASES[0],
                "substituted journal load exposed a result with an error"))
REFUSE = LOAD.replace('\trecord.Effect = replayed\n',
    '\tif previous, restored := record.Effect.Attempts(), replayed.Attempts(); '
    'len(previous) > 0 && len(restored) > 0 && previous[len(previous)-1] != restored[len(restored)-1] {\n'
    '\t\treturn app.AttemptSnapshot{}, effect.ErrJournal\n\t}\n\trecord.Effect = replayed\n')


def variant(out, original, name, edits, selector):
    mutated = original
    for old, new in edits:
        if mutated.count(old) != 1:
            raise RuntimeError("mutation anchor is not unique: " + name)
        mutated = mutated.replace(old, new, 1)
    (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
        original.splitlines(True), mutated.splitlines(True), fromfile=MODEL, tofile=MODEL + " (overlay)")))
    with tempfile.TemporaryDirectory(prefix="aprime-rp02-") as temporary:
        folder = Path(temporary)
        source, overlay = folder / "suite_test.go", folder / "overlay.json"
        source.write_text(mutated)
        overlay.write_text(json.dumps({"Replace": {str(ROOT / MODEL): str(source)}}))
        pattern = "/".join("^" + re.escape(part) + "$" for part in selector.split("/"))
        return BASE["run"](ROOT, out, name, ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
            "-overlay=" + str(overlay), "-run=" + pattern, "./conformance/attemptstore"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = BASE["hashes"](ROOT)
    report = {"go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "base_runner_sha256": hashlib.sha256(BASE_PATH.read_bytes()).hexdigest(),
              "peer_probes_sha256": hashlib.sha256(PROBES_PATH.read_bytes()).hexdigest(),
              "sources_before": before, "mutants": [], "accepted": False}
    try:
        baseline, text = BASE["run"](ROOT, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
            "./internal/aprime/...", "./conformance/attemptstore"])
        report["baseline"] = baseline
        if baseline["exit_code"] != 0 or baseline["host_suspended"] or "--- PASS: " + TOP + "/" + CASES[0] + " " not in text:
            raise RuntimeError("baseline is not green uninterrupted evidence")
        original = (ROOT / MODEL).read_text()
        control, text = variant(out, original, "control-load-refuses-stale-projection", [(LOAD, REFUSE)], TOP)
        report["refusal_control"] = control
        if control["exit_code"] != 0 or control["host_suspended"] or "WARNING: DATA RACE" in text:
            raise RuntimeError("zero-result refusal is not accepted")
        for name, edits, case, diagnostic in MUTANTS:
            test = TOP + "/" + case
            record, text = variant(out, original, name, edits, test)
            record.update(name=name, named_test=test, diagnostic=diagnostic,
                          killed=record["exit_code"] == 1 and not record["host_suspended"]
                          and "[build failed]" not in text and "WARNING: DATA RACE" not in text
                          and "--- FAIL: " + test + " " in text and diagnostic in text)
            report["mutants"].append(record)
            if not record["killed"]:
                raise RuntimeError("mutant did not fail for its named semantic reason: " + name)
            print(name + ": expected semantic failure", flush=True)
        if BASE["hashes"](ROOT) != before:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report["sources_after"] = BASE["hashes"](ROOT)
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print(f"{len(report['mutants'])} RP-02 violations detected; zero-result refusal control passed; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
