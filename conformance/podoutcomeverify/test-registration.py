#!/usr/bin/env python3
"""Exercise public enrollment and recovery through fresh verifier processes on Linux."""

import base64
from contextlib import contextmanager
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode()


def timestamp(instant):
    return datetime.fromisoformat(instant.replace("Z", "+00:00"))


def later(instant):
    stamp = timestamp(instant) + timedelta(microseconds=1)
    return stamp.isoformat(timespec="microseconds").replace("+00:00", "Z")


@contextmanager
def replace(path, data):
    saved = path.read_bytes()
    path.write_bytes(data)
    try:
        yield
    finally:
        path.write_bytes(saved)


def invoke(binary, args, exit_code):
    proc = subprocess.run([binary, *args], capture_output=True, timeout=35)
    if proc.returncode != exit_code or (exit_code and (proc.stdout or not proc.stderr.strip())):
        raise AssertionError(f"{args[0]}: exit={proc.returncode}, stdout={len(proc.stdout)}, stderr={proc.stderr!r}")
    return proc


def exercise(binary, directory):
    config, expected, receipt, envelope, manifest = [
        directory / name for name in ("config.json", "expected.json", "receipt.json", "envelope.json", "registration.json")]
    scope = json.loads(expected.read_bytes())["Context"]["Expected"]
    target = {"ClusterIdentity": scope["clusterIdentity"], "Namespace": scope["namespace"],
              "Name": scope["resourceName"], "UID": "public-cli-registration", "Generation": 1}
    binding = directory.parent / "operator-binding.json"
    binding.write_bytes(encode({"Target": target, "EnvelopeDigest": digest(envelope.read_bytes())}))
    prepare = ["--prepare-registration", directory, "--binding", binding]
    manifest.write_bytes(invoke(binary, prepare, 0).stdout)
    original = manifest.read_bytes()
    if invoke(binary, prepare, 0).stdout != original:
        raise AssertionError("identical provisioning produced different registrations")
    # Only enrollment sees the trusted bytes. All ordinary recovery attempts
    # use the same independently retained value, even when the file is replaced.
    enrolled_pin = digest(original)
    registered = ["--registered", directory, "--pin", enrolled_pin]
    first = invoke(binary, registered, 0).stdout
    stored = json.loads(receipt.read_bytes())
    outcome = json.loads(first)
    if invoke(binary, registered, 0).stdout != first or outcome["Target"] != target or outcome["StoredAt"] != stored["StoredAt"]:
        raise AssertionError("registered recovery changed the publication")
    if outcome["Outcome"] != json.loads(invoke(binary, [config, expected, envelope], 0).stdout):
        raise AssertionError("historical verifier and registered recovery disagree")
    if outcome["Outcome"]["CurrentTrust"] or not outcome["Outcome"]["CISuccess"]:
        raise AssertionError("unexpected interpretation of historical trust")
    print(json.dumps({"case": "two_fresh_processes", "exit": [0, 0], "identical_output_bytes": len(first),
                      "stored_at": outcome["StoredAt"], "as_of": outcome["Outcome"]["AsOf"], "target": target,
                      "envelope_digest": outcome["Outcome"]["EnvelopeDigest"], "current_trust": False}))

    def refused(name, args=registered, reason="Pod outcome publication rejected", **facts):
        proc = invoke(binary, args, 1)
        if proc.stderr.decode().strip() != reason:
            raise AssertionError(f"{name}: unexpected refusal {proc.stderr!r}")
        print(json.dumps({"case": name, "exit": proc.returncode, "stdout_bytes": len(proc.stdout),
                          "error": reason, **facts}))

    extended = encode({**json.loads(original), "AttemptDigest": ""})
    with replace(manifest, extended):
        refused("v2_field_in_v1_registration", ["--registered", directory, "--pin", digest(extended)])

    new_time = later(stored["StoredAt"])
    if timestamp(new_time) > timestamp(outcome["Outcome"]["AsOf"]):
        raise AssertionError("test receipt change must stay within the accepted interval")
    # Preserve the receipt's original formatting and every other input byte.
    old_bytes, new_bytes = stored["StoredAt"].encode(), new_time.encode()
    raw = receipt.read_bytes()
    if raw.count(old_bytes) != 1:
        raise AssertionError("ambiguous receipt time")
    altered = raw.replace(old_bytes, new_bytes)
    with replace(receipt, altered):
        refused("changed_receipt_time", before=stored["StoredAt"], after=new_time,
                signature_still_verifies=invoke(binary, [config, expected, envelope], 0).returncode == 0)
        replacement = json.loads(original)
        replacement["ReceiptDigest"] = digest(altered)
        with replace(manifest, encode(replacement)):
            refused("changed_receipt_and_manifest")
    row = json.loads(original)
    row["Binding"]["Target"]["UID"] = "other-incarnation"
    with replace(manifest, encode(row)):
        refused("changed_target_uid")
    assessment = outcome["Outcome"]["AsOf"].encode()
    raw = config.read_bytes()
    if raw.count(assessment) != 1:
        raise AssertionError("ambiguous assessment time")
    with replace(config, raw.replace(assessment, later(assessment.decode()).encode())):
        refused("changed_assessment_time")
    with replace(expected, expected.read_bytes() + b"\n"):
        refused("changed_expected_bytes")
    refused("empty_pin", [*registered[:-1], ""])
    verification_error = "v2 Pod outcome verification rejected or unavailable"
    with tempfile.TemporaryDirectory(dir=directory.parent) as missing:
        refused("missing_registration", ["--registered", missing, "--pin", enrolled_pin], verification_error)

    # Even an authorized pin over malformed or differently signed inputs must
    # not waive the exact JSON schema or cryptographic verification.
    for name, data in {
        "unknown_field": b'{"Extra":0,' + original[1:],
        "duplicate_field": b'{"Version":"ignored",' + original[1:],
        "field_alias": original.replace(b'"Binding"', b'"binding"'),
        "trailing_json": original + b"{}",
        "missing_digest": encode({k: v for k, v in json.loads(original).items() if k != "ReceiptDigest"}),
        "oversized": original + b" " * 8192,
    }.items():
        with replace(manifest, data):
            reason = verification_error if name == "oversized" else "Pod outcome publication rejected"
            refused(name, [*registered[:-1], digest(data)], reason)

    long_binding = json.loads(binding.read_bytes())
    long_binding["Target"]["UID"] = "a" * 7700
    if len(encode(long_binding)) > 8192:
        raise AssertionError("binding must fit while its resulting manifest exceeds the reader limit")
    with replace(binding, encode(long_binding)):
        refused("manifest_too_large_at_enrollment", prepare)

    raw_receipt = json.loads(receipt.read_bytes())
    frame = base64.b64decode(raw_receipt["Envelope"], validate=True)
    sig = json.loads(frame)["signatures"][0]["sig"].encode()
    altered_sig = bytearray(base64.b64decode(sig, validate=True))
    altered_sig[-1] ^= 1
    if frame.count(sig) != 1:
        raise AssertionError("ambiguous signature")
    changed_frame = frame.replace(sig, base64.b64encode(altered_sig))
    raw_receipt.update(Envelope=base64.b64encode(changed_frame).decode(), EnvelopeDigest=digest(changed_frame))
    row = json.loads(original)
    row["ReceiptDigest"] = digest(encode(raw_receipt))
    row["Binding"]["EnvelopeDigest"] = digest(changed_frame)
    bad_manifest = encode(row)
    with replace(receipt, encode(raw_receipt)), replace(manifest, bad_manifest):
        refused("bad_signature_matching_file_pins", [*registered[:-1], digest(bad_manifest)], verification_error)
        bad_binding = encode(row["Binding"])
        with replace(binding, bad_binding):
            refused("bad_signature_at_enrollment", prepare, verification_error)

    # A named pipe with no writer on Linux checks the bounded regular-file reader.
    saved = receipt.read_bytes()
    receipt.unlink()
    os.mkfifo(receipt)
    try:
        refused("receipt_fifo", reason=verification_error)
    finally:
        receipt.unlink()
        receipt.write_bytes(saved)
    if invoke(binary, registered, 0).stdout != first:
        raise AssertionError("restored provisioning changed output")
    invoke(binary, ["--registered", directory, "--missing-flag", enrolled_pin], 2)
    print(json.dumps({"case": "restored_original", "exit": 0, "invalid_usage_exit": 2}))


