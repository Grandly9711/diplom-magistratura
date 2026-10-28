#!/usr/bin/env python3
"""Claude re-review probe of the SE-02 fix in Codex 012 on owned disposable PostgreSQL.

Usage: python3 -I -B probe-012c.py <tree with 001-012> <new output directory>
Installs the chain of Codex's attempt_sessions runner (base, 001-010 outcome
bootstrap, 011, 012). Never edits the tree; each measurement uses its own
cloned database and the real scoped LOGINs. The privileged session is used
only for catalog and state reads and the operator bootstrap REVOKE TEMPORARY.

Oracles (exit 1 if violated) follow the SE-02 table of the 6f265ec review:
reject_expired_operation reaches public rejected without a cancellable Attempt,
final reasons take precedence over technical ones, live or dispatched work is
never rejected, and caller/epoch/CAS/expiry are enforced. Entries prefixed
"observe_" record behavior the review has to classify (unsealed plan, intake
after rejection, replay after failover).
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
REJECTED = "rejected|true|AuthorizationExpiredBeforeReserve"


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


def op_version(c, f):
    return int(c.admin.value(f"SELECT state_version FROM pipeline_core.operations WHERE operation_id='{f.op}';"))


def reject(f, version, current=None):
    return sql("reject_expired_operation", f.op, version, se.epoch(f) if current is None else current)


def cancel(f, reason, version):
    return sql("cancel_admitted_attempt", f.aid, version, se.epoch(f), reason)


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


def retry_refused(name, c, f):
    sid = str(uuid.uuid4())
    call(f.coordinator, sql("issue_admitted_session", f.iid, 1, f.worker.role, se.epoch(f), sid, str(uuid.uuid4()),
                            600000, "c", "l"))
    expect(name + ": new Attempt refused", call(c.connect(f.worker.role),
                                                sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()), sid)), "23514")


def rejected_after(name, c, f):
    v = op_version(c, f)
    result = expect(name + ": reject_expired_operation", call(f.coordinator, reject(f, v)), "00000")
    expect_value(name + ": returns CAS version", result["rows"], [str(v + 1)])
    expect_value(name + ": public status rejected", oo.status(f), REJECTED)
    expect_value(name + ": exact replay returns historical version", call(f.coordinator, reject(f, v))["rows"], [str(v + 1)])
    return v


def catalog(c):
    rows = c.admin.ok("""SELECT p.oid::regprocedure||':'||pg_get_userbyid(p.proowner)||':'||
  coalesce((SELECT substr(x,13) FROM unnest(p.proconfig) x WHERE x LIKE 'search_path=%'),'') FROM pg_proc p
  WHERE p.oid='pipeline_api.reject_expired_operation(uuid,bigint,bigint)'::regprocedure;""")
    expect_value("reject_expired_operation: owner pipeline_owner, path pg_catalog..pg_temp",
                 [r.split(":", 1)[1] for r in rows], ["pipeline_owner:pg_catalog, pg_temp"])
    execute = c.admin.ok("""SELECT r.rolname||':'||coalesce((SELECT string_agg(p.purpose,',' ORDER BY p.purpose)
      FROM pipeline_admission.principals p WHERE p.login=r.rolname),'-')
  FROM pg_roles r WHERE r.rolcanlogin AND NOT r.rolsuper AND r.rolname<>'pipeline_owner'
    AND has_function_privilege(r.oid,'pipeline_api.reject_expired_operation(uuid,bigint,bigint)','EXECUTE') ORDER BY 1;""")
    expect_value("only coordinator principals can EXECUTE reject_expired_operation",
                 [r for r in execute if not r.endswith(":coordinator")], [])
    writers = c.admin.ok("""SELECT r.rolname||':'||p.priv FROM pg_roles r
  CROSS JOIN (VALUES ('INSERT'),('UPDATE'),('DELETE'),('TRUNCATE')) p(priv)
  WHERE NOT r.rolsuper AND r.rolname<>'pipeline_owner' AND r.rolname NOT LIKE 'pg\\_%'
    AND has_table_privilege(r.oid,'pipeline_admission.operation_rejections',p.priv) ORDER BY 1;""")
    expect_value("no runtime role writes operation_rejections directly", writers, [])
    return {"function": rows, "execute": execute}


def no_attempt(c):
    rid = release(c, 4)
    f = se.Flow(c, authorization=rid, effect=False)
    f.create_effect()
    early = call(f.coordinator, reject(f, op_version(c, f)))
    expect("before expiry: rejection refused", early, "23514", "authorization is not expired")
    wait_release_expired(c, rid)
    rejected_after("no Attempt", c, f)
    retry_refused("no Attempt", c, f)
    return {"intake_after_rejection_observe": call(f.intake, sql("cancel_admitted_operation", f.pid)),
            "status_after_intake": oo.status(f),
            "proof": c.admin.value(f"SELECT reason_code||'|'||requested_by||'|'||(authorization_id='{rid}') FROM "
                                   f"pipeline_admission.operation_rejections WHERE operation_id='{f.op}';")}


def after_technical(c):
    rid = release(c, 8)
    f = se.Flow(c, authorization=rid, ttl=2000, guard=False)
    se.wait_expired(f)
    expect("authorization valid: technical cancel accepted", call(f.coordinator, cancel(f, "SessionExpiredBeforeReserve", 0)),
           "00000")
    expect_value("technical cancel keeps Operation active", oo.status(f), "active|false|")
    wait_release_expired(c, rid)
    rejected_after("after technical", c, f)
    retry_refused("after technical", c, f)
    expect_value("cancelled Attempt unchanged", attempt(c, f.aid), "cancelled|not_committed|1")
    return {}


def precedence_authorization(c):
    rid = release(c, 4)
    f = se.Flow(c, authorization=rid, ttl=2000, guard=False)
    se.wait_expired(f)
    wait_release_expired(c, rid)
    expect("expired authorization: technical reason refused", call(f.coordinator, cancel(f, "SessionExpiredBeforeReserve", 0)),
           "23514", "terminal cause requires final reason")
    expect("live Proposed: Operation rejection refused", call(f.coordinator, reject(f, op_version(c, f))), "23514",
           "requires no live Attempt")
    expect("final reason accepted", call(f.coordinator, cancel(f, "AuthorizationExpiredBeforeReserve", 0)), "00000")
    expect_value("final reason: public status rejected", oo.status(f), REJECTED)
    retry_refused("precedence", c, f)
    return {}


def precedence_closure(c, kind):
    f = se.Flow(c, ttl=2000, guard=False)
    if kind == "cancelled":
        f.intake.value(sql("cancel_admitted_operation", f.pid))
        final = "OperationCancelled"
    else:
        f.supersede()
        final = "OperationSuperseded"
    se.wait_expired(f)
    expect(kind + ": technical reason refused", call(f.coordinator, cancel(f, "SessionExpiredBeforeReserve", 0)),
           "23514", "terminal cause requires final reason")
    expect(kind + ": final reason accepted", call(f.coordinator, cancel(f, final, 0)), "00000")
    return {"status": oo.status(f), "attempt": attempt(c, f.aid)}


def live_or_sent(c, kind):
    rid = release(c, 5)
    f = se.Flow(c, authorization=rid)
    if kind == "reserved":
        f.step("reserved", 0)
    elif kind == "sent":
        f.dispatch()
    before = (oo.status(f), attempt(c, f.aid))
    wait_release_expired(c, rid)
    fragment = "requires no dispatch history" if kind == "sent" else "requires no live Attempt"
    expect(kind + ": Operation rejection refused", call(f.coordinator, reject(f, op_version(c, f))), "23514", fragment)
    expect_value(kind + ": Operation and Attempt unchanged", (oo.status(f), attempt(c, f.aid)), before)
    return {"status": before[0], "attempt": before[1]}


def authority(c):
    rid = release(c, 4)
    f = se.Flow(c, authorization=rid, effect=False)
    wait_release_expired(c, rid)
    v = op_version(c, f)
    expect("worker cannot reject", call(f.worker, reject(f, v)), "42501")
    expect("foreign coordinator cannot reject", call(c.connect("admit_coordinator_b"), reject(f, v)), "42501")
    expect("wrong epoch refused", call(f.coordinator, reject(f, v, se.epoch(f) + 1)), "40001", "coordinator epoch conflict")
    expect("stale version refused", call(f.coordinator, reject(f, v + 1)), "23514", "operation version conflict")
    expect_value("refusals leave Operation active", oo.status(f), "active|false|")
    expect("platform coordinator may reject any scope", call(c.connect("admit_platform"), reject(f, v)), "00000")
    expect_value("platform rejection: public status rejected", oo.status(f), REJECTED)
    return {}


def observe_unsealed(c):
    """Authorization expires between prepare and seal: is there a way out?"""
    rid = release(c, 4)
    f = se.Flow(c, authorization=rid, sealed=False)
    wait_release_expired(c, rid)
    result = {"status_before": oo.status(f), "seal": call(f.planner, sql("seal_admitted_plan", f.pid, 1))}
    result["reject"] = call(f.coordinator, reject(f, op_version(c, f)))
    result["status_after"] = oo.status(f)
    return result


def observe_no_effect_then_expiry(c):
    """Sent Attempt proven without effect returns the Operation to active (010); then authorization expires."""
    rid = release(c, 6)
    f = se.Flow(c, authorization=rid)
    f.dispatch()
    result = {"receipt": call(f.worker, f"""INSERT INTO pipeline_audit.effect_receipts(receipt_id,attempt_id,ordinal,
  receipt_kind,outcome,observed_effect_status,schema_version,envelope_digest,observed_at) VALUES('{uuid.uuid4()}','{f.aid}',0,
  'api_response','rejected','absence_proven','v1','probe-{uuid.uuid4()}',clock_timestamp());"""),
              "failed_no_effect": call(f.worker, sql("step_admitted_attempt", f.aid, 2, "failed_no_effect"))}
    result["status_after_no_effect"] = oo.status(f)
    result["attempt"] = attempt(c, f.aid)
    wait_release_expired(c, rid)
    sid = str(uuid.uuid4())
    result["issue"] = call(f.coordinator, sql("issue_admitted_session", f.iid, 1, f.worker.role, se.epoch(f), sid,
                                              str(uuid.uuid4()), 600000, "c", "l"))
    result["propose"] = call(c.connect(f.worker.role), sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()), sid))
    result["reject"] = call(f.coordinator, reject(f, op_version(c, f)))
    result["status_after_expiry"] = oo.status(f)
    result["intake_cancel"] = call(f.intake, sql("cancel_admitted_operation", f.pid))
    result["status_after_intake"] = oo.status(f)
    return result


def observe_replay_after_failover(c):
    rid = release(c, 4)
    f = se.Flow(c, authorization=rid, effect=False)
    wait_release_expired(c, rid)
    v, before = op_version(c, f), se.epoch(f)
    first = call(f.coordinator, reject(f, v, before))
    c.connect("admit_platform").value(sql("manage_admission_epoch", str(uuid.uuid4()), before, "advance", "review", 600000))
    return {"first": first, "replay_old_epoch": call(f.coordinator, reject(f, v, before)),
            "replay_new_epoch": call(f.coordinator, reject(f, v))}


MEASUREMENTS = {"catalog": catalog, "no_attempt": no_attempt, "after_technical": after_technical,
                "precedence_authorization": precedence_authorization,
                "precedence_cancelled": lambda c: precedence_closure(c, "cancelled"),
                "precedence_superseded": lambda c: precedence_closure(c, "superseded"),
                "live_proposed": lambda c: live_or_sent(c, "proposed"),
                "live_reserved": lambda c: live_or_sent(c, "reserved"),
                "sent": lambda c: live_or_sent(c, "sent"),
                "authority": authority, "observe_unsealed": observe_unsealed,
                "observe_no_effect_then_expiry": observe_no_effect_then_expiry,
                "observe_replay_after_failover": observe_replay_after_failover}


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
