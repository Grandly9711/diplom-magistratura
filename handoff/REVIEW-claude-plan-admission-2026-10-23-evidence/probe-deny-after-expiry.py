"""Can the Guard record `deny` for a proposed Attempt after the authorization expired? Claude review trace; usage: python3 -I -B probe-deny-after-expiry.py <repository root> <new output directory>"""
import importlib.util, json, sys, time, uuid
from pathlib import Path
root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
spec = importlib.util.spec_from_file_location("au", root / "conformance/operationstore/postgresql/admission_authority.py")
au = importlib.util.module_from_spec(spec); spec.loader.exec_module(au)
ad, base, finalize, sql = au.ad, au.base, au.finalize, au.sql
out.mkdir(parents=True, exist_ok=False)
stand, result = finalize.Stand(out), {}
try:
    stand.up(); au.install(stand, "tpl", au.MIGRATION.read_text())
    c = base.Case(stand, "tpl", "deny")
    args = au.release_args(c, expiry=c.admin.value("SELECT clock_timestamp()+interval '4 seconds';"))
    c.connect("admit_authorizer_a").value(au.release_command(args))
    f = au.ArtifactFlow.__new__(au.ArtifactFlow); f.authorization, f.artifact = args["id"], args["artifact"]
    ad.Flow.__init__(f, c, guard=False)
    f.observer.value(sql("observe_admitted_item", f.pid, 0, f.osid, f.oid, "missing", "trusted", 600000))
    time.sleep(5)
    s, _ = f.guard.call(sql("record_admitted_guard", f.aid, f.oid, f.gid, "deny", "authorization_expired", 600000))
    result = {"guard_deny_after_expiry": s, "error": f.guard.error,
              "attempt": c.admin.value(f"SELECT state FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")}
    c.dispose()
finally:
    result["cleanup"] = stand.down()
print(json.dumps(result))
