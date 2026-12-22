#!/usr/bin/env python3
"""Measure completed application requests around a Retain restart from local client, API and stdout records."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit

WINDOWS = ("before", "during", "after")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
STAMP = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})")
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
NS_PER_MS = 1_000_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=fields)


def records(path):
    with path.open("rb") as stream:
        for line in stream:
            obj = json.loads(line, object_pairs_hook=fields)
            require(isinstance(obj, dict), f"expected an object in {path.name}")
            yield obj


def instant(text):
    """Keep all RFC3339 nanoseconds when comparing a request with a control-plane boundary."""
    match = STAMP.fullmatch(text)
    require(match, "expected RFC3339 time with UTC offset")
    seconds = (datetime.fromisoformat(match[1] + match[3]) - EPOCH) // timedelta(seconds=1)
    return seconds * 1_000_000_000 + int((match[2] or "").ljust(9, "0"))


def exactly_one(items, label):
    require(len(items) == 1, f"expected one {label}, found {len(items)}")
    return items[0]


def committed_delete(events, reg):
    """Select a completed DELETE whose accepted precondition or returned object identifies the enrolled UID."""
    t = reg["Target"]
    path = f'/apis/{reg["APIGroup"]}/v1alpha1/namespaces/{t["Namespace"]}/secureworkloads/{t["Name"]}'
    matches = []
    for e in events:
        if e.get("verb") != "delete" or e.get("stage") != "ResponseComplete":
            continue
        uri = urlsplit(e["requestURI"])
        options = e.get("requestObject") or {}
        if (uri.path != path or "dryRun" in parse_qs(uri.query, keep_blank_values=True) or options.get("dryRun")
                or e["responseStatus"]["code"] not in (200, 202)):
            continue
        ref = e["objectRef"]
        response_object = e.get("responseObject") or {}
        obj = response_object.get("metadata", {})
        requested = (options.get("preconditions") or {}).get("uid")
        if t["UID"] not in (requested, obj.get("uid")):
            continue
        returned_object = ((obj.get("uid"), obj.get("namespace"), obj.get("name")) ==
                           (t["UID"], t["Namespace"], t["Name"]) and obj.get("deletionTimestamp"))
        returned_status = (requested == t["UID"] and response_object.get("kind") == "Status"
                           and response_object.get("status") == "Success"
                           and (response_object.get("details") or {}).get("uid", t["UID"]) == t["UID"])
        require(e["apiVersion"] == "audit.k8s.io/v1" and e["kind"] == "Event" and e["auditID"]
                and (ref["apiGroup"], ref["apiVersion"], ref["resource"], ref["namespace"], ref["name"]) ==
                (reg["APIGroup"], "v1alpha1", "secureworkloads", t["Namespace"], t["Name"]) and not ref.get("subresource")
                and requested in (None, t["UID"]) and (returned_object or returned_status),
                "DELETE response does not identify the enrolled workload")
        matches.append(e)
    return exactly_one(matches, "successful workload DELETE")


def process_end(process):
    """Bound stdout attribution by a recorded exit or a later observation of the same running process."""
    stopped, alive = process.get("stopped_at"), process.get("last_seen_running_at")
    require(stopped or alive, "returning process lacks a recorded exit or live observation")
    end = instant(stopped or alive)
    if alive:
        require(instant(process["started_at"]) <= instant(alive) <= end, "inconsistent live process observation")
    return end


def boundaries(folder, plan):
    """Bind the API request and the returning process's first stdout line to one registration and operation."""
    reg = read(folder / "retain-enrollment.json")["registration"]
    work = read(folder / "work.json")
    op = work["Operation"]
    require(all(isinstance(s, str) and s for s in (reg["StoreID"], reg["PlanID"], reg["APIGroup"], reg["Target"]["UID"],
                                                   op["OperationID"]))
            and reg["Target"] == op["Target"] and reg["StoreID"] == work["StoreID"]
            and plan["uid"] == reg["Target"]["UID"] and plan["plan_id"] == reg["PlanID"] == op["PlanID"],
            "application plan and workload registration differ")
    delete = committed_delete(records(folder / "audit.jsonl"), reg)
    processes = read(folder / "processes.json")
    proc = exactly_one([p for p in processes if p["phase"] == "restarted"], "returning process")
    stamp = read(folder / "restart-stdout.json")
    with (folder / "restarted.jsonl").open("rb") as f:
        line = f.readline()
    require(line.endswith(b"\n") and "sha256:" + hashlib.sha256(line).hexdigest() == stamp["line_sha256"],
            "returning stdout line or digest differs")
    reply = json.loads(line, object_pairs_hook=fields)
    require((reply["Action"], reply["Phase"], reply["PlanID"], reply["OperationID"]) ==
            ("released", "released", op["PlanID"], op["OperationID"]), "returning stdout decision differs")
    stamps = [instant(s) for s in (delete["requestReceivedTimestamp"], delete["stageTimestamp"], proc["started_at"],
                                   stamp["received_at"])]
    stamps.append(process_end(proc))
    require(type(stamp["pid"]) is int and stamp["pid"] > 0 and stamp["pid"] == proc["pid"]
            and stamps == sorted(stamps) and stamps[0] < stamps[3], "returning process or boundary times differ")
    pod = stamp.get("pod_uid")
    require(pod == proc.get("pod_uid") and (pod is None or isinstance(pod, str) and pod), "returning Pod UID differs")
    owners = [p for p in processes if p["pid"] == stamp["pid"] and (pod is None or p.get("pod_uid") == pod)
              and instant(p["started_at"]) <= stamps[3] <= process_end(p)]
    exactly_one(owners, "process matching the stdout PID and time")
    return dict(delete_received=delete["requestReceivedTimestamp"], delete_audit_id=delete["auditID"],
                restart_receipt_received=stamp["received_at"], stdout_line_sha256=stamp["line_sha256"],
                restart_pid=stamp["pid"], restart_pod_uid=pod, operation_id=op["OperationID"])


