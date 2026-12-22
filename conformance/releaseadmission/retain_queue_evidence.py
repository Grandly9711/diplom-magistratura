"""Verify a public Retain queue packet and compute means from native sums and counts."""
import argparse
from collections import Counter
from datetime import datetime
import json
from math import isfinite
from pathlib import Path
import re
import runpy
from zipfile import BadZipFile, ZipFile

sessions = runpy.run_path(str(Path(__file__).with_name("retain_sessions.py")))
retry_versions = runpy.run_path(str(Path(__file__).with_name("retain_retry.py")))["versions"]
LOGINS = {"release": "fixture_retain", "release-b": "fixture_retain_slow"}
QUEUE = "workqueue_queue_duration_seconds"
WORK = "workqueue_work_duration_seconds"
RECONCILE = "controller_runtime_reconcile_time_seconds"
FOREIGN = "fixture.example.test/independent"
require = sessions["require"]
# A worker can skip a phase already observed by its peer. Its own stdout
# still follows the lifecycle of one UID and one operation.
PHASE_ACTIONS = {
    "pinning": (0, {"add"}),
    "pinned": (1, {"pinned"}),
    "blocked": (2, {"hold"}),
    "releasing": (3, {"remove", "confirm", "hold"}),
    "released": (4, {"released", "hold"}),
}


def execute_event(line):
    """Recognize only completed executions of the parameterized Retain call from an enrolled worker."""
    fields = line.split("|", 6)
    if len(fields) != 7:
        return None
    prefix, stamp, session, number, login, app, message = fields
    if (prefix != "retain-queue" or login not in LOGINS.values() or app != sessions["APP"]
            or not message.startswith("LOG:  ")):
        return None
    match = sessions["EXECUTE"].fullmatch(message.removeprefix("LOG:  "))
    if not match:
        return None
    require(re.fullmatch(r"\d+\.\d{3}", stamp) and re.fullmatch(r"[a-f0-9]+\.[a-f0-9]+", session)
            and number.isdecimal(), "invalid source identity on PostgreSQL execution")
    return session, int(number), login, int(stamp.replace(".", "")), float(match[1])


def verify_object(name, obj, updates, cluster):
    reg = obj["registration"]
    before, after = obj["before"], obj["after"]
    active, held, final = (obj[k]["metadata"] for k in ("active", "before_delete", "final"))
    uid, plan, operation = reg["Target"]["UID"], reg["PlanID"], obj["operation"]
    require(active["uid"] == held["uid"] == final["uid"] == uid
            and active["name"] == held["name"] == final["name"] == reg["Target"]["Name"] == name
            and reg["Target"]["ClusterIdentity"] == cluster
            and active["namespace"] == held["namespace"] == final["namespace"] == reg["Target"]["Namespace"] == "test-ns", "object identity changed")
    require(active["finalizers"] == final["finalizers"] == [FOREIGN] and not active.get("deletionTimestamp")
            and sorted(held["finalizers"]) == sorted([FOREIGN, "aprime.pipeline-tool.dev/lifecycle"]) and not held.get("deletionTimestamp")
            and final.get("deletionTimestamp"), "independent finalizer or deletion evidence missing")
    require(obj["active"]["spec"] == obj["before_delete"]["spec"] == obj["final"]["spec"]
            and active["generation"] == held["generation"] == reg["Target"]["Generation"] == 1
            and len(updates) == len(set(updates)) == 8 and all(updates)
            and held["resourceVersion"] == updates[-1]
            and final["annotations"]["fixture.example.test/round"] == "7", "bounded API updates missing")
    for row in (before, after):
        require((row["uid"], row["plan"], row["operation"], row["login"]) == (uid, plan, operation, LOGINS[name]),
                "primary registration differs from observed object")
    require((before["phase"], before["state"], before["closures"], before["receipts"]) == ("pinning", "active", 0, 0)
            and (after["phase"], after["state"], after["closures"], after["receipts"]) == ("released", "cancelled", 1, 1),
            "expected a single durable closure and receipt")
    return uid, plan, operation


def verify_decisions(decisions, plan, operation):
    """Check one process's stdout in order against the pin and release barriers of the queue experiment."""
    pinned = released = False
    previous = -1
    retry_floor = 0
    for row in decisions:
        require((row["PlanID"], row["OperationID"]) == (plan, operation), "misdirected watch")
        phase, action = row["Phase"], row["Action"]
        rank, allowed = PHASE_ACTIONS.get(phase, (-1, ()))
        if action == "retry":
            require(not released, "decision after terminal release")
            observed, current = retry_versions(row)
            require(rank >= max(previous, 0) and observed >= retry_floor,
                    "retry did not follow a fresh lifecycle read")
            retry_floor = current
            continue
        require(action in allowed, "invalid decision phase for action")
        require(not released or action == "released", "decision after terminal release")
        if phase in ("releasing", "released"):
            require(pinned, "release decision before pin")
        require(rank >= previous, "decision phase went backwards")
        pinned = pinned or action == "pinned"
        released = action == "released"
        previous = rank
    require(released, "incomplete watch: terminal release missing")


