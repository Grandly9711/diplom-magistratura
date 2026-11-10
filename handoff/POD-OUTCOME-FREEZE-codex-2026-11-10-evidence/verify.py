#!/usr/bin/env python3
"""Check author-packet consistency; no independent/live/KMS acceptance follows."""
import argparse
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
CODE='5c944fd0c579e30850d9f5ab817f6a663460ea28'
CONTROLS={
 'retained-CI':('TestPodOutcomeLockedRecheck/CI','stale Pod outcome frozen:'),
 'selected-byte-pair':('TestPodOutcomeRefusals/selected-bytes','unsafe Pod outcome accepted:'),
 'locked-recheck':('TestPodOutcomeLockedRecheck/head','stale Pod outcome frozen:'),
 'current-outcome-policy':('TestPodOutcomeRefusals/outcome-epoch','unsafe Pod outcome accepted:'),
 'exact-frozen-bytes':('TestPodOutcomeVerifyFrozenRefusesPoison/bytes','poisoned Pod payload received future signing material:'),
 'physical-context':('TestPodOutcomeRefusals/physical-cluster','unsafe Pod outcome accepted:'),
 'canonical-policy':('TestPodOutcomeSignedForeignPolicyRefusals/noncanonical','foreign signed Pod outcome policy accepted:'),
 'outcome-root-separation':('TestPodOutcomeRefusals/separate-root','unsafe Pod outcome accepted:'),
}
TERMINAL_CONTROLS={
 'retained-context':('TestPodTerminalRechecksBeforeStateWrite/client','stale Pod terminal committed:'),
 'selected-byte-pair':('TestPodTerminalRetainedAndSelectedRefusals/proof-ref','unsafe Pod terminal authorized:'),
 'locked-recheck':('TestPodTerminalRechecksBeforeStateWrite/head','stale Pod terminal committed:'),
 'version-overflow':('TestPodTerminalRetainedAndSelectedRefusals/overflow','unsafe Pod terminal authorized:'),
 'physical-context':('TestPodTerminalRetainedAndSelectedRefusals/physical-cluster','unsafe Pod terminal authorized:'),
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


def mutations(directory, controls, tests, packages):
    report = read(directory + '/report.json')
    mandatory(report, directory)
    phases = report['phases']
    require([p['name'] for p in phases] == ['green'] + [p for n in controls for p in ('red-' + n, 'restored-' + n)], 'mutation phase inventory')
    for phase in phases:
        name = directory + '/' + phase['name'] + '.jsonl'
        if not phase['name'].startswith('red-'):
            require(phase['exit'] == 0, 'green exit')
            green(name, packages, tests)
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
    report = signed_reads('terminal-regression-live-01', True, 17, 5, 48, 6)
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
    server_log = (HERE / 'terminal-regression-live-01/postgres.txt').read_text()
    require('forced Pod terminal receipt fault' in server_log, 'late receipt fault not exercised')
    assertions = report['dbAssertions']
    require(len(assertions) == 1 and assertions[0]['trustedOutcome'] is False and assertions[0]['state'] == completed
        and assertions[0]['receipt']['State'] == 'succeeded', 'DB-only false succeeded boundary omitted')
    bad = report['badCrypto']
    require(len(bad) == 1 and bad[0]['exit'] == 1 and 'Signature Verification Failure' in bad[0]['stdout'], 'independent live wrong-key refusal')
    denied = [p for p in report['commands'] if '/binary/aprime-outcome-prepare' in p['argv']]
    require(len(denied) == 1 and denied[0]['exitCode'] == 1 and not denied[0]['stdout'], 'old v1 outcome did not refuse false v2 terminal')
    return report


def outcomes(directory):
    report=signed_reads(directory,True,22,6,48,6)
    require(report['externalOutcomeV2Enabled'] is False and report['activeBindingEnabled'] is False,'signing/binding scope')
    require([r['exitCode'] for r in report['outcomeRaces']]==[1,0,1,1,1],'opaque outcome proposal race inventory')
    require([r['counts'] for r in report['outcomeStates']]==['0|0','0|0','0|0','1|1'],'payload/audit rollback/race inventory')
    initial=dict(holds=1,attempt='succeeded',bindings=0,outcomes=0,receipts=1,operation='succeeded',attemptVersion=4,qualifications=1,terminalJournal=1,operationVersion=2)
    require(all(r['state']==initial for r in report['outcomeStates']),'freeze altered terminal/binding/hold state')
    calls=report['outcomeProcesses']
    require([(c['action'],c['process']['exitCode']) for c in calls]==[('prepare',0),('freeze',1),('freeze',1),('freeze',1),('freeze',1),('freeze',1),('freeze',1),('historical',0),('verify',0),('poison',1),('freeze',0),('historical',0),('historical',0),('freeze',1),('historical',0),('prepare',1),('freeze',1),('prepare',0),('historical',0),('verify',1),('freeze',1)],'actual outcome process inventory')
    for call in calls:
        process=call['process']
        if process['exitCode']==1:require(not process['stdout'] and bool(process['stderr']),'refused outcome emitted material/receipt')
    require(len(report['frozen'])==5 and report['frozen'][0]==report['frozen'][1] and report['frozen'][2]==report['frozen'][3],'historical/replayed exact immutable payload')
    receipts=[r['stored'] for r in report['frozen']]
    require(len({r['AttemptID'] for r in receipts})==3 and len({r['CommandID'] for r in receipts})==3,'one canonical command/payload per tested Attempt')
    proxy=[c for c in calls if '/client/freeze-proxy.json' in c['process']['argv']]
    require(len(proxy)==1 and proxy[0]['process']['exitCode']==1 and proxy[0]['request']['CommandID']==receipts[0]['CommandID'],'lost COMMIT/stable Attempt correlation')
    replay=next(c for c in calls if c['action']=='freeze' and c['process']['exitCode']==0)
    result=json.loads(replay['process']['stdout'])
    require(result['Replayed'] is True and result['CommandID']==receipts[0]['CommandID'] and replay['request']['CommandID']!=result['CommandID'],'new command regenerated payload')
    for saved in receipts:
        payload=decoded(saved['Payload']);typ=saved['PayloadType'].encode()
        signing=b'DSSEv1 '+str(len(typ)).encode()+b' '+typ+b' '+str(len(payload)).encode()+b' '+payload
        require(digest(payload)==saved['PayloadDigest'] and digest(signing)==saved['SigningInputDigest'],'raw payload/PAE digest')
        statement=json.loads(payload);p=statement['predicate']
        require(statement['_type']=='https://in-toto.io/Statement/v1' and statement['predicateType']=='https://example.invalid/aprime/verified-outcome/present-pod/v2'
            and [p[k] for k in ('verdict','observedState','effectHistory','ownership')]==['succeeded','fields_match','unknown','unbound']
            and p['identity']['attemptID']==saved['AttemptID'] and p['outcomeAuthority']['Policy']['version']=='aprime-outcome-authority/v2','separate v2 profile/subject scope')
        matches=[r for r in report['podProofs'] if r['Receipt']['VerificationID']==p['terminal']['VerificationID']]
        require(len(matches)==1 and decoded(p['witness']['payload'])==decoded(matches[0]['Signed']['Payload'])
            and decoded(p['witness']['envelope'])==decoded(matches[0]['Signed']['Envelope']),'frozen exact Witness byte pair')
        q=json.loads(decoded(p['qualificationEnvelope']))
        require(digest(decoded(q['payload']))==p['terminal']['Binding']['Qualification']['payloadDigest'],'exact qualification payload binding')
    controls=report['outcomeControls']
    require([c['name'] for c in controls]==['immutable-bytes','history-scope','DB-only-poisoned-bytes']
        and all(c['detected'] is True and 'got 00000:' in c['diagnostic'] for c in controls[:2])
        and controls[2]['trustedOutcome'] is False and controls[2]['payloadDigest']==receipts[-1]['PayloadDigest'],'SQL controls/poisoned metadata boundary')
    require(decoded(receipts[-1]['Payload']).endswith(b' '),'actual SQL poison missing')
    transcript=[e for s in report['sqlSessions'] for e in s['transcript']]
    require(any('pg_stat_activity' in e['sql'] and e.get('output')==['Lock'] for e in transcript),'server-observed policy writer wait')
    require(any(e['sqlstate']=='42501' and 'LOGIN/OID/purpose denied' in e.get('error','') for e in transcript),'recreated outcome LOGIN/OID refusal')
    require(any(e['sqlstate']=='42501' and 'SecurityOperator principal denied' in e.get('error','') for e in transcript),'outcome operator OID refusal')
    require('ERROR:  forced Pod freeze audit fault' in (HERE/directory/'postgres.txt').read_text(),'late failure did not reach actual audit trigger')
    require(len(report['dbAssertions'])==1 and report['dbAssertions'][0]['trustedOutcome'] is False
        and report['dbAssertions'][0]['state']['bindings']==report['dbAssertions'][0]['state']['outcomes']==0,'false DB succeeded boundary omitted')
    require(len(report['badCrypto'])==1 and report['badCrypto'][0]['exit']==1,'actual wrong-key signature counterexample')


def retained_failures():
    first=read('live-01/report.json');second=read('live-02/report.json')
    for run,count in [(first,7),(second,10)]:
        require(run['passed'] is False and run['cleanup'] is True and run['sourcesUnchanged'] is True and run['errorType']=='AssertionError'
            and len(run['checks'])==count and not run['frozen'],'failed live run relabeled')
    for directory,mapping in [('live-01','before-live-01-source-bindings.json'),('live-02','before-live-03-source-bindings.json')]:
        run=read(directory+'/report.json')
        for name,ref in read(mapping).items():
            require(digest((HERE/ref['snapshot']).read_bytes())==ref['sha256'],'failed snapshot hash')
            value=next(v for k,v in run['sourceDigests'].items() if k.endswith('/'+name))
            require(value==ref['sha256'],'failed source binding')
    first_payload=decoded(json.loads(decoded(first['policies'][0]['envelope']))['payload'])
    require(first_payload.endswith(b'\n') and b'"version": "aprime-outcome-authority/v2"' in first_payload,'retained noncanonical issuer counterexample')
    log=(HERE/'live-02/postgres.txt').read_text()
    require('ERROR:  invalid input syntax for type json' in log and 'Token "witness" is invalid.' in log
        and 'ERROR:  forced Pod freeze audit fault' not in log,'pre-audit JSONB error counterexample')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repo',type=Path);args=parser.parse_args();inventory()
    gate=read('current-gate-01/checks.json')
    require(gate['accepted'] is False and gate['sources_unchanged'] is True and gate['sources_before']==gate['sources_after']
        and len(gate['checks'])==13 and [r['name'] for r in gate['checks'] if not r['accepted']]==['historical-protocol']
        and all(r['exit_code']==(0 if r['accepted'] else 1) and not r['source_changes'] for r in gate['checks']),'current/historical gate status')
    require('45512a800a3db5471acf5e532b513176fa11b4a1' in (HERE/'current-gate-01/historical-protocol.stderr.txt').read_text(),'wrong historical blocker')
    rows=green('current-gate-01/race.stdout.txt',48,2555)
    require([e['Test'] for e in rows if e.get('Test') and e['Action']=='skip']==['TestGroovyRuntimePreservesShellCommand'],'unexpected skip')
    for directory,packages,tests in [('unit-01',4,591),('unit-02',4,604),('unit-03',5,615)]:
        require(read(directory+'/command.json')['exit']==0,'unit command exit');green(directory+'/race.jsonl',packages,tests)
    mutations('mutations-01',{k:v for k,v in CONTROLS.items() if k!='canonical-policy'},591,4)
    mutations('mutations-02',CONTROLS,615,5)
    mutations('terminal-regression-mutations-01',TERMINAL_CONTROLS,605,4)
    for path in HERE.rglob('*.jsonl'):
        if not path.name.startswith('red-'):green(str(path.relative_to(HERE)))
    outcomes('live-03');outcomes('live-04');regression();retained_failures()
    crypto=read('openssl-verification.json')
    require(crypto['passed'] is True and crypto['cleanup'] is True and len(crypto['envelopes'])==20 and len(crypto['trustBundles'])==5
        and all(e['exit']==0 for e in crypto['envelopes']+crypto['trustBundles']) and len(crypto['negativeEnvelopes'])==3
        and all(e['exit']==1 for e in crypto['negativeEnvelopes']) and len(crypto['policies'])==26
        and sum(e['exit']==1 for e in crypto['policies'])==4 and len(crypto['unsignedPayloads'])==6
        and all(e['unsignedV2Payload'] is True and e['outcomeSignaturePresent'] is False and e['innerSignaturesValid'] is True for e in crypto['unsignedPayloads']),'separate saved-byte crypto checks')
    cleanup=read('cleanup-observation.json')
    require(cleanup['passed'] is True and cleanup['privateRuntimeMode']=='0700' and not cleanup['remainingPrivateRuntimeDirectories']
        and all(c['exit']==0 and not c['stdout'].strip() for c in cleanup['commands']),'cleanup inventory')
    bindings=read('source-bindings.json')
    require(bindings['codeCommit']==CODE and bindings['baseCommit']=='77305b83' and len(bindings['sha256'])==667 and len(bindings['preparedInputsSha256'])==3
        and len(bindings['changedPaths'])==25 and set(bindings['changedPaths'])<=set(bindings['sha256']),'code/source inventory')
    require(all(bindings['sha256'][k]=='sha256:'+v for k,v in gate['sources_before'].items()),'current-gate source binding')
    for directory in ['live-04','mutations-02','terminal-regression-live-01','terminal-regression-mutations-01']:
        for name,value in read(directory+'/report.json')['sourceDigests'].items():
            rel=name.split('/diplom-magistr-main/',1)[-1];target=bindings['preparedInputsSha256'] if rel.startswith('tmp/') else bindings['sha256']
            require(target[rel]==value,'recorded current source differs: '+rel)
    if args.repo:
        for name,value in bindings['sha256'].items():
            path=Path(name);require(not path.is_absolute() and '..' not in path.parts,'invalid source path')
            require(digest((args.repo/path).read_bytes())==value,'current source differs: '+name)
    print('PASS: v2 unsigned payload frozen; KMS/binding OPEN; historical gate BLOCKED');return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError,IndexError,StopIteration) as error:
        print('FAIL:',error);raise SystemExit(1)
