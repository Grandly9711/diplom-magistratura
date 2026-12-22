#!/usr/bin/env python3
"""Reconcile a local finalizer capture. Exit 2 for missing or contradictory evidence."""
import argparse
import base64
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import runpy
import sys
from urllib.parse import parse_qs, urlsplit

KEY = "aprime.pipeline-tool.dev/lifecycle"
FOREIGN = "fixture.example.test/independent"
USER = "aprime-lifecycle"
COLLECTION = "/apis/aprime.example.test/v1alpha1/namespaces/test-ns/secureworkloads"
NAMED = COLLECTION + "/release"
PAIR = ("pair", "failover")
DELAYED = ("replicas-pin", "replicas-release")
CONCURRENT = (*PAIR, *DELAYED)
WITNESS = ("witness-present", "witness-absent")
retry_versions = runpy.run_path(str(Path(__file__).with_name("retain_retry.py")))["versions"]
STAGES = {
    "baseline": ["before_start", "absent"],
    "restart": ["before_start", "added_without_ack", "pinned", "closure_before_patch", "removed_without_ack", "confirmed"],
    "sole": ["before_start", "pinned", "absent"],
    "marked": ["before_start", "pinned", "marker", "unresolved"],
    "bound": ["before_start", "pinned", "bound"],
    "missing": ["before_start", "absent"],
    "recreated": ["before_start", "absent"],
    **dict.fromkeys(PAIR, ["before_start", "both_ready", "closed", "recovered"]),
    "replicas-pin": ["before_start", "pinned", "after_stale", "final"],
    "replicas-release": ["before_start", "pinned", "withheld", "after_stale", "final"],
    "retired": ["before_start", "pinned", "bound", "after_owner"],
    **dict.fromkeys(WITNESS, ["before_start", "pinned", "marker", "response", "unresolved", "observed"]),
}
PROCESSES = {"baseline": ["previous"], "restart": ["before-pin", "after-pin", "after-closure", "confirm"],
             "sole": ["sole"], "marked": ["marked"], "bound": ["bound"], "missing": ["first-read"], "recreated": ["first-read"]}
PROCESSES.update(dict.fromkeys(PAIR, ["first", "second", "restarted"]))
PROCESSES.update(dict.fromkeys(DELAYED, ["slow", "fast"]))
PROCESSES["retired"] = ["owner-change"]
PROCESSES.update({mode: [mode] for mode in WITNESS})


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def time(value):
    date = datetime.fromisoformat(value)
    require(date.utcoffset() is not None, "timestamp without time zone")
    return date


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def subject(e):
    return e["user"]["username"]


def code(e):
    return e["responseStatus"]["code"]


def meta(e):
    return e["responseObject"]["metadata"]


def identities(folder, active, work, mode):
    o, t = work["Operation"], work["Operation"]["Target"]
    m, s = active["metadata"], active["spec"]
    raw = (folder / "release-envelope.json").read_bytes()
    signed = json.loads(base64.b64decode(json.loads(raw)["payload"], validate=True))["predicate"]
    require(t == dict(ClusterIdentity=read(folder / "target.json")["cluster"], Namespace="test-ns", Name="release",
                      UID=m["uid"], Generation=m["generation"]) and o["Revision"] == (2 if mode in ("bound","retired") else 1), "admitted target differs")
    require((active["kind"], active["apiVersion"], m["namespace"], m["name"], m["generation"]) ==
            ("SecureWorkload", "aprime.example.test/v1alpha1", t["Namespace"], t["Name"], 1), "unexpected CR")
    whole = json.dumps(s, sort_keys=True, separators=(",", ":")).encode()
    if mode in ("marked", *WITNESS):
        enrolled = s["deploymentTemplate"].encode()
        require(signed["canonicalizationVersion"] == "aprime/deployment-template-bytes/v1" and digest(whole) != digest(enrolled),
                "expected exact template-byte profile")
    else:
        enrolled = whole
        require(signed["canonicalizationVersion"] == "fixture/secureworkload-spec/v1", "wrong full-spec profile")
    require(o["ClientRequestID"] == s["clientRequestID"] == signed["clientRequestID"] and
            o["SpecDigest"] == signed["specDigest"] == digest(enrolled)
            and o["ReleaseEnvelopeDigest"] == digest(raw) and signed["clusterIdentity"] == t["ClusterIdentity"]
            and (signed["namespace"], signed["resourceName"]) == (m["namespace"], m["name"]), "signed intake differs")
    require(read(folder / "retain-enrollment.json")["registration"] == dict(StoreID=work["StoreID"], PlanID=o["PlanID"],
            APIGroup="aprime.example.test", Target=t), "different enrolled store, plan or target")


