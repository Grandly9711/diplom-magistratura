#!/usr/bin/env python3
"""Record Go checks, document links and preserved input hashes for this slice."""

from concurrent.futures import ThreadPoolExecutor
import argparse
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
DOCS = [
    "conformance/dispatchgate/README.md",
    "handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md",
    "handoff/HANDOFF-codex-dispatch-gate-model-2026-10-15.md",
    "handoff/REVIEW-codex-contract510-2026-10-15.md",
]
SOURCES = [
    "internal/aprime/application/gate_ports.go",
    "internal/aprime/application/doc.go",
    *[str(p.relative_to(ROOT)) for p in sorted((ROOT / "conformance/dispatchgate").glob("*.go"))],
    *DOCS,
    str(Path(__file__).resolve().relative_to(ROOT)),
    str((HERE / "run-mutants.py").relative_to(ROOT)),
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
            "host_suspended": abs(wall_elapsed - elapsed) > 60,
            "stdout_empty": p.stdout == ""}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-checks", type=Path)
    parser.add_argument("--go-test-record", type=Path)
    args = parser.parse_args()
    assert bool(args.reuse_checks) == bool(args.go_test_record), "reuse requires both recorded results"
    report = {"accepted": False,
              "go_version": subprocess.check_output(["go", "version"], cwd=ROOT, text=True).strip(),
              "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "source_hashes": {p: digest(ROOT / p) for p in SOURCES}}
    result_path = HERE / "checks.json"
    result_path.write_text(json.dumps(report, indent=2) + "\n")
    try:
        for name, source in [("contract510-reviewed.diff", "handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md"),
                             ("revision3.diff", "handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md")]:
            patch = subprocess.check_output(["git", "diff", "--", source], cwd=ROOT)
            (HERE / name).write_bytes(patch)
        commands = [
            ("go-test-all", ["go", "test", "-buildvcs=false", "-count=1", "./..."]),
            ("go-vet-all", ["go", "vet", "-buildvcs=false", "./..."]),
            ("go-build-all", ["go", "build", "-buildvcs=false", "./..."]),
            ("gofmt", ["gofmt", "-l", "."]),
            ("diff-check", ["git", "diff", "--check"]),
        ]
        if args.reuse_checks:
            # The root observer records an approved outside-sandbox retry when
            # httptest's loopback listener is denied. This is audit metadata,
            # not a way to fabricate a test pass from a filtered test command.
            prior = json.loads(args.reuse_checks.read_text())
            retry = json.loads(args.go_test_record.read_text())
            assert retry["command"] == commands[0][1] and retry["exit_code"] == 0
            for p, expected in retry["go_source_hashes"].items():
                assert digest(ROOT / p) == expected, ("retry source drift", p)
            for p, expected in prior["source_hashes"].items():
                if p.endswith(".go"):
                    assert digest(ROOT / p) == expected, ("reused Go check source drift", p)
            assert digest(ROOT / retry["log"]) == retry["log_sha256"]
            report["commands"] = [retry, *[r for r in prior["commands"] if r["name"] not in {"go-test-all", "diff-check"}],
                                  run(commands[-1])]
            report["reused_checks_sha256"] = digest(args.reuse_checks)
            report["go_test_retry_sha256"] = digest(args.go_test_record)
        else:
            with ThreadPoolExecutor(max_workers=4) as executor:
                report["commands"] = list(executor.map(run, commands))
        for r in report["commands"]:
            assert r["exit_code"] == 0 and not r.get("host_suspended", False), r
            if r["name"] in {"gofmt", "diff-check"}:
                assert r["stdout_empty"], r
        inputs = json.loads((HERE / "inputs.json").read_text())
        report["preserved_inputs"] = {}
        for p in ["handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md", "qodana.yaml"]:
            report["preserved_inputs"][p] = digest(ROOT / p) == inputs["inputs"][p]
        assert all(report["preserved_inputs"].values())
        links = []
        for source in DOCS:
            p = ROOT / source
            content = p.read_text(encoding="utf-8", errors="strict")
            for target in re.findall(r"\[[^\]]*\]\(([^\s()]+)\)", content):
                if "://" in target or target.startswith("#"):
                    continue
                path = (p.parent / target.split("#", 1)[0]).resolve()
                assert path.exists(), (source, target)
                links.append({"from": source, "to": target})
        report["local_links"] = len(links)
        spec = (ROOT / DOCS[1]).read_text()
        assert set(re.findall(r"\| DG-(\d\d) \|", spec)) == {f"{i:02d}" for i in range(1, 29)}
        mutants = json.loads((HERE / "mutants-final/run.json").read_text())
        assert mutants["accepted"] and len(mutants["mutants"]) == 16
        assert all(m["killed"] for m in mutants["mutants"])
        assert mutants["sources_before"] == mutants["sources_after"]
        for p, expected in mutants["sources_after"].items():
            assert digest(ROOT / p) == expected, ("post-mutant source drift", p)
        report["mutants"] = {"killed": 16, "run_sha256": digest(HERE / "mutants-final/run.json")}
        report["source_hashes_after"] = {p: digest(ROOT / p) for p in SOURCES}
        assert report["source_hashes_after"] == report["source_hashes"]
        report["accepted"] = True
    finally:
        result_path.write_text(json.dumps(report, indent=2) + "\n")
    print("Go checks, 16 semantic mutants, documents and preserved inputs: PASS")


if __name__ == "__main__":
    main()
