#!/usr/bin/env python3
"""Test peer-suite sensitivity on isolated SQL copies; never edit reviewed files.

For each missing negative case, the real migration must refuse the operation;
one weakened copy must accept it while still passing all 14 peer GREEN cases.
This demonstrates a coverage gap, not a bypass in the unchanged migration.
"""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import runpy
import time

ROOT = Path(__file__).resolve().parents[2]
MODULE = runpy.run_path(str(ROOT / "conformance/operationstore/postgresql/check.py"), run_name="peer_fixture")


def counterexample(case, kind, should_accept):
    a = case.attempt()
    case.walk(a, "reserved", "executing", "verifying")
    if kind == "terminal_immutable":
        case.evidence(a, "matches")
        case.writer.ok(case.terminal(a, "succeeded", "effect_observed"))
        statement = f"UPDATE pipeline_core.effect_attempts SET error_code='unexpected-edit' WHERE attempt_id='{a['attempt']}';"
    else:
        other = case.attempt()
        case.evidence(other, "currently_absent" if kind == "absent_binding" else "no_effect_proven")
        statement = case.terminal(a, "reconciled_absent" if kind == "absent_binding" else "failed_no_effect",
                                  "currently_absent" if kind == "absent_binding" else "absence_proven")
    actual, rows = case.writer.call(statement)
    expected = "00000" if should_accept else "23514"
    MODULE["require"](actual == expected, f"unexpected counterexample result: {kind}: {actual}: {rows}")
    if kind == "no_effect_binding" and should_accept:
        case.writer.ok(case.retry(a))
    return {"kind":kind,"sqlstate":actual,"state_after":case.state(a),
            "same_effect_retry_created":kind=="no_effect_binding" and should_accept}


def changes(source):
    absent = "WHERE r.attempt_id = NEW.attempt_id\n           AND ve.verdict = 'currently_absent'"
    no_effect = "WHERE r.attempt_id = NEW.attempt_id\n           AND ve.verdict = 'no_effect_proven'"
    terminal = """IF OLD.state IN ('succeeded','failed_no_effect','reconciled_absent','denied',
                         'noop','cancelled','attention_required')
           OR ROW(NEW.dispatch_status"""
    for needle in [absent, no_effect, terminal]:
        assert source.count(needle) == 1
    return {"absent_binding":source.replace(absent,"WHERE true\n           AND ve.verdict = 'currently_absent'"),
            "no_effect_binding":source.replace(no_effect,"WHERE true\n           AND ve.verdict = 'no_effect_proven'"),
            "terminal_immutable":source.replace(terminal,"IF ROW(NEW.dispatch_status")}


def run_probe(stand, template, kind, accepted, directory):
    directory.mkdir(parents=True)
    case = MODULE["Case"](stand, template, kind)
    try:
        record = counterexample(case, kind, accepted)
    finally:
        case.dispose()
        (directory/"sessions.json").write_text(json.dumps(case.transcript,indent=2)+"\n")
    (directory/"result.json").write_text(json.dumps(record,indent=2)+"\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    out = parser.parse_args().output.resolve(); out.mkdir(parents=True,exist_ok=False)
    stand = MODULE["Stand"](out)
    source = MODULE["SOURCE"]
    result = {"accepted":False,"sources_before":MODULE["sources"](),"baseline":[],"variants":[]}
    wall, mono = time.time(), time.monotonic()
    try:
        stand.up(); result["postgres_version"] = stand.version
        stand.database("review_original",source)
        for kind in changes(source):
            result["baseline"].append(run_probe(stand,"review_original",kind,False,out/"original"/kind))
        for index,(kind,changed) in enumerate(changes(source).items()):
            directory = out/kind; directory.mkdir()
            (directory/"migration.sql").write_text(changed)
            (directory/"mutation.diff").write_text("".join(difflib.unified_diff(source.splitlines(True),changed.splitlines(True),fromfile="reviewed.sql",tofile="weakened.sql")))
            template = "review_variant_"+str(index); stand.database(template,changed)
            green = []
            for name,fn,_ in MODULE["CASES"]:
                record = MODULE["run_case"](stand,template,name,fn,directory/"peer_green"/name)
                green.append(record)
                MODULE["require"](record["accepted"],f"peer GREEN caught candidate mutant: {kind}: {name}: {record}")
            probe = run_probe(stand,template,kind,True,directory/"counterexample")
            result["variants"].append({"kind":kind,"peer_green":green,"counterexample":probe,
                                       "migration_sha256":hashlib.sha256(changed.encode()).hexdigest()})
            print(kind+": 14/14 peer GREEN; added negative case distinguishes real SQL from weakened copy",flush=True)
        result["accepted"] = True
    except Exception as exc:
        result.update(failure_type=type(exc).__name__,failure=str(exc))
    finally:
        result["cleanup"] = stand.down()
        result["sources_after"] = MODULE["sources"]()
        result["sources_unchanged"] = result["sources_before"]==result["sources_after"]
        result["wall_seconds"],result["monotonic_seconds"] = time.time()-wall,time.monotonic()-mono
        result["host_suspended"] = abs(result["wall_seconds"]-result["monotonic_seconds"])>60
        result["accepted"] = bool(result["accepted"] and result["cleanup"] and result["sources_unchanged"] and not result["host_suspended"])
        (out/"commands.json").write_text(json.dumps(stand.commands,indent=2)+"\n")
        (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:result.get(k) for k in ["accepted","failure_type","failure","cleanup"]}),flush=True)
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()
