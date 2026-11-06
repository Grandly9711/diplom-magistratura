#!/usr/bin/env python3
"""Check selected Witness proof finalization on an owned disposable PostgreSQL.

The operator supplies a fresh evidence directory, never a target endpoint.
Reuse the committed journal stand and historical fixtures. RED demonstrates
direct writer bypass on 002; new API cases require 003. Only named semantic
outcomes kill mutants; setup, timeout and wrong SQLSTATE never do.
"""

import argparse
import datetime
import difflib
import importlib.util
import json
from pathlib import Path
import subprocess
import threading
import time
import uuid


HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("journal_conformance", HERE.with_name("journal.py"))
journal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(journal)
base = journal.base
MIGRATION = base.ROOT / "sql/operationstore/003_witness_finalize.sql"
base.LOGINS["opstore_security"] = "pipeline_incident_responder"


class Stand(journal.Stand):
    """Install 001/002 and optional 003 before data, preserving existing inputs."""

    def database(self, name, migration, fixtures=True):
        super().database(name, journal.MIGRATION.read_text() + ("\n" + migration if migration else ""), fixtures)
        # Expose the schema in this fixture so an API privilege test cannot be
        # masked by a schema-USAGE denial. No function privilege is added.
        self.script(name, "GRANT USAGE ON SCHEMA pipeline_api TO opstore_writer;\n")


def proof(c, a, verdict="matches", check="valid"):
    """Return the exact immutable verification UUID submitted by the Witness LOGIN."""
    ch = c.evidence(a, verdict, check)
    return c.admin.value("SELECT verification_id FROM pipeline_audit.verification_evidence "
                         f"WHERE observation_request_id='{ch['request']}';")


def prepared(c):
    """An actual writer walks a new Attempt to verifying with a fresh allow fixture."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "verifying")
    return a


def call(a, verification, state="verifying", version=3):
    return ("SELECT * FROM pipeline_api.finalize_witness_attempt(" +
            ",".join(base.literal(value) for value in [a["attempt"], state, version, verification]) + ");")


def direct(c, verdict):
    """Even a valid Witness proof does not authorize the writer's raw terminal UPDATE."""
    a = prepared(c)
    proof(c, a, verdict)
    state, observed = (("succeeded", "effect_observed") if verdict == "matches" else
                       ("reconciled_absent", "currently_absent"))
    c.writer.expect(c.terminal(a, state, observed), "23514", "Witness finalization API required",
                    "direct " + state + " bypass accepted")


def snapshot(c, a):
    """Observe all three persisted components from another committed session."""
    return (journal.projection(c, a), journal.rows(c, a),
            c.admin.ok("SELECT row_to_json(f)::text FROM pipeline_audit.witness_finalizations f "
                       f"WHERE attempt_id='{a['attempt']}';"))


def result(c, a, p, expected, state="verifying", version=3, diagnostic="API result incorrect", session=None):
    actual = (session or c.controller).accept(call(a, p, state, version), "valid finalize refused")
    base.require(actual == [expected], diagnostic + ": " + str(actual))


def stored(c, a, p, final="succeeded", version=4):
    """Verify selected proof, matching check and the exact already-existing journal row."""
    actual = c.admin.ok("SELECT f.proof_kind,f.verification_id,c.verification_id,f.final_state,f.state_version,t.to_state "
                        "FROM pipeline_audit.witness_finalizations f "
                        "JOIN pipeline_audit.evidence_signature_checks c ON c.check_id=f.signature_check_id "
                        "JOIN pipeline_audit.attempt_transitions t ON t.attempt_id=f.attempt_id AND t.seq=f.state_version "
                        f"WHERE f.attempt_id='{a['attempt']}';")
    base.require(actual == [f"witness_evidence|{p}|{p}|{final}|{version}|{final}"], "selected proof not stored")


def success(c):
    """Success persists the selected Witness proof/check and one matching terminal transition."""
    a = prepared(c)
    p = proof(c, a)
    result(c, a, p, f"applied|succeeded|4|{p}")
    stored(c, a, p)
    base.require(len(journal.rows(c, a)) == 5, "success did not add exactly one transition")
    before = snapshot(c, a)
    c.writer.expect("UPDATE pipeline_core.effect_attempts SET error_code='late-diagnostic' "
                    f"WHERE attempt_id='{a['attempt']}';", "23514", "projection changed without a transition",
                    "terminal row changed after API finalization")
    base.require(snapshot(c, a) == before, "terminal refusal changed completion")


