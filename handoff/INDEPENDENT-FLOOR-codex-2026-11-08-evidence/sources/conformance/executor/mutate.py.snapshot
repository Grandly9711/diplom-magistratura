#!/usr/bin/env python3
"""Check PEP negative tests against isolated semantic mutations, without audit.

Each mutation changes one exact source anchor in a disposable tree. A detected
regression requires the named Go test to fail with its invariant diagnostic;
compile errors, setup failures and unrelated failures never count as detection.
Runs use a cached ordinary Docker image, no network, and temporary build cache.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CORE = 'internal/aprime/application/executor/service.go'
RUNTIME = './conformance/executor'
UNIT = './internal/aprime/application/executor'
MUTANTS = [
    ('command-binding', CORE, '!sameCommand(s.Command, e.Command)',
     'false && !sameCommand(s.Command, e.Command)', UNIT,
     'TestForeignCommandBeforeConsume/command', 'foreign command reached consumption/I/O'),
    ('copied-capability', CORE, 'case <-c.once:',
     'case <-c.once:\n\t\tc.once <- struct{}{}', UNIT,
     'TestFreshConsumeAndCopiedCapability', 'copied capability acquired a second physical call'),
    ('guard-expiry', CORE, '!now.Before(s.GuardNotAfter)',
     'false && !now.Before(s.GuardNotAfter)', UNIT,
     'TestStaleAuthorityBeforeConsume/guard', 'stale authority or lost commit reached transport'),
    ('retained-intent', CORE, 'intake.ConsistentContext(c.Context)',
     '(true || intake.ConsistentContext(c.Context))', UNIT,
     'TestContradictoryRetainedIntentNeverAuthorizes', 'contradictory retained intent authorized'),
    ('after-tls-revocation', 'internal/aprime/adapters/kubemutate/create.go',
     'if err = recheck(call); err != nil {', 'if err = recheck(call); false && err != nil {',
     RUNTIME, 'TestRevocationDuringTLSStopsHTTP', 'missing final use-site check'),
    ('artifact-purpose', 'internal/aprime/adapters/executorpolicy/check.go',
     'a.Purpose != "artifact"', 'false && a.Purpose != "artifact"', RUNTIME,
     'TestRealSignaturesRejectForeignOrRevokedAuthority/artifact-purpose',
     'bad/foreign authority sent a request'),
    ('template-digest', 'internal/aprime/adapters/executorpolicy/check.go',
     'c.Context.Expected.SpecDigest != digest(c.Context.Intent.Template)',
     'false && c.Context.Expected.SpecDigest != digest(c.Context.Intent.Template)', RUNTIME,
     'TestRealSignaturesRejectForeignOrRevokedAuthority/template-digest',
     'bad/foreign authority sent a request'),
    ('artifact-signature', 'internal/aprime/adapters/dsse/envelope.go',
     'if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {',
     'if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) || len(signature) == ed25519.SignatureSize {',
     RUNTIME, 'TestRealSignaturesRejectForeignOrRevokedAuthority/artifact-signature',
     'bad/foreign authority sent a request'),
]


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--image', default='golang:latest')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    image = json.loads(subprocess.check_output(['docker', 'image', 'inspect', args.image]))[0]['Id']
    report = dict(passed=False, image=image, cases=[])
    try:
        with tempfile.TemporaryDirectory(prefix='aprime-pep-mutants-') as tmp:
            temp = Path(tmp)
            source = temp / 'source'
            source.mkdir()
            shutil.copytree(ROOT / 'internal', source / 'internal')
            shutil.copytree(ROOT / 'conformance/executor', source / 'conformance/executor')
            for name in ('go.mod', 'go.sum'):
                shutil.copy2(ROOT / name, source / name)
            cache = temp / 'cache'
            cache.mkdir()
            for name, path, anchor, replacement, package, test, diagnostic in MUTANTS:
                original = (ROOT / path).read_bytes()
                assert original.count(anchor.encode()) == 1, (name, 'anchor not unique')
                changed = original.replace(anchor.encode(), replacement.encode(), 1)
                (source / path).write_bytes(changed)
                command = ['docker', 'run', '--rm', '--pull=never', '--network', 'none',
                           '--read-only', '--cap-drop=ALL', '--security-opt', 'no-new-privileges',
                           '--user', f'{os.getuid()}:{os.getgid()}',
                           '--mount', f'type=bind,src={source},dst=/src,readonly',
                           '--mount', 'type=bind,src=/tmp/aprime-pg-modcache,dst=/modules,readonly',
                           '--mount', f'type=bind,src={cache},dst=/cache',
                           '--tmpfs', '/tmp:rw,exec,nosuid,nodev,mode=1777',
                           '--workdir', '/src', '-e', 'GOTOOLCHAIN=local', '-e', 'GOPROXY=off',
                           '-e', 'GOSUMDB=off', '-e', 'GOMODCACHE=/modules', '-e', 'GOCACHE=/cache',
                           image, 'go', 'test', '-buildvcs=false', '-count=1', '-json',
                           '-run', '^' + test + '$', package]
                try:
                    run = subprocess.run(command, capture_output=True, text=True, timeout=180)
                    (out / (name + '.jsonl')).write_text(run.stdout)
                    events = [json.loads(line) for line in run.stdout.splitlines() if line.startswith('{')]
                    failed = any(e.get('Action') == 'fail' and e.get('Test') == test for e in events)
                    detected = run.returncode == 1 and failed and diagnostic in run.stdout and '[build failed]' not in run.stdout
                    case = dict(name=name, path=path, sourceDigest=digest(original), mutantDigest=digest(changed),
                                test=test, exitCode=run.returncode, detected=detected,
                                stderr=run.stderr, command=command)
                    report['cases'].append(case)
                    (out / (name + '.go.snapshot')).write_bytes(changed)
                    print(name + ': ' + ('DETECTED' if detected else 'FAILED HARNESS'), flush=True)
                    assert detected, case
                finally:
                    (source / path).write_bytes(original)
        report['passed'] = True
    finally:
        (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
