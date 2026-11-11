#!/usr/bin/env python3
"""Probe a scoped transaction checkpoint before implementing AttemptStore writes.

Runs actual LOGINs in an own pinned disposable PostgreSQL, with raw inspection,
server-confirmed lock waits and exact-reason negative controls. No endpoint,
image pull, runtime writer, Go adapter or dispatch authority is provided.
"""
import argparse
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import runpy
import threading
import time
import types

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("kernel.sql")
AUTHORITY = ROOT / "conformance/finalizationstore/postgresql/authority.sql"
HELPER = AUTHORITY.with_name("authority.py")
spec = importlib.util.spec_from_file_location("write_context_fixture", HELPER)
auth = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auth)
base = auth.base
A, SIBLING, FOREIGN = auth.A, auth.SIBLING, auth.FOREIGN
NAMES = auth.NAMES[:-1] + ["operation_version", "effect_version"]
KEY = dict(A, operation_version=10, effect_version=1)
FRAGMENTS = {"PWC01": "write context requires", "PWC02": "write context key or authority rejected", "PWC03": "write context eligibility rejected"}


def source_inputs():
    archive_script = ROOT / "scripts/archived-evidence.py"
    archive = runpy.run_path(str(archive_script))
    files = [SOURCE, Path(__file__).resolve(), AUTHORITY, HELPER, Path(auth.TRANSPORT),
             ROOT / "internal/aprime/application/ports.go", archive_script, ROOT / "handoff/archive-index.json"]
    inputs = {str(path.relative_to(ROOT)): path.read_bytes() for path in files}
    note = "DISPATCH-GATE-STORE-BOUNDARY-implementation-2026-10-15.md"
    inputs["historical/" + note] = archive["read_file"](note)
    return inputs


def source_digests(inputs):
    return {path: hashlib.sha256(data).hexdigest() for path, data in inputs.items()}


def functions(source):
    return source.split("-- BEGIN FUNCTIONS\n", 1)[1].split("-- END FUNCTIONS", 1)[0]


