#!/usr/bin/env python3
"""Claude preliminary probe of Codex WIP AD-05 (010) on owned disposable PostgreSQL.

Usage: python3 -I -B probe-010.py <tree with 010> <new output directory>
Installs the chain of Codex's operation_outcome runner (base, 001-010, scoped
Authorizer records of 009, status reader). Never edits the tree; each
measurement uses its own cloned database.

Oracles (exit 1 if violated) are the AD-05 review traces from probe.py plus
the owner's AD-05 wording: closure blocks new work, sent UNKNOWN keeps the
public status open, classification sets it, proven no-effect without closure
keeps a safe retry. Entries without an oracle are observations.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

root, out = (Path(value).resolve() for value in sys.argv[1:])
spec = importlib.util.spec_from_file_location("outcome_review",
                                              root / "conformance/operationstore/postgresql/operation_outcome.py")
oo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oo)
scope, ad, base, finalize, sql = oo.scope, oo.ad, oo.base, oo.finalize, oo.sql
assert base.ROOT == root, "fixture ROOT differs from the requested root"
ad.Flow, ad.witness_proof = scope.ScopedFlow, scope.witness_proof
report = {"accepted": False, "chain": "base + 001-010 + operation_outcome bootstrap"}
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


def operation(c, f):
    return c.admin.value(f"SELECT state||'|'||(terminal_at IS NOT NULL)||'|'||coalesce(result_code,'') "
                         f"FROM pipeline_core.operations WHERE operation_id='{f.op}';")


def closure(c, f):
    return c.admin.value(f"SELECT coalesce((SELECT reason FROM pipeline_admission.operation_closures "
                         f"WHERE operation_id='{f.op}'),'none');")


def receipt(f):
    return call(f.worker, f"""INSERT INTO pipeline_audit.effect_receipts(receipt_id, attempt_id, ordinal, receipt_kind,
  outcome, observed_effect_status, schema_version, envelope_digest, observed_at) VALUES ('{uuid.uuid4()}', '{f.aid}', 0,
  'api_response', 'rejected', 'absence_proven', 'v1', 'self-{uuid.uuid4()}', clock_timestamp());""")


def catalog(c):
    """Who can write Operation/Attempt rows directly, and trigger firing order on operations."""
    rows = c.admin.ok("""SELECT r.rolname, t.tbl, p.priv FROM pg_roles r
  CROSS JOIN (VALUES ('pipeline_core.operations'),('pipeline_core.effect_attempts'),
                     ('pipeline_admission.operation_closures')) t(tbl)
  CROSS JOIN (VALUES ('INSERT'),('UPDATE'),('DELETE'),('TRUNCATE')) p(priv)
  WHERE NOT r.rolsuper AND r.rolname NOT IN ('pipeline_owner') AND r.rolname NOT LIKE 'pg\\_%'
    AND has_table_privilege(r.oid, t.tbl, p.priv) ORDER BY 1,2,3;""")
    triggers = c.admin.ok("""SELECT tgrelid::regclass||':'||tgname FROM pg_trigger
  WHERE tgrelid IN ('pipeline_core.operations'::regclass,'pipeline_core.effect_attempts'::regclass) AND NOT tgisinternal
  ORDER BY tgrelid::regclass::text, tgname;""")
    execute = c.admin.ok("""SELECT r.rolname||':'||p.oid::regprocedure FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  CROSS JOIN pg_roles r WHERE NOT r.rolsuper AND r.rolname<>'pipeline_owner' AND r.rolname NOT LIKE 'pg\\_%'
    AND ((n.nspname='pipeline_admission' AND p.proname IN ('operation_projection','project_operation_request',
      'refresh_operation_outcome','lock_operation_context','step_admitted_attempt_v1','finalize_witness_attempt_v1'))
     OR (n.nspname='pipeline_api' AND p.proname IN ('step_admitted_attempt','finalize_witness_attempt')))
    AND has_function_privilege(r.oid, p.oid, 'EXECUTE') ORDER BY 1;""")
    return {"direct_writers": rows, "triggers": triggers, "execute": execute}


def operation_after(c, how):
    """probe.py AD-05 trace: closure after the dispatch marker, then classification."""
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    result = {how: call(f.intake, sql("cancel_admitted_operation", f.pid)) if how == "cancel" else None}
    if how == "supersede":
        f.supersede()
    result["operation"] = expect_value(f"AD-05 {how} after marker: operation", operation(c, f),
                                       "indeterminate|false|OutcomePendingClassification")
    result["status_view"] = expect_value(f"AD-05 {how} after marker: status view", oo.status(f),
                                         "indeterminate|false|OutcomePendingClassification")
    # Supersede is refused earlier by the stream head; cancel by the Operation state.
    result["new_attempt"] = expect(f"AD-05 {how}: closure blocks new Attempt", call(
        f.worker, sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()))), "23514",
        "intent revision is not current" if how == "supersede" else "operation is not active deploy")
    f.step("verifying", 2)
    oo.classify(f)
    result["after_classification"] = expect_value(f"AD-05 {how}: classification sets outcome", operation(c, f),
                                                  "succeeded|true|Succeeded")
    result["closure"] = closure(c, f)
    return result


def closure_then_no_effect(c):
    """Sent, closed, then no-effect proven: the closure becomes the terminal outcome, no retry."""
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    call(f.intake, sql("cancel_admitted_operation", f.pid))
    result = {"receipt": receipt(f), "failed_no_effect": call(f.worker, sql("step_admitted_attempt", f.aid, 2, "failed_no_effect"))}
    result["operation"] = expect_value("closure + proven no effect", operation(c, f),
                                       "cancelled|true|AdmissionClosedAfterClassification")
    result["retry"] = expect("closure + no effect: no retry", call(
        f.worker, sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()))), "23514", "operation is not active deploy")
    return result


def no_closure_retry(c):
    """Without closure, proven no effect returns the Operation to active and keeps the safe retry."""
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    result = {"while_sent": operation(c, f), "receipt": receipt(f),
              "failed_no_effect": call(f.worker, sql("step_admitted_attempt", f.aid, 2, "failed_no_effect"))}
    result["operation"] = expect_value("no closure + no effect: active again", operation(c, f), "active|false|")
    result["retry"] = expect("no closure + no effect: safe retry", call(
        f.worker, sql("propose_admitted_attempt", f.eid, str(uuid.uuid4()))), "00000")
    return result


def double_supersede(c):
    """Revision 3 arrives while revision 1 is still sent UNKNOWN."""
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    f.supersede()
    f.doc = {**f.doc, "revision": 3, "request_key": "request-v3-" + f.iid, "payload_digest": "template-ref-v3"}
    result = {"rev3": call(f.intake, "SELECT pipeline_api.admit_intent(" + oo.q(json.dumps(f.doc)) + "::jsonb,2);")}
    result["operation"] = expect_value("rev3 keeps rev1 UNKNOWN open", operation(c, f),
                                       "indeterminate|false|OutcomePendingClassification")
    result["cancel_after_supersede"] = call(f.intake, sql("cancel_admitted_operation", f.pid))
    result["closure"] = closure(c, f)
    return result


def escalation(c):
    """Observation: worker alone escalates a sent UNKNOWN to attention_required."""
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    f.step("indeterminate", 2)
    f.step("reconciling", 3)
    result = {"attention": call(f.worker, sql("step_admitted_attempt", f.aid, 4, "attention_required")),
              "operation": operation(c, f)}
    return result


def reactivation(c):
    """Even the owner cannot turn a closed admitted Operation back to active."""
    f = ad.Flow(c)
    call(f.intake, sql("cancel_admitted_operation", f.pid))
    return {"reactivate": expect("closed Operation stays closed", call(
        c.admin, f"UPDATE pipeline_core.operations SET state='active',terminal_at=NULL WHERE operation_id='{f.op}';"),
        "23514", "operation admission is closed"), "operation": operation(c, f)}


def finalizer_lock(c):
    """An open classification holds the stream head, so cancel/N+1 waits for it."""
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    f.step("verifying", 2)
    proof = ad.witness_proof(f)
    c.controller.ok("BEGIN;")
    try:
        result = {"finalize": call(c.controller, finalize.call({"attempt": f.aid}, proof))}
        result["head_nowait"] = expect("finalizer holds the stream head", call(
            c.admin, f"SELECT 1 FROM pipeline_admission.heads WHERE intent_id='{f.iid}' FOR UPDATE NOWAIT;"),
            "55P03", "could not obtain lock")
    finally:
        c.controller.ok("ROLLBACK;")
    result["after_rollback"] = expect_value("finalizer rollback keeps UNKNOWN", operation(c, f),
                                            "indeterminate|false|OutcomePendingClassification")
    return result


def late_cancel(c):
    """Observation: cancel after a classified success keeps the outcome; what does it record?"""
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    f.step("verifying", 2)
    oo.classify(f)
    version = "SELECT state_version||'|'||updated_at FROM pipeline_core.operations WHERE operation_id='" + f.op + "';"
    before = c.admin.value(version)
    result = {"cancel": call(f.intake, sql("cancel_admitted_operation", f.pid)), "operation": operation(c, f),
              "closure": closure(c, f)}
    result["state_version_changed"] = before != c.admin.value(version)
    return result


def unsent_exit(c):
    """Observation (AD-04 territory): closed before marker, the reserved Attempt has no API exit yet."""
    f = ad.Flow(c)
    f.step("reserved", 0)
    call(f.intake, sql("cancel_admitted_operation", f.pid))
    return {"operation": operation(c, f),
            "cancel_step": call(f.worker, sql("step_admitted_attempt", f.aid, 1, "cancelled")),
            "attempt": c.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts "
                                     f"WHERE attempt_id='{f.aid}';")}


def populated_install(stand):
    """Observation: 010 applied over 009 that already holds an admitted plan."""
    scope.install(stand, "tpl_populated", scope.MIGRATION.read_text())
    c = base.Case(stand, "tpl_populated", "populated_install")
    try:
        ad.Flow(c, effect=False)
        c.dispose()
        # The plan lives in the case clone, not in the template.
        run = subprocess.run(stand.psql(c.database), input=oo.MIGRATION.read_text(), text=True,
                             capture_output=True, timeout=60)
        (out / "populated_install.log").write_text(run.stdout + run.stderr)
        published = stand.script(c.database, "SELECT to_regclass('pipeline_admission.operation_closures') IS NOT NULL;").strip()
        return {"exit_code": run.returncode, "refused": "operation outcome requires no admitted plans" in run.stderr,
                "closures_published": published}
    except Exception:
        c.dispose()
        raise


MEASUREMENTS = {"catalog": catalog, "operation_after_supersede": lambda c: operation_after(c, "supersede"),
                "operation_after_cancel": lambda c: operation_after(c, "cancel"),
                "closure_then_no_effect": closure_then_no_effect, "no_closure_retry": no_closure_retry,
                "double_supersede": double_supersede, "reactivation": reactivation, "finalizer_lock": finalizer_lock,
                "escalation": escalation, "late_cancel": late_cancel, "unsent_exit": unsent_exit}


def main():
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    report["sources_before"] = oo.sources()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        oo.install(stand, "tpl_review", oo.MIGRATION.read_text())
        for name, fn in MEASUREMENTS.items():
            c = base.Case(stand, "tpl_review", name)
            try:
                report[name] = fn(c)
            finally:
                (out / (name + ".sessions.json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
                c.dispose()
            print(name + ": measured", flush=True)
        report["populated_install"] = populated_install(stand)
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
        report["sources_after"] = oo.sources()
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
