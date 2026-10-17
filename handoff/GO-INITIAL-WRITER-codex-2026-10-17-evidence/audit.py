#!/usr/bin/env python3
"""Audit this author's saved Go initial-writer packet without DB execution.

Checks frozen bytes, exact receipts, rejected-before/final sources and controls.
This is evidence consistency, not independent review or a fresh runtime test.
"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CASES = ["Create", "Update", "Closed", "Replay", "ForeignLOGIN", "NoWriteACL", "StaleCAS", "Expired", "JournalFailure",
         "BeforeCommitError", "AfterCommitError", "CancelAfterCommit", "DeferredCommitError"]


def require(value, message):
    if not value:
        raise AssertionError(message)


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def inventory(rows, action):
    return sorted(e.get("Test", "package") for e in rows if e.get("Action") == action)


def main():
    package = read(HERE / "packaging.json")
    for path, digest in package["files"].items():
        require(sha(ROOT / path) == digest, "packaged bytes changed: " + path)
    packet_files = {str(p.relative_to(ROOT)) for p in HERE.rglob("*") if p.is_file() and p.name != "packaging.json"}
    require(packet_files == {p for p in package["files"] if p.startswith(str(HERE.relative_to(ROOT)) + "/")}, "packet inventory changed")
    reports = {}
    for directory in sorted(HERE.glob("run*")):
        r = read(directory / "run.json")
        reports[directory.name] = r
        require(r["cleanup"] and not r["host_suspended"] and r["sources_unchanged"] and r["sources_before"] == r["sources_after"], "unsafe/unfrozen run: " + directory.name)
        for path, digest in r["sources_before"].items():
            require(sha(directory / "sources" / (path + ".snapshot")) == digest, "captured input changed")
    require(len(reports) == 10, "historical run inventory changed")
    before = reports["run1-before"]
    require(not before["accepted"] and before["test"]["exit_code"] == 1, "before must be rejected")
    trace = events(HERE / "run1-before/tests.jsonl")
    require(inventory(trace, "fail") == sorted(["TestInitialWriterPostgreSQL/" + n for n in CASES] + ["TestInitialWriterPostgreSQL", "package"]), "before failure inventory changed")
    output = "".join(e.get("Output", "") for e in trace)
    require(output.count("SQLSTATE PWC01") == 13, "before was not inherited read-only refusal")
    for name in ["run2-after", "run3-final", "run4-inherit-read-only", "run5-without-sync", "run6-ignore-commit"]:
        require(reports[name]["accepted"], "intermediate run changed status")
    final = {"run7-final": ("baseline", None), "run8-inherit-read-only": ("inherit_read_only", "Create"),
             "run9-without-sync": ("without_sync_profile", "Create"), "run10-ignore-commit": ("ignore_commit_error", "AfterCommitError")}
    for name, (variant, case) in final.items():
        r, directory = reports[name], HERE / name
        require(r["accepted"] and r["variant"] == variant and r["test_build"]["exit_code"] == 0 and r["fixture_build"]["exit_code"] == 0, "final build/acceptance failed")
        require("18.6" in r["postgres_version"] and "go1.27.1" in r["go_version"] and "-race" in r["test_build"]["command"], "environment changed")
        for path, digest in r["sources_before"].items():
            require(sha(ROOT / path) == digest, "runtime input changed: " + path)
        rows = events(directory / "tests.jsonl")
        require(not inventory(rows, "skip"), "live SKIP")
        out = "".join(e.get("Output", "") for e in rows) + (directory / "tests-stderr.txt").read_text()
        require(not any(x in out for x in ["panic:", "DATA RACE", "test timed out", "disposable marker"]), "live harness failed")
        if case is None:
            require(r["test"]["exit_code"] == 0 and not inventory(rows, "fail"), "final baseline failed")
            require(inventory(rows, "pass") == sorted(["TestInitialWriterPostgreSQL/" + n for n in CASES] + ["TestInitialWriterPostgreSQL", "package"]), "baseline exact receipt inventory changed")
        else:
            require(r["test"]["exit_code"] == 1 and not inventory(rows, "pass"), "control did not fail")
            require(inventory(rows, "fail") == sorted(["TestInitialWriterPostgreSQL/" + case, "TestInitialWriterPostgreSQL", "package"]), "wrong control failure inventory")
            message = "lost completion failure: <nil>" if case == "AfterCommitError" else "valid write failed:"
            require(message in out and (case == "AfterCommitError" or "SQLSTATE PWC01" in out), "wrong control reason")
            require(sha(directory / "writer.go.snapshot") == r["mutation"]["sha256"], "control source changed")
    unit = read(HERE / "rollback-control/review.json")
    require(unit["accepted"] and unit["exit_code"] == 1 and not unit["real_SQL"], "rollback control invalid")
    require(sha(ROOT / "internal/adapters/postgresql/initialwriter/writer.go") == unit["source_sha256"], "rollback control source changed")
    require(sha(HERE / "rollback-control/writer.go.snapshot") == unit["variant_sha256"], "rollback variant changed")
    rows = events(HERE / "rollback-control/tests.jsonl")
    require(inventory(rows, "fail") == sorted(["TestFailuresNeverRetryOrConfirm/write", "TestFailuresNeverRetryOrConfirm", "package"]), "rollback failure inventory changed")
    require("transaction not released: rollbacks=0 want=1" in "".join(e.get("Output", "") for e in rows), "rollback reason changed")
    common = read(HERE / "common-final/checks.json")
    require(common["accepted"] and common["sources_unchanged"] and len(common["checks"]) == 13 and all(c["accepted"] and c["exit_code"] == 0 for c in common["checks"]), "common checks failed")
    for path, digest in common["sources_before"].items():
        require(sha(ROOT / path) == digest, "shared Go input changed")
    race = events(HERE / "common-final/race.stdout.txt")
    require(not inventory(race, "fail"), "root race failure")
    require(len([e for e in race if e.get("Action") == "pass" and "Test" not in e]) == 18, "root tested package inventory changed")
    require(len([e for e in race if e.get("Action") == "pass" and "Test" in e and e["Package"].endswith("/initialwriter")]) == 22, "unit writer receipt inventory changed")
    require([e["Test"] for e in race if e.get("Action") == "skip" and "Test" in e] == ["TestGroovyRuntimePreservesShellCommand"], "unexpected test SKIP")
    print(json.dumps({"accepted": True, "author_evidence_consistency": True, "live_cases": 13, "live_pass_receipts": 14,
                      "live_mutants": 3, "unit_pass_receipts": 22, "rollback_control": 1, "shared_checks": 13,
                      "real_network_loss_full_AttemptStore_crypto_C5": False}))


if __name__ == "__main__":
    main()
