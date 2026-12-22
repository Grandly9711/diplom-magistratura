#!/usr/bin/env python3
"""Measure local Retain recovery from verified pair/failover captures or a ZIP of captures/<run>/ directories."""
import argparse
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import runpy
import sys
import zipfile

evidence = runpy.run_path(str(Path(__file__).with_name("check-lifecycle-evidence.py")))
read, lines, timestamp = (evidence[name] for name in ("read", "lines", "time"))


def elapsed_us(start, end):
    """Subtract the two recorded timestamps at their common microsecond resolution."""
    interval = timestamp(end) - timestamp(start)
    if interval < timedelta(0):
        raise ValueError("end precedes start in the recorded timestamps")
    return interval // timedelta(microseconds=1)


def measure(folder):
    """Use API audit and primary rows for one verified plan. Attribute returning reads to its process lifetime and certificate."""
    mode = read(folder / "versions.json")["mode"]
    if mode not in evidence["PAIR"]:
        raise ValueError("expected a pair or failover capture")
    result = evidence["verify"](folder)
    audit = lines(folder / "audit.jsonl")
    operation = read(folder / "work.json")["Operation"]
    sessions = evidence["process_events"](folder, mode, audit, operation)
    processes = {p["phase"]: p for p in read(folder / "processes.json")}
    primary = {s["stage"]: s for s in lines(folder / "primary.jsonl")}
    final = read(folder / "final.json")
    delete, = (e for e in audit if e["verb"] == "delete")

    restarted = processes["restarted"]
    restored_sample = primary["recovered"]["db_at"]
    reads = [e for e in sessions["restarted"][0] if e["verb"] == "get" and evidence["code"](e) == 200
             and e["responseObject"] == final]
    if not reads:
        raise ValueError("returning process did not read the final object")
    for event in reads:
        elapsed_us(event["requestReceivedTimestamp"], event["stageTimestamp"])
    first = min(reads, key=lambda e: timestamp(e["stageTimestamp"]))
    if timestamp(first["stageTimestamp"]) > min(timestamp(restored_sample), timestamp(restarted["stopped_at"])):
        raise ValueError("no completed returning GET by the recovery sample within the process lifetime")

    at = {"delete_received": delete["requestReceivedTimestamp"],
          "closure_recorded": primary["closed"]["closure"]["requested_at"],
          "released_recorded": primary["closed"]["released_at"],
          "restart_started": restarted["started_at"], "returning_get_completed": first["stageTimestamp"],
          "recovered_sample": restored_sample}
    durations = {"delete_to_closure": elapsed_us(at["delete_received"], at["closure_recorded"]),
                 "delete_to_released": elapsed_us(at["delete_received"], at["released_recorded"]),
                 "restart_to_get": elapsed_us(at["restart_started"], at["returning_get_completed"]),
                 "restart_to_sample": elapsed_us(at["restart_started"], restored_sample)}
    if mode == "failover":
        at["first_stopped"] = processes["first"]["stopped_at"]
        durations["stop_to_closure"] = elapsed_us(at["first_stopped"], at["closure_recorded"])
    if "restart_stdout" in result:
        at["restart_receipt_received"] = result["restart_stdout"]["received_at"]
        durations["restart_to_receipt"] = elapsed_us(at["restart_started"], at["restart_receipt_received"])
        durations["receipt_to_sample"] = elapsed_us(at["restart_receipt_received"], restored_sample)
    row = {"case": mode, "uid": result["uid"], "plan_id": result["plan"], "operation_id": result["op"],
           "delete_audit_id": delete["auditID"], "returning_get_audit_id": first["auditID"],
           "closure_rows": result["closure_rows"], "retain_receipts": result["retain_receipts"],
           "foreign_finalizer": result["foreign_finalizer"], "restart_decision": result["restart_decision"],
           "timestamps": at, "durations_us": durations}
    if "postgres_sessions" in result:
        row["postgres_sessions"] = result["postgres_sessions"]
    return row


def capture_rows(path):
    if path.is_dir():
        return [measure(path)]
    with zipfile.ZipFile(path) as packet:
        names = packet.namelist()
        if len(names) != len(set(names)):
            raise ValueError("duplicate member in capture ZIP")
        if "SHA256SUMS" in names:
            files = {name for name in names if name != "SHA256SUMS" and not name.endswith("/")}
            checksums = sorted(hashlib.sha256(packet.read(name)).hexdigest() + "  " + name for name in files)
            if checksums != sorted(packet.read("SHA256SUMS").decode().splitlines()):
                raise ValueError("capture ZIP differs from SHA256SUMS")
        folders = list(zipfile.Path(packet, "captures/").iterdir())
        if not folders or any(not f.is_dir() for f in folders):
            raise ValueError("expected one directory per run under captures/")
        return [measure(f) for f in folders]


def report(paths):
    rows = [r for path in paths for r in capture_rows(path)]
    if len({(r["uid"], r["plan_id"]) for r in rows}) != len(rows):
        raise ValueError("the same UID and plan appear more than once")
    rows.sort(key=lambda r: (timestamp(r["timestamps"]["delete_received"]), r["uid"]))
    by_case = {}
    for mode in sorted({r["case"] for r in rows}):
        samples = [r["durations_us"] for r in rows if r["case"] == mode]
        ranges = {}
        for metric in dict.fromkeys(key for s in samples for key in s):
            values = [s[metric] for s in samples if metric in s]
            ranges[metric] = [min(values), max(values)]
        by_case[mode] = {"count": len(samples), "observed_range_us": ranges}
        timed = sum("restart_to_receipt" in sample for sample in samples)
        if timed:
            by_case[mode]["timed_restart_count"] = timed
    return {"by_case": by_case, "runs": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        result = report(args.captures)
    except (OSError, ValueError, TypeError, KeyError, IndexError, zipfile.BadZipFile) as error:
        print("invalid timing evidence:", error, file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, indent=2))
