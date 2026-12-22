#!/usr/bin/env python3
"""Reconcile a saved pair of native executor runs with the full local Deployment audit and stored operations."""
import argparse
import base64
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path


def require(ok, why):
    if not ok:
        raise ValueError(why)


def data(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def moment(stamp):
    result = datetime.fromisoformat(stamp)
    require(result.utcoffset() is not None, "timestamp without time zone")
    return result


def defaulted_request(template):
    """Reconstruct the v1.37 request audit representation of this narrow zero-replica fixture."""
    spec = template["spec"]
    pod = spec["template"]["spec"]
    container, = pod["containers"]
    default_container = {"resources": {}, "imagePullPolicy": "IfNotPresent", "terminationMessagePolicy": "File",
                         "terminationMessagePath": "/dev/termination-log", **container}
    default_pod = {"restartPolicy": "Always", "terminationGracePeriodSeconds": 30, "dnsPolicy": "ClusterFirst",
                   "securityContext": {}, "schedulerName": "default-scheduler", **pod, "containers": [default_container]}
    default_spec = {"strategy": {"type": "RollingUpdate", "rollingUpdate": {"maxUnavailable": "25%", "maxSurge": "25%"}},
                    "revisionHistoryLimit": 10, "progressDeadlineSeconds": 600, **spec,
                    "template": {**spec["template"], "spec": default_pod}}
    return {"status": {}, **template, "spec": default_spec}


def check_postgres(folder, row, expected):
    """Bind the statements before and after the barrier to the native client's mTLS backend and marker."""
    session = row["postgres_session"]
    pid = session["pid"]
    require(type(pid) is int and pid > 0 and session == dict(pid=pid, login="fixture_executor", client_dn="/CN=fixture_executor",
            client_addr="127.0.0.1", tls="TLSv1.3", application="aprime-executor/v1"), "PostgreSQL executor session differs")
    before, after = ((folder / name).read_text() for name in ("postgres-before.log", "postgres-after.log"))
    require(before and after.startswith(before), "PostgreSQL log before the barrier differs")
    gate = expected["Marker"]["Gate"]
    store = gate["Store"]
    values = [store["UUID"], store["SchemaVersion"], store["CanonicalizationVersion"], gate["Cluster"], row["marker"]]
    args = ", ".join(f"${i} = '{v}'" for i, v in enumerate(values, 1))
    reads = "read_executor_dispatch($1::uuid,$2::integer,$3::integer,$4::uuid,$5::uuid)"
    consume = "consume_dispatch_use($1::uuid,$2::integer,$3::integer,$4::uuid,$5::uuid,$6::text)"

    def statements(raw, wanted):
        entries = [line.partition(f" [{pid}] ") for line in raw.splitlines()]
        require(all(split for _, split, _ in entries), "PostgreSQL backend PID differs")
        prefix = "LOG:  00000: execute <unnamed>: SELECT aprime_gate_api."
        found = []
        for i, (stamp, _, line) in enumerate(entries):
            if line.startswith(prefix):
                call = line.removeprefix(prefix)
                params = args + (f", $6 = '{row['invocation']}'" if call == consume else "")
                require(i + 1 < len(entries) and entries[i+1][2] == "DETAIL:  Parameters: " + params,
                        "PostgreSQL statement parameters differ")
                found.append((call, stamp))
        require([call for call, _ in found] == wanted, "PostgreSQL dispatch statement sequence differs")
        return [stamp for _, stamp in found], [line for _, _, line in entries if line.startswith("ERROR:")]

    _, prior_errors = statements(before, [reads, consume, reads])
    stamps, errors = statements(after[len(before):], [reads])
    refused = folder.name == "cancel"
    require(not prior_errors and errors == (["ERROR:  23514: dispatch sent plan or Operation context rejected"] if refused else []),
            "PostgreSQL final read diagnostic differs")
    read_at = moment(stamps[0].replace(" UTC", "+00:00"))
    # PostgreSQL emits milliseconds, the client records higher precision.
    require(moment(row["release_observed_at"]) < read_at + timedelta(milliseconds=1) and read_at <= moment(row["prewrite_read"]["At"]),
            "PostgreSQL final read outside transport barrier")
    return dict(pid=pid, before_reads=2, after_reads=3, consumes=1, final_read_at=read_at.isoformat(),
                error_sqlstate="23514" if refused else None)


def check_case(folder, target):
    mode = folder.name
    cr = data(folder / "active.json")
    work = data(folder / "attempt/attempt.json")
    reserved = data(folder / "attempt/dispatch-command.json")
    marker = data(folder / "attempt/marker.json")["marker_id"]
    expected = data(folder / "expected.json")
    row = data(folder / "dispatch.json")
    public = data(folder / "policy.json")
    ready, last = (data(folder / name) for name in ("tls-ready.json", "prewrite-read.json"))
    body = cr["spec"]["deploymentTemplate"].encode()
    envelope = data(folder / "attempt/release-envelope.json")
    pred = json.loads(base64.b64decode(envelope["payload"], validate=True))["predicate"]
    operation = work["Operation"]
    require(cr["metadata"]["uid"] == operation["Target"]["UID"] and cr["metadata"]["generation"] == operation["Target"]["Generation"] == 1
            and cr["spec"]["clientRequestID"] == pred["clientRequestID"] == operation["ClientRequestID"] == "inflight-" + mode
            and digest(body) == pred["specDigest"] == operation["SpecDigest"] == reserved["Context"]["Expected"]["specDigest"]
            and pred["canonicalizationVersion"] == reserved["Context"]["Expected"]["canonicalizationVersion"] == "aprime/deployment-template-bytes/v1"
            and operation["ReleaseEnvelopeDigest"] == digest((folder / "attempt/release-envelope.json").read_bytes()),
            "CR, release and admitted projection differ")
    session = reserved["Session"]
    require(expected["Command"] == reserved and session == public["Policy"]["Session"] and
            (session["EndpointDigest"], session["CredentialDigest"], session["LeafSPKIDigest"]) ==
            (digest(target["endpoint"].encode()), target["credential_digest"], target["server_spki"]) and
            reserved["Key"]["Identity"] == {"OperationID": operation["OperationID"], "PlanID": operation["PlanID"], "EffectID": work["EffectID"]},
            "executor, endpoint or reserved work differs")
    invocation = expected["InvocationID"]
    require(row["ready"] == ready and row["prewrite_read"] == last and row["mode"] == mode and
            marker == expected["Marker"]["MarkerID"] == row["marker"] == ready["Marker"] == last["Marker"] and
            invocation == row["invocation"] == ready["Invocation"] == last["Invocation"] and
            row["attempt"] == work["AttemptID"] == reserved["AttemptID"] == ready["Attempt"] == last["Attempt"], "callback identity differs")
    states = row["before_release"]
    use = row["events"]
    gate = expected["Marker"]["Gate"]
    require(len(use) == 2 and [e["state"] for e in use] == states["uses"] == ["unused", "use_authorized"] and
            [e["invocation_id"] for e in use] == [None, invocation] and use[1]["ledger_version"] == use[0]["ledger_version"] + 1 and
            all((e["store_uuid"], e["cluster_id"], e["marker_id"]) == (gate["Store"]["UUID"], gate["Cluster"], marker) for e in use)
            and states["marker"] == states["gate_marker"] == marker and states["closure"] is None and
            states["operation"] == "indeterminate" and states["attempt"] == "executing" and states["dispatch"] == "may_have_been_sent" and
            states["observed_effect"] == "not_checked" and states["holds"] == 1 and states["terminations"] == 0 and
            states["budgets"] == {"attempts": [0, 1], "network_contacts": [0, 1]}, "committed use or budget differs")
    result = data(folder / "executor.stdout.json")
    require(result == row["result"] and result["UseCommitted"] is True and row["stderr"] == (folder/"executor.stderr.txt").read_text(),
            "executor output differs")
    times = [moment(ready["At"])]
    if mode == "cancel":
        closure = row["closure_row"]
        pending = data(folder / "deleting.json")
        require(pending["metadata"]["uid"] == cr["metadata"]["uid"] and pending["metadata"]["deletionTimestamp"] and
                pending["spec"] == cr["spec"] and data(folder/"cr-absent.json")["code"] == 404 and
                closure["operation_id"] == operation["OperationID"] and closure["requested_by"] == "fixture_legacy" and closure["reason"] == "cancelled",
                "explicit closure belongs to different work")
        times.extend([moment(closure["requested_at"]), moment(closure["seen_at"])])
        require(row["during_delete"] == states and row["after_process"] == row["after_close"] == {**states, "closure": "cancelled", "closed_by": "fixture_legacy"}
                and row["sql_refusal"] == {"sqlstate": "23514", "diagnostic": "dispatch sent plan or Operation context rejected"}
                and last["Error"] == "executor: primary gate transaction refused or unconfirmed" and last["UseState"] == last["ReadInvocation"] == ""
                and row["process_exit"] == 1 and result["Response"]["StatusCode"] == 0 and row["replay"] is None, "post-TLS refusal differs")
    else:
        require(row["after_process"] == states and row["after_close"] is None and row["closure_row"] is None and
                not last["Error"] and last["UseState"] == "use_authorized" and last["ReadInvocation"] == invocation and row["process_exit"] == 0
                and result["Response"]["StatusCode"] == 201
                and row["replay"]["exit"] == 1 and row["replay"]["result"]["UseCommitted"] is False and
                row["replay"]["error"] == "executor: command already used or absent", "delivery or replay differs")
    times.extend([moment(row["release_observed_at"]), moment(last["At"])])
    require(times == sorted(times), "closure or client read outside transport barrier")
    postgres = check_postgres(folder, row, expected)
    return dict(mode=mode, cr_uid=cr["metadata"]["uid"], intent=operation["IntentID"], revision=operation["Revision"],
                attempt=work["AttemptID"], marker=marker, invocation=invocation,
                template_sha256=digest(body), tls_ready=ready["At"], closure=row["closure_row"], prewrite_read=last,
                client_exit=row["process_exit"], response=result["Response"]["StatusCode"], use_committed=True,
                effect=states["observed_effect"], postgres=postgres)


def verify(output):
    target = data(output/"target.json")
    cases = [check_case(output/mode, target) for mode in ("cancel", "deliver")]
    require(cases[0]["template_sha256"] == cases[1]["template_sha256"] and cases[0]["intent"] == cases[1]["intent"] and
            [case["revision"] for case in cases] == [1, 2] and
            all(cases[0][k] != cases[1][k] for k in ("cr_uid", "attempt", "marker", "invocation")), "controls do not identify two operations for one template")
    audit = [json.loads(line) for line in (output/"deployments.audit.jsonl").read_bytes().splitlines()]
    reader, writer = "retain-target-reader", "inflight-executor"
    collection = "/apis/apps/v1/namespaces/" + target["namespace"] + "/deployments"
    named = collection + "/" + target["name"]
    expected = [(reader, "get", collection + "/other", 403), (reader, "get", named, 404), (reader, "get", named, 404),
                (reader, "get", named, 404), (writer, "create", collection + "?fieldManager=a-prime-executor", 201), (reader, "get", named, 200)]
    require(len(audit) == len(expected) and len({r["auditID"] for r in audit}) == len(expected), "extra, missing or duplicate Deployment request")
    for event, request in zip(audit, expected, strict=True):
        ref = event["objectRef"]
        require(event["stage"] == "ResponseComplete" and (ref["apiGroup"], ref["resource"], ref["namespace"]) == ("apps", "deployments", target["namespace"]) and
                not ref.get("subresource") and (event["user"]["username"], event["verb"], event["requestURI"], event["responseStatus"]["code"]) == request,
                "API request identity, path or result differs")
    for idx, name in ((1, "cancel/deployment-active.json"), (2, "cancel/deployment-final.json"),
                      (3, "deliver/deployment-active.json"), (5, "deliver/deployment-final.json")):
        read = data(output/name)
        event = audit[idx]
        require(read["audit_id"] == event["auditID"] and read["http_code"] == event["responseStatus"]["code"] and
                moment(read["started_at"]) <= moment(event["requestReceivedTimestamp"]) <= moment(event["stageTimestamp"]) <= moment(read["completed_at"]),
                "independent GET differs from API audit")
    sent = audit[4]
    template = json.loads(data(output/"deliver/active.json")["spec"]["deploymentTemplate"])
    body = sent["requestObject"]
    stored = data(output/"deliver/deployment-final.json")["object"]
    require(sent["level"] == "RequestResponse" and sent["userAgent"] == "aprime-executor/v1" and
            sent["user"]["extra"]["authentication.kubernetes.io/credential-id"] == ["X509SHA256=" + target["credential_digest"].removeprefix("sha256:")] and
            body == defaulted_request(template) and stored["spec"] == body["spec"] == sent["responseObject"]["spec"] and
            stored["metadata"]["uid"] == sent["responseObject"]["metadata"]["uid"] and
            stored["spec"]["replicas"] == 0 and stored["spec"]["template"]["spec"]["containers"][0]["image"] ==
            template["spec"]["template"]["spec"]["containers"][0]["image"], "request body, client certificate or stored Deployment differs")
    require(moment(audit[1]["stageTimestamp"]) <= moment(cases[0]["tls_ready"]) <= moment(cases[0]["prewrite_read"]["At"]) <= moment(audit[2]["requestReceivedTimestamp"])
            and moment(audit[3]["stageTimestamp"]) <= moment(cases[1]["tls_ready"]) <= moment(cases[1]["prewrite_read"]["At"]) <= moment(sent["requestReceivedTimestamp"]),
            "server observations do not bracket the client exchange")
    return dict(cases=cases, deployment_codes=[r["responseStatus"]["code"] for r in audit], cancel_posts=0, deliver_posts=1,
                deployment_uid=stored["metadata"]["uid"], endpoint=target["endpoint"], versions=data(output/"versions.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    try:
        print(json.dumps(verify(parser.parse_args().output), indent=2))
    except (ValueError, KeyError, TypeError, OSError) as err:
        parser.exit(1, f"in-flight evidence refused: {err}\n")
