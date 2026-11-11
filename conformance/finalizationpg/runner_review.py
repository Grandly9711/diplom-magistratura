#!/usr/bin/env python3
"""Check transcript classification against captured real Go test receipts.

This author self-review injects receipt damage only; it runs no fake DB and
claims no fresh SQL execution. A crash, wrong failure, SKIP or missing case must
never count as the expected profile mutant rejection.
"""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("finalization_runner", Path(__file__).with_name("run.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    archive = runpy.run_path(str(ROOT / "scripts/archived-evidence.py"))
    packet = "GO-PG-READER-implementation-2026-10-17-evidence"
    positive = [json.loads(line) for line in archive["read_file"](packet, "run4/tests.jsonl").splitlines()]
    negative = [json.loads(line) for line in archive["read_file"](packet, "mutant-readonly-final/tests.jsonl").splitlines()]
    missing = [e for e in negative if e.get("Test") != "TestPostgreSQLFinalizationReadContract/ReopenOutcomes/recorded=false/absence=false/reconciling=false"]
    wrong = copy.deepcopy(negative)
    for e in wrong:
        if "Output" in e:
            e["Output"] = e["Output"].replace("SQLSTATE PRA02", "SQLSTATE XX000")
    cases = [("real_green", positive, 0, "", "baseline", True),
             ("real_profile_rejection", negative, 1, "", "without_read_only", True),
             ("missing_case", missing, 1, "", "without_read_only", False),
             ("wrong_sqlstate", wrong, 1, "", "without_read_only", False),
             ("panic", negative, 1, "panic: injected harness failure", "without_read_only", False),
             ("race", negative, 1, "WARNING: DATA RACE", "without_read_only", False),
             ("setup", negative, 1, "fixture setup: injected failure", "without_read_only", False),
             ("timeout", negative, 124, "", "without_read_only", False),
             ("skip", negative + [{"Action": "skip", "Test": "missing"}], 1, "", "without_read_only", False),
             ("no_tests", [], 0, "", "baseline", False)]
    results = []
    for name, events, code, stderr, variant, expected in cases:
        try:
            m.check_events(events, code, stderr, variant)
        except m.base.OracleFailure:
            accepted = False
        else:
            accepted = True
        results.append({"name": name, "expected_acceptance": expected, "actual_acceptance": accepted, "passed": expected == accepted})
    report = {"author_self_review": True, "accepted": all(r["passed"] for r in results), "cases": results}
    (out / "review.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
