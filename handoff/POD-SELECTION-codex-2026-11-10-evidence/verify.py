#!/usr/bin/env python3
"""Check recorded author-packet consistency, not independent acceptance."""
import argparse
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = 'dce355cd3ecf1823f18a9e0acde8527fa0d7f6dc'
CONTROLS = {
    'version-CAS': ('TestPodSelectionReverifiesUnderCommitLocks/attempt-version', 'stale Pod selection recorded under locks:'),
    'matching-fields': ('TestPodSelectionRefusesBeforePrepare/differs', 'unsafe Pod proof selection prepared:'),
    'exact-prepared-proof': ('TestPodSelectionReverifiesUnderCommitLocks/different-proof', 'stale Pod selection recorded under locks:'),
    'live-lease-time': ('TestPodSelectionReverifiesUnderCommitLocks/lease-during-crypto', 'stale Pod selection recorded under locks:'),
}
POD_CONTROLS = {
    'pod-parent-uid': ('TestPodUIDGraphAndReadWindowRefuse/foreign-pod-owner', 'foreign/ambiguous signed Pod graph accepted:'),
    'reported-linux-uid': ('TestPodCorrectSignatureDoesNotWaiveProtectedFields/pod-user', 'unsafe signed Pod fields accepted:'),
    'unconfirmed-contact': ('TestPodConservativeReadAndCommitFailures/charge', 'uncertain Pod work yielded receipt'),
    'current-head': ('TestPodCurrentAuthorityAndSignature/head', 'untrusted Pod proof accepted:'),
    'actual-signature': ('TestPodCurrentAuthorityAndSignature/wrong-key', 'untrusted Pod proof accepted:'),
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


def signed_reads(directory):
    report = read(directory + '/report.json')
    mandatory(report, directory)
    require(report['terminalV2Enabled'] is False and len(report['checks']) == len(set(report['checks'])) == 14, 'live scope/check inventory')
    require(len(report['runtimeCreates']) == 2 and len(report['apiAudit']) == 40 and len(report['podProofs']) == 5, 'actual Create/read/proof inventory')
    require(all(e['verb'] == 'create' and e['responseStatus']['code'] == 201 and e['user']['username'] == 'aprime-v2-executor'
        and e['requestURI'] == '/apis/apps/v1/namespaces/test-ns/deployments?fieldManager=a-prime-executor'
        and 'system:masters' not in e['user'].get('groups', []) for e in report['runtimeCreates']), 'actual qualified Create audit')
    for index, stored in enumerate(report['podProofs']):
        signed = stored['Signed']; payload = decoded(signed['Payload']); frame = json.loads(decoded(signed['Envelope']))
        message = json.loads(payload)
        require(frame['payloadType'] == 'application/vnd.aprime.pod-observation.v1+json' and decoded(frame['payload']) == payload
            and digest(payload) == signed['PayloadDigest'] and message['version'] == 'aprime-pod-observation/v1'
            and challenge(message['challenge']) == challenge(stored['Context']['Challenge'])
            and stored['Context']['ContactCount'] == 8 and stored['Context']['RequestState'] == 'answered', 'signed exact byte/context correspondence')
        objects = {k: json.loads(decoded(v)) for k, v in message['responses'].items()}
        rs, pod, root = objects['ReplicaSet'], objects['Pod'], objects['DeploymentBefore']
        require(rs['metadata']['ownerReferences'][0]['uid'] == root['metadata']['uid']
            and pod['metadata']['ownerReferences'][0]['uid'] == rs['metadata']['uid'], 'recorded exact UID chain')
        paths = ['/api/v1/namespaces/test-ns', '/api/v1/namespaces/test-ns/serviceaccounts/app-runtime',
            '/apis/apps/v1/namespaces/test-ns/deployments/test-app',
            '/apis/apps/v1/namespaces/test-ns/replicasets?labelSelector=app%3Dtest-app',
            '/api/v1/namespaces/test-ns/pods?labelSelector=app%3Dtest-app',
            '/apis/apps/v1/namespaces/test-ns/replicasets/' + rs['metadata']['name'],
            '/api/v1/namespaces/test-ns/pods/' + pod['metadata']['name'], '/apis/apps/v1/namespaces/test-ns/deployments/test-app']
        group = report['apiAudit'][8 * index:8 * index + 8]
        require([e['requestURI'] for e in group] == paths and [e['verb'] for e in group] == ['get','get','get','list','list','get','get','get']
            and all(e['responseStatus']['code'] == 200 and e['user']['username'] == 'aprime-pod-observer'
            and e['userAgent'] == 'aprime-pod-observation/v1' and 'system:masters' not in e['user'].get('groups', []) for e in group), 'actual independent fixed eight reads')
    stand = read(directory + '/kind-report.json')
    require(stand['cleaned'] is True and stand['scopeRemovalRED']['detected'] is True
        and 'HTTP 201' in stand['scopeRemovalRED']['diagnostic'], 'actual server scope control/cleanup')
    return report


def live():
    report = signed_reads('live-02')
    require([r['count'] for r in report['selectionCounts']] == [6, 1]
        and len({r['database'] for r in report['selectionCounts']}) == 2, 'seven records across two isolated databases')
    states = report['accounting']
    require(len(states) == 4 and all(s == states[0] for s in states) and states[0] == dict(holds=1, attempt='verifying', bindings=0,
        outcomes=0, operation='indeterminate', attemptVersion=3, operationVersion=1), 'selection changed state/binding/outcome/hold')
    require([(r['stage'], r['exitCode']) for r in report['races']] == [('prepared',1),('prepared',1),('prepared',1),('locked',0)], 'frozen proposal/queued issuer race inventory')
    require(json.loads(report['races'][-1]['stdout'])['Version'] == 5, 'locked selection receipt')
    calls = report['selections']
    require(len(calls) == 17 and sum('historical' in r for r in calls) == 5, 'selection/read process inventory')
    records = []
    for call in calls:
        p = call['process']
        require(p['exitCode'] in (0,1), 'selection process exit')
        if p['exitCode'] == 1:
            require(not p['stdout'] and bool(p['stderr']), 'failed process returned receipt')
        if 'historical' in call:
            result = json.loads(p['stdout'])
            require(p['exitCode'] == 0 and result['Historical'] is True and result['Record']['Binding']['SelectionID'] == call['historical'], 'historical recovery label/reference')
            records.append(result['Record'])
    require([r['Version'] for r in records] == [1,3,4,6,1] and all(r['Binding']['Kind'] == 'qualified_present_pod/v1'
        and r['Binding']['Profile'] == 'aprime/deployment-pod-owned-fields/v1' for r in records), 'historical proof inventory')
    failed_proxy = [c for c in calls if '/client/proxy.json' in c['process']['argv']]
    require(len(failed_proxy) == 1 and failed_proxy[0]['process']['exitCode'] == 1
        and failed_proxy[0]['request']['SelectionID'] == records[2]['Binding']['SelectionID'], 'lost COMMIT/stable-ID recovery correlation')
    for record in records:
        b = record['Binding']; matches = [p for p in report['podProofs'] if p['Receipt']['VerificationID'] == b['VerificationID']]
        require(len(matches) == 1 and b['PayloadDigest'] == matches[0]['Signed']['PayloadDigest']
            and b['EnvelopeDigest'] == digest(decoded(matches[0]['Signed']['Envelope'])), 'selection exact signed byte pair')
        message = json.loads(decoded(matches[0]['Signed']['Payload']))
        require(message['head'] == b['Head'] and message['qualification'] == b['Qualification'], 'selected head/qualification commitment')
    require([c['name'] for c in report['sqlControls']] == ['CAS','historical-scope'] and all(c['detected'] is True
        and 'got 00000:' in c['diagnostic'] for c in report['sqlControls']), 'actual named SQL semantic controls')
    transcript = [entry for session in report['sqlSessions'] for entry in session['transcript']]
    require(any('pg_stat_activity' in e['sql'] and e.get('output') == ['Lock'] for e in transcript), 'server-observed queued issuer lock')
    require(sum(e['sqlstate'] == '23514' and 'exact proof binding conflict' in e.get('error','') for e in transcript) == 9, 'direct SQL proof-substitution refusal inventory')
    require(any(e['sqlstate'] == '42501' and 'LOGIN/OID/purpose denied' in e.get('error','') for e in transcript), 'recreated LOGIN/OID refusal')
    previous = signed_reads('pod-regression-live-01')
    require([c['name'] for c in previous['sqlControls']] == ['contact-CAS','scope'] and all(c['detected'] is True for c in previous['sqlControls']), 'preserved 024 SQL controls')
    failed = read('live-01/report.json')
    require(failed['passed'] is False and failed['cleanup'] is True and failed['sourcesUnchanged'] is True
        and failed['errorType'] == 'AssertionError' and len(failed['podProofs']) == 5 and len(failed['checks']) == 12, 'retained failed counter run relabeled')
    snapshot = HERE / 'check-before-per-database-count.py.snapshot'
    source = next(v for k,v in failed['sourceDigests'].items() if k.endswith('/conformance/podselection/check.py'))
    require(digest(snapshot.read_bytes()) == source and 'assert self.count(f)==7' in snapshot.read_text(), 'failed-run source snapshot binding')
    crypto = read('openssl-verification.json')
    require(crypto['passed'] is True and crypto['cleanup'] is True and len(crypto['envelopes']) == 15 and all(e['exit'] == 0 for e in crypto['envelopes']), 'separate OpenSSL verification')


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--repo', type=Path); args = parser.parse_args()
    inventory()
    gate = read('current-gate-02/checks.json')
    require(gate['accepted'] is False and gate['sources_unchanged'] is True and gate['sources_before'] == gate['sources_after']
        and len(gate['checks']) == 13 and [c['name'] for c in gate['checks'] if not c['accepted']] == ['historical-protocol']
        and all(c['exit_code'] == (0 if c['accepted'] else 1) and not c['source_changes'] for c in gate['checks']), 'current/historical gate status')
    require('45512a800a3db5471acf5e532b513176fa11b4a1' in (HERE/'current-gate-02/historical-protocol.stderr.txt').read_text(), 'wrong historical blocker')
    data = green('current-gate-02/race.stdout.txt', 47, 2446)
    require([e['Test'] for e in data if e.get('Test') and e['Action'] == 'skip'] == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected skip')
    green('current-gate-01/race.stdout.txt', 47, 2446)
    for directory in ('mutations-01','mutations-02'):
        mutations(directory, CONTROLS, 506)
    mutations('pod-regression-mutations-01', POD_CONTROLS, 506)
    for path in HERE.rglob('*.jsonl'):
        if not path.name.startswith('red-'):
            green(str(path.relative_to(HERE)))
    live()
    cleanup = read('cleanup-observation.json')
    require(cleanup['passed'] is True and not cleanup['remainingPrivateRuntimeDirectories']
        and all(c['exit'] == 0 and not c['stdout'].strip() for c in cleanup['commands']), 'cleanup inventory')
    bindings = read('source-bindings.json')
    require(bindings['codeCommit'] == CODE and len(bindings['sha256']) == 634 and len(bindings['preparedInputsSha256']) == 3
        and len(bindings['changedPaths']) == 15 and set(bindings['changedPaths']) <= set(bindings['sha256']), 'code/source inventory')
    if args.repo:
        for name,value in bindings['sha256'].items():
            path = Path(name); require(not path.is_absolute() and '..' not in path.parts, 'invalid source path')
            require(digest((args.repo/path).read_bytes()) == value, 'current source differs: ' + name)
    print('PASS: recorded exact Pod selections; historical gate BLOCKED; terminal v2 outcome OPEN')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError,IndexError,StopIteration) as error:
        print('FAIL:',error);raise SystemExit(1)


