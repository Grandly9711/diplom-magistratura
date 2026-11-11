#!/usr/bin/env python3
"""Offline Docker semantic proof/CI/signature removals; build errors never count."""
import importlib.util
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('outcome_mutants',ROOT/'conformance/observationmatch/mutate.py')
harness=importlib.util.module_from_spec(spec);spec.loader.exec_module(harness)
APP='internal/aprime/application/outcomepreparation/service.go'
TEST='TestOutcomePreparationRejectsForeignProof/'
harness.MUTANTS=[
 ('retained-CI-context',APP,'!intake.SameContext(e.Context, p.Context)','false && !intake.SameContext(e.Context, p.Context)',TEST+'client','foreign outcome preparation accepted: client'),
 ('qualified-terminal',APP,'p.AttemptState != absence.State','false && p.AttemptState != absence.State',TEST+'attempt-phase','foreign outcome preparation accepted: attempt-phase'),
 ('full-selected-binding',APP,'b != want','false && b != want',TEST+'binding','foreign outcome preparation accepted: binding'),
 ('actual-Witness-signature','internal/aprime/adapters/dsse/envelope.go','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) || len(signature)==ed25519.SignatureSize {','TestOutcomePreparationReverifiesForgedTerminalSignature','forged terminal valid metadata replaced actual Witness signature'),
 ('absence-only',APP,'result.DesiredState != "currently_absent" || result.Incarnation != "absent" || result.EffectHistory != "unknown"','false','TestOutcomePreparationNeverPromotesPresentOrWrongArtifact/present','present evidence promoted to absence statement'),
 ('subject-template','internal/aprime/adapters/outcomecodec/statement.go','|| executorcodec.ValidateCreate(','|| false && executorcodec.ValidateCreate(','TestOutcomePreparationNeverPromotesPresentOrWrongArtifact/artifact','subject artifact differs from exact retained Create template'),
]

if __name__=='__main__':harness.main()
