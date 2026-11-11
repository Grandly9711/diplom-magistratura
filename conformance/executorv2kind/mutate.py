#!/usr/bin/env python3
"""Require full GREEN, named semantic RED and full restored GREEN in source copies.

The five controls target specific v2 projection/profile rules, not completeness.
No working source, historical packet, credential or database is mutated.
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
GO = 'sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'
PACKAGES = ['./conformance/observationmatch', './conformance/executor', './internal/architecture',
            './internal/aprime/bootstrap/observation', './internal/aprime/adapters/observationprojection']


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)

    def pins():
        paths = [p for name in ('cmd', 'internal', 'conformance/observationmatch', 'conformance/executor', 'conformance/executorv2kind')
                 for p in (ROOT / name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        paths += [ROOT / 'go.mod', ROOT / 'go.sum']
        return {str(p.relative_to(ROOT)): 'sha256:' + hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}

    report = dict(passed=False, cleanup=False, sourceDigests=pins(), phases=[])
    try:
        def change(path, before, after):
            original = (ROOT / path).read_text()
            require(original.count(before) == 1, 'ambiguous mutation anchor: ' + path)
            return path, original, original.replace(before, after, 1)

        path = 'internal/aprime/adapters/observationprojection/v2.go'
        mutants = [
            ('protected-fields', change(path, 'if !exists || !sameProjected(value, got, path+"."+key, defaults) {', 'if !exists || false && !sameProjected(value, got, path+"."+key, defaults) {'),
             'TestV2WitnessProtectedFieldsAndDefaults/token', 'unsafe v2 observed fields accepted:'),
            ('unknown-field', change(path, 'if !allowed || !reflect.DeepEqual(value, want) {', 'if allowed && !reflect.DeepEqual(value, want) {'),
             'TestV2WitnessProtectedFieldsAndDefaults/unknown-spec', 'unsafe v2 observed fields accepted:'),
            ('default-value', change(path, 'if !allowed || !reflect.DeepEqual(value, want) {', 'if !allowed || false && !reflect.DeepEqual(value, want) {'),
             'TestV2WitnessProtectedFieldsAndDefaults/bad-default', 'unsafe v2 observed fields accepted:'),
            ('v2-body', change(path, 'if !ok || executorcodec.ValidateCreateV2(w) != nil {', 'if !ok || false && executorcodec.ValidateCreateV2(w) != nil {'),
             'TestV2InspectorRefusesRetainedV1Body', 'v2 inspector accepted unsupported retained v1 profile:'),
            ('v1-outcome', change('internal/aprime/application/outcomepreparation/service.go',
                ' || c.CanonicalizationVersion != executor.TemplateBytesV1', ' || false && c.CanonicalizationVersion != executor.TemplateBytesV1'),
             'TestV2InspectionCannotEnterV1Outcome', 'v2 work acquired the old v1 outcome profile')]
        private = ROOT / 'tmp/security-runs'
        private.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(private.stat().st_mode & 0o777 == 0o700, 'private runtime root required')
        with tempfile.TemporaryDirectory(prefix='v2-observation-mutants-', dir=private) as tmp:
            source = Path(tmp) / 'source'
            source.mkdir()
            for name in ('internal', 'cmd'):
                shutil.copytree(ROOT / name, source / name)
            for name in ('observationmatch', 'executor'):
                shutil.copytree(ROOT / 'conformance' / name, source / 'conformance' / name)
            for name in ('go.mod', 'go.sum'):
                shutil.copyfile(ROOT / name, source / name)
            command = ['docker', 'run', '--rm', '--pull=never', '--network', 'none', '--read-only', '--cap-drop=ALL',
                '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}', '--tmpfs', '/tmp:rw,exec,mode=1777',
                '--mount', f'type=bind,src={source},dst=/src,readonly', '--mount', f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly',
                '--mount', f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache', '--workdir', '/src']
            for env in ('GOTOOLCHAIN=local', 'GOPROXY=off', 'GOSUMDB=off', 'GOMODCACHE=/modules', 'GOCACHE=/cache'):
                command += ['--env', env]
            command += [GO, 'go', 'test', '-race', '-buildvcs=false', '-count=1', '-json']

            def run(name, test=None):
                args = command + (['-run', '^' + test + '$'] if test else []) + PACKAGES
                result = subprocess.run(args, capture_output=True, text=True, timeout=90)
                (out / (name + '.jsonl')).write_text(result.stdout)
                (out / (name + '.stderr')).write_text(result.stderr)
                events = [json.loads(line) for line in result.stdout.splitlines()]
                report['phases'].append(dict(name=name, exit=result.returncode, command=args))
                return result, events

            result, events = run('green')
            require(result.returncode == 0 and not any(e.get('Action') == 'fail' for e in events), 'initial suite not green')
            for name, (path, original, changed), test, diagnostic in mutants:
                (source / path).write_text(changed)
                (out / (name + '.go.snapshot')).write_text(changed)
                try:
                    result, events = run('red-' + name, test)
                    failed = [e for e in events if e.get('Action') == 'fail']
                    require(result.returncode == 1 and diagnostic in result.stdout and '[build failed]' not in result.stdout
                        and any(e.get('Test') == test for e in failed)
                        and all(not e.get('Test') or e['Test'] == test or test.startswith(e['Test'] + '/') for e in failed), 'nonsemantic RED: ' + name)
                    report['phases'][-1].update(detected=True, test=test, diagnostic=diagnostic,
                        mutantDigest='sha256:' + hashlib.sha256(changed.encode()).hexdigest())
                finally:
                    (source / path).write_text(original)
                result, events = run('restored-' + name)
                require(result.returncode == 0 and not any(e.get('Action') == 'fail' for e in events), 'restored suite failed: ' + name)
                print(name + ': GREEN -> named RED -> restored GREEN', flush=True)
        report.update(passed=True, cleanup=True)
    except Exception as error:
        report.update(errorType=type(error).__name__, diagnostic=str(error))
    report['sourcesUnchanged'] = report['sourceDigests'] == pins()
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
