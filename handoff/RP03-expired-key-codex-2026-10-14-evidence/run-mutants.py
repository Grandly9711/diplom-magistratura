#!/usr/bin/env python3
"""Check exact worker/epoch matching on reads while the current claim is expired.

Run from the repository root with a new --output directory. The accepted N-4
runner supplies temporary overlay/log helpers unchanged. Claude's exact k1/k1w
edits and an epoch-only variant must fail inside the new RP-03 cases. Additional
variants expose a result on error, renew on refused reads or deny current reads.
The pure model baseline must pass under -race; named semantic failures, unchanged
sources and uninterrupted timing are required. No real credential or clock is
verified and repository Go sources are never rewritten.
"""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess


ROOT = Path(__file__).resolve().parents[2]
N04_PATH = ROOT / "handoff/N04-expired-read-codex-2026-10-14-evidence/run-mutants.py"
PEER_PATH = ROOT / "handoff/RECHECK-claude-n04-2026-10-14-evidence/probes.py"
N04, PEER = runpy.run_path(str(N04_PATH)), runpy.run_path(str(PEER_PATH))
BASE, MODEL = N04["BASE"], PEER["MODEL"]
TOP = "TestReferenceModelSatisfiesAttemptStoreContract/expired-claim-key"
CASES = ["foreign-worker", "older-epoch", "newer-epoch"]
DENIAL = "expiry admitted a foreign claim key or exposed a snapshot"
EPOCH_ONLY = PEER["LENIENT"].replace("current.WorkerID, current.Epoch = key.WorkerID, key.Epoch", "current.Epoch = key.Epoch")
FAILED_RESULT = PEER["LOAD_KEY"].replace("return app.AttemptSnapshot{},", "return record,")
RENEW_FOREIGN = ("\tif record.Key != key && s.expired[slot(key)] {\n\t\tdelete(s.expired, slot(key))\n\t}\n"
                 + PEER["LOAD_KEY"])
MUTANTS = [("k1-" + case, PEER["LENIENT"], case, DENIAL) for case in CASES] + [
    ("k1w-foreign-worker", PEER["LENIENT_WORKER"], CASES[0], DENIAL),
    ("epoch-only-older", EPOCH_ONLY, CASES[1], DENIAL),
    ("epoch-only-newer", EPOCH_ONLY, CASES[2], DENIAL),
    ("failed-read-exposes-snapshot", FAILED_RESULT, CASES[0], DENIAL),
    ("refused-foreign-read-renews-claim", RENEW_FOREIGN, CASES[0],
     "store admitted work through expired claim after foreign read gate"),
    ("exact-expired-key-refused", PEER["REFUSE_EXPIRED"], CASES[0],
     "expired current key lost inspectable records after a foreign read"),
]


def hashes():
    """Bind tested Go inputs and every imported helper/mutation definition."""
    result = BASE["hashes"](ROOT)
    for path in (Path(__file__), N04_PATH, PEER_PATH, N04["BASE_PATH"], N04["PEER_PATH"]):
        result[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = hashes()
    report = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
              "go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "sources_before": before, "mutants": [], "accepted": False}
    try:
        record, output = BASE["run"](ROOT, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race",
                                     "-count=1", "-v", "./internal/aprime/...", "./conformance/attemptstore"])
        report["baseline"] = record
        if (record["exit_code"] != 0 or record["host_suspended"] or "WARNING: DATA RACE" in output
                or not all("--- PASS: " + TOP + "/" + case + " " in output for case in CASES)):
            raise RuntimeError("baseline did not pass all RP-03 cases")
        for name, mutated, case, diagnostic in MUTANTS:
            test = TOP + "/" + case
            record, output = N04["variant"](out, name, {MODEL: [(PEER["LOAD_KEY"], mutated)]}, test)
            failed = [line.strip().split()[2] for line in output.splitlines() if line.strip().startswith("--- FAIL: ")]
            allowed = {test, TOP, TOP.split("/")[0]}
            killed = (record["exit_code"] == 1 and not record["host_suspended"] and "[build failed]" not in output
                      and "[setup failed]" not in output and "WARNING: DATA RACE" not in output
                      and test in failed and not (set(failed) - allowed) and diagnostic in output)
            record.update(name=name, named_test=test, diagnostic=diagnostic, failed_tests=failed, killed=killed)
            report["mutants"].append(record)
            if not killed:
                raise RuntimeError("named semantic failure missing: " + name)
            print(name + ": expected semantic failure", flush=True)
        if hashes() != before:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report["sources_after"] = hashes()
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print("9 expired-key violations detected; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
