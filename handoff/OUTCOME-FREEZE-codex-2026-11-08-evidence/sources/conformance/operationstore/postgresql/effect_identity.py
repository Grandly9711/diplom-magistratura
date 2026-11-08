#!/usr/bin/env python3
"""Check 006 Effect identity immutability on an owned disposable PostgreSQL.

The operator supplies a fresh evidence directory, never a target endpoint.
Reuses the 001-005 stand. RED shows RT-01 on 001-005: the writer retargets
effects.resource_id and Witness evidence about another Deployment closes the
Attempt. GREEN adds 006. Only named semantic outcomes kill mutants; setup,
timeout and wrong SQLSTATE never do. The 004/005 scenarios, all 001/002/003
scenarios, the 003 recovery scenarios and both historical SQL tests rerun on
006 as regression. The retarget and 004 scenarios also run on 001-004+006,
where R2, not the 005 guard, gives the refusal reason.
"""

import argparse
import datetime
import difflib
import importlib.util
import json
from pathlib import Path
import subprocess
import time


HERE = Path(__file__).resolve()


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE.with_name(file))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


selected = load("selected_binding_conformance", "selected_binding.py")
recovery = load("finalize_recovery_conformance", "finalize_recovery.py")
binding, finalize, base = selected.binding, selected.finalize, selected.base
journal = finalize.journal
# Recovery scenarios use the same fixture/oracle module as everything else.
recovery.m = finalize
MIGRATION = base.ROOT / "sql/operationstore/006_effect_identity_immutable.sql"
IDENTITY = "effect identity is immutable"


def retarget(a, resource):
    return (f"UPDATE pipeline_core.effects SET resource_id = '{resource}', updated_at = clock_timestamp() "
            f"WHERE effect_id = '{a['effect']}';")


def target(c, a):
    return c.admin.value(f"SELECT resource_id FROM pipeline_core.effects WHERE effect_id = '{a['effect']}';")


def refused(session, statement, fragments, diagnostic):
    """Acceptance violates the oracle; another refusal reason is a setup failure."""
    state, _ = session.call(statement)
    if state == "00000":
        raise base.OracleFailure(diagnostic)
    if state != "23514" or not any(fragment in session.error for fragment in fragments):
        raise base.SetupFailure(f"wrong reason for {diagnostic}: {state} '{session.error}'")


def premise(session, state, error, who):
    """The retarget itself must have been refused by 006, not by another rule."""
    if state == "00000":
        raise base.OracleFailure(who + " effect retarget accepted")
    if state != "23514" or IDENTITY not in error:
        raise base.SetupFailure(f"wrong reason for {who} retarget refusal: {state} '{error}'")


def retarget_finalize(c, verdict):
    """Writer moves the Effect onto the Deployment the selected proof observed."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "verifying")
    other = binding.other_resource(c)
    bad = binding.evidence_about(c, a, other, verdict)
    state, _ = c.writer.call(retarget(a, other))
    error = c.writer.error
    before = finalize.snapshot(c, a)
    final = "succeeded" if verdict == "matches" else "reconciled_absent"
    # 005 refuses the selected proof; without 005 the 004 R2 trigger refuses it.
    refused(c.controller, finalize.call(a, bad),
            ["selected Witness evidence is not bound", final + " requires"],
            "foreign proof finalized after retarget")
    base.require(finalize.snapshot(c, a) == before, "refused finalization changed completion")
    premise(c.writer, state, error, "writer")


def retarget_no_effect(c):
    """Writer retargets, then closes failed_no_effect from foreign no-effect evidence."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "verifying")
    other = binding.other_resource(c)
    binding.evidence_about(c, a, other, "no_effect_proven")
    state, _ = c.writer.call(retarget(a, other))
    error = c.writer.error
    binding.no_effect(c, a, "foreign no-effect accepted after retarget")
    premise(c.writer, state, error, "writer")


