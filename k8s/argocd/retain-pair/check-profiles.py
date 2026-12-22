#!/usr/bin/env python3
"""Compare two staged Retain v2 profiles and public certificates with an independent registration."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import runpy
import ssl
import subprocess

BASE = Path(__file__).resolve().parent
egress_rule = runpy.run_path(str(BASE / "render-egress.py"))["egress_rule"]
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
SHA = re.compile(r"sha256:[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON field")
    return result


def bounded(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f"{path.name} exceeds {limit} bytes")
    return data


def document(path):
    return json.loads(bounded(path, 16 << 10), object_pairs_hook=unique_fields)


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def public_identity(directory, at):
    """Read the public CA and the first certificate, using the runtime's client profile."""
    ca = bounded(directory / "ca.crt", 64 << 10)
    roots = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    roots.load_verify_locations(cadata=ca.decode("ascii"))
    stats = roots.cert_store_stats()
    require(0 < stats["x509_ca"] == stats["x509"], f"expected a CA bundle in {directory.name}")
    leaf = bounded(directory / "tls.crt", 64 << 10)

    def x509(data, *args):
        p = subprocess.run(["openssl", "x509", *args], input=data, capture_output=True, timeout=5)
        require(p.returncode == 0 and p.stdout, f"invalid public certificate in {directory.name}")
        return p.stdout
    der = x509(leaf, "-inform", "PEM", "-outform", "DER")
    extensions = x509(der, "-inform", "DER", "-noout", "-ext", "basicConstraints,extendedKeyUsage")
    values = {value.strip() for line in extensions.decode("ascii").splitlines()
              if line.startswith(" ") for value in line.split(",")}
    require("TLS Web Client Authentication" in values and "CA:TRUE" not in values,
            f"expected a leaf certificate with clientAuth in {directory.name}")
    dates = x509(der, "-inform", "DER", "-noout", "-dates").decode("ascii").splitlines()
    limits = dict(line.split("=", 1) for line in dates)
    before, after = (ssl.cert_time_to_seconds(limits[k]) for k in ("notBefore", "notAfter"))
    require(before <= at.timestamp() < after, f"client certificate in {directory.name} outside its validity interval")
    return digest(ca), digest(der), x509(der, "-inform", "DER", "-noout", "-pubkey")


def check(enrollment, a, b, database, at):
    """Check this package's mounted identities, plan and common DB settings without contacting either peer."""
    reg = document(enrollment)["registration"]
    target = reg["Target"]
    require(set(reg) == {"StoreID", "PlanID", "APIGroup", "Target"}
            and set(target) == {"ClusterIdentity", "Namespace", "Name", "UID", "Generation"}
            and UUID.fullmatch(reg["StoreID"]) and UUID.fullmatch(reg["PlanID"])
            and (reg["APIGroup"], target["Namespace"], target["Name"]) == ("aprime.example.test", "test-ns", "release")
            and SHA.fullmatch(target["ClusterIdentity"]) and type(target["Generation"]) is int
            and 0 < target["Generation"] < 2**63 and isinstance(target["UID"], str)
            and target["UID"] and target["UID"] == target["UID"].strip(), "invalid Retain registration")
    template = document(BASE / "profile.template.json")
    db_ca, db_leaf, _ = public_identity(database, at)
    db_settings = []
    api_keys = []
    for slot, directory in (("a", a), ("b", b)):
        profile = document(directory / "profile.json")
        require(set(profile) == set(template) and profile["Version"] == template["Version"] and profile["Registration"] == reg
                and type(profile["Registration"]["Target"]["Generation"]) is int, f"replica {slot}: profile or registration differs")
        egress_rule(profile["API"]["Address"])
        db_peer = egress_rule(profile["Database"]["Address"])
        api_ca, api_leaf, api_key = public_identity(directory, at)
        require(api_leaf != db_leaf, f"replica {slot}: API and database share a certificate")
        api_keys.append(api_key)
        for peer, ca, leaf in (("API", api_ca, api_leaf), ("Database", db_ca, db_leaf)):
            p = profile[peer]
            tls, layout = p["TLS"], template[peer]["TLS"]
            require(set(p) == set(template[peer]) and set(tls) == set(layout)
                    and all(tls[k] == layout[k] for k in ("CAFile", "CertificateFile", "KeyFile")),
                    f"replica {slot}: {peer} mount paths or fields differ")
            require((p["CADigest"], p["CredentialDigest"]) == (ca, leaf),
                    f"replica {slot}: {peer} public credential or CA digest differs")
            require(SHA.fullmatch(tls["LeafSPKIDigest"]) and isinstance(tls["ServerName"], str)
                    and tls["ServerName"] and tls["ServerName"] != layout["ServerName"]
                    and tls["ServerName"] == tls["ServerName"].strip(),
                    f"replica {slot}: invalid {peer} server name or pin")
        for field in ("DatabaseName", "DatabaseUser"):
            value = profile[field]
            require(isinstance(value, str) and value and value != template[field]
                    and not any(c in value for c in "\x00\r\n"), f"replica {slot}: invalid {field}")
        db_settings.append((db_peer, profile["Database"]["TLS"], profile["DatabaseName"], profile["DatabaseUser"]))
    require(api_keys[0] != api_keys[1], "replicas share the same API public key")
    require(db_settings[0] == db_settings[1], "replicas have different database settings")
    return dict(result="pass", checked_at=at.astimezone(timezone.utc).isoformat(),
                plan=reg["PlanID"], uid=target["UID"], generation=target["Generation"],
                distinct_api_public_keys=2, database_credentials=1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--at", help="certificate check time in ISO 8601 with a UTC offset (default: current time)")
    parser.add_argument("enrollment", type=Path, help="independent retain-enrollment.json with a registration object")
    for name in ("api_a", "api_b", "database"):
        parser.add_argument(name, type=Path, help="directory with public files for the corresponding Secret")
    args = parser.parse_args()
    try:
        at = datetime.fromisoformat(args.at) if args.at is not None else datetime.now(timezone.utc)
        require(at.utcoffset() is not None, "certificate check time needs a UTC offset")
        result = check(args.enrollment, args.api_a, args.api_b, args.database, at)
    except (KeyError, OSError, TypeError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(2, f"Retain pair rejected: {error}\n")
    print(json.dumps(result, indent=2))
