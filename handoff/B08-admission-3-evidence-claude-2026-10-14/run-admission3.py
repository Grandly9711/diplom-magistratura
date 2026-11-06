#!/usr/bin/env python3
"""Run B08 admission slice 3 (A-12, an answering webhook server) on kind.

Derived from the slice 2 runner (run-admission2.py); only the mutants, the new
tests, the port and the prefixes differ. The runner creates a new kind stand
with controllers, runs the whole conformance/b08ext package once with -race as
a regression baseline (APRIME_B08_RACE_ROUNDS rounds for the cyclic ambiguity
probes, 20 by default), then through `go test -overlay` the two knob mutants
of A-12, the precondition predicate without its webhook check (live A-12 and
the offline predicate test) and two negative fixtures: the server records no
call (activation fails), or records only dry-run calls (fact 2 fails). Each counts only when the package built, its test failed and the
expected diagnostic is in the output. The stand is always torn down with
`down --purge`; credentials stay in the stand directory.

Step execution, source hashes, the suspend check (wall against monotonic
time) and the memory sampler are those of the ambiguity runner, loaded from
handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py, so both
runners share one implementation.

Usage from the repository root, with a new output directory:
    python3 -I handoff/B08-admission-3-evidence-claude-2026-10-14/run-admission3.py \
        --bin-dir DIR --output DIR [--rounds 20]
"""

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time

# Loading the base runner must not leave __pycache__ in committed evidence.
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "run_ambiguity", ROOT / "handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py")
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

PKG = "./conformance/b08ext"
SOURCE = "conformance/b08ext/admission_test.go"
SCRIPT = "scripts/b08-kind-stand.sh"
PORT = "18003"
WEBHOOK_CHECK = (
    "\tif webhookDecision(r) {\n"
    '\t\treturn fmt.Errorf("a webhook decision, not the %s precondition refusal: %s", variant, describe(r))\n'
    "\t}\n")
