#!/usr/bin/env python3
"""Verify saved registration TLC results, exact variants, traces and review scope."""
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = HERE / "run2"
FORMAL = ROOT / "formal/dispatchgate"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def actions(path):
    return re.findall(r"(?m)^State \d+: <(\w+) line", path.read_text())


def main():
    inputs = read(HERE / "inputs.json")
    for path, expected in inputs["before"].items():
        assert digest(HERE / "before" / Path(path).name) == expected
    boundary = read(HERE / "review-boundary.json")
    assert boundary["sql_unchanged_at_formal_handoff"]
    for path, expected in inputs["sql_review_inputs"].items():
        saved = subprocess.check_output(["git", "show", boundary["sql_commit"]+":"+path], cwd=ROOT)
        assert hashlib.sha256(saved).hexdigest() == expected, path
    result = read(RUN / "run.json")
    assert result["accepted"] and not result["host_suspended"]
    assert result["sources_before"] == result["sources_after"]
    for name, expected in result["sources_after"].items():
        assert digest(FORMAL / name) == expected, name
    module = runpy.run_path(str(FORMAL / "check.py"), run_name="audit_import")
    assert [len(result[k]) for k in ["baselines", "mutants", "witnesses", "controls"]] == [8,23,10,4]
    model = (FORMAL / "DispatchGate.tla").read_text()
    configs = {n: (FORMAL / (n+".cfg")).read_text() for n in module["BASELINES"]}
    for group in ["baselines", "mutants", "witnesses", "controls"]:
        for case in result[group]:
            folder = RUN / case["name"]
            assert case["accepted"] and not case["timeout"] and not case["host_suspended"]
            assert digest(folder / "DispatchGate.tla") == case["source_sha256"]
            assert digest(folder / "DispatchGate.cfg") == case["config_sha256"]
            assert digest(folder / "tlc.txt") == case["log_sha256"]
            text = (folder / "tlc.txt").read_text()
            expected = case["expected_counterexample"]
            if expected:
                assert case["exit_code"] == 12 and f"Error: Invariant {expected} is violated." in text
                assert actions(folder / "tlc.txt")
            else:
                assert case["exit_code"] == 0 and case["states"]["queue"] == 0
                assert "Model checking completed. No error has been found." in text
            metadata = Path(case["command"][case["command"].index("-metadir")+1])
            assert not metadata.exists(), metadata
    for name in module["BASELINES"]:
        config = (RUN / ("baseline-"+name) / "DispatchGate.cfg").read_text()
        assert config == configs[name] and "CONSTRAINT" not in config
        invariants = config.split("INVARIANTS\n")[1].split("CHECK_DEADLOCK")[0].split()
        assert len(invariants) == 27 and len(set(invariants)) == 27
    for name, invariant, config, edits in module["MUTANTS"]:
        changed = model
        for needle, replacement in edits:
            assert changed.count(needle) == 1
            changed = changed.replace(needle,replacement,1)
        folder = RUN / ("mutant-"+name)
        assert (folder / "DispatchGate.tla").read_text() == changed
        effective = configs[config].replace("Attempts = {requestA, requestB}","Attempts = {requestA}")
        assert (folder / "DispatchGate.cfg").read_text() == module["only_invariant"](effective,invariant)
    for probe, middle in [("NoSendAfterRoster","ChangeRoster"),("NoSendAfterGeneration","AnnounceGeneration")]:
        assert actions(RUN / ("witness-"+probe) / "tlc.txt") == ["Prepare","CommitMarker","Consume",middle,"Send"]
    assert actions(RUN / "witness-NoOpenRosterRefusal/tlc.txt") == ["Prepare","CommitMarker","ChangeRoster","Refuse"]
    assert actions(RUN / "witness-NoMixedGenerationStates/tlc.txt") == ["Prepare","CommitMarker","Consume","Prepare","CommitMarker","AnnounceGeneration"]
    red = read(HERE / "refusal-order-red/result.json")
    green = read(HERE / "refusal-order-green/result.json")
    assert red["accepted"] and red["exit_code"] == 12
    assert actions(HERE / "refusal-order-red/control/tlc.txt")[-2:] == ["Refuse","ChangeRoster"]
    assert green["accepted"] and green["exit_code"] == 0 and green["states"]["queue"] == 0
    diff = subprocess.run(["git","diff","--check"],cwd=ROOT,capture_output=True,text=True)
    assert diff.returncode == 0, diff.stdout+diff.stderr
    output = {"accepted":True,"baselines":8,"invariants_per_config":27,"semantic_mutants":23,
              "witnesses":10,"order_controls":4,"refusal_order_red_green":True,
              "sources_unchanged":True,"metadata_cleaned":True,"sql_not_edited_in_formal_slice":True,
              "wall_seconds":result["wall_seconds"],"run_sha256":digest(RUN / "run.json")}
    (HERE / "audit.json").write_text(json.dumps(output,indent=2)+"\n")
    print("Registration TLA+: 8 baseline, 23 mutants, 10 witnesses, 4 controls; scope/traces/cleanup verified")


if __name__ == "__main__":
    main()
