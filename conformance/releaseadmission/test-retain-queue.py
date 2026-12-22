"""Check the shared-primary measurements and refusal of incomplete observations."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
measure = runpy.run_path(str(HERE / "retain_queue_evidence.py"))


class QueueMeasurements(unittest.TestCase):
    """Exercise the Retain queue measurement reader on published observations and
    incomplete event streams.

    Missing histograms or missing or duplicate SQL executions must remain visible to the
    evaluator.
    """
    @classmethod
    def setUpClass(cls):
        cls.runs = measure["read_runs"](HERE / "testdata/retain-queues-2026-11-27.zip")

    def test_published_observations(self):
        for name, run in self.runs.items():
            with self.subTest(name=name):
                row = measure["summarize"](run)
                self.assertEqual(row["closures"], row["objects"])
                self.assertEqual(row["api_updates"], 8 * row["objects"])
                self.assertEqual(row["sql_calls"], sum(row["executions_by_login"].values()))

    def test_missing_wait_histogram(self):
        run = deepcopy(self.runs["two-a.json"])
        del run["workers"][0]["metrics"][measure["QUEUE"]]
        with self.assertRaisesRegex(ValueError, "missing native controller histogram"):
            measure["summarize"](run)

    def test_whole_sql_execution_missing_or_duplicated(self):
        for duplicate in (False, True):
            with self.subTest(duplicate=duplicate):
                run = deepcopy(self.runs["two-a.json"])
                events = run["primary"]["executions"]
                if duplicate:
                    events[-1] = events[0]
                else:
                    events.pop()
                with self.assertRaisesRegex(ValueError, "duplicated execution|function counter differ"):
                    measure["summarize"](run)

    def test_missing_queue_pickup(self):
        run = deepcopy(self.runs["one-a.json"])
        run["workers"][0]["metrics"][measure["QUEUE"]]["count"] -= 1
        with self.assertRaisesRegex(ValueError, "pickup, completion and reconcile counts differ"):
            measure["summarize"](run)

    def test_other_objects_decision(self):
        run = deepcopy(self.runs["two-a.json"])
        run["workers"][0]["decisions"][0]["PlanID"] = run["objects"]["release-b"]["registration"]["PlanID"]
        with self.assertRaisesRegex(ValueError, "misdirected watch"):
            measure["summarize"](run)

    def test_release_requires_prior_pin(self):
        run = deepcopy(self.runs["one-a.json"])
        decisions = run["workers"][0]["decisions"]
        decisions.insert(0, decisions.pop())
        with self.assertRaisesRegex(ValueError, "before pin"):
            measure["summarize"](run)

    def test_decision_after_terminal_release(self):
        run = deepcopy(self.runs["one-a.json"])
        decisions = run["workers"][0]["decisions"]
        decisions[-2], decisions[-1] = decisions[-1], decisions[-2]
        with self.assertRaisesRegex(ValueError, "after terminal release"):
            measure["summarize"](run)

    def test_decision_phase_matches_action(self):
        for action in ("pinned", "released"):
            with self.subTest(action=action):
                run = deepcopy(self.runs["one-a.json"])
                decision = next(d for d in run["workers"][0]["decisions"] if d["Action"] == action)
                decision["Phase"] = "pinning"
                with self.assertRaisesRegex(ValueError, "decision phase"):
                    measure["summarize"](run)

    def test_regression_during_release(self):
        run = deepcopy(self.runs["one-a.json"])
        decisions = run["workers"][1]["decisions"]
        remove = next(i for i, row in enumerate(decisions) if row["Action"] == "remove")
        decisions[remove-1], decisions[remove] = decisions[remove], decisions[remove-1]
        with self.assertRaisesRegex(ValueError, "phase went backwards"):
            measure["summarize"](run)

    def test_repeated_release_confirmation(self):
        run = deepcopy(self.runs["one-a.json"])
        decisions = run["workers"][0]["decisions"]
        decisions[-2] = decisions[-1].copy()
        self.assertEqual(measure["summarize"](run)["closures"], 1)

    def test_lost_foreign_finalizer(self):
        run = deepcopy(self.runs["two-b.json"])
        run["objects"]["release-b"]["final"]["metadata"]["finalizers"] = []
        with self.assertRaisesRegex(ValueError, "independent finalizer"):
            measure["summarize"](run)


if __name__ == "__main__":
    unittest.main(verbosity=2)
