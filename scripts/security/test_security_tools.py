#!/usr/bin/env python3
"""Regression cases for the public CLI entry points, using local synthetic inputs."""

import base64
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock


HERE = Path(__file__).resolve().parent


def cli(script, *args, env=None):
    return subprocess.run([sys.executable, "-I", "-B", str(HERE / script), *map(str, args)],
                          capture_output=True, text=True, env=env, timeout=15, check=False)


def consensus(flavor="ns", hour=12, flags="Guard Running", signature=b"fixture"):
    identity = base64.b64encode(b"I" * 20).decode().rstrip("=")
    descriptor = base64.b64encode(b"D" * 20).decode().rstrip("=")
    micro = flavor == "microdesc"
    lines = [
        "network-status-version 3" + (" microdesc" if micro else ""),
        "vote-status consensus", "consensus-method 30",
        f"valid-after 2025-01-01 {hour:02d}:00:00",
        f"fresh-until 2025-01-01 {hour + 1:02d}:00:00",
        f"valid-until 2025-01-01 {hour + 3:02d}:00:00",
        "voting-delay 300 300", "known-flags Guard Running",
        f"r Demo {identity} " + ("" if micro else descriptor + " ")
        + "2025-01-01 00:00:00 192.0.2.1 9001 0",
    ]
    if micro:
        lines.append("m " + base64.b64encode(b"M" * 32).decode().rstrip("="))
    lines.extend(["s " + flags, "directory-footer",
                  "directory-signature " + ("sha256 " if micro else "") + "A" * 40 + " " + "B" * 40,
                  "-----BEGIN SIGNATURE-----", base64.b64encode(signature).decode(),
                  "-----END SIGNATURE-----"])
    return ("\n".join(lines) + "\n").encode()


class TorComparison(unittest.TestCase):
    """Compare synthetic documents at fixed times and check signed-content, footer and
    freshness results independently.

    Incomplete input and a different flavor have distinct outcomes from a valid
    same-period difference.
    """
    def compare(self, client, code, relation, at="2025-01-01T12:10:00Z"):
        with tempfile.TemporaryDirectory() as folder:
            reference = Path(folder) / "reference"
            copy = Path(folder) / "client"
            reference.write_bytes(consensus())
            copy.write_bytes(client)
            result = cli("tor_consensus_diff.py", reference, copy, "--at", at)
        self.assertEqual(result.returncode, code, result.stderr)
        if relation is None:
            self.assertTrue(result.stderr)
            self.assertEqual(result.stdout, "")
            return
        report = json.loads(result.stdout)
        self.assertEqual(report["relation"], relation)
        self.assertIs(report["authority_signatures_verified"], False)
        return report

    def test_footer_only(self):
        report = self.compare(consensus(signature=b"another"), 0, "same_signed_content")
        self.assertFalse(report["same_signature_section_bytes"])

    def test_identical_files(self):
        for at, expected in (("2025-01-01T12:10:00Z", "fresh"),
                             ("2025-01-01T15:00:01Z", "at_or_after_valid_until")):
            with self.subTest(at=at):
                report = self.compare(consensus(), 0, "same_signed_content", at)
                self.assertTrue(report["same_signature_section_bytes"])
                for side in ("reference", "client"):
                    self.assertEqual(report[side]["window_at_observation"], expected)

    def test_older_client(self):
        report = self.compare(consensus(hour=11), 0, "different_periods")
        self.assertEqual(report["client_valid_after_minus_reference_seconds"], -3600)
        self.assertEqual(report["client"]["window_at_observation"], "valid_but_not_fresh")

    def test_changed_flags(self):
        report = self.compare(consensus(flags="Running"), 1, "different_content_same_start")
        self.assertEqual(report["relay_comparison"]["common_with_changed_flags"], 1)

    def test_mixed_flavors(self):
        self.compare(consensus(flavor="microdesc"), 2, "different_flavors")

    def test_incomplete_input(self):
        self.compare(consensus()[:-25], 2, None)


