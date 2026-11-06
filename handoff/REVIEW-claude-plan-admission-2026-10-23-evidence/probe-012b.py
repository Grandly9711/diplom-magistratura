#!/usr/bin/env python3
"""Claude re-review probe of Codex 012 after the owner's second answer and SE-01, on owned disposable PostgreSQL.

Usage: python3 -I -B probe-012b.py <tree with 001-012> <new output directory>
Installs the chain of Codex's attempt_sessions runner (base, 001-010 outcome
bootstrap, 011, 012). Never edits the tree; each measurement uses its own
cloned database and the real scoped LOGINs. The privileged session is used
only for catalog reads, the operator bootstrap REVOKE TEMPORARY, fixture budget
rows that no admission API writes, one owner-side CHECK probe, and extra
worker LOGIN registrations.

Complements probe-012.py (first owner decision, 97e3a56). Oracles (exit 1 if
violated): SE-01 closure on the original traces, use-fact ACLs at table and
column level including PUBLIC, receipt barrier after cancellation and for the
legacy writer, the reason/source CHECK, and catalog hygiene. Entries prefixed
"observe_" record behavior the owner has not settled (budget release) or that
the review has to classify (authorization expiry without a live Attempt).
"""
import importlib.util
import json
from pathlib import Path
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("sessions_review",
                                              root / "conformance/operationstore/postgresql/attempt_sessions.py")
se = importlib.util.module_from_spec(spec)
spec.loader.exec_module(se)
oo, scope, ad, base, sql = se.outcome, se.scope, se.ad, se.base, se.sql
assert base.ROOT == root, "fixture ROOT differs from the requested root"
ad.Flow, ad.witness_proof = se.Flow, scope.witness_proof
report = {"accepted": False, "chain": "base + 001-012, attempt_sessions bootstrap"}
ORACLES = []
USE_FACTS = ["pipeline_core.budget_accounts", "pipeline_core.budget_reservations",
             "pipeline_core.recovery_episodes", "pipeline_core.cooldowns"]


def call(session, statement):
    state, rows = session.call(statement)
    return {"sqlstate": state, "error": session.error, "rows": rows}


def expect(name, result, state, fragment=""):
    ORACLES.append({"name": name, "expected": [state, fragment], "actual": [result["sqlstate"], result["error"]],
                    "held": result["sqlstate"] == state and fragment in result["error"]})
    return result


def expect_value(name, actual, expected):
    ORACLES.append({"name": name, "expected": expected, "actual": actual, "held": actual == expected})
    return actual


def attempt(c, aid):
    return c.admin.value(f"SELECT state||'|'||dispatch_status||'|'||state_version FROM pipeline_core.effect_attempts "
                         f"WHERE attempt_id='{aid}';")


def cancel(f, reason, version):
    return sql("cancel_admitted_attempt", f.aid, version, se.epoch(f), reason)


def receipt(aid):
    return (f"INSERT INTO pipeline_audit.effect_receipts(receipt_id,attempt_id,ordinal,receipt_kind,outcome,"
            f"observed_effect_status,schema_version,envelope_digest,observed_at) VALUES('{uuid.uuid4()}','{aid}',0,"
            f"'api_response','unknown','unknown','v1','probe-{uuid.uuid4()}',clock_timestamp());")


def new_attempt(c, f):
    """Fresh session and Attempt for the same Effect; returns the propose result."""
    sid = str(uuid.uuid4())
    issued = call(f.coordinator, sql("issue_admitted_session", f.iid, 1, f.worker.role, se.epoch(f), sid,
                                     str(uuid.uuid4()), 600000, "c", "l"))
    proposed = call(c.connect(f.worker.role), sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()), sid))
    return {"issue": issued, "propose": proposed}


def release(c, seconds):
    args = scope.authority.release_args(c, artifact="sha256:artifact-v1", envelope=uuid.uuid4().bytes,
                                        payload=uuid.uuid4().bytes,
                                        expiry=c.admin.value(f"SELECT clock_timestamp()+interval '{seconds} seconds';"))
    c.connect("admit_authorizer_a").value(scope.authority.release_command(args))
    return args["id"]


def wait_release_expired(c, rid):
    deadline = time.monotonic() + 15
    while c.admin.value(f"SELECT valid_until<=clock_timestamp() FROM pipeline_security.artifact_authorizations "
                        f"WHERE artifact_authorization_id='{rid}';") != "t":
        if time.monotonic() > deadline:
            raise base.SetupFailure("release did not expire on DB clock")
        time.sleep(0.03)


