#!/usr/bin/env python3
"""Discriminate roster change BEFORE refusal from a change after old refusal.

The control copy forbids refusal with a stale roster. Its late-roster witness
must be unreachable; a counterexample demonstrates an imprecise history probe,
not a protocol violation. Never edits the model used by the main TLC runner.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expect", choices=["counterexample", "holds"], required=True)
    args = parser.parse_args()
    module = runpy.run_path(str(ROOT / "formal/dispatchgate/check.py"), run_name="probe_import")
    jar = args.jar.resolve()
    assert hashlib.sha256(jar.read_bytes()).hexdigest() == module["TOOL_SHA256"]
    source = (ROOT / "formal/dispatchgate/DispatchGate.tla").read_text()
    anchor = '/\\ marker[a].state = "Unused"\n    /\\ \\/ gate[c].stage'
    assert source.count(anchor) == 1
    control = source.replace(anchor,
        '/\\ marker[a].state = "Unused"\n    /\\ marker[a].roster = gate[c].roster\n    /\\ \\/ gate[c].stage')
    config = (ROOT / "formal/dispatchgate/Roster.cfg").read_text()
    config = module["only_invariant"](config, "NoOpenRosterRefusal")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    expected = "NoOpenRosterRefusal" if args.expect == "counterexample" else None
    result = module["run_case"](jar, out, "control", control, config, expected, 300)
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    assert result["accepted"], result


if __name__ == "__main__":
    main()
