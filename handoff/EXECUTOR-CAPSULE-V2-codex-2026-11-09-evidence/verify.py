#!/usr/bin/env python3
"""Check author packet consistency; this does not independently rerun its claims."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = '095ff59e1468163c124227faf3ceb54683474d79'
CONTROLS = {
    'head-active': ('TestQualifiedCurrentHeadRefusesBeforeConsume/inactive', 'unapproved head consumed or sent:'),
    'head-recheck': ('TestQualifiedCurrentHeadRefusesBeforeConsume/changes-during-check', 'unapproved head consumed or sent:'),
    'exact-image': ('TestQualifiedBothSignaturesScopeAndCapturedSession/exact-image', 'invalid dual-root context consumed or sent:'),
    'before-TLS': ('TestQualifiedTransportRequiresCurrentAuthorityBeforeTLS', 'unqualified transport entered TLS:'),
    'after-TLS': ('TestQualifiedTransportRequiresCurrentAuthorityAfterTLS', 'post-TLS transport authority was bypassed:'),
}
V1 = {
    'token-opt-out': ('TestCreateV2RefusesEveryPrivilegeAndScopeExpansion/token', 'unsafe v2 Pod accepted:'),
    'bootstrap-profile': ('TestUnqualifiedBodyProfileStopsBeforeCapabilityComposition/aprime/deployment-template-bytes/v2', 'unqualified profile entered capability composition:'),
    'unqualified-consume': ('TestSignedV2NeedsIndependentQualificationBeforeConsume/aprime/deployment-template-bytes/v2', 'unqualified profile consumed or sent:'),
    'transport-v1-fallback': ('TestTransportRejectsUnsupportedVersionBeforeTLS/aprime/deployment-template-bytes/v2', 'transport inferred a profile or retried:'),
}
PLATFORM = {
    'enrollment': ('TestCorrectlySignedForeignEnrollmentRefused/Target/ServiceAccountUID', 'correctly signed foreign enrollment accepted:'),
    'separate-root': ('TestIndependentRootCannotReuseOtherTrustDomain/Artifact', 'reused trust-domain root accepted:'),
    'post-crypto-time': ('TestQualificationTimeAndFinalClock/during-crypto', 'expired qualification released after crypto'),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    return json.loads((HERE / name).read_text())


def events(name):
    return [json.loads(line) for line in (HERE / name).read_text().splitlines()]


def no_fail(name):
    data = events(name)
    require(not any(e.get('Action') == 'fail' for e in data), 'explicit FAIL in ' + name)
    return data


def green(name, packages, tests):
    data = no_fail(name)
    require(sum(e.get('Action') == 'pass' and not e.get('Test') for e in data) == packages
            and sum(e.get('Action') == 'pass' and bool(e.get('Test')) for e in data) == tests,
            'green completion inventory: ' + name)
    return data


def mutations(directory, controls, packages, tests):
    report = read(directory + '/report.json')
    require(all(report[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), 'mutation mandatory condition')
    phases = report['phases']
    require([p['name'] for p in phases] == ['green'] + [p for n in controls for p in ('red-' + n, 'restored-' + n)],
            'mutation phase inventory: ' + directory)
    for phase in phases:
        name = directory + '/' + phase['name'] + '.jsonl'
        if not phase['name'].startswith('red-'):
            require(phase['exit'] == 0, 'green exit: ' + name)
            green(name, packages, tests)
            continue
        test, diagnostic = controls[phase['name'][4:]]
        data = events(name)
        failed = [e for e in data if e.get('Action') == 'fail']
        output = ''.join(e.get('Output', '') for e in data)
        require(phase['exit'] == 1 and phase['detected'] is True and phase['test'] == test
                and phase['diagnostic'] == diagnostic and any(e.get('Test') == test for e in failed), 'missing named RED: ' + name)
        require(all(not e.get('Test') or e['Test'] == test or test.startswith(e['Test'] + '/') for e in failed), 'unrelated RED: ' + name)
        require(diagnostic in output and '[build failed]' not in output, 'nonsemantic RED: ' + name)


def inventory():
    expected = {}
    for line in (HERE / 'MANIFEST.sha256').read_text().splitlines():
        digest, name = line.split('  ', 1)
        path = Path(name)
        require(not path.is_absolute() and '..' not in path.parts and name not in expected, 'invalid manifest path')
        expected[name] = digest
    paths = list(HERE.rglob('*'))
    require(not any(p.is_symlink() for p in paths), 'packet symlink')
    actual = {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
              if p.is_file() and p != HERE / 'MANIFEST.sha256'}
    require(actual == expected, 'manifest file set/hash mismatch')


def live():
    report = read('live-04/report.json')
    require(all(report[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), 'live mandatory condition')
    require(len(report['checks']) == len(set(report['checks'])) == 12, 'live check inventory')
    controls = report['sqlControls']
    require([c['name'] for c in controls] == ['foreign-enrollment', 'digest-CAS']
            and all(c['detected'] is True and 'got 00000' in c['diagnostic'] for c in controls)
            and 'policy-head-foreign-enrollment-was-readable:' in controls[0]['diagnostic']
            and 'policy-head-stale-digest-CAS-was-accepted:' in controls[1]['diagnostic'], 'SQL semantic controls')
    processes = [p for p in report['processes'] if p['stage'] == 'qualified-executor']
    require(len(processes) == 10 and [p['exitCode'] for p in processes] == [0] + [1] * 9, 'qualified runtime exits')
    for i, process in enumerate(processes):
        result = json.loads(process['stdout'])
        require(result['UseCommitted'] is (i in (0, 2)) and result['Response']['StatusCode'] == (201 if i == 0 else 0),
                'qualified runtime receipt/spend')
        require(bool(process['stderr']) is (i != 0), 'qualified runtime error inventory')
    require(len(report['hits']) == 1 and len(report['tlsAccepts']) == 2, 'HTTP/TLS inventory')
    states = [s['value'] for s in report['stateReads']]
    require(len(states) == 11, 'state inventory')
    for i, state in enumerate(states):
        spent = i < 4
        require(state['holds'] == (1 if spent else 0)
                and state['attempt'] == ('executing' if spent else 'reserved')
                and state['dispatch'] == ('may_have_been_sent' if spent else 'not_committed')
                and state['operation'] == ('indeterminate' if spent else 'active')
                and state['uses'] == (['unused', 'use_authorized'] if spent else None)
                and state['reservations'] == (['consumed'] * 2 if spent else ['reserved'] * 2), 'runtime state/hold/use')
        require(len(state['accounts']) == 2 and all(a['limit'] == 3 and a['consumed'] == int(spent)
                and a['reserved'] == int(not spent) for a in state['accounts']), 'runtime budget accounting')
    for directory, error, diagnostic in [('live-01', 'ValueError', 'too many values to unpack'),
                                        ('live-03', 'SetupFailure', 'got 42601')]:
        failed = read(directory + '/report.json')
        require(failed['passed'] is False and failed['cleanup'] is True and failed['sourcesUnchanged'] is True
                and failed['errorType'] == error and diagnostic in failed['diagnostic'], 'retained setup failure relabeled')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path)
    args = parser.parse_args()
    inventory()
    gate = read('current-gate-02/checks.json')
    require(gate['accepted'] is False and gate['sources_unchanged'] is True and len(gate['checks']) == 13
            and gate['sources_before'] == gate['sources_after']
            and [c['name'] for c in gate['checks'] if not c['accepted']] == ['historical-protocol']
            and all(c['exit_code'] == (0 if c['accepted'] else 1) and c['source_changes'] == [] for c in gate['checks']),
            'current/historical gate status')
    require('45512a800a3db5471acf5e532b513176fa11b4a1' in (HERE / 'current-gate-02/historical-protocol.stderr.txt').read_text(),
            'wrong historical blocker')
    data = green('current-gate-02/race.stdout.txt', 46, 2328)
    require([e['Test'] for e in data if e.get('Test') and e['Action'] == 'skip']
            == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected test skip')
    mutations('mutations-02', CONTROLS, 5, 251)
    mutations('v1-boundaries-01', V1, 3, 135)
    mutations('qualification-boundaries-01', PLATFORM, 3, 209)
    for path in sorted(HERE.rglob('*.jsonl')):
        if not path.name.startswith('red-'):
            no_fail(str(path.relative_to(HERE)))
    no_fail('current-gate-01/race.stdout.txt')
    live()
    bindings = read('source-bindings.json')
    require(bindings['codeCommit'] == CODE and len(bindings['sha256']) == 599
            and len(bindings['changedPaths']) == 19 and set(bindings['changedPaths']) <= set(bindings['sha256']), 'code/source inventory')
    if args.repo:
        root = args.repo.resolve()
        for name, digest in bindings['sha256'].items():
            path = Path(name)
            require(not path.is_absolute() and '..' not in path.parts, 'invalid source path')
            require('sha256:' + hashlib.sha256((root / path).read_bytes()).hexdigest() == digest, 'current source differs: ' + name)
    print('PASS: recorded qualified v2 reference checks; historical gate BLOCKED; production Kubernetes/Witness/outcome OPEN')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, TypeError) as error:
        print('FAIL:', error)
        raise SystemExit(1)
