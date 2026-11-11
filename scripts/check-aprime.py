#!/usr/bin/env python3
"""Record fresh source checks separately from fixed historical evidence.

The operator supplies a new output directory and Go on PATH. Live PostgreSQL
is explicit opt-in and uses only the existing owned disposable runners. Any
failed current check or historical protocol-integrity check rejects this gate;
success never promotes unreproduced local-preservation or independent claims.
Owned source trees, root Go files and module/workspace manifests are hashed at
each command boundary. This detects observed drift, not an immutable checkout
or changes made and restored entirely inside one command. Toolchains, external
module caches and ambient configuration are outside this source inventory.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PG_MODULES = ("attemptpg", "finalizationpg", "initialpg", "uncertainpg", "uncertaintyflowpg")
SOURCE_TREES = ("cmd", "internal", "conformance", "scripts", "sql", "formal", "testdata", "vendor",
                "handoff/witness-signature-check-2026-09-28")
ROOT_MANIFESTS = ("go.mod", "go.sum", "go.work", "go.work.sum", "handoff/archive-index.json")


def sources():
    """Hash owned inputs, including fixtures, schemas and assets of any extension.

    Exclude generated Python bytecode and Git internals only. Callers must keep
    generated reports outside these trees so output cannot mask source changes.
    """
    files = {path for path in ROOT.glob("*.go") if path.is_file()} | {
        ROOT / name for name in ROOT_MANIFESTS if (ROOT / name).is_file()}
    for directory in SOURCE_TREES:
        files.update(path for path in (ROOT / directory).rglob("*") if path.is_file() and
                     not {"__pycache__", ".git"}.intersection(path.relative_to(ROOT).parts))
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(files)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--live-postgres", action="store_true", help="run all five PG modules in disposable Docker PostgreSQL")
    args = parser.parse_args()
    output = args.output.resolve()
    if any(output.is_relative_to((ROOT / directory).resolve()) for directory in SOURCE_TREES):
        parser.error("--output must be outside the inventoried source trees")
    output.mkdir(parents=True, exist_ok=False)
    before = sources()
    checks = [
        ("build", ["go", "build", "-buildvcs=false", "./..."], ROOT),
        ("vet", ["go", "vet", "-buildvcs=false", "./..."], ROOT),
        ("gofmt", ["gofmt", "-l", "."], ROOT),
        ("race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-json", "./..."], ROOT),
        ("history-policy-tests", [sys.executable, "-I", "-B", "scripts/test-historical-evidence.py"], ROOT),
        ("evidence-gate-tests", [sys.executable, "-I", "-B", "scripts/test-evidence-gates.py"], ROOT),
        ("delivery-evidence-tests", [sys.executable, "-I", "-B", "scripts/test-delivery-evidence.py"], ROOT),
        ("historical-protocol", [sys.executable, "-I", "-B", "scripts/check-historical-evidence.py", "--output", str(output / "history")], ROOT),
    ]
    for module in PG_MODULES:
        checks.append(("vet-" + module, ["go", "vet", "-buildvcs=false", "./..."], ROOT / "conformance" / module))
    if args.live_postgres:
        for module in PG_MODULES:
            checks.append(("live-" + module, [sys.executable, "-I", "-B", "conformance/" + module + "/run.py",
                                            "--output", str(output / module)], ROOT))
    environment = dict(os.environ, GOCACHE="/tmp/diplom-go-cache", GOMODCACHE="/tmp/aprime-pg-modcache", GOPATH="/tmp/aprime-pg-gopath")
    report = {"profile": "current-aprime-v2", "accepted": False, "fresh_live_postgres": args.live_postgres,
              "independent_review": False, "checks": [], "sources_before": before}
    for name, command, cwd in checks:
        start = time.monotonic()
        record = {"name": name, "command": command, "cwd": str(cwd.relative_to(ROOT)), "accepted": False}
        try:
            run = subprocess.run(command, cwd=cwd, env=environment, capture_output=True, text=True, timeout=240)
            (output / (name + ".stdout.txt")).write_text(run.stdout)
            (output / (name + ".stderr.txt")).write_text(run.stderr)
            record.update(exit_code=run.returncode, accepted=run.returncode == 0 and (name != "gofmt" or not run.stdout))
        except (OSError, subprocess.SubprocessError) as error:
            record["error"] = str(error)
        observed = sources()
        record["source_changes"] = sorted(path for path in before.keys() | observed.keys()
                                          if before.get(path) != observed.get(path))
        record["seconds"] = time.monotonic() - start
        report["checks"].append(record)
        print(json.dumps(record), flush=True)
    report["sources_after"] = sources()
    report["sources_unchanged"] = before == report["sources_after"] and not any(
        check["source_changes"] for check in report["checks"])
    history = output / "history/report.json"
    if history.is_file():
        report["historical_full_original_audits_reproduced"] = json.loads(history.read_text())["full_original_audits_reproduced"]
    report["accepted"] = report["sources_unchanged"] and all(check["accepted"] for check in report["checks"])
    (output / "checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
