#!/usr/bin/env python3
"""Check stored SQL journal evidence without Docker or executing SQL.

Codex author self-review, not an independent peer review. Recompute source and
mutant hashes, check named SQLSTATE outcomes and real lock-barrier records.
This verifies stored transcripts, not that PostgreSQL or the host was trusted.
"""

import ast
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNNER = ROOT / "conformance/operationstore/postgresql/journal.py"
SQL = ROOT / "sql/operationstore/002_attempt_journal.sql"
BASE_COMMIT = "17ec620"


def read(path):
    return json.loads(path.read_text())


def sha(content):
    return hashlib.sha256(content).hexdigest()


def sessions(directory):
    return read(directory / "sessions.json")


def last_reply(directory):
    return [entry for entry in sessions(directory) if "sqlstate" in entry][-1]


spec = importlib.util.spec_from_file_location("journal_audited", RUNNER)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
results = {}
for name, counts in [("red-before-migration", (4, 0, 0, 0)), ("run1", (4, 13, 17, 17)), ("run2", (4, 14, 18, 17))]:
    directory = HERE / name
    run = read(directory / "run.json")
    assert run["accepted"] and run["cleanup"] and run["sources_unchanged"], name
    assert not run["host_suspended"] and run["sources_before"] == run["sources_after"], name
    assert tuple(len(run[key]) for key in ["red", "mutants", "green", "regression"]) == counts, name
    for path, expected in run["sources_before"].items():
        content = (directory / "source-snapshots" / path).read_bytes()
        assert sha(content) == expected, (name, path)
        if name == "run2":
            assert sha((ROOT / path).read_bytes()) == expected, path
        if path not in [str(RUNNER.relative_to(ROOT)), str(SQL.relative_to(ROOT))]:
            old = subprocess.check_output(["git", "show", BASE_COMMIT + ":" + path], cwd=ROOT)
            assert old == content, (name, "historical input changed", path)
    if name == "red-before-migration":
        assert str(SQL.relative_to(ROOT)) not in run["sources_before"], "RED must predate new SQL"
    for record in run["red"]:
        assert record["red"] and not record["accepted"] and "setup_failure" not in record, record
        assert last_reply(directory / "red" / record["name"])["sqlstate"] == "00000", record
    for phase in ["green", "regression"]:
        assert all(record["accepted"] and "setup_failure" not in record for record in run[phase]), phase
    assert all(record["killed"] and "setup_failure" not in record for record in run["mutants"]), name
    commands = read(directory / "commands.json")
    assert all(command["exit_code"] == 0 or
               (command.get("purpose") == "populated-install preflight" and command["exit_code"] == 3
                and "23514" in command["output"] and "requires empty attempts and journal" in command["output"])
               for command in commands), name
    assert any(command["command"][:4] == ["docker", "rm", "--force", "--volumes"]
               and run["container"] in command["command"] and command["exit_code"] == 0 for command in commands), name
    docker_run = next(command["command"] for command in commands if command["command"][:2] == ["docker", "run"])
    assert docker_run[docker_run.index("--network") + 1] == "none"
    assert not any(option in docker_run for option in ["-p", "--publish", "-v", "--volume", "--mount"])
    results[name] = {"counts": counts, "seconds": run["monotonic_seconds"], "cleanup": True}

directory = HERE / "run2"
run = read(directory / "run.json")
assert read(HERE / "run1/run.json")["sources_before"][str(SQL.relative_to(ROOT))] == run["sources_before"][str(SQL.relative_to(ROOT))]
source = SQL.read_text()
records = {record["mutant"]: record for record in run["mutants"]}
assert set(records) == {name for name, _, _, _ in module.MUTANTS}
for name, target, diagnostic, edits in module.MUTANTS:
    changed = source
    for needle, replacement in edits:
        assert changed.count(needle) == 1, name
        changed = changed.replace(needle, replacement)
    expected = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True),
                                         fromfile="migration.sql", tofile="mutant.sql"))
    assert (directory / ("mutant-" + name) / "mutation.diff").read_text() == expected, name
    transcript = sessions(directory / ("mutant-" + name) / "case")
    assert module.semantic_failure(records[name], name, diagnostic, transcript), name

# A diagnostic alone cannot turn timeout, wrong table or missing schema into a kill.
record = {"accepted": False, "oracle_failure": "allowed path refused"}
for state in ["57014", "55P03", "42P01", "08006", "00000"]:
    assert not module.semantic_failure(record, "no_definer", "allowed path refused",
                                       [{"sqlstate": state, "error": "permission denied for table attempt_transitions"}])
assert not module.semantic_failure(record, "no_definer", "allowed path refused",
                                   [{"sqlstate": "42501", "error": "permission denied for table other"}])
assert module.semantic_failure(record, "no_definer", "allowed path refused",
                                [{"sqlstate": "42501", "error": "permission denied for table attempt_transitions"}])

for name, commits in [("race_commit", True), ("race_rollback", False)]:
    transcript = sessions(directory / "green" / name)
    barriers = [entry for entry in transcript if entry.get("barrier") == "waiter blocked by holder"]
    assert len(barriers) == 1 and barriers[0]["first_commits"] is commits, name
    updates = [entry for entry in transcript if "AND state_version=0 RETURNING state_version" in entry.get("sql", "")]
    assert len(updates) == 2 and all(entry["sqlstate"] == "00000" for entry in updates), name
    assert updates[0]["output"] == ["1"] and updates[1]["output"] == ([] if commits else ["1"]), name

stale = sessions(directory / "green/stale_predecessor")
assert any("AND seq=6" in entry.get("sql", "") for entry in stale)
assert any(entry.get("sqlstate") == "23514" and "predecessor mismatch" in entry.get("error", "") for entry in stale)
for name, constraint in [("write_fault", "journal_test_fault"), ("multirow_fault", "multirow_test_fault")]:
    transcript = sessions(directory / "green" / name)
    assert any(entry.get("sqlstate") == "23514" and constraint in entry.get("error", "") for entry in transcript), name
assert any("pg_terminate_backend" in entry.get("sql", "") and entry.get("output") == ["t"]
           for entry in sessions(directory / "green/disconnect"))
assert {entry["name"] for entry in run["regression"] if "name" in entry} == {name for name, _, _ in module.base.CASES}
for entry in run["regression"]:
    if "test" in entry:
        assert entry["exit_code"] == 0 and entry["marker"] in (directory / "regression" / (entry["test"] + ".log")).read_text()
for path in [RUNNER, Path(__file__).resolve()]:
    ast.parse(path.read_text(), filename=str(path))

report = {"accepted": True, "author_self_review": True, "base_commit": BASE_COMMIT,
          "runs": results, "runner_sha256": sha(RUNNER.read_bytes()), "migration_sha256": sha(SQL.read_bytes()),
          "final_counts": {"red": 4, "mutants": 14, "green": 18, "regression": 17},
          "sqlstate_oracles_checked": True, "lock_barriers_checked": 2,
          "historical_inputs_unchanged": True, "docker_rerun": False}
(HERE / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
print("Attempt journal: 4 RED, 14 mutants, 18 GREEN, 15+2 regressions; hashes, SQLSTATE, lock barriers, cleanup verified")
