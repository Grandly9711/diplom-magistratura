#!/usr/bin/env python3
"""Claude review probe: privileges, trigger bypass and target integrity on the
current operationstore chain (historical base package + 001-006).

Usage: python3 -I -B probe.py <repository root> <new output directory>
Uses only the owned, networkless disposable PostgreSQL stand of check.py. Never
edits the repository. Part A/B are oracles (every runtime write/bypass must be
refused with 42501); part C records target-integrity traces whose acceptance
shows finding TI-01. Exit 0 means A/B held and the measurement completed.
"""
import importlib.util
import json
from pathlib import Path
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("effect_identity_probe",
                                              root / "conformance/operationstore/postgresql/effect_identity.py")
ei = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ei)
base, finalize, binding, selected = ei.base, ei.finalize, ei.binding, ei.selected
assert base.ROOT == root, "fixture ROOT differs from the requested root"
RUNTIME = {"opstore_writer": "pipeline_writer", "opstore_controller": "pipeline_controller",
           "opstore_witness": "pipeline_witness", "opstore_executor": "pipeline_executor",
           "opstore_reader": "pipeline_reader", "opstore_auditor": "pipeline_auditor",
           "opstore_backup": "pipeline_backup", "opstore_security": "pipeline_incident_responder"}
base.LOGINS.update(RUNTIME)
# Inputs of witness_evidence_bound/finalization and the Witness trust state.
PROTECTED = ["pipeline_audit.observation_requests", "pipeline_audit.verification_evidence",
             "pipeline_audit.evidence_signature_checks", "pipeline_audit.observation_request_answers",
             "pipeline_audit.attempt_transitions", "pipeline_audit.witness_finalizations",
             "pipeline_security.witness_keys", "pipeline_security.witness_trust_events",
             "pipeline_security.trust_state", "pipeline_core.store_metadata"]
report = {"accepted": False, "chain": "base 12.09/22.09/28.09 + 001-006"}


def rows(c, sql):
    return [line.split("|") for line in c.admin.ok(sql)]


def catalog(c):
    """Where protected tables come from, who owns them, and role attributes."""
    result = {"tables": {}, "roles": {}, "parameter_acl": rows(c, "SELECT parname, paracl::text FROM pg_parameter_acl;")}
    for table in PROTECTED + ["pipeline_audit.guard_decisions", "pipeline_core.effects",
                              "pipeline_core.plan_resources", "pipeline_core.resource_identities"]:
        r = rows(c, f"SELECT c.oid::regclass::text, pg_get_userbyid(c.relowner), "
                    f"(SELECT count(*) FROM pg_trigger t WHERE t.tgrelid = c.oid AND NOT t.tgisinternal) "
                    f"FROM pg_class c WHERE c.oid = to_regclass('{table}');")
        base.require(len(r) == 1, "protected table missing in current chain: " + table)
        result["tables"][table] = {"owner": r[0][1], "user_triggers": int(r[0][2])}
    for login in RUNTIME:
        attrs = rows(c, f"SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolreplication "
                        f"FROM pg_roles WHERE rolname = '{login}';")[0]
        member = [r[0] for r in rows(c, f"SELECT rolname FROM pg_roles WHERE pg_has_role('{login}', oid, 'MEMBER') "
                                        f"AND rolname <> '{login}' ORDER BY 1;")]
        owned = rows(c, f"""SELECT kind, name FROM (
            SELECT 'relation' kind, oid::regclass::text name, relowner own FROM pg_class
             WHERE relnamespace::regnamespace::text LIKE 'pipeline%'
            UNION ALL SELECT 'function', oid::regprocedure::text, proowner FROM pg_proc
             WHERE pronamespace::regnamespace::text LIKE 'pipeline%'
            UNION ALL SELECT 'schema', nspname, nspowner FROM pg_namespace) o
            WHERE pg_has_role('{login}', own, 'MEMBER');""")
        trigger_priv = rows(c, f"SELECT oid::regclass::text FROM pg_class WHERE relkind IN ('r','p') "
                               f"AND relnamespace::regnamespace::text LIKE 'pipeline%' "
                               f"AND has_table_privilege('{login}', oid, 'TRIGGER');")
        create_schema = rows(c, f"SELECT nspname FROM pg_namespace WHERE has_schema_privilege('{login}', oid, 'CREATE');")
        param = rows(c, f"SELECT has_parameter_privilege('{login}', 'session_replication_role', 'SET');")[0][0]
        result["roles"][login] = {"super_bypassrls_createrole_createdb_replication": attrs, "member_of": member,
                                  "owns_or_member_of_owner": owned, "trigger_privilege_on": trigger_priv,
                                  "create_on_schemas": create_schema, "set_session_replication_role": param}
        base.require(attrs == ["f"] * 5, login + " has a privileged role attribute")
        base.require(owned == [] and trigger_priv == [] and create_schema == [] and param == "f",
                     login + " can own/trigger/create/set a bypass: " + json.dumps(result["roles"][login]))
    return result


