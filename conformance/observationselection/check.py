#!/usr/bin/env python3
"""Owned PG/kind typed selection: real signatures, locked CAS and lost COMMIT.

The production process records metadata only. Interactive conformance drivers
retain opaque proposals in memory; no pause hook exists in the production path.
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
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('selection_matching',ROOT/'conformance/observationmatch/check.py')
matching=importlib.util.module_from_spec(spec);spec.loader.exec_module(matching)
common,kind,joined,m,q=matching.common,matching.kind,matching.joined,matching.m,matching.q
MIGRATION=ROOT/'sql/operationstore/017_observation_selection.sql'


class SelectionCASAccepted(AssertionError):
 """Named semantic oracle; setup/compile failures never count as detection."""


def require_cas(state):
 if state=='00000':raise SelectionCASAccepted('selection-CAS-refusal-missing')
 assert state=='40001',('wrong CAS refusal',state)


def require_isolation_refusal(state):
 if state=='00000':raise SelectionCASAccepted('selection-isolation-refusal-missing')
 assert state=='22023',('wrong isolation refusal',state)


class CommitLoss(joined.CommitLoss):
 """Owned test-PKI proxy drops only actual backend COMMIT completion.

 Its backend credential is the Controller's own DB certificate, never Executor.
 """
 def serve(self):
  try:
   raw,_=self.listener.accept();raw.settimeout(25);assert self.exact(raw,8)==bytes.fromhex('0000000804d2162f');raw.sendall(b'S');p=self.suite.private
   server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.load_cert_chain(str(p/'database.pem'),str(p/'database.key'));server.load_verify_locations(str(p/'ca.pem'));server.verify_mode=ssl.CERT_REQUIRED
   front=server.wrap_socket(raw,server_side=True);self.connections.append(front)
   raw_back=socket.create_connection((self.suite.address,self.suite.port),timeout=25);raw_back.sendall(bytes.fromhex('0000000804d2162f'));assert self.exact(raw_back,1)==b'S'
   client=ssl.create_default_context(cafile=str(p/'ca.pem'));client.load_cert_chain(str(p/'controller-db.pem'),str(p/'controller-db.key'));back=client.wrap_socket(raw_back,server_hostname='db.fixture.test');self.connections.append(back)
   size=self.exact(front,4);back.sendall(size+self.exact(front,int.from_bytes(size,'big')-4));commit=threading.Event()
   def forward():
    try:
     while True:
      head=self.exact(front,5);payload=self.exact(front,int.from_bytes(head[1:],'big')-4)
      if head[:1]==b'Q' and payload.rstrip(b'\x00').strip().lower()==b'commit':commit.set()
      back.sendall(head+payload)
    except (OSError,EOFError):pass
   threading.Thread(target=forward,daemon=True).start()
   while True:
    head=self.exact(back,5);payload=self.exact(back,int.from_bytes(head[1:],'big')-4)
    if commit.is_set() and head[:1]==b'C' and payload==b'COMMIT\x00':self.committed.set();break
    front.sendall(head+payload)
  except Exception as error:
   if not self.committed.is_set():self.error=str(error)
  finally:
   for conn in self.connections:
    try:conn.shutdown(socket.SHUT_RDWR)
    except OSError:pass
    conn.close()
   self.listener.close()


class Suite(matching.Suite):
 """Real signed Create/Witness and separate Controller selection processes."""
 def setup(self):
  super().setup();self.children=[];self.selections=[];self.races=[];self.selection_red=[]
  self.stand.script('release_template',MIGRATION.read_text())
  paths=[MIGRATION,Path(__file__)]+list((ROOT/'conformance/observationselection/fixture').glob('*.go'))+list((ROOT/'cmd/aprime-observation-select').glob('*.go'))
  self.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.temporary/'policy-cache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-observation-select','./conformance/observationselection/fixture'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')

 def request(self,f):
  info=json.loads(f.c.controller.value(f"SELECT pipeline_api.load_observation_selection('{f.aid}');"));return dict(SelectionID=str(uuid.uuid4()),Work=copy.deepcopy(self.expected),Conditions=info['conditions'])

 def record(self,request,config='config.json'):
  (self.observation_clients['controller']/'selection.json').write_bytes(common.encoded(request));result=self.process_match('controller','/binary/aprime-observation-select','/client/'+config,'/client/selection.json');self.selections.append(dict(request=request,process=result));return result

 def start(self,request,stage='prepared'):
  folder=self.observation_clients['controller'];name='selection-'+uuid.uuid4().hex+'.json';(folder/name).write_bytes(common.encoded(request))
  command=['docker','run','--rm','-i','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={folder},dst=/client,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/fixture','/client/config.json','/client/'+name,stage]
  child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.children.append(child)
  assert select.select([child.stdout],[],[],20)[0],'selector did not reach pause';line=child.stdout.readline();assert line and json.loads(line)['Stage']==stage,(line,child.stderr.read() if child.poll() is not None else '')
  return child,dict(command=command,request=request,stage=stage,first=line)

 def finish(self,handle,ok):
  child,record=handle;stdout,stderr=child.communicate('continue\n',timeout=35);self.children.remove(child);record.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.races.append(record);assert (child.returncode==0)==ok,record;return record

 def count(self):return int(self.case.admin.value('SELECT count(*) FROM pipeline_admission.observation_selections;'))

 def bad_answer(self,f,rid,saved):
  info=json.loads(f.c.witness.value(f"SELECT pipeline_api.load_observation_context('{rid}','{m.base.KEY}');"));message=json.loads(base64.b64decode(saved['saved']['payload']))
  for key,value in info['challenge'].items():
   if key in ('issuedAt','expiresAt'):value=dt.datetime.fromisoformat(value.replace('Z','+00:00')).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.')+'Z'
   message['challenge'][key]=value
  payload=json.dumps(message,separators=(',',':')).encode();frame,sig=self.dsse('application/vnd.aprime.observation.v1+json',payload,'issuer');envelope=common.encoded(frame);body=base64.b64decode(saved['responseBody']);n=message['snapshot'];vid=str(uuid.uuid4())
  args=[q(rid),q(m.base.KEY),q(vid),q(str(uuid.uuid4())),q(message['challenge']['nonce']),q(n['presence']),q(n['uid']),q(n['resourceVersion']),q(n['responseDigest']),q(n['observedAt']),"decode('"+payload.hex()+"','hex')","decode('"+envelope.hex()+"','hex')",q(common.digest(sig)),"decode('"+body.hex()+"','hex')"]
  f.c.witness.ok('SELECT pipeline_api.submit_captured_observation('+','.join(args)+');');f.c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{vid}','ed25519/dsse-v1','aprime-observation/v1','{common.digest(payload)}','{self.witness_key_digest}','valid',NULL,'hostile-controller-fixture','{self.bundle}');")

 def cases(self):
  self.kubernetes.absent();f,inputs=self.flow('typed-observation-selection');cfg,trust=self.configuration(f,inputs);run,result=self.invoke(cfg,trust);assert run['exitCode']==0 and result['Response']['StatusCode']==201,run;self.charged(f);f.step('verifying',2)
  resource,target=f.c.admin.value(f"SELECT resource_id||'|'||target_digest FROM pipeline_core.effects WHERE effect_id='{f.eid}';").split('|')
  self.expected=dict(StoreID=joined.admission.STORE,OperationID=f.op,EffectID=f.eid,AttemptID=f.aid,ResourceID=resource,TargetDigest=target,TemplateDigest=common.digest(f.body),OwnerAnnotation='example.invalid/owner',OwnerRef=kind.kube.OWNER,ExpectedUID='',Template=base64.b64encode(f.body).decode())
  for folder in self.observation_clients.values():
   config=json.loads((folder/'config.json').read_text());config['Database']['Name']=f.c.database;(folder/'config.json').write_bytes(common.encoded(config))
  self.capture(f,self.issue(f))
  for isolation in ('REPEATABLE READ','SERIALIZABLE'):
   f.c.controller.ok('BEGIN ISOLATION LEVEL '+isolation+';')
   try:f.c.controller.expect(f"SELECT pipeline_api.load_observation_selection('{f.aid}');",'22023','requires READ COMMITTED','unsupported selection isolation admitted')
   finally:f.c.controller.ok('ROLLBACK;')
  source=MIGRATION.read_text();start=source.index('CREATE FUNCTION pipeline_admission.observation_selection_context(');end=source.index('END $$;',start)+len('END $$;');original=source[start:end].replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1);mutant=original.replace("current_setting('transaction_isolation')<>'read committed'","false AND current_setting('transaction_isolation')<>'read committed'",1);assert mutant!=original
  f.c.admin.ok(mutant);f.c.controller.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;')
  try:
   state,_=f.c.controller.call(f"SELECT pipeline_api.load_observation_selection('{f.aid}');")
   try:require_isolation_refusal(state)
   except SelectionCASAccepted as error:self.selection_red.append(dict(detected=True,oracle=str(error),mutant=mutant))
   else:raise AssertionError('isolation mutant did not fail named oracle')
  finally:f.c.controller.ok('ROLLBACK;');f.c.admin.ok(original)
  self.mark('SQL-rejects-unsupported-isolation-and-semantic-mutant-detected')
  request=self.request(f);assert self.record(request)['exitCode']==1 and self.count()==0;self.mark('present-fields-match-cannot-mint-absence-proposal')
  self.kubernetes.absent();_,saved=self.capture(f,self.issue(f));request=self.request(f)
  before=f.c.admin.value(f"SELECT row_to_json(a) FROM pipeline_core.effect_attempts a WHERE attempt_id='{f.aid}';");operation=f.c.admin.value(f"SELECT row_to_json(o) FROM pipeline_core.operations o WHERE operation_id='{f.op}';")
  run=self.record(request);assert run['exitCode']==0 and json.loads(run['stdout'])['Version']==1 and self.count()==1,run
  assert before==f.c.admin.value(f"SELECT row_to_json(a) FROM pipeline_core.effect_attempts a WHERE attempt_id='{f.aid}';") and operation==f.c.admin.value(f"SELECT row_to_json(o) FROM pipeline_core.operations o WHERE operation_id='{f.op}';")
  historical=json.loads(f.c.controller.value(f"SELECT pipeline_api.read_observation_selection('{request['SelectionID']}');"));assert historical['Binding']['Kind']=='observed_current_absence/v1';self.mark('real-signed-absence-records-selection-without-terminal-state-change')
  vid=historical['Binding']['VerificationID'];check=self.process_match('controller','/binary/aprime-observation-check','--config','/client/config.json','--verification',vid);assert check['exitCode']==0,check
  f.c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{vid}');",'23514','collection-only','selection record unlocked terminal finalization');self.mark('selection-record-plus-real-valid-check-cannot-bypass-collection-finalizer')
  # SQL metadata CAS is independently mandatory even for a caller bypassing Go.
  command=dict(Binding=copy.deepcopy(historical['Binding']),Conditions=copy.deepcopy(historical['Conditions']));command['Binding']['SelectionID']=str(uuid.uuid4());command['Conditions'].update(SelectionVersion=1,OperationVersion=historical['Conditions']['OperationVersion']+1)
  statement=f"SELECT pipeline_api.record_observation_selection('{f.aid}',{q(json.dumps(command))}::jsonb);"
  state,_=f.c.controller.call(statement);require_cas(state)
  source=MIGRATION.read_text();start=source.index('CREATE FUNCTION pipeline_api.record_observation_selection(');end=source.index('END $$;',start)+len('END $$;');original=source[start:end].replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1);mutant=original.replace("c IS DISTINCT FROM info->'conditions'","false AND c IS DISTINCT FROM info->'conditions'",1);assert original!=mutant
  f.c.admin.ok(mutant);f.c.controller.ok('BEGIN;')
  try:
   state,_=f.c.controller.call(statement)
   try:require_cas(state)
   except SelectionCASAccepted as error:self.selection_red.append(dict(detected=True,oracle=str(error),mutant=mutant))
   else:raise AssertionError('SQL CAS mutant did not fail named oracle')
  finally:f.c.controller.ok('ROLLBACK;');f.c.admin.ok(original)
  assert self.count()==1;state,_=f.c.controller.call(statement);require_cas(state);self.mark('SQL-Operation-CAS-refusal-and-semantic-mutant-confirmed')
  assert self.record(request)['exitCode']==1 and self.count()==1;self.mark('replayed-command-cannot-advance-selection-head-twice')
  request=self.request(f);handle=self.start(request);pending=self.issue(f);self.finish(handle,False);assert self.count()==1;self.mark('new-issued-round-after-Prepare-blocks-Record')
  self.bad_answer(f,pending,saved);request=self.request(f);assert self.record(request)['exitCode']==1 and self.count()==1;self.mark('forged-valid-wrong-signature-cannot-record-selection')
  self.capture(f,self.issue(f));request=self.request(f);run=self.record(request);assert run['exitCode']==0 and self.count()==2,run;self.mark('new-authenticated-absence-can-advance-selection-version')
  request=self.request(f);handle=self.start(request);self.capture(f,self.issue(f));self.finish(handle,False);assert self.count()==2;self.mark('new-valid-round-does-not-silently-replace-frozen-proposal')
  a=self.start(self.request(f));b=self.start(self.request(f))
  # Start both commits before collecting either result.
  for child,_ in (a,b):child.stdin.write('continue\n');child.stdin.flush();child.stdin.close();child.stdin=None
  results=[]
  for child,record in (a,b):
   stdout,stderr=child.communicate(timeout=35);self.children.remove(child);record.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.races.append(record);results.append(child.returncode)
  assert sorted(results)==[0,1] and self.count()==3,(results,self.count());self.mark('two-prepared-proposals-CAS-to-one-selection-event')
  request=self.request(f);handle=self.start(request);f.c.connect('admit_platform').value(joined.sql('manage_admission_epoch',str(uuid.uuid4()),request['Conditions']['FenceEpoch'],'advance','selection-successor',600000));self.finish(handle,False);assert self.count()==3;self.mark('coordinator-epoch-change-after-Prepare-refuses-selection')
  request=self.request(f);request['Conditions']['OperationVersion']+=1;assert self.record(request)['exitCode']==1 and self.count()==3;self.mark('wrong-Operation-version-refuses-selection')
  f.c.admin.ok("CREATE FUNCTION pipeline_admission.selection_head_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced selection head fault' USING ERRCODE='23514'; END $$; CREATE TRIGGER selection_head_fault BEFORE INSERT OR UPDATE ON pipeline_admission.observation_selection_heads FOR EACH ROW EXECUTE FUNCTION pipeline_admission.selection_head_fault();")
  try:run=self.record(self.request(f));assert run['exitCode']==1 and not run['stdout'],run
  finally:f.c.admin.ok('DROP TRIGGER selection_head_fault ON pipeline_admission.observation_selection_heads; DROP FUNCTION pipeline_admission.selection_head_fault();')
  assert self.count()==3 and 'ERROR:  forced selection head fault' in self.stand.run(['docker','logs',self.stand.name]);self.mark('late-head-write-failure-rolls-back-immutable-selection-event')
  request=self.request(f);folder=self.observation_clients['controller'];config=json.loads((folder/'config.json').read_text());proxy=CommitLoss(self)
  try:
   config['Database'].update(Address='127.0.0.1',Port=proxy.port);(folder/'proxy.json').write_bytes(common.encoded(config));run=self.record(request,'proxy.json');assert proxy.committed.wait(3) and proxy.error is None,(run,proxy.error);assert run['exitCode']==1 and not run['stdout'],run
  finally:proxy.close()
  recorded=json.loads(f.c.controller.value(f"SELECT pipeline_api.read_observation_selection('{request['SelectionID']}');"));assert recorded['Version']==4 and self.count()==4;self.mark('actual-lost-COMMIT-reply-returns-no-receipt-and-recovers-by-stable-ID')
  # A queued issuer cannot pass the selected Attempt until the selection commits.
  request=self.request(f);handle=self.start(request,'locked');waiter=f.c.connect('opstore_controller');pid=int(waiter.value('SELECT pg_backend_pid();'));rid=str(uuid.uuid4())
  worker,outcome=m.outcome.finalize.start_call(waiter,f"SELECT nonce FROM pipeline_api.issue_observation_request('{rid}','{f.aid}','{resource}','deployment-read-v1','aprime-observation/v1',60000);")
  deadline=time.monotonic()+5
  while f.c.admin.value(f"SELECT cardinality(pg_blocking_pids({pid}));")=='0':assert time.monotonic()<deadline,'issuer not blocked by selection lock';time.sleep(.02)
  self.finish(handle,True);state,_=m.outcome.finalize.completed(worker,outcome);assert state=='00000' and self.count()==5,state;self.mark('locked-selection-serializes-new-issuance-until-COMMIT')
  self.capture(f,rid);request=self.request(f);handle=self.start(request)
  f.c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{self.captures[-1]['saved']['receipt']['verificationId']}','ed25519/dsse-v1','aprime-observation/v1','{self.captures[-1]['saved']['payloadDigest']}','{self.witness_key_digest}','invalid','conformance current invalid check','current-refusal','{self.bundle}');")
  self.finish(handle,False);assert self.count()==5;self.mark('new-invalid-check-after-Prepare-refuses-Record')
  self.capture(f,self.issue(f));request=self.request(f);handle=self.start(request);f.step('indeterminate',3);self.finish(handle,False);assert self.count()==5;self.mark('Attempt-state-CAS-change-after-Prepare-refuses-Record')
  for role in ('opstore_witness','opstore_controller','admit_worker_a'):
   session=f.c.connect(role)
   for table in ('observation_selections','observation_selection_heads'):session.expect('SELECT * FROM pipeline_admission.'+table+';','42501','permission denied','runtime read raw selection table')
  self.mark('new-selection-tables-have-no-direct-runtime-ACL')
  final=self.state(f);assert final['attempt']=='indeterminate' and final['operation']=='indeterminate' and final['uses']==['unused','use_authorized'] and final['holds']==1 and all(a['consumed']==1 and a['reserved']==0 for a in final['accounts']),final
  assert f.c.admin.value(f"SELECT count(*) FROM pipeline_audit.witness_finalizations WHERE attempt_id='{f.aid}';")=='0'
  events=self.kubernetes.audit();creates=[e for e in events if e.get('userAgent')=='aprime-executor/v1'];witness=[e for e in events if e.get('userAgent')=='aprime-observation-witness/v1']
  assert len(creates)==1 and creates[0]['verb']=='create' and creates[0]['responseStatus']['code']==201
  assert len(witness)==6 and all(e['verb']=='get' and e['requestURI']==kind.kube.TARGET for e in witness) and [e['responseStatus']['code'] for e in witness]==[200,404,404,404,404,404]
  pods=json.loads(self.kubernetes.kube('-n','test-ns','get','pods','-o','json'));assert not pods['items'];self.mark('no-terminal-proof-no-extra-Kubernetes-mutation-no-Pods')

 def close(self):
  for child in getattr(self,'children',[]):
   if child.poll() is None:child.terminate()
  return super().close()


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-observation-selection-') as tmp:
   suite=Suite(out,'golang:latest','postgres:latest',Path(tmp),'172.30.223.0/24',kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet='172.30.226.0/24')
   try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigests={name:common.digest((suite.binary/name).read_bytes()) for name in ('aprime-observation-select','fixture')})
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,processes=suite.processes,inspectionProcesses=getattr(suite,'inspect_processes',[]),selections=getattr(suite,'selections',[]),races=getattr(suite,'races',[]),captures=getattr(suite,'captures',[]),selectionRed=getattr(suite,'selection_red',[]),commands=suite.run.commands,sqlCommands=suite.stand.commands,sourceDigests=suite.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' selection cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
