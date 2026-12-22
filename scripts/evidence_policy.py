"""Consistency policy for recorded Go test -json streams, not log authenticity.

Green traces require complete package/test lifecycles and no failure. Named RED
traces separately require a failed selected test and failed enclosing package;
compile/setup failures can never satisfy a semantic-failure oracle. This module
has no network, fixture execution or mutation of the inspected evidence.
"""
import json
from pathlib import Path

class EvidenceError(ValueError):
    """Mark a recorded run as unsuitable for an acceptance receipt.

    Validators raise this when the saved process status, package or test events, or
    required evidence contradict the expected run. Callers retain the reason in their
    gate result.
    """

def require(condition, message):
    if not condition:
        raise EvidenceError(message)

def _object(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, 'duplicate JSON event field: ' + name)
        result[name] = value
    return result

def go_events(path):
    """Read only complete JSON event lines; unknown raw stdout is not a receipt."""
    events = []
    with Path(path).open(encoding='utf-8') as stream:
        for line, text in enumerate(stream, 1):
            if not text.strip():
                continue
            try:
                item = json.loads(text, object_pairs_hook=_object)
            except (ValueError, TypeError) as error:
                raise EvidenceError(f'{path}:{line}: malformed Go JSON event') from error
            require(isinstance(item, dict), f'{path}:{line}: Go event must be an object')
            events.append(item)
    require(events, str(path) + ': empty Go event stream')
    return events

def validate_go(path, exit_code, *, failed_test=None, diagnostic=None):
    """Validate lifecycle/result consistency for green or an explicit named RED.

    PASS/SKIP terminals close runs; package terminals close all of their tests.
    Counts are descriptive, not a replacement for terminal/failure checks. Repeated
    sequential runs are allowed, concurrent/duplicate/missing terminals refuse.
    """
    require(failed_test is None or isinstance(failed_test, str) and failed_test,
            'named RED requires a nonempty test name')
    require(failed_test is None or isinstance(diagnostic, str) and diagnostic,
            'named RED requires a nonempty diagnostic')
    require(type(exit_code) is int and exit_code == (1 if failed_test else 0),
            str(path) + ': command exit contradicts expected Go result')
    events = go_events(path)
    packages, tests, failures, diagnostics = {}, {}, set(), set()
    counts = dict(packages=0, test_pass=0, test_skip=0, test_fail=0)
    allowed = {'start', 'run', 'pause', 'cont', 'output', 'pass', 'skip', 'fail'}
    for number, event in enumerate(events, 1):
        action, package, test = event.get('Action'), event.get('Package'), event.get('Test')
        require(action in allowed, f'{path}: unsupported/build-failure event {action!r}')
        require(isinstance(package, str) and package, f'{path}: missing package at event {number}')
        require(test is None or isinstance(test, str) and test, f'{path}: invalid test name')
        if action == 'fail':
            require(failed_test is not None, f'{path}: unexpected Go failure at event {number}')
        if action == 'start':
            require(test is None and package not in packages, f'{path}: duplicate/invalid package start')
            packages[package] = 'running'
            continue
        require(packages.get(package) == 'running', f'{path}: event outside active package {package}')
        key = (package, test)
        if action == 'output':
            require(isinstance(event.get('Output'), str), f'{path}: invalid output event')
            require(test is None or tests.get(key) in ('running', 'paused'),
                    f'{path}: output outside active test')
            if failed_test is not None and failed_test == test and diagnostic in event['Output']:
                diagnostics.add(key)
            text = event['Output'].strip()
            frame_fail = event.get('OutputType') == 'frame' and (
                text.startswith('--- FAIL:') or text == 'FAIL' or text.startswith('FAIL\t'))
            require(failed_test is not None or not frame_fail, f'{path}: failure output in green trace')
            continue
        if action == 'run':
            require(test is not None and tests.get(key) not in ('running', 'paused'),
                    f'{path}: overlapping/invalid test run')
            tests[key] = 'running'
        elif action in ('pause', 'cont'):
            require(test is not None and tests.get(key) == ('running' if action == 'pause' else 'paused'),
                    f'{path}: unmatched parallel test event')
            tests[key] = 'paused' if action == 'pause' else 'running'
        elif test is not None:
            require(tests.get(key) in ('running', 'paused'), f'{path}: unmatched/duplicate test terminal')
            if action == 'fail':
                require(test == failed_test or failed_test.startswith(test + '/'),
                        f'{path}: unexpected failed test {test}')
                failures.add(key)
            tests[key] = action
            counts[{'pass':'test_pass', 'skip':'test_skip', 'fail':'test_fail'}[action]] += 1
        else:
            require(action in ('pass', 'skip', 'fail'), f'{path}: invalid package terminal')
            require(not any(p == package and state in ('running', 'paused') for (p, _), state in tests.items()),
                    f'{path}: unfinished test at package completion')
            failed = any(p == package for p, _ in failures)
            require((action == 'fail') == failed, f'{path}: package result contradicts tests')
            packages[package] = action
            counts['packages'] += 1
    require(all(state in ('pass', 'skip', 'fail') for state in packages.values()),
            str(path) + ': unfinished package')
    require(all(state in ('pass', 'skip', 'fail') for state in tests.values()),
            str(path) + ': unfinished test')
    if failed_test is not None:
        require(any(test == failed_test for _, test in failures), str(path) + ': named semantic failure missing')
        require(failures & diagnostics,
                str(path) + ': named semantic diagnostic missing')
    return counts
