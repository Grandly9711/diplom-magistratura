#!/usr/bin/env python3
"""Run the local NeGNU SHUE SPKI experiment. Each stdout line is one JSON observation."""
import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time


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
    """Create a temporary CA, two distinct server key pairs and reader certificates
    around a shared UTC reference time.

    Compute the server pins and check each issued reader leaf’s validity dates against
    the requested interval. The Go profile builder subsequently hashes the selected
    reader leaf.
    """
    def openssl(*args, data=None):
        return checked(["openssl", *args], cwd=folder, data=data)

    anchor = datetime.now(timezone.utc).replace(microsecond=0)
    day = timedelta(days=1)
    (folder / "issued").mkdir()
    (folder / "index").touch()
    (folder / "serial").write_text("01\n", encoding="ascii")
    (folder / "ca.cnf").write_text(f"""[ca]
default_ca = lab
[lab]
database = index
serial = serial
new_certs_dir = issued
certificate = ca.pem
private_key = ca.key
default_md = sha256
policy = names
unique_subject = no
[names]
commonName = supplied
[root]
basicConstraints = critical,CA:TRUE,pathlen:0
keyUsage = critical,keyCertSign,cRLSign
[server]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = DNS:{HOST}
[reader]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = clientAuth
""", encoding="ascii")

    def request(name, common_name):
        openssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                "-noenc", "-sha256", "-subj", "/CN=" + common_name, "-keyout", name + ".key",
                "-out", name + ".csr")

    def issue(name, csr, usage, first, last, *extra):
        openssl("ca", "-batch", "-notext", "-config", "ca.cnf", *extra, "-extensions", usage,
                "-startdate", first.strftime("%Y%m%d%H%M%SZ"), "-enddate", last.strftime("%Y%m%d%H%M%SZ"),
                "-in", csr + ".csr", "-out", name + ".pem")

    request("ca", "Local SPKI lab CA")
    issue("ca", "ca", "root", anchor - 7 * day, anchor + 7 * day, "-selfsign", "-keyfile", "ca.key")
    pins = {}
    for name in ("server-a", "server-b"):
        request(name, HOST)
        issue(name, name, "server", anchor - day, anchor + day)
        openssl("verify", "-purpose", "sslserver", "-verify_hostname", HOST, "-CAfile", "ca.pem", name + ".pem")
        pub = openssl("x509", "-in", name + ".pem", "-pubkey", "-noout")
        pins[name] = hashlib.sha256(openssl("pkey", "-pubin", "-outform", "DER", data=pub)).digest()
    if pins["server-a"] == pins["server-b"]:
        raise RuntimeError("fixture server keys unexpectedly match")

    request("reader", "lab-reader")
    readers = {}
    for name, start, end in (("reader", -1, 1), ("reader_future", 1, 2), ("reader_expired", -2, -1)):
        first, last = anchor + start * day, anchor + end * day
        issue(name, "reader", "reader", first, last)
        when = int((first + (last - first) / 2).timestamp())
        openssl("verify", "-attime", str(when), "-purpose", "sslclient", "-CAfile", "ca.pem", name + ".pem")
        dates = openssl("x509", "-in", name + ".pem", "-noout", "-startdate", "-enddate").decode().splitlines()
        parsed = [datetime.fromtimestamp(ssl.cert_time_to_seconds(line.split("=", 1)[1]), timezone.utc)
                  for line in dates]
        if parsed != [first, last]:
            raise RuntimeError("issued reader validity differs from the requested window")
        readers[name] = {"not_before": parsed[0].isoformat(), "not_after": parsed[1].isoformat()}
    return pins, readers


def remaining(deadline):
    """Return the positive interval left on the case's monotonic deadline.

    An expired budget raises TimeoutError before a blocking operation begins.
    """
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError("trial deadline expired")
    return seconds


def read_exact(sock, length, deadline):
    """Read the exact number of SOCKS handshake bytes within the case deadline,
    tolerating partial reads.

    A peer that closes early produces a protocol error.
    """
    block = bytearray()
    while len(block) < length:
        sock.settimeout(remaining(deadline))
        part = sock.recv(length - len(block))
        if not part:
            raise RuntimeError("SOCKS client closed early")
        block.extend(part)
    return bytes(block)


