#!/usr/bin/env python3
"""Run B08 admission slice 4 (A-07, a mutating policy strips SSA preconditions) on kind.

Derived from the slice 3 runner (run-admission3.py); only the mutants, the new
tests, the port, the prefixes and multi-anchor mutants differ. The runner
creates a new kind stand with controllers, runs the whole conformance/b08ext
package once with -race as a regression baseline (APRIME_B08_RACE_ROUNDS
rounds for the cyclic ambiguity probes, 20 by default), then through
`go test -overlay` the A-07 mutants: the policy keeps the RV, keeps the sent
UID, or both (marker only); the JSON Patch carries no test of UID/RV; the
policy adds no marker (negative fixture: activation fails); and two offline
mutants of jsonTestRefusal. Each counts only when the package built, its test
failed and the expected diagnostic is in the output. The stand is always torn
down with `down --purge`; credentials stay in the stand directory.

Step execution, source hashes, the suspend check (wall against monotonic
time) and the memory sampler are those of the ambiguity runner, loaded from
handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py, so the
runners share one implementation.

Usage from the repository root, with a new output directory:
    python3 -I handoff/B08-admission-4-evidence-claude-2026-10-14/run-admission4.py \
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
PORT = "18004"
A07 = "TestAdmissionA07PreconditionStripping"
STRIP, COPY = ("a07StripRV  = true", "a07StripRV  = false"), ("a07CopyUID  = true", "a07CopyUID  = false")
NOT_REFUTED = r"NOT REFUTED: under the policy the stale SSA Update was refused for "
CAUSES_CHECK = " || len(causes) != 0 || webhookDecision(r) {\n\t\treturn fmt.Errorf(\"not the JSON Patch test refusal"
POLICY_CHECK = ("\tfor _, policy := range policies {\n\t\tif strings.Contains(message(r.object), policy) {\n"
                "\t\t\treturn fmt.Errorf(\"refused by %s, not by the test op: %s\", policy, describe(r))\n\t\t}\n\t}\n")
# name, test, [(old, new)], diagnostic regex
MUTANTS = [
    ("a07-keeps-rv", A07, [STRIP], NOT_REFUTED + r"\[stale_rv recreated\]"),
    ("a07-keeps-uid", A07, [COPY], NOT_REFUTED + r"\[stale_uid recreated\]"),
    ("a07-marker-only", A07, [STRIP, COPY], NOT_REFUTED + r"\[stale_rv stale_uid recreated\]"),
    ("a07-json-without-test", A07, [("a07JSONTest = true", "a07JSONTest = false")],
     r"G-ADM 3 violated for JSON Patch test: A-07 json_rv in "),
    ("a07-json-predicate-ignores-causes-offline", "TestJSONTestRefusalPredicate",
     [(CAUSES_CHECK, CAUSES_CHECK.replace("len(causes) != 0", "len(causes) < 0", 1))],
     r"stale UID by validation: jsonTestRefusal error <nil>, want accepted=false"),
    ("a07-json-predicate-ignores-policy-offline", "TestJSONTestRefusalPredicate", [(POLICY_CHECK, "")],
     r"policy denial with the same code: jsonTestRefusal error <nil>, want accepted=false"),
    ("neg-a07-no-marker", A07, [("a07Marks    = true", "a07Marks    = false")],
     r"NOT EXERCISED: A-07 policy mutates the Update not observed"),
]
NEW_TESTS = [A07, "TestJSONTestRefusalPredicate"]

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
    state = Path(tempfile.mkdtemp(prefix="aprime-b08-admission4-"))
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
            with tempfile.TemporaryDirectory(prefix="aprime-b08-admission4-mutants-") as tmp:
                for name, test, edits, diagnostic in MUTANTS:
                    text = original
                    for old, new in edits:
                        if text.count(old) != 1:
                            raise SystemExit(f"{name}: pattern occurs {text.count(old)} times")
                        text = text.replace(old, new)
                    mutated = Path(tmp) / (name + ".go")
                    mutated.write_text(text, encoding="utf-8")
                    overlay = Path(tmp) / (name + ".json")
                    overlay.write_text(json.dumps({"Replace": {str(ROOT / SOURCE): str(mutated)}}))
                    (out / (name + ".diff")).write_text("".join(f"--- old\n{old}\n+++ new\n{new}\n" for old, new in edits))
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
