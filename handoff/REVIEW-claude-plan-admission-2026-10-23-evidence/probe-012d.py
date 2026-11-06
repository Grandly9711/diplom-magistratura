#!/usr/bin/env python3
"""Claude re-review probe of the SE-03 fix in Codex 012 on owned disposable PostgreSQL.

Usage: python3 -I -B probe-012d.py <tree with 001-012> <new output directory>
Installs the chain of Codex's attempt_sessions runner (base, 001-010 outcome
bootstrap, 011, 012) and, in a second template, the same 012 with the whole
dispatch-history check of reject_expired_operation removed. Never edits the
tree; each measurement uses its own cloned database and the real scoped LOGINs.
The privileged session only reads state.

Oracles (exit 1 if violated): after a sent Attempt is proven failed_no_effect,
expiry still has to be real and the Operation then reaches public rejected
with its Attempt, journal and receipts unchanged; mixed histories (second
no-effect, technical cancellation, live reserved) keep their existing paths;
failed_no_effect itself still requires proof. Other sent outcomes (succeeded,
reconciled_absent, attention_required) stay non-rejectable; in the mutant
template they are refused by the active-Operation check instead, which is the
equivalence both reviews claim. It holds only while a plan has one Effect, so
that profile property is an oracle too. Entries prefixed "observe_" record
behavior the review has to classify.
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
report = {"accepted": False, "chain": "base + 001-012, attempt_sessions bootstrap; mutant template without history check"}
ORACLES = []
REJECTED = "rejected|true|AuthorizationExpiredBeforeReserve"
HISTORY_START = "    -- 010 permits retry after proved failed_no_effect."
HISTORY_END = "except failed_no_effect' USING ERRCODE='23514'; END IF;\n"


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


def op_version(c, f):
    return int(c.admin.value(f"SELECT state_version FROM pipeline_core.operations WHERE operation_id='{f.op}';"))


def reject(f, version):
    return sql("reject_expired_operation", f.op, version, se.epoch(f))


def history(c, f):
    """Exact Attempt rows, journal and receipts of the Operation."""
    return c.admin.value(f"""SELECT jsonb_build_object(
  'attempts',(SELECT jsonb_agg(to_jsonb(a) ORDER BY a.attempt_id) FROM pipeline_core.effect_attempts a
     JOIN pipeline_core.effects e USING(effect_id) WHERE e.operation_id='{f.op}'),
  'journal',(SELECT jsonb_agg(to_jsonb(t) ORDER BY t.seq) FROM pipeline_audit.attempt_transitions t
     JOIN pipeline_core.effect_attempts a USING(attempt_id) JOIN pipeline_core.effects e USING(effect_id) WHERE e.operation_id='{f.op}'),
  'receipts',(SELECT jsonb_agg(to_jsonb(r) ORDER BY r.receipt_id) FROM pipeline_audit.effect_receipts r
     JOIN pipeline_core.effect_attempts a USING(attempt_id) JOIN pipeline_core.effects e USING(effect_id) WHERE e.operation_id='{f.op}'))::text;""")


def release(c, seconds):
    args = scope.authority.release_args(c, artifact="sha256:artifact-v1", envelope=uuid.uuid4().bytes,
                                        payload=uuid.uuid4().bytes,
                                        expiry=c.admin.value(f"SELECT clock_timestamp()+interval '{seconds} seconds';"))
    c.connect("admit_authorizer_a").value(scope.authority.release_command(args))
    return args["id"]


def release_expired(c, rid):
    return c.admin.value(f"SELECT valid_until<=clock_timestamp() FROM pipeline_security.artifact_authorizations "
                         f"WHERE artifact_authorization_id='{rid}';") == "t"


def wait_release_expired(c, rid):
    deadline = time.monotonic() + 25
    while not release_expired(c, rid):
        if time.monotonic() > deadline:
            raise base.SetupFailure("release did not expire on DB clock")
        time.sleep(0.03)


def receipt(f, status="absence_proven", ordinal=0):
    return call(f.worker, f"""INSERT INTO pipeline_audit.effect_receipts(receipt_id,attempt_id,ordinal,receipt_kind,
  outcome,observed_effect_status,schema_version,envelope_digest,observed_at) VALUES('{uuid.uuid4()}','{f.aid}',{ordinal},
  'api_response','rejected','{status}','v1','probe-{uuid.uuid4()}',clock_timestamp());""")


def no_effect(name, f):
    """Dispatch the current Attempt, bound worker proves absence, worker classifies failed_no_effect."""
    f.dispatch()
    expect(name + ": absence_proven receipt", receipt(f), "00000")
    expect(name + ": failed_no_effect", call(f.worker, sql("step_admitted_attempt", f.aid, 2, "failed_no_effect")), "00000")


def next_attempt(f, ttl=600000, guard=True):
    """Fresh session and Attempt on the same Effect, as a retry after failed_no_effect."""
    f.sid, f.aid, f.oid, f.gid = [str(uuid.uuid4()) for _ in range(4)]
    f.issue(f.sid, "worker", ttl)
    f.propose()
    if guard:
        f.allow()


def rejected_after(name, c, f, before):
    sid = str(uuid.uuid4())
    f.issue(sid)
    v = op_version(c, f)
    result = expect(name + ": reject_expired_operation", call(f.coordinator, reject(f, v)), "00000")
    expect_value(name + ": returns CAS version", result["rows"], [str(v + 1)])
    expect_value(name + ": public status rejected", oo.status(f), REJECTED)
    expect_value(name + ": Attempts, journal, receipts unchanged", history(c, f), before)
    expect_value(name + ": exact replay returns historical version", call(f.coordinator, reject(f, v))["rows"], [str(v + 1)])
    expect(name + ": later Attempt refused", call(f.worker, sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()), sid)),
           "23514", "operation is not active deploy")


def single_no_effect(c):
    rid = release(c, 7)
    f = se.Flow(c, authorization=rid)
    no_effect("single", f)
    expect_value("single: 010 keeps Operation active after no-effect", oo.status(f), "active|false|")
    if release_expired(c, rid):
        raise base.SetupFailure("release expired before the early-rejection measurement")
    expect("single: before expiry rejection refused", call(f.coordinator, reject(f, op_version(c, f))), "23514",
           "authorization is not expired")
    before = history(c, f)
    wait_release_expired(c, rid)
    sid = str(uuid.uuid4())
    f.issue(sid)
    expect("single: retry after expiry refused", call(f.worker, sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()), sid)),
           "23514", "scoped release authorization is not current")
    rejected_after("single", c, f, before)
    return {"proof": c.admin.value(f"SELECT reason_code||'|'||from_version||'|'||terminal_version FROM "
                                   f"pipeline_admission.operation_rejections WHERE operation_id='{f.op}';")}


def two_no_effect(c):
    rid = release(c, 12)
    f = se.Flow(c, authorization=rid)
    no_effect("two: first", f)
    next_attempt(f)
    no_effect("two: second", f)
    expect_value("two: Operation active after two no-effect", oo.status(f), "active|false|")
    before = history(c, f)
    wait_release_expired(c, rid)
    rejected_after("two", c, f, before)
    return {}


def no_effect_then_technical(c):
    rid = release(c, 12)
    f = se.Flow(c, authorization=rid)
    no_effect("technical", f)
    next_attempt(f, ttl=2000, guard=False)
    se.wait_expired(f)
    if release_expired(c, rid):
        raise base.SetupFailure("release expired before technical cancellation")
    expect("technical: SessionExpiredBeforeReserve accepted",
           call(f.coordinator, sql("cancel_admitted_attempt", f.aid, 0, se.epoch(f), "SessionExpiredBeforeReserve")), "00000")
    expect_value("technical: Operation active", oo.status(f), "active|false|")
    before = history(c, f)
    wait_release_expired(c, rid)
    rejected_after("technical", c, f, before)
    return {}


def no_effect_then_live(c):
    rid = release(c, 10)
    f = se.Flow(c, authorization=rid)
    no_effect("live", f)
    next_attempt(f)
    f.step("reserved", 0)
    wait_release_expired(c, rid)
    expect("live: Operation rejection refused", call(f.coordinator, reject(f, op_version(c, f))), "23514",
           "requires no live Attempt")
    expect("live: AuthorizationExpiredBeforeDispatch on reserved",
           call(f.coordinator, sql("cancel_admitted_attempt", f.aid, 1, se.epoch(f), "AuthorizationExpiredBeforeDispatch")), "00000")
    expect_value("live: public status rejected", oo.status(f), "rejected|true|AuthorizationExpiredBeforeDispatch")
    return {}


def proof_required(c):
    f = se.Flow(c)
    f.dispatch()
    expect("no receipt: failed_no_effect refused", call(f.worker, sql("step_admitted_attempt", f.aid, 2, "failed_no_effect")),
           "23514", "requires an absence-proven receipt")
    wrong = receipt(f, "unknown")
    expect("unknown receipt: failed_no_effect refused",
           call(f.worker, sql("step_admitted_attempt", f.aid, 2, "failed_no_effect")), "23514", "requires an absence-proven receipt")
    foreign = se.Flow(c, suffix="b")
    foreign_receipt = call(foreign.worker, f"""INSERT INTO pipeline_audit.effect_receipts(receipt_id,attempt_id,ordinal,
  receipt_kind,outcome,observed_effect_status,schema_version,envelope_digest,observed_at) VALUES('{uuid.uuid4()}','{f.aid}',1,
  'api_response','rejected','absence_proven','v1','probe-{uuid.uuid4()}',clock_timestamp());""")
    expect_value("foreign worker cannot supply the proof", foreign_receipt["sqlstate"] in ("23514", "42501"), True)
    expect_value("Attempt stays sent UNKNOWN", oo.status(f), "indeterminate|false|OutcomePendingClassification")
    return {"unknown_receipt_insert": wrong, "foreign_receipt": foreign_receipt}


def append_item(f, resource):
    return call(f.planner, "SELECT pipeline_api.append_admitted_item(" + ",".join(
        [ad.q(f.pid), "1", resource, ad.q(f.kind), ad.q("app"), "decode(" + ad.q(f.body.hex()) + ",'hex')",
         ad.q("absent" if f.kind == "create" else "unknown"), "NULL", "NULL", "NULL", "NULL"]) + ");")


def single_effect_profile(c):
    """The equivalence of the history-check mutant rests on one Effect per Operation."""
    f = se.Flow(c, sealed=False)
    expect("second item on the same workload refused", append_item(f, "NULL"), "23505",
           "plan_resources_plan_id_resource_id_key")
    expect("second item on another resource refused", append_item(f, ad.q(str(uuid.uuid4()))), "23514",
           "plan target/container mismatch")
    return {}


TERMINAL = {"succeeded": "succeeded|true|Succeeded", "reconciled_absent": "failed|true|ReconciledAbsent",
            "attention_required": "attention_required|true|AttentionRequired"}


def terminal_outcome(c, kind, mutant):
    """Sent Attempt reaches a non-live outcome other than failed_no_effect, then authorization expires."""
    rid = release(c, 8)
    f = se.Flow(c, authorization=rid)
    f.dispatch()
    if kind == "attention_required":
        f.step("indeterminate", 2)
        f.step("reconciling", 3)
        f.step("attention_required", 4)
    else:
        f.step("verifying", 2)
        oo.classify(f, "matches" if kind == "succeeded" else "currently_absent")
    label = ("mutant " if mutant else "") + kind
    expect_value(label + ": terminal outcome before expiry", oo.status(f), TERMINAL[kind])
    before = history(c, f)
    wait_release_expired(c, rid)
    fragment = "operation is not active deploy" if mutant else "no dispatch history except failed_no_effect"
    expect(label + ": rejection refused", call(f.coordinator, reject(f, op_version(c, f))), "23514", fragment)
    expect_value(label + ": outcome and history unchanged", (oo.status(f), history(c, f)) == (TERMINAL[kind], before), True)
    return {}


def observe_late_receipt(c):
    """After rejection, the bound worker appends a non-proving receipt to the failed_no_effect Attempt."""
    rid = release(c, 6)
    f = se.Flow(c, authorization=rid)
    no_effect("late", f)
    wait_release_expired(c, rid)
    f.coordinator.value(reject(f, op_version(c, f)))
    result = {"late_receipt": receipt(f, "unknown", ordinal=1)}
    result["status"] = oo.status(f)
    result["attempt"] = c.admin.value(f"SELECT state||'|'||observed_effect_status FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")
    return result


MEASUREMENTS = {"single_no_effect": single_no_effect, "two_no_effect": two_no_effect,
                "no_effect_then_technical": no_effect_then_technical, "no_effect_then_live": no_effect_then_live,
                "proof_required": proof_required, "single_effect_profile": single_effect_profile,
                **{"terminal_" + k: (lambda c, k=k: terminal_outcome(c, k, False)) for k in TERMINAL},
                "observe_late_receipt": observe_late_receipt}
MUTANT_MEASUREMENTS = {"mutant_terminal_" + k: (lambda c, k=k: terminal_outcome(c, k, True)) for k in TERMINAL}


def mutant_source():
    source = se.MIGRATION.read_text()
    start, end = source.index(HISTORY_START), source.index(HISTORY_END)
    base.require(source.count(HISTORY_START) == 1 and source.count(HISTORY_END) == 1, "ambiguous history check")
    return source[:start] + source[end + len(HISTORY_END):]


def run(stand, template, measurements):
    for name, fn in measurements.items():
        c = base.Case(stand, template, name)
        try:
            report[name] = fn(c)
        finally:
            (out / (name + ".sessions.json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
            c.dispose()
        print(name + ": measured", flush=True)


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = se.hygiene.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = se.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        se.install(stand, "tpl_review", se.MIGRATION.read_text())
        run(stand, "tpl_review", MEASUREMENTS)
        mutant = mutant_source()
        (out / "mutant-012.sql").write_text(mutant)
        se.install(stand, "tpl_mutant", mutant)
        run(stand, "tpl_mutant", MUTANT_MEASUREMENTS)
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