class Case(auth.Case):
    """Privileged setup/inspection is separate from actual runtime LOGIN calls."""
    def __init__(self, stand, number, source):
        self.stand, self.database = stand, "a_prime_test_write_context_" + str(number)
        self.transcript, self.sessions, self.clients, self.observations = [], [], {}, []
        self.barriers = []
        stand.script("postgres", "CREATE DATABASE " + self.database + " TEMPLATE a_prime_test_write_context_template;")
        stand.script(self.database, "SET ROLE read_kernel_owner;\n" + functions(source) + "\nRESET ROLE;")
        self.admin, self.observer = self.connect("postgres"), self.connect("postgres")
        receipts = json.loads(self.admin.value("SELECT jsonb_agg(jsonb_build_object('name',p.proname,'hash',encode(sha256(convert_to(p.prosrc,'UTF8')),'hex'),'owner',p.proowner::regrole::text,'definer',p.prosecdef,'volatility',p.provolatile,'config',p.proconfig,'public_execute',EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),'runtime_execute',has_function_privilege('write_context_caller',p.oid,'EXECUTE')) ORDER BY p.proname) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='write_api';"))
        expected = {name.split(".")[1]: hashlib.sha256(body.encode()).hexdigest() for name, body in re.findall(r"CREATE OR REPLACE FUNCTION (write_api\.\w+)\(.*? AS \$\$(.*?)\$\$;", functions(source), re.S)}
        base.require(len(receipts) == len(expected) == 2, "server function receipt inventory")
        for r in receipts:
            base.require(r["hash"] == expected[r["name"]] and r["owner"] == "read_kernel_owner" and r["definer"] and not r["public_execute"], "server function body/owner/ACL mismatch")
            base.require(r["config"] == ["search_path=pg_catalog, pg_temp"] and r["volatility"] == ("v" if r["name"] == "lock_attempt_context" else "s"), "server function profile mismatch")
            base.require(r["runtime_execute"] == (r["name"] == "lock_attempt_context"), "private helper exposed")
        self.receipts = receipts

    def inventory(self):
        return self.inventory_on(self.admin)

    def inventory_on(self, session):
        result = auth.Case.inventory(types.SimpleNamespace(admin=session))
        result["read_security.write_scope_grants"] = json.loads(session.value("SELECT coalesce(jsonb_agg(to_jsonb(g) ORDER BY to_jsonb(g)::text),'[]') FROM read_security.write_scope_grants g;"))
        return result

    def begin(self, role="read_a", isolation="READ COMMITTED", mode="READ WRITE", sync="on"):
        s = self.client(role)
        s.ok("BEGIN ISOLATION LEVEL " + isolation + " " + mode + "; SET LOCAL synchronous_commit=" + auth.literal(sync) + "; SET LOCAL lock_timeout='3s';")
        return s

    def sql(self, key=KEY):
        return "SELECT write_api.lock_attempt_context(" + ",".join(auth.literal(key[n]) for n in NAMES) + ");"

    def success(self, key=KEY, role="read_a"):
        s = self.client(role)
        state, rows = s.call(self.sql(key))
        base.require(state == "00000", "eligible checkpoint refused: " + state + " " + s.error)
        if len(rows) != 1:
            raise base.SetupFailure("checkpoint did not return one JSON row")
        got = json.loads(rows[0])
        checked = got.pop("checked_at")
        expected = self.expected(key)
        base.require(got == {k: expected[k] for k in ["gate", "claim", "operation", "effect"]}, "checkpoint changed exact context")
        base.require(isinstance(checked, str) and bool(checked), "checkpoint lacks server time")
        self.observations.append({"key": key, "role": role, "context": got, "checked_at": checked})
        return got

    def deny(self, key=KEY, role="read_a", diagnostic="invalid context accepted", code="PWC03"):
        rows = self.client(role).expect(self.sql(key), code, FRAGMENTS[code], diagnostic)
        base.require(not any(line.startswith("{") for line in rows), "rejection exposed context")

    def wait(self, holder, runtime):
        holder_pid = int(holder.value("SELECT pg_backend_pid();"))
        runtime_pid = int(runtime.value("SELECT pg_backend_pid();"))
        result = {}
        def invoke():
            try:
                result["state"], result["rows"] = runtime.call(self.sql())
                result["error"] = runtime.error
            except Exception as exc:
                result["exception"] = exc
        thread = threading.Thread(target=invoke)
        thread.start()
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if self.observer.value(f"SELECT {holder_pid}=ANY(pg_blocking_pids({runtime_pid}));") == "t":
                self.barriers.append({"holder": holder_pid, "waiter": runtime_pid})
                return thread, result
            if not thread.is_alive():
                break
            time.sleep(0.01)
        holder.ok("ROLLBACK;")
        thread.join(4)
        raise base.SetupFailure("server lock barrier was not established")


def ready(c):
    before = c.inventory()
    c.begin(); c.success(); c.client().ok("COMMIT;")
    c.unchanged(before)


def authority(c):
    before = c.inventory()
    for role in ["read_sibling", "read_other_domain", "read_unregistered"]:
        c.begin(role); c.deny(role=role, diagnostic="foreign LOGIN accepted", code="PWC02"); c.client(role).ok("ROLLBACK;")
    edits = {n: auth.uid(999) for n in ["store", "domain", "placement", "scope", "cluster", "operation", "effect", "plan"]}
    edits.update(schema=2, canonicalization=2, worker="other-worker")
    for name, value in edits.items():
        c.begin(); c.deny(dict(KEY, **{name: value}), diagnostic="foreign " + name + " accepted", code="PWC02"); c.client().ok("ROLLBACK;")
    for role, key in [("read_sibling", dict(SIBLING, operation_version=10, effect_version=1)), ("read_other_domain", dict(FOREIGN, operation_version=10, effect_version=1))]:
        c.begin(role); c.success(key, role); c.client(role).ok("ROLLBACK;")
    c.unchanged(before)


