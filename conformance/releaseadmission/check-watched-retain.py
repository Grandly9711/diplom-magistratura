#!/usr/bin/env python3
"""Observe a held DELETE across restart. --with-retainer also runs the shipped lifecycle command under its own identities."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from datetime import datetime
import json
from pathlib import Path
import runpy
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
wire = runpy.run_path(str(HERE / "check-inflight.py"))
attempts = runpy.run_path(str(HERE / "check-workload-attempt.py"))
intake = attempts["intake"]
require, save = intake["require"], wire["save"]
DIR = "/tmp/watched-retain"
WINDOW_SECONDS = 2

SAMPLE = """SELECT jsonb_build_object('db_time', clock_timestamp(), 'operation_id', o.operation_id,
  'plan_id', p.plan_id, 'cr_uid', s.cr_uid, 'generation', s.first_generation,
  'operation', o.state, 'state_version',o.state_version, 'attempt_id', a.attempt_id, 'attempt', a.state, 'dispatch', a.dispatch_status,
  'effect_status', a.observed_effect_status, 'closure', to_jsonb(c))
FROM pipeline_admission.secureworkload_intakes s JOIN pipeline_admission.plans p USING(intent_id,revision,scope_id)
JOIN pipeline_core.operations o ON o.operation_id=p.operation_id
JOIN pipeline_core.effects e ON e.operation_id=o.operation_id
JOIN pipeline_core.effect_attempts a ON a.effect_id=e.effect_id
LEFT JOIN pipeline_admission.operation_closures c ON c.operation_id=o.operation_id
WHERE p.plan_id=:'pid' AND a.attempt_id=:'aid'"""


def enroll_retainer(stand, work, output):
    op, user = work["Operation"], "fixture_retain"
    stand.sql("""BEGIN;
        CREATE ROLE fixture_retain LOGIN;
        GRANT pipeline_secureworkload_retainer TO fixture_retain;
        INSERT INTO pipeline_admission.secureworkload_retain_principals(login,role_oid,plan_id,api_group)
        SELECT rolname,oid,:'pid','aprime.example.test' FROM pg_roles WHERE rolname='fixture_retain';
        COMMIT;""", variables=[("pid", op["PlanID"])])
    binding = dict(StoreID=work["StoreID"], PlanID=op["PlanID"], APIGroup="aprime.example.test", Target=op["Target"])
    tls = dict(CAFile="/tmp/identity/ca.pem", CertificateFile="/tmp/identity/fixture_retain.pem", KeyFile="/tmp/identity/fixture_retain.key",
               ServerName="db.fixture.test", LeafSPKIDigest=stand.server_pin)
    ca = stand.execute("cat", tls["CAFile"]).stdout
    leaf = stand.execute("openssl", "x509", "-in", tls["CertificateFile"], "-outform", "DER").stdout
    profile = dict(Version="aprime-secureworkload-retain/v1", Registration=binding, DatabaseName="postgres", DatabaseUser=user,
                   Database=dict(Address="127.0.0.1:5432", CADigest=intake["digest"](ca), CredentialDigest=intake["digest"](leaf), TLS=tls))
    stand.execute("sh", "-ec", 'umask 077; cat > "$1"', "write", DIR+"/retain-db.json", data=intake["encode"](profile))
    # Check the real role ACLs and scoped SQL refusals before either manager starts.
    acls = json.loads(stand.sql("""SELECT json_build_object(
      'typed',has_function_privilege('fixture_retain','pipeline_api.retain_secureworkload(uuid,uuid,jsonb)','EXECUTE'),
      'status',has_function_privilege('fixture_status','pipeline_api.retain_secureworkload(uuid,uuid,jsonb)','EXECUTE'),
      'legacy',has_function_privilege('fixture_retain','pipeline_api.cancel_admitted_operation(uuid)','EXECUTE'),
      'intake',pg_has_role('fixture_retain','pipeline_intake','MEMBER'),
      'raw_write',has_table_privilege('fixture_retain','pipeline_core.operations','UPDATE'),
      'self_enroll',has_table_privilege('fixture_retain','pipeline_admission.secureworkload_retain_principals','INSERT'))"""))
    require(acls == dict(typed=True,status=False,legacy=False,intake=False,raw_write=False,self_enroll=False), "unexpected lifecycle privileges")
    seen = dict(op["Target"], APIGroup=binding["APIGroup"], FirstGeneration=op["Target"]["Generation"],
                ResourceVersion="control", DeletionTimestamp="2000-01-01T00:00:00Z")
    controls = {}
    for name, store_id, pid, delta, state in (
            ("other_store", attempts["new_id"](), op["PlanID"], {}, "42501"),
            ("other_plan", work["StoreID"], attempts["new_id"](), {}, "42501"),
            ("other_uid", work["StoreID"], op["PlanID"], {"UID":"another-incarnation"}, "23514"),
            ("other_group", work["StoreID"], op["PlanID"], {"APIGroup":"unregistered.test"}, "23514"),
            ("earlier_generation", work["StoreID"], op["PlanID"], {"Generation":0}, "23514"),
            ("no_deletion", work["StoreID"], op["PlanID"], {"DeletionTimestamp":None}, "23514")):
        why = "unregistered Retain principal or plan" if state == "42501" else "deletion differs from registered SecureWorkload"
        controls[name] = stand.sql("SELECT pipeline_api.retain_secureworkload(:'store',:'plan',:'seen')", user,
                                   (state, why), [("store",store_id),("plan",pid),("seen",json.dumps(seen | delta))], client_cert=True)
    save(output/"retain-enrollment.json", dict(registration=binding, acls=acls, refusals=controls))


def replay_deletion(stand, work, meta):
    op = work["Operation"]
    seen = dict(op["Target"], FirstGeneration=op["Target"]["Generation"], Generation=meta["generation"],
                ResourceVersion=meta["resourceVersion"], DeletionTimestamp=meta["deletionTimestamp"], APIGroup="aprime.example.test")
    return json.loads(stand.sql("SELECT pipeline_api.retain_secureworkload(:'sid',:'pid',:'seen')", "fixture_retain",
        variables=[("sid",work["StoreID"]),("pid",op["PlanID"]),("seen",json.dumps(seen))], client_cert=True))


def run_observation(stand, api, output, journal, with_retainer):
    def wait(name, timeout=35):
        wire["wait_file"](stand, DIR + "/" + name, api, timeout)

    def get(name):
        value = wire["receive"](stand, DIR + "/" + name)
        save(output / name, value)
        return value

    def signal(name):
        stand.execute("touch", DIR + "/" + name)

    wait("active.ready", 90)
    active, target = get("active.json"), get("target.json")
    require(target["cluster"] == stand.cluster_identity and active["spec"] == {"revision": "one", "clientRequestID": "retain-watch-one"},
            "unexpected fixture target or initial CR")
    stand.enroll(intake["digest"](target["endpoint"].encode()), target["spki"])
    stand.sql((intake["FIXTURES"] / "workload-attempt-roles.sql").read_text(), variables=[("scope", intake["SCOPE"])])
    stand.sql("ALTER ROLE fixture_legacy SET log_statement='all'")
    origin = intake["observation"](output, "active", stand.cluster_identity)
    work, _ = attempts["propose"](stand, origin, active["spec"], attempts["new_id"](), 1, output/"attempt")
    op = work["Operation"]
    if with_retainer:
        enroll_retainer(stand, work, output)
    variables = [("pid", op["PlanID"]), ("aid", work["AttemptID"])]
    projection = dict(Target=op["Target"], OperationID=op["OperationID"], EffectID=work["EffectID"], AttemptID=work["AttemptID"],
                      Phase="Accepted", Reason="PlanAdmitted", TransitionTime=json.loads(stand.sql("SELECT to_json(clock_timestamp())")))
    save(output/"projection.json", projection)
    stand.execute("sh", "-ec", 'umask 077; cat > "$1"', "write", DIR + "/projection.json", data=intake["encode"](projection))

    def sample(phase):
        row = json.loads(stand.sql(SAMPLE, variables=variables))
        require(row["plan_id"] == op["PlanID"] and row["operation_id"] == op["OperationID"] and row["cr_uid"] == origin["uid"] and
                row["attempt_id"] == work["AttemptID"], "SQL sample identifies different work")
        print(json.dumps(dict(phase=phase, **row)), file=journal, flush=True)
        return row

    def observe(phase):
        wait(phase + ".ready")
        first = sample(phase)
        begin = datetime.fromisoformat(first["db_time"])
        deadline = time.monotonic() + WINDOW_SECONDS + 8
        while time.monotonic() < deadline:
            time.sleep(0.25)
            row = sample(phase)
            if (datetime.fromisoformat(row["db_time"]) - begin).total_seconds() >= WINDOW_SECONDS:
                return
        raise RuntimeError("insufficient PostgreSQL observation window for " + phase)

    signal("admitted")
    wait("accepted.ready")
    get("accepted.json")
    before = sample("active")
    require(before["operation"] == "active" and before["closure"] is None, "operation did not start open")
    signal("delete")
    observe("initial")
    deleting = get("deleting.json")
    signal("restart")
    observe("restarted")
    # All samples attributed to the automatic path are complete before the operator obtains a session.
    pre = sample("before_control")
    if pre["closure"] is None:
        result = stand.sql("""BEGIN;
            SELECT jsonb_build_object('db_time',clock_timestamp(),'pid',pg_backend_pid(),'actor',session_user,
                  'tls',version,'client_dn',client_dn,'plan_id',:'pid') FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl;
            SELECT pipeline_api.cancel_admitted_operation(:'pid');
            COMMIT;""", "fixture_legacy", variables=variables, client_cert=True)
        control = json.loads(result.strip())
        (output / "operator-postgres.log").write_bytes(wire["executor_sql_log"](stand, control["pid"]))
    else:
        control = None
    save(output / "operator-control.json", control)
    after = sample("after_control")
    if with_retainer and pre["closure"] and pre["closure"]["requested_by"] == "fixture_retain":
        def replay(_):
            return replay_deletion(stand, work, deleting["metadata"])
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(replay, range(4)))
        save(output/"retain-replays.json", dict(replies=replies, state_version=int(stand.sql(
            "SELECT state_version FROM pipeline_core.operations WHERE operation_id=:'op'", variables=[("op",op["OperationID"])]))))
    if not with_retainer and control:
        # A separate SQL control starts only after the status-only windows and the
        # legacy LOGIN's COMMIT. It cannot receive credit for that first closure.
        sub = output/"operator-replay"
        sub.mkdir()
        enroll_retainer(stand, work, sub)
        reply = replay_deletion(stand, work, deleting["metadata"])
        end = json.loads(stand.sql(SAMPLE, variables=variables))
        proofs = int(stand.sql("SELECT count(*) FROM pipeline_admission.secureworkload_retain_receipts WHERE plan_id=:'pid'",variables=variables))
        require(reply["Action"] == "closed_elsewhere" and reply["RequestedBy"] == "fixture_legacy"
                and reply["FirstResourceVersion"] is None and end["closure"] == after["closure"] and
                end["state_version"] == after["state_version"] and proofs == 0, "overwrote another principal's closure")
        save(sub/"result.json", dict(reply=reply, primary=end, lifecycle_proofs=proofs))
    signal("finish")
    require(api.wait(timeout=30) == 0, "watch manager fixture failed, see api.log")
    for name in ("initial-process.json", "restarted-process.json", "final.json"):
        get(name)
    if with_retainer:
        for phase in ("initial", "restarted"):
            get(phase + "-retain-process.json")
            name = phase + "-retain.jsonl"
            (output/name).write_bytes(stand.execute("cat", DIR + "/" + name).stdout)
        proof = stand.sql("""SELECT coalesce(jsonb_agg(to_jsonb(r)||jsonb_build_object('login',pg_get_userbyid(role_oid))),'[]'::jsonb)
                          FROM pipeline_admission.secureworkload_retain_receipts r WHERE plan_id=:'pid'""", variables=variables)
        save(output/"retain-primary.json", json.loads(proof))
    (output/"controller.audit.jsonl").write_bytes(stand.execute("cat", DIR + "/controller.audit.jsonl").stdout)


def experiment(stand, output, with_retainer):
    wire["install"](stand)
    stand.install_database(client_installed=True)
    stand.execute("mkdir", "-m", "700", DIR)
    mode = intake["run"](["docker", "inspect", "--format", "{{.HostConfig.NetworkMode}}", stand.name]).stdout.decode().strip()
    require(mode == "none", "runtime must be isolated")
    versions = dict(network=mode, postgres=stand.sql("SHOW server_version"),
                    kubernetes=stand.execute("/tmp/controller-tools/envtest/kube-apiserver", "--version").stdout.decode().strip(),
                    etcd=stand.execute("/tmp/controller-tools/envtest/etcd", "--version").stdout.decode().splitlines()[0])
    save(output / "versions.json", versions)
    cmd = ["docker", "exec", "-w", "/tmp"]
    if with_retainer:
        cmd.extend(["-e", "APRIME_RETAIN_EXECUTABLE=/tmp/retain"])
    cmd += ["-e", "APRIME_WATCHED_RETAIN_DIR=" + DIR, "-e",
           "APRIME_ENVTEST_ASSETS=/tmp/controller-tools/envtest", stand.name, "/tmp/wire.test",
           "-test.run=^TestWatchedRetainEnvtest$", "-test.v", "-test.timeout=200s"]
    with (output / "api.log").open("xb") as log, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT) as api:
        try:
            with (output / "store-samples.jsonl").open("x") as samples:
                run_observation(stand, api, output, samples, with_retainer)
        finally:
            if api.poll() is None:
                api.terminate()
                api.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new evidence directory inside the project")
    parser.add_argument("--with-retainer", action="store_true", help="watch and close the enrolled plan with the separate lifecycle LOGIN")
    args = parser.parse_args()
    output = wire["inside_project"](args.output)
    output.mkdir(parents=True, exist_ok=False)
    stand = intake["Stand"]()
    with wire["images"](), (output / "store.jsonl").open("x") as journal, redirect_stdout(journal):
        stand.start()
        try:
            experiment(stand, output, args.with_retainer)
        finally:
            intake["run"](["docker", "stop", "--time=2", stand.name])
    result = runpy.run_path(str(HERE/"check-watched-retain-evidence.py"))["verify"](output)
    save(output/"observation.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
