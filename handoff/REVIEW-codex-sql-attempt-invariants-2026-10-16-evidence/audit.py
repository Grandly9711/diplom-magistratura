#!/usr/bin/env python3
"""Audit independent SQL review evidence and exact copied mutations, without Docker."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / "reproduce"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_stand(result, directory):
    assert result["accepted"] and result["cleanup"] and not result["host_suspended"]
    assert result["sources_unchanged"] and result["sources_before"] == result["sources_after"]
    for path, expected in result["sources_after"].items():
        assert digest(ROOT / path) == expected, path
    commands = read(directory / "commands.json")
    assert any(c["command"][:3] == ["docker","rm","--force"] and c["exit_code"] == 0 for c in commands)
    assert all(c["exit_code"] == 0 for c in commands if "psql" in c["command"])


def main():
    inputs = read(HERE / "inputs.json")
    for path, expected in inputs["reviewed"].items():
        assert digest(ROOT / path) == digest(HERE / "reviewed" / path) == expected, path
    result = read(RUN / "run.json")
    check_stand(result, RUN)
    for path, expected in result["sources_after"].items():
        assert digest(RUN / "source-snapshots" / path) == expected
    assert [len(result[k]) for k in ["red","mutants","green","regression"]] == [11,13,14,2]
    module = runpy.run_path(str(ROOT / "conformance/operationstore/postgresql/check.py"), run_name="audit_peer")
    for case in result["red"]:
        assert case["red"] and not case["accepted"] and "setup_failure" not in case
        saved = read(RUN / "red" / case["name"] / "result.json")
        assert saved["oracle_failure"] == case["oracle_failure"]
    mutants = {m["mutant"]:m for m in result["mutants"]}
    source = module["SOURCE"]
    for name, target, diagnostic, edits in module["MUTANTS"]:
        mutant = mutants[name]
        assert mutant["killed"] and not mutant["accepted"] and "setup_failure" not in mutant
        assert mutant["name"] == target and diagnostic in mutant["oracle_failure"]
        changed = source
        for needle, replacement in edits:
            assert changed.count(needle) == 1
            changed = changed.replace(needle,replacement)
        diff = "".join(difflib.unified_diff(source.splitlines(True),changed.splitlines(True),fromfile="migration.sql",tofile="mutant.sql"))
        assert (RUN / ("mutant-"+name) / "mutation.diff").read_text() == diff
    assert {c["name"] for c in result["green"]} == {n for n,_,_ in module["CASES"]}
    assert all(c["accepted"] and "setup_failure" not in c for c in result["green"])
    assert all(r["passed"] and r["exit_code"] == 0 for r in result["regression"])
    coverage = read(HERE / "coverage/result.json")
    check_stand(coverage, HERE / "coverage")
    probe = runpy.run_path(str(HERE / "probe-coverage.py"), run_name="audit_probe")
    expected_variants = probe["changes"](source)
    assert len(coverage["baseline"]) == len(coverage["variants"]) == 3
    assert all(p["sqlstate"] == "23514" and not p["same_effect_retry_created"] for p in coverage["baseline"])
    for variant in coverage["variants"]:
        kind = variant["kind"]
        saved = HERE / "coverage" / kind / "migration.sql"
        assert saved.read_text() == expected_variants[kind] and digest(saved) == variant["migration_sha256"]
        assert len(variant["peer_green"]) == 14 and all(c["accepted"] for c in variant["peer_green"])
        assert variant["counterexample"]["sqlstate"] == "00000"
        sessions = read(HERE / "coverage" / kind / "counterexample/sessions.json")
        assert any(s["role"] == "opstore_writer" and s["sqlstate"] == "00000" and
                   ("UPDATE pipeline_core.effect_attempts" in s["sql"]) for s in sessions)
    no_effect = next(v for v in coverage["variants"] if v["kind"] == "no_effect_binding")
    assert no_effect["counterexample"]["same_effect_retry_created"]
    expiry = read(RUN / "red/expiry_derived/sessions.json")
    assert any(s["role"] == "opstore_witness" and s["sqlstate"] == "23514" and "challenge window expired" in s["error"] for s in expiry)
    assert any(s["sqlstate"] == "00000" and s["output"] == ["issued"] for s in expiry)
    for path in [HERE / "probe-coverage.py", Path(__file__)]: ast.parse(path.read_text())
    diff = subprocess.run(["git","diff","--check"],cwd=ROOT,capture_output=True,text=True)
    assert diff.returncode == 0, diff.stdout+diff.stderr
    output = {"accepted":True,"red":11,"semantic_mutants":13,"green":14,"historical_regression":2,
              "additional_original_negative_cases":3,"surviving_coverage_mutants":3,
              "peer_green_per_coverage_mutant":14,"original_sql_refuses_all_added_cases":True,
              "peer_sources_unchanged":True,"all_stands_cleaned":True,
              "reproduction_seconds":result["wall_seconds"],"coverage_seconds":coverage["wall_seconds"],
              "run_sha256":digest(RUN / "run.json"),"coverage_sha256":digest(HERE / "coverage/result.json"),
              "findings":["SAI-01 P3 exact Attempt proof coverage","SAI-02 P3 terminal immutability coverage","SAI-03 P4 expiry RED wording"]}
    (HERE / "audit.json").write_text(json.dumps(output,indent=2)+"\n")
    print("Peer SQL: 11 RED, 13 mutants, 14 GREEN, 2 regression; 3 coverage counterexamples, inputs/cleanup verified")


if __name__ == "__main__":
    main()