def absence(c):
    """The selected absence proof derives absence even when a success proof also exists."""
    a = prepared(c)
    proof(c, a, "matches")
    p = proof(c, a, "currently_absent")
    result(c, a, p, f"applied|reconciled_absent|4|{p}", diagnostic="absence derived as success")
    stored(c, a, p, "reconciled_absent")
    c.writer.expect(c.retry(a), "23514", "same-effect retry requires", "current absence opened same-Effect retry")


def reconciling(c):
    """A supported proof also finalizes after UNKNOWN and reconciliation, at version 5."""
    a = prepared(c)
    c.walk(a, "indeterminate", "reconciling")
    p = proof(c, a)
    result(c, a, p, f"applied|succeeded|6|{p}", "reconciling", 5)
    stored(c, a, p, version=6)


def selected_trust(c):
    """Another valid proof for A cannot legitimize the selected unverifiable/unchecked/invalid proof."""
    a = prepared(c)
    proof(c, a)
    for check in ["unverifiable", None, "invalid"]:
        p = proof(c, a, check=check)
        before = snapshot(c, a)
        c.controller.expect(call(a, p), "23514", "no current valid signature check", "untrusted selected proof accepted")
        base.require(snapshot(c, a) == before, "untrusted proof refusal changed data")


def foreign(c):
    """A's other valid proof must not hide using B's selected proof for A."""
    a, b = prepared(c), prepared(c)
    proof(c, a)
    p = proof(c, b)
    before = snapshot(c, a)
    c.controller.expect(call(a, p), "23514", "not bound to this Attempt", "foreign selected proof accepted")
    base.require(snapshot(c, a) == before, "foreign proof refusal changed data")


def cas(c):
    """Wrong expected state or version returns conflict, with no journal/proof change."""
    a = prepared(c)
    p = proof(c, a)
    before = snapshot(c, a)
    result(c, a, p, "conflict|verifying|3|", "reconciling", 3, "CAS state conflict lost")
    base.require(snapshot(c, a) == before, "state conflict changed data")
    result(c, a, p, "conflict|verifying|3|", "verifying", 4, "CAS version conflict lost")
    base.require(snapshot(c, a) == before, "version conflict changed data")


def replay(c):
    """Discard an applied response, repeat its exact input, and reject mismatched replays."""
    a = prepared(c)
    p, other = proof(c, a), proof(c, a)
    c.controller.accept(call(a, p), "initial finalize refused")  # Response intentionally not used for decision.
    before = snapshot(c, a)
    result(c, a, p, f"replayed|succeeded|4|{p}", diagnostic="exact replay lost")
    for candidate, state, version in [(other, "verifying", 3), (p, "reconciling", 3), (p, "verifying", 2)]:
        result(c, a, candidate, "conflict|succeeded|4|", state, version, "mismatched replay accepted")
    base.require(snapshot(c, a) == before, "replay rewrote completion")
    security = c.connect("opstore_security")
    security.ok(f"SELECT pipeline_security.revoke_witness_key('{base.KEY}','revoked','test','test-operator');")
    result(c, a, p, f"replayed|succeeded|4|{p}", diagnostic="historical replay after revoke lost")
    base.require(snapshot(c, a) == before, "historical replay changed completion")


def rollback(c):
    """An applied result inside BEGIN is not a commit; rollback removes all three components."""
    a = prepared(c)
    p = proof(c, a)
    before = snapshot(c, a)
    c.controller.ok("BEGIN;")
    try:
        result(c, a, p, f"applied|succeeded|4|{p}")
        result(c, a, p, f"replayed|succeeded|4|{p}")
        base.require(snapshot(c, a) == before, "uncommitted finalization visible")
    finally:
        c.controller.ok("ROLLBACK;")
    base.require(snapshot(c, a) == before, "rollback retained partial finalization")
    result(c, a, p, f"applied|succeeded|4|{p}")
    stored(c, a, p)


