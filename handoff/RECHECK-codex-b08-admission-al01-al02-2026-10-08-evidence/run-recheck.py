#!/usr/bin/env python3
"""Recheck AL-01/AL-02 on a newly owned kind stand, then remove that stand.

This is a review fixture, not A′ runtime code. It uses explicit tool paths and
the repository stand helper; it never selects ambient Kubernetes credentials.
Peer sources stay unchanged. A failed check is recorded and cleanup is attempted
in finally. The earlier review runner's counterexamples must now fail for their
specific semantic reasons; its exit code alone does not establish acceptance.
"""

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid


def main():
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent,
                        help="new evidence directory; existing results are refused")
    output = parser.parse_args().output.resolve()
    if (output / "recheck.json").exists() or (output / "live").exists():
        raise SystemExit("review evidence already exists; use a new review directory")
    output.mkdir(parents=True, exist_ok=True)
    stand = Path("/tmp") / ("aprime-codex-admission-recheck-" + uuid.uuid4().hex[:12])
    helper = root / "scripts/b08-kind-stand.sh"
    runner = root / "handoff/REVIEW-codex-b08-admission-2026-10-08-evidence/run-review.py"
    paths = sorted(root.glob("conformance/b08ext/*.go")) + [helper, runner]
    before = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    metadata = {
        "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
        "stand": str(stand), "source_before": before, "results": [],
    }
    (output / "sources.sha256").write_text("".join(f"{h}  {p}\n" for p, h in before.items()))
    env = os.environ.copy()
    env.update(B08_STAND_DIR=str(stand), B08_BIN_DIR="/home/user/.local/aprime-b08-bin",
               B08_PROXY_PORT="18012", APRIME_B08_DISPOSABLE="true",
               GOCACHE="/tmp/diplom-resume-go-cache")
    go = shutil.which("go")
    if not go:
        raise SystemExit("go unavailable")

    def run(name, command, timeout):
        print(json.dumps({"started": name, "command": command}), flush=True)
        with (output / (name + ".txt")).open("w") as log:
            result = subprocess.run(command, cwd=root, env=env, stdout=log,
                                    stderr=subprocess.STDOUT, timeout=timeout)
        metadata["results"].append({"name": name, "command": command, "exit": result.returncode})
        print(json.dumps(metadata["results"][-1]), flush=True)
        return result.returncode

    passed = False
    try:
        command = [go, "test", "-buildvcs=false", "-tags", "b08", "-count=1", "-v",
                   "-run", "^TestPreconditionRefusalPredicate$"]
        if run("offline", command + ["./conformance/b08ext"], 120):
            raise RuntimeError("offline predicate failed")
        with tempfile.TemporaryDirectory(prefix="aprime-admission-dependency-") as directory:
            replacement = Path(directory) / "ambiguity_test.go"
            replacement.write_text("//go:build b08\n\npackage b08ext_test\n")
            overlay = Path(directory) / "overlay.json"
            overlay.write_text(json.dumps({"Replace": {
                str(root / "conformance/b08ext/ambiguity_test.go"): str(replacement)}}))
            (output / "without-ambiguity-source.txt").write_text(replacement.read_text())
            if run("without-ambiguity", command + ["-overlay", str(overlay), "./conformance/b08ext"], 120):
                raise RuntimeError("compilation without ambiguity failed")
        if run("stand-up", ["bash", str(helper), "up"], 420):
            raise RuntimeError("stand creation failed")
        shutil.copyfile(stand / "manifest.txt", output / "stand-manifest.txt")
        if run("live-runner", [sys.executable, str(runner), "--endpoint",
                              "http://127.0.0.1:18012", "--output", str(output / "live")], 1800):
            raise RuntimeError("baseline or author mutation checks failed")
        live = json.loads((output / "live/run.json").read_text())
        results = {r["name"]: r["exit"] for r in live["results"]}
        checks = {
            "baseline_passed": results["baseline"] == 0,
            "al01_semantic_kill": results["a09-malformed-kind"] == 1
                and "FAIL wrong reason" in (output / "live/a09-malformed-kind.txt").read_text()
                and 'reason="BadRequest"' in (output / "live/a09-malformed-kind.txt").read_text(),
            "al02_semantic_kill": results["a01-retained-replicas"] == 1
                and "K13 migration left replicas ownership with the executor"
                in (output / "live/a01-retained-replicas.txt").read_text(),
            "author_six_killed": all(r["killed_for_expected_reason"] for r in live["author_mutants"]),
            "live_source_unchanged": live["source_unchanged"],
        }
        metadata["checks"] = checks
        passed = all(checks.values())
    except Exception as error:
        metadata["error"] = str(error)
        print(json.dumps({"error": str(error)}), flush=True)
    finally:
        if stand.exists() and (stand / ".b08-kind-stand").exists():
            try:
                cleanup = run("stand-down", ["bash", str(helper), "down", "--purge"], 180)
                metadata["cleanup_passed"] = cleanup == 0 and not stand.exists()
            except Exception as error:
                metadata["cleanup_error"] = str(error)
                metadata["cleanup_passed"] = False
        else:
            metadata["cleanup_passed"] = not stand.exists()
        after = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        metadata["source_after"] = after
        metadata["source_unchanged"] = before == after
        metadata["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        metadata["accepted_checks"] = passed and metadata["cleanup_passed"] and before == after
        (output / "recheck.json").write_text(json.dumps(metadata, indent=2) + "\n")
        print(json.dumps({"accepted_checks": metadata["accepted_checks"],
                          "cleanup_passed": metadata["cleanup_passed"]}), flush=True)
    raise SystemExit(0 if metadata["accepted_checks"] else 1)


if __name__ == "__main__":
    main()
