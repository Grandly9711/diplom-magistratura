#!/usr/bin/env python3
"""Correlate a sequential status publication and replay using local evidence.

The operator supplies the output of the registered verifier independently of
the captured client stdout, administrator snapshots and publisher audit windows.
This check reads files only. Missing observations and contradictory observations
have different exit codes.
"""
import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re


class Incomplete(ValueError):
    """An observation needed to attribute the publication is unavailable."""


def unique_fields(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON field {key}")
        obj[key] = value
    return obj


def invalid_number(value):
    raise ValueError(f"invalid JSON number {value}")


def document(raw, source):
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields,
                         parse_float=Decimal, parse_constant=invalid_number)
    except (ValueError, InvalidOperation, RecursionError) as error:
        raise ValueError(f"{source}: {error}") from error
    if not isinstance(obj, dict):
        raise ValueError(f"{source}: expected a JSON object")
    return obj


def equal(actual, expected, description):
    # Compare exact decimal values and keep booleans distinct from integers.
    if type(actual) is not type(expected):
        raise ValueError(description)
    if isinstance(actual, dict) and actual.keys() == expected.keys():
        for key in actual:
            equal(actual[key], expected[key], description)
    elif isinstance(actual, list) and len(actual) == len(expected):
        for left, right in zip(actual, expected):
            equal(left, right, description)
    elif actual != expected:
        raise ValueError(description)


def text_field(obj, key):
    value = obj[key]
    if not isinstance(value, str) or not value:
        raise ValueError(f"invalid {key}")
    return value


def expected_publication(reference):
    target, outcome = reference["Target"], reference["Outcome"]
    if set(target) != {"ClusterIdentity", "Namespace", "Name", "UID", "Generation"}:
        raise ValueError("unexpected registered target fields")
    for key in ("ClusterIdentity", "Namespace", "Name", "UID"):
        text_field(target, key)
    if type(target["Generation"]) is not int or target["Generation"] < 1:
        raise ValueError("invalid registered Generation")
    if outcome["CISuccess"] is not True or outcome["CurrentTrust"] is not False:
        raise ValueError("expected a successful historical registered verification")
    digest = text_field(outcome, "EnvelopeDigest")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("invalid verified envelope digest")
    as_of = text_field(outcome, "AsOf")
    condition = {"type": "Verified", "status": "True", "reason": "OutcomeVerifiedAsOf",
                 "message": f"Signed Pod outcome verified as of {as_of} (historical assessment).",
                 "observedGeneration": target["Generation"], "lastTransitionTime": text_field(reference, "StoredAt")}
    status = {key: text_field(outcome["Identity"], key) for key in ("operationID", "effectID", "attemptID")}
    status.update(observedGeneration=target["Generation"], conditions=[condition], attestation={"digest": digest})
    return target, status


def snapshot(directory, label, target, group):
    path = directory / f"{label}.json"
    obj = document(path.read_bytes(), path.name)
    meta = obj["metadata"]
    identity = [obj["apiVersion"], obj["kind"], meta["namespace"], meta["name"], meta["uid"], meta["generation"]]
    equal(identity, [group + "/v1alpha1", "SecureWorkload", target["Namespace"], target["Name"],
                     target["UID"], target["Generation"]], f"{label}: resource identity or generation differs")
    if meta.get("deletionTimestamp") is not None or not isinstance(obj.get("spec"), dict):
        raise ValueError(f"{label}: deleting resource or missing spec")
    return text_field(meta, "resourceVersion"), obj["spec"], obj.get("status")


