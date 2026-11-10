#!/usr/bin/env python3
"""Check saved author evidence, exact bytes and explicit failures; not independent acceptance."""
import argparse
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
CODE='11e62d2a432c6ee7c8d04b21a0e243b4100b6dcc'
CONTROLS={
 'before-marker-proof':('TestPodSigningRefusalsBeforeMarker/head','unsafe v2 signing reached marker or KMS:'),
 'TLS-current-proof':('TestPodSigningLockedAndTLSRechecks/TLS-1','stale v2 signing used or accepted:'),
 'post-Sign-recheck':('TestPodSigningLockedAndTLSRechecks/after-Sign','stale v2 signing used or accepted:'),
 'actual-ECDSA':('TestPodSigningActualReturnedAndSavedECDSA/saved-signature','poisoned accepted v2 envelope trusted:'),
 'exact-PAE-digest':('TestPodSigningExactEnvelopeAndNoContactReplay','v2 real-math signing failed'),
}
FREEZE_CONTROLS={
 'retained-CI':('TestPodOutcomeLockedRecheck/CI','stale Pod outcome frozen:'),
 'selected-byte-pair':('TestPodOutcomeRefusals/selected-bytes','unsafe Pod outcome accepted:'),
 'locked-recheck':('TestPodOutcomeLockedRecheck/head','stale Pod outcome frozen:'),
 'current-outcome-policy':('TestPodOutcomeRefusals/outcome-epoch','unsafe Pod outcome accepted:'),
 'exact-frozen-bytes':('TestPodOutcomeVerifyFrozenRefusesPoison/bytes','poisoned Pod payload received future signing material:'),
 'physical-context':('TestPodOutcomeRefusals/physical-cluster','unsafe Pod outcome accepted:'),
 'canonical-policy':('TestPodOutcomeSignedForeignPolicyRefusals/noncanonical','foreign signed Pod outcome policy accepted:'),
 'outcome-root-separation':('TestPodOutcomeRefusals/separate-root','unsafe Pod outcome accepted:'),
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



def freeze_regression(directory):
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


def kms_run(directory, checks, flows, hardening=False):
    r=signed_reads(directory,True,checks,flows,8*flows,flows)
    require(r['externalOutcomeV2Enabled'] is False and r['activeBindingEnabled'] is False and r['flows']==flows,'consumer/binding scope')
    provider=r['versions']['kms'];meta=provider['keyMetadata']
    require(provider['image']=='sha256:6a8ae589ca35518375d1ded9503c81f7888f0985162f2a6a28207055a0840b86'
        and provider['version'].startswith('OpenBao v2.7.2 ') and 'ID="rhel"' in provider['os']
        and meta['type']=='ecdsa-p256' and meta['exportable'] is False and meta['allow_plaintext_backup'] is False
        and meta['latest_version']==1 and meta['supports_signing'] is True
        and len(provider['parameterRefusals'])==7 and all(e['status']==403 for e in provider['parameterRefusals']),'actual restricted UBI provider')
    errors=[e for e in r['providerAudit'] if e.get('error') and e['type']=='response']
    require(all(any(e['path']==path and 'permission denied' in e['error'] for e in errors) for path in
        ('outcome-transit/export/signing-key/outcome/1','outcome-transit/keys/outcome/rotate','sys/mounts')),'provider export/rotation/admin refusals')
    frozen={e['stored']['AttemptID']:e['stored'] for e in r['frozen']}
    require(len(frozen)==len(r['frozen'])==16,'canonical frozen inventory')
    for aid,saved in frozen.items():
        raw=decoded(saved['Payload']);typ=saved['PayloadType'].encode()
        pae=b'DSSEv1 '+str(len(typ)).encode()+b' '+typ+b' '+str(len(raw)).encode()+b' '+raw
        require(digest(raw)==saved['PayloadDigest'] and digest(pae)==saved['SigningInputDigest'],'frozen raw PAE')
        statement=json.loads(raw);p=statement['predicate']
        require(statement['predicateType']=='https://example.invalid/aprime/verified-outcome/present-pod/v2'
            and [p[k] for k in ('verdict','observedState','effectHistory','ownership')]==['succeeded','fields_match','unknown','unbound']
            and p['identity']['attemptID']==aid and p['outcomeAuthority']['Policy']['version']=='aprime-outcome-authority/v2','v2 signed profile')
        matches=[e for e in r['podProofs'] if e['Receipt']['VerificationID']==p['terminal']['VerificationID']]
        require(len(matches)==1 and decoded(p['witness']['payload'])==decoded(matches[0]['Signed']['Payload'])
            and decoded(p['witness']['envelope'])==decoded(matches[0]['Signed']['Envelope']),'exact original Witness bytes')
    inputs={base64.b64encode(bytes.fromhex(f['SigningInputDigest'][7:])).decode() for f in frozen.values()}
    calls=r['kmsCalls'];require(len(calls)==38 and sum(c['method']=='GET' for c in calls)==20
        and sum(c.get('providerSigned',False) for c in calls)==17 and sum(c['status']==403 for c in calls)==1,'actual bounded provider call inventory')
    for c in calls:
        if c['method']=='GET':
            require(c['path']=='outcome-transit/keys/outcome' and c['status']==200 and c['profile'] is None,'metadata contact')
        else:
            p=c['profile'];require(c['method']=='POST' and c['path']=='outcome-transit/sign/outcome/sha2-256'
                and p==dict(input=p['input'],key_version='1',hash_algorithm='sha2-256',prehashed=True,marshaling_algorithm='asn1')
                and p['input'] in inputs and (c.get('providerSigned') is True)==(c['status']==200),'exact immutable prehashed PAE contact')
    labels=['first-sign','wrong-SPKI','bad-DER','wrong-version','lost-sign','read-only-token','late-audit','budget-exhausted',
        'begin_pod_outcome_signature','accept_pod_outcome_envelope','concurrent','head-revoke-1','head-revoke-2','head-revoke-3',
        'authority-revoked','DB-only-fake-envelope']+(['DB-only-frozen-byte-poison'] if flows==17 else [])
    require([s['label'] for s in r['signStates']]==labels,'sign state inventory')
    for s in r['signStates']:
        v=s['value'];n=0 if s['label']=='DB-only-frozen-byte-poison' else 1
        accepted=int(s['label'] in ('first-sign','accept_pod_outcome_envelope','concurrent','authority-revoked','DB-only-fake-envelope'))
        require(v==dict(rounds=n,markers=n,possibleContacts=2*n,accepted=accepted,events=accepted,bindings=0,legacyAttestations=0,holds=1),'unexpected charge/acceptance/binding/hold: '+s['label'])
    require(len(r['signed'])==13 and r['signed'][0]['result']['Replayed'] is False and r['signed'][1]['result']['Replayed'] is True
        and r['signed'][0]['result']['Envelope']==r['signed'][1]['result']['Envelope'],'signed/replay inventory')
    canonical={}
    for index,s in enumerate(r['signed'],1):
        v=s['result'];raw=decoded(v['Envelope']);frame=json.loads(raw);saved=frozen[v['AttemptID']]
        require(raw==(HERE/directory/'public'/('envelope-'+str(index)+'.json')).read_bytes()
            and digest(raw)==v['EnvelopeDigest'] and decoded(frame['payload'])==decoded(saved['Payload'])
            and v['PayloadDigest']==saved['PayloadDigest'] and frame['payloadType']=='application/vnd.in-toto+json'
            and len(frame['signatures'])==1 and s['state']['accepted']==s['state']['events']==1
            and s['state']['bindings']==s['state']['legacyAttestations']==0 and s['state']['holds']==1,'saved exact envelope/result')
        if v['AttemptID'] in canonical:require(canonical[v['AttemptID']]==raw,'canonical envelope replaced')
        canonical[v['AttemptID']]=raw
    require(len(canonical)==11 and [s['state']['rounds'] for s in r['signed']]==[1,1,2,2,2,2,2,2,2,1,1,1,1],'explicit retry round ledger')
    processes=r['signProcesses'];require(len(processes)==(52 if flows==17 else 51),'sign process inventory')
    for call in processes:
        process=call['process']
        if 'historical' in call:
            v=json.loads(process['stdout']);result=v['Attestation']
            require(process['exitCode']==0 and v['Historical'] is True and result['AttemptID']==call['historical']
                and decoded(result['Envelope'])==canonical[result['AttemptID']] and result['Replayed'] is True,'historical exact envelope/label')
        elif process['exitCode']==1:
            require(process['stdout']=='' and bool(process['stderr']),'refused signer emitted envelope')
        else:
            v=json.loads(process['stdout']);require(process['exitCode']==0 and decoded(v['Envelope'])==canonical[v['AttemptID']],'unrecorded current result')
        argv=process['argv'];mounts=[a for a in argv if a.startswith('type=bind,')]
        require('--pull=never' in argv and '--read-only' in argv and len(mounts)==3
            and all('dst='+d in ' '.join(mounts) for d in ('/client,readonly','/authority,readonly','/binary,readonly')),'runtime mount boundary')
    controls=r['signControls'];expected=(['Controller-membership','signer-membership'] if hardening else [])+['exact-payload','history-scope','DB-only-fake-envelope']+(['DB-only-frozen-byte-poison'] if flows==17 else [])
    require([c['name'] for c in controls]==expected,'SQL control inventory')
    for c in controls:
        if c['name'] in ('signer-membership','exact-payload','history-scope'):
            require(c['detected'] is True and 'got 00000:' in c['diagnostic'],'missing named SQL RED')
        elif c['name']=='Controller-membership':
            require(c['oldInheritedIssue'] is True and c['enrollment']==dict(member=True,inherit=False,set=False,issue=False,read=False,clock=True),'signer inherited collection/SET')
        else:require(c['trustedOutcome'] is False,'database assertion promoted to crypto authority')
    if flows==17:
        negative=(HERE/directory/'public/negative-DB-envelope.json').read_bytes();c=next(c for c in controls if c['name']=='DB-only-fake-envelope')
        require(c['envelopeDigest']==digest(negative),'actual saved SQL fake envelope counterexample')
    transcript=[e for s in r['sqlSessions'] for e in s['transcript']]
    require(any('pg_stat_activity' in e['sql'] and e.get('output')==['1'] for e in transcript),'server-observed concurrent signer/revoker blocking')
    require(any(e['sqlstate']=='25001' and 'READ COMMITTED' in e.get('error','') for e in transcript)
        and any(e['sqlstate']=='42501' and 'LOGIN/OID/purpose denied' in e.get('error','') for e in transcript),'RC/OID refusal')
    if hardening:
        for needle in ('issue_pod_observation(NULL','read_current_pod_observation(NULL','SET ROLE pipeline_pod_controller'):
            require(any(needle in e['sql'] and e['sqlstate']=='42501' and 'permission denied' in e.get('error','') for e in transcript),'collection/SET SQL denial: '+needle)
        require(sum(e['sqlstate']=='42501' and 'signer capability denied' in e.get('error','') for e in transcript)>=3,'overbroad Controller signing refusal')
    require('ERROR:  forced v2 signing audit fault' in (HERE/directory/'postgres.txt').read_text(),'late audit did not reach actual server trigger')


def retained_failures():
    for directory,kind,count,diagnostic in [('live-01','AttributeError',0,'sign_client'),('live-02','FileExistsError',5,'/signer'),('live-05','SetupFailure',5,'function \"pipeline_api.issue_pod_observation')]:
        r=read(directory+'/report.json')
        require(r['passed'] is False and r['cleanup'] is True and r['sourcesUnchanged'] is True
            and r['errorType']==kind and diagnostic in r['diagnostic'] and len(r['checks'])==count
            and not r['signed'] and r['flows']==0,'retained harness failure relabeled')


def retained_scope_fixture_failure():
    r=read('live-06/report.json')
    require(r['passed'] is False and r['cleanup'] is True and r['sourcesUnchanged'] is True and r['errorType']=='SetupFailure'
        and r['diagnostic']=="wrong reason for foreign v2 signed history readable: expected 23514 'not found in scope', got 42501 'Pod outcome signer capability denied'"
        and len(r['checks'])==9 and len(r['signed'])==2 and r['flows']==1
        and [c['name'] for c in r['signControls']]==['Controller-membership','signer-membership','exact-payload'], 'retained too-broad foreign fixture failure')


def source_version(directory,snapshot,bindings):
    refs=read(snapshot) if snapshot else {}
    for name,ref in refs.items():require(digest((HERE/ref['snapshot']).read_bytes())==ref['sha256'],'source snapshot hash')
    for name,value in read(directory+'/report.json')['sourceDigests'].items():
        rel=name.split('/diplom-magistr-main/',1)[-1]
        target=bindings['preparedInputsSha256'] if rel.startswith('tmp/') else bindings['sha256']
        expected=refs[rel]['sha256'] if rel in refs else target[rel]
        require(expected==value,'recorded source version differs: '+directory+'/'+rel)


def gate(directory,tests):
    r=read(directory+'/checks.json')
    require(r['accepted'] is False and r['sources_unchanged'] is True and r['sources_before']==r['sources_after']
        and len(r['checks'])==13 and [c['name'] for c in r['checks'] if not c['accepted']]==['historical-protocol']
        and all(c['exit_code']==(0 if c['accepted'] else 1) and not c['source_changes'] for c in r['checks']),'current/historical gate status')
    require('45512a800a3db5471acf5e532b513176fa11b4a1' in (HERE/directory/'historical-protocol.stderr.txt').read_text(),'wrong historical blocker')
    rows=green(directory+'/race.stdout.txt',48,tests)
    require([e['Test'] for e in rows if e.get('Test') and e['Action']=='skip']==['TestGroovyRuntimePreservesShellCommand'],'unexpected skip')
    return r


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repo',type=Path);args=parser.parse_args();inventory()
    first=gate('current-gate-01',2576);earlier=gate('current-gate-03',2576);current=gate('current-gate-04',2576)
    require(read('unit-01/command.json')['exit']==0,'unit command exit');green('unit-01/race.jsonl',5,636)
    mutations('mutations-01',CONTROLS,636,5);mutations('mutations-02',CONTROLS,636,5)
    mutations('freeze-regression-mutations-01',FREEZE_CONTROLS,636,5)
    for path in HERE.rglob('*.jsonl'):
        if not path.name.startswith('red-'):green(str(path.relative_to(HERE)))
    kms_run('live-03',26,16);kms_run('live-04',27,17);kms_run('live-07',28,17,True)
    freeze_regression('freeze-regression-live-01');retained_failures();retained_scope_fixture_failure()
    crypto=read('openssl-verification.json')
    require(crypto['passed'] is True and crypto['cleanup'] is True and len(crypto['envelopes'])==41
        and all(e['exit']==0 for e in crypto['envelopes']) and len(crypto['negativeEnvelopes'])==2
        and all(e['exit']==1 for e in crypto['negativeEnvelopes']),'separate saved-byte OpenSSL verification')
    for row in crypto['envelopes']+crypto['negativeEnvelopes']:
        require(digest((HERE/row['path']).read_bytes())==row['envelopeDigest'],'OpenSSL input binding')
    controls=read('verifier-controls-01.json')
    require(controls['passed'] is True and controls['cleanup'] is True
        and [p['name'] for p in controls['phases']]==['green','red-go-fail','restored-go-fail','red-cleanup','restored-cleanup','red-source','restored-source']
        and all(p['exit']==int(p['name'].startswith('red-')) and not p['stderr'] for p in controls['phases']), 'packet checker controls')
    for phase in controls['phases']:
        if phase['name'].startswith('red-'):
            diagnostic={'red-go-fail':'explicit FAIL','red-cleanup':'live-07 mandatory condition','red-source':'current-gate source binding'}[phase['name']]
            require(diagnostic in phase['stdout'], 'wrong packet checker RED')
        else:require(phase['stdout'].startswith('PASS:'), 'missing packet checker GREEN')
    cleanup=read('cleanup-observation.json')
    require(cleanup['passed'] is True and cleanup['privateRuntimeMode']=='0700' and not cleanup['remainingPrivateRuntimeDirectories']
        and all(c['exit']==0 and not c['stdout'].strip() for c in cleanup['commands']),'cleanup inventory')
    bad=read('current-gate-02/checks.json')
    require(bad['accepted'] is False and bad['sources_unchanged'] is True and bad['sources_before']==bad['sources_after']
        and [c['name'] for c in bad['checks'] if not c['accepted']]==['build','vet','race','historical-protocol'], 'retained snapshot-packaging gate failure')
    require('before-live-05-sources/internal/aprime/application/outcomesign/pod.go' in (HERE/'current-gate-02/build.stderr.txt').read_text()
        and 'undefined: Start' in (HERE/'current-gate-02/build.stderr.txt').read_text()
        and any(e.get('Action')=='fail' for e in events('current-gate-02/race.stdout.txt')), 'retained packaging FAIL diagnostics')
    bindings=read('source-bindings.json');before=read('pre-role-hardening-source-bindings.json')
    require(bindings['codeCommit']==CODE and bindings['baseCommit'].startswith('b3e14465') and len(bindings['sha256'])==678
        and len(bindings['preparedInputsSha256'])==3 and len(bindings['changedPaths'])==12
        and set(bindings['changedPaths'])<=set(bindings['sha256']),'code/source inventory')
    require(all(bindings['sha256'][k]=='sha256:'+v for k,v in current['sources_before'].items()),'current-gate source binding')
    require(before['codeCommit']=='6a938272830c8cd82bf13f4f0939e73b0969761a'
        and all(before['sha256'][k]=='sha256:'+v for k,v in first['sources_before'].items()),'pre-hardening gate source binding')
    for record,snapshot in [(bad,'before-live-06-source-bindings.json'),(earlier,'before-live-07-source-bindings.json')]:
        refs=read(snapshot)
        require(all((refs[name]['sha256'] if name in refs else bindings['sha256'][name])=='sha256:'+value
            for name,value in record['sources_before'].items()),'retained gate source version')
    versions=[('live-01','before-live-01-source-bindings.json'),('live-02','before-live-03-source-bindings.json'),
        ('live-03','before-live-04-source-bindings.json'),('live-04','before-live-05-source-bindings.json'),
        ('freeze-regression-live-01','before-live-05-source-bindings.json'),('mutations-01','before-live-03-source-bindings.json'),
        ('mutations-02','before-live-05-source-bindings.json'),('freeze-regression-mutations-01','before-live-05-source-bindings.json'),('live-05','before-live-06-source-bindings.json'),('live-06','before-live-07-source-bindings.json'),('live-07',None)]
    for directory,snapshot in versions:source_version(directory,snapshot,bindings)
    if args.repo:
        for name,value in bindings['sha256'].items():
            path=Path(name);require(not path.is_absolute() and '..' not in path.parts,'invalid source path')
            require(digest((args.repo/path).read_bytes())==value,'current source differs: '+name)
    print('PASS: exact v2 KMS envelope/recorded controls; external consumer OPEN; historical gate BLOCKED');return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError,IndexError,StopIteration) as error:
        print('FAIL:',error);raise SystemExit(1)