def credential(e, digest):
    return (digest.startswith("sha256:") and len(digest) == 71 and
            e["user"].get("extra", {}).get("authentication.kubernetes.io/credential-id") == ["X509SHA256=" + digest[7:]])


def process_events(folder, mode, events, op):
    expected = PROCESSES[mode]
    procs = read(folder / "processes.json")
    require([p["phase"] for p in procs] == expected and len({p["pid"] for p in procs}) == len(procs), "process sequence")
    ua = "aprime-secureworkload-retain/" + ("v1" if mode == "baseline" else "v2")
    own = [e for e in events if e["userAgent"].startswith("aprime-secureworkload-retain/")]
    by_phase = {}
    last = None
    for index, p in enumerate(procs):
        start, stop = time(p["started_at"]), time(p["stopped_at"])
        require(p["pid"] > 0 and (mode in CONCURRENT or last is None or last < start) and start < stop and
                p["killed"] == (mode == "restart" and index < len(procs)-1), "restart timing or exit evidence differs")
        last = stop
        phase = p["phase"]
        batch = sorted((e for e in own if start <= time(e["requestReceivedTimestamp"]) <= stop
                        and (mode not in CONCURRENT or credential(e, p["api_credential"]))),
                       key=lambda e: time(e["requestReceivedTimestamp"]))
        require(any(e["verb"] == "watch" for e in batch) and any(e["verb"] == "get" for e in batch), "watch or named GET missing: " + phase)
        for e in batch:
            url = urlsplit(e["requestURI"])
            require(subject(e) == USER and e["userAgent"] == ua and e["objectRef"]["resource"] == "secureworkloads"
                    and e["objectRef"]["namespace"] == "test-ns", "wrong command or API identity")
            if e["verb"] in ("watch", "list"):
                require(code(e) == 200 and url.path == COLLECTION and parse_qs(url.query).get("fieldSelector") == ["metadata.name=release"], "collection scope")
            else:
                require(e["level"] == "RequestResponse" and url.path == NAMED and
                        ((e["verb"] == "get" and code(e) in (200,404)) or
                         (mode != "baseline" and e["verb"] == "patch" and parse_qs(url.query) == {"fieldManager":[USER]})),
                        "unexpected lifecycle resource, method or response")
        replies = lines(folder / (phase + ".jsonl"))
        require(all((r["PlanID"], r["OperationID"]) == (op["PlanID"],op["OperationID"]) for r in replies), "receipt refers to different work")
        by_phase[phase] = batch, replies
    attributed = Counter(e["auditID"] for batch, _ in by_phase.values() for e in batch)
    require(attributed == Counter(e["auditID"] for e in own), "missing or multiply attributed command traffic")
    return by_phase


def check_patch(batch, e, uid):
    prior = [g for g in batch if g["verb"] == "get" and time(g["stageTimestamp"]) <= time(e["requestReceivedTimestamp"])]
    require(prior and code(prior[-1]) == 200, "PATCH has no recent successful GET in same process")
    m = meta(prior[-1])
    keys = m.get("finalizers", [])
    add = KEY not in keys
    updated = [*keys, KEY] if add else [x for x in keys if x != KEY]
    require(m["uid"] == uid and bool(m.get("deletionTimestamp")) != add and
            e["requestObject"] == [{"op":"test","path":"/metadata/uid","value":uid},
                                   {"op":"test","path":"/metadata/resourceVersion","value":m["resourceVersion"]},
                                   {"op":"add","path":"/metadata/finalizers","value":updated}],
            "PATCH differs from fresh UID, resourceVersion or foreign finalizers")
    after = meta(e)
    require(after["uid"] == uid and after.get("finalizers", []) == updated and
            (after["resourceVersion"] != m["resourceVersion"] or (not updated and after.get("deletionTimestamp"))), "PATCH response differs")
    return "add" if add else "remove"


def closure_receipt(folder, last, deletion):
    history = read(folder / "closure-history.json")
    receipts = history["receipts"]
    require(history["closures"] == [last["closure"]] and len(receipts) == 1, "expected one closure row and one retained receipt")
    receipt = receipts[0]
    m = meta(deletion)
    require(receipt["plan_id"] == last["plan"] and receipt["operation_id"] == last["op"] and receipt["role_oid"].isdigit() and
            receipt["api_group"] == "aprime.example.test" and receipt["generation"] == m["generation"] and
            receipt["resource_version"] == m["resourceVersion"] and time(receipt["deletion_timestamp"]) == time(m["deletionTimestamp"]),
            "closure receipt and deleting object differ")
    return dict(plan=last["plan"], closure_rows=len(history["closures"]), retain_receipts=len(receipts))


