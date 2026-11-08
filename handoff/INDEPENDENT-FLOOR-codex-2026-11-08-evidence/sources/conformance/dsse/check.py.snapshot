#!/usr/bin/env python3
"""Exercise real DSSE/Ed25519 CLI I/O and semantic mutants in disposable copies.

The caller supplies a new output directory. Only public RFC 8032 test material is
used; temporary signing keys are removed after OpenSSL exits. This checks bytes
and signatures, not Statement semantics, Kubernetes outcomes or trust freshness.
"""
import argparse
import base64
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ('./internal/aprime/application/signature', './internal/aprime/adapters/dsse', './cmd/aprime-verify', './internal/architecture')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    commands = []

    def run(argv, cwd=ROOT, expected=0, oracle=None):
        result = subprocess.run(argv, cwd=cwd, text=True, capture_output=True, timeout=180)
        commands.append(dict(argv=list(map(str, argv)), cwd=str(cwd), exit_code=result.returncode,
                             stdout=result.stdout, stderr=result.stderr, expected=expected, oracle=oracle))
        (out / 'commands.json').write_text(json.dumps(commands, indent=2) + '\n')
        if expected == 'test_failure':
            assert result.returncode == 1 and '--- FAIL: ' + oracle in result.stdout, commands[-1]
        else:
            assert result.returncode == expected, commands[-1]
        return result.stdout

    run(['go', 'version'])
    run(['openssl', 'version'])
    run(['go', 'test', '-race', '-count=1', *PACKAGES])
    run(['go', 'test', './internal/aprime/adapters/dsse', '-run=^$', '-fuzz=^FuzzVerifyNeverPanics$', '-fuzztime=15s', '-parallel=2'])
    binary = out / 'aprime-verify'
    run(['go', 'build', '-o', str(binary), './cmd/aprime-verify'])
    vectors = json.loads((ROOT / 'internal/aprime/adapters/dsse/testdata/ed25519-v1.json').read_text())
    with tempfile.TemporaryDirectory(prefix='dsse-openssl-', dir=out) as directory:
        scratch = Path(directory)
        seed = bytes.fromhex('9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60')
        private = scratch / 'public-test-seed.pk8'
        private.write_bytes(bytes.fromhex('302e020100300506032b657004220420') + seed)
        private.chmod(0o600)
        for i, v in enumerate(vectors):
            body = base64.b64decode(v['payload_base64'])
            typ = v['payload_type'].encode('utf-8')
            pae = b'DSSEv1 ' + str(len(typ)).encode() + b' ' + typ + b' ' + str(len(body)).encode() + b' ' + body
            assert pae.hex() == v['pae_hex']
            message, signature = scratch / 'message', scratch / 'signature'
            message.write_bytes(pae)
            run(['openssl', 'pkeyutl', '-sign', '-rawin', '-inkey', str(private), '-keyform', 'DER', '-in', str(message), '-out', str(signature)])
            assert signature.read_bytes().hex() == v['signature_hex'], v['name']
            der = bytes.fromhex('302a300506032b6570032100' + v['public_key_hex'])
            public = scratch / 'public.pem'
            public.write_bytes(b'-----BEGIN PUBLIC KEY-----\n' + base64.b64encode(der) + b'\n-----END PUBLIC KEY-----\n')
            envelope = scratch / 'envelope.json'
            envelope.write_text(json.dumps(v['envelope']))
            command = [str(binary), '--envelope', str(envelope), '--public-key', str(public), '--payload-type', v['payload_type'], '--payload-sha256', v['payload_sha256']]
            result = json.loads(run(command))
            assert result == dict(signature='valid', payloadType=v['payload_type'], payloadSHA256=v['payload_sha256'], publicKeySHA256='sha256:' + hashlib.sha256(bytes.fromhex(v['public_key_hex'])).hexdigest())
            wrong = command.copy()
            wrong[-1] = 'sha256:' + '0' * 64
            assert run(wrong, expected=1) == ''
            damaged = dict(v['envelope'])
            damaged['payload'] = base64.b64encode(body + b'!').decode()
            envelope.write_text(json.dumps(damaged))
            assert run(command, expected=1) == ''
    binary.unlink()
    # Copies include real tests and vectors; only the single named rule changes.
    # A mutant counts only when its named semantic assertion fails, never setup.
    target = 'internal/aprime/adapters/dsse/envelope.go'
    original = (ROOT / target).read_text()
    mutants = [
        ('raw-payload', 'return append([]byte(header), payload...), nil', '_ = header; return append([]byte(nil), payload...), nil', 'TestIndependentOpenSSLVectors'),
        ('skip-signature', 'if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {', 'if len(signature) == ed25519.SignatureSize && len(message) >= 0 {', 'TestWrongSignatureCannotBecomeDatabaseValid'),
        ('skip-binding', 'if payloadType != expected.PayloadType || digest != expected.Digest {', 'if false {', 'TestExactPayloadAndTypeAreAuthenticated'),
        ('accept-casefold', 'if key != name && strings.EqualFold(key, name) {', 'if key != name && strings.EqualFold(key, name) && false {', 'TestCaseFoldAliasesRejected'),
        ('accept-duplicate', 'if _, duplicate := fields[key]; duplicate {', 'if _, duplicate := fields[key]; duplicate && false {', 'TestDuplicateValidEnvelopeRejected'),
    ]
    for name, before, after, oracle in mutants:
        assert original.count(before) == 1
        changed = original.replace(before, after)
        (out / (name + '.diff')).write_text(''.join(difflib.unified_diff(original.splitlines(True), changed.splitlines(True), fromfile=target, tofile=target)))
        with tempfile.TemporaryDirectory(prefix='mutant-' + name + '-', dir=out) as directory:
            copy = Path(directory)
            shutil.copyfile(ROOT / 'go.mod', copy / 'go.mod')
            for rel in ['internal/aprime/application/signature', 'internal/aprime/adapters/dsse']:
                shutil.copytree(ROOT / rel, copy / rel)
            (copy / target).write_text(changed)
            run(['go', 'test', '-count=1', './internal/aprime/adapters/dsse', '-run=^' + oracle + '$'], cwd=copy, expected='test_failure', oracle=oracle)
    sources = [p for directory in ('internal/aprime/application/signature', 'internal/aprime/adapters/dsse', 'cmd/aprime-verify', 'conformance/dsse') for p in (ROOT / directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    (out / 'sources.json').write_text(json.dumps({str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}, indent=2) + '\n')
    (out / 'result.json').write_text(json.dumps(dict(status='pass', vectors=len(vectors), cli_positive=len(vectors), cli_negative=2 * len(vectors), mutants=len(mutants), fuzz_seconds=15), indent=2) + '\n')
    print('PASS: 4 OpenSSL vectors, 4 CLI accepts, 8 CLI refusals, 5 semantic mutants, race and 15s fuzz')


if __name__ == '__main__':
    main()