def window_ranges(plan, marks):
    url = urlsplit(plan["url"])
    require(type(plan["version"]) is int and plan["version"] == 1 and isinstance(plan["run_id"], str) and plan["run_id"]
            and url.scheme in ("http", "https") and url.hostname and url.username is None and not url.fragment
            and type(plan["expected_status"]) is int and 200 <= plan["expected_status"] < 300
            and DIGEST.fullmatch(plan["body_sha256"]), "invalid application request contract")
    for key in ("requests_per_window", "side_window_ms", "deadline_ms"):
        require(type(plan[key]) is int and plan[key] > 0, f"invalid {key}")
    skew = plan["clock_uncertainty_ms"]
    require(skew is None or (type(skew) is int and skew >= 0), "invalid clock uncertainty")
    begin, end = (instant(marks[k]) for k in ("delete_received", "restart_receipt_received"))
    require(instant(plan["planned_at"]) < begin, "request plan must predate the DELETE")
    side = plan["side_window_ms"] * NS_PER_MS
    return {"before": (begin-side, begin), "during": (begin, end), "after": (end, end+side)}


def response(row, plan, duration):
    """Use the client's actual HTTP or transport outcome, including the declared response deadline."""
    if "error" in row:
        require("status" not in row and "body_sha256" not in row and row["error"] in ("timeout", "transport_error"),
                "ambiguous or unknown transport outcome")
        return row["error"]
    require(type(row["status"]) is int and 100 <= row["status"] <= 599 and DIGEST.fullmatch(row["body_sha256"]),
            "invalid HTTP evidence")
    if row["status"] != plan["expected_status"]:
        return "http_status"
    if row["body_sha256"] != plan["body_sha256"]:
        return "body_mismatch"
    if duration > plan["deadline_ms"] * NS_PER_MS:
        return "late_response"
    return "succeeded"


