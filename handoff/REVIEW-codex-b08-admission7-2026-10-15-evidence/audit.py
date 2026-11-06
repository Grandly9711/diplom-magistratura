#!/usr/bin/env python3
"""Audit A-15's independent run, exact events and immutable reviewed sources."""

import hashlib
import json
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PEER = ROOT / "handoff/B08-admission-7-evidence-claude-2026-10-15"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_events(log):
    events = []
    for line in log.splitlines():
        m = re.search(r"RAW (A-15 (fresh|stale_rv) in (\S+)) audit event (\{.*\})$", line)
        if m:
            event = json.loads(m[4])
            events.append((m[1], m[2], m[3], event))
    assert len(events) == 6, len(events)
    assert len({event["auditID"] for _, _, _, event in events}) == 6
    assert len({namespace for _, _, namespace, _ in events}) == 3
    summary = []
    for label, variant, namespace, event in events:
        assert event["stage"] == "ResponseComplete" and event["level"] == "RequestResponse"
        assert event["user"]["username"] == "kubernetes-admin"
        assert event["verb"] == "patch"
        assert event["objectRef"]["namespace"] == namespace
        assert event["objectRef"]["resource"] == "deployments"
        assert event["requestObject"]["metadata"]["namespace"] == namespace
        annotation = event.get("annotations", {})
        admission = {k: v for k, v in annotation.items() if not k.startswith("authorization.k8s.io/")}
        response_annotations = event.get("responseObject", {}).get("metadata", {}).get("annotations", {})
        if response_annotations.get("b08.aprime.test/a15-map") == "stripped":
            kind = "MAP"
            assert admission == {}
            # Names are unique per test and present in its admission inventory.
            names = set(re.findall(r"aprime-a15-(?!hook)[0-9a-f]+(?:-binding)?", log))
            assert names and all(name not in json.dumps(event) for name in names)
            assert event["responseStatus"]["code"] == 200
        elif response_annotations.get("b08.aprime.test/a15-webhook") == "stripped":
            kind = "webhook"
            assert len(admission) == 2
            mutation_key = next(k for k in admission if k.startswith("mutation.webhook.admission.k8s.io/round_0_index_"))
            patch_key = "patch." + mutation_key.removeprefix("mutation.")
            mutation, patch = json.loads(admission[mutation_key]), json.loads(admission[patch_key])
            assert mutation["mutated"] and mutation["configuration"] == patch["configuration"]
            assert mutation["webhook"] == patch["webhook"] and patch["patchType"] == "JSONPatch"
            assert any(op.get("op") == "remove" and op.get("path") == "/metadata/resourceVersion" for op in patch["patch"])
            assert event["responseStatus"]["code"] == 200
        else:
            kind = "control"
            assert admission == {}
            assert event["responseStatus"]["code"] == (200 if variant == "fresh" else 409)
        summary.append({"variant": variant, "mutator": kind, "namespace": namespace,
                        "audit_id": event["auditID"], "code": event["responseStatus"]["code"],
                        "request_rv": event["requestObject"]["metadata"]["resourceVersion"],
                        "admission_annotation_count": len(admission),
                        "map_marker_in_response": response_annotations.get("b08.aprime.test/a15-map")})
    assert {(x["variant"], x["mutator"]) for x in summary} == {(v, m) for v in ["fresh", "stale_rv"] for m in ["MAP", "webhook", "control"]}
    return summary


def check_run(folder):
    r = json.loads((folder / "result.json").read_text())
    assert r["sources_unchanged"] and r["source_hashes_before"] == r["source_hashes_after"]
    assert not r["host_suspended"] and not r["run"]["suspended"]
    assert r["stand_up"]["exit"] == r["stand_status"]["exit"] == r["stand_down"]["exit"] == 0
    assert r["state_dir_removed"] and r["rounds"] == 20
    assert r["baseline"]["exit"] == 0 and r["baseline"]["pass"] == 63
    assert r["baseline"]["fail"] == r["baseline"]["skip"] == 0
    assert r["baseline"]["new_tests_passed"] == {"TestAdmissionA15AuditTraces": True}
    for step in [r["stand_up"], r["stand_status"], r["baseline"], r["stand_down"], *r["mutants"]]:
        assert not step["timed_out"] and not step["suspended"]
    text = (folder / "baseline.txt").read_text()
    assert "WARNING: DATA RACE" not in text and "--- FAIL:" not in text and "--- SKIP:" not in text
    assert len(r["mutants"]) == 3
    for mutant in r["mutants"]:
        log = (folder / mutant["log"]).read_text()
        assert mutant["exit"] == 1 and mutant["built"] and mutant["killed_for_expected_reason"]
        assert re.search(mutant["diagnostic"], log) and "--- FAIL: " + mutant["test"] in log
        assert "[build failed]" not in log and "[setup failed]" not in log and "WARNING: DATA RACE" not in log
    return r, extract_events(text)


def main():
    inputs = json.loads((HERE / "inputs.json").read_text())
    for path, expected in inputs["reviewed"].items():
        assert digest(ROOT / path) == expected, ("reviewed file changed", path)
    peer, peer_events = check_run(PEER / "kind")
    own, own_events = check_run(HERE / "kind")
    assert peer["source_hashes_after"] == own["source_hashes_before"]
    for n in [1, 2]:
        rejected = json.loads((PEER / f"kind-run{n}-suspended/result.json").read_text())
        assert rejected["host_suspended"]
    assert digest(PEER / "run-admission7.py") == own["runner_sha256"] == peer["runner_sha256"]
    assert own["base_runner_sha256"] == peer["base_runner_sha256"]
    oracles = (HERE / "oracles.txt").read_text()
    assert "--- FAIL:" not in oracles and "--- SKIP:" not in oracles
    assert all("--- PASS: " + t + " " in oracles for t in ["TestReviewA15WebhookTrace", "TestReviewA15MapTrace", "TestReviewA15LogSelection"])
    assert len(re.findall(r"--- PASS: TestReviewA15\w+/", oracles)) == 21
    assert "test-b08-kind-stand: PASS" in (HERE / "stand-offline.txt").read_text()
    assert (HERE / "vet.txt").read_text() == ""
    check = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert check.returncode == 0 and check.stdout == check.stderr == ""
    out = {"accepted": True, "peer_run3_verified": True, "peer_runs1_2_rejected": True,
           "peer_events": peer_events, "independent_events": own_events,
           "independent_pass": 63, "independent_fail": 0, "independent_skip": 0,
           "semantic_mutants": 3, "offline_oracle_cases": 21,
           "independent_result_sha256": digest(HERE / "kind/result.json"),
           "reviewed_sources_unchanged": True, "diff_check_exit_code": 0}
    (HERE / "checks.json").write_text(json.dumps(out, indent=2) + "\n")
    print("Independent A-15: 63 PASS, 3 semantic mutants, 21 oracle cases; sources/events/cleanup verified")


if __name__ == "__main__":
    main()
