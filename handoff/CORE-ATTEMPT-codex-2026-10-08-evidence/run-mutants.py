#!/usr/bin/env python3
"""Reproduce eight local FSM counterexamples without editing repository sources.

The reviewer supplies a new output directory. Go overlays replace state.go in
temporary files; a mutant is accepted as killed only when the intended test
fails with its semantic diagnostic, rather than with a compiler error.
"""

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    """Run the fixed mutation set and exit nonzero on survival or source drift."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    source = root / "internal/aprime/attempt/state.go"
    original = source.read_text(encoding="utf-8")
    go = shutil.which("go")
    if go is None:
        parser.error("go is not available in PATH")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    mutants = [
        ("redispatch", "case Indeterminate:\n\t\tswitch event {",
         "case Indeterminate:\n\t\tswitch event {\n\t\tcase DispatchCommitted:\n\t\t\treturn Executing, nil",
         "TestNoRedispatchAfterPossibleDispatch", "redispatch reachable after marker"),
        ("absence-as-no-effect", "case CurrentAbsenceObserved:\n\t\t\treturn ReconciledAbsent, nil",
         "case CurrentAbsenceObserved:\n\t\t\treturn FailedNoEffect, nil",
         "TestCurrentAbsenceIsNotNoEffectProof", "current absence became"),
        ("reopen-terminal", "func Transition(state State, event Event) (State, error) {",
         "func Transition(state State, event Event) (State, error) {\n\tif state.Terminal() && event == DispatchCommitted {\n\t\treturn Executing, nil\n\t}",
         "TestTerminalOutcomesCannotBeOverwritten", "forbidden"),
        ("receipt-as-success", "case ResponseReceived:\n\t\t\treturn Verifying, nil",
         "case ResponseReceived:\n\t\t\treturn Succeeded, nil",
         "TestReceiptDoesNotFinalizeSuccess", "receipt finalized"),
        ("cancel-after-marker", "case Executing:\n\t\tswitch event {",
         "case Executing:\n\t\tswitch event {\n\t\tcase CancelBeforeDispatch:\n\t\t\treturn Cancelled, nil",
         "TestCancellationCannotErasePossibleDispatch", "forbidden"),
        ("unknown-as-accepted",
         'return state, fmt.Errorf("%w: state=%q event=%q", ErrInvalidTransition, state, event)',
         "_ = fmt.Sprint(state, event)\n\treturn state, nil",
         "TestUnknownInputsFailClosed", "forbidden"),
        ("reconciled-effect-as-noeffect",
         "case Reconciling:\n\t\tswitch event {\n\t\tcase EffectObserved:\n\t\t\treturn Succeeded, nil",
         "case Reconciling:\n\t\tswitch event {\n\t\tcase EffectObserved:\n\t\t\treturn FailedNoEffect, nil",
         "TestTransitionsMatchCanonicalDiagram", "diagram succeeded"),
        ("noop-as-cancelled", "case GuardNoOp:\n\t\t\treturn NoOp, nil",
         "case GuardNoOp:\n\t\t\treturn Cancelled, nil",
         "TestTerminalOutcomesCannotBeOverwritten", 'want "noop"'),
    ]
    results = []
    with tempfile.TemporaryDirectory(prefix="aprime-attempt-mutants-") as directory:
        temporary = Path(directory)
        for name, old, new, test, diagnostic in mutants:
            expected_count = 2 if name == "absence-as-no-effect" else 1
            if original.count(old) != expected_count:
                raise RuntimeError(f"mutation anchor changed: {name}")
            changed = original.replace(old, new)
            replacement = temporary / (name + ".go")
            replacement.write_text(changed, encoding="utf-8")
            overlay = temporary / (name + ".json")
            overlay.write_text(json.dumps({"Replace": {str(source): str(replacement)}}))
            command = [go, "test", "-count=1", "-overlay", str(overlay),
                       "-run", "^" + test + "$", "-v", "./internal/aprime/attempt"]
            process = subprocess.run(command, cwd=root, env=os.environ, text=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     timeout=90)
            (output / (name + ".txt")).write_text(process.stdout)
            (output / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), changed.splitlines(True),
                fromfile="state.go", tofile="mutant/state.go")))
            result = {"name": name, "test": test, "exit": process.returncode,
                      "killed_for_expected_reason": process.returncode != 0
                      and diagnostic in process.stdout
                      and "build failed" not in process.stdout,
                      "command": command}
            results.append(result)
            (output / "mutants.json").write_text(json.dumps(results, indent=2) + "\n")
            print(json.dumps(result), flush=True)
    unchanged = source.read_text(encoding="utf-8") == original
    (output / "source.sha256").write_text(
        hashlib.sha256(source.read_bytes()).hexdigest() + "  " + str(source) + "\n")
    if not unchanged or not all(result["killed_for_expected_reason"] for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