def accept_fixed_route(sock, deadline, counts):
    """Parse one SOCKS5 greeting and domain CONNECT for the fixture host on port 443.

    Increment the CONNECT counter only after all destination bytes match. The existing
    socket carries the TLS session without a resolver or onward proxy connection.
    """
    version, count = read_exact(sock, 2, deadline)
    methods = read_exact(sock, count, deadline)
    if version != 5 or 0 not in methods:
        raise RuntimeError("expected SOCKS5 with no-auth support")
    sock.sendall(b"\x05\x00")
    if read_exact(sock, 4, deadline) != b"\x05\x01\x00\x03":
        raise RuntimeError("expected a SOCKS domain CONNECT")
    length = read_exact(sock, 1, deadline)[0]
    if read_exact(sock, length, deadline) != HOST.encode() or read_exact(sock, 2, deadline) != b"\x01\xbb":
        raise RuntimeError("unexpected SOCKS destination")
    counts["socks_connect"] += 1
    sock.sendall(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x00")


def python_server(sock, folder, cert, deadline, counts):
    """Run the TLS 1.3 server on the socket accepted by the local observer, require a
    client certificate from the fixture CA and classify handshake failures.

    Only decrypted application data is passed to the HTTP observer.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.num_tickets = 0
    context.load_verify_locations(cafile=folder / "ca.pem")
    context.load_cert_chain(folder / (cert + ".pem"), folder / (cert + ".key"))
    try:
        sock.settimeout(remaining(deadline))
        tls = context.wrap_socket(sock, server_side=True)
    except ssl.SSLError as exc:
        reason = {
            "PEER_DID_NOT_RETURN_A_CERTIFICATE": "client_certificate_missing",
            "UNSUPPORTED_PROTOCOL": "protocol_version",
            "VERSION_TOO_LOW": "protocol_version",
        }.get(exc.reason, "other")
        return "tls_refused", reason
    except (ConnectionResetError, BrokenPipeError):
        return "tls_refused", "other"
    with tls:
        return observe_http(tls, deadline, counts), None


def observe_http(tls, deadline, counts):
    """Measure decrypted application bytes and count complete bodyless GET requests for
    the fixture resource.

    A partial, malformed or oversized request cannot count as a successful read. The
    first accepted GET receives the fixed response body.
    """
    pending = bytearray()
    replied = False
    while True:
        timeout = remaining(deadline)
        # A reader may wait for the promised Connection: close after the
        # response. Allow a short interval for pipelined records before EOF.
        tls.settimeout(min(timeout, 0.25) if replied else timeout)
        try:
            part = tls.recv(1024)
        except TimeoutError:
            if replied and not pending and time.monotonic() < deadline:
                return "http"
            raise
        except (ssl.SSLEOFError, ConnectionResetError, BrokenPipeError):
            part = b""
        if not part:
            if pending:
                raise RuntimeError("incomplete HTTP request")
            return "http" if replied else "tls_closed"
        counts["http_bytes"] += len(part)
        pending.extend(part)
        while (end := pending.find(b"\r\n\r\n")) >= 0:
            if end + 4 > LIMIT:
                raise RuntimeError("HTTP header exceeded fixture limit")
            request, *headers = pending[:end].split(b"\r\n")
            if request != f"GET {PATH} HTTP/1.1".encode():
                raise RuntimeError("unexpected application request reached the server")
            for header in headers:
                name, separator, value = header.partition(b":")
                if (not separator or name.lower() == b"transfer-encoding" or
                        (name.lower() == b"content-length" and value.strip() != b"0")):
                    raise RuntimeError("expected a bodyless fixture GET")
            del pending[:end + 4]
            counts["gets"] += 1
            if not replied:
                tls.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
                            + str(len(BODY)).encode() + b"\r\nConnection: close\r\n\r\n" + BODY)
                replied = True
        if len(pending) > LIMIT:
            raise RuntimeError("HTTP header exceeded fixture limit")


def build_go(project, work):
    project = project.resolve()
    module = (project / "go.mod").read_text().splitlines()
    if "module pipeline-tool" not in module:
        raise RuntimeError("--aprime must name the root of the NeGNU SHUE Go module")
    probe = subprocess.run(["go", "version"], cwd=project, capture_output=True)
    if probe.returncode or not probe.stdout.startswith(b"go version go"):
        raise RuntimeError("--aprime requires the Go compiler (the supplied project specifies Go 1.26)")
    # The production packages are internal to this module. Use a fresh build
    # directory, leaving all existing sources and module files in place.
    with tempfile.TemporaryDirectory(prefix=".spkilab-driver-", dir=project) as scratch:
        shutil.copyfile(HERE / "aprime_client.go", Path(scratch) / "main.go")
        out = work / "aprime-client"
        checked(["go", "build", "-buildvcs=false", "-mod=readonly", "-cover", "-covermode=atomic",
                 "-coverpkg=net,command-line-arguments", "-o", out, "main.go"],
                cwd=scratch, env={**os.environ, "GOWORK": "off"})
    return out


def curl_command(folder, socks, pin, reader, *, tls_version="1.3"):
    b64 = base64.b64encode(pin).decode("ascii")
    args = ["curl", "-q", "--silent", "--show-error", "--fail", "--http1.1",
            "--proxy", "socks5h://" + socks, "--noproxy", "", "--proto", "=https",
            "--tlsv" + tls_version, "--tls-max", tls_version, "--max-time", "7", "--cacert", folder / "ca.pem",
            "--pinnedpubkey", "sha256//" + b64]
    if reader:
        args.extend(["--cert", folder / "reader.pem", "--key", folder / "reader.key"])
    return [*args, "https://" + HOST + PATH]


def go_command(binary, folder, socks, pin, reader_name="reader"):
    """Build a NeGNU SHUE driver invocation for the selected reader.

    Bind the numeric SOCKS peer and HTTPS origin to the route digest, then hash the CA
    file and the actual reader leaf DER independently before writing the feed profile.
    """
    def digest(raw):
        return "sha256:" + hashlib.sha256(raw).hexdigest()

    endpoint = "https://" + HOST
    ca = folder / "ca.pem"
    reader = folder / (reader_name + ".pem")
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


def single_case(listener, args, folder, cert, rust, *, timeout=10, env=None):
    """Launch one client and observe its loopback listener under one monotonic deadline.

    Poll the child before draining queued accepts so a process that already exited can
    still have a measurable connection. Record TCP, parsed SOCKS and server HTTP
    observations separately, reap the process and return its output and status. Client
    launch errors and timeouts have distinct stages.
    """
    counts = {"tcp_accepted": 0, "socks_connect": 0, "http_bytes": 0, "gets": 0}
    result = {"stage": "no_connection", "tls_reason": None, "client_exit": None, "observer_error": None, **counts}
    pending_server_reports = 0
    deadline = time.monotonic() + timeout
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        try:
            child = subprocess.Popen(args, stdout=stdout, stderr=stderr, env=env)
        except OSError as exc:
            result.update(stage="launch_error", observer_error=str(exc))
            return result, b"", ""
        try:
            while True:
                exited = child.poll() is not None
                # poll the process first, then drain the kernel backlog even when it exited.
                wait = 0 if exited else min(0.025, remaining(deadline))
                if not select.select([listener], [], [], wait)[0]:
                    if exited:
                        break
                    continue
                raw, _ = listener.accept()
                counts["tcp_accepted"] += 1
                with raw:
                    try:
                        accept_fixed_route(raw, deadline, counts)
                        if rust:
                            raw.setblocking(True)
                            pending_server_reports += 1
                            server = subprocess.run([rust, folder, cert, PATH], stdin=raw,
                                                    capture_output=True, timeout=remaining(deadline))
                            obs = json.loads(server.stdout)
                            if any(type(obs[k]) is not int or obs[k] < 0 for k in ("http_bytes", "gets")):
                                raise ValueError("invalid Rust HTTP counters")
                            counts["http_bytes"] += obs["http_bytes"]
                            counts["gets"] += obs["gets"]
                            result["tls_reason"] = obs["tls_reason"]
                            pending_server_reports -= 1
                            if server.returncode:
                                raise RuntimeError(server.stderr.decode(errors="replace"))
                            result["stage"] = obs["stage"]
                        else:
                            result["stage"], result["tls_reason"] = python_server(raw, folder, cert, deadline, counts)
                    except (TimeoutError, subprocess.TimeoutExpired):
                        raise
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
                        result.update(stage="protocol_error", observer_error=str(exc))
        except (TimeoutError, subprocess.TimeoutExpired) as exc:
            result.update(stage="timeout", observer_error=str(exc))
        finally:
            if child.poll() is None:
                child.kill()
            result["client_exit"] = child.wait()
        if result["stage"] == "timeout":
            # This child has been reaped. Attribute the rest of its TCP backlog
            # to this trial without starting another protocol exchange past the deadline.
            while select.select([listener], [], [], 0)[0]:
                raw, _ = listener.accept()
                raw.close()
                counts["tcp_accepted"] += 1
        stdout.seek(0)
        stderr.seek(0)
        if pending_server_reports:
            counts.update(http_bytes=None, gets=None)
        return {**result, **counts}, stdout.read(), stderr.read().decode(errors="replace").strip()


def go_network_calls(directory):
    """Count Go net entry blocks for the entire process, including Open before httptrace."""
    cmd = ["go", "tool", "covdata"]
    flags = ["-i", str(directory), "-pkg", "net"]
    functions = checked([*cmd, "func", *flags]).decode().splitlines()
    profile = directory / "net.cover"
    checked([*cmd, "textfmt", *flags, "-o", profile])
    # covdata func identifies the first instrumented source line for each function.
    # Use the first basic block on that line in the standard Go text profile.
    entries = {}
    for line in profile.read_text().splitlines()[1:]:
        span, _, count = line.split()
        entries.setdefault(span.split(",", 1)[0].rsplit(".", 1)[0], int(count))
    totals = {}
    for name, symbol in (("net_dial_calls", "*Dialer.DialContext"), ("net_lookup_calls", "*Resolver.lookupIPAddr")):
        locations = [line.split()[0].rstrip(":") for line in functions if line.split()[1:2] == [symbol]]
        if len(locations) != 1 or locations[0] not in entries:
            raise RuntimeError("missing Go net coverage for " + symbol)
        totals[name] = entries[locations[0]]
    return totals


def read_client_trace(diagnostics, coverage):
    """Decode the Go driver's observation, require its UTC timing fields and merge the
    instrumented network-call counts.

    Only this client profile provides the measurements needed to attribute DNS or dial
    activity to the client.
    """
    trace = json.loads(diagnostics)
    if not isinstance(trace, dict) or type(trace.get("delivery_error")) is not bool or not isinstance(trace.get("phase"), str):
        raise ValueError("missing Open/Fetch trace")
    for key in ("socks_dials", "direct_dials", "dns_start", "server_pin_refusals"):
        if type(trace.get(key)) is not int or trace[key] < 0:
            raise ValueError("missing client counter " + key)
    for key in ("checked_at", "open_finished_at"):
        if not isinstance(trace.get(key), str) or not trace[key].endswith("Z"):
            raise ValueError("missing client UTC time " + key)
        datetime.fromisoformat(trace[key].replace("Z", "+00:00"))
    return {**trace, **go_network_calls(coverage)}


def verdict(name, row, body):
    """Compare one case with its declared profile and control.

    Check process status, client phase when instrumented, proxy counts and server bytes
    and requests. A reader-time refusal requires the precise local rejection before
    connection. A server-key mismatch can legitimately reach SOCKS while sending no
    HTTP.
    """
    if row["stage"] in ("launch_error", "timeout"):
        return row["stage"]
    local_refusal = name in ("reader_expired", "reader_future")
    if row["tcp_accepted"] != (0 if local_refusal else 1):
        return "unexpected_connection_count"
    if row["observer_error"] is not None:
        return "observer_error"
    trace = row["client_trace"]
    if row["client"] == "A-prime":
        if not trace:
            return "missing_client_trace"
        if (trace["dns_start"] or trace["direct_dials"] or
                trace["socks_dials"] != row["tcp_accepted"] or trace["net_dial_calls"] != trace["socks_dials"]):
            return "unexpected_client_network"
        start = datetime.fromisoformat(trace["checked_at"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(trace["open_finished_at"].replace("Z", "+00:00"))
        window = row["reader_certificate"]
        first, last = datetime.fromisoformat(window["not_before"]), datetime.fromisoformat(window["not_after"])
        if name == "reader_expired":
            correct_time = last < start
        elif name == "reader_future":
            correct_time = end < first
        else:
            correct_time = first <= start and end <= last
        if end < start or not correct_time:
            return "unexpected_reader_window"
    if local_refusal:
        if (row["client_exit"] == 2 and trace["phase"] == "open_refused"
                and trace["delivery_error"] is True and trace["net_lookup_calls"] == 0
                and row["stage"] == "no_connection" and not (body or row["gets"] or row["http_bytes"] or row["socks_connect"])):
            return "pass"
        return "unexpected_profile_result"
    if row["socks_connect"] != 1:
        return "unexpected_socks_count"
    if name in ("enrolled", "other_key_control"):
        if (row["client_exit"] == 0 and body == BODY and row["stage"] == "http" and row["gets"] == 1
                and row["http_bytes"] > 0 and (trace is None or trace["phase"] == "response")):
            return "pass"
        return "unexpected_http_result"
    if body or row["gets"] != 0 or row["http_bytes"] != 0:
        return "unexpected_http_result"
    if name in ("no_reader", "tls_version_control"):
        reason = "client_certificate_missing" if name == "no_reader" else "protocol_version"
        if row["stage"] != "tls_refused" or row["tls_reason"] != reason:
            return "unexpected_tls_reason"
        if row["client_exit"] in (35, 52, 55, 56):
            return "pass"
    elif name == "other_key" and row["stage"] in ("tls_closed", "tls_refused"):
        if trace is None and row["client_exit"] == 90:
            return "pass"
        if trace and row["client_exit"] == 3 and trace["phase"] == "fetch_refused" and trace["delivery_error"] is True:
            return "pass" if trace["server_pin_refusals"] == 1 else "missing_server_pin_refusal"
    return "unexpected_tls_result"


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
    pins, readers = make_pki(folder)
    cases = [
        ("enrolled", "server-a", "server-a", "reader"),
        ("other_key", "server-b", "server-a", "reader"),
        ("other_key_control", "server-b", "server-b", "reader"),
        ("no_reader", "server-a", "server-a", None),
    ]
    if go is not None:
        cases += [(name, "server-a", "server-a", name) for name in ("reader_future", "reader_expired")]
    cases.append(("tls_version_control", "server-a", "server-a", "reader"))
    failed = []
    # Keep the route fixed when changing the server key or the reader. Each
    # child exits and its pending connections are observed before the next case.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(8)
        socks = f"127.0.0.1:{listener.getsockname()[1]}"
        for name, cert, enrolled, reader in cases:
            use_go = go is not None and name not in ("no_reader", "tls_version_control")
            tls_version = "1.2" if name == "tls_version_control" else "1.3"
            coverage = work / (name + "-coverage")
            env = None
            if use_go:
                coverage.mkdir()
                env = {**os.environ, "GOCOVERDIR": str(coverage)}
                args = go_command(go, folder, socks, pins[enrolled], reader)
            else:
                args = curl_command(folder, socks, pins[enrolled], reader, tls_version=tls_version)
            obs, body, diagnostics = single_case(listener, args, folder, cert, rust, env=env)
            row = {"case": name, "client": "A-prime" if use_go else "curl", "server": opts.server,
                   "client_tls_min": tls_version,
                   "endpoint": "https://" + HOST + PATH, "socks_address": socks,
                   "server_spki": "sha256:" + pins[cert].hex(), "pinned_spki": "sha256:" + pins[enrolled].hex(),
                   **obs, "client_trace": None}
            if reader:
                der = ssl.PEM_cert_to_DER_cert((folder / (reader + ".pem")).read_text())
                row["reader_certificate"] = {**readers[reader], "credential_digest": "sha256:" + hashlib.sha256(der).hexdigest()}
            if use_go and obs["stage"] not in ("launch_error", "timeout"):
                try:
                    row["client_trace"] = read_client_trace(diagnostics, coverage)
                except (ValueError, TypeError, OSError, RuntimeError) as exc:
                    row["observer_error"] = str(exc)
            row["result"] = verdict(name, row, body)
            row["pass"] = row["result"] == "pass"
            print(json.dumps(row), flush=True)
            if not row["pass"]:
                failed.append(name + ": " + row["result"])
    if failed:
        raise RuntimeError(", ".join(failed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", choices=("python", "rust"), default="python")
    parser.add_argument("--aprime", type=Path, metavar="PROJECT", help="build and run the actual NeGNU SHUE feed client")
    opts = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="aprime-spki-") as folder:
        run(opts, Path(folder).resolve())


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"lab failed: {exc}")
