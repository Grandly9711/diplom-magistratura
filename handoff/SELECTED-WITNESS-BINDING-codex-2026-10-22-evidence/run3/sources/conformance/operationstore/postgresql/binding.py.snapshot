#!/usr/bin/env python3
"""Check 004 Witness evidence binding on an owned disposable PostgreSQL.

The operator supplies a fresh evidence directory, never a target endpoint.
Reuses the committed 001/002/003 stand. RED shows FW-01/FW-02 on 001-003;
GREEN adds 004. Only named semantic outcomes kill mutants; setup, timeout
and wrong SQLSTATE never do. All 001/002/003 scenarios and both historical
SQL tests rerun on 004 as regression.
"""

import argparse
import datetime
import difflib
import importlib.util
import json
from pathlib import Path
import subprocess
import time
import uuid


HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("finalize_conformance", HERE.with_name("finalize.py"))
finalize = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finalize)
journal, base = finalize.journal, finalize.base
MIGRATION = base.ROOT / "sql/operationstore/004_witness_evidence_binding.sql"
CLUSTER = "00000000-0000-0000-0000-000000000301"


def other_resource(c):
    """Privileged fixture: a second Deployment in the same cluster and namespace."""
    other = str(uuid.uuid4())
    c.admin.ok("INSERT INTO pipeline_core.resource_identities(resource_id, cluster_identity_id, api_resource, namespace, name) "
               f"VALUES ('{other}', '{CLUSTER}', 'deployments', 'test-ns', 'other-{other[:8]}');")
    return other


def evidence_about(c, a, resource, verdict):
    """A genuine Witness answer whose challenge names `resource` instead of the Effect target."""
    saved, base.RESOURCE = base.RESOURCE, resource
    try:
        return finalize.proof(c, a, verdict)
    finally:
        base.RESOURCE = saved


def no_effect(c, a, diagnostic):
    c.writer.expect(c.terminal(a, "failed_no_effect", "absence_proven"), "23514", "failed_no_effect requires", diagnostic)
    c.writer.expect(c.retry(a), "23514", "same-effect retry requires", diagnostic + " (retry opened)")


def pre_dispatch_no_effect(c):
    """FW-01: no-effect observed while proposed cannot close the dispatched Attempt or open retry."""
    a = c.attempt()
    c.evidence(a, "no_effect_proven")
    c.walk(a, "reserved", "executing", "verifying")
    no_effect(c, a, "pre-dispatch no-effect accepted")


def in_flight_no_effect(c):
    """FW-01: a challenge issued while executing (request may be in flight) carries no verdict."""
    a = c.attempt()
    c.walk(a, "reserved", "executing")
    c.evidence(a, "no_effect_proven")
    c.walk(a, "verifying")
    no_effect(c, a, "in-flight no-effect accepted")


def pre_dispatch_absence(c):
    """FW-01 through 003: pre-dispatch absence cannot derive reconciled_absent."""
    a = c.attempt()
    p = finalize.proof(c, a, "currently_absent")
    c.walk(a, "reserved", "executing", "verifying")
    before = finalize.snapshot(c, a)
    c.controller.expect(finalize.call(a, p), "23514", "reconciled_absent requires", "pre-dispatch absence finalized")
    base.require(finalize.snapshot(c, a) == before, "refusal changed completion")


def pre_dispatch_match(c):
    """FW-01 through 003: a match seen before dispatch is not this Attempt's effect."""
    a = c.attempt()
    p = finalize.proof(c, a)
    c.walk(a, "reserved", "executing", "verifying")
    c.controller.expect(finalize.call(a, p), "23514", "succeeded requires", "pre-dispatch match finalized")


def foreign_resource(c):
    """FW-02 through 003: evidence about another Deployment cannot finalize this Effect."""
    a = finalize.prepared(c)
    p = evidence_about(c, a, other_resource(c), "matches")
    before = finalize.snapshot(c, a)
    c.controller.expect(finalize.call(a, p), "23514", "succeeded requires", "foreign resource finalized")
    base.require(finalize.snapshot(c, a) == before, "refusal changed completion")


def foreign_resource_no_effect(c):
    """FW-02 in R2: another Deployment's no-effect cannot close this Attempt or open retry."""
    a = finalize.prepared(c)
    evidence_about(c, a, other_resource(c), "no_effect_proven")
    no_effect(c, a, "foreign resource no-effect accepted")