def restart_stdout(folder, versions, process, events, final, recovered):
    """Bind the observer's receive time to this PID, its first complete stdout line and its named API read."""
    path = folder / "restart-stdout.json"
    timed = versions.get("timed_restart_stdout", False)
    require(type(timed) is bool and timed == path.is_file(), "restart stdout observation disagrees with the capture profile")
    if not timed:
        return {}
    stamp = read(path)
    raw, newline, _ = (folder / "restarted.jsonl").read_bytes().partition(b"\n")
    require(newline and stamp["pid"] == process["pid"] and stamp["line_sha256"] == digest(raw + newline),
            "restart stdout PID or first-line digest differs")
    decision = json.loads(raw)
    require((decision["Action"], decision["Phase"], decision["PlanID"], decision["OperationID"]) ==
            ("released", "released", recovered["plan"], recovered["op"]), "first restart receipt identifies a different decision")
    at = time(stamp["received_at"])
    require(time(process["started_at"]) <= at <= min(time(process["stopped_at"]), time(recovered["db_at"])),
            "restart stdout receipt outside the process lifetime or recovery sample")
    require(any(e["verb"] == "get" and code(e) == 200 and e["responseObject"] == final and
                time(e["requestReceivedTimestamp"]) <= at for e in events), "restart receipt lacks a corresponding named GET")
    return {"restart_stdout": stamp}


def observed_gets(sessions, snapshot, sampled_at):
    """Locate each process's first completed named GET of the snapshot by the primary sample time."""
    cutoff = time(sampled_at)
    found = {}
    for phase, (events, _) in sessions.items():
        matches = (e for e in events if e["verb"] == "get" and code(e) == 200
                   and e["responseObject"] == snapshot and time(e["stageTimestamp"]) <= cutoff)
        first = min(matches, key=lambda e: (time(e["stageTimestamp"]), e["auditID"]), default=None)
        if first is not None:
            found[phase] = first["auditID"]
    return found


