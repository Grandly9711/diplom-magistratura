#!/usr/bin/env python3
"""Exercise historical Attempt reads through real pgx LOGINs on owned PG.

One disposable pinned container, no external endpoint/network/ports/mounts or
downloads. Operator fixtures, applied function receipts, test2json and source
bytes are retained. Explicit controls must fail exact semantic tests; no SKIP.
"""
import argparse
import copy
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
SQL = MODULE / "reader.sql"
GO = ROOT / "internal/adapters/postgresql/attemptreader/reader.go"
spec = importlib.util.spec_from_file_location("attempt_projection", ROOT / "conformance/finalizationstore/postgresql/projection.py")
projection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(projection)
base = projection.base
CASES = ["Empty", "Proposed", "Update", "MultiUnknown", "Succeeded", "ZeroCompletion", "Expired", "Closed", "Completed", "Retired",
         "ReplacedClaim", "ForeignLOGIN", "ForeignDomain", "WrongScope", "WrongPlan", "MissingEffect", "CorruptHistory", "CommitError", "PrivateTables", "AmbiguousWrite", "Snapshot"]
VARIANTS = {
    "read_write": (GO, "ReadOnly: true", "ReadOnly: false", "Proposed", "valid historical read refused:", "PRA02"),
    "repeatable_read": (GO, "sql.LevelReadCommitted", "sql.LevelRepeatableRead", "Proposed", "valid historical read refused:", "PRA02"),
    "ignore_commit_error": (GO, 'return zero, fmt.Errorf("attempt read finish: %w", err)', "return checked.Snapshot, nil", "CommitError", "read failure returned usable metadata: <nil>", ""),
    "wrong_parent": (SQL, "parent_cluster,p_worker", "'00000000-0000-4000-8000-000000000092'::uuid,p_worker", "ForeignDomain", "valid historical read refused:", "PRA03"),
    "selected_completion": (SQL, "RETURN doc || pg_catalog.jsonb_build_object('record',NULL);", "RETURN doc;", "ZeroCompletion", "valid historical read refused:", "finalizationcodec:"),
    "volatile_wrapper": (SQL, "LANGUAGE plpgsql STABLE SECURITY DEFINER", "LANGUAGE plpgsql VOLATILE SECURITY DEFINER", "Snapshot", "snapshot read lost statement context:", "PRA03"),
}


def sources():
    files = [ROOT / "go.mod", Path(__file__), SQL, MODULE / "go.mod", MODULE / "go.sum", projection.AUTHORITY,
             ROOT / "conformance/finalizationstore/postgresql/projection.sql", Path(spec.origin), Path(projection.TRANSPORT),
             ROOT / "conformance/writecontext/kernel.sql", ROOT / "conformance/initialattempt/writer.sql"]
    for directory in ["internal/aprime", "internal/adapters/postgresql/finalizationcodec", "internal/adapters/postgresql/attemptreader",
                      "internal/adapters/postgresql/initialwriter", "conformance/initialattempt/fixture", "conformance/attemptpg"]:
        files.extend((ROOT / directory).rglob("*.go"))
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(files))}


