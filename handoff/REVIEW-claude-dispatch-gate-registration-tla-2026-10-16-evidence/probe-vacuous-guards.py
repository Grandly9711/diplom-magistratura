#!/usr/bin/env python3
"""Show which K22 guards the bounded model cannot discriminate (Claude, TL-01).

Each variant removes guards from a copy of DispatchGate.tla and checks the
Registration config with all 27 invariants. Expected result: exit 0, queue
exhausted. That means no named mutant could ever kill these guards: once
AnnounceGeneration/Incident clears `qualified`, no action reopens the gate, so
the Open guard already subsumes them. Never edits the model the runner uses.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[2]
VARIANTS = [
    ("no-incarnation-guards", [
        ("    /\\ command[a].incarnation = gate[c].incarnation\n", "", 1),
        ("    /\\ marker[a].incarnation = gate[c].incarnation\n", "", 1)]),
    ("no-qualified-guards", [
        ("    /\\ gate[c].qualified\n", "", 3)]),
    ("no-incarnation-refusal", [
        ("       \\/ marker[a].incarnation # gate[c].incarnation\n", "", 1)]),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    module = runpy.run_path(str(ROOT / "formal/dispatchgate/check.py"), run_name="probe_import")
    jar = args.jar.resolve()
    assert hashlib.sha256(jar.read_bytes()).hexdigest() == module["TOOL_SHA256"]
    source = (ROOT / "formal/dispatchgate/DispatchGate.tla").read_text()
    config = (ROOT / "formal/dispatchgate/Registration.cfg").read_text()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for name, edits in VARIANTS:
        changed = source
        for needle, replacement, count in edits:
            assert changed.count(needle) == count, (name, needle)
            changed = changed.replace(needle, replacement)
        result = module["run_case"](jar, out, name, changed, config, None, 600)
        results.append(result)
    (out / "result.json").write_text(json.dumps(results, indent=2) + "\n")
    for r in results:
        print(r["name"], "exit", r["exit_code"], "accepted(holds)", r["accepted"])


if __name__ == "__main__":
    main()
