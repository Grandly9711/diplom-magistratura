#!/usr/bin/env python3
"""AD-05: public Operation outcome versus admission closure, disposable 001-010.

Real LOGIN/API paths exercise sent UNKNOWN, selected Witness finalization and
both lock orders. SQL signature records remain metadata, not Go cryptography.
"""
import argparse
import difflib
import importlib.util
import json
from pathlib import Path
import time
import uuid

HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("outcome_scope", HERE.with_name("release_scope.py"))
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)
authority = scope.authority
ad, base, finalize, q, sql = authority.ad, authority.base, authority.finalize, authority.q, authority.sql
MIGRATION = base.ROOT / "sql/operationstore/010_operation_outcome.sql"


def install(stand, name, source):
    scope.install(stand, name, scope.MIGRATION.read_text())
    stand.script(name, source)
    stand.script(name, """DO $$ BEGIN IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='admit_status_reader') THEN
      CREATE ROLE admit_status_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
      END IF; END $$; GRANT pipeline_reader TO admit_status_reader;""")


def status(f):
    return f.c.connect("admit_status_reader").value(f"SELECT state||'|'||(terminal_at IS NOT NULL)||'|'||coalesce(result_code,'') "
                                                  f"FROM pipeline_api.operation_status WHERE operation_id='{f.op}';")


def request(f, kind):
    if kind == "superseded":
        f.supersede()
    else:
        f.intake.value(sql("cancel_admitted_operation", f.pid))


def marker_unknown(c):
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    base.require(status(f) == "indeterminate|false|OutcomePendingClassification", "marker lost unknown operation status")


def classify(f, verdict="matches"):
    proof = ad.witness_proof(f, verdict)
    state = "succeeded" if verdict == "matches" else "reconciled_absent"
    finalize.result(f.c, {"attempt": f.aid, "effect": f.eid}, proof, f"applied|{state}|4|{proof}")
    return proof


def sent(c, kind):
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    request(f, kind)
    base.require(status(f) == "indeterminate|false|OutcomePendingClassification", "sent operation falsely terminal after " + kind)
    f.step("verifying", 2)
    proof = classify(f)
    base.require(status(f) == "succeeded|true|Succeeded", "classified success did not update public operation status")
    before = status(f)
    finalize.result(c, {"attempt": f.aid, "effect": f.eid}, proof, f"replayed|succeeded|4|{proof}")
    base.require(status(f) == before, "finalizer replay changed Operation outcome")
    base.require(c.admin.value(f"SELECT reason FROM pipeline_admission.operation_closures WHERE operation_id='{f.op}';") == kind,
                 "classification erased admission closure")


def currently_absent(c):
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    request(f, "cancelled")
    f.step("verifying", 2)
    classify(f, "currently_absent")
    base.require(status(f) == "failed|true|ReconciledAbsent", "current absence became cancellation/no-effect proof")
    f.worker.expect(sql("propose_admitted_attempt", f.eid, str(uuid.uuid4())), "23514", "operation is not active deploy",
                    "current absence opened a retry")


def unsent(c, kind):
    f = ad.Flow(c)
    f.step("reserved", 0)
    request(f, kind)
    base.require(status(f) == kind+"|true|AdmissionClosedAfterClassification", "unsent closure did not terminate operation")
    state, _ = f.worker.call(sql("step_admitted_attempt", f.aid, 1, "executing"))
    base.require(state == "23514", "unsent closed operation dispatched")
    base.require(c.admin.value(f"SELECT dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';") == "not_committed",
                 "closure committed dispatch marker")


def known_success(c):
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    f.step("verifying", 2)
    classify(f)
    before = status(f)
    request(f, "cancelled")
    request(f, "cancelled")
    base.require(status(f) == before == "succeeded|true|Succeeded", "late cancel erased classified success")


def reactivation(c):
    f = ad.Flow(c, effect=False)
    request(f, "cancelled")
    c.admin.expect(f"UPDATE pipeline_core.operations SET state='active',terminal_at=NULL WHERE operation_id='{f.op}';",
                   "23514", "operation admission is closed", "closed operation was reactivated")


def private_apis(c):
    f = ad.Flow(c)
    f.worker.expect("INSERT INTO pipeline_admission.operation_closures DEFAULT VALUES;", "42501", "permission denied",
                    "worker fabricated Operation closure")
    f.worker.expect(sql("step_admitted_attempt_v1", f.aid, 0, "reserved").replace("pipeline_api.", "pipeline_admission."),
                    "42501", "permission denied", "worker bypassed lock wrapper")


def independent(c):
    a, b = ad.Flow(c), ad.Flow(c, suffix="b")
    a.step("reserved", 0)
    a.step("executing", 1)
    request(a, "cancelled")
    base.require(status(b) == "active|false|", "closure affected another scope")
    b.step("reserved", 0)
    b.step("executing", 1)
    base.require(status(b) == "indeterminate|false|OutcomePendingClassification", "independent marker lost unknown outcome")


