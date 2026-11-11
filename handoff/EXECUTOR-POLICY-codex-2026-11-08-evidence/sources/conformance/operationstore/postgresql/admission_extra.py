#!/usr/bin/env python3
"""Supplement admission acceptance with UPDATE, defaults, replay and rollback.

Runs only the owned disposable 001-007 PostgreSQL profile. No external endpoint
or privileged Guard fallback is accepted. Binding bootstrap is explicitly a
metadata fixture based on a real Witness submit/check/finalize round trip.
"""
import argparse
import importlib.util
import json
import subprocess
from pathlib import Path
import time
import uuid

HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("admission_extra_base", HERE.with_name("admission.py"))
ad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ad)
base, finalize, q, sql = ad.base, ad.finalize, ad.q, ad.sql


def owned_update(c, revoke=None):
    f = ad.Flow(c)
    for version, state in enumerate(["reserved", "executing", "verifying"]):
        f.step(state, version)
    proof = ad.witness_proof(f)
    finalize.result(c, {"effect": f.eid, "attempt": f.aid}, proof, f"applied|succeeded|4|{proof}")
    binding = "binding-" + str(uuid.uuid4())
    c.admin.ok(f"""INSERT INTO pipeline_core.resource_bindings(binding_id,resource_id,owner_instance_id,
      artifact_authorization_id,uid,resource_version,generation,container_name,owner_marker,field_manager,
      binding_digest,established_by_operation,last_verification_id,last_verified_at,state,updated_at)
      VALUES(gen_random_uuid(),'{base.RESOURCE}','{ad.OWNER}','{base.AUTHORIZATION}','uid-v1','rv-v1',1,'app',
      '{f.op}','aprime-test','{binding}','{f.op}','{proof}',clock_timestamp(),'active',clock_timestamp());""")
    f.supersede()
    sid, osid, pid, aid, oid, gid = [str(uuid.uuid4()) for _ in range(6)]
    f.worker.value(sql("admit_session", f.iid, 2, sid, str(uuid.uuid4()), 600000, "worker-v2", "label"))
    f.observer.value(sql("admit_session", f.iid, 2, osid, str(uuid.uuid4()), 600000, "observer-v2", "label"))
    op = f.planner.value(sql("prepare_admitted_plan", f.iid, 2, sid, pid))
    statement = "SELECT pipeline_api.append_admitted_item(" + ",".join(q(v) for v in
                [pid, 0, base.RESOURCE, "ssa_update", "app"]) + ",decode(" + q(f.body.hex()) + ",'hex')," + \
                ",".join(q(v) for v in ["owned", binding, "uid-v1", "rv-v1", "aprime-test"]) + ");"
    f.planner.ok(statement)
    f.planner.value(sql("seal_admitted_plan", pid, 1))
    eid = f.worker.value(sql("create_admitted_effect", pid, 0))
    f.worker.value(sql("propose_admitted_attempt", eid, aid))
    f.observer.value(sql("observe_admitted_item", pid, 0, osid, oid, "healthy", "trusted", 600000))
    f.guard.value(sql("record_admitted_guard", aid, oid, gid, "allow", "test:owned", 600000))
    f.worker.value(sql("step_admitted_attempt", aid, 0, "reserved"))
    marker = sql("step_admitted_attempt", aid, 1, "executing")
    if revoke is None:
        f.worker.value(marker)
    else:
        security = c.connect("opstore_security")
        hp, wp = security.value("SELECT pg_backend_pid();"), f.worker.value("SELECT pg_backend_pid();")
        thread = None
        security.ok("BEGIN;")
        try:
            security.ok(f"SELECT pipeline_security.revoke_witness_key('{base.KEY}','revoked','test','test-operator');")
            thread, outcome = finalize.start_call(f.worker, marker)
            finalize.barrier(c, thread, outcome, hp, wp, "owned marker waits for binding key revocation")
            security.ok("COMMIT;" if revoke == "commit" else "ROLLBACK;")
            state, _ = finalize.completed(thread, outcome)
            if revoke == "commit":
                base.require(state == "23514" and "owned update binding is not current" in outcome.get("error", ""),
                             "owned marker crossed key revocation")
                base.require(c.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{aid}';")
                             == "reserved|not_committed", "revoked binding committed marker")
            else:
                base.require(state == "00000", "rolled-back revocation blocked owned marker")
        finally:
            security.ok("ROLLBACK;")
            if thread:
                thread.join(timeout=5)
    base.require(c.admin.value(f"SELECT effect_type||'|'||expected_binding_digest||'|'||expected_uid||'|'||expected_resource_version "
                              f"FROM pipeline_core.effects WHERE effect_id='{eid}';") == f"kube_ssa_update|{binding}|uid-v1|rv-v1",
                 "owned UPDATE lost binding/UID/RV")
    base.require(op != f.op and eid != f.eid, "new revision reused old operation/effect identity")


