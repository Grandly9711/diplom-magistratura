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
import time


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
    """Creating an Attempt must atomically create exactly one proposed genesis."""
    a = c.attempt()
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


CASES = [
    ("genesis", genesis, "genesis journal missing or incorrect"),
    ("chain", chain, "transition journal does not match projection"),
    ("forged_insert", forged_insert, "runtime forged a journal transition"),
    ("write_fault", write_fault, "projection committed despite failed journal write"),
]
MUTANTS = []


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
            raise NotImplementedError("GREEN/mutants follow the recorded RED reproduction")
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
