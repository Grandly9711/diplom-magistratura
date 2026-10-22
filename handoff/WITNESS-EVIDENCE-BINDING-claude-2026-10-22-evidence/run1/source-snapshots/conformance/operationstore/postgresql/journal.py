#!/usr/bin/env python3
"""Exercise the atomic Attempt/state journal on disposable PostgreSQL only.

The test operator supplies a new evidence directory, never a database endpoint.
The stand and historical inputs come from check.py; no production adapter is
installed. RED precedes migration, mutants require named semantic failures,
and runtime writes use a separate LOGIN. A failed setup is never evidence.
"""

import argparse
import datetime
import difflib
import importlib.util
import json
from pathlib import Path
import subprocess
import threading
import time
import uuid


HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("attempt_conformance", HERE.with_name("check.py"))
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
MIGRATION = base.ROOT / "sql/operationstore/002_attempt_journal.sql"


class Stand(base.Stand):
    """Apply 001 and optionally 002 before fixtures, so history is never invented.

    Each template is private to this freshly created container. Migration 002
    intentionally rejects a populated database instead of backfilling history.
    """

    def database(self, name, migration, fixtures=True):
        super().database(name, base.SOURCE, fixtures=False)
        if migration is not None:
            self.script(name, migration)
        if fixtures:
            self.script(name, base.FIXTURES.read_text() + base.EXTRA_FIXTURE + "\nCOMMIT;\n")


def rows(c, a):
    """Privileged oracle reads exact journal fields in sequence order."""
    return c.admin.ok("SELECT seq, coalesce(from_state, '<null>'), to_state, actor_epoch "
                      "FROM pipeline_audit.attempt_transitions "
                      f"WHERE attempt_id='{a['attempt']}' ORDER BY seq;")


def genesis(c):
    """A runtime writer's INSERT atomically creates exactly one proposed genesis."""
    a = {"attempt": str(uuid.uuid4()), "effect": c.effect()}
    c.writer.accept("INSERT INTO pipeline_core.effect_attempts(attempt_id,effect_id,attempt_no,executor_epoch,state,"
                    "dispatch_status,observed_effect_status,created_at,updated_at) "
                    f"SELECT '{a['attempt']}','{a['effect']}',1,current_epoch,'proposed','not_committed','not_checked',"
                    "clock_timestamp(),clock_timestamp() FROM pipeline_core.executor_fence;",
                    "writer Attempt creation refused")
    epoch = c.admin.value(f"SELECT executor_epoch FROM pipeline_core.effect_attempts WHERE attempt_id='{a['attempt']}';")
    base.require(rows(c, a) == [f"0|<null>|proposed|{epoch}"], "genesis journal missing or incorrect")


def chain(c):
    """Every legal transition extends exactly this Attempt's contiguous chain."""
    a = c.attempt()
    epoch = c.admin.value(f"SELECT executor_epoch FROM pipeline_core.effect_attempts WHERE attempt_id='{a['attempt']}';")
    expected = [f"0|<null>|proposed|{epoch}"]
    previous = "proposed"
    for index, state in enumerate(["reserved", "executing", "verifying", "indeterminate", "reconciling",
                                   "indeterminate", "reconciling", "attention_required"], 1):
        extra = {"reserved": "", "executing": ", dispatch_status='may_have_been_sent', dispatched_at=clock_timestamp()",
                 "verifying": ", dispatch_status='response_received', response_at=clock_timestamp()",
                 "attention_required": ", terminal_at=clock_timestamp()"}.get(state, "")
        c.writer.accept(c.step(a, state, extra), "legal journal transition refused")
        expected.append(f"{index}|{previous}|{state}|{epoch}")
        base.require(rows(c, a) == expected, "transition journal does not match projection")
        previous = state


