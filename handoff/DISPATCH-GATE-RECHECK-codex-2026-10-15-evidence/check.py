#!/usr/bin/env python3
"""Record regression checks for GR-01/02 without resetting any fixture database."""

from concurrent.futures import ThreadPoolExecutor
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DOCS = ["conformance/dispatchgate/README.md",
        "handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md",
        "handoff/REVIEW-RESPONSE-codex-gate-model-gr01-gr02-2026-10-15.md"]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sources():
    paths = list((ROOT / "internal/aprime").rglob("*.go")) + list((ROOT / "conformance/dispatchgate").glob("*.go"))
    return {str(p.relative_to(ROOT)): digest(p) for p in sorted(paths)}


def run(item):
    name, command = item
    wall, mono = time.time(), time.monotonic()
    p = subprocess.run(command, cwd=ROOT, env=dict(os.environ, GOCACHE="/tmp/diplom-go-cache"),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
    elapsed, wall_elapsed = time.monotonic() - mono, time.time() - wall
    (HERE / (name + ".txt")).write_text(p.stdout)
    return {"name": name, "command": command, "exit_code": p.returncode,
            "started_at": datetime.datetime.fromtimestamp(wall, datetime.timezone.utc).isoformat(),
            "monotonic_seconds": elapsed, "wall_seconds": wall_elapsed,
            "host_suspended": abs(wall_elapsed-elapsed) > 60, "stdout_empty": p.stdout == ""}


def main():
    report = {"accepted": False, "source_hashes": sources(),
              "go_version": subprocess.check_output(["go", "version"], text=True).strip()}
    try:
        commands = [("go-test-all", ["go", "test", "-buildvcs=false", "-count=1", "./..."]),
                    ("go-vet-all", ["go", "vet", "-buildvcs=false", "./..."]),
                    ("go-build-all", ["go", "build", "-buildvcs=false", "./..."]),
                    ("gofmt", ["gofmt", "-l", "."]), ("diff-check", ["git", "diff", "--check"])]
        with ThreadPoolExecutor(max_workers=4) as pool:
            report["commands"] = list(pool.map(run, commands))
        for r in report["commands"]:
            assert r["exit_code"] == 0 and not r["host_suspended"], r
            if r["name"] in {"gofmt", "diff-check"}:
                assert r["stdout_empty"], r
        mutants = json.loads((HERE / "mutants/run.json").read_text())
        assert mutants["accepted"] and len(mutants["mutants"]) == 19
        assert all(r["killed"] for r in mutants["mutants"])
        assert mutants["sources_before"] == mutants["sources_after"] == report["source_hashes"]
        red = (HERE / "red-gr01-gr02.txt").read_text()
        assert "unrelated scope blocked refusal" in red and "Changing stage regressed through setup hook" in red
        report["documents"] = {}
        for doc in DOCS:
            p = ROOT / doc
            text = p.read_text(encoding="utf-8", errors="strict")
            for target in re.findall(r"\[[^\]]*\]\(([^\s()]+)\)", text):
                if "://" not in target and not target.startswith("#"):
                    assert (p.parent / target.split("#",1)[0]).resolve().exists(), (doc,target)
            report["documents"][doc] = digest(p)
        assert sources() == report["source_hashes"]
        report["accepted"] = True
    finally:
        (HERE / "checks.json").write_text(json.dumps(report,indent=2)+"\n")
    print("GR-01/02 checks, 19 semantic mutants and documents: PASS")


if __name__ == "__main__":
    main()
