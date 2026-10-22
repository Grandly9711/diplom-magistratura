#!/usr/bin/env python3
"""Exercise the historical verifier's integrity and narrowly scoped policy.

Tests use temporary trees and archived auditor bytes, never change old packets,
and do not treat missing local notes as proof of their historical preservation.
"""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SOURCE = Path(__file__).with_name("check-historical-evidence.py")
spec = importlib.util.spec_from_file_location("historical_evidence", SOURCE)
history = importlib.util.module_from_spec(spec)
spec.loader.exec_module(history)


class ScopePolicyTests(unittest.TestCase):
    def source(self, name):
        directory = history.ROOT / history.packet(name)
        return (directory / "audit.py").read_bytes(), json.loads((directory / "packaging.json").read_text())

    def test_only_one_guard_is_added_and_all_original_code_survives(self):
        for name in history.ADJUSTED:
            with self.subTest(packet=name):
                source, manifest = self.source(name)
                original = ast.parse(source)
                adjusted = history.scoped_auditor(source, name, manifest)
                expression = ast.dump(ast.parse(history.ADJUSTED[name][1], mode="eval").body)
                loops = [node for node in ast.walk(adjusted) if isinstance(node, ast.For) and ast.dump(node.iter) == expression]
                self.assertEqual(len(loops), 1)
                guard = loops[0].body.pop(0)
                self.assertIsInstance(guard, ast.If)
                self.assertIsInstance(guard.body[0], ast.Continue)
                self.assertEqual({value.value for value in guard.test.comparators[0].elts}, set(history.LOCAL_CLAIMS))
                self.assertEqual(ast.dump(original), ast.dump(adjusted))

    def test_changed_auditor_cannot_receive_an_exclusion(self):
        for name in history.ADJUSTED:
            with self.subTest(packet=name):
                source, manifest = self.source(name)
                with self.assertRaisesRegex(RuntimeError, "source pin changed"):
                    history.scoped_auditor(source + b"\n# changed policy\n", name, manifest)

    def test_changed_local_digest_or_missing_declaration_is_rejected(self):
        for name in ["WRITE-CONTEXT", "INITIAL-ATTEMPT"]:
            source, manifest = self.source(name)
            for mutation in ["digest", "path"]:
                with self.subTest(packet=name, mutation=mutation):
                    changed = copy.deepcopy(manifest)
                    if mutation == "digest":
                        changed["current_files"]["qodana.yaml"] = "0" * 64
                    else:
                        del changed["current_files"]["qodana.yaml"]
                    with self.assertRaisesRegex(RuntimeError, "path/digest changed"):
                        history.scoped_auditor(source, name, changed)

    def test_unknown_packet_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "unknown historical packet"):
            history.packet("unreviewed")


class PacketIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="aprime-history-integrity-")
        self.addCleanup(self.temporary.cleanup)
        self.accepted = Path(self.temporary.name) / "accepted"
        self.current = Path(self.temporary.name) / "current"
        for root in [self.accepted, self.current]:
            data = root / "handoff/sample-evidence/data.json"
            data.parent.mkdir(parents=True)
            data.write_text('{"accepted":true}\n')

    def test_equal_packet_and_unrelated_runtime_change(self):
        (self.current / "README.md").write_text("updated runtime documentation\n")
        source = self.current / "internal/new-scenario/service.go"
        source.parent.mkdir(parents=True)
        source.write_text("package scenario\n")
        self.assertEqual(history.check_packets(self.accepted, self.current), 1)

    def test_changed_receipt_is_rejected(self):
        (self.current / "handoff/sample-evidence/data.json").write_text('{"accepted":false}\n')
        with self.assertRaisesRegex(RuntimeError, "packet bytes changed"):
            history.check_packets(self.accepted, self.current)

    def test_missing_or_extra_packet_file_is_rejected(self):
        data = self.current / "handoff/sample-evidence/data.json"
        data.rename(data.with_name("extra.json"))
        with self.assertRaisesRegex(RuntimeError, "packet inventory changed"):
            history.check_packets(self.accepted, self.current)

    def test_symlink_is_rejected_even_with_identical_bytes(self):
        data = self.current / "handoff/sample-evidence/data.json"
        data.unlink()
        data.symlink_to(self.accepted / "handoff/sample-evidence/data.json")
        with self.assertRaisesRegex(RuntimeError, "symlink in evidence"):
            history.check_packets(self.accepted, self.current)

    def test_new_packet_is_not_an_extension_of_historical_inventory(self):
        new = self.current / "handoff/new-slice-evidence/result.json"
        new.parent.mkdir()
        new.write_text("{}\n")
        self.assertEqual(history.check_packets(self.accepted, self.current), 1)


if __name__ == "__main__":
    unittest.main()
