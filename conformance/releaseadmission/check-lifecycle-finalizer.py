#!/usr/bin/env python3
"""Exercise lifecycle ownership, PostgreSQL fencing and process recovery on disposable local API and primary instances."""
import argparse
import base64
from contextlib import redirect_stdout
import json
from pathlib import Path
import runpy
import subprocess
import time

HERE = Path(__file__).resolve().parent
watched = runpy.run_path(str(HERE / "check-watched-retain.py"))
wire, attempts, intake = (watched[k] for k in ("wire","attempts","intake"))
dispatch = wire["dispatch"]
require, save, DIR = watched["require"], watched["save"], watched["DIR"]
replicas = runpy.run_path(str(HERE / "lifecycle_replicas.py"))
pg_sessions = runpy.run_path(str(HERE / "retain_sessions.py"))
REPLICA_CASES = ("replicas-pin", "replicas-release")
ARCHIVED_REPLICA_CASES = ("replicas-pin-v2", "replicas-release-v2")
CONTINUITY_CASES = ("pair", "failover", "retired")
WITNESS_CASES = ("witness-present", "witness-absent")
CASES = ("baseline","restart","missing","recreated","marked","sole","bound",*REPLICA_CASES,*CONTINUITY_CASES,*WITNESS_CASES)
STATE = """SELECT jsonb_build_object('db_at',clock_timestamp(),'uid',i.cr_uid,'plan',p.plan_id,'op',p.operation_id,
 'phase',l.phase,'phase_version',l.phase_version,'pin_rv',l.pinned_rv,'retained_at',l.retained_at,'release_observation',l.release_observation,
 'released_at',l.released_at,'operation',o.state,'version',o.state_version,'closure',to_jsonb(c),
 'bindings',(SELECT coalesce(jsonb_agg(to_jsonb(b) ORDER BY b.binding_id),'[]')
     FROM pipeline_core.resource_bindings b WHERE b.resource_id IN
     (SELECT resource_id FROM pipeline_core.plan_resources WHERE plan_id=p.plan_id)),
 'attempts',(SELECT coalesce(jsonb_agg(jsonb_build_object('id',a.attempt_id,'state',a.state,'dispatch',a.dispatch_status)),'[]')
    FROM pipeline_core.effects e JOIN pipeline_core.effect_attempts a USING(effect_id) WHERE e.operation_id=p.operation_id))
 FROM pipeline_admission.secureworkload_intakes i JOIN pipeline_admission.plans p USING(scope_id,intent_id,revision)
 JOIN pipeline_core.operations o ON o.operation_id=p.operation_id LEFT JOIN pipeline_admission.operation_closures c ON c.operation_id=o.operation_id
 LEFT JOIN pipeline_admission.secureworkload_lifecycles l USING(cluster_identity,cr_uid) WHERE p.plan_id=:'pid'"""


def seed_prior_binding(stand, origin, spec, out, iid):
    """Set up a fixture-owned prior binding with database constraints enabled."""
    old_spec = dict(spec, clientRequestID="previous-binding")
    old_origin = dict(origin, uid=attempts["new_id"](), clientRequestID=old_spec["clientRequestID"],
                      specDigest=intake["digest"](intake["encode"](old_spec)))
    release = stand.release(old_spec, iid, "workload/release", 1)
    old, _ = attempts["propose"](stand, old_origin, old_spec, iid, 1, out/"prior-attempt", release=release)
    params = {k:attempts["new_id"]() for k in ("wkey","evidence","request","proof","binding")}
    params.update(attempt=old["AttemptID"], operation=old["Operation"]["OperationID"],
                  resource=old["ResourceID"], authorization=old["AuthorizationID"], scope=intake["SCOPE"])
    stand.sql((intake["FIXTURES"]/"lifecycle-binding.sql").read_text(), variables=params.items())


