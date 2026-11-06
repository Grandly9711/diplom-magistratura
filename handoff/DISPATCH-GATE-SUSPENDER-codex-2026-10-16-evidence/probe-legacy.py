#!/usr/bin/env python3
"""Record the pre-K24 bare-flag acceptance on an isolated, self-owned PG stand."""
import argparse
import json
from pathlib import Path
import runpy
import time

ROOT = Path(__file__).resolve().parents[2]
BASE = runpy.run_path(str(ROOT / "conformance/dispatchgate/postgresql/check.py"), run_name="fixture")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stand, case = BASE["Stand"](out), None
    result = {"accepted": False, "sources_before": BASE["sources"]()}
    wall, mono = time.time(), time.monotonic()
    try:
        stand.up()
        stand.database("gate_legacy_k24", (BASE["SQL"] / "001_gate.sql").read_text())
        case = BASE["Case"](stand, "gate_legacy_k24", "bare_flag")
        platform = case.connect("gate_platform")
        receipt = platform.value(BASE["gate_call"](case, "suspend_untrusted", "bare-flag", '{"mismatch":"tls"}'))
        result.update({"receipt": receipt, "state": case.snapshot(), "postgres": stand.version})
        assert receipt["stage"] == "suspended_untrusted" and case.snapshot()["gate"]["incident_ref"] == "bare-flag"
        result["accepted"] = True
    finally:
        if case:
            case.dispose()
            (out / "sessions.json").write_text(json.dumps(case.transcript, indent=2) + "\n")
        result["cleanup"] = stand.down()
        result["sources_after"] = BASE["sources"]()
        result["wall_seconds"], result["monotonic_seconds"] = time.time()-wall, time.monotonic()-mono
        result["host_suspended"] = abs(result["wall_seconds"]-result["monotonic_seconds"]) > 60
        result["accepted"] = bool(result["accepted"] and result["cleanup"] and not result["host_suspended"]
                                  and result["sources_before"] == result["sources_after"])
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
        (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Pre-K24 bare flag accepted; RED reproduced, cleanup=" + str(result["cleanup"]))
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()
