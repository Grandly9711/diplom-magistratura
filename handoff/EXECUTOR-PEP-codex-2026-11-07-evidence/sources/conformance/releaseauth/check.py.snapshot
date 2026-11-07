#!/usr/bin/env python3
"""Exercise the release checker using Docker Go and independently framed OpenSSL DSSE.

Developer-invoked, disposable test keys never enter the checker mount or evidence.
Only cached images are used. Every checker has public inputs, no network, a
read-only filesystem and a non-root UID. This tests a local checker, not admission.
"""

import argparse
import base64
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid


ROOT = Path(__file__).resolve().parents[2]
PAYLOAD_TYPE = "application/vnd.in-toto+json"
STATEMENT_TYPE = "https://in-toto.io/Statement/v1"


def digest(data):
    """Name exact bytes; no Go codec or reserialization supplies the expected hash."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def encoded(value, pretty=False):
    return (json.dumps(value, ensure_ascii=False, indent=2 if pretty else None) + "\n").encode()


def stamp(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


class Run:
    """Own one labelled Docker run and its command journal; retain no private bytes.

    The caller chooses a new evidence directory. Failures retain the journal and
    raise; containers and temporary signing material are cleaned in finally.
    """

    def __init__(self, output, image):
        if os.getuid() == 0:
            raise ValueError("run the conformance orchestrator as a non-root user")
        self.output, self.image = output, image
        self.label = "aprime.release-conformance=" + uuid.uuid4().hex
        self.commands, self.cases = [], []
        self.serial = 0

    def command(self, argv, timeout=180):
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
        record = {"argv": argv, "exitCode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
        self.commands.append(record)
        return record

    def require(self, argv, timeout=180):
        record = self.command(argv, timeout)
        if record["exitCode"] != 0:
            raise RuntimeError(f"command failed: {argv[0]} {argv[-1]}: {record['stderr']}")
        return record["stdout"]

    def container(self, mounts, args, env=(), work=None):
        self.serial += 1
        name = "aprime-release-" + self.label.split("=")[1][:12] + "-" + str(self.serial)
        argv = ["docker", "run", "--rm", "--pull=never", "--name", name, "--label", self.label,
                "--network", "none", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--user", f"{os.getuid()}:{os.getgid()}",
                "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=1g,mode=1777"]
        for source, target, readonly in mounts:
            if "," in str(source):
                raise ValueError("Docker mount paths containing a comma are unsupported")
            argv += ["--mount", f"type=bind,src={source},dst={target}" + (",readonly" if readonly else "")]
        for value in env:
            argv += ["--env", value]
        if work:
            argv += ["--workdir", work]
        try:
            return self.command(argv + [self.image] + args)
        except BaseException:
            self.command(["docker", "rm", "--force", name])
            raise

    def checked_container(self, mounts, args, **kwargs):
        result = self.container(mounts, args, **kwargs)
        if result["exitCode"]:
            raise RuntimeError(f"Docker command failed: {args}: {result['stderr']}")
        return result["stdout"]

    def execute(self, temporary):
        image = json.loads(self.require(["docker", "image", "inspect", self.image]))[0]
        self.image = image["Id"]  # Resolve a mutable tag once, before any test.
        distro = self.checked_container([], ["cat", "/etc/os-release"])
        if "alpine" in distro.lower():
            raise ValueError("Alpine is outside the owner's selected Docker profile")
        versions = {"go": self.checked_container([], ["go", "version"]).strip(),
                    "openssl": self.checked_container([], ["openssl", "version"]).strip(),
                    "osRelease": distro, "imageID": self.image, "repoDigests": image.get("RepoDigests", [])}
        public, secrets, cache = (temporary / name for name in ("public", "secrets", "cache"))
        for directory in (public, secrets, cache):
            directory.mkdir(mode=0o700)
        print("Building the checker in Docker", flush=True)
        self.checked_container([(ROOT, "/src", True), (public, "/inputs", False), (cache, "/cache", False)],
            ["go", "build", "-buildvcs=false", "-trimpath", "-o", "/inputs/aprime-release-check", "./cmd/aprime-release-check"],
            env=["GOTOOLCHAIN=local", "GOPROXY=off", "GOSUMDB=off", "GOMODCACHE=/tmp/modules", "GOCACHE=/cache", "CGO_ENABLED=0"], work="/src")
        signer = [(secrets, "/sign", False)]
        for name in ("issuer", "other"):
            self.checked_container(signer, ["openssl", "genpkey", "-algorithm", "ED25519", "-out", f"/sign/{name}.pem"])
            self.checked_container(signer, ["openssl", "pkey", "-in", f"/sign/{name}.pem", "-pubout", "-out", f"/sign/{name}-public.pem"])
        self.checked_container(signer, ["openssl", "pkey", "-in", "/sign/issuer.pem", "-pubout", "-outform", "DER", "-out", "/sign/public.der"])
        # RFC 8410 Ed25519 SubjectPublicKeyInfo has a fixed 12-byte prefix. Check
        # it before extracting the raw public bytes used by registry key digests.
        der = (secrets / "public.der").read_bytes()
        if len(der) != 44 or der[:12] != bytes.fromhex("302a300506032b6570032100"):
            raise RuntimeError("unexpected Ed25519 SPKI")
        (public / "public.pem").write_bytes((secrets / "issuer-public.pem").read_bytes())
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        h = "sha256:" + "a" * 64
        expected = dict(controlDomainID="domain-1", canonicalizationVersion="example-spec/v1",
            predicateType="https://example.invalid/release-authorization/v1", artifactDigest=h, specDigest=h,
            clusterIdentity=h, namespace="release-test", resourceName="release", deploymentName="app", container="app",
            clientRequestID="request-1", sourceRevision="a" * 40, authorizationLocator="release-1",
            transportProfile="direct_mtls", allowedConfigRepositories=["https://git.example.test/config"], trustEpoch=3)
        authority = dict(controlDomainID="domain-1", keyID="release-key", principal="release-bot", purpose="release_authority",
            status="active", trustEpoch=3, notBefore=stamp(now - dt.timedelta(hours=1)),
            notAfter=stamp(now + dt.timedelta(hours=1)), publicKeyDigest=digest(der[12:]))
        predicate = {key: expected[key] for key in ("controlDomainID", "canonicalizationVersion", "specDigest", "clusterIdentity",
            "namespace", "resourceName", "deploymentName", "container", "clientRequestID", "sourceRevision", "authorizationLocator", "transportProfile")}
        predicate.update(principal=authority["principal"], releaseAuthorityKeyID=authority["keyID"], intentRevision="b" * 40,
            configRepository=expected["allowedConfigRepositories"][0], notAfter=stamp(now + dt.timedelta(minutes=11)), action="deploy")
        document = {"_type": STATEMENT_TYPE, "subject": [{"name": "informational-only", "digest": {"sha256": "a" * 64}}],
                    "predicateType": expected["predicateType"], "predicate": predicate}
        # Each alteration below is signed afresh with OpenSSL. Thus the binding
        # refusals are valid signatures for another context, not corrupt fixtures.
        cases = ["valid-pretty", "valid-uid-extension", "foreign-domain", "foreign-version", "foreign-principal",
            "foreign-target", "foreign-request", "foreign-artifact", "foreign-repository", "decommission", "expired",
            "revoked", "wrong-purpose", "wrong-epoch", "wrong-policy-domain", "wrong-key-pin", "wrong-signer",
            "tampered-signature", "different-frozen-payload", "wrong-retained-digest", "duplicate-principal", "case-alias",
            "null-required", "unknown-predicate", "two-subjects", "two-signatures", "wrong-payload-type", "wrong-statement-type"]
        for name in cases:
            doc, exp, auth = copy.deepcopy(document), copy.deepcopy(expected), copy.deepcopy(authority)
            p = doc["predicate"]
            why, content_type, key = "signed claims differ", PAYLOAD_TYPE, "issuer"
            if name == "valid-uid-extension":
                p["expectedDeploymentUID"] = exp["expectedDeploymentUID"] = "retained-deployment-uid"
                doc["extension"] = None  # Standard in-toto extensions are permitted.
                doc["subject"][0]["name"] = "a different informational name"
            for case, field in {"foreign-domain": "controlDomainID", "foreign-version": "canonicalizationVersion",
                    "foreign-principal": "principal", "foreign-target": "deploymentName", "foreign-request": "clientRequestID",
                    "foreign-repository": "configRepository"}.items():
                if name == case:
                    p[field] = "other"
            if name == "foreign-artifact":
                doc["subject"][0]["digest"]["sha256"] = "b" * 64
            if name == "decommission":
                p["action"] = "decommission"
            if name == "expired":
                p["notAfter"], why = stamp(now - dt.timedelta(seconds=1)), "validity window rejected"
            if name in ("revoked", "wrong-purpose", "wrong-epoch", "wrong-policy-domain"):
                field, value = {"revoked": ("status", "revoked"), "wrong-purpose": ("purpose", "observation_witness"),
                    "wrong-epoch": ("trustEpoch", 4), "wrong-policy-domain": ("controlDomainID", "other-domain")}[name]
                auth[field], why = value, "authority policy rejected"
            if name == "wrong-key-pin":
                auth["publicKeyDigest"], why = "sha256:" + "0" * 64, "signature or encoding rejected"
            if name == "wrong-signer":
                key, why = "other", "signature or encoding rejected"
            if name in ("duplicate-principal", "case-alias", "null-required", "unknown-predicate", "two-subjects", "two-signatures",
                    "wrong-payload-type", "wrong-statement-type", "tampered-signature", "different-frozen-payload", "wrong-retained-digest"):
                why = "signature or encoding rejected"
            if name == "null-required":
                p["principal"] = None
            if name == "unknown-predicate":
                p["extra"] = True
            if name == "two-subjects":
                doc["subject"] *= 2
            if name == "wrong-statement-type":
                doc["_type"] = "https://in-toto.io/Statement/v0.1"
            if name == "wrong-payload-type":
                content_type = "application/other"
            payload = encoded(doc, pretty=name != "valid-uid-extension")
            if name == "duplicate-principal":
                payload = payload.replace(b'"principal":', b'"principal":"foreign","principal":', 1)
            if name == "case-alias":
                payload = payload.replace(b'"principal":', b'"Principal":', 1)
            # Independent DSSE PAE, using byte lengths and exact unmodified input.
            kind = content_type.encode("ascii")
            pae = b"DSSEv1 " + str(len(kind)).encode() + b" " + kind + b" " + str(len(payload)).encode() + b" " + payload
            (secrets / "pae.bin").write_bytes(pae)
            self.checked_container(signer, ["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", f"/sign/{key}.pem", "-in", "/sign/pae.bin", "-out", "/sign/signature.bin"])
            if name == "valid-pretty":
                self.checked_container(signer, ["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", "/sign/issuer-public.pem", "-in", "/sign/pae.bin", "-sigfile", "/sign/signature.bin"])
            signature = (secrets / "signature.bin").read_bytes()
            if name == "tampered-signature":
                signature = bytes([signature[0] ^ 1]) + signature[1:]
            frame = {"payloadType": content_type, "payload": base64.b64encode(payload).decode(),
                "signatures": [{"keyid": "misleading-untrusted-key-hint", "sig": base64.b64encode(signature).decode()}]}
            if name == "two-signatures":
                frame["signatures"] *= 2
            frozen = payload + b"\n" if name == "different-frozen-payload" else payload
            payload_hash = "sha256:" + "0" * 64 if name == "wrong-retained-digest" else digest(frozen)
            folder = public / name
            folder.mkdir()
            for filename, data in (("payload.json", frozen), ("envelope.json", encoded(frame)),
                    ("expected.json", encoded(exp)), ("authority.json", encoded(auth))):
                (folder / filename).write_bytes(data)
            (folder / "payload.sha256").write_text(payload_hash + "\n")
            cli = ["/inputs/aprime-release-check", "--envelope", f"/inputs/{name}/envelope.json", "--payload", f"/inputs/{name}/payload.json",
                   "--payload-sha256", payload_hash, "--expected", f"/inputs/{name}/expected.json", "--authority", f"/inputs/{name}/authority.json", "--public-key", "/inputs/public.pem"]
            result = self.container([(public, "/inputs", True)], cli)
            valid = name.startswith("valid-")
            if valid:
                receipt = json.loads(result["stdout"])
                good = (result["exitCode"] == 0 and not result["stderr"] and receipt["result"] == "verified"
                    and receipt["payloadDigest"] == digest(payload) and receipt["envelopeDigest"] == digest(encoded(frame))
                    and receipt["notAfter"] == p["notAfter"] and receipt["clientRequestID"] == exp["clientRequestID"]
                    and "succeeded" not in result["stdout"] and "signatures" not in result["stdout"])
            else:
                good = result["exitCode"] == 1 and not result["stdout"] and why in result["stderr"]
            self.cases.append({"name": name, "passed": good, "expected": "verified" if valid else why,
                               "commandIndex": len(self.commands) - 1, "payloadDigest": digest(payload)})
            print(f"{name}: {'PASS' if good else 'FAIL'}", flush=True)
            if not good:
                raise RuntimeError(f"oracle failed: {name}: {result}")
        self.checked_container([(public, "/inputs", True)], ["test", "!", "-e", "/sign/issuer.pem"])
        shutil.copytree(public, self.output / "inputs", ignore=shutil.ignore_patterns("aprime-release-check"))
        return {"versions": versions, "binaryDigest": digest((public / "aprime-release-check").read_bytes()),
                "checkedAtStart": stamp(now), "cases": self.cases, "privateKeyMountedIntoChecker": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new evidence directory")
    parser.add_argument("--image", default="golang:latest", help="already cached ordinary Docker Go/OpenSSL image")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    run, report, passed = Run(output, args.image), {}, False
    try:
        with tempfile.TemporaryDirectory(prefix="aprime-release-") as temporary:
            report = run.execute(Path(temporary))
        passed = True
    finally:
        remaining = run.command(["docker", "ps", "-a", "--filter", "label=" + run.label, "--format", "{{.Names}}"])
        names = remaining["stdout"].split()
        if names:
            run.command(["docker", "rm", "--force"] + names)
        clean = run.command(["docker", "ps", "-a", "--filter", "label=" + run.label, "--format", "{{.Names}}"])
        report.update(passed=passed and clean["exitCode"] == 0 and not clean["stdout"], cases=run.cases,
                      cleanup=clean["exitCode"] == 0 and not clean["stdout"], commands=run.commands)
        (output / "report.json").write_bytes(encoded(report, pretty=True))
    if not report["passed"]:
        raise SystemExit(1)
    print(f"PASS: {len(run.cases)} release-check cases; cleanup={report['cleanup']}", flush=True)


if __name__ == "__main__":
    main()
