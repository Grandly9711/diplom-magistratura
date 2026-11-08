#!/usr/bin/env python3
"""Owned PG/kind outcome authority and exact pre-KMS payload freeze.

Root/KMS fixture keys never enter Controller mounts. No KMS or outcome signing
call is implemented. Production receipts confirm storage only, never CI success.
"""
import argparse
import base64
import concurrent.futures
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
import uuid

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('freeze_preparation',ROOT/'conformance/outcomepreparation/check.py')
preparation=importlib.util.module_from_spec(spec);spec.loader.exec_module(preparation)
common,kind,joined,m,q=preparation.common,preparation.kind,preparation.joined,preparation.m,preparation.q
MIGRATION=ROOT/'sql/operationstore/020_outcome_authority_freeze.sql'
AUTHORITY='00000000-0000-0000-0000-00000000e001'
KEY='00000000-0000-0000-0000-00000000e002'
SECURITY='opstore_outcome_security'
PAYLOAD_TYPE='application/vnd.in-toto+json'
PREDICATE='https://example.invalid/aprime/verified-outcome/v1'


class ConflictAccepted(AssertionError):
 """Named SQL semantic failure; setup/compile errors cannot satisfy it."""


def require_conflict(state):
 if state=='00000':raise ConflictAccepted('conflicting-frozen-payload-not-refused')
 assert state=='23514',('wrong payload conflict state',state)