def measure(folder):
    """Account for every planned slot. Incomplete timing or missing receipts keep its fraction unknown."""
    planned, journal = folder / "application-plan.json", folder / "application-requests.jsonl"
    if folder.is_dir() and not planned.exists() and not journal.exists():
        return {"result": "not_measured"}
    plan = read(planned)
    marks = boundaries(folder, plan)
    bounds = window_ranges(plan, marks)
    expected, skew = plan["requests_per_window"], plan["clock_uncertainty_ms"]
    counts = {name: Counter() for name in WINDOWS}
    unassigned = {name: Counter() for name in WINDOWS}
    http_statuses = {name: Counter() for name in WINDOWS}
    planned_at = instant(plan["planned_at"])
    seen = set()
    for row in records(journal) if journal.exists() else ():
        name, slot = row["window"], row["slot"]
        require(row["run_id"] == plan["run_id"], "request run ID differs")
        require(row["method"] == "GET" and row["url"] == plan["url"], "request method or URL differs")
        require(name in bounds and type(slot) is int and 1 <= slot <= expected, "unplanned request slot")
        require((name, slot) not in seen, "duplicate request slot")
        seen.add((name, slot))
        start, finish = instant(row["started_at"]), instant(row["finished_at"])
        require(planned_at <= start <= finish, "request times precede plan or run backwards")
        outcome = response(row, plan, finish-start)
        low, high = bounds[name]
        if skew is None or start < low + skew*NS_PER_MS or finish >= high - skew*NS_PER_MS:
            unassigned[name][outcome] += 1
            outcome = "unattributed"
        elif "status" in row:
            http_statuses[name][row["status"]] += 1
        counts[name][outcome] += 1
    windows = {}
    for name, count in counts.items():
        recorded = sum(count.values())
        ok, unknown = count.pop("succeeded", 0), count.pop("unattributed", 0)
        missing = expected - recorded
        windows[name] = dict(expected=expected, recorded=recorded, succeeded=ok, failed=sum(count.values()),
                             failures=dict(count), http_statuses=dict(http_statuses[name]), missing=missing,
                             unattributed=unknown, unattributed_outcomes=dict(unassigned[name]),
                             success_fraction=None if missing or unknown else ok / expected)
    result = "all_expected_requests_succeeded"
    if any(w["failed"] for w in windows.values()):
        result = "observed_request_failures"
    if any(w["missing"] or w["unattributed"] for w in windows.values()):
        result = "insufficient_data"
    return dict(result=result, run_id=plan["run_id"], plan_id=plan["plan_id"], uid=plan["uid"], url=plan["url"],
                markers=marks, windows=windows)


def check_loopback_control(folder, control, report):
    """Compare the owned HTTP fixture's independent handler log with the client and its prescribed control."""
    reasons = {"healthy": None, "one-503": "http_status", "one-timeout": "timeout", "one-wrong-body": "body_mismatch"}
    reason = reasons[control]
    require(report["result"] == ("observed_request_failures" if reason else "all_expected_requests_succeeded"),
            "unexpected HTTP control outcome")
    served = read(folder / "application-server.json")
    by_id = {row["request_id"]: row for row in served}
    expected_body = read(folder / "application-plan.json")["body_sha256"]
    require(len(by_id) == len(served) == 9 and all(w["expected"] == w["recorded"] == 3 for w in report["windows"].values()),
            "missing or duplicate HTTP control request")
    for row in records(folder / "application-requests.jsonl"):
        key = f'{row["run_id"]}/{row["window"]}/{row["slot"]}'
        peer = by_id[key]
        require(peer["method"] == row["method"] == "GET" and peer["path"] == urlsplit(row["url"]).path == "/ready",
                "HTTP control method or path differs")
        controlled = row["window"] == "during" and row["slot"] == 2
        if controlled and control == "one-timeout":
            require(peer.get("observation") == "request_cancelled" and "status" not in peer and row.get("error") == "timeout",
                    "HTTP client deadline or server cancellation missing")
        else:
            status = 503 if controlled and control == "one-503" else 200
            require(peer["status"] == row["status"] == status and peer["body_sha256"] == row["body_sha256"],
                    "HTTP client and server control responses differ")
            if status == 200:
                require((row["body_sha256"] != expected_body) == (controlled and control == "one-wrong-body"),
                        "HTTP control body mismatch in the wrong slot")
    for name, window in report["windows"].items():
        require(window["failures"] == ({reason: 1} if reason and name == "during" else {}),
                "unexpected HTTP control failure")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    try:
        outcome = measure(parser.parse_args().capture)
    except (KeyError, TypeError, ValueError, OSError, OverflowError, AttributeError) as error:
        parser.exit(2, f"invalid application evidence: {error}\n")
    print(json.dumps(outcome, indent=2))
    sys.exit({"all_expected_requests_succeeded": 0, "observed_request_failures": 1}.get(outcome["result"], 2))