def retarget_after_guard(c):
    """Interleaving: the guard passes on a bound proof inside an open controller
    transaction; the writer retargets the Effect before that COMMIT."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "verifying")
    original = target(c, a)
    good = finalize.proof(c, a)
    c.controller.ok("BEGIN ISOLATION LEVEL READ COMMITTED;")
    finalize.result(c, a, good, f"applied|succeeded|4|{good}")
    state, _ = c.writer.call(retarget(a, binding.other_resource(c)))
    error = c.writer.error
    c.controller.ok("COMMIT;")
    base.require(target(c, a) == original, "effect retargeted under committed verdict")
    premise(c.writer, state, error, "writer")


# Every non-allowlisted column, each with a type-correct new value. BEFORE ROW
# triggers run before CHECK/UNIQUE/FK, so on 006 every change is refused with
# 006's reason. Without the rule the first change (effect_id of an Effect
# without attempts) is accepted, so RED and mutants stop there.
CHANGES = [
    ("effect_id", "gen_random_uuid()"), ("operation_id", "gen_random_uuid()"), ("plan_id", "NULL"),
    ("effect_no", "effect_no + 1000"), ("effect_type", "'kube_ssa_update'"),
    ("target_digest", "target_digest || '-x'"), ("request_digest", "request_digest || '-x'"),
    ("fingerprint_version", "'v2'"), ("effect_fingerprint", "effect_fingerprint || '-x'"),
    ("operation_marker", "NULL"), ("expected_binding_digest", "'x'"), ("expected_uid", "'x'"),
    ("expected_resource_version", "'x'"), ("created_at", "created_at - interval '1 second'"),
]


def identity_columns(c):
    """Each identity column separately: also catches a trigger narrowed to resource_id."""
    a = {"effect": c.effect()}
    columns = c.admin.ok("SELECT attname FROM pg_attribute WHERE attrelid = 'pipeline_core.effects'::regclass "
                         "AND attnum > 0 AND NOT attisdropped ORDER BY attname;")
    base.require(sorted([name for name, _ in CHANGES] + ["resource_id", "state", "state_version", "updated_at"])
                 == columns, "effects columns differ from the reviewed list: " + str(columns))
    for column, value in CHANGES:
        refused(c.writer, f"UPDATE pipeline_core.effects SET {column} = {value} WHERE effect_id = '{a['effect']}';",
                [IDENTITY], "effect identity change accepted: " + column)


def privileged_retarget(c):
    """The rule binds the owner and the operator superuser too, like 001 R1."""
    a = {"effect": c.effect()}
    other = binding.other_resource(c)
    refused(c.admin, retarget(a, other), [IDENTITY], "privileged effect retarget accepted")
    c.admin.ok("SET ROLE pipeline_owner;")
    refused(c.admin, retarget(a, other), [IDENTITY], "owner effect retarget accepted")
    c.admin.ok("RESET ROLE;")


def lifecycle_allowed(c):
    """Positive control: Effect state/version/updated_at and same-value writes still pass."""
    a = {"effect": c.effect()}
    c.writer.accept(f"UPDATE pipeline_core.effects SET state = 'active', state_version = state_version + 1, "
                    f"updated_at = clock_timestamp() WHERE effect_id = '{a['effect']}';",
                    "legitimate effect lifecycle update refused")
    c.writer.accept(f"UPDATE pipeline_core.effects SET resource_id = resource_id, plan_id = plan_id "
                    f"WHERE effect_id = '{a['effect']}';", "same-value effect update refused")


def trigger_receipt(c):
    """Catalog receipt: enabled BEFORE UPDATE ROW trigger, invoker function, no PUBLIC EXECUTE."""
    row = c.admin.value("""SELECT jsonb_build_object(
      'enabled', t.tgenabled, 'type', t.tgtype, 'owner', p.proowner::regrole::text, 'definer', p.prosecdef,
      'config', p.proconfig,
      'public_execute', EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) x
                                WHERE x.grantee = 0 AND x.privilege_type = 'EXECUTE'))::text
      FROM pg_trigger t JOIN pg_proc p ON p.oid = t.tgfoid
     WHERE t.tgrelid = 'pipeline_core.effects'::regclass AND t.tgname = 'effect_identity_immutable';""")
    # tgtype 19 = ROW(1) | BEFORE(2) | UPDATE(16)
    base.require(json.loads(row) == {"enabled": "O", "type": 19, "owner": "pipeline_owner", "definer": False,
                                     "config": ["search_path=pg_catalog"], "public_execute": False},
                 "trigger receipt changed: " + row)


CASES = [
    ("retarget_finalize_match", lambda c: retarget_finalize(c, "matches"), "foreign proof finalized after retarget"),
    ("retarget_finalize_absence", lambda c: retarget_finalize(c, "currently_absent"),
     "foreign proof finalized after retarget"),
    ("retarget_no_effect", retarget_no_effect, "foreign no-effect accepted after retarget"),
    ("retarget_after_guard", retarget_after_guard, "effect retargeted under committed verdict"),
    ("identity_columns", identity_columns, "effect identity change accepted"),
    ("privileged_retarget", privileged_retarget, "privileged effect retarget accepted"),
    ("lifecycle_allowed", lifecycle_allowed, None),
    ("trigger_receipt", trigger_receipt, None),
]
RETARGET = ["retarget_finalize_match", "retarget_finalize_absence", "retarget_no_effect", "retarget_after_guard"]
MUTANTS = [
    ("no_trigger", "retarget_finalize_match", "foreign proof finalized after retarget",
     [("CREATE TRIGGER effect_identity_immutable\n    BEFORE UPDATE ON pipeline_core.effects\n"
       "    FOR EACH ROW EXECUTE FUNCTION pipeline_core.reject_effect_identity_change();\n", "")]),
    ("resource_mutable", "retarget_no_effect", "foreign no-effect accepted after retarget",
     [("ARRAY['state', 'state_version', 'updated_at']", "ARRAY['state', 'state_version', 'updated_at', 'resource_id']")]),
    ("resource_column_only", "identity_columns", "effect identity change accepted",
     [("    BEFORE UPDATE ON pipeline_core.effects\n", "    BEFORE UPDATE OF resource_id ON pipeline_core.effects\n")]),
    ("superuser_exempt", "privileged_retarget", "privileged effect retarget accepted",
     [("BEGIN\n    SELECT string_agg", "BEGIN\n    IF session_user = 'postgres' THEN RETURN NEW; END IF;\n    SELECT string_agg")]),
    ("state_frozen", "lifecycle_allowed", "legitimate effect lifecycle update refused",
     [("ARRAY['state', 'state_version', 'updated_at']", "ARRAY['updated_at']")]),
]


def sources():
    result = selected.sources()
    for path in [HERE, HERE.with_name("finalize_recovery.py"), MIGRATION]:
        result[str(path.relative_to(base.ROOT))] = base.digest(path)
    return result


def installation(stand, out, c):
    """Without 004 the migration refuses before DDL; psql stops at the first error."""
    p = subprocess.run(stand.psql(c.database), input=MIGRATION.read_text(), capture_output=True, text=True, timeout=60)
    (out / "install_missing_004.log").write_text(p.stdout + p.stderr)
    if p.returncode == 0:
        raise base.OracleFailure("installation without 004 accepted")
    if p.returncode != 3 or "ERROR:  23514:" not in p.stderr or "requires 004" not in p.stderr:
        raise base.SetupFailure("installation refused for an unexpected reason: " + p.stderr)
    base.require(c.admin.value("SELECT count(*) FROM pg_trigger WHERE tgname = 'effect_identity_immutable';") == "0"
                 and c.admin.value("SELECT to_regprocedure('pipeline_core.reject_effect_identity_change()') IS NULL;") == "t",
                 "rejected installation left DDL behind")


def run(stand, template, name, fn, directory, result, key, diagnostic=None):
    record = base.run_case(stand, template, name, fn, directory)
    if diagnostic is not None:
        record["diagnostic"] = diagnostic
        record["red"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
    result[key].append(record)
    ok = record["red"] if diagnostic is not None else record["accepted"]
    print(f"{key}/{name}: " + ("OK" if ok else "FAIL"), flush=True)
    if not ok:
        raise base.OracleFailure(f"{key} failed: {name}")
    return record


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
              "installation": [], "red": [], "mutants": [], "green": [], "without_005": [], "regression": []}
    for path in result["sources_before"]:
        snapshot = out / "source-snapshots" / path
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_bytes((base.ROOT / path).read_bytes())
    m003, m004, m005 = finalize.MIGRATION.read_text(), binding.MIGRATION.read_text(), selected.MIGRATION.read_text()
    previous, source = "\n".join([m003, m004, m005]), MIGRATION.read_text()
    cases = {name: fn for name, fn, _ in CASES}
    try:
        for name, _, _, edits in MUTANTS:
            for needle, _ in edits:
                if source.count(needle) != 1:
                    raise base.SetupFailure("ambiguous mutant anchor: " + name)
        stand.up()
        result["postgres_version"] = stand.version
        result["image_repo_digests"] = stand.image["RepoDigests"]

        stand.database("tpl_no_004", m003)
        run(stand, "tpl_no_004", "missing_004", lambda c: installation(stand, out, c),
            out / "installation" / "missing_004", result, "installation")

        stand.database("tpl_previous", previous)
        for name, fn, diagnostic in CASES:
            if diagnostic is not None:
                run(stand, "tpl_previous", name, fn, out / "red" / name, result, "red", diagnostic)

        for index, (name, case, diagnostic, edits) in enumerate(MUTANTS):
            changed = source
            for needle, replacement in edits:
                changed = changed.replace(needle, replacement)
            directory = out / ("mutant-" + name)
            directory.mkdir()
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(
                source.splitlines(True), changed.splitlines(True), fromfile="006.sql", tofile=name + ".sql")))
            template = f"tpl_mutant_{index}"
            stand.database(template, previous + "\n" + changed)
            record = run(stand, template, case, cases[case], directory / "case", result, "mutants", diagnostic)
            record["mutant"], record["killed"] = name, record["red"]

        stand.database("tpl_green", previous + "\n" + source)
        for name, fn, _ in CASES:
            run(stand, "tpl_green", name, fn, out / "green" / name, result, "green")

        stand.database("tpl_without_005", m003 + "\n" + m004 + "\n" + source)
        for name in RETARGET:
            run(stand, "tpl_without_005", name, cases[name], out / "without_005" / name, result, "without_005")

        replaced = {"inv2_succeeded_evidence", "inv2_absent_evidence", "fsm_terminal_immutable"}
        regression = [("001_" + name, fn) for name, fn, _ in base.CASES if name not in replaced]
        regression += [("002_" + name, fn) for name, fn, _ in journal.CASES]
        regression += [("003_" + name, fn) for name, fn, _ in finalize.CASES]
        regression += [("003_recovery_" + name, fn) for name, fn, _ in recovery.EXTRA_CASES]
        regression += [("005_" + name, fn) for name, fn in selected.CASES.items()]
        for name, fn in regression:
            run(stand, "tpl_green", name, fn, out / "regression" / name, result, "regression")
        # With 005 the selected-proof guard refuses before R2 with its own
        # diagnostic, so the 004 scenarios keep their exact R2 reason here.
        for name, fn, _ in binding.CASES:
            run(stand, "tpl_without_005", "004_" + name, fn, out / "regression" / ("004_" + name), result, "regression")
        stand.database("historical_regression", previous + "\n" + source, fixtures=False)
        for test, marker, suffix in base.OLD_TESTS:
            text = base.FIXTURES.read_text() + (base.BASE / test).read_text() + suffix
            p = subprocess.run(stand.psql("historical_regression"), input=text, text=True, capture_output=True,
                               timeout=120)
            (out / "regression" / (test + ".log")).write_text(p.stdout + p.stderr)
            record = {"name": test, "exit_code": p.returncode,
                      "accepted": p.returncode == 0 and marker in p.stdout + p.stderr}
            result["regression"].append(record)
            print("regression/" + test + ": " + ("OK" if record["accepted"] else "FAIL"), flush=True)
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
    print(json.dumps({key: result.get(key) for key in
                      ["accepted", "failure_type", "failure", "cleanup", "sources_unchanged", "monotonic_seconds"]}),
          flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()
