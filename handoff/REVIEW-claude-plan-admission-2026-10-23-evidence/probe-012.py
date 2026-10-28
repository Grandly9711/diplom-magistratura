#!/usr/bin/env python3
"""Claude review probe of Codex 012 (AD-03/AD-04, owner decision 26.10) on owned disposable PostgreSQL.

Usage: python3 -I -B probe-012.py <tree with 001-012> <new output directory>
Installs the chain of Codex's attempt_sessions runner (base, 001-010 outcome
bootstrap, 011, 012). Never edits the tree; each measurement uses its own
cloned database and the real scoped LOGINs. The privileged session is used
only for catalog reads, the operator bootstrap REVOKE TEMPORARY, fixture budget
rows that no admission API writes, and a same-scope second worker registration.

Oracles (exit 1 if violated) cover the first owner decision, which 97e3a56
implements, plus catalog hygiene from 011. Entries marked "owner-2" record the
current behavior against the owner's later answers (reason matrix, supersede,
reserved cancellation by coordinator only, budget release, rejected status);
they are observations for this commit, not oracles.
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


def bootstrap(c):
    c.admin.ok(f'REVOKE TEMPORARY ON DATABASE "{c.database}" FROM PUBLIC;')


def catalog(c):
    """011 hygiene after 012, and who holds the new cancellation and proof tables."""
    rows = c.admin.ok("""SELECT p.oid::regprocedure||E'\\t'||pg_get_userbyid(p.proowner)||E'\\t'||
  coalesce((SELECT substr(x,13) FROM unnest(p.proconfig) x WHERE x LIKE 'search_path=%'),'')
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname LIKE 'pipeline\\_%' ORDER BY 1;""")
    unsafe, owners = [], {}
    for row in rows:
        name, owner, path = row.split("\t")
        owners[owner] = owners.get(owner, 0) + 1
        parts = [p.strip() for p in path.split(",")] if path else []
        if not parts or parts[0] != "pg_catalog" or parts[-1] != "pg_temp":
            unsafe.append(f"{name} owner={owner} path={path or '-'}")
    expect_value("every pipeline_* function: pg_catalog first, pg_temp last", unsafe, [])
    new_owner = c.admin.ok("""SELECT p.oid::regprocedure||':'||pg_get_userbyid(p.proowner) FROM pg_proc p
  WHERE p.oid IN ('pipeline_api.cancel_proposed_attempt(uuid,bigint,bigint,text)'::regprocedure,
                  'pipeline_api.finish_admitted_attempt(uuid,bigint,text)'::regprocedure,
                  'pipeline_api.issue_admitted_session(uuid,bigint,text,bigint,uuid,uuid,integer,text,text)'::regprocedure)
  ORDER BY 1;""")
    expect_value("new definer APIs owned by pipeline_owner", [r.split(":")[-1] for r in new_owner], ["pipeline_owner"] * 3)
    bootstrap(c)
    temp = c.admin.ok("""SELECT rolname FROM pg_roles WHERE rolcanlogin AND NOT rolsuper
  AND has_database_privilege(oid, current_database(), 'TEMPORARY') ORDER BY 1;""")
    expect_value("no runtime LOGIN has TEMP in the case clone", temp, [])
    cancel = c.admin.ok("""SELECT r.rolname||':'||coalesce((SELECT string_agg(p.purpose,',' ORDER BY p.purpose)
      FROM pipeline_admission.principals p WHERE p.login=r.rolname),'-')
  FROM pg_roles r WHERE r.rolcanlogin AND NOT r.rolsuper AND r.rolname<>'pipeline_owner'
    AND has_function_privilege(r.oid,'pipeline_api.cancel_proposed_attempt(uuid,bigint,bigint,text)','EXECUTE')
  ORDER BY 1;""")
    expect_value("only coordinator principals can EXECUTE cancel_proposed_attempt",
                 [r for r in cancel if not r.endswith(":coordinator")], [])
    writers = c.admin.ok("""SELECT r.rolname||':'||t.tbl||':'||p.priv FROM pg_roles r
  CROSS JOIN (VALUES ('pipeline_admission.attempt_terminations'),('pipeline_admission.attempt_sessions'),
                     ('pipeline_admission.session_grants'),('pipeline_core.effect_attempts'),
                     ('pipeline_core.kube_sessions'),('pipeline_audit.guard_decisions')) t(tbl)
  CROSS JOIN (VALUES ('INSERT'),('UPDATE'),('DELETE'),('TRUNCATE')) p(priv)
  WHERE NOT r.rolsuper AND r.rolname<>'pipeline_owner' AND r.rolname NOT LIKE 'pg\\_%'
    AND has_table_privilege(r.oid,t.tbl,p.priv) ORDER BY 1;""")
    expect_value("no runtime role writes session/termination/attempt/Guard rows directly", writers, [])
    budget = c.admin.ok("""SELECT r.rolname||':'||t.tbl||':'||p.priv FROM pg_roles r
  CROSS JOIN (VALUES ('pipeline_core.budget_reservations'),('pipeline_core.budget_accounts'),
                     ('pipeline_core.recovery_episodes'),('pipeline_core.cooldowns'),
                     ('pipeline_audit.effect_receipts'),('pipeline_audit.attempt_transitions')) t(tbl)
  CROSS JOIN (VALUES ('INSERT'),('UPDATE')) p(priv)
  WHERE r.rolcanlogin AND NOT r.rolsuper AND r.rolname<>'pipeline_owner'
    AND has_table_privilege(r.oid,t.tbl,p.priv) ORDER BY 1;""")
    return {"functions": len(rows), "owners": owners, "unsafe": unsafe, "new_api_owners": new_owner,
            "login_temp": temp, "cancel_execute": cancel, "direct_writers": writers,
            "use_fact_direct_writers_observation": budget}


def vertical_after_cancel(c):
    """Technical cancellation, fresh Attempt, then the whole path to a classified outcome."""
    f = se.Flow(c, guard=False)
    f.allow(ttl=2000)
    se.wait_guard_expired(f)
    old = f.aid
    expect("allow expired: reserve refused", call(c.connect(f.worker.role), sql("step_admitted_attempt", f.aid, 0, "reserved")),
           "23514", "guard expired")
    expect("coordinator cancels with GuardAllowExpiredBeforeReserve",
           call(f.coordinator, se.cancel_call(f, "GuardAllowExpiredBeforeReserve")), "00000")
    expect_value("Operation stays active after technical cancellation", oo.status(f), "active|false|")
    f.sid, f.osid, f.aid, f.oid, f.gid = [str(uuid.uuid4()) for _ in range(5)]
    f.issue(f.sid)
    f.issue(f.osid, "observer")
    f.propose()
    f.allow()
    f.dispatch()
    f.step("verifying", 2)
    oo.classify(f)
    expect_value("fresh Attempt reaches classified success", oo.status(f), "succeeded|true|Succeeded")
    expect_value("cancelled Attempt unchanged", attempt(c, old), "cancelled|not_committed|1")
    return {"old": attempt(c, old), "new": attempt(c, f.aid)}


def superseded_proposed(c):
    """owner-2: OperationSuperseded must be a final reason checked against the stream head."""
    f = se.Flow(c, ttl=2000)
    result = {"superseded_reason_before_head_moves": call(f.coordinator, se.cancel_call(f, "OperationSuperseded"))}
    f.supersede()
    result["head_revision"] = c.admin.value(f"SELECT revision FROM pipeline_admission.heads WHERE intent_id='{f.iid}';")
    result["reserve_after_supersede"] = call(c.connect(f.worker.role), sql("step_admitted_attempt", f.aid, 0, "reserved"))
    result["superseded_reason_after_head_moves"] = call(f.coordinator, se.cancel_call(f, "OperationSuperseded"))
    se.wait_expired(f)
    result["technical_reason_after_ttl"] = call(f.coordinator, se.cancel_call(f, "SessionExpiredBeforeReserve"))
    result["recorded_reason"] = c.admin.value(f"SELECT reason_code FROM pipeline_admission.attempt_terminations "
                                              f"WHERE attempt_id='{f.aid}';")
    sid = str(uuid.uuid4())
    result["fresh_session_old_revision"] = call(f.coordinator, sql("issue_admitted_session", f.iid, 1, "admit_worker_a",
                                                                   se.epoch(f), sid, str(uuid.uuid4()), 600000, "c", "l"))
    retry_sid = sid if result["fresh_session_old_revision"]["sqlstate"] == "00000" else f.sid
    result["retry"] = call(c.connect(f.worker.role), sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()), retry_sid))
    expect("superseded Operation: retry refused", result["retry"], "23514")
    result["operation"] = oo.status(f)
    return result


def foreign_state_reasons(c):
    """A reason from the other source state is refused; Attempt does not change (Proposed side)."""
    f = se.Flow(c, ttl=2000)
    se.wait_expired(f)
    expect("worker: reserved-only reason on Proposed refused",
           call(c.connect(f.worker.role), sql("finish_admitted_attempt", f.aid, 0, "SessionExpiredBeforeDispatch")),
           "23514", "cancellation currently requires reserved")
    expect_value("Proposed unchanged after foreign-state reason", attempt(c, f.aid), "proposed|not_committed|0")
    return {"proposed": attempt(c, f.aid)}


def foreign_state_reserved(c):
    """Separate clone: one Flow per database, as the historical per-target UNIQUE requires."""
    g = se.Flow(c, ttl=2000)
    g.step("reserved", 0)
    se.wait_expired(g)
    expect("coordinator: pre-reserve reason on Reserved refused",
           call(g.coordinator, sql("cancel_proposed_attempt", g.aid, 1, se.epoch(g), "SessionExpiredBeforeReserve")),
           "23514", "cancellation requires proposed Attempt")
    expect("worker: pre-reserve reason on Reserved refused",
           call(c.connect(g.worker.role), sql("finish_admitted_attempt", g.aid, 1, "SessionExpiredBeforeReserve")),
           "22023", "unsupported termination reason")
    expect_value("Reserved unchanged after foreign-state reasons", attempt(c, g.aid), "reserved|not_committed|1")
    return {"reserved": attempt(c, g.aid)}


def reserved_by_worker(c):
    """owner-2: Reserved cancellation should be coordinator/platform only, RecoveryBeforeDispatch removed."""
    f = se.Flow(c)
    f.step("reserved", 0)
    login = "other_" + uuid.uuid4().hex[:20]
    c.admin.ok(f"CREATE ROLE {login} LOGIN; GRANT pipeline_writer TO {login}; "
               f"INSERT INTO pipeline_admission.principals(login,purpose,scope_id,role_oid) "
               f"VALUES('{login}','worker','{ad.SCOPE_A}','{login}'::regrole::oid);")
    result = {"session_alive": c.admin.value(f"SELECT valid_until>clock_timestamp() FROM pipeline_core.kube_sessions "
                                             f"WHERE kube_session_id='{f.sid}';")}
    result["coordinator_on_reserved"] = call(f.coordinator, sql("cancel_proposed_attempt", f.aid, 1, se.epoch(f),
                                                                "SessionExpiredBeforeReserve"))
    result["other_worker_recovery"] = call(c.connect(login), sql("finish_admitted_attempt", f.aid, 1, "RecoveryBeforeDispatch"))
    result["attempt"] = attempt(c, f.aid)
    result["proof"] = c.admin.value(f"SELECT reason_code||'|'||requested_by FROM pipeline_admission.attempt_terminations "
                                    f"WHERE attempt_id='{f.aid}';")
    return result


def reserved_budget(c):
    """owner-2: cancellation from Reserved releases reservation and budget in the same transaction."""
    f = se.Flow(c, ttl=2000)
    f.step("reserved", 0)
    episode, budget, reservation = [str(uuid.uuid4()) for _ in range(3)]
    c.admin.ok(f"INSERT INTO pipeline_core.recovery_episodes(episode_id,intent_id,intent_revision,kube_session_id,started_at,"
               f"deadline_at,state) VALUES('{episode}','{f.iid}',1,'{f.sid}',clock_timestamp(),clock_timestamp()+interval '1 hour',"
               f"'active'); INSERT INTO pipeline_core.budget_accounts(budget_id,episode_id,budget_kind,limit_value,reserved_value,state) "
               f"VALUES('{budget}','{episode}','attempts',2,1,'open'); INSERT INTO pipeline_core.budget_reservations "
               f"VALUES('{reservation}','{budget}','{f.aid}',1,'reserved',clock_timestamp(),NULL);")
    se.wait_expired(f)
    result = {"cancel": call(f.worker, sql("finish_admitted_attempt", f.aid, 1, "SessionExpiredBeforeDispatch"))}
    result["attempt"] = attempt(c, f.aid)
    result["reservation"] = c.admin.value(f"SELECT state||'|'||(finalized_at IS NOT NULL) FROM pipeline_core.budget_reservations "
                                          f"WHERE budget_reservation_id='{reservation}';")
    result["account_reserved_value"] = c.admin.value(f"SELECT reserved_value FROM pipeline_core.budget_accounts "
                                                     f"WHERE budget_id='{budget}';")
    result["admission_budget_writers"] = c.admin.ok("""SELECT p.oid::regprocedure FROM pg_proc p
  JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname LIKE 'pipeline\\_%'
    AND p.prosrc ~* 'budget_(reservations|accounts)' ORDER BY 1;""")
    return result


def replay_after_failover(c):
    """Observation: exact replay of a recorded cancellation after the fence moved."""
    f = se.Flow(c, guard=False, ttl=2000)
    se.wait_expired(f)
    before = se.epoch(f)
    first = call(f.coordinator, se.cancel_call(f, "SessionExpiredBeforeReserve", current=before))
    c.connect("admit_platform").value(sql("manage_admission_epoch", str(uuid.uuid4()), before, "advance", "review", 600000))
    return {"first": first,
            "replay_old_epoch": call(f.coordinator, se.cancel_call(f, "SessionExpiredBeforeReserve", current=before)),
            "replay_new_epoch": call(f.coordinator, se.cancel_call(f, "SessionExpiredBeforeReserve")),
            "attempt": attempt(c, f.aid)}


def authorization_status(c):
    """owner-2: AuthorizationExpired* is final, Operation rejected; record the exact current status."""
    args = scope.authority.release_args(c, artifact="sha256:artifact-v1", envelope=uuid.uuid4().bytes,
                                        payload=uuid.uuid4().bytes,
                                        expiry=c.admin.value("SELECT clock_timestamp()+interval '4 seconds';"))
    c.connect("admit_authorizer_a").value(scope.authority.release_command(args))
    f = se.Flow(c, authorization=args["id"])
    deadline = time.monotonic() + 8
    while c.admin.value(f"SELECT valid_until<=clock_timestamp() FROM pipeline_security.artifact_authorizations "
                        f"WHERE artifact_authorization_id='{args['id']}';") != "t":
        if time.monotonic() > deadline:
            raise base.SetupFailure("release did not expire on DB clock")
        time.sleep(0.03)
    result = {"cancel_reserve_name": call(f.coordinator, se.cancel_call(f, "AuthorizationExpiredBeforeReserve")),
              "cancel_dispatch_name": call(f.coordinator, se.cancel_call(f, "AuthorizationExpiredBeforeDispatch"))}
    result["operation_status"] = oo.status(f)
    result["operation_row"] = c.admin.value(f"SELECT state||'|'||coalesce(result_code,'') FROM pipeline_core.operations "
                                            f"WHERE operation_id='{f.op}';")
    expect("authorization expiry: retry refused",
           call(c.connect(f.worker.role), sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()), f.sid)), "23514",
           "operation is not active deploy")
    return result


def worker_blocks_cancel(c, kind, foreign=False):
    """Finding trace: a worker writes the 'reservation/use' facts the coordinator API checks.

    With foreign=True the Attempt belongs to scope B and the writer is the scope-A worker.
    """
    f = se.Flow(c, suffix="b" if foreign else "a", ttl=2000)
    w = c.connect("admit_worker_a") if foreign else f.worker
    if kind == "budget":
        episode, budget, reservation = [str(uuid.uuid4()) for _ in range(3)]
        result = {"worker_write": call(w, f"INSERT INTO pipeline_core.recovery_episodes(episode_id,intent_id,intent_revision,"
            f"kube_session_id,started_at,deadline_at,state) VALUES('{episode}','{f.iid}',1,'{f.sid}',clock_timestamp(),"
            f"clock_timestamp()+interval '1 hour','active'); INSERT INTO pipeline_core.budget_accounts(budget_id,episode_id,"
            f"budget_kind,limit_value,state) VALUES('{budget}','{episode}','attempts',1,'open'); INSERT INTO "
            f"pipeline_core.budget_reservations VALUES('{reservation}','{budget}','{f.aid}',1,'released',clock_timestamp(),"
            f"clock_timestamp());")}
    else:
        result = {"worker_write": call(w, f"INSERT INTO pipeline_audit.effect_receipts(receipt_id,attempt_id,ordinal,"
            f"receipt_kind,outcome,observed_effect_status,schema_version,envelope_digest,observed_at) VALUES("
            f"'{uuid.uuid4()}','{f.aid}',0,'api_response','unknown','unknown','v1','self-{uuid.uuid4()}',clock_timestamp());")}
    se.wait_expired(f)
    result["coordinator_cancel"] = call(f.coordinator, se.cancel_call(f, "SessionExpiredBeforeReserve"))
    sid = str(uuid.uuid4())
    f.issue(sid)
    result["new_attempt"] = call(c.connect(f.worker.role), sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()), sid))
    result["attempt"] = attempt(c, f.aid)
    result["operation"] = oo.status(f)
    return result


MEASUREMENTS = {"catalog": catalog, "vertical_after_cancel": vertical_after_cancel,
                "superseded_proposed": superseded_proposed, "foreign_state_reasons": foreign_state_reasons,
                "foreign_state_reserved": foreign_state_reserved,
                "reserved_by_worker": reserved_by_worker, "reserved_budget": reserved_budget,
                "replay_after_failover": replay_after_failover, "authorization_status": authorization_status,
                "worker_blocks_cancel_budget": lambda c: worker_blocks_cancel(c, "budget"),
                "worker_blocks_cancel_receipt": lambda c: worker_blocks_cancel(c, "receipt"),
                "foreign_worker_blocks_cancel_budget": lambda c: worker_blocks_cancel(c, "budget", True),
                "foreign_worker_blocks_cancel_receipt": lambda c: worker_blocks_cancel(c, "receipt", True)}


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
