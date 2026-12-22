#!/usr/bin/env python3
"""Verify public reports from two archived cluster runs under independently retained pins."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
# Public bundles from successful live runs in the project's Git catalogue.
RUNS = {"A": ("696d5ad5f30539437c14255937643cf5e77e45bb", "live-01"),
        "B": ("b4c531179a8c83cb4f537a1cecea9f1cdc1d2861", "live-03")}


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def extract(folder, tree, run):
    """Relocate only the verifier's public mounts. Preserve signed bytes and enrollment values."""
    folder.mkdir()
    def blob(name):
        return subprocess.check_output(["git", "--no-replace-objects", "cat-file", "blob",
                                        f"{tree}:{run}/consumer/{name}"], cwd=ROOT)

    config = json.loads(blob("valid-config.json"))
    for group, fields in [(config["Trust"]["Outcome"], ("RootPublicKey", "AuthorityFile", "StateFile")),
                          (config["Trust"]["Witness"], ("RootPublicKey", "TrustFile", "StateFile")),
                          (config["Qualification"], ("RootPublicKey",))]:
        for field in fields:
            source = Path(group[field])
            if source.parent != Path("/public"):
                raise ValueError(f"unexpected public mount {source}")
            dest = folder / source.name
            dest.write_bytes(blob(source.name))
            group[field] = str(dest)
    (folder / "config.json").write_text(json.dumps(config))
    expected = blob("valid-expected.json")
    envelope = blob("valid-envelope.json")
    (folder / "expected.json").write_bytes(expected)
    (folder / "envelope.json").write_bytes(envelope)
    # The positive verifier control authenticates this separate delegation against
    # the local root before its public key is used in the signature-only control.
    authority = json.loads(Path(config["Trust"]["Outcome"]["AuthorityFile"]).read_bytes())
    policy = json.loads(base64.b64decode(authority["payload"], validate=True))
    key = base64.b64decode(policy["publicKeySPKI"], validate=True)
    if digest(key) != policy["publicKeyDigest"]:
        raise ValueError("registered outcome key digest mismatch")
    (folder / "outcome.der").write_bytes(key)
    return {"tree": tree, "run": run, "cluster": json.loads(expected)["Context"]["Expected"]["clusterIdentity"],
            "root": config["Trust"]["Outcome"]["Authority"]["RootKeyDigest"], "outcome_key": digest(key),
            "envelope": digest(envelope), "as_of": config["Trust"]["AsOf"]}


def verify(binary, config, expected, envelope, want):
    proc = subprocess.run([binary, config, expected, envelope], capture_output=True, timeout=35)
    if want:
        proc.check_returncode()
        row = json.loads(proc.stdout)
        if (row["CISuccess"] is not True or row["CurrentTrust"] is not False
                or row["EnvelopeDigest"] != digest(envelope.read_bytes())):
            raise ValueError("wrong historical verdict or envelope")
        return {"exit": 0, **{k: row[k] for k in ("CurrentTrust", "CISuccess", "AsOf", "EvidenceReceivedAt",
                                                  "ImageID", "ObservedState", "EnvelopeDigest")}}
    if proc.returncode != 1 or proc.stdout or not proc.stderr.strip():
        raise ValueError(f"expected verification refusal and empty stdout, got {proc!r}")
    return {"exit": proc.returncode, "stdout_bytes": len(proc.stdout), "diagnostic": proc.stderr.decode().strip()}


def archived_attempt(folder, name, tree, run, report):
    """Reconstruct 037-shaped fixture data from pre-signing work and actual SQL replies.

    These runs predate CR intake. Only the named CR UID/generation are supplied by the test.
    """
    def public(filename):
        return json.loads(subprocess.check_output(["git", "--no-replace-objects", "cat-file", "blob",
                                                   f"{tree}:{run}/public/{filename}"], cwd=ROOT))

    admission = public("001-intake-admit.json")
    retained = public("independent-v2-work.json")
    if retained["Context"] != admission["Context"] or not report["inputs"]["expectedBeforeEnvelope"]:
        raise ValueError("independent admitted context unavailable")
    work = retained["Work"]
    ci, intent = admission["Context"]["Expected"], admission["Context"]["Intent"]
    release = base64.b64decode(admission["Material"]["Envelope"], validate=True)
    transcript, = report["sqlSessions"]

    def reply(role, expression):
        matches = [(re.fullmatch(expression, row["sql"]), row) for row in transcript["transcript"]
                   if row["role"] == role and row["sqlstate"] == "00000"]
        (match, row), = [(m, r) for m, r in matches if m is not None]
        value, = row["output"]
        return match, value

    planner, worker = "admit_planner_a", "admit_worker_a"
    prefix = r"SELECT pipeline_api\."
    plan, op = reply(planner, prefix + rf"prepare_admitted_plan\('{re.escape(intent['intent_id'])}',{intent['revision']},'([0-9a-f-]+)'\);")
    pid = plan[1]
    _, sealed = reply(planner, prefix + rf"seal_admitted_plan\('{pid}',1\);")
    _, effect = reply(worker, prefix + rf"create_admitted_effect\('{pid}',0\);")
    _, attempt = reply(worker, prefix + rf"propose_admitted_attempt\('{effect}','[0-9a-f-]+','[0-9a-f-]+'\);")
    if [op, effect, attempt] != [work["OperationID"], work["EffectID"], work["AttemptID"]]:
        raise ValueError("database and independent work disagree")
    target = dict(ClusterIdentity=ci["clusterIdentity"], Namespace=ci["namespace"], Name=ci["resourceName"],
                  UID="fixture-before-cr-intake-" + name, Generation=1)
    operation = dict(Target=target, IntentID=intent["intent_id"], Revision=intent["revision"], PlanID=pid,
                     OperationID=op, ClientRequestID=ci["clientRequestID"], SpecDigest=ci["specDigest"],
                     ReleaseEnvelopeDigest=digest(release), Principal=intent["principal"])
    projection = dict(Operation=operation, StoreID=work["StoreID"], AuthorizationID=intent["authorization"],
                      PlanDigest=sealed, EffectID=effect, AttemptID=attempt, ResourceID=work["ResourceID"])
    (folder / "attempt.json").write_text(json.dumps(projection))
    (folder / "release-envelope.json").write_bytes(release)


