#!/usr/bin/env python3
"""Check the distinction between declared exposure, advisory records and affected versions."""

import json
from pathlib import Path
import runpy
import tempfile
import unittest


review = runpy.run_path(str(Path(__file__).with_name("review_posture.py")))


class ReviewReportTests(unittest.TestCase):
    """Exercise the review summary using controlled scanner reports, manifest
    declarations and known-exploited-vulnerability data.

    Cases check that a declared endpoint or unmatched advisory cannot become an observed
    exposure in the output.
    """
    def test_go_only_counts_version_matched_findings(self):
        osv = {"osv": {"id": "GO-test", "aliases": ["CVE-test"]}}
        headers = [{"config": {"scan_level": "symbol"}}, {"SBOM": {"modules": [{"path": "example"}]}}]
        def read(events):
            return review["go_findings"]("\n".join(map(json.dumps, events)))
        self.assertEqual(read(headers + [osv]), [])
        for key, expected in (("package", "imported"), ("function", "called")):
            base = {"module": "example", "version": "v1.0.0"}
            def finding(frame):
                return {"finding": {"osv": "GO-test", "fixed_version": "v1.1.0", "trace": [frame]}}
            result = read(headers + [osv, finding(dict(base, **{key: "SomeName"})), finding(base)])
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["level"], expected)
            self.assertEqual(result[0]["aliases"], ["CVE-test"])
        with self.assertRaises(ValueError):
            read([osv])

    def test_rust_incomplete_report(self):
        with self.assertRaises(ValueError):
            review["rust_findings"]({"vulnerabilities": {"found": False, "count": 1, "list": []}})

    def test_assets_are_declarations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            k8s = root / "k8s"
            k8s.mkdir()
            objects = [{"kind": "Service", "metadata": {"name": "one"}, "spec": {"ports": [{"port": 8080}]}},
                       {"kind": "Service", "spec": {"type": "NodePort", "ports": [{"port": 80, "nodePort": 30080}]}},
                       {"kind": "Ingress", "spec": {"rules": [{"host": "fixture.example"}]}},
                       {"kind": "Deployment", "spec": {"template": {"spec": {"hostNetwork": True}}}},
                       {"kind": "Secret", "data": {"password": "confidential-fixture"}}]
            (k8s / "input.json").write_text(json.dumps({"kind": "List", "items": objects}))
            inventory = review["manifests"](root)
            self.assertEqual(inventory["external_reachability"], "unmeasured")
            rows = inventory["declarations"]
            self.assertEqual([r["kind"] for r in rows], ["Service", "Service", "Ingress", "Deployment"])
            self.assertEqual(rows[0]["type"], "ClusterIP")
            self.assertEqual(rows[1]["ports"][0]["nodePort"], 30080)
            self.assertNotIn("confidential-fixture", json.dumps(inventory))
            changes = review["exposure_changes"](rows, [])
            self.assertCountEqual([r["kind"] for r in changes["added"]], ["Deployment", "Ingress", "Service"])
            self.assertEqual(review["exposure_changes"](rows, changes["added"]), {"added": [], "removed": []})

    def test_delivery_host_bindings_and_socket_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            delivery = root / "scripts/docker-delivery"
            delivery.mkdir(parents=True)
            (delivery / "compose.yaml").write_text("services: {worker: {network_mode: host}, other: {}}")
            (delivery / "feed.socket").write_text("[Unit]\nDescription=test\n[Socket]\nListenStream=old\n"
                                                 "ListenStream=\nListenStream=192.0.2.44:443\n")
            current = review["delivery_declarations"](root)
            self.assertEqual([d["kind"] for d in current], ["ComposeService", "SystemdSocket"])
            self.assertEqual(current[1]["listeners"], {"ListenStream": ["192.0.2.44:443"]})
            (delivery / "feed.socket").write_text("[Socket]\nListenStream=192.0.2.45:443\n")
            drift = review["exposure_changes"](review["delivery_declarations"](root), current)
            self.assertEqual([r["kind"] for r in drift["added"]], ["SystemdSocket"])
            self.assertEqual([r["kind"] for r in drift["removed"]], ["SystemdSocket"])

    def test_priority_and_incomplete_checks(self):
        def row(level):
            return {"id": "fixture", "aliases": ["CVE-fixture"], "level": level}
        report = {"checked_at": "2026-01-01", "checks": [], "errors": {}, "kev": {"version": "test"},
                  "findings": [row("called"), row("module")], "exposure_changes": {"added": [], "removed": []}}
        self.assertEqual(review["summarize"](report, {"CVE-fixture"})[0], 1)
        self.assertEqual([f["priority"] for f in report["findings"]], ["urgent", "verify-reachability"])
        report["errors"]["Rust"] = "report unavailable"
        self.assertEqual(review["summarize"](report, set())[0], 2)
        report.update(findings=[], errors={})
        self.assertEqual(review["summarize"](report, set())[0], 0)
        report["exposure_changes"]["added"] = [{"kind": "Ingress"}]
        self.assertEqual(review["summarize"](report, set())[0], 1)

    def test_kev_catalog_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kev.json"
            path.write_text(json.dumps({"catalogVersion": "one", "dateReleased": "today", "count": 2,
                                        "vulnerabilities": [{"cveID": "A"}, {"cveID": "A"}]}))
            with self.assertRaises(ValueError):
                review["load_kev"](path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