def faults(c):
    """A fault in either journal or proof INSERT rolls back the entire API statement."""
    a = prepared(c)
    p = proof(c, a)
    before = snapshot(c, a)
    for table in ["attempt_transitions", "witness_finalizations"]:
        column = "to_state" if table == "attempt_transitions" else "final_state"
        c.admin.ok(f"ALTER TABLE pipeline_audit.{table} ADD CONSTRAINT finalize_test_fault CHECK ({column}<>'succeeded');")
        c.controller.expect(call(a, p), "23514", "finalize_test_fault", "partial finalization accepted")
        base.require(snapshot(c, a) == before, "API fault retained partial data")
        c.admin.ok(f"ALTER TABLE pipeline_audit.{table} DROP CONSTRAINT finalize_test_fault;")


def immediate(c):
    """The journal FK is immediate: caller SET CONSTRAINTS does not break a valid API call."""
    a = prepared(c)
    p = proof(c, a)
    c.controller.ok("BEGIN;")
    try:
        c.controller.ok("SET CONSTRAINTS ALL IMMEDIATE;")
        result(c, a, p, f"applied|succeeded|4|{p}")
        c.controller.ok("COMMIT;")
    finally:
        c.controller.ok("ROLLBACK;")
    stored(c, a, p)


def privileges(c):
    """Only Controller calls the API; no runtime can write the proof table directly."""
    a = prepared(c)
    p = proof(c, a)
    for session in [c.writer, c.witness]:
        session.expect(call(a, p), "42501", "permission denied for function", "non-controller finalized Attempt")
    result(c, a, p, f"applied|succeeded|4|{p}")
    for session in [c.writer, c.controller, c.witness]:
        for sql in ["INSERT INTO pipeline_audit.witness_finalizations DEFAULT VALUES;",
                    "UPDATE pipeline_audit.witness_finalizations SET proof_kind=proof_kind;",
                    "DELETE FROM pipeline_audit.witness_finalizations;", "TRUNCATE pipeline_audit.witness_finalizations;"]:
            session.expect(sql, "42501", "permission denied", "runtime wrote selected-proof table")
    for sql in ["UPDATE pipeline_audit.witness_finalizations SET proof_kind=proof_kind;",
                "DELETE FROM pipeline_audit.witness_finalizations;"]:
        c.admin.expect(sql, "55000", "append-only", "owner rewrote selected proof")


def invalid_inputs(c):
    """Not-found is explicit; malformed inputs and unsupported isolation fail before writes."""
    a = prepared(c)
    p = proof(c, a)
    result(c, {"attempt": str(uuid.uuid4())}, p, "not_found|||")
    for state, version in [(None, 3), ("verifying", None), ("verifying", -1), ("verifying", 9223372036854775807)]:
        c.controller.expect(call(a, p, state, version), "22023", "bounded version", "malformed input accepted")
    for isolation in ["REPEATABLE READ", "SERIALIZABLE"]:
        c.controller.ok("BEGIN ISOLATION LEVEL " + isolation + ";")
        try:
            c.controller.expect(call(a, p), "22023", "requires READ COMMITTED", "unsupported isolation accepted")
        finally:
            c.controller.ok("ROLLBACK;")


def unsupported(c):
    """NO_EFFECT is not converted to success; this slice does not implement that verdict API."""
    a = prepared(c)
    proof(c, a)
    p = proof(c, a, "no_effect_proven")
    c.controller.expect(call(a, p), "23514", "does not derive a supported final verdict", "unsupported verdict accepted")
    b = c.attempt()
    pb = proof(c, b)
    c.controller.expect(call(b, pb, "proposed", 0), "23514", "not ready", "undispatched Attempt finalized")