def check_scope(stand, work, active, template_profile):
    """Try other targets with the actual enrolled mTLS login before it watches the API."""
    op = work["Operation"]
    seen = dict(UID="", ResourceVersion="", Generation=0, SpecDigest="", Policy="", Held=False, DeletingAt=None)
    base = dict(store=work["StoreID"], plan=op["PlanID"], grp="aprime.example.test",
                target=json.dumps(op["Target"]), seen=json.dumps(seen))
    results = {}
    for label, delta, code, reason in (
        ("store", {"store":attempts["new_id"]()}, "42501", "unregistered lifecycle principal or store"),
        ("plan", {"plan":attempts["new_id"]()}, "42501", "unregistered lifecycle principal or store"),
        ("group", {"grp":"other.example.test"}, "42501", "unregistered lifecycle principal or store"),
        ("uid", {"target":json.dumps(dict(op["Target"], UID="unregistered"))}, "23514", "unregistered lifecycle target"),
    ):
        results[label] = stand.sql("SELECT pipeline_api.manage_secureworkload_finalizer(:'store',:'plan',:'grp',:'target',:'seen')",
                                   "fixture_retain", (code,reason), (base|delta).items(), client_cert=True)
    # A digest in the wrong input field must not authorize a pin. Roll back
    # this negative control so the subsequent live worker uses the same plan.
    seen.update(UID=op["Target"]["UID"], Generation=op["Target"]["Generation"],
                ResourceVersion=active["metadata"]["resourceVersion"], Policy="Retain",
                SpecDigest=op["SpecDigest"] if template_profile else "",
                TemplateDigest="" if template_profile else op["SpecDigest"])
    refused = stand.sql("""BEGIN;
        SELECT pipeline_api.manage_secureworkload_finalizer(:'store',:'plan',:'grp',:'target',:'seen'::jsonb ||
            jsonb_build_object('LifecycleVersion',
                pipeline_api.read_secureworkload_lifecycle_version(:'store',:'plan',:'grp',:'target')));
        ROLLBACK;""",
                        "fixture_retain", variables=(base|dict(seen=json.dumps(seen))).items(), client_cert=True)
    decision = json.loads(refused)
    require(decision == dict(Action="hold",Phase="blocked",PlanID=op["PlanID"],OperationID=op["OperationID"]), "alternate digest accepted")
    results["wrong_digest_field"] = decision
    return results


