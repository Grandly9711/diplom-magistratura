#!/usr/bin/env python3
"""Check archived author evidence, reproduced findings, fixes and current gates.

Old packets remain byte-identical historical results on frozen source. Their
original auditors intentionally require the old source; this entry point checks
both archived inputs and fresh post-fix runs, without rewriting old checks.json.
This verifies local evidence consistency, not independent security acceptance.
"""

import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def clean_failure(log):
    assert not any(s in log for s in ["[build failed]", "WARNING: DATA RACE", "panic:", "test timed out", "fixture setup:", "--- SKIP:"])


def verify_controls(run_dir, module, source, expected_inputs, model):
    run = read(run_dir / "run.json")
    assert run["accepted"] and run["sources_unchanged"] and not run["host_suspended"]
    assert run["sources_before"] == run["sources_after"] == expected_inputs
    baseline = (run_dir / "baseline.log").read_text()
    assert run["baseline"]["exit_code"] == 0 and "\nPASS\n" in baseline
    clean_failure(baseline)
    assert "--- FAIL:" not in baseline
    assert len(run["mutants"]) == len(module.MUTANTS) == 16
    cases = [("", run["mutants"], module.MUTANTS)]
    if model:
        cases.append(("red-", [run["red_control"]], module.MUTANTS[:1]))
    for prefix, records, definitions in cases:
        for record, (name, selector, diagnostic, edits) in zip(records, definitions, strict=True):
            assert record["name"] == name and record["exit_code"] == 1 and record["killed"]
            changed = source
            for needle, replacement in edits:
                assert changed.count(needle) == 1
                changed = changed.replace(needle, replacement)
            diff = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile=str(module.SOURCE.relative_to(ROOT)), tofile=name + ".go"))
            assert (run_dir / (prefix + name + ".diff")).read_text() == diff
            if model:
                assert record["changed_sha256"] == hashlib.sha256(changed.encode()).hexdigest()
                selector = "^" + module.TEST + "$/^" + selector + "$"
            command = record["command"]
            assert command[command.index("-run") + 1] == selector
            log = (run_dir / (prefix + name + ".log")).read_text()
            assert diagnostic in log and "--- FAIL: " in log
            clean_failure(log)
    return baseline


