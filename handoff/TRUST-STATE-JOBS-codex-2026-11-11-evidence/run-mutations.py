#!/usr/bin/env python3
"""Check three job guard mutations in an isolated copy using the cached Go image."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
GO = 'sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'
spec = importlib.util.spec_from_file_location('job_evidence_policy', ROOT / 'scripts/evidence_policy.py')
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)

JOB = 'internal/aprime/application/truststatejob/service.go'
PUBLISH = 'internal/aprime/application/truststatepublish/service.go'
MUTATIONS = (
    ('unconfirmed-claim', JOB, 'if err != nil || ctx.Err() != nil || !id.MatchString(claim.Token)',
     'if false && err != nil || ctx.Err() != nil || !id.MatchString(claim.Token)',
     'truststatejob', 'TestClaimRefusalHasNoPublication/lost-commit', 'unconfirmed or foreign claim reached work'),
    ('unpinned-event', PUBLISH, 'if s.event != nil && !s.event.Equal(Event{',
     'if false && s.event != nil && !s.event.Equal(Event{',
     'truststatepublish', 'TestPinnedEventStopsWorkAtEachBoundary/freeze', 'foreign provenance crossed freeze'),
    ('unconfirmed-report', JOB, 'if err != nil || ctx.Err() != nil || completedDigest == ""',
     'if false && err != nil || ctx.Err() != nil || completedDigest == ""',
     'truststatejob', 'TestJobFailureReportsAttentionOrStopsAfterUncertainReport/lost-report-commit',
     'failed job leaked completion or repeated work'),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    dirs = ('internal', 'conformance/truststatejob', 'conformance/truststatepublish')
    manifests = ('go.mod', 'go.sum')

    def pins():
        files = [p for name in dirs for p in (ROOT / name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        files += [ROOT / name for name in manifests] + [ROOT / 'scripts/evidence_policy.py']
        return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}

    report = dict(passed=False, cleanup=False, phases=[], sourceDigests=pins())
    try:
        with tempfile.TemporaryDirectory(prefix='aprime-job-mutants-', dir='/tmp') as temporary:
            source = Path(temporary)
            for name in dirs:
                shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns('__pycache__'))
            for name in manifests:
                shutil.copyfile(ROOT / name, source / name)
            command = [
                'docker', 'run', '--rm', '--pull=never', '--network', 'none', '--read-only',
                '--cap-drop=ALL', '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
                '--tmpfs', '/tmp:rw,exec,mode=1777', '--workdir', '/src',
                '--mount', f'type=bind,src={source},dst=/src,readonly',
                '--mount', f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly',
                '--mount', f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache',
            ]
            for setting in ('GOTOOLCHAIN=local', 'GOPROXY=off', 'GOSUMDB=off', 'GOMODCACHE=/modules', 'GOCACHE=/cache'):
                command += ['--env', setting]
            command += [GO, 'go', 'test', '-buildvcs=false', '-race', '-count=1', '-json']

            def run(name, packages, test=None, diagnostic=None):
                args = command + (['-run', test] if test else []) + ['./conformance/' + p for p in packages]
                process = subprocess.run(args, capture_output=True, timeout=180, check=False)
                log = out / (name + '.jsonl')
                log.write_bytes(process.stdout)
                (out / (name + '.stderr')).write_bytes(process.stderr)
                phase = dict(name=name, command=args, exit=process.returncode, failedTest=test, diagnostic=diagnostic)
                report['phases'].append(phase)
                phase['counts'] = policy.validate_go(log, process.returncode, failed_test=test, diagnostic=diagnostic)
                policy.require(phase['counts']['packages'] == len(packages), 'missing conformance package')

            packages = ('truststatejob', 'truststatepublish')
            run('green', packages)
            for name, path, before, after, package, test, diagnostic in MUTATIONS:
                original = (source / path).read_text()
                policy.require(original.count(before) == 1, 'mutation anchor changed: ' + path)
                changed = original.replace(before, after, 1)
                (source / path).write_text(changed)
                (out / (name + '.go.snapshot')).write_text(changed)
                try:
                    run('red-' + name, (package,), test, diagnostic)
                finally:
                    (source / path).write_text(original)
            run('restored-green', packages)
        report['cleanup'] = not source.exists()
        report['passed'] = report['cleanup'] and report['sourceDigests'] == pins()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        report['diagnostic'] = str(error)
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('PASS publication job guard mutations' if report['passed'] else 'FAIL publication job guard mutations')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
