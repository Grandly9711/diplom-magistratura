#!/usr/bin/env python3
"""Author self-review of adapter error boundaries through Go source overlays.

Executes the real stdlib scripted-driver tests, not a PostgreSQL simulation.
Compiler/setup/panic/race/SKIP failures never count as semantic mutant kills.
The separate run.py checks the real pgx/LOGIN/SQL boundary.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "internal/adapters/postgresql/finalizationreader/reader.go"
TEST = SOURCE.with_name("reader_test.go")
PACKAGE = "./internal/adapters/postgresql/finalizationreader"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    out = p.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    original = SOURCE.read_text()
    before = {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in [SOURCE, TEST, Path(__file__)]}
    for f in [SOURCE, TEST, Path(__file__)]:
        (out / (f.name + ".snapshot")).write_bytes(f.read_bytes())
    start = original.index("\tq, err := app.NewWitnessFinalizationQueryService")
    end = original.index("\tif err := tx.Commit()", start)
    no_check = original[:start] + "\tchecked := app.WitnessFinalizationReadResult{Snapshot: snapshot}\n" + original[end:]
    a, sep, b = original.rpartition("if err := ctx.Err(); err != nil")
    if not sep:
        raise RuntimeError("cancellation anchor missing")
    variants = [
        ("baseline", original, "", ""),
        ("unchecked_metadata", no_check, "TestReadErrorsReturnZeroWithoutRetry/context_metadata", "read error returned usable metadata"),
        ("ignored_commit_error", original.replace("if err := tx.Commit(); err != nil", "if err := tx.Commit(); false && err != nil"), "TestReadErrorsReturnZeroWithoutRetry/commit", "read error returned usable metadata"),
        ("ignored_final_cancellation", a + "if err := ctx.Err(); false && err != nil" + b, "TestReadErrorsReturnZeroWithoutRetry/cancel_after_commit", "read error returned usable metadata"),
        ("unchecked_cardinality", original.replace("if rows.Next() || rows.NextResultSet()", "if false && (rows.Next() || rows.NextResultSet())"), "TestReadErrorsReturnZeroWithoutRetry/extra_rows", "read error returned usable metadata"),
    ]
    report = {"author_self_review": True, "sources_before": before, "cases": []}
    with tempfile.TemporaryDirectory(prefix="aprime-reader-review-") as temp:
        for name, text, failed_test, message in variants:
            if name != "baseline" and text == original:
                raise RuntimeError("mutation anchor absent: " + name)
            variant = out / (name + ".go.snapshot")
            variant.write_text(text)
            overlay = Path(temp) / "overlay.json"
            overlay.write_text(json.dumps({"Replace": {str(SOURCE): str(variant)}}))
            cmd = ["go", "test", "-overlay=" + str(overlay), "-buildvcs=false", "-race", "-count=1", "-json", PACKAGE]
            run = subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, GOCACHE="/tmp/diplom-go-cache"), capture_output=True, text=True, timeout=60)
            (out / (name + ".jsonl")).write_text(run.stdout)
            (out / (name + ".stderr.txt")).write_text(run.stderr)
            events = [json.loads(s) for s in run.stdout.splitlines()]
            failed = [e.get("Test", "package") for e in events if e.get("Action") == "fail"]
            skipped = [e.get("Test", "package") for e in events if e.get("Action") == "skip"]
            output = "".join(e.get("Output", "") for e in events) + run.stderr
            passed = [e["Test"] for e in events if e.get("Action") == "pass" and "Test" in e]
            accepted = (run.returncode == 0 and len(passed) == 22 and not failed) if name == "baseline" else (run.returncode == 1 and failed_test in failed and message in output)
            accepted &= not skipped and not any(s in output for s in ["panic:", "DATA RACE", "build failed", "[setup failed]"])
            report["cases"].append({"name": name, "command": cmd, "exit_code": run.returncode, "sha256": hashlib.sha256(text.encode()).hexdigest(), "fail": failed, "pass_count": len(passed), "skip": skipped, "accepted": accepted})
    report["sources_unchanged"] = before == {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in [SOURCE, TEST, Path(__file__)]}
    report["accepted"] = report["sources_unchanged"] and all(c["accepted"] for c in report["cases"])
    (out / "review.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"accepted": report["accepted"], "cases": [{"name": c["name"], "accepted": c["accepted"]} for c in report["cases"]]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