def exercise_store_read(binary, directory, other):
    """Provision from recorded reader stdout and compare two fresh verifiers with the original signing result."""
    receipt = directory / "receipt.json"
    manifest = directory / "registration.json"
    binding = directory / "test-intake.json"
    raw = (directory / "store-read.json").read_bytes()
    expected = json.loads((directory / "expected.json").read_bytes())["Context"]["Expected"]
    # Enrollment is a separate fixture. The archive authenticates the Pod work
    # and contains no SecureWorkload UID or first generation from intake.
    target = {"ClusterIdentity": expected["clusterIdentity"], "Namespace": expected["namespace"],
              "Name": expected["resourceName"], "UID": "fixture-intake-" + directory.name, "Generation": 1}
    binding.write_bytes(encode({"Target": target, "EnvelopeDigest": digest((directory / "envelope.json").read_bytes())}))
    prepare = ["--prepare-registration", directory, "--binding", binding]
    manifest.write_bytes(invoke(binary, prepare, 0).stdout)
    signed = invoke(binary, ["--registered", directory, "--pin", digest(manifest.read_bytes())], 0).stdout
    with replace(receipt, raw):
        manifest.write_bytes(invoke(binary, prepare, 0).stdout)
        registered = ["--registered", directory, "--pin", digest(manifest.read_bytes())]
        if json.loads(manifest.read_bytes())["ReceiptDigest"] != digest(raw):
            raise AssertionError("registration did not bind the exact reader stdout")
        if invoke(binary, registered, 0).stdout != signed or invoke(binary, registered, 0).stdout != signed:
            raise AssertionError("historical read changed the published observation")
        publication = json.loads(signed)
        outcome = publication["Outcome"]
        if publication["Target"] != target or outcome["CurrentTrust"] is not False or outcome["CISuccess"] is not True:
            raise AssertionError("wrong historical publication or target")
        print(json.dumps({"case": "registered_store_read", "cluster": directory.name,
                          "reader_stdout_bytes": len(raw), "reader_stdout_digest": digest(raw),
                          "envelope_digest": outcome["EnvelopeDigest"], "identity": outcome["Identity"],
                          "stored_at": publication["StoredAt"], "as_of": outcome["AsOf"],
                          "current_trust": outcome["CurrentTrust"], "registered_verifier_exits": [0, 0]}))

        with replace(receipt, raw + b"\n"):
            changed = invoke(binary, registered, 1)
            if changed.stderr.strip() != b"Pod outcome publication rejected":
                raise AssertionError("changed reader bytes did not fail the registered file pin")
            print(json.dumps({"case": "changed_store_read_bytes", "cluster": directory.name,
                              "exit": changed.returncode, "stdout_bytes": len(changed.stdout)}))

        report = json.loads(raw)
        invalid = {"foreign_store_read": (other / "store-read.json").read_bytes(),
                   "non_historical_read": encode({**report, "Historical": False}),
                   "non_replayed_read": encode({**report, "Attestation": {**report["Attestation"], "Replayed": False}}),
                   "ambiguous_read": encode({**report, "Envelope": report["Attestation"]["Envelope"]}),
                   "duplicate_historical": b'{"Historical":true,' + raw.lstrip()[1:]}
        for case, candidate in invalid.items():
            with replace(receipt, candidate):
                proc = invoke(binary, prepare, 1)
                if proc.stderr.strip() != b"v2 Pod outcome verification rejected or unavailable":
                    raise AssertionError(f"{case}: unexpected refusal {proc.stderr!r}")
                print(json.dumps({"case": case, "cluster": directory.name, "exit": proc.returncode,
                                  "stdout_bytes": len(proc.stdout), "diagnostic": proc.stderr.decode().strip()}))