def continuity(folder, versions, db, sessions, deletion, successful):
    """Join primary rows to named API reads and process credentials for one enrolled plan."""
    mode = versions["mode"]
    first, pinned, closed, last = db
    uid, op = first["uid"], first["op"]
    removed = [e for _, action, e in successful if action == "remove"]
    m = meta(deletion)
    final = read(folder / "final.json")
    require(len(removed) == 1 and removed[0]["responseObject"] == final and
            final["metadata"]["finalizers"] == [FOREIGN] and final["metadata"]["uid"] == uid and
            m["finalizers"] == [FOREIGN, KEY] and final["metadata"]["deletionTimestamp"] == m["deletionTimestamp"],
            "final object or foreign finalizer differs")
    for batch, _ in sessions.values():
        for e in batch:
            if e["verb"] in ("get", "patch") and code(e) == 200:
                require(meta(e)["uid"] == uid and FOREIGN in meta(e)["finalizers"], "foreign key or enrolled UID missing on API readback")
    result = dict(closure_receipt(folder, last, deletion), foreign_finalizer=FOREIGN, operation_versions=[r["version"] for r in db])
    if mode in PAIR:
        p, q, restart = read(folder / "processes.json")
        require(p["api_credential"] == restart["api_credential"] != q["api_credential"] and
                all(proc["sql_login"] == "fixture_retain" and proc["db_credential"] == p["db_credential"] for proc in (p, q, restart)),
                "replica identities differ from the registered profiles")
        before_delete = time(deletion["requestReceivedTimestamp"])
        require(time(p["started_at"]) < time(q["started_at"]) <= time(pinned["db_at"]) < time(p["stopped_at"]) and
                time(q["started_at"]) < before_delete <= time(closed["db_at"]) < time(restart["started_at"]) and
                time(p["stopped_at"]) < time(restart["started_at"]) < time(last["db_at"]) <= time(q["stopped_at"]) and
                (before_delete < time(p["stopped_at"])) == (mode == "pair"), "replica process lifetimes")
        installed = read(folder / "both-pinned.json")
        pin_reads = observed_gets(sessions, installed, pinned["db_at"])
        require(set(pin_reads) == {"first", "second"}, "missing pre-deletion pin observation")
        require(pinned["operation"] == "active" and pinned["version"] == first["version"]
                and all(row[k] is None for row in (first, pinned) for k in ("retained_at", "released_at", "release_observation")),
                "primary already records a closure or release at pin")
        require(installed["metadata"]["resourceVersion"] == pinned["pin_rv"] and
                installed["metadata"]["finalizers"] == [FOREIGN, KEY] and
                read(folder / "after-close.json") == final and all(not r["bindings"] for r in db) and
                {k: v for k, v in closed.items() if k not in ("stage","db_at")} ==
                {k: v for k, v in last.items() if k not in ("stage","db_at")}, "durable result changed across recovery")
        restarted, replies = sessions["restarted"]
        require(replies and all(r["Action"] == "released" for r in replies) and
                all(e["verb"] in ("get", "watch", "list") for e in restarted) and
                any(e["verb"] == "get" and e["responseObject"] == final for e in restarted),
                "missing read-only confirmation after restart")
        release_reads = observed_gets(sessions, final, last["db_at"])
        require("restarted" in release_reads, "no completed returning GET by the recovery sample")
        # These two runs have no bindings or attempts and both workers reach the pin barrier.
        rank = {"add": 0, "pinned": 1, "remove": 2, "confirm": 2, "released": 3}
        for phase in ("first", "second"):
            actions = [r["Action"] for r in sessions[phase][1] if r["Action"] != "retry"]
            order = [rank.get(action, -1) for action in actions]
            terminal = "pinned" if mode == "failover" and phase == "first" else "released"
            require("pinned" in actions and actions[-1] == terminal and -1 not in order and order == sorted(order),
                    "missing or out-of-order replica decision: " + phase)
        receipt = restart_stdout(folder, versions, restart, restarted, final, last)
        phase_evidence = {}
        for row, obj, reads in ((pinned, installed, pin_reads), (last, final, release_reads)):
            phase_evidence[row["phase"]] = dict(sample=row["stage"], sampled_at=row["db_at"], operation=row["operation"],
                operation_version=row["version"], resource_version=obj["metadata"]["resourceVersion"],
                finalizers=obj["metadata"]["finalizers"], get_audit_ids=reads)
        return dict(result, live_replicas=2, restart_decision=replies[-1]["Action"], phase_evidence=phase_evidence, **receipt)

    prior = read(folder / "prior-attempt/attempt.json")
    owner = read(folder / "owner-change.json")
    require(first["bindings"] == pinned["bindings"] == closed["bindings"] and len(closed["bindings"]) == 1,
            "prior binding changed before the owner action")
    binding = closed["bindings"][0]
    after = owner["binding"]
    require(binding["state"] == "active" and binding["established_by_operation"] == prior["Operation"]["OperationID"] != op
            and binding["resource_id"] == prior["ResourceID"] and owner["role"] == owner["table_owner"] == "pipeline_owner"
            and owner["session_user"] == "postgres" and owner["retain_can_update"] is False and last["bindings"] == [after]
            and after == dict(binding, state="retired", state_version=binding["state_version"] + 1, updated_at=after["updated_at"]),
            "owner or changed binding differs from the enrolled resource")
    require(closed["phase"] == "blocked" and closed["released_at"] is None and closed["retained_at"] is None and
            read(folder / "held.json") == deletion["responseObject"] and
            time(closed["db_at"]) < time(after["updated_at"]) <= time(owner["changed_at"]) <= time(last["retained_at"]),
            "binding hold and owner transition out of order")
    return dict(result, binding_before=binding["state"], binding_after=after["state"], owner=owner["role"])


