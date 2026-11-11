#!/usr/bin/env python3
"""Offline Docker authority/locked-proof/PAE removals; require named assertions."""
import importlib.util
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('freeze_mutants',ROOT/'conformance/observationmatch/mutate.py')
harness=importlib.util.module_from_spec(spec);spec.loader.exec_module(harness)
APP='internal/aprime/application/outcomefreeze/service.go'
AUTH='internal/aprime/application/outcomefreeze/authority.go'
TEST='TestFreezeRechecksLockedAuthorityAndProof/'
harness.MUTANTS=[
 ('locked-proof',APP,'candidate, err := s.assess(ctx, p.expected, locked, p.candidate.IssuedAt)','candidate, err := p.candidate, error(nil)',TEST+'actual-Witness-signature','changed locked freeze accepted: actual-Witness-signature'),
 ('current-outcome-epoch',APP,'registry(a) != snapshot.Registry','false && registry(a) != snapshot.Registry',TEST+'authority-epoch','changed locked freeze accepted: authority-epoch'),
 ('outcome-purpose',AUTH,'p.Purpose == Purpose','true','TestOutcomeAuthorityActualRootSignatureAndPolicy/purpose','untrusted outcome authority accepted: purpose'),
 ('outcome-floor',AUTH,'p.Epoch >= anchor.MinimumEpoch','true','TestOutcomeAuthorityActualRootSignatureAndPolicy/floor','untrusted outcome authority accepted: floor'),
 ('actual-root-signature','internal/aprime/adapters/dsse/envelope.go','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) || len(signature)==ed25519.SignatureSize {','TestOutcomeAuthorityActualRootSignatureAndPolicy/root-signature','untrusted outcome authority accepted: root-signature'),
 ('signing-input-PAE','internal/aprime/adapters/outcomecodec/freeze.go','SigningInputDigest: hash(pae)','SigningInputDigest: hash(pae[len(pae)-len(payload):])','TestFreezeExactPayloadAndPAEBeforeAnySigner','frozen DSSE signing input differs from exact PAE'),
 ('first-issuedAt-retry',APP,'issuedAt := snapshot.IssuedAt','issuedAt := snapshot.Proof.Current.Stored.Context.DatabaseNow','TestFreezeKeepsFirstIssuedAtAcrossCommitAndRetry','retry regenerated issuedAt or payload'),
]

if __name__=='__main__':harness.main()
