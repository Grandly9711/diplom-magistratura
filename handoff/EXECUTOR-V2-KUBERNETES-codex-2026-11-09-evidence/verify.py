#!/usr/bin/env python3
"""Check author packet consistency, not independent execution or acceptance."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = 'd11da5f1de3a3ece83b117f905917c76292b454c'
CONTROLS = {
    'protected-fields': ('TestV2WitnessProtectedFieldsAndDefaults/token', 'unsafe v2 observed fields accepted:'),
    'unknown-field': ('TestV2WitnessProtectedFieldsAndDefaults/unknown-spec', 'unsafe v2 observed fields accepted:'),
    'default-value': ('TestV2WitnessProtectedFieldsAndDefaults/bad-default', 'unsafe v2 observed fields accepted:'),
    'v2-body': ('TestV2InspectorRefusesRetainedV1Body', 'v2 inspector accepted unsupported retained v1 profile:'),
    'v1-outcome': ('TestV2InspectionCannotEnterV1Outcome', 'v2 work acquired the old v1 outcome profile'),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    return json.loads((HERE / name).read_text())


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def events(name):
    return [json.loads(line) for line in (HERE / name).read_text().splitlines()]


def green(name, packages=None, tests=None):
    data = events(name)
    require(not any(e.get('Action') == 'fail' for e in data), 'explicit FAIL in ' + name)
    if packages is not None:
        require(sum(e.get('Action') == 'pass' and not e.get('Test') for e in data) == packages
                and sum(e.get('Action') == 'pass' and bool(e.get('Test')) for e in data) == tests, 'green completion inventory: ' + name)
    return data


def inventory():
    expected = {}
    for line in (HERE / 'MANIFEST.sha256').read_text().splitlines():
        value, name = line.split('  ', 1)
        path = Path(name)
        require(not path.is_absolute() and '..' not in path.parts and name not in expected, 'invalid manifest path')
        expected[name] = value
    paths = list(HERE.rglob('*'))
    require(not any(p.is_symlink() for p in paths), 'packet symlink')
    actual = {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
              if p.is_file() and p != HERE / 'MANIFEST.sha256'}
    require(actual == expected, 'manifest file set/hash mismatch')


def mutations():
    report = read('mutations-02/report.json')
    require(all(report[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), 'mutation mandatory condition')
    phases = report['phases']
    require([p['name'] for p in phases] == ['green'] + [p for n in CONTROLS for p in ('red-' + n, 'restored-' + n)], 'mutation phase inventory')
    for phase in phases:
        name = 'mutations-02/' + phase['name'] + '.jsonl'
        if not phase['name'].startswith('red-'):
            require(phase['exit'] == 0, 'green exit')
            green(name, 4, 451)
            continue
        test, diagnostic = CONTROLS[phase['name'][4:]]
        data = events(name)
        failed = [e for e in data if e.get('Action') == 'fail']
        output = ''.join(e.get('Output', '') for e in data)
        require(phase['exit'] == 1 and phase['detected'] is True and phase['test'] == test and phase['diagnostic'] == diagnostic
                and any(e.get('Test') == test for e in failed), 'missing named RED')
        require(all(not e.get('Test') or e['Test'] == test or test.startswith(e['Test'] + '/') for e in failed), 'unrelated RED')
        require(diagnostic in output and '[build failed]' not in output, 'nonsemantic RED')


def binary(process):
    return next(a.removeprefix('/binary/') for a in process['argv'] if a.startswith('/binary/'))


def live():
    report = read('live-03/report.json')
    require(all(report[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), 'live mandatory condition')
    require(report['terminalV2Enabled'] is False and len(report['checks']) == len(set(report['checks'])) == 10, 'live scope/check inventory')
    require(set(report['binaryDigests']) == {'aprime-observation-check', 'aprime-observation-inspect', 'aprime-observation-inspect-v2',
        'aprime-observation-select', 'aprime-outcome-prepare', 'aprime-witness-capture', 'executor-v2', 'pep', 'release-fixture'}, 'binary inventory')
    runtime = [p for p in report['processes'] if p['stage'] == 'qualified-executor']
    require([p['exitCode'] for p in runtime] == [0, 1, 1], 'qualified runtime exits')
    for i, process in enumerate(runtime):
        result = json.loads(process['stdout'])
        require(result['UseCommitted'] is (i == 0) and result['Response']['StatusCode'] == (201 if i == 0 else 0), 'runtime receipt/spend')
    audit = report['runtimeAudit']
    require(len(audit) == 7 and [e['responseStatus']['code'] for e in audit] == [201, 200, 200, 200, 200, 404, 404], 'server audit completion inventory')
    require(audit[0]['user']['username'] == 'aprime-v2-executor' and audit[0]['verb'] == 'create'
            and audit[0]['requestURI'] == '/apis/apps/v1/namespaces/test-ns/deployments?fieldManager=a-prime-executor', 'actual Create actor/scope')
    require(all(e['user']['username'] == 'aprime-v2-witness' and e['verb'] == 'get'
                and e['requestURI'] == '/apis/apps/v1/namespaces/test-ns/deployments/test-app' for e in audit[1:])
            and all('system:masters' not in e['user'].get('groups', []) for e in audit), 'actual independent Witness actor/scope')
    captures = report['captures']
    require([c['round'] for c in captures] == [1, 2, 3, 4, 5, 7], 'captured round inventory')
    for capture in captures:
        stored = capture['saved']
        payload, body = base64.b64decode(stored['payload']), base64.b64decode(capture['responseBody'])
        frame = json.loads(base64.b64decode(stored['envelope']))
        message = json.loads(payload)
        require(frame['payloadType'] == 'application/vnd.aprime.observation.v1+json'
                and base64.b64decode(frame['payload']) == payload and digest(payload) == stored['payloadDigest']
                and digest(body) == message['snapshot']['responseDigest'], 'recorded signed byte/hash correspondence')
    results = [json.loads(p['stdout']) for p in report['observationProcesses'] if binary(p) == 'aprime-observation-inspect-v2' and p['exitCode'] == 0]
    require([r['DesiredState'] for r in results] == ['fields_match', 'fields_match', 'differs', 'fields_match', 'currently_absent', 'currently_absent']
            and all(r['Profile'] == 'aprime/deployment-owned-fields/v2' and r['EffectHistory'] == 'unknown'
                and r['Incarnation'] == ('absent' if r['DesiredState'] == 'currently_absent' else 'unbound') for r in results), 'nonterminal v2 inspection inventory')
    denied = [p for p in report['observationProcesses'] if p['exitCode'] != 0]
    require(len(denied) == 6 and all(p['exitCode'] == 1 and not p['stdout'] and p['stderr'] for p in denied), 'observation/outcome refusal inventory')
    require({binary(p) for p in denied} == {'aprime-observation-inspect', 'aprime-observation-inspect-v2', 'aprime-observation-select', 'aprime-outcome-prepare'}, 'v1 outcome/profile boundary')
    pod, rs, probe = report['actualPod'], report['actualReplicaSet'], report['runtimeProbe']
    uid = audit[0]['responseObject']['metadata']['uid']
    require(pod['status']['phase'] == 'Running' and probe['uid'] == probe['gid'] == 10001
            and probe['effective_capabilities'] == '0000000000000000'
            and all(value is False for key, value in probe.items() if key.startswith(('path_present_', 'env_present_'))), 'operator runtime probe')
    require(any(p['controller'] and p['kind'] == 'ReplicaSet' and p['uid'] == rs['metadata']['uid'] for p in pod['metadata']['ownerReferences'])
            and any(p['controller'] and p['kind'] == 'Deployment' and p['uid'] == uid for p in rs['metadata']['ownerReferences']), 'operator UID lineage')
    states = [s['value'] for s in report['stateReads']]
    require(len(states) == 4 and states[0] == states[1] and states[2] == states[3], 'replay/revocation changed accounting')
    require(states[0]['operation'] == 'indeterminate' and states[0]['dispatch'] == 'may_have_been_sent'
            and states[0]['uses'] == ['unused', 'use_authorized'] and states[0]['holds'] == 1
            and states[0]['reservations'] == ['consumed', 'consumed'], 'post-Create uncertainty/hold/use')
    require(states[2]['attempt'] == 'reserved' and states[2]['uses'] is None and states[2]['holds'] == 0
            and states[2]['reservations'] == ['reserved', 'reserved'], 'head refusal spent or marked')
    stand = read('live-03/kind-report.json')
    require(stand['cleaned'] is True and stand['scopeRemovalRED']['detected'] is True
            and 'HTTP 201' in stand['scopeRemovalRED']['diagnostic'], 'actual named server scope control/cleanup')
    failed = read('live-02/report.json')
    require(failed['passed'] is False and failed['cleanup'] is True and failed['sourcesUnchanged'] is True
            and failed['errorType'] == 'RuntimeError' and 'Forbidden' in failed['diagnostic']
            and "ValidatingAdmissionPolicy 'executor-v2-deployment'" in failed['diagnostic'], 'retained watch failure relabeled')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path)
    args = parser.parse_args()
    inventory()
    gate = read('current-gate-02/checks.json')
    require(gate['accepted'] is False and gate['sources_unchanged'] is True and gate['sources_before'] == gate['sources_after']
            and len(gate['checks']) == 13 and [c['name'] for c in gate['checks'] if not c['accepted']] == ['historical-protocol']
            and all(c['exit_code'] == (0 if c['accepted'] else 1) and not c['source_changes'] for c in gate['checks']), 'current/historical gate status')
    require('45512a800a3db5471acf5e532b513176fa11b4a1' in (HERE / 'current-gate-02/historical-protocol.stderr.txt').read_text(), 'wrong historical blocker')
    data = green('current-gate-02/race.stdout.txt', 46, 2364)
    require([e['Test'] for e in data if e.get('Test') and e['Action'] == 'skip'] == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected test skip')
    mutations()
    for path in sorted(HERE.rglob('*.jsonl')):
        if not path.name.startswith('red-'):
            green(str(path.relative_to(HERE)))
    green('current-gate-01/race.stdout.txt', 46, 2364)
    live()
    bindings = read('source-bindings.json')
    require(bindings['codeCommit'] == CODE and len(bindings['sha256']) == 608 and len(bindings['preparedInputsSha256']) == 3
            and len(bindings['changedPaths']) == 9 and set(bindings['changedPaths']) <= set(bindings['sha256']), 'code/source inventory')
    if args.repo:
        root = args.repo.resolve()
        for name, value in bindings['sha256'].items():
            path = Path(name)
            require(not path.is_absolute() and '..' not in path.parts, 'invalid source path')
            require(digest((root / path).read_bytes()) == value, 'current source differs: ' + name)
    print('PASS: recorded owned Kubernetes/v2 Deployment inspection; historical gate BLOCKED; signed Pod/terminal v2 outcome OPEN')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, TypeError, StopIteration) as error:
        print('FAIL:', error)
        raise SystemExit(1)
