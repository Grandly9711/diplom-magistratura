#!/usr/bin/env python3
"""Verify the fixed codec, frozen RED and recorded JSONB/mutation/Go evidence.

This checks one archived run without Docker or networking. It is author evidence
consistency, not independent review, fresh execution, crypto or an SQL adapter.
"""

import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PKG = "internal/adapters/postgresql/finalizationcodec"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text())


def go_events(directory, result):
    data = (directory / (result["name"] + ".jsonl")).read_bytes()
    stderr = (directory / (result["name"] + ".stderr.txt")).read_bytes()
    assert sha(data) == result["stdout_sha256"]
    assert sha(stderr) == result["stderr_sha256"] and not stderr
    events = [json.loads(line) for line in data.decode().splitlines()]
    raw = data.decode()
    assert not any(token in raw for token in ["[build failed]", "WARNING: DATA RACE", "panic:", "test timed out"])
    assert not any(e.get("Action") == "skip" for e in events)
    assert [e["Test"] for e in events if e.get("Action") == "fail" and "Test" in e] == result["tests_failed"]
    assert [e["Test"] for e in events if e.get("Action") == "pass" and "Test" in e] == result["tests_passed"]
    assert "-race" in result["command"] and "./" + PKG in result["command"]
    return events, raw


def main():
    before = read(HERE / "before.json")
    fixes = []
    for old_path, digest in sorted(before["inputs"].items()):
        old = (HERE / "before" / (old_path + ".snapshot")).read_bytes()
        assert sha(old) == digest
        path = old_path.replace("internal/aprime/adapters/", "internal/adapters/", 1)
        current = (ROOT / path).read_text()
        fixes.extend(difflib.unified_diff(old.decode().splitlines(True), current.splitlines(True), fromfile=old_path, tofile=path))
    assert (HERE / "fixes.diff").read_text() == "".join(fixes)
    red = (HERE / "red-invalid-utf8.jsonl").read_text()
    assert read(HERE / "red-invalid-utf8-result.json")["exit_code"] == 1
    red_events = [json.loads(line) for line in red.splitlines()]
    assert any(e.get("Action") == "fail" and e.get("Test") == "TestEncodeRejectsUnicodeLoss/invalid_utf8" for e in red_events)
    assert "opaque string normalized during Encode" in red
    assert not any(s in red for s in ["[build failed]", "panic:", "WARNING: DATA RACE"])

    # run1 is the first accepted version. run2 strengthens a null-array negative
    # and fixes the CLI rejection exit status; its inputs are the current ones.
    archived = read(HERE / "run1/run.json")
    assert archived["accepted"] and archived["cleanup"] and len(archived["mutants"]) == 14
    for path, digest in archived["sources_before"].items():
        assert sha((HERE / "run1/sources" / (path + ".snapshot")).read_bytes()) == digest
    directory = HERE / "run2"
    run = read(directory / "run.json")
    assert run["accepted"] and run["cleanup"] and run["sources_unchanged"] and not run["host_suspended"]
    assert run["sources_before"] == run["sources_after"] == read(directory / "snapshots.json")
    for path, digest in run["sources_before"].items():
        assert sha((ROOT / path).read_bytes()) == digest, "current input changed: " + path
        assert sha((directory / "sources" / (path + ".snapshot")).read_bytes()) == digest
    runner_path = ROOT / "conformance/finalizationstore/postgresql/materialization.py"
    spec = importlib.util.spec_from_file_location("materialization_audit", runner_path)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    assert runner.sources() == run["sources_before"]
    baseline, _ = go_events(directory, run["baseline"])
    returned, _ = go_events(directory, run["jsonb"])
    assert run["baseline"]["exit_code"] == run["jsonb"]["exit_code"] == 0
    assert not any(e.get("Action") == "fail" for e in baseline + returned)
    assert len(run["baseline"]["tests_passed"]) == 81
    expected_names = {"empty", "proposed", "reserved", "executing", "verifying", "indeterminate", "reconciling",
                      "succeeded", "failed_no_effect", "reconciled_absent", "denied", "noop", "cancelled", "attention_required",
                      "update_multi_attempt", "historical_actor_closed"}
    assert {r["name"] for r in run["documents"]} == expected_names
    assert {e["Test"] for e in returned if e.get("Action") == "pass" and "/" in e.get("Test", "")} == {"TestDocumentRoundTrip/" + name for name in expected_names}
    for doc in run["documents"]:
        exported = directory / "exported" / (doc["name"] + ".json")
        output = directory / "returned" / exported.name
        assert sha(exported.read_bytes()) == doc["input_sha256"]
        assert sha(output.read_bytes()) == doc["output_sha256"]
        assert read(exported) == read(output)
    multi = read(directory / "returned/update_multi_attempt.json")
    assert len(multi["effect"]["Attempts"]) == 3
    assert len(multi["journal"]) == 12
    assert multi["operation"]["Intent"]["IntentRevision"] == 9223372036854775807
    assert multi["plan"]["Precondition"]["ResourceVersion"] == "rv/9007199254740993"
    historic = read(directory / "returned/historical_actor_closed.json")
    assert historic["key"]["Epoch"] == 8 and historic["record"]["Epoch"] == 7
    assert historic["gate"]["Stage"] == "suspended_untrusted"
    assert historic["record"]["CommittedAt"] == "2026-10-17T12:30:01.123456789Z"

    assert len(run["mutants"]) == len(runner.MUTANTS) == 14
    for result, (name, file, selector, needle, replacement) in zip(run["mutants"], runner.MUTANTS, strict=True):
        source = (ROOT / PKG / file).read_text()
        assert source.count(needle) == 1
        changed = source.replace(needle, replacement)
        assert result["name"] == name and result["selector"] == selector and result["exit_code"] == 1 and result["killed"]
        assert sha(changed.encode()) == result["source_sha256"]
        expected = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile=PKG + "/" + file, tofile=name + ".go"))
        assert (directory / (name + ".diff")).read_text() == expected
        events, raw = go_events(directory, result)
        assert selector in result["tests_failed"] and result["diagnostic"] in raw
        assert result["command"][result["command"].index("-run") + 1] == "/".join("^" + s + "$" for s in selector.split("/"))
        assert {e.get("Test") for e in events if e.get("Action") == "fail" and "Test" in e} == {selector, selector.split("/")[0]}

    assert len(run["sql"]) == 21
    assert all(s["role"] == "codec_reader" for s in run["sql"])
    assert [s["sqlstate"] for s in run["sql"]].count("42501") == 1
    assert all(s["sqlstate"] in ("00000", "42501") for s in run["sql"])
    assert run["sql"][0]["output"] == ["codec_reader"]
    select_docs = [s for s in run["sql"] if s["sql"].startswith("SELECT body::text")]
    assert len(select_docs) == 16 and all(len(s["output"]) == 1 for s in select_docs)
    for doc, call in zip(run["documents"], select_docs, strict=True):
        assert doc["name"] in call["sql"]
        assert json.loads(call["output"][0]) == read(directory / "returned" / (doc["name"] + ".json"))
    commands = run["commands"]
    create = next(c["command"] for c in commands if c["command"][:2] == ["docker", "run"])
    assert create[create.index("--network") + 1] == "none" and create[-1] == run["image"] == runner.base.IMAGE
    assert not any(flag in create for flag in ["-p", "--publish", "-v", "--volume", "--mount"])
    container = create[create.index("--name") + 1]
    assert commands[-1]["command"] == ["docker", "rm", "--force", "--volumes", container] and commands[-1]["exit_code"] == 0

    gate = read(HERE / "go-gate.json")
    assert gate["accepted"] and gate["build_vet_gofmt"]["exit_code"] == gate["race"]["exit_code"] == gate["fuzz"]["exit_code"] == 0
    for path, digest in gate["logs"].items():
        assert sha((HERE / path).read_bytes()) == digest
    full = (HERE / "go-test.jsonl").read_text()
    events = [json.loads(line) for line in full.splitlines()]
    assert not any(e.get("Action") == "fail" for e in events)
    assert "WARNING: DATA RACE" not in full
    packages = sorted(e["Package"] for e in events if e.get("Action") == "pass" and "Test" not in e)
    assert len(packages) == 16 and "pipeline-tool/" + PKG in packages
    skips = [e["Test"] for e in events if e.get("Action") == "skip" and "Test" in e]
    assert skips == ["TestGroovyRuntimePreservesShellCommand"]
    fuzz = (HERE / "fuzz.txt").read_text()
    assert "3/3 completed" in fuzz and "execs: 3768" in fuzz and "\nPASS\n" in fuzz
    assert subprocess.run(["git", "diff", "--exit-code", "48b2080", "--", "internal/aprime", "sql", "conformance/operationstore/postgresql/check.py"], cwd=ROOT, capture_output=True).returncode == 0
    assert not list(HERE.rglob("*.go"))
    report = {"accepted": True, "author_self_review": True, "independent_review": False, "base": run["base"],
              "documents": 16, "mutants": 14, "finding_fixed": "MC-01", "baseline_pass_events": 81,
              "sql_import_pass_events": 17, "postgres_version": run["postgres_version"], "cleanup": run["cleanup"],
              "seconds": run["seconds"], "go_packages": len(packages), "test_skips": skips,
              "fuzz_executions": 3768, "run_sha256": sha((directory / "run.json").read_bytes()),
              "sql_adapter_FZ_C5_crypto_or_registration": False}
    (HERE / "checks.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
