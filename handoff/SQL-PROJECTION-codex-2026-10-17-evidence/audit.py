#!/usr/bin/env python3
"""Recheck recorded SQL projection, its mutation oracles and runner self-review.

No Docker/network call is made. Current runtime bytes must match run3; previous
versions remain immutable snapshots. The tiny runner reproducer only injects
subprocess return values. This is author evidence consistency, not independent
review, a Go DB adapter, crypto, a writer or complete FZ/C5 acceptance.
"""

import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import types


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNNER = "conformance/finalizationstore/postgresql/projection.py"
SQL = "conformance/finalizationstore/postgresql/projection.sql"


def read(path):
    return json.loads(path.read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_runner(source):
    m = types.ModuleType("projection_audit")
    m.__file__ = str(ROOT / RUNNER)
    exec(compile(source, str(ROOT / RUNNER), "exec"), m.__dict__)
    return m


def inventory_controls(case):
    inventories = [json.loads(s["output"][0]) for s in case["sql"] if s["sql"].startswith("SELECT jsonb_build_object('read_core.")]
    assert len(inventories) == 2 and inventories[0] == inventories[1]
    assert len(inventories[0]) == 15
    scopes = inventories[0]["read_core.coordination_scopes"]
    assert len(scopes) == 6 and all(s["lease_expires_at"].startswith("2000-01-01") for s in scopes)


def verify_call(directory, case, v, expected):
    data = (directory / case["name"] / v["path"]).read_bytes()
    assert sha(data) == v["sha256"]
    doc = json.loads(data)
    command = v["command"]
    assert command[1:3] == ["-mode", "verify"] and command[command.index("-case") + 1] == v["name"]
    assert ("-missing" in command) == v["missing"]
    assert ("-new-claim" in command) == v.get("new_claim", False)
    assert v["exit_code"] in (0, 1)
    assert not any(s in v["stderr"] for s in ["panic:", "DATA RACE", "test timed out"])
    if v["exit_code"] == 0:
        assert v["stdout"] == "verified " + v["name"] + "\n" and not v["stderr"]
        want = json.loads(json.dumps(expected[v["name"]]))
        if v["missing"]:
            want["record"] = None
        if v.get("new_claim"):
            want["key"]["WorkerID"], want["key"]["Epoch"] = "new-holder", 8
        assert doc == want, "SQL bytes differ from independently generated proposal"
    else:
        assert not v["stdout"]
        assert v["stderr"].startswith(("decode: ", "query: ")) or v["stderr"] == "materialization differs from original domain proposal\n"
    assert any(s["sql"].startswith("SELECT read_api.load_finalization_document(") and s["sqlstate"] == "00000" and
               len(s["output"]) == 1 and s["output"][0] == data.decode().rstrip("\n") for s in case["sql"])
    return doc


def barrier_control(directory, case, number, volatile):
    assert case["barrier"] and case["barrier"]["confirmed"]
    holder, reader = case["barrier"]["holder"], case["barrier"]["reader"]
    calls = case["sql"]
    lock = next(i for i,s in enumerate(calls) if s["sql"] == f"SELECT pg_advisory_lock(75210,{number});")
    confirmed = next(i for i,s in enumerate(calls) if s["sql"] == f"SELECT {holder}=ANY(pg_blocking_pids({reader}));" and s["output"] == ["t"])
    commit = next(i for i,s in enumerate(calls) if s["sql"].startswith("BEGIN;INSERT INTO read_core.control_domains") and s["sql"].endswith("COMMIT;"))
    unlock = next(i for i,s in enumerate(calls) if s["sql"] == f"SELECT pg_advisory_unlock(75210,{number});")
    returned = next(i for i,s in enumerate(calls) if s["sql"].startswith("SELECT read_api.load_finalization_document("))
    assert lock < confirmed < commit < unlock < returned
    first = read(directory / case["name"] / case["verifications"][0]["path"])
    assert first["effect"]["Version"] == 4
    if volatile:
        assert len(first["journal"]) == 5 and first["record"] is not None and first["effect"]["Attempts"][0]["State"] == "succeeded"
        assert case["verifications"][0]["exit_code"] == 1 and "committed version mismatch" in case["oracle_failure"]
    else:
        assert len(first["journal"]) == 4 and first["record"] is None and first["effect"]["Attempts"][0]["State"] == "verifying"
        after = read(directory / case["name"] / case["verifications"][1]["path"])
        assert after["effect"]["Version"] == len(after["journal"]) == 5 and after["record"] is not None


def check_run(folder, green_count, current=False):
    directory = HERE / folder
    run = read(directory / "run.json")
    assert run["accepted"] and run["sources_unchanged"] and run["cleanup"] and not run["host_suspended"] and "error" not in run
    assert run["sources_before"] == run["sources_after"] == read(directory / "snapshots.json")
    for path, digest in run["sources_before"].items():
        assert sha((directory / "sources" / (path + ".snapshot")).read_bytes()) == digest
        if current:
            assert sha((ROOT / path).read_bytes()) == digest, "current runtime changed: " + path
    source = (directory / "sources" / (SQL + ".snapshot")).read_text()
    m = load_runner((directory / "sources" / (RUNNER + ".snapshot")).read_bytes())
    if current:
        assert m.sources() == run["sources_before"]
    assert run["build"]["exit_code"] == 0 and not run["build"]["stdout"] and not run["build"]["stderr"]
    assert len(run["red"]) == 1 and len(run["green"]) == green_count and len(run["mutants"]) == len(m.MUTANTS) == 14
    expected = {p.stem: read(p) for p in (directory / "fixtures").glob("*.json") if p.stem != "descriptors"}
    assert set(expected) == {"pending", "succeeded", "update_multi", "closed_absence", "empty", "collision", "race_after"}
    descriptors = {d["Name"]: d for d in read(directory / "fixtures/descriptors.json")}
    assert set(descriptors) == set(expected) and sum(d["Seed"] for d in descriptors.values()) == 6
    for name, doc in expected.items():
        d = descriptors[name]
        assert doc["key"] == d["Key"] and doc["gate"]["Key"] == d["Gate"]
        cluster = "sha256:" + sha(("a-prime/physical-cluster/v1\n" + doc["key"]["Store"]["UUID"] + "\n" + doc["gate"]["Key"]["Cluster"]).encode())
        assert doc["placement"]["ClusterIdentity"] == cluster
    assert expected["collision"]["key"]["Identity"] == expected["succeeded"]["key"]["Identity"]
    assert expected["collision"]["key"]["Scope"]["ControlDomainID"] != expected["succeeded"]["key"]["Scope"]["ControlDomainID"]
    assert expected["update_multi"]["effect"]["Attempts"][0]["State"] == "failed_no_effect"
    cases = run["red"] + run["green"] + run["mutants"]
    edits = [m.NO_AUTH] + [None] * green_count + [d[2] for d in m.MUTANTS]
    verifications, statements = 0, 0
    for number, (case, edit) in enumerate(zip(cases, edits, strict=True), 1):
        assert case == read(directory / case["name"] / "case.json") and case["accepted"]
        negative = number == 1 or number > 1 + green_count
        assert case["negative"] == negative
        changed = source
        if edit:
            assert source.count(edit[0]) > 0
            changed = changed.replace(*edit)
        assert sha(changed.encode()) == case["source_sha256"]
        diff = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile=SQL, tofile=case["name"] + ".sql"))
        assert (directory / case["name"] / "source.diff").read_text() == diff
        applied = m.api(changed)
        if case["scenario"] == "completion_race":
            applied = applied.replace("-- TEST-HOOK projection_context: fixture copies alone inject a server barrier.",
                                      f"PERFORM pg_catalog.pg_advisory_xact_lock(75210,{number}); -- fixture barrier")
        assert sha(applied.encode()) == case["api_sha256"]
        volatile = case["name"] == "mutant_volatile_snapshot"
        if current:
            f = case["server_function"]
            assert f["body_sha256"] == sha(applied.split("AS $$",1)[1].split("$$;",1)[0].encode())
            assert f["volatility"] == ("v" if volatile else "s") and f["security_definer"] and f["owner"] == "read_kernel_owner"
            assert f["config"] == ["search_path=pg_catalog, pg_temp"] and not f["public_execute"] and f["runtime_execute"]
            receipt = next(s for s in case["sql"] if "'body_hex'" in s["sql"])
            raw = json.loads(receipt["output"][0])
            assert sha(bytes.fromhex(raw.pop("body_hex"))) == f["body_sha256"]
            assert dict(raw, body_sha256=f["body_sha256"]) == f
        for s in case["sql"]:
            assert s["sqlstate"] in {"00000", "PRA02", "PRA03", "42501"}
            if s["sqlstate"] != "00000":
                assert not any(line.startswith('{"key":') or '"format": "aprime.' in line for line in s["output"])
            if s["sql"] == "SELECT session_user;":
                assert s["output"] == [s["role"]]
        for v in case["verifications"]:
            verify_call(directory, case, v, expected)
        if negative:
            assert case["killed"] and "oracle_failure" in case
            wanted = "foreign LOGIN read projection" if case["scenario"] == "authority" else "stored mismatch was repaired" if case["scenario"].endswith("damage") else "complete original projection required"
            assert wanted in case["oracle_failure"]
        elif case["scenario"] != "completion_race":
            inventory_controls(case)
        if case["scenario"] == "completion_race":
            barrier_control(directory, case, number, volatile)
        statements += len(case["sql"])
        verifications += len(case["verifications"])
    # The sole authority RED leaks a valid target to another real LOGIN with
    # the same worker assertion. It is a SQL success, never a setup refusal.
    leaked = next(s for s in run["red"][0]["sql"] if s["role"] == "projection_other_domain" and s["sql"].startswith("SELECT read_api.load_finalization_document("))
    assert leaked["sqlstate"] == "00000" and json.loads(leaked["output"][0]) == expected["succeeded"]
    authority = next(c for c in run["green"] if c["scenario"] == "authority")
    assert [s["sqlstate"] for s in authority["sql"]].count("PRA03") == 6
    assert [s["sqlstate"] for s in authority["sql"]].count("PRA02") == 2
    assert [s["sqlstate"] for s in authority["sql"]].count("42501") == 2
    if green_count == 7:
        claim = next(c for c in run["green"] if c["scenario"] == "claim_replaced")
        assert [s["sqlstate"] for s in claim["sql"]].count("PRA03") == 2
        later = read(directory / claim["name"] / claim["verifications"][1]["path"])
        assert later["key"]["WorkerID"] == "new-holder" and later["key"]["Epoch"] == 8
        assert later["record"]["WorkerID"] == "projection-worker" and later["record"]["Epoch"] == 7
        assert later["record"]["Command"]["ExpectedOperationVersion"] == 9223372036854775806
        assert later["operation"]["Version"] == 9223372036854775807
    commands = run["commands"]
    assert all(c["exit_code"] == 0 for c in commands)
    start = next(c["command"] for c in commands if c["command"][:2] == ["docker", "run"])
    assert start[start.index("--network") + 1] == "none" and start[-1] == run["image"] == m.base.IMAGE
    assert not any(s in start for s in ["-p", "-P", "--publish", "--publish-all", "-v", "--volume", "--mount", "--privileged"])
    name = start[start.index("--name") + 1]
    assert commands[-1]["command"] == ["docker", "rm", "--force", "--volumes", name] and commands[-1]["output"].strip() == name
    return {"run": folder, "green": green_count, "mutants": 14, "red": 1, "statements": statements,
            "verifications": verifications, "seconds": run["seconds"], "cleanup": True,
            "run_sha256": sha((directory / "run.json").read_bytes())}


