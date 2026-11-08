#!/usr/bin/env python3
"""Probe consistent and fresh reads on one disposable pinned PostgreSQL.

The operator supplies a NEW output directory, never a DB/container endpoint.
Reuse the established stand/psql transport only, without historical migrations.
Three weakened read profiles must violate their named semantic oracle; seven
positive cases must pass. SQL/setup/timeouts never demonstrate the property.
Advisory locks are fixture barriers checked through pg_blocking_pids, not A'
gate locks. This tests MVCC, not a Go adapter, authentication protocol or C5.
"""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import threading
import time


ROOT = Path(__file__).resolve().parents[3]
TRANSPORT = ROOT / "conformance/operationstore/postgresql/check.py"
spec = importlib.util.spec_from_file_location("snapshot_stand", TRANSPORT)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
FIXTURE = Path(__file__).with_name("fixture.sql")
BEFORE, AFTER = "1|1|0", "2|2|2"
CONSISTENCY, FRESHNESS = "consistent snapshot required", "fresh current claim required"


def sources():
    paths = [Path(__file__).resolve(), TRANSPORT, FIXTURE]
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


class Probe:
    """Fresh template clone and actual LOGINs; inspection uses a separate admin.

    Operator-only barriers deliberately block a read without locking data rows.
    Every session closes even when an oracle fails; the stand owns the DB.
    """

    def __init__(self, stand, number):
        self.stand, self.number = stand, number
        self.database = "a_prime_test_read_snapshot_" + str(number)
        self.transcript, self.sessions, self.observations = [], [], []
        stand.script("postgres", f"CREATE DATABASE {self.database} TEMPLATE a_prime_test_read_snapshot_template;")
        self.admin = self.connect("postgres")
        self.writer = self.connect("snapshot_writer")
        self.reader = self.connect("snapshot_reader")
        self.observer = self.connect("postgres")

    def connect(self, role):
        session = base.Session(self.stand, self.database, role, self.transcript)
        self.sessions.append(session)
        return session

    def close(self):
        for session in reversed(self.sessions):
            session.close()

    def finalize(self):
        """One privileged-by-fixture writer transaction updates three toy facts."""
        self.writer.ok("BEGIN; UPDATE read_probe.work SET revision=2,state='completed' WHERE id=1; "
                       "INSERT INTO read_probe.history VALUES(1,2,'completed'); "
                       "INSERT INTO read_probe.completion VALUES(1,2,'completed'); COMMIT;")
        base.require(self.triple(self.admin) == AFTER, "fixture writer did not commit all toy facts")

    def triple(self, session):
        return session.value("SELECT w.revision::text||'|'||(SELECT count(*) FROM read_probe.history WHERE work_id=w.id)::text"
                             "||'|'||coalesce((SELECT revision FROM read_probe.completion WHERE work_id=w.id),0)::text "
                             "FROM read_probe.work w WHERE w.id=1;")

    def consistent(self, actual):
        self.observations.append({"triple": actual})
        base.require(actual in (BEFORE, AFTER), CONSISTENCY + ": " + actual)

    def fresh_after(self):
        self.reader.ok("COMMIT; BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;")
        base.require(self.triple(self.reader) == AFTER, "fresh read hid committed complete metadata")
        self.reader.ok("COMMIT;")


def sequential(c, isolation):
    c.reader.ok("BEGIN ISOLATION LEVEL " + isolation + " READ ONLY;")
    projection = c.reader.value("SELECT revision FROM read_probe.work WHERE id=1;")
    c.finalize()
    history = c.reader.value("SELECT count(*) FROM read_probe.history WHERE work_id=1;")
    completion = c.reader.value("SELECT coalesce(max(revision),0) FROM read_probe.completion WHERE work_id=1;")
    c.consistent("|".join([projection, history, completion]))
    c.fresh_after()


def blocked_read(c, isolation, function):
    """Reach a server-confirmed barrier before committing the concurrent writer."""
    holder = c.admin.value("SELECT pg_backend_pid();")
    reader = c.reader.value("SELECT pg_backend_pid();")
    c.admin.ok(f"SELECT pg_advisory_lock(73109,{c.number});")
    locked, worker, outcome = True, None, {}
    try:
        c.reader.ok("BEGIN ISOLATION LEVEL " + isolation + " READ ONLY;")
        if function == "flat":
            sql = ("WITH first AS MATERIALIZED (SELECT revision FROM read_probe.work WHERE id=1), "
                   f"paused AS MATERIALIZED (SELECT pg_advisory_xact_lock(73109,{c.number}) FROM first) "
                   "SELECT (SELECT revision FROM first)::text||'|'||"
                   "(SELECT count(*) FROM read_probe.history WHERE work_id=1)::text||'|'||"
                   "coalesce((SELECT revision FROM read_probe.completion WHERE work_id=1),0)::text FROM paused;")
        else:
            sql = f"SELECT read_probe.load_{function}({c.number});"

        def invoke():
            try:
                outcome["result"] = c.reader.call(sql)
            except Exception as exc:
                outcome["failure"] = str(exc)

        worker = threading.Thread(target=invoke, daemon=True)
        worker.start()
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if c.observer.value(f"SELECT {holder}=ANY(pg_blocking_pids({reader}));") == "t":
                c.observations.append({"barrier": "server_confirmed", "holder_pid": int(holder), "reader_pid": int(reader)})
                break
            if not worker.is_alive():
                raise base.SetupFailure("reader completed before server barrier: " + str(outcome))
            time.sleep(0.01)
        else:
            raise base.SetupFailure("server barrier not reached")
        c.finalize()
        base.require(c.admin.value(f"SELECT pg_advisory_unlock(73109,{c.number});") == "t", "fixture barrier unlock failed")
        locked = False
        worker.join(timeout=8)
        if worker.is_alive() or "failure" in outcome or "result" not in outcome:
            raise base.SetupFailure("read did not complete after barrier: " + str(outcome))
        state, rows = outcome["result"]
        if state != "00000" or len(rows) != 1:
            raise base.SetupFailure("wrong SQL result after barrier: " + str(outcome))
        c.consistent(rows[0])
        c.fresh_after()
    finally:
        if locked:
            c.admin.ok(f"SELECT pg_advisory_unlock(73109,{c.number});")
        if worker:
            worker.join(timeout=5)


