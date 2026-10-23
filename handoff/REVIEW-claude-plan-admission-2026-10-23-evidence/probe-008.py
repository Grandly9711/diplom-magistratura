#!/usr/bin/env python3
"""Claude re-review probe for AD-01/AD-02 (008) on owned disposable PostgreSQL.

Usage: python3 -I -B probe-008.py <repository root> <new output directory>
Installs the chain of Codex's admission_authority runner (base, 001-008,
operator bootstrap with Authorizer/coordinator LOGINs and release roots for
scopes A and B). Never edits the repository; each measurement uses its own
database cloned from that template.

Oracles (exit 1 if violated): the two review traces of AD-01/AD-02 must now be
refused with 42501, and scope B must still progress. Other entries are review
measurements of the new Authorizer/coordinator surface.
"""
import importlib.util
import json
from pathlib import Path
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("authority_review",
                                              root / "conformance/operationstore/postgresql/admission_authority.py")
au = importlib.util.module_from_spec(spec)
spec.loader.exec_module(au)
ad, base, finalize, sql = au.ad, au.base, au.finalize, au.sql
assert base.ROOT == root, "fixture ROOT differs from the requested root"
report = {"accepted": False, "chain": "base 12.09/22.09/28.09 + 001-008 + admission/authority bootstrap"}


def call(session, statement):
    state, rows = session.call(statement)
    return {"sqlstate": state, "error": session.error, "rows": rows}


def attempt(c, f):
    return c.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")


def forged_authorization(c):
    """AD-01 trace of the first review: the worker creates its own evidence and allow row."""
    worker = c.connect("admit_worker_a")
    forged, evidence = str(uuid.uuid4()), str(uuid.uuid4())
    return {"evidence_insert": call(worker, f"""INSERT INTO pipeline_audit.evidence_objects(evidence_id, evidence_kind,
  schema_version, content_digest, storage_ref) VALUES ('{evidence}', 'artifact_verification', 'v1',
  'forged-evidence-{evidence}', 'test://forged');"""),
            "authorization_insert": call(worker, f"""INSERT INTO pipeline_security.artifact_authorizations(
  artifact_authorization_id, artifact_digest, trust_policy_id, trust_policy_version, trust_epoch, signer_set_digest,
  signature_count, required_signature_count, verdict, reason_code, evidence_id, authorized_at, valid_until,
  authorization_digest) SELECT '{forged}', 'sha256:forged-artifact', '{au.POLICY}', 1, current_epoch,
  'forged-signers', 1, 1, 'allow', 'signature_valid', '00000000-0000-0000-0000-00000000e002', clock_timestamp(),
  clock_timestamp() + interval '1 hour', 'forged-{forged}' FROM pipeline_security.trust_state;""")}


def fence_by_worker(c):
    """AD-02 trace of the first review, then scope B must still create its Effect."""
    other = ad.Flow(c, suffix="b", effect=False)
    worker = c.connect("admit_worker_a")
    result = {"lease_extension": call(worker, "UPDATE pipeline_core.executor_epochs SET lease_expires_at = "
                                              "lease_expires_at + interval '1 day' WHERE state = 'active';"),
              "fence_rotation": call(worker, """WITH n AS (INSERT INTO pipeline_core.executor_epochs(holder_id,
  lease_expires_at, state) VALUES ('scope-a-worker', clock_timestamp() + interval '1 hour', 'active') RETURNING epoch)
UPDATE pipeline_core.executor_fence SET current_epoch = (SELECT epoch FROM n), updated_at = clock_timestamp();""")}
    result["scope_b_create_effect"] = call(other.worker, sql("create_admitted_effect", other.pid, 0))
    return result


def catalog(c):
    result = {}
    for login in ["admit_worker_a", "admit_authorizer_a", "admit_coordinator_a", "opstore_writer"]:
        writes = [r.split("|") for r in c.admin.ok(f"""SELECT c.oid::regclass::text, string_agg(p, ',' ORDER BY p)
            FROM pg_class c CROSS JOIN unnest(ARRAY['INSERT','UPDATE','DELETE','TRUNCATE']) p
            WHERE c.relkind IN ('r','p') AND c.relnamespace::regnamespace::text LIKE 'pipeline%'
              AND has_table_privilege('{login}', c.oid, p) GROUP BY 1 ORDER BY 1;""")]
        definers = c.admin.ok(f"""SELECT p.oid::regprocedure::text FROM pg_proc p
            WHERE p.pronamespace::regnamespace::text LIKE 'pipeline%' AND p.prosecdef
              AND has_function_privilege('{login}', p.oid, 'EXECUTE') ORDER BY 1;""")
        result[login] = {"table_writes": {w[0]: w[1] for w in writes}, "definer_execute": definers}
    return result


