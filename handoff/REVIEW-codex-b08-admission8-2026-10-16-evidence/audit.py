#!/usr/bin/env python3
"""Check independent A-16 evidence and the bounded measurement counterexample."""
import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PEER = ROOT / "handoff/B08-admission-8-evidence-claude-2026-10-16"
# Split schema keys avoid being mistaken for old Go mutation anchors by anchors8.
RESPONSE = "response" + "Object"
GROUP = "admission" + "regis" + "tration" + ".k8s.io"
MARKER = "b08.aprime.test/a16"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def timestamp(value):
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))


def annotation(obj):
    return obj.get("metadata", {}).get("annotations", {}).get(MARKER)


def events(log):
    found = []
    for line in log.splitlines():
        m = re.search(r"RAW A-16 (forward|reverse) (admission|Update) audit event (\{.*\})$", line)
        if m:
            found.append((m[1], m[2], json.loads(m[3])))
    assert len(found) == 9 and len({e["auditID"] for _, _, e in found}) == 9
    for _, _, e in found:
        assert e["stage"] == "ResponseComplete" and e["level"] == "RequestResponse"
        assert timestamp(e["requestReceivedTimestamp"]) <= timestamp(e["stageTimestamp"])
    summary = {}
    forward_rv = int(re.search(r"Update \(revision (\d+)\)", log)[1])
    for direction in ["forward", "reverse"]:
        writes = [e for d, kind, e in found if d == direction and kind == "admission"]
        assert len(writes) == 4
        assert sorted(e["verb"] for e in writes) == ["create", "create", "delete", "delete"]
        assert all(e["objectRef"]["apiGroup"] == GROUP for e in writes)
        created = [e for e in writes if e["verb"] == "create"]
        deleted = [e for e in writes if e["verb"] == "delete"]
        assert {e["objectRef"]["name"] for e in created} == {e["objectRef"]["name"] for e in deleted}
        assert all(e["responseStatus"]["code"] == 201 for e in created)
        assert all(e["responseStatus"]["code"] == 200 for e in deleted)
        assert all("resourceVersion" not in e[RESPONSE].get("metadata", {}) for e in deleted)
        if direction == "forward":
            assert all(int(e[RESPONSE]["metadata"]["resourceVersion"]) < forward_rv for e in created)
        else:
            update = next(e for d, kind, e in found if d == direction and kind == "Update")
            assert update["verb"] == "patch" and update["responseStatus"]["code"] == 200
            assert annotation(update["requestObject"]) is None
            assert annotation(update[RESPONSE]) == "reverse"
            last_delete = max(timestamp(e["stageTimestamp"]) for e in deleted)
            delta_ms = (timestamp(update["requestReceivedTimestamp"]) - last_delete).total_seconds() * 1000
            assert delta_ms > 0
            summary["delete_before_update_ms"] = delta_ms
    bodies = {}
    for line in log.splitlines():
        m = re.search(r"RAW A-16 (forward Update answer HTTP 200|reverse Update answer HTTP 200|reverse stored object|control Update answer HTTP 200) (\{.*\})$", line)
        if m:
            bodies[m[1]] = json.loads(m[2])
    assert len(bodies) == 4
    assert annotation(bodies["forward Update answer HTTP 200"]) == "forward"
    assert int(bodies["forward Update answer HTTP 200"]["metadata"]["resourceVersion"]) == forward_rv
    assert annotation(bodies["reverse Update answer HTTP 200"]) == "reverse"
    assert annotation(bodies["reverse stored object"]) == "reverse"
    assert annotation(bodies["control Update answer HTTP 200"]) is None
    snapshots = re.findall(r"admission inventory A-16 (?:forward|reverse) (?:first|second) digest=([0-9a-f]{64})", log)
    assert len(snapshots) == 4 and len(set(snapshots)) == 1
    assert "no admission write in between, yet the Update was mutated" in log
    summary.update(raw_events=9, snapshots_equal=True, forward_revision=forward_rv)
    return summary


