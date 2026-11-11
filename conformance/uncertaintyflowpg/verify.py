#!/usr/bin/env python3
"""Record shared Go checks, driver vet and twelve preceding packet audits.

Uses local caches and writes a fresh evidence directory only. No DB, Git writes,
push, image download or acceptance promotion. Any failed step rejects the gate.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("--output", type=Path, required=True)
    out = p.parse_args().output.resolve(); out.mkdir(parents=True, exist_ok=False)
    files = sorted({ROOT / "go.mod", *ROOT.rglob("*.go")})
    before = {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    checks = [("build", ["go", "build", "-buildvcs=false", "./..."]), ("vet", ["go", "vet", "./..."]),
              ("gofmt", ["gofmt", "-l", "."]), ("race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-json", "./..."])]
    for name in ["SELF-REVIEW-finalization", "READ-SNAPSHOT", "SCOPED-READ-AUTHORITY", "MATERIALIZATION", "SQL-PROJECTION", "GO-PG-READER", "WRITE-CONTEXT", "INITIAL-ATTEMPT", "GO-INITIAL-WRITER", "GO-ATTEMPT-READER", "UNCERTAIN-ATTEMPT", "GO-UNCERTAINTY-WRITER"]:
        checks.append((name, ["python3", "-I", "-B", "scripts/check-historical-evidence.py", "--original-audit", name]))
    checks.append(("driver-vet", ["go", "vet", "./..."]))
    results = []
    for name, command in checks:
        started = time.monotonic()
        run = subprocess.run(command, cwd=ROOT / "conformance/uncertaintyflowpg" if name == "driver-vet" else ROOT, env=dict(os.environ, GOCACHE="/tmp/diplom-go-cache", GOMODCACHE="/tmp/aprime-pg-modcache", GOPATH="/tmp/aprime-pg-gopath"), capture_output=True, text=True, timeout=180)
        (out / (name + ".stdout.txt")).write_text(run.stdout)
        (out / (name + ".stderr.txt")).write_text(run.stderr)
        results.append({"name": name, "command": command, "exit_code": run.returncode, "seconds": time.monotonic() - started,
                        "accepted": run.returncode == 0 and (name != "gofmt" or run.stdout == "")})
        print(json.dumps(results[-1]), flush=True)
    after = {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    report = {"go_version": subprocess.check_output(["go", "version"], text=True).strip(), "sources_before": before, "sources_after": after,
              "sources_unchanged": before == after, "checks": results}
    report["accepted"] = report["sources_unchanged"] and all(r["accepted"] for r in results)
    (out / "checks.json").write_text(json.dumps(report, indent=2) + "\n")
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
