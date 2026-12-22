"""Check attribution of client observations against unchanged, recorded Retain markers."""
from datetime import datetime, timedelta
import hashlib
import json
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import Path as ZipPath, ZipFile

HERE = Path(__file__).resolve().parent
PROGRAM = HERE / "measure-application-availability.py"
BODY = "sha256:" + hashlib.sha256(b"application ready\n").hexdigest()
URL = "https://app.fixture.test/ready"


class ApplicationAvailability(unittest.TestCase):
    """Exercise the availability evaluator using synthetic request rows.

    HTTP response content, latency and transport failures are checked separately so a
    missing observation cannot count as a successful application response.
    """
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        with ZipFile(HERE / "testdata/retain-sessions-2026-11-27.zip") as z:
            root = next(n.rsplit("/", 1)[0] for n in sorted(z.namelist()) if n.endswith("/restart-stdout.json"))
            for name in ("audit.jsonl", "retain-enrollment.json", "work.json", "restart-stdout.json", "restarted.jsonl", "processes.json"):
                (self.folder / name).write_bytes(z.read(root + "/" + name))
        reg = self.read("retain-enrollment.json")["registration"]
        event = next(e for e in self.lines("audit.jsonl") if e["verb"] == "delete")
        self.begin = datetime.fromisoformat(event["requestReceivedTimestamp"])
        self.end = datetime.fromisoformat(self.read("restart-stdout.json")["received_at"])
        self.plan = dict(version=1, run_id="local-observer-17", plan_id=reg["PlanID"], uid=reg["Target"]["UID"],
                         planned_at=(self.begin - timedelta(seconds=2)).isoformat(), url=URL, expected_status=200,
                         body_sha256=BODY, requests_per_window=2, side_window_ms=1000, deadline_ms=50, clock_uncertainty_ms=0)
        self.rows = []
        for window, at in (("before", self.begin - timedelta(milliseconds=100)), ("during", self.begin),
                           ("after", self.end + timedelta(milliseconds=1))):
            for slot in (1, 2):
                start = at + timedelta(milliseconds=slot * 2)
                self.rows.append(dict(run_id=self.plan["run_id"], window=window, slot=slot, method="GET", url=URL,
                                      started_at=start.isoformat(), finished_at=(start+timedelta(milliseconds=1)).isoformat(),
                                      status=200, body_sha256=BODY))

    def read(self, name):
        return json.loads((self.folder / name).read_bytes())

    def lines(self, name):
        return [json.loads(s) for s in (self.folder / name).read_bytes().splitlines()]

    def save_rows(self, name, rows):
        (self.folder / name).write_text("".join(json.dumps(r) + "\n" for r in rows))

    def command(self):
        return subprocess.run([sys.executable, "-I", "-B", PROGRAM, self.folder], capture_output=True, text=True, timeout=10)

    def evaluate(self, code):
        (self.folder / "application-plan.json").write_text(json.dumps(self.plan))
        self.save_rows("application-requests.jsonl", self.rows)
        r = self.command()
        self.assertEqual(r.returncode, code, r.stderr or r.stdout)
        return json.loads(r.stdout)

    def invalid(self, reason):
        (self.folder / "application-plan.json").write_text(json.dumps(self.plan))
        self.save_rows("application-requests.jsonl", self.rows)
        r = self.command()
        self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)
        self.assertIn(reason, r.stderr)

    def test_all_requests(self):
        d = self.evaluate(0)
        self.assertEqual(d["result"], "all_expected_requests_succeeded")
        for window in d["windows"].values():
            self.assertEqual((window["succeeded"], window["expected"], window["success_fraction"]), (2, 2, 1))
            self.assertEqual(window["http_statuses"], {"200": 2})

    def test_http_body_latency_and_transport_failures(self):
        self.rows[0]["status"] = 503
        self.rows[1]["body_sha256"] = "sha256:" + "0"*64
        self.rows[2]["finished_at"] = (datetime.fromisoformat(self.rows[2]["started_at"]) + timedelta(milliseconds=51)).isoformat()
        for key in ("status", "body_sha256"):
            del self.rows[4][key]
        self.rows[4]["error"] = "timeout"
        d = self.evaluate(1)
        self.assertEqual(d["windows"]["before"]["failures"], {"http_status": 1, "body_mismatch": 1})
        self.assertEqual(d["windows"]["during"]["failures"], {"late_response": 1})
        self.assertEqual(d["windows"]["after"]["failures"], {"timeout": 1})

    def test_missing_does_not_hide_observed_failure(self):
        self.rows.pop()
        self.rows[-1]["status"] = 503
        d = self.evaluate(2)
        after = d["windows"]["after"]
        self.assertEqual((after["recorded"], after["failed"], after["missing"], after["success_fraction"]), (1, 1, 1, None))
        self.assertEqual(d["result"], "insufficient_data")

    def test_no_measurement_in_older_capture(self):
        r = self.command()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(json.loads(r.stdout)["result"], "not_measured")

    def test_control_requires_a_pair_before_creating_output(self):
        out = self.folder / "unexpected-run"
        r = subprocess.run([sys.executable, "-I", "-B", HERE / "check-lifecycle-finalizer.py",
                            "--case", "baseline", "--application-control", "healthy", "--output", out],
                           env={"PATH": ""}, capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("requires pair or failover", r.stderr)
        self.assertFalse(out.exists())

    def test_crossing_boundary_is_unattributed(self):
        self.rows[0]["finished_at"] = (self.begin + timedelta(milliseconds=1)).isoformat()
        self.assertEqual(self.evaluate(2)["windows"]["before"]["unattributed"], 1)

    def test_unknown_clock_offset(self):
        self.plan["clock_uncertainty_ms"] = None
        self.rows[2]["status"] = 503
        windows = self.evaluate(2)["windows"]
        self.assertTrue(all(w["unattributed"] == 2 for w in windows.values()))
        self.assertEqual(windows["during"]["unattributed_outcomes"], {"http_status": 1, "succeeded": 1})

    def test_clock_error_straddles_the_boundary(self):
        self.plan["clock_uncertainty_ms"] = 3
        self.assertEqual(self.evaluate(2)["windows"]["during"]["unattributed"], 1)

    def test_empty_client_journal(self):
        self.rows.clear()
        self.assertTrue(all(w["missing"] == 2 and w["success_fraction"] is None for w in self.evaluate(2)["windows"].values()))

    def test_duplicate_delete(self):
        events = self.lines("audit.jsonl")
        self.save_rows("audit.jsonl", [*events, next(e for e in events if e["verb"] == "delete")])
        self.invalid("one successful workload DELETE")

    def test_transport_error_with_http_response_is_invalid(self):
        self.rows[0]["error"] = "timeout"
        self.invalid("ambiguous")

    def test_timeout_observations_are_failures_even_without_http(self):
        for row in self.rows:
            del row["status"], row["body_sha256"]
            row["error"] = "transport_error"
        windows = self.evaluate(1)["windows"]
        self.assertTrue(all(w["success_fraction"] == 0 and w["failures"] == {"transport_error": 2} for w in windows.values()))

    def test_duplicate_slot(self):
        self.rows.append(self.rows[2])
        self.invalid("duplicate")

    def test_different_url(self):
        self.rows[1]["url"] = "https://another.fixture.test/ready"
        self.invalid("method or URL")

    def test_mixed_run(self):
        self.rows[0]["run_id"] = "another-run"
        self.invalid("run ID")

    def test_different_uid(self):
        self.plan["uid"] = "another-uid"
        self.invalid("registration")

    def test_modified_restart_observation(self):
        path = self.folder / "restarted.jsonl"
        path.write_bytes(b" " + path.read_bytes())
        self.invalid("stdout")

    def test_delete_without_preconditions_has_enrolled_response_uid(self):
        events = self.lines("audit.jsonl")
        del next(e for e in events if e["verb"] == "delete")["requestObject"]["preconditions"]
        self.save_rows("audit.jsonl", events)
        self.evaluate(0)

    def test_status_only_delete_requires_uid_precondition(self):
        events = self.lines("audit.jsonl")
        e = next(e for e in events if e["verb"] == "delete")
        e["responseObject"] = {"kind": "Status", "status": "Success"}
        self.save_rows("audit.jsonl", events)
        self.evaluate(0)
        del e["requestObject"]["preconditions"]
        self.save_rows("audit.jsonl", events)
        self.invalid("DELETE")

    def test_returned_process_still_running(self):
        procs = self.read("processes.json")
        returning = next(p for p in procs if p["phase"] == "restarted")
        returning["last_seen_running_at"] = returning.pop("stopped_at")
        (self.folder / "processes.json").write_text(json.dumps(procs))
        self.evaluate(0)
        returning["last_seen_running_at"] = returning["started_at"]
        (self.folder / "processes.json").write_text(json.dumps(procs))
        self.invalid("boundary times")

    def test_dry_run_is_not_a_marker(self):
        events = self.lines("audit.jsonl")
        next(e for e in events if e["verb"] == "delete")["requestURI"] += "?dryRun=All"
        self.save_rows("audit.jsonl", events)
        self.invalid("DELETE")

    def test_pid_in_two_pods_requires_matching_pod_uid(self):
        path = self.folder / "processes.json"
        procs = self.read(path.name)
        returning = next(p for p in procs if p["phase"] == "restarted")
        other = dict(returning, phase="another", pod_uid="pod-b")
        procs.append(other)
        path.write_text(json.dumps(procs))
        self.invalid("process matching the stdout PID")
        stamp_path = self.folder / "restart-stdout.json"
        returning["pod_uid"] = "pod-a"
        path.write_text(json.dumps(procs))
        stamp_path.write_text(json.dumps(dict(self.read(stamp_path.name), pod_uid="pod-a")))
        self.assertEqual(self.evaluate(0)["markers"]["restart_pod_uid"], "pod-a")

    def test_one_nanosecond_before_restart_is_not_after(self):
        stamp_path = self.folder / "restart-stdout.json"
        stamp = self.read(stamp_path.name)
        second = self.end.replace(microsecond=0)
        # Keep the observer receipt inside the actual process lifetime and preserve its recorded microsecond.
        prefix = second.strftime("%Y-%m-%dT%H:%M:%S.") + f"{self.end.microsecond:06}"
        stamp["received_at"] = prefix + "501Z"
        stamp_path.write_text(json.dumps(stamp))
        self.rows[4]["started_at"] = prefix + "500Z"
        self.rows[4]["finished_at"] = prefix + "502Z"
        self.assertEqual(self.evaluate(2)["windows"]["after"]["unattributed"], 1)


class PublishedApplicationAvailability(unittest.TestCase):
    """Replay the published local control cases with the availability evaluator.

    This checks the recorded observations under their original fixture conditions.
    """
    def test_four_local_controls(self):
        expected = {"pair-healthy": None, "failover-one-503": "http_status",
                    "pair-one-wrong-body": "body_mismatch", "failover-one-timeout": "timeout"}
        packet = HERE / "testdata/retain-application-2026-12-04.zip"
        self.assertEqual(hashlib.sha256(packet.read_bytes()).hexdigest(), "011a823d8153be345bc811abcac29b301e48e92ace290e06359d83f52716beff")
        observer = runpy.run_path(str(PROGRAM))
        with ZipFile(packet) as z:
            names = z.namelist()
            self.assertEqual(len(names), len(set(names)))
            sums = [hashlib.sha256(z.read(n)).hexdigest() + "  " + n for n in sorted(names) if n != "SHA256SUMS"]
            self.assertEqual(z.read("SHA256SUMS").decode().splitlines(), sums)
            runs = json.loads(z.read("sources.json"))["runs"]
            self.assertEqual(set(runs), set(expected))
            for name, reason in expected.items():
                with self.subTest(capture=name):
                    capture = ZipPath(z, "captures/" + name + "/")
                    result = observer["measure"](capture)
                    self.assertEqual((result["uid"], result["plan_id"]), (runs[name]["uid"], runs[name]["plan_id"]))
                    self.assertEqual([result["windows"][w]["succeeded"] for w in ("before", "during", "after")],
                                     [3, 2 if reason else 3, 3])
                    self.assertEqual(result["windows"]["during"]["failures"], {reason: 1} if reason else {})
                    observer["check_loopback_control"](capture, runs[name]["control"], result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
