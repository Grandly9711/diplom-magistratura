#!/usr/bin/env python3
"""Exercise the scoped read SQL prototype on an isolated pinned PostgreSQL.

Operator-only fixtures install LOGIN/OID grants and raw work, not real cluster
registration, Witness proof or a Go adapter. Runtime calls use SECURITY DEFINER
through actual non-superuser LOGINs. Require semantic RED/variant failures,
positive scenarios, independent raw inventory and confirmed server barriers.
No external endpoint is accepted; own container cleanup is mandatory.
"""

import argparse
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import threading
import time


ROOT = Path(__file__).resolve().parents[3]
TRANSPORT = ROOT / "conformance/operationstore/postgresql/check.py"
SOURCE = Path(__file__).with_name("authority.sql")
spec = importlib.util.spec_from_file_location("authority_stand", TRANSPORT)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
NAMES = ["store", "schema", "canonicalization", "domain", "placement", "scope", "cluster", "worker", "epoch", "operation", "effect", "plan", "attempt"]
LOGINS = ["read_a", "read_sibling", "read_other_domain", "read_other_worker", "read_unregistered"]
CORE = ["control_domains", "physical_clusters", "gates", "coordination_scopes", "placements", "operations", "plans", "effects", "attempts", "journal", "completions"]
HOOK = "  -- TEST-HOOK after_context: instrumentation is supplied only in test copies."


def uid(number):
    return f"00000000-0000-4000-8000-{number:012d}"


def seed(domain, place, scope, cluster, label):
    n = 1 if domain == 1 else 2
    local = 1 if place == 41 else 2
    return dict(store=uid(10+n), schema=1, canonicalization=1, domain=uid(domain), placement=uid(place),
                scope=uid(scope), cluster=uid(cluster), worker="shared-worker", epoch=7,
                operation=uid(50+local), effect=uid(70+local), plan=uid(60+local), attempt=uid(80+local), label=label)


A, SIBLING, FOREIGN = seed(1, 41, 31, 21, "A-one"), seed(1, 42, 32, 22, "A-two"), seed(2, 41, 31, 23, "B-one")


def literal(value):
    if isinstance(value, dict):
        return base.literal(json.dumps(value)) + "::jsonb"
    return base.literal(value)


def sources():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [SOURCE, Path(__file__).resolve(), TRANSPORT]}


def predicate(key, fields):
    return " AND ".join(column + "=" + literal(key[field]) for column, field in fields)


WORK = [("domain_id", "domain"), ("placement_id", "placement"), ("operation_id", "operation"), ("effect_id", "effect")]


