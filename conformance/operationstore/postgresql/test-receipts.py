"""Controls for the native PostgreSQL receipt and test2json agreement check."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest


api = runpy.run_path(str(Path(__file__).with_name("check-receipts.py")))
PACKAGE = "pipeline-tool/conformance/initialpg"


def event(action, name=None):
    item = {"Action": action, "Package": PACKAGE}
    if name:
        item["Test"] = name
    return item


class NativeReceiptTest(unittest.TestCase):
    """Check the validator against native Go test events and process exit metadata.

    Missing package completions, duplicated or unrelated results, and an unsuccessful
    exit must prevent a module receipt from passing.
    """
    def setUp(self):
        self.events = [event("start"), event("run", "TestOne"), event("output", "TestOne"),
                       event("pass", "TestOne"), event("pass")]
        self.test = {"exit_code": 0, "pass": ["TestOne"], "fail": [], "skip": []}

    def check(self, events):
        return api["event_error"](self.test, events, PACKAGE)

    def test_complete_success(self):
        self.assertIsNone(self.check(self.events))

    def test_nonzero_missing_or_boolean_exit(self):
        for code in (1, None, False):
            with self.subTest(code=code):
                self.test["exit_code"] = code
                self.assertIsNotNone(self.check(self.events))

    def test_package_boundaries(self):
        for events in (self.events[1:], self.events[:-1], self.events + [event("output")],
                       [*self.events[:2], event("start"), *self.events[2:]]):
            with self.subTest(actions=[e["Action"] for e in events]):
                self.assertIsNotNone(self.check(events))

    def test_repeated_wrong_package_or_unstarted_test(self):
        for replacement in (event("run", "TestOne"), {**event("output"), "Package": "foreign"},
                            event("pass", "TestOther"), event("unknown")):
            with self.subTest(replacement=replacement):
                self.assertIsNotNone(self.check([*self.events[:2], replacement, *self.events[2:]]))

    def test_failed_skipped_or_duplicate_named_pass(self):
        for action in ("fail", "skip", "build-fail", "pass"):
            with self.subTest(action=action):
                self.assertIsNotNone(self.check([*self.events[:-1], event(action, "TestOne"), event("pass")]))

    def test_reported_inventory_and_stream_must_agree(self):
        for changes in ({"pass": []}, {"pass": ["TestOther"]}, {"pass": ["TestOne", "TestOne"]},
                        {"fail": ["TestOne"]}, {"skip": ["TestOne"]}):
            with self.subTest(changes=changes):
                original = self.test
                self.test = {**original, **changes}
                self.assertIsNotNone(self.check(self.events))
                self.test = original

    def test_matching_inventories_still_require_the_modules_real_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "initialpg"
            path.mkdir()
            receipt = {"accepted": True, "cleanup": True, "variant": "baseline", "sources_unchanged": True,
                       "test": {**self.test, "command": ["docker", "exec", "-e", "APRIME_INITIAL_TOKEN"]}}
            (path / "run.json").write_text(json.dumps(receipt))
            (path / "tests.jsonl").write_text("".join(json.dumps(e) + "\n" for e in self.events))
            (path / "tests-stderr.txt").touch()
            self.assertEqual(api["check_module"](path, "APRIME_INITIAL_TOKEN"),
                             "native baseline inventory or required observation differs")


if __name__ == "__main__":
    unittest.main()