def claim_read(c, isolation, reopen):
    """A fresh claim assertion cannot be based on an earlier RR transaction."""
    sql = "SELECT holder||'|'||epoch::text FROM read_probe.claim WHERE work_id=1;"
    c.reader.ok("BEGIN ISOLATION LEVEL " + isolation + " READ ONLY;")
    base.require(c.reader.value(sql) == "old-worker|7", "initial fixture claim missing")
    c.writer.ok("UPDATE read_probe.claim SET holder='new-worker',epoch=8 WHERE work_id=1;")
    base.require(c.admin.value(sql) == "new-worker|8", "replacement claim did not commit")
    if reopen:
        c.reader.ok("COMMIT; BEGIN ISOLATION LEVEL " + isolation + " READ ONLY;")
    actual = c.reader.value(sql)
    c.observations.append({"claim": actual, "reopened_transaction": reopen})
    base.require(actual == "new-worker|8", FRESHNESS + ": " + actual)
    c.reader.ok("COMMIT;")


def reader_grants(c):
    """The probe reader has actual SELECT/EXECUTE but no fixture write privilege."""
    before = c.triple(c.admin)
    c.reader.expect("UPDATE read_probe.work SET revision=99 WHERE id=1;", "42501", "permission denied", "reader changed fixture data")
    base.require(c.triple(c.admin) == before, "refused reader DML changed facts")


CASES = [
    ("rc_split_hybrid", lambda c: sequential(c, "READ COMMITTED"), CONSISTENCY),
    ("rc_volatile_hybrid", lambda c: blocked_read(c, "READ COMMITTED", "volatile"), CONSISTENCY),
    ("rr_reused_claim_stale", lambda c: claim_read(c, "REPEATABLE READ", False), FRESHNESS),
    ("rr_split_consistent", lambda c: sequential(c, "REPEATABLE READ"), None),
    ("rr_volatile_consistent", lambda c: blocked_read(c, "REPEATABLE READ", "volatile"), None),
    ("rc_stable_consistent", lambda c: blocked_read(c, "READ COMMITTED", "stable"), None),
    ("rc_flat_consistent", lambda c: blocked_read(c, "READ COMMITTED", "flat"), None),
    ("rr_reopened_claim_current", lambda c: claim_read(c, "REPEATABLE READ", True), None),
    ("rc_next_statement_claim_current", lambda c: claim_read(c, "READ COMMITTED", False), None),
    ("reader_has_no_dml", reader_grants, None),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = base.Stand(out)
    initial = sources()
    report = {"accepted": False, "base": "4c829cb", "sources_before": initial, "image": base.IMAGE, "cases": []}
    started_wall, started_mono = time.time(), time.monotonic()
    try:
        stand.up()
        report["postgres_version"], report["image_id"] = stand.version, stand.image["Id"]
        stand.script("postgres", "CREATE DATABASE a_prime_test_read_snapshot_template;")
        stand.script("a_prime_test_read_snapshot_template", FIXTURE.read_text())
        for number, (name, call, expected) in enumerate(CASES, 1):
            c = Probe(stand, number)
            result = {"name": name, "expected_oracle_failure": expected, "accepted": False}
            try:
                try:
                    call(c)
                except base.OracleFailure as exc:
                    result["oracle_failure"] = str(exc)
                    if expected is None or not str(exc).startswith(expected + ":"):
                        raise
                else:
                    if expected is not None:
                        raise base.OracleFailure("weakened profile survived: " + name)
                result["accepted"] = True
            finally:
                c.close()
                result["observations"] = c.observations
                (out / (name + ".json")).write_text(json.dumps(c.transcript, indent=2) + "\n")
                report["cases"].append(result)
            print(name + (": expected RED" if expected else ": GREEN"), flush=True)
        report["accepted"] = True
    except Exception as exc:
        report["failure"] = str(exc)
    finally:
        report["cleanup"] = stand.down()
        report["commands"] = stand.commands
        report["sources_after"] = sources()
        report["sources_unchanged"] = report["sources_after"] == initial
        report["wall_seconds"], report["monotonic_seconds"] = time.time() - started_wall, time.monotonic() - started_mono
        report["host_suspended"] = abs(report["wall_seconds"] - report["monotonic_seconds"]) > 60
        report["accepted"] = report["accepted"] and report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(0 if report["accepted"] else 1)


if __name__ == "__main__":
    main()
