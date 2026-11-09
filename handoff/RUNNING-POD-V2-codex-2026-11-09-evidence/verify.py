#!/usr/bin/env python3
"""Check this bounded packet's inventory and recorded semantic outcomes.

This is an author consistency check, not an independent execution/architecture
audit or a cryptographic proof that the recorded commands ran. Intentional REDs,
setup failures and the blocked historical gate are explicit, never green claims.
"""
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
    require(sum(e.get('Action') == 'pass' and not e.get('Test') for e in data) == packages,
            'wrong completed package inventory: ' + name)
    require(sum(e.get('Action') == 'pass' and bool(e.get('Test')) for e in data) == tests,
            'wrong test inventory: ' + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, help='also compare retained code inputs to this current checkout')
    args = parser.parse_args()
    manifest = {}
    for line in (HERE / 'MANIFEST.sha256').read_text().splitlines():
        value, name = line.split('  ', 1)
        path = Path(name)
        require(not path.is_absolute() and '..' not in path.parts and name not in manifest, 'invalid manifest path')
        manifest[name] = value
    actual = {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in HERE.rglob('*') if p.is_file() and p != HERE / 'MANIFEST.sha256' and '__pycache__' not in p.parts}
    require(actual == manifest, 'manifest file set/hash mismatch')

    go = read('go-01/report.json')
    require(go['passed'] is True and go['sourcesUnchanged'] is True and len(go['commands']) == 4
            and all(c['exit'] == 0 and c['passed'] is True for c in go['commands']), 'Go command failed')
    green('go-01/race.stdout', 44, 2201)
    skips = [e for e in events('go-01/race.stdout') if e.get('Action') == 'skip' and e.get('Test')]
    require([e['Test'] for e in skips] == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected test skip')

    mutation = read('mutations-01/report.json')
    require(all(mutation[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), 'mutation mandatory condition')
    expected = ('token-opt-out', 'bootstrap-profile', 'unqualified-consume', 'transport-v1-fallback')
    phases = mutation['phases']
    require([p['name'] for p in phases] == ['green'] + [p for name in expected for p in ('red-' + name, 'restored-' + name)],
            'missing mutation phase')
    for phase in phases:
        name = phase['name']
        log = 'mutations-01/' + name + '.jsonl'
        if not name.startswith('red-'):
            require(phase['exit'] == 0, 'green phase exit')
            green(log, 3, 109)
            continue
        data = events(log)
        test = phase['test']
        failures = [e for e in data if e.get('Action') == 'fail']
        require(phase['exit'] == 1 and phase['detected'] is True
                and any(e.get('Test') == test for e in failures), 'missing named semantic RED')
        require(all(not e.get('Test') or e['Test'] == test or test.startswith(e['Test'] + '/') for e in failures),
                'unrelated test failed in RED')
        output = ''.join(e.get('Output', '') for e in data)
        require(phase['diagnostic'] in output and '[build failed]' not in output, 'nonsemantic RED')

    live = read('live-03/report.json')
    require(all(live[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), 'native live mandatory condition')
    require(live['v2DispatchEnabled'] is False and live['qualificationAuthority'] == 'NOT IMPLEMENTED', 'unsupported dispatch claim')
    require(live['nativeClient']['exit'] == 0 and not live['nativeClient']['stderr'], 'native client failed')
    native = json.loads(live['nativeClient']['stdout'])
    require(len(native) == 17 and len({x['Case'] for x in native}) == 17 and any(x['Case'] == 'allowed' for x in native)
            and all(x['SignatureVerified'] is True and x['BodyAccepted'] == (x['Case'] == 'allowed') for x in native), 'native semantic inventory')
    denied = {x['case']: x for x in live['api'] if x['case'].startswith('signed-forbidden-')}
    require(set(denied) == {'signed-forbidden-' + x['Case'] for x in native if x['Case'] != 'allowed'}
            and all(x['status'] == 403 and x['response']['reason'] == 'Forbidden' for x in denied.values()), 'direct API negative')
    for case, status in [('removed-candidate-binding', 201), ('restored-foreign-serviceaccount', 403), ('allowed-proposed-workload', 201)]:
        require(any(x['case'] == case and x['status'] == status for x in live['api']), 'missing direct API control: ' + case)
    require(live['actualPod']['status']['phase'] == 'Running' and live['runtime']['uid'] == live['runtime']['gid'] == 10001
            and live['runtime']['effective_capabilities'] == '0000000000000000', 'runtime control')
    require(all(value is False for key, value in live['runtime'].items() if key.startswith(('env_present_', 'path_present_'))), 'credential/socket present')

    v1 = read('v1-live-02/report.json')
    require(all(v1[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged'))
            and len(set(v1['checks'])) == 23 and len(v1['signed']) == 13, 'v1 regression incomplete')
    require(len(list((HERE / 'v1-live-02/public').glob('envelope-*.json'))) == 13, 'v1 envelopes missing')

    gate = read('current-gate-01/checks.json')
    require(gate['accepted'] is False and gate['sources_unchanged'] is True
            and len(gate['checks']) == 13, 'historical gate status hidden')
    require([c['name'] for c in gate['checks'] if c['accepted'] is not True] == ['historical-protocol'], 'another current gate failure')
    require('45512a800a3db5471acf5e532b513176fa11b4a1' in (HERE / 'current-gate-01/historical-protocol.stderr.txt').read_text(),
            'wrong historical blocker')
    green('current-gate-01/race.stdout.txt', 44, 2201)

    first = read('v1-live-01/report.json')
    require(first['passed'] is False and first['sourcesUnchanged'] is False and first['cleanup'] is True, 'failed drift run relabeled')
    setup = read('live-01/report.json')
    require(setup['passed'] is False and setup['cleanup'] is True, 'failed native setup relabeled')

    if args.repo:
        root = args.repo.resolve()
        for name, value in read('source-bindings.json')['sha256'].items():
            require('sha256:' + hashlib.sha256((root / name).read_bytes()).hexdigest() == value, 'current input differs: ' + name)
    print('PASS: bounded packet consistency; historical gate BLOCKED; v2 dispatch CLOSED')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, TypeError) as error:
        print('FAIL:', error)
        raise SystemExit(1)
