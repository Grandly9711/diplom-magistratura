#!/usr/bin/env python3
"""Audit saved selected-proof finalization evidence, without Docker or SQL.

Author self-review: independently compare source snapshots with Git/current
files and inspect named SQLSTATE, selected proof and lock-barrier transcripts.
This does not provide independent peer review or establish host trust.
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
RUNNER = ROOT / "conformance/operationstore/postgresql/finalize.py"
SQL = ROOT / "sql/operationstore/003_witness_finalize.sql"
BASE_COMMIT = "62f88a4"


def read(path):
    return json.loads(path.read_text())


def sha(content):
    return hashlib.sha256(content).hexdigest()


def sessions(path):
    return read(path / "sessions.json")


def api_calls(transcript):
    return [entry for entry in transcript if "pipeline_api.finalize_witness_attempt(" in entry.get("sql", "")]


def container_checked(directory, result):
    commands = read(directory / "commands.json")
    assert all(command["exit_code"] == 0 for command in commands), directory
    create = next(command["command"] for command in commands if command["command"][:2] == ["docker", "run"])
    assert create[create.index("--network") + 1] == "none"
    assert not any(option in create for option in ["-p", "--publish", "-v", "--volume", "--mount"])
    assert any(command["command"][:4] == ["docker", "rm", "--force", "--volumes"]
               and result["container"] in command["command"] for command in commands)


spec = importlib.util.spec_from_file_location("finalize_audited", RUNNER)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
new = {str(RUNNER.relative_to(ROOT)), str(SQL.relative_to(ROOT))}
for name, counts in [("red-before-migration", (2, 0, 0, 0)), ("run1", (2, 14, 23, 31))]:
    directory = HERE / name
    result = read(directory / "run.json")
    assert result["accepted"] and result["cleanup"] and result["sources_unchanged"] and not result["host_suspended"]
    assert result["sources_before"] == result["sources_after"]
    assert tuple(len(result[key]) for key in ["red", "mutants", "green", "regression"]) == counts
    for path, expected in result["sources_before"].items():
        content = (directory / "source-snapshots" / path).read_bytes()
        assert sha(content) == expected, (name, path)
        if name == "run1":
            assert (ROOT / path).read_bytes() == content, path
        if path not in new:
            assert subprocess.check_output(["git", "show", BASE_COMMIT + ":" + path], cwd=ROOT) == content, path
    if name == "red-before-migration":
        assert str(SQL.relative_to(ROOT)) not in result["sources_before"]
    for record in result["red"]:
        assert record["red"] and not record["accepted"] and "setup_failure" not in record
        assert sessions(directory / "red" / record["name"])[-1]["sqlstate"] == "00000"
    for phase in ["green", "regression"]:
        assert all(record["accepted"] and "setup_failure" not in record for record in result[phase])
    container_checked(directory, result)

directory = HERE / "run1"
run = read(directory / "run.json")
source = SQL.read_text()
records = {record["mutant"]: record for record in run["mutants"]}
assert set(records) == {name for name, _, _, _ in m.MUTANTS}
for name, target, diagnostic, edits in m.MUTANTS:
    changed = source
    for needle, replacement in edits:
        assert changed.count(needle) == 1, name
        changed = changed.replace(needle, replacement)
    expected = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True),
                                         fromfile="migration.sql", tofile="mutant.sql"))
    mutant = directory / ("mutant-" + name)
    assert (mutant / "mutation.diff").read_text() == expected, name
    transcript = sessions(mutant / "case")
    assert records[name]["killed"] and m.semantic_failure(records[name], name, diagnostic, transcript), name
    if name == "no_attempt_lock":
        assert any(entry.get("sqlstate") == "23514" and "illegal attempt transition" in entry.get("error", "")
                   for entry in api_calls(transcript))
    elif name.startswith("no_") and name.endswith("_lock"):
        assert not any("barrier" in entry for entry in transcript), name
        assert any(entry.get("sqlstate") == "00000" and any(row.startswith("applied|") for row in entry.get("output", []))
                   for entry in api_calls(transcript)), name

barriers = 0
for name in ["race_commit", "race_rollback", "trust_key", "trust_bundle", "trust_epoch", "trust_invalid", "completion_before_revoke"]:
    transcript = sessions(directory / "green" / name)
    observed = [entry for entry in transcript if "barrier" in entry]
    assert len(observed) == 1 and observed[0]["holder_pid"] != observed[0]["waiter_pid"], name
    barriers += 1
    if name.startswith("trust_"):
        replies = api_calls(transcript)
        assert len(replies) == 1 and replies[0]["sqlstate"] == "23514" and "no current valid signature check" in replies[0]["error"], name
    if name == "race_commit":
        assert api_calls(transcript)[-1]["output"] == ["conflict|succeeded|4|"]
    if name == "race_rollback":
        assert api_calls(transcript)[-1]["output"][0].startswith("applied|reconciled_absent|4|")

for name in ["success", "absence", "reconciling", "replay", "rollback", "immediate", "completion_before_revoke"]:
    transcript = sessions(directory / "green" / name)
    selected = [entry for entry in transcript if "SELECT f.proof_kind,f.verification_id,c.verification_id" in entry.get("sql", "")]
    if name == "replay":
        historical = [entry["output"] for entry in transcript if "SELECT row_to_json(f)::text" in entry.get("sql", "")]
        assert historical and all(rows == historical[0] for rows in historical), name
        assert sum(entry.get("output", [""])[0].startswith("replayed|") for entry in api_calls(transcript)) == 2
    for entry in selected:
        assert len(entry["output"]) == 1
        fields = entry["output"][0].split("|")
        assert fields[0] == "witness_evidence" and fields[1] == fields[2] and fields[3] == fields[5], name
for name in ["foreign", "selected_trust"]:
    transcript = sessions(directory / "green" / name)
    assert any("record_evidence_signature_check" in entry.get("sql", "") and "'valid'" in entry["sql"] for entry in transcript)
    assert any(entry.get("sqlstate") == "23514" for entry in api_calls(transcript))
faults = sessions(directory / "green/faults")
assert sum(entry.get("sqlstate") == "23514" and "finalize_test_fault" in entry.get("error", "") for entry in api_calls(faults)) == 2
assert any("SET CONSTRAINTS ALL IMMEDIATE" in entry.get("sql", "") for entry in sessions(directory / "green/immediate"))

replaced = {"inv2_succeeded_evidence", "inv2_absent_evidence", "fsm_terminal_immutable"}
assert set(run["old_cases_replaced_by_api_tests"]) == replaced
regression_names = {record["name"] for record in run["regression"] if "name" in record}
assert regression_names == ({"001_" + name for name, _, _ in m.base.CASES if name not in replaced}
                            | {"002_" + name for name, _, _ in m.journal.CASES})
for record in run["regression"]:
    if "test" in record:
        assert record["exit_code"] == 0 and record["marker"] in (directory / "regression" / (record["test"] + ".log")).read_text()

probe = read(HERE / "probe/run.json")
assert probe["accepted"] and probe["cleanup"] and probe["sources_unchanged"] and not probe["host_suspended"]
assert probe["sources_before"] == probe["sources_after"] == run["sources_before"]
assert probe["probe_sha256"] == sha((HERE / "probe.py").read_bytes()) == sha((HERE / "probe/probe.py").read_bytes())
assert probe["populated_install"] == {"exit_code": 3, "ddl_rolled_back": True}
assert probe["function_profiles_checked"] == 2 and probe["null_uuid_cases"] == 2
assert "23514" in (HERE / "probe/preflight.log").read_text()
container_checked(HERE / "probe", probe)

# Deliberately wrong outcomes may not become a kill just by copying a diagnostic.
record = {"accepted": False, "oracle_failure": "expected diagnostic"}
for state in ["57014", "55P03", "42P01", "08006", "23514"]:
    assert not m.semantic_failure(record, "foreign_selected", "expected diagnostic", [{"sqlstate": state}])
assert not m.semantic_failure({**record, "setup_failure": "wrong reason"}, "foreign_selected", "expected diagnostic", [{"sqlstate": "00000"}])
for path in [RUNNER, Path(__file__).resolve(), HERE / "probe.py"]:
    ast.parse(path.read_text(), filename=str(path))

report = {"accepted": True, "author_self_review": True, "base_commit": BASE_COMMIT,
          "runner_sha256": sha(RUNNER.read_bytes()), "migration_sha256": sha(SQL.read_bytes()),
          "red": 2, "mutants": 14, "green": 23, "regression": 31, "new_lock_barriers": barriers,
          "seconds": run["monotonic_seconds"], "probe_seconds": probe["monotonic_seconds"],
          "historical_inputs_unchanged": True, "sqlstate_oracles_checked": True,
          "supplemental_probe_checked": True, "docker_rerun": False}
(HERE / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
print("Witness finalize: 2 RED, 14 mutants, 23 GREEN, 31 regressions; selected proofs, 7 barriers, install/ACL probe and cleanup verified")