def atomic(c):
    f = ad.Flow(c)
    f.step("reserved", 0)
    c.admin.ok("""CREATE FUNCTION pipeline_admission.fail_outcome() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN IF NEW.state='indeterminate' THEN RAISE EXCEPTION 'outcome projection fault' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$; CREATE TRIGGER zzz_fail_outcome BEFORE UPDATE ON pipeline_core.operations
      FOR EACH ROW EXECUTE FUNCTION pipeline_admission.fail_outcome();""")
    f.worker.expect(sql("step_admitted_attempt", f.aid, 1, "executing"), "23514", "outcome projection fault",
                    "Operation projection failure did not abort marker")
    base.require(c.admin.value(f"SELECT state||'|'||dispatch_status||'|'||state_version FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")
                 == "reserved|not_committed|1", "partial marker after Operation fault")
    base.require(c.admin.value(f"SELECT max(seq) FROM pipeline_audit.attempt_transitions WHERE attempt_id='{f.aid}';") == "1",
                 "partial journal after Operation fault")


def marker_request(c, kind, first, commit):
    f = ad.Flow(c)
    f.step("reserved", 0)
    leader, waiter = (f.worker, f.intake) if first == "marker" else (f.intake, f.worker)
    hp, wp = leader.value("SELECT pg_backend_pid();"), waiter.value("SELECT pg_backend_pid();")
    close = ("SELECT pipeline_api.admit_intent(" + q(json.dumps({**f.doc, "revision": 2,
             "request_key": "next-"+f.iid, "payload_digest": "next"})) + "::jsonb,1);") if kind == "superseded" else sql("cancel_admitted_operation", f.pid)
    marker = sql("step_admitted_attempt", f.aid, 1, "executing")
    first_sql, second_sql = (marker, close) if first == "marker" else (close, marker)
    leader.ok("BEGIN;")
    thread = None
    try:
        leader.value(first_sql)
        thread, outcome = finalize.start_call(waiter, second_sql)
        finalize.barrier(c, thread, outcome, hp, wp, "request/marker did not serialize")
        leader.ok("COMMIT;" if commit else "ROLLBACK;")
        state, _ = finalize.completed(thread, outcome)
        base.require(state == ("23514" if first == "request" and commit else "00000"), "request/marker race wrong result")
    finally:
        leader.ok("ROLLBACK;")
        if thread:
            thread.join(timeout=5)
    sent_marker = (first == "marker" and commit) or (first == "request" and not commit)
    expected = "indeterminate|false|OutcomePendingClassification" if sent_marker else kind+"|true|AdmissionClosedAfterClassification"
    base.require(status(f) == expected, "request/marker race falsified operation outcome")


def finalizer_head_lock(c):
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    f.step("verifying", 2)
    proof = ad.witness_proof(f)
    c.controller.ok("BEGIN;")
    try:
        finalize.result(c, {"attempt": f.aid, "effect": f.eid}, proof, f"applied|succeeded|4|{proof}")
        c.admin.expect(f"SELECT 1 FROM pipeline_admission.heads WHERE intent_id='{f.iid}' FOR UPDATE NOWAIT;",
                       "55P03", "could not obtain lock", "finalizer omitted head lock")
    finally:
        c.controller.ok("ROLLBACK;")
    base.require(status(f) == "indeterminate|false|OutcomePendingClassification", "finalizer rollback published success")


def same_item(c, state):
    f = ad.Flow(c)
    f.step("reserved", 0)
    f.step("executing", 1)
    if state == "indeterminate":
        f.step("indeterminate", 2)
    elif state == "succeeded":
        f.step("verifying", 2)
        classify(f)
    result, _ = f.worker.call(sql("create_admitted_effect", f.pid, 0))
    base.require(result == "23514", "non-active Operation issued new work")
    f.worker.expect(sql("propose_admitted_attempt", f.eid, str(uuid.uuid4())), "23514", "operation is not active deploy",
                    "uncertain/complete Operation issued new Attempt")
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_admission.effects WHERE plan_id='{f.pid}';") == "1", "duplicate Effect")


def isolated_head(c):
    f = ad.Flow(c, effect=False)
    f.supersede()
    c.admin.expect(f"UPDATE pipeline_core.operations SET state='active',terminal_at=NULL WHERE operation_id='{f.op}';",
                   "23514", "operation admission is closed", "closed projection bypassed admission")
    f.worker.expect(sql("create_admitted_effect", f.pid, 0), "23514", "intent revision is not current",
                    "stale head minted Effect")


CASES = {"marker_unknown": marker_unknown, "sent_superseded": lambda c: sent(c, "superseded"),
         "sent_cancelled": lambda c: sent(c, "cancelled"), "currently_absent": currently_absent,
         "unsent_superseded": lambda c: unsent(c, "superseded"), "unsent_cancelled": lambda c: unsent(c, "cancelled"),
         "known_success": known_success, "reactivation": reactivation, "private_apis": private_apis,
         "independent_scopes": independent, "atomic": atomic, "finalizer_head_lock": finalizer_head_lock,
         **{f"race_{kind}_{first}_{outcome}": (lambda c, k=kind, f=first, o=outcome: marker_request(c, k, f, o == "commit"))
            for kind in ["superseded", "cancelled"] for first in ["marker", "request"] for outcome in ["commit", "rollback"]}}