class TransportObserver(unittest.TestCase):
    """Drive the real observer with local children independent of TLS and the Go toolchain."""

    @classmethod
    def setUpClass(cls):
        cls.lab = runpy.run_path(str(HERE / "testdata/spki-lab/run.py"))

    def observe(self, child, *, timeout=3, exited=False):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(4)
            port = listener.getsockname()[1]
            args = [sys.executable, "-I", "-c", child, str(port)] if child is not None else ["/nonexistent-spki-fixture"]
            original = subprocess.Popen

            def start(*args, **kwargs):
                proc = original(*args, **kwargs)
                if exited:
                    proc.wait(timeout=2)
                return proc

            with mock.patch.object(subprocess, "Popen", start):
                return self.lab["single_case"](listener, args, HERE, None, None, timeout=timeout)

    def test_local_exit_without_a_connection(self):
        row, body, _ = self.observe("raise SystemExit(2)")
        self.assertEqual((row["stage"], row["client_exit"], body), ("no_connection", 2, b""))
        self.assertEqual([row[k] for k in ("tcp_accepted", "socks_connect", "gets", "http_bytes")], [0] * 4)
        row.update(client="A-prime", client_trace=None)
        self.assertEqual(self.lab["verdict"]("reader_expired", row, body), "missing_client_trace")

    def test_wrong_exit_is_not_a_profile_refusal(self):
        row, body, _ = self.observe("raise SystemExit(19)")
        row.update(client="A-prime", reader_certificate={"not_before": "2025-01-01T00:00:00+00:00",
                                                         "not_after": "2025-01-02T00:00:00+00:00"},
                   client_trace={"phase": "open_refused", "delivery_error": True, "net_dial_calls": 0,
                                 "net_lookup_calls": 0, "socks_dials": 0, "direct_dials": 0, "dns_start": 0,
                                 "checked_at": "2025-02-01T00:00:00Z", "open_finished_at": "2025-02-01T00:00:00Z"})
        self.assertEqual(self.lab["verdict"]("reader_expired", row, body), "unexpected_profile_result")

    def test_queued_connection_of_already_exited_child(self):
        script = "import socket,sys; s=socket.create_connection(('127.0.0.1',int(sys.argv[1]))); s.close()"
        row, body, _ = self.observe(script, exited=True)
        self.assertEqual((row["tcp_accepted"], row["socks_connect"]), (1, 0))
        self.assertEqual(self.lab["verdict"]("reader_expired", row, body), "unexpected_connection_count")

    def test_process_launch_failure(self):
        row, body, _ = self.observe(None)
        self.assertIsNone(row["client_exit"])
        self.assertEqual(self.lab["verdict"]("reader_expired", row, body), "launch_error")

    def test_stalled_process(self):
        row, body, _ = self.observe("import time; time.sleep(30)", timeout=0.3)
        self.assertIsNotNone(row["client_exit"])
        self.assertEqual(self.lab["verdict"]("reader_expired", row, body), "timeout")

    def test_timeout_drains_backlog_before_next_client(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(4)
            script = ("import socket,sys,time; address=('127.0.0.1',int(sys.argv[1])); "
                      "peers=[socket.create_connection(address) for _ in range(2)]; time.sleep(30)")
            args = [sys.executable, "-I", "-c", script, str(listener.getsockname()[1])]
            row, _, _ = self.lab["single_case"](listener, args, HERE, None, None, timeout=1)
            self.assertEqual((row["stage"], row["tcp_accepted"], row["socks_connect"]), ("timeout", 2, 0))
            row, _, _ = self.lab["single_case"](listener, [sys.executable, "-I", "-c", "pass"], HERE, None, None)
            self.assertEqual((row["stage"], row["client_exit"], row["tcp_accepted"]), ("no_connection", 0, 0))

    def test_spki_controls_share_one_route(self):
        result = cli("testdata/spki-lab/run.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([r["case"] for r in rows],
                         ["enrolled", "other_key", "other_key_control", "no_reader", "tls_version_control"])
        self.assertTrue(all(r["pass"] for r in rows))
        self.assertEqual(len({(r["endpoint"], r["socks_address"]) for r in rows}), 1)
        enrolled, other, control, missing, version = rows
        self.assertEqual(enrolled["pinned_spki"], other["pinned_spki"])
        self.assertNotEqual(enrolled["server_spki"], other["server_spki"])
        self.assertEqual(other["server_spki"], control["server_spki"])
        self.assertEqual(control["pinned_spki"], control["server_spki"])
        self.assertEqual([r["gets"] for r in rows], [1, 0, 1, 0, 0])
        self.assertEqual((missing["client_tls_min"], version["client_tls_min"]), ("1.3", "1.2"))
        self.assertNotIn("reader_certificate", missing)
        self.assertEqual(version["reader_certificate"], enrolled["reader_certificate"])
        self.assertEqual((missing["tls_reason"], version["tls_reason"]), ("client_certificate_missing", "protocol_version"))
        self.assertEqual(self.lab["verdict"]("no_reader", version, b""), "unexpected_tls_reason")
        self.assertEqual(self.lab["verdict"]("no_reader", {**missing, "tls_reason": None}, b""), "unexpected_tls_reason")

    def test_other_key_requires_client_pin_refusal(self):
        trace = dict(phase="fetch_refused", delivery_error=True, socks_dials=1, direct_dials=0, dns_start=0,
                     net_dial_calls=1, checked_at="2026-01-02T00:00:00Z", open_finished_at="2026-01-02T00:00:00Z",
                     server_pin_refusals=0)
        row = dict(client="A-prime", stage="tls_refused", tls_reason="protocol_version", client_trace=trace,
                   observer_error=None, tcp_accepted=1, socks_connect=1, gets=0, http_bytes=0, client_exit=3,
                   reader_certificate=dict(not_before="2026-01-01T00:00:00Z", not_after="2026-01-03T00:00:00Z"))
        self.assertEqual(self.lab["verdict"]("other_key", row, b""), "missing_server_pin_refusal")
        trace["server_pin_refusals"] = 1
        row.update(stage="tls_closed", tls_reason=None)
        self.assertEqual(self.lab["verdict"]("other_key", row, b""), "pass")

    def test_counts_complete_gets_across_tls_reads(self):
        get = f"GET {self.lab['PATH']} HTTP/1.1\r\nHost: fixture\r\n\r\n".encode()
        for split in (0, 3, len(get)):
            with self.subTest(split=split):
                tls = mock.Mock()
                tls.recv.side_effect = [get + get[:split], *([get[split:]] if split < len(get) else []), b""]
                counts = dict(http_bytes=0, gets=0)
                self.assertEqual(self.lab["observe_http"](tls, time.monotonic() + 2, counts), "http")
                self.assertEqual(counts, dict(http_bytes=2 * len(get), gets=2))
                tls.sendall.assert_called_once()
        tls = mock.Mock()
        tls.recv.side_effect = [get, TimeoutError()]
        self.assertEqual(self.lab["observe_http"](tls, time.monotonic() + 2, dict(http_bytes=0, gets=0)), "http")
        tls = mock.Mock()
        tls.recv.return_value = get.replace(b"Host: fixture", b"Content-Length: 32") + get
        with self.assertRaisesRegex(RuntimeError, "bodyless"):
            self.lab["observe_http"](tls, time.monotonic() + 2, dict(http_bytes=0, gets=0))


class LocalScan(unittest.TestCase):
    """Exercise scanner orchestration with temporary inputs and executable stand-ins.

    Verify prerequisite handling, module scope and native-report interpretation. These
    cases measure wrapper behavior without claiming a real dependency or manifest scan.
    """
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "repo"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.repo.mkdir()
        (self.repo / "go.mod").write_text("module example.test/local\n", encoding="ascii")
        self.env = {**os.environ, "PATH": str(self.bin)}
        for key in ("APRIME_GO_VULN_DB", "APRIME_RUSTSEC_DB", "APRIME_KUBESCAPE_ARTIFACTS"):
            self.env.pop(key, None)

    def executable(self, name, body):
        path = self.bin / name
        path.write_text(f"#!{sys.executable}\n" + body + "\n", encoding="utf-8")
        path.chmod(0o755)

    def scan(self, profile, *flags):
        return cli("scan_local.py", profile, "--repo", self.repo, *flags, env=self.env)

    def test_plan_includes_nested_modules(self):
        nested = self.repo / "conformance" / "sample"
        nested.mkdir(parents=True)
        (nested / "go.mod").touch()
        publisher = self.repo / "internal/aprime/adapters/secureworkload"
        publisher.mkdir(parents=True)
        (publisher / "go.mod").touch()
        for branch in ("cmd/status", "cmd/deeper/retain", "conformance/retain", "cmd/testdata/ignored", "internal/vendor/ignored"):
            path = self.repo / branch
            path.mkdir(parents=True)
            (path / "go.mod").touch()
        result = self.scan("all", "--plan")
        self.assertEqual(result.returncode, 0)
        self.assertIn("govulncheck ./...", result.stdout)
        self.assertIn("govulncheck -test ./...", result.stdout)
        self.assertIn(str(publisher), result.stdout)
        self.assertIn("go-secureworkload", result.stdout)
        for job in ("go-status", "go-cmd%2Fdeeper%2Fretain", "go-conformance%2Fretain"):
            self.assertIn(job + " [", result.stdout)
        self.assertNotIn("ignored", result.stdout)
        self.assertIn(str(self.repo / "k8s"), result.stdout)
        self.assertIn("Cargo.lock", result.stdout)

    def test_missing_prerequisites_and_existing_output(self):
        out = self.root / "reports"
        result = self.scan("rust", "--output", out)
        self.assertEqual(result.returncode, 2)
        summary = (out / "summary.json").read_bytes()
        row = json.loads(summary)["scans"][0]
        self.assertEqual(row["status"], "NOT_RUN")
        self.assertIn("Cargo.lock", " ".join(row["reasons"]))
        self.assertEqual(self.scan("go", "--output", out).returncode, 2)
        self.assertEqual((out / "summary.json").read_bytes(), summary)

    def test_source_output_rejected(self):
        out = self.repo / "scripts" / "output"
        self.assertEqual(self.scan("go", "--output", out).returncode, 2)
        self.assertFalse(out.exists())

    def test_local_databases_and_missing_directory(self):
        db = self.root / "prepared"
        result = self.scan("all", "--go-db", db, "--rust-db", db, "--kubescape-artifacts", db, "--plan")
        self.assertEqual(result.returncode, 0)
        for value in (db.as_uri(), "--no-fetch", "--use-artifacts-from", "directory not available"):
            self.assertIn(value, result.stdout)

    def test_broken_report_on_nonzero_exit(self):
        self.executable("cargo-audit", "pass")
        self.executable("cargo", "import sys\nprint('broken json')\nsys.exit(1)")
        lock = self.repo / "scripts/security/testdata/spki-lab/Cargo.lock"
        lock.parent.mkdir(parents=True)
        lock.touch()
        out = self.root / "bad-report"
        self.assertEqual(self.scan("rust", "--output", out).returncode, 2)
        row = json.loads((out / "summary.json").read_text())["scans"][0]
        self.assertEqual((row["status"], row["exit_code"]), ("ERROR", 1))
        self.assertEqual((out / row["report"]).read_text(), "broken json\n")

    def test_scanner_exit_and_diagnostic_preserved(self):
        self.executable("go", "pass")
        self.executable("govulncheck", "import sys\nprint('example report')\n"
                        "print('example diagnostic', file=sys.stderr)\nsys.exit(3)")
        out = self.root / "reports"
        self.assertEqual(self.scan("go", "--output", out).returncode, 1)
        row = json.loads((out / "summary.json").read_text())["scans"][0]
        self.assertEqual((row["status"], row["exit_code"]), ("NONZERO", 3))
        self.assertIn("example report", (out / row["report"]).read_text())
        self.assertIn("example diagnostic", (out / row["stderr"]).read_text())

    def test_rust_scans_only_the_selected_lockfile(self):
        lock = self.repo / "scripts/security/testdata/spki-lab/Cargo.lock"
        lock.parent.mkdir(parents=True)
        lock.write_text("version = 4\n")
        self.executable("cargo-audit", "pass")
        self.executable("cargo", "import sys\n"
                        f"assert sys.argv[1:] == ['audit', '--file', {str(lock)!r}, '--json']\n"
                        "print('{\"vulnerabilities\": {\"list\": []}}')")
        out = self.root / "audit"
        self.assertEqual(self.scan("rust", "--output", out).returncode, 0)
        row = json.loads((out / "summary.json").read_text())["scans"][0]
        self.assertEqual(row["status"], "REPORTED")
        self.assertEqual(row["report"], "rust.json")

    def test_manifests_report_is_required(self):
        manifests = self.repo / "k8s"
        manifests.mkdir()
        (manifests / "pod.yaml").write_text("kind: Pod\n")
        check_target = ("import os, sys\nfrom pathlib import Path\n"
                        "dest = Path(sys.argv[-1])\n"
                        "assert Path(sys.argv[4]) == dest.parent / 'manifests'\n"
                        "assert (Path(sys.argv[4]) / 'files/pod.yaml').is_file()\n"
                        "assert os.environ['KUBECONFIG'] == os.devnull\n"
                        "assert '--keep-local' in sys.argv and '--verbose' in sys.argv\n")
        def report(status, passed, failed):
            data = {"results": [{"resourceID": "fixture", "controls": [{"status": {"status": status}}]}],
                    "summaryDetails": {"ResourceCounters": {"passedResources": passed, "failedResources": failed,
                                                            "skippedResources": 0, "excludedResources": 0}}}
            return f"dest.write_text({json.dumps(data)!r})\n"

        for name, body, code, status in [
            ("absent", "", 2, "ERROR"),
            ("invalid", "Path(sys.argv[-1]).write_text('invalid json')", 2, "ERROR"),
            ("empty", "Path(sys.argv[-1]).write_text('{\"results\": []}')", 2, "ERROR"),
            ("incomplete", "dest.write_text('{\"results\": [{}]}')", 2, "ERROR"),
            ("saved", report("passed", 1, 0), 0, "REPORTED"),
            ("violation", report("failed", 0, 1), 1, "FINDINGS"),
            ("disagrees", report("failed", 1, 0), 2, "ERROR"),
            ("partial", report("passed", 1, 0) + "print('Skipping nested Kustomize configuration that failed to render', file=sys.stderr)", 2, "ERROR"),
        ]:
            with self.subTest(name=name):
                self.executable("kubescape", check_target + body)
                out = self.root / name
                result = self.scan("k8s", "--output", out)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                row = json.loads((out / "summary.json").read_text())["scans"][0]
                self.assertEqual(row["status"], status)
                self.assertEqual(json.loads((out / row["manifest_inputs"]).read_text())["files"], ["pod.yaml"])

    def test_render_failure_prevents_scanner_from_running(self):
        (self.repo / "k8s/argocd").mkdir(parents=True)
        (self.repo / "k8s/argocd/Kustomization").touch()
        (self.repo / "k8s/pod.yaml").write_text("kind: Pod\n")
        self.executable("kubectl", "import sys\nprint('missing parent', file=sys.stderr)\nsys.exit(1)")
        self.executable("kubescape", "raise AssertionError('scanner should never run')")
        out = self.root / "failed-render"
        self.assertEqual(self.scan("k8s", "--output", out).returncode, 2)
        row = json.loads((out / "summary.json").read_text())["scans"][0]
        self.assertEqual((row["status"], row["exit_code"]), ("ERROR", None))
        self.assertIn("argocd-settings", row["reasons"][0])
        self.assertIn("missing parent", (out / "argocd-settings.stderr.txt").read_text())
        self.assertFalse((out / "kubescape.json").exists())

    def test_successful_renderer_requires_native_gitops_results(self):
        (self.repo / "k8s/argocd").mkdir(parents=True)
        (self.repo / "k8s/pod.yaml").write_text("kind: Pod\n")
        self.executable("kubectl", "print('kind: ConfigMap')")
        data = {"resources": [{"resourceID": "fixture", "object": {"kind": "User", "name": "sample", "relatedObjects": {}}}],
                "results": [{"resourceID": "fixture", "controls": []}],
                "summaryDetails": {"ResourceCounters": {"passedResources": 1, "failedResources": 0,
                                                        "skippedResources": 0, "excludedResources": 0}}}
        self.executable("kubescape", f"from pathlib import Path\nimport sys\nPath(sys.argv[-1]).write_text({json.dumps(data)!r})")
        out = self.root / "missing-resource"
        self.assertEqual(self.scan("k8s", "--output", out).returncode, 2)
        row = json.loads((out / "summary.json").read_text())["scans"][0]
        self.assertEqual((row["status"], row["exit_code"]), ("ERROR", 0))
        self.assertIn("ConfigMap/argocd/argocd-cm", row["reasons"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
