#!/usr/bin/env python3
"""Run the local A′ SPKI experiment. Each stdout line is one JSON observation."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
HOST = "feed.fixture.test"
STREAM = "00000000-0000-4000-8000-000000000001"
PATH = "/v1/trust-state/" + STREAM
BODY = b'{"probe":"spki"}'
LIMIT = 8192


def checked(args, *, cwd=None, data=None, env=None):
    proc = subprocess.run(args, cwd=cwd, input=data, capture_output=True, env=env)
    if proc.returncode:
        raise RuntimeError(f"{args[0]} exited {proc.returncode}: {proc.stderr.decode(errors='replace').strip()}")
    return proc.stdout


def make_pki(folder):
    def openssl(*args, data=None):
        return checked(["openssl", *args], cwd=folder, data=data)

    key_args = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-noenc", "-sha256"]
    openssl("req", "-x509", *key_args, "-days", "2", "-subj", "/CN=Local SPKI lab CA",
            "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-keyout", "ca.key", "-out", "ca.pem")
    pins = {}
    for serial, name in enumerate(("server-a", "server-b", "reader"), start=2):
        server = name.startswith("server-")
        purpose = "serverAuth" if server else "clientAuth"
        common_name = HOST if server else "lab-reader"
        extensions = ("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                      f"extendedKeyUsage={purpose}\n")
        if server:
            extensions += f"subjectAltName=DNS:{HOST}\n"
        (folder / "leaf.ext").write_text(extensions, encoding="ascii")
        openssl("req", "-new", *key_args, "-subj", f"/CN={common_name}",
                "-keyout", name + ".key", "-out", "leaf.csr")
        openssl("x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
                "-sha256", "-set_serial", str(serial), "-days", "1",
                "-extfile", "leaf.ext", "-out", name + ".pem")
        verify = ["-purpose", "sslserver", "-verify_hostname", HOST] if server else ["-purpose", "sslclient"]
        openssl("verify", "-CAfile", "ca.pem", *verify, name + ".pem")
        if server:
            pub = openssl("x509", "-in", name + ".pem", "-pubkey", "-noout")
            der = openssl("pkey", "-pubin", "-outform", "DER", data=pub)
            pins[name] = hashlib.sha256(der).digest()
    if pins["server-a"] == pins["server-b"]:
        raise RuntimeError("fixture server keys unexpectedly match")
    return pins


def read_exact(sock, length):
    block = bytearray()
    while len(block) < length:
        part = sock.recv(length - len(block))
        if not part:
            raise RuntimeError("SOCKS client closed early")
        block.extend(part)
    return bytes(block)


def accept_fixed_route(sock):
    """Accept one SOCKS5 request. No name resolution or onward socket is used."""
    version, count = read_exact(sock, 2)
    methods = read_exact(sock, count)
    if version != 5 or 0 not in methods:
        raise RuntimeError("expected SOCKS5 with no-auth support")
    sock.sendall(b"\x05\x00")
    if read_exact(sock, 4) != b"\x05\x01\x00\x03":
        raise RuntimeError("expected a SOCKS domain CONNECT")
    length = read_exact(sock, 1)[0]
    if read_exact(sock, length) != HOST.encode() or read_exact(sock, 2) != b"\x01\xbb":
        raise RuntimeError("unexpected SOCKS destination")
    sock.sendall(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x00")


def python_server(sock, folder, cert):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.num_tickets = 0
    context.load_verify_locations(cafile=folder / "ca.pem")
    context.load_cert_chain(folder / (cert + ".pem"), folder / (cert + ".key"))
    try:
        tls = context.wrap_socket(sock, server_side=True)
    except (ssl.SSLError, ConnectionResetError, BrokenPipeError):
        return {"stage": "tls_refused", "http_bytes": 0, "gets": 0}
    with tls:
        header = bytearray()
        while b"\r\n\r\n" not in header:
            try:
                part = tls.recv(1024)
            except (ssl.SSLError, ConnectionResetError, BrokenPipeError):
                part = b""
            if not part:
                if header:
                    raise RuntimeError("incomplete HTTP request")
                return {"stage": "tls_closed", "http_bytes": 0, "gets": 0}
            header.extend(part)
            if len(header) > LIMIT:
                raise RuntimeError("HTTP header exceeded fixture limit")
        if not header.startswith(f"GET {PATH} HTTP/1.1\r\n".encode()):
            raise RuntimeError("unexpected application request reached the server")
        tls.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
                    + str(len(BODY)).encode() + b"\r\nConnection: close\r\n\r\n" + BODY)
        return {"stage": "http", "http_bytes": len(header), "gets": 1}


def build_go(project, work):
    project = project.resolve()
    module = (project / "go.mod").read_text().splitlines()
    if "module pipeline-tool" not in module:
        raise RuntimeError("--aprime must name the root of the A′ Go module")
    probe = subprocess.run(["go", "version"], cwd=project, capture_output=True)
    if probe.returncode or not probe.stdout.startswith(b"go version go"):
        raise RuntimeError("--aprime requires the Go compiler (the supplied project specifies Go 1.26)")
    # The production packages are internal to this module. Use a fresh build
    # directory, leaving all existing sources and module files in place.
    with tempfile.TemporaryDirectory(prefix="spkilab-driver-", dir=project) as scratch:
        shutil.copyfile(HERE / "aprime_client.go", Path(scratch) / "main.go")
        out = work / "aprime-client"
        checked(["go", "build", "-buildvcs=false", "-mod=readonly", "-o", out, "."],
                cwd=scratch, env={**os.environ, "GOWORK": "off"})
    return out


def curl_command(folder, socks, pin, reader):
    b64 = base64.b64encode(pin).decode("ascii")
    args = ["curl", "-q", "--silent", "--show-error", "--fail", "--http1.1",
            "--proxy", "socks5h://" + socks, "--noproxy", "", "--proto", "=https",
            "--tlsv1.3", "--tls-max", "1.3", "--max-time", "7", "--cacert", folder / "ca.pem",
            "--pinnedpubkey", "sha256//" + b64]
    if reader:
        args.extend(["--cert", folder / "reader.pem", "--key", folder / "reader.key"])
    return [*args, "https://" + HOST + PATH]


def go_command(binary, folder, socks, pin):
    def digest(raw):
        return "sha256:" + hashlib.sha256(raw).hexdigest()

    endpoint = "https://" + HOST
    ca = folder / "ca.pem"
    reader = folder / "reader.pem"
    route = f"aprime/tor-exit-route/v1\n{endpoint}\n{socks}".encode()
    profile = {"Profile": "tor_exit_tls", "Tor": {
        "Endpoint": endpoint, "SOCKSAddress": socks, "RouteDigest": digest(route),
        "CADigest": digest(ca.read_bytes()),
        "CredentialDigest": digest(ssl.PEM_cert_to_DER_cert(reader.read_text())),
        "TLS": {"CAFile": str(ca), "CertificateFile": str(reader),
                "KeyFile": str(folder / "reader.key"), "ServerName": HOST,
                "LeafSPKIDigest": "sha256:" + pin.hex()}}}
    profile_file = folder / "profile.json"
    profile_file.write_text(json.dumps(profile), encoding="utf8")
    return [binary, profile_file, STREAM]


def single_case(listener, args, folder, cert, rust):
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        raw, _ = listener.accept()
        with raw:
            raw.settimeout(5)
            accept_fixed_route(raw)
            if rust:
                # Hand off the already accepted socket to the Rust TLS server.
                raw.setblocking(True)
                server = subprocess.run([rust, folder, cert, PATH], stdin=raw, capture_output=True, timeout=8)
                if server.returncode:
                    raise RuntimeError("Rust server: " + server.stderr.decode(errors="replace"))
                observation = json.loads(server.stdout)
            else:
                observation = python_server(raw, folder, cert)
        body, error = proc.communicate(timeout=8)
        return observation, proc.returncode, body, error.decode(errors="replace").strip()
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.communicate()


def run(opts, work):
    rust = None
    if opts.server == "rust":
        lock = HERE / "Cargo.lock"
        if not lock.is_file():
            raise RuntimeError("Rust profile requires Cargo.lock next to Cargo.toml; "
                               "run cargo generate-lockfile there and retain that lockfile")
        # The build and the dependency audit use the same resolution.
        crate = work / "crate"
        shutil.copytree(HERE / "src", crate / "src")
        shutil.copyfile(HERE / "Cargo.toml", crate / "Cargo.toml")
        shutil.copyfile(lock, crate / "Cargo.lock")
        target = work / "rust-target"
        checked(["cargo", "build", "--locked", "--quiet", "--target-dir", target], cwd=crate)
        rust = target / "debug" / "aprime-mtls-server"
    go = build_go(opts.aprime, work) if opts.aprime else None
    folder = work / "pki"
    folder.mkdir(mode=0o700)
    pins = make_pki(folder)
    cases = [
        ("enrolled", "server-a", "server-a", True, True),
        ("other_key", "server-b", "server-a", True, False),
        ("other_key_control", "server-b", "server-b", True, True),
        ("no_reader", "server-a", "server-a", False, False),
    ]
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(8)
        socks = f"127.0.0.1:{listener.getsockname()[1]}"
        for name, cert, enrolled, reader, positive in cases:
            use_go = go is not None and reader
            if use_go:
                args = go_command(go, folder, socks, pins[enrolled])
            else:
                args = curl_command(folder, socks, pins[enrolled], reader)
            observation, code, body, error = single_case(listener, args, folder, cert, rust)
            if positive:
                ok = (code == 0 and body == BODY and observation["stage"] == "http"
                      and observation["gets"] == 1 and observation["http_bytes"] > 0)
            else:
                expected_codes = (3,) if use_go else ((90,) if reader else (35, 52, 55, 56))
                stages = ("tls_refused", "tls_closed") if reader else ("tls_refused",)
                ok = (code in expected_codes and not body and observation["stage"] in stages
                      and observation["gets"] == 0 and observation["http_bytes"] == 0)
            print(json.dumps({"case": name, "client": "A-prime" if use_go else "curl",
                              "server": opts.server, "socks_connect": 1, **observation,
                              "client_exit": code, "pass": ok}), flush=True)
            if not ok:
                raise RuntimeError(f"{name}: unexpected client/server outcome. {error}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", choices=("python", "rust"), default="python")
    parser.add_argument("--aprime", type=Path, metavar="PROJECT", help="build and run the actual A′ feed client")
    opts = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="aprime-spki-") as folder:
        run(opts, Path(folder).resolve())


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"lab failed: {exc}")