def main():
    frozen = read(HERE / "before.json")
    snapshot = lambda p: HERE / "before" / (p + ".snapshot")
    for path, digest in frozen["inputs"].items():
        assert sha(snapshot(path)) == digest, path
    for path, digest in frozen["archives"].items():
        assert sha(ROOT / path) == digest, "archived evidence changed: " + path
    fixes = []
    for path in sorted(frozen["inputs"]):
        old, current = snapshot(path).read_text(), (ROOT / path).read_text()
        # README is documentary evidence of that acceptance, not a runtime
        # input. The owner later edited it in 84183f3 (merged in ebb01e0).
        # Verify the accepted documentary diff at its immutable revision;
        # all other inputs and every runtime source still use current bytes.
        if path == "README.md":
            current = subprocess.check_output(["git", "show", "4c829cb:README.md"], cwd=ROOT, text=True)
        fixes.extend(difflib.unified_diff(old.splitlines(True), current.splitlines(True), fromfile="before/" + path, tofile="after/" + path))
    assert (HERE / "fixes.diff").read_text() == "".join(fixes)

    app_packet = ROOT / "handoff/FINALIZATION-QUERY-codex-2026-10-16-evidence"
    model_packet = ROOT / "handoff/FINALIZATION-READ-CONFORMANCE-codex-2026-10-17-evidence"
    app_runner = load(app_packet / "run-mutants.py", "app_controls")
    model_runner = load(model_packet / "run-mutants.py", "read_controls")
    for packet, module, model in [(app_packet, app_runner, False), (model_packet, model_runner, True)]:
        old = read(packet / "mutants-run1/run.json")
        expected = {p: sha(snapshot(p)) for p in old["sources_before"]}
        verify_controls(packet / "mutants-run1", module, snapshot(str(module.SOURCE.relative_to(ROOT))).read_text(), expected, model)

    app_baseline = verify_controls(HERE / "application-controls", app_runner, app_runner.SOURCE.read_text(), app_runner.sources(), False)
    model_baseline = verify_controls(HERE / "read-controls", model_runner, model_runner.SOURCE.read_text(), model_runner.sources(), True)
    groups = ["ReopenOutcomes", "CurrentClaim", "ClosedWork", "ExactAuthority", "ReadErrors", "Cancellation", "AuthoritativeJournal", "DetachedSnapshots", "ConcurrentReads", "MultipleAttempts"]
    for group in groups:
        assert "--- PASS: " + model_runner.TEST + "/" + group + " " in model_baseline

    review = load(HERE / "review.py", "adversarial_review")
    for phase, expected_codes in [("before", [1, 0]), ("after", [0, 1, 1, 1])]:
        directory = HERE / ("review-" + phase)
        result = read(directory / "run.json")
        assert result["accepted"] and result["sources_unchanged"]
        assert result["inputs_before"] == result["inputs_after"]
        for path, digest in result["inputs_before"].items():
            actual = snapshot(path) if phase == "before" and path in frozen["inputs"] else ROOT / path
            assert sha(actual) == digest, (phase, path)
        assert [c["exit_code"] for c in result["cases"]] == expected_codes
        tests = (snapshot(review.TESTS) if phase == "before" else ROOT / review.TESTS).read_text()
        if "func TestWitnessFinalizationActorClaimHistory(" not in tests:
            tests += review.ACTOR_TEST
        model = (snapshot(review.MODEL) if phase == "before" else ROOT / review.MODEL).read_text()
        source = (ROOT / review.APP).read_text()
        overlays = [{review.TESTS: tests}, {review.MODEL: model.replace("\treturn snapshot, nil\n", review.PREFIX_MUTANT + "\treturn snapshot, nil\n")}]
        if phase == "after":
            overlays += [{review.APP: source.replace("r.Epoch > key.Epoch || ", "")},
                         {review.APP: source.replace("(r.Epoch == key.Epoch && r.WorkerID != key.WorkerID) || ", "")}]
        for case, overlay in zip(result["cases"], overlays, strict=True):
            assert case["passed"] and case["overlay_sha256"] == {p: hashlib.sha256(s.encode()).hexdigest() for p, s in overlay.items()}
            log = (directory / (case["name"] + ".log")).read_text()
            assert case["diagnostic"] in log
            clean_failure(log)
            for index, (path, changed) in enumerate(overlay.items()):
                original = (snapshot(path) if phase == "before" else ROOT / path).read_text()
                diff = "".join(difflib.unified_diff(original.splitlines(True), changed.splitlines(True), fromfile=path, tofile=case["name"] + ".go"))
                assert (directory / (case["name"] + "-" + str(index) + ".diff")).read_text() == diff
        actor = (directory / "actor-history.log").read_text()
        assert "--- PASS: TestWitnessFinalizationActorClaimHistory/older-actor " in actor
        marker = "--- FAIL: " if phase == "before" else "--- PASS: "
        for name in ["future-epoch", "other-worker-same-epoch"]:
            assert marker + "TestWitnessFinalizationActorClaimHistory/" + name + " " in actor
        if phase == "after":
            assert "--- FAIL: " + model_runner.TEST + "/MultipleAttempts" in (directory / "whole-attempt-prefix-dropped.log").read_text()

    replay_dir = HERE / "frozen-replay"
    replay = read(replay_dir / "frozen-replay.json")
    replay_run = read(replay_dir / "run.json")
    assert replay["accepted"] and replay["temporary_tree_removed"] and not replay["working_sources_edited"]
    assert replay["copied_inputs"] == frozen["inputs"] and replay["subprocess_exit_code"] == 0
    assert replay_run["accepted"] and replay_run["sources_unchanged"]
    assert replay_run["inputs_before"] == replay_run["inputs_after"] == read(HERE / "review-before/run.json")["inputs_before"]
    assert [c["exit_code"] for c in replay_run["cases"]] == [1, 0]
    for case in replay_run["cases"]:
        log = (replay_dir / (case["name"] + ".log")).read_text()
        assert case["passed"] and case["diagnostic"] in log
        clean_failure(log)

    changed_go = sorted(p for p, digest in frozen["inputs"].items() if p.endswith(".go") and sha(ROOT / p) != digest)
    assert changed_go == sorted([review.APP, review.TESTS, "internal/aprime/application/finalization_ports.go", "conformance/finalizationstore/suite.go", "conformance/finalizationstore/scenarios.go"])
    gate = read(HERE / "go-gate.json")
    assert gate["accepted"] and [s["name"] for s in gate["steps"]] == ["build", "vet", "gofmt", "race"]
    for step in gate["steps"]:
        assert step["exit_code"] == 0 and sha(HERE / step["log"]) == step["sha256"]
    assert (HERE / "gofmt.log").read_text() == ""
    raw = (HERE / "go-test.jsonl").read_text()
    events = [json.loads(line) for line in raw.splitlines()]
    assert not any(e.get("Action") == "fail" for e in events) and "WARNING: DATA RACE" not in raw
    packages = sorted(e["Package"] for e in events if e.get("Action") == "pass" and "Test" not in e)
    assert "pipeline-tool/conformance/finalizationstore" in packages
    app_tests = [e["Test"] for e in events if e.get("Action") == "pass" and e.get("Package") == "pipeline-tool/internal/aprime/application" and "Test" in e and "/" not in e["Test"]]
    assert len(app_tests) == 29 and sum(t.startswith("TestWitnessFinalization") for t in app_tests) == 11
    test_skips = [e["Test"] for e in events if e.get("Action") == "skip" and "Test" in e]
    assert test_skips == ["TestGroovyRuntimePreservesShellCommand"]
    assert subprocess.run(["git", "diff", "--exit-code", "aa38bd8", "--", "sql"], cwd=ROOT, capture_output=True).returncode == 0
    ignored = subprocess.check_output(["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--", str(HERE.relative_to(ROOT))], cwd=ROOT, text=True)
    assert not [p for p in ignored.splitlines() if "__pycache__" not in p]
    assert not list(HERE.rglob("*.go"))
    report = {"accepted": True, "author_self_review": True, "independent_review": False, "base": "aa38bd8",
              "findings_closed": ["FQR-01", "FQR-02"], "frozen_inputs": len(frozen["inputs"]),
              "original_findings_reproduced_on_frozen_tree": True,
              "archived_files_unchanged": len(frozen["archives"]), "changed_go": changed_go,
              "application_groups": 11, "application_controls": 18, "application_pass_events": sum("--- PASS:" in s and "TestWitnessFinalization" in s for s in app_baseline.splitlines()),
              "read_groups": len(groups), "read_controls": 17, "read_pass_events": model_baseline.count("--- PASS:"),
              "tested_packages": packages, "application_top_level": len(app_tests), "test_skips": test_skips,
              "go_version": gate["go_version"], "current_sources": review.inputs(), "gate": gate,
              "sql_crypto_credentials_clock_C5_tested": False}
    (HERE / "checks.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({p: v for p, v in report.items() if p not in ["current_sources", "gate", "tested_packages"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
