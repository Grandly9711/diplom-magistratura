#!/usr/bin/env python3
"""Check recorded author-packet consistency; do not claim independent acceptance."""
import argparse
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = '4fce2eb72022d6858068efc6aa120929ee51a262'
POD_CONTROLS = {
    'pod-parent-uid': ('TestPodUIDGraphAndReadWindowRefuse/foreign-pod-owner', 'foreign/ambiguous signed Pod graph accepted:'),
    'reported-linux-uid': ('TestPodCorrectSignatureDoesNotWaiveProtectedFields/pod-user', 'unsafe signed Pod fields accepted:'),
    'unconfirmed-contact': ('TestPodConservativeReadAndCommitFailures/charge', 'uncertain Pod work yielded receipt'),
    'current-head': ('TestPodCurrentAuthorityAndSignature/head', 'untrusted Pod proof accepted:'),
    'actual-signature': ('TestPodCurrentAuthorityAndSignature/wrong-key', 'untrusted Pod proof accepted:'),
}
OLD_CONTROLS = {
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


def decoded(value):
    return base64.b64decode(value.replace('\n', ''), validate=True)


def challenge(value):
    result = json.loads(json.dumps(value))
    for key in ('issuedAt', 'expiresAt'):
        result['identity'][key] = dt.datetime.fromisoformat(result['identity'][key].replace('Z', '+00:00'))
    return result


def events(name):
    return [json.loads(line) for line in (HERE / name).read_text().splitlines()]


def green(name, packages=None, tests=None):
    data = events(name)
    require(not any(e.get('Action') == 'fail' for e in data), 'explicit FAIL in ' + name)
    if packages is not None:
        require(sum(e.get('Action') == 'pass' and not e.get('Test') for e in data) == packages
                and sum(e.get('Action') == 'pass' and bool(e.get('Test')) for e in data) == tests, 'green completion inventory: ' + name)
    return data


def mandatory(report, name):
    require(all(report[k] is True for k in ('passed', 'cleanup', 'sourcesUnchanged')), name + ' mandatory condition')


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


def mutations(directory, controls, tests):
    report = read(directory + '/report.json')
    mandatory(report, directory)
    phases = report['phases']
    require([p['name'] for p in phases] == ['green'] + [p for n in controls for p in ('red-' + n, 'restored-' + n)], 'mutation phase inventory')
    for phase in phases:
        name = directory + '/' + phase['name'] + '.jsonl'
        if not phase['name'].startswith('red-'):
            require(phase['exit'] == 0, 'green exit')
            green(name, 4, tests)
            continue
        test, diagnostic = controls[phase['name'][4:]]
        data = events(name)
        failed = [e for e in data if e.get('Action') == 'fail']
        output = ''.join(e.get('Output', '') for e in data)
        require(phase['exit'] == 1 and phase['detected'] is True and phase['test'] == test and phase['diagnostic'] == diagnostic
                and any(e.get('Test') == test for e in failed), 'missing named RED')
        require(all(not e.get('Test') or e['Test'] == test or test.startswith(e['Test'] + '/') for e in failed), 'unrelated RED')
        require(diagnostic in output and '[build failed]' not in output, 'nonsemantic RED')


def live():
    report = read('live-05/report.json')
    mandatory(report, 'live')
    require(report['terminalV2Enabled'] is False and len(report['checks']) == len(set(report['checks'])) == 14, 'live scope/check inventory')
    require([c['name'] for c in report['sqlControls']] == ['contact-CAS', 'scope']
            and all(c['detected'] is True and 'got 00000:' in c['diagnostic'] for c in report['sqlControls']), 'actual SQL semantic RED controls')
    creates = report['runtimeCreates']
    require(len(creates) == 2 and all(e['verb'] == 'create' and e['responseStatus']['code'] == 201
        and e['user']['username'] == 'aprime-v2-executor' and 'system:masters' not in e['user'].get('groups', [])
        and e['requestURI'] == '/apis/apps/v1/namespaces/test-ns/deployments?fieldManager=a-prime-executor' for e in creates), 'actual Create audit inventory')
    runtime = [p for p in report['processes'] if p['stage'] == 'qualified-executor']
    require(len(runtime) == 2 and all(p['exitCode'] == 0 and json.loads(p['stdout'])['UseCommitted'] is True
                                   and json.loads(p['stdout'])['Response']['StatusCode'] == 201 for p in runtime), 'confirmed PEP Create receipts')
    audit, proofs = report['apiAudit'], report['podProofs']
    require(len(audit) == 40 and len(proofs) == 5, 'actual read/proof inventory')
    require(all(e['responseStatus']['code'] == 200 and e['user']['username'] == 'aprime-pod-observer'
        and e['userAgent'] == 'aprime-pod-observation/v1' and 'system:masters' not in e['user'].get('groups', []) for e in audit), 'independent read-only Witness actor')
    pod_uids = []
    for index, stored in enumerate(proofs):
        signed = stored['Signed']
        payload = decoded(signed['Payload'])
        frame = json.loads(decoded(signed['Envelope']))
        message = json.loads(payload)
        require(frame['payloadType'] == 'application/vnd.aprime.pod-observation.v1+json' and decoded(frame['payload']) == payload
            and digest(payload) == signed['PayloadDigest'] and message['version'] == 'aprime-pod-observation/v1'
            and challenge(message['challenge']) == challenge(stored['Context']['Challenge']) and stored['Context']['ContactCount'] == 8
            and stored['Context']['RequestState'] == 'answered', 'recorded new frame/byte/context correspondence')
        objects = {k: json.loads(decoded(v)) for k, v in message['responses'].items()}
        rs, pod = objects['ReplicaSet'], objects['Pod']
        root = objects['DeploymentBefore']
        pod_uids.append(pod['metadata']['uid'])
        require(rs['metadata']['ownerReferences'][0]['uid'] == root['metadata']['uid']
            and pod['metadata']['ownerReferences'][0]['uid'] == rs['metadata']['uid'], 'recorded exact UID lineage')
        paths = ['/api/v1/namespaces/test-ns', '/api/v1/namespaces/test-ns/serviceaccounts/app-runtime',
                 '/apis/apps/v1/namespaces/test-ns/deployments/test-app',
                 '/apis/apps/v1/namespaces/test-ns/replicasets?labelSelector=app%3Dtest-app',
                 '/api/v1/namespaces/test-ns/pods?labelSelector=app%3Dtest-app',
                 '/apis/apps/v1/namespaces/test-ns/replicasets/' + rs['metadata']['name'],
                 '/api/v1/namespaces/test-ns/pods/' + pod['metadata']['name'],
                 '/apis/apps/v1/namespaces/test-ns/deployments/test-app']
        group = audit[index * 8:index * 8 + 8]
        require([e['requestURI'] for e in group] == paths
                and [e['verb'] for e in group] == ['get', 'get', 'get', 'list', 'list', 'get', 'get', 'get']
                and group[6]['responseObject']['metadata']['uid'] == pod['metadata']['uid'], 'actual eight fixed contacts')
    require(pod_uids[0] == pod_uids[1] == pod_uids[2] and pod_uids[3] != pod_uids[2] and pod_uids[4] != pod_uids[3], 'real Pod replacement/new target UID')
    good = [json.loads(p['stdout']) for p in report['podProcesses'] if p['binary'] == 'aprime-pod-inspect' and p['exitCode'] == 0]
    require([r['DesiredState'] for r in good] == ['fields_match', 'fields_match', 'differs', 'fields_match', 'fields_match']
        and all(r['Profile'] == 'aprime/deployment-pod-owned-fields/v1' and r['EffectHistory'] == 'unknown' for r in good), 'nonterminal factual results')
    denied = [p for p in report['podProcesses'] if p['exitCode'] != 0]
    require(len(denied) == 8 and all(p['exitCode'] == 1 and not p['stdout'] and p['stderr'] for p in denied), 'refusal inventory')
    require(report['podStates'] == [dict(claim=None, state='issued', answers=0, contacts=0),
        dict(claim='pod_witness', state='answered', answers=1, contacts=8),
        dict(claim='pod_witness', state='collecting', answers=0, contacts=1),
        dict(claim='pod_witness', state='collecting', answers=0, contacts=0)], 'claim/lost-COMMIT/revocation accounting')
    for directory in ('live-05', 'legacy-live-01'):
        stand = read(directory + '/kind-report.json')
        require(stand['cleaned'] is True and stand['scopeRemovalRED']['detected'] is True
                and 'HTTP 201' in stand['scopeRemovalRED']['diagnostic'], 'actual server scope control/cleanup')
    legacy = read('legacy-live-01/report.json')
    mandatory(legacy, 'legacy live')
    require(legacy['terminalV2Enabled'] is False and len(legacy['checks']) == 10
            and [e['responseStatus']['code'] for e in legacy['runtimeAudit']] == [201, 200, 200, 200, 200, 404, 404], 'old live inspection/outcome regression')
    for number in range(1, 5):
        failed = read('live-0' + str(number) + '/report.json')
        require(failed['passed'] is False and failed['cleanup'] is True and failed['sourcesUnchanged'] is True, 'failed run relabeled')
    require(read('live-02/report.json')['finalPodRows'][0]['contacts'] == 5, 'retained typed-list failure accounting')
    crypto = read('openssl-verification-02.json')
    require(crypto['passed'] is True and crypto['cleanup'] is True and len(crypto['envelopes']) == 7
            and all(e['exit'] == 0 for e in crypto['envelopes']), 'recorded separate OpenSSL verification')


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
    data = green('current-gate-02/race.stdout.txt', 47, 2415)
    require([e['Test'] for e in data if e.get('Test') and e['Action'] == 'skip'] == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected test skip')
    green('current-gate-01/race.stdout.txt', 47, 2415)
    for directory in ('mutations-01', 'mutations-02'):
        mutations(directory, POD_CONTROLS, 475)
    mutations('legacy-mutations-01', OLD_CONTROLS, 451)
    for path in HERE.rglob('*.jsonl'):
        if not path.name.startswith('red-'):
            green(str(path.relative_to(HERE)))
    live()
    cleanup = read('cleanup-observation.json')
    require(cleanup['passed'] is True and not cleanup['remainingPrivateRuntimeDirectories']
        and all(c['exit'] == 0 and not c['stdout'].strip() for c in cleanup['commands']), 'cleanup inventory')
    bindings = read('source-bindings.json')
    require(bindings['codeCommit'] == CODE and len(bindings['sha256']) == 622 and len(bindings['preparedInputsSha256']) == 3
        and len(bindings['changedPaths']) == 17 and set(bindings['changedPaths']) <= set(bindings['sha256']), 'code/source inventory')
    if args.repo:
        for name, value in bindings['sha256'].items():
            path = Path(name)
            require(not path.is_absolute() and '..' not in path.parts, 'invalid source path')
            require(digest((args.repo / path).read_bytes()) == value, 'current source differs: ' + name)
    print('PASS: recorded signed Pod proof; historical gate BLOCKED; terminal v2 outcome OPEN')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, TypeError, IndexError) as error:
        print('FAIL:', error)
        raise SystemExit(1)