def catalog(c):
    rows = c.admin.ok("""SELECT p.oid::regprocedure||E'\\t'||pg_get_userbyid(p.proowner)||E'\\t'||
  coalesce((SELECT substr(x,13) FROM unnest(p.proconfig) x WHERE x LIKE 'search_path=%'),'')
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname LIKE 'pipeline\\_%' ORDER BY 1;""")
    unsafe = []
    for row in rows:
        name, owner, path = row.split("\t")
        parts = [p.strip() for p in path.split(",")] if path else []
        if not parts or parts[0] != "pg_catalog" or parts[-1] != "pg_temp":
            unsafe.append(f"{name} owner={owner} path={path or '-'}")
    expect_value("every pipeline_* function: pg_catalog first, pg_temp last", unsafe, [])
    owners = c.admin.ok("""SELECT p.oid::regprocedure||':'||pg_get_userbyid(p.proowner) FROM pg_proc p
  WHERE p.oid IN ('pipeline_api.cancel_admitted_attempt(uuid,bigint,bigint,text)'::regprocedure,
                  'pipeline_api.cancel_proposed_attempt(uuid,bigint,bigint,text)'::regprocedure,
                  'pipeline_api.finish_admitted_attempt(uuid,bigint,text)'::regprocedure,
                  'pipeline_admission.validate_admitted_receipt()'::regprocedure) ORDER BY 1;""")
    expect_value("012 definer APIs and receipt barrier owned by pipeline_owner",
                 [r.split(":")[-1] for r in owners], ["pipeline_owner"] * 4)
    execute = c.admin.ok("""SELECT r.rolname||':'||coalesce((SELECT string_agg(p.purpose,',' ORDER BY p.purpose)
      FROM pipeline_admission.principals p WHERE p.login=r.rolname),'-')
  FROM pg_roles r WHERE r.rolcanlogin AND NOT r.rolsuper AND r.rolname<>'pipeline_owner'
    AND has_function_privilege(r.oid,'pipeline_api.cancel_admitted_attempt(uuid,bigint,bigint,text)','EXECUTE')
  ORDER BY 1;""")
    expect_value("only coordinator principals can EXECUTE cancel_admitted_attempt",
                 [r for r in execute if not r.endswith(":coordinator")], [])
    tables = ",".join(f"('{t}')" for t in USE_FACTS)
    writers = c.admin.ok(f"""SELECT r.rolname||':'||t.tbl||':'||p.priv FROM
  (SELECT oid,rolname FROM pg_roles WHERE NOT rolsuper AND rolname<>'pipeline_owner' AND rolname NOT LIKE 'pg\\_%'
   UNION ALL SELECT 0,'PUBLIC') r
  CROSS JOIN (VALUES {tables}) t(tbl)
  CROSS JOIN (VALUES ('INSERT'),('UPDATE'),('DELETE'),('TRUNCATE')) p(priv)
  WHERE (r.oid<>0 AND (has_table_privilege(r.oid,t.tbl,p.priv) OR
          (p.priv IN ('INSERT','UPDATE') AND has_any_column_privilege(r.oid,t.tbl,p.priv))))
     OR (r.oid=0 AND EXISTS(SELECT 1 FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) a
          WHERE c.oid=t.tbl::regclass AND a.grantee=0 AND a.privilege_type=p.priv))
  ORDER BY 1;""")
    expect_value("no role or PUBLIC writes use facts (table or column level)", writers, [])
    trigger = c.admin.ok("""SELECT tgname||':'||tgenabled::text||':'||pg_get_triggerdef(oid) FROM pg_trigger
  WHERE tgrelid='pipeline_audit.effect_receipts'::regclass AND NOT tgisinternal ORDER BY 1;""")
    expect_value("receipt barrier is an enabled BEFORE INSERT row trigger",
                 [t for t in trigger if t.startswith("receipt_admission_context:O:") and "BEFORE INSERT" in t
                  and "FOR EACH ROW" in t] != [], True)
    direct = c.admin.ok("""SELECT r.rolname||':'||t.tbl||':'||p.priv FROM pg_roles r
  CROSS JOIN (VALUES ('pipeline_admission.attempt_terminations'),('pipeline_admission.attempt_sessions'),
                     ('pipeline_admission.session_grants'),('pipeline_core.effect_attempts'),
                     ('pipeline_core.kube_sessions'),('pipeline_audit.guard_decisions'),
                     ('pipeline_admission.operation_closures'),('pipeline_core.operations')) t(tbl)
  CROSS JOIN (VALUES ('INSERT'),('UPDATE'),('DELETE'),('TRUNCATE')) p(priv)
  WHERE NOT r.rolsuper AND r.rolname<>'pipeline_owner' AND r.rolname NOT LIKE 'pg\\_%'
    AND has_table_privilege(r.oid,t.tbl,p.priv) ORDER BY 1;""")
    expect_value("no runtime role writes proof/attempt/operation rows directly", direct, [])
    receipts = c.admin.ok("""SELECT rolname FROM pg_roles WHERE rolcanlogin AND NOT rolsuper AND rolname<>'pipeline_owner'
  AND has_table_privilege(oid,'pipeline_audit.effect_receipts','INSERT') ORDER BY 1;""")
    return {"functions": len(rows), "owners": owners, "cancel_execute": execute, "use_fact_writers": writers,
            "receipt_triggers": trigger, "receipt_insert_logins_observation": receipts}