def fixtures():
    """Global LOGIN setup and exact privileged metadata, confined to this stand."""
    sql = "BEGIN;\n"
    for role in LOGINS:
        sql += f"CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;\n"
        sql += f"GRANT read_kernel_reader TO {role}; ALTER ROLE {role} SET default_transaction_read_only=on;\n"
    for domain in [A, FOREIGN]:
        sql += f"INSERT INTO read_core.control_domains VALUES({literal(domain['domain'])},{literal(domain['store'])},1,1);\n"
    for k in [A, SIBLING, FOREIGN]:
        domain, place, scope, cluster, op, effect, plan, attempt = [literal(k[x]) for x in ["domain", "placement", "scope", "cluster", "operation", "effect", "plan", "attempt"]]
        identity = "sha256:" + hashlib.sha256(("a-prime/physical-cluster/v1\n"+k["store"]+"\n"+k["cluster"]).encode()).hexdigest()
        sql += f"INSERT INTO read_core.physical_clusters VALUES({domain},{cluster},{literal(identity)},'active');\n"
        sql += f"INSERT INTO read_core.gates VALUES({domain},{cluster},2,'open');\n"
        sql += f"INSERT INTO read_core.coordination_scopes VALUES({domain},{scope},'shared-worker',7,'2030-01-01T00:00:00Z');\n"
        sql += f"INSERT INTO read_core.placements VALUES({domain},{place},{scope},{cluster},'workloads',{literal(k['label'].lower())});\n"
        sql += f"INSERT INTO read_core.operations VALUES({domain},{place},{op},10,'active');\n"
        sql += f"INSERT INTO read_core.plans VALUES({domain},{place},{op},{plan},{literal({'label':k['label'],'intent_revision':42})});\n"
        sql += f"INSERT INTO read_core.effects VALUES({domain},{place},{op},{effect},{plan},1);\n"
        sql += f"INSERT INTO read_core.attempts VALUES({domain},{place},{op},{effect},{attempt},0,'verifying');\n"
        sql += f"INSERT INTO read_core.journal VALUES({domain},{place},{op},{effect},{attempt},1,{literal({'fixture_event':'initial','label':k['label']})});\n"
    # Deliberate local-ID collisions across domains reject reliance on bare IDs.
    # Two LOGINs map to the same worker but have different scope grants.
    for role, k, worker in [("read_a", A, "shared-worker"), ("read_sibling", SIBLING, "shared-worker"),
                             ("read_other_domain", FOREIGN, "shared-worker"), ("read_other_worker", A, "other-worker")]:
        sql += f"INSERT INTO read_security.principals SELECT oid,{literal(worker)} FROM pg_catalog.pg_roles WHERE rolname={literal(role)};\n"
        sql += f"INSERT INTO read_security.scope_grants SELECT oid,{literal(k['domain'])},{literal(k['placement'])},{literal(k['scope'])} FROM pg_catalog.pg_roles WHERE rolname={literal(role)};\n"
    sql += f"INSERT INTO read_core.coordination_scopes VALUES('{uid(2)}','{uid(33)}','shared-worker',7,'2030-01-01');\n"
    sql += f"INSERT INTO read_core.plans VALUES('{FOREIGN['domain']}','{FOREIGN['placement']}','{FOREIGN['operation']}','{uid(63)}','{{\"fixture\":\"B-only\"}}');\n"
    return sql + "COMMIT;\n"


def api_block(source):
    return source.split("-- BEGIN READ API\n", 1)[1].split("-- END READ API", 1)[0]


