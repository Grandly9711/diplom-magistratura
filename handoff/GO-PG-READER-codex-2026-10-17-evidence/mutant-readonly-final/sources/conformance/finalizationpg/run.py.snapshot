#!/usr/bin/env python3
"""Run the unchanged finalization read contract with real pgx LOGINs.

Owns one disposable, pinned PostgreSQL container, without ports/network/mounts.
Builds the separate Go test module with -race on the host, copies only the test
binary, and preserves test2json, source snapshots and cleanup evidence. Never
accepts an existing database or converts a setup failure/SKIP into acceptance.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import itertools
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "conformance/finalizationpg"
spec = importlib.util.spec_from_file_location("transport", ROOT / "conformance/operationstore/postgresql/check.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)


def sources():
    paths = [ROOT / "go.mod", Path(__file__), MODULE / "go.mod", MODULE / "go.sum", MODULE / "schema.sql",
             ROOT / "conformance/finalizationstore/postgresql/authority.sql",
             ROOT / "conformance/finalizationstore/postgresql/projection.sql", Path(spec.origin)]
    for prefix in ["internal/aprime", "internal/adapters/postgresql/finalizationcodec",
                   "internal/adapters/postgresql/finalizationreader", "conformance/finalizationstore", "conformance/finalizationpg"]:
        paths.extend((ROOT / prefix).rglob("*.go"))
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}


def check_events(events, code, stderr, variant):
    """Accept exact test receipts; harness failures cannot kill a variant."""
    result = {"exit_code": code,
              "pass": [e["Test"] for e in events if e.get("Action") == "pass" and "Test" in e],
              "fail": [e.get("Test", "package") for e in events if e.get("Action") == "fail"],
              "skip": [e.get("Test", "package") for e in events if e.get("Action") == "skip"]}
    if variant == "baseline":
        base.require(code == 0 and not result["fail"] and not result["skip"], "live Go contract failed (see tests.jsonl)")
        base.require("TestPostgreSQLFinalizationReadContract" in result["pass"], "missing contract completion")
        base.require(len(result["pass"]) == 57, "unexpected test inventory")
    else:
        prefix = "TestPostgreSQLFinalizationReadContract/ReopenOutcomes"
        expected = [prefix + "/recorded=" + a + "/absence=" + b + "/reconciling=" + c
                    for a, b, c in itertools.product(["false", "true"], repeat=3)] + [prefix, "TestPostgreSQLFinalizationReadContract", "package"]
        output = "".join(e.get("Output", "") for e in events) + stderr
        base.require(code == 1 and sorted(result["fail"]) == sorted(expected) and not result["skip"] and not result["pass"], "negative control did not fail exact test inventory")
        base.require(output.count("raw read lost exact historical context:") == 8 and output.count("SQLSTATE PRA02") == 8,
                     "failure was not the expected live profile refusal")
        base.require(not any(s in output for s in ["fixture setup:", "panic:", "DATA RACE", "disposable marker", "runtime changed"]), "harness failure cannot kill a mutant")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--variant", choices=["baseline", "without_read_only", "repeatable_read"], default="baseline",
                        help="explicit negative controls change only transaction options through a Go overlay")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = sources()
    for path in before:
        dest = out / "sources" / (path + ".snapshot")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / path).read_bytes())
    stand = base.Stand(out)
    report = {"accepted": False, "sources_before": before, "image": base.IMAGE, "variant": args.variant}
    started, wall = time.monotonic(), time.time()
    try:
        with tempfile.TemporaryDirectory(prefix="aprime-finalizationpg-") as temp:
            binary = Path(temp) / "finalizationpg.test"
            env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache", GOMODCACHE="/tmp/aprime-pg-modcache", GOPATH="/tmp/aprime-pg-gopath")
            cmd = ["go", "test", "-c", "-race", "-buildvcs=false", "-o", str(binary), "."]
            if args.variant != "baseline":
                source = ROOT / "internal/adapters/postgresql/finalizationreader/reader.go"
                old, new = ("ReadOnly: true", "ReadOnly: false") if args.variant == "without_read_only" else ("Isolation: sql.LevelReadCommitted", "Isolation: sql.LevelRepeatableRead")
                text = source.read_text()
                base.require(text.count(old) == 1, "mutant anchor changed")
                variant = out / "reader.go.snapshot"
                variant.write_text(text.replace(old, new))
                overlay = Path(temp) / "overlay.json"
                overlay.write_text(json.dumps({"Replace": {str(source): str(variant)}}))
                cmd.insert(2, "-overlay=" + str(overlay))
                report["mutation"] = {"old": old, "new": new, "sha256": hashlib.sha256(variant.read_bytes()).hexdigest()}
            built = subprocess.run(cmd, cwd=MODULE, env=env, text=True, capture_output=True, timeout=120)
            report["build"] = {"command": cmd, "exit_code": built.returncode, "stdout": built.stdout, "stderr": built.stderr}
            base.require(built.returncode == 0, "race test binary did not build")
            report["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
            report["go_version"] = subprocess.check_output(["go", "version"], text=True).strip()
            mods = subprocess.run(["go", "list", "-m", "-json", "all"], cwd=MODULE, env=env, text=True, capture_output=True, timeout=30)
            report["module_inventory"] = {"exit_code": mods.returncode, "stderr": mods.stderr}
            base.require(mods.returncode == 0, "module inventory failed")
            (out / "modules.jsonl").write_text(mods.stdout)
            stand.up()
            report["postgres_version"], report["container"] = stand.version, stand.name
            token = uuid.uuid4().hex
            stand.script("postgres", "CREATE TABLE public.aprime_finalization_stand(token text NOT NULL); INSERT INTO public.aprime_finalization_stand VALUES('" + token + "'); CREATE DATABASE a_prime_test_finalization_template;")
            for path in [ROOT / "conformance/finalizationstore/postgresql/authority.sql", ROOT / "conformance/finalizationstore/postgresql/projection.sql", MODULE / "schema.sql"]:
                stand.script("a_prime_test_finalization_template", path.read_text())
            stand.run(["docker", "cp", str(binary), stand.name + ":/tmp/finalizationpg.test"])
            cmd = ["go", "tool", "test2json", "-t", "-p", "pipeline-tool/conformance/finalizationpg", "docker", "exec",
                   "-e", "APRIME_FZ_DISPOSABLE=true", "-e", "APRIME_FZ_TOKEN=" + token, "-e", "GORACE=atexit_sleep_ms=0",
                   stand.name, "/tmp/finalizationpg.test", "-test.v=test2json", "-test.count=1", "-test.timeout=120s"]
            if args.variant != "baseline":
                cmd.append("-test.run=^TestPostgreSQLFinalizationReadContract$/^ReopenOutcomes$")
            run = subprocess.run(cmd, cwd=MODULE, env=env, text=True, capture_output=True, timeout=150)
            (out / "tests.jsonl").write_text(run.stdout)
            (out / "tests-stderr.txt").write_text(run.stderr)
            events = [json.loads(line) for line in run.stdout.splitlines()]
            report["test"] = {"command": cmd, **check_events(events, run.returncode, run.stderr, args.variant)}
            if args.variant != "baseline":
                report["expected_rejection"] = True
            report["accepted"] = True
    except Exception as exc:
        report["error"] = repr(exc)
    finally:
        report["cleanup"] = stand.down()
        report["commands"] = stand.commands
        report["sources_after"] = sources()
        report["sources_unchanged"] = before == report["sources_after"]
        report["seconds"] = time.monotonic() - started
        report["host_suspended"] = abs((time.time() - wall) - report["seconds"]) > 5
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ["accepted", "error", "cleanup", "seconds"]}), flush=True)
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
