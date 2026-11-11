#!/usr/bin/env python3
"""Check that 005 binds the selected proof, beyond 004's existential R2 gate.

Uses only the owned disposable historical PostgreSQL stand. Every negative case
has another genuinely bound proof of the same verdict, so 004 alone cannot hide
the selected-proof defect. Stores exact semantic outcomes and function receipts;
neither setup errors nor wrong diagnostics count as a mutation kill.
"""
import argparse
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import time

HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("witness_binding", HERE.with_name("binding.py"))
binding = importlib.util.module_from_spec(spec)
spec.loader.exec_module(binding)
finalize, base = binding.finalize, binding.base
MIGRATION = base.ROOT / "sql/operationstore/005_selected_witness_binding.sql"
GUARD = """    -- R2 accepts any suitable proof of this verdict. The API must bind the
    -- caller-selected proof itself, even when another suitable proof exists.
    IF NOT pipeline_audit.witness_evidence_bound(p_attempt_id, p_verification_id) THEN
        RAISE EXCEPTION 'selected Witness evidence is not bound to target and outcome phase'
            USING ERRCODE = '23514';
    END IF;
"""


def selected(c, verdict, phase):
    """Refuse one unbound selected proof without changing state/journal/result.

    A second, bound proof has the same verdict and passes R2. After refusal the
    caller can explicitly select that good proof; this is a metadata operation,
    not another external dispatch or an automatic retry.
    """
    a = c.attempt()
    if phase == "foreign":
        c.walk(a, "reserved", "executing", "verifying")
        bad = binding.evidence_about(c, a, binding.other_resource(c), verdict)
    else:
        if phase == "executing":
            c.walk(a, "reserved", "executing")
        bad = finalize.proof(c, a, verdict)
        if phase == "proposed":
            c.walk(a, "reserved", "executing", "verifying")
        else:
            c.walk(a, "verifying")
    good = finalize.proof(c, a, verdict)
    before = finalize.snapshot(c, a)
    c.controller.expect(finalize.call(a, bad), "23514", "selected Witness evidence is not bound",
                        "unbound selected proof accepted")
    base.require(finalize.snapshot(c, a) == before, "selected-proof refusal changed completion")
    state = "succeeded" if verdict == "matches" else "reconciled_absent"
    finalize.result(c, a, good, f"applied|{state}|4|{good}")
    finalize.stored(c, a, good, state)


def bound_success(c):
    """Positive control catches a guard that rejects a legitimate selected proof."""
    a = finalize.prepared(c)
    proof = finalize.proof(c, a)
    finalize.result(c, a, proof, f"applied|succeeded|4|{proof}")
    finalize.stored(c, a, proof)


def after_uncertainty(c):
    """The shared 004 boundary is the outcome phase, not every later state entry."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "indeterminate")
    proof = finalize.proof(c, a)
    c.walk(a, "reconciling")
    finalize.result(c, a, proof, f"applied|succeeded|5|{proof}", "reconciling", 4)


CASES = {
    "selected_early_match": lambda c: selected(c, "matches", "proposed"),
    "selected_early_absence": lambda c: selected(c, "currently_absent", "proposed"),
    "selected_inflight_match": lambda c: selected(c, "matches", "executing"),
    "selected_foreign_match": lambda c: selected(c, "matches", "foreign"),
    "selected_foreign_absence": lambda c: selected(c, "currently_absent", "foreign"),
    "bound_success": bound_success,
    "after_uncertainty": after_uncertainty,
}
MUTANTS = [
    ("omit_selected_guard", "selected_early_match", "unbound selected proof accepted", GUARD, ""),
    ("wrong_attempt_key", "bound_success", "valid finalize refused",
     "pipeline_audit.witness_evidence_bound(p_attempt_id, p_verification_id)",
     "pipeline_audit.witness_evidence_bound(a.effect_id, p_verification_id)"),
    ("swapped_arguments", "bound_success", "valid finalize refused",
     "pipeline_audit.witness_evidence_bound(p_attempt_id, p_verification_id)",
     "pipeline_audit.witness_evidence_bound(p_verification_id, p_attempt_id)"),
]


def body(source):
    match = re.search(r"CREATE (?:OR REPLACE )?FUNCTION pipeline_api\.finalize_witness_attempt\(.*?AS \$\$(.*?)\$\$;", source, re.S)
    base.require(match is not None, "finalizer body missing")
    return match.group(1)


def receipt(stand, database, source):
    """Check the installed owner's API body and grants before testing behavior."""
    raw = stand.script(database, """SELECT jsonb_build_object(
      'body_hex',encode(convert_to(p.prosrc,'UTF8'),'hex'),
      'owner',p.proowner::regrole::text,'definer',p.prosecdef,'config',p.proconfig,
      'public_execute',EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) x WHERE x.grantee=0 AND x.privilege_type='EXECUTE'),
      'controller_execute',has_function_privilege('pipeline_controller',p.oid,'EXECUTE'),
      'writer_execute',has_function_privilege('pipeline_writer',p.oid,'EXECUTE'))
      FROM pg_proc p WHERE p.oid='pipeline_api.finalize_witness_attempt(uuid,text,bigint,uuid)'::regprocedure;
    """)
    result = json.loads(raw)
    actual = bytes.fromhex(result.pop("body_hex"))
    base.require(actual == body(source).encode(), "installed finalizer body differs")
    base.require(result == {"owner": "pipeline_owner", "definer": True,
                           "config": ["search_path=pg_catalog, pg_temp"], "public_execute": False,
                           "controller_execute": True, "writer_execute": False}, "finalizer ownership/grants changed")
    result["body_sha256"] = hashlib.sha256(actual).hexdigest()
    return result


