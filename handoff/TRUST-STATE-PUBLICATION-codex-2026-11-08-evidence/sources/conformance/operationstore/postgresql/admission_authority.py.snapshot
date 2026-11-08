#!/usr/bin/env python3
"""Exercise AD-01/AD-02 on owned disposable 001-008 PostgreSQL only.

Separate Authorizer/coordinator LOGINs record metadata and manage the historical
global fence. Fixture bytes are not a Go DSSE verifier or a Kubernetes permit.
RED/mutants must reach the named security oracle, not fail during installation.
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
spec = importlib.util.spec_from_file_location("authority_admission", HERE.with_name("admission.py"))
ad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ad)
extra_spec = importlib.util.spec_from_file_location("authority_extra", HERE.with_name("admission_extra.py"))
extra = importlib.util.module_from_spec(extra_spec)
extra_spec.loader.exec_module(extra)
base, finalize, q, sql = ad.base, ad.finalize, ad.q, ad.sql
MIGRATION = base.ROOT / "sql/operationstore/008_admission_authority.sql"
SIGNER = "00000000-0000-0000-0000-000000000102"
POLICY = "00000000-0000-0000-0000-000000000101"
GROUPS = {"authorizer": "pipeline_authorizer", "coordinator": "pipeline_coordinator"}


def install(stand, name, source):
    ad.install(stand, name, ad.MIGRATION.read_text())
    stand.script(name, source)
    for suffix, scope in [("a", ad.SCOPE_A), ("b", ad.SCOPE_B)]:
        for purpose, group in GROUPS.items():
            login = f"admit_{purpose}_{suffix}"
            stand.script(name, f"""DO $$ BEGIN IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='{login}') THEN
              CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
              END IF; END $$; GRANT {group} TO {login};
              INSERT INTO pipeline_admission.principals VALUES('{login}','{purpose}','{scope}');""")
        stand.script(name, f"INSERT INTO pipeline_admission.release_roots VALUES('{scope}','release_authority',1,'bundle-v1','{SIGNER}','{POLICY}',1);")


class ArtifactFlow(ad.Flow):
    """Use a recorded authorization through actual Intake/Planner/Guard APIs."""
    def __init__(self, c, authorization, artifact):
        self.authorization, self.artifact = authorization, artifact
        super().__init__(c)

    def accept(self, head=0):
        self.doc.update(authorization=self.authorization, artifact_digest=self.artifact)
        return super().accept(head)


def forged(c):
    worker = c.connect("admit_worker_a")
    auth, artifact = str(uuid.uuid4()), "sha256:forged-artifact"
    state, _ = worker.call(f"""INSERT INTO pipeline_security.artifact_authorizations(
      artifact_authorization_id,artifact_digest,trust_policy_id,trust_policy_version,trust_epoch,
      signer_set_digest,signature_count,required_signature_count,verdict,reason_code,evidence_id,
      authorized_at,valid_until,authorization_digest) SELECT '{auth}','{artifact}','{POLICY}',1,current_epoch,
      'forged',1,1,'allow','forged','00000000-0000-0000-0000-00000000e002',clock_timestamp(),
      clock_timestamp()+interval '5 minutes','forged-{auth}' FROM pipeline_security.trust_state;""")
    if state == "00000":
        f = ArtifactFlow(c, auth, artifact)
        f.step("reserved", 0)
        f.step("executing", 1)
        raise base.OracleFailure("worker minted authorization and reached dispatch")
    base.require(state == "42501", "forged authorization refused for wrong reason: " + state)


def worker_fence(c):
    other = ad.Flow(c, suffix="b", effect=False)
    worker = c.connect("admit_worker_a")
    lease, _ = worker.call("UPDATE pipeline_core.executor_epochs SET lease_expires_at=lease_expires_at+interval '1 day' WHERE state='active';")
    rotation, _ = worker.call("""WITH n AS(INSERT INTO pipeline_core.executor_epochs(holder_id,lease_expires_at,state)
      VALUES('scope-a-worker',clock_timestamp()+interval '1 hour','active') RETURNING epoch)
      UPDATE pipeline_core.executor_fence SET current_epoch=(SELECT epoch FROM n),updated_at=clock_timestamp();""")
    if lease == "00000" or rotation == "00000":
        raise base.OracleFailure("worker controls global fence")
    base.require((lease, rotation) == ("42501", "42501"), "fence refused for wrong reason")
    other.worker.value(sql("create_admitted_effect", other.pid, 0))


def release_args(c, **overrides):
    result = dict(id=str(uuid.uuid4()), artifact="sha256:verified-artifact", envelope=b'fixture DSSE envelope',
                  payload=b'fixture verified payload', version=1, pin="bundle-v1",
                  expiry=c.admin.value("SELECT clock_timestamp()+interval '5 minutes';"))
    result.update(overrides)
    return result


def release_command(args):
    fields = [q(args["id"]), q(args["artifact"])]
    fields += ["decode(" + q(args[key].hex()) + ",'hex')" for key in ["envelope", "payload"]]
    fields += [q(args[key]) for key in ["version", "pin", "expiry"]]
    return "SELECT pipeline_api.record_release_authorization(" + ",".join(fields) + ");"


def authorized(c):
    args = release_args(c)
    authorizer = c.connect("admit_authorizer_a")
    command = release_command(args)
    base.require(authorizer.value(command) == args["id"], "Authorizer returned wrong identity")
    before = c.admin.value(f"SELECT to_jsonb(a)::text FROM pipeline_security.artifact_authorizations a WHERE artifact_authorization_id='{args['id']}';")
    base.require(authorizer.value(command) == args["id"], "Authorizer replay changed identity")
    base.require(before == c.admin.value(f"SELECT to_jsonb(a)::text FROM pipeline_security.artifact_authorizations a WHERE artifact_authorization_id='{args['id']}';"), "release replay extended validity")
    f = ArtifactFlow(c, args["id"], args["artifact"])
    f.step("reserved", 0)
    f.step("executing", 1)
    row = c.admin.value(f"SELECT encode(envelope,'hex')||'|'||encode(payload,'hex') FROM pipeline_admission.release_checks WHERE authorization_id='{args['id']}';")
    base.require(row == args["envelope"].hex()+"|"+args["payload"].hex(), "verification bytes changed")


def bad_pin(c):
    authorizer = c.connect("admit_authorizer_a")
    authorizer.expect(release_command(release_args(c, pin="foreign-bundle")), "23514", "release authority pin mismatch", "untrusted release pin accepted")


def cross_scope(c):
    a, b = c.connect("admit_authorizer_a"), c.connect("admit_authorizer_b")
    args = release_args(c)
    a.value(release_command(args))
    b.expect(release_command(args), "23514", "release verification replay conflict", "cross-scope authorization replay accepted")
    a.expect(release_command({**args, "artifact": "different"}), "23514", "release verification replay conflict", "release command changed meaning")


def extra_execute(c):
    args = release_args(c)
    c.admin.ok("GRANT EXECUTE ON FUNCTION pipeline_api.record_release_authorization(uuid,text,bytea,bytea,bigint,text,timestamptz),pipeline_api.manage_admission_epoch(uuid,bigint,text,text,integer) TO pipeline_writer;")
    worker = c.connect("admit_worker_a")
    worker.expect(release_command(args), "42501", "principal/purpose/scope denied", "worker spoofed Authorizer purpose")
    current = c.admin.value("SELECT current_epoch FROM pipeline_core.executor_fence;")
    worker.expect(sql("manage_admission_epoch", str(uuid.uuid4()), int(current), "advance", "forged", 60000),
                  "42501", "principal/purpose/scope denied", "worker spoofed coordinator purpose")


def matrix(c):
    purposes = [*ad.PURPOSES, *GROUPS]
    for suffix in ["a", "b"]:
        for purpose in purposes:
            login = f"admit_{purpose}_{suffix}"
            rows = c.admin.ok(f"""SELECT n.nspname||'.'||t.relname||':'||p FROM pg_class t
              JOIN pg_namespace n ON n.oid=t.relnamespace CROSS JOIN unnest(ARRAY['INSERT','UPDATE','DELETE','TRUNCATE']) p
              WHERE t.relkind='r' AND (n.nspname='pipeline_security' OR
                (n.nspname='pipeline_core' AND t.relname IN ('executor_epochs','executor_fence')) OR
                (n.nspname='pipeline_audit' AND t.relname='evidence_objects') OR
                (n.nspname='pipeline_admission' AND t.relname IN ('release_roots','release_checks','coordinator_events')))
              AND has_table_privilege('{login}',t.oid,p);""")
            base.require(not rows, "runtime retained authority DML: " + login + str(rows))
    c.connect("admit_worker_a").expect("INSERT INTO pipeline_audit.evidence_objects DEFAULT VALUES;", "42501", "permission denied", "worker inserted verification evidence")


def trust(c, kind):
    if kind == "signer":
        c.admin.ok(f"UPDATE pipeline_security.signer_identities SET status='revoked',revoked_at=clock_timestamp() WHERE signer_id='{SIGNER}';")
    else:
        c.admin.ok("UPDATE pipeline_security.trust_state SET emergency_lockdown=true;")
    c.connect("admit_authorizer_a").expect(release_command(release_args(c)), "23514", "release verification trust or lifetime mismatch", "untrusted release verification accepted")


def atomic(c):
    args = release_args(c)
    c.admin.ok("""CREATE FUNCTION pipeline_admission.fail_release() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN RAISE EXCEPTION 'release journal fault' USING ERRCODE='23514'; END $$;
      CREATE TRIGGER fail_release BEFORE INSERT ON pipeline_admission.release_checks
      FOR EACH ROW EXECUTE FUNCTION pipeline_admission.fail_release();""")
    c.connect("admit_authorizer_a").expect(release_command(args), "23514", "release journal fault", "release fault injection failed")
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id='{args['id']}';") == "0", "partial authorization published")
    base.require(c.admin.value("SELECT count(*) FROM pipeline_audit.evidence_objects WHERE schema_version='admission-authority-v1';") == "0", "partial verification evidence published")


def advance(c):
    coordinator = c.connect("admit_coordinator_a")
    epoch = int(c.admin.value("SELECT current_epoch FROM pipeline_core.executor_fence;"))
    command = sql("manage_admission_epoch", str(uuid.uuid4()), epoch, "advance", "platform-holder", 60000)
    new = coordinator.value(command)
    base.require(int(new)>epoch, "coordinator did not advance epoch")
    expiry = c.admin.value(f"SELECT lease_expires_at FROM pipeline_core.executor_epochs WHERE epoch={new};")
    base.require(coordinator.value(command) == new and c.admin.value(f"SELECT lease_expires_at FROM pipeline_core.executor_epochs WHERE epoch={new};") == expiry,
                 "coordinator replay extended lease")
    coordinator.expect(sql("manage_admission_epoch", str(uuid.uuid4()), epoch, "advance", "other", 60000),
                       "40001", "coordinator fence conflict", "stale coordinator CAS accepted")
    coordinator.value(sql("manage_admission_epoch", str(uuid.uuid4()), int(new), "renew", "platform-holder", 120000))
    base.require(c.admin.value("SELECT count(*) FROM pipeline_admission.coordinator_events;") == "2", "coordinator journal duplicated or lost command")


def rotation(c, first, commit):
    f = ad.Flow(c)
    f.step("reserved", 0)
    coordinator = c.connect("admit_coordinator_a")
    epoch = int(c.admin.value("SELECT current_epoch FROM pipeline_core.executor_fence;"))
    rotate = sql("manage_admission_epoch", str(uuid.uuid4()), epoch, "advance", "platform", 60000)
    marker = sql("step_admitted_attempt", f.aid, 1, "executing")
    leader, waiter = (coordinator, f.worker) if first == "coordinator" else (f.worker, coordinator)
    first_sql, second_sql = (rotate, marker) if first == "coordinator" else (marker, rotate)
    hp, wp = leader.value("SELECT pg_backend_pid();"), waiter.value("SELECT pg_backend_pid();")
    leader.ok("BEGIN;")
    thread = None
    try:
        leader.value(first_sql)
        thread, outcome = finalize.start_call(waiter, second_sql)
        finalize.barrier(c, thread, outcome, hp, wp, "marker omitted coordinator fence lock")
        leader.ok("COMMIT;" if commit else "ROLLBACK;")
        state, _ = finalize.completed(thread, outcome)
        if first == "coordinator" and commit:
            base.require(state == "23514", "marker committed after coordinator epoch change: " + str(outcome))
        else:
            base.require(state == "00000", "coordinator/marker race wrong result: " + str(outcome))
    finally:
        leader.ok("ROLLBACK;")
        if thread:
            thread.join(timeout=5)


CASES = {"forged_authorization": forged, "worker_fence": worker_fence, "authorized": authorized,
         "pin": bad_pin, "cross_scope": cross_scope, "extra_execute": extra_execute, "privileges": matrix,
         "revoked_signer": lambda c: trust(c, "signer"), "lockdown": lambda c: trust(c, "lockdown"),
         "atomic": atomic, "advance": advance,
         **{f"race_{first}_{outcome}": (lambda c, f=first, o=outcome: rotation(c, f, o == "commit"))
            for first in ["coordinator", "marker"] for outcome in ["commit", "rollback"]}}
MUTANTS = [
    ("restore_authorization_grant", "forged_authorization", "worker minted authorization and reached dispatch",
     "COMMIT;", "GRANT INSERT ON pipeline_security.artifact_authorizations TO pipeline_writer;\nCOMMIT;"),
    ("restore_fence_grant", "worker_fence", "worker controls global fence", "COMMIT;",
     "GRANT INSERT,UPDATE ON pipeline_core.executor_epochs,pipeline_core.executor_fence TO pipeline_writer;\nGRANT USAGE ON SEQUENCE pipeline_core.executor_epochs_epoch_seq TO pipeline_writer;\nCOMMIT;"),
    ("ignore_release_pin", "pin", "untrusted release pin accepted",
     "IF NOT FOUND OR root.purpose<>'release_authority' OR\n       ROW(root.bundle_version,root.bundle_digest) IS DISTINCT FROM ROW($5,$6) THEN", "IF NOT FOUND THEN"),
    ("omit_fence_lock", "race_coordinator_commit", "marker committed after coordinator epoch change",
     "SELECT current_epoch INTO current FROM pipeline_core.executor_fence WHERE singleton_id FOR SHARE;\n    PERFORM 1 FROM pipeline_core.executor_epochs WHERE epoch=current FOR SHARE;", "NULL;")]


def sources():
    return {**ad.sources(), str(HERE.relative_to(base.ROOT)): base.digest(HERE),
            str(Path(extra_spec.origin).relative_to(base.ROOT)): base.digest(Path(extra_spec.origin)),
            str(MIGRATION.relative_to(base.ROOT)): base.digest(MIGRATION)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    report = {"accepted": False, "sources_before": sources(), "red": [], "cases": [], "mutants": [],
              "regression": [], "installation": [], "image": base.IMAGE}
    wall, mono = time.time(), time.monotonic()
    for path in report["sources_before"]:
        dest = out / "sources" / (path + ".snapshot")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((base.ROOT / path).read_bytes())
    try:
        stand.up()
        report["postgres_version"] = stand.version
        finalize.Stand.database(stand, "tpl_without_admission", ad.previous())
        refused = subprocess.run(stand.psql("tpl_without_admission"), input=MIGRATION.read_text(), capture_output=True, text=True, timeout=60)
        (out / "missing-007.log").write_text(refused.stdout + refused.stderr)
        base.require(refused.returncode == 3 and "23514" in refused.stderr and "authority requires admission 007" in refused.stderr,
                     "authority prerequisite refused for wrong reason")
        base.require(stand.script("tpl_without_admission", "SELECT to_regprocedure('pipeline_api.manage_admission_epoch(uuid,bigint,text,text,integer)') IS NULL;").strip() == "t",
                     "rejected authority installation published API")
        report["installation"].append({"name": "missing_007", "accepted": True, "exit_code": 3, "sqlstate": "23514"})
        ad.install(stand, "tpl_before_authority", ad.MIGRATION.read_text())
        for name, message in [("forged_authorization", "worker minted authorization and reached dispatch"),
                              ("worker_fence", "worker controls global fence")]:
            record = base.run_case(stand, "tpl_before_authority", name, CASES[name], out / ("red-"+name))
            base.require(not record["accepted"] and message in record.get("oracle_failure", ""), "wrong authority RED: " + name)
            report["red"].append(record)
        install(stand, "tpl_authority", MIGRATION.read_text())
        for name, fn in CASES.items():
            record = base.run_case(stand, "tpl_authority", name, fn, out / name)
            report["cases"].append(record)
            print(name + ": " + ("PASS" if record["accepted"] else "FAIL"), flush=True)
            base.require(record["accepted"], "authority case failed: " + name)
        for index, (name, case, diagnostic, old, new) in enumerate(MUTANTS):
            source = MIGRATION.read_text()
            base.require(source.count(old) == 1, "ambiguous authority mutation: " + name)
            changed = source.replace(old, new)
            directory = out / ("mutant-" + name)
            directory.mkdir()
            (directory / "mutation.diff").write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True))))
            template = "tpl_authority_mutant_" + str(index)
            install(stand, template, changed)
            record = base.run_case(stand, template, case, CASES[case], directory / "case")
            record.update(mutant=name, killed=not record["accepted"] and diagnostic in record.get("oracle_failure", ""))
            report["mutants"].append(record)
            base.require(record["killed"], "authority mutant survived or wrong reason: " + name)
        regression = {**ad.CASES, "owned_update": extra.owned_update,
                      "owned_key_revoke_commit": lambda c: extra.owned_update(c, "commit"),
                      "owned_key_revoke_rollback": lambda c: extra.owned_update(c, "rollback")}
        for name, fn in regression.items():
            record = base.run_case(stand, "tpl_authority", name, fn, out / "regression" / name)
            report["regression"].append(record)
            base.require(record["accepted"], "authority regression failed: " + name)
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"], report["cleanup_error"] = False, str(error)
        report["sources_after"] = sources()
        report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 60
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    print(json.dumps({key: report.get(key) for key in ["accepted", "error", "cleanup", "sources_unchanged"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