def audit_window(path, writer, group, target, start_version, seen, expected):
    """Count complete requests by this identity, including unexpected paths."""
    base = f"/apis/{group}/v1alpha1/namespaces/{target['Namespace']}/secureworkloads/{target['Name']}"
    events = []
    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            where = f"{path.name}:{number}"
            if not line.endswith(b"\n"):
                raise Incomplete(f"{where}: unfinished audit line")
            event = document(line, where)
            user = text_field(event["user"], "username")
            impersonated = event.get("impersonatedUser")
            if user != writer and (not impersonated or impersonated.get("username") != writer):
                continue
            if impersonated is not None:
                raise ValueError(f"{where}: impersonated publisher request")
            verb, code = event["verb"], event["responseStatus"]["code"]
            if len(events) >= len(expected) or verb != expected[len(events)]:
                raise ValueError(f"{where}: unexpected {verb} by {writer}")
            put = verb == "update"
            uri = base + ("/status?fieldManager=aprime-status" if put else "")
            equal([event["apiVersion"], event["kind"], event["level"], event["stage"], event["userAgent"],
                   event["requestURI"], code],
                  ["audit.k8s.io/v1", "Event", "Metadata", "ResponseComplete", "aprime-secureworkload-status/v1",
                   uri, 200], f"{where}: unexpected audit event, URI or response code ({code})")
            ref = event["objectRef"]
            equal([ref["apiGroup"], ref["apiVersion"], ref["resource"], ref["namespace"], ref["name"], ref.get("subresource", "")],
                  [group, "v1alpha1", "secureworkloads", target["Namespace"], target["Name"], "status" if put else ""],
                  f"{where}: audit objectRef differs from the registered route")
            for key, value in (("uid", target["UID"]), ("resourceVersion", start_version)):
                if put and not ref.get(key):
                    raise Incomplete(f"{where}: audit update lacks objectRef.{key}")
                if key in ref:
                    equal(ref[key], value, f"{where}: objectRef.{key} differs from the object before the request")
            audit_id = text_field(event, "auditID")
            if audit_id in seen:
                raise ValueError(f"{where}: repeated auditID {audit_id}")
            seen.add(audit_id)
            events.append({"auditID": audit_id, "verb": verb, "code": code})
    if len(events) != len(expected):
        raise Incomplete(f"{path.name}: observed {[e['verb'] for e in events]}, expected {expected}")
    return events


def check(directory, reference, group, writer):
    target, expected_status = expected_publication(reference)
    version, spec, initial = snapshot(directory, "before", target, group)
    if initial is not None and initial != {}:
        raise ValueError("before: expected an unpublished resource")
    result = {"result": "consistent", "target": target, "asOf": reference["Outcome"]["AsOf"],
              "currentTrust": False, "attestationDigest": expected_status["attestation"]["digest"],
              "beforeVersion": version, "writer": writer, "apiGroup": group, "phases": {}}
    seen = set()
    for phase, action, verbs in (("first", "updated", ["get", "update"]), ("replay", "unchanged", ["get"])):
        exit_text = (directory / f"{phase}.exit").read_bytes().strip()
        if exit_text != b"0":
            raise ValueError(f"{phase}: client exit is {exit_text!r}, expected 0")
        saved, current_spec, status = snapshot(directory, f"after-{phase}", target, group)
        equal(current_spec, spec, f"{phase}: spec changed")
        equal(status, expected_status, f"{phase}: status differs from the verified historical outcome")
        if (saved != version) != (phase == "first"):
            raise ValueError(f"{phase}: unexpected resourceVersion transition {version!r} -> {saved!r}")
        path = directory / f"{phase}.stdout.json"
        receipt = document(path.read_bytes(), path.name)
        equal(receipt, {"Action": action, "Target": target, "ResourceVersion": saved,
                        "AsOf": result["asOf"], "AttestationDigest": result["attestationDigest"]},
              f"{phase}: publisher receipt differs from registration or independent API read")
        events = audit_window(directory / f"{phase}.audit.jsonl", writer, group, target, version, seen, verbs)
        result["phases"][phase] = {"action": action, "resourceVersion": saved, "audit": events,
                                  "successfulStatusUpdates": sum(e["verb"] == "update" for e in events)}
        version = saved
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--verified", required=True, type=Path, help="operator-retained output of the registered Pod verifier")
    parser.add_argument("--api-group", required=True)
    parser.add_argument("--writer", required=True, help="enrolled Kubernetes username of the publisher")
    args = parser.parse_args()
    try:
        result = check(args.capture, document(args.verified.read_bytes(), "registered verifier"), args.api_group, args.writer)
    except (OSError, KeyError, Incomplete) as error:
        print(json.dumps({"result": "insufficient_evidence", "reason": str(error)}))
        return 2
    except (ValueError, TypeError, AttributeError, RecursionError) as error:
        print(json.dumps({"result": "mismatch", "reason": str(error)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