def coordinate(stand, mode, out, api, http_control=None):
    pg_before = None
    def wait(n, timeout=50):
        wire["wait_file"](stand, DIR+"/"+n, api, timeout)
    def signal(n):
        stand.execute("touch",DIR+"/"+n)
    def get(n):
        value=wire["receive"](stand, DIR+"/"+n)
        save(out/n,value)
        return value
    def sample(tag, phase=None):
        until=time.monotonic()+25
        while True:
            row=json.loads(stand.sql(STATE, variables=[("pid",plan_id)]))
            if phase is None or row["phase"]==phase:
                with (out/"primary.jsonl").open("a") as f:
                    print(json.dumps(dict(stage=tag,**row)),file=f)
                return row
            require(api.poll() is None and time.monotonic()<until, f"{tag}: expected {phase}, got {row}")
            time.sleep(.08)
    def await_fault(phase):
        until=time.monotonic()+20
        line="fixture lifecycle acknowledgement refused: "+phase
        while line.encode() not in stand.execute("cat","/tmp/postgres.log").stdout:
            require(api.poll() is None and time.monotonic()<until, "missing injected database failure: "+phase)
            time.sleep(.08)
        return line
    def start_profile(work):
        nonlocal plan_id, pg_before
        plan_id=work["Operation"]["PlanID"]
        save(out/"work.json",work)
        watched["enroll_retainer"](stand,work,out)
        if mode!="baseline":
            stand.sql("REVOKE pipeline_secureworkload_retainer FROM fixture_retain; GRANT pipeline_secureworkload_finalizer TO fixture_retain")
            acls=json.loads(stand.sql("""SELECT jsonb_build_object(
              'manage',has_function_privilege('fixture_retain','pipeline_api.manage_secureworkload_finalizer(uuid,uuid,text,jsonb,jsonb)','EXECUTE'),
              'generic_cancel',has_function_privilege('fixture_retain','pipeline_api.cancel_admitted_operation(uuid)','EXECUTE'),
              'v1_closure',has_function_privilege('fixture_retain','pipeline_api.retain_secureworkload(uuid,uuid,jsonb)','EXECUTE'),
              'raw_state',has_table_privilege('fixture_retain','pipeline_admission.secureworkload_lifecycles','UPDATE'),
              'status_manage',has_function_privilege('fixture_status','pipeline_api.manage_secureworkload_finalizer(uuid,uuid,text,jsonb,jsonb)','EXECUTE'))"""))
            require(acls==dict(manage=True,generic_cancel=False,v1_closure=False,raw_state=False,status_manage=False),"unexpected v2 grants")
            save(out/"finalizer-acls.json",acls)
            save(out/"scope-refusals.json",check_scope(stand,work,active,template is not None))
        if mode in REPLICA_CASES:
            replicas["enroll_slow"](stand,plan_id,DIR,intake)
        if mode in ("pair", "failover"):
            pg_before = pg_sessions["begin"](stand, plan_id)
        sample("before_start")
        signal("enrolled")

    wait("active.ready",90)
    active,target=get("active.json"),get("target.json")
    spec=active["spec"]
    template=None
    profile="fixture/secureworkload-spec/v1"
    if mode=="marked" or mode in WITNESS_CASES:
        template=(intake["FIXTURES"]/"dispatch-create.json").read_bytes()
        origin=wire["public_origin"](active,stand,spec["clientRequestID"],template)
        profile=wire["PROFILE"]
    else:
        origin=intake["observation"](out,"active",stand.cluster_identity)
    address_digest=intake["digest"](target["endpoint"].encode())
    stand.enroll(address_digest,target["spki"],spec_profile=profile)
    stand.sql((intake["FIXTURES"]/"workload-attempt-roles.sql").read_text(),variables=[("scope",intake["SCOPE"])])
    if mode!="baseline":
        stand.sql("""INSERT INTO pipeline_admission.secureworkload_lifecycles
          (cluster_identity,cr_uid,scope_id,namespace,resource_name,api_group,full_spec_profile)
          VALUES(:'cluster',:'uid',:'scope','test-ns','release','aprime.example.test',nullif(:'whole',''))""",
          variables=[("cluster",origin["clusterIdentity"]),("uid",origin["uid"]),("scope",intake["SCOPE"]),("whole","" if template else profile)])
    if mode=="restart":
        stand.sql((intake["FIXTURES"]/"lifecycle-fault.sql").read_text())
    intent=attempts["new_id"]()
    revision=1
    if mode in ("bound", "retired"):
        seed_prior_binding(stand,origin,spec,out,intent)
        revision=2
    release=stand.release(spec,intent,"workload/release",revision,template=template)
    (out/"release-envelope.json").write_bytes(base64.b64decode(release["Material"]["Envelope"],validate=True))
    plan_id=None
    if template is not None:
        target_wire=dict(name="application",namespace=origin["namespace"],server_spki=target["spki"],endpoint=target["endpoint"],
                         endpoint_digest=address_digest,credential_digest=target["executor_credential"] if mode in WITNESS_CASES else target["data_credential"])
        lane=dispatch["enroll_lane"](stand,target_wire)
        def before_reservation(work,query):
            refusal=query(dispatch["RESERVE"],"fixture_worker",("23514","SecureWorkload lifecycle is not pinned"))
            save(out/"reserve-before-pin.json",refusal)
            start_profile(work)
            sample("pinned","pinned")
        work,args,reserved,command=dispatch["reserve"](stand,origin,spec,out,target_wire,lane,release,{"code":404},before_reservation=before_reservation)
        def query(sql,login,error=None):
            return stand.sql(sql,login,error,args.items())
        dispatch["commit_marker"](query,args,reserved,command,out)
        sample("marker")
        if mode in WITNESS_CASES:
            witness=runpy.run_path(str(HERE/"retain_witness.py"))
            comparison=witness["dispatch_once"](stand,wire,DIR,out,mode,work,args,command,release,target_wire)
            sample("response")
        signal("delete");wait("held.ready")
        sample("unresolved","blocked")
        if mode in WITNESS_CASES:
            witness["observe"](stand,wire,DIR,out,mode,args,target_wire,comparison)
            sample("observed","blocked")
    else:
        stand.process("authorize","fixture_authorizer",release)
        stand.process("admit-workload","fixture_intake",release,origin,head=revision-1)
        args=dict(iid=intent,revision=str(revision),pid=attempts["new_id"](),sid=attempts["new_id"](),run=attempts["new_id"](),
                  template=base64.b64decode(release["Template"],validate=True).hex())
        def query(sql,login):
            return stand.sql(sql,login,variables=args.items())
        attempts["seal_plan"](query)
        op=json.loads(query("SELECT pipeline_api.read_secureworkload_operation(:'iid',:revision)", "fixture_intake"))
        start_profile(dict(StoreID=stand.policy["store"]["uuid"],Operation=op))
        if mode in ("pair", "failover"):
            wait("both-ready")
            sample("both_ready", "pinned")
            signal("delete")
            wait("closed-ready")
            sample("closed", "released")
            signal("restart")
            wait("restored-ready")
            sample("recovered", "released")
        elif mode == "retired":
            sample("pinned", "pinned")
            signal("delete")
            wait("held.ready")
            held = sample("bound", "blocked")
            prior = json.loads((out/"prior-attempt/attempt.json").read_bytes())
            bindings = held["bindings"]
            require(len(bindings) == 1 and bindings[0]["established_by_operation"] == prior["Operation"]["OperationID"]
                    and bindings[0]["resource_id"] == prior["ResourceID"] and bindings[0]["state"] == "active",
                    "expected the prior operation's binding on the enrolled resource")
            owner = json.loads(stand.sql((intake["FIXTURES"]/"retire-fixture-binding.sql").read_text(),
                variables=[(k,str(bindings[0][k])) for k in ("binding_id","owner_instance_id","established_by_operation","resource_id","state_version")]))
            save(out/"owner-change.json", owner)
            wait("released-ready")
            sample("after_owner", "released")
        elif mode in REPLICA_CASES:
            replicas["coordinate"](stand,mode,wait,signal,sample,out,save)
        elif mode=="restart":
            wait("added.ready")
            errors=[await_fault("pinned")]
            sample("added_without_ack","pinning")
            signal("stop-pin");wait("pin-stopped")
            stand.sql("DELETE FROM public.fixture_lifecycle_fault WHERE phase='pinned'")
            signal("resume-pin");sample("pinned","pinned");signal("delete");wait("held.ready")
            sample("closure_before_patch","releasing")
            signal("stop-release");wait("release-stopped");signal("resume-release");wait("removed.ready")
            errors.append(await_fault("released"))
            sample("removed_without_ack","releasing")
            signal("stop-confirm");wait("confirm-stopped")
            stand.sql("DELETE FROM public.fixture_lifecycle_fault WHERE phase='released'")
            signal("resume-confirm");sample("confirmed","released")
            save(out/"injected-failures.json",errors)
        elif mode=="sole":
            sample("pinned","pinned")
            signal("delete");wait("absent.ready")
            sample("absent","released")
        elif mode=="bound":
            sample("pinned","pinned")
            signal("delete"); wait("held.ready")
            sample("bound","blocked")
        else:
            wait("absent.ready")
            sample("absent",None if mode=="baseline" else "released")
    signal("finish")
    require(api.wait(timeout=30)==0,"local Kubernetes fixture failed; see api.log")
    if mode in ("pair", "failover"):
        pg_after = pg_sessions["save_log"](stand, plan_id, out / "postgres-sessions.log")
        save(out / "postgres-function-calls.json", {"before": pg_before, "after": pg_after})
    processes=get("processes.json")
    for rec in processes:
        name=rec["phase"]+".jsonl"
        (out/name).write_bytes(stand.execute("cat",DIR+"/"+name).stdout)
    for name in {"restart":["added","patch-denied","removed","final"],"marked":["held","final"],"bound":["held","final"],"recreated":["replacement"],"sole":["added"]}.get(mode,[]):
        get(name+".json")
    if mode in ("pair", "failover"):
        for name in ("both-pinned.json", "after-close.json", "final.json", "restart-stdout.json"):
            get(name)
    if http_control:
        get("application-plan.json")
        get("application-server.json")
        name = "application-requests.jsonl"
        (out / name).write_bytes(stand.execute("cat", DIR + "/" + name).stdout)
    if mode == "retired" or mode in WITNESS_CASES:
        for name in ("held.json", "final.json"):
            get(name)
    if mode == "witness-present":
        get("deployment-final.json")
    if mode in (*CONTINUITY_CASES,*WITNESS_CASES,*REPLICA_CASES):
        save(out/"closure-history.json", json.loads(stand.sql("""SELECT jsonb_build_object(
            'closures',(SELECT coalesce(jsonb_agg(to_jsonb(c)), '[]') FROM pipeline_admission.operation_closures c
                JOIN pipeline_admission.plans p USING(operation_id) WHERE p.plan_id=:'pid'),
            'receipts',(SELECT coalesce(jsonb_agg(to_jsonb(r)), '[]') FROM pipeline_admission.secureworkload_retain_receipts r WHERE r.plan_id=:'pid'))""",
            variables=[("pid",plan_id)])))
    if mode in REPLICA_CASES:
        for name in ["final","after-stale", *(["held-before"] if mode.startswith("replicas-release") else [])]:
            get(name+".json")
    (out/"audit.jsonl").write_bytes(stand.execute("cat",DIR+"/audit.jsonl").stdout)


