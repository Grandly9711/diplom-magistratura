#!/usr/bin/env python3
"""Check the TR-01 run, effective inputs and ordered post-supersession send.

Invoked from the repository after check.py finishes. This evidence auditor
checks recorded TLC results and source drift; it grants no runtime authority.
A missing, changed or semantically different result fails with nonzero exit.
"""

import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    run = HERE / "run"
    result = json.loads((run / "run.json").read_text())
    inputs = json.loads((HERE / "inputs.json").read_text())
    previous = ROOT / "handoff/DISPATCH-GATE-TLA-codex-2026-10-15-evidence/run/run.json"
    assert digest(previous) == inputs["previous_run_sha256"]
    assert json.loads(previous.read_text())["sources_after"] == inputs["previous_formal_sources"]
    assert digest(HERE / "tr01.diff") == inputs["tr01_diff_sha256"]
    assert digest(ROOT / "handoff/RECHECK-claude-dispatch-gate-model-2026-10-15.md") == inputs["peer_recheck_sha256"]
    assert inputs["formal_sources"] == result["sources_after"]
    assert result["accepted"] and result["sources_before"] == result["sources_after"]
    assert [len(result[k]) for k in ["baselines", "mutants", "witnesses"]] == [5, 13, 5]
    for name, expected in result["sources_after"].items():
        assert digest(ROOT / "formal/dispatchgate" / name) == expected, name
    for case in [*result["baselines"], *result["mutants"], *result["witnesses"]]:
        assert case["accepted"] and not case["timeout"] and not case["host_suspended"]
        folder = run / case["name"]
        for name, key in [("DispatchGate.tla", "source_sha256"),
                          ("DispatchGate.cfg", "config_sha256"), ("tlc.txt", "log_sha256")]:
            assert digest(folder / name) == case[key], (case["name"], name)
        log = (folder / "tlc.txt").read_text()
        if case["expected_counterexample"]:
            assert case["exit_code"] == 12
            assert f"Invariant {case['expected_counterexample']} is violated." in log
            assert "Error: The behavior up to this point is:" in log
        else:
            assert case["exit_code"] == 0 and case["states"]["queue"] == 0
            assert "No error has been found" in log
    log = (run / "witness-NoSendAfterSupersession/tlc.txt").read_text()
    states = re.findall(r"State (\d+): <([^>]+)>\n(.*?)(?=\nState \d+:|\n\d[\d,]* states generated|\Z)", log, re.S)
    actions = [state[1].split(" line ", 1)[0] for state in states]
    assert actions == ["Initial predicate", "Prepare", "CommitMarker", "Consume", "ReplaceClaim", "Send"], actions
    before, after = states[-2][2], states[-1][2]
    assert 'state |-> "UseAuthorized"' in before and 'sends |-> 0' in before
    assert 'claim |-> 2, live |-> TRUE, permit |-> TRUE' in before
    assert 'claimAtSend |-> 2' in after and 'sends |-> 1' in after
    assert 'claim |-> 1,\n' in after
    assert 'claim |-> 2, live |-> TRUE, permit |-> FALSE' in after
    go_dir = ROOT / "handoff/DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence"
    go = json.loads((go_dir / "checks.json").read_text())
    assert go["accepted"]
    for name, expected in go["source_hashes"].items():
        assert digest(ROOT / name) == expected, ("Go drift", name)
    docs = ["formal/dispatchgate/README.md", "handoff/REVIEW-RESPONSE-codex-tr01-2026-10-15.md",
            "conformance/dispatchgate/README.md",
            "handoff/REVIEW-codex-b08-admission7-2026-10-15.md",
            "handoff/TASK-claude-tr01-sql-gate-review-2026-10-15.md",
            "handoff/TASK-claude-gate-gr01-gr02-tla-review-2026-10-15.md"]
    for name in docs:
        p = ROOT / name
        for target in re.findall(r"\[[^\]]*\]\(([^\s()]+)\)", p.read_text()):
            if "://" not in target and not target.startswith("#"):
                resolved = (p.parent / target.split("#", 1)[0]).resolve()
                # This report is produced only after all checks succeed below.
                assert resolved == HERE / "audit.json" or resolved.exists(), (name, target)
    for p in [ROOT / "formal/dispatchgate/check.py", Path(__file__)]:
        ast.parse(p.read_text())
    check = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert check.returncode == 0 and check.stdout == check.stderr == ""
    summary = {"accepted": True, "baselines": 5, "formal_mutants": 13, "reachability_witnesses": 5,
               "tr01_actions": actions, "tr01_marker_claim": 1, "tr01_claim_at_send": 2,
               "tlc_run_sha256": digest(run / "run.json"), "go_sources_unchanged": True,
               "inputs_sha256": digest(HERE / "inputs.json"),
               "document_hashes": {name: digest(ROOT / name) for name in docs}, "diff_check_exit_code": 0}
    (HERE / "audit.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("TR-01: 5 baselines / 13 mutants / 5 witnesses, ordered ReplaceClaim -> Send, inputs/links: PASS")


if __name__ == "__main__":
    main()
