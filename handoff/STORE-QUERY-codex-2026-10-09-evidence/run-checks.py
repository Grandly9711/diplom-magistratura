#!/usr/bin/env python3
"""Record the resumed slice's local gates without changing sources or starting services.

Run from the repository root with a fresh output directory. A failed command
remains in checks.json; --check can rerun selected gates in a separate directory.
No live Kubernetes endpoint or database is opened by this runner.
"""

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


CHECKS = {
    "build": ["go", "build", "-buildvcs=false", "./..."],
    "vet": ["go", "vet", "-buildvcs=false", "./..."],
    "vet-b08": ["go", "vet", "-buildvcs=false", "-tags", "b08", "./..."],
    "test": ["go", "test", "-buildvcs=false", "-count=1", "./..."],
    "test-race": ["go", "test", "-buildvcs=false", "-race", "-count=1", "./..."],
    "gofmt": ["gofmt", "-l", "."],
    "diff-check": ["git", "diff", "--check"],
    "shell-syntax": ["bash", "-c", 'for script in minikube.sh scripts/*.sh; do bash -n "$script" || exit "$?"; done'],
    "minikube-context": ["bash", "scripts/test-minikube-context-isolation.sh"],
    "pipeline-context": ["bash", "scripts/test-check-pipeline-context-isolation.sh"],
    "disposable-stand": ["bash", "scripts/test-b08-disposable-stand.sh"],
    "kind-stand": ["bash", "scripts/test-b08-kind-stand.sh"],
}


def hashes(root):
    """Pin Go/module/shell inputs, excluding Git metadata and overlay text copies."""
    paths = sorted(p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts
                   and (p.suffix in (".go", ".sh") or p.name in ("go.mod", "go.sum")))
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def main():
    """Run requested gates once, preserving logs and failure codes for review."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--check", action="append", choices=CHECKS)
    args = parser.parse_args()
    root, out = Path.cwd(), Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = hashes(root)
    report = {
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "go_version": subprocess.check_output(["go", "version"], text=True).strip(),
        "gocache": "/tmp/diplom-go-cache",
        "sources_before": before,
        "checks": [],
        "accepted": False,
    }
    (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    try:
        for name in args.check or CHECKS:
            command = CHECKS[name]
            wall, mono = time.time(), time.monotonic()
            result = subprocess.run(command, cwd=root, env=dict(os.environ, GOCACHE=report["gocache"]),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
            elapsed, wall_elapsed = time.monotonic() - mono, time.time() - wall
            (out / (name + ".txt")).write_text(result.stdout)
            passed = result.returncode == 0 and abs(wall_elapsed - elapsed) <= 60
            if name in ("gofmt", "diff-check"):
                passed = passed and not result.stdout.strip()
            report["checks"].append({
                "name": name, "command": command, "exit_code": result.returncode,
                "started_at": datetime.datetime.fromtimestamp(wall, datetime.timezone.utc).isoformat(),
                "monotonic_seconds": elapsed, "wall_seconds": wall_elapsed, "passed": passed,
            })
            (out / "checks.json").write_text(json.dumps(report, indent=2) + "\n")
            print(f"{name}: exit {result.returncode}; {'PASS' if passed else 'FAIL'}", flush=True)
        report["accepted"] = all(c["passed"] for c in report["checks"]) and hashes(root) == before
    finally:
        report["sources_after"] = hashes(root)
        (out / "checks.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(0 if report["accepted"] else 1)


if __name__ == "__main__":
    main()
