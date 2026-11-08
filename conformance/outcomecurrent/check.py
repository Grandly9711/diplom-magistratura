#!/usr/bin/env python3
"""Actual publisher -> public-only durable current consumer, with restart/restore.

Producer PG/kind/OpenBao remain owned and disposable. Consumers mount only public
files, their own checkpoint and dedicated binaries with network disabled. Tests
use actual wall clock; fixture processes expose flock and post-fsync crash only.
"""
import argparse
import base64
import copy
import datetime as dt
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('current_publication',ROOT/'conformance/truststatepublish/check.py')
publication=importlib.util.module_from_spec(spec);spec.loader.exec_module(publication)
common=publication.common
canonical=publication.offline.canonical


class CurrentAbsencePromoted(AssertionError):
 """Named CLI semantic failure, never a setup/build failure."""


def require_absence(result):
 if result['exitCode']==0:raise CurrentAbsencePromoted('current-absence-promoted-to-CI-success')
 assert result['exitCode']==3,result


class Lab(publication.Lab):
 """Reuse only producer/provisioning; do not rerun the older general profiles."""
 def __init__(self,*args):
  super().__init__(*args);self.current_binary=self.tmp/'current-binaries';self.current_binary.mkdir();self.caches={};self.current_processes=[];self.current_races=[];self.current_controls=[]
  paths=[Path(__file__)]+list((ROOT/'cmd/aprime-trust-state-adopt').glob('*.go'))+list((ROOT/'cmd/aprime-outcome-verify-current').glob('*.go'))+list((ROOT/'conformance/outcomecurrent').rglob('*.go'))+[ROOT/'conformance/outcomecurrent/mutate.py']
  self.p.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})
 def build(self,args,mounts=()):
  self.p.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(Path('/tmp/diplom-go-cache'),'/cache',False),(self.current_binary,'/bin-out',False),*mounts],['go','build','-buildvcs=false','-trimpath',*args],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0','GOMAXPROCS=4','GOFLAGS=-p=4'],work='/src')
 def setup(self):
  self.build(['-o','/bin-out/','./cmd/aprime-trust-state-adopt','./cmd/aprime-outcome-verify-current','./conformance/outcomecurrent/fixture'])
  # Compile exit-policy mutant before 30-second enrollment clocks start.
  overlay=self.tmp/'current-exit-overlay';overlay.mkdir();source=ROOT/'cmd/aprime-outcome-verify-current/main.go';original=source.read_bytes();assert original.count(b'os.Exit(3)')==1;changed=original.replace(b'os.Exit(3)',b'os.Exit(0)',1);(overlay/'main.go').write_bytes(changed);(overlay/'overlay.json').write_text(json.dumps(dict(Replace={'/src/cmd/aprime-outcome-verify-current/main.go':'/overlay/main.go'})));self.build(['-overlay','/overlay/overlay.json','-o','/bin-out/exit-mutant','./cmd/aprime-outcome-verify-current'],[(overlay,'/overlay',True)]);(self.out/'exit-mutant.go.snapshot').write_bytes(changed);self.current_controls.append(dict(name='CLI-exit',sourceDigest=common.digest(original),mutantDigest=common.digest(changed),binaryDigest=common.digest((self.current_binary/'exit-mutant').read_bytes())))
  super().setup()
  for i,name in enumerate(('outcome','witness','race','lost','stale'),1):
   folder=self.tmp/('checkpoint-'+name);folder.mkdir(mode=0o700);stamp=dt.datetime.fromisoformat(self.now().replace('Z','+00:00')).replace(microsecond=0)
   head=dict(Version='aprime-consumer-checkpoint/v1',CheckpointID=f'00000000-0000-0000-0000-{i:012x}',EnrollmentID=f'00000000-0000-0000-0001-{i:012x}',Sequence=1,CheckedAt=common.stamp(stamp),OutcomeEnvelope=base64.b64encode((self.public/'outcome-state.json').read_bytes()).decode(),WitnessEnvelope=base64.b64encode((self.public/'witness-state.json').read_bytes()).decode());data=canonical(head);(folder/'head.json').write_bytes(data);(folder/'head.json').chmod(0o600);(folder/'lock').touch(mode=0o600)
   cfg=copy.deepcopy(self.config);cfg.pop('AsOf');cfg.update(CheckpointDirectory='/checkpoint',Floor=dict(CheckpointID=head['CheckpointID'],EnrollmentID=head['EnrollmentID'],Sequence=1,Digest=common.digest(data)))
   for group in ('Outcome','Witness'):cfg[group]['BaselineFile']=cfg[group].pop('StateFile')
   (self.public/(name+'-current.json')).write_bytes(common.encoded(cfg));self.caches[name]=dict(folder=folder,config=cfg,initial=data)
  for name in ('outcome','witness'):self.verify(name,ok=True)
  r=self.verify('outcome',binary='exit-mutant',oracle=False);assert r['exitCode']==0 and json.loads(r['stdout'])['Outcome']['CISuccess'] is False,'mutant did not reach actual valid proof'
  try:require_absence(r)
  except CurrentAbsencePromoted as e:self.current_controls[0].update(detected=True,diagnostic=str(e),process=r)
  else:raise AssertionError('compiled current CLI mutant was not detected')
  self.mark('actual-current-process-clock-full-proof-and-compiled-non-success-exit-oracle')

 def args(self,name,binary,tail,config=None,interactive=False,container_name=None):
  cmd=['docker','run','--rm']+(['-i'] if interactive else [])+['--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label]
  if container_name:cmd+=['--name',container_name]
  return cmd+['--mount',f'type=bind,src={self.public},dst=/public,readonly','--mount',f'type=bind,src={self.caches[name]["folder"]},dst=/checkpoint','--mount',f'type=bind,src={self.current_binary},dst=/binary,readonly',self.p.run.image,'/binary/'+binary,'/public/'+(config or name+'-current.json'),*tail]
 def process(self,name,binary,tail,config=None):
  before=dt.datetime.now(dt.timezone.utc);r=self.p.run.command(self.args(name,binary,tail,config),timeout=25);after=dt.datetime.now(dt.timezone.utc);self.current_processes.append(dict(cache=name,binary=binary,before=before.isoformat(),after=after.isoformat(),process=r));return r
 def verify(self,name,ok=False,binary='aprime-outcome-verify-current',config=None,oracle=True):
  r=self.process(name,binary,['/public/before-revocation-expected.json','/public/before-revocation-envelope.json'],config)
  if not oracle:return r
  if ok:
   require_absence(r);result=json.loads(r['stdout']);assert result['Outcome']['CISuccess'] is False and result['Outcome']['Verdict']=='reconciled_absent';at=dt.datetime.fromisoformat(result['Outcome']['AsOf'].replace('Z','+00:00'));record=self.current_processes[-1];assert dt.datetime.fromisoformat(record['before'])<=at<=dt.datetime.fromisoformat(record['after']);assert self.head(name)['Sequence']==result['Checkpoint']['Floor']['Sequence']
  else:assert r['exitCode']==1 and not r['stdout'],r
  return r
 def adopt(self,name,group,ok=True,bundle=None,config=None):
  purpose='outcome_attestation' if group=='Outcome' else 'observation_witness';r=self.process(name,'aprime-trust-state-adopt',[purpose,'/public/'+(bundle or group.lower()+'-published-bundle.json')],config)
  if ok:
   assert r['exitCode']==0,r;receipt=json.loads(r['stdout']);assert receipt[group]['Status'] in ('revoked','suspected') and receipt['Floor']['Sequence']==self.head(name)['Sequence'];assert receipt['Floor']['Digest']==common.digest(canonical(self.head(name)));return receipt
  assert r['exitCode']==1 and not r['stdout'],r;return r
 def head(self,name):return json.loads((self.caches[name]['folder']/'head.json').read_bytes())
 def start_current(self,name,mode,group=None):
  container_name='aprime-current-fixture-'+uuid.uuid4().hex[:12];tail=[mode]+(['observation_witness' if group=='Witness' else 'outcome_attestation','/public/'+group.lower()+'-published-bundle.json'] if group else ['/public/before-revocation-expected.json','/public/before-revocation-envelope.json']);command=self.args(name,'fixture',tail,interactive=True,container_name=container_name);child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.children.append(child);assert select.select([child.stdout],[],[],20)[0],'current fixture did not signal';line=child.stdout.readline();assert line,(child.poll(),child.stderr.read() if child.poll() is not None else '');stage=json.loads(line);expected={'verify-locked':'locked','adopt-persisted':'persisted','adopt-observe':'enter'}[mode];assert stage['Stage']==expected,stage;return child,dict(cache=name,mode=mode,container=container_name,command=command,stage=stage)
 def finish_current(self,handle,code,continuation=True):
  child,record=handle;stdout,stderr=child.communicate('continue\n' if continuation else '',timeout=25);self.children.remove(child);record.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.current_races.append(record);assert child.returncode==code,record;return record

 def cases_current(self):
  self.revoke('Witness',status='suspected');w=self.publish('Witness');(self.public/'witness-published-bundle.json').write_bytes(common.encoded(w));self.revoke('Outcome');o=self.publish('Outcome');(self.public/'outcome-published-bundle.json').write_bytes(common.encoded(o))
  locked=self.start_current('race','verify-locked');lock=open(self.caches['race']['folder']/'lock','r+')
  try:
   try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   except BlockingIOError:kernel_blocked=True
   else:raise AssertionError('fixture did not hold actual flock')
  finally:lock.close()
  queued=self.start_current('race','adopt-observe','Witness');assert not select.select([queued[0].stdout],[],[],.2)[0],'adopter entered callback while prior verifier held flock';assert self.head('race')['Sequence']==1
  first=self.finish_current(locked,3);assert json.loads(first['stdout'])['Outcome']['CISuccess'] is False;second=self.finish_current(queued,0,False);lines=second['stdout'].splitlines();assert json.loads(lines[0])['Stage']=='acquired' and json.loads(lines[1])['Witness']['Status']=='suspected';assert self.head('race')['Sequence']==3;self.verify('race');self.mark('actual-cross-process-flock-serializes-current-verification-and-deny-adoption')
  receipts={}
  for name,group in [('outcome','Outcome'),('witness','Witness')]:
   receipts[name]=self.adopt(name,group);self.verify(name);raw=self.head(name)['OutcomeEnvelope' if group=='Outcome' else 'WitnessEnvelope'];self.adopt(name,group);assert self.head(name)['OutcomeEnvelope' if group=='Outcome' else 'WitnessEnvelope']==raw
   # Fresh active baseline is signed, but is never a permitted adoption/reset.
   frame=(self.public/(group.lower()+'-state.json')).read_bytes();(self.public/'active-bundle.json').write_bytes(common.encoded(dict(Envelope=base64.b64encode(frame).decode())));self.adopt(name,group,ok=False,bundle='active-bundle.json');self.verify(name)
  self.mark('actual-outcome-and-Witness-adoption-survives-restarts-old-config-and-active-replay')
  # A companion deny does not prevent recording the other domain's revocation.
  both=self.adopt('witness','Outcome');assert both['Outcome']['Status']=='revoked' and both['Witness']['Status']=='suspected';self.verify('witness');self.mark('actual-independent-domain-deny-adoption-never-needs-a-valid-outcome-candidate')
  killed=self.start_current('lost','adopt-persisted','Witness');assert self.head('lost')['Sequence']==2;self.p.run.require(['docker','kill','--signal','KILL',killed[1]['container']]);self.finish_current(killed,137,False);self.verify('lost');self.adopt('lost','Witness');self.mark('actual-process-SIGKILL-after-file-and-directory-fsync-keeps-deny-without-receipt')
  # External floor is retained outside the writable rollback domain. Restore the
  # old head first, then an equal-sequence signed-active fork; both must refuse.
  cache=self.caches['outcome'];saved=(cache['folder']/'head.json').read_bytes();floor=self.adopt('outcome','Outcome')['Floor'];saved=(cache['folder']/'head.json').read_bytes();cfg=copy.deepcopy(cache['config']);cfg['Floor']=floor;(self.public/'retained-floor.json').write_bytes(common.encoded(cfg));(cache['folder']/'head.json').write_bytes(cache['initial']);self.verify('outcome',config='retained-floor.json');assert (cache['folder']/'head.json').read_bytes()==cache['initial']
  # Explicit boundary control: restoring BOTH external floor and directory is
  # outside the claim, and can verify old active state while it is still fresh.
  self.verify('outcome',ok=True);(cache['folder']/'head.json').write_bytes(saved);fork=json.loads(saved);fork['OutcomeEnvelope']=base64.b64encode((self.public/'outcome-state.json').read_bytes()).decode();(cache['folder']/'head.json').write_bytes(canonical(fork));self.verify('outcome',config='retained-floor.json');(cache['folder']/'head.json').write_bytes(saved);self.mark('actual-retained-floor-refuses-directory-rollback-and-equal-sequence-fork-with-explicit-whole-restore-boundary')
  self.verify('stale',ok=True)
  for field,value in [('AsOf','2000-01-01T00:00:00Z'),('RootPrivateKey','/private/root.key'),('Database',{}),('KMS',{})]:
   cfg=copy.deepcopy(self.caches['stale']['config']);cfg[field]=value;(self.public/'invalid-current.json').write_bytes(common.encoded(cfg));self.verify('stale',config='invalid-current.json')
  self.mark('actual-strict-current-config-refuses-AsOf-and-runtime-credential-capabilities')
  audit=self.p.kubernetes.audit();assert sum(e.get('userAgent')=='aprime-executor/v1' and e['responseStatus']['code']==201 for e in audit)==1;assert sum(e.get('userAgent')=='aprime-observation-witness/v1' and e['responseStatus']['code']==404 for e in audit)==1;assert not json.loads(self.p.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.close();self.mark('producer-PG-kind-KMS-closed-before-final-current-consumer-checks')
  until=max(dt.datetime.fromisoformat(p['State']['notAfter'].replace('Z','+00:00')) for p in (o,w));time.sleep(max(0,(until-dt.datetime.now(dt.timezone.utc)).total_seconds())+.1)
  before=(self.caches['stale']['folder']/'head.json').read_bytes();self.adopt('stale','Witness',ok=False);assert (self.caches['stale']['folder']/'head.json').read_bytes()==before
  for name,group in [('outcome','Outcome'),('witness','Witness'),('lost','Witness')]:
   old=self.head(name)['OutcomeEnvelope' if group=='Outcome' else 'WitnessEnvelope'];self.adopt(name,group);assert self.head(name)['OutcomeEnvelope' if group=='Outcome' else 'WitnessEnvelope']==old;self.verify(name)
  self.mark('actual-expired-unknown-deny-refuses-while-known-deny-remains-sticky-and-replay-never-renews-bytes')
  target=self.out/'checkpoints';target.mkdir()
  for name in self.caches:(target/(name+'.json')).write_bytes((self.caches[name]['folder']/'head.json').read_bytes())


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);parser.add_argument('--build-cache',type=Path);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);lab=None;report=dict(passed=False)
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-current-consumer-') as tmp:
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.cases_current();report.update(passed=True,versions=lab.p.versions,binaryDigests={p.name:common.digest(p.read_bytes()) for p in lab.current_binary.iterdir()})
   finally:report['cleanup']=lab.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if lab:report.update(checks=lab.checks,currentProcesses=lab.current_processes,currentRaces=lab.current_races,controls=lab.current_controls,sourceEvents=lab.source_events,publications=lab.publications,producerRuntime=getattr(lab,'runtime',None),inputs=lab.inputs,providerAudit=getattr(lab.p,'provider_audit',[]),commands=lab.p.run.commands,sqlCommands=lab.p.stand.commands,sourceDigests=lab.p.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in lab.p.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' current-checkpoint checks; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
