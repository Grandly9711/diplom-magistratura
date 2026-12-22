#!/usr/bin/env python3
"""Regression cases for the public CLI entry points, using local synthetic inputs."""

import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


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
    def compare(self, client, code, relation):
        with tempfile.TemporaryDirectory() as folder:
            reference = Path(folder) / "reference"
            copy = Path(folder) / "client"
            reference.write_bytes(consensus())
            copy.write_bytes(client)
            result = cli("tor_consensus_diff.py", reference, copy, "--at", "2025-01-01T12:10:00Z")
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


class LocalScan(unittest.TestCase):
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

    def executable(self, name, body):
        path = self.bin / name
        path.write_text(f"#!{sys.executable}\n" + body + "\n", encoding="utf-8")
        path.chmod(0o755)

    def scan(self, profile, *flags):
        return cli("scan_local.py", profile, "--repo", self.repo, *flags, env=self.env)

    def test_plan_goes_through_root_and_conformance(self):
        nested = self.repo / "conformance" / "sample"
        nested.mkdir(parents=True)
        (nested / "go.mod").touch()
        result = self.scan("all", "--plan")
        self.assertEqual(result.returncode, 0)
        self.assertIn("govulncheck ./...", result.stdout)
        self.assertIn("govulncheck -test ./...", result.stdout)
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
                        f"assert sys.argv[4] == {str(manifests)!r}\n"
                        "assert os.environ['KUBECONFIG'] == os.devnull\n"
                        "assert '--keep-local' in sys.argv\n")
        for name, body, code, status in [
            ("absent", "", 2, "ERROR"),
            ("invalid", "Path(sys.argv[-1]).write_text('invalid json')", 2, "ERROR"),
            ("saved", "Path(sys.argv[-1]).write_text('{\"results\": []}')", 0, "REPORTED"),
        ]:
            with self.subTest(name=name):
                self.executable("kubescape", check_target + body)
                out = self.root / name
                result = self.scan("k8s", "--output", out)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                row = json.loads((out / "summary.json").read_text())["scans"][0]
                self.assertEqual(row["status"], status)


if __name__ == "__main__":
    unittest.main(verbosity=2)