MUTANTS = [
    ("a12-allows-forbidden", "TestAdmissionA12WebhookDecision",
     "a12Decides  = true", "a12Decides  = false", r"G-ADM 1 violated: the forbidden image changed protected fields"),
    ("a12-call-fails", "TestAdmissionA12WebhookDecision",
     "a12Answers  = true", "a12Answers  = false", r"Update to the forbidden image was not refused by the decision of"),
    ("a12-precondition-trusts-code", "TestAdmissionA12WebhookDecision",
     WEBHOOK_CHECK, "", r"a webhook decision was accepted as the stale_rv precondition refusal"),
    ("a12-precondition-trusts-code-offline", "TestPreconditionRefusalPredicate",
     WEBHOOK_CHECK, "", r"webhook shaped as stale rv: predicate error <nil>, want accepted=false"),
    ("neg-a12-no-record", "TestAdmissionA12WebhookDecision",
     "\ts.calls = append(s.calls, call)\n", "",
     r"NOT EXERCISED: A-12 webhook called on the forbidden image not observed"),
    ("neg-a12-real-unrecorded", "TestAdmissionA12WebhookDecision",
     "\ts.calls = append(s.calls, call)\n", "\tif call.DryRun {\n\t\ts.calls = append(s.calls, call)\n\t}\n",
     r"NOT EXERCISED: the server saw no call for the real Update to the forbidden image"),
]
NEW_TESTS = ["TestAdmissionA12WebhookDecision", "TestPreconditionRefusalPredicate", "TestWebhookDecisionPredicate"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bin-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=20)
    args = parser.parse_args()
    go = shutil.which("go")
    if go is None:
        parser.error("go is not available in PATH")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = base.hashes(ROOT)
    run_wall, run_mono = time.time(), time.monotonic()
    result = {"started_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "stand": "kind",
              "go_version": base.subprocess.check_output([go, "version"], text=True).strip(),
              "rounds": args.rounds, "source_hashes_before": before,
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "base_runner_sha256": hashlib.sha256(Path(_spec.origin).read_bytes()).hexdigest(),
              "memory_kB_at_start": base.meminfo()}
    stop_sampler = threading.Event()
    sampler = threading.Thread(target=base.sample_memory, args=(out / "memory.tsv", stop_sampler), daemon=True)
    sampler.start()
    state = Path(tempfile.mkdtemp(prefix="aprime-b08-admission3-"))
    env = dict(os.environ, B08_STAND_DIR=str(state / "stand"), B08_BIN_DIR=str(args.bin_dir.resolve()),
               B08_PROXY_PORT=PORT)
    test_env = dict(os.environ, APRIME_B08_ENDPOINT=f"http://127.0.0.1:{PORT}", APRIME_B08_DISPOSABLE="true",
                    APRIME_B08_CONTROLLERS="true", APRIME_B08_RACE_ROUNDS=str(args.rounds))
    try:
        result["stand_up"], _ = base.run(["bash", SCRIPT, "up"], ROOT, env, out / "stand-up.txt", 900)
        if result["stand_up"]["exit"] == 0:
            result["stand_status"], _ = base.run(["bash", SCRIPT, "status"], ROOT, env, out / "stand-status.txt", 120)
            manifest = state / "stand" / "manifest.txt"
            if manifest.exists():
                shutil.copyfile(manifest, out / "stand-manifest.txt")
            command = [go, "test", "-buildvcs=false", "-race", "-tags", "b08", "-count=1", "-v", "-timeout", "60m", PKG]
            result["baseline"], text = base.run(command, ROOT, test_env, out / "baseline.txt", 60 * 60 + 120)
            result["baseline"]["pass"] = text.count("--- PASS: ")
            result["baseline"]["fail"] = text.count("--- FAIL: ")
            result["baseline"]["skip"] = text.count("--- SKIP: ")
            result["baseline"]["new_tests_passed"] = {t: f"--- PASS: {t} " in text for t in NEW_TESTS}
            original = (ROOT / SOURCE).read_text(encoding="utf-8")
            result["mutants"] = []
            with tempfile.TemporaryDirectory(prefix="aprime-b08-admission3-mutants-") as tmp:
                for name, test, old, new, diagnostic in MUTANTS:
                    if original.count(old) != 1:
                        raise SystemExit(f"{name}: pattern occurs {original.count(old)} times")
                    mutated = Path(tmp) / (name + ".go")
                    mutated.write_text(original.replace(old, new), encoding="utf-8")
                    overlay = Path(tmp) / (name + ".json")
                    overlay.write_text(json.dumps({"Replace": {str(ROOT / SOURCE): str(mutated)}}))
                    (out / (name + ".diff")).write_text(f"--- old\n{old}\n+++ new\n{new}\n")
                    entry, text = base.run([go, "test", "-buildvcs=false", "-tags", "b08", "-count=1", "-v",
                                            "-timeout", "20m", "-overlay", str(overlay), "-run", f"^{test}$", PKG],
                                           ROOT, test_env, out / (name + ".txt"), 20 * 60 + 120)
                    built = "[build failed]" not in text and "[setup failed]" not in text
                    entry.update(name=name, test=test, diagnostic=diagnostic, built=built,
                                 killed_for_expected_reason=entry["exit"] == 1 and built
                                 and f"--- FAIL: {test}" in text and re.search(diagnostic, text) is not None)
                    result["mutants"].append(entry)
    finally:
        result["stand_down"], _ = base.run(["bash", SCRIPT, "down", "--purge"], ROOT, env, out / "stand-down.txt", 300)
        result["state_dir_removed"] = not (state / "stand").exists()
        if result["state_dir_removed"]:
            state.rmdir()
        result["source_hashes_after"] = base.hashes(ROOT)
        result["sources_unchanged"] = before == result["source_hashes_after"]
        steps = [v for v in result.values() if isinstance(v, dict) and "suspended" in v] + result.get("mutants", [])
        run_wall, run_mono = time.time() - run_wall, time.monotonic() - run_mono
        result["run"] = {"wall_seconds": round(run_wall, 1), "monotonic_seconds": round(run_mono, 1),
                         "suspended": run_wall - run_mono > base.SUSPEND_GAP}
        result["host_suspended"] = result["run"]["suspended"] or any(step["suspended"] for step in steps)
        stop_sampler.set()
        sampler.join()
        samples = [line.split("\t") for line in (out / "memory.tsv").read_text().splitlines()[1:]]
        result["memory_kB_min"] = {"MemAvailable": min(int(s[2]) for s in samples),
                                   "SwapFree": min(int(s[3]) for s in samples)}
        result["finished_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    baseline = result.get("baseline", {"exit": None, "pass": 0, "fail": 0, "skip": 0, "new_tests_passed": {}})
    ok = (result["stand_up"]["exit"] == 0 and baseline["exit"] == 0 and baseline["fail"] == 0
          and all(baseline["new_tests_passed"].values()) and len(baseline["new_tests_passed"]) == len(NEW_TESTS)
          and result["stand_down"]["exit"] == 0 and result["state_dir_removed"] and result["sources_unchanged"]
          and not result["host_suspended"]
          and len(result.get("mutants", [])) == len(MUTANTS)
          and all(m["killed_for_expected_reason"] for m in result.get("mutants", [])))
    print(json.dumps({k: result[k] for k in ("stand", "sources_unchanged", "state_dir_removed", "host_suspended")}))
    print("baseline:", {k: baseline.get(k) for k in ("exit", "pass", "fail", "skip", "new_tests_passed")})
    for m in result.get("mutants", []):
        print(f'{m["name"]}: exit {m["exit"]} killed_for_expected_reason={m["killed_for_expected_reason"]}')
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