def independent(c):
    f, other = ad.Flow(c, effect=False), ad.Flow(c, suffix="b", effect=False)
    f.worker.ok("BEGIN;")
    try:
        f.worker.value(sql("create_admitted_effect", f.pid, 0))
        other.worker.value(sql("create_admitted_effect", other.pid, 0))
    finally:
        f.worker.ok("ROLLBACK;")


def replay_session(c):
    f = ad.Flow(c)
    rid = c.admin.value(f"SELECT run_id FROM pipeline_core.kube_sessions WHERE kube_session_id='{f.sid}';")
    query = f"SELECT to_jsonb(k)::text FROM pipeline_core.kube_sessions k WHERE kube_session_id='{f.sid}';"
    before = c.admin.value(query)
    result = f.worker.value(sql("admit_session", f.iid, 1, f.sid, rid, 600000, "worker-config", "label"))
    base.require(result == f.sid and c.admin.value(query) == before, "session replay changed lifetime or identity")
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_admission.events WHERE object_id='{f.sid}' AND kind='session';") == "1",
                 "session replay duplicated audit event")


def supersede_rollback(c, marker):
    f = ad.Flow(c, effect=marker)
    if marker:
        f.step("reserved", 0)
    command = sql("step_admitted_attempt", f.aid, 1, "executing") if marker else sql("create_admitted_effect", f.pid, 0)
    hp, wp = f.intake.value("SELECT pg_backend_pid();"), f.worker.value("SELECT pg_backend_pid();")
    thread = None
    f.intake.ok("BEGIN;")
    try:
        f.supersede()
        thread, outcome = finalize.start_call(f.worker, command)
        finalize.barrier(c, thread, outcome, hp, wp, "new work waits for supersede rollback")
        f.intake.ok("ROLLBACK;")
        state, _ = finalize.completed(thread, outcome)
        base.require(state == "00000", "rolled-back supersede blocked valid new work")
    finally:
        f.intake.ok("ROLLBACK;")
        if thread:
            thread.join(timeout=5)
    base.require(c.admin.value(f"SELECT revision FROM pipeline_admission.heads WHERE intent_id='{f.iid}';") == "1",
                 "rollback retained new head")
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_admission.events WHERE intent_id='{f.iid}' AND revision=2;") == "0",
                 "rollback retained supersede acceptance event")


def privileges(c):
    rows = c.admin.ok("""SELECT has_schema_privilege('admit_worker_a','pipeline_admission','USAGE'),
      has_table_privilege('admit_worker_a','pipeline_admission.principals','INSERT'),
      has_function_privilege('admit_worker_a','pipeline_api.record_admitted_guard(uuid,uuid,uuid,text,text,integer)','EXECUTE'),
      has_function_privilege('admit_worker_a','pipeline_admission.frame(text,text[])','EXECUTE'),
      has_sequence_privilege('admit_worker_a','pipeline_admission.events_seq_seq','USAGE');""")
    base.require(rows == ["f|f|f|f|f"], "default privileges escaped explicit revocation: " + str(rows))
    ad.happy(c)


def header_provenance(c):
    """Privileged draft corruption models a future bug in a definer API."""
    f = ad.Flow(c, sealed=False)
    c.admin.ok(f"UPDATE pipeline_core.deployment_plans SET canonicalization_version='foreign' WHERE plan_id='{f.pid}';")
    f.planner.expect(sql("seal_admitted_plan", f.pid, 1), "23514", "plan header/operation provenance mismatch",
                     "corrupt draft header was sealed")


def effect_foreign_keys(c):
    """Schema backstops reject a definer bug, independently of API checks."""
    f = ad.Flow(c)
    foreign = str(uuid.uuid4())
    c.admin.ok(f"""INSERT INTO pipeline_core.resource_identities
      SELECT (jsonb_populate_record(NULL::pipeline_core.resource_identities,
        to_jsonb(r)||jsonb_build_object('resource_id','{foreign}','name','foreign-target'))).*
      FROM pipeline_core.resource_identities r WHERE resource_id=(
        SELECT resource_id FROM pipeline_core.effects WHERE effect_id='{f.eid}');""")
    for changes, constraint in [
        ({"resource_id": foreign}, "admitted_effect_plan_resource_fk"),
        ({"operation_id": "00000000-0000-0000-0000-000000000701"}, "admitted_effect_plan_operation_fk")]:
        changes.update(effect_id=str(uuid.uuid4()), effect_no=1, effect_fingerprint=str(uuid.uuid4()))
        statement = "INSERT INTO pipeline_core.effects SELECT (jsonb_populate_record(NULL::pipeline_core.effects," + \
            "to_jsonb(e)||" + q(json.dumps(changes)) + f"::jsonb)).* FROM pipeline_core.effects e WHERE effect_id='{f.eid}';"
        c.admin.expect(statement, "23503", constraint, "effect bypassed schema provenance: " + constraint)


