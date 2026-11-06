#!/usr/bin/env python3
"""Verify final K22/K23 SQL sources, mutants and persisted transition traces."""
import ast
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / "run3"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sessions(name):
    return read(RUN / "baseline" / name / "sessions.json")


def records(name):
    return [json.loads(t["output"][0]) for t in sessions(name)
            if "'events',(SELECT" in t["sql"] and t["sqlstate"] == "00000"]


def states(record):
    result = {}
    for event in record["events"]:
        result[event["marker_id"]] = event["state"]
    return sorted(result.values())


def main():
    inputs = read(HERE / "inputs.json")
    for path, expected in inputs["final"].items():
        assert digest(ROOT / path) == expected, ("final source changed", path)
    result = read(RUN / "run.json")
    assert result["accepted"] and result["cleanup"] and not result["host_suspended"]
    assert result["sources_unchanged"] and result["sources_before"] == result["sources_after"]
    for path, expected in result["sources_after"].items():
        assert digest(ROOT / path) == expected
        saved = RUN / ("check.py.snapshot" if path.endswith("check.py") else Path(path).name)
        assert digest(saved) == expected
    module = runpy.run_path(str(RUN / "check.py.snapshot"), run_name="evidence_audit")
    assert len(result["baselines"]) == len(module["CASES"]) == 38
    assert {r["name"] for r in result["baselines"]} == set(dict(module["CASES"]))
    for case in result["baselines"]:
        assert case["accepted"] and "oracle_failure" not in case
        assert read(RUN / "baseline" / case["name"] / "result.json") == case
        for barrier in case["observed_lock_barriers"]:
            assert barrier["wait"] == "Lock" and barrier["blocker"] in barrier["blockers"]
    assert sum(len(c["observed_lock_barriers"]) for c in result["baselines"]) == 18
    mutants = {m["mutant"]: m for m in result["mutants"]}
    assert len(mutants) == len(module["MUTANTS"]) == 20
    source = (RUN / "001_gate.sql").read_text()
    for name, target, diagnostic, edits in module["MUTANTS"]:
        mutant = mutants[name]
        assert mutant["built"] and mutant["killed"] and not mutant["accepted"]
        assert diagnostic in mutant["oracle_failure"] and mutant["name"] == target
        changed = source
        for old, new in edits:
            assert changed.count(old) == 1, name
            changed = changed.replace(old, new)
        assert (RUN / f"mutant-{name}" / "001_gate.sql").read_text() == changed
        actual = read(RUN / f"mutant-{name}" / "case/result.json")
        assert actual["oracle_failure"] == mutant["oracle_failure"] and not actual["accepted"]
    by_case = {c["name"]: c for c in result["baselines"]}
    for name in ["dg29_roster_first", "dg29_consume_first", "dg30_generation_first", "dg30_consume_first"]:
        assert len(by_case[name]["observed_lock_barriers"]) == 1
    assert states(records("dg29_roster_first")[-1]) == ["refused"]
    assert states(records("dg29_consume_first")[-1]) == ["use_authorized"]
    assert records("dg29_consume_first")[-1]["unknown"] == []
    generation = records("dg30_generation_transition")
    before, after = generation[0], generation[1]
    assert before["markers"] == after["markers"] and after["events"][:3] == before["events"]
    assert states(after) == ["refused", "use_authorized"] and after["recheck"] == 2
    assert len(after["unknown"]) == 1 and after["unknown"][0]["classification"] == "unknown"
    fault = records("generation_atomic_fault")
    assert fault[0] == fault[-1] and any(s["sqlstate"] == "23514" for s in sessions("generation_atomic_fault"))
    first_marker = fault[0]["markers"][0]["marker_id"]
    assert [e["state"] for e in fault[0]["events"] if e["marker_id"] == first_marker] == ["unused"]
    for name in ["mismatch_uid", "mismatch_tls", "mismatch_generation"]:
        assert any(s["sqlstate"] == "PGA01" and "consume_dispatch_use(" in s["sql"] for s in sessions(name))
        snapshots = [json.loads(s["output"][0]) for s in sessions(name) if "'gate',(SELECT" in s["sql"]]
        assert snapshots[-1]["gate"]["stage"] == "suspended_untrusted"
        assert snapshots[-1]["gate"]["incident_ref"] == "incident-1"
    assert any(s["sql"] == "COMMIT;" and s["sqlstate"] == "PGA01" for s in sessions("consume_commit_profile"))
    for name in ["consume_once", "consume_fresh_lease", "consume_after_close"]:
        assert any(s["sqlstate"] == "PGA01" and "consume_dispatch_use(" in s["sql"] for s in sessions(name))
    commands = read(RUN / "commands.json")
    assert all(c["exit_code"] == 0 for c in commands if "psql" in c["command"])
    assert any(c["command"][:3] == ["docker", "rm", "--force"] and c["exit_code"] == 0 for c in commands)
    rejected = read(HERE / "run1/run.json")
    assert not rejected["accepted"] and rejected["cleanup"] and rejected["failure_type"] == "SetupFailure"
    assert "ambiguous mutant anchor" in rejected["failure"]
    ast.parse((RUN / "check.py.snapshot").read_text())
    diff = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert diff.returncode == 0, diff.stdout + diff.stderr
    output = {"accepted": True, "baseline": 38, "semantic_mutants": 20, "observed_lock_barriers": 18,
              "rg_t13_both_orders": True, "rg_t14_both_orders_and_states": True,
              "fault_after_refusal_rolled_back": True, "mismatch_cases": ["uid", "tls", "generation"],
              "cleanup": True, "sources_unchanged": True, "run_sha256": digest(RUN / "run.json"),
              "wall_seconds": result["wall_seconds"], "postgres": result["postgres_version"].strip()}
    (HERE / "audit.json").write_text(json.dumps(output, indent=2) + "\n")
    print("K22/K23 SQL: 38 PASS, 20 semantic mutants, 18 lock barriers; journals/rollback/cleanup verified")


if __name__ == "__main__":
    main()
