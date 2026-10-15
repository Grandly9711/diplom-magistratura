#!/usr/bin/env python3
"""Extend the original overlay suite for the independent GR-01/02 review."""

import importlib.util
from pathlib import Path


original = Path(__file__).resolve().parent.parent / "DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/run-mutants.py"
spec = importlib.util.spec_from_file_location("gate_mutations", original)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

# Both the current stage and retained history now reject Changing. We weaken
# both for the original stage mutant; a separate new mutant isolates history.
runner.MUTANTS = [m if m[0] != "abort-after-changing" else (
    "abort-after-changing", "if !stage || c.changeStarted(in.ChangeID) ||",
    "if !(stage || g.Stage == app.GateChanging) ||",
    "DG27-abort-binding-rejection/changing", "abort accepted invalid stage/basis")
    for m in runner.MUTANTS]
runner.MUTANTS.extend([
    ("refusal-global-ledger-coupling",
     "\tif marker != nil && marker.Use == app.DispatchRefused {",
     "\tif marker != nil && c.records.Gate.UseLedgerVersion != marker.Receipt.Number { return app.NeverAuthorizedProofRef{}, app.ErrGateConflict }\n\tif marker != nil && marker.Use == app.DispatchRefused {",
     "GR01-unrelated-scope-does-not-block-refusal", "unrelated scope blocked refusal"),
    ("fixture-stage-regression",
     "permitted := (from == app.GateQuiescing && (stage == app.GateDraining || stage == app.GateDrained)) ||\n\t\t\t\t(from == app.GateDraining && stage == app.GateDrained) || (from == app.GateChanging && stage == app.GateValidated)",
     "permitted := from != app.GateOpen && (stage == app.GateDraining || stage == app.GateDrained || stage == app.GateValidated)",
     "GR02-stage-hook-never-regresses-changing", "Changing stage regressed through setup hook"),
    ("abort-forgets-changing-history", " || c.changeStarted(in.ChangeID)", "",
     "GR02-changing-history-survives-projection-regression", "abort ignored committed Changing history"),
])

if __name__ == "__main__":
    runner.main()
