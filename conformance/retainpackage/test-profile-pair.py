"""Exercise the packaged pair check through its public CLI with independently staged public files."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import runpy
import shutil
import ssl
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1] / "k8s/argocd/retain-pair"
pki = runpy.run_path(str(HERE / "test-profiles.py"))


def public_fixture(root, enrollment):
    """Issue disposable identities, then stage exactly the public files an operator can compare offline."""
    ca, public = root / "issuer", root / "public"
    ca.mkdir()
    public.mkdir()
    openssl = pki["openssl"]
    openssl(ca, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-noenc", "-days", "1",
            "-keyout", "ca.key", "-out", "ca.crt", "-subj", "/CN=Retain fixture", "-addext", "basicConstraints=critical,CA:TRUE")
    server = ca / "server"
    pki["certificate"](server, ca, "api.fixture.test", "serverAuth")
    server_key = openssl(server, "x509", "-in", "tls.crt", "-noout", "-pubkey")
    pin = pki["digest"](openssl(server, "pkey", "-pubin", "-outform", "DER", data=server_key))
    ca_digest = pki["digest"]((ca / "ca.crt").read_bytes())
    template = (PACKAGE / "profile.template.json").read_text()
    db = ca / "db"
    db_pin = pki["certificate"](db, ca, "fixture_retain", "clientAuth")
    (public / "enrollment.json").write_text(json.dumps(enrollment))
    for slot, address in (("a", "192.0.2.10:6443"), ("b", "[2001:db8::2]:6443")):
        src = ca / slot
        leaf = pki["certificate"](src, ca, "aprime-lifecycle", "clientAuth")
        profile = json.loads(pki["provision"](template, src, ca_digest, db, leaf, db_pin, pin, address).read_bytes())
        profile["Registration"] = deepcopy(enrollment["registration"])
        for peer in ("API", "Database"):
            mounts = json.loads(template)[peer]["TLS"]
            for field in ("CAFile", "CertificateFile", "KeyFile"):
                profile[peer]["TLS"][field] = mounts[field]
        (public / slot).mkdir()
        (public / slot / "profile.json").write_text(json.dumps(profile))
    (public / "db").mkdir()
    for slot in ("a", "b", "db"):
        for name in ("ca.crt", "tls.crt"):
            shutil.copyfile(ca / slot / name, public / slot / name)
    return public


def cli(public, *args):
    return subprocess.run([sys.executable, "-I", "-B", PACKAGE / "check-profiles.py", *args, public / "enrollment.json",
                           public / "a", public / "b", public / "db"], capture_output=True, text=True, timeout=10)


class ProfilePair(unittest.TestCase):
    """Exercise the two-replica registration contract using a pair of fixture profiles.

    Cases vary credentials, target UID and plan to check that both replicas identify the
    intended work with their respective identities.
    """
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        packet = HERE.parent / "releaseadmission/testdata/retain-sessions-2026-11-27.zip"
        with ZipFile(packet) as z:
            name = next(n for n in sorted(z.namelist()) if n.endswith("/retain-enrollment.json"))
            cls.enrollment = json.loads(z.read(name))
        cls.public = public_fixture(cls.root, cls.enrollment)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.inputs = Path(tmp.name) / "public"
        shutil.copytree(self.public, self.inputs)

    def change(self, slot, fields, value):
        path = self.inputs / slot / "profile.json"
        obj = json.loads(path.read_bytes())
        node = obj
        for field in fields[:-1]:
            node = node[field]
        node[fields[-1]] = value
        path.write_text(json.dumps(obj))

    def rejected(self, reason, *args):
        result = cli(self.inputs, *args)
        self.assertEqual((result.returncode, result.stdout), (2, ""), result.stderr)
        self.assertIn(reason, result.stderr)

    def test_two_keys_and_one_registration(self):
        self.assertFalse(list(self.inputs.rglob("*.key")))
        result = cli(self.inputs)
        self.assertEqual(result.returncode, 0, result.stderr)
        obj = json.loads(result.stdout)
        self.assertEqual((obj["plan"], obj["uid"], obj["distinct_api_public_keys"], obj["database_credentials"]),
                         (self.enrollment["registration"]["PlanID"], self.enrollment["registration"]["Target"]["UID"], 2, 1))

    def test_both_profiles_point_to_another_plan(self):
        for slot in ("a", "b"):
            self.change(slot, ("Registration", "PlanID"), "11111111-1111-1111-1111-111111111111")
        self.rejected("registration differs")

    def test_other_uid(self):
        self.change("b", ("Registration", "Target", "UID"), "other-incarnation")
        self.rejected("registration differs")

    def test_generation_must_be_integer(self):
        self.change("b", ("Registration", "Target", "Generation"), True)
        self.rejected("registration differs")

    def test_different_database_login(self):
        self.change("b", ("DatabaseUser",), "another_login")
        self.rejected("different database settings")

    def test_different_database_peer(self):
        self.change("a", ("Database", "Address"), "192.0.2.20:5432")
        self.rejected("different database settings")

    def test_duplicate_field(self):
        path = self.inputs / "b/profile.json"
        path.write_text('{"DatabaseUser":"ignored",' + path.read_text()[1:])
        self.rejected("duplicate JSON field")

    def test_wrong_public_certificate(self):
        shutil.copyfile(self.inputs / "a/tls.crt", self.inputs / "b/tls.crt")
        self.rejected("API public credential or CA digest differs")

    def test_server_only_certificate(self):
        ca = self.root / "issuer"
        server = ca / "server"
        cert = server / "tls.crt"
        self.change("a", ("API", "CredentialDigest"), pki["digest"](
            pki["openssl"](server, "x509", "-in", "tls.crt", "-outform", "DER")))
        shutil.copyfile(cert, self.inputs / "a/tls.crt")
        self.rejected("expected a leaf certificate with clientAuth")

    def test_ca_with_client_auth(self):
        issuer = self.root / "issuer"
        target = self.inputs / "a" / "tls.crt"
        pki["openssl"](issuer, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                       "-noenc", "-keyout", "client-ca.key", "-out", str(target), "-days", "1",
                       "-subj", "/CN=client CA", "-addext", "basicConstraints=critical,CA:TRUE",
                       "-addext", "extendedKeyUsage=clientAuth")
        self.change("a", ("API", "CredentialDigest"), pki["digest"](
            pki["openssl"](issuer, "x509", "-in", str(target), "-outform", "DER")))
        self.rejected("expected a leaf certificate with clientAuth")

    def test_ca_digest_covers_exact_pem_bytes(self):
        with (self.inputs / "db/ca.crt").open("ab") as f:
            f.write(b"\n")
        self.rejected("Database public credential or CA digest differs")

    def test_common_certificate_window(self):
        starts, ends = [], []
        for slot in ("a", "b", "db"):
            lines = pki["openssl"](self.inputs / slot, "x509", "-in", "tls.crt", "-noout", "-dates").decode().splitlines()
            begin, end = (datetime.fromtimestamp(ssl.cert_time_to_seconds(line.split("=", 1)[1]), timezone.utc) for line in lines)
            starts.append(begin)
            ends.append(end)
        at = max(starts)
        result = cli(self.inputs, "--at", at.isoformat())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["checked_at"], at.isoformat())
        for outside in (at - timedelta(microseconds=1), min(ends)):
            with self.subTest(at=outside):
                self.rejected("outside its validity interval", "--at", outside.isoformat())

    def test_placeholder_server_name(self):
        self.change("a", ("API", "TLS", "ServerName"), "<enrolled-api-server-name>")
        self.rejected("invalid API server name or pin")

    def test_reissued_certificate_with_same_key(self):
        ca = self.root / "issuer"
        crt = self.inputs / "b/tls.crt"
        pki["openssl"](ca, "x509", "-req", "-in", "a/request", "-CA", "ca.crt", "-CAkey", "ca.key", "-set_serial",
                       "299", "-days", "1", "-extfile", "a/extensions", "-out", str(crt))
        leaf = pki["digest"](pki["openssl"](ca, "x509", "-in", str(crt), "-outform", "DER"))
        self.assertNotEqual(leaf, json.loads((self.inputs / "a/profile.json").read_bytes())["API"]["CredentialDigest"])
        self.change("b", ("API", "CredentialDigest"), leaf)
        self.rejected("same API public key")


if __name__ == "__main__":
    unittest.main(verbosity=2)
