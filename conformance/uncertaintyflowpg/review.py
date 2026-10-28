#!/usr/bin/env python3
"""Author self-review controls for uncertainty orchestration, without PostgreSQL.

Each overlay must compile and fail its named semantic assertion. Source files
stay unchanged; build errors, panics, race reports and SKIPs cannot kill a mutant.
Writes a new evidence directory, records exact commands, exits and source hashes.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "internal/aprime/application/uncertainty/service.go"
PACKAGE = "./internal/aprime/application/uncertainty"
ERROR_RETURN = 'return effect.Effect{}, fmt.Errorf("%w: %w", ErrWriteUnconfirmed, err)'
WRITE_BLOCK = 'if err := s.writer.RecordDispatchUncertainty(ctx, commit); err != nil {\n\t\t' + ERROR_RETURN + '\n\t}'
CANCEL_BLOCK = 'if err := ctx.Err(); err != nil {\n\t\t' + ERROR_RETURN + '\n\t}'
HISTORY = '''if read.Presence != app.AttemptRecorded || len(current.Attempts()) != 1 || current.Version() != 3 ||
		read.Attempt.Number != 1 || read.Attempt.Version != 2 || read.Attempt.State != attempt.Executing ||
		read.Attempt.Dispatch != effect.MayHaveBeenSent {'''
CONTROLS = {
    "foreign_gate_pin": ('in.Key.Store != s.expected || in.Gate.Store != s.expected', 'in.Key.Store != s.expected', 'TestInvalidRequestAndCancellationDoNoWrite/gate-store', 'invalid input/cancellation reached writer:'),
    "later_attempt": (HISTORY, 'if false {', 'TestRejectsUnsupportedHistories/second-executing', 'unsupported history reached writer:'),
    "wrong_cas": ('ExpectedOperationVersion: read.Snapshot.Operation.Version,', 'ExpectedOperationVersion: read.Snapshot.Operation.Version + 1,', 'TestRecordDerivesOneConditionalTransition/active', 'wrong conditional command or call count'),
    "wrong_event": ('Event: attempt.DispatchUncertain', 'Event: attempt.DispatchCommitted', 'TestRecordDerivesOneConditionalTransition/active', 'invalid effect attempt transition'),
    "ignore_write_error": (WRITE_BLOCK, WRITE_BLOCK.replace(ERROR_RETURN, 'return next, nil'), 'TestCompletionFailureRequiresSeparateRead/before-commit', 'completion failure retried or confirmed:'),
    "retry_write": (WRITE_BLOCK, WRITE_BLOCK.replace(ERROR_RETURN, '_ = s.writer.RecordDispatchUncertainty(ctx, commit)\n\t\t' + ERROR_RETURN), 'TestCompletionFailureRequiresSeparateRead/before-commit', 'completion failure retried or confirmed:'),
    "leak_result": (WRITE_BLOCK, WRITE_BLOCK.replace('return effect.Effect{},', 'return next,'), 'TestCompletionFailureRequiresSeparateRead/after-commit', 'error exposed a result'),
    "ignore_cancel": (CANCEL_BLOCK, '', 'TestCompletionFailureRequiresSeparateRead/cancel-after-commit', 'completion failure retried or confirmed:'),
    "reject_cancelled": ('case app.OperationActive, app.OperationCancelled, app.OperationSuperseded:', 'case app.OperationActive:', 'TestRecordDerivesOneConditionalTransition/cancelled', 'operation does not permit new attempts'),
}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    out = parser.parse_args().output.resolve(); out.mkdir(parents=True, exist_ok=False)
    source = SOURCE.read_text()
    files = [SOURCE, SOURCE.with_name('service_test.go'), Path(__file__)]
    before = {str(p.relative_to(ROOT)): sha(p) for p in files}
    report = {'accepted': False, 'sources_before': before, 'controls': []}
    env = dict(os.environ, GOCACHE='/tmp/diplom-go-cache')
    try:
        for name, (old, new, test, message) in CONTROLS.items():
            require(source.count(old) == 1, 'mutation anchor differs: ' + name)
            changed = out / (name + '.go.snapshot'); changed.write_text(source.replace(old, new))
            with tempfile.TemporaryDirectory(prefix='aprime-uncertainty-control-') as temp:
                overlay = Path(temp) / 'overlay.json'
                overlay.write_text(json.dumps({'Replace': {str(SOURCE): str(changed)}}))
                selector = '/'.join('^' + part + '$' for part in test.split('/'))
                command = ['go', 'test', '-buildvcs=false', '-race', '-count=1', '-json', '-overlay=' + str(overlay), '-run=' + selector, PACKAGE]
                run = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True, timeout=60)
            (out / (name + '.jsonl')).write_text(run.stdout)
            (out / (name + '.stderr.txt')).write_text(run.stderr)
            events = [json.loads(line) for line in run.stdout.splitlines()]
            failed = [e.get('Test', 'package') for e in events if e.get('Action') == 'fail']
            passed = [e.get('Test', 'package') for e in events if e.get('Action') in ('pass', 'skip')]
            output = ''.join(e.get('Output', '') for e in events) + run.stderr
            accepted = (run.returncode == 1 and not passed and sorted(failed) == sorted([test, test.split('/')[0], 'package']) and message in output and
                        not any(x in output for x in ('build failed', 'panic:', 'DATA RACE', 'test timed out')))
            result = {'name': name, 'command': command, 'exit_code': run.returncode, 'test': test, 'message': message,
                      'old': old, 'new': new, 'sha256': sha(changed), 'fail': failed, 'accepted': accepted}
            report['controls'].append(result)
            print(json.dumps({'name': name, 'accepted': accepted, 'exit_code': run.returncode}), flush=True)
            require(accepted, 'wrong mutation failure: ' + name)
        report['accepted'] = True
    except Exception as exc:
        report['error'] = repr(exc)
    finally:
        report['sources_after'] = {str(p.relative_to(ROOT)): sha(p) for p in files}
        report['accepted'] &= before == report['sources_after']
        (out / 'review.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