def exercise_attempt_binding(binary, directory, other, detailed):
    """Use retained SQL replies and the original admitted release independently of the outcome."""
    attempt = directory / "attempt.json"
    release = directory / "release-envelope.json"
    receipt = directory / "receipt.json"
    manifest = directory / "registration.json"
    prepare = ["--prepare-store-registration", directory]

    def refused(label, args):
        failure = invoke(binary, args, 1)
        if failure.stderr.strip() != b"Pod outcome publication rejected":
            raise AssertionError(f"{label}: {failure.stderr!r}")
        print(json.dumps({"case": label, "cluster":directory.name, "exit":1, "stdout_bytes":len(failure.stdout)}))

    with replace(receipt, (directory / "store-read.json").read_bytes()):
        enrolled = invoke(binary, prepare, 0).stdout
        meta = json.loads(enrolled)
        if (meta["Version"] != "aprime-secureworkload-publication/v2" or
                meta["AttemptDigest"] != digest(attempt.read_bytes()) or meta["ReleaseDigest"] != digest(release.read_bytes())):
            raise AssertionError("wrong store registration pins")
        manifest.write_bytes(enrolled)
        registered = ["--registered", directory, "--pin", digest(enrolled)]
        published = invoke(binary, registered, 0).stdout
        result = json.loads(published)
        projection = json.loads(attempt.read_bytes())
        ids = result["Outcome"]["Identity"]
        if (published != invoke(binary, registered, 0).stdout or result["Target"] != projection["Operation"]["Target"] or
                ids["operationID"] != projection["Operation"]["OperationID"] or ids["attemptID"] != projection["AttemptID"] or
                not result["Outcome"]["CISuccess"] or result["Outcome"]["CurrentTrust"]):
            raise AssertionError("issued result does not identify the enrolled work")
        print(json.dumps({"case":"archived_sql_and_issued_outcome", "cluster":directory.name, "identity":ids,
                          "target":result["Target"], "as_of":result["Outcome"]["AsOf"], "current_trust":False}))
        with replace(receipt, (other / "store-read.json").read_bytes()):
            refused("other_issuers_receipt", prepare)
        if not detailed:
            return
        for field in ("StoreID", "AuthorizationID", "PlanDigest", "EffectID", "AttemptID", "ResourceID", "IntentID",
                      "Revision", "PlanID", "OperationID", "ClientRequestID", "SpecDigest", "ReleaseEnvelopeDigest", "Principal"):
            changed = json.loads(attempt.read_bytes())
            fields = changed if field in changed else changed["Operation"]
            original = fields[field]
            fields[field] = original + 1 if isinstance(original, int) else original[:-1] + ("0" if original[-1] != "0" else "1")
            with replace(attempt, encode(changed)):
                refused("mismatched_" + field, prepare)
        with replace(attempt, attempt.read_bytes() + b"\n"):
            refused("changed_attempt_bytes_after_enrollment", registered)
        with replace(release, release.read_bytes() + b"\n"):
            refused("different_release_bytes", prepare)
            refused("changed_release_after_enrollment", registered)
        direct = json.loads(receipt.read_bytes())["Attestation"]
        with replace(receipt, encode(direct)):
            refused("store_registration_needs_reader_export", prepare)
        forged_target = {**meta["Binding"]["Target"], "UID":"other-display-fixture"}
        changed_manifest = encode({**meta, "Binding":{**meta["Binding"], "Target":forged_target}})
        with replace(manifest, changed_manifest):
            refused("record_disagrees_with_stored_target", ["--registered", directory, "--pin", digest(changed_manifest)])
        if invoke(binary, registered, 0).stdout != published:
            raise AssertionError("restored authoritative inputs changed the result")


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pod-registration-", dir=ROOT / "tmp") as temp:
        work = Path(temp)
        subprocess.run([sys.executable, "-I", "-B", Path(__file__).with_name("check-cluster-reports.py"),
                        "--export-public", work], check=True, stdout=subprocess.DEVNULL)
        # The container's public fixture volume is noexec. Keep newly built
        # executables with Go's temporary files and remove them after the test.
        with tempfile.TemporaryDirectory(prefix="pod-verify-", dir=os.environ.get("GOTMPDIR") or work) as build:
            binary = Path(build) / "verifier"
            subprocess.run(["go", "build", "-buildvcs=false", "-mod=readonly", "-o", binary,
                            "./cmd/aprime-pod-outcome-verify"], cwd=ROOT, check=True)
            exercise(binary, work / "A")
            exercise_store_read(binary, work / "A", work / "B")
            exercise_store_read(binary, work / "B", work / "A")
            exercise_attempt_binding(binary, work / "A", work / "B", detailed=True)
            exercise_attempt_binding(binary, work / "B", work / "A", detailed=False)


if __name__ == "__main__":
    main()
