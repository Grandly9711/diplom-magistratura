#!/usr/bin/env python3
"""Adversarial self-review of K24; explicit boundary cases beyond its main suite.

Run by the test operator on a fresh isolated PG container. This is the author's
second review pass, not an independent agent's acceptance. No real credentials
or Kubernetes sessions are involved. Sources and cleanup must remain verified.
"""
import argparse
import json
from pathlib import Path
import runpy
import time

ROOT = Path(__file__).resolve().parents[2]
M = runpy.run_path(str(ROOT / "conformance/dispatchgate/postgresql/check_suspender.py"), run_name="fixture")


def exercise(c, expect_legacy_dates):
    s = c.connect("gate_suspender")
    # Login identity must survive SET ROLE; private helpers must have no EXECUTE.
    s.ok("SET ROLE aprime_gate_suspender;")
    s.ok("SET search_path=pg_temp,public;")
    s.ok("CREATE TEMP TABLE gates(stage text); INSERT INTO gates VALUES ('open');")
    s.ok("CREATE TEMP TABLE principals(login text,purpose text);")
    private = c.admin.value("""SELECT jsonb_build_object(
      'validator',has_function_privilege('gate_suspender','aprime_gate.valid_mismatch_observation(uuid,jsonb)','EXECUTE'),
      'authority',has_function_privilege('gate_suspender','aprime_gate.require_suspender(uuid,uuid)','EXECUTE'),
      'private_schema',has_schema_privilege('gate_suspender','aprime_gate','USAGE'));""")
    assert private == {"validator":False,"authority":False,"private_schema":False}
    before = c.snapshot(), M["records"](c)
    s.expect("SET SESSION AUTHORIZATION gate_platform;", "42501", "suspender impersonated platform")
    s.ok("BEGIN ISOLATION LEVEL REPEATABLE READ;")
    s.expect(M["suspend"](c), "PGA01", "unsupported isolation admitted")
    s.ok("ROLLBACK;")
    M["unchanged"](c,before,"bad profile or impersonation changed state")
    dates = []
    for index, timestamp in enumerate(["2026-10-16T24:00:00Z", "2026-10-16T00:00:60Z"]):
        payload = M["observation"](c); payload["observed_at"] = timestamp
        before = c.snapshot(), M["records"](c)
        state, rows = s.call(M["suspend"](c,payload,"date-"+str(index)))
        assert state == ("00000" if expect_legacy_dates else "PGA01"), (timestamp,state,rows)
        if not expect_legacy_dates: M["unchanged"](c,before,"bad date changed gate/history")
        dates.append({"timestamp":timestamp,"sqlstate":state})
    receipt = s.value(M["suspend"](c,request="valid-in-shadowed-path"))
    assert c.snapshot()["gate"]["stage"] == "suspended_untrusted"
    # PostgreSQL/jsonb key order is irrelevant to logical exact replay.
    payload = dict(reversed(list(M["observation"](c).items())))
    assert s.value(M["suspend"](c,payload,"valid-in-shadowed-path")) == receipt
    c.admin.ok(f"UPDATE aprime_gate.gates SET gate_version=9223372036854775807 WHERE {c.where()};")
    before = c.snapshot(), M["records"](c)
    s.expect(M["suspend"](c,request="exhausted"),"PGA01","version overflow admitted incident")
    assert s.value(M["suspend"](c,request="valid-in-shadowed-path")) == receipt
    M["unchanged"](c,before,"overflow or historical replay changed state")
    return {"private_acl":private,"timestamp_cases":dates,"set_role_and_temp_shadowing":True,
            "session_authorization_denied":True,"repeatable_read_denied":True,
            "json_key_order_replay":True,"counter_exhaustion_denied_and_replay_retained":True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--expect-legacy-dates",action="store_true")
    args = parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    stand,c = M["Stand"](out),None
    result={"accepted":False,"sources_before":M["sources"](),"expect_legacy_dates":args.expect_legacy_dates}
    wall,mono=time.time(),time.monotonic()
    try:
        stand.up();stand.database("gate_self_review",(M["SQL"] / "002_suspender.sql").read_text())
        c=M["Case"](stand,"gate_self_review","self_review")
        result.update(exercise(c,args.expect_legacy_dates));result["postgres_version"]=stand.version;result["accepted"]=True
    except Exception as exc:result.update(failure_type=type(exc).__name__,failure=str(exc))
    finally:
        if c:c.dispose();(out/"sessions.json").write_text(json.dumps(c.transcript,indent=2)+"\n")
        result["cleanup"]=stand.down();result["sources_after"]=M["sources"]()
        result["wall_seconds"],result["monotonic_seconds"]=time.time()-wall,time.monotonic()-mono
        result["host_suspended"]=abs(result["wall_seconds"]-result["monotonic_seconds"])>60
        result["accepted"]=bool(result["accepted"] and result["cleanup"] and not result["host_suspended"] and result["sources_before"]==result["sources_after"])
        (out/"commands.json").write_text(json.dumps(stand.commands,indent=2)+"\n")
        (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:result.get(k) for k in ["accepted","timestamp_cases","failure","cleanup"]}),flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__=="__main__":main()
