#!/usr/bin/env python3
"""Observe an actual terminating CR and an admitted PostgreSQL operation on a synchronized local stand."""

import argparse
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
attempts = runpy.run_path(str(HERE / "check-workload-attempt.py"))
intake = attempts["intake"]
require = intake["require"]
new_id = attempts["new_id"]


def record(case, **values):
    intake["record"](case, observed_at=datetime.now(timezone.utc).isoformat(), **values)


@contextmanager
def api_stand(output):
    """Start the private API/CLI runner and release just its own container on failure."""
    api = output / "api"
    with (output / "api.log").open("w") as log:
        proc = subprocess.Popen(["sh", HERE.parent / "gitopshealth/run-docker.sh", "--retain-api", api],
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            yield proc
            require(proc.wait(timeout=100) == 0, f"API or Argo CD check failed, see {log.name}")
        finally:
            if proc.poll() is None:
                coordinate = api / "coordinate"
                if coordinate.is_dir():
                    (coordinate / "abort").touch()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    cidfile = api / "stand.cid"
                    cid = cidfile.read_text().strip() if cidfile.is_file() else ""
                    if re.fullmatch("[a-f0-9]{64}", cid):
                        subprocess.run(["docker", "stop", "--time=2", cid], check=False, capture_output=True, timeout=15)
                    else:
                        proc.terminate()
                    proc.wait(timeout=20)


def observe(phase, proc, output, timeout):
    """Read a complete named API observation while its test holds the resource at this phase."""
    coordinate = output / "api/coordinate"
    deadline = time.monotonic() + timeout
    while not (coordinate / (phase + ".ready")).is_file():
        require(proc.poll() is None, f"API exited before {phase}, see {output / 'api.log'}")
        require(time.monotonic() < deadline, f"timed out waiting for API {phase}")
        time.sleep(0.1)
    return json.loads((output / f"api/store-publication/capture/{phase}.json").read_bytes())


def before_attempt(stand, operation, effect):
    return json.loads(stand.sql("""SELECT json_build_object('operation',o.state,'attempts',
        (SELECT count(*) FROM pipeline_core.effect_attempts WHERE effect_id=e.effect_id),'closures',
        (SELECT count(*) FROM pipeline_admission.operation_closures WHERE operation_id=o.operation_id))
        FROM pipeline_core.operations o JOIN pipeline_core.effects e USING(operation_id)
        WHERE o.operation_id=:'op' AND e.effect_id=:'effect'""", variables=[("op", operation), ("effect", effect)]))


def deployment_audit(capture):
    """Match the three client GET intervals to independent ResponseComplete records from this private API."""
    events = [json.loads(line) for line in (capture / "deployments.audit.jsonl").read_bytes().splitlines()]
    require(len(events) == 4 and len({e["auditID"] for e in events}) == 4, "unexpected Deployment requests or duplicate audit ID")
    target = json.loads((capture / "dispatch-target.json").read_bytes())
    path = "/apis/apps/v1/namespaces/" + target["namespace"] + "/deployments/"
    for event, name in zip(events, ("other",) + (target["name"],) * 3, strict=True):
        ref = event["objectRef"]
        require(event["verb"] == "get" and event["stage"] == "ResponseComplete" and event["level"] == "Metadata" and
                event["requestURI"] == path + name and event["user"]["username"] == "retain-target-reader" and
                (ref["resource"], ref["namespace"], ref["name"], ref.get("subresource")) ==
                ("deployments", target["namespace"], name, None), "unexpected Deployment scope, principal or verb")
    require(events[0]["responseStatus"]["code"] == 403, "missing named-reader scope control")
    measurements = []
    for phase, event in zip(("active", "deleting", "before-teardown"), events[1:], strict=True):
        read = json.loads((capture / ("deployment-" + phase + ".json")).read_bytes())
        times = [datetime.fromisoformat(value) for value in (
            read["started_at"], event["requestReceivedTimestamp"], event["stageTimestamp"], read["completed_at"])]
        ref = event["objectRef"]
        require(times == sorted(times) and event["verb"] == "get" and event["stage"] == "ResponseComplete" and
                event["user"]["username"] == read["principal"] and ref["namespace"] == read["namespace"] and
                ref["name"] == read["name"] and read["status"]["code"] == event["responseStatus"]["code"] == 404,
                f"Deployment audit does not match the {phase} client GET")
        measurements.append({"phase": phase, "audit_id": event["auditID"], "received_at": event["requestReceivedTimestamp"],
                             "target": ref["namespace"] + "/" + ref["name"], "code": event["responseStatus"]["code"]})
    verbs = Counter(event["verb"] for event in events)
    return dict(verbs=verbs, mutation_requests=sum(verbs[k] for k in ("create", "update", "patch", "delete", "deletecollection")),
                scope_control=events[0]["responseStatus"]["code"], matched_gets=measurements)


def check_closure(stand, work, session):
    """Close admission and measure the separate classifier on the complete cohosted schema."""
    op = work["Operation"]
    fresh, fresh_session = new_id(), new_id()
    args = dict(pid=op["PlanID"], iid=op["IntentID"], aid=work["AttemptID"], eid=work["EffectID"], sid=session,
                run=new_id(), second=fresh_session, new_attempt=fresh, op=op["OperationID"])
    def query(sql, login, error=None):
        return stand.sql(sql, login, error, args.items())

    propose = "SELECT pipeline_api.propose_admitted_attempt(:'eid',:'aid',:'sid')"
    cancel = "SELECT pipeline_api.cancel_admitted_operation(:'pid')"
    classify = "SELECT pipeline_api.cancel_admitted_attempt(:'aid',0,1,'OperationCancelled')"
    require(query(propose, "fixture_worker") == work["AttemptID"], "pending-deletion worker replay failed")
    mapping_required = ("23514", "proposed cancellation requires qualified gate ledger mapping")
    require(query("SELECT to_regnamespace('aprime_gate') IS NOT NULL", "postgres") == "t", "expected cohosted DispatchGate")
    early = query(classify, "fixture_coordinator", mapping_required)
    unauthorized = {role: query(cancel, role, ("42501", "permission denied for function cancel_admitted_operation"))
                    for role in ("fixture_status", "fixture_intake")}
    query("SELECT pipeline_api.issue_admitted_session(:'iid',1,'fixture_worker',1,:'second',:'run',600000,'local-config','retain')",
          "fixture_coordinator")
    pending = attempts["state"](stand, work["AttemptID"])
    require(pending == dict(operation="active", attempt="proposed", dispatch="not_committed", attestations=0),
            "unexpected attempt state before explicit closure")
    record("before_explicit_closure", state=pending, replay=work["AttemptID"], early_classification=early, denied=unauthorized)

    query(cancel, "fixture_legacy")
    closed = attempts["state"](stand, work["AttemptID"])
    require(closed == {**pending, "operation": "cancelled"}, "admission closure incorrectly classified the attempt")
    failure = ("23514", "operation is not active deploy")
    replay = query(propose, "fixture_worker", failure)
    later = query("SELECT pipeline_api.propose_admitted_attempt(:'eid',:'new_attempt',:'second')", "fixture_worker", failure)
    record("admission_closed", state=closed, previous_request=replay, fresh_request=later)

    refused = query(classify, "fixture_coordinator", mapping_required)
    repeated = query(classify, "fixture_coordinator", mapping_required)
    evidence = json.loads(query("""SELECT json_build_object('closure',c.reason,'closed_by',c.requested_by,
        'attempt_version',a.state_version,'observed_effect',a.observed_effect_status,
        'attempt_count',(SELECT count(*) FROM pipeline_core.effect_attempts WHERE effect_id=:'eid'),
        'marker_at',a.dispatched_at,'classification_count',(SELECT count(*) FROM pipeline_admission.attempt_terminations WHERE attempt_id=a.attempt_id))
        FROM pipeline_admission.operation_closures c CROSS JOIN pipeline_core.effect_attempts a
        WHERE c.operation_id=:'op' AND a.attempt_id=:'aid'""", "postgres"))
    final = attempts["state"](stand, work["AttemptID"])
    require(final == closed and evidence == dict(closure="cancelled", closed_by="fixture_legacy", attempt_version=0,
            observed_effect="not_checked", attempt_count=1, marker_at=None, classification_count=0),
            "the refused classification changed persisted facts")
    history = json.loads(query("SELECT pipeline_api.read_secureworkload_attempt(:'iid',1,:'aid')", "fixture_intake"))
    require(history == work, "historical CR/attempt identity changed")
    record("classification_unavailable", state=final, evidence=evidence, refusal=refused, repeat=repeated,
           historical_lookup_preserved=True, automatic_retention_completed=False)


def proposed_case(stand, origin, spec, output, begin_delete):
    def hold_for_deletion(operation, effect):
        initial = before_attempt(stand, operation, effect)
        require(initial == dict(operation="active", attempts=0, closures=0), "expected a plan without attempts")
        record("plan_before_delete", uid=origin["uid"], generation=origin["generation"], operation=operation, state=initial)
        meta = begin_delete()
        observed = before_attempt(stand, operation, effect)
        require(initial == observed, "store changed before any SQL closure request")
        record("cr_held_during_delete", uid=meta["uid"], generation=meta["generation"], resource_version=meta["resourceVersion"],
               deletion_timestamp=meta["deletionTimestamp"], finalizers=meta["finalizers"], state=observed)

    work, session = attempts["propose"](stand, origin, spec, new_id(), 1, output / "attempt", before_proposal=hold_for_deletion)
    check_closure(stand, work, session)
    return work


def experiment(stand, output, stage):
    coordinate = output / "api/coordinate"
    capture = output / "api/store-publication/capture"
    with api_stand(output) as proc:
        active = observe("active", proc, output, 900)
        # Dependencies have been prepared and the API has served the first snapshot.
        # Keep both live observations private while the two stores are co-ordinated.
        cid = (output / "api/stand.cid").read_text().strip()
        require(re.fullmatch("[a-f0-9]{64}", cid), "invalid private API container ID")
        intake["run"](["docker", "network", "disconnect", "bridge", cid])
        networks = json.loads(intake["run"](["docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", cid]).stdout)
        pg_mode = intake["run"](["docker", "inspect", "--format", "{{.HostConfig.NetworkMode}}", stand.name]).stdout.decode().strip()
        require(networks == {} and pg_mode == "none", "expected both runtime containers to be isolated")
        target = json.loads((capture / "dispatch-target.json").read_bytes())
        stand.enroll(target["endpoint_digest"], target["server_spki"])
        record("runtime_networks", api=networks, postgres_mode=pg_mode)
        stand.sql((HERE / "testdata/workload-attempt-roles.sql").read_text(), variables=[("scope", intake["SCOPE"])])
        origin = intake["observation"](capture, "active", stand.cluster_identity)

        def begin_delete():
            (coordinate / "active.ack").touch()
            deleting = observe("deleting", proc, output, 60)
            meta = deleting["metadata"]
            require(deleting["apiVersion"] == active["apiVersion"] and deleting["kind"] == active["kind"] and
                    all(meta[k] == active["metadata"][k] for k in ("uid", "name", "namespace")) and
                    meta.get("deletionTimestamp") and meta["resourceVersion"] != active["metadata"]["resourceVersion"] and
                    deleting["spec"] == active["spec"] and deleting.get("status") == active.get("status"),
                    "the terminating CR differs from the admitted incarnation")
            return meta

        if stage == "proposed":
            work = proposed_case(stand, origin, active["spec"], output, begin_delete)
        else:
            dispatch = runpy.run_path(str(HERE / "workload_dispatch.py"))
            work = dispatch["check_dispatch"](stand, origin, active["spec"], output, target, stage, begin_delete)
        (coordinate / "deleting.ack").touch()
    held = json.loads((capture / "before-teardown.json").read_bytes())
    require(held == json.loads((capture / "deleting.json").read_bytes()), "held CR changed during SQL closure")
    missing = json.loads((capture / "after-absent.json").read_bytes())
    replacement = json.loads((capture / "after-replacement.json").read_bytes())
    require(missing["code"] == 404 and replacement["metadata"]["uid"] != origin["uid"] and
            replacement["spec"] == active["spec"] and replacement.get("status") is None, "unexpected CR replacement")
    record("deployment_audit", **deployment_audit(capture))
    record("released_by_fixture", old_uid=origin["uid"], named_get=404, replacement_uid=replacement["metadata"]["uid"],
           replacement_generation=replacement["metadata"]["generation"], operation=work["Operation"]["OperationID"])


def run(output, stage):
    with tempfile.TemporaryDirectory(dir=output) as public:
        cluster = attempts["archive"]["export_profiles"](Path(public))["A"]["cluster"]
    stand = intake["Stand"](cluster)
    stand.start()
    try:
        stand.install_database()
        experiment(stand, output, stage)
    finally:
        intake["run"](["docker", "stop", "--time=2", stand.name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new directory for API observations and store evidence")
    parser.add_argument("--stage", choices=("proposed", "reserved", "marked", "authorized"), default="proposed",
                        help="delete before proposal, after reservation, after the marker, or after SQL use authorization")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with (output / "store.jsonl").open("x+") as journal:
        try:
            with redirect_stdout(journal):
                run(output, args.stage)
        finally:
            journal.seek(0)
            shutil.copyfileobj(journal, sys.stdout)


if __name__ == "__main__":
    main()