def read_only_grant(c):
    s = c.client("read_no_write")
    s.ok("BEGIN READ ONLY;")
    rows = s.ok(auth.Case.sql(c, A))
    base.require(len(rows) == 1 and json.loads(rows[0]) == c.expected(A), "read-only-grant positive control failed")
    s.ok("COMMIT;")
    before = c.inventory()
    c.begin("read_no_write"); c.deny(role="read_no_write", code="PWC02", diagnostic="read grant became write authority"); s.ok("ROLLBACK;")
    c.unchanged(before)


def profile(c, isolation="READ COMMITTED", mode="READ WRITE", sync="on", diagnostic="bad profile accepted"):
    before = c.inventory()
    c.begin(isolation=isolation, mode=mode, sync=sync)
    c.deny(code="PWC01", diagnostic=diagnostic)
    c.client().ok("ROLLBACK;")
    c.unchanged(before)


def eligibility(c, setup, edit=None, diagnostic="ineligible work accepted"):
    if setup:
        c.admin.ok(setup)
    before = c.inventory()
    c.begin(); c.deny(dict(KEY, **(edit or {})), diagnostic=diagnostic); c.client().ok("ROLLBACK;")
    c.unchanged(before)


def claim_replaced(c):
    eligibility(c, "UPDATE read_core.coordination_scopes SET epoch=8;", diagnostic="replaced epoch accepted")
    c.begin(); c.success(dict(KEY, epoch=8)); c.client().ok("ROLLBACK;")


def holder_replaced(c):
    eligibility(c, "UPDATE read_core.coordination_scopes SET holder_worker_id='other-worker',epoch=8 WHERE scope_id='" + A["scope"] + "' AND domain_id='" + A["domain"] + "';", {"epoch": 8}, "wrong holder accepted")
    c.begin("read_other_worker"); c.success(dict(KEY, worker="other-worker", epoch=8), "read_other_worker"); c.client("read_other_worker").ok("ROLLBACK;")


def row_query(kind, nowait=False):
    table, fields = {"gate": ("gates", [("domain_id", "domain"), ("cluster_id", "cluster")]),
                     "claim": ("coordination_scopes", [("domain_id", "domain"), ("scope_id", "scope")]),
                     "operation": ("operations", auth.WORK[:-1]), "effect": ("effects", auth.WORK)}[kind]
    return "SELECT 1 FROM read_core." + table + " WHERE " + auth.predicate(A, fields) + " FOR UPDATE" + (" NOWAIT;" if nowait else ";")


def retained_locks(c):
    before = c.inventory()
    c.begin(); c.success()
    for kind in ["gate", "claim", "operation", "effect"]:
        c.observer.expect(row_query(kind, True), "55P03", "could not obtain lock", kind + " lock not retained")
    c.client().ok("ROLLBACK;")
    for kind in ["gate", "claim", "operation", "effect"]:
        c.observer.ok(row_query(kind, True))
    c.unchanged(before)


def lock_order(c, blocked="claim", prior="gate", diagnostic="parent was not locked before claim"):
    before = c.inventory()
    holder = c.connect("postgres")
    holder.ok("BEGIN; " + row_query(blocked))
    s = c.begin()
    thread, result = c.wait(holder, s)
    try:
        c.observer.expect(row_query(prior, True), "55P03", "could not obtain lock", diagnostic)
    finally:
        holder.ok("ROLLBACK;"); thread.join(4)
    if "exception" in result:
        raise result["exception"]
    base.require(result.get("state") == "00000", "waiter did not resume after lock release")
    s.ok("COMMIT;")
    c.unchanged(before)


