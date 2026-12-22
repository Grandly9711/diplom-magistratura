#!/usr/bin/env python3
"""Exercise the manifest verifier on independent in-memory copies of the actual render."""
import copy
import json
from pathlib import Path
import runpy
import sys

check = runpy.run_path(str(Path(__file__).with_name("check-manifests.py")))["check"]


def main(path, digest):
    original = json.loads(path.read_bytes())
    check(original, digest)
    for label, diagnostic in (("mutable image", "image digest"), ("shared API secret", "credential source"),
                              ("overlapping selectors", "replica count or selector"), ("extra verb", "Retain role"),
                              ("missing limit", "base resource budget"), ("broad egress", "default network policy"),
                              ("all pods selected", "default network policy")):
        changed = copy.deepcopy(original)
        obj = next(o for o in changed if o["kind"] == "Deployment" and o["metadata"]["name"] == "aprime-retain-b")
        pod = obj["spec"]["template"]["spec"]
        if label == "mutable image":
            pod["containers"][0]["image"] = "registry.invalid/aprime/retain:latest"
        elif label == "shared API secret":
            next(v for v in pod["volumes"] if v["name"] == "api")["secret"]["secretName"] = "aprime-retain-api-a"
        elif label == "overlapping selectors":
            obj["spec"]["selector"]["matchLabels"]["app.kubernetes.io/instance"] = "retain-a"
        elif label == "extra verb":
            next(o for o in changed if o["kind"] == "Role")["rules"][0]["verbs"].append("update")
        elif label == "missing limit":
            del pod["containers"][0]["resources"]["limits"]["memory"]
        else:
            policy = next(o for o in changed if o["kind"] == "NetworkPolicy")["spec"]
            if label == "broad egress":
                policy["egress"] = [{}]
            else:
                policy["podSelector"] = {}
        try:
            check(changed, digest)
        except ValueError as err:
            if diagnostic not in str(err):
                raise
            print(label, "rejected")
        else:
            raise ValueError(label + " accepted")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
