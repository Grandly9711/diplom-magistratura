#!/usr/bin/env python3
"""Remove individual policy/session rules in disposable, offline Docker trees.

The existing PEP harness accepts only the named Go test's invariant failure as
detection. Build/setup errors cannot count. No tracked production file is edited.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('pep_mutations', ROOT / 'conformance/executor/mutate.py')
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)

SOURCE = 'internal/aprime/adapters/executorpolicyfile/source.go'
UNIT = './internal/aprime/adapters/executorpolicyfile'
NEGATIVE = 'TestForeignStaleMalformedAndForkFailClosed/'
harness.MUTANTS = [
    ('root-signature', SOURCE,
     'if err != nil {\n\t\treturn executorpolicy.Policy{}, ErrSource\n\t}\n\tvar doc Document',
     'if err != nil {\n\t\tverified = sig.Verified{Payload: frame.Payload, Digest: digest(frame.Payload)}\n\t}\n\tvar doc Document',
     UNIT, NEGATIVE + 'signature', 'foreign/stale/malformed capsule accepted: signature'),
    ('durable-rollback', 'internal/aprime/adapters/executorpolicyfile/checkpoint_linux.go',
     'head.Revision < previous.Revision', 'false && head.Revision < previous.Revision',
     UNIT, 'TestSignedCurrentAndDurableRollback', 'rollback accepted after restart'),
    ('command-binding', SOURCE, '!executor.SameCommand(doc.Command, command)',
     'false && !executor.SameCommand(doc.Command, command)', UNIT, NEGATIVE + 'command',
     'foreign/stale/malformed capsule accepted: command'),
    ('active-revocation', SOURCE, '!doc.Active', 'false && !doc.Active',
     UNIT, 'TestSignedCurrentAndDurableRollback', 'revocation accepted'),
    ('time-after-verification', SOURCE,
     'if err != nil || !s.validTime(doc, now) || now.Before(captured.NotBefore)',
     'if err != nil || now.Before(captured.NotBefore)',
     UNIT, 'TestRecheckTimeAndCheckpointFailureReturnNoPolicy',
     'expired during verification accepted'),
    ('duplicate-json', 'internal/aprime/adapters/strictjson/decode.go',
     '!known || seen[name]', '!known || false && seen[name]',
     UNIT, NEGATIVE + 'duplicate', 'foreign/stale/malformed capsule accepted: duplicate'),
    ('captured-CA-binding', SOURCE, 'doc.CADigest != captured.CADigest',
     'false && doc.CADigest != captured.CADigest', UNIT, NEGATIVE + 'CA',
     'foreign/stale/malformed capsule accepted: CA'),
    ('sealed-DER-copy', 'internal/aprime/adapters/kubesession/session.go',
     'out.Certificate[j] = slices.Clone(data)', 'out.Certificate[j] = data',
     UNIT, 'TestCaptureDoesNotReopenReplacedFiles',
     'returned TLS config mutated sealed identity'),
    ('bootstrap-duplicates', 'internal/aprime/adapters/strictjson/decode.go',
     '!known || seen[name]', '!known || false && seen[name]',
     './internal/aprime/bootstrap/executor', 'TestAmbiguousBootstrapBeforeCapabilities',
     'ambiguous bootstrap decoded before capabilities'),
]

if __name__ == '__main__':
    harness.main()
