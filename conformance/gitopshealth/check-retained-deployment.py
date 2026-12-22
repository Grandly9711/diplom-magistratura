#!/usr/bin/env python3
"""Reconcile a private API's existing Deployment, CR lifecycle and complete Deployment audit."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path


PHASES = ("active", "deleting", "before-teardown", "absent", "replacement")
COLLECTION = "/apis/apps/v1/namespaces/test-ns/deployments"
CR = "/apis/aprime.example.test/v1alpha1/namespaces/test-ns/secureworkloads/release"
READER = "retain-target-reader"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(directory, filename):
    return json.loads((directory / filename).read_bytes())


def audit(directory, filename):
    return [json.loads(row) for row in (directory / filename).read_bytes().splitlines()]


def check_request(event, verb, path, actor, code):
    require(event["apiVersion"] == "audit.k8s.io/v1" and event["kind"] == "Event" and event["level"] == "Metadata"
            and event["stage"] == "ResponseComplete" and event["verb"] == verb and event["requestURI"] == path
            and event["user"]["username"] == actor and event["responseStatus"]["code"] == code
            and event["auditID"], f"unexpected API request for {actor} {verb} {path}")
    group, version, _, namespace, resource, *names = path.removeprefix("/apis/").split("/")
    expected = {"apiGroup": group, "apiVersion": version, "namespace": namespace, "resource": resource,
                "name": names[0] if names else "application"}
    ref = event["objectRef"]
    require(all(ref.get(k) == v for k, v in expected.items()) and not ref.get("subresource"),
            f"API resource differs for {verb} {path}")


def moment(value):
    stamp = datetime.fromisoformat(value)
    require(stamp.utcoffset() is not None, "timestamp lacks timezone")
    return stamp


def check_exchange(row, event, phase):
    require(row["audit_id"] == event["auditID"] and row["http_code"] == event["responseStatus"]["code"],
            f"{phase} response and server audit differ")
    times = [moment(s) for s in (row["started_at"], event["requestReceivedTimestamp"],
                                  event["stageTimestamp"], row["completed_at"])]
    require(times == sorted(times), f"{phase} API event outside client interval")


def check_lifecycle(directory):
    active, deleting, held, missing, replacement = [read(directory, name + ".json") for name in
        ("active", "deleting", "before-teardown", "after-absent", "after-replacement")]
    a, d, r = [doc["metadata"] for doc in (active, deleting, replacement)]
    for doc in (active, deleting, replacement):
        require((doc["apiVersion"], doc["kind"], doc["metadata"]["namespace"], doc["metadata"]["name"]) ==
                ("aprime.example.test/v1alpha1", "SecureWorkload", "test-ns", "release"), "CR identity differs")
    require(a["uid"] and d["uid"] == a["uid"] and not a.get("deletionTimestamp") and d["deletionTimestamp"]
            and "aprime.example.test/hold-for-observation" in d["finalizers"] and held == deleting,
            "original CR was not observed throughout deletion")
    for observation in (missing, read(directory, "setup-cr-absent.json")):
        require(observation["code"] == 404 and observation["reason"] == "NotFound" and observation["details"] ==
                {"name": "release", "group": "aprime.example.test", "kind": "secureworkloads"},
                "missing original CR observation")
    require(r["uid"] and r["uid"] != a["uid"] and r["generation"] == a["generation"] == 1
            and not r.get("deletionTimestamp") and not replacement.get("status")
            and active["spec"] == deleting["spec"] == replacement["spec"], "same-name CR was not replaced")
    return a["uid"], r["uid"]


def verify(directory):
    events = audit(directory, "deployments.audit.jsonl")
    require(len(events) == 2 + len(PHASES), "unexpected Deployment request count")
    original, replacement = check_lifecycle(directory)
    require(len({e["auditID"] for e in events}) == len(events), "duplicate Deployment audit ID")
    check_request(events[0], "create", COLLECTION, "retain-fixture-setup", 201)
    check_request(events[1], "get", COLLECTION + "/other", READER, 403)
    setup = read(directory, "deployment-setup.json")
    check_exchange(setup, events[0], "setup")
    baseline = setup["object"]
    metadata, spec = baseline["metadata"], baseline["spec"]
    require(baseline["apiVersion"] == "apps/v1" and baseline["kind"] == "Deployment" and
            (metadata["namespace"], metadata["name"]) == ("test-ns", "application") and
            metadata["uid"] and metadata["resourceVersion"] and metadata["generation"] == 1
            and metadata["uid"] not in {original, replacement}, "invalid setup Deployment")
    require(spec["replicas"] == 0 and not metadata.get("deletionTimestamp") and not metadata.get("ownerReferences")
            and "argocd.argoproj.io/tracking-id" not in metadata.get("annotations", {})
            and "app.kubernetes.io/instance" not in metadata.get("labels", {})
            and metadata.get("annotations", {}).get("example.invalid/owner") == "retain-fixture",
            "setup Deployment differs from the zero-replica fixture")
    stamps = {}
    checks = []
    for phase, event in zip(PHASES, events[2:], strict=True):
        check_request(event, "get", COLLECTION + "/application", READER, 200)
        row = read(directory, "deployment-" + phase + ".json")
        check_exchange(row, event, phase)
        obj = row["object"]
        meta = obj["metadata"]
        require(obj["kind"] == baseline["kind"] and obj["apiVersion"] == baseline["apiVersion"] and
                all(meta[k] == metadata[k] for k in ("namespace", "name", "uid", "resourceVersion", "generation"))
                and not meta.get("deletionTimestamp"), f"{phase} Deployment identity or version changed")
        require(obj["spec"] == spec, f"{phase} Deployment spec changed")
        require(not meta.get("ownerReferences") and "argocd.argoproj.io/tracking-id" not in meta.get("annotations", {})
                and "app.kubernetes.io/instance" not in meta.get("labels", {})
                and meta.get("annotations", {}).get("example.invalid/owner") == "retain-fixture",
                f"{phase} Deployment ownership or tracking differs")
        stamps[phase] = moment(event["requestReceivedTimestamp"])
        checks.append({"phase": phase, "audit_id": row["audit_id"], "http": row["http_code"],
                       "uid": meta["uid"], "resource_version": meta["resourceVersion"],
                       "at": event["requestReceivedTimestamp"]})

    # The CR reads come from the native publisher's independent audit windows.
    # They locate the target GETs on the correct side of CR deletion and recreation.
    marks = {}
    for phase, code in (("replay", 200), ("terminating", 200), ("absent", 404), ("replacement", 200)):
        window = audit(directory, phase + ".audit.jsonl")
        require(len(window) == 1, f"{phase} expected one publisher GET")
        check_request(window[0], "get", CR, "aprime-publish-one", code)
        marks[phase] = moment(window[0]["requestReceivedTimestamp"])
    order = (moment(events[0]["stageTimestamp"]), moment(events[1]["requestReceivedTimestamp"]), marks["replay"],
             stamps["active"], marks["terminating"], stamps["deleting"], stamps["before-teardown"], marks["absent"],
             stamps["absent"], marks["replacement"], stamps["replacement"])
    require(all(a < b for a, b in zip(order, order[1:])), "CR and Deployment events out of order")
    digest = hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    return {"original_cr_uid": original, "replacement_cr_uid": replacement, "deployment_uid": metadata["uid"],
            "deployment_generation": metadata["generation"], "resource_version": metadata["resourceVersion"],
            "spec_sha256": digest, "replicas": spec["replicas"], "setup_create_http": setup["http_code"],
            "other_name_get_http": events[1]["responseStatus"]["code"], "gets": checks,
            "deployment_mutations_after_setup": sum(e["verb"] not in {"get", "list", "watch"} for e in events[1:])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="capture directory from TestRetainExistingDeploymentEnvtest")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.capture), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        parser.exit(1, f"retained Deployment evidence rejected: {error}\n")
