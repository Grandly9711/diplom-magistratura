#!/usr/bin/env python3
"""Audit saved AttemptReader evidence without DB execution or review promotion.

Pins source/packet bytes, exact receipts, server definition/ACL and controls.
This is author evidence consistency, not independent review or a fresh PG run.
"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CASES = ["Empty", "Proposed", "Update", "MultiUnknown", "Succeeded", "ZeroCompletion", "Expired", "Closed", "Completed", "Retired",
         "ReplacedClaim", "ForeignLOGIN", "ForeignDomain", "WrongScope", "WrongPlan", "MissingEffect", "CorruptHistory", "CommitError", "PrivateTables", "AmbiguousWrite", "Snapshot"]
CONTROLS = {
    "run3-read-write": ("read_write", "Proposed", "valid historical read refused:", "PRA02"),
    "run4-repeatable-read": ("repeatable_read", "Proposed", "valid historical read refused:", "PRA02"),
    "run5-ignore-commit": ("ignore_commit_error", "CommitError", "read failure returned usable metadata: <nil>", ""),
    "run6-wrong-parent": ("wrong_parent", "ForeignDomain", "valid historical read refused:", "PRA03"),
    "run7-selected-completion": ("selected_completion", "ZeroCompletion", "valid historical read refused:", "finalizationcodec:"),
    "run8-volatile-wrapper": ("volatile_wrapper", "Snapshot", "snapshot read lost statement context:", "PRA03"),
}


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def inventory(rows, action):
    return sorted(e.get("Test", "package") for e in rows if e.get("Action") == action)


def main():
    package = read(HERE / "packaging.json")
    for path, digest in package["files"].items():
        require(sha(ROOT / path) == digest, "packaged bytes changed: " + path)
    actual = {str(p.relative_to(ROOT)) for p in HERE.rglob("*") if p.is_file() and p.name != "packaging.json"}
    require(actual == {p for p in package["files"] if p.startswith(str(HERE.relative_to(ROOT)) + "/")}, "packet inventory changed")
    directories = sorted(HERE.glob("run*"))
    require(len(directories) == 8, "run inventory changed")
    receipt_count, barrier_count = 0, 0
    for directory in directories:
        r = read(directory / "run.json")
        require(r["cleanup"] and not r["host_suspended"] and r["sources_unchanged"] and r["sources_before"] == r["sources_after"], "unclean/unfrozen run")
        for path, digest in r["sources_before"].items():
            require(sha(directory / "sources" / (path + ".snapshot")) == digest, "saved input changed")
        if directory.name == "run1-baseline":
            require(not r["accepted"] and "fixture_generate failed" in r["error"], "rejected setup status changed")
            require("effect: basis mismatch" in r["fixture_generate"]["stderr"] and "postgres_version" not in r, "before must fail in fixture, before PG")
            continue
        require(r["accepted"] and "18.6" in r["postgres_version"] and "go1.27.1" in r["go_version"] and "-race" in r["test_build"]["command"], "runtime environment/acceptance changed")
        for path, digest in r["sources_before"].items():
            require(sha(ROOT / path) == digest, "current runtime input changed: " + path)
        rows = events(directory / "tests.jsonl")
        output = "".join(e.get("Output", "") for e in rows) + (directory / "tests-stderr.txt").read_text()
        require(not inventory(rows, "skip") and not any(s in output for s in ["panic:", "DATA RACE", "test timed out", "fixture setup:", "disposable marker"]), "live harness failure/SKIP")
        if directory.name == "run2-baseline":
            require(r["variant"] == "baseline" and r["test"]["exit_code"] == 0 and not inventory(rows, "fail"), "baseline failed")
            require(inventory(rows, "pass") == sorted(["TestAttemptReaderPostgreSQL/" + n for n in CASES] + ["TestAttemptReaderPostgreSQL", "package"]), "baseline receipt inventory changed")
        else:
            variant, case, message, reason = CONTROLS[directory.name]
            require(r["variant"] == variant and r["test"]["exit_code"] == 1 and not inventory(rows, "pass"), "control did not fail")
            require(inventory(rows, "fail") == sorted(["TestAttemptReaderPostgreSQL/" + case, "TestAttemptReaderPostgreSQL", "package"]), "control failure inventory changed")
            require(message in output and (not reason or reason in output), "wrong control reason")
            mutation = r["mutation"]
            path = directory / (Path(mutation["source"]).name + ".snapshot")
            require(sha(path) == mutation["sha256"], "control source changed")
        count = output.count("confirmed parent snapshot barrier holder=")
        require(count == (1 if directory.name in ["run2-baseline", "run8-volatile-wrapper"] else 0), "barrier inventory changed")
        barrier_count += count
        receipts = read(directory / "function-receipts.json")
        require([x["case"] for x in receipts] == CASES, "function receipt inventory changed")
        for receipt in receipts:
            require(receipt["owner"] == "read_kernel_owner" and receipt["definer"] and receipt["config"] == ["search_path=pg_catalog, pg_temp"] and not receipt["public_execute"] and receipt["reader_execute"], "server authority changed")
            require(receipt["volatility"] == ("v" if r["variant"] == "volatile_wrapper" else "s"), "server volatility changed")
            applied = (directory / receipt["applied"]).read_text()
            body = applied.split("AS $$", 1)[1].split("$$;", 1)[0]
            require(hashlib.sha256(body.encode()).hexdigest() == receipt["body_sha256"], "server body receipt changed")
            require(("PERFORM pg_catalog.pg_advisory_xact_lock(97311,1)" in body) == (receipt["case"] == "Snapshot"), "barrier injected outside fixture case")
        receipt_count += len(receipts)
    require(receipt_count == 147 and barrier_count == 2, "receipt/barrier totals changed")
    common = read(HERE / "common/checks.json")
    require(common["accepted"] and common["sources_unchanged"] and common["sources_before"] == common["sources_after"] and len(common["checks"]) == 14 and all(c["accepted"] and c["exit_code"] == 0 for c in common["checks"]), "common checks failed")
    for path, digest in common["sources_before"].items():
        require(sha(ROOT / path) == digest, "shared Go input changed")
    rows = events(HERE / "common/race.stdout.txt")
    require(not inventory(rows, "fail"), "root race failure")
    require(len([e for e in rows if e.get("Action") == "pass" and "Test" not in e]) == 19, "root tested package inventory changed")
    require(len([e for e in rows if e.get("Action") == "pass" and "Test" in e and e["Package"].endswith("/attemptreader")]) == 21, "reader unit receipt inventory changed")
    require([e["Test"] for e in rows if e.get("Action") == "skip" and "Test" in e] == ["TestGroovyRuntimePreservesShellCommand"], "unexpected test SKIP")
    print(json.dumps({"accepted": True, "author_evidence_consistency": True, "live_cases": 21, "live_pass_receipts": 22,
                      "live_controls": 6, "function_receipts": receipt_count, "server_barriers": barrier_count,
                      "unit_pass_receipts": 21, "common_checks": 14, "full_AttemptStore_crypto_C5": False}))


if __name__ == "__main__":
    main()
