#!/usr/bin/env python3
"""Audit post-review SQL sensitivity and unchanged contracts/model from saved data.

No PostgreSQL/TLC invocation: the operator checks exact source snapshots,
mutation diffs and observed SQLSTATE against the accepted live run.
"""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / "run1"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sessions(group, name):
    return read(RUN / group / name / "sessions.json")


def sections(text, pattern):
    matches = list(re.finditer(pattern,text))
    return {int(m[1]):text[m.start():matches[i+1].start() if i+1<len(matches) else len(text)]
            for i,m in enumerate(matches)}


def main():
    inputs = read(HERE / "inputs.json")
    for path, expected in inputs["before"].items():
        assert digest(HERE / "before" / path) == expected, path
        committed = subprocess.check_output(["git","show",inputs["base"]+":"+path],cwd=ROOT)
        assert hashlib.sha256(committed).hexdigest() == expected
        if path.endswith((".sql",".tla",".cfg")) or path == "formal/dispatchgate/check.py":
            assert digest(ROOT / path) == expected, ("protected implementation changed",path)
    for path, expected in read(HERE / "reviewed.json").items():
        assert digest(ROOT / path) == digest(HERE / "reviewed" / path) == expected
    result = read(RUN / "run.json")
    assert result["accepted"] and result["cleanup"] and not result["host_suspended"]
    assert result["sources_unchanged"] and result["sources_before"] == result["sources_after"]
    for path, expected in result["sources_after"].items():
        assert digest(ROOT / path) == digest(RUN / "source-snapshots" / path) == expected
    assert [len(result[k]) for k in ["red","mutants","green","regression"]] == [12,16,15,2]
    module = runpy.run_path(str(ROOT / "conformance/operationstore/postgresql/check.py"),run_name="audit_fixture")
    previous = runpy.run_path(str(HERE / "before/conformance/operationstore/postgresql/check.py"),run_name="old_fixture")
    assert {c[0] for c in previous["CASES"]} < {c[0] for c in module["CASES"]}
    assert {m[0] for m in previous["MUTANTS"]} < {m[0] for m in module["MUTANTS"]}
    assert all(c["red"] and not c["accepted"] and "setup_failure" not in c for c in result["red"])
    assert all(c["accepted"] and "setup_failure" not in c for c in result["green"])
    assert all(c["passed"] and c["exit_code"] == 0 for c in result["regression"])
    mutants = {m["mutant"]:m for m in result["mutants"]}
    original = module["SOURCE"]
    old_survivors = read(ROOT / "handoff/REVIEW-codex-sql-attempt-invariants-2026-10-16-evidence/coverage/result.json")
    survivor_hashes = {v["kind"]:v["migration_sha256"] for v in old_survivors["variants"]}
    old_mapping = {"absent_other_attempt":"absent_binding", "no_effect_other_attempt":"no_effect_binding",
                   "terminal_row_mutable":"terminal_immutable"}
    for name,target,diagnostic,edits in module["MUTANTS"]:
        record = mutants[name]
        assert record["killed"] and not record["accepted"] and "setup_failure" not in record
        assert record["name"] == target and diagnostic in record["oracle_failure"]
        changed = original
        for needle,replacement in edits:
            assert changed.count(needle) == 1
            changed = changed.replace(needle,replacement)
        diff = "".join(difflib.unified_diff(original.splitlines(True),changed.splitlines(True),fromfile="migration.sql",tofile="mutant.sql"))
        assert (RUN / ("mutant-"+name) / "mutation.diff").read_text() == diff
        if name in old_mapping:
            assert hashlib.sha256(changed.encode()).hexdigest() == survivor_hashes[old_mapping[name]]
            assert "got 00000" in record["oracle_failure"]
    for name,state,fragment in [("inv1_no_effect_witness","failed_no_effect","failed_no_effect requires"),
                                ("inv2_absent_evidence","reconciled_absent","reconciled_absent requires")]:
        calls = [s for s in sessions("green",name) if s["role"]=="opstore_writer" and "UPDATE pipeline_core.effect_attempts" in s["sql"] and f"state = '{state}'" in s["sql"]]
        assert [s["sqlstate"] for s in calls] == ["23514","23514","00000"]
        assert all(fragment in s["error"] for s in calls[:2])
    terminal = [s for s in sessions("green","fsm_terminal_immutable") if s["role"]=="opstore_writer" and "SET error_code=" in s["sql"]]
    assert [s["sqlstate"] for s in terminal] == ["00000","23514"]
    red_terminal = [s for s in sessions("red","fsm_terminal_immutable") if "SET error_code='after-success'" in s["sql"]]
    assert len(red_terminal)==1 and red_terminal[0]["sqlstate"]=="00000"
    expiry = sessions("red","expiry_derived")
    assert any(s["role"]=="opstore_witness" and s["sqlstate"]=="23514" and "challenge window expired" in s["error"] for s in expiry)
    assert any(s["sqlstate"]=="00000" and s["output"]==["issued"] for s in expiry)
    contract = "handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md"
    before_text, after_text = (HERE/"before"/contract).read_text(), (ROOT/contract).read_text()
    before, after = sections(before_text,r"(?m)^## (\d+)\."), sections(after_text,r"(?m)^## (\d+)\.")
    assert before.keys()==after.keys() and [n for n in before if before[n]!=after[n]]==[1]
    assert before[7]==after[7]
    for line in before[1].splitlines():
        if line.startswith(("- **К21.","- **К22.","- **К23.","- **Роль.","- **Вход —", "- **Без CAS", "- **Открывает", "- **PEP", "- **Принятый риск", "- **Обязательные отрицательные")):
            assert line in after[1],line
    registration = "handoff/CLUSTER-REGISTRATION-claude-2026-10-16.md"
    old_rg=sections((HERE/"before"/registration).read_text(),r"(?m)^`RG-(\d{2}) \|")
    new_rg=sections((ROOT/registration).read_text(),r"(?m)^`RG-(\d{2}) \|")
    for n in [1,2,3,4,5,6]: assert old_rg[n]==new_rg[n]
    assert old_rg[8].split("## 4.")[0]==new_rg[8].split("## 4.")[0]
    evidence = ROOT / "handoff/REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/vacuous"
    tl = read(evidence/"result.json")
    assert len(tl)==3
    for case in tl:
        assert case["accepted"] and case["exit_code"]==0 and case["states"]["queue"]==0 and case["states"]["distinct"]==519192
        assert digest(evidence/case["name"]/"tlc.txt")==case["log_sha256"]
    commands=read(RUN/"commands.json")
    assert any(c["command"][:3]==["docker","rm","--force"] and c["exit_code"]==0 for c in commands)
    assert all(c["exit_code"]==0 for c in commands if "psql" in c["command"])
    for path in [ROOT/"conformance/operationstore/postgresql/check.py",Path(__file__)]: ast.parse(path.read_text())
    diff=subprocess.run(["git","diff","--check"],cwd=ROOT,capture_output=True,text=True)
    assert diff.returncode==0,diff.stdout+diff.stderr
    links=0
    paths=[p for p in inputs["before"] if p.endswith(".md")]+["handoff/HANDOFF-codex-sql-attempt-review-fixes-2026-10-16.md","handoff/WIP-codex-sql-attempt-review-fixes-2026-10-16.md"]
    for path in paths:
        f=ROOT/path;text=f.read_text(encoding="utf-8");assert "\ufffd" not in text
        assert all(line==line.rstrip() for line in text.splitlines()),path
        for match in re.finditer(r"\]\(([^)]+)\)",text):
            target=match[1].strip().strip("<>").split("#",1)[0]
            if target and not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:",target):
                # This audit produces the linked output after all checks.
                p=(f.parent/unquote(target)).resolve()
                assert p.exists() or p==HERE/"audit.json",(path,target)
                links+=1
    output={"accepted":True,"red":12,"red_write_acceptances":11,"red_wrong_derived_status":1,
            "semantic_mutants":16,"green":15,"historical_regression":2,
            "previous_scenarios_and_mutants_retained":True,"old_surviving_variants_now_caught":3,
            "sql_migrations_unchanged":True,"tla_source_configs_runner_unchanged":True,
            "contract_section7_and_accepted_decisions_unchanged":True,"tl01_saved_evidence_verified":True,
            "tlc_run_this_slice":False,"local_markdown_links":links,"cleanup":True,
            "sources_unchanged_during_run":True,"wall_seconds":result["wall_seconds"],
            "run_sha256":digest(RUN/"run.json"),"closed":["SAI-01","SAI-02","SAI-03","TL-01","CR513-01"]}
    (HERE/"audit.json").write_text(json.dumps(output,indent=2)+"\n")
    print("Review fixes: 12 RED, 16 mutants, 15 GREEN, 2 regression; three old survivors caught, docs/scope verified")


if __name__=="__main__":main()
