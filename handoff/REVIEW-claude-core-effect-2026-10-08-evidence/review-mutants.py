#!/usr/bin/env python3
"""Claude's independent mutant check of internal/aprime/effect, without edits.

Each mutant weakens one history-wide rule of aggregate.go through `go test
-overlay`. Phase A runs the reviewed test suite unchanged: exit 0 means the
mutant survives. Phase B adds the proposed tests: a kill counts only when a
named proposed test fails and the package built. A control mutant must be
killed already in phase A. Source hashes are compared before and after.

With --recheck, the owner has adopted tests with the proposed names: phase B
is skipped (the names would collide) and every mutant must instead be killed by
the owner's suite itself, with a named test failing and the package built.

Usage from the repository root, with a new output directory:
    python3 -I handoff/REVIEW-claude-core-effect-2026-10-08-evidence/review-mutants.py --output DIR [--recheck]
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

PKG = "./internal/aprime/effect"
PROPOSED_TESTS = ("TestHistoryRulesSpanEveryPreviousAttempt", "TestGuardOutcomesKeepTheirBasis")

MUTANTS = [
    # name, old, new, killed-by-current-suite expected
    ("control-no-retry-check",
     "\tif len(e.attempts) != 0 && !e.retryEligible(e.attempts[len(e.attempts)-1]) {\n\t\treturn e, ErrRetry\n\t}\n",
     "", True),
    ("retry-checks-first-attempt",
     "!e.retryEligible(e.attempts[len(e.attempts)-1])",
     "!e.retryEligible(e.attempts[0])", False),
    ("duplicate-id-latest-only",
     "\tfor _, previous := range e.attempts {\n\t\tif previous.ID == id {\n\t\t\treturn e, ErrAttempt\n\t\t}\n\t}\n",
     "\tif len(e.attempts) != 0 && e.attempts[len(e.attempts)-1].ID == id {\n\t\treturn e, ErrAttempt\n\t}\n", False),
    ("reservation-adjacent-only",
     "\t\tfor _, previous := range e.attempts {\n\t\t\tif previous.ReservationRef == input.ReservationRef {",
     "\t\tfor _, previous := range e.attempts[max(0, len(e.attempts)-2):] {\n\t\t\tif previous.ReservationRef == input.ReservationRef {", False),
    ("basis-adjacent-only",
     "\tfor _, previous := range e.attempts {\n\t\tfor _, recorded := range",
     "\tfor _, previous := range e.attempts[max(0, len(e.attempts)-2):] {\n\t\tfor _, recorded := range", False),
    ("guard-outcome-dropped",
     "\tif state.Terminal() {\n\t\tupdated.Outcome = input.Basis",
     "\tif state.Terminal() && input.Event != attempt.GuardDeny && input.Event != attempt.GuardNoOp {\n\t\tupdated.Outcome = input.Basis", False),
]


def run(go, root, overlay, extra, log):
    """Run the package tests with an overlay and keep the full output."""
    command = [go, "test", "-count=1", "-v"] + (["-overlay", str(overlay)] if overlay else []) + extra + [PKG]
    process = subprocess.run(command, cwd=root, env=os.environ, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    log.write_text(process.stdout)
    built = "[build failed]" not in process.stdout and "[setup failed]" not in process.stdout
    return {"command": command, "exit": process.returncode, "built": built, "log": log.name}, process.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--recheck", action="store_true")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    root = here.parents[1]
    source = root / "internal/aprime/effect/aggregate.go"
    proposed_target = root / "internal/aprime/effect/review_claude_proposed_test.go"
    repro_target = root / "internal/aprime/effect/review_claude_repro_test.go"
    watched = sorted(root.glob("internal/aprime/**/*.go"))
    digest = lambda: {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    before = digest()
    go = shutil.which("go")
    if go is None:
        parser.error("go is not available in PATH")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    original = source.read_text(encoding="utf-8")
    result = {"go_version": subprocess.check_output([go, "version"], text=True).strip(),
              "source_hashes_before": before, "mutants": []}
    with tempfile.TemporaryDirectory(prefix="aprime-effect-claude-") as tmp:
        tmp = Path(tmp)

        def overlay(name, mutated=None, proposed=False, repro=False):
            replace = {}
            if mutated is not None:
                path = tmp / (name + ".go")
                path.write_text(mutated, encoding="utf-8")
                replace[str(source)] = str(path)
            if proposed:
                replace[str(proposed_target)] = str(here / "proposed_history_test.go.txt")
            if repro:
                replace[str(repro_target)] = str(here / "repro_ea03_ea04_test.go.txt")
            path = tmp / (name + ".overlay.json")
            path.write_text(json.dumps({"Replace": replace}))
            return path

        result["baseline_current_suite"], _ = run(go, root, None, ["-race"], out / "baseline-current.txt")
        if not args.recheck:
            result["baseline_with_proposed"], _ = run(go, root, overlay("base-proposed", proposed=True), ["-race"],
                                                      out / "baseline-proposed.txt")
        result["repro_ea03_ea04"], text = run(go, root, overlay("repro", repro=True), ["-run", "^TestReviewEA0"],
                                              out / "repro-ea03-ea04.txt")
        result["repro_ea03_ea04"]["observed"] = text.count("OBSERVED:")
        for name, old, new, control in MUTANTS:
            if original.count(old) != 1:
                raise SystemExit(f"{name}: pattern occurs {original.count(old)} times")
            mutated = original.replace(old, new)
            (out / (name + ".diff")).write_text(f"--- old\n{old}\n+++ new\n{new}\n")
            a, text = run(go, root, overlay(name + "-a", mutated), [], out / (name + "-current.txt"))
            a["failed_named_tests"] = [t for t in PROPOSED_TESTS if f"--- FAIL: {t}" in text]
            entry = {"name": name, "control": control,
                     "current_suite": a, "survives_current_suite": a["built"] and a["exit"] == 0}
            if args.recheck:
                entry["killed_by_current_suite"] = a["built"] and a["exit"] != 0 and (control or bool(a["failed_named_tests"]))
            else:
                b, text = run(go, root, overlay(name + "-b", mutated, proposed=True), [], out / (name + "-proposed.txt"))
                b["failed_proposed_tests"] = [t for t in PROPOSED_TESTS if f"--- FAIL: {t}" in text]
                entry["with_proposed"] = b
                entry["killed_by_proposed"] = b["built"] and b["exit"] != 0 and bool(b["failed_proposed_tests"])
            result["mutants"].append(entry)
    result["source_hashes_after"] = digest()
    result["sources_unchanged"] = before == result["source_hashes_after"]
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    ok = (result["sources_unchanged"]
          and result["baseline_current_suite"]["exit"] == 0
          and (args.recheck or result["baseline_with_proposed"]["exit"] == 0)
          and result["repro_ea03_ea04"]["exit"] == 0 and result["repro_ea03_ea04"]["observed"] == 2)
    for m in result["mutants"]:
        if args.recheck:
            ok = ok and m["killed_by_current_suite"]
            print(f'{m["name"]}: killed by current suite={m["killed_by_current_suite"]} '
                  f'{m["current_suite"]["failed_named_tests"]}')
            continue
        expected_survival = not m["control"]
        ok = ok and m["current_suite"]["built"] and m["survives_current_suite"] == expected_survival
        ok = ok and (m["control"] or m["killed_by_proposed"])
        print(f'{m["name"]}: survives current={m["survives_current_suite"]} '
              f'killed by proposed={m["killed_by_proposed"]} {m["with_proposed"]["failed_proposed_tests"]}')
    print("baseline current/proposed exit:", result["baseline_current_suite"]["exit"],
          result.get("baseline_with_proposed", {}).get("exit", "skipped"), "repro exit/observed:",
          result["repro_ea03_ea04"]["exit"], result["repro_ea03_ea04"]["observed"],
          "sources unchanged:", result["sources_unchanged"])
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
