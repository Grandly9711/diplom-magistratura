#!/usr/bin/env python3
"""Exercise the public verifier against OpenSSL ML-DSA-44 and archived P-256 evidence."""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

archive = runpy.run_path(str(Path(__file__).with_name("check-cluster-reports.py")))
PROFILE = "aprime-pod-outcome-consumer/p256-mldsa44/v1"


def invoke(*args, succeeds=True):
    proc = subprocess.run(args, capture_output=True, timeout=45)
    if succeeds and proc.returncode:
        raise RuntimeError(f"{args[0]} exited {proc.returncode}: {proc.stderr.decode().strip()}")
    if not succeeds and (proc.returncode != 1 or proc.stdout or not proc.stderr.strip()):
        raise ValueError(f"expected refusal, got {proc.returncode} {proc.stdout[:160]!r}")
    return proc.stdout


def encoded(data):
    return base64.b64encode(data).decode("ascii")


def sign(key, message):
    return invoke("openssl", "pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", message)


def keypair(path):
    invoke("openssl", "genpkey", "-algorithm", "ML-DSA-44", "-out", path)
    public = path.with_suffix(".der")
    public.write_bytes(invoke("openssl", "pkey", "-in", path, "-pubout", "-outform", "DER"))
    return public


def write_json(path, value):
    path.write_text(json.dumps(value))
    return path


def cases(binary, work):
    public = work / "public"
    source = archive["extract"](public, *archive["RUNS"]["A"])
    config, expected, old = (public / n for n in ("config.json", "expected.json", "envelope.json"))
    parsed = json.loads(config.read_bytes())
    old_frame = json.loads(old.read_bytes())
    root, leaf, foreign = (work / k for k in ("root", "leaf", "foreign"))
    root_pub, leaf_pub, other_pub = [keypair(k) for k in (root, leaf, foreign)]
    delegation = work / "delegation.pae"
    delegation.write_bytes(invoke(binary, "--mldsa44-delegation-input", parsed["Trust"]["Outcome"]["AuthorityFile"], leaf_pub))
    ml = {"RootSPKI": encoded(root_pub.read_bytes()), "SignerSPKI": encoded(leaf_pub.read_bytes()),
          "Delegation": encoded(sign(root, delegation))}
    strict = write_json(work / "strict.json", {**parsed, "Version": PROFILE, "MLDSA44": [ml]})
    message = work / "outcome.pae"
    message.write_bytes(invoke(binary, "--mldsa44-signing-input", config, expected, old))
    raw = work / "outcome.sig"
    raw.write_bytes(sign(leaf, message))
    if len(raw.read_bytes()) != 2420:
        raise ValueError("unexpected algorithm or signature size")
    good = work / "hybrid.json"
    good.write_bytes(invoke(binary, "--mldsa44-assemble", strict, expected, old, raw))
    hybrid = json.loads(good.read_bytes())
    if hybrid["payload"] != old_frame["payload"]:
        raise ValueError("original statement changed")
    verdicts = {}

    def observe(name, cfg, envelope, valid):
        verdicts[name] = archive["verify"](binary, cfg, expected, envelope, valid)

    observe("classical_control", config, old, True)
    observe("both_signatures_enrolled", strict, good, True)
    observe("required_signature_missing", strict, old, False)
    changed = bytearray(raw.read_bytes())
    changed[len(changed) // 2] ^= 1
    for name, sig in (("damaged", bytes(changed)), ("foreign", sign(foreign, message))):
        frame = copy.deepcopy(hybrid)
        frame["signatures"][1]["sig"] = encoded(sig)
        path = write_json(work / f"{name}.json", frame)
        observe(f"classical_still_valid_{name}", config, path, True)
        observe(f"required_signature_{name}", strict, path, False)
        invalid = work / f"{name}.sig"
        invalid.write_bytes(sig)
        invoke(binary, "--mldsa44-assemble", strict, expected, old, invalid, succeeds=False)
    frame = copy.deepcopy(hybrid)
    frame["signatures"][0]["sig"] = encoded(b"damaged classical signature")
    observe("classical_signature_damaged", strict, write_json(work / "classical-damage.json", frame), False)
    frame = copy.deepcopy(hybrid)
    frame["signatures"].reverse()
    observe("signature_order_independent", strict, write_json(work / "reversed.json", frame), True)
    for key, value in (("RootSPKI", encoded(other_pub.read_bytes())), ("SignerSPKI", encoded(other_pub.read_bytes())),
                       ("Delegation", encoded(sign(foreign, delegation))), ("SignerSPKI", encoded(b"wrong format"))):
        cfg = write_json(work / "invalid-enrollment.json", {**parsed, "Version": PROFILE, "MLDSA44": [{**ml, key: value}]})
        observe("enrollment_" + ("bad_encoding" if value == encoded(b"wrong format") else key), cfg, good, False)
    for name, values in (("legacy_with_enrollment", {"MLDSA44": [ml]}), ("required_without_enrollment", {"Version": PROFILE})):
        observe(name, write_json(work / "wrong-mode.json", {**parsed, **values}), good, False)
    # A real root signing for a different authority cannot authorize this one.
    foreign_authority = work / "other-authority"
    foreign_authority.write_bytes(b"another authority document")
    delegation.write_bytes(invoke(binary, "--mldsa44-delegation-input", foreign_authority, leaf_pub))
    cfg = write_json(work / "wrong-authority.json", {**parsed, "Version": PROFILE, "MLDSA44": [{**ml, "Delegation": encoded(sign(root, delegation))}]})
    observe("delegation_for_different_authority", cfg, good, False)
    return {"classical_fixture": source, "openssl": invoke("openssl", "version").decode().strip(),
            "profile": PROFILE, "ml_dsa_signature_bytes": raw.stat().st_size,
            "payload_sha256": hashlib.sha256(base64.b64decode(hybrid["payload"], validate=True)).hexdigest(),
            "cases": verdicts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verifier", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(cases(args.verifier.resolve(strict=True), Path(temp)), indent=2))