def main():
    summaries = [check_run("run1", 6), check_run("run2", 7), check_run("run3", 7, current=True)]
    original = read(HERE / "review-before/review.json")
    before = read(HERE / "review-before-replay/review.json")
    after = read(HERE / "review-after/review.json")
    assert not original["accepted"] and not before["accepted"] and after["accepted"]
    assert before["runner_sha256"] == read(HERE / "run2/run.json")["sources_before"][RUNNER]
    assert after["runner_sha256"] == sha((ROOT / RUNNER).read_bytes())
    assert [c["passed"] for c in before["cases"]] == [False, False, True, True, True]
    assert all(c["passed"] for c in after["cases"])
    # Reproduce the old classification defect again on the frozen runner. This
    # only injects completed-process values; no real checker or DB is started.
    with tempfile.TemporaryDirectory(prefix="aprime-projection-audit-") as temp:
        for label, frozen, expected_code in [("before", True, 1), ("after", False, 0)]:
            command = ["python3", "-I", "-B", str(HERE / "review.py"), "--output", str(Path(temp) / label)]
            if frozen:
                command.append("--frozen-before")
            p = subprocess.run(command, capture_output=True, text=True, timeout=10)
            assert p.returncode == expected_code and not p.stderr
            assert read(Path(temp) / label / "review.json") == (before if frozen else after)
    gate = read(HERE / "go-gate.json")
    assert gate["accepted"] and [s["name"] for s in gate["steps"]] == ["build", "vet", "gofmt", "race"]
    assert all(s["exit_code"] == 0 for s in gate["steps"])
    for path, digest in gate["logs"].items():
        assert sha((HERE / path).read_bytes()) == digest
    assert all((HERE / f).read_bytes() == b"" for f in ["build.txt", "vet.txt", "gofmt.txt", "race.stderr.txt"])
    raw = (HERE / "go-test.jsonl").read_text()
    events = [json.loads(line) for line in raw.splitlines()]
    assert not any(e.get("Action") == "fail" for e in events) and "WARNING: DATA RACE" not in raw
    packages = sorted(e["Package"] for e in events if e.get("Action") == "pass" and "Test" not in e)
    assert len(packages) == 16 and "pipeline-tool/internal/adapters/postgresql/finalizationcodec" in packages
    assert any(e.get("Package") == "pipeline-tool/conformance/readprojection/fixture" for e in events)
    skips = [e["Test"] for e in events if e.get("Action") == "skip" and "Test" in e]
    assert skips == ["TestGroovyRuntimePreservesShellCommand"]
    assert not list(HERE.rglob("*.go"))
    ignored = subprocess.check_output(["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--", str(HERE.relative_to(ROOT))], cwd=ROOT, text=True)
    assert not [p for p in ignored.splitlines() if "__pycache__" not in p]
    result = {"accepted": True, "author_self_review": True, "independent_review": False,
              "base": "7b43290", "current_run": "run3", "runs": summaries, "runner_finding_fixed": "SP-01",
              "runner_before_reproduced_on_frozen_source": True, "server_function_receipts": 22,
              "go_test_packages": len(packages), "test_skips": skips,
              "complete_Go_DB_adapter_FZ_C5_crypto_registration": False}
    (HERE / "checks.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