def delayed_replica(folder, mode, sessions, samples, deletion):
    """Tie the rejected delayed decision to its original API read and primary lock."""
    pin, after, final = (samples[k] for k in ("pinned", "after_stale", "final"))
    barrier = samples.get("withheld", pin)
    first, last = read(folder / "sql-wait.json")
    processes = {p["phase"]: p for p in read(folder / "processes.json")}
    slow, fast = (processes[k] for k in ("slow", "fast"))
    require((slow["sql_login"], fast["sql_login"]) == ("fixture_retain_slow", "fixture_retain") and
            slow["api_credential"] != fast["api_credential"] and slow["db_credential"] != fast["db_credential"],
            "expected two distinct replica identities")
    require({k: v for k, v in first.items() if k != "db_at"} == {k: v for k, v in last.items() if k != "db_at"} and
            first["holder"] != first["pid"] and first["login"] == slow["sql_login"] and
            first["tls"] == "TLSv1.3" and first["client_dn"] in ("CN=fixture_retain_slow", "/CN=fixture_retain_slow") and
            "pipeline_api.manage_secureworkload_finalizer(" in first["query"] and
            time(first["query_start"]) <= time(first["db_at"]) < time(pin["db_at"]) <=
            time(barrier["db_at"]) <= time(last["db_at"]) < time(after["db_at"]),
            "original lifecycle decision did not wait across the primary phase change")
    batch, replies = sessions["slow"]
    original = read(folder / "active.json")
    retry_phase = "releasing" if mode == "replicas-release" else "pinned"
    initial_version = samples["before_start"]["phase_version"]
    require(any(e["verb"] == "get" and e["responseObject"] == original and
                time(e["stageTimestamp"]) <= time(first["query_start"]) for e in batch) and
            replies and (replies[0]["Action"], replies[0]["Phase"]) == ("retry", retry_phase) and
            retry_versions(replies[0]) == (initial_version, barrier["phase_version"]) and
            any(r["Action"] == "released" for r in replies) and
            any(r["Action"] == "released" for r in sessions["fast"][1]),
            "delayed GET did not produce a retry and a subsequent release")
    require(any(e["verb"] == "get" and code(e) == 200 and meta(e)["uid"] == pin["uid"] and
                meta(e)["resourceVersion"] != original["metadata"]["resourceVersion"] and
                time(e["requestReceivedTimestamp"]) > time(last["db_at"]) for e in batch),
            "slow replica did not reread the object after its retry")
    require(pin["phase_version"] == initial_version + 1 and after["phase"] == retry_phase and
            after == dict(barrier, stage=after["stage"], db_at=after["db_at"]) and
            after["released_at"] is None and final["phase_version"] == initial_version + 3,
            "stale decision changed the primary phase or closure")
    snapshot = read(folder / "after-stale.json")
    require(snapshot["metadata"]["uid"] == pin["uid"] and snapshot["metadata"]["finalizers"] == [FOREIGN, KEY] and
            read(folder / "final.json")["metadata"]["finalizers"] == [FOREIGN],
            "delayed decision or removal changed finalizer ownership")
    if mode == "replicas-release":
        require(snapshot == read(folder / "held-before.json") == deletion["responseObject"] and
                after["retained_at"] == final["retained_at"], "release was confirmed before the permitted PATCH")
    else:
        require(snapshot["metadata"]["resourceVersion"] == pin["pin_rv"] and after["closure"] is None,
                "pin changed while both replicas watched the live object")
    return dict(delayed_phase=after["phase"], phase_version=final["phase_version"],
                **closure_receipt(folder, final, deletion))


