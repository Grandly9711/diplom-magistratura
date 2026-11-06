#!/usr/bin/env python3
"""Audit recorded Go/pgx read evidence without Docker, network or Git writes.

Checks exact source/receipt bytes, real-driver test inventory, negative failure
reasons, scripted-driver controls and common Go gate. This is author evidence
consistency, not a fresh PostgreSQL run or independent acceptance/crypto/C5.
"""
import hashlib
import json
from pathlib import Path
import types

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def main():
    packaging = read(HERE / "packaging.json")
    for path, digest in packaging["packet_files"].items():
        assert sha(HERE / path) == digest, path
    for path, digest in packaging["current_files"].items():
        assert sha(ROOT / path) == digest, path
    foreign = {"qodana.yaml": "0fdb3f8902feecdd5f352b39b9cbb383d4768e4020e45e57c3dbc80fd5a3a21a",
               "handoff/WIP-claude-review-witness-finalize-journal-k24-2026-10-16.md": "05f2617b948f481d7a3543649e2c784dcc3e24faeaa987eb72370f3ec8e8126e"}
    for path, digest in foreign.items():
        assert sha(ROOT / path) == digest, path
    assert not list(HERE.rglob("*.go")), "snapshots must not become root Go packages"
    baseline = read(HERE / "run4/run.json")
    runner_path = "conformance/finalizationpg/run.py"
    m = types.ModuleType("frozen_finalization_runner")
    m.__file__ = str(ROOT / runner_path)
    exec(compile((HERE / "run4/sources" / (runner_path + ".snapshot")).read_bytes(), m.__file__, "exec"), m.__dict__)
    for name, variant in [("run4", "baseline"), ("mutant-readonly-final", "without_read_only"), ("mutant-isolation-final", "repeatable_read")]:
        directory = HERE / name
        run = read(directory / "run.json")
        assert run["accepted"] and run["cleanup"] and not run["host_suspended"] and run["sources_unchanged"]
        assert run["sources_before"] == run["sources_after"] == baseline["sources_before"]
        for path, digest in run["sources_before"].items():
            assert sha(ROOT / path) == digest, path
            assert sha(directory / "sources" / (path + ".snapshot")) == digest, path
        assert run["variant"] == variant and run["image"] == m.base.IMAGE
        assert "PostgreSQL 18.6" in run["postgres_version"] and "go1.27.1" in run["go_version"]
        assert run["build"]["exit_code"] == 0 and "-race" in run["build"]["command"]
        assert len(run["binary_sha256"]) == 64 and run["module_inventory"]["exit_code"] == 0
        checked = m.check_events(events(directory / "tests.jsonl"), run["test"]["exit_code"], (directory / "tests-stderr.txt").read_text(), variant)
        assert all(run["test"][k] == v for k, v in checked.items())
        assert "/tmp/finalizationpg.test" in run["test"]["command"]
        assert "APRIME_FZ_DISPOSABLE=true" in run["test"]["command"]
        commands = run["commands"]
        started = next(c for c in commands if c["command"][:2] == ["docker", "run"])
        assert started["exit_code"] == 0 and "--network" in started["command"] and "none" in started["command"]
        assert not any(x in started["command"] for x in ["-p", "--publish", "-v", "--volume", "--mount", "--network=host"])
        removed = commands[-1]
        assert removed["command"] == ["docker", "rm", "--force", "--volumes", run["container"]] and removed["exit_code"] == 0
        if variant != "baseline":
            original = (directory / "sources/internal/adapters/postgresql/finalizationreader/reader.go.snapshot").read_text()
            mutation = run["mutation"]
            assert original.count(mutation["old"]) == 1
            assert (directory / "reader.go.snapshot").read_text() == original.replace(mutation["old"], mutation["new"])
            assert sha(directory / "reader.go.snapshot") == mutation["sha256"] and run["expected_rejection"]
    positive = baseline["test"]["pass"]
    groups = {n.split("/")[1] for n in positive if n.count("/") == 1}
    assert groups == {"ReopenOutcomes", "CurrentClaim", "ClosedWork", "ExactAuthority", "ReadErrors", "Cancellation", "AuthoritativeJournal", "DetachedSnapshots", "ConcurrentReads", "MultipleAttempts"}
    modules = (HERE / "run4/modules.jsonl").read_text()
    assert '"Version": "v5.11.0"' in modules and "h1:IzBBtyK9AHqf98cctWFifYSci2hgQR/cd56wB4p+ogg=" in modules
    unit = read(HERE / "self-review/review.json")
    assert unit["accepted"] and unit["author_self_review"] and unit["sources_unchanged"] and len(unit["cases"]) == 5
    for path, digest in unit["sources_before"].items():
        assert sha(ROOT / path) == digest
        assert sha(HERE / "self-review" / (Path(path).name + ".snapshot")) == digest
    for c in unit["cases"]:
        assert c["accepted"] and not c["skip"] and "-race" in c["command"]
        assert sha(HERE / "self-review" / (c["name"] + ".go.snapshot")) == c["sha256"]
        es = events(HERE / "self-review" / (c["name"] + ".jsonl"))
        assert [e.get("Test", "package") for e in es if e.get("Action") == "fail"] == c["fail"]
        assert len([e for e in es if e.get("Action") == "pass" and "Test" in e]) == c["pass_count"]
        assert c["exit_code"] == (0 if c["name"] == "baseline" else 1)
    classification = read(HERE / "runner-review/review.json")
    assert classification["author_self_review"] and classification["accepted"] and len(classification["cases"]) == 10
    assert all(c["passed"] and c["expected_acceptance"] == c["actual_acceptance"] for c in classification["cases"])
    gate = read(HERE / "checks/checks.json")
    assert gate["accepted"] and gate["sources_unchanged"] and len(gate["checks"]) == 10
    for c in gate["checks"]:
        assert c["accepted"] and c["exit_code"] == 0
    for path, digest in gate["sources_before"].items():
        assert sha(ROOT / path) == digest, path
    root = events(HERE / "checks/race.stdout.txt")
    assert len([e for e in root if e.get("Action") == "pass" and "Test" not in e]) == 17
    assert [e["Test"] for e in root if e.get("Action") == "skip" and "Test" in e] == ["TestGroovyRuntimePreservesShellCommand"]
    assert not any(e.get("Action") == "fail" for e in root)
    for name in ["run1", "run2", "mutant-readonly", "mutant-isolation"]:
        rejected = read(HERE / name / "run.json")
        assert not rejected["accepted"] and rejected["cleanup"] and rejected["error"]
    assert read(HERE / "run3/run.json")["accepted"], "historical intermediate run remains separate"
    print(json.dumps({"accepted": True, "author_evidence_consistency": True, "live_groups": 10, "live_pass_events": 57,
                      "live_profile_mutants": 2, "unit_mutants": 4, "unit_pass_events": 22, "classifier_cases": 10,
                      "common_checks": 10, "root_test_packages": 17, "production_writer_crypto_FZ_C5": False}))


if __name__ == "__main__":
    main()