class Case:
    """Fresh DB clone; operator inspection bypasses runtime filtering and repair.

    Only privileged scenario setup mutates fixtures. Runtime clients retain
    their actual LOGIN principal; WorkerID arguments cannot change it.
    """

    def __init__(self, stand, number, source, post_sql="", instrument=False):
        self.stand, self.database = stand, "a_prime_test_read_authority_"+str(number)
        self.transcript, self.sessions, self.clients, self.observations = [], [], {}, []
        stand.script("postgres", f"CREATE DATABASE {self.database} TEMPLATE a_prime_test_read_authority_template;")
        block = api_block(source)
        if instrument:
            assert block.count(HOOK) == 1
            block = block.replace(HOOK, "  PERFORM pg_catalog.pg_advisory_xact_lock(74110,1);\n"+HOOK)
        self.applied_api_sha256 = hashlib.sha256(block.encode()).hexdigest()
        stand.script(self.database, "SET ROLE read_kernel_owner;\n"+block+"\nRESET ROLE;\n"+post_sql)
        self.admin, self.observer = self.connect("postgres"), self.connect("postgres")

    def connect(self, role):
        s = base.Session(self.stand, self.database, role, self.transcript)
        self.sessions.append(s)
        return s

    def client(self, role="read_a"):
        if role not in self.clients:
            self.clients[role] = self.connect(role)
        return self.clients[role]

    def close(self):
        for session in reversed(self.sessions):
            session.close()

    def inventory(self):
        parts = []
        for schema, tables in [("read_core", CORE), ("read_security", ["principals", "scope_grants"])]:
            for table in tables:
                parts += [literal(schema+"."+table), f"(SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text),'[]') FROM {schema}.{table} t)"]
        return json.loads(self.admin.value("SELECT jsonb_build_object("+",".join(parts)+");"))

    def unchanged(self, before):
        base.require(self.inventory() == before, "runtime read/rejection changed independent raw inventory")

    def expected(self, k=A, requested=None):
        """Read exact known fixture rows independently of runtime authorization.

        Setup is quiescent while this oracle runs; concurrent tests capture it
        before their barrier. It never resolves an untrusted caller key.
        """
        def one(table, fields):
            rows = self.admin.ok(f"SELECT to_jsonb(t) FROM read_core.{table} t WHERE "+predicate(k, fields)+";")
            return json.loads(rows[0]) if rows else None
        dp = [("domain_id", "domain"), ("placement_id", "placement")]
        op = dp+[("operation_id", "operation")]
        context = {"domain": one("control_domains", [("domain_id", "domain")]), "placement": one("placements", dp),
                   "claim": one("coordination_scopes", [("domain_id", "domain"), ("scope_id", "scope")]),
                   "registration": one("physical_clusters", [("domain_id", "domain"), ("cluster_id", "cluster")]),
                   "gate": one("gates", [("domain_id", "domain"), ("cluster_id", "cluster")]),
                   "operation": one("operations", op), "plan": one("plans", op+[("plan_id", "plan")]),
                   "effect": one("effects", WORK)}
        context["journal"] = json.loads(self.admin.value("SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY seq),'[]') FROM read_core.journal t WHERE "+predicate(k, WORK)+";"))
        selected = dict(k, attempt=requested or k["attempt"])
        for name, table in [("attempt", "attempts"), ("completion", "completions")]:
            rows = self.admin.ok(f"SELECT to_jsonb(t) FROM read_core.{table} t WHERE "+predicate(selected, WORK+[("attempt_id", "attempt")])+";")
            context[name] = json.loads(rows[0]) if rows else None
        return context

    def sql(self, k):
        return "SELECT read_api.inspect_effect("+",".join(literal(k[n]) for n in NAMES)+");"

    def read(self, k=A, role="read_a", expected=None):
        state, rows = self.client(role).call(self.sql(k))
        if state not in ["00000", "PRA02", "PRA03"]:
            raise base.SetupFailure("unexpected SQL error on read: "+state+" "+self.client(role).error)
        base.require(state == "00000", "authorized scoped read refused: "+state)
        if len(rows) != 1:
            raise base.SetupFailure("read did not return one JSON row")
        actual = json.loads(rows[0])
        if expected is None:
            expected = self.expected(k)
        base.require(actual == expected, "exact scoped snapshot lost context/history")
        return actual

    def deny(self, k, role="read_a", diagnostic="foreign key/authority accepted", code="PRA03"):
        fragment = "read key or authority rejected" if code == "PRA03" else "read profile requires"
        rows = self.client(role).expect(self.sql(k), code, fragment, diagnostic)
        base.require(not any(line.startswith("{") for line in rows), "rejected read exposed JSON data")

    def complete(self, k=A):
        """Privileged fixture transition only, not a Witness/finalization writer."""
        where = predicate(k, WORK)
        self.admin.ok("BEGIN; SELECT version FROM read_core.gates WHERE "+predicate(k, [("domain_id", "domain"), ("cluster_id", "cluster")])+" FOR UPDATE; "
                      "SELECT epoch FROM read_core.coordination_scopes WHERE "+predicate(k, [("domain_id", "domain"), ("scope_id", "scope")])+" FOR UPDATE; "
                      "UPDATE read_core.effects SET version=2 WHERE "+where+"; UPDATE read_core.attempts SET version=1,state='succeeded' WHERE "+where+"; "
                      "INSERT INTO read_core.journal VALUES("+",".join(literal(k[x]) for x in ["domain","placement","operation","effect","attempt"])+",2,'{\"fixture_event\":\"complete\"}'); "
                      "INSERT INTO read_core.completions VALUES("+",".join(literal(k[x]) for x in ["domain","placement","operation","effect","attempt"])+",2,'shared-worker',7,'{\"proof\":\"fixture-only\"}'); COMMIT;")


def authorized(c):
    before = c.inventory()
    for k, role in [(A, "read_a"), (SIBLING, "read_sibling"), (FOREIGN, "read_other_domain")]:
        c.read(k, role)
    c.unchanged(before)


