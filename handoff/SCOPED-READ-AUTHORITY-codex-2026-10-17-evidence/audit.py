#!/usr/bin/env python3
"""Check exact scoped-read source, transcripts, variants and server barriers.

Run1/2 are historical test revisions; run3 is the final current-source result.
Every variant must reproduce its exact named semantic failure, not a SQL/setup
error. Inspect saved raw outputs and LOGINs rather than only accepted flags.
This performs no Docker or network I/O and is author evidence checking only.
"""

import ast
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def payloads(transcript, role=None):
    result = []
    for row in transcript:
        if not row["sql"].startswith("SELECT read_api.inspect_effect(") or row["sqlstate"] != "00000" or (role and row["role"] != role):
            continue
        assert len(row["output"]) == 1
        result.append(json.loads(row["output"][0]))
    return result


def main():
    path = ROOT / "conformance/finalizationstore/postgresql/authority.py"
    spec = importlib.util.spec_from_file_location("scoped_authority", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    definitions = {m["name"]:m for m in module.MUTANTS}
    summaries = []
    for folder, green_count, mutant_count in [("run1",20,21),("run2",21,25),("run3",21,26)]:
        directory = HERE / folder
        run = read(directory / "run.json")
        assert run["accepted"] and run["cleanup"] and not run["host_suspended"] and "failure" not in run
        assert run["sources_before"] == run["sources_after"] and run["sources_unchanged"]
        copies = read(directory / "snapshots.json")
        assert set(copies) == set(run["sources_before"])
        for name,digest in run["sources_before"].items():
            assert sha(directory/copies[name]) == digest, name
        if folder == "run3":
            assert run["sources_before"] == module.sources()
        assert run["image"] == module.base.IMAGE and "PostgreSQL 18.6 " in run["postgres_version"]
        assert len(run["green"]) == green_count and len(run["mutants"]) == mutant_count
        expected_cases = [n for n,_ in module.CASES if folder != "run1" or n != "multiple_attempts"]
        assert [c["case"] for c in run["green"]] == expected_cases
        expected_names = [m["name"] for m in module.MUTANTS if not
            (folder == "run1" and m["name"] in ["no_operation_binding","no_effect_binding","no_plan_binding","journal_attempt_only","unqualified_authority_tables"]) and not
            (folder == "run2" and m["name"] == "unqualified_authority_tables")]
        assert [c["name"] for c in run["mutants"]] == ["mutant_"+n for n in expected_names]
        source = (directory/copies[str(module.SOURCE.relative_to(ROOT))]).read_text()
        statement_count, barriers = 0, 0
        for record in [run["red"],*run["green"],*run["mutants"]]:
            assert record["accepted"]
            name, case = record["name"], record["case"]
            if name.startswith("green_"):
                definition = None
            elif name == "red_no_login_binding":
                definition = definitions["no_login_binding"]
            else:
                definition = definitions[name.removeprefix("mutant_")]
            changed, post = source, ""
            if definition:
                assert record["case"] == definition["case"] and record["expected_oracle_failure"] == definition["diagnostic"]
                assert record["oracle_failure"].startswith(definition["diagnostic"])
                for needle,replacement in definition["edits"]:
                    assert changed.count(needle) == 1
                    changed = changed.replace(needle,replacement)
                post = definition["post"]
            else:
                assert record["expected_oracle_failure"] is None and "oracle_failure" not in record
            variant = changed+("\n"+post+"\n" if post else "")
            assert hashlib.sha256(variant.encode()).hexdigest() == record["variant_sha256"]
            diff = "".join(difflib.unified_diff(source.splitlines(True),variant.splitlines(True),fromfile=str(module.SOURCE.relative_to(ROOT)),tofile=name+".sql"))
            assert (directory/(name+".diff")).read_text() == diff
            block = module.api_block(changed)
            assert record["instrumented"] == (case in ["completion_race","claim_race"])
            if record["instrumented"]:
                block = block.replace(module.HOOK,"  PERFORM pg_catalog.pg_advisory_xact_lock(74110,1);\n"+module.HOOK)
            assert hashlib.sha256(block.encode()).hexdigest() == record["applied_api_sha256"]
            saved = read(directory/(name+".json"))
            assert saved["result"] == record
            transcript = saved["transcript"]
            statement_count += len(transcript)
            allowed = {"00000","PRA02","PRA03","42501","23503","23505"}
            assert all(t["sqlstate"] in allowed for t in transcript), "unexpected SQL/setup error"
            for t in transcript:
                if t["sql"].startswith("SELECT read_api.inspect_effect("):
                    assert t["role"].startswith("read_") and t["sqlstate"] in {"00000","PRA02","PRA03"}
                    if t["sqlstate"] != "00000":
                        assert not any(line.startswith("{") for line in t["output"]), "rejected read leaked a JSON row"
                assert "statement timeout" not in t["error"]
            for role in {t["role"] for t in transcript}:
                assert any(t["role"] == role and t["sql"] == "SELECT session_user;" and t["output"] == [role] for t in transcript)
            if record["instrumented"]:
                barriers += 1
                b = record["observations"][0]
                assert b["barrier"] is True
                sql = f"SELECT {b['holder']}=ANY(pg_blocking_pids({b['reader']}));"
                barrier_at = next(i for i,t in enumerate(transcript) if t["sql"] == sql and t["output"] == ["t"])
                writer_at = next(i for i,t in enumerate(transcript) if t["role"] == "postgres" and t["sql"].startswith("BEGIN;") and "UPDATE read_core." in t["sql"])
                result_at = next(i for i,t in enumerate(transcript) if t["sql"].startswith("SELECT read_api.inspect_effect(") and t["sqlstate"] == "00000")
                assert barrier_at < writer_at < result_at
                observed = record["observations"][1]
                assert observed["context_effect_version"] == 1
                if name == "mutant_volatile_snapshot":
                    assert observed["journal_length"] == 2 and observed["completion"] is True
                else:
                    assert observed["journal_length"] == 1 and observed["completion"] is False
            if definition and definition["name"] not in ["volatile_snapshot","definer_used_as_caller","journal_attempt_only"]:
                assert "got 00000" in record["oracle_failure"], "variant did not succeed where denial was required"
            if name == "mutant_definer_used_as_caller":
                assert record["oracle_failure"] == "authorized scoped read refused: PRA03"
            if name == "mutant_unqualified_authority_tables":
                assert any("GRANT SELECT ON principals,scope_grants TO read_kernel_owner" in t["sql"] and "INSERT INTO scope_grants" in t["sql"] and t["sqlstate"] == "00000" for t in transcript)
                assert payloads(transcript,"read_unregistered"), "temp-table attack did not return data"
            if name == "green_authorized":
                data = payloads(transcript)
                assert {d["plan"]["payload"]["label"] for d in data} == {"A-one","A-two","B-one"}
            if name == "green_scoped_grants":
                assert len([t for t in transcript if t["sqlstate"] == "PRA03"]) == 2
            if name == "green_multiple_attempts":
                data = payloads(transcript)
                assert len(data) == 3 and all([j["seq"] for j in d["journal"]] == [1,2,3] for d in data)
                assert data[0]["attempt"]["state"] == "cancelled" and data[1]["attempt"]["state"] == "verifying" and data[2]["attempt"] is None
            if name in ["green_new_epoch","green_new_holder"]:
                d = payloads(transcript)[-1]
                assert d["claim"]["epoch"] == 8 and d["completion"]["actor_epoch"] == 7 and d["completion"]["actor_worker_id"] == "shared-worker"
            if name == "green_expired_closed":
                d = payloads(transcript)[0]
                assert d["claim"]["lease_expires_at"].startswith("2000-") and d["registration"]["state"] == "retired" and d["gate"]["stage"] == "suspended_untrusted"
            if name == "green_shadowing" and folder == "run3":
                assert not payloads(transcript,"read_unregistered")
                assert any("GRANT SELECT ON principals,scope_grants" in t["sql"] and t["sqlstate"] == "00000" for t in transcript)
        commands = run["commands"]
        assert all(c["exit_code"] == 0 for c in commands)
        starts = [c["command"] for c in commands if c["command"][:2] == ["docker","run"]]
        assert len(starts) == 1
        start = starts[0]
        assert start[start.index("--network")+1] == "none" and start[-1] == module.base.IMAGE
        assert not any(s in start for s in ["-p","-P","--publish","--publish-all","-v","--volume","--mount","--privileged"])
        container = start[start.index("--name")+1]
        assert commands[-1]["command"] == ["docker","rm","--force","--volumes",container]
        assert commands[-1]["output"].strip() == container
        summaries.append({"run":folder,"green":green_count,"mutants":mutant_count,"red":1,"statements":statement_count,
                          "barriers":barriers,"seconds":run["monotonic_seconds"],"cleanup":True,"run_sha256":sha(directory/"run.json")})
    # This was a no-Go/no-production-SQL slice at its accepted revision. Pin
    # that historical claim; later unrelated adapters must not invalidate it.
    # Current executable inputs still have to match every recorded SHA above.
    assert subprocess.run(["git","diff","--exit-code","4c829cb","48b2080","--","internal","sql","conformance/operationstore/postgresql/check.py"],cwd=ROOT,capture_output=True).returncode == 0
    assert not list(HERE.rglob("*.go"))
    ignored = subprocess.check_output(["git","ls-files","--others","--ignored","--exclude-standard","--",str(HERE.relative_to(ROOT))],cwd=ROOT,text=True)
    assert not [p for p in ignored.splitlines() if "__pycache__" not in p]
    for p in [path,Path(__file__).resolve()]:
        ast.parse(p.read_text(),filename=str(p))
    result = {"accepted":True,"author_self_review":True,"independent_review":False,"base":"4c829cb","current_run":"run3",
              "runs":summaries,"current_sources":module.sources(),"complete_Go_adapter_FZ_C5_crypto_or_registration":False}
    (HERE/"checks.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k != "current_sources"},ensure_ascii=False))


if __name__ == "__main__":
    main()