def experiment(stand, mode, out, binary, http_control=None):
    wire["install"](stand)
    stand.install_database(client_installed=True)
    stand.execute("mkdir","-m","700",DIR)
    network=intake["run"](["docker","inspect","--format","{{.HostConfig.NetworkMode}}",stand.name]).stdout.decode().strip()
    require(network=="none","runtime requires isolated network")
    versions=dict(mode=mode,network=network,postgres=stand.sql("SHOW server_version"),
        kube=stand.execute("/tmp/controller-tools/envtest/kube-apiserver","--version").stdout.decode().strip(),
        etcd=stand.execute("/tmp/controller-tools/envtest/etcd","--version").stdout.decode().splitlines()[0])
    tests = "^TestManagedFinalizerEnvtest$"
    if mode in ("pair", "failover"):
        versions["timed_restart_stdout"] = True
        versions["postgres_sessions"] = True
        tests = "^Test(ManagedFinalizerEnvtest|RetainStdoutFirstCompleteLine)$"
    if http_control:
        versions["loopback_http_control"] = http_control
    save(out/"versions.json",versions)
    cmd=["docker","exec","-w","/tmp","-e","APRIME_FINALIZER_DIR="+DIR,"-e","APRIME_FINALIZER_CASE="+mode,
         "-e","APRIME_RETAIN_EXECUTABLE="+binary,"-e","APRIME_ENVTEST_ASSETS=/tmp/controller-tools/envtest",
         *(["-e", "APRIME_RETAIN_HTTP_CONTROL=" + http_control] if http_control else []),
         stand.name,"/tmp/wire.test","-test.run="+tests,"-test.v","-test.timeout=240s"]
    with (out/"api.log").open("xb") as log,subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT) as api:
        try:
            coordinate(stand,mode,out,api,http_control)
        except Exception:
            pg = stand.execute("cat", "/tmp/postgres.log", check=False)
            errors = [line for line in pg.stdout.decode(errors="replace").splitlines() if "ERROR:" in line]
            (out/"postgres-errors.log").write_text("\n".join(errors[-12:])+"\n")
            raise
        finally:
            if api.poll() is None:
                api.terminate()
                api.wait(timeout=10)


