#!/usr/bin/env python3
"""Verify saved author evidence consistency, exact inputs and explicit failures.

No log authenticity, independent audit, production custody or globally current
revocation knowledge is granted. The historical gate remains visibly rejected.
"""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
HERE=Path(__file__).resolve().parent
CODE='34c1aab7e358b246e0fee968264529e506a82384'
BASE='028a36de9b1c2811f573dec793df811231845e75'
spec=importlib.util.spec_from_file_location('pod_state_evidence_policy',HERE/'evidence_policy.py');policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
CONTROLS={
 'v2-delegation-profile':('TestPodPublisherDelegationProfiles/v1-version','v2 publisher accepted invalid rooted delegation:'),
 'v2-source-kind':('TestPodPublisherSourceAndFailureBoundaries/legacy-source','v2 publication crossed failed boundary:'),
 'actual-root-signature':('TestPodPublisherSourceAndFailureBoundaries/signed-wrong-root','v2 publication crossed failed boundary:'),
 'v2-expiry':('TestPodPublisherSourceAndFailureBoundaries/expired','v2 publication crossed failed boundary:'),
 'v2-exact-scope':('TestPodPublisherDelegationProfiles/foreign-store','v2 publisher accepted invalid rooted delegation:')}
def require(ok,message):
 if not ok:raise ValueError(message)
