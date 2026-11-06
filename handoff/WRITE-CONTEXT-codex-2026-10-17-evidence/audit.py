#!/usr/bin/env python3
"""Check recorded write-context evidence without Docker, network or Git writes.

Verifies byte pins, actual function receipts, exact-reason negative outcomes,
server barriers, raw observations and earlier audit results. This is author
evidence consistency, not independent review, a new SQL run or a writer proof.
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
    packaging = read(HERE / "packaging.json")
    for name, digest in packaging["packet_files"].items():
        assert sha(HERE / name) == digest, name
    for name, digest in packaging["current_files"].items():
        assert sha(ROOT / name) == digest, name
    assert not list(HERE.rglob("*.go")), "frozen source must stay a snapshot"
    for name in ["run1", "run2", "run3", "run4", "run5"]:
        run = read(HERE / name / "run.json")
        assert run["cleanup"] and run["sources_unchanged"] and not run["host_suspended"]
        assert run["sources_before"] == run["sources_after"]
        for path, digest in run["sources_before"].items():
            assert sha(HERE / name / "sources" / (path + ".snapshot")) == digest
        assert run["accepted"] == (name in ["run3", "run4", "run5"])
    rejected = read(HERE / "run2/run.json")
    assert "wrong reason for foreign worker accepted" in rejected["error"]
    assert not rejected["mutants"], "wrong-reason must not count as a mutant kill"
    run = read(HERE / "run5/run.json")
    assert len(run["green"]) == 32 and len(run["mutants"]) == 23
    assert run["red"]["name"] == "red_without_lease" and "PostgreSQL 18.6" in run["postgres_version"]
    assert run["image"] == "postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c"
    for path, digest in run["sources_before"].items():
        assert sha(ROOT / path) == digest, path
    started = next(c for c in run["commands"] if c["command"][:2] == ["docker", "run"])
    assert started["exit_code"] == 0 and "--network" in started["command"] and "none" in started["command"]
    assert not any(x in started["command"] for x in ["-p", "--publish", "-v", "--volume", "--mount", "--network=host"])
    removed = run["commands"][-1]
    assert removed["command"] == ["docker", "rm", "--force", "--volumes", run["container"]] and removed["exit_code"] == 0
    original = (ROOT / "conformance/writecontext/kernel.sql").read_text()
    calls, barriers, receipts = [], 0, 0
    for case in [run["red"], *run["mutants"], *run["green"]]:
        assert case["accepted"]
        packet = read(HERE / "run5" / (case["name"] + ".json"))
        assert packet["result"] == case
        text = (HERE / "run5" / (case["name"] + ".sql.snapshot")).read_text()
        assert sha(HERE / "run5" / (case["name"] + ".sql.snapshot")) == case["sql_sha256"]
        expected_diff = "".join(difflib.unified_diff(original.splitlines(True), text.splitlines(True), fromfile="kernel.sql", tofile=case["name"]))
        assert (HERE / "run5" / (case["name"] + ".diff")).read_text() == expected_diff
        if case["expected_oracle_failure"]:
            assert text != original and case["oracle_failure"].startswith(case["expected_oracle_failure"])
        else:
            assert text == original and "oracle_failure" not in case
        bodies = {name.split(".")[1]: hashlib.sha256(body.encode()).hexdigest() for name, body in re.findall(r"CREATE OR REPLACE FUNCTION (write_api\.\w+)\(.*? AS \$\$(.*?)\$\$;", text, re.S)}
        assert len(bodies) == len(case["server_receipts"]) == 2
        for r in case["server_receipts"]:
            assert r["hash"] == bodies[r["name"]] and r["owner"] == "read_kernel_owner" and r["definer"]
            assert not r["public_execute"] and r["config"] == ["search_path=pg_catalog, pg_temp"]
            assert r["volatility"] == ("s" if r["name"] == "require_scope" else "v")
            assert r["runtime_execute"] == (r["name"] == "lock_attempt_context")
            receipts += 1
        transcript = packet["transcript"]
        calls.extend(transcript)
        for b in case["barriers"]:
            assert any(s["sql"] == f"SELECT {b['holder']}=ANY(pg_blocking_pids({b['waiter']}));" and s["sqlstate"] == "00000" and s["output"] == ["t"] for s in transcript)
            barriers += 1
        if case["case"].startswith("lease_wait_"):
            live = next(i for i, s in enumerate(transcript) if s["sql"].startswith("SELECT bool_and(clock_timestamp()<lease_expires_at)") and s["output"] == ["t"])
            expired = next(i for i, s in enumerate(transcript) if s["sql"].startswith("SELECT bool_and(clock_timestamp()>lease_expires_at)") and s["output"] == ["t"])
            assert live < expired
        for observation in case["observations"]:
            key, context = observation["key"], observation["context"]
            assert context["claim"]["holder_worker_id"] == key["worker"] and context["claim"]["epoch"] == key["epoch"]
            assert context["operation"]["version"] == key["operation_version"] and context["effect"]["version"] == key["effect_version"]
            assert context["effect"]["plan_id"] == key["plan"] and context["gate"]["cluster_id"] == key["cluster"]
    assert (len(calls), barriers, receipts) == (1226, 18, 112)
    roles = {s["role"] for s in calls}
    assert {"read_a", "read_sibling", "read_other_domain", "read_unregistered", "read_no_write", "read_other_worker"} <= roles
    for role in roles:
        assert any(s["role"] == role and s["sql"] == "SELECT session_user;" and s["output"] == [role] for s in calls)
    boundary = read(HERE / "run5/green_profile_boundary.json")
    assert any(s["sql"] == "SET LOCAL synchronous_commit=off; COMMIT;" and s["sqlstate"] == "00000" for s in boundary["transcript"])
    review = read(HERE / "oracle-review/review.json")
    assert review["accepted"] and review["author_self_review"] and len(review["cases"]) == 8
    assert all(c["passed"] and c["actual"] == c["expected"] for c in review["cases"])
    assert review["runner_sha256"] == sha(ROOT / "conformance/writecontext/run.py")
    audits = read(HERE / "audits.json")
    assert audits["accepted"] and len(audits["checks"]) == 8 and all(c["exit_code"] == 0 for c in audits["checks"])
    print(json.dumps({"accepted": True, "author_evidence_consistency": True, "green": 32, "mutants": 23, "expected_red": 1,
                      "sql_calls": len(calls), "server_barriers": barriers, "function_receipts": receipts, "oracle_checks": 8,
                      "AttemptStore_writer_Go_adapter_crypto_C5": False}))


if __name__ == "__main__":
    main()
