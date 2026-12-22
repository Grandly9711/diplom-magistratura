#!/usr/bin/env python3
"""Measure per-process queue residence and shared primary time on one or two enrolled SecureWorkloads."""
import argparse
import base64
from contextlib import redirect_stdout
import json
from pathlib import Path
import runpy
import subprocess
import time

HERE = Path(__file__).resolve().parent
wire = runpy.run_path(str(HERE / "check-inflight.py"))
attempts = runpy.run_path(str(HERE / "check-workload-attempt.py"))
evidence = runpy.run_path(str(HERE / "retain_queue_evidence.py"))
intake = wire["intake"]
digest, require, save = intake["digest"], intake["require"], wire["save"]
DIR = "/tmp/retain-queue"
LOGINS = evidence["LOGINS"]
SPEC_PROFILE = "fixture/secureworkload-spec/v1"
PREFIX = "retain-queue|%n|%c|%l|%u|%a|"


def register(stand, output, name):
    """Admit the issuer's expected spec, bind the persisted UID and issue one fixture login for this plan."""
    cr = wire["receive"](stand, f"{DIR}/{name}.active.json")
    save(output / (name + ".active.json"), cr)
    origin = intake["observation"](output, name + ".active", stand.cluster_identity, resource_name=name)
    spec = {"revision": "one", "clientRequestID": "queue-" + name}
    require(cr["spec"] == spec and origin["generation"] == 1, "initial API spec differs from issuer input")
    stand.sql("""INSERT INTO pipeline_admission.secureworkload_lifecycles
        (cluster_identity,cr_uid,scope_id,namespace,resource_name,api_group,full_spec_profile)
        VALUES(:'cluster',:'uid',:'scope',:'ns',:'name','aprime.example.test',:'profile')""",
        variables=dict(cluster=origin["clusterIdentity"], uid=origin["uid"], scope=intake["SCOPE"],
                       ns=origin["namespace"], name=name, profile=SPEC_PROFILE).items())
    new_id = attempts["new_id"]
    intent = new_id()
    release = stand.release(spec, intent, "workload/" + name, 1, deployment="app-" + name, resource_name=name)
    stand.process("authorize", "fixture_authorizer", release)
    stand.process("admit-workload", "fixture_intake", release, origin)
    params = dict(iid=intent, revision="1", pid=new_id(), sid=new_id(), run=new_id(),
                  template=base64.b64decode(release["Template"], validate=True).hex())

    def query(sql, login):
        return stand.sql(sql, login, variables=params.items())

    attempts["seal_plan"](query)
    op = json.loads(query("SELECT pipeline_api.read_secureworkload_operation(:'iid',:revision)", "fixture_intake"))
    login = LOGINS[name]
    stand.sql("""BEGIN;
        CREATE ROLE :"login" LOGIN;
        GRANT pipeline_secureworkload_finalizer TO :"login";
        INSERT INTO pipeline_admission.secureworkload_retain_principals(login,role_oid,plan_id,api_group)
        SELECT rolname,oid,:'pid','aprime.example.test' FROM pg_roles WHERE rolname=:'login';
        ALTER ROLE :"login" SET track_functions='pl';
        ALTER ROLE :"login" SET log_min_duration_statement=0;
        ALTER ROLE :"login" SET log_parameter_max_length=0;
        COMMIT;""", variables=[("login", login), ("pid", op["PlanID"])])
    tls = dict(CAFile="/tmp/identity/ca.pem", CertificateFile=f"/tmp/identity/{login}.pem",
               KeyFile=f"/tmp/identity/{login}.key", ServerName="db.fixture.test", LeafSPKIDigest=stand.server_pin)
    ca = stand.execute("cat", tls["CAFile"]).stdout
    leaf = stand.execute("openssl", "x509", "-in", tls["CertificateFile"], "-outform", "DER").stdout
    reg = dict(StoreID=stand.policy["store"]["uuid"], PlanID=op["PlanID"], APIGroup="aprime.example.test", Target=op["Target"])
    profile = dict(Version="aprime-secureworkload-retain/v2", Registration=reg, DatabaseName="postgres", DatabaseUser=login,
                   Database=dict(Address="127.0.0.1:5432", CADigest=digest(ca), CredentialDigest=digest(leaf), TLS=tls))
    stand.execute("sh", "-ec", 'umask 077; cat > "$1"', "profile", f"{DIR}/{name}.db.json", data=intake["encode"](profile))
    return dict(active=cr, registration=reg, operation=op["OperationID"], db_credential=digest(leaf))


def function_stats(stand):
    """Sample the exact server function across all logins, retaining the reset and primary identity."""
    return json.loads(stand.sql("""SELECT jsonb_build_object('at',clock_timestamp(),
        'primary',(pg_control_system()).system_identifier::text, 'reset',d.stats_reset,
        'calls',coalesce(f.calls,0),'total_ms',coalesce(f.total_time,0))
        FROM pg_stat_database d LEFT JOIN pg_stat_user_functions f ON
        f.funcid='pipeline_api.manage_secureworkload_finalizer(uuid,uuid,text,jsonb,jsonb)'::regprocedure
        WHERE d.datname=current_database()"""))