def start_call(session, sql):
    """Run one real blocking LOGIN statement; preserve SQLSTATE or transport failure."""
    outcome = {}

    def work():
        try:
            outcome["result"] = session.call(sql)
            outcome["error"] = session.error
        except Exception as exc:
            outcome["failure"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    return worker, outcome


def barrier(c, worker, outcome, holder_pid, waiter_pid, diagnostic):
    """Require a server-observed blocker; successful early completion is a semantic violation."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if c.admin.value(f"SELECT {holder_pid}=ANY(pg_blocking_pids({waiter_pid}));") == "t":
            c.transcript.append({"barrier": diagnostic, "holder_pid": holder_pid, "waiter_pid": waiter_pid})
            return
        if not worker.is_alive():
            if outcome.get("result", (None,))[0] == "00000":
                raise base.OracleFailure(diagnostic + ": completed before required lock barrier")
            raise base.SetupFailure("waiter failed before lock barrier: " + str(outcome))
        time.sleep(0.01)
    raise base.SetupFailure("no server-observed lock barrier: " + diagnostic)


def completed(worker, outcome):
    worker.join(timeout=5)
    if worker.is_alive():
        raise base.SetupFailure("waiter did not complete after release")
    if "failure" in outcome:
        raise outcome["failure"]
    return outcome["result"]


def finalizer_race(c, commits):
    """Competing success/absence proofs produce one completion; rollback lets the waiter win."""
    a = prepared(c)
    p, other = proof(c, a), proof(c, a, "currently_absent")
    waiter = c.connect("opstore_controller")
    holder_pid, waiter_pid = c.controller.value("SELECT pg_backend_pid();"), waiter.value("SELECT pg_backend_pid();")
    c.controller.ok("BEGIN;")
    worker = None
    try:
        result(c, a, p, f"applied|succeeded|4|{p}")
        worker, outcome = start_call(waiter, call(a, other))
        barrier(c, worker, outcome, holder_pid, waiter_pid, "second finalizer crossed uncommitted first")
        c.controller.ok("COMMIT;" if commits else "ROLLBACK;")
        state, returned = completed(worker, outcome)
        if state == "23514" and "illegal attempt transition" in outcome.get("error", ""):
            raise base.OracleFailure("second finalizer did not return conflict")
        if state != "00000":
            raise base.SetupFailure("waiting finalizer failed for another reason: " + str(outcome))
        expected = "conflict|succeeded|4|" if commits else f"applied|reconciled_absent|4|{other}"
        base.require(returned == [expected], "second finalizer result incorrect")
    finally:
        c.controller.ok("ROLLBACK;")
        if worker:
            worker.join(timeout=5)
    stored(c, a, p if commits else other, "succeeded" if commits else "reconciled_absent")
    base.require(len(journal.rows(c, a)) == 5, "finalizer race duplicated or lost a transition")


def trust_change(c, kind):
    """Change trust in an uncommitted transaction, then prove finalize waits and rechecks."""
    a = prepared(c)
    p = proof(c, a)
    before = snapshot(c, a)
    holder = c.connect("opstore_controller" if kind == "invalid" else "postgres" if kind == "epoch" else "opstore_security")
    holder_pid, waiter_pid = holder.value("SELECT pg_backend_pid();"), c.controller.value("SELECT pg_backend_pid();")
    holder.ok("BEGIN;")
    worker = None
    try:
        if kind == "key":
            holder.ok(f"SELECT pipeline_security.revoke_witness_key('{base.KEY}','revoked','test','test-operator');")
        elif kind == "bundle":
            holder.ok("SELECT pipeline_security.rotate_witness_trust_bundle('bundle-v2','test','test-operator');")
        elif kind == "epoch":
            # Privileged fixture for the historical trust_state transition, not a new security API.
            epoch = holder.value("INSERT INTO pipeline_security.trust_epochs(previous_epoch,policy_digest,cause,actor_ref) "
                                 "SELECT current_epoch,'test-policy-v2','policy_change','test-operator' "
                                 "FROM pipeline_security.trust_state RETURNING trust_epoch;")
            holder.ok(f"UPDATE pipeline_security.trust_state SET current_epoch={epoch};")
        else:
            content = c.admin.value(f"SELECT signed_content_digest FROM pipeline_audit.verification_evidence WHERE verification_id='{p}';")
            holder.ok(f"SELECT pipeline_api.record_evidence_signature_check('{p}','ed25519/dsse-v1','canon-v1','{content}',"
                      f"'{base.KEY_MATERIAL}','invalid','test invalid','test-build','other-bundle');")
        worker, outcome = start_call(c.controller, call(a, p))
        barrier(c, worker, outcome, holder_pid, waiter_pid, "finalization crossed uncommitted " + kind)
        holder.ok("COMMIT;")
        state, _ = completed(worker, outcome)
        base.require(state == "23514" and "no current valid signature check" in outcome.get("error", ""),
                     "trust change was not rechecked after wait")
        base.require(snapshot(c, a) == before, "rejected trust race changed finalization data")
    finally:
        holder.ok("ROLLBACK;")
        if worker:
            worker.join(timeout=5)


def completion_before_revoke(c):
    """The opposite ordering: a finalizer holds trust until COMMIT, then revoke can proceed."""
    a = prepared(c)
    p = proof(c, a)
    security = c.connect("opstore_security")
    holder_pid, waiter_pid = c.controller.value("SELECT pg_backend_pid();"), security.value("SELECT pg_backend_pid();")
    c.controller.ok("BEGIN;")
    worker = None
    try:
        result(c, a, p, f"applied|succeeded|4|{p}")
        worker, outcome = start_call(security, f"SELECT pipeline_security.revoke_witness_key('{base.KEY}','revoked','test','test-operator');")
        barrier(c, worker, outcome, holder_pid, waiter_pid, "revoke crossed uncommitted finalization")
        c.controller.ok("COMMIT;")
        state, _ = completed(worker, outcome)
        if state != "00000":
            raise base.SetupFailure("revoke failed after finalization: " + str(outcome))
    finally:
        c.controller.ok("ROLLBACK;")
        if worker:
            worker.join(timeout=5)
    result(c, a, p, f"replayed|succeeded|4|{p}")
    stored(c, a, p)


def independent(c):
    """Different Attempts/proofs share read locks on trust without a global finalization lock."""
    a, b = prepared(c), prepared(c)
    pa, pb = proof(c, a), proof(c, b)
    other = c.connect("opstore_controller")
    c.controller.ok("BEGIN;")
    try:
        result(c, a, pa, f"applied|succeeded|4|{pa}")
        result(c, b, pb, f"applied|succeeded|4|{pb}", session=other)
        stored(c, b, pb)
        base.require(not c.admin.ok("SELECT attempt_id FROM pipeline_audit.witness_finalizations "
                                    f"WHERE attempt_id='{a['attempt']}';"), "uncommitted independent completion visible")
    finally:
        c.controller.ok("ROLLBACK;")


CASES = [
    ("direct_success", lambda c: direct(c, "matches"), "direct succeeded bypass accepted"),
    ("direct_absence", lambda c: direct(c, "currently_absent"), "direct reconciled_absent bypass accepted"),
    ("success", success, None), ("absence", absence, None), ("reconciling", reconciling, None),
    ("selected_trust", selected_trust, None), ("foreign", foreign, None), ("cas", cas, None),
    ("replay", replay, None), ("rollback", rollback, None), ("faults", faults, None),
    ("immediate", immediate, None), ("privileges", privileges, None), ("invalid_inputs", invalid_inputs, None),
    ("unsupported", unsupported, None),
    ("race_commit", lambda c: finalizer_race(c, True), None),
    ("race_rollback", lambda c: finalizer_race(c, False), None),
    *[("trust_" + kind, (lambda c, kind=kind: trust_change(c, kind)), None) for kind in ["key", "bundle", "epoch", "invalid"]],
    ("completion_before_revoke", completion_before_revoke, None), ("independent", independent, None),
]
MUTANTS = [
    ("direct_owner_identity", "direct_success", "direct succeeded bypass accepted",
     [("SECURITY INVOKER\n", "SECURITY DEFINER\n")]),
    ("foreign_selected", "foreign", "foreign selected proof accepted",
     [(" AND r.attempt_id = p_attempt_id\n", "\n")]),
    ("untrusted_selected", "selected_trust", "untrusted selected proof accepted",
     [(" AND c.result = 'valid'\n", " AND c.result IN ('valid','unverifiable')\n"),
      ("       AND pipeline_audit.evidence_signature_valid(p_verification_id);", "       AND TRUE;")]),
    ("no_expected_state", "cas", "CAS state conflict lost",
     [("IF a.state IS DISTINCT FROM p_expected_state OR a.state_version IS DISTINCT FROM p_expected_version THEN",
       "IF a.state_version IS DISTINCT FROM p_expected_version THEN")]),
    ("no_expected_version", "cas", "CAS version conflict lost",
     [("IF a.state IS DISTINCT FROM p_expected_state OR a.state_version IS DISTINCT FROM p_expected_version THEN",
       "IF a.state IS DISTINCT FROM p_expected_state THEN")]),
    ("mismatched_replay", "replay", "mismatched replay accepted",
     [("IF ROW(existing.verification_id, existing.from_state, existing.from_version)\n"
       "           IS NOT DISTINCT FROM ROW(p_verification_id, p_expected_state, p_expected_version) THEN", "IF TRUE THEN")]),
    ("absence_as_success", "absence", "absence derived as success",
     [("        derived_state := 'reconciled_absent';", "        derived_state := 'succeeded';")]),
    ("missing_proof_record", "success", "selected proof not stored",
     [("    INSERT INTO pipeline_audit.witness_finalizations(\n"
       "        attempt_id, verification_id, signature_check_id, from_state, from_version, final_state, state_version)\n"
       "    VALUES (p_attempt_id, p_verification_id, selected_check, a.state, a.state_version, derived_state, a.state_version + 1);",
       "    NULL;")]),
    ("public_api", "privileges", "non-controller finalized Attempt",
     [("TO pipeline_controller;\n", "TO PUBLIC;\n")]),
    ("no_attempt_lock", "race_commit", "second finalizer did not return conflict",
     [("WHERE ea.attempt_id = p_attempt_id FOR UPDATE;", "WHERE ea.attempt_id = p_attempt_id;")]),
    ("no_key_lock", "trust_key", "finalization crossed uncommitted key",
     [("    PERFORM 1 FROM pipeline_security.witness_keys WHERE witness_key_id = ve.witness_key_id FOR SHARE;\n", "")]),
    ("no_bundle_lock", "trust_bundle", "finalization crossed uncommitted bundle",
     [("    PERFORM 1 FROM pipeline_core.store_metadata WHERE singleton_id FOR SHARE;\n", "")]),
    ("no_epoch_lock", "trust_epoch", "finalization crossed uncommitted epoch",
     [("    PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id FOR SHARE;\n", "")]),
    ("no_evidence_lock", "trust_invalid", "finalization crossed uncommitted invalid",
     [("     FOR UPDATE OF ev;", "     ;")]),
]


def semantic_failure(record, name, diagnostic, transcript):
    """A kill needs the intended result, not an accidental SQL error or timeout."""
    if record["accepted"] or "setup_failure" in record or diagnostic not in record.get("oracle_failure", ""):
        return False
    api = [entry for entry in transcript if "pipeline_api.finalize_witness_attempt(" in entry.get("sql", "")]
    if name == "no_attempt_lock":
        return any(entry.get("sqlstate") == "23514" and "illegal attempt transition" in entry.get("error", "") for entry in api)
    if name.startswith("no_") and name.endswith("_lock"):
        return any(entry.get("sqlstate") == "00000" and any(row.startswith("applied|") for row in entry.get("output", [])) for entry in api)
    replies = [entry for entry in transcript if "sqlstate" in entry]
    return bool(replies and replies[-1]["sqlstate"] == "00000")


def sources():
    result = journal.sources()
    result[str(HERE.relative_to(base.ROOT))] = base.digest(HERE)
    if MIGRATION.exists():
        result[str(MIGRATION.relative_to(base.ROOT))] = base.digest(MIGRATION)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--red-only", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = Stand(out)
    wall, mono = time.time(), time.monotonic()
    result = {"accepted": False, "red_only": args.red_only,
              "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "image": base.IMAGE, "container": stand.name, "sources_before": sources(),
              "red": [], "mutants": [], "green": [], "regression": []}
    for path in result["sources_before"]:
        target = out / "source-snapshots" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((base.ROOT / path).read_bytes())
    try:
        stand.up()
        result["postgres_version"] = stand.version
        result["image_repo_digests"] = stand.image["RepoDigests"]
        stand.database("tpl_base", None)
        for name, fn, diagnostic in CASES:
            if diagnostic is None:
                continue
            record = base.run_case(stand, "tpl_base", name, fn, out / "red" / name)
            record["red"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["red"].append(record)
            print(name + ": " + ("RED (defect shown)" if record["red"] else "NOT RED"), flush=True)
            if not record["red"]:
                raise base.OracleFailure("002 did not show direct bypass: " + name)
        if not args.red_only:
            source = MIGRATION.read_text()
            cases = {name: fn for name, fn, _ in CASES}
            for index, (name, target, diagnostic, edits) in enumerate(MUTANTS):
                changed = source
                for needle, replacement in edits:
                    if changed.count(needle) != 1:
                        raise base.SetupFailure("ambiguous mutant anchor: " + name)
                    changed = changed.replace(needle, replacement)
                directory = out / ("mutant-" + name)
                directory.mkdir()
                (directory / "mutation.diff").write_text("".join(difflib.unified_diff(
                    source.splitlines(True), changed.splitlines(True), fromfile="migration.sql", tofile="mutant.sql")))
                template = f"tpl_mutant_{index}"
                stand.database(template, changed)
                record = base.run_case(stand, template, target, cases[target], directory / "case")
                record.update({"mutant": name, "diagnostic": diagnostic})
                transcript = json.loads((directory / "case/sessions.json").read_text())
                record["killed"] = semantic_failure(record, name, diagnostic, transcript)
                result["mutants"].append(record)
                print(name + ": " + ("RED (expected oracle)" if record["killed"] else "FAIL"), flush=True)
                if not record["killed"]:
                    raise base.OracleFailure("mutant survived or failed for another reason: " + name)

            stand.database("tpl_green", source)
            for name, fn, _ in CASES:
                record = base.run_case(stand, "tpl_green", name, fn, out / "green" / name)
                result["green"].append(record)
                print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
                if not record["accepted"]:
                    raise base.OracleFailure("green scenario failed: " + name)
            # Three old tests deliberately use raw writer Witness finalization.
            # Their proof/binding and terminal immutability checks have explicit
            # API scenarios above; do not silently call their old path green.
            replaced = ["inv2_succeeded_evidence", "inv2_absent_evidence", "fsm_terminal_immutable"]
            result["old_cases_replaced_by_api_tests"] = replaced
            legacy = [("001_" + name, fn) for name, fn, _ in base.CASES if name not in replaced]
            legacy += [("002_" + name, fn) for name, fn, _ in journal.CASES]
            for name, fn in legacy:
                record = base.run_case(stand, "tpl_green", name, fn, out / "regression" / name)
                result["regression"].append(record)
                print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
                if not record["accepted"]:
                    raise base.OracleFailure("regression failed: " + name)
            stand.database("regression", source, fixtures=False)
            for test, marker, suffix in base.OLD_TESTS:
                text = base.FIXTURES.read_text() + (base.BASE / test).read_text() + suffix
                p = subprocess.run(stand.psql("regression"), input=text, text=True, capture_output=True, timeout=120)
                record = {"test": test, "exit_code": p.returncode, "marker": marker,
                          "accepted": p.returncode == 0 and marker in p.stdout + p.stderr}
                result["regression"].append(record)
                (out / "regression" / (test + ".log")).write_text(p.stdout + p.stderr)
                print(test + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
                if not record["accepted"]:
                    raise base.OracleFailure("historical regression failed: " + test)
        result["accepted"] = True
    except Exception as exc:
        result["failure_type"], result["failure"] = type(exc).__name__, str(exc)
    finally:
        try:
            result["cleanup"] = stand.down()
        except Exception as exc:
            result["cleanup"], result["cleanup_error"] = False, str(exc)
        result["sources_after"] = sources()
        result["sources_unchanged"] = result["sources_before"] == result["sources_after"]
        result["wall_seconds"], result["monotonic_seconds"] = time.time() - wall, time.monotonic() - mono
        result["host_suspended"] = abs(result["wall_seconds"] - result["monotonic_seconds"]) > 60
        result["accepted"] = bool(result["accepted"] and result["cleanup"] and result["sources_unchanged"]
                                  and not result["host_suspended"])
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (out / "run.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["accepted"]:
        print(json.dumps({key: result.get(key) for key in ["failure_type", "failure", "cleanup"]}), flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()