def installation_refusal(stand, out, name, chain, seed, message):
    """A prerequisite/active-history error must stop before any new API/ACL."""
    finalize.Stand.database(stand, name, chain)
    if seed:
        stand.script(name, seed)
    before = stand.script(name, "SELECT has_table_privilege('pipeline_writer','pipeline_core.effects','INSERT');")
    run = subprocess.run(stand.psql(name), input=ad.MIGRATION.read_text(), capture_output=True, text=True, timeout=60)
    (out / (name + ".log")).write_text(run.stdout + run.stderr)
    base.require(run.returncode == 3 and "ERROR:  23514:" in run.stderr and message in run.stderr,
                 "admission installation failed for wrong reason: " + name)
    base.require(stand.script(name, "SELECT to_regnamespace('pipeline_admission') IS NULL;").strip() == "t",
                 "rejected installation left schema")
    base.require(stand.script(name, "SELECT has_table_privilege('pipeline_writer','pipeline_core.effects','INSERT');") == before,
                 "rejected installation changed runtime grants")
    return {"name": name, "accepted": True, "exit_code": run.returncode, "sqlstate": "23514"}


def sources():
    return {**ad.sources(), str(HERE.relative_to(base.ROOT)): base.digest(HERE)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    report = {"accepted": False, "sources_before": sources(), "cases": [], "installation": [], "image": base.IMAGE}
    wall, mono = time.time(), time.monotonic()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        ad.install(stand, "tpl_extra", ad.MIGRATION.read_text())
        for name, fn in [("owned_update", owned_update),
                         ("owned_key_revoke_commit", lambda c: owned_update(c, "commit")),
                         ("owned_key_revoke_rollback", lambda c: owned_update(c, "rollback")),
                         ("independent_scopes", independent),
                         ("session_replay", replay_session),
                         ("header_provenance", header_provenance),
                         ("effect_foreign_keys", effect_foreign_keys),
                         ("supersede_rollback_effect", lambda c: supersede_rollback(c, False)),
                         ("supersede_rollback_marker", lambda c: supersede_rollback(c, True))]:
            record = base.run_case(stand, "tpl_extra", name, fn, out / name)
            report["cases"].append(record)
            base.require(record["accepted"], "admission extra case failed: " + name)
        finalize.Stand.database(stand, "tpl_defaults", ad.previous())
        stand.script("tpl_defaults", """ALTER DEFAULT PRIVILEGES GRANT ALL ON TABLES TO pipeline_writer;
          ALTER DEFAULT PRIVILEGES GRANT ALL ON SEQUENCES TO pipeline_writer;
          ALTER DEFAULT PRIVILEGES GRANT EXECUTE ON FUNCTIONS TO pipeline_writer;
          ALTER DEFAULT PRIVILEGES FOR ROLE pipeline_owner GRANT USAGE ON SCHEMAS TO pipeline_writer;""")
        stand.script("tpl_defaults", ad.MIGRATION.read_text())
        ad.bootstrap(stand, "tpl_defaults")
        record = base.run_case(stand, "tpl_defaults", "default_privileges", privileges, out / "default_privileges")
        report["cases"].append(record)
        base.require(record["accepted"], "default privilege profile failed")
        without_006 = "\n".join(p.read_text() for p in [finalize.MIGRATION, ad.ei.binding.MIGRATION, ad.ei.selected.MIGRATION])
        without_005 = "\n".join(p.read_text() for p in [finalize.MIGRATION, ad.ei.binding.MIGRATION, ad.ei.MIGRATION])
        for name, chain, seed, message in [
            ("missing_006", without_006, "", "admission requires 004/005/006"),
            ("missing_005", without_005, "", "admission requires 004/005/006"),
            ("active_historical_dispatch", ad.previous(), """UPDATE pipeline_core.effect_attempts
                SET state='reserved',state_version=state_version+1 WHERE attempt_id='00000000-0000-0000-0000-000000000901';
                UPDATE pipeline_core.effect_attempts SET state='executing',state_version=state_version+1,
                dispatch_status='may_have_been_sent',dispatched_at=clock_timestamp()
                WHERE attempt_id='00000000-0000-0000-0000-000000000901';""", "quiescent historical work")]:
            report["installation"].append(installation_refusal(stand, out, name, chain, seed, message))
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 60
        report["accepted"] = report["accepted"] and report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    print(json.dumps({key: report.get(key) for key in ["accepted", "error", "cleanup", "sources_unchanged"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