def principal(c):
    before = c.inventory()
    c.read()
    c.deny(A, "read_other_domain", "foreign LOGIN read another scope")
    c.deny(A, "read_unregistered", "unregistered LOGIN read work")
    c.unchanged(before)


def scoped_grants(c):
    before = c.inventory()
    c.deny(SIBLING, diagnostic="sibling scope grant bypassed")
    c.deny(FOREIGN, diagnostic="cross-domain grant bypassed")
    c.unchanged(before)


def worker_binding(c):
    before = c.inventory()
    c.deny(A, "read_other_worker", "principal worker binding bypassed")
    c.deny(dict(A, worker="other-worker"), "read_other_worker", "current holder binding bypassed")
    c.unchanged(before)


def bad_keys(c):
    before = c.inventory()
    changes = [("store", FOREIGN["store"]), ("schema", 2), ("canonicalization", 2), ("domain", FOREIGN["domain"]),
               ("placement", SIBLING["placement"]), ("scope", SIBLING["scope"]), ("cluster", SIBLING["cluster"]),
               ("operation", uid(99)), ("effect", uid(99)), ("plan", SIBLING["plan"]), ("epoch", 8)]
    for name, value in changes:
        c.deny(dict(A, **{name:value}), diagnostic="foreign "+name+" accepted")
    c.unchanged(before)


def absent_ids(c):
    c.complete()
    before = c.inventory()
    missing = dict(A, attempt=uid(999))
    c.read(missing, expected=c.expected(A, uid(999)))
    c.deny(dict(A, effect=uid(999)), diagnostic="missing Effect became an empty success")
    c.unchanged(before)


def expired_closed(c):
    c.complete()
    c.admin.ok("UPDATE read_core.coordination_scopes SET lease_expires_at='2000-01-01'; "
               "UPDATE read_core.gates SET stage='suspended_untrusted',version=3; "
               "UPDATE read_core.physical_clusters SET state='retired'; UPDATE read_core.operations SET state='superseded',version=11;")
    before = c.inventory()
    c.read()
    c.unchanged(before)


def multiple_attempts(c):
    """Do not lose other Attempts when selecting one ID or an absent ID."""
    c.admin.ok("BEGIN; UPDATE read_core.attempts SET state='cancelled' WHERE "+predicate(A,WORK)+"; "
               "UPDATE read_core.effects SET version=3 WHERE "+predicate(A,WORK)+"; "
               "INSERT INTO read_core.attempts VALUES("+",".join(literal(A[x]) for x in ["domain","placement","operation","effect"])+f",'{uid(85)}',0,'verifying'); "
               "INSERT INTO read_core.journal VALUES("+",".join(literal(A[x]) for x in ["domain","placement","operation","effect","attempt"])+",2,'{\"fixture_event\":\"cancel\"}'); "
               "INSERT INTO read_core.journal VALUES("+",".join(literal(A[x]) for x in ["domain","placement","operation","effect"])+f",'{uid(85)}',3,'{{\"fixture_event\":\"next-attempt\"}}'); COMMIT;")
    before = c.inventory()
    for requested in [A["attempt"],uid(85),uid(999)]:
        c.read(dict(A,attempt=requested),expected=c.expected(A,requested))
    c.unchanged(before)


def replace_claim(c, other_worker=False):
    c.complete()
    worker = "other-worker" if other_worker else "shared-worker"
    c.admin.ok("UPDATE read_core.coordination_scopes SET holder_worker_id="+literal(worker)+",epoch=8 WHERE "+predicate(A, [("domain_id","domain"),("scope_id","scope")])+";")
    before = c.inventory()
    c.deny(A, diagnostic="replaced epoch accepted")
    current = dict(A, epoch=8, worker=worker)
    if other_worker:
        c.deny(current, diagnostic="old LOGIN forged new holder key")
    got = c.read(current, "read_other_worker" if other_worker else "read_a")
    base.require(got["completion"]["actor_worker_id"] == "shared-worker" and got["completion"]["actor_epoch"] == 7, "historical actor rewritten")
    c.unchanged(before)


