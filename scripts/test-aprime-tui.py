#!/usr/bin/env python3
"""Exercise the NeGNU SHUE viewer entry points with producer-shaped input and a POSIX terminal."""

import json
import os
from pathlib import Path
import runpy
import select
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
VIEWER = [sys.executable, "-I", "-B", str(ROOT / "scripts/negnu.py")]
STANDALONE = ROOT / "aprime-tui-cicada/aprime_tui.py"
SAMPLE = ROOT / "aprime-tui-cicada/transport.jsonl"
HISTORICAL = {"AsOf": "2026-10-08T15:00:00.123456789+03:00", "ValidUntil": "2026-10-08T12:01:00Z",
              "EvidenceReceivedAt": "2026-10-08T11:59:58Z", "CurrentTrust": False, "CISuccess": True,
              "Verdict": "succeeded", "ObservedState": "fields_match", "ImageID": "sha256:" + "b" * 64}
TARGET = {"ClusterIdentity": "test-cluster", "Namespace": "observed", "Name": "web", "UID": "fixture", "Generation": 3}
TRANSPORT = {"case": "reader_expired", "client": "A-prime", "server": "rust", "stage": "no_connection",
             "pass": True, "result": "pass", "tcp_accepted": 0, "socks_connect": 0, "client_exit": 2,
             "gets": 0, "http_bytes": 0, "client_trace": {"phase": "open_refused", "socks_dials": 0,
             "direct_dials": 0, "dns_start": 0, "checked_at": "2026-01-15T09:00:00Z"},
             "reader_certificate": {"not_before": "2025-01-01T00:00:00Z", "not_after": "2026-01-01T00:00:00Z",
                                    "credential_digest": "sha256:" + "a" * 64}}
RETAIN = {"Action": "released", "Phase": "released", "PlanID": "plan-001", "OperationID": "operation-002"}


def stream(*rows):
    data = "".join(json.dumps(row) + "\n" for row in rows)
    return subprocess.run([*VIEWER, "--input", "-"], input=data, capture_output=True, text=True, timeout=8)


