#!/usr/bin/env python3
"""Audit SQL-kernel evidence without contacting Docker or any database.

Run after check.py and input archiving. Exact sources, semantic mutant inputs,
SQLSTATE transcripts and observed lock edges are required; drift or incomplete
results fail closed. This is evidence validation, not a runtime verifier.
"""

import ast
from collections import Counter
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
    folder = HERE / "run3"
    result = json.loads((folder / "run.json").read_text())
    inputs = json.loads((HERE / "inputs.json").read_text())
    assert result["accepted"] and result["cleanup"] and not result["host_suspended"]
    assert result["sources_unchanged"] and result["sources_before"] == result["sources_after"]
    assert inputs["sources"] == result["sources_after"]
    assert inputs["cleanup_probe_sha256"] == digest(HERE / "probe-start-reply-loss.py")
    for name, expected in result["sources_after"].items():
        assert digest(ROOT / name) == expected, ("source drift", name)
    assert digest(HERE / "check.py.snapshot") == result["sources_after"]["conformance/dispatchgate/postgresql/check.py"]
    for name, expected in inputs["references"].items():
        assert digest(ROOT / name) == expected, ("reference drift", name)
    tree = ast.parse((ROOT / "conformance/dispatchgate/postgresql/check.py").read_text())
    assignments = {node.targets[0].id: node.value for node in tree.body
                   if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    mutants = ast.literal_eval(assignments["MUTANTS"])
    cases = [item.elts[0].value for item in assignments["CASES"].elts]
    assert len(cases) == 17 and len(mutants) == 7
    assert result["image"] == ast.literal_eval(assignments["IMAGE"])
    assert result["image"] in result["image_repo_digests"] and "PostgreSQL 18.6 " in result["postgres_version"]
    assert [r["name"] for r in result["baselines"]] == cases
    assert all(r["accepted"] for r in result["baselines"])
    assert len(result["mutants"]) == len(mutants)
    source = (ROOT / "sql/dispatchgate/001_gate.sql").read_text()
    assert (folder / "001_gate.sql").read_text() == source
    assert digest(folder / "roles.sql") == result["sources_after"]["sql/dispatchgate/roles.sql"]
    for record, (name, target, diagnostic, edits) in zip(result["mutants"], mutants):
        assert record["built"] and record["killed"] and not record["accepted"]
        assert record["mutant"] == name and record["name"] == target
        assert diagnostic in record["oracle_failure"]
        changed = source
        for needle, replacement in edits:
            assert changed.count(needle) == 1
            changed = changed.replace(needle, replacement)
        assert (folder / ("mutant-" + name) / "001_gate.sql").read_text() == changed
        case = json.loads((folder / ("mutant-" + name) / "case/result.json").read_text())
        assert not case["accepted"] and case["oracle_failure"] == record["oracle_failure"]
    counts = Counter()
    barriers = []
    for record in result["baselines"]:
        directory = folder / "baseline" / record["name"]
        assert json.loads((directory / "result.json").read_text()) == record
        transcript = json.loads((directory / "sessions.json").read_text())
        counts.update(row["sqlstate"] for row in transcript)
        for edge in record["observed_lock_barriers"]:
            assert edge["blocker"] in edge["blockers"] and edge["wait"] == "Lock"
            assert edge["blocker"] != edge["waiter"]
            barriers.append({"case": record["name"], **edge})
    expected_barriers = {"sql01_marker_first": 1, "sql02_close_first": 1, "rollback_marker": 1,
                         "fresh_lease_after_wait": 1, "sql07_parent_before_claim": 2,
                         "sql07_cancel": 1, "shared_cluster_scopes": 1, "disconnect_before_commit": 1}
    for case, expected in expected_barriers.items():
        assert sum(row["case"] == case for row in barriers) == expected
    assert all(counts[code] for code in ["00000", "42501", "PGA01", "PGA02", "PGA03", "23514", "57014"])
    assert set(counts) <= {"00000", "42501", "PGA01", "PGA02", "PGA03", "23514", "57014"}
    commands = json.loads((folder / "commands.json").read_text())
    assert all(command["exit_code"] == 0 for command in commands)
    start = next(command["command"] for command in commands if command["command"][:2] == ["docker", "run"])
    assert start[start.index("--network") + 1] == "none"
    assert not any(arg in start for arg in ["-p", "--publish", "--mount", "-v", "--volume"])
    assert commands[-1]["command"] == ["docker", "rm", "--force", "--volumes", result["container"]]
    historical = json.loads((HERE / "run1/run.json").read_text())
    assert historical["accepted"] and historical["cleanup"] and len(historical["baselines"]) == 15
    previous = json.loads((HERE / "run2/run.json").read_text())
    assert previous["accepted"] and previous["cleanup"] and len(previous["baselines"]) == 17
    assert digest(HERE / "check.py.run2.snapshot") == previous["sources_after"]["conformance/dispatchgate/postgresql/check.py"]
    cleanup = json.loads((HERE / "start-reply-loss/result.json").read_text())
    assert cleanup["accepted"] and cleanup["old"]["fault_exercised"] and cleanup["new"]["fault_exercised"]
    assert cleanup["old"]["cleanup_reported"] and not cleanup["old"]["actually_absent"]
    assert cleanup["old"]["absent_after_repair"] and cleanup["new"]["actually_absent"]
    assert cleanup["old"]["repair_cleanup"] and cleanup["new"]["absent_after_repair"]
    assert cleanup["new"]["source_sha256"] == result["sources_after"]["conformance/dispatchgate/postgresql/check.py"]
    assert cleanup["old"]["source_sha256"] == digest(HERE / "check.py.run2.snapshot")
    docs = ["sql/dispatchgate/README.md", "handoff/HANDOFF-codex-dispatch-gate-sql-2026-10-16.md",
            "handoff/TASK-claude-dispatch-gate-sql-review-2026-10-16.md",
            "handoff/WIP-codex-dispatch-gate-sql-2026-10-16.md"]
    for name in docs:
        path = ROOT / name
        for target in re.findall(r"\[[^\]]*\]\(([^\s()]+)\)", path.read_text()):
            if "://" not in target and not target.startswith("#"):
                resolved = (path.parent / target.split("#", 1)[0]).resolve()
                assert resolved == HERE / "audit.json" or resolved.exists(), (name, target)
    for name in [*result["sources_after"], *docs]:
        value = (ROOT / name).read_text(encoding="utf-8", errors="strict")
        assert value.endswith("\n") and not any(line.rstrip() != line for line in value.splitlines()), name
    check = subprocess.run(["git", "diff", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert check.returncode == 0 and check.stdout == check.stderr == ""
    ast.parse(Path(__file__).read_text())
    audit = {"accepted": True, "baselines": 17, "semantic_mutants": 7, "observed_lock_edges": barriers,
             "baseline_sqlstate_counts": dict(sorted(counts.items())), "cleanup": True,
             "postgres_version": result["postgres_version"].strip(), "image": result["image"],
             "sources": result["sources_after"], "run_sha256": digest(folder / "run.json"),
             "inputs_sha256": digest(HERE / "inputs.json"), "diff_check_exit_code": 0,
             "lost_docker_reply_probe": True,
             "cleanup_probe_sha256": digest(HERE / "start-reply-loss/result.json"),
             "documents": {name: digest(ROOT / name) for name in docs},
             "artifacts": {str(p.relative_to(HERE)): digest(p) for p in sorted(folder.rglob("*")) if p.is_file()}}
    (HERE / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    print(f"SQL kernel: 17 baseline / 7 mutants / {len(barriers)} observed lock edges; hashes, SQLSTATE and cleanup: PASS")


if __name__ == "__main__":
    main()
