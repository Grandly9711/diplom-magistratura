#!/usr/bin/env python3
"""Audit finalization-query source, RED, overlays and the successful Go gate.

An operator runs Python -I -B after the recorded author tests. Verify exact
snapshot bytes, unchanged inherited Go sources and named mutant failures.
Write checks.json in this evidence directory. No Docker or external I/O is
performed; stored logs are not independent review or authenticity proof.
"""

import ast
import collections
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "aa38bd8"
OWN_GO = {"internal/aprime/application/" + name for name in
          ["finalization_ports.go", "finalization_queries.go", "finalization_queries_test.go", "doc.go"]}


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


spec = importlib.util.spec_from_file_location("finalization_query_controls", HERE / "run-mutants.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
run = read(HERE / "mutants-run1/run.json")
assert run["accepted"] and run["sources_unchanged"] and not run["host_suspended"]
assert run["sources_before"] == run["sources_after"] == runner.sources()
for path in run["sources_before"]:
    if path not in OWN_GO and path != str((HERE / "run-mutants.py").relative_to(ROOT)):
        assert subprocess.check_output(["git", "show", BASE + ":" + path], cwd=ROOT) == (ROOT / path).read_bytes(), path
assert run["baseline"]["exit_code"] == 0
assert "\nPASS\n" in (HERE / "mutants-run1/baseline.log").read_text()
records = {record["name"]: record for record in run["mutants"]}
assert len(records) == len(runner.MUTANTS) == 16
source = runner.SOURCE.read_text()
for name, selection, diagnostic, edits in runner.MUTANTS:
    changed = source
    for needle, replacement in edits:
        assert changed.count(needle) == 1, name
        changed = changed.replace(needle, replacement)
    expected = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True),
                       fromfile=str(runner.SOURCE.relative_to(ROOT)), tofile=name + ".go"))
    directory = HERE / "mutants-run1"
    assert (directory / (name + ".diff")).read_text() == expected, name
    output = (directory / (name + ".log")).read_text()
    assert records[name]["exit_code"] == 1 and records[name]["killed"], name
    assert records[name]["command"][records[name]["command"].index("-run") + 1] == selection
    assert diagnostic in output and "--- FAIL: TestWitnessFinalization" in output, name
    assert not any(word in output for word in ["[build failed]", "WARNING: DATA RACE", "panic:", "test timed out"]), name

red = read(HERE / "red-before-check/results.json")
assert red["accepted"] and [case["exit_code"] for case in red["cases"]] == [0, 1]
for path, expected in red["source_sha256"].items():
    assert sha(HERE / "red-before-check" / red["snapshots"][path]) == expected, path
assert "foreign or missing selected signature check accepted: <nil>" in (HERE / "red-before-check/foreign-check.log").read_text()
rejected = (HERE / "go-gate-before-snapshot-rename.log").read_text()
assert "red-before-check/internal/aprime/application" in rejected and "undefined:" in rejected
assert not list((HERE / "red-before-check").rglob("*.go"))

log = HERE / "go-test.jsonl"
events = [json.loads(line) for line in log.read_text().splitlines()]
assert not any(event.get("Action") == "fail" for event in events)
assert not any("WARNING: DATA RACE" in event.get("Output", "") for event in events)
summary = collections.defaultdict(collections.Counter)
for event in events:
    action = event.get("Action")
    if action in ("pass", "fail", "skip"):
        kind = "test" if "Test" in event else "package"
        summary[event["Package"]][kind + "_" + action] += 1
        if kind == "test" and "/" not in event["Test"]:
            summary[event["Package"]]["top_level_" + action] += 1
new_tests = {event["Test"] for event in events if event.get("Action") == "pass"
             and event.get("Test", "").startswith("TestWitnessFinalization") and "/" not in event["Test"]}
new_pass_events = sum(event.get("Action") == "pass" and event.get("Test", "").startswith("TestWitnessFinalization") for event in events)
assert len(new_tests) == 10 and summary["pipeline-tool/internal/aprime/application"]["top_level_pass"] == 28

docs = [ROOT / "README.md", ROOT / "handoff/WIP-codex-finalization-query-2026-10-16.md",
        ROOT / "handoff/HANDOFF-codex-finalization-query-2026-10-16.md"]
owned = [*(ROOT / path for path in sorted(OWN_GO)), *docs, Path(__file__).resolve(), HERE / "run-mutants.py"]
links = 0
for path in owned:
    text = path.read_text()
    assert text.endswith("\n") and not text.endswith("\n\n"), path
    assert all(line.rstrip() == line for line in text.splitlines()), path
    if path.suffix == ".py":
        ast.parse(text, filename=str(path))
    if path.suffix == ".md":
        for link in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
            if link.startswith(("http:", "https:", "mailto:", "#")):
                continue
            target = (path.parent / link.split("#")[0]).resolve()
            assert target == HERE / "checks.json" or target.exists(), (path, link)
            links += 1
frozen = [str(path.relative_to(ROOT)) for path in (ROOT / "sql").rglob("*.sql")]
frozen += ["conformance/operationstore/postgresql/" + name for name in ["check.py", "journal.py", "finalize.py", "finalize_recovery.py"]]
for path in frozen:
    assert subprocess.check_output(["git", "show", BASE + ":" + path], cwd=ROOT) == (ROOT / path).read_bytes(), path
report = {"accepted": True, "author_self_review": True, "base_commit": BASE,
          "red": {"baseline_exit_code": 0, "foreign_check_exit_code": 1},
          "new_test_groups": len(new_tests), "new_pass_events_including_subtests": new_pass_events,
          "mutants": 16, "mutation_seconds": run["monotonic_seconds"], "sources_unchanged": True,
          "go_version": subprocess.check_output(["go", "version"], text=True).strip(),
          "go_test_exit_code": 0, "go_test_log_sha256": sha(log), "go_summary": dict(sorted(summary.items())),
          "author_observed_build_exit_code": 0, "author_observed_vet_exit_code": 0, "author_observed_gofmt_empty": True,
          "auditor_reruns_go_tests_build_or_vet": False,
          "rejected_gate": "partial .go evidence package; preserved log, renamed byte-identical snapshots",
          "local_links": links, "sql_and_runners_unchanged": frozen,
          "full_FZ_matrix_run": False, "actual_authentication_or_lease_tested": False,
          "crypto_or_sql_adapter_implemented": False,
          "input_sha256": {str(path.relative_to(ROOT)): sha(path) for path in owned}}
(HERE / "checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print("Finalization query: RED reproduced, 10 groups GREEN, 16 named variants caught; inherited Go/SQL inputs unchanged")
