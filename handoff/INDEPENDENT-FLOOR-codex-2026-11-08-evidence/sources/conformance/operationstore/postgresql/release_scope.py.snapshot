#!/usr/bin/env python3
"""AU-01/AU-02/AU-03: release use-site scope/pin and explicit platform authority.

Owned disposable 001-009 only. Positive fixtures record approvals with separate
Authorizer LOGINs; legacy approvals are never silently qualified. Signature bytes
remain metadata fixtures; SQL cannot validate a DSSE predicate or its signature.
"""
import argparse
import difflib
import importlib.util
import json
from pathlib import Path
import subprocess
import time
import uuid

HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("scoped_authority", HERE.with_name("admission_authority.py"))
authority = importlib.util.module_from_spec(spec)
spec.loader.exec_module(authority)
ad, base, finalize, q, sql = authority.ad, authority.base, authority.finalize, authority.q, authority.sql
MIGRATION = base.ROOT / "sql/operationstore/009_release_authorization_scope.sql"
AUTH = {"a": "aaaaaaa9-0000-4000-8000-000000000001", "b": "bbbbbbb9-0000-4000-8000-000000000001"}
PLATFORM_SCOPE = "cccccccc-0000-4000-8000-000000000001"
ORIGINAL_FLOW, ORIGINAL_AUTH = ad.Flow, base.AUTHORIZATION
ORIGINAL_RAW_GUARD = ad.raw_guard


class ScopedFlow(ORIGINAL_FLOW):
    """Fixture-only adaptation: each scope consumes its real Authorizer record."""
    def __init__(self, c, suffix="a", authorization=None, **kwargs):
        self.fixture_authorization = authorization or AUTH[suffix]
        super().__init__(c, suffix=suffix, **kwargs)

    def accept(self, head=0):
        self.doc["authorization"] = self.fixture_authorization
        return ORIGINAL_FLOW.accept(self, head)


def witness_proof(f, verdict="matches"):
    """Preserve actual Witness/controller APIs and qualify fixture authorization."""
    c, attempt = f.c, {"effect": f.eid, "attempt": f.aid}
    challenge = c.challenge(attempt)
    statement, proof, content = c.submit_sql(attempt, challenge, verdict)
    base.require(statement.count(q(base.OPERATION)) == 1, "Witness fixture operation anchor changed")
    statement = statement.replace(q(base.OPERATION), q(f.op))
    target = f.doc["authorization"]
    if statement.count(q(ORIGINAL_AUTH)) == 1:
        statement = statement.replace(q(ORIGINAL_AUTH), q(target))
    else:
        base.require(q(target) in statement, "Witness fixture authorization anchor changed")
    c.witness.ok(statement)
    c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{proof}','ed25519/dsse-v1','canon-v1',"
                    f"'{content}','{base.KEY_MATERIAL}','valid',NULL,'scoped-release-test','{base.BUNDLE}');")
    return proof


def raw_guard(f, overrides):
    """Keep each old single-field fault otherwise identical to the legal context."""
    return ORIGINAL_RAW_GUARD(f, {"artifact_authorization_id": q(f.doc["authorization"]), **overrides})


def seed(stand, name, long_validity, approval_minutes=None):
    for suffix in ["a", "b"]:
        minutes = approval_minutes if approval_minutes is not None else (30 if long_validity else 5)
        expiry = stand.script(name, "SELECT clock_timestamp()+interval '" + str(minutes) + " minutes';").strip()
        args = dict(id=AUTH[suffix], artifact="sha256:artifact-v1", envelope=("fixture-envelope-"+suffix).encode(),
                    payload=("fixture-verified-payload-"+suffix).encode(), version=1, pin="bundle-v1", expiry=expiry)
        stand.run(stand.psql(name, "admit_authorizer_"+suffix), authority.release_command(args))
    stand.script(name, f"""INSERT INTO pipeline_admission.scopes VALUES('{PLATFORM_SCOPE}','{ad.OWNER}','{ad.ei.binding.CLUSTER}','aprime-platform');
      DO $$ BEGIN IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='admit_platform') THEN
        CREATE ROLE admit_platform LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
      END IF; END $$; GRANT pipeline_coordinator TO admit_platform;
      INSERT INTO pipeline_admission.principals VALUES('admit_platform','coordinator','{PLATFORM_SCOPE}');""")
    if long_validity:
        stand.script(name, "INSERT INTO pipeline_admission.platform_coordinators(login) VALUES('admit_platform');")