def validate(events, code, stderr, variant):
    passed = [e["Test"] for e in events if e.get("Action") == "pass" and "Test" in e]
    failed = [e.get("Test", "package") for e in events if e.get("Action") == "fail"]
    skipped = [e.get("Test", "package") for e in events if e.get("Action") == "skip"]
    output = "".join(e.get("Output", "") for e in events) + stderr
    if any(s in output for s in ["panic:", "DATA RACE", "test timed out", "fixture setup:", "disposable marker"]):
        raise base.SetupFailure("test harness failed")
    if variant == "baseline":
        expected = ["TestAttemptReaderPostgreSQL/" + n for n in CASES] + ["TestAttemptReaderPostgreSQL"]
        base.require(code == 0 and sorted(passed) == sorted(expected) and not failed and not skipped, "live Attempt read contract failed")
    else:
        *_, case, message, reason = VARIANTS[variant]
        base.require(code == 1 and not passed and not skipped and sorted(failed) == sorted([
            "TestAttemptReaderPostgreSQL/" + case, "TestAttemptReaderPostgreSQL", "package"]), "wrong control test inventory")
        base.require(message in output and (not reason or reason in output), "wrong control failure reason")
    if variant in ["baseline", "volatile_wrapper"]:
        base.require(output.count("confirmed parent snapshot barrier holder=") == 1, "server snapshot barrier not confirmed")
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
    report = {"accepted": False, "base": "3564c7b", "variant": args.variant, "sources_before": before, "image": base.IMAGE}
    start, wall = time.monotonic(), time.time()
    env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache", GOMODCACHE="/tmp/aprime-pg-modcache", GOPATH="/tmp/aprime-pg-gopath")
    try:
        with tempfile.TemporaryDirectory(prefix="aprime-attemptpg-") as temp:
            temp = Path(temp)
            def run(command, cwd, label):
                r = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
                report[label] = {"command": command, "exit_code": r.returncode, "stdout": r.stdout, "stderr": r.stderr}
                if r.returncode:
                    raise base.SetupFailure(label + " failed")
            initial, helper, binary = temp / "initial", temp / "fixture", temp / "attemptpg.test"
            run(["go", "build", "-buildvcs=false", "-o", str(initial), "./conformance/initialattempt/fixture"], ROOT, "initial_build")
            run([str(initial), "-mode", "generate", "-dir", str(out / "initial-fixtures")], ROOT, "initial_generate")
            run(["go", "build", "-buildvcs=false", "-o", str(helper), "./fixture"], MODULE, "fixture_build")
            run([str(helper), "-input", str(out / "initial-fixtures"), "-output", str(out / "fixtures")], ROOT, "fixture_generate")
            sql = SQL.read_text()
            command = ["go", "test", "-c", "-race", "-buildvcs=false", "-o", str(binary), "."]
            if args.variant != "baseline":
                source, old, new, *_ = VARIANTS[args.variant]
                text = source.read_text()
                base.require(text.count(old) == 1, "control anchor changed")
                changed = out / (source.name + ".snapshot")
                changed.write_text(text.replace(old, new))
                report["mutation"] = {"source": str(source.relative_to(ROOT)), "old": old, "new": new, "sha256": hashlib.sha256(changed.read_bytes()).hexdigest()}
                if source == SQL:
                    sql = changed.read_text()
                else:
                    overlay = temp / "overlay.json"
                    overlay.write_text(json.dumps({"Replace": {str(source): str(changed)}}))
                    command.insert(2, "-overlay=" + str(overlay))
            run(command, MODULE, "test_build")
            report["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
            report["go_version"] = subprocess.check_output(["go", "version"], text=True).strip()
            mods = subprocess.run(["go", "list", "-m", "-json", "all"], cwd=MODULE, env=env, capture_output=True, text=True, timeout=30)
            base.require(mods.returncode == 0, "module inventory failed")
            (out / "modules.jsonl").write_text(mods.stdout)
            stand.up()
            report["postgres_version"], report["container"] = stand.version, stand.name
            token = uuid.uuid4().hex
            stand.script("postgres", "CREATE TABLE public.aprime_attempt_stand(token text NOT NULL); INSERT INTO public.aprime_attempt_stand VALUES('" + token + "'); CREATE DATABASE a_prime_test_attempt_template;")
            for path in [projection.AUTHORITY, ROOT / "conformance/finalizationstore/postgresql/projection.sql", ROOT / "conformance/writecontext/kernel.sql", ROOT / "conformance/initialattempt/writer.sql"]:
                stand.script("a_prime_test_attempt_template", path.read_text())
            stand.script("a_prime_test_attempt_template", sql)
            roles = [("attempt_main", "create", False), ("attempt_update", "update", False), ("attempt_foreign", "foreign", False), ("attempt_new", "create", False), ("attempt_writer", "create", True)]
            for role, _, writer in roles:
                stand.script("postgres", "CREATE ROLE " + role + " LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader" + (",initial_attempt_writer" if writer else "") + " TO " + role + "; ALTER ROLE " + role + " SET default_transaction_read_only=off; ALTER ROLE " + role + " SET default_transaction_isolation='serializable'; ALTER ROLE " + role + " SET synchronous_commit=off;")
            catalog = json.loads((out / "fixtures/catalog.json").read_text())
            base.require([s["Name"] for s in catalog] == CASES, "typed case inventory changed")
            descriptors = {d["Name"]: d for d in json.loads((out / "initial-fixtures/descriptors.json").read_text())}
            receipts = []
            for n, case in enumerate(catalog):
                database = "a_prime_test_attempt_" + str(n)
                stand.script("postgres", "CREATE DATABASE " + database + " TEMPLATE a_prime_test_attempt_template;")
                seed = json.loads((out / "fixtures" / (case["Name"] + ".seed.json")).read_text())
                if case["Name"] == "CorruptHistory":
                    seed["journal"] = []
                # Insert selected fixture first, preserving its closed/retired
                # registration rows against ON CONFLICT on the neighbor seeds.
                primary = "update" if case["Name"] == "Update" else "foreign" if case["Name"] == "ForeignDomain" else "create"
                command = "BEGIN;" + "".join(projection.insert("read_core." + t, row) for t, row in projection.rows(seed))
                for name in descriptors:
                    if name != primary:
                        doc = json.loads((out / "initial-fixtures" / (name + ".json")).read_text())
                        command += "".join(projection.insert("read_core." + t, row) for t, row in projection.rows(doc))
                command += "UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '1 hour';"
                for role, name, writer in roles:
                    d = descriptors[name]
                    k, scope = d["Key"], d["Key"]["Scope"]
                    worker = "new-worker" if role == "attempt_new" else k["WorkerID"]
                    command += "INSERT INTO read_security.principals VALUES(" + projection.literal(role) + "::regrole::oid," + projection.literal(worker) + ");"
                    values = projection.literal(role) + "::regrole::oid," + ",".join(projection.literal(scope[k]) for k in ["ControlDomainID", "PlacementID", "CoordinationID"])
                    command += "INSERT INTO read_security.scope_grants VALUES(" + values + ");"
                    if writer:
                        command += "INSERT INTO read_security.write_scope_grants VALUES(" + values + ");"
                stand.script(database, command + "COMMIT;")
                applied = sql
                if case["Name"] == "Snapshot":
                    applied = sql.replace("-- TEST-HOOK after_parent: a fixture copy alone adds a server barrier.", "PERFORM pg_catalog.pg_advisory_xact_lock(97311,1); -- fixture-only barrier")
                    stand.script(database, applied)
                path = out / ("applied-" + str(n) + ".sql.snapshot")
                path.write_text(applied)
                query = "SELECT jsonb_build_object('body_hex',encode(convert_to(p.prosrc,'UTF8'),'hex'),'owner',p.proowner::regrole::text,'volatility',p.provolatile,'definer',p.prosecdef,'config',p.proconfig,'public_execute',EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),'reader_execute',has_function_privilege('read_kernel_reader',p.oid,'EXECUTE')) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='read_api' AND p.proname='load_attempt_document';"
                raw = stand.script(database, query)
                # Stand.script returns stdout from its psql process.
                receipt = json.loads(raw.strip())
                body = bytes.fromhex(receipt.pop("body_hex"))
                base.require(body.decode() == applied.split("AS $$", 1)[1].split("$$;", 1)[0], "server function body differs")
                base.require(receipt["owner"] == "read_kernel_owner" and receipt["definer"] and receipt["config"] == ["search_path=pg_catalog, pg_temp"] and not receipt["public_execute"] and receipt["reader_execute"], "server function authority differs")
                receipt.update({"case": case["Name"], "body_sha256": hashlib.sha256(body).hexdigest(), "applied": path.name})
                receipts.append(receipt)
            (out / "function-receipts.json").write_text(json.dumps(receipts, indent=2) + "\n")
            stand.run(["docker", "cp", str(binary), stand.name + ":/tmp/attemptpg.test"])
            stand.run(["docker", "cp", str(out / "fixtures"), stand.name + ":/tmp/attempt-fixtures"])
            command = ["go", "tool", "test2json", "-t", "-p", "pipeline-tool/conformance/attemptpg", "docker", "exec", "-e", "APRIME_ATTEMPT_DISPOSABLE=true", "-e", "APRIME_ATTEMPT_TOKEN=" + token, "-e", "GORACE=atexit_sleep_ms=0", stand.name, "/tmp/attemptpg.test", "-test.v=test2json", "-test.count=1", "-test.timeout=90s"]
            if args.variant != "baseline":
                command.append("-test.run=^TestAttemptReaderPostgreSQL$/^" + VARIANTS[args.variant][3] + "$")
            r = subprocess.run(command, cwd=MODULE, env=env, capture_output=True, text=True, timeout=120)
            (out / "tests.jsonl").write_text(r.stdout)
            (out / "tests-stderr.txt").write_text(r.stderr)
            report["test"] = {"command": command, "exit_code": r.returncode}
            report["test"].update(validate([json.loads(l) for l in r.stdout.splitlines()], r.returncode, r.stderr, args.variant))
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
