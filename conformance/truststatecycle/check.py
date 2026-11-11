#!/usr/bin/env python3
"""Owned real v2 source/publisher/feed/floor -> bounded isolated worker processes.

No broad audit or new signing profile. Compose existing actual producer/enrollment;
only cached Docker assets and owned PKI/cluster are used. The fault proxy loses
one real backend COMMIT completion then permits explicitly reopened connections.
"""
import argparse
import base64
import copy
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile
import time
import traceback
import uuid
ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v);return v
base=module('cycle_actual_state',ROOT/'conformance/podtruststate/check.py')
fault=module('cycle_actual_fault',Path(__file__).with_name('fault.py'))
common=base.common

class Lab:
 """Compose actual capabilities without overriding producer/consumer fixture methods."""
 def __init__(self,out,tmp,args):
  self.out,self.tmp=out,tmp;self.b=base.Lab(out,tmp,args);self.p=self.b.p;self.checks=[];self.cycles=[];self.faults=[];self.children=[];self.proxies=[];self.closed=False;self.states=[]
  # Reuse build products only; the inherited producer otherwise creates several
  # duplicate private Go caches. Docker PG/node storage limits are handled
  # separately below. This changes no
  # fixture/migration/runtime authority or source. Actual mounts remain journaled.
  container=self.p.run.container
  def cached_container(mounts,args,**kwargs):
   return container([(ROOT/'tmp/security-tools/gocache'if target=='/cache'else source,target,readonly)for source,target,readonly in mounts],args,**kwargs)
  self.p.run.container=cached_container
  # Owned test primary data is RAM-backed to avoid exhausting the small host
  # root disk during inherited full-schema installation. This profile tests
  # actual server COMMIT/re-read across reply loss, not power-loss durability.
  stand_run=self.p.stand.run
  def primary_storage(command,*args,**kwargs):
   if command[:2]==['docker','run']and self.p.stand.name in command:
    command=command[:2]+['--tmpfs','/var/lib/postgresql:rw,size=4g,mode=0755']+command[2:]
   if command[:2]==['docker','cp']and command[-1].startswith(self.p.stand.name+':/var/lib/postgresql/'):
    # Docker archive/cp does not see paths created inside this tmpfs mount.
    # Write the same owned HBA bytes over exec stdin before the existing reload.
    source=Path(command[2]);assert source.is_relative_to(self.p.private)and source.is_file()
    destination=command[-1].split(':',1)[1];assert destination.endswith('/pg_hba.conf')and not args
    return stand_run(['docker','exec','-i',self.p.stand.name,'dd','of='+destination,'status=none'],data=source.read_text(),**kwargs)
   return stand_run(command,*args,**kwargs)
  self.p.stand.run=primary_storage
  floor_command=self.p.floor.command
  def floor_storage(command,data=None):
   if command[:2]==['docker','run']and self.p.floor.name in command:
    command=command[:2]+['--tmpfs','/var/lib/postgresql:rw,size=1g,mode=0755']+command[2:]
   if command[:2]==['docker','cp']and command[-1].startswith(self.p.floor.name+':/var/lib/postgresql/'):
    source=Path(command[2]);assert source.is_relative_to(self.p.private)and source.is_file()
    destination=command[-1].split(':',1)[1];assert destination.endswith('/pg_hba.conf')and data is None
    return floor_command(['docker','exec','-i',self.p.floor.name,'dd','of='+destination,'status=none'],source.read_text())
   return floor_command(command,data)
  self.p.floor.command=floor_storage
 def mark(self,name):self.checks.append(name);print(name+': PASS',flush=True)
 @staticmethod
 def policy(attempts=16,delay=100,window=10000,attempt=2000):return dict(MaxAttempts=attempts,DelayMilliseconds=delay,MaxElapsedMilliseconds=window,AttemptMilliseconds=attempt)
 def setup(self):
  self.b.setup();self.b.build(['-o','/bin-out/','./cmd/aprime-pod-trust-state-publish-until','./cmd/aprime-pod-trust-state-follow']);self.initial_accounting=self.p.sign_accounting(self.b.f);self.mark('actual-v2-producer-and-isolated-bounded-worker-binaries')
 def start(self,name,kind,group,policy=None,cfg=None):
  b=self.b
  if kind=='publisher':
   cfg=cfg or dict(Version='aprime-pod-trust-state-publish-until/v2',Policy=policy or self.policy(),Publisher=copy.deepcopy(b.publishers[group]['config']));filename='cycle-'+uuid.uuid4().hex+'.json';(b.publishers[group]['folder']/filename).write_bytes(common.encoded(cfg));command=b.command(group,filename);command[command.index('/binary/aprime-pod-trust-state-publish')]='/binary/aprime-pod-trust-state-publish-until'
  else:
   target,group=group;cfg=cfg or dict(Version='aprime-pod-trust-state-follow/v2',Policy=policy or self.policy(),Fetch=b.fetch_config(target,group));path=b.c.live/('cycle-'+uuid.uuid4().hex+'.json');path.write_bytes(common.encoded(cfg));folder=b.targets[target][0];command=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label]
   for src,dst,ro in [(b.public,'/public',True),(b.c.live,'/live',True),(self.p.binary,'/binary',True),(b.feed_client,'/feed',True),(b.c.credentials[base.consumer.FLOOR_USER],'/floor-client',True),(folder,'/checkpoint',False)]:command+=['--mount',f'type=bind,src={src},dst={dst}'+(',readonly'if ro else'')]
   command +=[self.p.run.image,'/binary/aprime-pod-trust-state-follow','/live/'+path.name,b.c.states[group][0]['purpose']]
  container='aprime-state-cycle-'+uuid.uuid4().hex[:10];command[2:2]=['--name',container];child=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0);handle=dict(name=name,kind=kind,group=group,config=copy.deepcopy(cfg),command=command,container=container,child=child,prefix=bytearray(),pending=bytearray(),start=time.monotonic());self.children.append(handle);return handle
 def wait_stage(self,h,stage,attempt=1):
  deadline=time.monotonic()+20;child=h['child']
  while True:
   while b'\n'in h['pending']:
    line,_,tail=h['pending'].partition(b'\n');h['pending']=bytearray(tail)
    if line.startswith(b'{'):
     e=json.loads(line)
     if e.get('Stage')==stage and e.get('Attempt')==attempt:return e
   remaining=deadline-time.monotonic();assert remaining>0,('worker stage absent',h['name'],stage,h['prefix'].decode())
   ready=select.select([child.stderr],[],[],min(remaining,.25))[0]
   if ready:
    chunk=os.read(child.stderr.fileno(),65536)
    if chunk:h['prefix'].extend(chunk);h['pending'].extend(chunk)
    else:raise AssertionError(('worker exited before expected stage',h['name'],stage,child.poll(),h['prefix'].decode()))
 def finish(self,h,ok):
  stdout,stderr=h['child'].communicate(timeout=40);self.children.remove(h);p=dict(argv=h['command'],exitCode=h['child'].returncode,stdout=stdout.decode(),stderr=(bytes(h['prefix'])+stderr).decode());events=[json.loads(line)for line in p['stderr'].splitlines()if line.startswith('{')];r=dict(name=h['name'],kind=h['kind'],group=h['group'],config=h['config'],events=events,elapsedSeconds=time.monotonic()-h['start'],process=p);self.cycles.append(r);assert p['exitCode']==(0 if ok else 1),r
  if ok:
   value=json.loads(p['stdout']);r['result']=value
   if h['kind']=='publisher':
    publication=value['Publication'];assert publication==json.loads((self.b.publishers[h['group']]['output']/'head.json').read_bytes());self.b.verify_root(h['group'],publication)
   else:assert value['Receipt'][h['group']]['Status']in('suspected','revoked')
  else:assert not p['stdout']and p['stderr'],r
  return r
 def call(self,name,kind,group,ok=True,policy=None,cfg=None):return self.finish(self.start(name,kind,group,policy,cfg),ok)
 def snapshot(self,name,label):
  folder,cfg,_=self.b.targets[name];remote,local=self.b.c.state(label,folder,cfg);value=dict(name=name,label=label,remote=remote,local=local);self.states.append(value);return value
 def proxy(self,kind,statement):
  folder=self.tmp/('cycle-'+kind+'-proxy-'+uuid.uuid4().hex);folder.mkdir(mode=0o700)
  if kind=='publisher':
   pairs=[(self.p.private/'ca.pem','ca.pem'),(self.p.private/'database.pem','database.pem'),(self.p.private/'database.key','database.key'),(self.p.private/'publish-witness.pem','db-client.pem'),(self.p.private/'publish-witness.key','db-client.key')];address,port,name=self.p.address,self.p.port,'db.fixture.test'
  else:
   creds=self.b.c.credentials[base.consumer.FLOOR_USER];pairs=[(self.p.private/'floor-ca.pem','ca.pem'),(self.p.private/'floor-db.pem','database.pem'),(self.p.private/'floor-db.key','database.key'),(creds/'db.pem','db-client.pem'),(creds/'db.key','db-client.key')];address,port,name=self.p.floor.address,5432,'floor.fixture.test'
  for src,dst in pairs:shutil.copyfile(src,folder/dst)
  for p in folder.glob('*.key'):p.chmod(0o600)
  proxy=fault.OnceCommitLoss(folder,address,port,name,statement);self.proxies.append(proxy);return proxy
 def cases(self):
  b=self.b
  # Complete active bytes reach crypto once, never become refresh/poll permission.
  before=self.snapshot('Outcome','before-active-refusal');r=self.call('active-baseline-terminal','follower',('Outcome','Outcome'),False);after=self.snapshot('Outcome','after-active-refusal');assert before['remote']==after['remote']and before['local']==after['local'];assert sum(e['Stage']=='fetch-started'for e in r['events'])==sum(e['Stage']=='adoption-started'for e in r['events'])==1;self.mark('actual-active-baseline-refused-once-without-refresh-or-floor-advance')
  # A queued source event can arrive after the first actual locked load refusal.
  h=self.start('publisher-waits-for-SecurityOperator','publisher','Outcome',self.policy(delay=500));self.wait_stage(h,'publication-rejected');event=b.revoke('Outcome');r=self.finish(h,True);self.outcome=r['result']['Publication'];assert r['result']['Attempts']>=2 and r['result']['RejectedAttempts']==r['result']['Attempts']-1 and self.outcome['Source']['Revision']==event['source_revision'];self.mark('actual-bounded-publisher-waits-for-real-v2-SecurityOperator-event')
  # During transfer errors no floor is opened or advanced; feed recovery enables
  # exactly one real authenticated adoption into the original enrolled stream.
  b.stop_feed('Outcome');before=self.snapshot('Outcome','before-feed-recovery');h=self.start('follow-feed-recovery','follower',('Outcome','Outcome'),self.policy(delay=500));self.wait_stage(h,'fetch-rejected');mid=self.snapshot('Outcome','during-transfer-retry');assert mid['remote']==before['remote']and mid['local']==before['local'];b.start_feed('Outcome');r=self.finish(h,True);assert r['result']['TransferAttempts']>=2 and sum(e['Stage']=='adoption-started'for e in r['events'])==1;after=self.snapshot('Outcome','after-feed-recovery');assert after['remote']['sequence']==before['remote']['sequence']+1 and after['local']['Sequence']==after['remote']['sequence'];b.verify_denied('Outcome');self.mark('actual-feed-outage-retried-before-single-durable-v2-adoption')
  # No Witness source event yet: retries exhaust and SIGTERM cancels the wait.
  r=self.call('pending-source-exhaustion','publisher','Witness',False,self.policy(attempts=3,delay=50,window=2000,attempt=500));assert sum(e['Stage']=='publication-started'for e in r['events'])==3 and sum(e['Stage']=='waiting'for e in r['events'])==2 and r['events'][-1]['Stage']=='attempts-exhausted';assert b.accounting('Witness')=='3|0|0|0'
  h=self.start('cancel-pending-publisher','publisher','Witness',self.policy(delay=1000,window=30000,attempt=5000));self.wait_stage(h,'waiting');self.p.run.require(['docker','stop','--time','5',h['container']]);r=self.finish(h,False);assert sum(e['Stage']=='publication-started'for e in r['events'])==1 and r['events'][-1]['Stage']=='wait-failed';assert b.accounting('Witness')=='3|0|0|0';self.mark('actual-pending-publication-exhaustion-and-SIGTERM-stop-without-signing-or-output')
  # First freeze COMMIT really persists, but its reply is lost. The next fresh
  # connection must converge on precisely those frozen bytes/times, not renew TTL.
  b.revoke('Witness','suspected');proxy=self.proxy('publisher','pipeline_api.freeze_pod_trust_state');cfg=dict(Version='aprime-pod-trust-state-publish-until/v2',Policy=self.policy(delay=1000),Publisher=copy.deepcopy(b.publishers['Witness']['config']));cfg['Publisher']['Publisher']['Database'].update(Address='127.0.0.1',Port=proxy.port)
  try:
   h=self.start('publisher-lost-freeze-COMMIT','publisher','Witness',cfg=cfg);self.wait_stage(h,'publication-rejected');assert proxy.committed.wait(3)and not proxy.errors,proxy.errors;frozen=b.current_publication('Witness');assert frozen['Payload']and not frozen['Envelope'];r=self.finish(h,True);assert proxy.accepted>=2 and r['result']['Attempts']>=2;publication=r['result']['Publication'];assert publication['PayloadDigest']==frozen['PayloadDigest']and dt.datetime.fromisoformat(publication['State']['notAfter'].replace('Z','+00:00'))==dt.datetime.fromisoformat(frozen['NotAfter'].replace('Z','+00:00'));self.witness=publication;self.faults.append(dict(kind='publisher-one-COMMIT-loss',observedBackendCommit=True,connections=proxy.accepted,frozen=frozen,result=publication))
  finally:proxy.close();self.proxies.remove(proxy)
  self.mark('actual-publisher-reopens-after-lost-COMMIT-preserving-exact-payload-and-signed-window')
  # A follower must stop after uncertain adoption, despite remaining retry budget.
  before=self.snapshot('uncertain','before-floor-loss');proxy=self.proxy('floor','floor_api.advance');cfg=dict(Version='aprime-pod-trust-state-follow/v2',Policy=self.policy(),Fetch=b.fetch_config('uncertain','Witness'));cfg['Fetch']['Consumer']['FloorAuthority']['Database'].update(Address='127.0.0.1',Port=proxy.port)
  try:r=self.call('follow-lost-floor-COMMIT','follower',('uncertain','Witness'),False,cfg=cfg);assert proxy.committed.wait(3)and not proxy.errors,proxy.errors;connections=proxy.accepted
  finally:proxy.close();self.proxies.remove(proxy)
  after=self.snapshot('uncertain','after-floor-loss');assert after['remote']['sequence']==before['remote']['sequence']+1 and after['local']==before['local'];assert connections==1 and sum(e['Stage']=='fetch-started'for e in r['events'])==sum(e['Stage']=='adoption-started'for e in r['events'])==1 and r['events'][-1]['Stage']=='adoption-rejected-or-uncertain'and not any(e['Stage']=='waiting'for e in r['events']);self.faults.append(dict(kind='follower-one-COMMIT-loss',observedBackendCommit=True,connections=connections,before=before,after=after,cycle=r['name']));self.mark('actual-follower-COMMIT-uncertainty-ends-invocation-with-one-adoption-and-zero-retry')
  r=self.call('follow-without-recovery-refused','follower',('uncertain','Witness'),False);assert sum(e['Stage']=='adoption-started'for e in r['events'])==1;assert self.snapshot('uncertain','still-remote-ahead')['remote']==after['remote'];b.recover('uncertain');r=self.call('follow-after-explicit-read-only-recovery','follower',('uncertain','Witness'));assert r['result']['Receipt']['Witness']['EnvelopeDigest']==common.digest(base64.b64decode(self.witness['Envelope']));self.snapshot('uncertain','after-explicit-recovery-and-follow');self.mark('actual-follower-requires-explicit-read-only-recovery-before-known-deny-replay')
  assert self.p.sign_accounting(b.f)==self.initial_accounting,'supervisors changed producer effect/KMS accounting';self.runtime_events=self.p.pod_events();self.runtime_creates=self.p.runtime_audit();assert len(self.runtime_events)==8 and len(self.runtime_creates)==1;self.mark('actual-workers-no-extra-Kube-effects-or-Witness-reads-or-outcome-KMS-contacts')
  latest=max(dt.datetime.fromisoformat(p['State']['notAfter'].replace('Z','+00:00'))for p in [self.outcome,self.witness]);before_wait=dt.datetime.now(dt.timezone.utc);delay=max(0,(latest-before_wait).total_seconds())+.05;assert delay<31
  while dt.datetime.now(dt.timezone.utc)<=latest:time.sleep(min(.5,max(.01,(latest-dt.datetime.now(dt.timezone.utc)).total_seconds())))
  self.expiry=dict(NotAfter=latest.isoformat(),Before=before_wait.isoformat(),After=dt.datetime.now(dt.timezone.utc).isoformat(),maximumWaitSeconds=delay)
  r=self.call('expired-publisher-cannot-renew','publisher','Witness',False,self.policy(attempts=2,delay=50,window=2000,attempt=500));assert sum(e['Stage']=='publication-started'for e in r['events'])==2 and json.loads((b.publishers['Witness']['output']/'head.json').read_bytes())==self.witness
  before=self.snapshot('unseen','before-expired-first-adoption');r=self.call('expired-unseen-terminal','follower',('unseen','Witness'),False);after=self.snapshot('unseen','after-expired-first-adoption');assert before['remote']==after['remote']and before['local']==after['local']and sum(e['Stage']=='adoption-started'for e in r['events'])==1
  r=self.call('expired-known-exact-replay','follower',('uncertain','Witness'));assert r['result']['Receipt']['Witness']['EnvelopeDigest']==common.digest(base64.b64decode(self.witness['Envelope']));b.verify_denied('uncertain');self.mark('actual-expiry-publisher-no-renewal-unseen-refusal-known-exact-deny-remains-deny')
 def close(self):
  if self.closed:return self.cleanup
  for h in self.children:
   if h['child'].poll()is None:
    self.p.run.command(['docker','stop','--time','5',h['container']],timeout=10);h['child'].communicate(timeout=10)
  self.children=[]
  for proxy in self.proxies:proxy.close()
  self.proxies=[];self.cleanup=self.b.close();self.closed=True;return self.cleanup

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 for name in ['output','kind','kubectl','cilium-manifest','oci-directory']:parser.add_argument('--'+name,type=Path,required=True)
 parser.add_argument('--kind-subnet',required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);lab=None
 def pins():
  paths=[p for name in ['cmd','internal','conformance','sql','scripts']for p in(ROOT/name).rglob('*')if p.is_file()and'__pycache__'not in p.parts]+list(ROOT.glob('*.go'))+[ROOT/'go.mod',ROOT/'go.sum',ROOT/'k8s/jenkins/admission.json',ROOT/'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py',args.kind.resolve(),args.kubectl.resolve(),args.cilium_manifest.resolve()]
  return{str(p.resolve()):common.digest(p.read_bytes())for p in sorted(set(paths))}
 report=dict(passed=False,cleanup=False,sourceDigests=pins(),storageProfile=dict(primary='owned Docker tmpfs /var/lib/postgresql,4GiB limit',floor='separate owned Docker tmpfs /var/lib/postgresql,1GiB limit',qualification='COMMIT and re-read while server lives; no power-loss durability'))
 try:
  private=ROOT/'tmp/security-runs';assert private.stat().st_mode&0o777==0o700
  with tempfile.TemporaryDirectory(prefix='trust-state-cycle-',dir=Path('/tmp'))as tmp:
   report['privateRuntimeDirectory']=tmp;assert Path(tmp).stat().st_mode&0o777==0o700
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.cases();report.update(passed=True,versions=lab.p.versions,binaryDigests={p.name:common.digest(p.read_bytes())for p in lab.p.binary.iterdir()if p.is_file()})
   finally:report['cleanup']=lab.close()
 except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error),traceback=traceback.format_exc(limit=8))
 if lab:
  p=lab.p;b=lab.b;c=b.c;report.update(checks=lab.checks,cycles=lab.cycles,faults=lab.faults,states=lab.states,baseChecks=b.checks,sourceEvents=b.events,baseCurrentProcesses=c.current_processes,baseCurrentStates=c.current_states,offlineProcesses=c.processes,inputs=c.inputs,expiry=getattr(lab,'expiry',None),producerRuntime=getattr(c,'runtime',None),producerChecks=p.checks,providerAudit=getattr(p,'provider_audit',[]),commands=p.run.commands,sqlCommands=p.stand.commands,authorityCommands=p.floor.commands,authorityTranscript=p.floor.transcript,sqlSessions=[dict(name=c.name,transcript=c.transcript)for c in p.all_cases],apiAudit=getattr(lab,'runtime_events',[]),runtimeCreates=getattr(lab,'runtime_creates',[]),podProofs=p.pod_proofs,policies=p.policies,frozen=p.frozen,signed=p.signed,kmsCalls=p.proxy.calls if p.proxy else [])
 report['sourcesUnchanged']=report['sourceDigests']==pins();report['passed']=report['passed']is True and report['cleanup']is True and report['sourcesUnchanged'];(out/'report.json').write_bytes(common.encoded(report,True));print('PASS: bounded isolated v2 publication/follower workers'if report['passed']else'FAIL: bounded worker or mandatory condition',flush=True);return 0 if report['passed']else 1
if __name__=='__main__':raise SystemExit(main())
