#!/usr/bin/env python3
"""Reconcile API and primary evidence. Exit 1 means a measured open admission, 2 means an invalid or incomplete capture."""
import argparse
import base64
from datetime import datetime
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ACTOR = "retain-watch-status"
READER = "retain-lifecycle"
COLLECTION = "/apis/aprime.example.test/v1alpha1/namespaces/test-ns/secureworkloads"
NAMED = COLLECTION + "/release"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def data(path):
    return json.loads(path.read_bytes())


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def moment(s):
    t = datetime.fromisoformat(s)
    require(t.utcoffset() is not None, "time zone missing")
    return t


def audit_window(events, proc, phase, uid, version):
    agent = "aprime-retain-observation/" + phase
    require(proc["user_agent"] == agent and type(proc["pid"]) is int and proc["pid"] > 0, "wrong controller process")
    own = [e for e in events if e["user"]["username"] == ACTOR and e["userAgent"] == agent]
    watches = [e for e in own if e["verb"] == "watch"]
    held = []
    for e in own:
        path = urlsplit(e["requestURI"])
        q = parse_qs(path.query)
        verb = e["verb"]
        require(e["responseStatus"]["code"] == 200, "unsuccessful controller request")
        if verb in ("list", "watch"):
            require(path.path == COLLECTION and q.get("fieldSelector") == ["metadata.name=release"], "wrong watch scope")
        elif verb == "get":
            require(path.path == NAMED and e["level"] == "RequestResponse", "wrong controller GET")
            meta = e["responseObject"]["metadata"]
            require(meta["uid"] == uid, "controller read a different UID")
            if meta.get("deletionTimestamp") and meta["resourceVersion"] == version:
                held.append(e)
        else:
            require(phase == "initial" and verb == "update" and path.path == NAMED + "/status"
                    and q.get("fieldManager") == ["aprime-status"], "unexpected controller write")
    require(watches and held, "no completed watch and GET of the deleting revision for " + phase)
    # API audit logs long-lived watches when they close. Compare their actual intervals.
    h = min(held, key=lambda e: moment(e["stageTimestamp"]))
    require(any(moment(w["requestReceivedTimestamp"]) <= moment(h["requestReceivedTimestamp"]) <= moment(h["stageTimestamp"]) <= moment(w["stageTimestamp"])
                for w in watches), "GET outside the watch session")
    return h, [w["auditID"] for w in watches], own