def plan_state(stand, plan):
    return json.loads(stand.sql("""SELECT jsonb_build_object('uid',i.cr_uid,'plan',p.plan_id,'operation',o.operation_id,
        'phase',l.phase,'state',o.state,'login',r.login,
        'closures',(SELECT count(*) FROM pipeline_admission.operation_closures WHERE operation_id=o.operation_id),
        'receipts',(SELECT count(*) FROM pipeline_admission.secureworkload_retain_receipts WHERE plan_id=p.plan_id))
        FROM pipeline_admission.plans p JOIN pipeline_admission.secureworkload_intakes i USING(scope_id,intent_id,revision)
        JOIN pipeline_core.operations o ON o.operation_id=p.operation_id
        JOIN pipeline_admission.secureworkload_lifecycles l USING(cluster_identity,cr_uid)
        JOIN pipeline_admission.secureworkload_retain_principals r ON r.plan_id=p.plan_id
        WHERE p.plan_id=:'pid'""", variables=[("pid", plan)]))


def observe(stand, output, count, api):
    def receive(name):
        return wire["receive"](stand, DIR + "/" + name)

    wire["wait_file"](stand, DIR + "/targets.ready", api, 90)
    target = receive("target.json")
    require(target["cluster"] == stand.cluster_identity, "unexpected fixture cluster")
    stand.enroll(digest(target["endpoint"].encode()), target["spki"], spec_profile=SPEC_PROFILE)
    stand.sql((intake["FIXTURES"] / "workload-attempt-roles.sql").read_text(), variables=[("scope", intake["SCOPE"])])
    objects = {}
    for name in list(LOGINS)[:count]:
        obj = register(stand, output, name)
        obj["before"] = plan_state(stand, obj["registration"]["PlanID"])
        objects[name] = obj
    stand.sql("ALTER SYSTEM SET log_line_prefix=:'prefix';\nSELECT pg_reload_conf();", variables=[("prefix", PREFIX)])
    limit = time.monotonic() + 5
    while stand.sql("SHOW log_line_prefix") != PREFIX:
        require(time.monotonic() < limit, "primary did not apply log prefix")
        time.sleep(.05)
    before = function_stats(stand)
    stand.execute("touch", DIR + "/enrolled.ready")
    require(api.wait(timeout=100) == 0, "coordinated watch failed; see api.log")
    after = function_stats(stand)
    for name, obj in objects.items():
        obj.update(before_delete=receive(name + ".before-delete.json"), final=receive(name + ".final.json"),
                   after=plan_state(stand, obj["registration"]["PlanID"]))
    workers = receive("workers.json")
    for w in workers:
        phase = w["phase"]
        w["metrics"] = receive(phase + ".profile.json.metrics.json")
        lines = stand.execute("cat", f"{DIR}/{phase}.jsonl").stdout.splitlines()
        w["decisions"] = [json.loads(line) for line in lines]
    log = stand.execute("grep", "-F", "retain-queue|", "/tmp/postgres.log").stdout.decode().splitlines()
    statements = [line for line in log if evidence["execute_event"](line)]
    return dict(version=1, objects_requested=count, target=target, objects=objects, workers=workers, updates=receive("updates.json"),
                primary=dict(before=before, after=after, executions=statements))


def run(count, output):
    output = wire["inside_project"](output)
    output.mkdir(parents=True, exist_ok=False)
    stand = intake["Stand"]()
    with wire["images"](), (output / "store.jsonl").open("x") as journal, redirect_stdout(journal):
        stand.start()
        try:
            wire["install"](stand, measure_queue=True)
            stand.install_database(client_installed=True)
            stand.execute("mkdir", "-m", "700", DIR)
            net = intake["run"](["docker", "inspect", "--format", "{{.HostConfig.NetworkMode}}", stand.name]).stdout.decode().strip()
            require(net == "none", "fixture requires an isolated runtime")
            versions = dict(network=net, postgres=stand.sql("SHOW server_version"),
                            kube=stand.execute("/tmp/controller-tools/envtest/kube-apiserver", "--version").stdout.decode().strip(),
                            etcd=stand.execute("/tmp/controller-tools/envtest/etcd", "--version").stdout.decode().splitlines()[0])
            cmd = ["docker", "exec", "-w", "/tmp", "-e", "APRIME_QUEUE_DIR=" + DIR, "-e", f"APRIME_QUEUE_OBJECTS={count}",
                   "-e", "APRIME_RETAIN_EXECUTABLE=/tmp/retain-queue.test", "-e", "APRIME_ENVTEST_ASSETS=/tmp/controller-tools/envtest",
                   stand.name, "/tmp/wire.test", "-test.run=^TestSharedRetainQueue$", "-test.v", "-test.timeout=180s"]
            with (output / "api.log").open("xb") as log, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT) as api:
                try:
                    packet = observe(stand, output, count, api)
                finally:
                    if api.poll() is None:
                        api.terminate()
                        api.wait(timeout=10)
            packet["versions"] = versions
            save(output / "evidence.json", packet)
        finally:
            intake["run"](["docker", "stop", "--time=2", stand.name])
    result = evidence["summarize"](packet)
    save(output / "result.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", type=int, choices=(1, 2), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.objects, args.output), indent=2))
