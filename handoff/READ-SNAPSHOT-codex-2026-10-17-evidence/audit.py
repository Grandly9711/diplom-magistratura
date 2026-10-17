#!/usr/bin/env python3
"""Check the probe's exact SQL transcripts, barriers, inputs and cleanup record.

No Docker is started; verify the saved run instead of trusting accepted flags.
This is author evidence verification, not independent acceptance or proof of a
complete A' snapshot adapter. Each weakened profile must have its exact hybrid
or stale observation, with successful SQL rather than a setup/timeout error.
"""

import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / "run1"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    runner_path = ROOT / "conformance/finalizationstore/postgresql/snapshot.py"
    spec = importlib.util.spec_from_file_location("snapshot_probe", runner_path)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    r = read(RUN / "run.json")
    assert r["accepted"] and r["cleanup"] and not r["host_suspended"] and "failure" not in r
    assert r["sources_before"] == r["sources_after"] == runner.sources()
    snapshots = read(RUN / "snapshots.json")
    assert set(snapshots) == set(r["sources_before"])
    for path, digest in r["sources_before"].items():
        assert sha(RUN / snapshots[path]) == digest
    assert r["image"] == runner.base.IMAGE and "PostgreSQL 18.6 " in r["postgres_version"]
    assert len(r["cases"]) == len(runner.CASES) == 10
    blocked = {"rc_volatile_hybrid", "rr_volatile_consistent", "rc_stable_consistent", "rc_flat_consistent"}
    hybrid = {"rc_split_hybrid", "rc_volatile_hybrid"}
    expected_triples = {"rc_split_hybrid": "1|2|2", "rc_volatile_hybrid": "1|2|2", "rr_split_consistent": "1|1|0",
                        "rr_volatile_consistent": "1|1|0", "rc_stable_consistent": "1|1|0", "rc_flat_consistent": "1|1|0"}
    expected_claims = {"rr_reused_claim_stale": "old-worker|7", "rr_reopened_claim_current": "new-worker|8", "rc_next_statement_claim_current": "new-worker|8"}
    statement_count = 0
    for c, (name, _, expected) in zip(r["cases"], runner.CASES, strict=True):
        assert c["name"] == name and c["accepted"] and c["expected_oracle_failure"] == expected
        transcript = read(RUN / (name + ".json"))
        statement_count += len(transcript)
        roles = {entry["role"] for entry in transcript}
        assert roles == {"postgres", "snapshot_reader", "snapshot_writer"}
        for role in roles:
            assert any(e["role"] == role and e["sql"] == "SELECT session_user;" and e["sqlstate"] == "00000" and e["output"] == [role] for e in transcript)
        if name != "reader_has_no_dml":
            isolation = "READ COMMITTED" if name.startswith("rc_") else "REPEATABLE READ"
            assert any(e["role"] == "snapshot_reader" and e["sql"] == "BEGIN ISOLATION LEVEL " + isolation + " READ ONLY;" for e in transcript)
        errors = [e for e in transcript if e["sqlstate"] != "00000"]
        if name == "reader_has_no_dml":
            assert len(errors) == 1 and errors[0]["role"] == "snapshot_reader" and errors[0]["sqlstate"] == "42501"
            assert "permission denied" in errors[0]["error"] and errors[0]["sql"].startswith("UPDATE read_probe.work")
        else:
            assert not errors, "SQL failure mistaken for a semantic observation"
        if name in expected_triples:
            value = expected_triples[name]
            assert [o["triple"] for o in c["observations"] if "triple" in o] == [value]
            if name in hybrid:
                assert c["oracle_failure"] == runner.CONSISTENCY + ": " + value
            else:
                assert "oracle_failure" not in c
            if name in blocked:
                barriers = [o for o in c["observations"] if "barrier" in o]
                assert len(barriers) == 1 and barriers[0]["barrier"] == "server_confirmed"
                b = barriers[0]
                sql = f"SELECT {b['holder_pid']}=ANY(pg_blocking_pids({b['reader_pid']}));"
                assert any(e["sql"] == sql and e["output"] == ["t"] and e["role"] == "postgres" for e in transcript)
                assert any(e["role"] == "snapshot_reader" and e["output"] == [value] and ("read_probe.load_" in e["sql"] or "WITH first AS MATERIALIZED" in e["sql"]) for e in transcript)
                barrier_at = next(i for i,e in enumerate(transcript) if e["sql"] == sql and e["output"] == ["t"])
                writer_at = next(i for i,e in enumerate(transcript) if e["role"] == "snapshot_writer" and e["sql"].startswith("BEGIN; UPDATE read_probe.work"))
                result_at = next(i for i,e in enumerate(transcript) if e["role"] == "snapshot_reader" and e["output"] == [value])
                assert barrier_at < writer_at < result_at
            if name not in hybrid:
                assert any(e["role"] == "snapshot_reader" and e["sql"] == "COMMIT; BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;" for e in transcript)
                assert any(e["role"] == "snapshot_reader" and e["sql"].startswith("SELECT w.revision") and e["output"] == ["2|2|2"] for e in transcript), "fresh post-commit view missing"
        if name in expected_claims:
            assert [o["claim"] for o in c["observations"] if "claim" in o] == [expected_claims[name]]
            assert any(e["role"] == "postgres" and e["sql"].startswith("SELECT holder") and e["output"] == ["new-worker|8"] for e in transcript)
            if expected:
                assert c["oracle_failure"] == runner.FRESHNESS + ": old-worker|7"
            else:
                assert "oracle_failure" not in c
        for entry in transcript:
            assert "test timed out" not in entry["error"] and "statement timeout" not in entry["error"]
    commands = r["commands"]
    assert all(c["exit_code"] == 0 for c in commands)
    starts = [c["command"] for c in commands if c["command"][:2] == ["docker", "run"]]
    assert len(starts) == 1
    start = starts[0]
    assert start[start.index("--network") + 1] == "none" and start[-1] == runner.base.IMAGE
    assert not any(s in start for s in ["-p", "-P", "--publish", "--publish-all", "-v", "--volume", "--mount", "--privileged"])
    name = start[start.index("--name") + 1]
    assert commands[-1]["command"] == ["docker", "rm", "--force", "--volumes", name]
    assert commands[-1]["output"].strip() == name
    # No-Go/no-production-SQL describes this slice at its acceptance revision,
    # not a ban on future adapters. Current runtime inputs remain SHA-pinned.
    assert subprocess.run(["git", "diff", "--exit-code", "4c829cb", "48b2080", "--", "sql", "internal", "conformance/operationstore/postgresql/check.py"], cwd=ROOT, capture_output=True).returncode == 0
    for path in [runner_path, Path(__file__).resolve()]:
        ast.parse(path.read_text(), filename=str(path))
    ignored = subprocess.check_output(["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--", str(HERE.relative_to(ROOT))], cwd=ROOT, text=True)
    assert not [p for p in ignored.splitlines() if "__pycache__" not in p]
    assert not list(HERE.rglob("*.go"))
    result = {"accepted": True, "author_self_review": True, "base": "4c829cb", "postgres_version": r["postgres_version"],
              "negative_profiles": 3, "positive_cases": 7, "barriers_confirmed": len(blocked), "sql_statements": statement_count,
              "isolation_sql_and_barrier_order_verified": True,
              "cleanup": True, "seconds": r["monotonic_seconds"], "sources": runner.sources(),
              "run_sha256": sha(RUN / "run.json"), "transcript_sha256": {c["name"]: sha(RUN / (c["name"] + ".json")) for c in r["cases"]},
              "complete_RSM_or_adapter_or_crypto_or_C5": False}
    (HERE / "checks.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ["sources", "transcript_sha256"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
