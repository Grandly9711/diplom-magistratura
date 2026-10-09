#!/usr/bin/env python3
"""Reproduce A-08 accepting an unread admission inventory on an owned stand.

Only admission LIST replies are replaced with typed 403 Status responses.
Deployment requests and policy creation/deletion still reach the real kind
server. A surviving PASS is a lab oracle defect, not a server/RBAC exploit.
"""

import argparse
import datetime
import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).resolve().with_name("run-review.py")
spec = importlib.util.spec_from_file_location("admission2_review", SCRIPT)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)
base = review.base
API = "conformance/b08ext/api_test.go"
ANCHOR = review.FAULT_ANCHOR
REPLACEMENT = ANCHOR + '''
	if method == http.MethodGet && strings.HasPrefix(path, admissionAPI) && !strings.Contains(strings.TrimPrefix(path, admissionAPI), "/") {
		fmt.Println("REVIEW: admission inventory LIST deliberately returns 403")
		return decodeResponse(http.StatusForbidden, []byte(`{"kind":"Status","apiVersion":"v1","status":"Failure","reason":"Forbidden","message":"review fixture: inventory LIST denied","code":403}`))
	}'''
TEST = "TestAdmissionA08ProfileDriftBetweenSnapshots"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    state = Path(tempfile.mkdtemp(prefix="aprime-codex-admission2-inventory-"))
    stand = state / "stand"
    helper = ROOT / "scripts/b08-kind-stand.sh"
    env = dict(os.environ, B08_STAND_DIR=str(stand), B08_BIN_DIR="/home/user/.local/aprime-b08-bin",
               B08_PROXY_PORT="18022", APRIME_B08_ENDPOINT="http://127.0.0.1:18022",
               APRIME_B08_DISPOSABLE="true", APRIME_B08_CONTROLLERS="true", GOCACHE="/tmp/diplom-go-cache")
    before = base.hashes(ROOT)
    wall, mono = time.time(), time.monotonic()
    report = {"started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "source_before": before,
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "steps": [], "stand": str(stand)}
    (out / "sources.sha256").write_text("".join(f"{h}  {p}\n" for p, h in before.items()))

    def run(name, command, timeout):
        print("start: " + name, flush=True)
        record, text = base.run(command, ROOT, env, out / (name + ".txt"), timeout)
        record["name"] = name
        report["steps"].append(record)
        print(name + ": exit " + str(record["exit"]), flush=True)
        return record, text

    completed = False
    try:
        record, _ = run("stand-up", ["bash", str(helper), "up"], 420)
        if record["exit"] != 0:
            raise RuntimeError("stand creation failed")
        shutil.copyfile(stand / "manifest.txt", out / "stand-manifest.txt")
        original = (ROOT / API).read_text()
        assert original.count(ANCHOR) == 1
        changed = original.replace(ANCHOR, REPLACEMENT, 1)
        (out / "a08-unread-inventory.diff").write_text("".join(difflib.unified_diff(
            original.splitlines(True), changed.splitlines(True), fromfile=API, tofile=API + " (overlay)")))
        with tempfile.TemporaryDirectory(prefix="aprime-admission2-inventory-overlay-") as temporary:
            folder = Path(temporary)
            source, overlay = folder / "api_test.go", folder / "overlay.json"
            source.write_text(changed)
            overlay.write_text(json.dumps({"Replace": {str(ROOT / API): str(source)}}))
            record, text = run("a08-unread-inventory", [shutil.which("go"), "test", "-buildvcs=false", "-race", "-tags", "b08",
                               "-count=1", "-v", "-timeout=10m", "-overlay=" + str(overlay), "-run=^" + TEST + "$", review.PKG], 620)
        report["inventory_oracle_gap_reproduced"] = (record["exit"] == 0 and
            text.count("REVIEW: admission inventory LIST deliberately returns 403") == 12 and "--- PASS: " + TEST + " " in text)
        if not report["inventory_oracle_gap_reproduced"]:
            raise RuntimeError("A-08 unread inventory was not accepted")
        completed = True
    except Exception as error:
        report["error"] = str(error)
    finally:
        if stand.exists() and (stand / ".b08-kind-stand").exists():
            try:
                record, _ = run("stand-down", ["bash", str(helper), "down", "--purge"], 180)
                report["cleanup_passed"] = record["exit"] == 0 and not stand.exists()
            except Exception as error:
                report["cleanup_error"] = str(error)
                report["cleanup_passed"] = False
        else:
            report["cleanup_passed"] = not stand.exists()
        if report["cleanup_passed"]:
            state.rmdir()
        report["source_after"] = base.hashes(ROOT)
        report["source_unchanged"] = before == report["source_after"]
        report["host_suspended"] = time.time() - wall - (time.monotonic() - mono) > base.SUSPEND_GAP or any(
            step["suspended"] for step in report["steps"])
        report["review_checks_completed"] = completed and report["cleanup_passed"] and report["source_unchanged"] and not report["host_suspended"]
        report["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        (out / "review.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({k: report.get(k) for k in ["review_checks_completed", "inventory_oracle_gap_reproduced",
                                                   "cleanup_passed", "source_unchanged", "host_suspended"]}), flush=True)
    raise SystemExit(0 if report["review_checks_completed"] else 1)


if __name__ == "__main__":
    main()