def forged_insert(c):
    """A writer cannot add a plausible but nonexistent successor to the journal."""
    a = c.attempt()
    c.writer.expect("INSERT INTO pipeline_audit.attempt_transitions "
                    "(attempt_id,seq,from_state,to_state,event_code,reason_code,actor_epoch,at_time) "
                    f"SELECT attempt_id,1,'proposed','reserved','forged','test',executor_epoch,clock_timestamp() "
                    f"FROM pipeline_core.effect_attempts WHERE attempt_id='{a['attempt']}';",
                    "42501", "permission denied", "runtime forged a journal transition")


def write_fault(c):
    """If journal INSERT fails, the state/version UPDATE must roll back too."""
    a = c.attempt()
    c.admin.ok("ALTER TABLE pipeline_audit.attempt_transitions ADD CONSTRAINT journal_test_fault "
               f"CHECK (attempt_id <> '{a['attempt']}' OR to_state <> 'reserved');")
    before = rows(c, a)
    c.writer.expect(c.step(a, "reserved"), "23514", "journal_test_fault",
                    "projection committed despite failed journal write")
    base.require(c.admin.value("SELECT state||'|'||state_version FROM pipeline_core.effect_attempts "
                              f"WHERE attempt_id='{a['attempt']}';") == "proposed|0",
                 "journal failure left a changed projection")
    base.require(rows(c, a) == before, "journal failure left a partial journal")


def projection(c, a):
    """Read the entire persisted row, so rollback oracles include timestamps."""
    return c.admin.value("SELECT row_to_json(a)::text FROM pipeline_core.effect_attempts a "
                         f"WHERE attempt_id='{a['attempt']}';")


def diagnostics(c):
    """A permitted same-state diagnostic changes no history or state version."""
    a = c.attempt()
    before = rows(c, a)
    c.writer.accept("UPDATE pipeline_core.effect_attempts SET error_code='diagnostic', updated_at=clock_timestamp() "
                    f"WHERE attempt_id='{a['attempt']}';", "diagnostic update refused")
    base.require(rows(c, a) == before, "diagnostic update created a transition")
    c.writer.accept(f"UPDATE pipeline_core.effect_attempts SET state=state WHERE attempt_id='{a['attempt']}';",
                    "same-state no-op refused")
    base.require(rows(c, a) == before, "no-op created a transition")


def damage_head(c, modification):
    """Privileged fault injection only: runtime cannot mutate historical rows."""
    c.admin.ok("ALTER TABLE pipeline_audit.attempt_transitions DISABLE TRIGGER attempt_transitions_append_only;")
    try:
        c.admin.ok(modification)
    finally:
        c.admin.ok("ALTER TABLE pipeline_audit.attempt_transitions ENABLE TRIGGER attempt_transitions_append_only;")


def predecessor(c, kind):
    """The predecessor must exist for this exact Attempt and match its old state."""
    a = c.attempt()
    target = "reserved"
    if kind == "stale":
        c.walk(a, "reserved", "executing", "verifying", "indeterminate", "reconciling", "indeterminate")
        # seq=4 also says indeterminate; it must not replace the damaged seq=6.
        sql = ("UPDATE pipeline_audit.attempt_transitions SET to_state='denied' "
               f"WHERE attempt_id='{a['attempt']}' AND seq=6;")
        target = "reconciling"
    elif kind == "wrong":
        sql = f"UPDATE pipeline_audit.attempt_transitions SET to_state='denied' WHERE attempt_id='{a['attempt']}';"
    else:
        if kind == "foreign":
            c.attempt()  # Its proposed seq=0 must not stand in for a's head.
        sql = f"DELETE FROM pipeline_audit.attempt_transitions WHERE attempt_id='{a['attempt']}';"
    damage_head(c, sql)
    before = projection(c, a), rows(c, a)
    c.writer.expect(c.step(a, target), "23514", "attempt journal predecessor mismatch",
                    kind + " predecessor accepted")
    base.require((projection(c, a), rows(c, a)) == before, "predecessor refusal changed data")


