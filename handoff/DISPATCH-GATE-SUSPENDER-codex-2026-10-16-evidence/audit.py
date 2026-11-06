#!/usr/bin/env python3
"""Verify persisted K24 variants, roles, observations and lock traces; no Docker I/O."""
import ast
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / "run4"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sessions(name):
    return read(RUN / "baselines" / name / "sessions.json")


def main():
    inputs = read(HERE / "inputs.json")
    for path, expected in inputs["before"].items():
        assert digest(HERE / "before" / Path(path).name) == expected
        if path not in {"handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md", "sql/dispatchgate/README.md"}:
            assert digest(ROOT / path) == expected, ("protected input changed", path)
    for path, expected in read(HERE / "reviewed.json").items():
        assert digest(ROOT / path) == digest(HERE / "reviewed" / path) == expected, path
    result = read(RUN / "run.json")
    assert result["accepted"] and result["cleanup"] and not result["host_suspended"]
    assert result["sources_unchanged"] and result["sources_before"] == result["sources_after"]
    for path, expected in result["sources_after"].items():
        assert digest(ROOT / path) == digest(RUN / Path(path).name) == expected, path
    module = runpy.run_path(str(ROOT / "conformance/dispatchgate/postgresql/check_suspender.py"), run_name="audit_fixture")
    assert [len(result[k]) for k in ["baselines", "mutants", "regression"]] == [13, 14, 35]
    for group, cases in [("baselines", module["CASES"]), ("regression", module["REGRESSION"])]:
        assert {c["name"] for c in result[group]} == set(dict(cases))
        for case in result[group]:
            assert case["accepted"] and "oracle_failure" not in case
            assert read(RUN / group / case["name"] / "result.json") == case
            for barrier in case["observed_lock_barriers"]:
                assert barrier["wait"] == "Lock" and barrier["blocker"] in barrier["blockers"]
    assert sum(len(c["observed_lock_barriers"]) for k in ["baselines", "regression"] for c in result[k]) == 22
    source = (RUN / "002_suspender.sql").read_text()
    mutants = {m["mutant"]:m for m in result["mutants"]}
    for name, target, diagnostic, edits in module["MUTANTS"]:
        mutant = mutants[name]
        assert mutant["built"] and mutant["killed"] and not mutant["accepted"]
        assert mutant["name"] == target and diagnostic in mutant["oracle_failure"]
        changed = source
        for needle, replacement in edits:
            assert changed.count(needle) == 1
            changed = changed.replace(needle, replacement)
        assert (RUN / ("mutant-"+name) / "002_suspender.sql").read_text() == changed
        assert read(RUN / ("mutant-"+name) / "case/result.json")["oracle_failure"] == mutant["oracle_failure"]
    cases = {c["name"]:c for c in result["baselines"]}
    assert cases["k24_roles"]["observations"][0]["executable_api"] == ["suspend_untrusted"]
    denied = [s for s in sessions("k24_authority") if s["sqlstate"] == "PGA03"]
    assert len(denied) == 3 and {s["role"] for s in denied} == {
        "gate_suspender_other", "gate_suspender_unmapped", "gate_suspender_wrongpurpose"}
    assert len([s for s in sessions("k24_bad_observations") if s["sqlstate"] == "PGA01"]) == 47
    assert cases["k24_stale_snapshot"]["observations"] == [{"observation_gate_version":1,"current_before":3,"current_after":4}]
    for name in ["k24_close_wait_refresh", "k24_suspend_first", "k24_consume_first", "k24_timeout_retry"]:
        assert len(cases[name]["observed_lock_barriers"]) == 1
    retry = [s for s in sessions("k24_timeout_retry") if "suspend_untrusted(" in s["sql"]]
    assert len(retry) == 3 and len({s["sql"] for s in retry}) == 1
    assert [s["sqlstate"] for s in retry] == ["55P03", "00000", "00000"]
    assert retry[1]["output"] == retry[2]["output"]
    assert any(s["sqlstate"] == "23514" for s in sessions("k24_atomic_fault"))
    assert any(s["sqlstate"] == "PGA01" and s["sql"] == "COMMIT;" for s in sessions("k24_commit_profile"))
    legacy = read(HERE / "legacy-red-live/result.json")
    assert legacy["accepted"] and legacy["cleanup"] and not legacy["host_suspended"]
    assert legacy["sources_before"] == legacy["sources_after"]
    assert legacy["receipt"]["incident_ref"] == "bare-flag"
    for name, fragment in [("run1", "injected_suspend_fault"), ("run2", "syntax error at or near")]:
        rejected = read(HERE / name / "run.json")
        assert not rejected["accepted"] and rejected["cleanup"] and not rejected["host_suspended"]
        failures = [c for key in ["baselines","regression"] for c in rejected[key] if not c["accepted"]]
        assert len(failures) == 1 and fragment in failures[0]["oracle_failure"]
    commands = read(RUN / "commands.json")
    assert any(c["command"][:3] == ["docker","rm","--force"] and c["exit_code"] == 0 for c in commands)
    assert all(c["exit_code"] == 0 for c in commands if "psql" in c["command"])
    ast.parse((RUN / "check_suspender.py").read_text())
    diff = subprocess.run(["git","diff","--check"], cwd=ROOT, capture_output=True, text=True)
    assert diff.returncode == 0, diff.stdout+diff.stderr
    red, green = [read(HERE / d / "result.json") for d in ["self-review-red","self-review-green"]]
    for review in [red, green]:
        assert review["accepted"] and review["cleanup"] and not review["host_suspended"]
        assert review["sources_before"] == review["sources_after"]
        assert review["set_role_and_temp_shadowing"] and review["counter_exhaustion_denied_and_replay_retained"]
    assert [d["sqlstate"] for d in red["timestamp_cases"]] == ["00000","00000"]
    assert [d["sqlstate"] for d in green["timestamp_cases"]] == ["PGA01","PGA01"]
    assert green["sources_after"] == result["sources_after"]
    output = {"accepted":True,"k24_cases":13,"semantic_mutants":14,"compatible_regression_cases":35,
              "observed_lock_barriers":22,"malformed_observations_rejected":47,
              "timestamp_self_review_red_green":True,"extra_privilege_shadowing_overflow_checks":True,
              "legacy_bare_flag_red":True,"exact_retry_after_55p03":True,
              "consume_both_orders":True,"stale_snapshot_and_wait_refresh":True,
              "prior_sql_and_runner_unchanged":True,"cleanup":True,"sources_unchanged":True,
              "run_sha256":digest(RUN / "run.json"),"wall_seconds":result["wall_seconds"],
              "postgres":result["postgres_version"].strip()}
    (HERE / "audit.json").write_text(json.dumps(output,indent=2)+"\n")
    print("K24: 13 cases, 14 mutants, 35 regression, 22 lock barriers; self-review red/green verified")


if __name__ == "__main__":
    main()
