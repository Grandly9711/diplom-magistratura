#!/usr/bin/env python3
"""Recheck immutable mutation logs against current source and whole-Go evidence.

This is an evidence consistency check, not an independent adapter/SQL review.
Run from any directory. Saved overlays are reconstructed from exact anchors;
Go snapshot files are deliberately not introduced as buildable .go packages.
"""

import argparse
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", default="mutants-run1")
    parser.add_argument("--mutation-only", action="store_true")
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("final_read_runner", HERE / "run-mutants.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    run = HERE / args.run
    report = json.loads((run / "run.json").read_text())
    current = runner.sources()
    check(report["accepted"] and not report["host_suspended"], "run was rejected")
    check(report["sources_before"] == report["sources_after"] == current, "runtime inputs changed")
    baseline = (run / "baseline.log").read_text()
    check(report["baseline"]["exit_code"] == 0 and "--- PASS: " + runner.TEST + " " in baseline, "baseline not green")
    check(not any(s in baseline for s in ["--- FAIL:", "--- SKIP:", "WARNING: DATA RACE", "panic:"]), "baseline failed/skipped")
    for group in ["ReopenOutcomes", "CurrentClaim", "ClosedWork", "ExactAuthority", "ReadErrors", "Cancellation", "AuthoritativeJournal", "DetachedSnapshots", "ConcurrentReads"]:
        check("--- PASS: " + runner.TEST + "/" + group + " " in baseline, "missing group " + group)
    check(len(report["mutants"]) == len(runner.MUTANTS), "incomplete mutation inventory")
    source = runner.SOURCE.read_text()
    for prefix, records, definitions in [("red-", [report["red_control"]], runner.MUTANTS[:1]), ("", report["mutants"], runner.MUTANTS)]:
        for record, definition in zip(records, definitions, strict=True):
            name, group, diagnostic, edits = definition
            check(record["name"] == name and record["group"] == group and record["diagnostic"] == diagnostic, "mutation inventory differs")
            changed = runner.variant(source, edits)
            check(record["changed_sha256"] == hashlib.sha256(changed.encode()).hexdigest(), "variant hash mismatch")
            expected_diff = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile=str(runner.SOURCE.relative_to(ROOT)), tofile=name + ".go"))
            check((run / (prefix + name + ".diff")).read_text() == expected_diff, "saved mutation diff differs")
            log = (run / (prefix + name + ".log")).read_text()
            check(record["exit_code"] == 1 and record["killed"] and diagnostic in log and "--- FAIL: " + runner.TEST + "/" + group in log, "missing named semantic failure")
            check(not any(s in log for s in ["[build failed]", "WARNING: DATA RACE", "panic:", "test timed out", "fixture setup:", "--- SKIP:"]), "invalid kill reason")
            command = record["command"]
            check(command[:7] == ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "-overlay"] and command[-3:] == ["-run", "^" + runner.TEST + "$/^" + group + "$", runner.PACKAGE], "mutation command changed")
    checks = {"accepted": True, "mutation_only": args.mutation_only, "base": "aa38bd8",
              "sources": current, "groups": 9, "pass_events": baseline.count("--- PASS:"),
              "red_controls": 1, "mutants_caught": len(runner.MUTANTS), "go_version": report["go_version"]}
    if not args.mutation_only:
        gate = json.loads((HERE / "go-gate.json").read_text())
        check(gate["accepted"] and all(s["exit_code"] == 0 for s in gate["steps"]), "whole Go gate did not pass")
        check([s["name"] for s in gate["steps"]] == ["build", "vet", "gofmt", "race"], "gate steps missing")
        events = [json.loads(line) for line in (HERE / "go-test.jsonl").read_text().splitlines() if line.startswith("{")]
        check(not any(e.get("Action") == "fail" for e in events), "whole Go has FAIL")
        packages = sorted(e["Package"] for e in events if e.get("Action") == "pass" and "Test" not in e)
        check("pipeline-tool/conformance/finalizationstore" in packages, "new package absent in whole Go")
        checks["tested_packages"] = packages
        checks["skips"] = [e["Package"] + "/" + e.get("Test", "") for e in events if e.get("Action") == "skip"]
        checks["application_top_level_pass"] = sum(e.get("Action") == "pass" and e.get("Package") == "pipeline-tool/internal/aprime/application" and "Test" in e and "/" not in e["Test"] for e in events)
        for step in gate["steps"]:
            path = HERE / step["log"]
            check(hashlib.sha256(path.read_bytes()).hexdigest() == step["sha256"], "gate log changed")
        check((HERE / "gofmt.log").read_text() == "", "gofmt found unformatted files")
        sql_diff = subprocess.run(["git", "diff", "--exit-code", "aa38bd8", "--", "sql"], cwd=ROOT, capture_output=True, text=True)
        check(sql_diff.returncode == 0, "SQL changed")
        ignored = subprocess.check_output(["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--", str(HERE.relative_to(ROOT))], cwd=ROOT, text=True)
        ignored = [p for p in ignored.splitlines() if "__pycache__" not in p]
        check(not ignored, "evidence ignored by Git: " + repr(ignored))
        check(not list(HERE.rglob("*.go")), "evidence added a buildable Go package")
        checks["gate"] = gate
    (HERE / "checks.json").write_text(json.dumps(checks, indent=2) + "\n")
    print(json.dumps({k: v for k, v in checks.items() if k not in ["sources", "gate", "tested_packages"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