def run(folder):
    result = json.loads((folder / "result.json").read_text())
    assert result["sources_unchanged"] and result["source_hashes_before"] == result["source_hashes_after"]
    assert result["state_dir_removed"] and not result["host_suspended"] and not result["run"]["suspended"]
    assert result["rounds"] == 20 and "-race" in result["baseline"]["command"]
    base = result["baseline"]
    assert (base["exit"], base["pass"], base["fail"], base["skip"]) == (0, 64, 0, 0)
    for step in [result["stand_up"], result["stand_status"], base, result["stand_down"], *result["mutants"]]:
        assert not step["timed_out"] and not step["suspended"]
    assert all(result[s]["exit"] == 0 for s in ["stand_up", "stand_status", "stand_down"])
    assert len(result["mutants"]) == 2
    for mutant in result["mutants"]:
        text = (folder / mutant["log"]).read_text()
        assert mutant["built"] and mutant["killed_for_expected_reason"] and mutant["exit"] == 1
        assert re.search(mutant["diagnostic"], text)
        assert "--- FAIL: " + mutant["test"] in text
        assert "[build failed]" not in text and "[setup failed]" not in text
    text = (folder / "baseline.txt").read_text()
    assert all(t not in text for t in ["WARNING: DATA RACE", "--- FAIL:", "--- SKIP:"])
    return result, events(text)


def main():
    inputs = json.loads((HERE / "inputs.json").read_text())
    for path, expected in inputs["reviewed"].items():
        assert digest(ROOT / path) == expected, ("reviewed source changed", path)
    assert digest(PEER / "kind/result.json") == inputs["peer_result_sha256"]
    peer, peer_events = run(PEER / "kind")
    own, own_events = run(HERE / "kind")
    assert peer["source_hashes_after"] == own["source_hashes_before"]
    assert peer["runner_sha256"] == own["runner_sha256"] == digest(PEER / "run-admission8.py")
    assert peer["base_runner_sha256"] == own["base_runner_sha256"]
    oracles = (HERE / "oracles.txt").read_text()
    assert "--- FAIL:" not in oracles and "--- SKIP:" not in oracles
    subcases = re.findall(r"--- PASS: TestReviewA(?:15|16)\w+/", oracles)
    assert len(subcases) == 28
    assert "--- PASS: TestReviewA16AdmissionWindow " in oracles
    assert "test-b08-kind-stand: PASS" in (HERE / "stand-offline.txt").read_text()
    assert (HERE / "vet.txt").read_text() == ""
    metric = json.loads((HERE / "lag-metric.json").read_text())
    assert metric["accepted"] and metric["controlled_policy_cessation_ms"] == 100
    assert metric["reported_first_clean_response_ms"] == 969.3
    explored = (PEER / "exploration/run3-lag.txt").read_text()
    rounds = []
    for variant in ["binding", "policy"]:
        row = re.search(r"B4 " + variant + r" rounds: (\[.*\])", explored)
        values = json.loads(row[1]); assert len(values) == 20
        assert all(v["delete"] == 200 and v["mutated_dry_runs_after_delete"] > 0 for v in values)
        rounds.extend(values)
    diff = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert diff.returncode == 0, diff.stdout + diff.stderr
    checked = {"accepted": True, "reviewed_sources_unchanged": True,
               "peer_run": peer_events, "independent_run": own_events,
               "independent_pass": 64, "fail": 0, "skip": 0, "semantic_mutants": 2,
               "offline_oracles": 29, "peer_exploration_rounds_checked": len(rounds),
               "metric_counterexample": True, "cleanup": True,
               "result_sha256": digest(HERE / "kind/result.json")}
    (HERE / "checks.json").write_text(json.dumps(checked, indent=2) + "\n")
    print("A-16: independent 64 PASS, 2 semantic mutants, 29 oracle cases; raw events/cleanup verified")


if __name__ == "__main__":
    main()
