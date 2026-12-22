#!/usr/bin/env python3
"""Exercise both CLI modes with a real capture and copies missing independent evidence."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

READER = Path(__file__).resolve().with_name("check-watched-retain-evidence.py")


def controls(source):
    def run(path, strict=True):
        return subprocess.run([sys.executable, "-I", "-B", READER, path, *([] if strict else ["--observations-only"])],
                              capture_output=True, text=True, timeout=10)

    good = run(source, strict=False)
    good.check_returncode()
    result = json.loads(good.stdout)
    if result != json.loads((source/"observation.json").read_bytes()):
        raise ValueError("saved summary differs from primary records")
    gate = run(source)
    expected = 0 if result["closure_seen_before_restart"] else 1
    if gate.returncode != expected or json.loads(gate.stdout) != result:
        raise ValueError(f"wrong readiness result: {gate.returncode} {gate.stderr}")
    print(json.dumps({"case":"unchanged", "observations_exit":good.returncode, "readiness_exit":gate.returncode}))

    with tempfile.TemporaryDirectory(dir=source.parent) as temp:
        copy = Path(temp)/"capture"
        shutil.copytree(source, copy)

        def reject(name, filename, change, diagnostic):
            path = copy/filename
            raw = path.read_bytes()
            if path.suffix == ".jsonl":
                contents = change([json.loads(line) for line in raw.splitlines()])
                path.write_text("".join(json.dumps(r)+"\n" for r in contents))
            else:
                path.write_text(json.dumps(change(json.loads(raw))))
            try:
                refused = run(copy, strict=False)
                if refused.returncode != 2 or refused.stdout or diagnostic not in refused.stderr:
                    raise ValueError(f"{name}: {refused.returncode} {refused.stderr}")
                print(json.dumps({"case":name, "exit":refused.returncode, "reason":refused.stderr.strip()}))
            finally:
                path.write_bytes(raw)

        def wrong_uid(events):
            event = next(e for e in events if e["userAgent"].endswith("/restarted") and e["verb"]=="get")
            event["responseObject"]["metadata"]["uid"]="different"
            return events

        reject("other_incarnation", "controller.audit.jsonl", wrong_uid, "different UID")
        reject("restart_without_watch", "controller.audit.jsonl",
               lambda rs:[r for r in rs if not (r["verb"]=="watch" and r["userAgent"].endswith("/restarted"))], "no completed watch")
        reject("same_process", "restarted-process.json", lambda r:{**r, "pid":result["windows"]["initial"]["pid"]}, "process restart")
        reject("missing_active_write", "controller.audit.jsonl", lambda rs:[r for r in rs if r["verb"]!="update"], "positive status write")
        reject("other_admitted_generation", "projection.json",
               lambda p:{**p, "Target":{**p["Target"], "Generation":p["Target"]["Generation"] + 1}}, "signed operation binding")
        reject("missing_sql_window", "store-samples.jsonl",
               lambda rs:[r for r in rs if r["phase"]!="initial"], "SQL phases")
        if result["operator_control"] is not None:
            reject("missing_operator_receipt", "operator-control.json", lambda _:None, "operator control")
            def operator_in_window(rs):
                late = rs[-1]
                for r in rs:
                    if r["phase"]=="initial":
                        r["operation"]="cancelled"
                        r["closure"]={**late["closure"], "requested_at":r["db_time"]}
                        break
                return rs
            reject("operator_as_automatic", "store-samples.jsonl", operator_in_window, "operator closure present")
        if "operator_replay" in result:
            reject("claimed_operator_closure", "operator-replay/result.json",
                   lambda r:{**r,"reply":{**r["reply"],"Action":"closed"}}, "incorrect attribution")
        if "lifecycle" in result:
            reject("unbound_sql_identity", "retain-enrollment.json",
                   lambda r:{**r,"acls":{**r["acls"],"self_enroll":True}}, "enrollment or permissions")
            reject("missing_lifecycle_watch", "controller.audit.jsonl",
                   lambda rs:[r for r in rs if r["verb"]!="watch" or r["user"]["username"]!="retain-lifecycle"], "missing lifecycle watch")
            reject("other_observed_deletion", "retain-primary.json",
                   lambda rs:[{**r,"resource_version":"other"} for r in rs], "SQL receipt differs")
            reject("lost_restart_acknowledgment", "restarted-retain.jsonl", lambda _:[], "missing restart acknowledgment")
            reject("extra_state_transition", "retain-replays.json",
                   lambda r:{**r, "state_version":r["state_version"]+1}, "incorrect concurrent replay")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    controls(parser.parse_args().output.resolve())
