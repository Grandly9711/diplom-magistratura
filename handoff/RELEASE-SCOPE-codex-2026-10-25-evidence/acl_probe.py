#!/usr/bin/env python3
"""Expose/check direct legacy helper grants and defaults during the 009 move.

Usage: acl_probe.py <repo root> <new output> <exposed|denied>.
Only an owned disposable template is touched; no external database is accepted.
"""
import importlib.util
import json
from pathlib import Path
import sys
import uuid

root, out = [Path(v).resolve() for v in sys.argv[1:3]]
expected = sys.argv[3]
assert expected in ("exposed", "denied")
spec = importlib.util.spec_from_file_location("scope_acl", root / "conformance/operationstore/postgresql/release_scope.py")
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)
base = scope.base
out.mkdir(parents=True, exist_ok=False)
stand = scope.finalize.Stand(out)
report = {"accepted": False, "mode": expected, "sources_before": scope.sources(), "cases": []}
(out / "migration.sql.snapshot").write_bytes(scope.MIGRATION.read_bytes())
try:
    stand.up()
    scope.authority.install(stand, "acl_template", scope.authority.MIGRATION.read_text())
    stand.script("acl_template", """GRANT USAGE ON SCHEMA pipeline_admission TO admit_coordinator_a;
      GRANT EXECUTE ON FUNCTION pipeline_api.manage_admission_epoch(uuid,bigint,text,text,integer) TO admit_coordinator_a;
      ALTER DEFAULT PRIVILEGES GRANT INSERT ON TABLES TO admit_coordinator_a;""")
    stand.script("acl_template", scope.MIGRATION.read_text())
    for name in ["legacy_helper", "default_table"]:
        c = base.Case(stand, "acl_template", name)
        try:
            co = c.connect("admit_coordinator_a")
            if name == "legacy_helper":
                query = scope.sql("manage_platform_epoch_v1", str(uuid.uuid4()), 1, "advance", "legacy-exec", 60000).replace("pipeline_api.", "pipeline_admission.")
            else:
                query = "INSERT INTO pipeline_admission.platform_coordinators(login) VALUES('admit_coordinator_a');"
            state, _ = co.call(query)
            base.require(state == ("00000" if expected == "exposed" else "42501"), "unexpected direct ACL outcome: "+state)
            if expected == "exposed" and name == "default_table":
                co.value(scope.sql("manage_admission_epoch", str(uuid.uuid4()), 1, "advance", "self-registered", 60000))
            report["cases"].append({"name": name, "sqlstate": state, "accepted": True})
            (out / (name+".sessions.json")).write_text(json.dumps(c.transcript, indent=2)+"\n")
        finally:
            c.dispose()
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
