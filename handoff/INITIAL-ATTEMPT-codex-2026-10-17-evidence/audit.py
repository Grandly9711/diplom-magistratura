#!/usr/bin/env python3
"""Offline audit of recorded initial-writer evidence and author self-review.

Checks exact bytes, server receipts, typed-checker confirmations, failure
categories and barriers. Does not execute Docker/network or claim a fresh SQL
run, independent review, full AttemptStore, crypto, C5 or durable HA proof.
"""
import difflib
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    package = read(HERE / "packaging.json")
    for name, digest in package["packet_files"].items():
        assert sha(HERE / name) == digest, name
    for name, digest in package["current_files"].items():
        assert sha(ROOT / name) == digest, name
    assert not list(HERE.rglob("*.go")), "source snapshots must not be compiled"
    for name in ["run1", "run2", "run3", "run4", "run5", "run6"]:
        run = read(HERE / name / "run.json")
        assert run["cleanup"] and run["sources_unchanged"] and not run["host_suspended"]
        assert run["sources_before"] == run["sources_after"]
        assert run["accepted"] == (name in ["run4", "run5", "run6"])
        for path, digest in run["sources_before"].items():
            assert sha(HERE / name / "sources" / (path + ".snapshot")) == digest
    assert "placement_target_unique" in read(HERE / "run2/run.json")["error"]
    assert "IndexError" in read(HERE / "run3/run.json")["error"]
    run = read(HERE / "run6/run.json")
    assert len(run["green"]) == 26 and len(run["mutants"]) == 20 and run["red"]["name"] == "red_without_genesis"
    assert run["build"]["exit_code"] == 0 and "PostgreSQL 18.6" in run["postgres_version"]
    assert run["image"] == "postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c"
    for name, digest in run["sources_before"].items():
        assert sha(ROOT / name) == digest, name
    started = next(c for c in run["commands"] if c["command"][:2] == ["docker", "run"])
    assert started["exit_code"] == 0 and "--network" in started["command"] and "none" in started["command"]
    assert not any(x in started["command"] for x in ["-p", "--publish", "-v", "--volume", "--mount", "--network=host"])
    removed = run["commands"][-1]
    assert removed["command"] == ["docker", "rm", "--force", "--volumes", run["container"]] and removed["exit_code"] == 0
    original = (ROOT / "conformance/initialattempt/writer.sql").read_text()
    context = (ROOT / "conformance/writecontext/kernel.sql").read_text()
    calls, barriers, receipts, checks = [], 0, 0, 0
    for c in [run["red"], *run["mutants"], *run["green"]]:
        directory = HERE / "run6" / c["name"]
        record = read(directory / "case.json")
        assert record["result"] == c and c["accepted"]
        assert sha(directory / "writer.sql.snapshot") == c["sql_sha256"]
        source = (directory / "writer.sql.snapshot").read_text()
        assert (directory / "variant.diff").read_text() == "".join(difflib.unified_diff(original.splitlines(True), source.splitlines(True), fromfile="writer.sql", tofile=c["name"]))
        if c["expected_oracle_failure"]:
            assert c["oracle_failure"].startswith(c["expected_oracle_failure"]) and (source != original or c["post"])
        else:
            assert "oracle_failure" not in c and source == original and not c["post"]
        bodies = {n.split(".")[1]: hashlib.sha256(b.encode()).hexdigest() for n, b in re.findall(r"CREATE OR REPLACE FUNCTION (write_api\.\w+)\(.*? AS \$\$(.*?)\$\$;", context + source, re.S)}
        assert len(bodies) == len(c["receipts"]) == 8
        for r in c["receipts"]:
            assert r["hash"] == bodies[r["name"]] and r["owner"] == "read_kernel_owner" and not r["public_execute"]
            assert r["config"] == ["search_path=pg_catalog, pg_temp"]
            assert r["definer"] == (r["name"] in ["require_scope", "lock_attempt_context", "commit_initial_attempt"])
            assert r["volatility"] == ("i" if r["name"] in ["initial_keys", "initial_ref", "initial_plan_valid"] else "s" if r["name"] == "require_scope" else "v")
            assert r["runtime_execute"] == (r["name"] == "commit_initial_attempt")
            receipts += 1
        assert c["catalog"]["store_unique"] == (c["name"] != "mutant_scope_local_ids")
        triggers = c["catalog"]["triggers"]
        for trigger, mutant in [("initial_commit_profile", "mutant_no_commit_profile_guard"), ("initial_journal_rows", "mutant_mutable_journal"), ("initial_journal_truncate", "mutant_truncate_journal")]:
            assert (trigger in triggers) == (c["name"] != mutant)
            if trigger in triggers:
                assert triggers[trigger]["enabled"] == "O"
                assert triggers[trigger]["deferrable"] == triggers[trigger]["deferred"] == (trigger == "initial_commit_profile")
        calls.extend(record["sql"])
        for barrier in c["barriers"]:
            assert any(s["sql"] == f"SELECT {barrier['holder']}=ANY(pg_blocking_pids({barrier['waiter']}));" and s["sqlstate"] == "00000" and s["output"] == ["t"] for s in record["sql"])
            barriers += 1
        if c["case"] == "late_unique_wait":
            live = next(i for i, s in enumerate(record["sql"]) if s["sql"].startswith("SELECT clock_timestamp()<lease_expires_at") and s["output"] == ["t"])
            expired = next(i for i, s in enumerate(record["sql"]) if s["sql"].startswith("SELECT clock_timestamp()>lease_expires_at") and s["output"] == ["t"])
            assert live < expired
            assert any(s["sql"].endswith("FOR UPDATE NOWAIT;") and s["sqlstate"] == "55P03" for s in record["sql"])
            if c["expected_oracle_failure"]:
                assert any(s["role"] == "initial_isolated" and s["sql"] == "COMMIT;" and s["sqlstate"] == "00000" for s in record["sql"])
        for v in c["verifications"]:
            assert sha(directory / v["path"]) == v["sha256"] and v["exit_code"] == 0 and not v["stderr"]
            name = v["command"][v["command"].index("-case") + 1]
            assert v["stdout"] == "verified " + name + "\n"
            checks += 1
    assert (len(calls), barriers, receipts, checks) == (1082, 4, 376, 42)
    roles = {s["role"] for s in calls}
    assert {"initial_main", "initial_sibling", "initial_foreign", "initial_isolated", "initial_twin", "initial_no_write", "initial_read_only", "initial_context_only"} <= roles
    for role in roles:
        assert any(s["role"] == role and s["sql"] == "SELECT session_user;" and s["output"] == [role] for s in calls)
    boundary = read(HERE / "run6/green_profile_boundary/case.json")
    assert any(s["sql"] == "SET CONSTRAINTS ALL IMMEDIATE; SET LOCAL synchronous_commit=off; COMMIT;" and s["sqlstate"] == "00000" for s in boundary["sql"])
    before, after = read(HERE / "review-before/review.json"), read(HERE / "review-after/review.json")
    assert before["author_self_review"] and before["frozen_before"] and not before["accepted"]
    assert before["source_sha256"] == sha(HERE / "run5/sources/conformance/initialattempt/run.py.snapshot")
    failed = [c for c in before["cases"] if not c["passed"]]
    assert len(failed) == 1 and failed[0]["name"] == "checker_wrong_confirmation" and failed[0]["actual"] == "OracleFailure"
    assert after["author_self_review"] and after["accepted"] and len(after["cases"]) == 12 and all(c["passed"] for c in after["cases"])
    assert after["source_sha256"] == sha(ROOT / "conformance/initialattempt/run.py")
    gate = read(HERE / "checks/checks.json")
    assert gate["accepted"] and gate["sources_unchanged"] and len(gate["checks"]) == 11
    assert all(c["accepted"] and c["exit_code"] == 0 for c in gate["checks"]) and "go1.27.1" in gate["go_version"]
    for path, digest in gate["sources_before"].items():
        assert sha(ROOT / path) == digest, path
    events = [json.loads(line) for line in (HERE / "checks/race.stdout.txt").read_text().splitlines()]
    assert len([e for e in events if e.get("Action") == "pass" and "Test" not in e]) == 17
    assert not any(e.get("Action") == "fail" for e in events)
    assert [e["Test"] for e in events if e.get("Action") == "skip" and "Test" in e] == ["TestGroovyRuntimePreservesShellCommand"]
    print(json.dumps({"accepted": True, "author_evidence_consistency": True, "green": 26, "mutants": 20, "expected_red": 1,
                      "sql_calls": len(calls), "server_barriers": barriers, "function_receipts": receipts, "Go_checks": checks,
                      "oracle_after": 12, "common_checks": 11, "full_AttemptStore_Go_write_adapter_crypto_C5": False}))


if __name__ == "__main__":
    main()