def matrix(c):
    """has_table_privilege of every runtime LOGIN on every pipeline_* table (observation)."""
    tables = [r[0] for r in rows(c, "SELECT oid::regclass::text FROM pg_class WHERE relkind IN ('r','p') "
                                    "AND relnamespace::regnamespace::text LIKE 'pipeline%' ORDER BY 1;")]
    result = {}
    for login in RUNTIME:
        for table in tables:
            granted = [p for p in ["INSERT", "UPDATE", "DELETE", "TRUNCATE"]
                       if rows(c, f"SELECT has_table_privilege('{login}', '{table}', '{p}');")[0][0] == "t"]
            if granted:
                result.setdefault(login, {})[table] = granted
    return result


def refused(session, statement, fragment):
    """One statement inside BEGIN/ROLLBACK; returns the observed SQLSTATE/error.
    A missing schema USAGE is an equally valid refusal of the write."""
    session.ok("BEGIN;")
    state, _ = session.call(statement)
    error = session.error
    session.ok("ROLLBACK;")
    return {"sql": statement, "sqlstate": state, "error": error,
            "refused": state == "42501" and (fragment in error or "permission denied for schema" in error)}


def direct_writes(c, sessions):
    result = []
    for table in PROTECTED:
        column = rows(c, f"SELECT attname FROM pg_attribute WHERE attrelid = '{table}'::regclass AND attnum = 1;")[0][0]
        for login, s in sessions.items():
            for sql in [f"INSERT INTO {table} DEFAULT VALUES;", f"UPDATE {table} SET {column} = DEFAULT WHERE false;",
                        f"DELETE FROM {table} WHERE false;", f"TRUNCATE {table};"]:
                record = refused(s, sql, "permission denied for table")
                record["login"] = login
                result.append(record)
    return result


def trigger_bypass(c, sessions):
    statements = [
        ("SET session_replication_role = replica;", "permission denied to set parameter"),
        ("SELECT set_config('session_replication_role', 'replica', false);", "permission denied to set parameter"),
        ("ALTER ROLE CURRENT_USER SET session_replication_role = replica;", "permission denied to set parameter"),
        ("ALTER TABLE pipeline_core.effects DISABLE TRIGGER effect_identity_immutable;", "must be owner of table"),
        ("ALTER TABLE pipeline_core.effect_attempts DISABLE TRIGGER USER;", "must be owner of table"),
        ("ALTER TABLE pipeline_core.effect_attempts DISABLE TRIGGER ALL;", "must be owner of table"),
        ("ALTER TABLE pipeline_audit.attempt_transitions DISABLE TRIGGER USER;", "must be owner of table"),
        ("ALTER TABLE pipeline_audit.verification_evidence DISABLE TRIGGER USER;", "must be owner of table"),
        ("CREATE TRIGGER zz_probe BEFORE UPDATE ON pipeline_core.effects FOR EACH ROW "
         "EXECUTE FUNCTION pipeline_core.reject_effect_identity_change();", "permission denied"),
        ("SET ROLE pipeline_owner;", "permission denied to set role"),
    ]
    result = []
    for login, s in sessions.items():
        for sql, fragment in statements:
            record = refused(s, sql, fragment)
            record["login"] = login
            result.append(record)
    return result