def sources():
    return {**binding.sources(), str(HERE.relative_to(base.ROOT)): base.digest(HERE),
            str(MIGRATION.relative_to(base.ROOT)): base.digest(MIGRATION)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    report = {"accepted": False, "image": base.IMAGE, "sources_before": sources(),
              "red": [], "mutants": [], "green": [], "regression": [], "function_receipts": []}
    for path in report["sources_before"]:
        target = out / "sources" / (path + ".snapshot")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((base.ROOT / path).read_bytes())
    previous = finalize.MIGRATION.read_text() + "\n" + binding.MIGRATION.read_text()
    source = MIGRATION.read_text()
    wall, mono = time.time(), time.monotonic()
    try:
        base.require(source.count(GUARD) == 1, "selected guard anchor changed")
        base.require(body(source).replace(GUARD, "") == body(finalize.MIGRATION.read_text()), "005 changed unrelated API behavior")
        stand.up()
        report["postgres_version"] = stand.version
        stand.database("tpl_previous", previous)
        report["function_receipts"].append({"template": "tpl_previous", **receipt(stand, "tpl_previous", finalize.MIGRATION.read_text())})
        for name in list(CASES)[:5]:
            record = base.run_case(stand, "tpl_previous", name, CASES[name], out / "red" / name)
            record["defect_shown"] = "unbound selected proof accepted" in record.get("oracle_failure", "")
            report["red"].append(record)
            base.require(record["defect_shown"] and not record["accepted"], "004 did not show the selected-proof defect: " + name)
        for index, (name, case, diagnostic, old, new) in enumerate(MUTANTS):
            base.require(source.count(old) == 1, "ambiguous mutant anchor: " + name)
            changed = source.replace(old, new)
            directory = out / name
            directory.mkdir()
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(
                source.splitlines(True), changed.splitlines(True), fromfile="005.sql", tofile=name + ".sql")))
            template = "tpl_mutant_" + str(index)
            stand.database(template, previous + "\n" + changed)
            report["function_receipts"].append({"template": template, **receipt(stand, template, changed)})
            record = base.run_case(stand, template, case, CASES[case], directory / "case")
            record["mutant"] = name
            record["killed"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            report["mutants"].append(record)
            base.require(record["killed"], "mutant survived or failed for another reason: " + name)
        stand.database("tpl_green", previous + "\n" + source)
        report["function_receipts"].append({"template": "tpl_green", **receipt(stand, "tpl_green", source)})
        for name, fn in CASES.items():
            record = base.run_case(stand, "tpl_green", name, fn, out / "green" / name)
            report["green"].append(record)
            base.require(record["accepted"], "selected-proof green case failed: " + name)
        replaced = {"inv2_succeeded_evidence", "inv2_absent_evidence", "fsm_terminal_immutable"}
        regression = [("001_" + name, fn) for name, fn, _ in base.CASES if name not in replaced]
        regression += [("002_" + name, fn) for name, fn, _ in finalize.journal.CASES]
        regression += [("003_" + name, fn) for name, fn, _ in finalize.CASES]
        for name, fn in regression:
            record = base.run_case(stand, "tpl_green", name, fn, out / "regression" / name)
            report["regression"].append(record)
            base.require(record["accepted"], "selected-proof regression failed: " + name)
        stand.database("historical_regression", previous + "\n" + source, fixtures=False)
        for name, marker, suffix in base.OLD_TESTS:
            run = subprocess.run(stand.psql("historical_regression"), input=base.FIXTURES.read_text() + (base.BASE / name).read_text() + suffix,
                                 capture_output=True, text=True, timeout=120)
            (out / (name + ".log")).write_text(run.stdout + run.stderr)
            record = {"name": name, "exit_code": run.returncode,
                      "accepted": run.returncode == 0 and marker in run.stdout + run.stderr}
            report["regression"].append(record)
            base.require(record["accepted"], "historical SQL regression failed: " + name)
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"] = False
            report["cleanup_error"] = type(error).__name__ + ": " + str(error)
        report["sources_after"] = sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 60
        report["accepted"] = report["accepted"] and report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report.get(key) for key in ["accepted", "error", "cleanup", "sources_unchanged", "seconds"]}), flush=True)
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
