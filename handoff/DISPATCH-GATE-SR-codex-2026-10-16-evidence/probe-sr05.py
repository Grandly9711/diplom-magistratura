#!/usr/bin/env python3
"""Reproduce/recheck the second incident receipt on a fresh isolated SQL stand."""
import argparse
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expect", choices=["mismatch", "consistent"], required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    module = runpy.run_path(str(ROOT / "conformance/dispatchgate/postgresql/check.py"), run_name="probe_import")
    before = module["sources"]()
    stand = module["Stand"](out)
    case = None
    result = {"accepted": False, "sources_before": before}
    try:
        stand.up()
        stand.database("gate_second_incident", (ROOT / "sql/dispatchgate/001_gate.sql").read_text())
        case = module["Case"](stand,"gate_second_incident","second_incident")
        platform = case.connect("gate_platform")
        result["first"] = platform.value(module["gate_call"](case,"suspend_untrusted","incident-1",json.dumps({"mismatch":"uid"})))
        result["second"] = platform.value(module["gate_call"](case,"suspend_untrusted","incident-2",json.dumps({"mismatch":"tls"})))
        result["gate"] = case.snapshot()["gate"]
        result["events"] = module["use_records"](case)["cluster_events"]
        same_incident = result["second"]["incident_ref"] == result["gate"]["incident_ref"]
        if args.expect == "mismatch":
            assert not same_incident
        else:
            assert same_incident and result["second"]["request_id"] == "incident-2"
        assert len(result["events"]) == 2
        result["accepted"] = True
    finally:
        if case:
            case.dispose()
            (out / "sessions.json").write_text(json.dumps(case.transcript,indent=2)+"\n")
        result["cleanup"] = stand.down()
        result["sources_after"] = module["sources"]()
        result["sources_unchanged"] = before == result["sources_after"]
        (out / "result.json").write_text(json.dumps(result,indent=2)+"\n")
        (out / "commands.json").write_text(json.dumps(stand.commands,indent=2)+"\n")
    assert result["accepted"] and result["cleanup"] and result["sources_unchanged"]
    print("SR-05 " + args.expect + ": reproduced; cleanup and sources verified")


if __name__ == "__main__":
    main()
