#!/usr/bin/env python3
"""Exercise the isolated SQL gate kernel on a newly created Docker PostgreSQL.

The test operator invokes this runner; it never accepts a database/container
target. Every runtime session uses a separate LOGIN. Fixtures are privileged
synthetic preparation, not Guard verification. SQL failures, missing observed
barriers, suspension and cleanup failures reject the run and preserve evidence.
"""

import argparse
import datetime
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess
import threading
import time
import uuid


ROOT = Path(__file__).resolve().parents[3]
SQL = ROOT / "sql/dispatchgate"
IMAGE = "postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c"
STORE = "00000000-0000-4000-8000-000000000001"


class SetupFailure(RuntimeError):
    """An unavailable/invalid stand is never a semantic mutant kill."""


class OracleFailure(AssertionError):
    """A built SQL variant violated the named scenario's observed oracle."""


def require(condition, message):
    if not condition:
        raise OracleFailure(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, int):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


class Session:
    """One actual LOGIN connection with asynchronous single-statement requests.

    Caller controls BEGIN/COMMIT. End markers carry psql's SQLSTATE, so neither
    stderr text nor a later ROLLBACK can conceal a denied or successful action.
    This client has no SQL or transport retry logic.
    """

    def __init__(self, stand, database, role, transcript):
        self.transcript = transcript
        self.active = None
        self.proc = subprocess.Popen(stand.psql(database, role, stop=False), stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()
        self.role = role
        self.pid = int(self.ok("SELECT pg_backend_pid();")[0])
        require(self.ok("SELECT session_user;") == [role], "session is not the requested LOGIN")

    def read(self):
        for line in self.proc.stdout:
            pending = self.active
            if pending is not None:
                if line.startswith(pending["tag"] + " "):
                    pending["state"] = line.strip().split()[-1]
                    pending["done"].set()
                else:
                    pending["lines"].append(line.rstrip("\n"))
        pending = self.active
        if pending is not None:
            pending["done"].set()

    def start(self, statement):
        if self.active is not None:
            raise SetupFailure("overlapping commands on one SQL session")
        self.active = {"tag": "__GATE_END_" + uuid.uuid4().hex, "done": threading.Event(),
                       "lines": [], "statement": statement, "state": None}
        self.proc.stdin.write(statement + "\n\\echo " + self.active["tag"] + " :SQLSTATE\n")
        self.proc.stdin.flush()

    def finish(self, timeout=20):
        pending = self.active
        if pending is None or not pending["done"].wait(timeout):
            raise SetupFailure("SQL client timeout, not a semantic rejection")
        self.active = None
        if pending["state"] is None:
            raise SetupFailure("psql disconnected before reporting SQLSTATE")
        self.transcript.append({"role": self.role, "pid": self.pid if hasattr(self, "pid") else None,
                                "sql": pending["statement"], "sqlstate": pending["state"],
                                "output": pending["lines"]})
        return pending["state"], pending["lines"]

    def call(self, statement):
        self.start(statement)
        return self.finish()

    def expect(self, statement, state, diagnostic):
        actual, lines = self.call(statement)
        require(actual == state, f"{diagnostic}: expected {state}, got {actual}: {lines}")
        return lines

    def ok(self, statement):
        return self.expect(statement, "00000", "unexpected SQL failure")

    def value(self, statement):
        rows = self.ok(statement)
        require(len(rows) == 1, f"expected one result row: {rows}")
        return json.loads(rows[0])

    def close(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.write("\\q\n")
                self.proc.stdin.flush()
                self.proc.wait(timeout=2)
            except (BrokenPipeError, subprocess.TimeoutExpired):
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=2)
        self.thread.join(timeout=1)


class Stand:
    """Own one fresh isolated container; no ports, host paths or external DBs."""

    def __init__(self, out):
        self.name = "aprime-sql-gate-" + uuid.uuid4().hex[:16]
        self.out = out
        self.created = False
        self.commands = []

    def run(self, command, data=None, timeout=60):
        started = time.monotonic()
        p = subprocess.run(command, input=data, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout)
        self.commands.append({"command": command, "exit_code": p.returncode,
                              "seconds": time.monotonic() - started, "output": p.stdout})
        if p.returncode:
            raise SetupFailure(f"command failed ({p.returncode}): {command}: {p.stdout}")
        return p.stdout

    def psql(self, database, role="postgres", stop=True):
        return ["docker", "exec", "-i", "-e", "PGOPTIONS=-c statement_timeout=15000 -c lock_timeout=10000 -c idle_in_transaction_session_timeout=30000",
                self.name, "psql", "-X", "-qAt", "-v", "VERBOSITY=verbose", "-v",
                "ON_ERROR_STOP=" + ("1" if stop else "0"), "-U", role, "-d", database]

    def script(self, database, script):
        return self.run(self.psql(database), script)

    def up(self):
        self.image = json.loads(self.run(["docker", "image", "inspect", IMAGE]))[0]
        # A CLI failure can lose the reply after Docker created the container.
        # From this point cleanup must resolve the outcome of our unique name.
        self.created = True
        self.run(["docker", "run", "--detach", "--name", self.name, "--network", "none",
                  "--label", "aprime.disposable=dispatch-gate", "-e", "POSTGRES_HOST_AUTH_METHOD=trust", IMAGE])
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            p = subprocess.run(["docker", "exec", self.name, "pg_isready", "-U", "postgres"],
                               capture_output=True, text=True, timeout=5)
            if p.returncode == 0:
                # initdb's temporary server can answer pg_isready before the
                # entrypoint restarts it; require its completed-init log too.
                logs = subprocess.run(["docker", "logs", self.name], capture_output=True, text=True, timeout=5)
                if "PostgreSQL init process complete; ready for start up." in logs.stdout + logs.stderr:
                    break
            time.sleep(0.05)
        else:
            raise SetupFailure("PostgreSQL did not become ready")
        self.version = self.script("postgres", "SELECT version();\n")
        version_num = int(self.script("postgres", "SHOW server_version_num;\n").strip())
        if not 180000 <= version_num < 190000:
            raise SetupFailure("unexpected PostgreSQL major version")
        self.script("postgres", (SQL / "roles.sql").read_text())
        self.script("postgres", """
CREATE ROLE gate_worker_a LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE gate_worker_b LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE gate_platform LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE gate_unmapped LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE gate_outsider LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT aprime_gate_executor TO gate_worker_a, gate_worker_b, gate_unmapped;
GRANT aprime_gate_platform TO gate_platform;
""")

    def database(self, name, source):
        if not re.fullmatch(r"gate_[a-z0-9_]+", name):
            raise SetupFailure("invalid generated database name")
        self.script("postgres", f'CREATE DATABASE "{name}";\n')
        self.script(name, source)
        self.script(name, f"""
INSERT INTO aprime_gate.store_identity VALUES ('{STORE}', 1, 1);
INSERT INTO aprime_gate.principals VALUES
 ('gate_worker_a','executor','worker-a'), ('gate_worker_b','executor','worker-b'),
 ('gate_platform','platform',NULL);
""")

    def down(self):
        if not self.created:
            return True
        logs = subprocess.run(["docker", "logs", self.name], capture_output=True, text=True, timeout=10)
        (self.out / "postgres.txt").write_text(logs.stdout + logs.stderr)
        p = subprocess.run(["docker", "rm", "--force", "--volumes", self.name], capture_output=True, text=True, timeout=30)
        self.commands.append({"command": ["docker", "rm", "--force", "--volumes", self.name],
                              "exit_code": p.returncode, "output": p.stdout + p.stderr})
        check = subprocess.run(["docker", "container", "ls", "--all", "--quiet", "--filter", "name=^/" + self.name + "$"],
                               capture_output=True, text=True, timeout=10)
        return check.returncode == 0 and check.stdout.strip() == ""


class Case:
    """Synthetic immutable work plus real independent LOGIN sessions per oracle."""

    def __init__(self, stand, database, name):
        self.stand, self.database, self.name = stand, database, name
        self.transcript, self.sessions, self.barriers = [], [], []
        self.cluster = str(uuid.uuid5(uuid.NAMESPACE_URL, database + "/" + name))
        self.admin = self.connect("postgres")
        self.seed(self.cluster)

    def connect(self, role):
        s = Session(self.stand, self.database, role, self.transcript)
        self.sessions.append(s)
        return s

    def seed(self, cluster):
        # All enrollment, membership, claims, preparation and reservation are
        # privileged fixture inputs. None of these INSERTs is a runtime API.
        self.stand.script(self.database, f"""
BEGIN;
INSERT INTO aprime_gate.gates(store_uuid,cluster_id,stage,profile_ref,scope_set_version)
 VALUES ('{STORE}','{cluster}','open','P0',2);
INSERT INTO aprime_gate.platform_clusters VALUES ('gate_platform','{STORE}','{cluster}');
""" + "\n".join(f"""
INSERT INTO aprime_gate.scopes VALUES ('{STORE}','{cluster}','domain','placement-{i}','coord-{i}','ns','app-{i}');
INSERT INTO aprime_gate.executor_scopes VALUES ('gate_worker_a','{STORE}','{cluster}','domain','placement-{i}','coord-{i}');
INSERT INTO aprime_gate.executor_scopes VALUES ('gate_worker_b','{STORE}','{cluster}','domain','placement-{i}','coord-{i}');
INSERT INTO aprime_gate.claims VALUES ('{STORE}','{cluster}','domain','placement-{i}','coord-{i}','worker-a',7,clock_timestamp()+interval '1 hour');
INSERT INTO aprime_gate.prepared_attempts VALUES ('{STORE}','{cluster}','attempt-{i}','domain','placement-{i}','coord-{i}',
 'operation-{i}','effect-{i}','worker-a',7,3,5,1,1,'command-{i}','guard-{i}','reservation-{i}',
 '{{"plan":"synthetic-plan-{i}","body":"synthetic-body-{i}","target":"synthetic-target-{i}","route":"synthetic-route-{i}"}}','reserved');
INSERT INTO aprime_gate.reservations VALUES ('{STORE}','{cluster}','reservation-{i}','attempt-{i}',false);
""" for i in [1, 2]) + "COMMIT;\n")

    def marker(self, i=1, **replace):
        values = dict(store=STORE, schema=1, canonical=1, cluster=self.cluster, domain="domain",
                      placement=f"placement-{i}", coordination=f"coord-{i}", attempt=f"attempt-{i}",
                      worker="worker-a", epoch=7, version=1, admission=1, operation=3, effect=5,
                      command=f"command-{i}", guard=f"guard-{i}", reservation=f"reservation-{i}")
        values.update(replace)
        return "SELECT aprime_gate_api.commit_marker(" + ",".join(literal(v) for v in values.values()) + ");"

    def close_sql(self, **replace):
        values = dict(store=STORE, schema=1, canonical=1, cluster=self.cluster,
                      version=1, epoch=1, change="change-1", p0="P0", p1="P1")
        values.update(replace)
        return "SELECT aprime_gate_api.close_for_change(" + ",".join(literal(v) for v in values.values()) + ");"

    def where(self, cluster=None):
        return f"store_uuid='{STORE}' AND cluster_id='{cluster or self.cluster}'"

    def snapshot(self, cluster=None):
        w = self.where(cluster)
        return self.admin.value(f"""SELECT jsonb_build_object(
 'gate',(SELECT to_jsonb(g) FROM aprime_gate.gates g WHERE {w}),
 'markers',(SELECT count(*) FROM aprime_gate.markers WHERE {w}),
 'uses',(SELECT count(*) FROM aprime_gate.use_events WHERE {w}),
 'holds',(SELECT count(*) FROM aprime_gate.holds WHERE {w}),
 'closures',(SELECT count(*) FROM aprime_gate.closures WHERE {w}),
 'held',(SELECT count(*) FROM aprime_gate.reservations WHERE {w} AND held),
 'dispatched',(SELECT count(*) FROM aprime_gate.prepared_attempts WHERE {w} AND dispatch_status='may_have_been_sent'));""")

    def blocked(self, waiter, blocker):
        deadline = time.monotonic() + 6
        last = None
        while time.monotonic() < deadline:
            last = self.admin.value(f"SELECT jsonb_build_object('blockers',pg_blocking_pids({waiter.pid}),'wait',wait_event_type) FROM pg_stat_activity WHERE pid={waiter.pid};")
            if blocker.pid in last["blockers"] and last["wait"] == "Lock":
                self.barriers.append({"waiter": waiter.pid, "blocker": blocker.pid, **last})
                return
            if waiter.active["done"].is_set():
                raise OracleFailure(f"required parent/child wait absent: {last}")
            time.sleep(0.01)
        raise OracleFailure(f"required parent/child wait not observed: {last}")

    def empty(self):
        s = self.snapshot()
        require(all(s[k] == 0 for k in ["markers", "uses", "holds", "held", "dispatched"])
                and s["gate"]["marker_tail"] == s["gate"]["use_ledger_version"] == 0,
                "rejected or rolled-back marker left partial state")

    def dispose(self):
        for s in reversed(self.sessions):
            s.close()


def marker_first(c):
    a, b = c.connect("gate_worker_a"), c.connect("gate_platform")
    a.ok("BEGIN;")
    first = a.value(c.marker())
    require(first["number"] == 1, "first marker number incorrect")
    # Other sessions cannot observe the uncommitted marker/projection/hold.
    c.empty()
    b.ok("BEGIN;")
    b.start(c.close_sql())
    c.blocked(b, a)
    a.ok("COMMIT;")
    state, rows = b.finish()
    require(state == "00000", "close failed after marker commit")
    receipt = json.loads(rows[0])
    b.ok("COMMIT;")
    s = c.snapshot()
    require(receipt["marker_tail"] == 1 and receipt["use_ledger_version"] == 1,
            "closure omitted the committed marker/use checkpoint")
    require(s["markers"] == s["uses"] == s["holds"] == s["held"] == s["dispatched"] == 1,
            "atomic marker/initial journal/hold/projection missing")
    require(s["gate"]["stage"] == "quiescing" and s["gate"]["gate_version"] == 2,
            "close projection incorrect")


def close_first(c):
    a, b = c.connect("gate_platform"), c.connect("gate_worker_a")
    a.ok("BEGIN;")
    a.value(c.close_sql())
    b.ok("BEGIN;")
    b.start(c.marker())
    c.blocked(b, a)
    a.ok("COMMIT;")
    state, rows = b.finish()
    require(state == "PGA01", f"marker committed under closed gate: {state}: {rows}")
    b.ok("ROLLBACK;")
    c.empty()
    require(c.snapshot()["gate"]["stage"] == "quiescing", "closed gate changed on rejection")


def rollback(c):
    a, b = c.connect("gate_worker_a"), c.connect("gate_platform")
    a.ok("BEGIN;")
    a.value(c.marker())
    b.ok("BEGIN;")
    b.start(c.close_sql())
    c.blocked(b, a)
    a.ok("ROLLBACK;")
    state, rows = b.finish()
    require(state == "00000" and json.loads(rows[0])["marker_tail"] == 0,
            "rollback consumed a marker number or closure included uncommitted work")
    b.ok("COMMIT;")
    c.empty()


def hold_fault(c):
    a = c.connect("gate_worker_a")
    c.admin.ok(f"ALTER TABLE aprime_gate.holds ADD CONSTRAINT fault_{c.name} CHECK (cluster_id <> '{c.cluster}') NOT VALID;")
    a.expect(c.marker(), "23514", "injected hold fault was not exercised")
    c.empty()


def roles(c):
    a, platform, outsider, unmapped = [c.connect(n) for n in
        ["gate_worker_a", "gate_platform", "gate_outsider", "gate_unmapped"]]
    before = c.snapshot()
    a.expect("UPDATE aprime_gate.gates SET marker_tail=marker_tail;", "42501", "runtime direct DML allowed")
    for statement in ["TRUNCATE aprime_gate.markers;", "DELETE FROM aprime_gate.use_events;",
                      "UPDATE aprime_gate.closures SET actor='gate_worker_a';",
                      "CREATE TABLE public.gate_bypass(x int);", "SET ROLE aprime_gate_owner;",
                      "SET SESSION AUTHORIZATION gate_platform;"]:
        a.expect(statement, "42501", "runtime escaped privilege boundary")
    a.expect(c.close_sql(), "42501", "executor can close")
    platform.expect(c.marker(), "42501", "platform can dispatch")
    outsider.expect(c.marker(), "42501", "PUBLIC can execute marker")
    unmapped.expect(c.marker(), "PGA03", "group membership replaced principal enrollment")
    a.expect(c.marker(2, coordination="coord-1"), "PGA03", "cross-scope key accepted")
    require(c.snapshot() == before, "denied authority changed store state")


def forged_worker(c):
    a = c.connect("gate_worker_a")
    c.admin.ok(f"UPDATE aprime_gate.claims SET worker_id='worker-b',epoch=8 WHERE {c.where()};")
    c.admin.ok(f"UPDATE aprime_gate.prepared_attempts SET worker_id='worker-b',claim_epoch=8 WHERE {c.where()};")
    a.ok("SET aprime_gate.worker_id='worker-b';")
    a.expect(c.marker(worker="worker-b", epoch=8), "PGA03", "caller impersonated another worker")
    c.empty()


def stale_inputs(c):
    a, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    for replace in [dict(schema=2), dict(canonical=2), dict(store=str(uuid.uuid4())),
                    dict(cluster=str(uuid.uuid4())), dict(version=2), dict(admission=2),
                    dict(epoch=8), dict(operation=4), dict(effect=6), dict(command="changed"),
                    dict(guard="changed"), dict(reservation="changed"), dict(guard=None)]:
        a.expect(c.marker(**replace), "PGA01", "stale immutable input accepted")
    platform.expect(c.close_sql(p0="wrong-profile"), "PGA01", "wrong P0 accepted")
    platform.expect(c.close_sql(change=None), "PGA01", "null change accepted")
    c.empty()


def historical_replay(c):
    a, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = a.value(c.marker())
    close = platform.value(c.close_sql())
    before = c.snapshot()
    require(a.value(c.marker()) == marker, "marker replay changed receipt")
    require(platform.value(c.close_sql()) == close, "close replay changed receipt")
    platform.expect(c.close_sql(p1="P2"), "PGA01", "close payload mismatch accepted")
    platform.expect(c.close_sql(change="change-2", version=2), "PGA01", "second change overwrote active close")
    a.expect(c.marker(command="new-command"), "PGA01", "marker payload mismatch accepted")
    require(c.snapshot() == before, "historical replay changed durable state")


def fresh_lease(c):
    blocker, worker = c.connect("postgres"), c.connect("gate_worker_a")
    blocker.ok("BEGIN;")
    blocker.ok(f"SELECT 1 FROM aprime_gate.gates WHERE {c.where()} FOR UPDATE;")
    worker.ok("BEGIN;")
    tx_start = worker.ok("SELECT transaction_timestamp()::text;")[0]
    blocker.ok(f"UPDATE aprime_gate.claims SET lease_until={literal(tx_start)}::timestamptz+interval '1 microsecond' WHERE {c.where()};")
    require(blocker.ok(f"SELECT bool_and(lease_until < clock_timestamp()) FROM aprime_gate.claims WHERE {c.where()};") == ["t"],
            "expired lease fixture not exercised")
    worker.start(c.marker())
    c.blocked(worker, blocker)
    blocker.ok("COMMIT;")
    state, rows = worker.finish()
    require(state == "PGA01", f"transaction-start clock accepted expired lease: {state}: {rows}")
    worker.ok("ROLLBACK;")
    c.empty()


def lock_order(c):
    holder, marker, close = c.connect("postgres"), c.connect("gate_worker_a"), c.connect("gate_platform")
    holder.ok("BEGIN;")
    holder.ok(f"SELECT 1 FROM aprime_gate.claims WHERE {c.where()} AND placement_id='placement-1' FOR UPDATE;")
    marker.ok("BEGIN;")
    marker.start(c.marker())
    c.blocked(marker, holder)
    close.ok("BEGIN;")
    close.start(c.close_sql())
    c.blocked(close, marker)
    holder.ok("ROLLBACK;")
    state, _ = marker.finish()
    require(state == "00000", "marker failed after claim lock released")
    marker.ok("COMMIT;")
    state, rows = close.finish()
    require(state == "00000" and json.loads(rows[0])["marker_tail"] == 1,
            "parent-before-claim barrier failed")
    close.ok("COMMIT;")


def cancel(c):
    holder, worker = c.connect("postgres"), c.connect("gate_worker_a")
    holder.ok("BEGIN;")
    holder.ok(f"SELECT 1 FROM aprime_gate.gates WHERE {c.where()} FOR UPDATE;")
    worker.ok("BEGIN;")
    worker.start(c.marker())
    c.blocked(worker, holder)
    require(c.admin.ok(f"SELECT pg_cancel_backend({worker.pid});") == ["t"], "cancellation not sent")
    state, _ = worker.finish()
    require(state == "57014", "cancelled request did not report query_canceled")
    worker.ok("ROLLBACK;")
    holder.ok("ROLLBACK;")
    c.empty()


def isolation(c):
    other = str(uuid.uuid5(uuid.NAMESPACE_URL, c.cluster + "/other"))
    c.seed(other)
    a, b = c.connect("gate_worker_a"), c.connect("gate_worker_a")
    a.ok("BEGIN;")
    a.value(c.marker())
    b.start(c.marker(cluster=other))
    state, _ = b.finish(timeout=5)
    require(state == "00000", "independent cluster blocked or denied")
    require(c.snapshot(other)["markers"] == 1, "independent cluster did not commit")
    c.empty()
    a.ok("ROLLBACK;")


def transaction_profile(c):
    a = c.connect("gate_worker_a")
    for setting in ["SET synchronous_commit=off;", "SET default_transaction_isolation='repeatable read';"]:
        a.ok(setting)
        a.expect(c.marker(), "PGA01", "unsupported transaction profile accepted")
        a.ok("RESET ALL;")
    c.empty()


def shared_cluster_scopes(c):
    a, b, platform = c.connect("gate_worker_a"), c.connect("gate_worker_a"), c.connect("gate_platform")
    a.ok("BEGIN;")
    a.value(c.marker(1))
    b.ok("BEGIN;")
    b.start(c.marker(2))
    c.blocked(b, a)
    a.ok("COMMIT;")
    state, rows = b.finish()
    require(state == "00000" and json.loads(rows[0])["number"] == 2,
            "two scopes did not share the parent numbering barrier")
    b.ok("COMMIT;")
    receipt = platform.value(c.close_sql())
    s = c.snapshot()
    require(receipt["marker_tail"] == receipt["use_ledger_version"] == 2
            and s["markers"] == s["uses"] == s["holds"] == s["held"] == 2,
            "cluster closure omitted a scope's committed marker")


def disconnect_before_commit(c):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    worker.ok("BEGIN;")
    worker.value(c.marker())
    platform.ok("BEGIN;")
    platform.start(c.close_sql())
    c.blocked(platform, worker)
    c.empty()
    require(c.admin.ok(f"SELECT pg_terminate_backend({worker.pid});") == ["t"],
            "backend termination not exercised")
    state, rows = platform.finish()
    require(state == "00000" and json.loads(rows[0])["marker_tail"] == 0,
            "uncommitted marker survived backend termination")
    platform.ok("COMMIT;")
    c.empty()


def history_guard(c):
    a = c.connect("gate_worker_a")
    a.value(c.marker())
    for table in ["markers", "use_events", "holds", "closures"]:
        c.admin.expect(f"DELETE FROM aprime_gate.{table} WHERE {c.where()};", "PGA02", "append-only history accepted deletion")
    c.admin.expect(f"UPDATE aprime_gate.markers SET number=number WHERE {c.where()};",
                   "PGA02", "append-only history accepted update")
    c.admin.expect("TRUNCATE aprime_gate.closures;", "PGA02", "append-only history accepted truncate")
    before = c.snapshot()
    a.ok("CREATE TEMP TABLE gates(stage text,gate_version bigint);")
    a.ok("INSERT INTO gates VALUES ('open',1);")
    a.ok("SET search_path=pg_temp,public;")
    platform = c.connect("gate_platform")
    platform.value(c.close_sql())
    a.expect(c.marker(2), "PGA01", "temporary schema shadowed protected gate")
    after = c.snapshot()
    require(after["markers"] == before["markers"] and after["holds"] == before["holds"], "history/shadowing changed marker state")


def reconnect(c):
    platform = c.connect("gate_platform")
    receipt = platform.value(c.close_sql())
    platform.close()
    again = c.connect("gate_platform")
    require(again.value(c.close_sql()) == receipt and c.snapshot()["closures"] == 1,
            "confirmed closure lost across client reconnect")


CASES = [("sql01_marker_first", marker_first), ("sql02_close_first", close_first),
         ("rollback_marker", rollback), ("atomic_hold_fault", hold_fault), ("sql06_roles", roles),
         ("sql06_forged_worker", forged_worker), ("immutable_inputs", stale_inputs),
         ("historical_replay", historical_replay), ("fresh_lease_after_wait", fresh_lease),
         ("sql07_parent_before_claim", lock_order), ("sql07_cancel", cancel),
         ("independent_cluster", isolation), ("transaction_profile", transaction_profile),
         ("shared_cluster_scopes", shared_cluster_scopes), ("disconnect_before_commit", disconnect_before_commit),
         ("history_and_search_path", history_guard), ("confirmed_close_reconnect", reconnect)]

MUTANTS = [
    ("marker_no_parent_read_lock", "sql02_close_first", "marker committed under closed gate", [
        ("-- Marker parent lock precedes every claim/preparation/reservation lock.\n    SELECT * INTO g FROM aprime_gate.gates\n      WHERE store_uuid = p_store AND cluster_id = p_cluster FOR UPDATE;",
         "-- Mutant: detached read before the UPDATE waits.\n    SELECT * INTO g FROM aprime_gate.gates\n      WHERE store_uuid = p_store AND cluster_id = p_cluster;")]),
    ("close_omits_cutoff", "sql01_marker_first", "closure omitted the committed marker/use checkpoint", [
        ("'marker_tail', g.marker_tail,", "'marker_tail', 0,")]),
    ("marker_ignores_closed_generation", "sql02_close_first", "marker committed under closed gate", [
        ("IF g.stage <> 'open' OR g.gate_version IS DISTINCT FROM p_gate_version\n       OR g.admission_epoch IS DISTINCT FROM p_admission_epoch OR g.incident_ref IS NOT NULL THEN", "IF false THEN")]),
    ("dto_worker_is_identity", "sql06_forged_worker", "caller impersonated another worker", [
        ("OR p_worker IS DISTINCT FROM authenticated_worker OR NOT EXISTS", "OR false OR NOT EXISTS")]),
    ("lease_uses_transaction_start", "fresh_lease_after_wait", "transaction-start clock accepted expired lease", [
        ("c.lease_until <= clock_timestamp()", "c.lease_until <= transaction_timestamp()")]),
    ("runtime_direct_dml", "sql06_roles", "runtime direct DML allowed", [
        ("COMMIT;", "GRANT USAGE ON SCHEMA aprime_gate TO aprime_gate_executor;\nGRANT SELECT,UPDATE ON aprime_gate.gates TO aprime_gate_executor;\nCOMMIT;")]),
    ("omit_initial_use_journal", "sql01_marker_first", "atomic marker/initial journal/hold/projection missing", [
        ("INSERT INTO aprime_gate.use_events VALUES (p_store, p_cluster, marker_id, g.use_ledger_version + 1, 'unused');", "PERFORM 1;")]),
]


def run_case(stand, database, name, fn, directory):
    directory.mkdir(parents=True)
    case = None
    started = time.monotonic()
    result = {"name": name, "accepted": False}
    try:
        case = Case(stand, database, name)
        fn(case)
        result["accepted"] = True
    except OracleFailure as exc:
        result["oracle_failure"] = str(exc)
    finally:
        if case:
            case.dispose()
            result["observed_lock_barriers"] = case.barriers
            (directory / "sessions.json").write_text(json.dumps(case.transcript, indent=2) + "\n")
        result["seconds"] = time.monotonic() - started
        (directory / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def sources():
    return {str(p.relative_to(ROOT)): digest(p) for p in [SQL / "roles.sql", SQL / "001_gate.sql", Path(__file__).resolve()]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = Stand(out)
    wall, mono = time.time(), time.monotonic()
    result = {"accepted": False, "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "image": IMAGE, "container": stand.name, "sources_before": sources(),
              "mutants": [], "baselines": []}
    source = (SQL / "001_gate.sql").read_text()
    try:
        stand.up()
        result["postgres_version"] = stand.version
        result["image_id"] = stand.image["Id"]
        result["image_repo_digests"] = stand.image["RepoDigests"]
        (out / "roles.sql").write_text((SQL / "roles.sql").read_text())
        (out / "001_gate.sql").write_text(source)
        # RED on exact weakened SQL first, then GREEN on the unchanged kernel.
        # A setup/migration error is never counted as an oracle failure.
        for index, (name, target, diagnostic, edits) in enumerate(MUTANTS):
            changed = source
            for needle, replacement in edits:
                if changed.count(needle) != 1:
                    raise SetupFailure("ambiguous mutant anchor: " + name)
                changed = changed.replace(needle, replacement)
            directory = out / ("mutant-" + name)
            directory.mkdir()
            (directory / "001_gate.sql").write_text(changed)
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile="baseline.sql", tofile="mutant.sql")))
            database = "gate_mutant_" + str(index)
            stand.database(database, changed)
            record = run_case(stand, database, target, dict(CASES)[target], directory / "case")
            record.update({"mutant": name, "diagnostic": diagnostic, "built": True})
            record["killed"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["mutants"].append(record)
            print(name + ": " + ("RED (expected oracle)" if record["killed"] else "FAIL"), flush=True)
            if not record["killed"]:
                raise OracleFailure("mutant survived or failed for wrong reason: " + name)
        stand.database("gate_baseline", source)
        for name, fn in CASES:
            record = run_case(stand, "gate_baseline", name, fn, out / "baseline" / name)
            result["baselines"].append(record)
            print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
            if not record["accepted"]:
                raise OracleFailure("baseline failed: " + name)
        result["accepted"] = True
    except Exception as exc:
        result["failure_type"] = type(exc).__name__
        result["failure"] = str(exc)
    finally:
        try:
            result["cleanup"] = stand.down()
        except Exception as exc:
            result["cleanup"] = False
            result["cleanup_error"] = str(exc)
        result["sources_after"] = sources()
        result["sources_unchanged"] = result["sources_before"] == result["sources_after"]
        result["wall_seconds"] = time.time() - wall
        result["monotonic_seconds"] = time.monotonic() - mono
        result["host_suspended"] = abs(result["wall_seconds"] - result["monotonic_seconds"]) > 60
        result["accepted"] = bool(result["accepted"] and result["cleanup"] and result["sources_unchanged"] and not result["host_suspended"])
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (out / "run.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["accepted"]:
        print(json.dumps({k: result.get(k) for k in ["failure_type", "failure", "cleanup", "host_suspended"]}), flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()
