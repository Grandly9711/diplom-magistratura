#!/usr/bin/env python3
"""Check recorded author-packet consistency, not independent acceptance."""
import argparse
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = 'bbab1875706149f3dc93494cf8d499d80cd4f441'
SELECTION_CONTROLS = {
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


CONTROLS = {
    'retained-context': ('TestPodTerminalRechecksBeforeStateWrite/client', 'stale Pod terminal committed:'),
    'selected-byte-pair': ('TestPodTerminalRetainedAndSelectedRefusals/proof-ref', 'unsafe Pod terminal authorized:'),
    'locked-recheck': ('TestPodTerminalRechecksBeforeStateWrite/head', 'stale Pod terminal committed:'),
    'version-overflow': ('TestPodTerminalRetainedAndSelectedRefusals/overflow', 'unsafe Pod terminal authorized:'),
    'physical-context': ('TestPodTerminalRetainedAndSelectedRefusals/physical-cluster', 'unsafe Pod terminal authorized:'),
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


def signed_reads(directory, terminal, checks, creates, reads, proofs):
    report = read(directory + '/report.json')
    mandatory(report, directory)
    require(report['terminalV2Enabled'] is terminal and len(report['checks']) == len(set(report['checks'])) == checks, 'live scope/check inventory')
    require(len(report['runtimeCreates']) == creates and len(report['apiAudit']) == reads and len(report['podProofs']) == proofs, 'actual Create/read/proof inventory')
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


def regression():
    report = signed_reads('selection-regression-live-01', False, 14, 2, 40, 5)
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


def terminal():
    report = signed_reads('live-02', True, 17, 5, 48, 6)
    require(report['externalOutcomeV2Enabled'] is False and report['activeBindingEnabled'] is False, 'external authority remains closed')
    initial = dict(holds=1, attempt='verifying', bindings=0, outcomes=0, receipts=0, operation='indeterminate',
        attemptVersion=3, qualifications=0, terminalJournal=0, operationVersion=1)
    completed = dict(initial, attempt='succeeded', operation='succeeded', attemptVersion=4, operationVersion=2,
        qualifications=1, receipts=1, terminalJournal=1)
    states = report['states']
    require([s['label'] for s in states] == ['before-authorize','after-context-refusals','after-supersession',
        'after-rolled-back-mutant','after-late-receipt-failure','after-lost-COMMIT','after-race',
        'before-head-revoke','after-head-revoke','before-wrong-key-runtime','after-wrong-key-runtime',
        'db-only-untrusted-assertion','before-key-revoke','after-key-revoke'], 'terminal state inventory')
    for state in states:
        expected = completed if state['label'] in ('after-lost-COMMIT','after-race','db-only-untrusted-assertion') else initial
        require(state['value'] == expected, 'unexpected terminal/binding/outcome/hold state: ' + state['label'])
    races = report['terminalRaces']
    require([(r['stage'],r['exitCode']) for r in races] == [('authorized',1),('authorized',1),('locked',0),
        ('authorized',1),('authorized',1),('authorized',1)], 'terminal race inventory')
    require(all(r['stdout'] == '' and bool(r['stderr']) for r in races if r['exitCode'] == 1), 'refused race returned receipt')
    winner = json.loads(races[2]['stdout'])
    require(winner == report['receipts'][1] and winner['CommandID'] == races[2]['request']['CommandID'], 'competing authorization winner')
    calls = report['terminalProcesses']
    require(len(calls) == 10 and sum('historical' in c for c in calls) == 3, 'terminal process inventory')
    historical = []
    for call in calls:
        process = call['process']
        if 'historical' in call:
            result = json.loads(process['stdout'])
            require(process['exitCode'] == 0 and result['Historical'] is True
                and result['Completion']['CommandID'] == call['historical'], 'historical terminal recovery label/reference')
            historical.append(result['Completion'])
        else:
            require(process['exitCode'] == 1 and process['stdout'] == '' and bool(process['stderr']), 'refused terminal returned receipt')
    require(historical[0] == historical[1], 'revocation changed original historical receipt')
    for record, receipt in zip((historical[0],historical[2]), report['receipts']):
        require(all(record[k] == v for k,v in receipt.items()) and record['State'] == record['OperationState'] == 'succeeded'
            and record['Version'] == 4 and record['OperationVersion'] == 2, 'original exact terminal receipt')
        binding = record['Binding']
        matches = [p for p in report['podProofs'] if p['Receipt']['VerificationID'] == binding['VerificationID']]
        require(len(matches) == 1 and binding['PayloadDigest'] == matches[0]['Signed']['PayloadDigest']
            and binding['EnvelopeDigest'] == digest(decoded(matches[0]['Signed']['Envelope'])), 'terminal exact signed byte pair')
        message = json.loads(decoded(matches[0]['Signed']['Payload']))
        require(binding['Head'] == message['head'] and binding['Qualification'] == message['qualification']
            and binding['Kind'] == 'qualified_present_pod/v1' and record['SelectionID'] == binding['SelectionID']
            and record['Conditions']['SelectionVersion'] == record['SelectionVersion']
            and record['Conditions']['AttemptVersion'] == record['Version'] - 1, 'terminal selection/proof/CAS commitment')
    proxy = [c for c in calls if '/client/proxy.json' in c['process']['argv']]
    require(len(proxy) == 1 and proxy[0]['process']['exitCode'] == 1
        and proxy[0]['request']['CommandID'] == historical[0]['CommandID'], 'lost COMMIT/stable command correlation')
    controls = report['sqlControls']
    require([c['name'] for c in controls] == ['retained-context','history-scope'] and all(c['detected'] is True
        and 'got 00000:' in c['diagnostic'] for c in controls), 'actual named SQL semantic controls')
    transcript = [e for session in report['sqlSessions'] for e in session['transcript']]
    require(any('pg_stat_activity' in e['sql'] and e.get('output') == ['Lock'] for e in transcript), 'server-observed queued issuer lock')
    require(any(e['sqlstate'] == '23514' and 'collection round scope or phase denied' in e.get('error','') for e in transcript), 'closed Attempt allowed queued issuer')
    require(any(e['sqlstate'] == '42501' and 'LOGIN/OID/purpose denied' in e.get('error','') for e in transcript)
        and any(e['sqlstate'] == '25001' and 'READ COMMITTED' in e.get('error','') for e in transcript), 'OID/RC refusals')
    server_log = (HERE / 'live-02/postgres.txt').read_text()
    require('forced Pod terminal receipt fault' in server_log, 'late receipt fault not exercised')
    assertions = report['dbAssertions']
    require(len(assertions) == 1 and assertions[0]['trustedOutcome'] is False and assertions[0]['state'] == completed
        and assertions[0]['receipt']['State'] == 'succeeded', 'DB-only false succeeded boundary omitted')
    bad = report['badCrypto']
    require(len(bad) == 1 and bad[0]['exit'] == 1 and 'Signature Verification Failure' in bad[0]['stdout'], 'independent live wrong-key refusal')
    denied = [p for p in report['commands'] if '/binary/aprime-outcome-prepare' in p['argv']]
    require(len(denied) == 1 and denied[0]['exitCode'] == 1 and not denied[0]['stdout'], 'old v1 outcome did not refuse false v2 terminal')
    return report


def preserved_failures():
    failed = read('live-01/report.json')
    require(failed['passed'] is False and failed['cleanup'] is True and failed['sourcesUnchanged'] is True
        and failed['errorType'] == 'AssertionError' and len(failed['checks']) == 8 and len(failed['podProofs']) == 2, 'failed live run relabeled')
    require('common column name "plan_id" appears more than once in left table'
        in (HERE / 'live-01/postgres.txt').read_text(), 'wrong retained live failure')
    snapshots = read('before-fix-source-bindings.json')
    require(len(snapshots) == 5, 'before-fix source inventory')
    for name, ref in snapshots.items():
        require(digest((HERE / ref['snapshot']).read_bytes()) == ref['sha256'], 'before-fix snapshot hash')
        # The counterexample tests were added after live-01; its four
        # production files, including SQL, are bound to that failed run.
        if name != 'conformance/podobservation/finalization_test.go':
            source = next(v for k,v in failed['sourceDigests'].items() if k.endswith('/' + name))
            require(source == ref['sha256'], 'failed live run source correspondence')
    data = events('context-red-01/race.jsonl')
    names = {e.get('Test') for e in data if e.get('Action') == 'fail' and e.get('Test')}
    require(read('context-red-01/command.json')['exit'] == 1 and names == {'TestPodTerminalRetainedAndSelectedRefusals',
        'TestPodTerminalRetainedAndSelectedRefusals/physical-cluster','TestPodTerminalRetainedAndSelectedRefusals/control-domain'}
        and sum(e.get('Action') == 'fail' and not e.get('Test') for e in data) == 1, 'physical cluster/domain counterexample inventory')
    output = ''.join(e.get('Output','') for e in data)
    require('unsafe Pod terminal authorized:' in output and '[build failed]' not in output, 'nonsemantic context counterexample')
    checker = read('checker-controls-01.json')
    require(checker['passed'] is False and checker['cleanup'] is False
        and [(p['name'],p['exit']) for p in checker['phases']] == [('green',0),('red-go-fail',1),
            ('restored-go-fail',0),('red-cleanup',1),('restored-cleanup',0),('red-source',1)]
        and checker['diagnostic'] == 'unexpected checker result: red-source'
        and 'current-gate source binding' in checker['phases'][-1]['stdout'], 'failed checker control relabeled')
    require("'source-bindings.json', 'current source differs:'"
        in (HERE / 'check-verifier-before-source-diagnostic.py.snapshot').read_text(), 'original checker helper snapshot')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path)
    args = parser.parse_args()
    inventory()
    gate = read('current-gate-01/checks.json')
    require(gate['accepted'] is False and gate['sources_unchanged'] is True and gate['sources_before'] == gate['sources_after']
        and len(gate['checks']) == 13 and [c['name'] for c in gate['checks'] if not c['accepted']] == ['historical-protocol']
        and all(c['exit_code'] == (0 if c['accepted'] else 1) and not c['source_changes'] for c in gate['checks']), 'current/historical gate status')
    require('45512a800a3db5471acf5e532b513176fa11b4a1'
        in (HERE / 'current-gate-01/historical-protocol.stderr.txt').read_text(), 'wrong historical blocker')
    data = green('current-gate-01/race.stdout.txt', 47, 2486)
    require([e['Test'] for e in data if e.get('Test') and e['Action'] == 'skip'] == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected skip')
    for directory, count in [('unit-01',544),('unit-02',546)]:
        require(read(directory + '/command.json')['exit'] == 0, 'unit command exit')
        green(directory + '/race.jsonl', 4, count)
    mutations('mutations-01', {k:v for k,v in CONTROLS.items() if k != 'physical-context'}, 544)
    mutations('mutations-02', CONTROLS, 546)
    mutations('selection-regression-mutations-01', SELECTION_CONTROLS, 546)
    mutations('pod-regression-mutations-01', POD_CONTROLS, 546)
    for path in HERE.rglob('*.jsonl'):
        if not path.name.startswith('red-') and path.parent.name != 'context-red-01':
            green(str(path.relative_to(HERE)))
    terminal()
    regression()
    preserved_failures()
    crypto = read('openssl-verification.json')
    require(crypto['passed'] is True and crypto['cleanup'] is True and len(crypto['envelopes']) == 13
        and len(crypto['trustBundles']) == 3 and all(e['exit'] == 0 for e in crypto['envelopes'] + crypto['trustBundles'])
        and len(crypto['negativeEnvelopes']) == 1 and crypto['negativeEnvelopes'][0]['exit'] == 1
        and crypto['negativeEnvelopes'][0]['payloadDigest'] == read('live-02/report.json')['badCrypto'][0]['payloadDigest'], 'separate OpenSSL saved-byte checks')
    cleanup = read('cleanup-observation.json')
    require(cleanup['passed'] is True and cleanup['privateRuntimeMode'] == '0700' and not cleanup['remainingPrivateRuntimeDirectories']
        and all(c['exit'] == 0 and not c['stdout'].strip() for c in cleanup['commands']), 'cleanup inventory')
    bindings = read('source-bindings.json')
    require(bindings['codeCommit'] == CODE and bindings['baseCommit'] == 'b2371008' and len(bindings['sha256']) == 646
        and len(bindings['preparedInputsSha256']) == 3 and len(bindings['changedPaths']) == 14
        and set(bindings['changedPaths']) <= set(bindings['sha256']), 'code/source inventory')
    require(all(bindings['sha256'][k] == 'sha256:' + v for k,v in gate['sources_before'].items()), 'current-gate source binding')
    for directory in ('live-02','selection-regression-live-01','mutations-02',
                      'selection-regression-mutations-01','pod-regression-mutations-01'):
        for name,value in read(directory + '/report.json')['sourceDigests'].items():
            relative = name.split('/diplom-magistr-main/',1)[-1]
            source = bindings['preparedInputsSha256'] if relative.startswith('tmp/') else bindings['sha256']
            require(source[relative] == value, 'recorded current source differs: ' + relative)
    if args.repo:
        for name,value in bindings['sha256'].items():
            path = Path(name)
            require(not path.is_absolute() and '..' not in path.parts, 'invalid source path')
            require(digest((args.repo/path).read_bytes()) == value, 'current source differs: ' + name)
    print('PASS: qualified Pod terminal metadata; v2 binding/outcome OPEN; historical gate BLOCKED')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError,IndexError,StopIteration) as error:
        print('FAIL:',error)
        raise SystemExit(1)
