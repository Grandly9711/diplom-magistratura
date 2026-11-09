#!/usr/bin/env python3
"""Require rehashed false-PASS faults to fail in public copies, then restore GREEN."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def seal(root):
    (root / 'MANIFEST.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + str(p.relative_to(root)) + '\n'
        for p in sorted(root.rglob('*')) if p.is_file() and p != root / 'MANIFEST.sha256'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = {'passed': False, 'cleanup': False, 'phases': []}
    try:
        with tempfile.TemporaryDirectory(prefix='qualified-pod-terminal-packet-', dir=args.repo / 'tmp/security-runs') as tmp:
            root = Path(tmp) / 'packet'
            shutil.copytree(HERE, root)

            def run(name, expected, diagnostic=''):
                process = subprocess.run([sys.executable, '-I', '-B', str(root / 'verify.py'), '--repo', str(args.repo)],
                                         capture_output=True, text=True, timeout=20)
                report['phases'].append({'name': name, 'exit': process.returncode, 'stdout': process.stdout, 'stderr': process.stderr})
                if process.returncode != expected or diagnostic not in process.stdout:
                    raise ValueError('unexpected checker result: ' + name)

            run('green', 0)
            for name, relative, diagnostic in [('go-fail', 'current-gate-01/race.stdout.txt', 'explicit FAIL'),
                ('cleanup', 'live-02/report.json', 'live-02 mandatory condition'),
                ('source', 'source-bindings.json', 'current-gate source binding')]:
                path = root / relative
                original = path.read_bytes()
                try:
                    if name == 'go-fail':
                        with path.open('a') as log:
                            log.write(json.dumps({'Action': 'fail', 'Package': 'pipeline-tool/internal/generator', 'Test': 'InjectedFail'}) + '\n')
                    else:
                        value = json.loads(original)
                        if name == 'cleanup':
                            value['cleanup'] = False
                        else:
                            value['sha256']['cmd/aprime-pod-finalize/main.go'] = 'sha256:' + '0' * 64
                        path.write_text(json.dumps(value))
                    seal(root)
                    run('red-' + name, 1, diagnostic)
                finally:
                    path.write_bytes(original)
                    seal(root)
                run('restored-' + name, 0)
        report.update(passed=True, cleanup=True)
    except Exception as error:
        report.update(errorType=type(error).__name__, diagnostic=str(error))
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print('PASS: rehashed FAIL/cleanup/source faults refused with restored GREEN' if report['passed'] else 'FAIL: checker controls')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
