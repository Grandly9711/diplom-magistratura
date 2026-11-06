#!/usr/bin/env python3
"""Check 009 preflight rollback on owned disposable 007/008 templates.

Usage: python3 -I -B install_probe.py <repository root> <new output directory>.
This is installation metadata evidence, not a runtime or cryptographic test.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

root, out = [Path(v).resolve() for v in sys.argv[1:]]
spec = importlib.util.spec_from_file_location("scoped_install", root / "conformance/operationstore/postgresql/release_scope.py")
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)
base, ad, authority = scope.base, scope.ad, scope.authority
out.mkdir(parents=True, exist_ok=False)
stand = scope.finalize.Stand(out)
report = {"accepted": False, "sources_before": scope.sources(), "cases": []}
try:
    stand.up()
    report["postgres_version"] = stand.version
    ad.install(stand, "no_authority", ad.MIGRATION.read_text())
    authority.install(stand, "has_intent", authority.MIGRATION.read_text())
    stand.run(stand.psql("has_intent", "admit_intake_a"), scope.intent_statement(base.AUTHORIZATION))
    for database, message in [("no_authority", "release scope requires authority 008"),
                              ("has_intent", "release scope requires no admitted intents")]:
        before = stand.script(database, "SELECT encode(sha256(prosrc::bytea),'hex') FROM pg_proc WHERE oid='pipeline_admission.check_guard(pipeline_audit.guard_decisions)'::regprocedure;")
        run = subprocess.run(stand.psql(database), input=scope.MIGRATION.read_text(), text=True, capture_output=True, timeout=60)
        (out / (database+".log")).write_text(run.stdout+run.stderr)
        base.require(run.returncode == 3 and "23514" in run.stderr and message in run.stderr,
                     "wrong scoped release installation refusal")
        base.require(stand.script(database, "SELECT to_regprocedure('pipeline_admission.require_scoped_release(uuid,uuid,text)') IS NULL;").strip() == "t",
                     "refused installation published helper")
        after = stand.script(database, "SELECT encode(sha256(prosrc::bytea),'hex') FROM pg_proc WHERE oid='pipeline_admission.check_guard(pipeline_audit.guard_decisions)'::regprocedure;")
        base.require(before == after, "refused installation changed Guard")
        report["cases"].append({"database": database, "accepted": True, "exit_code": 3, "sqlstate": "23514"})
    report["accepted"] = True
except Exception as error:
    report["error"] = type(error).__name__+": "+str(error)
finally:
    report["cleanup"] = stand.down()
    report["sources_after"] = scope.sources()
    report["sources_unchanged"] = report["sources_before"] == report["sources_after"]
    report["accepted"] &= report["cleanup"] and report["sources_unchanged"]
    (out / "run.json").write_text(json.dumps(report, indent=2)+"\n")
    (out / "commands.json").write_text(json.dumps(stand.commands, indent=2)+"\n")
print(json.dumps({k:report.get(k) for k in ["accepted","error","cleanup","sources_unchanged"]}))
raise SystemExit(0 if report["accepted"] else 1)
