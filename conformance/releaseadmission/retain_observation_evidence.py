"""Recheck the two public DSSE envelopes, the observed API bytes and the enrolled plan in a local capture."""
import base64
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def pg_bytes(value):
    return base64.b64decode(value.replace("\n", ""), validate=True)


def verify_envelope(directory, envelope, kind, public, key_form):
    """OpenSSL checks the signature over the exact PAE frame using the supplied public key."""
    require(envelope["payloadType"] == kind and len(envelope["signatures"]) == 1, "unexpected DSSE profile")
    payload = base64.b64decode(envelope["payload"], validate=True)
    signature = base64.b64decode(envelope["signatures"][0]["sig"], validate=True)
    frame = b" ".join((b"DSSEv1", str(len(kind)).encode(), kind.encode(), str(len(payload)).encode(), payload))
    for name, data in (("key",public), ("signature",signature), ("frame",frame)):
        (directory / name).write_bytes(data)
    check = subprocess.run(["openssl","pkeyutl","-verify","-rawin","-pubin","-keyform",key_form,"-inkey","key",
                            "-sigfile","signature","-in","frame"], cwd=directory, capture_output=True, timeout=10)
    require(check.returncode == 0, "invalid signature for " + kind)
    return payload, signature


def verify(folder, mode, work, events, stages):
    def read(name):
        return json.loads((folder / (name + ".json")).read_bytes())
    def at(value):
        stamp = datetime.fromisoformat(value)
        require(stamp.utcoffset() is not None, "missing time zone")
        return stamp
    present = mode == "witness-present"
    write_code, get_code = (201, 200) if present else (403, 404)
    target, expected = read("target"), read("observation-expected")
    operation = work["Operation"]
    template = base64.b64decode(expected["Template"], validate=True)
    require((expected["StoreID"], expected["OperationID"], expected["AttemptID"], expected["EffectID"], expected["ResourceID"]) ==
            (work["StoreID"], operation["OperationID"], work["AttemptID"], work["EffectID"], work["ResourceID"]) and
            template == read("active")["spec"]["deploymentTemplate"].encode() and sha(template) == expected["TemplateDigest"] == operation["SpecDigest"] and
            expected["ExpectedUID"] == "", "comparison inputs differ from admission")
    desired = json.loads(template)
    require(desired["metadata"]["annotations"][expected["OwnerAnnotation"]] == expected["OwnerRef"] and
            desired["spec"]["replicas"] == 0, "wrong comparison owner or fixture replicas")

    audit = sorted(events, key=lambda e: at(e["requestReceivedTimestamp"]))
    collection = "/apis/apps/v1/namespaces/test-ns/deployments"
    named = collection + "/application"
    patterns = [("lifecycle-data-plane","data","get",named,404),
                ("retain-outcome-executor","executor","create",collection+"?fieldManager=a-prime-executor",write_code),
                ("retain-outcome-witness","witness","get",named,get_code),
                ("lifecycle-data-plane","data","get",named,get_code)]
    require(len(audit) == len(patterns) and len({target[p + "_credential"] for p in ("data","executor","witness")}) == 3,
            "expected three separate API credentials and four Deployment requests")
    for e, (actor, role, verb, uri, code) in zip(audit, patterns, strict=True):
        require((e["user"]["username"], e["verb"], e["requestURI"], e["responseStatus"]["code"]) == (actor,verb,uri,code)
                and e["user"]["extra"]["authentication.kubernetes.io/credential-id"] == ["X509SHA256=" + target[role + "_credential"].removeprefix("sha256:")],
                "unmatched Deployment audit entry for " + actor)
    post, get = audit[1:3]
    require(post["level"] == get["level"] == "RequestResponse" and post["userAgent"] == "aprime-executor/v1"
            and get["userAgent"] == "aprime-observation-witness/v1", "executor or Witness API evidence")
    dispatched = read("executor.stdout")
    uses, invocation = read("executor-use"), read("executor-expected")
    require(read("dispatch-result") == dict(exit_code=0,http_status=write_code,attempt_version=3) and
            dispatched["UseCommitted"] is True and dispatched["Response"]["StatusCode"] == write_code and
            invocation["Command"]["AttemptID"] == work["AttemptID"] and invocation["Marker"]["MarkerID"] == read("attempt/marker")["marker_id"] and
            [(u["state"],u["invocation_id"],u["marker_id"]) for u in uses] ==
            [("unused",None,invocation["Marker"]["MarkerID"]),("use_authorized",invocation["InvocationID"],invocation["Marker"]["MarkerID"])],
            "executor response or committed use differs")
    attempt = dict(id=work["AttemptID"],state="verifying",dispatch="response_received")
    require(all(stages[k]["attempts"] == [attempt] for k in ("response","unresolved","observed")) and
            stages["unresolved"]["phase"] == stages["observed"]["phase"] == "blocked" and
            stages["response"]["phase"] == "pinned" and stages["marker"]["closure"] is None and stages["response"]["closure"] is None and
            at(stages["marker"]["db_at"]) < at(post["requestReceivedTimestamp"]) <= at(post["stageTimestamp"]) <= at(stages["response"]["db_at"])
            < at(stages["unresolved"]["db_at"]) < at(get["requestReceivedTimestamp"]), "observation does not follow the retained decision")

    current, request, receipt = read("current-observation"), read("observation-request"), read("witness-receipt")
    saved = current["saved"]
    trust_raw = (folder / "observation-trust.json").read_bytes()
    envelope = json.loads(pg_bytes(saved["envelope"]))
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        directory = Path(temp)
        trust_bytes, _ = verify_envelope(directory, json.loads(trust_raw), "application/vnd.aprime.witness-trust.v1+json",
                                         (folder / "observation-root.pem").read_bytes(), "PEM")
        trust = json.loads(trust_bytes)
        public = base64.b64decode(trust["publicKey"], validate=True)
        require(trust["version"] == "aprime-witness-trust/v1" and trust["purpose"] == "observation_witness" and len(public) == 32,
                "unexpected trusted Witness key")
        payload, signature = verify_envelope(directory, envelope, "application/vnd.aprime.observation.v1+json",
                                             bytes.fromhex("302a300506032b6570032100") + public, "DER")
    msg, result, ctx = json.loads(payload), read("observation-match"), saved["context"]
    q, snapshot = msg["challenge"], msg["snapshot"]
    raw = pg_bytes(current["responseBody"])
    body = json.loads(raw)
    require(saved["payloadDigest"] == result["PayloadDigest"] == sha(payload) and payload == pg_bytes(saved["payload"]) and
            saved["signatureDigest"] == sha(signature) and msg["keyId"] == ctx["keyId"] == trust["keyId"] == envelope["signatures"][0]["keyid"]
            and ctx["bundleDigest"] == sha(trust_raw) and ctx["keyDigest"] == sha(public) and ctx["keyStatus"] == "active"
            and ctx["requestState"] == "answered" and ctx["currentTrustEpoch"] == q["trustEpoch"] == trust["epoch"]
            and read("signature-check") == {"signatureStatus":"valid"}, "signature or saved key binding differs")
    sc = request["scope"]
    require((q["storeId"],q["clusterId"],q["namespace"],q["name"],q["container"],q["endpointDigest"],q["leafSPKIDigest"]) ==
            (sc["StoreID"],sc["ClusterID"],sc["Namespace"],sc["Deployment"],sc["Container"],sc["EndpointDigest"],sc["LeafSPKIDigest"]) ==
            (work["StoreID"],invocation["Marker"]["Gate"]["Cluster"],"test-ns","application","app",sha(target["endpoint"].encode()),target["spki"])
            and q["operationId"] == operation["OperationID"] and q["effectId"] == work["EffectID"] and q["attemptId"] == request["attempt"] == work["AttemptID"]
            and q["resourceId"] == request["resource"] == work["ResourceID"] and q["declaredTargetDigest"] == expected["TargetDigest"] and q["expectedUid"] == ""
            and q["apiGroup"] == "apps" and q["apiResource"] == "deployments" and q["requestId"] == result["RequestID"] == current["requestId"] == request["request"]
            and q["nonce"] == request["nonce"] and saved["receipt"]["verificationId"] == receipt["VerificationID"] == result["VerificationID"],
            "mismatched challenge, target or receipt")
    db_q = ctx["challenge"]
    require(all((at(q[k]) == at(db_q[k]) if k in ("issuedAt","expiresAt") else q[k] == db_q[k]) for k in q) and
            at(trust["notBefore"]) <= at(q["issuedAt"]) <= at(get["requestReceivedTimestamp"]) <= at(get["stageTimestamp"])
            <= at(snapshot["observedAt"]) <= at(receipt["ReceivedAt"]) == at(saved["receipt"]["receivedAt"]) < at(q["expiresAt"])
            and at(receipt["ReceivedAt"]) <= at(result["AsOf"]) <= at(stages["observed"]["db_at"]) < at(trust["notAfter"]), "observation time or validity")
    require(body == get["responseObject"] and sha(raw) == snapshot["responseDigest"] == saved["actualDigest"] == result["ResponseDigest"] and
            result["TemplateDigest"] == sha(template) and result["Profile"] == "aprime/deployment-owned-fields/v1" and
            current["round"] == result["Round"] == 1 and result["EffectHistory"] == "unknown", "observed response or interpretation differs")
    if present:
        uid = body["metadata"]["uid"]
        rv = body["metadata"]["resourceVersion"]
        require(uid and rv and post["responseObject"]["metadata"]["uid"] == snapshot["uid"] == saved["uid"] == uid and
                post["responseObject"]["metadata"]["resourceVersion"] == snapshot["resourceVersion"] == saved["resourceVersion"] == rv and
                body["metadata"] == read("deployment-final")["metadata"] and body["spec"] == read("deployment-final")["spec"] and
                body["metadata"]["annotations"][expected["OwnerAnnotation"]] == expected["OwnerRef"] and
                body["spec"]["replicas"] == post["requestObject"]["spec"]["replicas"] == 0, "different created and observed Deployment")
    else:
        require(post["responseStatus"]["reason"] == "Forbidden" and body["kind"] == "Status" and body["code"] == 404 and
                body["reason"] == "NotFound" and body["details"]["name"] == "application" and
                snapshot["uid"] == snapshot["resourceVersion"] == saved["uid"] == saved["resourceVersion"] == "", "refusal or named absent observation differs")
    want = ("fields_match","unbound","present") if present else ("currently_absent","absent","absent")
    require((result["DesiredState"],result["Incarnation"],saved["presence"]) == want and snapshot["presence"] == saved["presence"],
            "signed presence or owned fields assessment differs")
    return dict(executor_http=write_code, witness_http=get_code, witness_reads=1, signature="valid", desired=result["DesiredState"],
                incarnation=result["Incarnation"], effect_history=result["EffectHistory"], foreign_finalizer="fixture.example.test/independent")
