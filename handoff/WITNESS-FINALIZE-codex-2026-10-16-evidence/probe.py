#!/usr/bin/env python3
"""Author's supplemental install/ACL/null-input probe in a new disposable store.

No target argument, network or production connection. Original finalization
run inputs stay untouched; the resulting probe directory preserves its own
script, runtime sources, transcript and cleanup outcome.
"""

import importlib.util
import json
from pathlib import Path
import subprocess
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location("finalize_probe", ROOT / "conformance/operationstore/postgresql/finalize.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
out = HERE / "probe"
out.mkdir(exist_ok=False)
stand = m.Stand(out)
result = {"accepted": False, "sources_before": m.sources(), "probe_sha256": m.base.digest(Path(__file__))}
wall, mono = time.time(), time.monotonic()
case = None
try:
    stand.up()
    result["postgres_version"], result["container"] = stand.version, stand.name
    stand.database("tpl_old", None)
    case = m.base.Case(stand, "tpl_old", "preflight")
    p = subprocess.run(stand.psql(case.database), input=m.MIGRATION.read_text(), text=True, capture_output=True, timeout=30)
    (out / "preflight.log").write_text(p.stdout + p.stderr)
    assert p.returncode == 3 and "23514" in p.stderr and "finalization installation requires empty attempts" in p.stderr
    assert case.admin.value("SELECT coalesce(to_regprocedure('pipeline_api.finalize_witness_attempt(uuid,text,bigint,uuid)')::text,'absent');") == "absent"
    assert case.admin.value("SELECT coalesce(to_regclass('pipeline_audit.witness_finalizations')::text,'absent');") == "absent"
    result["populated_install"] = {"exit_code": p.returncode, "ddl_rolled_back": True}
    (out / "preflight-sessions.json").write_text(json.dumps(case.transcript, indent=2) + "\n")
    case.dispose()
    case = None

    stand.database("tpl_new", m.MIGRATION.read_text())
    case = m.base.Case(stand, "tpl_new", "acl-null")
    for signature, expected in [
        ("pipeline_api.finalize_witness_attempt(uuid,text,bigint,uuid)", "pipeline_owner|t|search_path=pg_catalog, pg_temp"),
        ("pipeline_core.require_witness_finalize_api()", "pipeline_owner|f|search_path=pg_catalog")]:
        assert case.admin.value("SELECT pg_get_userbyid(proowner),prosecdef,array_to_string(proconfig,',') "
                                f"FROM pg_proc WHERE oid='{signature}'::regprocedure;") == expected
    assert case.admin.value("SELECT has_table_privilege('pipeline_auditor','pipeline_audit.witness_finalizations','SELECT') "
                            "AND has_table_privilege('pipeline_backup','pipeline_audit.witness_finalizations','SELECT');") == "t"
    a = m.prepared(case)
    proof = m.proof(case, a)
    before = m.snapshot(case, a)
    for attempt, selected in [(a, None), ({"attempt": None}, proof)]:
        case.controller.expect(m.call(attempt, selected), "22023", "bounded version", "null UUID input accepted")
    assert m.snapshot(case, a) == before
    result["function_profiles_checked"], result["null_uuid_cases"] = 2, 2
    (out / "acl-null-sessions.json").write_text(json.dumps(case.transcript, indent=2) + "\n")
    result["accepted"] = True
except Exception as exc:
    result["failure_type"], result["failure"] = type(exc).__name__, str(exc)
finally:
    if case:
        case.dispose()
    result["cleanup"] = stand.down()
    result["sources_after"] = m.sources()
    result["sources_unchanged"] = result["sources_before"] == result["sources_after"]
    result["wall_seconds"], result["monotonic_seconds"] = time.time() - wall, time.monotonic() - mono
    result["host_suspended"] = abs(result["wall_seconds"] - result["monotonic_seconds"]) > 60
    result["accepted"] = bool(result["accepted"] and result["cleanup"] and result["sources_unchanged"] and not result["host_suspended"])
    (out / "probe.py").write_bytes(Path(__file__).read_bytes())
    (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    (out / "run.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({key: result.get(key) for key in ["accepted", "failure", "cleanup", "monotonic_seconds"]}))
raise SystemExit(0 if result["accepted"] else 1)