def read(name):return json.loads((HERE/name).read_text())
def digest(data):return 'sha256:'+hashlib.sha256(data).hexdigest()
def decoded(v):return base64.b64decode(v.replace('\n',''),validate=True)
def canonical(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
def mandatory(r,name):require(all(r.get(k)is True for k in ['passed','cleanup','sourcesUnchanged']),name+' mandatory condition')
def inventory():
 expected={}
 for line in (HERE/'MANIFEST.sha256').read_text().splitlines():
  value,name=line.split('  ',1);p=Path(name);require(not p.is_absolute()and'..'not in p.parts and name not in expected,'unsafe manifest path');expected[name]=value
 files=list(HERE.rglob('*'));require(not any(p.is_symlink()for p in files),'packet symlink');actual={str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in files if p.is_file()and p!=HERE/'MANIFEST.sha256'};require(actual==expected,'manifest file set/hash mismatch')
def green(name,packages=None,tests=None):
 r=policy.validate_go(HERE/name,0)
 if packages is not None:require(r['packages']==packages and r['test_pass']==tests,'green completion inventory: '+name)
 return r
def gates():
 for directory in ['current-gate-01','current-gate-02']:
  r=read(directory+'/checks.json');require(r['accepted']is False and r['sources_unchanged']is True and r['sources_before']==r['sources_after'],'current gate/source status')
  require(len(r['checks'])==13 and [x['name']for x in r['checks']if not x['accepted']]==['historical-protocol']and all(x['exit_code']==(0 if x['accepted']else 1)and not x['source_changes']for x in r['checks']),'wrong current/historical gate result')
  require('45512a800a3db5471acf5e532b513176fa11b4a1'in(HERE/directory/'historical-protocol.stderr.txt').read_text(),'wrong historical blocker');green(directory+'/race.stdout.txt',None,None)
  rows=policy.go_events(HERE/directory/'race.stdout.txt');require(sum(e['Action']=='pass'and not e.get('Test')for e in rows)==48 and sum(e['Action']=='pass'and bool(e.get('Test'))for e in rows)==2679,'root race PASS inventory')
  require([e['Test']for e in rows if e['Action']=='skip'and e.get('Test')]==['TestGroovyRuntimePreservesShellCommand'],'unexpected Go skip')
  require(read('gate-invocation-'+directory[-2:]+'.json')['exit']==1,'historical gate exit hidden')
 green('unit-01.jsonl',4,717)
def mutations():
 r=read('mutations-01/report.json');mandatory(r,'mutations-01');require([p['name']for p in r['phases']]==['green']+[x for n in CONTROLS for x in ('red-'+n,'restored-'+n)],'mutation phase order')
 for phase in r['phases']:
  name=phase['name'];path=HERE/'mutations-01'/(name+'.jsonl')
  if name.startswith('red-'):
   test,diagnostic=CONTROLS[name[4:]]
   snapshot=HERE/'mutations-01'/(name[4:]+'.go.snapshot')
   actual=decoded(snapshot.with_name(snapshot.name+'.base64').read_text())if name=='red-v2-exact-scope'else snapshot.read_bytes()
   require(digest(actual)==phase['mutantDigest'],'exact mutant snapshot bytes')
   require(phase['detected']is True and phase['exit']==1 and phase['test']==test and phase['diagnostic']==diagnostic,'missing named RED');policy.validate_go(path,1,failed_test=test,diagnostic=diagnostic)
  else:require(phase['exit']==0,'green/restored exit');policy.validate_go(path,0)
 r=read('cli-controls-01/report.json');mandatory(r,'cli-controls-01');require([p['name']for p in r['phases']]==[x+'-'+c for c in ['publish','fetch']for x in ['green','red','restored']],'CLI controls order')
 for phase in r['phases']:
  red=phase['name'].startswith('red-');require(phase['buildExit']==0 and phase['exit']==(0 if red else 1)and not phase['stdout']and bool(phase['stderr']),'CLI error exit hidden')
  if red:require(phase['detected']is True and phase['diagnostic'].endswith('-failed-config-promoted-to-admin-success'),'CLI named oracle')
 for seq in [r['phases'][:3],r['phases'][3:]]:require(seq[0]['binaryDigest']==seq[2]['binaryDigest']!=seq[1]['binaryDigest'],'CLI bytes not restored')
def live():
 r=read('live-03/report.json');mandatory(r,'live-03');require(len(r['checks'])==len(set(r['checks']))==16,'live check inventory')
 require(len(r['publications'])==22 and sum(p['process']['exitCode']==0 for p in r['publications'])==13 and len(r['fetches'])==21 and sum(p['process']['exitCode']==0 for p in r['fetches'])==9,'publisher/fetch process inventory')
 require(len(r['sourceEvents'])==11 and len(r['races'])==2 and len(r['faults'])==4,'event/race/fault inventory')
 for p in r['publications']+r['fetches']:
  process=p['process'];require('--pull=never'in process['argv'],'uncached runtime pull allowed')
  if process['exitCode']==1:require(not process['stdout']and bool(process['stderr']),'failed operation emitted partial receipt')
  else:
   require(process['exitCode']==0,'unexpected operation exit');value=json.loads(process['stdout'])
   if 'State'in value:
    state=value['State'];require(state['version']=='aprime-offline-trust-state/v1'and state['status']in ['revoked','suspected']and value['Source']['ActorOID']>0,'deny/state/provenance semantics')
    require(value['Source']['Kind']==('pod_outcome_authority'if p['group']=='Outcome'else'witness_key'),'legacy source reinterpreted')
    frame=json.loads(decoded(value['Envelope']));require(frame['payloadType']=='application/vnd.aprime.offline-trust-state.v1+json'and decoded(frame['payload'])==canonical(state)and digest(decoded(value['Envelope']))==value['Anchor']['EnvelopeDigest'],'exact signed state binding')
   else:require(value[p['group']]['Status']in ['revoked','suspected']and value['Floor']['Sequence']>=2,'fetch success did not retain deny')
 for e in r['sourceEvents']:
  v=e['event'];require(v['actor']==('pod_outcome_security'if e['group']=='Outcome'else'pod_witness_security')and int(v['actor_oid'])>0,'caller selected source actor')
 for call in r['fetches']:
  mounts=[x for x in call['process']['argv']if x.startswith('type=bind,')];require(len(mounts)==6 and not any('dst=/publisher'in x or'dst=/head-client'in x or'dst=/client,'in x for x in mounts),'fetch credential/mount separation')
 require([(x['kind'],x.get('nth'))for x in r['faults']]==[('floor-CAS-COMMIT-loss-after-HTTPS',None)]+[('publisher-COMMIT-loss',i)for i in [1,2,3]]and all(x['observedBackendCommit']is True and x['process']['exitCode']==1 and not x['process']['stdout']for x in r['faults']),'actual lost COMMIT results')
 loss=r['faults'][0];require(loss['after']['sequence']==loss['before']['sequence']+1,'floor COMMIT loss did not persist remotely')
 require([(x['name'],x['process']['exitCode'])for x in r['currentProcesses']]==[('initial-current-v2-positive',0),('Outcome-known-deny-no-CI',1),('Witness-known-deny-no-CI',1),('uncertain-explicit-recovery',0),('Outcome-known-deny-no-CI',1),('Outcome-explicit-recovery',0),('Outcome-known-deny-no-CI',1),('Witness-known-deny-no-CI',1)],'current verifier/recovery result inventory')
 first=r['currentProcesses'][0];value=json.loads(first['process']['stdout']);require(value['Outcome']['CISuccess']is True and value['Outcome']['CurrentTrust']is True and value['Outcome']['Ownership']=='unbound','initial current v2 semantics')
 for c in r['currentProcesses']:
  if c['process']['exitCode']==1:require(not c['process']['stdout']and c['process']['stderr'],'failed current result leaked')
 states=r['currentStates'];require([(x['label'],x['remote']['sequence'],x['local']['Sequence'])for x in states]==[('initial-positive',2,2),('Outcome-real-source-deny',3,3),('Witness-real-source-deny',2,2),('uncertain-recovered',3,3),('Outcome-recovered',3,3)],'local/remote recovery inventory')
 for state in states:require(json.loads(decoded(state['remote']['body']))==state['local']and digest(decoded(state['remote']['body']))==state['remote']['digest'],'remote/local exact bytes diverge')
 require(json.loads(decoded(json.loads(decoded(states[-1]['local']['OutcomeEnvelope']))['payload']))['status']=='revoked','recovery cleared signed outcome deny')
 require(len(r['controls'])==3 and r['controls'][0]['name']=='029-READ-COMMITTED'and r['controls'][0]['detected']is True and r['controls'][0]['sqlstate']=='00000'and r['controls'][0]['diagnostic']=='pod-publisher-non-RC-context-accepted','SQL semantic RC removal')
 require([x['name']for x in r['controls'][1:]]==['source-foreign-target','source-foreign-root']and all(x['actualSecurityOperator']is True and x['streamBlocked']is True for x in r['controls'][1:]),'source changes not blocked')
 require(len(r['offlineProcesses'])==2 and all(x['process']['exitCode']==0 for x in r['offlineProcesses'])and r['offlineProcesses'][0]['process']['stdout']==r['offlineProcesses'][1]['process']['stdout'],'offline same-AsOf replay after shutdown')
 for x in r['offlineProcesses']:
  p=x['process'];require(p['argv'][p['argv'].index('--network')+1]=='none','offline process got network');v=json.loads(p['stdout']);require(v['CISuccess']is True and v['CurrentTrust']is False and v['Ownership']=='unbound','historical offline semantics')
 require(len(r['apiAudit'])==8 and len(r['runtimeCreates'])==1 and len(r['podProofs'])==1,'real Kube contacts');create=r['runtimeCreates'][0];require(create['verb']=='create'and create['responseStatus']['code']==201 and create['user']['username']=='aprime-v2-executor','actual scoped Create')
 require(all(e['responseStatus']['code']==200 and e['user']['username']=='aprime-pod-observer'for e in r['apiAudit']),'independent Witness read identities')
 require(r['inputs']['producerAccounting']==dict(rounds=1,markers=1,possibleContacts=2,accepted=1,events=1,holds=1,bindings=0,legacyAttestations=0)and len(r['kmsCalls'])==2 and [c['method']for c in r['kmsCalls']]==['GET','POST']and r['kmsCalls'][1]['providerSigned']is True,'producer KMS/accounting changed')
 frame=json.loads(decoded(r['inputs']['producerResult']['Envelope']));require(decoded(frame['payload'])==decoded(r['inputs']['producerFrozen']['Payload']),'frozen pre-KMS bytes changed')
 require(len(r['feedProcesses'])==2 and all(p['exitCode']==0 and not p['stdout']for p in r['feedProcesses']),'feed cleanup failed')
 require(read('live-03/kind-report.json')['cleaned']is True,'kind not cleaned');return r

def failed_drafts():
 a,b=read('live-01/report.json'),read('live-02/report.json');require(a['passed']is False and a['cleanup']is True and a['sourcesUnchanged']is True and a['errorType']=='SetupFailure'and'already exists'in a['diagnostic'],'setup draft relabeled')
 require(b['passed']is False and b['cleanup']is True and b['sourcesUnchanged']is True and b['errorType']=='AssertionError'and len(b['checks'])==2 and len(b['publications'])==3,'OID draft relabeled')
 p=json.loads(b['publications'][-1]['process']['stdout']);require(p['Source']['ActorOID']==int(b['sourceEvents'][0]['event']['actor_oid']),'OID draft was not a string/number oracle mismatch')

def bindings(repo=None):
 r=read('source-bindings.json');require(r['baseCommit']==BASE and r['codeCommit']==CODE and len(r['changedPaths'])==15,'source/code inventory')
 def check_source(directory,snapshot=None):
  source=read(directory+'/report.json')['sourceDigests']
  for name,value in source.items():
   rel=name.split('/diplom-magistr-main/',1)[-1];rel=r['aliases'].get(rel,rel);want=r['sha256'].get(rel,r['preparedInputsSha256'].get(rel))
   if rel=='conformance/podtruststate/check.py'and snapshot:want=digest((HERE/snapshot).read_bytes())
   require(value==want,'recorded source version: '+directory+'/'+rel)
 for d,s in [('live-01','live-01-check.py.snapshot'),('live-02','live-02-check.py.snapshot'),('live-03',None),('mutations-01',None),('cli-controls-01',None)]:check_source(d,s)
 for directory,snapshot in [('current-gate-01','live-02-check.py.snapshot'),('current-gate-02',None)]:
  for name,value in read(directory+'/checks.json')['sources_before'].items():
   want=digest((HERE/snapshot).read_bytes())if snapshot and name=='conformance/podtruststate/check.py'else r['sha256'].get(name)
   require(want=='sha256:'+value,'current-gate source binding: '+name)
 require(digest((HERE/'evidence_policy.py').read_bytes())==r['sha256']['scripts/evidence_policy.py'],'Go log checker not exact current source')
 if repo:
  environment={k:v for k,v in os.environ.items()if not k.startswith('GIT_')}
  for name,value in r['sha256'].items():
   path=Path(name);require(not path.is_absolute()and'..'not in path.parts,'unsafe source path');actual=subprocess.check_output(['git','-C',str(repo),'show',CODE+':'+name],env=environment,stderr=subprocess.PIPE);require(digest(actual)==value and digest((repo/path).read_bytes())==value,'current/Git source differs: '+name)

def check_core(repo=None):
 inventory();gates();mutations();live();failed_drafts();bindings(repo)
 math=read('openssl-verification.json');require(math['passed']is True and math['cleanup']is True and len(math['checks'])==19 and sum(x['expectedValid']is False for x in math['checks'])==2 and all((x['exit']==0)is x['expectedValid']for x in math['checks']),'separate saved-byte math')
 refactor=read('consumer-refactor-check.json');require(refactor['passed']is True and refactor['oldCommit']==BASE and refactor['originalEnrollmentStatementsPreserved']is True and refactor['originalScenarioSequencePreserved']is True,'old consumer scenarios changed')
 cleanup=read('cleanup-observation.json');require(cleanup['passed']is True and cleanup['privateRuntimeMode']=='0700'and not cleanup['remainingPrivateRuntimeDirectories']and all(x['exit']==0 and not x['stdout'].strip()for x in cleanup['commands']),'cleanup mandatory condition')

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repo',type=Path);args=parser.parse_args();check_core(args.repo)
 c=read('verifier-controls-01.json');require(c['passed']is True and c['cleanup']is True and [x['name']for x in c['phases']]==['green','red-go-fail','restored-go-fail','red-cleanup','restored-cleanup','red-source','restored-source']and all(x['exit']==int(x['name'].startswith('red-'))for x in c['phases']),'packet checker control inventory')
 for x in c['phases']:
  require(not x['stderr'],'checker control raised unexpected exception')
  if x['name'].startswith('red-'):require(x['diagnostic']in x['stdout'],'wrong packet RED diagnostic')
  else:require(x['stdout'].startswith('PASS:'),'missing packet GREEN')
 print('PASS: v2 actual source publication/fenced delivery; historical gate BLOCKED');return 0
if __name__=='__main__':
 try:raise SystemExit(main())
 except (ValueError,KeyError,OSError,TypeError,IndexError,subprocess.SubprocessError)as error:print('FAIL:',error);raise SystemExit(1)
