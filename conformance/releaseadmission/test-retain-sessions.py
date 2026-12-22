"""Exercise PostgreSQL session accounting with native-shaped log events and known cardinality."""
from pathlib import Path
import runpy
import tempfile
import unittest
from collections import Counter


sampler = runpy.run_path(str(Path(__file__).with_name("retain_sessions.py")))
APP = "aprime-secureworkload-retain/v1"
PLAN = "00000000-0000-0000-0000-000000000001"
QUERY = "SELECT pipeline_api.manage_secureworkload_finalizer($1::uuid,$2::uuid,$3::text,$4::jsonb,$5::jsonb)"


def boundary(edge):
    at = "100.000" if edge == "begin" else "102.000"
    return f"retain-sample|{at}|64.fe|3|postgres|retain-window/{PLAN}|LOG:  Retain window {edge}"


def session(sid, executions):
    messages = [
        'connection authenticated: identity="CN=fixture_retain" method=cert (pg_hba.conf:2)',
        f"connection authorized: user=fixture_retain database=postgres application_name={APP} SSL enabled (protocol=TLSv1.3, cipher=TLS_AES_256_GCM_SHA384, bits=256)",
        "connection ready: setup total=6.250 ms, fork=0.600 ms, authentication=0.125 ms",
    ]
    for duration in executions:
        messages.extend([f"duration: 0.050 ms  parse <unnamed>: {QUERY}", f"duration: 0.010 ms  bind <unnamed>: {QUERY}",
                         f"duration: {duration} ms  execute <unnamed>: {QUERY}"])
    messages.append("disconnection: session time: 0:00:00.025 user=fixture_retain database=postgres host=127.0.0.1 port=45678")
    return [f"retain-sample|101.001|{sid}|{i}|fixture_retain|{APP if i > 2 else '[unknown]'}|LOG:  {msg}"
            for i, msg in enumerate(messages, 1)]


class SessionMeasurement(unittest.TestCase):
    """Check attribution of SQL sessions and measured successes to their respective
    denominators.

    Sufficient process output alone cannot fill a missing database session in the
    report.
    """
    def measure(self, rows, decisions=1, plan=PLAN, calls=1, **after_fields):
        with tempfile.TemporaryDirectory() as scratch:
            file = Path(scratch) / "postgres-sessions.log"
            file.write_text("\n".join([boundary("begin"), *rows, boundary("end")]) + "\n")
            before = dict(plan_id=plan, primary="123", stats_reset=None, db_at="1970-01-01T00:01:39+00:00", calls=13)
            after = dict(before, db_at="1970-01-01T00:01:43+00:00", calls=13 + calls) | after_fields
            return sampler["measure"](file, plan, decisions, {"before": before, "after": after})

    def test_sessions_and_executions_have_different_denominators(self):
        a, b = session("64.a", ["1.800", "4.750"]), session("64.b", ["2.005"])
        metrics = self.measure(a[:3] + b + a[3:], decisions=3, calls=3)
        self.assertEqual((metrics["authenticated_sessions"], metrics["completed_executions"]), (2, 3))
        self.assertEqual(metrics["executions_per_session"], [1, 2])
        self.assertEqual((metrics["window_ms"], metrics["sessions_per_second_in_window"]), (2000, 1))
        self.assertEqual(metrics["backend_setup_us"], dict(count=2, p50=6250, p95=6250, p99=6250))
        self.assertEqual(metrics["statement_execute_us"], dict(count=3, p50=2005, p95=4750, p99=4750))

    def test_missing_whole_session_even_with_sufficient_stdout(self):
        with self.assertRaisesRegex(ValueError, "independent PostgreSQL function counter"):
            self.measure(session("64.a", ["1.000"]), decisions=1, calls=2)

    def test_counter_identity_epoch_and_time(self):
        rows = session("64.a", ["1.000"])
        for mismatch in ({"plan_id": "other"}, {"primary": "456"}, {"stats_reset": "1970-01-01T00:01:41Z"},
                         {"db_at": "1970-01-01T00:01:41Z"}, {"db_at": "1970-01-01T00:01:44"}):
            with self.subTest(mismatch=mismatch), self.assertRaises(ValueError):
                self.measure(rows, **mismatch)

    def test_incomplete_duplicate_or_foreign_session(self):
        rows = session("64.a", ["1.000"])
        for bad in (rows[:-1], rows[:4] + rows[5:], rows[:4] + rows[3:], [rows[0].replace("method=cert", "method=trust"), *rows[1:]],
                    [r.replace("TLSv1.3", "TLSv1.2") for r in rows], [r.replace("manage_secureworkload_finalizer", "other") for r in rows]):
            with self.subTest(rows=bad), self.assertRaises(ValueError):
                self.measure(bad)

    def test_incomplete_coverage_and_wrong_window(self):
        rows = session("64.a", ["1.000"])
        with self.assertRaisesRegex(ValueError, "fewer PostgreSQL executions"):
            self.measure(rows, decisions=2)
        with self.assertRaisesRegex(ValueError, "this plan"):
            self.measure(rows, plan="00000000-0000-0000-0000-000000000002")
        with self.assertRaisesRegex(ValueError, "time"):
            self.measure([r.replace("101.001", "103.001") for r in rows])

    def test_saved_pair_and_failover_captures(self):
        here = Path(__file__).resolve().parent
        timing = runpy.run_path(str(here / "measure-retain-times.py"))
        rows = timing["report"]([here / "testdata/retain-sessions-2026-11-27.zip"])["runs"]
        self.assertEqual(Counter(row["case"] for row in rows), {"pair": 2, "failover": 2})
        for row in rows:
            session = row["postgres_sessions"]
            self.assertEqual(session["executions_per_session"], [1] * session["authenticated_sessions"])
            self.assertEqual(session["completed_executions"], session["function_calls_delta"])
            self.assertEqual((row["closure_rows"], row["retain_receipts"], row["foreign_finalizer"]),
                             (1, 1, "fixture.example.test/independent"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