class ViewerTests(unittest.TestCase):
    """Exercise the standalone viewer with sample and measured inputs.

    Cases check separation of client, proxy and server observations, historical versus
    current labels, input rejection and rendering at supported terminal sizes.
    """
    def assert_read(self, proc):
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertNotIn("\x1b", proc.stdout)
        return proc.stdout

    def test_demo_and_standalone_entry_match(self):
        with tempfile.TemporaryDirectory() as cwd:
            def demo(command):
                return self.assert_read(subprocess.run([*command, "--plain", "--theme", "paper"], cwd=cwd,
                                                       capture_output=True, text=True, timeout=8))
            output = demo(VIEWER)
            for entry in (STANDALONE, ROOT / "scripts/aprime_tui.py", ROOT / "scripts/firefly.py"):
                self.assertEqual(output, demo([sys.executable, "-I", "-B", str(entry)]))
                help_text = subprocess.run([sys.executable, "-I", "-B", str(entry), "--help"], cwd=cwd,
                                           capture_output=True, text=True, timeout=8)
                self.assertIn(entry.name, self.assert_read(help_text).splitlines()[0])
        self.assertIn("ДЕМО", output)
        self.assertEqual(output.count("\n#"), 6)

    def test_localized_name_in_help_output_and_errors(self):
        for locale, name in (("ru_RU.UTF-8", "NeGNU SHUE"), ("en_US.UTF-8", "NeGNU SHUE"), ("zh_CN.UTF-8", "NeGNU SHUE")):
            with self.subTest(locale=locale):
                env = {**os.environ, "LC_ALL": locale}
                help_text = subprocess.run([*VIEWER, "--help"], env=env, capture_output=True, text=True, timeout=8)
                self.assertIn(name + " · ", self.assert_read(help_text))
                self.assertIn("negnu.py", help_text.stdout)
                invalid = subprocess.run([*VIEWER, "--plain", "--input", "-"], input="{}", env=env,
                                         capture_output=True, text=True, timeout=8)
                self.assertEqual(invalid.stdout.splitlines()[0], name + " · ПОТОК")
                self.assertEqual(invalid.returncode, 2)
                self.assertTrue(invalid.stderr.startswith(name + " · "), invalid.stderr)

    def test_title_fits_terminal_columns(self):
        for env, name, columns in (({"LC_ALL": "ru", "LC_MESSAGES": "en"}, "NeGNU SHUE", 10),
                                   ({"LC_MESSAGES": "en_GB", "LANG": "zh_CN"}, "NeGNU SHUE", 10),
                                   ({"LANG": "zh-Hans"}, "NeGNU SHUE", 10), ({"LANG": "C"}, "NeGNU SHUE", 10)):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                viewer = runpy.run_path(str(STANDALONE))
                session = viewer["Session"]("demo")
                for width in (24, 35, 110):
                    screen = viewer["frame"](session, width, 25)
                    row = screen.rows[0 if width == 24 else 1]
                    self.assertEqual(len(row), width)
                    self.assertIn(name, "".join(ch for ch, _ in row))
                    if width >= 35:
                        self.assertEqual(sum(role == "brand" for _, role in row), columns + 2)
                        self.assertIn("● ДЕМО", "".join(ch for ch, _ in row))
                for cells, expected in ((1, "…"), (2, "… "), (3, "示…"), (4, "示例")):
                    grid = viewer["Screen"](cells, 1)
                    grid.put(0, 0, "示例")
                    self.assertEqual("".join(ch for ch, _ in grid.rows[0]), expected)

    def test_bundled_legacy_file(self):
        output = self.assert_read(subprocess.run([*VIEWER, "--input", str(SAMPLE)], capture_output=True,
                                                 text=True, timeout=8))
        self.assertEqual(output.count("\n#"), 4)
        self.assertRegex(output, r"GET +1\n")
        self.assertRegex(output, r"GET +0\n")
        self.assertNotIn("CONNECT", output)
        self.assertNotIn("Dial SOCKS", output)

    def test_measured_client_proxy_and_server(self):
        output = self.assert_read(stream(TRANSPORT))
        for label in ("GET", "Байты HTTP", "TCP принят", "CONNECT", "Dial SOCKS", "Прямой Dial", "DNSStart"):
            self.assertRegex(output, label + r" +0\n")
        self.assertIn("open_refused", output)
        self.assertIn(TRANSPORT["client"], output)
        self.assertIn("2026-01-01 00:00:00 UTC", output)
        self.assertIn(TRANSPORT["reader_certificate"]["credential_digest"], output)
        curl = dict(TRANSPORT, client="curl", case="other_key", stage="tls_closed", tcp_accepted=1, socks_connect=1,
                    client_exit=90, client_trace=None)
        output = self.assert_read(stream(curl))
        self.assertRegex(output, r"CONNECT +1\n")
        self.assertRegex(output, r"GET +0\n")
        self.assertNotIn("Прямой Dial", output)

    def test_failure_reports_preserve_absent_counts_and_exit(self):
        launch = dict(TRANSPORT, stage="launch_error", result="launch_error", client_exit=None,
                      client_trace=None, observer_error="test client missing", **{"pass": False})
        output = self.assert_read(stream(launch))
        self.assertRegex(output, r"Код клиента +нет данных")
        self.assertIn("Расхождение", output)
        self.assertIn("test client missing", output)
        timeout = dict(launch, stage="timeout", result="timeout", http_bytes=None, gets=None, client_exit=-9)
        output = self.assert_read(stream(timeout))
        self.assertRegex(output, r"GET +нет данных")
        self.assertRegex(output, r"Байты HTTP +нет данных")
        self.assertRegex(output, r"Код клиента +-9")

    def test_trust_modes_and_utc(self):
        registered = {"Outcome": HISTORICAL, "Target": TARGET, "StoredAt": HISTORICAL["AsOf"]}
        checkpoint = {"Outcome": dict(HISTORICAL, CurrentTrust=True), "Checkpoint": {"CheckedAt": HISTORICAL["AsOf"]}}
        for row, label in ((HISTORICAL, "Проверка архива"), (registered, "Зарегистрированный отчёт"),
                           (checkpoint, "Оценка доверия")):
            with self.subTest(label=label):
                output = self.assert_read(stream(row))
                self.assertIn(label, output)
                self.assertRegex(output, r"CISuccess +true")
                self.assertRegex(output, r"CurrentTrust +" + ("true" if row is checkpoint else "false"))
                self.assertIn("2026-10-08 12:00:00.123456789 UTC", output)
                self.assertIn(HISTORICAL["ImageID"], output)
                self.assertEqual("Checkpoint" in output, row is checkpoint)
                self.assertEqual("test-cluster" in output, row is registered)
        with tempfile.TemporaryDirectory() as cwd:
            report = Path(cwd) / "report.json"
            report.write_text(json.dumps(registered, indent=2), encoding="utf-8")
            self.assertIn("Сохранено", self.assert_read(subprocess.run([*VIEWER, "--input", str(report)],
                                              cwd=cwd, capture_output=True, text=True, timeout=8)))

    def test_retain_decision(self):
        output = self.assert_read(stream(RETAIN))
        for label, value in (("Действие", "released"), ("Фаза", "released"), ("План", "plan-001"), ("Операция", "operation-002")):
            self.assertRegex(output, label + " +" + value)
        self.assertNotIn("CurrentTrust", output)

    def test_invalid_shapes_and_types(self):
        current = dict(HISTORICAL, CurrentTrust=True)
        for row in (current, {"Outcome": HISTORICAL}, {"Outcome": HISTORICAL, "Target": TARGET},
                    {"Outcome": current, "Target": TARGET, "StoredAt": HISTORICAL["AsOf"]},
                    {"Outcome": current, "Checkpoint": {}, "Target": TARGET},
                    {"Outcome": HISTORICAL, "Checkpoint": {"CheckedAt": HISTORICAL["AsOf"]}},
                    dict(TRANSPORT, gets=True), dict(TRANSPORT, tcp_accepted=-1), dict(RETAIN, OperationID="")):
            with self.subTest(row=row):
                result = stream(row)
                self.assertEqual(result.returncode, 2)
                self.assertIn("строка 1", result.stderr)

    def test_untrusted_text_and_stream_error(self):
        output = self.assert_read(stream(dict(RETAIN, PlanID="plan\x1b[2J\n\u202eend")))
        self.assertIn("plan?[2J??end", output)
        proc = stream(RETAIN, {"unsupported": True})
        self.assertEqual(proc.returncode, 2)
        self.assertIn("operation-002", proc.stdout)
        self.assertIn("строка 2", proc.stderr)

    def test_file_and_stdin_frame_unicode_journal_by_lf(self):
        first = dict(RETAIN, PlanID="before\u2028middle\u2029after\u0085end")
        with tempfile.TemporaryDirectory() as cwd:
            file = Path(cwd) / "journal.jsonl"
            for newline in (b"\n", b"\r\n"):
                with self.subTest(newline=newline):
                    journal = newline.join(json.dumps(row, ensure_ascii=False).encode("utf-8")
                                           for row in (first, RETAIN)) + newline
                    file.write_bytes(journal)
                    def read(source, data=None):
                        return subprocess.run([*VIEWER, "--plain", "--input", source], input=data,
                                              capture_output=True, timeout=8)
                    from_file, from_stdin = read(str(file)), read("-", journal)
                    for result in (from_file, from_stdin):
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stdout.count(b"operation-002"), 2)
                    self.assertEqual(from_file.stdout.partition(b"\n")[2], from_stdin.stdout.partition(b"\n")[2])
                    file.write_bytes(journal + b"{")
                    invalid = read(str(file))
                    self.assertEqual(invalid.returncode, 2)
                    self.assertIn("строка 3", invalid.stderr.decode())

    @unittest.skipUnless(os.name == "posix", "требуется POSIX PTY")
    def test_terminal_stream_navigation_and_restoration(self):
        import fcntl
        import pty
        import termios

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 28, 110, 0, 0))
        saved = termios.tcgetattr(slave)

        def controlling_terminal():
            os.setsid()
            fcntl.ioctl(1, termios.TIOCSCTTY, 0)

        def until(marker):
            data = bytearray()
            deadline = time.monotonic() + 6
            while marker not in data:
                wait = deadline - time.monotonic()
                self.assertTrue(wait > 0 and select.select([master], [], [], wait)[0], repr(data[-240:]))
                data.extend(os.read(master, 65536))
            return data

        with subprocess.Popen([*VIEWER, "--input", "-", "--no-motion"], stdin=subprocess.PIPE, stdout=slave,
                              stderr=slave, env={**os.environ, "TERM": "xterm-256color"},
                              preexec_fn=controlling_terminal) as child:
            try:
                child.stdin.write((json.dumps(HISTORICAL) + "\n" + json.dumps(RETAIN) + "\n").encode())
                child.stdin.close()
                until("Поток закрыт".encode())
                os.write(master, b"3")
                until("Проверка архива".encode())
                os.write(master, b"4")
                until(b"plan-001")
                os.write(master, b"t")
                until("Синяя сталь".encode())
                os.write(master, b"q")
                until(b"\x1b[?1049l")
                self.assertEqual(child.wait(timeout=5), 0)
            finally:
                if child.poll() is None:
                    child.kill()
        self.assertEqual(termios.tcgetattr(slave), saved)


if __name__ == "__main__":
    unittest.main(verbosity=2)