def lease_wait(c, kind):
    holder = c.connect("postgres")
    holder.ok("BEGIN; " + row_query(kind))
    c.admin.ok("UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '350 milliseconds';") if kind != "claim" else holder.ok("UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '350 milliseconds';")
    # For claim lock, the updated expiry remains invisible until release; it is
    # still later than the caller's transaction/statement/pre-lock timestamps.
    s = c.begin()
    thread, result = c.wait(holder, s)
    try:
        clock = holder if kind == "claim" else c.observer
        if clock.value("SELECT bool_and(clock_timestamp()<lease_expires_at) FROM read_core.coordination_scopes;") != "t":
            raise base.SetupFailure("lease was not live at confirmed barrier")
        expected = c.inventory_on(holder)
        deadline = time.monotonic() + 2
        while clock.value("SELECT bool_and(clock_timestamp()>lease_expires_at) FROM read_core.coordination_scopes;") != "t":
            if time.monotonic() > deadline:
                raise base.SetupFailure("server clock did not pass lease expiry")
            time.sleep(0.01)
    finally:
        holder.ok("COMMIT;"); thread.join(4)
    if "exception" in result:
        raise result["exception"]
    if result.get("state") != "PWC03":
        if result.get("state") == "00000":
            raise base.OracleFailure("lease expired while waiting was accepted")
        raise base.SetupFailure("wrong failure after lease wait: " + str(result))
    base.require(FRAGMENTS["PWC03"] in result["error"], "wrong lease rejection message")
    s.ok("ROLLBACK;")
    c.unchanged(expected)


def change_wait(c, change):
    holder = c.connect("postgres")
    holder.ok("BEGIN; " + row_query("gate"))
    s = c.begin()
    thread, result = c.wait(holder, s)
    expected = "PWC03"
    try:
        if change == "claim":
            holder.ok("UPDATE read_core.coordination_scopes SET epoch=8;")
        elif change == "cas":
            holder.ok("UPDATE read_core.operations SET version=11; UPDATE read_core.effects SET version=2;")
        elif change == "retire":
            holder.ok("UPDATE read_core.physical_clusters SET state='retired';")
        elif change == "parent":
            # Privileged damage injection, not an allowed placement-reparent API.
            holder.ok("UPDATE read_core.placements SET cluster_id='" + SIBLING["cluster"] + "' WHERE domain_id='" + A["domain"] + "' AND placement_id='" + A["placement"] + "';")
            expected = "PWC02"
        else:
            holder.ok("DELETE FROM read_security.write_scope_grants WHERE role_oid='read_a'::regrole::oid;")
            expected = "PWC02"
        expected_inventory = c.inventory_on(holder)
    finally:
        holder.ok("COMMIT;"); thread.join(4)
    if "exception" in result:
        raise result["exception"]
    if result.get("state") == "00000":
        raise base.OracleFailure("post-wait " + change + " change was ignored")
    if result.get("state") != expected or FRAGMENTS[expected] not in result["error"]:
        raise base.SetupFailure("wrong post-wait failure: " + str(result))
    s.ok("ROLLBACK;")
    c.unchanged(expected_inventory)


def independent(c):
    before = c.inventory()
    c.begin(); c.success()
    key = dict(SIBLING, operation_version=10, effect_version=1)
    c.begin("read_sibling"); c.success(key, "read_sibling"); c.client("read_sibling").ok("COMMIT;")
    c.client().ok("COMMIT;")
    c.unchanged(before)


def closed_checkpoint(c):
    c.admin.ok("UPDATE read_core.gates SET stage='closed',version=3;")
    before = c.inventory()
    c.begin(); got = c.success(); c.client().ok("COMMIT;")
    base.require(got["gate"]["stage"] == "closed", "checkpoint invented Open authority")
    c.unchanged(before)


