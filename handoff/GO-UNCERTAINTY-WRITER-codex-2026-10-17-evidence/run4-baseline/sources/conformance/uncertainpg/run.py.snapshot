#!/usr/bin/env python3
"""Run the uncertainty Go writer on an owned, pinned, disposable PostgreSQL.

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
import re
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
MODULE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("uncertainty_projection", ROOT / "conformance/finalizationstore/postgresql/projection.py")
projection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(projection)
base = projection.base
WRITER = ROOT / "internal/adapters/postgresql/uncertaintywriter/writer.go"
CASES = ["Create", "Update", "ForeignDomain", "Closed", "Cancelled", "Superseded", "Replay", "ForeignLOGIN", "NoWriteACL", "StaleCAS", "Expired", "ReplacedClaim", "NewClaim", "JournalFailure", "BeforeCommitError", "AfterCommitError", "CancelAfterCommit", "DeferredCommitError", "CancelDuringCall", "WrongParent", "Retired"]
VARIANTS = {
    "inherit_read_only": ('"SET TRANSACTION READ WRITE",', "", "Create", "valid uncertainty write failed:", "PDU01"),
    "without_sync_profile": ("SET LOCAL synchronous_commit=on", "SET LOCAL synchronous_commit=off", "Create", "valid uncertainty write failed:", "PDU01"),
    "ignore_commit_error": ('return fmt.Errorf("uncertainty write commit: %w: %w", ErrUnconfirmed, err)', "return nil", "AfterCommitError", "lost completion failure: <nil>", ""),
    "wrong_attempt_cas": ('in.AttemptID, in.ExpectedAttemptVersion)', 'in.AttemptID, in.ExpectedEffectVersion)', "Create", "valid uncertainty write failed:", "PDU03"),
    "ignore_after_commit_cancel": ('return fmt.Errorf("uncertainty write after commit: %w: %w", ErrUnconfirmed, err)', "return nil", "CancelAfterCommit", "lost completion failure: <nil>", ""),
}


def sources():
    files = [ROOT / "go.mod", Path(__file__), MODULE / "go.mod", MODULE / "go.sum", projection.AUTHORITY,
             ROOT / "conformance/finalizationstore/postgresql/projection.sql", Path(spec.origin), Path(projection.TRANSPORT),
             ROOT / "conformance/writecontext/kernel.sql", ROOT / "conformance/initialattempt/writer.sql", ROOT / "conformance/uncertainattempt/writer.sql", ROOT / "conformance/attemptpg/reader.sql"]
    for directory in ["internal/aprime", "internal/adapters/postgresql/finalizationcodec", "internal/adapters/postgresql/attemptreader",
                      "internal/adapters/postgresql/uncertaintywriter", "conformance/initialattempt/fixture", "conformance/uncertainattempt/fixture", "conformance/uncertainpg"]:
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
        base.require(code == 0 and sorted(passed) == sorted(["TestUncertaintyWriterPostgreSQL"] + ["TestUncertaintyWriterPostgreSQL/" + c for c in CASES]) and not failed and not skipped, "live Go uncertainty contract failed")
        base.require("TestUncertaintyWriterPostgreSQL" in passed, "missing parent receipt")
    else:
        _, _, case, message, sqlstate = VARIANTS[variant]
        base.require(code == 1 and not passed and not skipped and sorted(failed) == sorted([
            "TestUncertaintyWriterPostgreSQL/" + case, "TestUncertaintyWriterPostgreSQL", "package"]), "wrong negative test inventory")
        base.require(message in output and (not sqlstate or "SQLSTATE " + sqlstate in output), "wrong negative reason")
    if variant == "baseline":
        base.require(output.count("confirmed cancellation barrier holder=") == 1, "cancellation barrier missing")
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
    report = {"accepted": False, "base": "5735b4f", "variant": args.variant, "sources_before": before, "image": base.IMAGE}
    start, wall = time.monotonic(), time.time()
    env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache", GOMODCACHE="/tmp/aprime-pg-modcache", GOPATH="/tmp/aprime-pg-gopath")
    try:
        with tempfile.TemporaryDirectory(prefix="aprime-uncertainpg-") as temp:
            temp = Path(temp)
            def build(command, cwd, name):
                run = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
                report[name] = {"command": command, "exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr}
                if run.returncode:
                    raise base.SetupFailure(name + " failed")
            helper, binary = temp / "fixture", temp / "uncertainpg.test"
            uncertainty = temp / "uncertainty-fixture"
            build(["go", "build", "-buildvcs=false", "-o", str(helper), "./conformance/initialattempt/fixture"], ROOT, "fixture_build")
            build([str(helper), "-mode", "generate", "-dir", str(out / "initial-fixtures")], ROOT, "initial_generate")
            build(["go", "build", "-buildvcs=false", "-o", str(uncertainty), "./conformance/uncertainattempt/fixture"], ROOT, "uncertainty_build")
            build([str(uncertainty), "-mode", "generate", "-input", str(out / "initial-fixtures"), "-output", str(out / "fixtures")], ROOT, "generate")
            (out / "fixtures/descriptors.json").write_bytes((out / "initial-fixtures/descriptors.json").read_bytes())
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
            stand.script("postgres", "CREATE TABLE public.aprime_uncertainty_stand(token text NOT NULL); INSERT INTO public.aprime_uncertainty_stand VALUES('" + token + "'); CREATE DATABASE a_prime_test_uncertainty_go_template;")
            for path in [projection.AUTHORITY, ROOT / "conformance/finalizationstore/postgresql/projection.sql", ROOT / "conformance/writecontext/kernel.sql", ROOT / "conformance/initialattempt/writer.sql", ROOT / "conformance/uncertainattempt/writer.sql", ROOT / "conformance/attemptpg/reader.sql"]:
                stand.script("a_prime_test_uncertainty_go_template", path.read_text())
            descriptors = {d["Name"]: d for d in json.loads((out / "fixtures/descriptors.json").read_text())}
            seed = "BEGIN;"
            roles = {"create": "uncertain_main", "update": "uncertain_update", "foreign": "uncertain_foreign"}
            for name, d in descriptors.items():
                doc = json.loads((out / "fixtures" / (name + "-executing.json")).read_text())
                seed += "".join(projection.insert("read_core." + table, row) for table, row in projection.rows(doc))
            seed += "UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '1 hour';"
            enrollment = [(r, n, True, True) for n, r in roles.items()] + [("uncertain_no_write", "create", True, False), ("uncertain_recovery", "create", True, True)]
            enrollment += [("uncertain_read_" + label, name, False, False) for label, name in [("main", "create"), ("update", "update"), ("foreign", "foreign"), ("recovery", "create")]]
            for role, name, execute, grant in enrollment:
                k = descriptors[name]["Key"]
                s = k["Scope"]
                seed += "CREATE ROLE " + role + " LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader TO " + role + ";"
                if execute:
                    seed += "GRANT uncertainty_writer TO " + role + ";"
                seed += "ALTER ROLE " + role + " SET default_transaction_read_only=on; ALTER ROLE " + role + " SET default_transaction_isolation='serializable'; ALTER ROLE " + role + " SET synchronous_commit=off;"
                worker = "recovery-worker" if role.endswith("recovery") else k["WorkerID"]
                seed += "INSERT INTO read_security.principals VALUES(" + projection.literal(role) + "::regrole::oid," + projection.literal(worker) + ");"
                values = projection.literal(role) + "::regrole::oid," + ",".join(projection.literal(s[n]) for n in ["ControlDomainID", "PlacementID", "CoordinationID"])
                seed += "INSERT INTO read_security.scope_grants VALUES(" + values + ");"
                if grant:
                    seed += "INSERT INTO read_security.write_scope_grants VALUES(" + values + ");"
            stand.script("a_prime_test_uncertainty_go_template", seed + "COMMIT;")
            # Query the actually installed server bodies and ACLs, not only the
            # intended source files. Every case clones this same template.
            receipts = json.loads(stand.script("a_prime_test_uncertainty_go_template", "SELECT jsonb_agg(jsonb_build_object('name',p.proname,'body_hex',encode(convert_to(p.prosrc,'UTF8'),'hex'),'owner',p.proowner::regrole::text,'definer',p.prosecdef,'volatility',p.provolatile,'config',p.proconfig,'public_execute',EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),'writer_execute',has_function_privilege('uncertainty_writer',p.oid,'EXECUTE'),'reader_execute',has_function_privilege('read_kernel_reader',p.oid,'EXECUTE')) ORDER BY p.proname) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE (n.nspname='write_api' AND p.proname IN ('lock_uncertainty_context','record_dispatch_uncertainty')) OR (n.nspname='read_api' AND p.proname='load_attempt_document');"))
            installed = (ROOT / "conformance/uncertainattempt/writer.sql").read_text() + (ROOT / "conformance/attemptpg/reader.sql").read_text()
            bodies = {n: b for n, b in re.findall(r"CREATE OR REPLACE FUNCTION (?:write_api|read_api)\.(\w+)\(.*? AS \$\$(.*?)\$\$;", installed, re.S)}
            base.require(len(receipts) == len(bodies) == 3, "server receipt inventory differs")
            for receipt in receipts:
                body = bytes.fromhex(receipt.pop('body_hex'))
                name = receipt['name']
                base.require(body.decode() == bodies[name] and receipt['owner'] == 'read_kernel_owner' and receipt['definer'] and
                             receipt['config'] == ['search_path=pg_catalog, pg_temp'] and not receipt['public_execute'] and
                             receipt['volatility'] == ('s' if name == 'load_attempt_document' else 'v') and
                             receipt['writer_execute'] == (name == 'record_dispatch_uncertainty') and
                             receipt['reader_execute'] == (name == 'load_attempt_document'), 'server function receipt differs')
                receipt['body_sha256'] = hashlib.sha256(body).hexdigest()
            (out / 'function-receipts.json').write_text(json.dumps(receipts, indent=2) + '\n')
            stand.run(["docker", "cp", str(binary), stand.name + ":/tmp/uncertainpg.test"])
            stand.run(["docker", "cp", str(out / "fixtures"), stand.name + ":/tmp/uncertainty-fixtures"])
            command = ["go", "tool", "test2json", "-t", "-p", "pipeline-tool/conformance/uncertainpg", "docker", "exec",
                       "-e", "APRIME_UNCERTAINTY_DISPOSABLE=true", "-e", "APRIME_UNCERTAINTY_TOKEN=" + token, "-e", "GORACE=atexit_sleep_ms=0",
                       stand.name, "/tmp/uncertainpg.test", "-test.v=test2json", "-test.count=1", "-test.timeout=90s"]
            if args.variant != "baseline":
                command.append("-test.run=^TestUncertaintyWriterPostgreSQL$/^" + VARIANTS[args.variant][2] + "$")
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
