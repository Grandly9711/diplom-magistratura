#!/usr/bin/env python3
"""Run the native Create executor against one private PostgreSQL and kube-apiserver at the TLS/write boundary."""
import argparse
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time
from uuid import UUID

HERE = Path(__file__).resolve().parent
dispatch = runpy.run_path(str(HERE / "workload_dispatch.py"))
intake = dispatch["intake"]
require, digest, encode = (intake[k] for k in ("require", "digest", "encode"))
ROOT, FIXTURES = intake["ROOT"], intake["FIXTURES"]
WIRE = "/tmp/wire"
PROFILE = "aprime/deployment-template-bytes/v1"


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def receive(stand, path):
    return json.loads(stand.execute("cat", path).stdout)


def wait_file(stand, path, proc, timeout):
    until = time.monotonic() + timeout
    while stand.execute("test", "-f", path, check=False).returncode:
        require(proc.poll() is None, f"process exited before {path} (exit {proc.returncode})")
        require(time.monotonic() < until, f"timed out waiting for {path}")
        time.sleep(0.025)


def inside_project(path):
    value = Path(path).resolve()
    require(value.is_relative_to(ROOT), "output and optional local inputs must be inside this checkout")
    return value


@contextmanager
def images():
    owned = []
    try:
        for ref in (intake["PG"], intake["GO"]):
            p = intake["run"](["docker", "image", "inspect", ref], check=False)
            if p.returncode:
                require(b"no such" in p.stderr.lower(), f"Docker could not inspect {ref}")
                intake["run"](["docker", "pull", "--platform", "linux/amd64", ref], timeout=600)
                owned.append(ref)
        yield
    finally:
        for ref in reversed(owned):
            intake["run"](["docker", "image", "rm", ref])


def install(stand, *, measure_queue=False):
    """Stream the build between owned containers. Only the runtime receives the executable files."""
    name = "aprime-build-" + dispatch["new_id"]()
    cmd = ["docker", "run", "--rm", "--init", "--pull=never", "--platform", "linux/amd64", "--name", name,
           "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--label", "aprime.fixture=workload-inflight",
           "--user", f"{os.getuid()}:{os.getgid()}", *intake["mount"](ROOT, "/src"), "--workdir", "/src",
           "--tmpfs", "/src/tmp", "--tmpfs", "/tmp:rw,exec,mode=1777", "-e", "GOENV=off", "-e", "GOTOOLCHAIN=local",
           "-e", "GOWORK=off", "-e", "GOTELEMETRY=off", "-e", "CGO_ENABLED=0", "-e", "GOCACHE=/tmp/build", "-e", "GOPATH=/tmp/go",
           "-e", "GOMAXPROCS=6"]
    cache = ROOT / "tmp/aprime-go-modcache/cache/download"
    if cache.is_dir():
        cmd.extend([*intake["mount"](cache, "/gomod"), "-e", "GOPROXY=file:///gomod|https://proxy.golang.org"])
    for option, filename in (("APRIME_GITOPS_ENVTEST_ARCHIVE", "envtest.tar.gz"),
                             ("APRIME_GITOPS_ETCD_ARCHIVE", "etcd.tar.gz"),
                             ("APRIME_GITOPS_KUBECTL_FILE", "kubectl"),
                             ("APRIME_GITOPS_APISERVER_FILE", "kube-apiserver")):
        if path := os.environ.get(option):
            source = inside_project(path)
            require(source.is_file(), f"{option} must name a file in the project")
            cmd.extend(intake["mount"](source, f"/assets/{filename}"))
    cmd.extend([intake["GO"], "sh", "conformance/releaseadmission/testdata/build-inflight.sh"])
    if measure_queue:
        cmd.append("measure-queue")
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as build:
        try:
            subprocess.run(["docker", "exec", "-i", stand.name, "tar", "-xf", "-", "-C", "/tmp"],
                           stdin=build.stdout, check=True, timeout=600)
            require(build.wait(timeout=20) == 0, "build failed before completion")
        finally:
            build.stdout.close()
            if build.poll() is None:
                subprocess.run(["docker", "stop", "--time=1", name], capture_output=True, timeout=20)


def public_origin(cr, stand, request, template):
    meta, spec = cr["metadata"], cr["spec"]
    require((cr["apiVersion"], cr["kind"], meta["namespace"], meta["name"]) ==
            ("aprime.example.test/v1alpha1", "SecureWorkload", "test-ns", "release") and
            str(UUID(meta["uid"])) == meta["uid"] and meta["generation"] == 1 and not meta.get("deletionTimestamp"),
            "unexpected active CR identity")
    require(spec == {"clientRequestID": request, "revision": "a" * 40, "deploymentTemplate": template.decode()},
            "independently supplied release differs from the persisted CR")
    return dict(clusterIdentity=stand.cluster_identity, namespace=meta["namespace"], name=meta["name"], uid=meta["uid"],
                generation=meta["generation"], clientRequestID=spec["clientRequestID"], specDigest=digest(spec["deploymentTemplate"].encode()))