def install(stand, name, source, approval_minutes=None, legacy_grants=False):
    authority.install(stand, name, authority.MIGRATION.read_text())
    if legacy_grants:
        stand.script(name, """GRANT USAGE ON SCHEMA pipeline_admission TO admit_coordinator_a;
          GRANT EXECUTE ON FUNCTION pipeline_api.manage_admission_epoch(uuid,bigint,text,text,integer) TO admit_coordinator_a;
          ALTER DEFAULT PRIVILEGES GRANT INSERT ON TABLES TO admit_coordinator_a;
          ALTER DEFAULT PRIVILEGES GRANT EXECUTE ON FUNCTIONS TO admit_coordinator_a;""")
    stand.script(name, source)
    seed(stand, name, True, approval_minutes)


def intent_statement(auth):
    iid = str(uuid.uuid4())
    doc = dict(intent_id=iid, revision=1, stream="scope-test-"+iid, request_key="scope-test-"+iid,
               principal="authenticated:test-user", transport="direct_mtls", name="test-app", container="app",
               payload_digest="template-ref-v1", artifact_digest="sha256:artifact-v1", authorization=auth,
               policy="guard-policy-v1", template_hex=b'fixture-template'.hex())
    return "SELECT pipeline_api.admit_intent("+q(json.dumps(doc))+"::jsonb,0);"


def foreign(c):
    c.connect("admit_intake_a").expect(intent_statement(AUTH["b"]), "23514", "release verification scope mismatch",
                                      "foreign release accepted by Intake")


def legacy(c):
    c.connect("admit_intake_a").expect(intent_statement(ORIGINAL_AUTH), "23514", "release verification missing",
                                      "unqualified release accepted by Intake")


def positive(c):
    for suffix in ["a", "b"]:
        f = ScopedFlow(c, suffix=suffix)
        f.step("reserved", 0)
        f.step("executing", 1)


def guard_scope(c):
    # Operator fault models a future Intake definer bug. Guard must still deny.
    c.admin.ok("ALTER TABLE pipeline_core.accepted_intents DISABLE TRIGGER admission_intent_release_scope;")
    try:
        f = ScopedFlow(c, authorization=AUTH["b"], guard=False)
    finally:
        c.admin.ok("ALTER TABLE pipeline_core.accepted_intents ENABLE TRIGGER admission_intent_release_scope;")
    f.observer.value(sql("observe_admitted_item", f.pid, 0, f.osid, f.oid, "missing", "trusted", 600000))
    f.guard.expect(sql("record_admitted_guard", f.aid, f.oid, f.gid, "allow", "test", 600000),
                   "23514", "release verification scope mismatch", "Guard accepted foreign release scope")


def changed_root(c, phase):
    f = ScopedFlow(c, guard=phase == "marker")
    if phase == "marker":
        f.step("reserved", 0)
    c.admin.ok(f"UPDATE pipeline_admission.release_roots SET bundle_version=2,bundle_digest='bundle-v2' WHERE scope_id='{ad.SCOPE_A}';")
    if phase == "intake":
        c.connect("admit_intake_a").expect(intent_statement(AUTH["a"]), "23514", "release verification pin is not current",
                                          "Intake accepted stale release pin")
    elif phase == "guard":
        f.observer.value(sql("observe_admitted_item", f.pid, 0, f.osid, f.oid, "missing", "trusted", 600000))
        f.guard.expect(sql("record_admitted_guard", f.aid, f.oid, f.gid, "allow", "test", 600000),
                       "23514", "release verification pin is not current", "Guard accepted stale release pin")
    else:
        f.worker.expect(sql("step_admitted_attempt", f.aid, 1, "executing"), "23514", "release verification pin is not current",
                        "marker accepted stale release pin")


