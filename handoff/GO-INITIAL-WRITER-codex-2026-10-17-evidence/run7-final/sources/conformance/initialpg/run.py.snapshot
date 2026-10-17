#!/usr/bin/env python3
"""Run the initial Go writer on an owned, pinned, disposable PostgreSQL.

No external endpoint, ports, mounts, downloads or runtime fixture authority.
Preserves Go race/test2json receipts and source bytes, including rejected runs.
Explicit variants must fail their exact semantic test, never setup or a SKIP.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
MODULE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("initial_projection", ROOT / "conformance/finalizationstore/postgresql/projection.py")
projection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(projection)
base = projection.base
WRITER = ROOT / "internal/adapters/postgresql/initialwriter/writer.go"
VARIANTS = {
    "inherit_read_only": ("\"SET TRANSACTION READ WRITE\",", "", "Create", "valid write failed:", "PWC01"),
    "without_sync_profile": ("SET LOCAL synchronous_commit=on", "SET LOCAL synchronous_commit=off", "Create", "valid write failed:", "PWC01"),
    "ignore_commit_error": ('return fmt.Errorf("initial write commit: %w: %w", ErrUnconfirmed, err)', "return nil", "AfterCommitError", "lost completion failure: <nil>", ""),
}


def sources():
    files = [ROOT / "go.mod", Path(__file__), MODULE / "go.mod", MODULE / "go.sum", projection.AUTHORITY,
             ROOT / "conformance/finalizationstore/postgresql/projection.sql", Path(spec.origin), Path(projection.TRANSPORT),
             ROOT / "conformance/writecontext/kernel.sql", ROOT / "conformance/initialattempt/writer.sql"]
    for directory in ["internal/aprime", "internal/adapters/postgresql/finalizationcodec", "internal/adapters/postgresql/finalizationreader",
                      "internal/adapters/postgresql/initialwriter", "conformance/initialattempt/fixture", "conformance/initialpg"]:
        files.extend((ROOT / directory).rglob("*.go"))
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(files))}


def validate(events, code, stderr, variant):
    passed = [e["Test"] for e in events if e.get("Action") == "pass" and "Test" in e]
    failed = [e.get("Test", "package") for e in events if e.get("Action") == "fail"]
    skipped = [e.get("Test", "package") for e in events if e.get("Action") == "skip"]
    output = "".join(e.get("Output", "") for e in events) + stderr
    if any(x in output for x in ["panic:", "DATA RACE", "test timed out", "disposable marker", "fixture setup:"]):
        raise base.SetupFailure("harness failure cannot be acceptance")
    if variant == "baseline":
        base.require(code == 0 and len(passed) == 14 and not failed and not skipped, "live Go initial contract failed")
        base.require("TestInitialWriterPostgreSQL" in passed, "missing parent receipt")
    else:
        _, _, case, message, sqlstate = VARIANTS[variant]
        base.require(code == 1 and not passed and not skipped and sorted(failed) == sorted([
            "TestInitialWriterPostgreSQL/" + case, "TestInitialWriterPostgreSQL", "package"]), "wrong negative test inventory")
        base.require(message in output and (not sqlstate or "SQLSTATE " + sqlstate in output), "wrong negative reason")
    return {"exit_code": code, "pass": passed, "fail": failed, "skip": skipped}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--variant", choices=["baseline", *VARIANTS], default="baseline")
    args = p.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = sources()
    for path in before:
        dest = out / "sources" / (path + ".snapshot")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / path).read_bytes())
    stand = base.Stand(out)
    report = {"accepted": False, "base": "974b198", "variant": args.variant, "sources_before": before, "image": base.IMAGE}
    start, wall = time.monotonic(), time.time()
    env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache", GOMODCACHE="/tmp/aprime-pg-modcache", GOPATH="/tmp/aprime-pg-gopath")
    try:
        with tempfile.TemporaryDirectory(prefix="aprime-initialpg-") as temp:
            temp = Path(temp)
            def build(command, cwd, name):
                run = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
                report[name] = {"command": command, "exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr}
                if run.returncode:
                    raise base.SetupFailure(name + " failed")
            helper, binary = temp / "fixture", temp / "initialpg.test"
            build(["go", "build", "-buildvcs=false", "-o", str(helper), "./conformance/initialattempt/fixture"], ROOT, "fixture_build")
            build([str(helper), "-mode", "generate", "-dir", str(out / "fixtures")], ROOT, "generate")
            command = ["go", "test", "-c", "-race", "-buildvcs=false", "-o", str(binary), "."]
            if args.variant != "baseline":
                old, new, *_ = VARIANTS[args.variant]
                text = WRITER.read_text()
                base.require(text.count(old) == 1, "mutation anchor changed")
                changed = out / "writer.go.snapshot"
                changed.write_text(text.replace(old, new))
                overlay = temp / "overlay.json"
                overlay.write_text(json.dumps({"Replace": {str(WRITER): str(changed)}}))
                command.insert(2, "-overlay=" + str(overlay))
                report["mutation"] = {"old": old, "new": new, "sha256": hashlib.sha256(changed.read_bytes()).hexdigest()}
            build(command, MODULE, "test_build")
            report["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
            report["go_version"] = subprocess.check_output(["go", "version"], text=True).strip()
            modules = subprocess.run(["go", "list", "-m", "-json", "all"], cwd=MODULE, env=env, capture_output=True, text=True, timeout=30)
            base.require(modules.returncode == 0, "module inventory failed")
            (out / "modules.jsonl").write_text(modules.stdout)
            stand.up()
            report["postgres_version"], report["container"] = stand.version, stand.name
            token = uuid.uuid4().hex
            stand.script("postgres", "CREATE TABLE public.aprime_initial_stand(token text NOT NULL); INSERT INTO public.aprime_initial_stand VALUES('" + token + "'); CREATE DATABASE a_prime_test_initial_go_template;")
            for path in [projection.AUTHORITY, ROOT / "conformance/finalizationstore/postgresql/projection.sql", ROOT / "conformance/writecontext/kernel.sql", ROOT / "conformance/initialattempt/writer.sql"]:
                stand.script("a_prime_test_initial_go_template", path.read_text())
            descriptors = {d["Name"]: d for d in json.loads((out / "fixtures/descriptors.json").read_text())}
            seed = "BEGIN;"
            roles = {"create": "initial_main", "update": "initial_update", "foreign": "initial_foreign"}
            for name, d in descriptors.items():
                doc = json.loads((out / "fixtures" / (name + ".json")).read_text())
                seed += "".join(projection.insert("read_core." + table, row) for table, row in projection.rows(doc))
            seed += "UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '1 hour';"
            for role, name, grant in [(r, n, True) for n, r in roles.items()] + [("initial_no_write", "create", False)]:
                k = descriptors[name]["Key"]
                s = k["Scope"]
                seed += "CREATE ROLE " + role + " LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader,initial_attempt_writer TO " + role + ";"
                seed += "ALTER ROLE " + role + " SET default_transaction_read_only=on; ALTER ROLE " + role + " SET default_transaction_isolation='serializable'; ALTER ROLE " + role + " SET synchronous_commit=off;"
                seed += "INSERT INTO read_security.principals VALUES(" + projection.literal(role) + "::regrole::oid," + projection.literal(k["WorkerID"]) + ");"
                values = projection.literal(role) + "::regrole::oid," + ",".join(projection.literal(s[n]) for n in ["ControlDomainID", "PlacementID", "CoordinationID"])
                seed += "INSERT INTO read_security.scope_grants VALUES(" + values + ");"
                if grant:
                    seed += "INSERT INTO read_security.write_scope_grants VALUES(" + values + ");"
            stand.script("a_prime_test_initial_go_template", seed + "COMMIT;")
            stand.run(["docker", "cp", str(binary), stand.name + ":/tmp/initialpg.test"])
            stand.run(["docker", "cp", str(out / "fixtures"), stand.name + ":/tmp/initial-fixtures"])
            command = ["go", "tool", "test2json", "-t", "-p", "pipeline-tool/conformance/initialpg", "docker", "exec",
                       "-e", "APRIME_INITIAL_DISPOSABLE=true", "-e", "APRIME_INITIAL_TOKEN=" + token, "-e", "GORACE=atexit_sleep_ms=0",
                       stand.name, "/tmp/initialpg.test", "-test.v=test2json", "-test.count=1", "-test.timeout=90s"]
            if args.variant != "baseline":
                command.append("-test.run=^TestInitialWriterPostgreSQL$/^" + VARIANTS[args.variant][2] + "$")
            run = subprocess.run(command, cwd=MODULE, env=env, capture_output=True, text=True, timeout=120)
            (out / "tests.jsonl").write_text(run.stdout)
            (out / "tests-stderr.txt").write_text(run.stderr)
            events = [json.loads(line) for line in run.stdout.splitlines()]
            report["test"] = {"command": command, "exit_code": run.returncode}
            report["test"].update(validate(events, run.returncode, run.stderr, args.variant))
            report["accepted"] = True
    except Exception as exc:
        report["error"] = repr(exc)
    finally:
        report["cleanup"], report["commands"] = stand.down(), stand.commands
        report["sources_after"] = sources()
        report["sources_unchanged"] = before == report["sources_after"]
        report["seconds"] = time.monotonic() - start
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 5
        report["accepted"] &= report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ["accepted", "variant", "error", "cleanup", "seconds", "host_suspended"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
