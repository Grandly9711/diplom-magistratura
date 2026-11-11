#!/usr/bin/env python3
"""Record root Go checks, nested-module vet, and historical evidence audits.

Local read-only verification only; no Git writes, databases, image downloads or
promotion. A failed command keeps the packet rejected, never overwritten green.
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    out = p.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    files = sorted(set(ROOT.rglob("*.go")) | {ROOT / "go.mod", ROOT / "conformance/finalizationpg/go.mod", ROOT / "conformance/finalizationpg/go.sum"})
    before = {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    checks = [
        ("build", ["go", "build", "-buildvcs=false", "./..."], ROOT),
        ("vet", ["go", "vet", "./..."], ROOT),
        ("gofmt", ["gofmt", "-l", "."], ROOT),
        ("race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-json", "./..."], ROOT),
        ("driver_vet", ["go", "vet", "./..."], ROOT / "conformance/finalizationpg"),
    ]
    for name in ["SELF-REVIEW-finalization", "READ-SNAPSHOT", "SCOPED-READ-AUTHORITY", "MATERIALIZATION", "SQL-PROJECTION"]:
        checks.append((name, ["python3", "-I", "-B", "scripts/check-historical-evidence.py", "--original-audit", name], ROOT))
    results = []
    for name, cmd, cwd in checks:
        started = time.monotonic()
        run = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, GOCACHE="/tmp/diplom-go-cache", GOMODCACHE="/tmp/aprime-pg-modcache", GOPATH="/tmp/aprime-pg-gopath"), capture_output=True, text=True, timeout=180)
        (out / (name + ".stdout.txt")).write_text(run.stdout)
        (out / (name + ".stderr.txt")).write_text(run.stderr)
        accepted = run.returncode == 0 and (name != "gofmt" or run.stdout == "")
        results.append({"name": name, "command": cmd, "cwd": str(cwd.relative_to(ROOT)), "exit_code": run.returncode, "seconds": time.monotonic() - started, "accepted": accepted})
        print(json.dumps(results[-1]), flush=True)
    after = {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    report = {"checks": results, "sources_before": before, "sources_after": after, "sources_unchanged": before == after}
    report["accepted"] = report["sources_unchanged"] and all(r["accepted"] for r in results)
    (out / "checks.json").write_text(json.dumps(report, indent=2) + "\n")
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
