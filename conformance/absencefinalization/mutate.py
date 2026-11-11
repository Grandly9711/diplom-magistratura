#!/usr/bin/env python3
"""Named semantic terminal-proof failures in disposable offline Docker trees."""
import importlib.util
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('absence_mutants',ROOT/'conformance/observationmatch/mutate.py')
harness=importlib.util.module_from_spec(spec);spec.loader.exec_module(harness)
CORE='internal/aprime/application/absencefinalization/service.go'
TEST='TestFinalizerRechecksSelectedCurrentProof/'
harness.MUTANTS=[
 ('terminal-locked-verification',CORE,'b, err := s.assess(ctx, a.expected, locked)','b, err := a.binding, error(nil)',TEST+'signature','stale terminal proof applied: signature'),
 ('recorded-version',CORE,'r.Conditions.AttemptVersion != c.AttemptVersion','false && r.Conditions.AttemptVersion != c.AttemptVersion',TEST+'recorded-state','stale terminal proof applied: recorded-state'),
 ('recorded-binding',CORE,'b != r.Binding','false && b != r.Binding','TestFinalizerRejectsForeignRecordedBinding','foreign recorded binding authorized'),
 ('terminal-signature','internal/aprime/adapters/dsse/envelope.go','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) || len(signature)==ed25519.SignatureSize {','TestForgedSelectionAndValidLabelCannotReplaceSignature','forged selection authorized invalid actual signature'),
 ('absence-only','internal/aprime/application/observationselection/service.go','r.DesiredState != "currently_absent" || r.Incarnation != "absent" || r.EffectHistory != "unknown"','false','TestPresentFactsNeverDeriveAbsenceTerminal','present signed facts authorized an absence terminal'),
 ('terminal-epoch','internal/aprime/application/observationselection/service.go','c != snapshot.Conditions','false && c != snapshot.Conditions',TEST+'epoch','stale terminal proof applied: epoch'),
]

if __name__=='__main__':harness.main()