def verify(folder, *, require_sessions=False):
    versions, active, work = (read(folder / (n + ".json")) for n in ("versions","active","work"))
    mode = versions["mode"]
    require(mode in STAGES and versions["network"] == "none", "unknown scenario or network")
    identities(folder, active, work, mode)
    op = work["Operation"]
    m = active["metadata"]
    uid = m["uid"]
    require(m.get("finalizers", []) == ([FOREIGN] if mode in ("restart","retired",*CONCURRENT,*WITNESS) else []) and not m.get("deletionTimestamp"), "unexpected starting finalizers")
    events = lines(folder / "audit.jsonl")
    require(events and len({e["auditID"] for e in events}) == len(events) and all(e["stage"] == "ResponseComplete" for e in events), "non-unique or incomplete audit")
    data = [e for e in events if e["objectRef"]["resource"] == "deployments"]
    if mode not in WITNESS:
        require(len(data) >= 2 and all(e["verb"] == "get" and code(e) == 404 and subject(e) == "lifecycle-data-plane" and
                e["requestURI"] == "/apis/apps/v1/namespaces/test-ns/deployments/application" for e in data), "Deployment read controls or mutation")
    for login, body in [(USER, {"spec":{"revision":"two"}}), ("lifecycle-spec", {"metadata":{"finalizers":[KEY]}})]:
        require(any(subject(e) == login and e["verb"] == "patch" and e["requestURI"] == NAMED + "?dryRun=All"
                    and e.get("requestObject") == body and code(e) == 422 and "aprime-lifecycle-owner" in e["responseStatus"]["message"]
                    for e in events), "missing admission refusal for " + login)
    deletions = [e for e in events if e["verb"] == "delete"]
    require(len(deletions) == 1, "expected one DELETE")
    deletion = deletions[0]
    require(subject(deletion) == "lifecycle-delete" and deletion["requestURI"] == NAMED and code(deletion) in (200,202), "DELETE identity or status")
    db = lines(folder / "primary.jsonl")
    require([r["stage"] for r in db] == STAGES[mode] and all((r["uid"], r["op"], r["plan"]) == (uid, op["OperationID"],op["PlanID"]) for r in db), "wrong primary samples")
    require(all(time(a["db_at"]) < time(b["db_at"]) for a,b in zip(db,db[1:])), "primary sample order")
    s = {r["stage"]:r for r in db}
    first, last = db[0], db[-1]
    require(first["operation"] == "active" and first["closure"] is None and first["pin_rv"] is None and
            first["phase"] == (None if mode == "baseline" else "pinning"), "wrong initial state")
    installed = s.get("both_ready", s.get("pinned",{}))
    require(deletion["requestObject"]["preconditions"] == dict(uid=uid,resourceVersion=installed.get("pin_rv") or m["resourceVersion"]), "DELETE preconditions")
    sessions = process_events(folder,mode,events,op)
    api = [e for batch,_ in sessions.values() for e in batch]
    gets = [e for e in api if e["verb"] == "get"]
    patches = sorted(((p, e) for p, (batch, _) in sessions.items() for e in batch if e["verb"] == "patch"),
                     key=lambda row: time(row[1]["stageTimestamp"]))
    successful, denied = [], []
    for p,e in patches:
        if mode in CONCURRENT and code(e) in (409, 422):
            require(e["responseObject"].get("status") == "Failure" and p != "restarted",
                    "unexpected API response from a replica")
            denied.append(e)
        elif code(e) == 403:
            require((mode == "replicas-release" or mode == "restart" and p == "after-pin") and
                    "forbidden" in e["responseStatus"]["message"].lower(), "unexpected PATCH denial")
            denied.append(e)
        else:
            require(code(e) == 200, "failed lifecycle PATCH")
            successful.append((p,check_patch(sessions[p][0],e,uid),e))
    expected = {"restart":[("before-pin","add"),("after-closure","remove")], "marked":[("marked","add")],
                "bound":[("bound","add")], "sole":[("sole","add"),("sole","remove")],
                "retired":[("owner-change","add"),("owner-change","remove")],
                **{key: [(key,"add")] for key in WITNESS}}
    if mode in PAIR:
        require([a for _,a,_ in successful] == ["add","remove"] and successful[0][0] == "first" and
                (mode != "failover" or successful[1][0] == "second"), "unexpected finalizer changes")
    elif mode in DELAYED:
        require([a for _, a, _ in successful] == ["add", "remove"] and successful[0][0] == "fast" and
                any(code(e) == 403 for e in denied) == (mode == "replicas-release"), "unexpected replica PATCH sequence")
    else:
        require([(p,a) for p,a,_ in successful] == expected.get(mode,[]) and bool(denied) == (mode == "restart"), "PATCH sequence")
    if mode not in ("marked", *WITNESS):
        require(all(not r["attempts"] for r in db), "unexpected Attempt")
    if mode == "baseline":
        # The watch can trigger the GET while DELETE is still sending its response.
        require(any(e["responseObject"] == active and time(e["stageTimestamp"]) <= time(deletion["requestReceivedTimestamp"]) for e in gets)
                and any(code(e) == 404 and time(deletion["requestReceivedTimestamp"]) <= time(e["requestReceivedTimestamp"])
                        <= time(e["stageTimestamp"]) <= time(last["db_at"]) for e in gets)
                and all((r["closure"],r["phase"],r["operation"],r["version"]) == (None,None,"active",first["version"]) for r in db)
                and not sessions["previous"][1], "v1 gap not established")
    else:
        require(read(folder/"finalizer-acls.json") == dict(manage=True,raw_state=False,v1_closure=False,status_manage=False,generic_cancel=False), "SQL permission drift")
        refusals = read(folder/"scope-refusals.json")
        require(refusals.pop("wrong_digest_field") == dict(Action="hold",Phase="blocked",PlanID=op["PlanID"],OperationID=op["OperationID"])
                and {key:row["sqlstate"] for key,row in refusals.items()} ==
                dict(store="42501",plan="42501",group="42501",uid="23514"), "SQL scope refusal differs")
        closed = [r for r in db if r["closure"]]
        c = last["closure"]
        closers = ("fixture_retain", "fixture_retain_slow") if mode in DELAYED else ("fixture_retain",)
        require(closed and c["operation_id"] == op["OperationID"] and c["reason"] == "cancelled" and c["requested_by"] in closers
                and time(deletion["requestReceivedTimestamp"]) <= time(c["requested_at"]) <= time(last["db_at"]) and
                all(r["closure"] == c and r["version"] == last["version"] for r in closed), "closure differs between samples")
        close_gets = [e for e in gets if time(e["stageTimestamp"]) <= time(c["requested_at"]) and
                      (code(e) == 404 if mode == "missing" else
                       code(e) == 200 and (meta(e)["uid"] != uid if mode == "recreated" else meta(e)["uid"] == uid and meta(e).get("deletionTimestamp")))]
        require(close_gets, "closure lacks corresponding prior GET")
        if mode not in ("marked", "bound", *WITNESS):
            reason = {"missing":"not_found","recreated":"other_uid"}.get(mode,"deleting")
            require(last["phase"] == "released" and last["release_observation"] == reason and last["operation"] == "cancelled" and
                    last["version"] == first["version"] + 1 and time(c["requested_at"]) <= time(last["retained_at"]) <= time(last["released_at"]) <= time(last["db_at"]),
                    "primary release decision or acknowledgement")
            ack = [e for e in gets if time(last["retained_at"]) <= time(e["requestReceivedTimestamp"]) <= time(e["stageTimestamp"]) <= time(last["released_at"])]
            if mode in ("missing","sole"):
                require(any(code(e) == 404 for e in ack), "missing confirming GET 404")
            elif mode == "recreated":
                replacement = read(folder/"replacement.json")
                require(replacement["metadata"]["uid"] != uid and replacement["metadata"]["name"] == m["name"]
                        and any(e["responseObject"] == replacement for e in ack), "no confirming GET of replacement UID")
            elif mode == "restart":
                require(any(code(e) == 200 and e in sessions["confirm"][0] and e["responseObject"] == read(folder/"final.json") for e in ack), "no post-restart confirming GET")
            else:
                require(any(code(e) == 200 and e["responseObject"] == read(folder/"final.json") for e in ack), "missing release confirmation from the API")
            for _,a,e in successful:
                if a == "remove":
                    require(time(last["retained_at"]) <= time(e["requestReceivedTimestamp"]) <= time(e["stageTimestamp"]) <= time(last["released_at"]), "PATCH outside durable decision and ack")
        if installed:
            pinned = installed
            added = successful[0][2]
            require(pinned["phase"] == "pinned" and pinned["pin_rv"] == meta(added)["resourceVersion"] and pinned["closure"] is None and
                    any(e["responseObject"] == added["responseObject"] and time(added["stageTimestamp"]) <= time(e["requestReceivedTimestamp"]) <= time(e["stageTimestamp"]) <= time(pinned["db_at"]) for e in gets),
                    "pin lacks fresh read of installed key")
        if mode == "restart":
            require(s["added_without_ack"]["phase"] == "pinning" and s["added_without_ack"]["pin_rv"] is None and
                    read(folder/"added.json") == successful[0][2]["responseObject"] and read(folder/"patch-denied.json") == deletion["responseObject"] and
                    read(folder/"removed.json") == read(folder/"final.json") == successful[1][2]["responseObject"], "interrupted API snapshots")
            require(all(s[tag]["phase"] == "releasing" and s[tag]["released_at"] is None and s[tag]["retained_at"] == last["retained_at"]
                        for tag in ("closure_before_patch","removed_without_ack")) and
                    time(s["closure_before_patch"]["db_at"]) < time(successful[1][2]["requestReceivedTimestamp"]) and
                    time(successful[1][2]["stageTimestamp"]) <= time(s["removed_without_ack"]["db_at"]) < time(last["released_at"]), "interrupted primary decisions")
            require(read(folder/"injected-failures.json") == ["fixture lifecycle acknowledgement refused: "+p for p in ("pinned","released")], "SQL fault controls")
        if mode in ("marked", "bound", *WITNESS):
            require(last["phase"] == "blocked" and last["retained_at"] is None and last["released_at"] is None
                    and read(folder/"held.json") == read(folder/"final.json") == deletion["responseObject"] and
                    KEY in meta(deletion)["finalizers"], "terminating CR or retained key differs")
        if mode == "bound":
            prior = read(folder/"prior-attempt/attempt.json")
            bindings = first["bindings"]
            require(len(bindings) == 1 and bindings[0]["state"] == "active" and bindings[0]["resource_id"] == prior["ResourceID"]
                    and op["OperationID"] != bindings[0]["established_by_operation"] == prior["Operation"]["OperationID"]
                    and all(r["bindings"] == bindings for r in db) and last["operation"] == "cancelled",
                    "prior active binding changed or belonged to the wrong operation")
        if mode in ("marked", *WITNESS):
            attempt = dict(id=work["AttemptID"],state="executing",dispatch="may_have_been_sent")
            marker = read(folder/"attempt/marker.json")
            ledger = [e for e in lines(folder/"store.jsonl") if e.get("case") == "dispatch_marked"]
            require(read(folder/"reserve-before-pin.json") == dict(sqlstate="23514",diagnostic="SecureWorkload lifecycle is not pinned")
                    and read(folder/"attempt/dispatch-command.json")["AttemptID"] == attempt["id"] and len(ledger) == 1 and
                    ledger[0]["state"]["marker"] == ledger[0]["state"]["gate_marker"] == marker["marker_id"] and
                    ledger[0]["state"]["uses"] == ["unused"] and ledger[0]["executor_read"] == "unused"
                    and s["pinned"]["attempts"] == first["attempts"] == [dict(id=attempt["id"],state="proposed",dispatch="not_committed")]
                    and s["marker"]["attempts"] == [attempt] and (mode in WITNESS or last["attempts"] == [attempt]) and s["marker"]["phase"] == "pinned"
                    and last["operation"] == "indeterminate", "unresolved dispatch differs")
        expected_actions = {"restart":[{"add"},{"pinned"},{"remove"},{"released"}], "sole":[{"add","pinned","remove","released"}],
                            "missing":[{"confirm","released"}], "recreated":[{"confirm","released"}],
                            "marked":[{"add","pinned","hold"}], "bound":[{"add","pinned","hold"}],
                            "retired":[{"add","pinned","hold","remove","released"}],
                            **dict.fromkeys(WITNESS, [{"add","pinned","hold"}])}
        phases = {"add":"pinning","pinned":"pinned","remove":"releasing","confirm":"releasing","released":"released","hold":"blocked"}
        for index, (batch, replies) in enumerate(sessions.values()):
            require(len(replies) <= sum(e["verb"] == "get" for e in batch), "more decisions than named reads")
            previous = 0
            for reply in replies:
                action, phase = reply["Action"], reply["Phase"]
                if action == "retry":
                    observed, current = retry_versions(reply)
                    require(mode in CONCURRENT and phase in phases.values() and observed >= previous,
                            "retry did not follow a fresh lifecycle read")
                    previous = current
                else:
                    require(action in phases and phases[action] == phase, "invalid phase in process receipt")
            if mode not in CONCURRENT:
                require({r["Action"] for r in replies} == expected_actions[mode][index], "process decision receipts")
    extra = continuity(folder, versions, db, sessions, deletion, successful) if mode in (*PAIR,"retired") else {}
    if mode in DELAYED:
        extra = delayed_replica(folder, mode, sessions, s, deletion)
    pg_log = folder / "postgres-sessions.log"
    if require_sessions or versions.get("postgres_sessions") or pg_log.exists():
        require(mode in PAIR and versions.get("postgres_sessions") is True, "capture has no declared PostgreSQL session measurement")
        sampler = runpy.run_path(str(Path(__file__).with_name("retain_sessions.py")))
        decisions = sum(len(replies) for _, replies in sessions.values())
        extra["postgres_sessions"] = sampler["measure"](pg_log, op["PlanID"], decisions, read(folder / "postgres-function-calls.json"))
    if mode in WITNESS:
        require(meta(deletion)["finalizers"] == [FOREIGN, KEY], "foreign finalizer or Retain hold missing")
        evidence = runpy.run_path(str(Path(__file__).with_name("retain_observation_evidence.py")))
        extra = closure_receipt(folder, last, deletion) | evidence["verify"](folder, mode, work, data, s)
    return dict(case=mode, result="baseline_gap" if mode == "baseline" else "pass", uid=uid, op=op["OperationID"],
                phase=last["phase"], operation=last["operation"], patches=[a for _,a,_ in successful], patch_denials=len(denied),
                processes=len(sessions), get_codes=dict(Counter(code(e) for e in gets)), deployment_reads=sum(e["verb"]=="get" for e in data),
                deployment_writes=sum(e["verb"]!="get" and 200 <= code(e) < 300 for e in data),
                deletion_at=deletion["requestReceivedTimestamp"], retained_at=last["retained_at"], released_at=last["released_at"], **extra)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--require-finalizer", action="store_true")
    parser.add_argument("--require-sessions", action="store_true", help="require a measured pair or failover capture")
    args = parser.parse_args()
    try:
        result = verify(args.capture, require_sessions=args.require_sessions)
    except (ValueError, KeyError, OSError, TypeError, IndexError) as error:
        print("invalid evidence:", error, file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, indent=2))
    sys.exit(int(args.require_finalizer and result["result"] != "pass"))