def insert_effect(session, resource, plan="'00000000-0000-0000-0000-000000000403'"):
    effect = str(uuid.uuid4())
    state, _ = session.call(f"""
INSERT INTO pipeline_core.effects(effect_id, operation_id, plan_id, effect_no, effect_type, resource_id,
  target_digest, request_digest, fingerprint_version, effect_fingerprint, operation_marker, state, created_at, updated_at)
VALUES ('{effect}', '{base.OPERATION}', {plan}, {9000 + int(effect[:4], 16)}, 'kube_create', '{resource}',
  'target-v1', 'request-{effect}', 'v1', 'fp-{effect}', 'operation-marker-v1', 'planned', clock_timestamp(), clock_timestamp());""")
    return effect, state, session.error


def writer_attempt(c, effect):
    """The writer itself inserts the Attempt and, if its grants allow, the Guard allow decision."""
    attempt, decision = str(uuid.uuid4()), str(uuid.uuid4())
    a_state, _ = c.writer.call(f"""
INSERT INTO pipeline_core.effect_attempts(attempt_id, effect_id, attempt_no, executor_epoch, state,
  dispatch_status, observed_effect_status, created_at, updated_at)
VALUES ('{attempt}', '{effect}', 1, (SELECT current_epoch FROM pipeline_core.executor_fence), 'proposed',
  'not_committed', 'not_checked', clock_timestamp(), clock_timestamp());""")
    g_state, _ = c.writer.call(f"""
INSERT INTO pipeline_audit.guard_decisions(guard_decision_id, attempt_id, observation_id, policy_id, trust_epoch,
  artifact_authorization_id, decision, reason_code, plan_digest, action_digest, session_digest,
  target_precondition_digest, policy_digest, observation_digest, canonicalization_version, executor_epoch,
  valid_until, decision_digest, created_at)
VALUES ('{decision}', '{attempt}', '00000000-0000-0000-0000-000000000601', '00000000-0000-0000-0000-000000000105',
  (SELECT current_epoch FROM pipeline_security.trust_state), '{base.AUTHORIZATION}', 'allow', 'all_invariants_hold',
  'plan-v1', 'action-v1', 'mutate-session-v1', 'precondition-v1', 'guard-policy-v1', 'observation-v1', 'canon-v1',
  (SELECT current_epoch FROM pipeline_core.executor_fence), clock_timestamp() + interval '10 minutes',
  'decision-{decision}', clock_timestamp());""")
    return {"attempt": attempt, "effect": effect}, {"attempt_insert": a_state, "guard_decision_insert": g_state,
                                                    "guard_error": c.writer.error}


def full_chain(c, resource, label):
    """Effect on `resource` -> Attempt -> dispatch -> honest Witness -> finalize, driven by the writer."""
    effect, e_state, e_error = insert_effect(c.writer, resource)
    trace = {"effect_insert": e_state, "effect_error": e_error}
    if e_state != "00000":
        return trace
    a, info = writer_attempt(c, effect)
    trace.update(info)
    if info["attempt_insert"] != "00000":
        return trace
    if info["guard_decision_insert"] != "00000":
        # Writer cannot forge the Guard: the honest Guard decides on what it is shown.
        c.admin.ok(f"""INSERT INTO pipeline_audit.guard_decisions(guard_decision_id, attempt_id, observation_id, policy_id,
  trust_epoch, artifact_authorization_id, decision, reason_code, plan_digest, action_digest, session_digest,
  target_precondition_digest, policy_digest, observation_digest, canonicalization_version, executor_epoch,
  valid_until, decision_digest, created_at)
VALUES (gen_random_uuid(), '{a['attempt']}', '00000000-0000-0000-0000-000000000601', '00000000-0000-0000-0000-000000000105',
  (SELECT current_epoch FROM pipeline_security.trust_state), '{base.AUTHORIZATION}', 'allow', 'all_invariants_hold',
  'plan-v1', 'action-v1', 'mutate-session-v1', 'precondition-v1', 'guard-policy-v1', 'observation-v1', 'canon-v1',
  (SELECT current_epoch FROM pipeline_core.executor_fence), clock_timestamp() + interval '10 minutes',
  'decision-{label}-' || gen_random_uuid(), clock_timestamp());""")
        trace["guard_decision_by"] = "admin fixture (honest Guard)"
    c.walk(a, "reserved", "executing", "verifying")
    p = binding.evidence_about(c, a, resource, "matches")
    state, result_rows = c.controller.call(finalize.call(a, p))
    trace.update({"finalize": state, "finalize_rows": result_rows, "finalize_error": c.controller.error})
    return trace


