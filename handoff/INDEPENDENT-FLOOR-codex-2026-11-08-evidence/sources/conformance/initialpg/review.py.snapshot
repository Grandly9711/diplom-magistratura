#!/usr/bin/env python3
"""Check the rollback regression oracle with a temporary Go source overlay.

Uses only the standard-library scripted driver, not SQL/authentication evidence.
Never edits the runtime source; setup/build/crash failures reject the control.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "internal/adapters/postgresql/initialwriter/writer.go"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    out = p.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    text = SOURCE.read_text()
    assert text.count("defer tx.Rollback()") == 1, "rollback anchor changed"
    changed = out / "writer.go.snapshot"
    changed.write_text(text.replace("defer tx.Rollback()", "// mutation: omit transaction cleanup"))
    with tempfile.TemporaryDirectory(prefix="aprime-initial-review-") as temp:
        overlay = Path(temp) / "overlay.json"
        overlay.write_text(json.dumps({"Replace": {str(SOURCE): str(changed)}}))
        command = ["go", "test", "-overlay=" + str(overlay), "-race", "-count=1", "-buildvcs=false", "-json",
                   "-run=^TestFailuresNeverRetryOrConfirm$/^write$", "./internal/adapters/postgresql/initialwriter"]
        run = subprocess.run(command, cwd=ROOT, env=dict(os.environ, GOCACHE="/tmp/diplom-go-cache"), capture_output=True, text=True, timeout=60)
    (out / "tests.jsonl").write_text(run.stdout)
    (out / "stderr.txt").write_text(run.stderr)
    events = [json.loads(line) for line in run.stdout.splitlines()]
    output = "".join(e.get("Output", "") for e in events) + run.stderr
    failures = [e.get("Test", "package") for e in events if e.get("Action") == "fail"]
    passed = [e.get("Test", "package") for e in events if e.get("Action") in ["pass", "skip"]]
    accepted = (run.returncode == 1 and not passed and sorted(failures) == sorted([
        "TestFailuresNeverRetryOrConfirm/write", "TestFailuresNeverRetryOrConfirm", "package"]) and
        output.count("transaction not released: rollbacks=0 want=1") == 1 and
        not any(s in output for s in ["panic:", "DATA RACE", "build failed", "test timed out"]))
    report = {"accepted": accepted, "command": command, "exit_code": run.returncode, "fail": failures,
              "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              "variant_sha256": hashlib.sha256(changed.read_bytes()).hexdigest(), "real_SQL": False}
    (out / "review.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
