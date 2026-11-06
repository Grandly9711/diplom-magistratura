#!/usr/bin/env python3
"""Audit the saved independent A-14 run and extract its twelve-request matrix.

Run from the repository root after run-admission6.py completes. This reads
reviewed source/diff artifacts and saved logs; it never starts a stand or
edits Claude's slice. A missing trace, source drift, unexpected refusal,
build/setup failure, SKIP, race or mutant diagnostic fails the audit.
Generated JSON is an evidence index, not a runtime completion proof.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
KIND = OUT / "kind"
PEER = ROOT / "handoff/B08-admission-6-evidence-claude-2026-10-15"
TEST = "TestAdmissionA14MutatorChainReinvocation"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    run = json.loads((KIND / "result.json").read_text())
    peer = json.loads((PEER / "kind/result.json").read_text())
    baseline = (KIND / "baseline.txt").read_text()
    require(run["sources_unchanged"], "source drift during run")
    require(run["source_hashes_before"] == run["source_hashes_after"] == peer["source_hashes_before"],
            "independent and peer runs did not use the same sources")
    for path, expected in run["source_hashes_before"].items():
        require(digest(ROOT / path) == expected, f"current source drift: {path}")
    require(run["runner_sha256"] == peer["runner_sha256"] == digest(PEER / "run-admission6.py"),
            "runner drift")
    require(run["base_runner_sha256"] == peer["base_runner_sha256"] ==
            digest(ROOT / "handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py"),
            "base runner drift")
    for step in ("stand_up", "stand_status", "baseline", "stand_down"):
        require(run[step]["exit"] == 0 and not run[step]["timed_out"] and not run[step]["suspended"],
                f"bad step: {step}")
    require(run["state_dir_removed"] and not run["host_suspended"], "cleanup or suspension failure")
    require(run["baseline"]["new_tests_passed"][TEST], "A-14 did not pass")
    require(not re.search(r"--- (FAIL|SKIP):|WARNING: DATA RACE|\[build failed\]|\[setup failed\]", baseline),
            "baseline contains failure, skip or race")
    top = len(re.findall(r"^--- PASS:", baseline, re.M))
    total = len(re.findall(r"--- PASS:", baseline))
    require(top == 32 and total == 62, f"unexpected PASS count: {top} top-level, {total} total")
    require(len(run["mutants"]) == 5, "incomplete mutant set")
    for mutant in run["mutants"]:
        log = (KIND / mutant["log"]).read_text()
        require(mutant["killed_for_expected_reason"] and mutant["exit"] == 1 and mutant["built"],
                f"mutant not killed: {mutant['name']}")
        require(not mutant["timed_out"] and not mutant["suspended"], f"bad mutant run: {mutant['name']}")
        require(re.search(mutant["diagnostic"], log) and f"--- FAIL: {TEST}" in log,
                f"missing diagnostic: {mutant['name']}")
        require(not re.search(r"--- SKIP:|WARNING: DATA RACE|\[build failed\]|\[setup failed\]", log),
                f"non-semantic mutant failure: {mutant['name']}")
        require(len(re.findall(r"--- FAIL:", log)) == 1, f"unrelated failure: {mutant['name']}")

    records = {}
    history = None
    for line in baseline.splitlines():
        if "RAW A-14 webhook calls " in line:
            history = json.loads(line.split("RAW A-14 webhook calls ", 1)[1])
        match = re.search(r"RAW A-14 (fresh|stale_rv|stale_uid|recreated) in (\S+) "
                          r"\((safe|unsafe|control)\) (.+)", line)
        if not match:
            continue
        variant, namespace, chain, payload = match.groups()
        row = records.setdefault((variant, chain), {"variant": variant, "namespace": namespace, "chain": chain})
        if payload.startswith("snapshot before "):
            row["before"] = json.loads(payload[len("snapshot before "):])
        elif payload.startswith("snapshot after "):
            row["after"] = json.loads(payload[len("snapshot after "):])
        elif payload.startswith("request PATCH "):
            path, body = payload[len("request PATCH "):].split(" ", 1)
            row["path"], row["request"] = path, json.loads(body)
        elif payload.startswith("answer HTTP "):
            code, answer = payload[len("answer HTTP "):].split(" ", 1)
            row["code"], row["answer"] = int(code), json.loads(answer)
    require(len(records) == 12 and history is not None, "incomplete A-14 evidence")
    matrix = []
    for key in sorted(records):
        row = records[key]
        variant, chain = key
        require(all(field in row for field in ("before", "after", "request", "answer", "code")),
                f"incomplete row: {key}")
        sent, before, after = (row[field]["metadata"] for field in ("request", "before", "after"))
        expect = 403 if chain == "unsafe" else 200 if chain == "safe" or variant == "fresh" else 422 if variant == "stale_uid" else 409
        require(row["code"] == expect, f"unexpected status: {key}")
        require(after["uid"] == before["uid"], f"stored UID changed: {key}")
        if variant in ("stale_uid", "recreated"):
            require(sent["uid"] != before["uid"], f"UID not stale: {key}")
        if variant in ("stale_rv", "recreated"):
            require(sent["resourceVersion"] != before["resourceVersion"], f"RV not stale: {key}")
        calls = [c for c in history if not c["DryRun"] and c["Namespace"] == row["namespace"]
                 and c["Name"] == sent["name"]]
        require((not calls) == (chain == "control"), f"bad invocation oracle: {key}")
        require(all(c["SawMap"] == "before-webhook" and c["SawRV"] is False for c in calls),
                f"wrong order or RV seen: {key}")
        if chain == "safe":
            require(after["annotations"]["b08.aprime.test/a14-map"] == "after-webhook"
                    and after["annotations"]["b08.aprime.test/a14-webhook"] == "1", f"no reinvocation marker: {key}")
        if chain == "unsafe":
            require("JSON Patch" in row["answer"]["message"] and "policy '" in row["answer"]["message"],
                    f"wrong refusal: {key}")
        row["real_calls"] = calls
        matrix.append(row)
    (OUT / "a14-matrix.json").write_text(json.dumps({"requests": matrix, "webhook_history": history}, indent=2) + "\n")

    gates = json.loads((OUT / "gate-results.json").read_text())
    require(all(g["exit"] == 0 for g in gates) and not (OUT / "gofmt.txt").read_text(), "gate failure")
    require(subprocess.run(["sha256sum", "--check", str(OUT / "sources.sha256")], cwd=ROOT,
                           stdout=subprocess.DEVNULL).returncode == 0, "reviewed manifest drift")
    summary = {"accepted": True, "pass": total, "top_level_pass": top, "subtest_pass": total - top,
               "fail": 0, "skip": 0, "mutants_killed": len(run["mutants"]), "requests": len(matrix),
               "dry_calls": sum(c["DryRun"] for c in history), "real_calls": sum(not c["DryRun"] for c in history),
               "sources_match_peer_run": True, "runner_sha256": run["runner_sha256"],
               "audit_sha256": digest(Path(__file__)),
               "cleanup": run["state_dir_removed"], "host_suspended": run["host_suspended"],
               "run": run["run"], "gate_results": gates}
    (OUT / "acceptance-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
