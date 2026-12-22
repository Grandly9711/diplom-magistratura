#!/usr/bin/env python3
"""Read two provisioned templates with the verified Retain executable and observe their loopback mTLS requests."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from queue import Queue
import runpy
import shutil
import signal
import ssl
import subprocess
import tarfile
import tempfile
from threading import Thread
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parents[1] / "k8s/argocd/retain-pair/profile.template.json"


def openssl(folder, *args, data=None):
    return subprocess.run(["openssl", *args], cwd=folder, input=data, capture_output=True, check=True).stdout


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def certificate(folder, ca, cn, usage):
    folder.mkdir()
    openssl(folder, "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-noenc",
            "-keyout", "tls.key", "-out", "request", "-subj", "/CN=" + cn)
    (folder / "extensions").write_text("basicConstraints=CA:FALSE\nkeyUsage=digitalSignature\nextendedKeyUsage=" + usage
                                        + ("\nsubjectAltName=DNS:" + cn if usage == "serverAuth" else "") + "\n")
    shutil.copyfile(ca / "ca.crt", folder / "ca.crt")
    openssl(folder, "x509", "-req", "-in", "request", "-CA", "ca.crt", "-CAkey", str(ca / "ca.key"),
            "-set_serial", str(int.from_bytes(hashlib.sha256(folder.name.encode()).digest()[:16], "big")),
            "-days", "1", "-extfile", "extensions", "-out", "tls.crt")
    return digest(openssl(folder, "x509", "-in", "tls.crt", "-outform", "DER"))


def provision(template, folder, ca, db, api_pin, db_pin, server_pin, addr):
    values = {"<registered-store-uuid>": "9db6433b-6690-4b8d-8322-a1123f5e94fc",
              "<registered-plan-uuid>": "43ea0b60-01f7-4406-945b-2e96866b8cd1",
              "sha256:<registered-cluster-digest>": digest(b"loopback profile fixture"),
              "<admitted-object-uid>": "a7286902-5dbb-4418-9b34-4c8312370497",
              "<numeric-api-ip:port>": addr, "<numeric-postgres-ip:port>": "127.0.0.1:1",
              "sha256:<api-ca-pem-digest>": ca, "sha256:<postgres-ca-pem-digest>": ca,
              "sha256:<this-replica-client-cert-der-digest>": api_pin, "sha256:<database-client-cert-der-digest>": db_pin,
              "sha256:<api-server-spki-der-digest>": server_pin, "sha256:<postgres-server-spki-der-digest>": server_pin,
              "<enrolled-api-server-name>": "api.fixture.test", "<enrolled-postgres-server-name>": "db.fixture.test",
              "<registered-database>": "retention", "<registered-retain-login>": "fixture_retain"}
    for key, value in values.items():
        if template.count(key) != 1:
            raise ValueError("profile template differs at " + key)
        template = template.replace(key, value)
    profile = json.loads(template.replace("/var/run/aprime/api/", str(folder) + "/").replace("/var/run/aprime/db/", str(db) + "/"))
    if profile["Registration"]["Target"]["Generation"] != 0:
        raise ValueError("expected unprovisioned generation")
    profile["Registration"]["Target"]["Generation"] = 1
    dest = folder / "profile.json"
    dest.write_text(json.dumps(profile))
    return dest


def observe(exe, folder, ctx, expected, slot, make_profile):
    q = Queue()
    class Handler(BaseHTTPRequestHandler):
        """Receive the fixture's HTTP GET and place its observation on the test queue.

        The parent can compare the server-side request with the checked client profile.
        """
        def do_GET(self):
            peer = digest(self.connection.getpeercert(binary_form=True))
            target = urlsplit(self.path)
            self.send_response(403)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"apiVersion":"v1","kind":"Status","status":"Failure","reason":"Forbidden","code":403}')

            q.put((peer, target.path, parse_qs(target.query).get("fieldSelector", [])))

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        path = make_profile("127.0.0.1:" + str(server.server_port))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with (folder / "process.log").open("wb") as log, subprocess.Popen(
                    [exe, "watch", path], cwd=folder, env={}, stdout=subprocess.DEVNULL, stderr=log) as child:
                try:
                    peer, resource, field = q.get(timeout=12)
                finally:
                    if child.poll() is None:
                        child.send_signal(signal.SIGTERM)
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
        finally:
            server.shutdown()
            thread.join()
    named = "/apis/aprime.example.test/v1alpha1/namespaces/test-ns/secureworkloads"
    if peer != expected or not ((resource == named and field == ["metadata.name=release"]) or resource == named + "/release"):
        raise ValueError("unexpected TLS identity or API request")
    return dict(replica=slot, client_der_digest=peer, method="GET", path=resource, field_selector=field, response=403)


def test(layout):
    oci = runpy.run_path(str(HERE / "layout.py"))
    _, manifest, result = oci["verify"](layout)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        exe = p / "retain"
        with tarfile.open(oci["blob"](layout, manifest["layers"][0]), "r:gz") as archive:
            with archive.extractfile("retain") as src, exe.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        exe.chmod(0o555)
        with exe.open("rb") as stream:
            if oci["sha"](stream) != result["executable"]:
                raise ValueError("executable differs from the verified layer")
        openssl(p, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-noenc", "-days", "1",
                "-keyout", "ca.key", "-out", "ca.crt", "-subj", "/CN=Retain local test CA", "-addext", "basicConstraints=critical,CA:TRUE")
        api = p / "server"
        certificate(api, p, "api.fixture.test", "serverAuth")
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(api / "tls.crt", api / "tls.key")
        ctx.load_verify_locations(p / "ca.crt")
        ctx.verify_mode = ssl.CERT_REQUIRED
        public = openssl(api, "x509", "-in", "tls.crt", "-noout", "-pubkey")
        server_pin = digest(openssl(api, "pkey", "-pubin", "-outform", "DER", data=public))
        db = p / "database"
        db_pin = certificate(db, p, "fixture_retain", "clientAuth")
        template = TEMPLATE.read_text()
        rows = []
        for slot in ("a", "b"):
            folder = p / slot
            pin = certificate(folder, p, "aprime-lifecycle", "clientAuth")
            def make_profile(address):
                return provision(template, folder, digest((p / "ca.crt").read_bytes()), db, pin, db_pin, server_pin, address)
            rows.append(observe(exe, folder, ctx, pin, slot, make_profile))
        if rows[0]["client_der_digest"] == rows[1]["client_der_digest"]:
            raise ValueError("replicas used the same API credential")
        path = p / "b/profile.json"
        altered = json.loads(path.read_bytes())
        altered["API"]["CredentialDigest"] = rows[0]["client_der_digest"]
        path.write_text(json.dumps(altered))
        rejected = subprocess.run([exe, "watch", path], env={}, capture_output=True, timeout=10)
        if (rejected.returncode, rejected.stdout, rejected.stderr.strip()) != (1, b"", b"enrolled profile or identity rejected"):
            raise ValueError("profile with a different client digest returned an unexpected result")
        return {"executable": result["executable"], "requests": rows, "other_client_digest_exit": rejected.returncode}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", type=Path)
    print(json.dumps(test(parser.parse_args().layout), indent=2))