def export_profiles(work):
    """Extract public inputs, signing receipts and the archived store reader's exact stdout."""
    profiles = {}
    for name, (tree, run) in RUNS.items():
        folder = work / name
        profiles[name] = extract(folder, tree, run)
        report = json.loads(subprocess.check_output(["git", "--no-replace-objects", "cat-file", "blob",
                                                     f"{tree}:{run}/report.json"], cwd=ROOT))
        attempt = json.loads((folder / "expected.json").read_bytes())["Pod"]["Work"]["AttemptID"]
        receipt, = (row["result"] for row in report["signed"] if row["result"]["AttemptID"] == attempt)
        envelope = base64.b64decode(receipt["Envelope"], validate=True)
        if envelope != (folder / "envelope.json").read_bytes() or receipt["EnvelopeDigest"] != digest(envelope):
            raise ValueError(f"{name}: signing receipt differs from the retained consumer bytes")
        (folder / "receipt.json").write_text(json.dumps(receipt))
        reader, = (cmd for cmd in report["commands"]
                   if cmd["argv"][-3:] == ["/binary/aprime-pod-attestation-read", "/client/config.json", attempt])
        raw = reader["stdout"].encode("utf-8")
        if (reader["exitCode"] != 0 or reader["stderr"] or
                json.loads(raw) != {"Historical": True, "Attestation": {**receipt, "Replayed": True}}):
            raise ValueError(f"{name}: historical read and signing result disagree")
        (folder / "store-read.json").write_bytes(raw)
        archived_attempt(folder, name, tree, run, report)
    if any(profiles["A"][field] == profiles["B"][field] for field in ("cluster", "root", "outcome_key", "envelope")):
        raise ValueError("enrollments are not independent")
    return profiles


def signature(key, candidate, signature_file, own):
    """Check the immutable DSSE payload with only the enrolled key as a variable."""
    frame = json.loads(candidate.read_bytes())
    payload = base64.b64decode(frame["payload"], validate=True)
    kind = frame["payloadType"].encode()
    sig, = frame["signatures"]
    signature_file.write_bytes(base64.b64decode(sig["sig"], validate=True))
    pae = b" ".join((b"DSSEv1", str(len(kind)).encode(), kind, str(len(payload)).encode(), payload))
    proc = subprocess.run(["openssl", "dgst", "-sha256", "-keyform", "DER", "-verify", key,
                           "-signature", signature_file], input=pae, capture_output=True, timeout=10)
    if proc.returncode != (0 if own else 1) or proc.stdout.strip() != (b"Verified OK" if own else b"Verification failure"):
        raise ValueError(f"unexpected signature result: {proc!r}")
    return {"exit": proc.returncode, "verified": own}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-public", type=Path, help="extract the two public profiles and receipts into an existing empty directory")
    args = parser.parse_args()
    if args.export_public is not None:
        work = args.export_public.resolve(strict=True)
        if not work.is_dir() or any(work.iterdir()):
            parser.error("--export-public requires an empty directory")
        print(json.dumps(export_profiles(work), indent=2))
        return
    temp_root = ROOT / "tmp"
    temp_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp_root, prefix="public-reports-") as tmp:
        work = Path(tmp)
        binary = work / "aprime-pod-outcome-verify"
        subprocess.run(["go", "build", "-mod=readonly", "-buildvcs=false", "-o", binary,
                        "./cmd/aprime-pod-outcome-verify"], cwd=ROOT, check=True,
                       env={**os.environ, "GOWORK": "off"})
        profiles = export_profiles(work)
        results = {}
        for name in RUNS:
            folder = work / name
            results[name + "_own"] = verify(binary, folder / "config.json", folder / "expected.json",
                                            folder / "envelope.json", True)
        for name, other in (("A", "B"), ("B", "A")):
            local, foreign = work / name, work / other
            results[name + "_foreign_report"] = verify(binary, local / "config.json", local / "expected.json",
                                                       foreign / "envelope.json", False)
            expected = json.loads((local / "expected.json").read_bytes())
            expected["Context"]["Expected"]["clusterIdentity"] = profiles[other]["cluster"]
            changed = local / "other-target.json"
            changed.write_text(json.dumps(expected))
            results[name + "_other_target"] = verify(binary, local / "config.json", changed, local / "envelope.json", False)
            for owner in RUNS:
                results[name + "_signature_" + owner] = signature(local / "outcome.der", work / owner / "envelope.json",
                                                                  work / "signature.der", owner == name)
        print(json.dumps({"profiles": profiles, "cases": results}, indent=2))


if __name__ == "__main__":
    main()
