#!/usr/bin/env python3
"""Record an author-only transaction cleanup control using a Go file overlay.

No database or source mutation. The named scripted-driver case must expose the
missing synchronous rollback after a failed business call; unrelated build,
panic, race, timeout or skipped checks cannot kill this control.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'internal/adapters/postgresql/uncertaintywriter/writer.go'


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--output', type=Path, required=True)
    out = p.parse_args().output.resolve(); out.mkdir(parents=True, exist_ok=False)
    source = SOURCE.read_text()
    if source.count('defer tx.Rollback()') != 1:
        raise RuntimeError('rollback control anchor changed')
    mutated = source.replace('defer tx.Rollback()', '// negative control: transaction leaked')
    (out / 'writer.go.snapshot').write_text(mutated)
    with tempfile.TemporaryDirectory(prefix='aprime-uncertain-rollback-') as tmp:
        overlay = Path(tmp) / 'overlay.json'
        overlay.write_text(json.dumps({'Replace': {str(SOURCE): str(out / 'writer.go.snapshot')}}))
        command = ['go', 'test', '-overlay=' + str(overlay), '-buildvcs=false', '-race', '-count=1', '-json',
                   './internal/adapters/postgresql/uncertaintywriter', '-run=^TestFailuresNeverRetryOrConfirm$/^write$']
        r = subprocess.run(command, cwd=ROOT, env=dict(os.environ, GOCACHE='/tmp/diplom-go-cache'), capture_output=True, text=True, timeout=90)
    (out / 'tests.jsonl').write_text(r.stdout)
    (out / 'stderr.txt').write_text(r.stderr)
    events = [json.loads(l) for l in r.stdout.splitlines()]
    failed = [e.get('Test', 'package') for e in events if e.get('Action') == 'fail']
    text = ''.join(e.get('Output', '') for e in events) + r.stderr
    accepted = (r.returncode == 1 and sorted(failed) == sorted(['TestFailuresNeverRetryOrConfirm/write', 'TestFailuresNeverRetryOrConfirm', 'package']) and
                not any(e.get('Action') in ['pass', 'skip'] for e in events) and
                'transaction not released: rollbacks=0 want=1' in text and
                not any(s in text for s in ['panic:', 'DATA RACE', 'test timed out', 'build failed']) and SOURCE.read_text() == source)
    report = {'accepted': accepted, 'command': command, 'exit_code': r.returncode, 'fail': failed,
              'source_sha256': hashlib.sha256(source.encode()).hexdigest(), 'mutant_sha256': hashlib.sha256(mutated.encode()).hexdigest(),
              'sources_unchanged': SOURCE.read_text() == source, 'go_version': subprocess.check_output(['go', 'version'], text=True).strip()}
    (out / 'review.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    return 0 if accepted else 1


if __name__ == '__main__':
    raise SystemExit(main())
