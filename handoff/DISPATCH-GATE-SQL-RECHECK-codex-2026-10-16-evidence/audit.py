#!/usr/bin/env python3
"""Verify saved SG-01/02 SQL evidence without starting PostgreSQL."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / "run"


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical", action="store_true", help="verify the saved SG slice after later authorized SQL changes")
    args = parser.parse_args()
    inputs = load(HERE / "inputs.json")
    for name, expected in inputs["before"].items():
        assert digest(HERE / "before" / Path(name).name) == expected, name
    peer = ROOT / "handoff/REVIEW-claude-dispatch-gate-sql-2026-10-16.md"
    assert digest(peer) == inputs["peer_review_sha256"]
    red = load(HERE / "red-peer-repro/review.json")
    assert red["base_call_time_off"] == {"call_sqlstate": "PGA01", "markers_after": 0}
    assert red["base_post_call_off"]["commit_sqlstate"] == "00000"
    assert red["base_post_call_off"]["markers_after"] == 1
    assert red["fix_post_call_off"]["commit_sqlstate"] == "PGA01"
    assert red["fix_post_call_off"]["markers_after"] == 0
    assert red["fix_post_call_off_after_set_constraints_immediate"]["markers_after"] == 1
    assert red["cleanup"]

    run = load(RUN / "run.json")
    assert run["accepted"] and run["cleanup"] and run["sources_unchanged"]
    assert not run["host_suspended"]
    assert run["sources_before"] == run["sources_after"]
    for path, expected in run["sources_after"].items():
        saved = RUN / ("check.py.snapshot" if path.endswith("check.py") else Path(path).name)
        assert digest(saved) == expected, path
        if not args.historical:
            assert digest(ROOT / path) == expected, path
    module = runpy.run_path(str(RUN / "check.py.snapshot"), run_name="evidence_audit")
    cases = dict(module["CASES"])
    mutants = module["MUTANTS"]
    assert len(cases) == len(run["baselines"]) == 21
    assert {r["name"] for r in run["baselines"]} == set(cases)
    assert len(mutants) == len(run["mutants"]) == 10
    by_mutant = {r["mutant"]: r for r in run["mutants"]}
    source = (RUN / "001_gate.sql").read_text()
    for name, target, diagnostic, edits in mutants:
        record = by_mutant[name]
        assert record["built"] and record["killed"] and not record["accepted"]
        assert diagnostic in record["oracle_failure"] and record["name"] == target
        changed = source
        for old, new in edits:
            assert changed.count(old) == 1, name
            changed = changed.replace(old, new)
        assert (RUN / f"mutant-{name}" / "001_gate.sql").read_text() == changed
        stored = load(RUN / f"mutant-{name}" / "case/result.json")
        assert not stored["accepted"] and stored["oracle_failure"] == record["oracle_failure"]
    for record in run["baselines"]:
        assert record["accepted"] and "oracle_failure" not in record
        assert load(RUN / "baseline" / record["name"] / "result.json") == record
        for wait in record["observed_lock_barriers"]:
            assert wait["wait"] == "Lock" and wait["blocker"] in wait["blockers"]
    assert sum(len(r["observed_lock_barriers"]) for r in run["baselines"]) == 10
    for case in ["sg01_marker_commit_profile", "sg01_closure_commit_profile"]:
        sessions = load(RUN / "baseline" / case / "sessions.json")
        assert any(r["sql"] == "COMMIT;" and r["sqlstate"] == "PGA01" for r in sessions)
        state = json.loads(sessions[-1]["output"][0])
        assert all(state[k] == 0 for k in ["markers", "uses", "holds", "closures", "held", "dispatched"])
        assert state["gate"]["stage"] == "open"
    by_case = {r["name"]: r for r in run["baselines"]}
    assert by_case["sg01_early_constraint_bypass"]["observations"] == [{
        "event": "deferred_guard_bypass", "commit_sqlstate": "00000",
        "synchronous_commit_before_commit": "off", "markers": 1}]
    observation = by_case["sql07c_close_timeout_idle_executor"]["observations"][0]
    assert observation["close_sqlstate"] == "55P03"
    assert observation["executor_idle_timeout"] == "5s" and observation["close_lock_timeout"] == "2s"
    sessions = load(RUN / "baseline/sql07c_close_timeout_idle_executor/sessions.json")
    closes = [r for r in sessions if "SELECT aprime_gate_api.close_for_change(" in r["sql"]]
    assert [r["sqlstate"] for r in closes] == ["55P03", "00000"]
    state = json.loads(sessions[-1]["output"][0])
    assert state["markers"] == 0 and state["closures"] == 1
    assert state["gate"]["stage"] == "quiescing"
    commands = load(RUN / "commands.json")
    # Readiness probes may fail before PostgreSQL starts; migration commands may not.
    for command in commands:
        if "psql" in command["command"]:
            assert command["exit_code"] == 0, command
    assert any(c["command"][:3] == ["docker", "rm", "--force"] and c["exit_code"] == 0 for c in commands)
    for path in [RUN / "README.md.snapshot", RUN / "check.py.snapshot"]:
        assert all(line == line.rstrip() for line in path.read_text().splitlines()), path
    ast.parse((RUN / "check.py.snapshot").read_text())
    checked = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert checked.returncode == 0, checked.stderr + checked.stdout
    result = {"accepted": True, "baseline_cases": 21, "semantic_mutants": 10,
              "lock_barriers": 10, "peer_red_reproduced": True,
              "sg01_both_deferred_guards": True, "early_constraint_bypass_witness": True,
              "sql07c": observation, "cleanup": True, "sources_unchanged": True,
              "run_sha256": digest(RUN / "run.json"),
              "historical_mode": args.historical,
              "readme_sha256": digest(RUN / "README.md.snapshot")}
    (HERE / "audit.json").write_text(json.dumps(result, indent=2) + "\n")
    print("SQL SG-01/02: 21 baseline, 10 semantic mutants; transactions/barriers/cleanup verified")


if __name__ == "__main__":
    main()