def profiles(c):
    s = c.client()
    before = c.inventory()
    s.ok("SET default_transaction_read_only=off;")
    c.deny(A, diagnostic="writable read profile accepted", code="PRA02")
    s.ok("SET default_transaction_read_only=on; BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;")
    c.deny(A, diagnostic="nonfresh isolation accepted", code="PRA02")
    s.ok("ROLLBACK;")
    c.read()
    c.unchanged(before)


def direct_permissions(c):
    s = c.client()
    before = c.inventory()
    s.ok("SET default_transaction_read_only=off;")
    s.expect("SELECT * FROM read_core.effects;", "42501", "permission denied", "runtime direct read succeeded")
    s.expect("UPDATE read_core.coordination_scopes SET epoch=99;", "42501", "permission denied", "runtime claim DML succeeded")
    s.expect("SET ROLE read_kernel_owner;", "42501", "permission denied", "runtime became owner")
    s.expect("SET SESSION AUTHORIZATION read_other_domain;", "42501", "permission denied", "runtime changed authenticated identity")
    s.ok("SET default_transaction_read_only=on; SET ROLE read_kernel_reader;")
    c.read()
    s.ok("RESET ROLE;")
    c.unchanged(before)


def shadowing(c):
    s = c.client("read_unregistered")
    before = c.inventory()
    s.ok("SET default_transaction_read_only=off; CREATE TEMP TABLE principals(role_oid oid,worker_id text); "
         "CREATE TEMP TABLE scope_grants(role_oid oid,domain_id uuid,placement_id uuid,scope_id uuid); "
         "INSERT INTO principals SELECT oid,'shared-worker' FROM pg_roles WHERE rolname=session_user; "
         f"INSERT INTO scope_grants SELECT oid,'{A['domain']}','{A['placement']}','{A['scope']}' FROM pg_roles WHERE rolname=session_user; "
         "GRANT SELECT ON principals,scope_grants TO read_kernel_owner; "
         "SET search_path=pg_temp,public,pg_catalog; SET default_transaction_read_only=on;")
    c.deny(A, "read_unregistered", "temporary shadow tables bypassed authority")
    c.unchanged(before)


def role_recreated(c):
    role = "read_recreated"
    c.admin.ok(f"CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader TO {role}; "
               f"ALTER ROLE {role} SET default_transaction_read_only=on; INSERT INTO read_security.principals SELECT oid,'shared-worker' FROM pg_roles WHERE rolname='{role}'; "
               f"INSERT INTO read_security.scope_grants SELECT oid,'{A['domain']}','{A['placement']}','{A['scope']}' FROM pg_roles WHERE rolname='{role}';")
    c.read(A, role)
    old_oid = c.admin.value(f"SELECT oid FROM pg_roles WHERE rolname='{role}';")
    c.clients.pop(role).close()
    c.admin.ok(f"DROP ROLE {role}; CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; "
               f"GRANT read_kernel_reader TO {role}; ALTER ROLE {role} SET default_transaction_read_only=on;")
    base.require(c.admin.value(f"SELECT oid FROM pg_roles WHERE rolname='{role}';") != old_oid, "role OID fixture did not change")
    before = c.inventory()
    c.deny(A, role, "recreated role inherited old authority")
    c.unchanged(before)