def transaction_rollback(c):
    """Other sessions see neither uncommitted row change nor journal; ROLLBACK removes both."""
    a = c.attempt()
    before = projection(c, a), rows(c, a)
    c.writer.ok("BEGIN;")
    try:
        c.writer.accept(c.step(a, "reserved"), "legal transactional transition refused")
        base.require(c.writer.value("SELECT count(*) FROM pipeline_audit.attempt_transitions "
                                    f"WHERE attempt_id='{a['attempt']}';") == "2", "own transaction lacks journal")
        base.require((projection(c, a), rows(c, a)) == before, "uncommitted history visible to observer")
    finally:
        c.writer.ok("ROLLBACK;")
    base.require((projection(c, a), rows(c, a)) == before, "rollback separated projection and history")


def savepoint(c):
    """ROLLBACK TO removes a suffix; retry reuses the version without a duplicate/gap."""
    a = c.attempt()
    c.writer.ok("BEGIN;")
    try:
        c.writer.accept(c.step(a, "reserved"), "savepoint setup transition refused")
        c.writer.ok("SAVEPOINT before_dispatch;")
        dispatch = c.step(a, "executing", ", dispatch_status='may_have_been_sent', dispatched_at=clock_timestamp()")
        c.writer.accept(dispatch, "first dispatch projection refused")
        c.writer.ok("ROLLBACK TO before_dispatch;")
        base.require(c.writer.value("SELECT count(*) FROM pipeline_audit.attempt_transitions "
                                    f"WHERE attempt_id='{a['attempt']}';") == "2", "savepoint retained rolled-back suffix")
        c.writer.accept(dispatch, "dispatch after savepoint refused")
        c.writer.ok("COMMIT;")
    finally:
        c.writer.ok("ROLLBACK;")
    epoch = c.admin.value(f"SELECT executor_epoch FROM pipeline_core.effect_attempts WHERE attempt_id='{a['attempt']}';")
    base.require(rows(c, a) == [f"0|<null>|proposed|{epoch}", f"1|proposed|reserved|{epoch}",
                               f"2|reserved|executing|{epoch}"], "savepoint broke journal chain")


def multirow_fault(c):
    """A single statement changes A before B's journal fault; both changes roll back."""
    a, b = c.attempt(), c.attempt()
    before = [(projection(c, item), rows(c, item)) for item in [a, b]]
    c.admin.ok("ALTER TABLE pipeline_audit.attempt_transitions ADD CONSTRAINT multirow_test_fault "
               f"CHECK (attempt_id <> '{b['attempt']}' OR to_state <> 'reserved');")
    sql = ("WITH first AS (UPDATE pipeline_core.effect_attempts SET state='reserved', state_version=state_version+1 "
           f"WHERE attempt_id='{a['attempt']}' RETURNING attempt_id), "
           "second AS (UPDATE pipeline_core.effect_attempts SET state='reserved', state_version=state_version+1 "
           f"WHERE attempt_id='{b['attempt']}' AND (SELECT count(*) FROM first)=1 RETURNING attempt_id) "
           "SELECT count(*) FROM second;")
    c.writer.expect(sql, "23514", "multirow_test_fault", "multirow journal failure ignored")
    base.require([(projection(c, item), rows(c, item)) for item in [a, b]] == before,
                 "multirow statement retained a partial projection or history")