def permissions(c):
    s = c.client(); s.ok("SET default_transaction_read_only=off;")
    before = c.inventory()
    for sql in ["UPDATE read_core.effects SET version=99;", "SELECT * FROM read_security.write_scope_grants;", "SET ROLE read_kernel_owner;",
                "SELECT write_api.require_scope(" + ",".join(auth.literal(KEY[n]) for n in ["store", "schema", "canonicalization", "domain", "placement", "scope", "cluster", "worker", "operation", "effect", "plan"]) + ");"]:
        s.expect(sql, "42501", "permission denied", "runtime acquired private authority")
    s.ok("SET ROLE write_context_caller;")
    c.begin(); c.success(); s.ok("COMMIT; RESET ROLE;")
    c.unchanged(before)


def bounded_wait(c):
    before = c.inventory()
    holder = c.connect("postgres")
    holder.ok("BEGIN; " + row_query("gate"))
    s = c.begin()
    s.ok("SET LOCAL lock_timeout='100ms';")
    try:
        rows = s.expect(c.sql(), "55P03", "canceling statement due to lock timeout", "configured lock timeout was ignored")
        base.require(not any(line.startswith("{") for line in rows), "lock timeout exposed context")
    finally:
        s.ok("ROLLBACK;"); holder.ok("ROLLBACK;")
    c.begin(); c.success(); s.ok("COMMIT;")
    c.unchanged(before)


def profile_boundary(c):
    before = c.inventory()
    c.begin(); c.success()
    c.client().ok("SET LOCAL synchronous_commit=off; COMMIT;")
    c.unchanged(before)  # No durable write is claimed by this checkpoint.


