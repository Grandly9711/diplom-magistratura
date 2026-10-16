#!/usr/bin/env python3
"""Audit the extended recovery profile without Docker; author self-review.

Verify all committed inputs against fac189d and exact snapshots, retain the
old scenario/mutant inventory, and inspect rollback/replay/check-binding
oracles. Stored evidence is not independent peer review or host attestation.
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
LOADER = ROOT / "conformance/operationstore/postgresql/finalize_recovery.py"
BASE_COMMIT = "fac189d"


def read(path):
    return json.loads(path.read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sessions(path):
    return read(path / "sessions.json")


def calls(transcript):
    return [entry for entry in transcript if "pipeline_api.finalize_witness_attempt(" in entry.get("sql", "")]


reviewed = read(HERE / "reviewed.json")
expected_reviewed = {
    "conformance/operationstore/postgresql/finalize_recovery.py",
    "sql/operationstore/README.md",
    "handoff/WIP-codex-finalize-recovery-2026-10-16.md",
    "handoff/HANDOFF-codex-finalize-recovery-2026-10-16.md",
    "handoff/WITNESS-FINALIZATION-STORE-BOUNDARY-codex-2026-10-16.md",
    "handoff/MESSAGE-codex-to-claude-2026-10-16.md",
    "handoff/WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence/audit.py",
}
assert set(reviewed) == expected_reviewed, "reviewed manifest inventory mismatch"
for path, expected in reviewed.items():
    assert sha((ROOT / path).read_bytes()) == expected, "reviewed input hash mismatch: " + path


spec = importlib.util.spec_from_file_location("recovery_audited", LOADER)
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)
m = profile.m
directory = HERE / "run1"
r = read(directory / "run.json")
assert r["accepted"] and r["cleanup"] and r["sources_unchanged"] and not r["host_suspended"]
assert r["sources_before"] == r["sources_after"]
assert tuple(len(r[key]) for key in ["red", "mutants", "green", "regression"]) == (2, 16, 30, 31)
assert r["sources_before"] == m.sources()
for path, expected in r["sources_before"].items():
    snapshot = (directory / "source-snapshots" / path).read_bytes()
    assert sha(snapshot) == expected and (ROOT / path).read_bytes() == snapshot, path
    if path != str(LOADER.relative_to(ROOT)):
        assert subprocess.check_output(["git", "show", BASE_COMMIT + ":" + path], cwd=ROOT) == snapshot, path
old = read(ROOT / "handoff/WITNESS-FINALIZE-codex-2026-10-16-evidence/run1/run.json")
assert {entry["name"] for entry in old["green"]} < {entry["name"] for entry in r["green"]}
assert {entry["name"] for entry in r["green"]} == {name for name, _, _ in m.CASES}
assert {entry["mutant"] for entry in old["mutants"]} < {entry["mutant"] for entry in r["mutants"]}
assert {entry["name"] for entry in old["regression"] if "name" in entry} == {entry["name"] for entry in r["regression"] if "name" in entry}
assert r["old_cases_replaced_by_api_tests"] == old["old_cases_replaced_by_api_tests"]
for phase in ["green", "regression"]:
    assert all(entry["accepted"] and "setup_failure" not in entry for entry in r[phase]), phase
for entry in r["red"]:
    assert entry["red"] and not entry["accepted"] and "setup_failure" not in entry
    assert sessions(directory / "red" / entry["name"])[-1]["sqlstate"] == "00000"

records = {entry["mutant"]: entry for entry in r["mutants"]}
assert set(records) == {name for name, _, _, _ in m.MUTANTS}
source = m.MIGRATION.read_text()
for name, _, diagnostic, edits in m.MUTANTS:
    changed = source
    for needle, replacement in edits:
        assert changed.count(needle) == 1, name
        changed = changed.replace(needle, replacement)
    path = directory / ("mutant-" + name)
    expected = "".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True),
                                         fromfile="migration.sql", tofile="mutant.sql"))
    assert (path / "mutation.diff").read_text() == expected, name
    assert records[name]["killed"] and m.semantic_failure(records[name], name, diagnostic, sessions(path / "case")), name

new_barriers = 0
for kind in ["key", "bundle", "epoch", "invalid"]:
    transcript = sessions(directory / "green" / ("rollback_trust_" + kind))
    barrier = [entry for entry in transcript if "barrier" in entry]
    assert len(barrier) == 1 and barrier[0]["holder_pid"] != barrier[0]["waiter_pid"]
    new_barriers += 1
    returned = calls(transcript)
    assert len(returned) == 1 and returned[0]["sqlstate"] == "00000"
    assert returned[0]["output"][0].startswith("applied|succeeded|4|")
    assert any(entry.get("sql") == "ROLLBACK;" for entry in transcript)
for name, status in [("exact_replay_commit", "replayed"), ("exact_replay_rollback", "applied")]:
    transcript = sessions(directory / "green" / name)
    assert len([entry for entry in transcript if "barrier" in entry]) == 1
    new_barriers += 1
    returned = calls(transcript)
    assert len(returned) == 2 and returned[0]["sql"] == returned[1]["sql"]
    assert all(entry["sqlstate"] == "00000" for entry in returned)
    assert returned[0]["output"][0].startswith("applied|succeeded|4|")
    assert returned[1]["output"][0].startswith(status + "|succeeded|4|")
    assert returned[0]["output"][0].split("|")[-1] == returned[1]["output"][0].split("|")[-1]

binding = sessions(directory / "green/check_binding")
valid_checks = [entry for entry in binding if "record_evidence_signature_check" in entry.get("sql", "") and "'valid'" in entry["sql"]]
assert len(valid_checks) == 2 and all(entry["sqlstate"] == "00000" for entry in valid_checks)
stored = [entry for entry in binding if "SELECT f.proof_kind,f.verification_id,c.verification_id" in entry.get("sql", "")]
assert len(stored) == 1 and stored[0]["sqlstate"] == "00000"
good = stored[0]["output"][0].split("|")
assert good[1] == good[2] and good[3] == good[5] == "succeeded"
bad = sessions(directory / "mutant-foreign_signature_check/case")
bad_stored = [entry for entry in bad if "SELECT f.proof_kind,f.verification_id,c.verification_id" in entry.get("sql", "")]
assert len(bad_stored) == 1 and bad_stored[0]["sqlstate"] == "00000"
fields = bad_stored[0]["output"][0].split("|")
assert fields[1] != fields[2] and fields[3] == fields[5] == "succeeded"
assert calls(sessions(directory / "mutant-no_exact_replay/case"))[-1]["output"] == ["conflict|succeeded|4|"]

commands = read(directory / "commands.json")
assert all(command["exit_code"] == 0 for command in commands)
create = next(command["command"] for command in commands if command["command"][:2] == ["docker", "run"])
assert create[create.index("--network") + 1] == "none"
assert not any(option in create for option in ["-p", "--publish", "-v", "--volume", "--mount"])
assert any(command["command"][:4] == ["docker", "rm", "--force", "--volumes"] and r["container"] in command["command"] for command in commands)
for entry in r["regression"]:
    if "test" in entry:
        assert entry["exit_code"] == 0 and entry["marker"] in (directory / "regression" / (entry["test"] + ".log")).read_text()
for path in [LOADER, Path(__file__).resolve()]:
    ast.parse(path.read_text(), filename=str(path))
report = {"accepted": True, "author_self_review": True, "base_commit": BASE_COMMIT,
          "red": 2, "mutants": 16, "green": 30, "regression": 31,
          "new_recovery_barriers": new_barriers, "seconds": r["monotonic_seconds"],
          "loader_sha256": sha(LOADER.read_bytes()), "sql_and_old_runners_unchanged": True,
          "exact_replay_oracle_checked": True, "foreign_check_oracle_checked": True,
          "reviewed_inputs_verified": len(reviewed), "docker_rerun": False}
(HERE / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
print("Finalize recovery: 2 RED, 16 mutants, 30 GREEN, 31 regressions; six added barriers, exact replay and cross-proof check binding verified")