def race(c, first_commits):
    """Two actual LOGIN sessions contend on version=0, with a server-observed lock barrier.

    A committed winner makes the waiting CAS affect zero rows. A rolled-back
    holder lets the waiter commit the one transition. Timeouts are setup errors.
    """
    a = c.attempt()
    other = c.connect("opstore_writer")
    for session in [c.writer, other]:
        base.require(session.value("SHOW transaction_isolation;") == "read committed", "unexpected isolation")
    holder_pid, waiter_pid = c.writer.value("SELECT pg_backend_pid();"), other.value("SELECT pg_backend_pid();")
    update = ("UPDATE pipeline_core.effect_attempts SET state='reserved', state_version=state_version+1 "
              f"WHERE attempt_id='{a['attempt']}' AND state='proposed' AND state_version=0 RETURNING state_version;")
    outcome = {}

    def waiting_update():
        try:
            outcome["result"] = other.call(update)
        except Exception as exc:
            outcome["failure"] = exc

    c.writer.ok("BEGIN;")
    other.ok("BEGIN;")
    worker = None
    try:
        base.require(c.writer.accept(update, "first CAS refused") == ["1"], "first CAS changed no row")
        worker = threading.Thread(target=waiting_update, daemon=True)
        worker.start()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if c.admin.value(f"SELECT {holder_pid}=ANY(pg_blocking_pids({waiter_pid}));") == "t":
                c.transcript.append({"barrier": "waiter blocked by holder", "holder_pid": holder_pid,
                                     "waiter_pid": waiter_pid, "first_commits": first_commits})
                break
            if not worker.is_alive():
                raise base.SetupFailure("second CAS completed without the required lock barrier")
            time.sleep(0.01)
        else:
            raise base.SetupFailure("no server-observed row-lock barrier")
        base.require(len(rows(c, a)) == 1, "observer saw uncommitted racing history")
        c.writer.ok("COMMIT;" if first_commits else "ROLLBACK;")
        worker.join(timeout=5)
        if worker.is_alive():
            raise base.SetupFailure("waiter did not complete after holder released its lock")
        if "failure" in outcome:
            raise outcome["failure"]
        state, returned = outcome["result"]
        if state != "00000":
            raise base.SetupFailure("waiting CAS failed for another reason: " + str(outcome))
        base.require(returned == ([] if first_commits else ["1"]), "waiting CAS used a stale version")
        other.ok("COMMIT;")
    finally:
        c.writer.ok("ROLLBACK;")
        if worker is not None:
            worker.join(timeout=5)
        if worker is None or not worker.is_alive():
            other.ok("ROLLBACK;")
    base.require(c.admin.value("SELECT state||'|'||state_version FROM pipeline_core.effect_attempts "
                              f"WHERE attempt_id='{a['attempt']}';") == "reserved|1", "racing projection is wrong")
    epoch = c.admin.value(f"SELECT executor_epoch FROM pipeline_core.effect_attempts WHERE attempt_id='{a['attempt']}';")
    base.require(rows(c, a) == [f"0|<null>|proposed|{epoch}", f"1|proposed|reserved|{epoch}"],
                 "racing CAS created duplicate or missing history")


def independent(c):
    """An open transaction on A does not take B's Attempt lock or journal key."""
    a, b = c.attempt(), c.attempt()
    other = c.connect("opstore_writer")
    c.writer.ok("BEGIN;")
    other.ok("BEGIN;")
    try:
        c.writer.accept(c.step(a, "reserved"), "first independent transition refused")
        other.accept("SELECT attempt_id FROM pipeline_core.effect_attempts "
                     f"WHERE attempt_id='{b['attempt']}' FOR UPDATE NOWAIT;", "unrelated Attempt lock unavailable")
        other.accept(c.step(b, "reserved"), "unrelated Attempt transition refused")
        other.ok("COMMIT;")
        base.require(len(rows(c, a)) == 1 and len(rows(c, b)) == 2, "Attempt histories interfere")
    finally:
        c.writer.ok("ROLLBACK;")
        other.ok("ROLLBACK;")
    base.require(len(rows(c, a)) == 1 and len(rows(c, b)) == 2, "rollback affected another Attempt")


def disconnect(c):
    """Terminating a backend before COMMIT rolls back both; a fresh writer can continue.

    This is a connection/backend failure, not a server crash or a lost COMMIT reply.
    """
    a = c.attempt()
    before = projection(c, a), rows(c, a)
    pid = c.writer.value("SELECT pg_backend_pid();")
    c.writer.ok("BEGIN;")
    c.writer.accept(c.step(a, "reserved"), "pre-disconnect transition refused")
    base.require(c.admin.value(f"SELECT pg_terminate_backend({pid},5000);") == "t", "backend was not terminated")
    c.writer.close()
    base.require((projection(c, a), rows(c, a)) == before, "disconnect retained uncommitted data")
    other = c.connect("opstore_writer")
    other.accept(c.step(a, "reserved"), "transition after disconnect refused")
    base.require(len(rows(c, a)) == 2, "disconnect recovery duplicated or lost history")