def post_outcome_no_effect(c):
    """Positive control: no-effect taken after the response still closes and opens retry."""
    a = finalize.prepared(c)
    c.evidence(a, "no_effect_proven")
    c.writer.accept(c.terminal(a, "failed_no_effect", "absence_proven"), "bound no-effect refused")
    c.writer.accept(c.retry(a), "retry after bound no-effect refused")


def after_uncertainty(c):
    """Positive control: evidence after executing -> indeterminate finalizes from reconciling."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "indeterminate", "reconciling")
    p = finalize.proof(c, a)
    finalize.result(c, a, p, f"applied|succeeded|5|{p}", "reconciling", 4)


def predicate_private(c):
    """Runtime cannot call the predicate: denial is on the function itself, not only table ACL."""
    a = finalize.prepared(c)
    p = finalize.proof(c, a)
    # The writer has schema USAGE (receipts), so its barrier is the function ACL.
    for session, barrier in [(c.writer, "function"), (c.controller, "schema"), (c.witness, "schema")]:
        session.expect(f"SELECT pipeline_audit.witness_evidence_bound('{a['attempt']}', '{p}');",
                       "42501", "permission denied for " + barrier, "runtime executed private predicate")


def selected_gap(c):
    """Observation for 003's owner: R2 checks ANY bound proof, so a bound proof of the
    same verdict lets finalize store an unbound selected proof. Not an acceptance gate."""
    a = c.attempt()
    early = finalize.proof(c, a)
    c.walk(a, "reserved", "executing", "verifying")
    finalize.proof(c, a)
    state, rows = c.controller.call(finalize.call(a, early))
    return {"sqlstate": state, "rows": rows}


CASES = [
    ("pre_dispatch_no_effect", pre_dispatch_no_effect, "pre-dispatch no-effect accepted"),
    ("in_flight_no_effect", in_flight_no_effect, "in-flight no-effect accepted"),
    ("pre_dispatch_absence", pre_dispatch_absence, "pre-dispatch absence finalized"),
    ("pre_dispatch_match", pre_dispatch_match, "pre-dispatch match finalized"),
    ("foreign_resource", foreign_resource, "foreign resource finalized"),
    ("foreign_resource_no_effect", foreign_resource_no_effect, "foreign resource no-effect accepted"),
    ("post_outcome_no_effect", post_outcome_no_effect, None),
    ("after_uncertainty", after_uncertainty, None),
    ("predicate_private", predicate_private, None),
]
MUTANTS = [
    ("no_resource_binding", "foreign_resource", "foreign resource finalized",
     [("           AND r.resource_id = e.resource_id\n           AND ve.resource_id = e.resource_id\n", "")]),
    ("no_time_binding", "pre_dispatch_no_effect", "pre-dispatch no-effect accepted",
     [("           AND r.issued_at > (", "           AND r.issued_at > '-infinity' OR r.issued_at > (")]),
    ("executing_suffices", "in_flight_no_effect", "in-flight no-effect accepted",
     [("                  AND t.from_state = 'executing'\n                  AND t.to_state IN ('verifying', 'indeterminate')",
       "                  AND t.to_state = 'executing'")]),
    ("r2_branch_unbound", "pre_dispatch_absence", "pre-dispatch absence finalized",
     [("           AND ve.verdict = 'currently_absent' AND ve.resource_presence = 'absent'\n"
       "           AND pipeline_audit.witness_evidence_bound(NEW.attempt_id, ve.verification_id)\n",
       "           AND ve.verdict = 'currently_absent' AND ve.resource_presence = 'absent'\n")]),
    ("public_definer_predicate", "predicate_private", "runtime executed private predicate",
     [("REVOKE ALL ON FUNCTION pipeline_audit.witness_evidence_bound(UUID, UUID) FROM PUBLIC;",
       "GRANT USAGE ON SCHEMA pipeline_audit TO PUBLIC;"),
      ("LANGUAGE sql STABLE\nSET search_path", "LANGUAGE sql STABLE SECURITY DEFINER\nSET search_path")]),
]


def sources():
    result = finalize.sources()
    result[str(HERE.relative_to(base.ROOT))] = base.digest(HERE)
    result[str(MIGRATION.relative_to(base.ROOT))] = base.digest(MIGRATION)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    wall, mono = time.time(), time.monotonic()
    result = {"accepted": False, "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "image": base.IMAGE, "container": stand.name, "sources_before": sources(),
              "red": [], "mutants": [], "green": [], "regression": [], "open_for_003_owner": None}
    for path in result["sources_before"]:
        target = out / "source-snapshots" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((base.ROOT / path).read_bytes())
    previous, source = finalize.MIGRATION.read_text(), MIGRATION.read_text()
    try:
        for name, target, diagnostic, edits in MUTANTS:
            for needle, replacement in edits:
                if source.count(needle) != 1:
                    raise base.SetupFailure("ambiguous mutant anchor: " + name)
        stand.up()
        result["postgres_version"] = stand.version
        result["image_repo_digests"] = stand.image["RepoDigests"]
        cases = {name: fn for name, fn, _ in CASES}

        stand.database("tpl_base", previous)
        for name, fn, diagnostic in CASES:
            if diagnostic is None:
                continue
            record = base.run_case(stand, "tpl_base", name, fn, out / "red" / name)
            record["red"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["red"].append(record)
            print(name + ": " + ("RED (defect shown)" if record["red"] else "NOT RED"), flush=True)
            if not record["red"]:
                raise base.OracleFailure("001-003 did not show the defect: " + name)

        for index, (name, target, diagnostic, edits) in enumerate(MUTANTS):
            changed = source
            for needle, replacement in edits:
                changed = changed.replace(needle, replacement)
            directory = out / ("mutant-" + name)
            directory.mkdir()
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(
                source.splitlines(True), changed.splitlines(True), fromfile="migration.sql", tofile="mutant.sql")))
            template = f"tpl_mutant_{index}"
            stand.database(template, previous + "\n" + changed)
            record = base.run_case(stand, template, target, cases[target], directory / "case")
            record.update({"mutant": name, "diagnostic": diagnostic})
            record["killed"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["mutants"].append(record)
            print(name + ": " + ("RED (expected oracle)" if record["killed"] else "FAIL"), flush=True)
            if not record["killed"]:
                raise base.OracleFailure("mutant survived or failed for another reason: " + name)

        stand.database("tpl_green", previous + "\n" + source)
        for name, fn, _ in CASES:
            record = base.run_case(stand, "tpl_green", name, fn, out / "green" / name)
            result["green"].append(record)
            print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
            if not record["accepted"]:
                raise base.OracleFailure("green scenario failed: " + name)

        gap = base.Case(stand, "tpl_green", "selected_gap")
        try:
            result["open_for_003_owner"] = selected_gap(gap)
        finally:
            gap.dispose()
        print("selected_gap (informational): " + json.dumps(result["open_for_003_owner"]), flush=True)

        replaced = ["inv2_succeeded_evidence", "inv2_absent_evidence", "fsm_terminal_immutable"]
        legacy = [("001_" + name, fn) for name, fn, _ in base.CASES if name not in replaced]
        legacy += [("002_" + name, fn) for name, fn, _ in journal.CASES]
        legacy += [("003_" + name, fn) for name, fn, _ in finalize.CASES]
        for name, fn in legacy:
            record = base.run_case(stand, "tpl_green", name, fn, out / "regression" / name)
            result["regression"].append(record)
            print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
            if not record["accepted"]:
                raise base.OracleFailure("regression failed: " + name)
        stand.database("regression", previous + "\n" + source, fixtures=False)
        for test, marker, suffix in base.OLD_TESTS:
            text = base.FIXTURES.read_text() + (base.BASE / test).read_text() + suffix
            p = subprocess.run(stand.psql("regression"), input=text, text=True, capture_output=True, timeout=120)
            record = {"test": test, "exit_code": p.returncode, "marker": marker,
                      "accepted": p.returncode == 0 and marker in p.stdout + p.stderr}
            result["regression"].append(record)
            (out / "regression" / (test + ".log")).write_text(p.stdout + p.stderr)
            print(test + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
            if not record["accepted"]:
                raise base.OracleFailure("historical regression failed: " + test)
        result["accepted"] = True
    except Exception as exc:
        result["failure_type"], result["failure"] = type(exc).__name__, str(exc)
    finally:
        try:
            result["cleanup"] = stand.down()
        except Exception as exc:
            result["cleanup"], result["cleanup_error"] = False, str(exc)
        result["sources_after"] = sources()
        result["sources_unchanged"] = result["sources_before"] == result["sources_after"]
        result["wall_seconds"], result["monotonic_seconds"] = time.time() - wall, time.monotonic() - mono
        result["host_suspended"] = abs(result["wall_seconds"] - result["monotonic_seconds"]) > 60
        result["accepted"] = bool(result["accepted"] and result["cleanup"] and result["sources_unchanged"]
                                  and not result["host_suspended"])
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (out / "run.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["accepted"]:
        print(json.dumps({key: result.get(key) for key in ["failure_type", "failure", "cleanup"]}), flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()
