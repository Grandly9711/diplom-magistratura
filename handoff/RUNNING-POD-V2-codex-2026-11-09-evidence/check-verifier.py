#!/usr/bin/env python3
"""Exercise the packet checker on isolated public copies, rehashing each fault."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def seal(directory):
    (directory / 'MANIFEST.sha256').write_text(''.join(
        hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + str(p.relative_to(directory)) + '\n'
        for p in sorted(directory.rglob('*')) if p.is_file() and p != directory / 'MANIFEST.sha256' and '__pycache__' not in p.parts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = {'passed': False, 'cleanup': False, 'phases': []}
    root = args.repo.resolve()
    try:
        with tempfile.TemporaryDirectory(prefix='native-v2-packet-check-', dir=root / 'tmp/security-runs') as tmp:
            target = Path(tmp) / 'packet'
            shutil.copytree(HERE, target)

            def run(name, expected, diagnostic=''):
                command = [sys.executable, '-I', '-B', str(target / 'verify.py'), '--repo', str(root)]
                result = subprocess.run(command, capture_output=True, text=True, timeout=20)
                report['phases'].append({'name': name, 'exit': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
                if result.returncode != expected or diagnostic not in result.stdout:
                    raise ValueError('wrong checker control result: ' + name)

            run('green', 0)
            cases = [
                ('go-fail', 'go-01/race.stdout', 'explicit FAIL', None),
                ('cleanup', 'live-03/report.json', 'native live mandatory condition', 'cleanup'),
                ('native-body', 'live-03/report.json', 'native semantic inventory', 'native'),
                ('unrelated-red', 'mutations-01/red-token-opt-out.jsonl', 'unrelated test failed in RED', None),
                ('source-binding', 'source-bindings.json', 'current input differs:', 'source')]
            for name, relative, diagnostic, kind in cases:
                path = target / relative
                before = path.read_bytes()
                try:
                    if kind is None:
                        with path.open('a') as log:
                            log.write(json.dumps({'Action': 'fail', 'Package': 'pipeline-tool/internal/generator', 'Test': 'InjectedFail'}) + '\n')
                    else:
                        value = json.loads(before)
                        if kind == 'cleanup':
                            value['cleanup'] = False
                        elif kind == 'native':
                            native = json.loads(value['nativeClient']['stdout'])
                            next(x for x in native if x['Case'] == 'token-mount')['BodyAccepted'] = True
                            value['nativeClient']['stdout'] = json.dumps(native)
                        else:
                            value['sha256']['cmd/aprime-checkpoint-fenced/main.go'] = 'sha256:' + '0' * 64
                        path.write_text(json.dumps(value, indent=2) + '\n')
                    seal(target)
                    run('red-' + name, 1, diagnostic)
                finally:
                    path.write_bytes(before)
                    seal(target)
                run('restored-' + name, 0)
        report.update(passed=True, cleanup=True)
    except Exception as error:
        report.update(errorType=type(error).__name__, diagnostic=str(error))
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print('PASS: five rehashed packet faults refused with restored GREEN' if report['passed'] else 'FAIL: packet checker controls')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