def lifecycle_evidence(output, events, deleting, work, windows, samples, first_delete):
    op = work["Operation"]
    meta = deleting["metadata"]
    enrollment = data(output/"retain-enrollment.json")
    require(enrollment["registration"] == dict(PlanID=op["PlanID"], StoreID=work["StoreID"],
            Target=op["Target"], APIGroup="aprime.example.test") and enrollment["acls"] ==
            dict(typed=True,status=False,legacy=False,intake=False,raw_write=False,self_enroll=False), "lifecycle enrollment or permissions differ")
    expected = {"other_store":"42501","other_plan":"42501","other_uid":"23514","other_group":"23514",
                "earlier_generation":"23514","no_deletion":"23514"}
    require({k:v["sqlstate"] for k,v in enrollment["refusals"].items()} == expected, "SQL refusal controls differ")
    own = [e for e in events if e["user"]["username"] == READER]
    sessions, replies = {}, []
    previous_pid, previous_stop = None, None
    for phase in ("initial","restarted"):
        proc = data(output/(phase+"-retain-process.json"))
        start, stop = moment(proc["started_at"]), moment(proc["stopped_at"])
        require(type(proc["pid"]) is int and proc["pid"] > 0 and proc["pid"] != previous_pid and start < stop and
                (previous_stop is None or previous_stop < start), "lifecycle process restart differs")
        previous_pid, previous_stop = proc["pid"], stop
        phase_events = [e for e in own if start <= moment(e["requestReceivedTimestamp"]) <= stop]
        held, watches, active = [], [], []
        for e in phase_events:
            url = urlsplit(e["requestURI"])
            require(e["responseStatus"]["code"] == 200 and e["userAgent"] == "aprime-secureworkload-retain/v1", "unexpected lifecycle identity or HTTP failure")
            if e["verb"] in ("list","watch"):
                require(url.path == COLLECTION and parse_qs(url.query).get("fieldSelector") == ["metadata.name=release"], "wrong lifecycle watch scope")
                if e["verb"] == "watch":
                    watches.append(e["auditID"])
            else:
                require(e["verb"] == "get" and url.path == NAMED and e["responseObject"]["metadata"]["uid"] == meta["uid"],
                        "unexpected lifecycle write or UID")
                if e["responseObject"] == deleting:
                    held.append(e)
                elif not e["responseObject"]["metadata"].get("deletionTimestamp") and moment(e["stageTimestamp"]) <= first_delete:
                    active.append(e)
        require(watches and held and (phase != "initial" or active), "missing lifecycle watch, active control or held GET")
        receipts = rows(output/(phase+"-retain.jsonl"))
        replies.extend(receipts)
        sessions[phase] = dict(pid=proc["pid"], watch=watches, held_get=held[0]["auditID"],
                               served_at=held[0]["stageTimestamp"], actions=[r["Action"] for r in receipts],
                               audit_ids=[e["auditID"] for e in phase_events])
    require(sum(len(s["audit_ids"]) for s in sessions.values()) == len(own), "unattributed lifecycle traffic")
    proof = data(output/"retain-primary.json")
    c = next((r["closure"] for r in samples if r["closure"] and r["phase"] != "after_control"), None)
    if c is None:
        require(not replies and proof == [] and not (output/"retain-replays.json").exists(), "unattributed lifecycle receipt")
        return sessions
    require(c["requested_by"] == "fixture_retain" and len(proof) == 1, "automatic closure lacks the enrolled principal or unique SQL receipt")
    row = proof[0]
    require(row["plan_id"] == op["PlanID"] and row["operation_id"] == op["OperationID"] and
            row["api_group"] == "aprime.example.test" and row["login"] == "fixture_retain" and
            row["generation"] == meta["generation"] and row["resource_version"] == meta["resourceVersion"] and
            moment(row["deletion_timestamp"]) == moment(meta["deletionTimestamp"]), "SQL receipt differs from the served deletion")
    def matches(r):
        return (r["PlanID"],r["OperationID"],r["Reason"],r["RequestedBy"],moment(r["RequestedAt"]),r["FirstResourceVersion"]) == (
            op["PlanID"], op["OperationID"], "cancelled","fixture_retain",moment(c["requested_at"]),meta["resourceVersion"])
    require(replies and all(matches(r) for r in replies) and replies[0]["Action"] == "closed" and
            all(r["Action"] == "already_closed" for r in replies[1:]), "lifecycle process receipts differ from first closure")
    phase = "initial" if windows["initial"]["closure"] else "restarted"
    require(moment(sessions[phase]["served_at"]) <= moment(c["requested_at"]) and "closed" in sessions[phase]["actions"],
            "closure is not attributable to a served GET in the recorded process")
    if phase == "initial":
        require("already_closed" in sessions["restarted"]["actions"], "missing restart acknowledgment")
    concurrent = data(output/"retain-replays.json")
    require(len(concurrent["replies"]) == 4 and all(matches(r) and r["Action"] == "already_closed" for r in concurrent["replies"])
            and all(r["state_version"] == samples[0]["state_version"] + 1 for r in samples if r["closure"])
            and concurrent["state_version"] == samples[-1]["state_version"], "additional closure or incorrect concurrent replay")
    return sessions


