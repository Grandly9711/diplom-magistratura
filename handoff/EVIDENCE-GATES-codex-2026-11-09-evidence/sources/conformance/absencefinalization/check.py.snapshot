#!/usr/bin/env python3
"""Owned PG/kind qualified reconciled_absent, real signatures and terminal races.

All mutation is through the joined Executor fixture. Controller terminal receipt
is database metadata; no external attestation, ownership or effect retry is made.
"""
import argparse
import copy
import datetime as dt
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
spec=importlib.util.spec_from_file_location('absence_selection',ROOT/'conformance/observationselection/check.py')
selection=importlib.util.module_from_spec(spec);spec.loader.exec_module(selection)
common,kind,joined,m,q=selection.common,selection.kind,selection.joined,selection.m,selection.q
MIGRATION=ROOT/'sql/operationstore/018_observed_absence_finalization.sql'


class TerminalCASAccepted(AssertionError):
 """Named semantic failure; no build/setup failure can satisfy this oracle."""


def require_cas(state):
 if state=='00000':raise TerminalCASAccepted('terminal-CAS-refusal-missing')
 assert state=='40001',('wrong terminal CAS refusal',state)


class Suite(selection.Suite):
 """Separate real Observer/Controller processes with no shared signing mounts."""
 def setup(self):
  super().setup();self.terminal_processes=[];self.terminal_red=[];self.completions=[]
  self.stand.script('release_template',MIGRATION.read_text())
  paths=[MIGRATION,Path(__file__)]+list((ROOT/'cmd/aprime-observation-finalize').glob('*.go'))+list((ROOT/'conformance/absencefinalization/fixture').glob('*.go'))
  self.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.temporary/'policy-cache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-observation-finalize','./conformance/absencefinalization/fixture'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')

 def flow_absence(self,name):
  self.kubernetes.absent();f,inputs=self.flow(name);cfg,trust=self.configuration(f,inputs);run,result=self.invoke(cfg,trust);assert run['exitCode']==0 and result['Response']['StatusCode']==201,run;self.charged(f);f.step('verifying',2)
  resource,target=f.c.admin.value(f"SELECT resource_id||'|'||target_digest FROM pipeline_core.effects WHERE effect_id='{f.eid}';").split('|')
  self.expected=dict(StoreID=joined.admission.STORE,OperationID=f.op,EffectID=f.eid,AttemptID=f.aid,ResourceID=resource,TargetDigest=target,TemplateDigest=common.digest(f.body),OwnerAnnotation='example.invalid/owner',OwnerRef=kind.kube.OWNER,ExpectedUID='',Template=selection.base64.b64encode(f.body).decode())
  for folder in self.observation_clients.values():
   config=json.loads((folder/'config.json').read_text());config['Database']['Name']=f.c.database;(folder/'config.json').write_bytes(common.encoded(config))
  self.kubernetes.absent();self.capture(f,self.issue(f));return f,self.select_current(f)

 def select_current(self,f):
  request=self.request(f);run=self.record(request);assert run['exitCode']==0,run;return request['SelectionID']

 def final_request(self,f,sid):
  info=json.loads(f.c.controller.value(f"SELECT pipeline_api.load_observed_absence_finalization('{f.aid}','{sid}');"));return dict(CommandID=str(uuid.uuid4()),SelectionID=sid,Work=copy.deepcopy(self.expected),Conditions=info['live']['conditions'])

 def finalize(self,request,config='config.json'):
  (self.observation_clients['controller']/'terminal.json').write_bytes(common.encoded(request));run=self.process_match('controller','/binary/aprime-observation-finalize','/client/'+config,'/client/terminal.json');self.terminal_processes.append(dict(request=request,process=run));return run

 def start_terminal(self,request,stage='authorized'):
  folder=self.observation_clients['controller'];name='terminal-'+uuid.uuid4().hex+'.json';(folder/name).write_bytes(common.encoded(request))
  cmd=['docker','run','--rm','-i','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={folder},dst=/client,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/fixture','/client/config.json','/client/'+name,stage]
  child=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.children.append(child);assert select.select([child.stdout],[],[],20)[0],'terminal driver pause timeout';line=child.stdout.readline();assert line and json.loads(line)['Stage']==stage,(line,child.stderr.read() if child.poll() is not None else '');return child,dict(command=cmd,request=request,stage=stage,first=line)

 def projection(self,f):
  return f.c.admin.value(f"SELECT jsonb_build_object('attempt',(SELECT row_to_json(a) FROM pipeline_core.effect_attempts a WHERE attempt_id='{f.aid}'),'operation',(SELECT row_to_json(o) FROM pipeline_core.operations o WHERE operation_id='{f.op}'),'journal',(SELECT count(*) FROM pipeline_audit.attempt_transitions WHERE attempt_id='{f.aid}'),'qualified',(SELECT count(*) FROM pipeline_admission.observed_absence_finalizations WHERE attempt_id='{f.aid}'),'proofs',(SELECT count(*) FROM pipeline_audit.witness_finalizations WHERE attempt_id='{f.aid}'),'checks',(SELECT count(*) FROM pipeline_audit.evidence_signature_checks c JOIN pipeline_admission.signed_observations so USING(verification_id) JOIN pipeline_audit.observation_requests r ON r.observation_request_id=so.request_id WHERE r.attempt_id='{f.aid}'));" )

 def terminal_state(self,f,cid):
  record=json.loads(f.c.controller.value(f"SELECT pipeline_api.read_observed_absence_finalization('{cid}');"));assert record['State']=='reconciled_absent' and record['Version']==4
  state=self.state(f);assert state['attempt']=='reconciled_absent' and state['operation']=='failed' and state['uses']==['unused','use_authorized'] and state['holds']==1 and all(a['consumed']==1 and a['reserved']==0 for a in state['accounts']),state
  assert f.c.admin.value(f"SELECT count(*) FROM pipeline_audit.witness_finalizations WHERE attempt_id='{f.aid}';")=='1';self.completions.append(dict(record=record,state=state,projection=json.loads(self.projection(f))))

 def cases(self):
  f,sid=self.flow_absence('qualified-terminal');request=self.final_request(f,sid);vid=self.captures[-1]['saved']['receipt']['verificationId']
  check=self.process_match('controller','/binary/aprime-observation-check','--config','/client/config.json','--verification',vid);assert check['exitCode']==0,check
  before=self.projection(f);f.c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{vid}');",'23514','collection-only','raw collection bypassed qualified consumer');assert before==self.projection(f);self.mark('old-raw-collection-finalizer-still-refuses-selected-valid-evidence')
  for isolation in ('REPEATABLE READ','SERIALIZABLE'):
   f.c.controller.ok('BEGIN ISOLATION LEVEL '+isolation+';')
   try:f.c.controller.expect(f"SELECT pipeline_api.load_observed_absence_finalization('{f.aid}','{sid}');",'22023','requires READ COMMITTED','terminal unsupported snapshot isolation accepted')
   finally:f.c.controller.ok('ROLLBACK;')
  self.mark('terminal-loader-requires-READ-COMMITTED')
  handle=self.start_terminal(request);pending=self.issue(f);self.finish(handle,False);assert before==self.projection(f);self.mark('new-pending-round-after-authorization-blocks-terminal-transition')
  # The allowed Controller API can assert metadata for invalid signed bytes;
  # actual terminal crypto must reject it even if the selected row looks current.
  self.bad_answer(f,pending,self.captures[-1]);info=json.loads(f.c.controller.value(f"SELECT pipeline_api.load_observation_selection('{f.aid}');"));cur=info['current'];saved=cur['saved'];ctx=saved['context'];qctx=ctx['challenge'];b=copy.deepcopy(json.loads(f.c.controller.value(f"SELECT pipeline_api.read_observation_selection('{sid}');"))['Binding'])
  sid_bad=str(uuid.uuid4());b.update(SelectionID=sid_bad,Round=cur['round'],RequestID=cur['requestId'],VerificationID=saved['receipt']['verificationId'],PayloadDigest=saved['payloadDigest'],SignatureDigest=saved['signatureDigest'],ResponseDigest=saved['actualDigest'])
  until=min(dt.datetime.fromisoformat(qctx['expiresAt'].replace('Z','+00:00')),dt.datetime.fromisoformat(saved['receipt']['receivedAt'].replace('Z','+00:00'))+dt.timedelta(milliseconds=ctx['maxAgeMilliseconds']));b['ValidUntil']=until.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.')+'Z'
  f.c.controller.ok(f"SELECT pipeline_api.record_observation_selection('{f.aid}',{q(json.dumps(dict(Binding=b,Conditions=info['conditions'])))}::jsonb);")
  bad_request=self.final_request(f,sid_bad);run=self.finalize(bad_request);assert run['exitCode']==1 and f.c.admin.value('SELECT count(*) FROM pipeline_admission.observed_absence_finalizations;')=='0',run;self.mark('forged-selected-valid-metadata-cannot-replace-actual-Witness-signature')
  self.capture(f,self.issue(f));sid=self.select_current(f);request=self.final_request(f,sid);handle=self.start_terminal(request)
  self.capture(f,self.issue(f));sid=self.select_current(f);self.finish(handle,False);self.mark('new-valid-selection-cannot-replace-frozen-terminal-authorization')
  request=self.final_request(f,sid);bad=copy.deepcopy(request);bad['Conditions']['OperationVersion']+=1;assert self.finalize(bad)['exitCode']==1;self.mark('wrong-terminal-Operation-CAS-refused')
  handle=self.start_terminal(request);f.c.connect('admit_platform').value(joined.sql('manage_admission_epoch',str(uuid.uuid4()),request['Conditions']['FenceEpoch'],'advance','absence-successor',600000));self.finish(handle,False);self.mark('new-coordinator-epoch-requires-new-terminal-authorization')
  request=self.final_request(f,sid);handle=self.start_terminal(request);last=self.captures[-1]['saved'];f.c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{last['receipt']['verificationId']}','ed25519/dsse-v1','aprime-observation/v1','{last['payloadDigest']}','{self.witness_key_digest}','invalid','current invalid refusal','absence-fault','{self.bundle}');");self.finish(handle,False);self.mark('new-invalid-check-after-authorization-refuses-terminal-write')
  self.capture(f,self.issue(f));sid=self.select_current(f);request=self.final_request(f,sid)
  before=self.projection(f);f.c.admin.ok("CREATE FUNCTION pipeline_admission.absence_proof_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced late absence proof fault' USING ERRCODE='23514'; END $$; CREATE TRIGGER absence_proof_fault BEFORE INSERT ON pipeline_audit.witness_finalizations FOR EACH ROW EXECUTE FUNCTION pipeline_admission.absence_proof_fault();")
  try:run=self.finalize(request);assert run['exitCode']==1 and not run['stdout'],run
  finally:f.c.admin.ok('DROP TRIGGER absence_proof_fault ON pipeline_audit.witness_finalizations; DROP FUNCTION pipeline_admission.absence_proof_fault();')
  assert before==self.projection(f) and 'ERROR:  forced late absence proof fault' in self.stand.run(['docker','logs',self.stand.name]);self.mark('late-proof-failure-rolls-back-state-journal-projection-check-and-qualified-row')
  vid=self.captures[-1]['saved']['receipt']['verificationId'];check=self.process_match('controller','/binary/aprime-observation-check','--config','/client/config.json','--verification',vid);assert check['exitCode']==0,check
  info=json.loads(f.c.controller.value(f"SELECT pipeline_api.load_observed_absence_finalization('{f.aid}','{sid}');"));command=dict(CommandID=str(uuid.uuid4()),SelectionID=sid,Binding=info['selected']['Binding'],Conditions=copy.deepcopy(info['live']['conditions']));command['Conditions']['OperationVersion']+=1;statement=f"SELECT pipeline_api.finalize_observed_absence('{f.aid}',{q(json.dumps(command))}::jsonb);"
  state,_=f.c.controller.call(statement);require_cas(state);source=MIGRATION.read_text();start=source.index('CREATE FUNCTION pipeline_api.finalize_observed_absence(');end=source.index('END $$;',start)+len('END $$;');original=source[start:end].replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1);mutant=original.replace("c IS DISTINCT FROM live->'conditions'","false AND c IS DISTINCT FROM live->'conditions'",1);assert original!=mutant
  before=self.projection(f);f.c.admin.ok(mutant);f.c.controller.ok('BEGIN;')
  try:
   state,_=f.c.controller.call(statement)
   try:require_cas(state)
   except TerminalCASAccepted as error:self.terminal_red.append(dict(oracle=str(error),detected=True,mutant=mutant))
   else:raise AssertionError('terminal CAS mutant did not fail named oracle')
  finally:f.c.controller.ok('ROLLBACK;');f.c.admin.ok(original)
  assert before==self.projection(f);self.mark('SQL-terminal-CAS-semantic-mutant-detected-with-full-rollback')
  request=self.final_request(f,sid);handle=self.start_terminal(request,'locked');waiter=f.c.connect('opstore_controller');pid=int(waiter.value('SELECT pg_backend_pid();'));rid=str(uuid.uuid4());resource=request['Work']['ResourceID']
  worker,outcome=m.outcome.finalize.start_call(waiter,f"SELECT nonce FROM pipeline_api.issue_observation_request('{rid}','{f.aid}','{resource}','deployment-read-v1','aprime-observation/v1',60000);");deadline=time.monotonic()+5
  while f.c.admin.value(f"SELECT cardinality(pg_blocking_pids({pid}));")=='0':assert time.monotonic()<deadline,'issuer not blocked by terminal lock';time.sleep(.02)
  result=self.finish(handle,True);state,_=m.outcome.finalize.completed(worker,outcome);assert state=='23514' and 'scope or phase denied' in waiter.error,(state,waiter.error);self.terminal_state(f,request['CommandID']);self.mark('qualified-terminal-COMMIT-serializes-issuer-without-lock-upgrade-deadlock')
  assert self.finalize(request)['exitCode']==1;self.terminal_state(f,request['CommandID']);self.mark('terminal-replay-returns-no-new-permission-or-transition')
  # Two independent cases exercise production success and real lost COMMIT.
  for lost in (False,True):
   f,sid=self.flow_absence('terminal-lost-COMMIT' if lost else 'terminal-production');request=self.final_request(f,sid)
   if lost:
    folder=self.observation_clients['controller'];config=json.loads((folder/'config.json').read_text());proxy=selection.CommitLoss(self)
    try:
     config['Database'].update(Address='127.0.0.1',Port=proxy.port);(folder/'proxy-terminal.json').write_bytes(common.encoded(config));run=self.finalize(request,'proxy-terminal.json');assert proxy.committed.wait(3) and proxy.error is None,(run,proxy.error);assert run['exitCode']==1 and not run['stdout'],run
    finally:proxy.close()
   else:
    run=self.finalize(request);assert run['exitCode']==0 and json.loads(run['stdout'])['State']=='reconciled_absent' and json.loads(run['stdout'])['OperationState']=='failed',run
   self.terminal_state(f,request['CommandID']);self.mark('actual-lost-terminal-COMMIT-recovered-by-stable-ID' if lost else 'production-process-confirms-reconciled-absent-receipt')
  for role in ('opstore_witness','opstore_controller','admit_worker_a'):f.c.connect(role).expect('SELECT * FROM pipeline_admission.observed_absence_finalizations;','42501','permission denied','runtime read raw terminal table')
  self.mark('qualified-terminal-table-has-no-direct-runtime-ACL')
  events=self.kubernetes.audit();creates=[e for e in events if e.get('userAgent')=='aprime-executor/v1'];w=[e for e in events if e.get('userAgent')=='aprime-observation-witness/v1'];assert len(creates)==3 and all(e['verb']=='create' and e['responseStatus']['code']==201 for e in creates);assert len(w)==6 and all(e['verb']=='get' and e['requestURI']==kind.kube.TARGET and e['responseStatus']['code']==404 for e in w)
  assert not json.loads(self.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.mark('actual-audit-three-Creates-six-exact-404-GETs-no-extra-mutation-or-Pods')


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-absence-finalization-') as tmp:
   suite=Suite(out,'golang:latest','postgres:latest',Path(tmp),'172.30.223.0/24',kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet='172.30.226.0/24')
   try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigests={name:common.digest((suite.binary/name).read_bytes()) for name in ('aprime-observation-finalize','fixture')})
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,processes=suite.processes,controllerProcesses=getattr(suite,'inspect_processes',[]),terminalProcesses=getattr(suite,'terminal_processes',[]),races=getattr(suite,'races',[]),terminalRed=getattr(suite,'terminal_red',[]),completions=getattr(suite,'completions',[]),captures=getattr(suite,'captures',[]),commands=suite.run.commands,sqlCommands=suite.stand.commands,sourceDigests=suite.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' qualified absence cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
