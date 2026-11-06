#!/usr/bin/env python3
"""Assemble codec v1 from scoped SQL rows and check it against Go proposals.

NEW output only; no external endpoint, historical production schema, downloads,
or writer credentials. A fresh pinned Docker PostgreSQL owns all fixture rows.
Actual LOGIN authority is enforced by the previous kernel. Local Go verification
uses its unchanged codec/query; it is not a database/sql runtime adapter or crypto.
"""

import argparse
import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time


ROOT = Path(__file__).resolve().parents[3]
TRANSPORT = ROOT / "conformance/operationstore/postgresql/check.py"
spec = importlib.util.spec_from_file_location("projection_stand", TRANSPORT)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
SOURCE = Path(__file__).with_suffix(".sql")
AUTHORITY = SOURCE.with_name("authority.sql")
HELPER = "conformance/readprojection/fixture"
SIGNATURE = "uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,uuid"
NO_AUTH = ("  PERFORM read_api.inspect_effect(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,\n    p_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,p_attempt);", "  PERFORM 1; -- weakened authority")
MUTANTS = [
    ("no_authority", "authority", NO_AUTH),
    ("journal_order", "documents", ("ORDER BY j.seq)", "ORDER BY j.seq DESC)")),
    ("journal_selected_only", "documents", ("j.effect_id=p_effect;", "j.effect_id=p_effect AND j.attempt_id=p_attempt;")),
    ("attempt_order", "documents", ("ORDER BY a.number)", "ORDER BY a.number DESC)")),
    ("canonicalization", "documents", ("'CanonicalizationVersion',d.canonicalization_version", "'CanonicalizationVersion',d.schema_version")),
    ("current_actor", "documents", ("'WorkerID',c.actor_worker_id,'Epoch',c.actor_epoch", "'WorkerID',p_worker,'Epoch',p_epoch")),
    ("operation_flags", "documents", ("'CancelRequested',o.cancel_requested,'Superseded',o.superseded", "'CancelRequested',false,'Superseded',false")),
    ("repair_accepted_intent", "intent_damage", ("'Intent',o.accepted_intent", "'Intent',pn.payload->'Intent'")),
    ("repair_checked_digest", "digest_damage", ("'CheckedContentDigest',sc.checked_content_digest", "'CheckedContentDigest',v.content_digest")),
    ("repair_checked_proof", "proof_damage", ("'CheckedVerificationRef',sc.verification_id", "'CheckedVerificationRef',c.verification_id")),
    ("current_operation_cas", "documents", ("'ExpectedOperationVersion',c.expected_operation_version", "'ExpectedOperationVersion',(doc->'operation'->>'Version')::bigint")),
    ("foreign_journal", "documents", ("j.domain_id=p_domain AND j.placement_id=p_placement", "j.placement_id=p_placement")),
    ("create_for_update", "documents", ("'Kind',pn.payload->'Kind'", "'Kind','create'")),
    ("volatile_snapshot", "completion_race", ("LANGUAGE plpgsql STABLE SECURITY DEFINER", "LANGUAGE plpgsql VOLATILE SECURITY DEFINER")),
]
TABLES = ["read_core." + t for t in ["control_domains", "physical_clusters", "gates", "coordination_scopes", "placements",
          "operations", "plans", "effects", "attempts", "journal", "completions", "projection_verifications", "projection_signature_checks"]]
TABLES += ["read_security.principals", "read_security.scope_grants"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    paths = [Path(__file__).resolve(), SOURCE, AUTHORITY, TRANSPORT, ROOT / "go.mod"]
    for directory in ["internal/aprime", "internal/adapters/postgresql/finalizationcodec", HELPER]:
        paths.extend(sorted((ROOT / directory).rglob("*.go")))
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in paths}


