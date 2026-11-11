#!/usr/bin/env python3
"""Check GREEN -> named semantic RED -> restored GREEN for v2 boundaries.

Only isolated current-source copies are mutated. Each negative must reach its
named behavioral assertion; compilation, setup, unrelated failures or timeouts
cannot count as a detected defect. No historical test/evidence is rewritten.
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
IMAGE = 'sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def change(path, before, after):
    original = (ROOT / path).read_text()
    require(original.count(before) == 1, 'ambiguous mutation anchor: ' + path)
    return path, original, original.replace(before, after, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)

    def pins():
        paths = [p for directory in ('internal', 'conformance/executor', 'conformance/runningpodv2')
                 for p in (ROOT / directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        paths += [ROOT / 'go.mod', ROOT / 'go.sum']
        return {str(p.relative_to(ROOT)): 'sha256:' + hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(paths)}

    report = {'passed': False, 'cleanup': False, 'sourceDigests': pins(), 'phases': []}
    try:
        mutants = [
            ('token-opt-out', change('internal/aprime/adapters/executorcodec/create_v2.go',
                ' || !boolean(pod["automountServiceAccountToken"], false)', ''),
                'TestCreateV2RefusesEveryPrivilegeAndScopeExpansion/token', 'unsafe v2 Pod accepted:'),
            ('bootstrap-profile', change('internal/aprime/bootstrap/executor/run.go',
                'c.Context.Expected.CanonicalizationVersion != app.TemplateBytesV1 || ', ''),
                'TestUnqualifiedBodyProfileStopsBeforeCapabilityComposition/aprime/deployment-template-bytes/v2',
                'unqualified profile entered capability composition:'),
            ('unqualified-consume', change('internal/aprime/adapters/executorpolicy/check.go',
                '\tif c.Context.Expected.CanonicalizationVersion != executor.TemplateBytesV1 {\n\t\treturn ErrPolicy\n\t}\n', ''),
                'TestSignedV2NeedsIndependentQualificationBeforeConsume/aprime/deployment-template-bytes/v2',
                'unqualified profile consumed or sent:'),
            ('transport-v1-fallback', change('internal/aprime/adapters/kubemutate/create.go',
                'w.TemplateProfile != executor.TemplateBytesV1 || executorcodec.ValidateCreateProfile(w.TemplateProfile, w) != nil',
                'executorcodec.ValidateCreate(w) != nil'),
                'TestTransportRejectsUnsupportedVersionBeforeTLS/aprime/deployment-template-bytes/v2',
                'transport inferred a profile or retried:')]
        temporary = ROOT / 'tmp/security-runs'
        temporary.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(temporary.stat().st_mode & 0o777 == 0o700, 'private temporary root required')
        with tempfile.TemporaryDirectory(prefix='v2-profile-mutants-', dir=temporary) as tmp:
            source = Path(tmp) / 'source'
            source.mkdir()
            shutil.copytree(ROOT / 'internal', source / 'internal')
            shutil.copytree(ROOT / 'conformance/executor', source / 'conformance/executor')
            for name in ('go.mod', 'go.sum'):
                shutil.copyfile(ROOT / name, source / name)
            command = ['docker', 'run', '--rm', '--pull=never', '--network', 'none', '--read-only',
                '--cap-drop=ALL', '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
                '--mount', f'type=bind,src={source},dst=/src,readonly',
                '--mount', f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly',
                '--mount', f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache',
                '--tmpfs', '/tmp:rw,exec,nosuid,nodev,mode=1777', '--workdir', '/src']
            for value in ('GOTOOLCHAIN=local', 'GOPROXY=off', 'GOSUMDB=off', 'GOMODCACHE=/modules', 'GOCACHE=/cache'):
                command += ['--env', value]
            command += [IMAGE, 'go', 'test', '-race', '-buildvcs=false', '-count=1', '-json']

            def run(name, test=None):
                args = command + (['-run', '^' + test + '$'] if test else []) + [
                    './internal/aprime/adapters/executorcodec', './internal/aprime/bootstrap/executor', './conformance/executor']
                result = subprocess.run(args, capture_output=True, text=True, timeout=90)
                (out / (name + '.jsonl')).write_text(result.stdout)
                (out / (name + '.stderr')).write_text(result.stderr)
                events = [json.loads(line) for line in result.stdout.splitlines()]
                report['phases'].append({'name': name, 'command': args, 'exit': result.returncode})
                return result, events

            result, events = run('green')
            require(result.returncode == 0 and not any(e['Action'] == 'fail' for e in events), 'initial suite not green')
            for name, (path, original, changed), test, diagnostic in mutants:
                (source / path).write_text(changed)
                (out / (name + '.go.snapshot')).write_text(changed)
                try:
                    result, events = run('red-' + name, test)
                    require(result.returncode == 1 and diagnostic in result.stdout
                        and any(e['Action'] == 'fail' and e.get('Test') == test for e in events)
                        and '[build failed]' not in result.stdout, 'nonsemantic mutation result: ' + name)
                    report['phases'][-1].update(detected=True, test=test, diagnostic=diagnostic, path=path,
                        mutantDigest='sha256:' + hashlib.sha256(changed.encode()).hexdigest())
                finally:
                    (source / path).write_text(original)
                result, events = run('restored-' + name)
                require(result.returncode == 0 and not any(e['Action'] == 'fail' for e in events),
                    'full suite failed after restoration: ' + name)
                print(name + ': GREEN -> named RED -> restored GREEN', flush=True)
        report.update(cleanup=True, passed=True)
    except Exception as error:
        report.update(errorType=type(error).__name__, diagnostic=str(error))
    report['sourcesUnchanged'] = report['sourceDigests'] == pins()
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['passed'] is True else 1


if __name__ == '__main__':
    raise SystemExit(main())
