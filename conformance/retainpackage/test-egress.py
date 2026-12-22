"""Check the installed policy of each replica against independent public fixture addresses."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


BASE = Path(__file__).resolve().parents[2] / "k8s/argocd/retain-pair"
TOOL = BASE / "render-egress.py"


def generate(slot, file):
    return subprocess.run([sys.executable, "-I", "-B", TOOL, slot, file], capture_output=True)


def check(kubectl, reader, directory):
    profile = json.loads((BASE / "profile.template.json").read_bytes())
    file = directory / "profile.json"
    includes = [os.path.relpath(BASE, directory)]
    expected = {}
    for slot, v4, v6 in (("a", "192.0.2.10", "2001:db8::20"), ("b", "192.0.2.11", "2001:db8::21")):
        profile["API"]["Address"] = v4 + ":6443"
        profile["Database"]["Address"] = "[" + v6 + "]:5432"
        file.write_text(json.dumps(profile))
        output = generate(slot, file)
        output.check_returncode()
        resource = "egress-" + slot + ".json"
        (directory / resource).write_bytes(output.stdout)
        includes.append(resource)
        expected["aprime-retain-egress-" + slot] = {
            "policyTypes": ["Egress"], "podSelector": {"matchLabels": {"app.kubernetes.io/name": "aprime-retain",
                                                                       "app.kubernetes.io/instance": "retain-" + slot}},
            "egress": [{"to": [{"ipBlock": {"cidr": cidr}}], "ports": [{"protocol": "TCP", "port": port}]}
                       for cidr, port in ((v4 + "/32", 6443), (v6 + "/128", 5432))]}
    (directory / "kustomization.yaml").write_text(json.dumps({"resources": includes}))
    rendered = subprocess.check_output([kubectl, "kustomize", directory])
    objects = json.loads(subprocess.check_output([reader], input=rendered))
    policies = {o["metadata"]["name"]: o for o in objects if o["kind"] == "NetworkPolicy"}
    if set(policies) != {"aprime-retain", *expected}:
        raise ValueError("unexpected effective policies in overlay")
    for name, spec in expected.items():
        if policies[name]["metadata"]["namespace"] != "test-ns" or policies[name]["spec"] != spec:
            raise ValueError("selector, peer or port changed in " + name)
    for address in ("0.0.0.0/0", "0.0.0.0:443", "[::]:443", "[::ffff:0.0.0.0]:443", "api.example:443",
                    "224.0.0.1:443", "2001:db8::1:443", "[fe80::1%eth0]:443", "192.0.2.1:0", "[::1]:65536"):
        profile["API"]["Address"] = address
        file.write_text(json.dumps(profile))
        rejected = generate("a", file)
        if rejected.returncode != 2 or rejected.stdout:
            raise ValueError("invalid peer accepted: " + address)
    print(json.dumps(expected, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kubectl")
    parser.add_argument("manifest_reader")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        check(args.kubectl, args.manifest_reader, Path(directory))