def cross_scope_authorization(c):
    """Scope B's Authorizer records a release; scope A's Intake references it."""
    args = au.release_args(c, artifact="sha256:scope-b-release")
    result = {"record_by_b": call(c.connect("admit_authorizer_b"), au.release_command(args))}
    result["check_scope"] = c.admin.value(f"SELECT scope_id FROM pipeline_admission.release_checks "
                                          f"WHERE authorization_id='{args['id']}';")
    f = au.ArtifactFlow(c, args["id"], args["artifact"])
    result["intent_scope"] = c.admin.value(f"SELECT scope_id FROM pipeline_admission.intents WHERE intent_id='{f.iid}';")
    result["reserve"], result["marker"] = call(f.worker, sql("step_admitted_attempt", f.aid, 0, "reserved")), None
    result["marker"] = call(f.worker, sql("step_admitted_attempt", f.aid, 1, "executing"))
    result["reached"] = attempt(c, f)
    return result


def legacy_authorization(c):
    """New intents may still reference an operator-seeded authorization without any release check."""
    f = ad.Flow(c)
    result = {"release_check_rows": c.admin.value(f"SELECT count(*) FROM pipeline_admission.release_checks "
                                                  f"WHERE authorization_id='{base.AUTHORIZATION}';"),
              "reserve": call(f.worker, sql("step_admitted_attempt", f.aid, 0, "reserved")),
              "marker": call(f.worker, sql("step_admitted_attempt", f.aid, 1, "executing"))}
    result["reached"] = attempt(c, f)
    return result


def authorization_lifetime(c):
    """Recorded validity is capped at 10 minutes and the intent pins one authorization row."""
    authorizer = c.connect("admit_authorizer_a")
    long_args = au.release_args(c, expiry=c.admin.value("SELECT clock_timestamp()+interval '11 minutes';"))
    result = {"record_11_minutes": call(authorizer, au.release_command(long_args))}
    args = au.release_args(c, expiry=c.admin.value("SELECT clock_timestamp()+interval '4 seconds';"))
    result["record_4_seconds"] = call(authorizer, au.release_command(args))
    f = au.ArtifactFlow(c, args["id"], args["artifact"])
    time.sleep(5)
    result["reserve_after_expiry"] = call(f.worker, sql("step_admitted_attempt", f.aid, 0, "reserved"))
    fresh = au.release_args(c, artifact=args["artifact"])
    result["fresh_record_same_artifact"] = call(authorizer, au.release_command(fresh))
    result["intent_authorization_after_fresh_record"] = c.admin.value(
        f"SELECT artifact_authorization_id FROM pipeline_core.accepted_intents WHERE intent_id='{f.iid}';")
    result["reserve_after_fresh_record"] = call(f.worker, sql("step_admitted_attempt", f.aid, 0, "reserved"))
    return result


def coordinator_scope(c):
    """A coordinator registered for scope A advances the global fence; scope B's sealed plan is affected."""
    other = ad.Flow(c, suffix="b", effect=False)
    current = c.admin.value("SELECT current_epoch FROM pipeline_core.executor_fence;")
    coordinator = c.connect("admit_coordinator_a")
    result = {"coordinator_scope": c.admin.value("SELECT scope_id FROM pipeline_admission.principals "
                                                 "WHERE login='admit_coordinator_a';"),
              "advance": call(coordinator, f"SELECT pipeline_api.manage_admission_epoch('{uuid.uuid4()}',{current},"
                                           f"'advance','coordinator-a',600000);")}
    result["scope_b_create_effect"] = call(other.worker, sql("create_admitted_effect", other.pid, 0))
    return result


MEASUREMENTS = {"forged_authorization": forged_authorization, "fence_by_worker": fence_by_worker,
                "catalog": catalog, "cross_scope_authorization": cross_scope_authorization,
                "legacy_authorization": legacy_authorization, "authorization_lifetime": authorization_lifetime,
                "coordinator_scope": coordinator_scope}


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = au.sources() if hasattr(au, "sources") else ad.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        au.install(stand, "tpl_review", au.MIGRATION.read_text())
        for name, fn in MEASUREMENTS.items():
            c = base.Case(stand, "tpl_review", name)
            try:
                report[name] = fn(c)
            finally:
                (out / (name + ".sessions.json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
                c.dispose()
            print(name + ": measured", flush=True)
        f, w = report["forged_authorization"], report["fence_by_worker"]
        base.require(f["evidence_insert"]["sqlstate"] == "42501" and f["authorization_insert"]["sqlstate"] == "42501",
                     "AD-01 trace not refused with 42501: " + json.dumps(f))
        base.require(w["lease_extension"]["sqlstate"] == "42501" and w["fence_rotation"]["sqlstate"] == "42501",
                     "AD-02 trace not refused with 42501: " + json.dumps(w))
        base.require(w["scope_b_create_effect"]["sqlstate"] == "00000", "scope B did not progress: " + json.dumps(w))
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = au.sources() if hasattr(au, "sources") else ad.sources()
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
