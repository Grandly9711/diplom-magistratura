#!/usr/bin/env python3
"""Offline semantic removals require named assertion failures, never build errors.

Only disposable copied sources change. These unit oracles cover crypto/raw bytes
and opaque grants; actual KMS/SQL/TLS/COMMIT faults are in the separate live run.
"""
import importlib.util
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('sign_mutants',ROOT/'conformance/observationmatch/mutate.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
ENVELOPE='internal/aprime/adapters/outcomecrypto/envelope.go'
UNIT='TestKMSEnvelopeWireAndAuthenticatedBytes/refuse-'
runner.MUTANTS=[
 ('actual-ECDSA',ENVELOPE,'if ecdsa.VerifyASN1(pub, hash[:], signature.Bytes) {','if ecdsa.VerifyASN1(pub, hash[:], signature.Bytes) || len(signature.Bytes)>0 {',UNIT+'signature','unverified envelope accepted: signature'),
 ('exact-frozen-bytes','internal/aprime/application/outcomefreeze/service.go','!slices.Equal(c.Payload, stored.Payload)','false && !slices.Equal(c.Payload, stored.Payload)','TestKMSMarkerAndFrozenProofPrecedeAllContacts/poisoned-payload','unqualified KMS contact: poisoned-payload'),
 ('PAE-digest',ENVELOPE,'Digest(pae) != c.SigningInputDigest','false && Digest(pae) != c.SigningInputDigest',UNIT+'PAE-digest','unverified envelope accepted: PAE-digest'),
 ('same-verified-bytes',ENVELOPE,'!bytes.Equal(frame.Payload, c.Payload)','false && !bytes.Equal(frame.Payload, c.Payload)',UNIT+'expected-payload','unverified envelope accepted: expected-payload'),
 ('actual-SPKI-digest',ENVELOPE,'Digest(c.Authority.Policy.PublicKeySPKI) != c.Authority.Policy.PublicKeyDigest','false && Digest(c.Authority.Policy.PublicKeySPKI) != c.Authority.Policy.PublicKeyDigest',UNIT+'SPKI-digest','unverified envelope accepted: SPKI-digest'),
 ('copied-grant-once','internal/aprime/application/outcomesign/service.go','w := c.wire','c.once <- struct{}{}; w := c.wire','TestKMSOpaqueGrantRefusesCopies','copied KMS grant reused'),
]


if __name__=='__main__':runner.main()