def privileges(c):
    """Runtime cannot mutate/truncate history or invoke the definer; owner cannot rewrite rows."""
    a = c.attempt()
    for statement in [f"UPDATE pipeline_audit.attempt_transitions SET reason_code='forged' WHERE attempt_id='{a['attempt']}';",
                      f"DELETE FROM pipeline_audit.attempt_transitions WHERE attempt_id='{a['attempt']}';",
                      "TRUNCATE pipeline_audit.attempt_transitions;"]:
        c.writer.expect(statement, "42501", "permission denied", "runtime changed immutable journal")
    for operation in ["UPDATE pipeline_audit.attempt_transitions SET reason_code='forged'", "DELETE FROM pipeline_audit.attempt_transitions"]:
        c.admin.expect(operation + f" WHERE attempt_id='{a['attempt']}';", "55000", "append-only",
                       "owner rewrote append-only journal")
    c.writer.expect("SELECT pipeline_audit.record_attempt_transition();", "42501", "permission denied",
                    "runtime invoked journal definer directly")
    base.require(c.admin.value("SELECT pg_get_userbyid(proowner)||'|'||prosecdef||'|'||array_to_string(proconfig,',') "
                              "FROM pg_proc WHERE oid='pipeline_audit.record_attempt_transition()'::regprocedure;")
                 == "pipeline_owner|true|search_path=pg_catalog, pg_temp", "journal function trust boundary differs")
    base.require(c.admin.value("SELECT has_table_privilege('pipeline_auditor','pipeline_audit.attempt_transitions','SELECT') "
                              "AND has_table_privilege('pipeline_backup','pipeline_audit.attempt_transitions','SELECT');") == "t",
                 "audit read privilege was lost")


def preflight(c, migration):
    """Installing on a populated 001 database must fail and leave DDL/ACL untouched."""
    p = subprocess.run(c.stand.psql(c.database), input=migration, text=True, capture_output=True, timeout=30)
    c.stand.commands.append({"command": c.stand.psql(c.database), "purpose": "populated-install preflight",
                             "exit_code": p.returncode, "output": p.stdout + p.stderr})
    if p.returncode == 0:
        raise base.OracleFailure("populated install accepted")
    if p.returncode != 3 or "23514" not in p.stderr or "installation requires empty attempts and journal" not in p.stderr:
        raise base.SetupFailure("populated install rejected for another reason: " + p.stderr)
    base.require(c.admin.value("SELECT coalesce(to_regprocedure('pipeline_audit.record_attempt_transition()')::text,'absent');")
                 == "absent", "failed install retained DDL")
    base.require(c.admin.value("SELECT has_table_privilege('pipeline_writer','pipeline_audit.attempt_transitions','INSERT');")
                 == "t", "failed install retained ACL change")