def executor_inputs(stand, args, command, release, target, artifact_public, directory):
    """Bind caller-retained release bytes and the independently issued artifact grant to this invocation."""
    statement = dict(_type="https://in-toto.io/Statement/v1", subject=[{"digest": {"sha256": "a" * 64}}],
                     predicateType="https://example.invalid/artifact-permission/v1",
                     predicate=dict(controlDomainID="domain-a", issuer="artifact-issuer", authorityKeyID="artifact-key",
                                    policyVersion="artifact-policy/v1", trustEpoch=1, action="deploy",
                                    notAfter=intake["stamp"](stand.now + timedelta(minutes=10))))
    artifact = stand.sign_statement(statement, "artifact")
    authority = {**stand.policy["authority"], "principal": "artifact-issuer", "keyID": "artifact-key",
                 "purpose": "artifact", "publicKeyDigest": digest(artifact_public)}
    policy = dict(Policy=dict(Release=stand.policy["authority"], Session=command["Session"], ProfileRef="P0",
                  QualificationRef="retain-fixture-P0", Artifact=dict(Authority=authority, Envelope=artifact["Envelope"],
                  PayloadDigest=artifact["PayloadDigest"], PredicateType=statement["predicateType"], PolicyVersion="artifact-policy/v1")),
                  ReleasePublicKey=intake["b64"](stand.public), ArtifactPublicKey=intake["b64"](artifact_public))
    require(command["Context"] == release["Context"] and stand.public != artifact_public, "command or authority keys differ")
    expected = dict(Command={**command, "Context": release["Context"]}, InvocationID=dispatch["new_id"](),
                    Marker=dict(Gate=dict(Store=command["Key"]["Store"], Cluster=args["cluster"]), MarkerID=args["marker"]))
    cfg = dict(Expected=expected, Template=release["Template"], PolicyFile=directory + "/policy.json", Endpoint=target["endpoint"],
               KubernetesTLS=dict(CAFile=WIRE + "/identity/ca.pem", CertificateFile=WIRE + "/identity/executor.pem",
                                  KeyFile=WIRE + "/identity/executor.key", ServerName="127.0.0.1", LeafSPKIDigest=target["server_spki"]),
               Database=dict(Address="127.0.0.1", Port=5432, Name="postgres", User="fixture_executor",
                   TLS=dict(CAFile="/tmp/identity/ca.pem", CertificateFile="/tmp/identity/fixture_executor.pem",
                            KeyFile="/tmp/identity/fixture_executor.key", ServerName="db.fixture.test", LeafSPKIDigest=stand.server_pin)))
    return expected, policy, cfg


def configuration(stand, args, command, release, target, artifact_public, directory):
    """The coordinated in-flight experiment also records its transport callback."""
    expected, policy, cfg = executor_inputs(stand, args, command, release, target, artifact_public, directory)
    cfg["PrewriteProbe"] = directory
    for name, value in (("policy.json", policy), ("config.json", cfg)):
        stand.execute("sh", "-ec", 'umask 077; cat > "$1"', "fixture", directory + "/" + name, data=encode(value))
    return expected, policy


def executor_sql_log(stand, pid):
    return stand.execute("awk", "-v", f"backend=[{pid}]", "index($0,backend)", "/tmp/postgres.log").stdout


