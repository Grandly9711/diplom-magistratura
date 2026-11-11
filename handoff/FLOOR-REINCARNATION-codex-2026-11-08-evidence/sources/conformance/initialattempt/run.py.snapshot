#!/usr/bin/env python3
"""Exercise the initial-only SQL writer against typed Go proposals on own PG.

No user endpoint, image pull, UUID aliases, Go DB writer or external I/O. Actual
LOGINs call the API; raw 16-table inventory and existing codec/query check the
committed result. Setup/timeout/checker crashes never count as semantic kills.
"""
import argparse
import copy
import datetime
import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("writer.sql")
PROJECTION = ROOT / "conformance/finalizationstore/postgresql/projection.sql"
CONTEXT = ROOT / "conformance/writecontext/kernel.sql"
spec = importlib.util.spec_from_file_location("initial_projection", PROJECTION.with_suffix(".py"))
projection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(projection)
base = projection.base
ROLE = {"create": "initial_main", "sibling": "initial_sibling", "update": "initial_update", "isolated": "initial_isolated", "foreign": "initial_foreign"}


def sources():
    files = [SOURCE, Path(__file__), PROJECTION, PROJECTION.with_suffix(".py"), CONTEXT, projection.AUTHORITY, Path(projection.TRANSPORT), ROOT / "go.mod"]
    for directory in ["internal/aprime", "internal/adapters/postgresql/finalizationcodec", "conformance/initialattempt/fixture"]:
        files.extend((ROOT / directory).rglob("*.go"))
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(files))}


def functions(source):
    return source.split("-- BEGIN FUNCTIONS\n", 1)[1].split("-- END FUNCTIONS", 1)[0]


def normalized(raw):
    return {t: sorted(rows, key=lambda r: json.dumps(r, sort_keys=True)) for t, rows in raw.items()}


def arguments(d, attempt=None):
    return projection.arguments(d)[:-1] + [10, 0, attempt or d["AttemptID"]]