def se01(c, kind, foreign):
    """The probe-012 finding traces; after the fix the write fails and the coordinator exit works."""
    f = se.Flow(c, suffix="b" if foreign else "a", ttl=2000)
    w = c.connect("admit_worker_a") if foreign else f.worker
    label = ("foreign " if foreign else "own ") + kind
    if kind == "budget":
        episode = str(uuid.uuid4())
        expect(label + ": worker write of use facts refused",
               call(w, f"INSERT INTO pipeline_core.recovery_episodes(episode_id,intent_id,intent_revision,kube_session_id,"
                       f"started_at,deadline_at,state) VALUES('{episode}','{f.iid}',1,'{f.sid}',clock_timestamp(),"
                       f"clock_timestamp()+interval '1 hour','active');"), "42501", "permission denied")
        expect(label + ": worker budget reservation refused",
               call(w, f"INSERT INTO pipeline_core.budget_reservations VALUES('{uuid.uuid4()}','{uuid.uuid4()}','{f.aid}',1,"
                       f"'released',clock_timestamp(),clock_timestamp());"), "42501", "permission denied")
    else:
        expect(label + ": receipt on Proposed refused", call(w, receipt(f.aid)), "23514", "receipt requires dispatch marker")
    se.wait_expired(f)
    expect(label + ": coordinator still cancels", call(f.coordinator, cancel(f, "SessionExpiredBeforeReserve", 0)), "00000")
    fresh = new_attempt(c, f)
    expect(label + ": fresh Attempt proposed", fresh["propose"], "00000")
    return {"attempt": attempt(c, f.aid), "fresh": fresh}


def receipt_after_cancel(c):
    f = se.Flow(c, ttl=2000)
    f.step("reserved", 0)
    se.wait_expired(f)
    expect("Reserved cancelled by coordinator", call(f.coordinator, cancel(f, "SessionExpiredBeforeDispatch", 1)), "00000")
    expect("bound worker receipt after cancellation refused", call(f.worker, receipt(f.aid)), "23514",
           "receipt requires dispatch marker")
    return {"attempt": attempt(c, f.aid)}


def receipt_legacy_writer(c):
    f = se.Flow(c)
    f.dispatch()
    expect("legacy opstore_writer receipt on admitted Attempt refused", call(c.connect("opstore_writer"), receipt(f.aid)),
           "23514", "receipt worker binding denied")
    expect("bound worker receipt after marker accepted", call(f.worker, receipt(f.aid)), "00000")
    return {"attempt": attempt(c, f.aid)}


def source_reason_check(c):
    """Owner-side insert bypasses the API but not the table CHECK."""
    f = se.Flow(c)
    f.step("reserved", 0)
    row = c.admin.value(f"SELECT session_id FROM pipeline_admission.attempt_sessions WHERE attempt_id='{f.aid}';")
    result = call(c.admin, f"""INSERT INTO pipeline_admission.attempt_terminations(attempt_id,from_state,from_version,
  terminal_version,state,reason_code,guard_id,session_id,requested_by,requested_role_oid,coordinator_epoch)
  VALUES('{f.aid}','reserved',1,2,'cancelled','SessionExpiredBeforeReserve','{f.gid}','{row}','probe',
  'admit_coordinator_a'::regrole::oid,{se.epoch(f)});""")
    expect("CHECK refuses a Proposed-only reason recorded from Reserved", result, "23514", "termination_source_reason")
    expect_value("Reserved unchanged after CHECK refusal", attempt(c, f.aid), "reserved|not_committed|1")
    return {"insert": result}