CASES = [
    ("genesis", genesis, "genesis journal missing or incorrect"),
    ("chain", chain, "transition journal does not match projection"),
    ("forged_insert", forged_insert, "runtime forged a journal transition"),
    ("write_fault", write_fault, "projection committed despite failed journal write"),
    ("diagnostics", diagnostics, None),
    ("missing_predecessor", lambda c: predecessor(c, "missing"), None),
    ("wrong_predecessor", lambda c: predecessor(c, "wrong"), None),
    ("foreign_predecessor", lambda c: predecessor(c, "foreign"), None),
    ("stale_predecessor", lambda c: predecessor(c, "stale"), None),
    ("transaction_rollback", transaction_rollback, None),
    ("savepoint", savepoint, None),
    ("multirow_fault", multirow_fault, None),
    ("race_commit", lambda c: race(c, True), None),
    ("race_rollback", lambda c: race(c, False), None),
    ("independent", independent, None),
    ("disconnect", disconnect, None),
    ("privileges", privileges, None),
]
MUTANTS = [
    ("no_genesis", "genesis", "genesis journal missing or incorrect",
     [("    AFTER INSERT OR UPDATE ON pipeline_core.effect_attempts", "    AFTER UPDATE ON pipeline_core.effect_attempts")]),
    ("no_transition", "chain", "transition journal does not match projection",
     [("    AFTER INSERT OR UPDATE ON pipeline_core.effect_attempts", "    AFTER INSERT ON pipeline_core.effect_attempts")]),
    ("wrong_from", "chain", "transition journal does not match projection",
     [("    VALUES (NEW.attempt_id, NEW.state_version, OLD.state, NEW.state,", "    VALUES (NEW.attempt_id, NEW.state_version, NEW.state, NEW.state,")]),
    ("wrong_to", "chain", "transition journal does not match projection",
     [("    VALUES (NEW.attempt_id, NEW.state_version, OLD.state, NEW.state,", "    VALUES (NEW.attempt_id, NEW.state_version, OLD.state, 'proposed',")]),
    ("wrong_sequence", "chain", "transition journal does not match projection",
     [("    VALUES (NEW.attempt_id, NEW.state_version, OLD.state, NEW.state,", "    VALUES (NEW.attempt_id, NEW.state_version + 1, OLD.state, NEW.state,")]),
    ("no_predecessor_check", "missing_predecessor", "missing predecessor accepted",
     [("    IF NOT EXISTS (", "    IF FALSE AND NOT EXISTS (")]),
    ("foreign_predecessor", "foreign_predecessor", "foreign predecessor accepted",
     [("         WHERE previous.attempt_id = NEW.attempt_id", "         WHERE TRUE")]),
    ("wrong_predecessor_state", "wrong_predecessor", "wrong predecessor accepted",
     [("           AND previous.to_state = OLD.state", "           AND TRUE")]),
    ("stale_predecessor_version", "stale_predecessor", "stale predecessor accepted",
     [("           AND previous.seq = OLD.state_version", "           AND TRUE")]),
    ("runtime_insert", "forged_insert", "runtime forged a journal transition",
     [("    FROM PUBLIC, pipeline_writer, pipeline_controller, pipeline_executor, pipeline_witness;",
       "    FROM PUBLIC, pipeline_controller, pipeline_executor, pipeline_witness;")]),
    ("no_definer", "chain", "legal journal transition refused", [("SECURITY DEFINER\n", "SECURITY INVOKER\n")]),
    ("journal_diagnostics", "diagnostics", "diagnostic update refused",
     [("    IF NEW.state IS NOT DISTINCT FROM OLD.state THEN", "    IF FALSE THEN")]),
    ("swallow_write_fault", "write_fault", "projection committed despite failed journal write",
     [("    RETURN NULL;\nEND;\n$$;", "    RETURN NULL;\nEXCEPTION WHEN check_violation THEN\n    RETURN NULL;\nEND;\n$$;")]),
    ("populated_install", "preflight", "populated install accepted",
     [("    IF EXISTS (SELECT 1 FROM pipeline_core.effect_attempts)", "    IF FALSE AND EXISTS (SELECT 1 FROM pipeline_core.effect_attempts)")]),
]


def semantic_failure(record, mutant, diagnostic, transcript):
    """Accept only this mutant's oracle and SQL outcome, never timeout/setup.

    Most mutants commit forbidden SQL or produce wrong rows (00000). Two
    stricter mutants reject an allowed statement; their exact intended refusal
    is named here. A different refusal cannot accidentally become a kill.
    """
    if record["accepted"] or "setup_failure" in record or diagnostic not in record.get("oracle_failure", ""):
        return False
    replies = [entry for entry in transcript if "sqlstate" in entry]
    if not replies:
        return False
    last = replies[-1]
    expected = {
        "no_definer": ("42501", "permission denied for table attempt_transitions"),
        "journal_diagnostics": ("23514", 'violates check constraint "attempt_transitions_check"'),
    }
    state, fragment = expected.get(mutant, ("00000", ""))
    return last["sqlstate"] == state and fragment in last.get("error", "")


