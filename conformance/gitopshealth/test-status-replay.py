#!/usr/bin/env python3
"""Exercise the offline verifier with independently specified API and CLI observations."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECK = Path(__file__).with_name("check-status-replay.py")
GROUP = "aprime.example.test"
WRITER = "aprime-publish-one"
TARGET = dict(ClusterIdentity="cluster-A", Namespace="test-ns", Name="release", UID="uid-A", Generation=1)
DIGEST = "sha256:" + "8" * 64
AS_OF = "2026-11-01T10:00:00.123456789Z"
STORED = "2026-11-01T09:00:00Z"
IDS = {"operationID": "operation-A", "effectID": "effect-A", "attemptID": "attempt-A"}
OLD, NEW = "rv:before", "rv:after"


def event(verb, audit_id):
    ref = {"apiGroup": GROUP, "apiVersion": "v1alpha1", "resource": "secureworkloads",
           "namespace": "test-ns", "name": "release"}
    uri = f"/apis/{GROUP}/v1alpha1/namespaces/test-ns/secureworkloads/release"
    if verb == "update":
        uri += "/status?fieldManager=aprime-status"
        ref.update(uid=TARGET["UID"], resourceVersion=OLD, subresource="status")
    return {"apiVersion": "audit.k8s.io/v1", "kind": "Event", "stage": "ResponseComplete",
            "level": "Metadata", "auditID": audit_id, "user": {"username": WRITER},
            "userAgent": "aprime-secureworkload-status/v1", "verb": verb, "requestURI": uri,
            "objectRef": ref, "responseStatus": {"code": 200}}


class StatusReplayTest(unittest.TestCase):
    """Exercise the status replay checker with synthetic API audit and object history.

    Cases cover ordered confirmation, the prewrite resource version and attribution of
    dry-run or additional writes.
    """
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.save("verified.json", {"Target": TARGET, "StoredAt": STORED,
                  "Outcome": {"CISuccess": True, "CurrentTrust": False, "EnvelopeDigest": DIGEST,
                              "AsOf": AS_OF, "Identity": IDS}})
        obj = {"apiVersion": GROUP + "/v1alpha1", "kind": "SecureWorkload", "spec": {"revision": "one"},
               "metadata": {"uid": TARGET["UID"], "name": "release", "namespace": "test-ns",
                            "generation": 1, "resourceVersion": OLD}}
        self.save("before.json", obj)
        obj["metadata"]["resourceVersion"] = NEW
        obj["status"] = {**IDS, "observedGeneration": 1, "attestation": {"digest": DIGEST},
                         "conditions": [{"type": "Verified", "status": "True", "reason": "OutcomeVerifiedAsOf",
                                         "observedGeneration": 1, "lastTransitionTime": STORED,
                                         "message": f"Signed Pod outcome verified as of {AS_OF} (historical assessment)."}]}
        for phase, action in (("first", "updated"), ("replay", "unchanged")):
            self.save(f"after-{phase}.json", obj)
            self.save(f"{phase}.stdout.json", {"Action": action, "Target": TARGET, "ResourceVersion": NEW,
                                               "AsOf": AS_OF, "AttestationDigest": DIGEST})
            (self.root / f"{phase}.exit").write_text("0\n")
        self.first = [event("get", "first-read"), event("update", "first-write")]
        self.replay = [event("get", "second-read")]
        self.audit("first", self.first)
        self.audit("replay", self.replay)

    def save(self, name, obj):
        (self.root / name).write_text(json.dumps(obj))

    def audit(self, phase, events):
        (self.root / f"{phase}.audit.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))

    def check(self, code=0, reason=""):
        p = subprocess.run([sys.executable, "-I", "-B", str(CHECK), str(self.root),
                            "--verified", str(self.root / "verified.json"), "--writer", WRITER, "--api-group", GROUP],
                           capture_output=True, text=True, check=False)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        result = json.loads(p.stdout)
        self.assertEqual(result["result"], ("consistent", "mismatch", "insufficient_evidence")[code])
        self.assertIn(reason, result.get("reason", ""))
        return result

    def test_sequential_confirmation(self):
        # Other identities may appear in a full operator audit.
        admin = dict(self.first[0], user={"username": "observer"}, verb="list")
        self.audit("first", [admin, *self.first])
        phases = self.check()["phases"]
        self.assertEqual([phases[p]["successfulStatusUpdates"] for p in ("first", "replay")], [1, 0])
        self.assertEqual(phases["replay"]["resourceVersion"], NEW)

    def test_update_is_bound_to_prewrite_object(self):
        for key, wrong in (("uid", "another-object"), ("resourceVersion", NEW)):
            with self.subTest(key=key):
                first = copy.deepcopy(self.first)
                first[1]["objectRef"][key] = wrong
                self.audit("first", first)
                self.check(1, "objectRef." + key)
                del first[1]["objectRef"][key]
                self.audit("first", first)
                self.check(2, "lacks objectRef." + key)

    def test_dry_run_and_extra_work_are_visible(self):
        first = copy.deepcopy(self.first)
        first[1]["requestURI"] += "&dryRun=All"
        self.audit("first", first)
        self.check(1, "URI")
        self.audit("first", self.first)
        self.audit("replay", [*self.replay, event("update", "second-write")])
        self.check(1, "unexpected update")

    def test_distinct_authentication_and_request_ids(self):
        self.audit("replay", [dict(self.replay[0], auditID="first-read")])
        self.check(1, "repeated auditID")
        self.audit("replay", [dict(self.replay[0], user={"username": "other"}, impersonatedUser={"username": WRITER})])
        self.check(1, "impersonated")

    def test_changes_to_receipt_or_saved_object(self):
        cases = [("first.stdout.json", ("AsOf",), AS_OF.replace("789", "788"), "receipt"),
                 ("replay.stdout.json", ("Action",), "updated", "receipt"),
                 ("after-replay.json", ("metadata", "uid"), "recreated", "identity"),
                 ("after-replay.json", ("metadata", "generation"), True, "generation"),
                 ("after-replay.json", ("metadata", "resourceVersion"), "third", "resourceVersion"),
                 ("after-first.json", ("status", "attemptID"), "other-attempt", "status"),
                 ("after-first.json", ("spec", "revision"), "two", "spec"),
                 ("verified.json", ("Outcome", "CurrentTrust"), True, "historical")]
        for name, keys, value, reason in cases:
            with self.subTest(name=name, keys=keys):
                original = (self.root / name).read_text()
                obj = json.loads(original)
                parent = obj
                for key in keys[:-1]:
                    parent = parent[key]
                parent[keys[-1]] = value
                self.save(name, obj)
                self.check(1, reason)
                (self.root / name).write_text(original)

    def test_fractional_spec_change(self):
        for name in ("before", "after-first", "after-replay"):
            path = self.root / (name + ".json")
            digits = "12345678901234567890" if name == "before" else "12345678901234567891"
            path.write_text(path.read_text().replace('"one"', "0." + digits))
        self.check(1, "spec changed")

    def test_exit_and_incomplete_capture(self):
        (self.root / "first.exit").write_text("1")
        self.check(1, "exit")
        (self.root / "first.exit").write_text("0")
        path = self.root / "replay.audit.jsonl"
        path.write_bytes(path.read_bytes().rstrip(b"\n"))
        self.check(2, "unfinished")
        self.audit("replay", [])
        self.check(2, "observed")
        (self.root / "after-first.json").unlink()
        self.check(2, "after-first.json")

    def test_duplicate_fields(self):
        path = self.root / "verified.json"
        path.write_text('{"Target": null,' + path.read_text()[1:])
        self.check(1, "duplicate JSON field")


if __name__ == "__main__":
    unittest.main()