def observe_reserved_budget(c):
    """Owner variant open: does Reserved cancellation release a fixture reservation?"""
    f = se.Flow(c, ttl=2000)
    f.step("reserved", 0)
    episode, budget, reservation = [str(uuid.uuid4()) for _ in range(3)]
    c.admin.ok(f"INSERT INTO pipeline_core.recovery_episodes(episode_id,intent_id,intent_revision,kube_session_id,started_at,"
               f"deadline_at,state) VALUES('{episode}','{f.iid}',1,'{f.sid}',clock_timestamp(),clock_timestamp()+interval '1 hour',"
               f"'active'); INSERT INTO pipeline_core.budget_accounts(budget_id,episode_id,budget_kind,limit_value,reserved_value,state) "
               f"VALUES('{budget}','{episode}','attempts',2,1,'open'); INSERT INTO pipeline_core.budget_reservations "
               f"VALUES('{reservation}','{budget}','{f.aid}',1,'reserved',clock_timestamp(),NULL);")
    se.wait_expired(f)
    result = {"cancel": call(f.coordinator, cancel(f, "SessionExpiredBeforeDispatch", 1)), "attempt": attempt(c, f.aid)}
    result["reservation"] = c.admin.value(f"SELECT state||'|'||(finalized_at IS NOT NULL) FROM pipeline_core.budget_reservations "
                                          f"WHERE budget_reservation_id='{reservation}';")
    result["account_reserved_value"] = c.admin.value(f"SELECT reserved_value FROM pipeline_core.budget_accounts "
                                                     f"WHERE budget_id='{budget}';")
    result["admission_budget_writers"] = c.admin.ok("""SELECT p.oid::regprocedure FROM pg_proc p
  JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname LIKE 'pipeline\\_%'
    AND p.prosrc ~* '(insert into|update) pipeline_core\\.budget_(reservations|accounts)' ORDER BY 1;""")
    return result


def status(f):
    return oo.status(f)


def observe_authorization_no_attempt(c):
    """Authorization expires before the first Attempt: is there any path to the owner's rejected?"""
    rid = release(c, 4)
    f = se.Flow(c, authorization=rid, effect=False)
    wait_release_expired(c, rid)
    result = {"create_effect": call(f.worker, sql("create_admitted_effect", f.pid, 0))}
    if result["create_effect"]["sqlstate"] == "00000":
        f.eid = result["create_effect"]["rows"][0]
        result["propose"] = call(f.worker, sql("propose_admitted_attempt", f.eid, f.aid, f.sid))
    result["status_after_expiry"] = status(f)
    result["intake_cancel"] = call(f.intake, sql("cancel_admitted_operation", f.pid))
    result["status_after_intake_cancel"] = status(f)
    return result


def observe_authorization_after_technical(c):
    """Technical cancellation while authorization is valid, then authorization expires."""
    rid = release(c, 8)
    f = se.Flow(c, authorization=rid, ttl=2000, guard=False)
    se.wait_expired(f)
    result = {"authorization_valid_at_cancel": c.admin.value(
        f"SELECT valid_until>clock_timestamp() FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id='{rid}';"),
        "technical_cancel": call(f.coordinator, cancel(f, "SessionExpiredBeforeReserve", 0))}
    wait_release_expired(c, rid)
    result["fresh"] = new_attempt(c, f)
    result["final_reason_on_cancelled"] = call(f.coordinator, cancel(f, "AuthorizationExpiredBeforeReserve", 0))
    result["status"] = status(f)
    return result


def observe_authorization_precedence(c):
    """Session and authorization both expired: may the coordinator choose the technical reason?"""
    rid = release(c, 4)
    f = se.Flow(c, authorization=rid, ttl=2000, guard=False)
    se.wait_expired(f)
    wait_release_expired(c, rid)
    result = {"technical_cancel": call(f.coordinator, cancel(f, "SessionExpiredBeforeReserve", 0))}
    result["status_after_technical"] = status(f)
    result["final_reason_after"] = call(f.coordinator, cancel(f, "AuthorizationExpiredBeforeReserve", 0))
    result["fresh"] = new_attempt(c, f)
    result["status"] = status(f)
    return result


MEASUREMENTS = {"catalog": catalog,
                "se01_own_budget": lambda c: se01(c, "budget", False),
                "se01_foreign_budget": lambda c: se01(c, "budget", True),
                "se01_own_receipt": lambda c: se01(c, "receipt", False),
                "se01_foreign_receipt": lambda c: se01(c, "receipt", True),
                "receipt_after_cancel": receipt_after_cancel, "receipt_legacy_writer": receipt_legacy_writer,
                "source_reason_check": source_reason_check, "observe_reserved_budget": observe_reserved_budget,
                "observe_authorization_no_attempt": observe_authorization_no_attempt,
                "observe_authorization_after_technical": observe_authorization_after_technical,
                "observe_authorization_precedence": observe_authorization_precedence}


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = se.hygiene.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = se.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        se.install(stand, "tpl_review", se.MIGRATION.read_text())
        for name, fn in MEASUREMENTS.items():
            c = base.Case(stand, "tpl_review", name)
            try:
                report[name] = fn(c)
            finally:
                (out / (name + ".sessions.json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
                c.dispose()
            print(name + ": measured", flush=True)
        report["oracles"] = ORACLES
        failed = [o for o in ORACLES if not o["held"]]
        base.require(not failed, "oracles violated: " + json.dumps(failed))
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
        report["oracles"] = ORACLES
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = se.sources()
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