class Suite(preparation.Suite):
 """Separate runtime roles, public authority pins and actual atomic PG writes."""
 def setup(self):
  super().setup();self.freeze_processes=[];self.freeze_races=[];self.frozen=[];self.policies=[];self.sql_red=[]
  self.stand.script('release_template',MIGRATION.read_text())
  self.stand.script('postgres',f"CREATE ROLE {SECURITY} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT pipeline_outcome_security TO {SECURITY};")
  self.stand.script('release_template',f"INSERT INTO pipeline_admission.outcome_security_principals SELECT '{SECURITY}',oid,'{m.ad.SCOPE_A}' FROM pg_roles WHERE rolname='{SECURITY}';")
  self.key('outcome-root');self.openssl(['pkey','-in','/sign/outcome-root.key','-pubout','-out','/sign/outcome-root.pem']);self.openssl(['pkey','-in','/sign/outcome-root.key','-pubout','-outform','DER','-out','/sign/outcome-root.der'])
  self.outcome_root=(self.private/'outcome-root.der').read_bytes()[12:];assert len(self.outcome_root)==32
  self.openssl(['genpkey','-algorithm','EC','-pkeyopt','ec_paramgen_curve:P-256','-out','/sign/outcome-key.key']);self.openssl(['pkey','-in','/sign/outcome-key.key','-pubout','-outform','DER','-out','/sign/outcome.der']);self.spki=(self.private/'outcome.der').read_bytes()
  shutil.copyfile(self.private/'outcome-root.pem',self.observation_clients['controller']/'outcome-root.pem');shutil.copyfile(self.private/'outcome-root.pem',self.out/'public'/'outcome-root.pem')
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.temporary/'policy-cache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-outcome-freeze','./conformance/outcomefreeze/fixture'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  paths=[MIGRATION,Path(__file__)]+list((ROOT/'cmd/aprime-outcome-freeze').glob('*.go'))+list((ROOT/'conformance/outcomefreeze/fixture').glob('*.go'))
  self.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})

 def authority_policy(self,revision=1,epoch=9,status='active'):
  scope=json.loads((self.observation_clients['controller']/'config.json').read_text())['Scope'];scope={k:scope[k] for k in ('StoreID','ClusterID','Namespace','Deployment','Container','EndpointDigest','LeafSPKIDigest')};now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
  return dict(version='aprime-outcome-authority/v1',authorityID=AUTHORITY,controlDomainID='domain-a',scopeID=m.ad.SCOPE_A,scope=scope,purpose='outcome_attestation',status=status,epoch=epoch,revision=revision,keyID=KEY,keyRef='kms://owned-fixture/outcome-key/versions/1',algorithm='ecdsa-p256-sha256-asn1-der',publicKeySPKI=base64.b64encode(self.spki).decode(),publicKeyDigest=common.digest(self.spki),predicateType=PREDICATE,issuedAt=common.stamp(now-dt.timedelta(seconds=1)),notBefore=common.stamp(now-dt.timedelta(hours=1)),notAfter=common.stamp(now+dt.timedelta(minutes=30)))

 def frame(self,doc,key='outcome-root'):
  payload=json.dumps(doc,separators=(',',':')).encode();frame,_=self.dsse('application/vnd.aprime.outcome-authority.v1+json',payload,key);return common.encoded(frame)

 def install_statement(self,doc,frame,previous):
  return f"SELECT pipeline_api.set_outcome_authority({previous},{q(json.dumps(doc))}::jsonb,decode('{frame.hex()}','hex'),'{common.digest(self.outcome_root)}');"

 def install(self,f,doc,key='outcome-root'):
  frame=self.frame(doc,key);value=f.c.connect(SECURITY).value(self.install_statement(doc,frame,doc['revision']-1));assert value==str(doc['revision']);self.policies.append(dict(policy=copy.deepcopy(doc),envelope=base64.b64encode(frame).decode(),bundleDigest=common.digest(frame)));return frame

 def configure(self,doc,frame):
  folder=self.observation_clients['controller'];base=json.loads((folder/'config.json').read_text());now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
  config=dict(Observation=base,Authority=dict(File='/client/outcome-authority.json',RootPublicKey='/client/outcome-root.pem',Anchor=dict(AuthorityID=AUTHORITY,ScopeID=m.ad.SCOPE_A,ControlDomainID='domain-a',BundleDigest=common.digest(frame),RootKeyDigest=common.digest(self.outcome_root),MinimumEpoch=doc['epoch'],MinimumRevision=doc['revision'],RootNotBefore=common.stamp(now-dt.timedelta(hours=2)),RootNotAfter=common.stamp(now+dt.timedelta(hours=2)))))
  (folder/'outcome-authority.json').write_bytes(frame);(folder/'freeze-config.json').write_bytes(common.encoded(config));return config

 def terminal_case(self,name):
  f,sid=self.flow_absence(name);terminal=self.final_request(f,sid);run=self.finalize(terminal);assert run['exitCode']==0,run;receipt=json.loads(run['stdout'])
  expected=dict(FinalizationID=terminal['CommandID'],PlanID=f.pid,PlanDigest=f.digest,AttemptVersion=receipt['Version'],OperationVersion=receipt['OperationVersion'],Context=copy.deepcopy(self.retained),Work=copy.deepcopy(self.expected))
  return f,dict(CommandID=str(uuid.uuid4()),Outcome=expected)

 def freeze(self,request,config='freeze-config.json'):
  folder=self.observation_clients['controller'];(folder/'freeze-request.json').write_bytes(common.encoded(request));run=self.process_match('controller','/binary/aprime-outcome-freeze','/client/'+config,'/client/freeze-request.json');self.freeze_processes.append(dict(request=copy.deepcopy(request),process=run));return run

 def start_freeze(self,request,stage='prepared'):
  folder=self.observation_clients['controller'];name='freeze-'+uuid.uuid4().hex+'.json';(folder/name).write_bytes(common.encoded(request));command=['docker','run','--rm','-i','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={folder},dst=/client,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/fixture','/client/freeze-config.json','/client/'+name,stage]
  child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.children.append(child);assert select.select([child.stdout],[],[],20)[0],'freeze fixture pause timeout';first=child.stdout.readline();assert first and json.loads(first)['Stage']==stage,(first,child.stderr.read() if child.poll() is not None else '');return child,dict(command=command,request=copy.deepcopy(request),stage=stage,first=json.loads(first))

 def finish_freeze(self,handle,ok):
  child,record=handle;stdout,stderr=child.communicate('continue\n',timeout=45);self.children.remove(child);record.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.freeze_races.append(record)
  if ok is not None:assert (child.returncode==0)==ok,record
  return record

 def counts(self,f):
  return f.c.admin.value(f"SELECT (SELECT count(*) FROM pipeline_admission.frozen_outcome_payloads WHERE attempt_id='{f.aid}')||'|'||(SELECT count(*) FROM pipeline_admission.outcome_freeze_events WHERE attempt_id='{f.aid}');")

 def read_frozen(self,f):
  data=json.loads(f.c.controller.value(f"SELECT pipeline_api.read_frozen_outcome('{f.aid}');"));payload=base64.b64decode(data['Payload']);assert common.digest(payload)==data['PayloadDigest'];pae=b'DSSEv1 28 application/vnd.in-toto+json '+str(len(payload)).encode()+b' '+payload;assert common.digest(pae)==data['SigningInputDigest'];assert self.counts(f)=='1|1'
  state=self.state(f);assert state['attempt']=='reconciled_absent' and state['operation']=='failed' and state['holds']==1 and state['uses']==['unused','use_authorized'] and all(a['consumed']==1 and a['reserved']==0 for a in state['accounts']);self.frozen.append(dict(data=data,state=state));return data

 def direct(self,f,request,candidate):
  return f"SELECT pipeline_api.freeze_absence_outcome('{request['Outcome']['FinalizationID']}','{request['CommandID']}','{AUTHORITY}',decode('{base64.b64decode(candidate['Payload']).hex()}','hex'),'{candidate['PayloadDigest']}','{candidate['SigningInputDigest']}');"

 def cases(self):
  f,request=self.terminal_case('authority-and-freeze');before=self.projection(f);witness_epoch=f.c.admin.value('SELECT current_epoch FROM pipeline_security.trust_state;');security=f.c.connect(SECURITY)
  doc=self.authority_policy();badframe=self.install(f,doc,'issuer');self.configure(doc,badframe);run=self.freeze(request);assert run['exitCode']==1 and not run['stdout'] and self.counts(f)=='0|0';self.mark('active-DB-authority-with-wrong-actual-root-signature-cannot-freeze')
  doc['revision']=2;frame=self.install(f,doc);self.configure(doc,frame)
  for change,state,diagnostic in ((f"scope_id='{m.ad.SCOPE_B}'",'23514','scope, purpose, time or version denied'),("role_oid='admit_guard_a'::regrole::oid",'42501','SecurityOperator principal denied')):
   f.c.admin.ok(f"UPDATE pipeline_admission.outcome_security_principals SET {change} WHERE login='{SECURITY}';")
   try:security.expect(self.install_statement(doc,frame,1),state,diagnostic,'outcome SecurityOperator scope/OID bypassed')
   finally:f.c.admin.ok(f"UPDATE pipeline_admission.outcome_security_principals SET scope_id='{m.ad.SCOPE_A}',role_oid='{SECURITY}'::regrole::oid WHERE login='{SECURITY}';")
  self.mark('outcome-SecurityOperator-actual-LOGIN-OID-and-registered-scope-enforced')
  for role in ('opstore_controller','opstore_witness','opstore_security',joined.EXECUTOR):f.c.connect(role).expect(self.install_statement(doc,frame,1),'42501','permission denied','runtime changed separate outcome authority')
  security.expect(self.install_statement(doc,frame,0),'23514','version denied','outcome policy revision inconsistent with CAS accepted')
  rotated=copy.deepcopy(doc);rotated.update(revision=3,keyRef='kms://owned-fixture/different-key/versions/1');security.expect(self.install_statement(rotated,self.frame(rotated),2),'23514','epoch must advance','outcome rotation kept epoch')
  self.mark('separate-scoped-SecurityOperator-CAS-and-rotation-epoch-enforced')
  handle=self.start_freeze(request);doc.update(revision=3,epoch=10);frame=self.install(f,doc);self.configure(doc,frame);self.finish_freeze(handle,False);assert self.counts(f)=='0|0' and before==self.projection(f);self.mark('authority-change-after-preflight-refuses-payload-write')
  f.c.admin.ok("CREATE FUNCTION pipeline_admission.freeze_audit_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced late outcome audit fault' USING ERRCODE='23514'; END $$; CREATE TRIGGER freeze_audit_fault BEFORE INSERT ON pipeline_admission.outcome_freeze_events FOR EACH ROW EXECUTE FUNCTION pipeline_admission.freeze_audit_fault();")
  try:run=self.freeze(request);assert run['exitCode']==1 and not run['stdout'],run
  finally:f.c.admin.ok('DROP TRIGGER freeze_audit_fault ON pipeline_admission.outcome_freeze_events; DROP FUNCTION pipeline_admission.freeze_audit_fault();')
  assert self.counts(f)=='0|0' and before==self.projection(f) and 'ERROR:  forced late outcome audit fault' in self.stand.run(['docker','logs',self.stand.name]);self.mark('late-audit-error-rolls-back-payload-and-event-without-touching-terminal-proof')
  a=self.start_freeze(request);other=copy.deepcopy(request);other['CommandID']=str(uuid.uuid4());b=self.start_freeze(other);assert a[1]['first']['Candidate']['Payload']!=b[1]['first']['Candidate']['Payload']
  holder=f.c.admin;holder.ok('BEGIN;');holder.value(f"SELECT operation_id FROM pipeline_core.operations WHERE operation_id='{f.op}' FOR UPDATE;")
  try:
   with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    futures=[pool.submit(self.finish_freeze,h,None) for h in (a,b)];deadline=time.monotonic()+8
    while int(f.c.admin.value(f"SELECT count(*) FROM pg_stat_activity WHERE datname='{f.c.database}' AND application_name='aprime-observation/v1' AND cardinality(pg_blocking_pids(pid))>0;"))<2:assert time.monotonic()<deadline,'both freeze commits did not block on parent';time.sleep(.02)
    holder.ok('COMMIT;');results=[future.result() for future in futures]
  finally:holder.ok('ROLLBACK;')
  assert sorted(r['exitCode'] for r in results)==[0,1] and all(not r['stdout'] for r in results if r['exitCode']!=0);assert 'ERROR:  one immutable outcome payload per Attempt' in self.stand.run(['docker','logs',self.stand.name])
  original=self.read_frozen(f);self.mark('two-actually-blocked-concurrent-proposals-commit-one-payload-and-refuse-conflicting-bytes')
  run=self.freeze(request);assert run['exitCode']==0 and json.loads(run['stdout'])['Replayed'] and self.read_frozen(f)['Payload']==original['Payload'];self.mark('production-replay-recovers-canonical-bytes-without-new-payload-or-signature')
  for isolation in ('REPEATABLE READ','SERIALIZABLE'):
   f.c.controller.ok('BEGIN ISOLATION LEVEL '+isolation+';')
   try:f.c.controller.expect(f"SELECT pipeline_api.load_outcome_freeze('{request['Outcome']['FinalizationID']}','{AUTHORITY}');",'22023','requires READ COMMITTED','freeze stale snapshot accepted')
   finally:f.c.controller.ok('ROLLBACK;')
  for role in ('opstore_controller','opstore_witness',SECURITY,joined.EXECUTOR):
   for table in ('outcome_authority_heads','outcome_authority_events','frozen_outcome_payloads','outcome_freeze_events'):f.c.connect(role).expect('SELECT * FROM pipeline_admission.'+table+';','42501','permission denied','runtime read raw outcome table')
  self.mark('freeze-requires-RC-and-runtime-has-no-direct-new-table-ACL')
  handle=self.start_freeze(request,'locked');nextdoc=copy.deepcopy(doc);nextdoc.update(revision=4,epoch=11);nextframe=self.frame(nextdoc);waiter=f.c.connect(SECURITY);pid=int(waiter.value('SELECT pg_backend_pid();'))
  worker,outcome=m.outcome.finalize.start_call(waiter,self.install_statement(nextdoc,nextframe,3));deadline=time.monotonic()+5
  while f.c.admin.value(f"SELECT cardinality(pg_blocking_pids({pid}));")=='0':assert time.monotonic()<deadline,'authority rotation did not wait for frozen transaction';time.sleep(.02)
  self.finish_freeze(handle,True);state,_=m.outcome.finalize.completed(worker,outcome);assert state=='00000',(state,waiter.error);self.mark('locked-freeze-COMMIT-serializes-actual-authority-rotation-without-deadlock')
  doc,frame=nextdoc,nextframe;self.policies.append(dict(policy=copy.deepcopy(doc),envelope=base64.b64encode(frame).decode(),bundleDigest=common.digest(frame)));self.configure(doc,frame)
  bad=self.start_freeze(request);candidate=bad[1]['first']['Candidate'];self.finish_freeze(bad,False);assert self.read_frozen(f)['Payload']==original['Payload'];self.mark('new-valid-authority-cannot-regenerate-an-existing-Attempt-payload')
  statement=self.direct(f,request,candidate);state,_=f.c.controller.call(statement);require_conflict(state)
  source=MIGRATION.read_text();start=source.index('CREATE FUNCTION pipeline_api.freeze_absence_outcome(');end=source.index('END $$;',start)+len('END $$;');original_fn=source[start:end].replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1);anchor='IF old.payload IS DISTINCT FROM bytes OR old.payload_digest IS DISTINCT FROM payload_digest OR old.signing_input_digest IS DISTINCT FROM signing_digest THEN';mutant=original_fn.replace(anchor,'IF FALSE THEN',1);assert mutant!=original_fn
  f.c.admin.ok(mutant);f.c.controller.ok('BEGIN;')
  try:
   state,_=f.c.controller.call(statement)
   try:require_conflict(state)
   except ConflictAccepted as error:self.sql_red.append(dict(detected=True,oracle=str(error),mutant=mutant))
   else:raise AssertionError('conflict mutant did not fail named oracle')
  finally:f.c.controller.ok('ROLLBACK;');f.c.admin.ok(original_fn)
  assert self.read_frozen(f)['Payload']==original['Payload'];self.mark('SQL-conflicting-payload-semantic-mutant-detected-with-original-bytes-preserved')
  doc.update(revision=5,epoch=12,status='revoked');frame=self.install(f,doc);self.configure(doc,frame);run=self.freeze(request);assert run['exitCode']==1 and not run['stdout'];assert self.read_frozen(f)['Payload']==original['Payload'];assert witness_epoch==f.c.admin.value('SELECT current_epoch FROM pipeline_security.trust_state;') and before==self.projection(f);self.mark('outcome-revoke-blocks-freeze-with-historical-byte-recovery-and-independent-Witness-epoch')
  restore=copy.deepcopy(doc);restore.update(revision=6,epoch=13,status='active');security.expect(self.install_statement(restore,self.frame(restore),5),'23514','revoked outcome key cannot be restored','revoked outcome material restored');self.mark('revoked-outcome-key-cannot-be-restored-under-new-epoch')
  for lost in (False,True):
   f,request=self.terminal_case('freeze-lost-COMMIT' if lost else 'freeze-production');doc=self.authority_policy();frame=self.install(f,doc);cfg=self.configure(doc,frame)
   if lost:
    proxy=preparation.absence.selection.CommitLoss(self)
    try:
     cfg['Observation']['Database'].update(Address='127.0.0.1',Port=proxy.port);(self.observation_clients['controller']/'freeze-proxy.json').write_bytes(common.encoded(cfg));run=self.freeze(request,'freeze-proxy.json');assert proxy.committed.wait(3) and proxy.error is None,(run,proxy.error);assert run['exitCode']==1 and not run['stdout'],run
    finally:proxy.close()
   else:
    run=self.freeze(request);assert run['exitCode']==0 and not json.loads(run['stdout'])['Replayed'],run
   self.read_frozen(f);self.mark('actual-lost-freeze-COMMIT-recovered-by-stable-Attempt-without-signing' if lost else 'production-first-freeze-confirms-exact-payload-COMMIT')
  events=self.kubernetes.audit();creates=[e for e in events if e.get('userAgent')=='aprime-executor/v1'];gets=[e for e in events if e.get('userAgent')=='aprime-observation-witness/v1'];assert len(creates)==len(gets)==3 and all(e['verb']=='create' and e['responseStatus']['code']==201 for e in creates) and all(e['verb']=='get' and e['requestURI']==kind.kube.TARGET and e['responseStatus']['code']==404 for e in gets);assert not json.loads(self.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.mark('actual-audit-three-Creates-three-exact-404-GETs-no-freezer-Kube-call-or-Pods')


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-outcome-freeze-') as tmp:
   suite=Suite(out,'golang:latest','postgres:latest',Path(tmp),'172.30.223.0/24',kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet='172.30.226.0/24')
   try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigests={name:common.digest((suite.binary/name).read_bytes()) for name in ('aprime-outcome-freeze','fixture')})
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,freezeProcesses=getattr(suite,'freeze_processes',[]),freezeRaces=getattr(suite,'freeze_races',[]),frozen=getattr(suite,'frozen',[]),policies=getattr(suite,'policies',[]),sqlRed=getattr(suite,'sql_red',[]),captures=getattr(suite,'captures',[]),terminalProcesses=getattr(suite,'terminal_processes',[]),commands=suite.run.commands,sqlCommands=suite.stand.commands,sourceDigests=suite.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' outcome authority/freeze cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
