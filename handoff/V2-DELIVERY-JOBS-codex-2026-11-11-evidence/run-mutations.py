#!/usr/bin/env python3
"""Run isolated GREEN, named semantic REDs and restored GREEN for delivery."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--repo', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
repo, out = args.repo.resolve(), args.output.resolve()
out.mkdir(parents=True, exist_ok=False)
spec = importlib.util.spec_from_file_location('mutation_policy', repo / 'scripts/evidence_policy.py')
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)
application = 'internal/aprime/application/deliveryjob/service.go'
adopter = 'internal/aprime/application/outcomecurrent/service.go'
mutations = [
    ('claim-commit', application, 'if err != nil || ctx.Err() != nil || !id.MatchString(claim.Token)',
     'if false && err != nil || ctx.Err() != nil || !id.MatchString(claim.Token)',
     'deliveryjob', 'TestDeliveryJobUnconfirmedOrForeignClaim/lost-commit', 'unconfirmed claim started delivery'),
    ('authenticated-pin', adopter, 'if pin != nil && (replay || !pin.matches(accepted, pinnedDigest)) {',
     'if pin != nil && replay {',
     'podobservation', 'TestPodDeliveryPinBeforeCheckpointWrite/wrong-revision', 'delivery pin mismatch reached checkpoint write'),
    ('report-commit', application, 'if err != nil || ctx.Err() != nil || result == (Result{})',
     'if false && err != nil || ctx.Err() != nil || result == (Result{})',
     'deliveryjob', 'TestDeliveryJobFailureAndUncertainReport/report-commit-loss', 'failed delivery released a result or retried'),
]
names = ('internal', 'conformance')
manifests = ('go.mod', 'go.sum')

def pins():
    files = [p for name in names for p in (repo / name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    files += [repo / n for n in manifests]
    return {str(p.relative_to(repo)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}

report = dict(passed=False, cleanup=False, phases=[], sourceDigests=pins())
try:
    with tempfile.TemporaryDirectory(prefix='delivery-mutants-', dir=out.parent) as directory:
        source = Path(directory)
        for name in names:
            shutil.copytree(repo / name, source / name, ignore=shutil.ignore_patterns('__pycache__'))
        for name in manifests:
            shutil.copyfile(repo / name, source / name)
        cmd = ['docker', 'run', '--rm', '--pull=never', '--network', 'none', '--read-only',
               '--cap-drop=ALL', '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
               '--tmpfs', '/tmp:rw,exec,mode=1777', '--workdir', '/src',
               '--mount', f'type=bind,src={source},dst=/src,readonly',
               '--mount', f'type=bind,src={repo}/tmp/security-tools/modcache,dst=/modules,readonly',
               '--mount', f'type=bind,src={repo}/tmp/security-tools/gocache,dst=/cache']
        for setting in ('GOTOOLCHAIN=local', 'GOPROXY=off', 'GOSUMDB=off', 'GOMODCACHE=/modules', 'GOCACHE=/cache'):
            cmd += ['--env', setting]
        cmd += ['sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c',
                'go', 'test', '-buildvcs=false', '-race', '-count=1', '-json']

        def run(label, packages, test=None, diagnostic=None, selection=None):
            command = cmd + (['-run', test or selection] if test or selection else []) + ['./conformance/' + pkg for pkg in packages]
            p = subprocess.run(command, capture_output=True, timeout=220, check=False)
            log = out / (label + '.jsonl')
            log.write_bytes(p.stdout)
            (out / (label + '.stderr')).write_bytes(p.stderr)
            phase = dict(name=label, command=command, exit=p.returncode, failedTest=test, diagnostic=diagnostic)
            report['phases'].append(phase)
            phase['counts'] = policy.validate_go(log, p.returncode, failed_test=test, diagnostic=diagnostic)
            policy.require(phase['counts']['packages'] == len(packages), 'missing Go package')

        packages = ('deliveryjob', 'podobservation')
        run('green', packages, selection='TestDeliveryJob|TestPodDeliveryPin')
        for label, path, before, after, package, test, diagnostic in mutations:
            target = source / path
            original = target.read_text()
            policy.require(original.count(before) == 1, 'mutation anchor drift')
            changed = original.replace(before, after, 1)
            target.write_text(changed)
            (out / (label + '.go.snapshot')).write_text(changed)
            try:
                run('red-' + label, (package,), test, diagnostic)
            finally:
                target.write_text(original)
        run('restored-green', packages, selection='TestDeliveryJob|TestPodDeliveryPin')
    report['cleanup'] = not source.exists()
    report['passed'] = report['cleanup'] and report['sourceDigests'] == pins()
except (OSError, ValueError, subprocess.SubprocessError) as error:
    report['diagnostic'] = str(error)
(out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
print('PASS delivery guard mutations' if report['passed'] else 'FAIL delivery guard mutations')
raise SystemExit(0 if report['passed'] else 1)