def literal(value):
    if isinstance(value, (dict, list)):
        return base.literal(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
    if isinstance(value, bool):
        return "true" if value else "false"
    return base.literal(value)


def insert(table, row, update=False):
    columns = list(row)
    sql = "INSERT INTO " + table + "(" + ",".join(columns) + ") VALUES(" + ",".join(literal(row[c]) for c in columns) + ")"
    if update:
        key = ["domain_id", "placement_id", "operation_id", "effect_id"]
        if table.endswith("attempts"):
            key.append("attempt_id")
        sql += " ON CONFLICT(" + ",".join(key) + ") DO UPDATE SET " + ",".join(c + "=excluded." + c for c in columns if c not in key)
    else:
        sql += " ON CONFLICT DO NOTHING"
    return sql + ";"


def rows(doc):
    """Operator codec input -> separate scalar rows; no whole document column."""
    key, gate, op, plan, ef = doc["key"], doc["gate"], doc["operation"], doc["plan"], doc["effect"]
    scope, store, identity = key["Scope"], key["Store"], key["Identity"]
    domain, placement, coordination = scope["ControlDomainID"], scope["PlacementID"], scope["CoordinationID"]
    chain = {"domain_id": domain, "placement_id": placement, "operation_id": identity["OperationID"], "effect_id": identity["EffectID"]}
    result = [
        ("control_domains", {"domain_id": domain, "store_uuid": store["UUID"], "schema_version": store["SchemaVersion"], "canonicalization_version": store["CanonicalizationVersion"]}),
        ("physical_clusters", {"domain_id": domain, "cluster_id": gate["Key"]["Cluster"], "cluster_identity": doc["placement"]["ClusterIdentity"], "state": "retired" if gate["Stage"] == "suspended_untrusted" else "active"}),
        ("gates", {"domain_id": domain, "cluster_id": gate["Key"]["Cluster"], "version": gate["Generation"]["Version"], "stage": gate["Stage"],
                   "admission_epoch": gate["Generation"]["AdmissionEpoch"], "profile_ref": gate["ProfileRef"], "scope_set_version": gate["ScopeSetVersion"],
                   "marker_tail": gate["MarkerTail"], "use_ledger_version": gate["UseLedgerVersion"], "closure": gate["Closure"], "incident_ref": gate["IncidentRef"]}),
        ("coordination_scopes", {"domain_id": domain, "scope_id": coordination, "holder_worker_id": key["WorkerID"], "epoch": key["Epoch"], "lease_expires_at": "2000-01-01T00:00:00Z"}),
        ("placements", {"domain_id": domain, "placement_id": placement, "scope_id": coordination, "cluster_id": gate["Key"]["Cluster"], "namespace": doc["placement"]["Namespace"], "deployment": doc["placement"]["Deployment"]}),
        ("operations", {"domain_id": domain, "placement_id": placement, "operation_id": op["ID"], "version": op["Version"], "state": op["State"],
                        "cancel_requested": op["CancelRequested"], "superseded": op["Superseded"], "accepted_intent": op["Intent"]}),
        ("plans", {"domain_id": domain, "placement_id": placement, "operation_id": identity["OperationID"], "plan_id": identity["PlanID"],
                   "payload": {k: plan[k] for k in ["Intent", "Kind", "Precondition"]}}),
        ("effects", dict(chain, plan_id=identity["PlanID"], version=ef["Version"])),
    ]
    for a in ef["Attempts"]:
        result.append(("attempts", dict(chain, attempt_id=a["ID"], version=a["Version"], state=a["State"], number=a["Number"], dispatch=a["Dispatch"],
            guard_basis=a["Guard"], reservation_ref=a["ReservationRef"], command_basis=a["Command"], receipt_basis=a["Receipt"], outcome_basis=a["Outcome"])))
    for j in doc["journal"]:
        result.append(("journal", dict(chain, attempt_id=j["AttemptID"], seq=j["EffectVersion"], payload={}, kind=j["Kind"],
            attempt_version=j["AttemptVersion"], input_value=j["Input"])))
    r = doc["record"]
    if r is not None:
        command = r["Command"]
        binding = dict(chain, attempt_id=command["AttemptID"])
        result += [
            ("projection_verifications", dict(binding, verification_id=command["VerificationRef"], kind=r["Outcome"]["Kind"], content_digest=r["ContentDigest"])),
            ("projection_signature_checks", dict(binding, check_id=r["SignatureCheckRef"], verification_id=r["CheckedVerificationRef"], checked_content_digest=r["CheckedContentDigest"])),
            ("completions", dict(binding, version=r["EffectVersion"], actor_worker_id=r["WorkerID"], actor_epoch=r["Epoch"], payload={},
                completion_id=command["ID"], expected_operation_version=command["ExpectedOperationVersion"], expected_effect_version=command["ExpectedEffectVersion"],
                expected_attempt_version=command["ExpectedAttemptVersion"], expected_attempt_state=command["ExpectedAttemptState"], verification_id=command["VerificationRef"],
                check_id=r["SignatureCheckRef"], attempt_version=r["AttemptVersion"], state=r["State"], committed_at=r["CommittedAt"])),
        ]
    return result


def api(source):
    return source.split("-- BEGIN PROJECTION API\n", 1)[1].split("-- END PROJECTION API", 1)[0]


def arguments(d, missing=False):
    k, s, i = d["Key"], d["Key"]["Scope"], d["Key"]["Identity"]
    return [k["Store"]["UUID"], k["Store"]["SchemaVersion"], k["Store"]["CanonicalizationVersion"], s["ControlDomainID"], s["PlacementID"], s["CoordinationID"],
            d["Gate"]["Cluster"], k["WorkerID"], k["Epoch"], i["OperationID"], i["EffectID"], i["PlanID"],
            "00000000-0000-4000-8000-000000009913" if missing else d["AttemptID"]]


class Probe:
    """One isolated clone; runtime uses real LOGIN, admin sees all raw records."""

    def __init__(self, stand, number, out, binary, descriptors, docs, source, barrier=False):
        self.stand, self.number, self.out, self.binary = stand, number, out, binary
        self.desc, self.docs, self.sessions, self.sql, self.verifications = descriptors, docs, [], [], []
        self.database = "a_prime_test_projection_" + str(number)
        stand.script("postgres", "CREATE DATABASE " + self.database + " TEMPLATE a_prime_test_projection_template;")
        applied = api(source)
        if barrier:
            applied = applied.replace("-- TEST-HOOK projection_context: fixture copies alone inject a server barrier.",
                "PERFORM pg_catalog.pg_advisory_xact_lock(75210," + str(number) + "); -- fixture barrier")
        self.applied = sha(applied.encode())
        stand.script(self.database, "BEGIN; SET LOCAL ROLE read_kernel_owner;\n" + applied + "\nCOMMIT;")
        self.admin, self.observer = self.connect("postgres"), self.connect("postgres")
        self.function = json.loads(self.admin.value(
            "SELECT jsonb_build_object('body_hex',encode(convert_to(p.prosrc,'UTF8'),'hex'),"
            "'volatility',p.provolatile,'security_definer',p.prosecdef,'owner',pg_get_userbyid(p.proowner),'config',p.proconfig,"
            "'public_execute',EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),"
            "'runtime_execute',has_function_privilege('read_kernel_reader',p.oid,'EXECUTE')) FROM pg_proc p WHERE p.oid=" +
            literal("read_api.load_finalization_document(" + SIGNATURE + ")") + "::regprocedure;"))
        body = bytes.fromhex(self.function.pop("body_hex"))
        self.function["body_sha256"] = sha(body)
        base.require(body.decode() == applied.split("AS $$", 1)[1].split("$$;", 1)[0], "server function body differs from applied variant")
        base.require(self.function["volatility"] == ("v" if "LANGUAGE plpgsql VOLATILE SECURITY DEFINER" in applied else "s"), "server volatility differs from variant")
        base.require(self.function["security_definer"] and self.function["owner"] == "read_kernel_owner" and
                     self.function["config"] == ["search_path=pg_catalog, pg_temp"] and not self.function["public_execute"] and
                     self.function["runtime_execute"], "unexpected function authority/search path")

    def connect(self, role):
        s = base.Session(self.stand, self.database, role, self.sql)
        self.sessions.append(s)
        return s

    def close(self):
        for s in reversed(self.sessions):
            s.close()

    def inventory(self):
        fields = [base.literal(t) + ",(SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text),'[]'::jsonb) FROM " + t + " t)" for t in TABLES]
        return json.loads(self.admin.value("SELECT jsonb_build_object(" + ",".join(fields) + ");"))

    def query(self, d, missing=False, args=None):
        return "SELECT read_api.load_finalization_document(" + ",".join(literal(v) for v in (arguments(d, missing) if args is None else args)) + ");"

    def verify(self, name, text, missing=False, expect_rejection=False, new_claim=False):
        path = self.out / ("document-" + str(len(self.verifications)) + ".json")
        path.write_text(text + "\n")
        command = [str(self.binary), "-mode", "verify", "-case", name, "-file", str(path)]
        if missing:
            command += ["-missing"]
        if new_claim:
            command += ["-new-claim"]
        p = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.verifications.append({"name": name, "missing": missing, "new_claim": new_claim, "command": command, "exit_code": p.returncode,
                                   "stdout": p.stdout, "stderr": p.stderr, "path": path.name, "sha256": sha(path.read_bytes())})
        # An unrelated checker failure is not evidence against a SQL variant.
        # The local helper uses 1 only for ordinary, explicitly named errors.
        if p.returncode not in (0, 1) or any(token in p.stderr for token in ["panic:", "WARNING: DATA RACE", "test timed out"]):
            raise base.SetupFailure("Go checker crashed, not a semantic refusal")
        if p.returncode == 1 and not (p.stderr.startswith(("decode: ", "query: ")) or p.stderr == "materialization differs from original domain proposal\n"):
            raise base.SetupFailure("Go checker failed for an unrelated reason")
        if p.returncode == 0 and (p.stdout != "verified " + name + "\n" or p.stderr):
            raise base.SetupFailure("Go checker did not confirm the selected fixture")
        if expect_rejection:
            base.require(p.returncode == 1 and p.stderr.startswith("query: "), "stored mismatch was repaired or rejected for wrong reason")
        else:
            base.require(p.returncode == 0, "complete original projection required: " + p.stderr.strip())


def documents(c):
    before = c.inventory()
    for name in ["pending", "succeeded", "update_multi", "closed_absence", "empty", "collision"]:
        d = c.desc[name]
        session = c.connect(d["Role"])
        for missing in [False, True]:
            c.verify(name, session.value(c.query(d, missing)), missing=missing)
    base.require(c.inventory() == before, "runtime projection changed raw records or lease expiry")


def authority(c):
    before = c.inventory()
    session = c.connect("projection_other_domain")
    session.expect(c.query(c.desc["succeeded"]), "PRA03", "read key or authority rejected", "foreign LOGIN read projection")
    session = c.connect("projection_wrong_scope")
    session.expect(c.query(c.desc["succeeded"]), "PRA03", "read key or authority rejected", "foreign scope read projection")
    session = c.connect("projection_main")
    for index, value in [(0, "00000000-0000-4000-8000-000000008888"), (2, 99), (6, "00000000-0000-4000-8000-000000008888"), (8, 8)]:
        args = arguments(c.desc["succeeded"])
        args[index] = value
        session.expect(c.query(c.desc["succeeded"], args=args), "PRA03", "read key or authority rejected", "wrong key read projection")
    session.ok("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;")
    session.expect(c.query(c.desc["succeeded"]), "PRA02", "read profile requires", "old snapshot profile accepted")
    session.ok("ROLLBACK; SET default_transaction_read_only=off;")
    session.expect(c.query(c.desc["succeeded"]), "PRA02", "read profile requires", "writable profile accepted")
    session.expect("SELECT * FROM read_core.projection_signature_checks;", "42501", "permission denied", "runtime bypassed API")
    session.expect("SET ROLE read_kernel_owner;", "42501", "permission denied", "runtime became owner")
    base.require(c.inventory() == before, "denied read mutated raw records")


def damage(c, which):
    d = c.desc["succeeded"]
    k = d["Key"]
    where = "domain_id=" + literal(k["Scope"]["ControlDomainID"]) + " AND placement_id=" + literal(k["Scope"]["PlacementID"])
    if which == "intent":
        c.admin.ok("UPDATE read_core.operations SET accepted_intent=jsonb_set(accepted_intent,'{IntentRef}',to_jsonb('foreign-intent'::text)) WHERE " + where + ";")
    elif which == "digest":
        c.admin.ok("UPDATE read_core.projection_signature_checks SET checked_content_digest='foreign-digest' WHERE " + where + ";")
    else:
        row = next(row for table, row in rows(c.docs["succeeded"]) if table == "projection_verifications")
        row["verification_id"] = "00000000-0000-4000-8000-000000008887"
        c.admin.ok(insert("read_core.projection_verifications", row))
        c.admin.ok("UPDATE read_core.projection_signature_checks SET verification_id=" + literal(row["verification_id"]) + " WHERE " + where + ";")
    before = c.inventory()
    c.verify("succeeded", c.connect(d["Role"]).value(c.query(d)), expect_rejection=True)
    base.require(c.inventory() == before, "read repaired damaged facts")


def claim_replaced(c):
    """Fresh calls must use the new real holder; old completion actor survives."""
    d = c.desc["succeeded"]
    old = c.connect(d["Role"])
    c.verify("succeeded", old.value(c.query(d)))
    scope = d["Key"]["Scope"]
    c.admin.ok("BEGIN; UPDATE read_core.coordination_scopes SET holder_worker_id='new-holder',epoch=8 WHERE domain_id=" + literal(scope["ControlDomainID"]) +
               " AND scope_id=" + literal(scope["CoordinationID"]) + "; INSERT INTO read_security.scope_grants VALUES('projection_new_holder'::regrole::oid," +
               ",".join(literal(scope[k]) for k in ["ControlDomainID", "PlacementID", "CoordinationID"]) + "); COMMIT;")
    before = c.inventory()
    old.expect(c.query(d), "PRA03", "read key or authority rejected", "replaced claim still read projection")
    args = arguments(d)
    args[7], args[8] = "new-holder", 8
    old.expect(c.query(d, args=args), "PRA03", "read key or authority rejected", "old LOGIN forged new holder")
    current = c.connect("projection_new_holder")
    c.verify("succeeded", current.value(c.query(d, args=args)), new_claim=True)
    base.require(c.inventory() == before, "historical read renewed/repaired claim or original actor")


def completion_race(c):
    """Server-confirmed pause AFTER context, then one atomic fixture commit."""
    d = c.desc["pending"]
    session = c.connect(d["Role"])
    holder = c.admin.value("SELECT pg_backend_pid();")
    reader = session.value("SELECT pg_backend_pid();")
    c.admin.ok("SELECT pg_advisory_lock(75210," + str(c.number) + ");")
    outcome, thread, locked = {}, None, True
    try:
        def work():
            try:
                outcome["doc"] = session.value(c.query(d))
            except Exception as exc:
                outcome["error"] = exc
        thread = threading.Thread(target=work)
        thread.start()
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if c.observer.value("SELECT " + holder + "=ANY(pg_blocking_pids(" + reader + "));") == "t":
                break
            if "error" in outcome:
                raise outcome["error"]
            time.sleep(0.01)
        else:
            raise base.SetupFailure("server barrier not reached")
        c.barrier = {"holder": holder, "reader": reader, "confirmed": True}
        transition = "BEGIN;" + "".join(insert("read_core." + table, row, update=table in ("effects", "attempts")) for table, row in rows(c.docs["race_after"])) + "COMMIT;"
        c.admin.ok(transition)
        c.admin.ok("SELECT pg_advisory_unlock(75210," + str(c.number) + ");")
        locked = False
        thread.join(timeout=12)
        if thread.is_alive() or "error" in outcome:
            raise base.SetupFailure("blocked read failed: " + repr(outcome.get("error")))
        c.verify("pending", outcome["doc"])
        c.verify("race_after", session.value(c.query(d)))
    finally:
        if locked:
            c.admin.ok("SELECT pg_advisory_unlock(75210," + str(c.number) + ");")
        if thread is not None:
            thread.join(timeout=15)


SCENARIOS = {"documents": documents, "authority": authority, "intent_damage": lambda c: damage(c, "intent"),
             "digest_damage": lambda c: damage(c, "digest"), "proof_damage": lambda c: damage(c, "proof"), "claim_replaced": claim_replaced,
             "completion_race": completion_race}


def run_case(stand, out, number, name, scenario, binary, desc, docs, edit=None, negative=False):
    directory = out / name
    directory.mkdir()
    source = SOURCE.read_text()
    changed = source
    if edit:
        needle, replacement = edit
        base.require(changed.count(needle) >= 1, "missing mutation anchor")
        changed = changed.replace(needle, replacement)
    (directory / "source.diff").write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile=str(SOURCE.relative_to(ROOT)), tofile=name + ".sql")))
    c = Probe(stand, number, directory, binary, desc, docs, changed, barrier=scenario == "completion_race")
    result = {"name": name, "scenario": scenario, "negative": negative, "source_sha256": sha(changed.encode()), "api_sha256": c.applied}
    try:
        try:
            SCENARIOS[scenario](c)
        except base.OracleFailure as exc:
            if not negative:
                raise
            text = str(exc)
            expected = "foreign LOGIN read projection" if scenario == "authority" else "stored mismatch was repaired" if scenario.endswith("damage") else "complete original projection required"
            base.require(expected in text, "wrong semantic failure: " + text)
            result["oracle_failure"], result["killed"] = text, True
        else:
            base.require(not negative, "negative variant survived")
        result["accepted"] = True
    finally:
        c.close()
        result.update({"sql": c.sql, "verifications": c.verifications, "barrier": getattr(c, "barrier", None), "server_function": c.function})
        (directory / "case.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    out = p.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = sources()
    for path in before:
        snapshot = out / "sources" / (path + ".snapshot")
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_bytes((ROOT / path).read_bytes())
    (out / "snapshots.json").write_text(json.dumps(before, indent=2) + "\n")
    stand = base.Stand(out)
    report = {"accepted": False, "base": "7b43290", "sources_before": before, "red": [], "green": [], "mutants": []}
    wall, mono = time.time(), time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="aprime-projection-tool-") as temp:
            binary = Path(temp) / "fixture"
            env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache")
            command = ["go", "build", "-buildvcs=false", "-o", str(binary), "./" + HELPER]
            built = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
            report["build"] = {"command": command, "exit_code": built.returncode, "stdout": built.stdout, "stderr": built.stderr}
            base.require(built.returncode == 0, "fixture tool did not build")
            generated = subprocess.run([str(binary), "-mode", "generate", "-dir", str(out / "fixtures")], capture_output=True, text=True, timeout=10)
            base.require(generated.returncode == 0, "fixture generation failed: " + generated.stderr)
            desc = {d["Name"]: d for d in json.loads((out / "fixtures/descriptors.json").read_text())}
            docs = {name: json.loads((out / "fixtures" / (name + ".json")).read_text()) for name in desc}
            stand.up()
            report["postgres_version"], report["image"], report["go_version"] = stand.version, base.IMAGE, subprocess.check_output(["go", "version"], text=True).strip()
            stand.script("postgres", "CREATE DATABASE a_prime_test_projection_template;")
            stand.script("a_prime_test_projection_template", AUTHORITY.read_text())
            stand.script("a_prime_test_projection_template", SOURCE.read_text())
            roles = ["projection_main", "projection_other_domain", "projection_new_holder", "projection_wrong_scope"]
            stand.script("postgres", "".join("CREATE ROLE " + role + " LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader TO " + role + "; ALTER ROLE " + role + " SET default_transaction_read_only=on;" for role in roles))
            setup = "BEGIN;"
            for name, d in desc.items():
                if not d["Seed"]:
                    continue
                setup += "".join(insert("read_core." + table, row) for table, row in rows(docs[name]))
                setup += "INSERT INTO read_security.principals VALUES(" + literal(d["Role"]) + "::regrole::oid," + literal(d["Key"]["WorkerID"]) + ") ON CONFLICT DO NOTHING;"
                setup += "INSERT INTO read_security.scope_grants VALUES(" + literal(d["Role"]) + "::regrole::oid," + ",".join(literal(d["Key"]["Scope"][k]) for k in ["ControlDomainID", "PlacementID", "CoordinationID"]) + ") ON CONFLICT DO NOTHING;"
            setup += "INSERT INTO read_security.principals VALUES('projection_wrong_scope'::regrole::oid,'projection-worker');"
            d = desc["empty"]
            setup += "INSERT INTO read_security.scope_grants VALUES('projection_wrong_scope'::regrole::oid," + ",".join(literal(d["Key"]["Scope"][k]) for k in ["ControlDomainID", "PlacementID", "CoordinationID"]) + ");COMMIT;"
            stand.script("a_prime_test_projection_template", setup)
            number = 0
            number += 1
            report["red"].append(run_case(stand, out, number, "red_no_authority", "authority", binary, desc, docs, NO_AUTH, True))
            for scenario in SCENARIOS:
                number += 1
                report["green"].append(run_case(stand, out, number, "green_" + scenario, scenario, binary, desc, docs))
            for name, scenario, edit in MUTANTS:
                number += 1
                report["mutants"].append(run_case(stand, out, number, "mutant_" + name, scenario, binary, desc, docs, edit, True))
            report["accepted"] = True
    except Exception as exc:
        report["error"] = repr(exc)
        raise
    finally:
        report["cleanup"] = stand.down()
        report["commands"] = stand.commands
        report["sources_after"] = sources()
        report["sources_unchanged"] = before == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs((time.time() - wall) - report["seconds"]) > 5
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"accepted": report["accepted"], "red": len(report["red"]), "green": len(report["green"]), "mutants": len(report["mutants"]), "cleanup": report["cleanup"], "seconds": report["seconds"]}))
    if not report["accepted"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