def signer_revoked(c):
    f = ScopedFlow(c)
    f.step("reserved", 0)
    c.admin.ok(f"UPDATE pipeline_security.signer_identities SET status='revoked',revoked_at=clock_timestamp() WHERE signer_id='{authority.SIGNER}';")
    f.worker.expect(sql("step_admitted_attempt", f.aid, 1, "executing"), "23514", "scoped release authorization is not current",
                    "marker accepted revoked release signer")


def signed_expiry(c):
    expiry = c.admin.value("SELECT clock_timestamp()+interval '11 minutes';")
    args = authority.release_args(c, expiry=expiry)
    rows = c.connect("admit_authorizer_a").accept(authority.release_command(args), "valid signed release lifetime rejected")
    base.require(len(rows) == 1, "release verification returned wrong row count")
    returned = rows[0]
    base.require(returned == args["id"], "signed expiry record changed identity")
    base.require(c.admin.value(f"SELECT valid_until='{expiry}'::timestamptz FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id='{returned}';") == "t",
                 "signed release expiry was shortened")
    f = authority.ArtifactFlow(c, returned, args["artifact"])
    f.step("reserved", 0)
    f.step("executing", 1)


def invalid_expiry(c):
    authorizer = c.connect("admit_authorizer_a")
    for offset in ["-1 second", "2 hours"]:
        args = authority.release_args(c, expiry=c.admin.value("SELECT clock_timestamp()+interval "+q(offset)+";"))
        authorizer.expect(authority.release_command(args), "23514", "release verification trust or lifetime mismatch",
                          "release expiry outside signer validity accepted")


def platform_only(c):
    epoch = int(c.admin.value("SELECT current_epoch FROM pipeline_core.executor_fence;"))
    command = sql("manage_admission_epoch", str(uuid.uuid4()), epoch, "advance", "platform-only", 60000)
    c.connect("admit_coordinator_a").expect(command, "42501", "global platform coordinator required",
                                           "workload coordinator rotated global fence")
    c.connect("admit_platform").value(command)


def legacy_helper_acl(c):
    epoch = int(c.admin.value("SELECT current_epoch FROM pipeline_core.executor_fence;"))
    query = sql("manage_platform_epoch_v1", str(uuid.uuid4()), epoch, "advance", "legacy-exec", 60000).replace("pipeline_api.", "pipeline_admission.")
    c.connect("admit_coordinator_a").expect(query, "42501", "permission denied",
                                           "direct legacy ACL bypassed platform gate")


def default_table_acl(c):
    c.connect("admit_coordinator_a").expect("INSERT INTO pipeline_admission.platform_coordinators(login) VALUES('admit_coordinator_a');",
                                           "42501", "permission denied", "default ACL allowed platform self-registration")


def root_race(c, first, commit):
    f = ScopedFlow(c)
    f.step("reserved", 0)
    operator = c.connect("postgres")
    change = f"UPDATE pipeline_admission.release_roots SET bundle_version=2,bundle_digest='bundle-v2' WHERE scope_id='{ad.SCOPE_A}';"
    marker = sql("step_admitted_attempt", f.aid, 1, "executing")
    leader, waiter = (operator, f.worker) if first == "root" else (f.worker, operator)
    first_sql, second_sql = (change, marker) if first == "root" else (marker, change)
    hp, wp = leader.value("SELECT pg_backend_pid();"), waiter.value("SELECT pg_backend_pid();")
    leader.ok("BEGIN;")
    thread = None
    try:
        leader.ok(first_sql)
        thread, outcome = finalize.start_call(waiter, second_sql)
        finalize.barrier(c, thread, outcome, hp, wp, "release pin update did not serialize with marker")
        leader.ok("COMMIT;" if commit else "ROLLBACK;")
        state, _ = finalize.completed(thread, outcome)
        base.require(state == ("23514" if first == "root" and commit else "00000"), "release pin/marker race wrong outcome")
    finally:
        leader.ok("ROLLBACK;")
        if thread:
            thread.join(timeout=5)


