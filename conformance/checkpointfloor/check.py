#!/usr/bin/env python3
"""Independent primary/mTLS floor -> rollback-fenced consumer and recovery.

Owned Docker instances/PKI/roles only. Producer and floor have separate storage,
CA, networks and labels. Runtime client mounts no producer/authority server keys.
Actual COMMIT completion losses, process kill and storage restart are recorded.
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
from types import SimpleNamespace
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
current=module('floor_current',ROOT/'conformance/outcomecurrent/check.py')
stand=module('floor_stand',ROOT/'conformance/checkpointfloor/stand.py')
sqlbase=module('floor_psql',ROOT/'conformance/operationstore/postgresql/check.py')
common=current.common
canonical=current.canonical
q=sqlbase.literal


class FloorCASAccepted(AssertionError):
 """Named semantic SQL failure; setup/compile failures are not detections."""


def require_cas_refusal(state):
 if state=='00000':raise FloorCASAccepted('independent-floor-stale-digest-CAS-accepted')
 assert state=='23514',('wrong CAS refusal',state)


class Lab(current.Lab):
 """Reuse producer/public baselines; add a genuinely separate authority primary."""
 Session=sqlbase.Session
 digest=staticmethod(common.digest)
 def __init__(self,*args):
  super().__init__(*args);self.floor=stand.Stand(self);self.clients={};self.fenced_processes=[];self.fenced_faults=[];self.fenced_controls=[];self.extra_children=[]
  paths=[Path(__file__),ROOT/'conformance/checkpointfloor/stand.py',ROOT/'sql/checkpointfloor/001_independent_floor.sql',ROOT/'conformance/observationmatch/floor_test.go']+list((ROOT/'cmd/aprime-checkpoint-fenced').glob('*.go'))+list((ROOT/'conformance/checkpointfloor/fixture').glob('*.go'))
  self.p.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})
 def setup(self):
  self.build(['-o','/bin-out/aprime-checkpoint-fenced','./cmd/aprime-checkpoint-fenced']);self.build(['-o','/bin-out/floor-fixture','./conformance/checkpointfloor/fixture']);self.floor.setup();super().setup()
  for name,cache in self.caches.items():
   h=self.head(name);data=canonical(h);self.floor.enroll(h,data,common.digest(data))
   self.clients[name]={}
   for mode in ('writer','recovery'):
    folder=self.floor.credentials(name,mode);cfg=dict(Consumer=copy.deepcopy(cache['config']),Authority=dict(ServiceID=stand.SERVICE,IncarnationID=stand.INCARNATION,Database=dict(Address=self.floor.address,Port=self.floor.port,Name='floor',User=stand.WRITER if mode=='writer' else stand.RECOVERY,TLS=dict(CAFile='/authority/ca.pem',CertificateFile='/authority/db.pem',KeyFile='/authority/db.key',ServerName='floor.fixture.test',LeafSPKIDigest=self.floor.pin))));(folder/'config.json').write_bytes(common.encoded(cfg));self.clients[name][mode]=dict(folder=folder,config=cfg)
  self.verify_floor('outcome',ok=True);self.verify_floor('witness',ok=True);self.verify_floor('stale',ok=True);self.mark('actual-independent-primary-CA-mTLS-roles-and-full-current-crypto-verify')
 def floor_args(self,name,action,a='',b='',mode='writer',config='config.json',binary='aprime-checkpoint-fenced',container_name=None):
  folder=self.clients[name][mode]['folder'];cmd=['docker','run','--rm']+(['-i'] if binary=='floor-fixture' else [])+['--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.floor.label]
  if container_name:cmd+=['--name',container_name]
  cmd+=['--mount',f'type=bind,src={self.public},dst=/public,readonly','--mount',f'type=bind,src={folder},dst=/authority,readonly','--mount',f'type=bind,src={self.caches[name]["folder"]},dst=/checkpoint','--mount',f'type=bind,src={self.current_binary},dst=/binary,readonly',self.p.run.image,'/binary/'+binary]
  if binary=='floor-fixture':return cmd+['/authority/'+config,a,b]
  return cmd+[action,'/authority/'+config]+([a,b] if action!='recover' else [])
 def call_floor(self,name,action,a='',b='',mode='writer',config=None,ok=False):
  filename='config.json'
  if config is not None:filename='override.json';(self.clients[name][mode]['folder']/filename).write_bytes(common.encoded(config))
  r=self.p.run.command(self.floor_args(name,action,a,b,mode,filename),timeout=30);self.fenced_processes.append(dict(cache=name,action=action,mode=mode,process=r))
  if ok:
   assert r['exitCode']==(3 if action=='verify' else 0),r;out=json.loads(r['stdout']);receipt=out['Checkpoint'] if action=='verify' else out;remote=self.snapshot(name);assert receipt['Floor']['Sequence']==remote['sequence'] and receipt['Floor']['Digest']==remote['digest'];assert common.digest(canonical(self.head(name)))==remote['digest'];
   if action=='verify':assert out['Outcome']['CISuccess'] is False
   return out
  assert r['exitCode']==1 and not r['stdout'],r;return r
 def verify_floor(self,name,ok=False,config=None,mode='writer'):return self.call_floor(name,'verify','/public/before-revocation-expected.json','/public/before-revocation-envelope.json',mode=mode,config=config,ok=ok)
 def adopt_floor(self,name,group,ok=True,config=None):return self.call_floor(name,'adopt','outcome_attestation' if group=='Outcome' else 'observation_witness','/public/'+group.lower()+'-floor-bundle.json',config=config,ok=ok)
 def recover_floor(self,name,ok=True,mode='recovery'):return self.call_floor(name,'recover',mode=mode,ok=ok)
 def snapshot(self,name):h=self.caches[name]['config']['Floor'];return self.floor.snapshot(h['CheckpointID'],h['EnrollmentID'])
 def advance_sql(self,name,previous,head,digest=None):
  ids=self.caches[name]['config']['Floor'];blob=canonical(head);return f"SELECT * FROM floor_api.advance_head('{stand.SERVICE}','{stand.INCARNATION}','{ids['CheckpointID']}','{ids['EnrollmentID']}',{previous['sequence']},{q(previous['digest'] if digest is None else digest)},decode('{blob.hex()}','hex'),'{common.digest(blob)}');"
 def cases_floor(self):
  # Positive active control isolates bad endpoint/credential refusal from deny.
  for field,value in [('LeafSPKIDigest','sha256:'+'f'*64),('ServerName','foreign.fixture.test'),('CAFile','/authority/wrong-ca.pem')]:
   cfg=copy.deepcopy(self.clients['stale']['writer']['config']);shutil.copyfile(self.p.private/'ca.pem',self.clients['stale']['writer']['folder']/'wrong-ca.pem');cfg['Authority']['Database']['TLS'][field]=value;self.verify_floor('stale',config=cfg)
  cfg=copy.deepcopy(self.clients['stale']['writer']['config']);cfg['Authority']['Database']['User']=stand.INTRUDER
  for source,target in [('floor-intruder.pem','intruder.pem'),('floor-intruder.key','intruder.key')]:shutil.copyfile(self.p.private/source,self.clients['stale']['writer']['folder']/target)
  cfg['Authority']['Database']['TLS'].update(CertificateFile='/authority/intruder.pem',KeyFile='/authority/intruder.key');self.verify_floor('stale',config=cfg);self.verify_floor('stale',ok=True);self.mark('actual-floor-bad-CA-name-SPKI-and-unenrolled-client-refuse-with-active-positive-control')
  # Even a valid backup ABOVE the static config floor must match the live head.
  backup=(self.caches['outcome']['folder']/'head.json').read_bytes();self.verify_floor('outcome',ok=True);new=self.snapshot('outcome');(self.caches['outcome']['folder']/'head.json').write_bytes(backup);self.verify_floor('outcome');assert self.snapshot('outcome')==new;self.recover_floor('outcome');self.verify_floor('outcome',ok=True);self.mark('actual-restored-cache-above-old-config-floor-refuses-until-read-only-recovery')
  for group in ('Witness','Outcome'):
   self.revoke(group,status='suspected' if group=='Witness' else 'revoked');published=self.publish(group);(self.public/(group.lower()+'-floor-bundle.json')).write_bytes(common.encoded(published))
  self.adopt_floor('outcome','Outcome');self.verify_floor('outcome')
  self.adopt_floor('witness','Witness');retained=self.snapshot('witness');(self.caches['witness']['folder']/'head.json').write_bytes(self.caches['witness']['initial']);self.verify_floor('witness');self.adopt_floor('witness','Witness',ok=False);assert self.snapshot('witness')==retained;self.recover_floor('witness');self.verify_floor('witness');self.recover_floor('witness',ok=False,mode='writer');self.verify_floor('witness',mode='recovery');self.mark('actual-cache-AND-old-config-rollback-cannot-clear-retained-deny-or-write-via-recovery')
  # Real process death between authority COMMIT and local persistence.
  name='aprime-floor-gap-'+uuid.uuid4().hex[:10];cmd=self.floor_args('race','adopt',a='observation_witness',b='/public/witness-floor-bundle.json',binary='floor-fixture',container_name=name);child=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.extra_children.append(child);assert select.select([child.stdout],[],[],20)[0];stage=json.loads(child.stdout.readline());assert stage['Stage']=='remote-committed';assert self.snapshot('race')['sequence']==self.head('race')['Sequence']+1;self.p.run.require(['docker','kill','--signal','KILL',name]);stdout,stderr=child.communicate(timeout=10);self.extra_children.remove(child);assert child.returncode==137 and not stdout;self.fenced_faults.append(dict(kind='SIGKILL-after-remote-before-local',command=cmd,stage=stage,exitCode=child.returncode,stderr=stderr));self.verify_floor('race');self.recover_floor('race');self.verify_floor('race');self.mark('actual-remote-commit-before-local-SIGKILL-retains-deny-and-recovery-closes-gap')
  # Owned TLS proxy drops actual nth COMMIT response. No simulated driver error.
  private=self.tmp/'floor-proxy';private.mkdir(mode=0o700)
  for source,target in [('floor-ca.pem','ca.pem'),('floor-db.pem','database.pem'),('floor-db.key','database.key'),('floor-writer.pem','signer-db.pem'),('floor-writer.key','signer-db.key')]:shutil.copyfile(self.p.private/source,private/target)
  facade=SimpleNamespace(private=private,address=self.floor.address,port=self.floor.port)
  for nth,cache in [(1,'lost'),(2,'lost'),(3,'stale')]:
   before=self.snapshot(cache);old=(self.caches[cache]['folder']/'head.json').read_bytes();proxy=current.publication.producer.CommitLoss(facade,nth);cfg=copy.deepcopy(self.clients[cache]['writer']['config']);cfg['Authority']['Database'].update(Address='127.0.0.1',Port=proxy.port)
   try:r=self.adopt_floor(cache,'Witness',ok=False,config=cfg);proxy.thread.join(3);assert proxy.committed.is_set() and not proxy.error,proxy.error
   finally:proxy.close()
   after=self.snapshot(cache);assert after['sequence']==before['sequence']+(nth>1)
   if nth<3:assert (self.caches[cache]['folder']/'head.json').read_bytes()==old
   else:assert self.head(cache)['Sequence']==after['sequence']
   if nth==2:self.verify_floor(cache);self.recover_floor(cache)
   else:self.adopt_floor(cache,'Witness')
   self.fenced_faults.append(dict(kind='lost-COMMIT',nth=nth,observedBackendCommit=True,before=before,after=after,process=r));self.mark('actual-independent-floor-lost-COMMIT-'+str(nth)+'-no-result-and-safe-recovery')
  # SQL metadata cannot be weakened by the writer credential alone.
  writer=self.floor.session(stand.WRITER);reader=self.floor.session(stand.RECOVERY);intruder=self.floor.session(stand.INTRUDER);old=self.snapshot('witness');doc=json.loads(base64.b64decode(old['body']));next_doc=copy.deepcopy(doc);next_doc['Sequence']+=1;next_doc['WitnessEnvelope']=base64.b64encode((self.public/'witness-state.json').read_bytes()).decode();writer.expect(self.advance_sql('witness',old,next_doc),'23514','rollback','DB-writer-cannot-clear-deny')
  ids=self.caches['witness']['config']['Floor'];read=f"SELECT * FROM floor_api.read_head('{stand.SERVICE}','{stand.INCARNATION}','{ids['CheckpointID']}','{ids['EnrollmentID']}');";reader.expect(read,'42501','permission denied','recovery-cannot-write-normal-path');intruder.expect(read,'42501','LOGIN/OID/enrollment/capability denied','floor-unenrolled-scope');writer.expect('UPDATE floor_core.heads SET sequence=1;','42501','permission denied','floor-no-direct-reset');writer.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;');writer.expect(read,'22023','writable primary READ COMMITTED','floor-non-RC');writer.ok('ROLLBACK;')
  # Removal of exact previous digest must trip a named semantic oracle. Roll
  # the mutant's accepted write back, then restore the installed source exactly.
  wrong='sha256:'+'f'*64;good=copy.deepcopy(doc);good['Sequence']+=1;statement=self.advance_sql('witness',old,good,wrong);require_cas_refusal(writer.call(statement)[0]);encoded=self.floor.sql("SELECT replace(encode(convert_to(pg_get_functiondef('floor_api.advance_head(uuid,uuid,uuid,uuid,bigint,text,bytea,text)'::regprocedure),'UTF8'),'base64'),E'\\n','');").strip();original=base64.b64decode(encoded).decode();anchor='old_row.digest IS DISTINCT FROM previous_digest';assert original.count(anchor)==1;mutant=original.replace(anchor,'FALSE AND '+anchor,1);self.floor.sql(mutant+';');writer.ok('BEGIN;');detected=False
  try:
   try:require_cas_refusal(writer.call(statement)[0])
   except FloorCASAccepted as e:detected=True;self.fenced_controls.append(dict(name='SQL-CAS-digest',detected=True,diagnostic=str(e),sourceDigest=common.digest(original.encode()),mutantDigest=common.digest(mutant.encode())))
   assert detected,'SQL CAS mutant not detected'
  finally:writer.ok('ROLLBACK;');self.floor.sql(original+';')
  require_cas_refusal(writer.call(statement)[0]);assert self.snapshot('witness')==old;self.mark('actual-scoped-primary-SQL-CAS-no-reset-and-semantic-removal-restored')
  # Late insert failure must leave BOTH independent head/history and local data.
  self.floor.sql("CREATE FUNCTION public.fail_floor() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'owned floor late failure';END $$;CREATE TRIGGER owned_floor_failure AFTER INSERT ON floor_core.history FOR EACH ROW EXECUTE FUNCTION public.fail_floor();")
  before=self.snapshot('witness');local=(self.caches['witness']['folder']/'head.json').read_bytes();self.adopt_floor('witness','Witness',ok=False);assert self.snapshot('witness')==before and (self.caches['witness']['folder']/'head.json').read_bytes()==local;self.floor.sql('DROP TRIGGER owned_floor_failure ON floor_core.history;DROP FUNCTION public.fail_floor();');self.adopt_floor('witness','Witness');self.mark('actual-independent-history-head-late-failure-rolls-back-before-local-write')
  # Same certificate/name/group with another role OID does not inherit registry.
  self.floor.sql(f'ALTER ROLE {stand.WRITER} RENAME TO floor_writer_parked;CREATE ROLE {stand.WRITER} LOGIN;GRANT aprime_floor_writer TO {stand.WRITER};')
  try:self.adopt_floor('witness','Witness',ok=False)
  finally:self.floor.sql(f'DROP ROLE {stand.WRITER};ALTER ROLE floor_writer_parked RENAME TO {stand.WRITER};')
  self.adopt_floor('witness','Witness');self.mark('actual-floor-recreated-LOGIN-OID-cannot-inherit-enrollment')
  # Independent server outage has no static floor fallback; its own restart
  # retains the floor on separate primary storage, while old cache/config refuse.
  old=self.snapshot('witness');self.floor.command(['docker','stop',self.floor.name]);(self.caches['witness']['folder']/'head.json').write_bytes(self.caches['witness']['initial']);self.verify_floor('witness');self.floor.command(['docker','start',self.floor.name]);deadline=time.monotonic()+15
  while subprocess.run(['docker','exec',self.floor.name,'pg_isready','-U','postgres'],capture_output=True).returncode!=0:assert time.monotonic()<deadline;time.sleep(.05)
  assert self.snapshot('witness')==old;self.verify_floor('witness');self.recover_floor('witness');self.verify_floor('witness');self.mark('actual-independent-primary-outage-no-fallback-and-restart-retains-deny')
  audit=self.p.kubernetes.audit();assert sum(e.get('userAgent')=='aprime-executor/v1' and e['responseStatus']['code']==201 for e in audit)==1;assert not json.loads(self.p.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.cleanup=super().close();self.mark('producer-closed-while-independent-authority-remains-available');self.recover_floor('witness');self.verify_floor('witness');self.final_heads={name:self.snapshot(name) for name in self.caches}
 def close(self):
  for p in self.extra_children:
   if p.poll() is None:p.kill();p.communicate(timeout=5)
  self.extra_children=[];clean=super().close();return self.floor.close() and clean


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);parser.add_argument('--build-cache',type=Path);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);lab=None;report=dict(passed=False,sourceRevision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip())
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-independent-floor-') as tmp:
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.cases_floor();report.update(passed=True,versions=lab.p.versions,authority=lab.floor.info,finalHeads=lab.final_heads,binaryDigest=common.digest((lab.current_binary/'aprime-checkpoint-fenced').read_bytes()))
   finally:report['cleanup']=lab.close()
 except Exception as e:report['error']=type(e).__name__+': '+str(e);raise
 finally:
  if lab:report.update(checks=lab.checks,fencedProcesses=lab.fenced_processes,faults=lab.fenced_faults,controls=lab.fenced_controls,providerAudit=getattr(lab.p,'provider_audit',[]),sourceDigests=lab.p.source_digests,commands=lab.p.run.commands,sqlCommands=lab.p.stand.commands,floorCommands=lab.floor.commands,floorSessions=lab.floor.transcript,sourceEvents=lab.source_events,publications=lab.publications,producerRuntime=getattr(lab,'runtime',None))
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' independent-floor checks; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