def relational(c, kind):
    if kind == "scope_fk":
        sql = f"INSERT INTO read_core.placements VALUES('{A['domain']}','{uid(99)}','{uid(33)}','{A['cluster']}','other','other');"
        state, fragment, diagnostic = "23503", "placement_scope_fk", "cross-domain scope FK absent"
    elif kind == "target_unique":
        c.admin.ok(f"INSERT INTO read_core.coordination_scopes VALUES('{A['domain']}','{uid(99)}','shared-worker',7,'2030-01-01');")
        sql = f"INSERT INTO read_core.placements VALUES('{A['domain']}','{uid(99)}','{uid(99)}','{A['cluster']}','workloads','a-one');"
        state, fragment, diagnostic = "23505", "placement_target_unique", "duplicate target admitted"
    elif kind == "scope_unique":
        sql = f"INSERT INTO read_core.placements VALUES('{A['domain']}','{uid(99)}','{A['scope']}','{A['cluster']}','other','other');"
        state, fragment, diagnostic = "23505", "placement_scope_unique", "duplicate scope placement admitted"
    elif kind == "plan_fk":
        sql = f"INSERT INTO read_core.effects VALUES('{A['domain']}','{A['placement']}','{A['operation']}','{uid(99)}','{uid(63)}',1);"
        state, fragment, diagnostic = "23503", "effect_plan_fk", "cross-domain Plan FK absent"
    else:
        sql = "INSERT INTO read_core.completions VALUES("+",".join(literal(A[x]) for x in ["domain","placement","operation","effect"])+f",'{uid(99)}',2,'shared-worker',7,'{{}}');"
        state, fragment, diagnostic = "23503", "completion_attempt_fk", "orphan completion admitted"
    before = c.inventory()
    c.admin.expect(sql, state, fragment, diagnostic)
    c.unchanged(before)


def concurrent(c, claim=False):
    before = c.expected()
    s = c.client()
    holder, reader = c.admin.value("SELECT pg_backend_pid();"), s.value("SELECT pg_backend_pid();")
    c.admin.ok("SELECT pg_advisory_lock(74110,1);")
    locked, thread, outcome = True, None, {}
    try:
        def invoke():
            try:
                outcome["result"] = s.call(c.sql(A))
            except Exception as exc:
                outcome["error"] = str(exc)
        thread = threading.Thread(target=invoke, daemon=True)
        thread.start()
        deadline = time.monotonic()+8
        while time.monotonic() < deadline:
            if c.observer.value(f"SELECT {holder}=ANY(pg_blocking_pids({reader}));") == "t":
                c.observations.append({"barrier":True,"holder":int(holder),"reader":int(reader)})
                break
            if not thread.is_alive():
                raise base.SetupFailure("read completed before barrier: "+str(outcome))
            time.sleep(0.01)
        else:
            raise base.SetupFailure("server barrier missing")
        if claim:
            c.admin.ok("BEGIN; SELECT version FROM read_core.gates WHERE "+predicate(A, [("domain_id","domain"),("cluster_id","cluster")])+" FOR UPDATE; "
                       "UPDATE read_core.coordination_scopes SET holder_worker_id='other-worker',epoch=8 WHERE "+predicate(A, [("domain_id","domain"),("scope_id","scope")])+"; COMMIT;")
        else:
            c.complete()
        after_inventory = c.inventory()
        base.require(c.admin.value("SELECT pg_advisory_unlock(74110,1);") == "t", "barrier unlock failed")
        locked = False
        thread.join(timeout=8)
        if thread.is_alive() or "error" in outcome or "result" not in outcome:
            raise base.SetupFailure("read did not complete: "+str(outcome))
        state, rows = outcome["result"]
        if state != "00000" or len(rows) != 1:
            raise base.SetupFailure("unexpected SQL result after barrier: "+str(outcome))
        got = json.loads(rows[0])
        c.observations.append({"context_effect_version":got["effect"]["version"], "journal_length":len(got["journal"]), "completion":got["completion"] is not None})
        base.require(got == before, "concurrent read mixed snapshots")
        if claim:
            c.deny(A, diagnostic="completed claim replacement left old key readable")
            c.read(dict(A, worker="other-worker", epoch=8), "read_other_worker")
        else:
            c.read()
        c.unchanged(after_inventory)
    finally:
        if locked:
            c.admin.ok("SELECT pg_advisory_unlock(74110,1);")
        if thread:
            thread.join(timeout=5)


CASES = [
    ("authorized", authorized), ("principal", principal), ("scoped_grants", scoped_grants), ("worker_binding", worker_binding),
    ("bad_keys", bad_keys), ("missing_ids", absent_ids), ("multiple_attempts", multiple_attempts), ("expired_closed", expired_closed),
    ("new_epoch", lambda c:replace_claim(c)), ("new_holder", lambda c:replace_claim(c, True)),
    ("profiles", profiles), ("direct_permissions", direct_permissions), ("shadowing", shadowing), ("role_recreated", role_recreated),
    *[(n, lambda c,n=n:relational(c,n)) for n in ["scope_fk","target_unique","scope_unique","plan_fk","completion_fk"]],
    ("completion_race", lambda c:concurrent(c)), ("claim_race", lambda c:concurrent(c, True)),
]


