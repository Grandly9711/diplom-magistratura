#!/usr/bin/env python3
"""Check sql/operationstore/001_attempt_invariants.sql on a fresh Docker PostgreSQL.

The test operator runs this file; it never takes a database or container
target. Base: the historical 12.09 schema and the 28.09 Witness package from
handoff/witness-signature-check-2026-09-28/ (read only). Phases:

1. RED: scenarios marked as holes must fail on the base without the migration,
   each with its own diagnostic, which shows the defect exists.
2. Mutants: the migration with one rule disabled must fail its scenario with
   the scenario's own diagnostic. A setup error or another reason is not a kill.
3. GREEN: every scenario passes on the unmodified migration.
4. Regression: the 22.09 and 28.09 SQL tests still pass after the migration.

Runtime sessions are separate LOGIN roles (writer, controller, witness).
Fixture rows are privileged synthetic inputs, not a Guard or signature check.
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
BASE = ROOT / "handoff/witness-signature-check-2026-09-28"
BASE_FILES = ["operation-store-target.postgresql.sql", "postgres-role-bootstrap.patched-12-09-snapshot.sql",
              "research-logging-extension.postgresql.sql", "migration-2026-09-22-witness-freshness.postgresql.sql",
              "migration-2026-09-28-witness-roles-signature-check.postgresql.sql"]
FIXTURES = BASE / "fixtures-conformance-v1-subset.sql"
OLD_TESTS = [("test-2026-09-22-witness-freshness.postgresql.sql", "ALL 11 WITNESS/FRESHNESS CHECKS PASSED", ""),
             ("test-2026-09-28-signature-check.postgresql.sql", "SIGNATURE-CHECK TESTS PASSED", "\nROLLBACK;\n")]
MIGRATION = ROOT / "sql/operationstore/001_attempt_invariants.sql"
IMAGE = "postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c"
LOGINS = {"opstore_writer": "pipeline_writer", "opstore_controller": "pipeline_controller",
          "opstore_witness": "pipeline_witness"}

OPERATION = "00000000-0000-0000-0000-000000000701"
RESOURCE = "00000000-0000-0000-0000-000000000402"
AUTHORIZATION = "00000000-0000-0000-0000-000000000104"
KEY = "00000000-0000-0000-0000-00000000c0c1"
KEY_MATERIAL = "witness-pub-c1"
BUNDLE = "bundle-v1"

# Committed once per template, after the 13.09-subset fixtures: a Witness key
# in the current trust epoch and the pinned bundle digest the 28.09 predicate needs.
EXTRA_FIXTURE = f"""
UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest = '{BUNDLE}';
INSERT INTO pipeline_security.witness_keys VALUES
 ('{KEY}', '{KEY_MATERIAL}', 'test://witness-c1', 'active',
  (SELECT current_epoch FROM pipeline_security.trust_state), clock_timestamp() - interval '1 hour',
  clock_timestamp() + interval '2 hours', clock_timestamp());