def run_case(stand, api, mode, revision, intent, output, target, lane, artifact_public):
    folder = output / mode
    folder.mkdir()
    directory = WIRE + "/" + mode
    wait_file(stand, directory + "/ready", api, 120)
    cr = receive(stand, directory + "/active.json")
    read = receive(stand, directory + "/deployment-active.json")
    require(read["http_code"] == 404 and read["object"]["details"]["name"] == target["name"], "expected absent target")
    request = "inflight-" + mode
    template = (FIXTURES / "dispatch-create.json").read_bytes()
    origin = public_origin(cr, stand, request, template)
    release = stand.release({"clientRequestID": request}, intent, "workload/inflight", revision, template=template)
    require(origin["specDigest"] == release["Context"]["Expected"]["specDigest"], "release/observed body mismatch")
    work, args, reserved, command = dispatch["reserve"](stand, origin, cr["spec"], folder, target, lane, release, read)

    def query(statement, login="postgres", error=None):
        return stand.sql(statement, login, error, args.items())

    marked, _ = dispatch["commit_marker"](query, args, reserved, command, folder)
    expected, policy = configuration(stand, args, command, release, target, artifact_public, directory)
    save(folder / "expected.json", expected)
    save(folder / "policy.json", policy)
    process_cmd = ["docker", "exec", stand.name, "env", "-i", "/tmp/executor", directory + "/config.json"]
    with subprocess.Popen(process_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            wait_file(stand, directory + "/tls-ready.json", process, 12)
            ready = receive(stand, directory + "/tls-ready.json")
            invocation = expected["InvocationID"]
            require((ready["Marker"], ready["Invocation"], ready["Attempt"]) == (args["marker"], invocation, work["AttemptID"]),
                    "transport callback identifies different work")
            session = json.loads(query("""SELECT json_agg(json_build_object('pid',a.pid,'login',a.usename,'tls',s.version,
                'client_dn',s.client_dn,'client_addr',a.client_addr,'application',a.application_name))
                FROM pg_stat_activity a JOIN pg_stat_ssl s USING(pid)
                WHERE a.usename='fixture_executor' AND a.application_name='aprime-executor/v1' AND s.ssl"""))
            require(session and len(session) == 1, "expected one native mTLS executor session at the barrier")
            backend = session[0]
            (folder / "postgres-before.log").write_bytes(executor_sql_log(stand, backend["pid"]))
            granting = json.loads(query(dispatch["LEDGER"]))
            events = json.loads(query(dispatch["USE_EVENTS"]))
            require(granting == {**marked, "uses": ["unused", "use_authorized"]} and len(events) == 2 and
                    [e["invocation_id"] for e in events] == [None, invocation], "native use not committed at the barrier")
            closure = closure_row = during_delete = None
            if mode == "cancel":
                stand.execute("touch", directory + "/delete")
                wait_file(stand, directory + "/deleted", api, 4)
                deleting = receive(stand, directory + "/deleting.json")
                during_delete = json.loads(query(dispatch["LEDGER"]))
                require(deleting["metadata"]["uid"] == origin["uid"] and deleting["metadata"]["deletionTimestamp"] and
                        during_delete == granting, "CR deletion changed the selected work")
                query("SELECT pipeline_api.cancel_admitted_operation(:'pid')", "fixture_legacy")
                # New connection observes a committed row before the client is released.
                closure = json.loads(query(dispatch["LEDGER"]))
                require(closure == {**granting, "closure": "cancelled", "closed_by": "fixture_legacy"}, "closure not durable")
                closure_row = json.loads(query("""SELECT to_jsonb(c) || jsonb_build_object('seen_at',clock_timestamp())
                    FROM pipeline_admission.operation_closures c WHERE operation_id=:'op'"""))
            released_at = datetime.now(timezone.utc).isoformat()
            stand.execute("touch", directory + "/continue")
        finally:
            # A failed observation leaves the barrier closed until the caller's timeout.
            stdout, stderr = process.communicate(timeout=35)
            (folder / "executor.stdout.json").write_bytes(stdout)
            (folder / "executor.stderr.txt").write_bytes(stderr)
    result = json.loads(stdout)
    (folder / "postgres-after.log").write_bytes(executor_sql_log(stand, backend["pid"]))
    after_read = receive(stand, directory + "/prewrite-read.json")
    save(folder / "tls-ready.json", ready)
    save(folder / "prewrite-read.json", after_read)
    require(result["UseCommitted"] and json.loads(query(dispatch["USE_EVENTS"])) == events and
            json.loads(query(dispatch["LEDGER"])) == (closure or granting), "unexpected executor result or durable history")
    sql_refusal, replay = None, None
    if mode == "cancel":
        require(process.returncode == 1 and result["Response"]["StatusCode"] == 0 and
                after_read["Error"] == "executor: primary gate transaction refused or unconfirmed" and
                stderr.strip() == b"executor: exact Kubernetes call refused or unavailable", f"unexpected cancellation: {stderr!r}")
        sql_refusal = query(dispatch["READ"], "fixture_executor", ("23514", "dispatch sent plan or Operation context rejected"))
        save(folder / "deleting.json", deleting)
    else:
        require(process.returncode == 0 and result["Response"]["StatusCode"] == 201 and not stderr and
                after_read["UseState"] == "use_authorized" and not after_read["Error"], f"positive control: {result} {stderr!r}")
        repeated = intake["run"](process_cmd, check=False)
        replay = dict(exit=repeated.returncode, result=json.loads(repeated.stdout), error=repeated.stderr.decode().strip())
        require(replay["exit"] == 1 and not replay["result"]["UseCommitted"] and
                replay["error"] == "executor: command already used or absent" and json.loads(query(dispatch["USE_EVENTS"])) == events,
                f"replay was not refused as already consumed: {replay}")
    save(folder / "dispatch.json", dict(mode=mode, attempt=work["AttemptID"], marker=args["marker"], invocation=invocation,
         process_exit=process.returncode, result=result, stderr=stderr.decode(), before_release=granting, events=events, postgres_session=backend,
         during_delete=during_delete, after_close=closure, closure_row=closure_row, sql_refusal=sql_refusal,
         release_observed_at=released_at, ready=ready, prewrite_read=after_read,
         after_process=json.loads(query(dispatch["LEDGER"])), replay=replay))
    save(folder / "active.json", cr)
    save(folder / "deployment-active.json", read)
    stand.execute("touch", directory + "/done")


def experiment(stand, output):
    install(stand)
    stand.install_database(client_installed=True)
    stand.execute("mkdir", "-m", "700", WIRE)
    stand.execute("openssl", "genpkey", "-algorithm", "ed25519", "-out", "/tmp/identity/artifact.key")
    der = stand.execute("openssl", "pkey", "-in", "/tmp/identity/artifact.key", "-pubout", "-outform", "DER").stdout
    require(len(der) == 44 and der[:12] == bytes.fromhex("302a300506032b6570032100"), "unexpected artifact key")
    cmd = ["docker", "exec", "-w", "/tmp", "-e", "APRIME_INFLIGHT_DIR=" + WIRE, "-e", "APRIME_ENVTEST_ASSETS=/tmp/controller-tools/envtest",
           stand.name, "/tmp/wire.test", "-test.run=^TestInFlightDispatchEnvtest$", "-test.v", "-test.timeout=220s"]
    with (output / "api.log").open("wb") as log, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT) as api:
        try:
            wait_file(stand, WIRE + "/cancel/ready", api, 90)
            target = receive(stand, WIRE + "/target.json")
            save(output / "target.json", target)
            networks = intake["run"](["docker", "inspect", "--format", "{{.HostConfig.NetworkMode}}", stand.name]).stdout.strip()
            require(networks == b"none", "unexpected runtime network")
            stand.enroll(target["endpoint_digest"], target["server_spki"], spec_profile=PROFILE)
            stand.sql((FIXTURES / "workload-attempt-roles.sql").read_text(), variables=[("scope", intake["SCOPE"])])
            lane = dispatch["enroll_lane"](stand, target)
            stand.sql("ALTER ROLE fixture_executor SET log_statement='all'; ALTER ROLE fixture_executor SET log_error_verbosity=verbose;")
            intent = dispatch["new_id"]()
            for revision, mode in enumerate(("cancel", "deliver"), 1):
                run_case(stand, api, mode, revision, intent, output, target, lane, der[12:])
            require(api.wait(timeout=30) == 0, "API observer failed, see api.log")
            for path in ("cancel/deployment-final.json", "cancel/cr-absent.json", "deliver/deployment-final.json"):
                save(output / path, receive(stand, WIRE + "/" + path))
            (output / "deployments.audit.jsonl").write_bytes(stand.execute("cat", WIRE + "/deployments.audit.jsonl").stdout)
            versions = {"postgres": stand.sql("SHOW server_version"), "network": networks.decode(),
                        "kubernetes": stand.execute("/tmp/controller-tools/envtest/kube-apiserver", "--version").stdout.decode().strip(),
                        "etcd": stand.execute("/tmp/controller-tools/envtest/etcd", "--version").stdout.decode().strip()}
            save(output / "versions.json", versions)
        finally:
            if api.poll() is None:
                # The enclosing owner stops the runtime and its children on exit.
                api.terminate()
                api.wait(timeout=15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new results directory inside this checkout")
    output = inside_project(parser.parse_args().output)
    output.mkdir(parents=True, exist_ok=False)
    stand = intake["Stand"]()
    with images(), (output / "store.jsonl").open("x") as journal, redirect_stdout(journal):
        stand.start()
        try:
            experiment(stand, output)
            verify = runpy.run_path(str(HERE / "check-inflight-evidence.py"))["verify"]
            save(output / "result.json", verify(output))
        except Exception:
            log = stand.execute("cat", "/tmp/postgres.log", check=False)
            (output / "database-errors.txt").write_bytes(b"\n".join(
                line for line in log.stdout.splitlines() if b"ERROR:" in line or b"DETAIL:" in line) + b"\n")
            raise
        finally:
            intake["run"](["docker", "stop", "--time=2", stand.name])
    print((output / "result.json").read_text(), end="")


if __name__ == "__main__":
    main()
