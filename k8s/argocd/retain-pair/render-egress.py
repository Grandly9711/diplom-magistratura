#!/usr/bin/env python3
"""Render the two TCP destinations for one enrolled Retain replica."""

import argparse
import ipaddress
import json
from pathlib import Path
import re


def egress_rule(address):
    """Bind one numeric peer to its own TCP port in a Kubernetes egress rule."""
    match = re.fullmatch(r"(?:\[([^\]]+)\]|([^:\[\]]+)):([0-9]{1,5})", address)
    if not match:
        raise ValueError("expected an IPv4 or bracketed IPv6 address with a TCP port")
    ipv6, ipv4, port = match.groups()
    ip = ipaddress.ip_address(ipv6 or ipv4)
    if (ipv6 is not None) != (ip.version == 6) or "%" in str(ip):
        raise ValueError("expected an IPv4 or bracketed IPv6 address without a zone")
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_unspecified or ip.is_multicast:
        raise ValueError("expected a numeric unicast address without a zone")
    if not 0 < int(port) <= 65535:
        raise ValueError("expected a TCP port in the range 1–65535")
    return {"to": [{"ipBlock": {"cidr": f"{ip}/{ip.max_prefixlen}"}}],
            "ports": [{"protocol": "TCP", "port": int(port)}]}


def render(profile, slot):
    """Read the two peer addresses from the selected replica profile without opening TLS files."""
    target = profile["Registration"]["Target"]
    if (profile["Version"], target["Namespace"], target["Name"]) != ("aprime-secureworkload-retain/v2", "test-ns", "release"):
        raise ValueError("expected a Retain v2 profile for test-ns/release")
    return {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "NetworkPolicy",
        "metadata": {"namespace": "test-ns", "name": "aprime-retain-egress-" + slot},
        "spec": {"podSelector": {"matchLabels": {"app.kubernetes.io/name": "aprime-retain",
                                                 "app.kubernetes.io/instance": "retain-" + slot}},
                 "policyTypes": ["Egress"],
                 "egress": [egress_rule(profile[k]["Address"]) for k in ("API", "Database")]},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slot", choices=("a", "b"))
    parser.add_argument("profile", type=Path)
    args = parser.parse_args()
    try:
        policy = render(json.loads(args.profile.read_bytes()), args.slot)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"invalid Retain profile: {exc}\n")
    print(json.dumps(policy, indent=2))
