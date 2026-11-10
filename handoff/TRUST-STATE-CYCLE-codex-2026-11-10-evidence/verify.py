#!/usr/bin/env python3
"""Saved author evidence consistency, not independent audit or log authenticity."""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
HERE=Path(__file__).resolve().parent
CODE='9e0247af68df25bac4a610b840a4d9f8121cc045'
BASE='3c836180'
spec=importlib.util.spec_from_file_location('cycle_evidence_policy',HERE/'evidence_policy.py');policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
CONTROLS={
 'no-adoption-retry':('TestCycleNeverRetriesAdoption/commit-uncertain','adoption retried or partial receipt escaped'),
 'attempt-limit':('TestCycleBoundedExhaustion','cycle exceeded explicit attempt limit'),
 'publisher-signed-expiry':('TestCyclePublisherConfirmationExpiry','expired signed publication escaped after diagnostics'),
 'diagnostic-completion-time':('TestCycleLateDiagnosticsCompletion','late cycle completion released an administrative receipt'),
 'adoption-attempt-time':('TestCycleNeverRetriesAdoption/late-adopt','adoption retried or partial receipt escaped')}
def require(ok,message):
 if not ok:raise ValueError(message)
def read(name):return json.loads((HERE/name).read_text())
def digest(b):return 'sha256:'+hashlib.sha256(b).hexdigest()
def decoded(v):return base64.b64decode(v.replace('\n',''),validate=True)
def inventory():
 expected={}
 for line in (HERE/'MANIFEST.sha256').read_text().splitlines():
  value,name=line.split('  ',1);p=Path(name);require(not p.is_absolute()and'..'not in p.parts and name not in expected,'unsafe manifest path');expected[name]=value
 files=list(HERE.rglob('*'));require(not any(p.is_symlink()for p in files),'packet symlink');actual={str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in files if p.is_file()and p!=HERE/'MANIFEST.sha256'};require(actual==expected,'manifest file set/hash mismatch')
def mandatory(r,name):require(all(r.get(k)is True for k in ['passed','cleanup','sourcesUnchanged']),name+' mandatory condition')
def stage_count(r,name):return sum(e['Stage']==name for e in r['events'])
def gates():
 for directory in ['current-gate-01','current-gate-02']:
  r=read(directory+'/checks.json');require(r['accepted']is False and r['sources_unchanged']is True and r['sources_before']==r['sources_after'],'gate source drift')
  require(len(r['checks'])==13 and [x['name']for x in r['checks']if not x['accepted']]==['historical-protocol']and all(x['exit_code']==(0 if x['accepted']else 1)and not x['source_changes']for x in r['checks']),'current/historical gate result')
  require('45512a800a3db5471acf5e532b513176fa11b4a1'in(HERE/directory/'historical-protocol.stderr.txt').read_text(),'wrong historical blocker');policy.validate_go(HERE/directory/'race.stdout.txt',0);rows=policy.go_events(HERE/directory/'race.stdout.txt');require(sum(e['Action']=='pass'and not e.get('Test')for e in rows)==49 and sum(e['Action']=='pass'and bool(e.get('Test'))for e in rows)==2734,'root race inventory')
  require([e['Test']for e in rows if e['Action']=='skip'and e.get('Test')]==['TestGroovyRuntimePreservesShellCommand'],'unexpected skip');require(read('gate-invocation-'+directory[-2:]+'.json')['exit']==1,'historical gate exit hidden')
 r=policy.validate_go(HERE/'unit-01/race.jsonl',read('unit-01/command.json')['exit']);require(r['packages']==3 and r['test_pass']==141,'targeted race inventory')
def mutations():
 r=read('mutations-01/report.json');mandatory(r,'mutations-01');require([p['name']for p in r['phases']]==['green']+[x for n in CONTROLS for x in ['red-'+n,'restored-'+n]],'mutation phase order')
 for phase in r['phases']:
  name=phase['name'];path=HERE/'mutations-01'/(name+'.jsonl')
  if name.startswith('red-'):
   test,diagnostic=CONTROLS[name[4:]];require(phase['detected']is True and phase['exit']==1 and phase['test']==test and phase['diagnostic']==diagnostic and digest((HERE/'mutations-01'/(name[4:]+'.go.snapshot')).read_bytes())==phase['mutantDigest'],'named mutation/snapshot');policy.validate_go(path,1,failed_test=test,diagnostic=diagnostic)
  else:policy.validate_go(path,phase['exit'])
 r=read('cli-controls-01/report.json');mandatory(r,'cli-controls-01');require([p['name']for p in r['phases']]==[s+'-'+c for c in ['publish-until','follow']for s in ['green','red','restored']],'CLI phase order')
 for p in r['phases']:
  red=p['name'].startswith('red-');require(p['buildExit']==0 and p['exit']==(0 if red else 1)and not p['stdout']and p['stderr'],'CLI result')
  if red:require(p['detected']is True and p['diagnostic'].endswith('failed-config-promoted-to-admin-success'),'CLI semantic oracle')
 for seq in [r['phases'][:3],r['phases'][3:]]:require(seq[0]['binaryDigest']==seq[2]['binaryDigest']!=seq[1]['binaryDigest'],'CLI binary not restored')