def verify(output):
    phase_names = ("initial", "restarted")
    versions, target = data(output/"versions.json"), data(output/"target.json")
    require(versions["network"] == "none", "unexpected runtime network")
    active, accepted, deleting, final = [data(output/(name + ".json")) for name in ("active","accepted","deleting","final")]
    work = data(output/"attempt/attempt.json")
    op = work["Operation"]
    projection = data(output/"projection.json")
    uid = active["metadata"]["uid"]
    bound = dict(ClusterIdentity=target["cluster"], Namespace="test-ns", Name="release", UID=uid, Generation=1)
    payload = (output/"attempt/release-envelope.json").read_bytes()
    signed = json.loads(base64.b64decode(json.loads(payload)["payload"], validate=True))["predicate"]
    spec_digest = "sha256:" + hashlib.sha256(json.dumps(active["spec"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    require(op["Target"] == projection["Target"] == bound and op["Revision"] == 1
            and op["ClientRequestID"] == signed["clientRequestID"] == active["spec"]["clientRequestID"]
            and op["SpecDigest"] == signed["specDigest"] == spec_digest
            and op["ReleaseEnvelopeDigest"] == "sha256:" + hashlib.sha256(payload).hexdigest()
            and active["metadata"]["generation"] == accepted["metadata"]["generation"] == bound["Generation"]
            and all(cr["apiVersion"] == "aprime.example.test/v1alpha1" and cr["kind"] == "SecureWorkload" and
                (cr["metadata"]["namespace"],cr["metadata"]["name"],cr["metadata"]["uid"],cr["spec"]) ==
                ("test-ns","release",uid,active["spec"]) for cr in (active,accepted,deleting,final)), "CR or signed operation binding differs")
    a, p = accepted["metadata"], deleting["metadata"]
    status = accepted["status"]
    require(not active.get("status") and not a.get("deletionTimestamp") and p.get("deletionTimestamp")
            and a["resourceVersion"] != p["resourceVersion"] and "aprime.example.test/hold-for-observation" in p["finalizers"]
            and deleting == final and deleting["status"] == status and status["observedGeneration"] == bound["Generation"]
            and status["operationID"] == projection["OperationID"] == op["OperationID"]
            and status["effectID"] == projection["EffectID"] == work["EffectID"]
            and status["attemptID"] == projection["AttemptID"] == work["AttemptID"]
            and status["conditions"][0]["type"] == projection["Phase"] == "Accepted", "status, finalizer or deleting revision differs")
    events = rows(output/"controller.audit.jsonl")
    require(events and len({e["auditID"] for e in events}) == len(events) and
            all(e["stage"]=="ResponseComplete" and e["objectRef"]["resource"] == "secureworkloads" and
                e["objectRef"]["namespace"] == "test-ns" and e["objectRef"]["apiGroup"] == "aprime.example.test"
                and e["user"]["username"] in (ACTOR, READER, "retain-delete-fixture") for e in events), "audit has unexpected actors or resources")
    deletes = [e for e in events if e["user"]["username"] == "retain-delete-fixture"]
    require(len(deletes) == 1 and deletes[0]["verb"] == "delete" and deletes[0]["requestURI"] == NAMED and
            deletes[0]["responseStatus"]["code"] in (200,202) and deletes[0]["requestObject"]["preconditions"] ==
            {"uid":uid,"resourceVersion":a["resourceVersion"]} and deletes[0]["responseObject"] == deleting and
            p["generation"] >= a["generation"], "DELETE does not identify the admitted revision")
    deleted_at = moment(deletes[0]["requestReceivedTimestamp"])
    samples = rows(output/"store-samples.jsonl")
    phases = list(dict.fromkeys(r["phase"] for r in samples))
    require(phases == ["active", *phase_names, "before_control", "after_control"] and
            [phases.index(r["phase"]) for r in samples] == sorted(phases.index(r["phase"]) for r in samples)
            and [moment(r["db_time"]) for r in samples] == sorted(moment(r["db_time"]) for r in samples), "SQL phases or timestamps out of sequence")
    require(all((r["cr_uid"],r["generation"],r["operation_id"],r["plan_id"],r["attempt_id"],r["attempt"],r["dispatch"],r["effect_status"]) ==
                (uid,1,op["OperationID"],op["PlanID"],work["AttemptID"],"proposed","not_committed","not_checked") for r in samples),
            "SQL samples refer to other work or a dispatched attempt")
    phases_rows = {phase:[r for r in samples if r["phase"]==phase] for phase in phases}
    require(all(len(phases_rows[n]) == 1 for n in ("active","before_control","after_control")) and samples[0]["closure"] is None and
            samples[0]["operation"] == "active" and moment(samples[0]["db_time"]) <= deleted_at, "baseline did not start with an open operation")
    sealed = None
    for r in samples:
        if r["closure"] is None:
            require(sealed is None and r["operation"]=="active", "open operation or closure sequence differs")
        else:
            c = r["closure"]
            require((sealed is None or c == sealed) and r["operation"] == "cancelled" and c["reason"] == "cancelled" and
                    c["operation_id"] == op["OperationID"] and c["requested_by"] and
                    deleted_at <= moment(c["requested_at"]) <= moment(r["db_time"]), "wrong closure or operation state")
            if r["phase"] != "after_control":
                require(c["requested_by"] != "fixture_legacy", "operator closure present in automatic observation window")
            sealed = c
    windows = {}
    processes = [data(output/(phase + "-process.json")) for phase in phase_names]
    require(processes[0]["pid"] != processes[1]["pid"] and processes[0]["source_reads"] > 0 and
            processes[1]["source_reads"] == 0, "process restart or source reads differ")
    require({e["userAgent"] for e in events if e["user"]["username"] == ACTOR} == {pr["user_agent"] for pr in processes},
            "unexpected controller process in audit")
    prior_end = deleted_at
    for phase, proc in zip(phase_names, processes, strict=True):
        h, watches, own = audit_window(events, proc, phase, uid, p["resourceVersion"])
        read = h["responseObject"]
        require(read == deleting, "manager received different terminating CR")
        if phase == "initial":
            writes = [e for e in own if e["verb"]=="update"]
            require(len(writes)==1 and writes[0]["responseObject"]==accepted and moment(writes[0]["stageTimestamp"])<=deleted_at,
                    "missing positive status write before DELETE")
        rs = phases_rows[phase]
        opened, ended = moment(rs[0]["db_time"]), moment(rs[-1]["db_time"])
        require(prior_end <= moment(h["stageTimestamp"]) <= opened and (ended-opened).total_seconds() >= 2 and len(rs) >= 2,
                "incomplete PostgreSQL observation after manager GET")
        prior_end = ended
        windows[phase] = dict(pid=proc["pid"], source_reads=proc["source_reads"], watch_audit_ids=watches, get_audit_id=h["auditID"],
                              get_served_at=h["stageTimestamp"], samples=len(rs), from_db=rs[0]["db_time"], until_db=rs[-1]["db_time"],
                              seconds=(ended-opened).total_seconds(), final_state=rs[-1]["operation"], closure=rs[-1]["closure"])
    control = data(output/"operator-control.json")
    if phases_rows["before_control"][0]["closure"] is None:
        c = samples[-1]["closure"]
        require(c is not None and control and control["actor"] == c["requested_by"] == "fixture_legacy" and
                control["tls"]=="TLSv1.3" and control["client_dn"]=="/CN=fixture_legacy" and control["plan_id"]==op["PlanID"] and
                moment(samples[-2]["db_time"]) <= moment(control["db_time"]) <= moment(c["requested_at"]), "operator control did not close this plan after the windows")
        log = (output/"operator-postgres.log").read_text().splitlines()
        require(log and all(f" [{control['pid']}] " in l for l in log) and
                sum("statement: SELECT pipeline_api.cancel_admitted_operation('" + op["PlanID"] + "')" in l for l in log)==1,
                "operator SQL log does not match the control session")
    else:
        require(control is None and not (output/"operator-postgres.log").exists(), "unexpected operator control")
    result = dict(target=bound, plan_id=op["PlanID"], operation_id=op["OperationID"], attempt_id=work["AttemptID"], versions=versions,
                delete_audit_id=deletes[0]["auditID"], delete_received_at=deletes[0]["requestReceivedTimestamp"],
                held_resource_version=p["resourceVersion"], held_generation=p["generation"], observed_generation=status["observedGeneration"],
                windows=windows, operator_control=control, last_sample=samples[-1],
                closure_seen_before_restart=windows["initial"]["closure"] is not None)
    if any(e["user"]["username"] == READER for e in events) or (output/"retain-enrollment.json").exists():
        result["lifecycle"] = lifecycle_evidence(output, events, deleting, work, windows, samples, deleted_at)
    else:
        require(control is not None, "automatic closure lacks lifecycle evidence")
        if (output/"operator-replay").exists():
            extra = data(output/"operator-replay/result.json")
            r, c = extra["reply"], samples[-1]["closure"]
            require(r["Action"] == "closed_elsewhere" and r["RequestedBy"] == c["requested_by"] == "fixture_legacy" and
                    r["OperationID"] == op["OperationID"] and r["PlanID"] == op["PlanID"] and r["Reason"] == c["reason"] and
                    moment(r["RequestedAt"]) == moment(c["requested_at"]) and r["FirstResourceVersion"] is None and
                    extra["lifecycle_proofs"] == 0 and extra["primary"]["state_version"] == samples[-1]["state_version"] and
                    extra["primary"]["closure"] == c, "incorrect attribution of earlier operator closure")
            result["operator_replay"] = r["Action"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--observations-only", action="store_true", help="validate capture and controls, without requiring timely automatic closure")
    args = parser.parse_args()
    try:
        result = verify(args.output)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.exit(2, f"incomplete or inconsistent capture: {exc}\n")
    print(json.dumps(result, indent=2))
    if not args.observations_only and not result["closure_seen_before_restart"]:
        parser.exit(1, "admission remained open throughout the live controller window\n")