class PlatformCase:
    """Existing positive platform tests now use the explicitly global principal."""
    def __init__(self, case):
        self.case = case

    def __getattr__(self, name):
        return getattr(self.case, name)

    def connect(self, login):
        return self.case.connect("admit_platform" if login == "admit_coordinator_a" else login)


def owned(c, revoke=None):
    extra = authority.extra
    previous = extra.base.AUTHORIZATION
    extra.base.AUTHORIZATION = AUTH["a"]
    try:
        extra.owned_update(c, revoke)
    finally:
        extra.base.AUTHORIZATION = previous


def authority_atomic(c):
    """The qualified fixture already contains records: require unchanged counts."""
    tables = ["pipeline_audit.evidence_objects", "pipeline_security.artifact_signature_evidence",
              "pipeline_security.artifact_authorizations", "pipeline_admission.release_checks"]
    before = {table: c.admin.value("SELECT count(*) FROM "+table+";") for table in tables}
    args = authority.release_args(c)
    c.admin.ok("""CREATE FUNCTION pipeline_admission.fail_release() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN RAISE EXCEPTION 'release journal fault' USING ERRCODE='23514'; END $$;
      CREATE TRIGGER fail_release BEFORE INSERT ON pipeline_admission.release_checks
      FOR EACH ROW EXECUTE FUNCTION pipeline_admission.fail_release();""")
    c.connect("admit_authorizer_a").expect(authority.release_command(args), "23514", "release journal fault",
                                          "release fault injection failed")
    after = {table: c.admin.value("SELECT count(*) FROM "+table+";") for table in tables}
    base.require(before == after, "partial authorization/check/signature/evidence published")
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id='{args['id']}';") == "0",
                 "partial authorization identity published")


CASES = {"foreign_release": foreign, "legacy_release": legacy, "positive_scopes": positive,
         "guard_scope": guard_scope, "intake_pin": lambda c: changed_root(c, "intake"),
         "guard_pin": lambda c: changed_root(c, "guard"), "marker_pin": lambda c: changed_root(c, "marker"),
         "revoked_signer": signer_revoked, "signed_expiry": signed_expiry, "invalid_expiry": invalid_expiry,
         "platform_only": platform_only,
         **{f"race_{first}_{outcome}": (lambda c, f=first, o=outcome: root_race(c, f, o == "commit"))
            for first in ["root", "marker"] for outcome in ["commit", "rollback"]}}
MUTANTS = [
    ("ignore_scope", "foreign_release", "foreign release accepted by Intake",
     "IF checked.scope_id IS DISTINCT FROM scope THEN", "IF FALSE THEN"),
    ("accept_legacy", "legacy_release", "unqualified release accepted by Intake",
     "IF NOT FOUND THEN RAISE EXCEPTION 'release verification missing' USING ERRCODE='23514'; END IF;",
     "IF NOT FOUND THEN RETURN; END IF;"),
    ("no_guard_recheck", "marker_pin", "marker accepted stale release pin",
     "PERFORM pipeline_admission.require_scoped_release(g.artifact_authorization_id,scope,artifact);", "NULL;"),
    ("workload_is_platform", "platform_only", "workload coordinator rotated global fence",
     "IF NOT EXISTS(SELECT 1 FROM pipeline_admission.platform_coordinators WHERE login=SESSION_USER) THEN", "IF FALSE THEN"),
    ("artificial_lifetime", "signed_expiry", "valid signed release lifetime rejected",
     "not_after<=clock_timestamp() THEN", "not_after<=clock_timestamp() OR not_after>clock_timestamp()+interval '10 minutes' THEN"),
    ("preserve_direct_acl", "legacy_helper_acl", "direct legacy ACL bypassed platform gate",
     None, None)]