def live():
 r=read('live-05/report.json');mandatory(r,'live-05');require(len(r['checks'])==len(set(r['checks']))==10 and len(r['cycles'])==12,'live worker inventory')
 expected=[('active-baseline-terminal',1),('publisher-waits-for-SecurityOperator',0),('follow-feed-recovery',0),('pending-source-exhaustion',1),('cancel-pending-publisher',1),('publisher-lost-freeze-COMMIT',0),('follow-lost-floor-COMMIT',1),('follow-without-recovery-refused',1),('follow-after-explicit-read-only-recovery',0),('expired-publisher-cannot-renew',1),('expired-unseen-terminal',1),('expired-known-exact-replay',0)]
 require([(x['name'],x['process']['exitCode'])for x in r['cycles']]==expected,'worker result order');calls={c['name']:c for c in r['cycles']}
 for c in r['cycles']:
  p=c['process'];require('--pull=never'in p['argv'],'worker uncached pull');events=[json.loads(line)for line in p['stderr'].splitlines()if line.startswith('{')];require(events==c['events']and events[0]['Stage']=='started','event journal differs')
  if p['exitCode']==1:require(not p['stdout']and p['stderr'],'failed cycle released stdout')
  else:
   value=json.loads(p['stdout']);require(value==c['result']and 'CISuccess'not in value,'admin result promoted to CI')
   field='Attempts'if c['kind']=='publisher'else'TransferAttempts';failures='RejectedAttempts'if c['kind']=='publisher'else'RejectedTransfers';require(value[failures]==value[field]-1 and value[field]<=c['config']['Policy']['MaxAttempts'],'retry accounting')
  if c['kind']=='follower':
   require(stage_count(c,'adoption-started')<=1,'adoption retried within invocation');mounts=[s for s in p['argv']if s.startswith('type=bind,')];require(len(mounts)==6 and not any('dst=/publisher'in m or'dst=/head-client'in m for m in mounts),'follower credential mounts')
 pub=calls['publisher-waits-for-SecurityOperator'];require(pub['result']['Attempts']==2 and stage_count(pub,'publication-rejected')==1,'pending event not observed')
 transfer=calls['follow-feed-recovery'];require(transfer['result']['TransferAttempts']==2 and stage_count(transfer,'adoption-started')==1,'feed retry/adoption cardinality')
 for name,count in [('pending-source-exhaustion',3),('cancel-pending-publisher',1),('expired-publisher-cannot-renew',2)]:require(stage_count(calls[name],'publication-started')==count,'publisher bounded failure count')
 require(calls['pending-source-exhaustion']['events'][-1]['Stage']=='attempts-exhausted'and calls['cancel-pending-publisher']['events'][-1]['Stage']=='wait-failed','exhaustion/cancel terminal stage')
 loss=calls['follow-lost-floor-COMMIT'];require(stage_count(loss,'fetch-started')==stage_count(loss,'adoption-started')==1 and stage_count(loss,'waiting')==0 and loss['events'][-1]['Stage']=='adoption-rejected-or-uncertain','uncertain adoption retried')
 require(len(r['faults'])==2 and all(x['observedBackendCommit']is True for x in r['faults']),'real COMMIT observations')
 first=r['faults'][0];require(first['connections']>=2 and first['frozen']['Payload']and not first['frozen']['Envelope']and first['result']['PayloadDigest']==first['frozen']['PayloadDigest'],'publisher exact freeze recovery')
 frame=json.loads(decoded(first['result']['Envelope']));require(decoded(frame['payload'])==decoded(first['frozen']['Payload']),'publisher changed committed bytes')
 require(r['faults'][1]['connections']==1,'follower reopened after uncertainty')
 require([(x['label'],x['remote']['sequence'],x['local']['Sequence'])for x in r['states']]==[('before-active-refusal',2,2),('after-active-refusal',2,2),('before-feed-recovery',2,2),('during-transfer-retry',2,2),('after-feed-recovery',3,3),('before-floor-loss',1,1),('after-floor-loss',2,1),('still-remote-ahead',2,1),('after-explicit-recovery-and-follow',3,3),('before-expired-first-adoption',1,1),('after-expired-first-adoption',1,1)],'floor/adoption state inventory')
 for state in r['states']:
  require(digest(decoded(state['remote']['body']))==state['remote']['digest'],'remote exact digest')
  if state['label']not in ['after-floor-loss','still-remote-ahead']:require(json.loads(decoded(state['remote']['body']))==state['local'],'confirmed remote/local mismatch')
 require(calls['expired-known-exact-replay']['result']['Receipt']['Witness']['EnvelopeDigest']==calls['follow-after-explicit-read-only-recovery']['result']['Receipt']['Witness']['EnvelopeDigest'],'known replay changed signed deny')
 require(r['inputs']['producerAccounting']==dict(rounds=1,markers=1,possibleContacts=2,accepted=1,events=1,holds=1,bindings=0,legacyAttestations=0)and len(r['kmsCalls'])==2 and [x['method']for x in r['kmsCalls']]==['GET','POST'],'worker changed producer/KMS accounting')
 require(len(r['runtimeCreates'])==1 and r['runtimeCreates'][0]['responseStatus']['code']==201 and len(r['apiAudit'])==8 and all(e['responseStatus']['code']==200 and e['user']['username']=='aprime-pod-observer'for e in r['apiAudit']),'real scoped Kube contacts')
 require(read('live-05/kind-report.json')['cleaned']is True and 'tmpfs'in r['storageProfile']['primary']and'tmpfs'in r['storageProfile']['floor']and'no power-loss'in r['storageProfile']['qualification'],'storage/cleanup scope')
 for i in range(1,5):
  d=read(f'live-{i:02}/report.json');require(d['passed']is False and d['cleanup']is True and d['sourcesUnchanged']is True and not d['checks'],'failed setup draft promoted')
  require(('Could not find the file'in d['diagnostic'])if i==3 else('No space left on device'in d['diagnostic']),'wrong retained setup failure')