def main():
    evidence = runpy.run_path(str(HERE / "check-lifecycle-evidence.py"))
    checked = [case for case in CASES if case in evidence["STAGES"] and case in evidence["PROCESSES"]]

    def case_with_evidence(name):
        if name in ARCHIVED_REPLICA_CASES:
            raise argparse.ArgumentTypeError(f"NOT_RUN {name}: the unfenced 039 baseline requires its archived source and schema")
        if name in CASES and name not in checked:
            raise argparse.ArgumentTypeError(f"NOT_RUN {name}: no complete lifecycle evidence check for this Retain v2 scenario")
        return name

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=checked, type=case_with_evidence, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--application-control", choices=("healthy", "one-503", "one-timeout", "one-wrong-body"),
                        help="observe a loopback HTTP fixture in pair or failover")
    args = parser.parse_args()
    if args.application_control and args.case not in ("pair", "failover"):
        parser.error("--application-control requires pair or failover")
    out=wire["inside_project"](args.output)
    out.mkdir(parents=True,exist_ok=False)
    stand=intake["Stand"]()
    with wire["images"](), (out/"store.jsonl").open("x") as journal, redirect_stdout(journal):
        stand.start()
        try:
            experiment(stand,args.case,out,"/tmp/retain",args.application_control)
        finally:
            intake["run"](["docker","stop","--time=2",stand.name])
    result = evidence["verify"](out)
    if args.application_control:
        observer = runpy.run_path(str(HERE / "measure-application-availability.py"))
        application = observer["measure"](out)
        save(out / "application-availability.json", application)
        observer["check_loopback_control"](out, args.application_control, application)
        result["loopback_http_control"] = dict(control=args.application_control, requests=application["result"])
    save(out/"result.json",result)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