def summarize(packet):
    """Reject incomplete or inconsistent source observations before reporting a weighted per-observation mean."""
    count, objects, workers = packet["objects_requested"], packet["objects"], packet["workers"]
    names = list(LOGINS)[:count]
    require(packet["version"] == 1 and count in (1, 2) and set(objects) == set(packet["updates"]) == set(names)
            and packet["versions"]["network"] == "none", "unexpected fixture shape")
    targets = [verify_object(n, objects[n], packet["updates"][n], packet["target"]["cluster"]) for n in names]
    require(all(len(set(values)) == count for values in zip(*targets))
            and len({o["db_credential"] for o in objects.values()}) == count, "UID, plan, operation or role credential reused")
    expected = {f"{n}-{i}": n for n in names for i in (1, 2)}
    require(len(workers) == len(expected) and {w["phase"] for w in workers} == set(expected)
            and len({w["api_credential"] for w in workers}) == len(workers)
            and len({w["pid"] for w in workers}) == len(workers), "expected a distinct watch and API identity per replica")
    before, after = (packet["primary"][k] for k in ("before", "after"))
    start, stop = (datetime.fromisoformat(s["at"]) for s in (before, after))
    require(before["primary"] == after["primary"] and before["reset"] == after["reset"] and stop > start,
            "primary, statistics reset or time window changed")
    require(start < min(datetime.fromisoformat(w["started_at"]) for w in workers)
            and max(datetime.fromisoformat(w["started_at"]) for w in workers) < min(datetime.fromisoformat(w["stopped_at"]) for w in workers)
            and max(datetime.fromisoformat(w["stopped_at"]) for w in workers) < stop, "workers did not overlap on the primary")
    events = [execute_event(line) for line in packet["primary"]["executions"]]
    require(all(events) and len({e[:2] for e in events}) == len(events), "unrecognized or duplicated execution record")
    require(all(int(start.timestamp()*1000) <= e[3] <= int(stop.timestamp()*1000) for e in events), "SQL outside sample window")
    sql_calls = Counter(e[2] for e in events)
    calls = after["calls"] - before["calls"]
    total_ms = after["total_ms"] - before["total_ms"]
    require(calls == len(events) and calls > 0 and isfinite(total_ms) and total_ms > 0
            and set(sql_calls) == {LOGINS[n] for n in names}, "execution log and primary function counter differ")
    observations = Counter()
    seconds = Counter()
    decisions_by_login = Counter()
    reconcile_by_login = Counter()
    for w in workers:
        name = expected[w["phase"]]
        login, obj = LOGINS[name], objects[name]
        require(not w["killed"] and w["sql_login"] == login and w["db_credential"] == obj["db_credential"],
                "unexpected process or database identity")
        decisions = w["decisions"]
        verify_decisions(decisions, obj["registration"]["PlanID"], obj["operation"])
        decisions_by_login[login] += len(decisions)
        require(set(w["metrics"]) == {QUEUE, WORK, RECONCILE}, "missing native controller histogram")
        for key, h in w["metrics"].items():
            require(type(h["count"]) is int and h["count"] > 0 and isfinite(h["sum_seconds"]) and h["sum_seconds"] >= 0,
                    "empty or invalid native histogram")
            observations[key] += h["count"]
            seconds[key] += h["sum_seconds"]
        reconcile_by_login[login] += w["metrics"][RECONCILE]["count"]
        require(len(decisions) <= w["metrics"][RECONCILE]["count"], "more decisions than reconciles")
        require(w["metrics"][QUEUE]["count"] == w["metrics"][WORK]["count"] == w["metrics"][RECONCILE]["count"],
                "queue pickup, completion and reconcile counts differ")
    require(all(decisions_by_login[u] <= sql_calls[u] <= reconcile_by_login[u] for u in sql_calls),
            "executions outside worker reconcile bounds")
    return dict(objects=count, workers=len(workers), api_updates=sum(map(len, packet["updates"].values())),
                closures=sum(o["after"]["closures"] for o in objects.values()), receipts=sum(o["after"]["receipts"] for o in objects.values()),
                foreign_finalizers=count, stdout_decisions=sum(decisions_by_login.values()), executions_by_login=dict(sql_calls),
                queue_samples=observations[QUEUE], queue_mean_ms=1000*seconds[QUEUE]/observations[QUEUE],
                work_samples=observations[WORK], work_mean_ms=1000*seconds[WORK]/observations[WORK],
                reconcile_samples=observations[RECONCILE], reconcile_mean_ms=1000*seconds[RECONCILE]/observations[RECONCILE],
                sql_calls=calls, sql_function_mean_ms=total_ms/calls,
                sql_execute_mean_ms=sum(e[4] for e in events)/calls)


def read_runs(path):
    """Read the four published JSON samples or one new fixture output without extracting files."""
    if path.suffix != ".zip":
        return {path.name: json.loads(path.read_bytes())}
    labels = [f"{shape}-{repeat}.json" for shape in ("one", "two") for repeat in ("a", "b")]
    with ZipFile(path) as archive:
        require(sorted(archive.namelist()) == sorted(labels), "expected two repeats of both workloads")
        runs = {name: json.loads(archive.read(name)) for name in labels}
    for name, packet in runs.items():
        require(packet["objects_requested"] == (1 if name.startswith("one-") else 2), "mislabeled workload")
    require(len({p["primary"]["before"]["primary"] for p in runs.values()}) == len(runs), "expected independent primaries")
    return runs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    try:
        rows = {label: summarize(run) for label, run in read_runs(args.evidence).items()}
    except (OSError, BadZipFile, KeyError, TypeError, ValueError) as err:
        parser.exit(2, f"Incomplete Retain observations: {err}\n")
    print(json.dumps(rows, indent=2))