def variant(name, case, diagnostic, needle="", replacement="", post="", edits=None):
    return dict(name=name, case=case, diagnostic=diagnostic, needle=needle, replacement=replacement, post=post,
                edits=edits if edits is not None else ([(needle,replacement)] if needle else []))


MUTANTS = [
    variant("no_login_binding","principal","foreign LOGIN read another scope", "pr.role_oid = SESSION_USER::pg_catalog.regrole::oid AND ",""),
    variant("no_worker_binding","worker_binding","principal worker binding bypassed", " AND pr.worker_id = p_worker", ""),
    variant("no_scope_grant","scoped_grants","sibling scope grant bypassed", " AND acl.placement_id = p_placement AND acl.scope_id = p_scope", ""),
    variant("no_domain_grant","scoped_grants","cross-domain grant bypassed", "acl.domain_id = p_domain AND ", ""),
    variant("no_store_pin","bad_keys","foreign store accepted", "d.store_uuid = p_store AND ", ""),
    variant("no_schema_pin","bad_keys","foreign schema accepted", "d.schema_version = p_schema AND ", ""),
    variant("no_canonicalization_pin","bad_keys","foreign canonicalization accepted", " AND d.canonicalization_version = p_canonicalization", ""),
    variant("no_parent_binding","bad_keys","foreign cluster accepted", "pc.cluster_id = p_cluster AND ", ""),
    variant("no_operation_binding","bad_keys","foreign operation accepted", " AND op.operation_id = p_operation", ""),
    variant("no_effect_binding","bad_keys","foreign effect accepted", " AND ef.effect_id = p_effect", ""),
    variant("no_plan_binding","bad_keys","foreign plan accepted", "     AND ef.plan_id = p_plan;", "     ;"),
    variant("journal_attempt_only","multiple_attempts","exact scoped snapshot lost context/history", "AND j.operation_id = p_operation AND j.effect_id = p_effect;", "AND j.operation_id = p_operation AND j.effect_id = p_effect AND j.attempt_id = p_attempt;"),
    variant("no_current_epoch","new_epoch","replaced epoch accepted", " AND cs.epoch = p_epoch", ""),
    variant("no_current_holder","worker_binding","current holder binding bypassed", "cs.holder_worker_id = p_worker AND ", ""),
    variant("old_snapshot_allowed","profiles","nonfresh isolation accepted", "pg_catalog.current_setting('transaction_isolation') <> 'read committed' OR\n     ", ""),
    variant("writable_profile_allowed","profiles","writable read profile accepted", "pg_catalog.current_setting('transaction_read_only') <> 'on' OR ", ""),
    variant("definer_used_as_caller","authorized","authorized scoped read refused", "SESSION_USER::pg_catalog.regrole::oid", "CURRENT_USER::pg_catalog.regrole::oid"),
    variant("volatile_snapshot","completion_race","concurrent read mixed snapshots", "LANGUAGE plpgsql STABLE SECURITY DEFINER", "LANGUAGE plpgsql VOLATILE SECURITY DEFINER"),
    variant("runtime_select","direct_permissions","runtime direct read succeeded", post="GRANT USAGE ON SCHEMA read_core TO read_kernel_reader; GRANT SELECT ON ALL TABLES IN SCHEMA read_core TO read_kernel_reader;"),
    variant("runtime_claim_dml","direct_permissions","runtime claim DML succeeded", post="GRANT USAGE ON SCHEMA read_core TO read_kernel_reader; GRANT UPDATE(epoch) ON read_core.coordination_scopes TO read_kernel_reader;"),
    variant("unqualified_authority_tables","shadowing","temporary shadow tables bypassed authority", edits=[
        ("FROM read_security.principals pr", "FROM principals pr"),
        ("JOIN read_security.scope_grants acl", "JOIN scope_grants acl")]),
    *[variant("drop_"+constraint,case,diagnostic,post=f"ALTER TABLE read_core.{table} DROP CONSTRAINT {constraint};") for table,constraint,case,diagnostic in [
        ("placements","placement_scope_fk","scope_fk","cross-domain scope FK absent"),
        ("placements","placement_target_unique","target_unique","duplicate target admitted"),
        ("placements","placement_scope_unique","scope_unique","duplicate scope placement admitted"),
        ("effects","effect_plan_fk","plan_fk","cross-domain Plan FK absent"),
        ("completions","completion_attempt_fk","completion_fk","orphan completion admitted")]],
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    initial, source = sources(), SOURCE.read_text()
    stand = base.Stand(out)
    report = {"accepted":False,"base":"4c829cb","image":base.IMAGE,"sources_before":initial,"green":[],"mutants":[]}
    counter, wall, mono = 0, time.time(), time.monotonic()

    def run(name, case, mutated=None, expected=None):
        nonlocal counter
        counter += 1
        changed, post = source, ""
        if mutated:
            for needle,replacement in mutated["edits"]:
                assert changed.count(needle) == 1, "variant anchor: "+name
                changed = changed.replace(needle,replacement)
            post = mutated["post"]
        text = changed+("\n"+post+"\n" if post else "")
        (out/(name+".diff")).write_text("".join(difflib.unified_diff(source.splitlines(True),text.splitlines(True),fromfile=str(SOURCE.relative_to(ROOT)),tofile=name+".sql")))
        instrument = case in ["completion_race","claim_race"]
        c = Case(stand,counter,changed,post,instrument)
        result = {"name":name,"case":case,"expected_oracle_failure":expected,"accepted":False,
                  "variant_sha256":hashlib.sha256(text.encode()).hexdigest(),"applied_api_sha256":c.applied_api_sha256,"instrumented":instrument}
        try:
            try:
                dict(CASES)[case](c)
            except base.OracleFailure as exc:
                result["oracle_failure"] = str(exc)
                if expected is None or not str(exc).startswith(expected):
                    raise
            else:
                if expected:
                    raise base.OracleFailure("variant survived: "+name)
            result["accepted"] = True
            return result
        finally:
            c.close()
            result["observations"] = c.observations
            (out/(name+".json")).write_text(json.dumps({"result":result,"transcript":c.transcript},indent=2)+"\n")

    try:
        stand.up()
        report["postgres_version"], report["image_id"] = stand.version, stand.image["Id"]
        stand.script("postgres","CREATE DATABASE a_prime_test_read_authority_template;")
        stand.script("a_prime_test_read_authority_template",source)
        stand.script("a_prime_test_read_authority_template",fixtures())
        red = MUTANTS[0]
        report["red"] = run("red_no_login_binding",red["case"],red,red["diagnostic"])
        print("RED principal binding: reproduced",flush=True)
        for name,_ in CASES:
            result = run("green_"+name,name)
            report["green"].append(result)
            print(name+": GREEN",flush=True)
        for m in MUTANTS:
            result = run("mutant_"+m["name"],m["case"],m,m["diagnostic"])
            report["mutants"].append(result)
            print(m["name"]+": expected failure",flush=True)
        report["accepted"] = True
    except Exception as exc:
        report["failure"] = str(exc)
    finally:
        report["cleanup"] = stand.down()
        report["commands"] = stand.commands
        report["sources_after"] = sources()
        report["sources_unchanged"] = initial == report["sources_after"]
        report["wall_seconds"], report["monotonic_seconds"] = time.time()-wall,time.monotonic()-mono
        report["host_suspended"] = abs(report["wall_seconds"]-report["monotonic_seconds"]) > 60
        report["accepted"] = report["accepted"] and report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out/"run.json").write_text(json.dumps(report,indent=2)+"\n")
    raise SystemExit(0 if report["accepted"] else 1)


if __name__ == "__main__":
    main()
