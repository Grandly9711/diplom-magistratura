#!/usr/bin/env python3
"""Check author evidence/explicit failures; no independent or production acceptance."""
import argparse
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
CODE='5f57b2ee3774ed233183bbd74dcbfe927b6646de'
INITIAL='c994e14a38a2a3318a4ceec34b00c74bb4a381df'
CONTROLS={
 'independent-CI':('TestPodConsumerSignedSemanticRefusals/client','actual outer signature waived invalid v2 proof:'),
 'actual-outer-ECDSA':('TestPodConsumerAuthenticatesBeforeParsing','unauthenticated v2 Statement parsed or accepted:'),
 'actual-inner-Ed25519':('TestPodConsumerSignedSemanticRefusals/nested-signature','actual outer signature waived invalid v2 proof:'),
 'physical-qualification':('TestPodConsumerSignedSemanticRefusals/qualification-signed-foreign','actual outer signature waived invalid v2 proof:'),
 'current-floor':('TestPodConsumerCurrentPersistenceAndTimeRefusals/restored-two-steps-below-floor','unconfirmed/stale v2 current result released:'),
 'post-persistence-head':('TestPodConsumerCurrentHeadRechecks/after-persistence','stale v2 current head produced success:'),
 'post-receipt-expiry':('TestPodConsumerCurrentPersistenceAndTimeRefusals/expires-after-receipt','unconfirmed/stale v2 current result released:'),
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
    require(not any(e.get('Action') in ('fail','build-fail') for e in data), 'explicit FAIL in ' + name)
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


def gate(directory,tests):
    r=read(directory+'/checks.json')
    require(r['accepted'] is False and r['sources_unchanged'] is True and r['sources_before']==r['sources_after']
        and len(r['checks'])==13 and [x['name']for x in r['checks']if not x['accepted']]==['historical-protocol']
        and all(x['exit_code']==(0 if x['accepted']else 1) and not x['source_changes']for x in r['checks']),'current/historical gate status')
    require('45512a800a3db5471acf5e532b513176fa11b4a1'in(HERE/directory/'historical-protocol.stderr.txt').read_text(),'wrong historical blocker')
    rows=green(directory+'/race.stdout.txt',48,tests)
    require([e['Test']for e in rows if e.get('Test')and e['Action']=='skip']==['TestGroovyRuntimePreservesShellCommand'],'unexpected skip')
    return r


def live():
    r=read('live-01/report.json');mandatory(r,'live-01')
    require(len(r['checks'])==len(set(r['checks']))==8 and len(r['producerChecks'])==7,'live check inventory')
    require(len(r['cases'])==50 and sum(c['ok']for c in r['cases'])==2 and len(r['processes'])==51,'offline vector/process inventory')
    require(len(r['runtimeCreates'])==1 and len(r['apiAudit'])==8 and len(r['podProofs'])==1,'real Create/Witness inventory')
    create=r['runtimeCreates'][0]
    require(create['verb']=='create'and create['responseStatus']['code']==201 and create['user']['username']=='aprime-v2-executor'
        and create['requestURI']=='/apis/apps/v1/namespaces/test-ns/deployments?fieldManager=a-prime-executor','actual scoped Executor Create')
    proof=r['podProofs'][0];payload=decoded(proof['Signed']['Payload']);message=json.loads(payload);frame=json.loads(decoded(proof['Signed']['Envelope']))
    require(frame['payloadType']=='application/vnd.aprime.pod-observation.v1+json'and decoded(frame['payload'])==payload
        and digest(payload)==proof['Signed']['PayloadDigest']and proof['Context']['ContactCount']==8
        and message['challenge']['identity']['attemptId']==r['inputs']['independentExpected']['Pod']['Work']['AttemptID'],'actual signed proof/Attempt binding')
    objects={k:json.loads(decoded(v))for k,v in message['responses'].items()};rs,pod,root=objects['ReplicaSet'],objects['Pod'],objects['DeploymentBefore']
    require(rs['metadata']['ownerReferences'][0]['uid']==root['metadata']['uid']and pod['metadata']['ownerReferences'][0]['uid']==rs['metadata']['uid'],'exact observed UID lineage')
    paths=['/api/v1/namespaces/test-ns','/api/v1/namespaces/test-ns/serviceaccounts/app-runtime','/apis/apps/v1/namespaces/test-ns/deployments/test-app','/apis/apps/v1/namespaces/test-ns/replicasets?labelSelector=app%3Dtest-app','/api/v1/namespaces/test-ns/pods?labelSelector=app%3Dtest-app','/apis/apps/v1/namespaces/test-ns/replicasets/'+rs['metadata']['name'],'/api/v1/namespaces/test-ns/pods/'+pod['metadata']['name'],'/apis/apps/v1/namespaces/test-ns/deployments/test-app']
    require([e['requestURI']for e in r['apiAudit']]==paths and [e['verb']for e in r['apiAudit']]==['get','get','get','list','list','get','get','get']
        and all(e['responseStatus']['code']==200 and e['user']['username']=='aprime-pod-observer'and'system:masters'not in e['user'].get('groups',[])for e in r['apiAudit']),'actual independent fixed eight reads')
    expected=r['inputs']['independentExpected'];encoded=(json.dumps(expected,ensure_ascii=False)+'\n').encode()
    require(digest(encoded)==r['inputs']['expectedBeforeEnvelope'],'independent expected digest changed')
    producer=r['inputs']['producerResult'];frozen=r['inputs']['producerFrozen'];raw=decoded(producer['Envelope']);frame=json.loads(raw);payload=decoded(frame['payload']);typ=frame['payloadType'].encode();pae=b'DSSEv1 '+str(len(typ)).encode()+b' '+typ+b' '+str(len(payload)).encode()+b' '+payload
    require(payload==decoded(frozen['Payload'])and digest(payload)==producer['PayloadDigest']==frozen['PayloadDigest']and digest(pae)==frozen['SigningInputDigest']
        and digest(raw)==producer['EnvelopeDigest'],'exact real KMS/frozen payload pair')
    require(r['inputs']['producerAccounting']==dict(rounds=1,markers=1,possibleContacts=2,accepted=1,events=1,holds=1,bindings=0,legacyAttestations=0)
        and len(r['kmsCalls'])==2 and [e['method']for e in r['kmsCalls']]==['GET','POST']and r['kmsCalls'][1]['providerSigned']is True,'production marker/contact/accounting boundary')
    require(len(r['adversarialOperatorKMSResigns'])==24,'explicit adversarial operator signatures omitted')
    resigns={e['envelopeDigest']for e in r['adversarialOperatorKMSResigns']}
    require({e['envelopeDigest']for e in r['cases']if e['name'].startswith('signed-')}==resigns,'signed semantic vector correlation')
    for call in r['processes']:
        c,p=call['case'],call['process'];name=c['name'];base=HERE/'live-01/consumer'
        require(digest((base/(name+'-config.json')).read_bytes())==c['configDigest']and digest((base/(name+'-expected.json')).read_bytes())==c['expectedDigest']
            and digest((base/(name+'-envelope.json')).read_bytes())==c['envelopeDigest'],'retained consumer input bytes')
        require('--network'in p['argv']and p['argv'][p['argv'].index('--network')+1]=='none'and'--pull=never'in p['argv']
            and len([s for s in p['argv']if s.startswith('type=bind,')])==2,'public-only network-none consumer')
        if c['ok']:
            value=json.loads(p['stdout']);require(p['exitCode']==0 and value['CISuccess']is True and value['CurrentTrust']is False
                and value['Ownership']=='unbound'and value['EffectHistory']=='unknown'and value['EnvelopeDigest']==c['envelopeDigest']
                and value['Identity']['attemptID']==expected['Pod']['Work']['AttemptID'],'valid offline semantics/identity/exit')
        else:require(p['exitCode']==1 and not p['stdout']and bool(p['stderr']),'invalid offline outcome promoted to success')
    require(r['processes'][0]['process']['stdout']==r['processes'][1]['process']['stdout'],'offline replay changed after shutdown')
    calls=r['currentProcesses'];require(len(calls)==15 and sum(c['process']['exitCode']==0 for c in calls)==5,'current process inventory')
    expected_calls=[('current-positive',0),('current-foreign-CI',1),('current-config-cannot-set-AsOf',1),('no-floor-no-offline-fallback',1),('lost-independent-floor-COMMIT',1),('uncertain-cache-cannot-verify-again',1),('writer-cannot-recover',1),('explicit-read-only-recovery',0),('verify-after-confirmed-recovery',0),('adopt-v2-outcome-deny',0),('known-deny-refuses-current-success',1),('restored-old-cache-cannot-clear-deny',1),('restore-signed-deny-from-independent-floor',0),('recovered-deny-remains-deny',1),('fresh-head-revoked-no-current-success',1)]
    require([(c['name'],c['process']['exitCode'])for c in calls]==expected_calls,'current exact refusal/recovery inventory')
    for c in calls:
        p=c['process']
        if p['exitCode']==1:require(not p['stdout']and p['stderr'],'failed current process emitted partial result')
        else:
            value=json.loads(p['stdout'])
            if c['action']=='verify':require(value['Outcome']['CISuccess']is True and value['Outcome']['CurrentTrust']is True and value['Outcome']['Ownership']=='unbound'
                and value['Outcome']['Identity']['attemptID']==expected['Pod']['Work']['AttemptID'],'current request/success semantics')
        require(len([s for s in p['argv']if s.startswith('type=bind,')])==6 and'--pull=never'in p['argv'],'current explicit capability mounts')
    states=r['currentStates'];require([(s['label'],s['remote']['sequence'],s['local']['Sequence'])for s in states]==[('positive-confirmed',2,2),('lost-floor-COMMIT',2,1),('recovered-exact-floor',2,2),('deny-persisted',2,2),('deny-recovered',2,2)],'actual remote-ahead/rollback/recovery states')
    for s in states:
        body=decoded(s['remote']['body']);require(digest(body)==s['remote']['digest'],'remote exact-body digest')
        if s['label']!='lost-floor-COMMIT':require(json.loads(body)==s['local'],'confirmed local/remote body mismatch')
    deny=(HERE/'live-01/consumer/outcome-deny-state.json').read_bytes()
    require(decoded(states[-1]['local']['OutcomeEnvelope'])==deny and json.loads(decoded(json.loads(deny)['payload']))['status']=='revoked','recovery cleared signed deny')
    transcript=r['authorityTranscript']
    require(sum(e.get('sqlstate')=='42501'for e in transcript)>=4,'actual raw/owner privilege denials omitted')
    info=r['versions'];require(info['go']=='go version go1.27.3 linux/amd64'and info['postgres'].startswith('PostgreSQL 18.6 ')
        and info['kms']['version'].startswith('OpenBao v2.7.2 ')and'ID="rhel"'in info['kms']['os']and info['kms']['keyMetadata']['exportable']is False,'cached actual tool/provider tuple')
    stand=read('live-01/kind-report.json');require(stand['cleaned']is True and stand['scopeRemovalRED']['detected']is True,'kind scope counterexample/cleanup')
    return r


def failed_controls():
    r=read('mutations-01/report.json')
    require(r['passed']is False and r['cleanup']is False and r['sourcesUnchanged']is True and r['diagnostic']=='nonsemantic RED: current-floor'
        and [p['name']for p in r['phases']]==['green']+[p for n in list(CONTROLS)[:4]for p in ('red-'+n,'restored-'+n)]+['red-current-floor'],'survived first floor mutant relabeled')
    for phase in r['phases']:
        name=phase['name'];events_=events('mutations-01/'+name+'.jsonl')
        if name.startswith('red-')and name!='red-current-floor':
            test,diagnostic=CONTROLS[name[4:]];require(phase['exit']==1 and phase['detected']is True and phase['test']==test and diagnostic in ''.join(e.get('Output','')for e in events_)
                and any(e.get('Action')=='fail'and e.get('Test')==test for e in events_),'first named RED not semantic')
        else:require(phase['exit']==0,'first green/surviving mutant exit');green('mutations-01/'+name+'.jsonl',2,299)if name!='red-current-floor'else green('mutations-01/'+name+'.jsonl')
    require(any(e.get('Action')=='pass'and e.get('Test')=='TestPodConsumerCurrentPersistenceAndTimeRefusals/restored-below-floor'for e in events('mutations-01/red-current-floor.jsonl')),'original survived scenario omitted')
    for directory,diagnostic in [('unit-red-01','imported and not used'),('unit-red-02','v2 exact decode')]:
        rows=events(directory+'/race.jsonl');require(read(directory+'/command.json')['exit']==1 and diagnostic in ''.join(e.get('Output','')for e in rows),'initial development failure relabeled')


def source_version(directory,refs,bindings):
    for name,value in read(directory+'/report.json')['sourceDigests'].items():
        rel=name.split('/diplom-magistr-main/',1)[-1];target=bindings['preparedInputsSha256']if rel.startswith('tmp/')else bindings['sha256']
        require((refs[rel]['sha256']if rel in refs else target[rel])==value,'recorded source version differs: '+directory+'/'+rel)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repo',type=Path);args=parser.parse_args();inventory()
    first=gate('current-gate-01',2653);final=gate('current-gate-02',2654)
    for directory,pkgs,tests in [('unit-01',1,1),('unit-02',5,711),('unit-03',1,77)]:require(read(directory+'/command.json')['exit']==0,'unit exit');green(directory+'/race.jsonl',pkgs,tests)
    mutations('mutations-02',CONTROLS,300,2);failed_controls();live()
    cli=read('cli-controls-01/report.json');mandatory(cli,'cli-controls-01')
    require([p['name']for p in cli['phases']]==['green-offline','red-offline','restored-offline','green-current','red-current','restored-current'],'CLI control phase inventory')
    for phase in cli['phases']:
        red=phase['name'].startswith('red-');require(phase['buildExit']==0 and phase['exit']==(0 if red else 1)and not phase['stdout']and bool(phase['stderr']),'CLI control result')
        if red:require(phase['detected']is True and phase['diagnostic'].endswith('input-promoted-to-CI-success'),'CLI named detection')
    for baseline,red,restored in [cli['phases'][:3],cli['phases'][3:]]:
        require(baseline['binaryDigest']==restored['binaryDigest']and baseline['binaryDigest']!=red['binaryDigest'],'CLI binary was not restored')
    for name,value in cli['publicInputs'].items():require(digest((HERE/'live-01/consumer'/name).read_bytes())==value,'CLI public input changed')
    math=read('openssl-verification.json');require(math['passed']is True and math['cleanup']is True
        and len(math['outer'])==50 and sum(e['exit']==0 for e in math['outer'])==49 and len(math['inner'])==6 and sum(e['exit']==0 for e in math['inner'])==4
        and len(math['roots'])==14 and all(e['exit']==0 for e in math['roots']),'separate actual saved-byte math')
    for row in math['outer']+math['inner']+math['roots']:require((row['exit']==0)is row['expectedValid'],'math expected signature validity')
    controls=read('verifier-controls-01.json')
    require(controls['passed']is True and controls['cleanup']is True
        and [x['name']for x in controls['phases']]==['green','red-go-fail','restored-go-fail','red-cleanup','restored-cleanup','red-source','restored-source']
        and all(x['exit']==int(x['name'].startswith('red-'))and not x['stderr']for x in controls['phases']),'packet checker controls')
    for phase in controls['phases']:
        if phase['name'].startswith('red-'):
            diagnostic={'red-go-fail':'explicit FAIL','red-cleanup':'live-01 mandatory condition','red-source':'current-gate source binding'}[phase['name']]
            require(diagnostic in phase['stdout'],'wrong packet checker RED')
        else:require(phase['stdout'].startswith('PASS:'),'missing packet checker GREEN')
    cleanup=read('cleanup-observation.json');require(cleanup['passed']is True and cleanup['privateRuntimeMode']=='0700'and not cleanup['remainingPrivateRuntimeDirectories']
        and all(c['exit']==0 and not c['stdout'].strip()for c in cleanup['commands']),'cleanup mandatory condition')
    binding=read('source-bindings.json');require(binding['codeCommit']==CODE and binding['initialCodeCommit']==INITIAL and binding['baseCommit'].startswith('0003299c')
        and len(binding['changedPaths'])==18 and len(binding['sha256'])==696 and len(binding['preparedInputsSha256'])==3,'source/code inventory')
    require(all(binding['sha256'][name]=='sha256:'+value for name,value in final['sources_before'].items()),'current-gate source binding')
    refs=read('before-controls-02-source-bindings.json')
    require(all(digest((HERE/ref['snapshot']).read_bytes())==ref['sha256']for ref in refs.values()),'initial snapshot bytes')
    require(all((refs[name]['sha256']if name in refs else binding['sha256'][name])=='sha256:'+value for name,value in first['sources_before'].items()),'initial gate source version')
    for d,mapping in [('live-01',refs),('mutations-01',refs),('mutations-02',{}),('cli-controls-01',{})]:source_version(d,mapping,binding)
    if args.repo:
        for name,value in binding['sha256'].items():
            path=Path(name);require(not path.is_absolute()and'..'not in path.parts,'invalid source path');require(digest((args.repo/path).read_bytes())==value,'current source differs: '+name)
    print('PASS: independent v2 offline/current consumer; publisher OPEN; historical gate BLOCKED');return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,OSError,TypeError,IndexError,StopIteration)as error:print('FAIL:',error);raise SystemExit(1)
