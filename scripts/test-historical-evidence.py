#!/usr/bin/env python3
"""Exercise the historical verifier's integrity and narrowly scoped policy.

Tests use temporary trees and archived auditor bytes, never change old packets,
and do not treat missing local notes as proof of their historical preservation.
"""
import ast
import copy
import hashlib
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
    """Test the narrow transformation permitted when reproducing historical evidence.

    Changes beyond the documented guard or to the original auditor are rejected by the
    policy check.
    """
    def source(self, name):
        path = history.packet(name).as_posix()
        read = history.archive["git_bytes"]
        return (read("show", history.REVISION + ":" + path + "/audit.py"),
                json.loads(read("show", history.REVISION + ":" + path + "/packaging.json")))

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
                self.assertEqual({hashlib.sha256(value.value.encode()).hexdigest()
                                  for value in guard.test.comparators[0].elts}, set(history.LOCAL_CLAIM_PINS))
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
    """Test historical packet identity against the revision-pinned tree.

    An unrelated working-tree edit is distinguishable from a missing packet or altered
    original bytes.
    """
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="aprime-history-integrity-")
        self.addCleanup(self.temporary.cleanup)
        self.current = Path(self.temporary.name)
        self.packet = "sample-evidence"
        self.original = history.archive["Entry"](self.packet, "tree", "a" * 40)
        self.accepted = {self.packet: self.original}
        self.archived = dict(self.accepted)

    def test_equal_tree_and_unrelated_runtime_change(self):
        (self.current / "README.md").write_text("updated runtime documentation\n")
        self.assertEqual(history.check_packets(self.accepted, self.archived, self.current), 1)

    def test_changed_packet_tree_is_rejected(self):
        self.archived[self.packet] = self.original._replace(oid="b" * 40)
        with self.assertRaisesRegex(RuntimeError, "packet tree changed or missing"):
            history.check_packets(self.accepted, self.archived, self.current)

    def test_missing_packet_tree_is_rejected(self):
        del self.archived[self.packet]
        with self.assertRaisesRegex(RuntimeError, "packet tree changed or missing"):
            history.check_packets(self.accepted, self.archived, self.current)

    def test_duplicate_current_packet_is_rejected(self):
        path = self.current / "handoff" / self.packet
        path.mkdir(parents=True)
        with self.assertRaisesRegex(RuntimeError, "packet reintroduced"):
            history.check_packets(self.accepted, self.archived, self.current)

    def test_dangling_current_packet_symlink_is_rejected(self):
        path = self.current / "handoff" / self.packet
        path.parent.mkdir()
        path.symlink_to(self.current / "missing")
        with self.assertRaisesRegex(RuntimeError, "packet reintroduced"):
            history.check_packets(self.accepted, self.archived, self.current)

    def test_new_packet_is_not_an_extension_of_historical_inventory(self):
        (self.current / "handoff" / "new-slice-evidence").mkdir(parents=True)
        self.assertEqual(history.check_packets(self.accepted, self.archived, self.current), 1)


if __name__ == "__main__":
    unittest.main()