class Case:
    """Separate privileged setup/raw inspection from actual LOGIN runtime calls."""
    def __init__(self, stand, number, source, post, out, binary, desc, docs, proposals):
        self.stand, self.database = stand, "a_prime_test_initial_" + str(number)
        self.out, self.binary, self.desc, self.docs, self.proposals = out, binary, desc, docs, proposals
        self.sql, self.sessions, self.clients, self.verifications, self.barriers, self.times = [], [], {}, [], [], {}
        stand.script("postgres", "CREATE DATABASE " + self.database + " TEMPLATE a_prime_test_initial_template;")
        stand.script(self.database, "SET ROLE read_kernel_owner;\n" + functions(source) + "\n" + post + "\nRESET ROLE;")
        self.admin, self.observer = self.connect("postgres"), self.connect("postgres")
        self.oids = json.loads(self.admin.value("SELECT jsonb_object_agg(rolname,oid) FROM pg_roles WHERE rolname LIKE 'initial_%';"))
        self.receipts = json.loads(self.admin.value("SELECT jsonb_agg(jsonb_build_object('name',p.proname,'hash',encode(sha256(convert_to(p.prosrc,'UTF8')),'hex'),'owner',p.proowner::regrole::text,'definer',p.prosecdef,'volatility',p.provolatile,'config',p.proconfig,'public_execute',EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),'runtime_execute',has_function_privilege('initial_attempt_writer',p.oid,'EXECUTE')) ORDER BY p.proname) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='write_api';"))
        expected = {n.split(".")[1]: hashlib.sha256(b.encode()).hexdigest() for n, b in re.findall(r"CREATE OR REPLACE FUNCTION (write_api\.\w+)\(.*? AS \$\$(.*?)\$\$;", functions(CONTEXT.read_text()) + functions(source), re.S)}
        base.require(len(self.receipts) == len(expected) == 8, "function receipt inventory mismatch")
        for r in self.receipts:
            base.require(r["hash"] == expected[r["name"]] and r["owner"] == "read_kernel_owner" and not r["public_execute"] and r["config"] == ["search_path=pg_catalog, pg_temp"], "server body/owner/search_path/ACL mismatch")
            base.require(r["runtime_execute"] == (r["name"] == "commit_initial_attempt"), "helper authority exposed")
        self.catalog = json.loads(self.admin.value("SELECT jsonb_build_object('store_unique',EXISTS(SELECT 1 FROM pg_constraint WHERE conname='initial_attempt_store_id_unique'),'triggers',(SELECT jsonb_object_agg(tgname,jsonb_build_object('enabled',tgenabled,'deferrable',tgdeferrable,'deferred',tginitdeferred)) FROM pg_trigger WHERE tgname LIKE 'initial_%'));"))

    def connect(self, role):
        s = base.Session(self.stand, self.database, role, self.sql)
        self.sessions.append(s)
        return s

    def client(self, role):
        if role not in self.clients:
            self.clients[role] = self.connect(role)
        return self.clients[role]

    def close(self):
        for s in reversed(self.sessions):
            s.close()

    def inventory(self):
        tables = projection.TABLES + ["read_security.write_scope_grants"]
        fields = [projection.literal(t) + ",(SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text),'[]') FROM " + t + " t)" for t in tables]
        return normalized(json.loads(self.admin.value("SELECT jsonb_build_object(" + ",".join(fields) + ");")))

    def unchanged(self, before):
        base.require(self.inventory() == before, "initial rejection/rollback changed raw inventory")

    def begin(self, name="create", role=None):
        role = role or ROLE[name]
        self.times[role] = datetime.datetime.fromisoformat(self.admin.value("SELECT clock_timestamp();"))
        s = self.client(role)
        s.ok("BEGIN READ WRITE ISOLATION LEVEL READ COMMITTED; SET LOCAL synchronous_commit=on; SET LOCAL lock_timeout='3s';")
        return s

    def command(self, name="create", attempt=None, args=None):
        return "SELECT write_api.commit_initial_attempt(" + ",".join(projection.literal(v) for v in (args if args is not None else arguments(self.desc[name], attempt))) + ");"

    def accept(self, name="create", attempt=None, role=None):
        s = self.client(role or ROLE[name])
        state, rows = s.call(self.command(name, attempt))
        if state != "00000":
            if state in ["PWC01", "PWC02", "PWC03", "PIA01", "PIA02", "PIA03"]:
                raise base.OracleFailure("valid initial commit refused: " + state)
            raise base.SetupFailure("unexpected initial SQL failure: " + state + " " + s.error)
        return rows

    def deny(self, name="create", attempt=None, role=None, args=None, code="PIA02", diagnostic="invalid initial commit accepted", fragment="initial attempt"):
        s = self.client(role or ROLE[name])
        rows = s.expect(self.command(name, attempt, args), code, fragment, diagnostic)
        base.require(not any(r.startswith("{") for r in rows), "initial rejection exposed result")

    def read(self, name="create", recorded=False, attempt=None, closed=False):
        d = copy.deepcopy(self.desc[name])
        if attempt:
            d["AttemptID"] = attempt
        s = self.connect(ROLE[name])
        s.ok("BEGIN READ ONLY ISOLATION LEVEL READ COMMITTED;")
        text = s.value("SELECT read_api.load_finalization_document(" + ",".join(projection.literal(v) for v in projection.arguments(d)) + ");")
        s.ok("COMMIT;")
        path = self.out / ("document-" + str(len(self.verifications)) + ".json")
        path.write_text(text + "\n")
        cmd = [str(self.binary), "-mode", "verify", "-case", name, "-file", str(path)]
        if recorded:
            cmd.append("-recorded")
        if attempt:
            cmd += ["-attempt", attempt]
        if closed:
            cmd.append("-closed")
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        self.verifications.append({"command": cmd, "path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr})
        if run.returncode not in [0, 1] or any(t in run.stderr for t in ["panic:", "DATA RACE", "test timed out"]):
            raise base.SetupFailure("typed checker crashed")
        if run.returncode == 1 and not run.stderr.startswith(("decode: ", "query: ", "materialization differs from typed initial proposal")):
            raise base.SetupFailure("typed checker failed for unrelated reason: " + run.stderr)
        if run.returncode == 0 and (run.stdout != "verified " + name + "\n" or run.stderr):
            raise base.SetupFailure("typed checker did not confirm the selected fixture")
        base.require(run.returncode == 0 and run.stdout == "verified " + name + "\n" and not run.stderr, "initial SQL read differs from typed proposal")

    def committed(self, before, name="create", role=None, attempt=None):
        role, attempt = role or ROLE[name], attempt or self.desc[name]["AttemptID"]
        after, expected = self.inventory(), copy.deepcopy(before)
        d, doc = self.desc[name], copy.deepcopy(self.proposals[name])
        identity = d["Key"]["Identity"]
        chain = {"domain_id": d["Key"]["Scope"]["ControlDomainID"], "placement_id": d["Key"]["Scope"]["PlacementID"], "operation_id": identity["OperationID"], "effect_id": identity["EffectID"]}
        match = lambda row: all(row[k] == v for k, v in chain.items())
        rows = [r for r in expected["read_core.effects"] if match(r)]
        base.require(len(rows) == 1 and rows[0]["version"] == 0, "test expected a fresh Effect")
        rows[0]["version"] = 1
        doc["effect"]["Attempts"][0]["ID"] = attempt
        doc["journal"][0]["AttemptID"] = attempt
        for table, row in projection.rows(doc):
            if table == "attempts":
                expected["read_core.attempts"].append(row)
            elif table == "journal":
                actual = [r for r in after["read_core.journal"] if match(r) and r["attempt_id"] == attempt]
                base.require(len(actual) == 1, "initial commit footprint differs")
                payload = actual[0]["payload"]
                base.require(set(payload) == {"actor_worker_id", "actor_epoch", "actor_role_oid", "recorded_at"}, "initial audit payload shape differs")
                timestamp = datetime.datetime.fromisoformat(payload["recorded_at"])
                now = datetime.datetime.fromisoformat(self.admin.value("SELECT clock_timestamp();"))
                base.require(self.times[role] <= timestamp <= now, "initial audit time outside server interval")
                row["payload"] = {"actor_worker_id": d["Key"]["WorkerID"], "actor_epoch": d["Key"]["Epoch"], "actor_role_oid": self.oids[role], "recorded_at": payload["recorded_at"]}
                expected["read_core.journal"].append(row)
        base.require(after == normalized(expected), "initial commit footprint differs")

    def wait(self, holder, runtime, sql):
        hp, rp = int(holder.value("SELECT pg_backend_pid();")), int(runtime.value("SELECT pg_backend_pid();"))
        result = {}
        def invoke():
            try:
                result["state"], result["rows"] = runtime.call(sql)
                result["error"] = runtime.error
            except Exception as exc:
                result["exception"] = exc
        thread = threading.Thread(target=invoke)
        thread.start()
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if self.observer.value(f"SELECT {hp}=ANY(pg_blocking_pids({rp}));") == "t":
                self.barriers.append({"holder": hp, "waiter": rp})
                return thread, result
            if not thread.is_alive():
                break
            time.sleep(0.01)
        holder.ok("ROLLBACK;"); thread.join(4)
        raise base.SetupFailure("initial writer server barrier absent")


def ready(c, name="create", closed=False):
    if closed:
        c.admin.ok("UPDATE read_core.gates SET stage='closed',version=version+1;")
    before = c.inventory()
    c.read(name, closed=closed)
    s = c.begin(name); c.accept(name); s.ok("COMMIT;")
    c.committed(before, name); c.read(name, True, closed=closed)


def rollback(c):
    before = c.inventory()
    s = c.begin(); c.accept(); c.read(); s.ok("ROLLBACK;")
    c.unchanged(before); c.read()


def rejection(c, sql="", name="create", code="PIA02", fragment="initial attempt", diagnostic="invalid stored context accepted", args=None):
    if sql:
        c.admin.ok(sql)
    before = c.inventory()
    s = c.begin(name); c.deny(name, args=args, code=code, fragment=fragment, diagnostic=diagnostic); s.ok("ROLLBACK;")
    c.unchanged(before)


def authorization(c):
    before = c.inventory()
    for role in ["initial_foreign", "initial_no_write"]:
        s = c.begin(role=role); c.deny(role=role, code="PWC02", fragment="write context key or authority rejected", diagnostic="foreign initial writer accepted"); s.ok("ROLLBACK;")
    for role in ["initial_read_only", "initial_context_only"]:
        s = c.begin(role=role); c.deny(role=role, code="42501", fragment="permission denied", diagnostic="reader/checkpoint role became writer"); s.ok("ROLLBACK;")
    c.unchanged(before)


def bad_plan(c):
    rejection(c, "UPDATE read_core.plans SET payload=jsonb_set(payload,'{Kind}','\"unsupported\"');", diagnostic="malformed Plan accepted")


def malformed_json(c):
    original = {k: c.docs["create"]["plan"][k] for k in ["Intent", "Kind", "Precondition"]}
    variants = [None, [], "invalid", dict(original, Extra="field")]
    for path, value in [(('Intent', 'IntentRevision'), None), (('Intent', 'IntentRevision'), 9223372036854775808),
                        (('Intent', 'Target', 'Name'), 'bad_name'), (('Precondition', 'UID'), 'unexpected'),
                        (('Precondition', 'ObservationRef'), '')]:
        bad = copy.deepcopy(original); target = bad
        for k in path[:-1]:
            target = target[k]
        target[path[-1]] = value; variants.append(bad)
    key = c.desc["create"]["Key"]
    where = " WHERE domain_id=" + projection.literal(key["Scope"]["ControlDomainID"]) + " AND plan_id=" + projection.literal(key["Identity"]["PlanID"]) + ";"
    for bad in variants:
        c.admin.ok("UPDATE read_core.plans SET payload=" + base.literal(json.dumps(bad)) + "::jsonb" + where)
        rejection(c, diagnostic="malformed JSON Plan accepted")
    c.admin.ok("UPDATE read_core.plans SET payload=" + projection.literal(original) + "::jsonb" + where)
    ready(c)


def request_bindings(c):
    before = c.inventory()
    for index, value, code, fragment, diagnostic in [
        (12, 11, "PWC03", "write context eligibility rejected", "stale Operation CAS accepted"),
        (12, None, "PWC02", "write context key or authority rejected", "NULL Operation CAS accepted"),
        (13, 1, "PIA01", "initial attempt profile rejected", "noninitial profile accepted"),
        (14, None, "PIA01", "initial attempt profile rejected", "NULL AttemptID accepted"),
        (8, 8, "PWC03", "write context eligibility rejected", "stale claim accepted")]:
        args = arguments(c.desc["create"]); args[index] = value
        s = c.begin(); c.deny(args=args, code=code, fragment=fragment, diagnostic=diagnostic); s.ok("ROLLBACK;")
        c.unchanged(before)
    ready(c)


def expired_before(c):
    scope = c.desc["create"]["Key"]["Scope"]
    where = " WHERE domain_id=" + projection.literal(scope["ControlDomainID"]) + " AND scope_id=" + projection.literal(scope["CoordinationID"])
    expiry = c.admin.value("SELECT lease_expires_at FROM read_core.coordination_scopes" + where + ";")
    rejection(c, "UPDATE read_core.coordination_scopes SET lease_expires_at='2000-01-01'" + where + ";", code="PWC03", fragment="write context eligibility rejected", diagnostic="expired initial lease accepted")
    c.admin.ok("UPDATE read_core.coordination_scopes SET lease_expires_at=" + projection.literal(expiry) + where + ";")
    ready(c)


def history(c):
    row = next(row for table, row in projection.rows(c.proposals["create"]) if table == "attempts")
    row["attempt_id"], row["number"] = "00000000-0000-4000-8000-000000009999", 2
    c.admin.ok(projection.insert("read_core.attempts", row))
    rejection(c, code="PIA03", fragment="initial attempt history is not empty", diagnostic="nonempty zero-version history accepted")


def fault(c):
    c.admin.ok("CREATE FUNCTION public.initial_fault() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'fixture journal failure' USING ERRCODE='PIF01'; END $$; CREATE TRIGGER fixture_journal_fault BEFORE INSERT ON read_core.journal FOR EACH ROW EXECUTE FUNCTION public.initial_fault();")
    before = c.inventory()
    s = c.begin(); s.ok("SAVEPOINT before_initial;")
    c.deny(code="PIF01", fragment="fixture journal failure", diagnostic="journal fault was hidden")
    s.ok("ROLLBACK TO SAVEPOINT before_initial; COMMIT;")
    c.unchanged(before); c.read()
    c.admin.ok("DROP TRIGGER fixture_journal_fault ON read_core.journal; DROP FUNCTION public.initial_fault();")
    s = c.begin(); c.accept(); s.ok("COMMIT;"); c.committed(before); c.read(recorded=True)


def duplicate(c):
    before = c.inventory()
    s = c.begin(); c.accept(); s.ok("COMMIT;"); c.committed(before)
    before = c.inventory()
    s = c.begin("sibling"); c.deny("sibling", attempt=c.desc["create"]["AttemptID"], code="PIA03", fragment="initial attempt conflict", diagnostic="store-wide AttemptID reused"); s.ok("ROLLBACK;")
    c.unchanged(before); c.read(recorded=True); c.read("sibling")


def foreign_store(c):
    for name in ["create", "foreign"]:
        before = c.inventory(); s = c.begin(name); c.accept(name); s.ok("COMMIT;")
        c.committed(before, name); c.read(name, True)


def repeated(c):
    before = c.inventory(); s = c.begin(); c.accept(); s.ok("COMMIT;"); c.committed(before)
    rejection(c, code="PWC03", fragment="write context eligibility rejected", diagnostic="committed request replay returned success")


def race(c, commit):
    before = c.inventory()
    holder = c.begin(); c.accept()
    peer = c.begin(role="initial_twin")
    second = "00000000-0000-4000-8000-000000008888"
    thread, result = c.wait(holder, peer, c.command(attempt=second))
    holder.ok("COMMIT;" if commit else "ROLLBACK;"); thread.join(4)
    if "exception" in result:
        raise result["exception"]
    if commit:
        base.require(result.get("state") == "PWC03", "stale concurrent initial attempt was not refused")
        peer.ok("ROLLBACK;"); c.committed(before); c.read(recorded=True)
    else:
        base.require(result.get("state") == "00000", "rollback winner did not allow pending initial attempt")
        peer.ok("COMMIT;"); c.committed(before, role="initial_twin", attempt=second); c.read(recorded=True, attempt=second)


def late_unique_wait(c):
    d = c.desc["isolated"]; scope = d["Key"]["Scope"]
    c.admin.ok("UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '1 second' WHERE domain_id=" + projection.literal(scope["ControlDomainID"]) + " AND scope_id=" + projection.literal(scope["CoordinationID"]) + ";")
    before = c.inventory()
    holder = c.begin(); c.accept()
    peer = c.begin("isolated")
    thread, result = c.wait(holder, peer, c.command("isolated", c.desc["create"]["AttemptID"]))
    where = "domain_id=" + projection.literal(scope["ControlDomainID"]) + " AND scope_id=" + projection.literal(scope["CoordinationID"])
    try:
        c.observer.expect("SELECT 1 FROM read_core.effects WHERE domain_id=" + projection.literal(scope["ControlDomainID"]) + " AND effect_id=" + projection.literal(d["Key"]["Identity"]["EffectID"]) + " FOR UPDATE NOWAIT;", "55P03", "could not obtain lock", "waiter had not acquired its Effect lock")
        if c.observer.value("SELECT clock_timestamp()<lease_expires_at FROM read_core.coordination_scopes WHERE " + where + ";") != "t":
            raise base.SetupFailure("unique wait did not start with live lease")
        deadline = time.monotonic() + 2
        while c.observer.value("SELECT clock_timestamp()>lease_expires_at FROM read_core.coordination_scopes WHERE " + where + ";") != "t":
            if time.monotonic() > deadline:
                raise base.SetupFailure("lease did not expire at unique wait")
            time.sleep(0.01)
    finally:
        holder.ok("ROLLBACK;"); thread.join(4)
    if "exception" in result:
        raise result["exception"]
    if result.get("state") == "00000":
        peer.ok("COMMIT;")
        raise base.OracleFailure("expired lease after unique wait committed")
    if result.get("state") != "PWC03":
        raise base.SetupFailure("wrong unique-wait failure: " + str(result))
    peer.ok("ROLLBACK;"); c.unchanged(before)


def commit_profile(c, immediate=False):
    before = c.inventory(); s = c.begin(); c.accept()
    if immediate:
        s.ok("SET CONSTRAINTS ALL IMMEDIATE; SET LOCAL synchronous_commit=off; COMMIT;")
        c.committed(before); c.read(recorded=True)
    else:
        s.ok("SET LOCAL synchronous_commit=off;")
        s.expect("COMMIT;", "PIA04", "initial attempt commit profile rejected", "post-call unsafe commit profile accepted")
        c.unchanged(before); c.read()


def immutable(c, truncate=False):
    ready(c)
    before = c.inventory()
    if truncate:
        c.admin.expect("TRUNCATE read_core.journal;", "55000", "initial journal is append-only", "journal TRUNCATE accepted")
    else:
        c.admin.expect("UPDATE read_core.journal SET payload='{}';", "55000", "initial journal is append-only", "journal UPDATE accepted")
        c.admin.expect("DELETE FROM read_core.journal;", "55000", "initial journal is append-only", "journal DELETE accepted")
    c.unchanged(before)


def backend_abort(c):
    before = c.inventory(); s = c.begin(); pid = s.value("SELECT pg_backend_pid();"); c.accept()
    base.require(c.admin.value("SELECT pg_terminate_backend(" + pid + ");") == "t", "could not terminate own pending backend")
    deadline = time.monotonic() + 2
    while c.admin.value("SELECT count(*) FROM pg_stat_activity WHERE pid=" + pid + ";") != "0":
        if time.monotonic() > deadline:
            raise base.SetupFailure("terminated backend did not exit")
        time.sleep(0.01)
    c.unchanged(before); c.read()


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("--output", type=Path, required=True)
    out = p.parse_args().output.resolve(); out.mkdir(parents=True, exist_ok=False)
    initial, source = sources(), SOURCE.read_text()
    for path in initial:
        target = out / "sources" / (path + ".snapshot"); target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes((ROOT / path).read_bytes())
    stand = base.Stand(out)
    report = {"accepted": False, "base": "66ff68c", "sources_before": initial, "green": [], "mutants": [], "image": base.IMAGE}
    start, wall, number = time.monotonic(), time.time(), 0
    try:
        with tempfile.TemporaryDirectory(prefix="aprime-initial-tool-") as temp:
            binary = Path(temp) / "fixture"
            cmd = ["go", "build", "-buildvcs=false", "-o", str(binary), "./conformance/initialattempt/fixture"]
            built = subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, GOCACHE="/tmp/diplom-go-cache"), capture_output=True, text=True, timeout=60)
            report["build"] = {"command": cmd, "exit_code": built.returncode, "stdout": built.stdout, "stderr": built.stderr}
            if built.returncode:
                raise base.SetupFailure("typed fixture did not build")
            generated = subprocess.run([str(binary), "-mode", "generate", "-dir", str(out / "fixtures")], capture_output=True, text=True, timeout=10)
            if generated.returncode:
                raise base.SetupFailure("typed fixture generation failed: " + generated.stderr)
            desc = {d["Name"]: d for d in json.loads((out / "fixtures/descriptors.json").read_text())}
            docs = {n: json.loads((out / "fixtures" / (n + ".json")).read_text()) for n in desc}
            proposals = {n: json.loads((out / "fixtures" / (n + "-proposed.json")).read_text()) for n in desc}
            stand.up(); report["postgres_version"], report["container"] = stand.version, stand.name
            stand.script("postgres", "CREATE DATABASE a_prime_test_initial_template;")
            for path in [projection.AUTHORITY, PROJECTION, CONTEXT, SOURCE]:
                stand.script("a_prime_test_initial_template", path.read_text())
            seed = "BEGIN;"
            for name in desc:
                seed += "".join(projection.insert("read_core." + t, r) for t, r in projection.rows(docs[name]))
            seed += "UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '1 hour';"
            enroll = [(ROLE[n], n, True, True) for n in desc] + [("initial_twin", "create", True, True), ("initial_no_write", "create", True, False), ("initial_read_only", "create", False, False), ("initial_context_only", "create", False, True)]
            for role, name, writer, grant in enroll:
                d = desc[name]; k = d["Key"]; s = k["Scope"]
                seed += "CREATE ROLE " + role + " LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader TO " + role + "; ALTER ROLE " + role + " SET default_transaction_read_only=on; ALTER ROLE " + role + " SET idle_in_transaction_session_timeout='10s';"
                seed += "GRANT " + ("initial_attempt_writer" if writer else "write_context_caller" if role == "initial_context_only" else "read_kernel_reader") + " TO " + role + ";"
                seed += "INSERT INTO read_security.principals VALUES(" + projection.literal(role) + "::regrole::oid," + projection.literal(k["WorkerID"]) + ");"
                values = projection.literal(role) + "::regrole::oid," + ",".join(projection.literal(s[n]) for n in ["ControlDomainID", "PlacementID", "CoordinationID"])
                seed += "INSERT INTO read_security.scope_grants VALUES(" + values + ");"
                if grant:
                    seed += "INSERT INTO read_security.write_scope_grants VALUES(" + values + ");"
            stand.script("a_prime_test_initial_template", seed + "COMMIT;")
            cases = {"create": ready, "update": lambda c: ready(c, "update"), "closed": lambda c: ready(c, closed=True), "rollback": rollback,
                     "authorization": authorization, "plan_shape": bad_plan, "malformed_json": malformed_json,
                     "request_bindings": request_bindings, "expired_before": expired_before,
                     "intent": lambda c: rejection(c, "UPDATE read_core.operations SET accepted_intent=jsonb_set(accepted_intent,'{IntentRef}','\"changed\"');", diagnostic="accepted Intent mismatch accepted"),
                     "placement": lambda c: rejection(c, "UPDATE read_core.placements SET deployment='changed' WHERE domain_id=" + projection.literal(c.desc["create"]["Key"]["Scope"]["ControlDomainID"]) + " AND placement_id=" + projection.literal(c.desc["create"]["Key"]["Scope"]["PlacementID"]) + ";", diagnostic="placement mismatch accepted"),
                     "cancel": lambda c: rejection(c, "UPDATE read_core.operations SET cancel_requested=true;", diagnostic="cancelled work accepted"),
                     "superseded": lambda c: rejection(c, "UPDATE read_core.operations SET superseded=true;", diagnostic="superseded work accepted"),
                     "zero_history": history, "journal_failure": fault, "duplicate": duplicate, "foreign_store": foreign_store,
                     "repeated": repeated, "commit_race": lambda c: race(c, True), "rollback_race": lambda c: race(c, False),
                     "late_unique_wait": late_unique_wait, "commit_profile": commit_profile,
                     "profile_boundary": lambda c: commit_profile(c, True), "immutable": immutable, "truncate": lambda c: immutable(c, True), "backend_abort": backend_abort}
            append_start, append_end = source.index("  INSERT INTO read_core.journal("), source.index("  -- Unique-index/FK")
            final = "  PERFORM write_api.lock_attempt_context(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,p_operation_version,1);"
            writer_start = source.index("CREATE OR REPLACE FUNCTION write_api.commit_initial_attempt(")
            history_start, history_end = source.index("  IF EXISTS(SELECT 1 FROM read_core.attempts", writer_start), source.index("  INSERT INTO read_core.attempts(", writer_start)
            mutants = [
                ("no_journal", "create", [(source[append_start:append_end], "")], "", "initial commit footprint differs"),
                ("wrong_state", "create", [("p_attempt,0,'proposed',1", "p_attempt,0,'denied',1")], "", "initial commit footprint differs"),
                ("wrong_dispatch", "create", [("1,'not_committed',zero_basis", "1,'may_have_been_sent',zero_basis")], "", "initial commit footprint differs"),
                ("wrong_input", "create", [("jsonb_build_object('Event','','Basis'", "jsonb_build_object('Event','guard_allow','Basis'")], "", "initial commit footprint differs"),
                ("wrong_attempt_version", "create", [("p_attempt,0,'proposed'", "p_attempt,1,'proposed'")], "", "initial commit footprint differs"),
                ("no_effect_increment", "create", [("SET version=version+1", "SET version=version")], "", "valid initial commit refused: PWC03"),
                ("ignored_operation_cas", "request_bindings", [("p_plan,p_operation_version,p_effect_version);", "p_plan,10,p_effect_version);"), ("p_plan,p_operation_version,1);", "p_plan,10,1);")], "", "stale Operation CAS accepted"),
                ("no_intent_match", "intent", [("intent IS DISTINCT FROM content->'Intent'", "false")], "", "accepted Intent mismatch accepted"),
                ("no_plan_validation", "plan_shape", [("NOT write_api.initial_plan_valid(content)", "false")], "", "malformed Plan accepted"),
                ("no_placement_match", "placement", [("AND pc.cluster_identity=target_value->>'ClusterIdentity' AND pl.namespace=target_value->>'Namespace' AND pl.deployment=target_value->>'Name'", "")], "", "placement mismatch accepted"),
                ("no_empty_history", "zero_history", [(source[history_start:history_end], "")], "", "nonempty zero-version history accepted"),
                ("no_cancel_check", "cancel", [("AND NOT op.cancel_requested AND NOT op.superseded", "AND NOT op.superseded")], "", "cancelled work accepted"),
                ("no_superseded_check", "superseded", [("AND NOT op.cancel_requested AND NOT op.superseded", "AND NOT op.cancel_requested")], "", "superseded work accepted"),
                ("scope_local_ids", "duplicate", [], "ALTER TABLE read_core.attempts DROP CONSTRAINT initial_attempt_store_id_unique;", "store-wide AttemptID reused"),
                ("no_final_check", "late_unique_wait", [(final, "  -- omitted final checkpoint")], "", "expired lease after unique wait committed"),
                ("wrong_actor_epoch", "create", [("'actor_epoch',p_epoch,", "'actor_epoch',p_epoch+1,")], "", "initial commit footprint differs"),
                ("definer_as_actor", "create", [("'actor_role_oid',SESSION_USER::", "'actor_role_oid',CURRENT_USER::")], "", "initial commit footprint differs"),
                ("mutable_journal", "immutable", [], "DROP TRIGGER initial_journal_rows ON read_core.journal;", "journal UPDATE accepted"),
                ("truncate_journal", "truncate", [], "DROP TRIGGER initial_journal_truncate ON read_core.journal;", "journal TRUNCATE accepted"),
                ("no_commit_profile_guard", "commit_profile", [], "DROP TRIGGER initial_commit_profile ON read_core.attempts;", "post-call unsafe commit profile accepted"),
            ]
            def run(name, case, edits=(), post="", expected=None):
                nonlocal number
                text = source
                for old, new in edits:
                    if text.count(old) != 1:
                        raise base.SetupFailure("initial mutation anchor changed: " + name)
                    text = text.replace(old, new)
                number += 1; directory = out / name; directory.mkdir()
                c = Case(stand, number, text, post, directory, binary, desc, docs, proposals)
                result = {"name": name, "case": case, "accepted": False, "expected_oracle_failure": expected, "sql_sha256": hashlib.sha256(text.encode()).hexdigest(), "post": post, "receipts": c.receipts, "catalog": c.catalog}
                (directory / "writer.sql.snapshot").write_text(text)
                (directory / "variant.diff").write_text("".join(difflib.unified_diff(source.splitlines(True), text.splitlines(True), fromfile="writer.sql", tofile=name)))
                try:
                    try:
                        cases[case](c)
                    except base.OracleFailure as exc:
                        result["oracle_failure"] = str(exc)
                        if expected is None or not str(exc).startswith(expected):
                            raise
                    else:
                        if expected:
                            raise base.OracleFailure("initial variant survived: " + name)
                    result["accepted"] = True
                    return result
                finally:
                    c.close(); result["verifications"], result["barriers"] = c.verifications, c.barriers
                    (directory / "case.json").write_text(json.dumps({"result": result, "sql": c.sql}, indent=2) + "\n")
            first = mutants[0]
            report["red"] = run("red_without_genesis", first[1], first[2], first[3], first[4])
            for name, case, edits, post, diagnostic in mutants:
                report["mutants"].append(run("mutant_" + name, case, edits, post, diagnostic))
            for case in cases:
                report["green"].append(run("green_" + case, case))
            report["accepted"] = True
    except Exception as exc:
        report["error"] = repr(exc)
    finally:
        report["cleanup"] = stand.down(); report["commands"] = stand.commands
        report["sources_after"] = sources(); report["sources_unchanged"] = initial == report["sources_after"]
        report["seconds"] = time.monotonic() - start
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 5
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ["accepted", "error", "cleanup", "seconds"]} | {"green": len(report["green"]), "mutants": len(report["mutants"])}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
