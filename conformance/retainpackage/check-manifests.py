#!/usr/bin/env python3
"""Check the offline Kustomize output against the measured image, role and credential layout."""
import argparse
import json
from pathlib import Path
import re
import sys

NS = "test-ns"
NAME = "aprime-retain"
GROUP = "aprime.example.test"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replica(obj, slot, digest):
    name = NAME + "-" + slot
    spec = obj["spec"]
    pod = spec["template"]["spec"]
    labels = {"app.kubernetes.io/name": NAME, "app.kubernetes.io/instance": "retain-" + slot}
    require(spec["replicas"] == 1 and spec["selector"] == {"matchLabels": labels}
            and spec["template"]["metadata"]["labels"] == labels, name + " replica count or selector")
    require(pod["serviceAccountName"] == NAME and pod["automountServiceAccountToken"] is False
            and pod["enableServiceLinks"] is False, name + " implicit credentials or environment")
    require(pod["nodeSelector"] == {"kubernetes.io/os": "linux", "kubernetes.io/arch": "amd64"}
            and pod["securityContext"] == {"runAsNonRoot": True, "runAsUser": 65532, "runAsGroup": 65532,
                                            "fsGroup": 65532, "seccompProfile": {"type": "RuntimeDefault"}},
            name + " runtime platform or identity")
    require(not any(pod.get(k) for k in ("hostNetwork", "hostPID", "hostIPC", "initContainers", "ephemeralContainers")),
            name + " additional access")
    container, = pod["containers"]
    require(container["name"] == "retain" and container["image"] == "registry.invalid/aprime/retain@" + digest,
            name + " image digest")
    require("command" not in container and container["args"] == ["watch", "/var/run/aprime/api/profile.json"]
            and not container.get("envFrom") and not container.get("env"), name + " command or environment")
    require(container["securityContext"] == {"readOnlyRootFilesystem": True, "allowPrivilegeEscalation": False,
                                             "capabilities": {"drop": ["ALL"]}}, name + " container privileges")
    require(container.get("resources") == {"requests": {"cpu": "100m", "memory": "64Mi"},
                                           "limits": {"cpu": "500m", "memory": "128Mi"}},
            name + " base resource budget")
    volumes = {v["name"]: v for v in pod["volumes"]}
    mounts = {m["name"]: m for m in container["volumeMounts"]}
    require(len(pod["volumes"]) == len(container["volumeMounts"]) == 2 and set(volumes) == set(mounts) == {"api", "database"},
            name + " unexpected volume")
    for key, secret, directory in (("api", NAME + "-api-" + slot, "api"), ("database", NAME + "-db", "db")):
        v = volumes[key]
        wanted = {"ca.crt", "tls.crt", "tls.key"}
        if key == "api":
            wanted.add("profile.json")
        require(set(v) == {"name", "secret"} and v["secret"]["secretName"] == secret, name + " credential source")
        projected = v["secret"]["items"]
        require(v["secret"]["defaultMode"] == 0o440 and not v["secret"].get("optional")
                and len(projected) == len(wanted) and all(i == {"key": i["key"], "path": i["key"]} for i in projected)
                and {i["key"] for i in projected} == wanted, name + " credential files")
        require(mounts[key] == {"name": key, "readOnly": True, "mountPath": "/var/run/aprime/" + directory},
                name + " credential mount")
    return {"deployment": name, "api_secret": volumes["api"]["secret"]["secretName"], "database_secret": volumes["database"]["secret"]["secretName"]}


def check(objects, digest):
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", digest), "invalid manifest digest")
    by_key = {(o["kind"], o["metadata"]["name"]): o for o in objects}
    require(len(by_key) == len(objects) == 8, "unexpected object count")
    for o in objects:
        cluster = o["kind"] in ("ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding")
        require(o["metadata"].get("namespace") == (None if cluster else NS), "unexpected namespace")
    rbac = "rbac.authorization.k8s.io"
    network = by_key["NetworkPolicy", NAME]
    network_spec = network["spec"]
    require(network["apiVersion"] == "networking.k8s.io/v1"
            and network_spec["podSelector"] == {"matchLabels": {"app.kubernetes.io/name": NAME}}
            and set(network_spec["policyTypes"]) == {"Ingress", "Egress"}
            and network_spec.get("ingress", []) == [] and network_spec.get("egress", []) == [],
            "Retain default network policy")
    require(by_key["ServiceAccount", NAME]["automountServiceAccountToken"] is False, "automatic service token")
    rules = by_key["Role", NAME]["rules"]
    require(rules == [{"apiGroups": [GROUP], "resources": ["secureworkloads"], "resourceNames": ["release"],
                       "verbs": ["get", "list", "watch", "patch"]}], "Retain role differs")
    binding = by_key["RoleBinding", NAME]
    require(binding["roleRef"] == {"apiGroup": rbac, "kind": "Role", "name": NAME}
            and binding["subjects"] == [{"apiGroup": rbac, "kind": "User", "name": "aprime-lifecycle"}],
            "Retain role binding differs")
    policy = "aprime-lifecycle-owner"
    require(by_key["ValidatingAdmissionPolicy", policy]["spec"]["failurePolicy"] == "Fail"
            and by_key["ValidatingAdmissionPolicyBinding", policy]["spec"] == {"policyName": policy, "validationActions": ["Deny"]},
            "lifecycle admission policy or binding differs")
    return {"image_manifest": digest, "target": NS + "/release", "replicas": [
        replica(by_key["Deployment", NAME + "-" + slot], slot, digest) for slot in ("a", "b")]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rendered_json", type=Path)
    parser.add_argument("manifest_digest")
    args = parser.parse_args()
    try:
        print(json.dumps(check(json.loads(args.rendered_json.read_bytes()), args.manifest_digest), indent=2))
    except (ValueError, TypeError, OSError, KeyError) as err:
        print("invalid Retain manifests:", err, file=sys.stderr)
        sys.exit(2)
