#!/usr/bin/env python3
"""Offline consumer rule removals must fail named semantic Go assertions.

Only a disposable copy changes. Build/setup failures are not detections; real
KMS/CLI/network-none and exit-code behavior are verified by the separate profile.
"""
import importlib.util
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('offline_mutants',ROOT/'conformance/observationmatch/mutate.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
APP='internal/aprime/application/outcomeverify/service.go'
STATE='internal/aprime/application/outcomeverify/state.go'
runner.MUTANTS=[
 ('independent-CI',APP,'intake.SameContext(e.Context, p.Request)','(true || intake.SameContext(e.Context, p.Request))','TestOfflineForeignIndependentCI/principal','foreign offline CI accepted: principal'),
 ('immutable-subject',APP,'d.Subject[0].Digest.SHA256 == strings.TrimPrefix(c.ArtifactDigest, "sha256:")','(true || d.Subject[0].Digest.SHA256 == strings.TrimPrefix(c.ArtifactDigest, "sha256:"))','TestOfflineSignedSemanticForgeries/subject','signed offline forgery accepted: subject'),
 ('nested-Witness-signature','internal/aprime/adapters/dsse/envelope.go','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) || len(signature)==ed25519.SignatureSize {','TestOfflineSignedSemanticForgeries/nested-signature','signed offline forgery accepted: nested-signature'),
 ('revoked-state',STATE,'d.Status == "active"','(true || d.Status == "active")','TestOfflineSignedStateRefusals/outcome-revoked','offline state refusal missing: outcome-revoked'),
 ('snapshot-freshness',STATE,'at.Sub(d.IssuedAt) < time.Duration(maxAge)*time.Millisecond','(true || at.Sub(d.IssuedAt) < time.Duration(maxAge)*time.Millisecond)','TestOfflineSignedStateRefusals/snapshot-stale','offline state refusal missing: snapshot-stale'),
 ('exclusive-snapshot-boundary',STATE,'at.Sub(d.IssuedAt) < time.Duration(maxAge)*time.Millisecond','at.Sub(d.IssuedAt) <= time.Duration(maxAge)*time.Millisecond','TestOfflineSnapshotAgeBoundary','offline snapshot accepted at exclusive freshness boundary'),
 ('result-freshness-bound',APP,'os.IssuedAt.Add(time.Duration(c.MaxSnapshotAgeMilliseconds) * time.Millisecond), ws.IssuedAt.Add(time.Duration(c.MaxSnapshotAgeMilliseconds) * time.Millisecond), ','','TestOfflineResultCapsSnapshotFreshness','offline result extends beyond snapshot freshness'),
 ('canonical-profile','internal/aprime/adapters/outcomecodec/offline.go','!bytes.Equal(canonical, payload)','false && !bytes.Equal(canonical, payload)','TestOfflineSignedNoncanonicalProfileRefused','noncanonical offline profile accepted'),
]


if __name__=='__main__':runner.main()