"""


class SetupFailure(RuntimeError):
    """An unavailable stand or a wrong-reason failure is never a kill."""


class OracleFailure(AssertionError):
    """A built variant violated the scenario's named oracle."""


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
    """One LOGIN connection; caller controls transactions. Each statement ends
    with one stdout marker line carrying its SQLSTATE and, on failure, psql's
    LAST_ERROR_MESSAGE. stderr and stdout are not ordered in a shared pipe, so
    oracles read the error text from the marker, never from interleaved lines."""

    def __init__(self, stand, database, role, transcript):
        self.transcript, self.active, self.role = transcript, None, role
        self.proc = subprocess.Popen(stand.psql(database, role, stop=False), stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()
        require(self.ok("SELECT session_user;") == [role], "session is not the requested LOGIN")

    def read(self):
        for line in self.proc.stdout:
            pending = self.active
            if pending is not None:
                if line.startswith(pending["tag"] + " "):
                    state, _, message = line[len(pending["tag"]) + 1:].rstrip("\n").partition(" ")
                    pending["state"], pending["message"] = state, message
                    pending["done"].set()
                else:
                    pending["lines"].append(line.rstrip("\n"))
        if self.active is not None:
            self.active["done"].set()

    def call(self, statement, timeout=20):
        self.active = {"tag": "__OPSTORE_END_" + uuid.uuid4().hex, "done": threading.Event(),
                       "lines": [], "state": None, "message": ""}
        self.proc.stdin.write(statement + "\n\\echo " + self.active["tag"] + " :SQLSTATE :LAST_ERROR_MESSAGE\n")
        self.proc.stdin.flush()
        pending = self.active
        if not pending["done"].wait(timeout):
            raise SetupFailure("SQL client timeout, not a semantic rejection")
        self.active = None
        if pending["state"] is None:
            raise SetupFailure("psql disconnected before reporting SQLSTATE")
        error = pending["message"] if pending["state"] != "00000" else ""
        self.transcript.append({"role": self.role, "sql": statement, "sqlstate": pending["state"],
                                "error": error, "output": pending["lines"]})
        self.error = error
        return pending["state"], pending["lines"]

    def expect(self, statement, state, fragment, diagnostic):
        """Oracle: the statement must be refused with `state` and `fragment`.
        Acceptance violates the oracle; any other refusal is a wrong reason
        (setup failure), so it can never count as a defect shown or a kill."""
        actual, lines = self.call(statement)
        if actual == state and fragment in self.error:
            return lines
        if actual == "00000":
            raise OracleFailure(f"{diagnostic}: expected {state} '{fragment}', got 00000: {lines}")
        raise SetupFailure(f"wrong reason for {diagnostic}: expected {state} '{fragment}', got {actual} '{self.error}'")

    def accept(self, statement, diagnostic):
        """Oracle: a statement the rules must allow (positive control)."""
        actual, lines = self.call(statement)
        require(actual == "00000", f"{diagnostic}: got {actual} '{self.error}'")
        return lines

    def ok(self, statement):
        actual, lines = self.call(statement)
        if actual != "00000":
            raise SetupFailure(f"unexpected SQL failure {actual} '{self.error}': {statement[:120]}")
        return lines

    def value(self, statement):
        rows = self.ok(statement)
        if len(rows) != 1:
            raise SetupFailure(f"expected one row: {rows}")
        return rows[0]

    def close(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.write("\\q\n")
                self.proc.stdin.flush()
                self.proc.wait(timeout=2)
            except (BrokenPipeError, subprocess.TimeoutExpired):
                self.proc.kill()
                self.proc.wait(timeout=2)
        self.thread.join(timeout=1)


class Stand:
    """Own one fresh container: no network, ports or host mounts."""

    def __init__(self, out):
        self.name = "aprime-opstore-" + uuid.uuid4().hex[:16]
        self.out, self.created, self.commands = out, False, []

    def run(self, command, data=None, timeout=120):
        started = time.monotonic()
        p = subprocess.run(command, input=data, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout)
        self.commands.append({"command": command, "exit_code": p.returncode,
                              "seconds": time.monotonic() - started, "output": p.stdout})
        if p.returncode:
            raise SetupFailure(f"command failed ({p.returncode}): {command}: {p.stdout[-2000:]}")
        return p.stdout

    def psql(self, database, role="postgres", stop=True):
        return ["docker", "exec", "-i", "-e", "PGOPTIONS=-c statement_timeout=15000", self.name, "psql", "-X",
                "-qAt", "-v", "VERBOSITY=verbose", "-v", "ON_ERROR_STOP=" + ("1" if stop else "0"),
                "-U", role, "-d", database]

    def script(self, database, text):
        return self.run(self.psql(database), text)

    def prepare_native_fixture(self, table, database):
        """Give the Go runner a marker for this disposable database. COPY carries its value on stdin."""
        for name in (table, database):
            if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
                raise SetupFailure("invalid fixture identifier")
        marker = uuid.uuid4().hex
        self.script("postgres", f"CREATE TABLE public.{table}(token text NOT NULL);\n"
                    f"COPY public.{table}(token) FROM STDIN;\n{marker}\n\\.\n"
                    f"CREATE DATABASE {database};\n")
        return marker

    def up(self):
        self.image = json.loads(self.run(["docker", "image", "inspect", IMAGE]))[0]
        self.created = True
        self.run(["docker", "run", "--detach", "--name", self.name, "--network", "none",
                  "--label", "aprime.disposable=operation-store", "-e", "POSTGRES_HOST_AUTH_METHOD=trust", IMAGE])
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            p = subprocess.run(["docker", "exec", self.name, "pg_isready", "-U", "postgres"],
                               capture_output=True, text=True, timeout=5)
            if p.returncode == 0:
                logs = subprocess.run(["docker", "logs", self.name], capture_output=True, text=True, timeout=5)
                if "PostgreSQL init process complete; ready for start up." in logs.stdout + logs.stderr:
                    break
            time.sleep(0.05)
        else:
            raise SetupFailure("PostgreSQL did not become ready")
        self.version = self.script("postgres", "SELECT version();\n").strip()
        if not 180000 <= int(self.script("postgres", "SHOW server_version_num;\n").strip()) < 190000:
            raise SetupFailure("unexpected PostgreSQL major version")

    def database(self, name, migration, fixtures=True):
        """Template: base package, committed fixtures, then the (variant) migration."""
        if not re.fullmatch(r"[a-z0-9_]+", name):
            raise SetupFailure("invalid generated database name")
        self.script("postgres", f'CREATE DATABASE "{name}";\n')
        for f in BASE_FILES:
            self.run(self.psql(name), (BASE / f).read_text())
        roles = "".join(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{login}') THEN "
                        f"CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; "
                        f"END IF; END $$;\nGRANT {group} TO {login};\n" for login, group in LOGINS.items())
        self.script(name, roles)
        if fixtures:
            self.run(self.psql(name), FIXTURES.read_text() + EXTRA_FIXTURE + "\nCOMMIT;\n")
        if migration is not None:
            self.script(name, migration)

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
    """Use an owned fixture database with an admin session and runtime LOGINs."""

    counter = 0

    def __init__(self, stand, template, name, *, database=None):
        Case.counter += 1
        self.stand, self.name, self.transcript, self.sessions = stand, name, [], []
        if database is None:
            database = f"case_{Case.counter}"
            stand.script("postgres", f'CREATE DATABASE "{database}" TEMPLATE "{template}";\n')
        else:
            require(re.fullmatch(r"[a-z][a-z0-9_]{0,62}", database), "invalid fixture database name")
        self.database = database
        self.admin = self.connect("postgres")
        self.writer = self.connect("opstore_writer")
        self.controller = self.connect("opstore_controller")
        self.witness = self.connect("opstore_witness")
        self.effects = 0

    def connect(self, role):
        s = Session(self.stand, self.database, role, self.transcript)
        self.sessions.append(s)
        return s

    def dispose(self):
        for s in reversed(self.sessions):
            s.close()

    def effect(self):
        """Privileged fixture: a new planned Effect of the fixture Operation, without attempts."""
        self.effects += 1
        effect = str(uuid.uuid4())
        self.admin.ok(f"""
INSERT INTO pipeline_core.effects(effect_id, operation_id, plan_id, effect_no, effect_type, resource_id,
  target_digest, request_digest, fingerprint_version, effect_fingerprint, operation_marker, state, created_at, updated_at)
VALUES ('{effect}', '{OPERATION}', '00000000-0000-0000-0000-000000000403', {100 + self.effects}, 'kube_create',
  '{RESOURCE}', 'target-v1', 'request-{effect}', 'v1', 'fp-{effect}', 'operation-marker-v1', 'planned',
  clock_timestamp(), clock_timestamp());""")
        return effect

    def attempt(self):
        """Privileged fixture: a new Effect with a proposed attempt and a fresh allow decision."""
        effect = self.effect()
        attempt, decision = str(uuid.uuid4()), str(uuid.uuid4())
        self.admin.ok(f"""
INSERT INTO pipeline_core.effect_attempts(attempt_id, effect_id, attempt_no, executor_epoch, state,
  dispatch_status, observed_effect_status, created_at, updated_at)
VALUES ('{attempt}', '{effect}', 1, (SELECT current_epoch FROM pipeline_core.executor_fence), 'proposed',
  'not_committed', 'not_checked', clock_timestamp(), clock_timestamp());
INSERT INTO pipeline_audit.guard_decisions(guard_decision_id, attempt_id, observation_id, policy_id, trust_epoch,
  artifact_authorization_id, decision, reason_code, plan_digest, action_digest, session_digest,
  target_precondition_digest, policy_digest, observation_digest, canonicalization_version, executor_epoch,
  valid_until, decision_digest, created_at)
VALUES ('{decision}', '{attempt}', '00000000-0000-0000-0000-000000000601', '00000000-0000-0000-0000-000000000105',
  (SELECT current_epoch FROM pipeline_security.trust_state), '{AUTHORIZATION}', 'allow', 'all_invariants_hold',
  'plan-v1', 'action-v1', 'mutate-session-v1', 'precondition-v1', 'guard-policy-v1', 'observation-v1', 'canon-v1',
  (SELECT current_epoch FROM pipeline_core.executor_fence), clock_timestamp() + interval '10 minutes',
  'decision-{decision}', clock_timestamp());""")
        return {"attempt": attempt, "effect": effect}

    def step(self, a, state, extra=""):
        """A transition statement as the writer: state, version+1 and the fields of `extra`."""
        sql = (f"UPDATE pipeline_core.effect_attempts SET state = '{state}', state_version = state_version + 1, "
               f"updated_at = clock_timestamp(){extra} WHERE attempt_id = '{a['attempt']}';")
        return sql

    def walk(self, a, *states):
        """Legal path as the writer; any failure here is a setup failure, not an oracle."""
        extra = {"reserved": "", "executing": ", dispatch_status = 'may_have_been_sent', dispatched_at = clock_timestamp()",
                 "verifying": ", dispatch_status = 'response_received', response_at = clock_timestamp()",
                 "indeterminate": "", "reconciling": ""}
        for state in states:
            self.writer.ok(self.step(a, state, extra[state]))

    def terminal(self, a, state, observed):
        return self.step(a, state, f", observed_effect_status = '{observed}', terminal_at = clock_timestamp()")

    def state(self, a):
        return self.admin.value(f"SELECT state FROM pipeline_core.effect_attempts WHERE attempt_id = '{a['attempt']}';")

    def receipt(self, a):
        self.writer.ok(f"""INSERT INTO pipeline_audit.effect_receipts(receipt_id, attempt_id, ordinal, receipt_kind, outcome,
  observed_effect_status, schema_version, envelope_digest, observed_at)
VALUES ('{uuid.uuid4()}', '{a['attempt']}', 0, 'api_response', 'rejected', 'absence_proven', 'v1',
  'envelope-{uuid.uuid4()}', clock_timestamp());""")

    def retry(self, a):
        return (f"INSERT INTO pipeline_core.effect_attempts(attempt_id, effect_id, attempt_no, executor_epoch, state, "
                f"dispatch_status, observed_effect_status, created_at, updated_at) VALUES ('{uuid.uuid4()}', '{a['effect']}', 2, "
                f"(SELECT current_epoch FROM pipeline_core.executor_fence), 'proposed', 'not_committed', 'not_checked', "
                f"clock_timestamp(), clock_timestamp());")

    def challenge(self, a, ttl=60000):
        request = str(uuid.uuid4())
        nonce = self.controller.value(f"SELECT nonce FROM pipeline_api.issue_observation_request('{request}', "
                                      f"'{a['attempt']}', '{RESOURCE}', 'full', 'p-v1', {ttl});")
        return {"request": request, "nonce": nonce}

    def submit_sql(self, a, ch, verdict, key=KEY):
        """Witness answer for challenge `ch` with a fresh evidence object; returns (sql, verification, content digest)."""
        evidence, verification, content = str(uuid.uuid4()), str(uuid.uuid4()), "content-" + uuid.uuid4().hex
        self.admin.ok(f"INSERT INTO pipeline_audit.evidence_objects(evidence_id, evidence_kind, schema_version, "
                      f"content_digest, storage_ref) VALUES ('{evidence}', 'target_snapshot', 'v1', '{content}', 'test://{evidence}');")
        shape = {"matches": ("verified", "observed", "present", "desired-v1", "uid-v1", "rv-v1"),
                 "currently_absent": ("not_verified", "unknown", "absent", None, None, None),
                 "no_effect_proven": ("not_verified", "no_effect_proven", "absent", None, None, None)}[verdict]
        desired, history, presence, actual, uid, rv = shape
        sql = ("SELECT pipeline_api.submit_evidence(" + ",".join(literal(v) for v in [
            verification, ch["request"], key, ch["nonce"], OPERATION, a["attempt"], RESOURCE, AUTHORIZATION,
            verdict, desired, history, presence, "p-v1", "desired-v1", actual, uid, rv, evidence, content,
            "sig-" + verification, "test://sig-" + verification]) + ", clock_timestamp());")
        return sql, verification, content

    def evidence(self, a, verdict, check="valid"):
        """Answered challenge for attempt `a`, optionally with a recorded signature check."""
        ch = self.challenge(a)
        sql, verification, content = self.submit_sql(a, ch, verdict)
        self.witness.ok(sql)
        if check:
            reason = "NULL" if check == "valid" else "'bundle unavailable'"
            self.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{verification}', 'ed25519/dsse-v1', "
                               f"'canon-v1', '{content}', '{KEY_MATERIAL}', '{check}', {reason}, 'build-v1', '{BUNDLE}');")
        return ch

    def status(self, ch):
        state, rows = self.admin.call("SELECT status FROM pipeline_api.observation_request_status "
                                      f"WHERE observation_request_id = '{ch['request']}';")
        if state == "42P01":   # base without the migration: the old mutable column
            return self.admin.value("SELECT state FROM pipeline_audit.observation_requests "
                                    f"WHERE observation_request_id = '{ch['request']}';")
        if state != "00000" or len(rows) != 1:
            raise SetupFailure(f"status read failed {state}: {rows}")
        return rows[0]


# --- Scenarios. Each docstring names the property its oracle falsifies. -------

def inv1_skip_dispatch(c):
    """(1) A writer cannot jump proposed -> failed_no_effect, even with a receipt,
    and so cannot open a same-Effect retry without a dispatched attempt's proof."""
    a = c.attempt()
    c.receipt(a)
    c.writer.expect(c.terminal(a, "failed_no_effect", "absence_proven"), "23514", "illegal attempt transition",
                    "illegal transition accepted")
    c.writer.expect(c.retry(a), "23514", "same-effect retry requires", "retry opened without proof")


def inv1_insert_terminal(c):
    """(1) An attempt cannot be inserted already terminal: otherwise its successor
    passes the 12.09 retry trigger without any dispatched attempt or proof."""
    effect = c.effect()
    c.writer.expect(f"INSERT INTO pipeline_core.effect_attempts(attempt_id, effect_id, attempt_no, executor_epoch, state, "
                    f"dispatch_status, observed_effect_status, created_at, updated_at, terminal_at) VALUES ('{uuid.uuid4()}', "
                    f"'{effect}', 1, (SELECT current_epoch FROM pipeline_core.executor_fence), 'failed_no_effect', "
                    f"'not_committed', 'absence_proven', clock_timestamp(), clock_timestamp(), clock_timestamp());",
                    "23514", "attempt must start as proposed", "attempt inserted past proposed")
    c.writer.expect(c.retry({"effect": effect}), "23514", "same-effect retry requires", "retry opened without proof")


def inv1_no_effect_proof(c):
    """(1) failed_no_effect needs an absence-proven receipt; with it, retry is allowed."""
    a = c.attempt()
    c.walk(a, "reserved", "executing")
    c.writer.expect(c.terminal(a, "failed_no_effect", "absence_proven"), "23514", "failed_no_effect requires",
                    "failed_no_effect without proof accepted")
    c.receipt(a)
    c.writer.accept(c.terminal(a, "failed_no_effect", "absence_proven"), "receipt proof refused")
    c.writer.accept(c.retry(a), "retry after authoritative no-effect refused")


def inv1_no_effect_witness(c):
    """(1) Witness NO_EFFECT must be checked and bound to this exact attempt."""
    a, other = c.attempt(), c.attempt()
    c.walk(a, "reserved", "executing", "verifying")
    done = c.terminal(a, "failed_no_effect", "absence_proven")
    c.evidence(a, "no_effect_proven", check=None)
    c.writer.expect(done, "23514", "failed_no_effect requires", "unchecked no-effect evidence accepted")
    c.evidence(other, "no_effect_proven")
    c.writer.expect(done, "23514", "failed_no_effect requires", "another attempt's no-effect evidence accepted")
    c.writer.expect(c.retry(a), "23514", "same-effect retry requires", "retry opened on another attempt's proof")
    c.evidence(a, "no_effect_proven")
    c.writer.accept(done, "witness no-effect evidence refused")
    c.writer.accept(c.retry(a), "retry after witness no-effect refused")


def inv2_succeeded_evidence(c):
    """(2) succeeded needs Witness evidence of this attempt with a recorded valid check."""
    a, other = c.attempt(), c.attempt()
    c.walk(a, "reserved", "executing", "verifying")
    done = c.terminal(a, "succeeded", "effect_observed")
    c.writer.expect(done, "23514", "succeeded requires", "succeeded without valid evidence accepted")
    c.evidence(other, "matches")                       # valid, but for another attempt
    c.writer.expect(done, "23514", "succeeded requires", "succeeded on another attempt's evidence accepted")
    c.evidence(a, "matches", check=None)               # stored, never checked
    c.writer.expect(done, "23514", "succeeded requires", "succeeded on unchecked evidence accepted")
    c.evidence(a, "matches", check="unverifiable")
    c.writer.expect(done, "23514", "succeeded requires", "succeeded on unverifiable evidence accepted")
    c.evidence(a, "matches")
    c.writer.accept(done, "valid evidence did not allow succeeded")
    require(c.state(a) == "succeeded", "valid evidence did not allow succeeded")


def inv2_absent_evidence(c):
    """reconciled_absent needs valid current-absence evidence of this exact attempt."""
    a, other = c.attempt(), c.attempt()
    c.walk(a, "reserved", "executing", "verifying")
    done = c.terminal(a, "reconciled_absent", "currently_absent")
    c.writer.expect(done, "23514", "reconciled_absent requires", "reconciled_absent without evidence accepted")
    c.evidence(other, "currently_absent")
    c.writer.expect(done, "23514", "reconciled_absent requires", "another attempt's absence evidence accepted")
    c.evidence(a, "currently_absent")
    c.writer.accept(done, "valid absence evidence refused")


def fsm_projection_frozen(c):
    """Without a transition the write-ahead marker cannot be erased."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "indeterminate")
    c.writer.expect(f"UPDATE pipeline_core.effect_attempts SET dispatch_status = 'not_committed', dispatched_at = NULL "
                    f"WHERE attempt_id = '{a['attempt']}';", "23514", "projection changed without a transition",
                    "dispatch marker erased without transition")


def fsm_marker_kept(c):
    """A transition cannot withdraw the write-ahead marker either."""
    a = c.attempt()
    c.walk(a, "reserved", "executing", "indeterminate")
    c.writer.expect(c.step(a, "reconciling", ", dispatch_status = 'not_committed', dispatched_at = NULL"), "23514",
                    "dispatch marker cannot be withdrawn", "dispatch marker withdrawn by transition")


def fsm_version_step(c):
    """Every transition advances state_version by exactly one (CAS basis)."""
    a = c.attempt()
    c.writer.expect(f"UPDATE pipeline_core.effect_attempts SET state = 'reserved' WHERE attempt_id = '{a['attempt']}';",
                    "23514", "must increment state_version", "transition without state_version increment accepted")


def fsm_terminal_immutable(c):
    """SAI-02: diagnostics may change before terminal state; terminal rows are frozen."""
    a = c.attempt()
    c.writer.accept(f"UPDATE pipeline_core.effect_attempts SET error_code='before-dispatch' "
                    f"WHERE attempt_id='{a['attempt']}';", "nonterminal diagnostic update refused")
    c.walk(a, "reserved", "executing", "verifying")
    c.evidence(a, "matches")
    c.writer.ok(c.terminal(a, "succeeded", "effect_observed"))
    query = f"SELECT to_jsonb(a)::text FROM pipeline_core.effect_attempts a WHERE attempt_id='{a['attempt']}';"
    before = c.admin.value(query)
    c.writer.expect(f"UPDATE pipeline_core.effect_attempts SET error_code='after-success' "
                    f"WHERE attempt_id='{a['attempt']}';", "23514", "projection changed without a transition",
                    "terminal attempt mutated")
    require(c.admin.value(query) == before, "refused terminal update changed row")


def epoch_challenge(c):
    """A challenge issued before a trust-epoch change cannot be answered after it."""
    a = c.attempt()
    old = c.challenge(a)
    key2 = str(uuid.uuid4())
    c.admin.ok(f"""
INSERT INTO pipeline_security.trust_epochs(previous_epoch, policy_digest, cause, actor_ref, evidence_id)
VALUES ((SELECT current_epoch FROM pipeline_security.trust_state), 'trust-policy-v1', 'key_rotation',
        'conformance', '00000000-0000-0000-0000-00000000e001');
UPDATE pipeline_security.trust_state SET current_epoch = (SELECT max(trust_epoch) FROM pipeline_security.trust_epochs);
INSERT INTO pipeline_security.witness_keys VALUES ('{key2}', 'witness-pub-c2', 'test://witness-c2', 'active',
  (SELECT current_epoch FROM pipeline_security.trust_state), clock_timestamp() - interval '1 hour',
  clock_timestamp() + interval '2 hours', clock_timestamp());""")
    sql, _, _ = c.submit_sql(a, old, "matches", key=key2)
    c.witness.expect(sql, "23514", "previous trust epoch", "previous-epoch challenge accepted")
    fresh = c.challenge(a)
    c.witness.accept(c.submit_sql(a, fresh, "matches", key=key2)[0], "current-epoch challenge refused")


def requests_immutable(c):
    """An issued challenge row cannot be changed or removed, even by the owner."""
    a = c.attempt()
    ch = c.challenge(a)
    c.admin.expect(f"UPDATE pipeline_audit.observation_requests SET expires_at = expires_at + interval '1 hour' "
                   f"WHERE observation_request_id = '{ch['request']}';", "55000", "append-only",
                   "observation request mutated")
    c.admin.expect(f"DELETE FROM pipeline_audit.observation_requests WHERE observation_request_id = '{ch['request']}';",
                   "55000", "append-only", "observation request mutated")


def answer_journal(c):
    """An answer is journaled once; a second answer is refused."""
    a = c.attempt()
    ch = c.challenge(a)
    c.witness.ok(c.submit_sql(a, ch, "matches")[0])
    require(c.status(ch) == "answered", "answer not journaled")
    c.witness.expect(c.submit_sql(a, ch, "matches")[0], "23514", "already answered", "second answer accepted")


def expiry_derived(c):
    """A late answer is refused and the request reads as expired afterwards."""
    a = c.attempt()
    ch = c.challenge(a, ttl=1000)
    time.sleep(1.3)
    c.witness.expect(c.submit_sql(a, ch, "matches")[0], "23514", "challenge window expired", "late answer accepted")
    require(c.status(ch) == "expired", "expired request not reported expired")


def runtime_privileges(c):
    """Runtime roles cannot write the new journal or the immutable request directly."""
    for s in (c.writer, c.controller, c.witness):
        s.expect(f"INSERT INTO pipeline_audit.observation_request_answers VALUES ('{uuid.uuid4()}', '{uuid.uuid4()}', "
                 "clock_timestamp());", "42501", "permission denied", "runtime wrote the answer journal")
    c.writer.expect("UPDATE pipeline_audit.observation_requests SET nonce = nonce;", "42501", "permission denied",
                    "writer updated a challenge")


# (name, function, diagnostic that shows the defect on the base; None = no hole there, not run on the base)
CASES = [
    ("inv1_skip_dispatch", inv1_skip_dispatch, "illegal transition accepted"),
    ("inv1_insert_terminal", inv1_insert_terminal, "attempt inserted past proposed"),
    ("inv1_no_effect_proof", inv1_no_effect_proof, "failed_no_effect without proof accepted"),
    ("inv1_no_effect_witness", inv1_no_effect_witness, None),
    ("inv2_succeeded_evidence", inv2_succeeded_evidence, "succeeded without valid evidence accepted"),
    ("inv2_absent_evidence", inv2_absent_evidence, "reconciled_absent without evidence accepted"),
    ("fsm_projection_frozen", fsm_projection_frozen, "dispatch marker erased without transition"),
    ("fsm_marker_kept", fsm_marker_kept, "dispatch marker withdrawn by transition"),
    ("fsm_version_step", fsm_version_step, "transition without state_version increment accepted"),
    ("fsm_terminal_immutable", fsm_terminal_immutable, "terminal attempt mutated"),
    ("epoch_challenge", epoch_challenge, "previous-epoch challenge accepted"),
    ("requests_immutable", requests_immutable, "observation request mutated"),
    ("answer_journal", answer_journal, None),
    ("expiry_derived", expiry_derived, "expired request not reported expired"),
    ("runtime_privileges", runtime_privileges, None),
]


def raise_line(message):
    return re.search(r"\n( +)RAISE EXCEPTION '" + re.escape(message) + r"[^;]*;", SOURCE)


SOURCE = MIGRATION.read_text()


def disable(message):
    """Replace exactly one RAISE EXCEPTION whose text starts with `message` by NULL."""
    found = raise_line(message)
    if found is None:
        raise SetupFailure("mutant anchor missing: " + message)
    return [(found.group(0), "\n" + found.group(1) + "NULL;")]


MUTANTS = [
    ("fsm_any_transition", "inv1_skip_dispatch", "illegal transition accepted", disable("illegal attempt transition")),
    ("fsm_insert_any_state", "inv1_insert_terminal", "attempt inserted past proposed", disable("attempt must start as proposed")),
    ("proof_no_effect_free", "inv1_no_effect_proof", "failed_no_effect without proof accepted", disable("failed_no_effect requires")),
    ("no_effect_witness_ignored", "inv1_no_effect_witness", "witness no-effect evidence refused", [(
        "           AND ve.verdict = 'no_effect_proven' AND ve.effect_history_status = 'no_effect_proven'\n",
        "           AND false\n")]),
    ("proof_succeeded_free", "inv2_succeeded_evidence", "succeeded without valid evidence accepted", disable("succeeded requires")),
    ("proof_absent_free", "inv2_absent_evidence", "reconciled_absent without evidence accepted", disable("reconciled_absent requires")),
    ("no_effect_other_attempt", "inv1_no_effect_witness", "another attempt's no-effect evidence accepted", [(
        "WHERE r.attempt_id = NEW.attempt_id\n           AND ve.verdict = 'no_effect_proven'",
        "WHERE true\n           AND ve.verdict = 'no_effect_proven'")]),
    ("absent_other_attempt", "inv2_absent_evidence", "another attempt's absence evidence accepted", [(
        "WHERE r.attempt_id = NEW.attempt_id\n           AND ve.verdict = 'currently_absent'",
        "WHERE true\n           AND ve.verdict = 'currently_absent'")]),
    ("terminal_row_mutable", "fsm_terminal_immutable", "terminal attempt mutated", [(
        "IF OLD.state IN ('succeeded','failed_no_effect','reconciled_absent','denied',\n"
        "                         'noop','cancelled','attention_required')\n           OR ROW(NEW.dispatch_status",
        "IF ROW(NEW.dispatch_status")]),
    ("fsm_projection_free", "fsm_projection_frozen", "dispatch marker erased without transition", disable("attempt projection changed")),
    ("fsm_marker_free", "fsm_marker_kept", "dispatch marker withdrawn by transition", disable("dispatch marker cannot be withdrawn")),
    ("fsm_version_free", "fsm_version_step", "transition without state_version increment accepted", disable("attempt transition must increment")),
    ("submit_any_epoch", "epoch_challenge", "previous-epoch challenge accepted", disable("observation request was issued in a previous")),
    ("requests_mutable", "requests_immutable", "observation request mutated", [(
        "CREATE TRIGGER observation_requests_append_only\n    BEFORE UPDATE OR DELETE ON pipeline_audit.observation_requests\n"
        "    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();\n", "")]),
    ("answer_not_journaled", "answer_journal", "answer not journaled", [(
        "    INSERT INTO pipeline_audit.observation_request_answers(observation_request_id, verification_id, answered_at)\n"
        "    VALUES (p_observation_request_id, p_verification_id, v_now);", "    NULL;")]),
    ("expiry_not_derived", "expiry_derived", "expired request not reported expired", [(
        "           WHEN statement_timestamp() >= r.expires_at THEN 'expired'\n", "")]),
]


def run_case(stand, template, name, fn, directory):
    directory.mkdir(parents=True)
    case, started = None, time.monotonic()
    result = {"name": name, "accepted": False}
    try:
        case = Case(stand, template, name)
        fn(case)
        result["accepted"] = True
    except OracleFailure as exc:
        result["oracle_failure"] = str(exc)
    except SetupFailure as exc:
        result["setup_failure"] = str(exc)
    finally:
        if case:
            case.dispose()
            (directory / "sessions.json").write_text(json.dumps(case.transcript, indent=2) + "\n")
        result["seconds"] = time.monotonic() - started
        (directory / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def sources():
    return {str(p.relative_to(ROOT)): digest(p) for p in
            [MIGRATION, Path(__file__).resolve(), FIXTURES, *[BASE / f for f in BASE_FILES],
             *[BASE / t for t, _, _ in OLD_TESTS]]}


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
              "red": [], "mutants": [], "green": [], "regression": []}
    try:
        stand.up()
        result["postgres_version"] = stand.version
        result["image_repo_digests"] = stand.image["RepoDigests"]
        cases = {name: fn for name, fn, _ in CASES}

        stand.database("tpl_base", None)
        for name, fn, diagnostic in CASES:
            if diagnostic is None:
                continue
            record = run_case(stand, "tpl_base", name, fn, out / "red" / name)
            record["red"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["red"].append(record)
            print("base " + name + ": " + ("RED (defect shown)" if record["red"] else "NOT RED"), flush=True)
            if not record["red"]:
                raise OracleFailure("base did not show the defect: " + name)

        for index, (name, target, diagnostic, edits) in enumerate(MUTANTS):
            changed = SOURCE
            for needle, replacement in edits:
                if changed.count(needle) != 1:
                    raise SetupFailure("ambiguous mutant anchor: " + name)
                changed = changed.replace(needle, replacement)
            directory = out / ("mutant-" + name)
            directory.mkdir()
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(
                SOURCE.splitlines(True), changed.splitlines(True), fromfile="migration.sql", tofile="mutant.sql")))
            template = f"tpl_mutant_{index}"
            stand.database(template, changed)
            record = run_case(stand, template, target, cases[target], directory / "case")
            record.update({"mutant": name, "diagnostic": diagnostic})
            record["killed"] = not record["accepted"] and diagnostic in record.get("oracle_failure", "")
            result["mutants"].append(record)
            print(name + ": " + ("RED (expected oracle)" if record["killed"] else "FAIL"), flush=True)
            if not record["killed"]:
                raise OracleFailure("mutant survived or failed for another reason: " + name)

        stand.database("tpl_green", SOURCE)
        for name, fn, _ in CASES:
            record = run_case(stand, "tpl_green", name, fn, out / "green" / name)
            result["green"].append(record)
            print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
            if not record["accepted"]:
                raise OracleFailure("green scenario failed: " + name)

        stand.database("regression", SOURCE, fixtures=False)
        for test, marker, suffix in OLD_TESTS:
            text = FIXTURES.read_text() + (BASE / test).read_text() + suffix
            p = subprocess.run(stand.psql("regression"), input=text, text=True, capture_output=True, timeout=120)
            record = {"test": test, "exit_code": p.returncode, "marker": marker,
                      "passed": p.returncode == 0 and marker in p.stdout + p.stderr,
                      "output_tail": (p.stdout + p.stderr)[-3000:]}
            result["regression"].append(record)
            print(test + ": " + ("PASS" if record["passed"] else "FAIL"), flush=True)
            if not record["passed"]:
                raise OracleFailure("regression failed: " + test)
        result["accepted"] = True
    except Exception as exc:
        result["failure_type"] = type(exc).__name__
        result["failure"] = str(exc)
    finally:
        try:
            result["cleanup"] = stand.down()
        except Exception as exc:
            result["cleanup"], result["cleanup_error"] = False, str(exc)
        result["sources_after"] = sources()
        result["sources_unchanged"] = result["sources_before"] == result["sources_after"]
        result["wall_seconds"] = time.time() - wall
        result["monotonic_seconds"] = time.monotonic() - mono
        result["host_suspended"] = abs(result["wall_seconds"] - result["monotonic_seconds"]) > 60
        result["accepted"] = bool(result["accepted"] and result["cleanup"] and result["sources_unchanged"]
                                  and not result["host_suspended"])
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (out / "run.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["accepted"]:
        print(json.dumps({k: result.get(k) for k in ["failure_type", "failure", "cleanup", "host_suspended"]}), flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()
