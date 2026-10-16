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
        return ["docker", "exec", "-i", "-e", "PGOPTIONS=-c statement_timeout=15000",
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
CREATE ROLE gate_platform_other LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE gate_unmapped LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE gate_outsider LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT aprime_gate_executor TO gate_worker_a, gate_worker_b, gate_unmapped;
GRANT aprime_gate_platform TO gate_platform, gate_platform_other;
ALTER ROLE gate_worker_a SET idle_in_transaction_session_timeout='5s';
ALTER ROLE gate_worker_b SET idle_in_transaction_session_timeout='5s';
ALTER ROLE gate_unmapped SET idle_in_transaction_session_timeout='5s';
ALTER ROLE gate_platform SET lock_timeout='2s';
ALTER ROLE gate_platform_other SET lock_timeout='2s';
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
 ('gate_platform','platform',NULL), ('gate_platform_other','platform',NULL);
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
        self.observations = []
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
INSERT INTO aprime_gate.gates(store_uuid,cluster_id,stage,profile_ref,scope_set_version,qualification_ref)
 VALUES ('{STORE}','{cluster}','open','P0',2,'synthetic-qualified-P0');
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


def deferred_marker_profile(c):
    a = c.connect("gate_worker_a")
    a.ok("BEGIN;")
    a.value(c.marker())
    a.ok("SET LOCAL synchronous_commit=off;")
    a.expect("COMMIT;", "PGA01", "post-call marker commit profile escaped deferred guard")
    c.empty()


def deferred_close_profile(c):
    a = c.connect("gate_platform")
    a.ok("BEGIN;")
    a.value(c.close_sql())
    a.ok("SET LOCAL synchronous_commit=off;")
    a.expect("COMMIT;", "PGA01", "post-call closure commit profile escaped deferred guard")
    s = c.snapshot()
    require(s["gate"]["stage"] == "open" and s["closures"] == 0, "failed close COMMIT left a closure")


def early_constraint_is_not_fencing(c):
    a = c.connect("gate_worker_a")
    a.ok("BEGIN;")
    a.ok("SET CONSTRAINTS ALL IMMEDIATE;")
    a.value(c.marker())
    a.ok("SET LOCAL synchronous_commit=off;")
    a.ok("COMMIT;")
    require(c.snapshot()["markers"] == 1,
            "expected early-trigger bypass witness was not reached; reassess adapter boundary")
    c.observations.append({"event": "deferred_guard_bypass", "commit_sqlstate": "00000",
                           "synchronous_commit_before_commit": "off", "markers": 1})


def close_timeout_and_idle_executor(c):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    require(worker.ok("SHOW idle_in_transaction_session_timeout;") == ["5s"],
            "executor LOGIN idle timeout was not provisioned")
    require(platform.ok("SHOW lock_timeout;") == ["2s"], "platform LOGIN lock timeout was not provisioned")
    # Even a caller-side disabled lock timeout cannot remove the function limit.
    platform.ok("SET lock_timeout=0;")
    worker.ok("BEGIN;")
    worker.value(c.marker())
    started = time.monotonic()
    platform.start(c.close_sql())
    c.blocked(platform, worker)
    state, rows = platform.finish()
    require(state == "55P03", f"close ignored its bounded lock wait: {state}: {rows}")
    elapsed_close = time.monotonic() - started
    c.empty()
    require(c.snapshot()["gate"]["stage"] == "open", "close timeout was mistaken for committed closure")
    deadline = time.monotonic() + 7
    while c.admin.value(f"SELECT to_jsonb(EXISTS (SELECT 1 FROM pg_stat_activity WHERE pid={worker.pid}));"):
        if time.monotonic() >= deadline:
            raise OracleFailure("executor LOGIN idle timeout did not terminate the stalled transaction")
        time.sleep(0.02)
    c.empty()
    receipt = platform.value(c.close_sql())
    require(receipt["marker_tail"] == 0 and c.snapshot()["closures"] == 1,
            "explicit close retry after idle termination did not capture rollback")
    c.observations.append({"event": "idle_executor_terminated", "pid": worker.pid,
                           "close_sqlstate": state, "close_wait_seconds": elapsed_close,
                           "until_termination_seconds": time.monotonic() - started,
                           "executor_idle_timeout": "5s", "close_lock_timeout": "2s"})


def reconnect(c):
    platform = c.connect("gate_platform")
    receipt = platform.value(c.close_sql())
    platform.close()
    again = c.connect("gate_platform")
    require(again.value(c.close_sql()) == receipt and c.snapshot()["closures"] == 1,
            "confirmed closure lost across client reconnect")


def gate_call(c, name, *values):
    return "SELECT aprime_gate_api." + name + "(" + ",".join(literal(v) for v in (STORE, 1, 1, c.cluster, *values)) + ");"


def consume_sql(c, marker, invocation="invocation-1"):
    return gate_call(c, "consume_dispatch_use", marker["marker_id"], invocation)


def refusal_sql(c, marker):
    return gate_call(c, "refuse_unused_dispatch", marker["marker_id"])


def roster_sql(c, **replace):
    values = dict(request="roster-1", expected=1, generation=1,
                  roster=json.dumps([{"endpoint": "fixture://route-2", "tls": "synthetic-spki"}]),
                  basis="synthetic-platform-same-instances-no-restart")
    values.update(replace)
    return gate_call(c, "change_roster", *values.values())


def generation_sql(c, **replace):
    values = dict(request="generation-2", expected=1, new=2, basis="synthetic-platform-announced-restore")
    values.update(replace)
    return gate_call(c, "announce_generation", *values.values())


def use_records(c):
    w = c.where()
    return c.admin.value(f"""SELECT jsonb_build_object(
 'events',(SELECT coalesce(jsonb_agg(to_jsonb(u) ORDER BY ledger_version),'[]') FROM aprime_gate.use_events u WHERE {w}),
 'markers',(SELECT coalesce(jsonb_agg(to_jsonb(m) ORDER BY number),'[]') FROM aprime_gate.markers m WHERE {w}),
 'unknown',(SELECT coalesce(jsonb_agg(to_jsonb(u) ORDER BY request_id,marker_id),'[]') FROM aprime_gate.unknown_outcomes u WHERE {w}),
 'recheck',(SELECT count(*) FROM aprime_gate.scopes WHERE {w} AND needs_recheck),
 'cluster_events',(SELECT coalesce(jsonb_agg(to_jsonb(e) ORDER BY request_id),'[]') FROM aprime_gate.cluster_events e WHERE {w}));""")


def latest_state(records, marker):
    return next(e["state"] for e in reversed(records["events"]) if e["marker_id"] == marker["marker_id"])


def roster_first(c):
    """RG-T13: committed roster invalidation wins against a waiting consume."""
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    platform.ok("BEGIN;")
    receipt = platform.value(roster_sql(c))
    worker.ok("BEGIN;")
    worker.start(consume_sql(c, marker))
    c.blocked(worker, platform)
    platform.ok("COMMIT;")
    state, rows = worker.finish()
    require(state == "PGA01", f"roster change did not reject stale consume: {state}: {rows}")
    worker.ok("ROLLBACK;")
    proof = platform.value(refusal_sql(c, marker))
    records = use_records(c)
    require(receipt["roster_version"] == 2 and marker["roster_version"] == 1,
            "marker or roster lost its immutable version")
    require(latest_state(records, marker) == "refused" and proof["proof_ref"], "old roster marker not refused")
    require(platform.value(refusal_sql(c, marker)) == proof, "refusal replay changed proof")
    require(c.snapshot()["holds"] == c.snapshot()["held"] == 1 and c.snapshot()["gate"]["stage"] == "open",
            "light roster change closed gate or released the old hold")


def consume_first_roster(c):
    """RG-T13: consumed permission stays late when a light roster change follows."""
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    worker.ok("BEGIN;")
    permit = worker.value(consume_sql(c, marker))
    platform.ok("BEGIN;")
    platform.start(roster_sql(c))
    c.blocked(platform, worker)
    worker.ok("COMMIT;")
    state, rows = platform.finish()
    require(state == "00000" and json.loads(rows[0])["roster_version"] == 2, "roster change failed after consume")
    platform.ok("COMMIT;")
    platform.expect(refusal_sql(c, marker), "PGA01", "roster change revoked a consumed permit")
    records = use_records(c)
    require(permit["state"] == latest_state(records, marker) == "use_authorized" and not records["unknown"],
            "light roster change rewrote consumed permission or classified a new incarnation")
    require(c.snapshot()["holds"] == 1, "roster change lost the late hold")


def roster_bindings(c):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    receipt = platform.value(roster_sql(c))
    before = c.snapshot(), use_records(c)
    require(platform.value(roster_sql(c)) == receipt and worker.value(c.marker()) == marker,
            "historical roster/marker replay changed receipt")
    for replacement in [dict(request="roster-2"), dict(basis="changed-basis"), dict(generation=2)]:
        platform.expect(roster_sql(c, **replacement), "PGA01", "roster CAS/payload replay accepted")
    worker.expect(c.marker(2), "PGA01", "stale roster preparation created a new marker")
    require((c.snapshot(), use_records(c)) == before, "stale roster request changed records")
    event = before[1]["cluster_events"][0]
    require(event["actor"] == "gate_platform" and event["payload"]["roster"] and event["receipt"]["roster_digest"],
            "roster journal lost actor/full roster/digest")
    # New work is privileged synthetic preparation, never refresh of marker 1.
    c.admin.ok(f"UPDATE aprime_gate.prepared_attempts SET roster_version=2,bindings=jsonb_set(bindings,'{{route}}','\"synthetic-route-2-new\"') WHERE {c.where()} AND attempt_id='attempt-2';")
    fresh = worker.value(c.marker(2))
    require(fresh["roster_version"] == 2, "fresh marker omitted current roster version")
    worker.value(consume_sql(c, fresh, "new-route-invocation"))


def consume_once(c):
    a, b = c.connect("gate_worker_a"), c.connect("gate_worker_a")
    marker = a.value(c.marker())
    a.ok("BEGIN;")
    a.value(consume_sql(c, marker))
    b.start(consume_sql(c, marker, "invocation-2"))
    c.blocked(b, a)
    a.ok("COMMIT;")
    state, rows = b.finish()
    require(state == "PGA01", f"consume replay issued a second permission: {state}: {rows}")
    a.expect(consume_sql(c, marker), "PGA01", "consume replay issued a second permission")
    again = c.connect("gate_worker_a")
    again.expect(consume_sql(c, marker), "PGA01", "consume replay issued a second permission")
    require(len(use_records(c)["events"]) == c.snapshot()["gate"]["use_ledger_version"] == 2,
            "consume lost its atomic use journal")


def consume_authority(c):
    worker, platform, other, unmapped = [c.connect(n) for n in ["gate_worker_a", "gate_platform", "gate_worker_b", "gate_unmapped"]]
    marker = worker.value(c.marker())
    before = c.snapshot(), use_records(c)
    for statement in [roster_sql(c), generation_sql(c), refusal_sql(c, marker),
                      gate_call(c, "suspend_untrusted", "incident-1", json.dumps({"mismatch": "tls"}))]:
        worker.expect(statement, "42501", "executor acquired platform authority")
    platform.expect(consume_sql(c, marker), "42501", "platform consumed executor permission")
    other.expect(consume_sql(c, marker), "PGA03", "other authenticated worker consumed marker")
    unmapped.expect(consume_sql(c, marker), "PGA03", "unmapped LOGIN consumed marker")
    for table in ["cluster_events", "unknown_outcomes", "scopes"]:
        worker.expect(f"DELETE FROM aprime_gate.{table};", "42501", "runtime changed protected registration history")
    platform.expect(refusal_sql(c, marker), "PGA01", "current open generation allowed refusal")
    require((c.snapshot(), use_records(c)) == before, "denied authority changed permission history")
    c.admin.ok(f"UPDATE aprime_gate.claims SET lease_until=clock_timestamp()-interval '1s' WHERE {c.where()};")
    worker.expect(consume_sql(c, marker), "PGA01", "expired lease consumed marker")
    platform.expect(refusal_sql(c, marker), "PGA01", "expiry alone counted as supersession")
    c.admin.ok(f"UPDATE aprime_gate.claims SET worker_id='worker-b',epoch=8 WHERE {c.where()};")
    platform.value(refusal_sql(c, marker))


def generation_transition(c):
    """RG-T14: preserve use history while refusing unused and classifying consumed."""
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    used, unused = worker.value(c.marker()), worker.value(c.marker(2))
    worker.value(consume_sql(c, used))
    old = use_records(c)
    receipt = platform.value(generation_sql(c))
    state, records = c.snapshot(), use_records(c)
    require(state["gate"]["stage"] == "closed", "new generation reopened the gate")
    require(state["gate"]["qualification_ref"] is None, "new generation retained qualification")
    require(state["gate"]["cluster_generation"] == 2 and records["recheck"] == 2,
            "new generation skipped active binding recheck")
    require(latest_state(records, unused) == "refused", "new generation failed to refuse unused marker")
    require(latest_state(records, used) == "use_authorized", "new generation revoked consumed permission")
    require(len(records["unknown"]) == 1 and records["unknown"][0]["marker_id"] == used["marker_id"],
            "new generation lost UNKNOWN classification work")
    require(receipt["refused"] == receipt["unknown"] == 1 and records["markers"] == old["markers"]
            and records["events"][:3] == old["events"] and state["holds"] == state["held"] == 2,
            "generation change rewrote marker/history or released holds")
    require(platform.value(generation_sql(c)) == receipt and use_records(c) == records,
            "generation replay duplicated classification/refusal")
    platform.expect(generation_sql(c, basis="different"), "PGA01", "generation replay payload mismatch accepted")
    platform.expect(generation_sql(c, request="another", expected=2, new=1), "PGA01", "generation counter regressed")
    for marker in [used, unused]:
        worker.expect(consume_sql(c, marker), "PGA01", "old generation consumed after closure")


def generation_first(c):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    platform.ok("BEGIN;"); platform.value(generation_sql(c))
    worker.start(consume_sql(c, marker)); c.blocked(worker, platform)
    platform.ok("COMMIT;")
    state, rows = worker.finish()
    require(state == "PGA01", f"announced incarnation failed to block consume: {state}: {rows}")
    require(latest_state(use_records(c), marker) == "refused", "announced incarnation left Unused consumable")


def consume_first_generation(c):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    worker.ok("BEGIN;"); worker.value(consume_sql(c, marker))
    platform.start(generation_sql(c)); c.blocked(platform, worker)
    worker.ok("COMMIT;")
    state, rows = platform.finish()
    require(state == "00000" and json.loads(rows[0])["unknown"] == 1,
            "incarnation barrier lost consumed classification")
    require(latest_state(use_records(c), marker) == "use_authorized", "incarnation barrier revoked permit")


def mismatch(c, kind):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    # Detector observation predates close; no stale expected gate CAS may lose it.
    platform.value(c.close_sql())
    sql = gate_call(c, "suspend_untrusted", "incident-1", json.dumps({"mismatch": kind, "evidence": "synthetic-platform-observation"}))
    receipt = platform.value(sql)
    before = c.snapshot(), use_records(c)
    require(before[0]["gate"]["stage"] == "suspended_untrusted" and before[0]["gate"]["incident_ref"] == "incident-1",
            "mismatch failed to suspend current gate")
    require(platform.value(sql) == receipt and (c.snapshot(), use_records(c)) == before, "incident replay changed history")
    worker.expect(consume_sql(c, marker), "PGA01", "mismatched cluster issued permission")
    platform.value(generation_sql(c))
    require(c.snapshot()["gate"]["stage"] == "suspended_untrusted" and c.snapshot()["gate"]["incident_ref"] == "incident-1",
            "announced generation cleared an unresolved incident")


def generation_fault(c):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    worker.value(c.marker())
    marker = worker.value(c.marker(2))
    worker.value(consume_sql(c, marker))
    before = c.snapshot(), use_records(c)
    c.admin.ok("ALTER TABLE aprime_gate.unknown_outcomes ADD CONSTRAINT injected_fault CHECK (false) NOT VALID;")
    platform.expect(generation_sql(c), "23514", "generation classification fault not exercised")
    require((c.snapshot(), use_records(c)) == before, "generation failure left partial close/refusal/classification")


def corrupt_use(c):
    worker = c.connect("gate_worker_a")
    marker = worker.value(c.marker())
    c.admin.ok("ALTER TABLE aprime_gate.use_events DISABLE TRIGGER immutable_use;")
    c.admin.ok(f"DELETE FROM aprime_gate.use_events WHERE {c.where()};")
    worker.expect(consume_sql(c, marker), "PGA02", "missing use journal treated as Unused")


def consume_profile(c):
    worker = c.connect("gate_worker_a")
    marker = worker.value(c.marker())
    before = c.snapshot(), use_records(c)
    worker.ok("BEGIN;"); worker.value(consume_sql(c, marker))
    worker.ok("SET LOCAL synchronous_commit=off;")
    worker.expect("COMMIT;", "PGA01", "consume post-call commit profile escaped guard")
    require((c.snapshot(), use_records(c)) == before, "consume commit profile failure left permission")


def consume_fresh_lease(c):
    worker, blocker = c.connect("gate_worker_a"), c.connect("postgres")
    marker = worker.value(c.marker())
    worker.ok("BEGIN;")
    started = worker.ok("SELECT transaction_timestamp()::text;")[0]
    blocker.ok("BEGIN;")
    blocker.ok(f"SELECT 1 FROM aprime_gate.gates WHERE {c.where()} FOR UPDATE;")
    blocker.ok(f"UPDATE aprime_gate.claims SET lease_until={literal(started)}::timestamptz+interval '1 microsecond' WHERE {c.where()};")
    require(blocker.ok(f"SELECT bool_and(lease_until<clock_timestamp()) FROM aprime_gate.claims WHERE {c.where()};") == ["t"],
            "consume expired lease fixture not exercised")
    worker.start(consume_sql(c, marker))
    c.blocked(worker, blocker)
    blocker.ok("COMMIT;")
    state, rows = worker.finish()
    require(state == "PGA01", f"consume used transaction-start lease clock: {state}: {rows}")
    worker.ok("ROLLBACK;")
    require(latest_state(use_records(c), marker) == "unused", "expired consume changed use history")


def consume_close(c, close_first):
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    if close_first:
        platform.ok("BEGIN;")
        platform.value(c.close_sql())
        worker.start(consume_sql(c, marker))
        c.blocked(worker, platform)
        platform.ok("COMMIT;")
        state, rows = worker.finish()
        require(state == "PGA01", f"closed gate consumed marker: {state}: {rows}")
        platform.value(refusal_sql(c, marker))
        require(latest_state(use_records(c), marker) == "refused", "closed Unused marker not refused")
    else:
        worker.ok("BEGIN;")
        worker.value(consume_sql(c, marker))
        platform.start(c.close_sql())
        c.blocked(platform, worker)
        worker.ok("COMMIT;")
        state, rows = platform.finish()
        require(state == "00000" and json.loads(rows[0])["use_ledger_version"] == 2,
                "close omitted consumed use checkpoint")
        platform.expect(refusal_sql(c, marker), "PGA01", "close revoked consumed permission")
        require(latest_state(use_records(c), marker) == "use_authorized", "close lost late permission")


def suspend_sql(c, request="incident-1", mismatch_kind="tls"):
    return gate_call(c, "suspend_untrusted", request,
                     json.dumps({"mismatch": mismatch_kind, "evidence": "synthetic-platform-observation"}))


def platform_commit_profiles(c):
    """SR-02: post-call off rolls back each platform transition, not only marker."""
    platform = c.connect("gate_platform")
    for name, statement in [("roster", roster_sql(c)), ("incident", suspend_sql(c)),
                            ("generation", generation_sql(c))]:
        before = c.snapshot(), use_records(c)
        platform.ok("BEGIN;")
        platform.value(statement)
        platform.ok("SET LOCAL synchronous_commit=off;")
        platform.expect("COMMIT;", "PGA01", "platform post-call commit profile escaped guard")
        require((c.snapshot(), use_records(c)) == before, "platform commit profile failure left changes")
        c.observations.append({"api": name, "post_call_commit": "PGA01", "rolled_back": True})
    worker = c.connect("gate_worker_a")
    marker = worker.value(c.marker())
    platform.value(c.close_sql())
    before = c.snapshot(), use_records(c)
    platform.ok("BEGIN;")
    platform.value(refusal_sql(c, marker))
    platform.ok("SET LOCAL synchronous_commit=off;")
    platform.expect("COMMIT;", "PGA01", "refusal post-call commit profile escaped guard")
    require((c.snapshot(), use_records(c)) == before, "refusal commit profile failure left proof")
    c.observations.append({"api": "refusal", "post_call_commit": "PGA01", "rolled_back": True})


def platform_foreign_cluster(c):
    """SR-03: a real enrolled platform LOGIN for B cannot mutate cluster A."""
    target = c.cluster
    neighbor = str(uuid.uuid5(uuid.NAMESPACE_URL, c.database + "/foreign-platform-neighbor"))
    c.seed(neighbor)
    c.admin.ok(f"INSERT INTO aprime_gate.platform_clusters VALUES ('gate_platform_other','{STORE}','{neighbor}');")
    other, platform, worker = c.connect("gate_platform_other"), c.connect("gate_platform"), c.connect("gate_worker_a")
    c.cluster = neighbor
    other.value(roster_sql(c))
    other.value(c.close_sql())
    c.cluster = target
    marker = worker.value(c.marker())
    before = c.snapshot(), use_records(c)
    for statement in [c.close_sql(), roster_sql(c), generation_sql(c), suspend_sql(c)]:
        other.expect(statement, "PGA03", "foreign platform scope escaped cluster authorization")
    require((c.snapshot(), use_records(c)) == before, "foreign platform changed target cluster")
    platform.value(c.close_sql())
    before = c.snapshot(), use_records(c)
    other.expect(refusal_sql(c, marker), "PGA03", "foreign platform scope escaped cluster authorization")
    require((c.snapshot(), use_records(c)) == before, "foreign drainer changed marker permission")
    c.observations.append({"foreign_login": "gate_platform_other", "allowed_cluster": neighbor,
                           "denied_cluster": target, "denied_apis": 5, "sqlstate": "PGA03"})


def suspend_timeout_retry(c):
    """SR-04: 55P03 does not close; retained exact observation is retried explicitly."""
    worker, platform = c.connect("gate_worker_a"), c.connect("gate_platform")
    marker = worker.value(c.marker())
    pending = suspend_sql(c)
    worker.ok("BEGIN;")
    worker.value(consume_sql(c, marker))
    platform.start(pending)
    c.blocked(platform, worker)
    state, rows = platform.finish()
    require(state == "55P03", f"suspend lock timeout not exercised: {state}: {rows}")
    require(c.snapshot()["gate"]["stage"] == "open" and c.snapshot()["gate"]["incident_ref"] is None
            and use_records(c)["cluster_events"] == [], "timeout reported a committed incident")
    worker.ok("COMMIT;")
    receipt = platform.value(pending)
    before = c.snapshot(), use_records(c)
    require(receipt["incident_ref"] == "incident-1" and receipt["request_id"] == "incident-1"
            and before[0]["gate"]["stage"] == "suspended_untrusted", "explicit suspend retry did not close")
    require(platform.value(pending) == receipt and (c.snapshot(), use_records(c)) == before,
            "suspend retry after receipt duplicated the incident")
    require(latest_state(before[1], marker) == "use_authorized", "suspend retry revoked prior permission")
    c.observations.append({"first_sqlstate": "55P03", "retry_sqlstate": "00000",
                           "request_id": "incident-1", "events": 1, "late_use_retained": True})


def second_incident_receipt(c):
    """SR-05: new observation has its own ID and retains the existing active incident."""
    platform = c.connect("gate_platform")
    first = platform.value(suspend_sql(c, "incident-1", "uid"))
    second_sql = suspend_sql(c, "incident-2", "tls")
    second = platform.value(second_sql)
    snapshot, records = c.snapshot(), use_records(c)
    require(second["incident_ref"] == snapshot["gate"]["incident_ref"] == first["incident_ref"] == "incident-1",
            "second incident receipt names a different active incident")
    require(second["request_id"] == "incident-2" and len(records["cluster_events"]) == 2
            and second["gate_version"] == first["gate_version"]+1 == snapshot["gate"]["gate_version"],
            "second observation identity/history missing from receipt")
    require(platform.value(second_sql) == second and (c.snapshot(), use_records(c)) == (snapshot, records),
            "second observation replay changed history")
    c.observations.append({"active_incident": "incident-1", "second_request": "incident-2", "events": 2})


CASES = [("sql01_marker_first", marker_first), ("sql02_close_first", close_first),
         ("rollback_marker", rollback), ("atomic_hold_fault", hold_fault), ("sql06_roles", roles),
         ("sql06_forged_worker", forged_worker), ("immutable_inputs", stale_inputs),
         ("historical_replay", historical_replay), ("fresh_lease_after_wait", fresh_lease),
         ("sql07_parent_before_claim", lock_order), ("sql07_cancel", cancel),
         ("independent_cluster", isolation), ("transaction_profile", transaction_profile),
         ("shared_cluster_scopes", shared_cluster_scopes), ("disconnect_before_commit", disconnect_before_commit),
         ("history_and_search_path", history_guard), ("confirmed_close_reconnect", reconnect)]
CASES += [("sg01_marker_commit_profile", deferred_marker_profile),
          ("sg01_closure_commit_profile", deferred_close_profile),
          ("sg01_early_constraint_bypass", early_constraint_is_not_fencing),
          ("sql07c_close_timeout_idle_executor", close_timeout_and_idle_executor)]
CASES += [("dg29_roster_first", roster_first), ("dg29_consume_first", consume_first_roster),
          ("roster_immutable_bindings", roster_bindings), ("consume_once", consume_once),
          ("consume_authority", consume_authority), ("dg30_generation_transition", generation_transition),
          ("dg30_generation_first", generation_first), ("dg30_consume_first", consume_first_generation),
          *[("mismatch_" + kind, lambda c, kind=kind: mismatch(c, kind)) for kind in ["uid", "tls", "generation"]],
          ("generation_atomic_fault", generation_fault), ("consume_corrupt_history", corrupt_use),
          ("consume_commit_profile", consume_profile), ("consume_fresh_lease", consume_fresh_lease),
          ("consume_after_close", lambda c: consume_close(c, True)),
          ("close_after_consume", lambda c: consume_close(c, False))]
CASES += [("platform_commit_profiles", platform_commit_profiles),
          ("platform_foreign_cluster", platform_foreign_cluster),
          ("suspend_timeout_retry", suspend_timeout_retry),
          ("second_incident_receipt", second_incident_receipt)]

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
    ("omit_marker_commit_guard", "sg01_marker_commit_profile", "post-call marker commit profile escaped deferred guard", [
        ("CREATE CONSTRAINT TRIGGER marker_commit_profile AFTER INSERT ON aprime_gate.markers\n    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION aprime_gate.require_commit_profile();", "")]),
    ("omit_closure_commit_guard", "sg01_closure_commit_profile", "post-call closure commit profile escaped deferred guard", [
        ("CREATE CONSTRAINT TRIGGER closure_commit_profile AFTER INSERT ON aprime_gate.closures\n    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION aprime_gate.require_commit_profile();", "")]),
    ("close_unbounded_lock_wait", "sql07c_close_timeout_idle_executor", "close ignored its bounded lock wait", [
        ("SET lock_timeout = '2s' AS $$", "AS $$")]),
    ("consume_without_roster_version", "dg29_roster_first", "roster change did not reject stale consume", [
        ("OR m.roster_version IS DISTINCT FROM g.roster_version THEN", "THEN")]),
    ("consume_detached_parent", "dg29_roster_first", "roster change did not reject stale consume", [
        ("-- Consume parent lock precedes every child check and stays through COMMIT.\n    SELECT * INTO g FROM aprime_gate.gates\n      WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;",
         "-- Mutant: checks stale parent before terminal-use UPDATE waits.\n    SELECT * INTO g FROM aprime_gate.gates\n      WHERE store_uuid=p_store AND cluster_id=p_cluster;")]),
    ("marker_ignores_roster_preparation", "roster_immutable_bindings", "stale roster preparation created a new marker", [
        ("a.roster_version IS DISTINCT FROM g.roster_version\n       OR a.cluster_generation", "a.cluster_generation")]),
    ("generation_reopens", "dg30_generation_transition", "new generation reopened the gate", [
        ("CASE WHEN incident_ref IS NULL THEN 'closed' ELSE 'suspended_untrusted' END", "'open'")]),
    ("generation_keeps_qualification", "dg30_generation_transition", "new generation retained qualification", [
        ("cluster_generation=p_new,qualification_ref=NULL", "cluster_generation=p_new")]),
    ("generation_omits_refusal", "dg30_generation_transition", "new generation failed to refuse unused marker", [
        ("PERFORM aprime_gate.finish_unused(p_store,p_cluster,m.marker_id,'refused',NULL);", "PERFORM 1;")]),
    ("generation_omits_unknown", "dg30_generation_transition", "new generation lost UNKNOWN classification work", [
        ("INSERT INTO aprime_gate.unknown_outcomes VALUES (p_store,p_cluster,p_request,m.marker_id,m.cluster_generation,p_new,'unknown');", "PERFORM 1;")]),
    ("consume_returns_old_permit", "consume_once", "consume replay issued a second permission", [
        ("RETURN aprime_gate.finish_unused(p_store,p_cluster,p_marker,'use_authorized',p_invocation);",
         "IF aprime_gate.checked_use(p_store,p_cluster,p_marker)='use_authorized' THEN RETURN jsonb_build_object('state','use_authorized'); END IF;\n    RETURN aprime_gate.finish_unused(p_store,p_cluster,p_marker,'use_authorized',p_invocation);")]),
    ("mismatch_not_suspended", "mismatch_tls", "mismatch failed to suspend current gate", [
        ("SET stage='suspended_untrusted',gate_version=g.gate_version+1,", "SET gate_version=g.gate_version+1,")]),
    ("consume_transaction_start_lease", "consume_fresh_lease", "consume used transaction-start lease clock", [
        ("claim.lease_until <= clock_timestamp()", "claim.lease_until <= transaction_timestamp()")]),
    ("omit_cluster_commit_guard", "platform_commit_profiles", "platform post-call commit profile escaped guard", [
        ("CREATE CONSTRAINT TRIGGER cluster_commit_profile AFTER INSERT ON aprime_gate.cluster_events\n    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION aprime_gate.require_commit_profile();", "")]),
    ("roster_ignores_platform_cluster", "platform_foreign_cluster", "foreign platform scope escaped cluster authorization", [
        ("PERFORM aprime_gate.require_platform(p_store,p_cluster);\n    payload := jsonb_build_object('expected_roster'", "payload := jsonb_build_object('expected_roster'")]),
    ("generation_ignores_platform_cluster", "platform_foreign_cluster", "foreign platform scope escaped cluster authorization", [
        ("PERFORM aprime_gate.require_platform(p_store,p_cluster);\n    payload := jsonb_build_object('expected'", "payload := jsonb_build_object('expected'")]),
    ("incident_ignores_platform_cluster", "platform_foreign_cluster", "foreign platform scope escaped cluster authorization", [
        ("PERFORM aprime_gate.require_platform(p_store,p_cluster);\n    SELECT * INTO prior FROM aprime_gate.cluster_events", "SELECT * INTO prior FROM aprime_gate.cluster_events")]),
    ("refusal_ignores_platform_cluster", "platform_foreign_cluster", "foreign platform scope escaped cluster authorization", [
        ("PERFORM aprime_gate.require_platform(p_store,p_cluster);\n    SELECT * INTO m FROM aprime_gate.markers", "SELECT * INTO m FROM aprime_gate.markers")]),
    ("second_incident_receipt_uses_observation", "second_incident_receipt", "second incident receipt names a different active incident", [
        ("'incident_ref',coalesce(g.incident_ref,p_request),'request_id',p_request", "'incident_ref',p_request,'request_id',p_request")]),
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
            result["observations"] = case.observations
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
