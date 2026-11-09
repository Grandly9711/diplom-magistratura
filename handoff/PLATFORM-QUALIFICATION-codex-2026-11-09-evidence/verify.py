#!/usr/bin/env python3
"""Check exact packet inventory and recorded outcomes; not an independent audit."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    return json.loads((HERE / name).read_text())


def events(name):
    return [json.loads(line) for line in (HERE / name).read_text().splitlines()]


def green(name, packages, tests):
    data = events(name)
    require(not any(e.get('Action') == 'fail' for e in data), 'explicit FAIL in ' + name)
    require(sum(e.get('Action') == 'pass' and not e.get('Test') for e in data) == packages
            and sum(e.get('Action') == 'pass' and bool(e.get('Test')) for e in data) == tests, 'green completion inventory: ' + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path)
    args = parser.parse_args()
    expected = {}
    for line in (HERE / 'MANIFEST.sha256').read_text().splitlines():
        value, name = line.split('  ', 1)
        path = Path(name)
        require(not path.is_absolute() and '..' not in path.parts and name not in expected, 'invalid manifest path')
        expected[name] = value
    actual = {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.rglob('*')
              if p.is_file() and p != HERE / 'MANIFEST.sha256' and '__pycache__' not in p.parts}
    require(actual == expected, 'manifest file set/hash mismatch')

    gate = read('current-gate-02/checks.json')
    require(gate['accepted'] is False and gate['sources_unchanged'] is True and len(gate['checks']) == 13
            and [c['name'] for c in gate['checks'] if not c['accepted']] == ['historical-protocol'], 'current/historical gate status')
    require('45512a800a3db5471acf5e532b513176fa11b4a1' in (HERE / 'current-gate-02/historical-protocol.stderr.txt').read_text(), 'wrong historical blocker')
    green('current-gate-02/race.stdout.txt', 45, 2292)
    require([e['Test'] for e in events('current-gate-02/race.stdout.txt') if e.get('Test') and e['Action'] == 'skip']
            == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected test skip')

    mutation = read('mutations-02/report.json')
    require(all(mutation[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), 'mutation mandatory condition')
    phases = mutation['phases']
    names = ['enrollment', 'separate-root', 'post-crypto-time']
    require([p['name'] for p in phases] == ['green'] + [phase for n in names for phase in ('red-' + n, 'restored-' + n)], 'mutation phase inventory')
    for p in phases:
        name = 'mutations-02/' + p['name'] + '.jsonl'
        if not p['name'].startswith('red-'):
            require(p['exit'] == 0, 'green exit')
            green(name, 3, 183)
        else:
            data = events(name); failures = [e for e in data if e['Action'] == 'fail']; test = p['test']
            require(p['exit'] == 1 and p['detected'] is True and any(e.get('Test') == test for e in failures), 'missing named RED')
            require(all(not e.get('Test') or e['Test'] == test or test.startswith(e['Test'] + '/') for e in failures), 'unrelated RED failure')
            output = ''.join(e.get('Output', '') for e in data)
            require(p['diagnostic'] in output and '[build failed]' not in output, 'nonsemantic RED')

    live = read('live-02/report.json')
    require(all(live[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), 'live mandatory condition')
    require(live['v2DispatchEnabled'] is False and set(live['binaryDigests']) == {'platform-verify', 'fixture'}, 'dispatch/binary inventory')
    cases = read('live-02/signed/cases.json')
    processes = live['processes']
    require(len(cases) == 39 and all(c['SignatureVerified'] is True for c in cases) and len(processes) == 40, 'signed/CLI inventory')
    require([p['case'] for p in processes] == [c['Name'] for c in cases] + ['actual-SA-recreation'], 'CLI case identity')
    for c, p in zip(cases, processes):
        require(p['exit'] == (1 if c['ExpectedError'] else 0), 'CLI exit')
        if c['ExpectedError']:
            require(not p['stdout'] and p['stderr'].strip() == c['ExpectedError'], 'CLI wrong denial reason')
        else:
            config = read('live-02/signed/' + c['Config'])
            result = json.loads(p['stdout'])
            require(not p['stderr'] and result['Binding'] == config['Expected']['Binding']
                    and result['Profile'] == config['Expected']['Spec']['profile']
                    and result['SchemaDigest'] == config['Expected']['Spec']['schemaDigest'], 'CLI positive binding')
    last = processes[-1]
    require(last['exit'] == 1 and not last['stdout'] and last['stderr'].strip() == 'platform qualification: signed claims differ from enrollment', 'SA lifecycle denial')
    lifecycle = live['serviceAccountRecreation']
    require(lifecycle['oldUID'] != lifecycle['newUID'] and lifecycle['autoEnrollment'] is False, 'actual SA UID change')
    require(live['actualPod']['status']['phase'] == 'Running' and live['runtime']['uid'] == 10001, 'candidate runtime')

    first = read('current-gate-01/checks.json')
    require(first['accepted'] is False and [c['name'] for c in first['checks'] if not c['accepted']] == ['race', 'historical-protocol'], 'initial guard failure relabeled')
    if args.repo:
        root = args.repo.resolve()
        for name, value in read('source-bindings.json')['sha256'].items():
            path = Path(name)
            require(not path.is_absolute() and '..' not in path.parts, 'invalid source path')
            require('sha256:' + hashlib.sha256((root / name).read_bytes()).hexdigest() == value, 'current source differs: ' + name)
    print('PASS: bounded recorded checks; historical gate BLOCKED; v2 dispatch CLOSED')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, TypeError) as error:
        print('FAIL:', error)
        raise SystemExit(1)
