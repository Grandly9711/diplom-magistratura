#!/usr/bin/env python3
"""Check saved SR-02…05 SQL evidence without starting PostgreSQL or changing inputs."""
import ast
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / "run1"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sessions(name):
    return read(RUN / "baseline" / name / "sessions.json")


def main():
    inputs = read(HERE / "inputs.json")
    for path, expected in inputs["before"].items():
        assert digest(HERE / "before" / Path(path).name) == expected, path
        original = subprocess.check_output(["git", "show", inputs["base"] + ":" + path], cwd=ROOT)
        assert hashlib.sha256(original).hexdigest() == expected, path
    assert digest(HERE / "before/REVIEW-claude-dispatch-gate-roster-sql-2026-10-16.md") == inputs["peer_review_sha256"]
    for path, expected in read(HERE / "reviewed.json").items():
        assert digest(ROOT / path) == expected, path
    result = read(RUN / "run.json")
    assert result["accepted"] and result["cleanup"] and not result["host_suspended"]
    assert result["sources_unchanged"] and result["sources_before"] == result["sources_after"]
    for path, expected in result["sources_after"].items():
        assert digest(ROOT / path) == expected, path
        saved = RUN / ("check.py.snapshot" if path.endswith("check.py") else Path(path).name)
        assert digest(saved) == expected, saved
    assert digest(RUN / "README.md.snapshot") == digest(ROOT / "sql/dispatchgate/README.md")
    module = runpy.run_path(str(RUN / "check.py.snapshot"), run_name="evidence_audit")
    assert len(result["baselines"]) == len(module["CASES"]) == 42
    assert {r["name"] for r in result["baselines"]} == set(dict(module["CASES"]))
    baseline = {r["name"]: r for r in result["baselines"]}
    for case in baseline.values():
        assert case["accepted"] and "oracle_failure" not in case
        assert read(RUN / "baseline" / case["name"] / "result.json") == case
        for barrier in case["observed_lock_barriers"]:
            assert barrier["wait"] == "Lock" and barrier["blocker"] in barrier["blockers"]
    assert sum(len(c["observed_lock_barriers"]) for c in baseline.values()) == 19
    mutants = {m["mutant"]: m for m in result["mutants"]}
    assert len(mutants) == len(module["MUTANTS"]) == 26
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
    old = runpy.run_path(str(HERE / "before/check.py"), run_name="previous_evidence")
    assert set(dict(old["CASES"])) < set(dict(module["CASES"]))
    assert {m[0] for m in old["MUTANTS"]} < set(mutants)
    profile = baseline["platform_commit_profiles"]["observations"]
    assert {p["api"] for p in profile} == {"roster", "incident", "generation", "refusal"}
    assert all(p["post_call_commit"] == "PGA01" and p["rolled_back"] for p in profile)
    assert len([s for s in sessions("platform_commit_profiles") if s["sql"] == "COMMIT;" and s["sqlstate"] == "PGA01"]) == 4
    foreign = sessions("platform_foreign_cluster")
    denied = [s for s in foreign if s["sqlstate"] == "PGA03"]
    assert len(denied) == 5 and all(s["role"] == "gate_platform_other" for s in denied)
    assert all(any(api in s["sql"] for s in denied) for api in ["close_for_change(", "change_roster(", "announce_generation(", "suspend_untrusted(", "refuse_unused_dispatch("])
    for api in ["change_roster(", "close_for_change("]:
        assert any(s["role"] == "gate_platform_other" and s["sqlstate"] == "00000" and api in s["sql"] for s in foreign)
    for name in ["roster_ignores_platform_cluster", "generation_ignores_platform_cluster", "incident_ignores_platform_cluster", "refusal_ignores_platform_cluster"]:
        assert "expected PGA03, got 00000" in mutants[name]["oracle_failure"]
    retry = [s for s in sessions("suspend_timeout_retry") if "suspend_untrusted(" in s["sql"]]
    assert len(retry) == 3 and len({s["sql"] for s in retry}) == 1
    assert [s["sqlstate"] for s in retry] == ["55P03", "00000", "00000"]
    assert retry[1]["output"] == retry[2]["output"]
    assert len(baseline["suspend_timeout_retry"]["observed_lock_barriers"]) == 1
    assert baseline["suspend_timeout_retry"]["observations"][0]["events"] == 1
    second = [s for s in sessions("second_incident_receipt") if "suspend_untrusted(" in s["sql"]]
    receipts = [json.loads(s["output"][0]) for s in second]
    assert [r["gate_version"] for r in receipts] == [2, 3, 3]
    assert all(r["incident_ref"] == "incident-1" for r in receipts)
    assert [r["request_id"] for r in receipts] == ["incident-1", "incident-2", "incident-2"]
    probes = [read(HERE / p / "result.json") for p in ["sr05-red", "sr05-green"]]
    for probe in probes:
        assert probe["accepted"] and probe["cleanup"] and probe["sources_unchanged"]
        assert probe["sources_before"] == probe["sources_after"]
        assert probe["gate"]["incident_ref"] == "incident-1" and len(probe["events"]) == 2
    red, green = probes
    assert red["second"]["incident_ref"] == "incident-2"
    assert red["sources_before"] == {p: inputs["before"][p] for p in result["sources_before"]}
    assert green["second"]["incident_ref"] == "incident-1" and green["second"]["request_id"] == "incident-2"
    assert green["sources_after"] == result["sources_after"]
    commands = read(RUN / "commands.json")
    assert any(c["command"][:3] == ["docker", "rm", "--force"] and c["exit_code"] == 0 for c in commands)
    assert all(c["exit_code"] == 0 for c in commands if "psql" in c["command"])
    for path in [RUN / "check.py.snapshot", HERE / "probe-sr05.py", Path(__file__)]:
        ast.parse(path.read_text())
    diff = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert diff.returncode == 0, diff.stdout + diff.stderr
    output = {"accepted": True, "baseline": 42, "semantic_mutants": 26, "observed_lock_barriers": 19,
              "previous_cases_and_mutants_retained": True, "platform_profile_rollback_apis": 4,
              "foreign_cluster_denied_apis": 5, "foreign_scope_mutants_caught": 4,
              "suspend_timeout_exact_retry_and_replay": True, "second_incident_red_green": True,
              "cleanup": True, "sources_unchanged": True, "run_sha256": digest(RUN / "run.json"),
              "wall_seconds": result["wall_seconds"], "postgres": result["postgres_version"].strip()}
    (HERE / "audit.json").write_text(json.dumps(output, indent=2) + "\n")
    print("SR SQL: 42 PASS, 26 mutants, 19 lock barriers; profiles/scope/retry/receipt/cleanup verified")


if __name__ == "__main__":
    main()