def sources():
    """Hash every executable/migration/fixture input; snapshot exact bytes per run."""
    result = base.sources()
    result[str(HERE.relative_to(base.ROOT))] = base.digest(HERE)
    if MIGRATION.exists():
        result[str(MIGRATION.relative_to(base.ROOT))] = base.digest(MIGRATION)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--red-only", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = Stand(out)
    wall, mono = time.time(), time.monotonic()
    result = {"accepted": False, "red_only": args.red_only,
              "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "image": base.IMAGE, "container": stand.name, "sources_before": sources(),
              "red": [], "mutants": [], "green": [], "regression": []}
    for path in result["sources_before"]:
        target = out / "source-snapshots" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((base.ROOT / path).read_bytes())
    try:
        stand.up()
        result["postgres_version"] = stand.version
        result["image_repo_digests"] = stand.image["RepoDigests"]
        stand.database("tpl_base", None)
        for name, fn, diagnostic in CASES:
            if diagnostic is None:
                continue
            record = base.run_case(stand, "tpl_base", name, fn, out / "red" / name)
            record["red"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["red"].append(record)
            print(name + ": " + ("RED (defect shown)" if record["red"] else "NOT RED"), flush=True)
            if not record["red"]:
                raise base.OracleFailure("base did not show the defect: " + name)
        if not args.red_only:
            source = MIGRATION.read_text()
            cases = {name: fn for name, fn, _ in CASES}
            for index, (name, target, diagnostic, edits) in enumerate(MUTANTS):
                changed = source
                for needle, replacement in edits:
                    if changed.count(needle) != 1:
                        raise base.SetupFailure("ambiguous mutant anchor: " + name)
                    changed = changed.replace(needle, replacement)
                directory = out / ("mutant-" + name)
                directory.mkdir()
                (directory / "mutation.diff").write_text("".join(difflib.unified_diff(
                    source.splitlines(True), changed.splitlines(True), fromfile="migration.sql", tofile="mutant.sql")))
                if target == "preflight":
                    template, fn = "tpl_base", lambda c: preflight(c, changed)
                else:
                    template, fn = f"tpl_mutant_{index}", cases[target]
                    stand.database(template, changed)
                record = base.run_case(stand, template, target, fn, directory / "case")
                record.update({"mutant": name, "diagnostic": diagnostic})
                transcript = json.loads((directory / "case/sessions.json").read_text())
                record["killed"] = semantic_failure(record, name, diagnostic, transcript)
                result["mutants"].append(record)
                print(name + ": " + ("RED (expected oracle)" if record["killed"] else "FAIL"), flush=True)
                if not record["killed"]:
                    raise base.OracleFailure("mutant survived or failed for another reason: " + name)

            stand.database("tpl_green", source)
            for name, fn, _ in CASES:
                record = base.run_case(stand, "tpl_green", name, fn, out / "green" / name)
                result["green"].append(record)
                print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
                if not record["accepted"]:
                    raise base.OracleFailure("green scenario failed: " + name)
            record = base.run_case(stand, "tpl_base", "preflight", lambda c: preflight(c, source), out / "green/preflight")
            result["green"].append(record)
            if not record["accepted"]:
                raise base.OracleFailure("populated install preflight failed")

            for name, fn, _ in base.CASES:
                record = base.run_case(stand, "tpl_green", name, fn, out / "regression" / name)
                result["regression"].append(record)
                print("001 " + name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
                if not record["accepted"]:
                    raise base.OracleFailure("001 regression failed: " + name)
            stand.database("regression", source, fixtures=False)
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