def sources():
    return {**authority.sources(), str(HERE.relative_to(base.ROOT)): base.digest(HERE),
            str(MIGRATION.relative_to(base.ROOT)): base.digest(MIGRATION)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    report = {"accepted": False, "sources_before": sources(), "red": [], "cases": [], "mutants": [], "regression": [], "image": base.IMAGE}
    for path in report["sources_before"]:
        dest = out / "sources" / (path+".snapshot")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((base.ROOT / path).read_bytes())
    wall, mono = time.time(), time.monotonic()
    try:
        stand.up()
        report["postgres_version"] = stand.version
        authority.install(stand, "tpl_before_scope", authority.MIGRATION.read_text())
        seed(stand, "tpl_before_scope", False)
        for name, diagnostic in [("foreign_release", "foreign release accepted by Intake"),
                                 ("legacy_release", "unqualified release accepted by Intake"),
                                 ("platform_only", "workload coordinator rotated global fence")]:
            record = base.run_case(stand, "tpl_before_scope", name, CASES[name], out / ("red-"+name))
            base.require(not record["accepted"] and diagnostic in record.get("oracle_failure", ""), "wrong scoped release RED: "+name)
            report["red"].append(record)
        install(stand, "tpl_scope", MIGRATION.read_text())
        for name, fn in CASES.items():
            record = base.run_case(stand, "tpl_scope", name, fn, out / name)
            report["cases"].append(record)
            print(name+": "+("PASS" if record["accepted"] else "FAIL"), flush=True)
            base.require(record["accepted"], "release scope failed: "+name)
        install(stand, "tpl_scope_direct_acl", MIGRATION.read_text(), legacy_grants=True)
        for name, fn in [("legacy_helper_acl", legacy_helper_acl), ("default_table_acl", default_table_acl)]:
            record = base.run_case(stand, "tpl_scope_direct_acl", name, fn, out / name)
            report["cases"].append(record)
            base.require(record["accepted"], "release scope ACL case failed: "+name)
        for index, (name, case, diagnostic, old, new) in enumerate(MUTANTS):
            source = MIGRATION.read_text()
            if name == "preserve_direct_acl":
                begin = source.index('-- ACL_OWNER_ONLY_BEGIN')
                end = source.index('-- ACL_OWNER_ONLY_END')+len('-- ACL_OWNER_ONLY_END')
                changed = source[:begin]+source[end:]
            else:
                base.require(source.count(old) == 1, "ambiguous release scope mutation: "+name)
                changed = source.replace(old, new)
            directory = out / ("mutant-"+name)
            directory.mkdir()
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True))))
            template = "tpl_scope_mutant_"+str(index)
            install(stand, template, changed, approval_minutes=5 if name == "artificial_lifetime" else None,
                    legacy_grants=name == "preserve_direct_acl")
            fn = legacy_helper_acl if case == "legacy_helper_acl" else CASES[case]
            record = base.run_case(stand, template, case, fn, directory / "case")
            record.update(mutant=name, fixture_approval_minutes=5 if name == "artificial_lifetime" else 30,
                          killed=not record["accepted"] and diagnostic in record.get("oracle_failure", ""))
            report["mutants"].append(record)
            base.require(record["killed"], "release scope mutant survived or wrong reason: "+name)
        # Current positive fixtures use real Authorizer records. Historical packets
        # and production functions stay unchanged; these are test-only adapters.
        ad.Flow, ad.witness_proof = ScopedFlow, witness_proof
        ad.raw_guard = raw_guard
        authority.extra.ad.Flow, authority.extra.ad.witness_proof = ScopedFlow, witness_proof
        regression = {**ad.CASES, "owned_update": owned, "owned_key_revoke_commit": lambda c: owned(c, "commit"),
                      "owned_key_revoke_rollback": lambda c: owned(c, "rollback")}
        for name, fn in authority.CASES.items():
            regression["authority_"+name] = lambda c, fn=fn: fn(PlatformCase(c))
        regression["authority_atomic"] = authority_atomic
        for name, fn in regression.items():
            record = base.run_case(stand, "tpl_scope", name, fn, out / "regression" / name)
            report["regression"].append(record)
            base.require(record["accepted"], "release scope regression failed: "+name)
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__+": "+str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic()-mono
        report["host_suspended"] = abs(time.time()-wall-report["seconds"])>60
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2)+"\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2)+"\n")
    print(json.dumps({k: report.get(k) for k in ["accepted", "error", "cleanup", "sources_unchanged"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