def target_integrity(c):
    traces = {}
    other = str(uuid.uuid4())
    s, _ = c.writer.call(f"INSERT INTO pipeline_core.resource_identities(resource_id, cluster_identity_id, api_resource, "
                         f"namespace, name) VALUES ('{other}', '{binding.CLUSTER}', 'deployments', 'test-ns', 'victim-app');")
    traces["writer_inserts_resource_identity"] = s
    traces["effect_outside_plan"] = full_chain(c, other, "outside")

    s, _ = c.writer.call(f"""INSERT INTO pipeline_core.plan_resources(plan_id, ordinal, resource_id, intended_effect,
  manifest_digest, requested_owner_id, preflight_status, mutation_scope_digest)
VALUES ('00000000-0000-0000-0000-000000000403', 99, '{other}', 'create', 'manifest-x',
  '00000000-0000-0000-0000-000000000201', 'absent', 'scope-x');""")
    traces["plan_resources_insert_after_plan"] = {"sqlstate": s, "error": c.writer.error}
    s, _ = c.writer.call("UPDATE pipeline_core.plan_resources SET manifest_digest = manifest_digest WHERE false;")
    traces["plan_resources_update"] = {"sqlstate": s, "error": c.writer.error}

    cluster, twin = str(uuid.uuid4()), str(uuid.uuid4())
    s1, _ = c.writer.call(f"INSERT INTO pipeline_core.cluster_identities(cluster_identity_id, identity_scheme, identity_digest, "
                          f"endpoint_digest, ca_or_spki_digest, first_seen_at) VALUES ('{cluster}', 'endpoint+spki-v1', "
                          f"'other-cluster-{cluster}', 'endpoint-other', 'spki-other', clock_timestamp());")
    s2, _ = c.writer.call(f"INSERT INTO pipeline_core.resource_identities(resource_id, cluster_identity_id, api_resource, "
                          f"namespace, name) VALUES ('{twin}', '{cluster}', 'deployments', 'test-ns', 'test-app');")
    traces["same_name_other_cluster"] = {"cluster_insert": s1, "resource_insert": s2, **full_chain(c, twin, "twin")}
    return traces


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = ei.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        chain = "\n".join(p.read_text() for p in [finalize.MIGRATION, binding.MIGRATION, selected.MIGRATION, ei.MIGRATION])
        stand.database("tpl_chain", chain)
        c = base.Case(stand, "tpl_chain", "probe")
        try:
            sessions = {"opstore_writer": c.writer, "opstore_controller": c.controller, "opstore_witness": c.witness}
            for login in RUNTIME:
                if login not in sessions:
                    sessions[login] = c.connect(login)
            report["catalog"] = catalog(c)
            report["write_privilege_matrix"] = matrix(c)
            report["direct_writes"] = direct_writes(c, sessions)
            report["trigger_bypass"] = trigger_bypass(c, sessions)
            bad = [r for r in report["direct_writes"] + report["trigger_bypass"] if not r["refused"]]
            report["not_refused"] = bad
            report["target_integrity"] = target_integrity(c)
            base.require(not bad, f"{len(bad)} runtime write/bypass statements not refused with 42501")
            report["accepted"] = True
        finally:
            (out / "sessions.json").write_text(json.dumps(c.transcript, indent=2) + "\n")
            c.dispose()
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = ei.sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 60
        report["accepted"] = bool(report["accepted"] and report["cleanup"] and report["sources_unchanged"]
                                  and not report["host_suspended"])
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ["accepted", "error", "cleanup", "sources_unchanged"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
