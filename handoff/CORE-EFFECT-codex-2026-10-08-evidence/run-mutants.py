#!/usr/bin/env python3
"""Check Effect metadata invariants using semantic Go overlays, without edits.

Use --output with a new directory. The runner first requires the unmodified pure
domain packages to pass with -race, then requires each weakened rule to fail its
named test with the expected diagnostic. A build error is never a killed mutant.
No cluster, database, dispatch, or cryptographic verification is exercised.
"""

import argparse
import datetime
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    """Preserve commands, diffs and diagnostics; reject survival or source drift."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    source = root / "internal/aprime/effect/aggregate.go"
    original = source.read_text(encoding="utf-8")
    paths = sorted(root.glob("internal/aprime/**/*.go"))
    paths.append(root / "handoff/diagrams/09-effect-attempt-state.mmd")
    before = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    go = shutil.which("go")
    if go is None:
        parser.error("go is not available in PATH")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    metadata = {
        "started_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "go_version": subprocess.check_output([go, "version"], text=True).strip(),
        "source_hashes_before": before,
    }
    (output / "sources.sha256").write_text("".join(f"{digest}  {name}\n" for name, digest in before.items()))
    baseline = [go, "test", "-race", "-count=1", "-v", "./internal/aprime/..."]
    process = subprocess.run(baseline, cwd=root, env=os.environ, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
    (output / "baseline-race.txt").write_text(process.stdout)
    metadata["baseline"] = {"command": baseline, "exit": process.returncode}
    (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    if process.returncode:
        raise SystemExit("unmodified baseline failed")
    mutants = [
        ("retry-without-proof",
         "\tif len(e.attempts) != 0 && !e.retryEligible(e.attempts[len(e.attempts)-1]) {\n\t\treturn e, ErrRetry\n\t}\n",
         "", "TestRetryEligibilityForEveryOutcome", "unsafe retry accepted"),
        ("absence-allows-retry", "switch previous.State {\n\tcase attempt.FailedNoEffect:",
         "switch previous.State {\n\tcase attempt.ReconciledAbsent:\n\t\treturn true\n\tcase attempt.FailedNoEffect:",
         "TestRetryEligibilityForEveryOutcome", "unsafe retry accepted from reconciled_absent"),
        ("unbound-basis",
         " ||\n\t\tinput.Basis.Binding != (Binding{Identity: e.identity, AttemptID: current.ID})",
         "", "TestBasisMustMatchEventAndExactBinding", "invalid basis accepted"),
        ("wrong-basis-kind", "input.Basis.Kind != kind || ", "",
         "TestBasisMustMatchEventAndExactBinding", "invalid basis accepted"),
        ("missing-reservation", "if !reference(input.ReservationRef) {",
         "if input.Event != attempt.GuardAllow && !reference(input.ReservationRef) {",
         "TestRetryRequiresFreshGuardAndReservation", "stale or missing reservation/Guard accepted"),
        ("reused-reservation", "if previous.ReservationRef == input.ReservationRef {",
         "if input.Event != attempt.GuardAllow && previous.ReservationRef == input.ReservationRef {",
         "TestRetryRequiresFreshGuardAndReservation", "stale or missing reservation/Guard accepted"),
        ("reused-basis", "if kind != \"\" && e.usedBasis(input.Basis) {",
         "if kind == \"\" && e.usedBasis(input.Basis) {",
         "TestRetryRequiresFreshGuardAndReservation", "stale or missing reservation/Guard accepted"),
        ("history-alias", "return append([]AttemptSnapshot(nil), e.attempts...)",
         "return e.attempts", "TestIdentityAndSnapshotsAreDetached", "snapshot alias changed previous proposal"),
        ("proposal-alias", "e.attempts = append([]AttemptSnapshot(nil), e.attempts...)",
         "// Mutant shares proposal history.", "TestIdentityAndSnapshotsAreDetached", "snapshot alias changed previous proposal"),
        ("uncertainty-erases-dispatch", "switch input.Event {\n\tcase attempt.GuardAllow:",
         "switch input.Event {\n\tcase attempt.EvidenceUnavailable:\n\t\tupdated.Dispatch = NotCommitted\n\tcase attempt.GuardAllow:",
         "TestUncertaintyPreservesDispatchAndCannotCarryProof", "uncertainty erased dispatch history"),
        ("duplicate-attempt-id", "if previous.ID == id {", "if previous.ID == id && id == \"\" {",
         "TestReferencesAndAttemptIDsFailClosed", "duplicate attempt accepted"),
        ("historical-attempt-input",
         "if len(e.attempts) == 0 || e.attempts[len(e.attempts)-1].ID != id {",
         "if len(e.attempts) == 0 {", "TestHistoricalAttemptCannotBeAdvanced", "non-current attempt accepted"),
        ("overflow-wraps",
         "if e.version == math.MaxInt64 || current.Version == math.MaxInt64 {",
         "if e.version == math.MaxInt64 && current.Version == math.MaxInt64 {",
         "TestVersionOverflowFailsClosed", "version overflow accepted"),
        ("uncertain-event-carries-proof", "if input.Basis != (Basis{}) {",
         "if input.Event == attempt.GuardAllow && input.Basis != (Basis{}) {",
         "TestUncertaintyPreservesDispatchAndCannotCarryProof", "uncertain event accepted proof"),
        # Non-adjacent history and terminal Guard bases, from Claude EA-01/02.
        ("retry-checks-first-attempt", "!e.retryEligible(e.attempts[len(e.attempts)-1])",
         "!e.retryEligible(e.attempts[0])", "TestHistoryRulesSpanEveryPreviousAttempt",
         "second open attempt accepted"),
        ("duplicate-id-latest-only",
         "\tfor _, previous := range e.attempts {\n\t\tif previous.ID == id {\n\t\t\treturn e, ErrAttempt\n\t\t}\n\t}\n",
         "\tif len(e.attempts) != 0 && e.attempts[len(e.attempts)-1].ID == id {\n\t\treturn e, ErrAttempt\n\t}\n",
         "TestHistoryRulesSpanEveryPreviousAttempt", "ID of a non-latest attempt reused"),
        ("reservation-adjacent-only",
         "\t\tfor _, previous := range e.attempts {\n\t\t\tif previous.ReservationRef == input.ReservationRef {",
         "\t\tfor _, previous := range e.attempts[max(0, len(e.attempts)-2):] {\n\t\t\tif previous.ReservationRef == input.ReservationRef {",
         "TestHistoryRulesSpanEveryPreviousAttempt", "attempt-1-reservation reused two attempts later"),
        ("basis-adjacent-only", "\tfor _, previous := range e.attempts {\n\t\tfor _, recorded := range",
         "\tfor _, previous := range e.attempts[max(0, len(e.attempts)-2):] {\n\t\tfor _, recorded := range",
         "TestHistoryRulesSpanEveryPreviousAttempt", "reused two attempts later"),
        ("guard-outcome-dropped", "\tif state.Terminal() {\n\t\tupdated.Outcome = input.Basis",
         "\tif state.Terminal() && input.Event != attempt.GuardDeny && input.Event != attempt.GuardNoOp {\n\t\tupdated.Outcome = input.Basis",
         "TestGuardOutcomesKeepTheirBasis", "lost its terminal basis"),
    ]
    results = []
    with tempfile.TemporaryDirectory(prefix="aprime-effect-mutants-") as directory:
        temporary = Path(directory)
        for name, old, new, test, diagnostic in mutants:
            if original.count(old) != 1:
                raise RuntimeError(f"mutation anchor changed: {name}")
            changed = original.replace(old, new)
            replacement = temporary / (name + ".go")
            replacement.write_text(changed, encoding="utf-8")
            overlay = temporary / (name + ".json")
            overlay.write_text(json.dumps({"Replace": {str(source): str(replacement)}}))
            command = [go, "test", "-count=1", "-overlay", str(overlay),
                       "-run", "^" + test + "$", "-v", "./internal/aprime/effect"]
            process = subprocess.run(command, cwd=root, env=os.environ, text=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
            (output / (name + ".txt")).write_text(process.stdout)
            (output / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), changed.splitlines(True),
                fromfile="aggregate.go", tofile="mutant/aggregate.go")))
            result = {"name": name, "test": test, "exit": process.returncode,
                      "killed_for_expected_reason": process.returncode == 1
                      and diagnostic in process.stdout and "--- FAIL: " + test in process.stdout
                      and "build failed" not in process.stdout and "setup failed" not in process.stdout,
                      "command": command}
            results.append(result)
            (output / "mutants.json").write_text(json.dumps(results, indent=2) + "\n")
            print(json.dumps({k: result[k] for k in ("name", "exit", "killed_for_expected_reason")}), flush=True)
    after = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    metadata["source_hashes_after"] = after
    metadata["source_unchanged"] = before == after
    metadata["finished_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    metadata["mutants"] = results
    (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    if before != after or not all(result["killed_for_expected_reason"] for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
