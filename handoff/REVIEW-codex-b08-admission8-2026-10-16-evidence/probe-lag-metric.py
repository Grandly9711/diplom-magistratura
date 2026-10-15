#!/usr/bin/env python3
"""Run the real exploration with synthetic HTTP/clock, without any network.

This review probe distinguishes policy cessation from first clean-response
arrival. It does not simulate Kubernetes or estimate its real cache delay.
"""

import contextlib
import io
import json
from pathlib import Path
import re
import runpy
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
now = [1000.0]
state = {"marker": None, "deleted": False, "after": 0}


class Response:
    def __init__(self, status, body, delay=0):
        self.status, self.body, self.delay = status, body, delay

    def read(self):
        now[0] += self.delay
        return json.dumps(self.body).encode()


class Connection:
    def __init__(self, *args, **kwargs):
        pass

    def request(self, method, path, body=None, headers=None):
        self.requested = method, path, json.loads(body) if body else None

    def getresponse(self):
        method, path, body = self.requested
        if method == "POST" and path.endswith("mutatingadmissionpolicies"):
            expression = body["spec"]["mutations"][0]["jsonPatch"]["expression"]
            state.update(marker=re.search(r"value: '([^']+)'", expression)[1], deleted=False, after=0)
        if method == "DELETE" and ("mutatingadmissionpolicies/" in path or "mutatingadmissionpolicybindings/" in path):
            state["deleted"] = True
        if method == "PATCH" and "dryRun=All" in path:
            if not state["deleted"]:
                return Response(200, {"metadata": {"annotations": {"b08.example.test/map": state["marker"]}}})
            state["after"] += 1
            if state["after"] == 1:
                # Last mutated response arrives at 100ms. In this controlled
                # trace the server stops applying the policy at that instant.
                return Response(200, {"metadata": {"annotations": {"b08.example.test/map": state["marker"]}}}, 0.100)
            # The server's first clean decision is immediate, but its response
            # takes another 869.3ms. The real exploration counts that delay.
            return Response(200, {"metadata": {}}, 0.8693)
        return Response(201 if method == "POST" else 200, {})


def sleep(delay):
    now[0] += delay


def main():
    source = ROOT / "handoff/B08-admission-8-evidence-claude-2026-10-16/exploration/explore-a16-lag.py"
    output = io.StringIO()
    with patch("http.client.HTTPConnection", Connection), patch("time.time", lambda: now[0]), patch("time.sleep", sleep), patch.object(sys, "argv", [str(source), "http://fixture.invalid:18008", "1"]), contextlib.redirect_stdout(output):
        runpy.run_path(str(source), run_name="__main__")
    text = output.getvalue()
    rounds = [json.loads(line.split(": ", 1)[1]) for line in text.splitlines() if " rounds: " in line]
    assert len(rounds) == 2 and all(row[0]["lag_ms"] == 969.3 for row in rounds)
    result = {"accepted": True, "kind": "measurement counterexample; no Kubernetes/network",
              "controlled_policy_cessation_ms": 100, "reported_first_clean_response_ms": 969.3,
              "exploration_output": text}
    (HERE / "lag-metric.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Real exploration metric: reports 969.3ms for synthetic cessation at 100ms; no network")


if __name__ == "__main__":
    main()
