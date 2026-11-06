#!/usr/bin/env python3
"""Verify recorded TLC inputs/counterexamples, Go recheck and document links."""

import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    run_dir = HERE / "run"
    r = json.loads((run_dir / "run.json").read_text())
    assert r["accepted"] and r["sources_before"] == r["sources_after"]
    assert len(r["baselines"]) == 5 and len(r["mutants"]) == 13 and len(r["witnesses"]) == 4
    for p, expected in r["sources_after"].items():
        assert digest(ROOT / "formal/dispatchgate" / p) == expected, p
    for case in [*r["baselines"], *r["mutants"], *r["witnesses"]]:
        assert case["accepted"] and not case["timeout"] and not case["host_suspended"]
        folder = run_dir / case["name"]
        for name, key in [("DispatchGate.tla", "source_sha256"), ("DispatchGate.cfg", "config_sha256"), ("tlc.txt", "log_sha256")]:
            assert digest(folder / name) == case[key], (case["name"], name)
        log = (folder / "tlc.txt").read_text()
        if case["expected_counterexample"]:
            assert case["exit_code"] != 0
            assert f"Invariant {case['expected_counterexample']} is violated." in log
        else:
            assert case["exit_code"] == 0 and case["states"]["queue"] == 0
            assert "No error has been found" in log
    go_dir = ROOT / "handoff/DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence"
    go = json.loads((go_dir / "checks.json").read_text())
    mutants = json.loads((go_dir / "mutants/run.json").read_text())
    assert go["accepted"] and mutants["accepted"] and len(mutants["mutants"]) == 19
    assert all(x["killed"] for x in mutants["mutants"])
    for p, expected in go["source_hashes"].items():
        assert digest(ROOT / p) == expected, ("Go source drift", p)
    assert all(c["exit_code"] == 0 for c in go["commands"])
    docs = ["formal/dispatchgate/README.md", "handoff/HANDOFF-codex-dispatch-gate-tla-2026-10-15.md",
            "handoff/REVIEW-RESPONSE-codex-gate-model-gr01-gr02-2026-10-15.md",
            "conformance/dispatchgate/README.md", "handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md"]
    for doc in docs:
        p = ROOT / doc
        text = p.read_text(encoding="utf-8", errors="strict")
        for target in re.findall(r"\[[^\]]*\]\(([^\s()]+)\)", text):
            if "://" not in target and not target.startswith("#"):
                assert (p.parent / target.split("#", 1)[0]).resolve().exists(), (doc, target)
    for p in [ROOT / "formal/dispatchgate/check.py", go_dir / "check.py", go_dir / "run-mutants.py", Path(__file__)]:
        ast.parse(p.read_text())
    check = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert check.returncode == 0 and check.stdout == "" and check.stderr == ""
    result = {"accepted": True, "baselines": 5, "formal_mutants": 13, "reachability_witnesses": 4,
              "go_mutants": 19, "tlc_run_sha256": digest(run_dir / "run.json"),
              "go_checks_sha256": digest(go_dir / "checks.json"),
              "document_hashes": {p: digest(ROOT / p) for p in docs}, "diff_check_exit_code": 0}
    (HERE / "audit.json").write_text(json.dumps(result, indent=2) + "\n")
    print("TLC 5 baselines / 13 mutants / 4 witnesses, Go 19 mutants, hashes and links: PASS")


if __name__ == "__main__":
    main()