MUTANTS = [
    ("no_request_projection", "sent_superseded", "sent operation falsely terminal after superseded",
     "CREATE TRIGGER operation_request_projection BEFORE UPDATE ON pipeline_core.operations\n    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.project_operation_request();", "-- request projection omitted"),
    ("unknown_not_prioritized", "marker_unknown", "marker lost unknown operation status",
     "IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)\n        WHERE e.operation_id=op AND a.dispatch_status<>'not_committed'\n          AND a.state IN ('executing','verifying','indeterminate','reconciling')) THEN", "IF FALSE THEN"),
    ("no_outcome_refresh", "sent_cancelled", "classified success did not update public operation status",
     "CREATE TRIGGER effect_attempt_refresh_operation AFTER INSERT OR UPDATE ON pipeline_core.effect_attempts\n    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.refresh_operation_outcome();", "-- outcome refresh omitted"),
    ("no_finalizer_parent_lock", "finalizer_head_lock", "finalizer omitted head lock",
     "IF FOUND THEN PERFORM pipeline_admission.lock_operation_context(pid); END IF;", "NULL;"),
    ("reactivate_closed", "reactivation", "closed operation was reactivated",
     "ELSIF NEW.state='active' AND EXISTS(SELECT 1 FROM pipeline_admission.operation_closures WHERE operation_id=OLD.operation_id) THEN", "ELSIF FALSE THEN")]


def sources():
    return {**scope.sources(), str(HERE.relative_to(base.ROOT)): base.digest(HERE),
            str(MIGRATION.relative_to(base.ROOT)): base.digest(MIGRATION)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    report = {"accepted": False, "sources_before": sources(), "red": [], "cases": [], "mutants": [], "regression": [], "image": base.IMAGE}
    wall, mono = time.time(), time.monotonic()
    for path in report["sources_before"]:
        dest = out / "sources" / (path + ".snapshot")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((base.ROOT / path).read_bytes())
    try:
        stand.up()
        report["postgres_version"] = stand.version
        scope.install(stand, "tpl_before_outcome", scope.MIGRATION.read_text())
        stand.script("tpl_before_outcome", "CREATE ROLE admit_status_reader LOGIN; GRANT pipeline_reader TO admit_status_reader;")
        ad.Flow, ad.witness_proof, ad.raw_guard = scope.ScopedFlow, scope.witness_proof, scope.raw_guard
        authority.extra.ad.Flow, authority.extra.ad.witness_proof = scope.ScopedFlow, scope.witness_proof
        for name, diagnostic in [("sent_superseded", "sent operation falsely terminal after superseded"),
                                 ("sent_cancelled", "sent operation falsely terminal after cancelled")]:
            record = base.run_case(stand, "tpl_before_outcome", name, CASES[name], out / ("red-"+name))
            base.require(not record["accepted"] and diagnostic in record.get("oracle_failure", ""), "wrong AD-05 RED")
            report["red"].append(record)
        install(stand, "tpl_outcome", MIGRATION.read_text())
        for name, fn in CASES.items():
            record = base.run_case(stand, "tpl_outcome", name, fn, out / name)
            report["cases"].append(record)
            print(name+": "+("PASS" if record["accepted"] else "FAIL"), flush=True)
            base.require(record["accepted"], "operation outcome failed: " + name)
        for index, (name, case, diagnostic, old, new) in enumerate(MUTANTS):
            source = MIGRATION.read_text()
            base.require(source.count(old) == 1, "ambiguous outcome mutation: " + name)
            changed = source.replace(old, new)
            directory = out / ("mutant-"+name)
            directory.mkdir()
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True))))
            template = "tpl_outcome_mutant_"+str(index)
            install(stand, template, changed)
            record = base.run_case(stand, template, case, CASES[case], directory / "case")
            record.update(mutant=name, killed=not record["accepted"] and diagnostic in record.get("oracle_failure", ""))
            report["mutants"].append(record)
            base.require(record["killed"], "outcome mutant survived or wrong reason: " + name)
        regression = {**ad.CASES, **scope.CASES,
                      **{"same_item_"+s: (lambda c, s=s: same_item(c, s)) for s in ["executing", "indeterminate", "succeeded"]},
                      "isolated_head": isolated_head, "owned_update": scope.owned,
                      "owned_key_revoke_commit": lambda c: scope.owned(c,"commit"),
                      "owned_key_revoke_rollback": lambda c: scope.owned(c,"rollback")}
        for name,fn in authority.CASES.items():
            regression["authority_"+name] = lambda c,fn=fn: fn(scope.PlatformCase(c))
        regression["authority_atomic"] = scope.authority_atomic
        for name, fn in regression.items():
            record = base.run_case(stand, "tpl_outcome", name, fn, out / "regression" / name)
            report["regression"].append(record)
            base.require(record["accepted"], "outcome regression failed: " + name)
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__+": "+str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic()-mono
        report["host_suspended"] = abs(time.time()-wall-report["seconds"])>60
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2)+"\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2)+"\n")
    print(json.dumps({k: report.get(k) for k in ["accepted", "error", "cleanup", "sources_unchanged"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