def bindings(repo=None):
 r=read('source-bindings.json');require(r['baseCommit'].startswith(BASE)and r['codeCommit']==CODE and len(r['changedPaths'])==12,'code/source inventory')
 versions={'live-01':('before-shared-cache-check.py.snapshot','before-tmpfs-README.md.snapshot'),'live-02':('before-tmpfs-check.py.snapshot','before-tmpfs-README.md.snapshot'),'live-03':('before-tmpfs-hba-check.py.snapshot','before-floor-tmpfs-README.md.snapshot'),'live-04':('before-floor-tmpfs-check.py.snapshot','before-floor-tmpfs-README.md.snapshot'),'live-05':('live-05-check.py.snapshot',None)}
 def source(name,value,version=None):
  rel=name.split('/diplom-magistr-main/',1)[-1];want=r['sha256'].get(rel,r['preparedInputsSha256'].get(rel))
  if version:
   index={'conformance/truststatecycle/check.py':0,'conformance/truststatecycle/README.md':1}.get(rel)
   if index is not None and version[index]:want=digest((HERE/version[index]).read_bytes())
  require(want==value,'recorded source binding: '+rel)
 for directory in [*versions,'mutations-01','cli-controls-01']:
  for name,value in read(directory+'/report.json')['sourceDigests'].items():source(name,value,versions.get(directory))
 for directory,version in [('current-gate-01',versions['live-01']),('current-gate-02',None)]:
  for name,value in read(directory+'/checks.json')['sources_before'].items():source(name,'sha256:'+value,version)
 require(digest((HERE/'evidence_policy.py').read_bytes())==r['sha256']['scripts/evidence_policy.py'],'Go evidence policy source')
 if repo:
  env={k:v for k,v in os.environ.items()if not k.startswith('GIT_')}
  for name,value in r['sha256'].items():
   p=Path(name);require(not p.is_absolute()and'..'not in p.parts,'unsafe source path');b=subprocess.check_output(['git','-C',str(repo),'show',CODE+':'+name],env=env,stderr=subprocess.PIPE);require(digest(b)==value and digest((repo/p).read_bytes())==value,'current/Git source differs: '+name)
def check_core(repo=None):
 inventory();gates();mutations();live();bindings(repo);math=read('openssl-verification.json');require(math['passed']is True and math['cleanup']is True and len(math['checks'])==11 and sum(not x['expectedValid']for x in math['checks'])==2 and all((x['exit']==0)is x['expectedValid']for x in math['checks']),'saved signature math')
 cleanup=read('cleanup-observation.json');require(cleanup['passed']is True and cleanup['privateRuntimeMode']=='0700'and not cleanup['remainingPrivateRuntimeDirectories']and cleanup['privateTmpRemoved']is True and all(c['exit']==0 and not c['stdout'].strip()for c in cleanup['commands']),'cleanup mandatory condition')
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repo',type=Path);args=parser.parse_args();check_core(args.repo);r=read('verifier-controls-01.json');require(r['passed']is True and r['cleanup']is True and [p['name']for p in r['phases']]==['green','red-go-fail','restored-go-fail','red-cleanup','restored-cleanup','red-source','restored-source'],'checker control inventory')
 for p in r['phases']:
  red=p['name'].startswith('red-');require(p['exit']==int(red)and not p['stderr'],'checker control exit')
  require(p['diagnostic']in p['stdout']if red else p['stdout'].startswith('PASS:'),'checker semantic control')
 print('PASS: bounded v2 publisher/follower; historical gate BLOCKED; power-loss OPEN');return 0
if __name__=='__main__':
 try:raise SystemExit(main())
 except (ValueError,KeyError,OSError,TypeError,IndexError,subprocess.SubprocessError)as error:print('FAIL:',error);raise SystemExit(1)