def null_cas(c):
    before = c.inventory()
    for field, name in [("operation_version", "Operation"), ("effect_version", "Effect")]:
        c.begin()
        c.deny(dict(KEY, **{field: None}), code="PWC02", diagnostic="missing " + name + " CAS accepted")
        c.client().ok("ROLLBACK;")
    c.unchanged(before)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    out = p.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    inputs = source_inputs()
    initial = source_digests(inputs)
    source = inputs[str(SOURCE.relative_to(ROOT))].decode()
    for path, data in inputs.items():
        target = out / "sources" / (path + ".snapshot")
        target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
    stand = base.Stand(out)
    report = {"accepted": False, "base": "b03768b", "sources_before": initial, "green": [], "mutants": [], "image": base.IMAGE}
    cases = {"ready": ready, "authority": authority, "read_only_grant": read_only_grant,
             "rr": lambda c: profile(c, isolation="REPEATABLE READ", diagnostic="old isolation accepted"),
             "ro": lambda c: profile(c, mode="READ ONLY", diagnostic="read-only write profile accepted"),
             "sync": lambda c: profile(c, sync="off", diagnostic="disabled sync profile accepted"),
             "epoch": claim_replaced, "holder": holder_replaced,
             "expired": lambda c: eligibility(c, "UPDATE read_core.coordination_scopes SET lease_expires_at='2000-01-01';", diagnostic="expired lease accepted"),
             "operation_cas": lambda c: eligibility(c, "", {"operation_version": 11}, "stale Operation CAS accepted"),
             "effect_cas": lambda c: eligibility(c, "", {"effect_version": 2}, "stale Effect CAS accepted"),
             "inactive": lambda c: eligibility(c, "UPDATE read_core.operations SET state='superseded';", diagnostic="inactive Operation accepted"),
             "retired": lambda c: eligibility(c, "UPDATE read_core.physical_clusters SET state='retired';", diagnostic="retired cluster accepted"),
             "locks": retained_locks, "parent_order": lock_order,
             "claim_before_operation": lambda c: lock_order(c, "operation", "claim", "claim was not locked before Operation"),
             "operation_before_effect": lambda c: lock_order(c, "effect", "operation", "Operation was not locked before Effect"),
             "independent": independent, "closed": closed_checkpoint, "permissions": permissions,
             "bounded_wait": bounded_wait, "profile_boundary": profile_boundary, "null_cas": null_cas}
    for kind in ["gate", "claim", "operation", "effect"]:
        cases["lease_wait_" + kind] = lambda c, k=kind: lease_wait(c, k)
    for change in ["claim", "cas", "retire", "grant", "parent"]:
        cases["change_wait_" + change] = lambda c, k=change: change_wait(c, k)
    mutants = [
        ("no_login", "authority", [("pr.role_oid=SESSION_USER::pg_catalog.regrole::oid AND ", "")], "foreign LOGIN accepted"),
        ("no_write_grant", "read_only_grant", [("    JOIN read_security.write_scope_grants acl ON acl.role_oid=pr.role_oid\n", ""), ("     AND acl.domain_id=p_domain AND acl.placement_id=p_placement AND acl.scope_id=p_scope\n", "")], "read grant became write authority"),
        ("no_isolation", "rr", [("pg_catalog.current_setting('transaction_isolation')<>'read committed'", "false")], "old isolation accepted"),
        ("no_sync_profile", "sync", [("pg_catalog.current_setting('synchronous_commit')<>'on'", "false")], "disabled sync profile accepted"),
        ("no_epoch", "epoch", [("claim_row.epoch<>p_epoch", "false")], "replaced epoch accepted"),
        ("no_holder", "holder", [("claim_row.holder_worker_id IS DISTINCT FROM p_worker", "false")], "wrong holder accepted"),
        ("no_lease", "expired", [("claim_row.lease_expires_at IS NULL OR claim_row.lease_expires_at<=checked_at", "false")], "expired lease accepted"),
        ("transaction_time", "lease_wait_gate", [("checked_at:=pg_catalog.clock_timestamp();", "checked_at:=pg_catalog.transaction_timestamp();")], "lease expired while waiting was accepted"),
        ("early_clock", "lease_wait_gate", [("  -- LOCK gate:", "  checked_at:=pg_catalog.clock_timestamp();\n  -- LOCK gate:"), ("  checked_at:=pg_catalog.clock_timestamp();\n  IF claim_row", "  IF claim_row")], "lease expired while waiting was accepted"),
        ("no_operation_cas", "operation_cas", [("operation_row.version<>p_operation_version", "false")], "stale Operation CAS accepted"),
        ("no_effect_cas", "effect_cas", [("effect_row.version<>p_effect_version", "false")], "stale Effect CAS accepted"),
        ("null_operation_cas", "null_cas", [("p_operation_version IS NULL OR ", "")], "missing Operation CAS accepted"),
        ("null_effect_cas", "null_cas", [("p_effect_version IS NULL OR ", "")], "missing Effect CAS accepted"),
        ("no_active_operation", "inactive", [("operation_row.state<>'active'", "false")], "inactive Operation accepted"),
        ("no_active_registration", "retired", [(" AND state='active'", "")], "retired cluster accepted"),
        ("no_post_auth", "change_wait_grant", [("  -- Re-resolve immutable membership and grants after waiting; never switch gate.\n  PERFORM write_api.require_scope(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_operation,p_effect,p_plan);", "  -- disabled post-wait reauthorization")], "post-wait grant change was ignored"),
    ]
    gate = "  -- LOCK gate: one shared parent, before any child row.\n  SELECT * INTO STRICT gate_row FROM read_core.gates\n    WHERE domain_id=p_domain AND cluster_id=p_cluster FOR UPDATE;\n"
    claim = "  -- LOCK claim\n  SELECT * INTO STRICT claim_row FROM read_core.coordination_scopes\n    WHERE domain_id=p_domain AND scope_id=p_scope FOR UPDATE;\n"
    operation = "  -- LOCK operation\n  SELECT * INTO STRICT operation_row FROM read_core.operations\n    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation FOR UPDATE;\n"
    effect = "  -- LOCK effect\n  SELECT * INTO STRICT effect_row FROM read_core.effects\n    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect FOR UPDATE;\n"
    mutants.append(("child_before_parent", "parent_order", [(gate + claim, claim + gate)], "parent was not locked before claim"))
    mutants.append(("operation_before_claim", "claim_before_operation", [(claim + operation, operation + claim)], "claim was not locked before Operation"))
    mutants.append(("effect_before_operation", "operation_before_effect", [(operation + effect, effect + operation)], "Operation was not locked before Effect"))
    for kind, suffix in [("gate", "cluster_id=p_cluster"), ("claim", "scope_id=p_scope"), ("operation", "operation_id=p_operation"), ("effect", "effect_id=p_effect")]:
        mutants.append(("no_" + kind + "_lock", "locks", [(suffix + " FOR UPDATE;", suffix + ";")], kind + " lock not retained"))
    counter, started, wall = 0, time.monotonic(), time.time()
    def run(name, case, edits=(), expected=None):
        nonlocal counter
        text = source
        for old, new in edits:
            if text.count(old) != 1:
                raise base.SetupFailure("mutation anchor changed: " + name)
            text = text.replace(old, new)
        counter += 1
        c = Case(stand, counter, text)
        result = {"name": name, "case": case, "expected_oracle_failure": expected, "accepted": False,
                  "sql_sha256": hashlib.sha256(text.encode()).hexdigest(), "server_receipts": c.receipts}
        (out / (name + ".sql.snapshot")).write_text(text)
        (out / (name + ".diff")).write_text("".join(difflib.unified_diff(source.splitlines(True), text.splitlines(True), fromfile="kernel.sql", tofile=name)))
        try:
            before = c.inventory()
            try:
                cases[case](c)
            except base.OracleFailure as exc:
                result["oracle_failure"] = str(exc)
                if expected is None or not str(exc).startswith(expected):
                    raise
            else:
                if expected is not None:
                    raise base.OracleFailure("variant survived: " + name)
            result["accepted"] = True
            return result
        finally:
            c.close()
            result["barriers"], result["observations"] = c.barriers, c.observations
            (out / (name + ".json")).write_text(json.dumps({"result": result, "transcript": c.transcript}, indent=2) + "\n")
    try:
        stand.up(); report["postgres_version"], report["container"] = stand.version, stand.name
        stand.script("postgres", "CREATE DATABASE a_prime_test_write_context_template;")
        stand.script("a_prime_test_write_context_template", AUTHORITY.read_text())
        stand.script("a_prime_test_write_context_template", source)
        stand.script("a_prime_test_write_context_template", auth.fixtures())
        grants = "".join("GRANT write_context_caller TO " + role + ";" for role in auth.LOGINS)
        grants += "INSERT INTO read_security.write_scope_grants SELECT * FROM read_security.scope_grants;"
        grants += "CREATE ROLE read_no_write LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader,write_context_caller TO read_no_write; ALTER ROLE read_no_write SET default_transaction_read_only=on;"
        grants += "INSERT INTO read_security.principals VALUES('read_no_write'::regrole::oid,'shared-worker'); INSERT INTO read_security.scope_grants VALUES('read_no_write'::regrole::oid," + ",".join(auth.literal(A[n]) for n in ["domain", "placement", "scope"]) + ");"
        stand.script("a_prime_test_write_context_template", grants)
        red = next(m for m in mutants if m[0] == "no_lease")
        report["red"] = run("red_without_lease", red[1], red[2], red[3])
        for name, case, edits, expected in mutants:
            report["mutants"].append(run("mutant_" + name, case, edits, expected))
        for case in cases:
            report["green"].append(run("green_" + case, case))
        report["accepted"] = True
    except Exception as exc:
        report["error"] = repr(exc)
    finally:
        report["cleanup"] = stand.down(); report["commands"] = stand.commands
        report["sources_after"] = source_digests(source_inputs()); report["sources_unchanged"] = initial == report["sources_after"]
        report["seconds"] = time.monotonic() - started
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 5
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ["accepted", "error", "cleanup", "seconds"]} | {"green": len(report["green"]), "mutants": len(report["mutants"])}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
