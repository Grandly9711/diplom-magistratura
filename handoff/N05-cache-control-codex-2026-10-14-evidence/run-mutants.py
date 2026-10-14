#!/usr/bin/env python3
"""Extend RP-02 mutation checks with the commit cache that needs journal restore.

Run from the repository root with a new --output directory. The historical
RP-02 runner supplies its nine variants and overlay/log helpers unchanged.
Claude's recheck supplies kc: a commit-only replay cache keyed by version and
journal length. Both RP-02 outcomes must kill it after journal restoration.
Two full-package overlays without the restore block must pass, including kc,
to demonstrate which assertion detects the bug. Sources are never rewritten;
build failures, races, unrelated FAILs or source drift reject the evidence.
"""

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
RP02_PATH = ROOT / "handoff/RP02-journal-value-codex-2026-10-14-evidence/run-mutants.py"
PEER_PATH = ROOT / "handoff/RECHECK-claude-rp02-2026-10-14-evidence/restore-control.py"
RP02 = runpy.run_path(str(RP02_PATH))
PEER = runpy.run_path(str(PEER_PATH))
BASE, PROBES = RP02["BASE"], PEER["P"]
MODEL, SUITE, TOP = RP02["MODEL"], PROBES["SUITE"], RP02["TOP"]


def hashes():
    """Bind tested Go inputs and every imported mutation/helper source."""
    result = BASE["hashes"](ROOT)
    paths = [Path(__file__), RP02_PATH, PEER_PATH, PEER_PATH.with_name("probes.py"),
             RP02["BASE_PATH"], RP02["PROBES_PATH"]]
    result.update({str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    return result


def shortened(out, name, cache):
    """Ablate only restore; optional kc must then escape the full package."""
    with tempfile.TemporaryDirectory(prefix="aprime-n05-restore-") as temporary:
        folder, replacements = Path(temporary), {}
        edits = {SUITE: [(PEER["RESTORE"], "")]}
        if cache:
            edits[MODEL] = PROBES["EDITS"]["kc"]
        for path, changes in edits.items():
            original = (ROOT / path).read_text()
            mutated = original
            for old, new in changes:
                if mutated.count(old) != 1:
                    raise RuntimeError("ablation anchor is not unique: " + path)
                mutated = mutated.replace(old, new, 1)
            source = folder / Path(path).name
            source.write_text(mutated)
            replacements[str(ROOT / path)] = str(source)
            (out / (name + "-" + Path(path).name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=path, tofile=path + " (overlay)")))
        overlay = folder / "overlay.json"
        overlay.write_text(json.dumps({"Replace": replacements}))
        return BASE["run"](ROOT, out, name, ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                            "-overlay=" + str(overlay), "./conformance/attemptstore"])


def passed(record, output):
    """Require both positive outcomes, no race, and uninterrupted success."""
    return (record["exit_code"] == 0 and not record["host_suspended"] and "WARNING: DATA RACE" not in output
            and all("--- PASS: " + TOP + "/" + case + " " in output for case in RP02["CASES"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = hashes()
    report = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
              "go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "sources_before": before, "mutants": [], "ablation_controls": [], "accepted": False}
    try:
        record, output = BASE["run"](ROOT, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race",
                                     "-count=1", "-v", "./internal/aprime/...", "./conformance/attemptstore"])
        report["baseline"] = record
        if not passed(record, output):
            raise RuntimeError("baseline did not pass both RP-02 outcomes")
        original = (ROOT / MODEL).read_text()
        record, output = RP02["variant"](out, original, "control-load-refuses-stale-projection",
                                         [(RP02["LOAD"], RP02["REFUSE"])], TOP)
        report["refusal_control"] = record
        if not passed(record, output):
            raise RuntimeError("zero-result refusal control failed")
        mutants = list(RP02["MUTANTS"]) + [
            ("commit-cache-" + case, PROBES["EDITS"]["kc"], case, PROBES["STALE_RESTORE"])
            for case in RP02["CASES"]]
        for name, edits, case, diagnostic in mutants:
            test = TOP + "/" + case
            record, output = RP02["variant"](out, original, name, edits, test)
            failed = [line.strip().split()[2] for line in output.splitlines() if line.strip().startswith("--- FAIL: ")]
            allowed = {test, TOP, TOP.split("/")[0]}
            killed = (record["exit_code"] == 1 and not record["host_suspended"] and "[build failed]" not in output
                      and "[setup failed]" not in output and "WARNING: DATA RACE" not in output
                      and test in failed and not (set(failed) - allowed) and diagnostic in output)
            record.update(name=name, named_test=test, diagnostic=diagnostic, failed_tests=failed, killed=killed)
            report["mutants"].append(record)
            if not killed:
                raise RuntimeError("named semantic failure missing: " + name)
            print(name + ": expected semantic failure", flush=True)
        for name, cache in [("no-restore", False), ("no-restore-commit-cache", True)]:
            record, output = shortened(out, name, cache)
            record.update(name=name, as_expected=passed(record, output))
            report["ablation_controls"].append(record)
            if not record["as_expected"]:
                raise RuntimeError("restore ablation did not isolate kc: " + name)
        if hashes() != before:
            raise RuntimeError("reviewed inputs changed during overlays")
        report["accepted"] = True
    finally:
        report["sources_after"] = hashes()
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print("11 violations detected; kc escapes only without restore; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
