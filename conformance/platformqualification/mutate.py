#!/usr/bin/env python3
"""Require named semantic RED and restored GREEN in isolated current-source copies."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = 'internal/aprime/application/platformqualification/service.go'
GO = 'sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    out = parser.parse_args().output.resolve(); out.mkdir(parents=True, exist_ok=False)
    def pins():
        files = [p for name in ('internal', 'conformance/platformqualification', 'conformance/executor')
                 for p in (ROOT / name).rglob('*') if p.is_file() and '__pycache__' not in p.parts] + [ROOT / 'go.mod', ROOT / 'go.sum']
        return {str(p.relative_to(ROOT)): 'sha256:' + hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
    report = {'passed': False, 'cleanup': False, 'sourceDigests': pins(), 'phases': []}
    try:
        original = (ROOT / SOURCE).read_text()
        def change(before, after):
            require(original.count(before) == 1, 'ambiguous mutation anchor')
            return original.replace(before, after, 1)
        mutants = [
            ('enrollment', change('if d.Spec != e.Spec {', 'if false && d.Spec != e.Spec {'),
             'TestCorrectlySignedForeignEnrollmentRefused/Target/ServiceAccountUID', 'correctly signed foreign enrollment accepted:'),
            ('separate-root', change('if d == a.PublicKeyDigest {', 'if false && d == a.PublicKeyDigest {'),
             'TestIndependentRootCannotReuseOtherTrustDomain/Artifact', 'reused trust-domain root accepted:'),
            ('post-crypto-time', change('now, err := s.clock.Now(ctx)', 'now, err := start, error(nil)'),
             'TestQualificationTimeAndFinalClock/during-crypto', 'expired qualification released after crypto')]
        private = ROOT / 'tmp/security-runs'; private.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(private.stat().st_mode & 0o777 == 0o700, 'private runtime root required')
        with tempfile.TemporaryDirectory(prefix='qualification-mutants-', dir=private) as tmp:
            source = Path(tmp) / 'source'; source.mkdir()
            shutil.copytree(ROOT / 'internal', source / 'internal')
            for name in ('platformqualification', 'executor'):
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
                args = command + (['-run', '^' + test + '$'] if test else []) + [
                    './conformance/platformqualification', './conformance/executor', './internal/aprime/adapters/executorcodec']
                result = subprocess.run(args, capture_output=True, text=True, timeout=90)
                (out / (name + '.jsonl')).write_text(result.stdout); (out / (name + '.stderr')).write_text(result.stderr)
                report['phases'].append({'name': name, 'exit': result.returncode, 'command': args})
                events = [json.loads(line) for line in result.stdout.splitlines()]
                return result, events
            result, events = run('green')
            require(result.returncode == 0 and not any(e['Action'] == 'fail' for e in events), 'initial suite not green')
            for name, changed, test, diagnostic in mutants:
                (source / SOURCE).write_text(changed); (out / (name + '.go.snapshot')).write_text(changed)
                try:
                    result, events = run('red-' + name, test)
                    require(result.returncode == 1 and diagnostic in result.stdout and '[build failed]' not in result.stdout
                            and any(e['Action'] == 'fail' and e.get('Test') == test for e in events), 'nonsemantic RED: ' + name)
                    report['phases'][-1].update(detected=True, test=test, diagnostic=diagnostic,
                        mutantDigest='sha256:' + hashlib.sha256(changed.encode()).hexdigest())
                finally:
                    (source / SOURCE).write_text(original)
                result, events = run('restored-' + name)
                require(result.returncode == 0 and not any(e['Action'] == 'fail' for e in events), 'restored suite not green')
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
