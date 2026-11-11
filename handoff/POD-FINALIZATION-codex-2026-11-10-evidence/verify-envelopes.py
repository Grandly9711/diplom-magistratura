#!/usr/bin/env python3
"""Rebuild DSSE PAE without project code and check recorded Ed25519 signatures.

Only saved public lab bytes/keys are used. OpenSSL verifies cryptography; this
does not replay current authority, TLS, Kubernetes or independent acceptance.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = dict(passed=False, cleanup=False, envelopes=[], trustBundles=[], negativeEnvelopes=[])
    try:
        report['openssl'] = subprocess.check_output(['openssl', 'version'], text=True).strip()
        with tempfile.TemporaryDirectory(prefix='pod-proof-public-crypto-') as temporary:
            folder = Path(temporary)

            def verify(frame, public, der=False, expected=0):
                payload = base64.b64decode(frame['payload'], validate=True)
                typ = frame['payloadType'].encode('utf-8')
                pae = b'DSSEv1 ' + str(len(typ)).encode() + b' ' + typ + b' ' + str(len(payload)).encode() + b' ' + payload
                assert len(frame['signatures']) == 1
                (folder / 'pae').write_bytes(pae)
                (folder / 'signature').write_bytes(base64.b64decode(frame['signatures'][0]['sig'], validate=True))
                (folder / 'public').write_bytes(public)
                command = ['openssl', 'pkeyutl', '-verify', '-rawin', '-pubin', '-inkey', str(folder / 'public'),
                           '-sigfile', str(folder / 'signature'), '-in', str(folder / 'pae')]
                if der:
                    command += ['-keyform', 'DER']
                p = subprocess.run(command, capture_output=True, text=True, timeout=10)
                assert p.returncode == expected, (p.stdout, p.stderr)
                return payload, p

            for directory in ('live-01', 'live-02', 'selection-regression-live-01'):
                public = HERE / directory / 'public'
                trust_frame = json.loads((public / 'witness-trust.json').read_text())
                assert trust_frame['payloadType'] == 'application/vnd.aprime.witness-trust.v1+json'
                trust_bytes, _ = verify(trust_frame, (public / 'witness-root.pem').read_bytes())
                trust = json.loads(trust_bytes)
                report['trustBundles'].append(dict(path=str((public / 'witness-trust.json').relative_to(HERE)), exit=0))
                key = base64.b64decode(trust['publicKey'], validate=True)
                assert len(key) == 32
                spki = bytes.fromhex('302a300506032b6570032100') + key
                for path in sorted(public.glob('pod-proof-*.json')):
                    stored = json.loads(path.read_text())
                    signed = stored['Signed']
                    # PostgreSQL encode(bytea,'base64') wraps only the stored
                    # outer strings with LF. The signed frame itself stays exact.
                    frame = json.loads(base64.b64decode(signed['Envelope'].replace('\n', ''), validate=True))
                    assert frame['payloadType'] == 'application/vnd.aprime.pod-observation.v1+json'
                    payload, _ = verify(frame, spki, True)
                    assert payload == base64.b64decode(signed['Payload'].replace('\n', ''), validate=True)
                    digest = 'sha256:' + hashlib.sha256(payload).hexdigest()
                    assert digest == signed['PayloadDigest']
                    message = json.loads(payload)
                    assert message['keyID'] == trust['keyId'] and message['version'] == 'aprime-pod-observation/v1'
                    report['envelopes'].append(dict(path=str(path.relative_to(HERE)), payloadDigest=digest, exit=0))
                if directory == 'live-02':
                    path = public / 'negative-wrong-key-frame.json'
                    negative = json.loads(path.read_text())
                    frame = json.loads(base64.b64decode(negative['Envelope'].replace('\n', ''), validate=True))
                    assert frame['payloadType'] == 'application/vnd.aprime.pod-observation.v1+json'
                    payload, result = verify(frame, spki, True, expected=1)
                    assert payload == base64.b64decode(negative['Payload'].replace('\n', ''), validate=True)
                    assert base64.b64decode(negative['WitnessPublicKey'], validate=True) == key
                    report['negativeEnvelopes'].append(dict(path=str(path.relative_to(HERE)),
                        payloadDigest='sha256:' + hashlib.sha256(payload).hexdigest(), exit=result.returncode,
                        stdout=result.stdout, stderr=result.stderr, keySource='verified witness-trust bundle'))
        assert len(report['envelopes']) == 13 and len(report['trustBundles']) == 3 and len(report['negativeEnvelopes']) == 1
        report.update(passed=True, cleanup=True)
    except Exception as error:
        report.update(errorType=type(error).__name__, diagnostic=str(error))
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print('PASS: thirteen Pod envelopes, three trust bundles and wrong-key refusal verified by OpenSSL' if report['passed'] else 'FAIL: recorded envelope check')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
