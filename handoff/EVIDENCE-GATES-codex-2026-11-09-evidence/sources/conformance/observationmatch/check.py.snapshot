#!/usr/bin/env python3
"""Owned PG/kind: signed captured bodies, desired fields and latest-round refusal.

Uses the already qualified signed Executor Create fixture. Witness/Controller
are separate production binaries with distinct DB certificates and key mounts.
All outputs are nonterminal facts; 013 finalization prohibition stays enabled.
"""
import argparse
import base64
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('matching_policy',ROOT/'conformance/executorpolicy/check.py')
policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
common,kind,joined=policy.common,policy.kind,policy.joined
m,q=joined.m,joined.m.q
MIGRATION=ROOT/'sql/operationstore/016_observation_matching.sql'


class AcceptedBadEvidence(AssertionError):
 """Named semantic oracle; a setup/build error cannot demonstrate this failure."""


def require_refusal(run):
 if run['exitCode']==0:raise AcceptedBadEvidence('latest-round-refusal-missing')


class Suite(policy.Kubernetes):
 """Only owned explicit lab credentials, exact GETs and independently retained intent."""
 def dsse(self,payload_type,payload,key):
  data=payload_type.encode();pae=b'DSSEv1 '+str(len(data)).encode()+b' '+data+b' '+str(len(payload)).encode()+b' '+payload
  (self.private/'match.pae').write_bytes(pae);self.openssl(['pkeyutl','-sign','-rawin','-inkey','/sign/'+key+'.key','-in','/sign/match.pae','-out','/sign/match.sig'])
  signature=(self.private/'match.sig').read_bytes()
  return dict(payloadType=payload_type,payload=base64.b64encode(payload).decode(),signatures=[dict(keyid='untrusted-hint',sig=base64.b64encode(signature).decode())]),signature

 def setup(self):
  super().setup();self.captures=[];self.inspect_processes=[];self.semantic_red=[]
  self.stand.script('release_template',MIGRATION.read_text())
  self.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in [MIGRATION,Path(__file__)]+list((ROOT/'cmd/aprime-witness-capture').glob('*.go'))+list((ROOT/'cmd/aprime-observation-inspect').glob('*.go'))+list((ROOT/'cmd/aprime-observation-check').glob('*.go'))})
  self.key('witness-root');self.key('witness-signing');self.cert('witness-db','opstore_witness','clientAuth');self.cert('controller-db','opstore_controller','clientAuth')
  self.openssl(['pkey','-in','/sign/witness-signing.key','-pubout','-outform','DER','-out','/sign/witness.der']);public=(self.private/'witness.der').read_bytes()[12:];assert len(public)==32
  self.openssl(['pkey','-in','/sign/witness-root.key','-pubout','-out','/sign/witness-root.pem'])
  now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
  trust=dict(version='aprime-witness-trust/v1',keyId=m.base.KEY,purpose='observation_witness',publicKey=base64.b64encode(public).decode(),epoch=1,notBefore=common.stamp(now-dt.timedelta(hours=1)),notAfter=common.stamp(now+dt.timedelta(hours=1)))
  frame,_=self.dsse('application/vnd.aprime.witness-trust.v1+json',json.dumps(trust,separators=(',',':')).encode(),'witness-root');bundle=common.encoded(frame);self.bundle=common.digest(bundle);self.witness_key_digest=common.digest(public)
  (self.out/'public'/'witness-root.pem').write_bytes((self.private/'witness-root.pem').read_bytes());(self.out/'public'/'witness-trust.json').write_bytes(bundle)
  self.stand.script('release_template',f"UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest={q(self.bundle)}; UPDATE pipeline_security.witness_keys SET public_material_digest={q(self.witness_key_digest)} WHERE witness_key_id={q(m.base.KEY)}; INSERT INTO pipeline_admission.observation_principals SELECT 'opstore_witness',oid,'witness','{m.ad.SCOPE_A}','{m.base.KEY}' FROM pg_roles WHERE rolname='opstore_witness'; INSERT INTO pipeline_admission.observation_principals SELECT 'opstore_controller',oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='opstore_controller';")
  hba=self.stand.script('postgres','SHOW hba_file;').strip();file=self.private/'inspection-hba.conf';file.write_text('local all all trust\n'+''.join('hostssl all '+role+' 0.0.0.0/0 cert\n' for role in ('admit_authorizer_a','admit_intake_a','admit_guard_a',joined.EXECUTOR,'opstore_controller','opstore_witness'))+'host all all 0.0.0.0/0 reject\n');self.stand.run(['docker','cp',str(file),self.stand.name+':'+hba]);self.stand.script('postgres','SELECT pg_reload_conf();')
  self.observation_clients={}
  for purpose in ('witness','controller'):
   folder=self.temporary/('match-'+purpose);folder.mkdir(mode=0o700);self.observation_clients[purpose]=folder
   for src,dest in [('ca.pem','ca.pem'),(purpose+'-db.pem','db.pem'),(purpose+'-db.key','db.key'),('witness-root.pem','root.pem')]:shutil.copyfile(self.private/src,folder/dest)
   (folder/'trust.json').write_bytes(bundle)
   options=lambda ca,cert,key,pin,name:dict(CAFile='/client/'+ca,CertificateFile='/client/'+cert,KeyFile='/client/'+key,LeafSPKIDigest=pin,ServerName=name)
   cfg=dict(Purpose=purpose,Scope=dict(StoreID=joined.admission.STORE,ClusterID=joined.CLUSTER,Namespace='test-ns',Deployment='test-app',Container='app',EndpointDigest=common.digest(self.endpoint.encode()),LeafSPKIDigest=self.api_pin),TrustFile='/client/trust.json',TrustDigest=self.bundle,RootPublicKey='/client/root.pem',Database=dict(Address=self.address,Port=5432,Name='',User='opstore_'+purpose,TLS=options('ca.pem','db.pem','db.key',self.db_pin,'db.fixture.test')))
   if purpose=='witness':
    for src,dest in [('observe.pem','kube.pem'),('observe.key','kube.key'),('kube-ca.pem','kube-ca.pem'),('witness-signing.key','signing.key')]:shutil.copyfile(self.private/src,folder/dest)
    cfg.update(WitnessPrivateKey='/client/signing.key',Kubernetes=dict(Endpoint=self.endpoint,TLS=options('kube-ca.pem','kube.pem','kube.key',self.api_pin,self.kubernetes.server_name)))
   (folder/'config.json').write_bytes(common.encoded(cfg))
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.temporary/'policy-cache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-witness-capture','./cmd/aprime-observation-inspect','./cmd/aprime-observation-check'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')

 def process_match(self,purpose,binary,*args):
  folder=self.observation_clients[purpose]
  cmd=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={folder},dst=/client,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,binary,*args]
  result=self.run.command(cmd,timeout=45);self.inspect_processes.append(dict(purpose=purpose,**result));return result

 def issue(self,f,ttl=60000):
  rid=str(uuid.uuid4());f.c.controller.value(f"SELECT nonce FROM pipeline_api.issue_observation_request('{rid}','{f.aid}','{self.expected['ResourceID']}','deployment-read-v1','aprime-observation/v1',{ttl});");return rid

 def capture(self,f,rid):
  run=self.process_match('witness','/binary/aprime-witness-capture','/client/config.json',rid);assert run['exitCode']==0,run
  receipt=json.loads(run['stdout']);vid=receipt['VerificationID'];saved=json.loads(f.c.controller.value(f"SELECT pipeline_api.read_current_observation('{f.aid}');"));assert saved['saved']['receipt']['verificationId']==vid
  self.captures.append(saved);(self.out/'public'/('captured-'+str(saved['round'])+'.json')).write_bytes(common.encoded(saved,True));return vid,saved

 def inspect(self,expected=None):
  (self.observation_clients['controller']/'expected.json').write_bytes(common.encoded(expected or self.expected));return self.process_match('controller','/binary/aprime-observation-inspect','/client/config.json','/client/expected.json')

 def expect_result(self,desired,incarnation='unbound'):
  run=self.inspect();assert run['exitCode']==0,run;result=json.loads(run['stdout']);assert result['DesiredState']==desired and result['Incarnation']==incarnation and result['EffectHistory']=='unknown',result;return result

 def cases(self):
  self.kubernetes.absent();f,inputs=self.flow('captured-observation');cfg,trust=self.configuration(f,inputs);run,result=self.invoke(cfg,trust);assert run['exitCode']==0 and result['Response']['StatusCode']==201,run;self.charged(f);f.step('verifying',2)
  resource,target=f.c.admin.value(f"SELECT resource_id||'|'||target_digest FROM pipeline_core.effects WHERE effect_id='{f.eid}';").split('|')
  self.expected=dict(StoreID=joined.admission.STORE,OperationID=f.op,EffectID=f.eid,AttemptID=f.aid,ResourceID=resource,TargetDigest=target,TemplateDigest=common.digest(f.body),OwnerAnnotation='example.invalid/owner',OwnerRef=kind.kube.OWNER,ExpectedUID='',Template=base64.b64encode(f.body).decode())
  for purpose,folder in self.observation_clients.items():
   config=json.loads((folder/'config.json').read_text());config['Database']['Name']=f.c.database;(folder/'config.json').write_bytes(common.encoded(config));(self.out/'public'/('inspection-'+purpose+'-bootstrap.json')).write_bytes(common.encoded(config,True))
  (self.out/'public'/'independent-expected.json').write_bytes(common.encoded(self.expected,True))
  denied=self.process_match('controller','sh','-c','test ! -e /client/signing.key && test ! -e /client/kube.key');assert denied['exitCode']==0;self.mark('Controller-cannot-read-Witness-key-or-Kube-credential')
  rid=self.issue(f);vid,saved=self.capture(f,rid);self.expect_result('fields_match');old_uid=json.loads(base64.b64decode(saved['responseBody']))['metadata']['uid'];self.mark('actual-Create-independent-GET-signed-body-and-owned-fields-match-unbound')
  pending=self.issue(f);run=self.inspect();require_refusal(run)
  # Execute the same named oracle with only ordering reversed, then restore.
  text=MIGRATION.read_text();start=text.index('CREATE FUNCTION pipeline_api.read_current_observation(');end=text.index('END $$;',start)+len('END $$;');original=text[start:end].replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1);mutant=original.replace('ORDER BY ordinal DESC','ORDER BY ordinal ASC');assert mutant!=original
  f.c.admin.ok(mutant)
  try:
   bad=self.inspect()
   try:require_refusal(bad)
   except AcceptedBadEvidence as error:self.semantic_red.append(dict(name='latest-issued-order',detected=True,error=str(error),process=bad,mutant=mutant))
   else:raise AssertionError('ordering mutant did not trigger the named refusal oracle')
  finally:f.c.admin.ok(original)
  require_refusal(self.inspect());self.mark('latest-unanswered-blocks-older-match-and-ordering-mutant-detected')
  # Submit a wrong-key signed answer through the real Witness SQL gateway, then
  # forge valid through Controller's allowed API. Runtime must re-verify bytes.
  info=json.loads(f.c.witness.value(f"SELECT pipeline_api.load_observation_context('{pending}','{m.base.KEY}');"));message=json.loads(base64.b64decode(saved['saved']['payload']));challenge=message['challenge']
  for key,value in info['challenge'].items():
   if key in ('issuedAt','expiresAt'):value=dt.datetime.fromisoformat(value.replace('Z','+00:00')).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.')+'Z'
   challenge[key]=value
  payload=json.dumps(message,separators=(',',':')).encode();envelope,sig=self.dsse('application/vnd.aprime.observation.v1+json',payload,'issuer');envelope=common.encoded(envelope);bad_vid,bad_eid=str(uuid.uuid4()),str(uuid.uuid4());body=base64.b64decode(saved['responseBody']);n=message['snapshot']
  args=[q(pending),q(m.base.KEY),q(bad_vid),q(bad_eid),q(challenge['nonce']),q(n['presence']),q(n['uid']),q(n['resourceVersion']),q(n['responseDigest']),q(n['observedAt']),"decode('"+payload.hex()+"','hex')","decode('"+envelope.hex()+"','hex')",q(common.digest(sig)),"decode('"+body.hex()+"','hex')"]
  f.c.witness.ok('SELECT pipeline_api.submit_captured_observation('+','.join(args)+');')
  f.c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{bad_vid}','ed25519/dsse-v1','aprime-observation/v1','{common.digest(payload)}','{self.witness_key_digest}','valid',NULL,'hostile-controller-fixture','{self.bundle}');")
  require_refusal(self.inspect());self.mark('forged-valid-latest-wrong-signature-cannot-fall-back-to-old-match')
  self.capture(f,self.issue(f));self.expect_result('fields_match');self.mark('new-authenticated-round-recovers-without-reusing-old-proof')
  self.kubernetes.kube('-n','test-ns','patch','deployment','test-app','--type=merge','-p',json.dumps(dict(spec=dict(template=dict(spec=dict(containers=[dict(name='app',image='registry.example.test/foreign@'+joined.admission.ARTIFACT)]))))))
  self.capture(f,self.issue(f));self.expect_result('differs');self.mark('actual-signed-image-drift-is-not-a-match')
  self.kubernetes.absent();absent_vid,_=self.capture(f,self.issue(f));self.expect_result('currently_absent','absent');self.mark('actual-signed-404-never-means-historical-no-effect')
  # A real valid check still cannot bypass the existing collection finalizer ban.
  check=self.process_match('controller','/binary/aprime-observation-check','--config','/client/config.json','--verification',absent_vid);assert check['exitCode']==0,check
  before=f.c.admin.value(f"SELECT row_to_json(a) FROM pipeline_core.effect_attempts a WHERE attempt_id='{f.aid}';")
  f.c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{absent_vid}');",'23514','collection-only','matching collection finalized')
  assert before==f.c.admin.value(f"SELECT row_to_json(a) FROM pipeline_core.effect_attempts a WHERE attempt_id='{f.aid}';");self.mark('real-valid-absence-still-cannot-finalize-collection-proof')
  self.kubernetes.kube('create','-f','-',data=json.dumps(kind.kube.body()));_,recreated=self.capture(f,self.issue(f));self.expect_result('fields_match');new_uid=json.loads(base64.b64decode(recreated['responseBody']))['metadata']['uid'];assert new_uid!=old_uid;self.mark('delete-recreate-matching-fields-remain-unbound-not-Create-causality')
  # Concurrent new issuance produces unique contiguous rounds; both pending.
  errors=[];ids=[str(uuid.uuid4()),str(uuid.uuid4())];sessions=[f.c.connect('opstore_controller') for _ in ids];barrier=threading.Barrier(2)
  def issue_parallel(session,rid):
   try:barrier.wait(timeout=5);session.value(f"SELECT nonce FROM pipeline_api.issue_observation_request('{rid}','{f.aid}','{resource}','deployment-read-v1','aprime-observation/v1',60000);")
   except Exception as error:errors.append(str(error))
  threads=[threading.Thread(target=issue_parallel,args=(session,rid)) for session,rid in zip(sessions,ids)]
  for thread in threads:thread.start()
  for thread in threads:thread.join(timeout=20)
  assert not errors and all(not thread.is_alive() for thread in threads),errors
  ordinals=f.c.admin.value(f"SELECT string_agg(ordinal::text,',' ORDER BY ordinal) FROM pipeline_admission.observation_rounds WHERE request_id IN ('{ids[0]}','{ids[1]}');");assert ordinals=='7,8',ordinals
  require_refusal(self.inspect());self.mark('concurrent-rounds-serialize-and-pending-head-never-falls-back')
  latest=f.c.admin.value(f"SELECT request_id FROM pipeline_admission.observation_rounds WHERE attempt_id='{f.aid}' ORDER BY ordinal DESC LIMIT 1;")
  counts="SELECT (SELECT count(*) FROM pipeline_admission.observation_bodies)||'|'||(SELECT count(*) FROM pipeline_admission.signed_observations)||'|'||(SELECT count(*) FROM pipeline_audit.observation_request_answers)||'|'||(SELECT count(*) FROM pipeline_audit.evidence_objects);"
  before=f.c.admin.value(counts)
  f.c.admin.ok("CREATE FUNCTION pipeline_admission.match_body_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced body persistence fault' USING ERRCODE='23514'; END $$; CREATE TRIGGER match_body_fault BEFORE INSERT ON pipeline_admission.observation_bodies FOR EACH ROW EXECUTE FUNCTION pipeline_admission.match_body_fault();")
  try:
   failed=self.process_match('witness','/binary/aprime-witness-capture','/client/config.json',latest);assert failed['exitCode']==1 and not failed['stdout'],failed
  finally:f.c.admin.ok('DROP TRIGGER match_body_fault ON pipeline_admission.observation_bodies; DROP FUNCTION pipeline_admission.match_body_fault();')
  assert before==f.c.admin.value(counts),'body persistence failure left partial signed answer/object'
  assert f.c.admin.value(f"SELECT count(*) FROM pipeline_audit.observation_request_answers WHERE observation_request_id='{latest}';")=='0'
  logs=self.stand.run(['docker','logs',self.stand.name]);assert 'ERROR:  forced body persistence fault' in logs,'missing actual late persistence fault in PostgreSQL log'
  self.mark('late-body-insert-failure-rolls-back-answer-signed-bytes-and-object')
  for role in ('opstore_witness','opstore_controller','admit_worker_a'):
   session=f.c.connect(role)
   session.expect('SELECT response_bytes FROM pipeline_admission.observation_bodies;','42501','permission denied','runtime read raw body table')
   session.expect("INSERT INTO pipeline_admission.observation_rounds VALUES(gen_random_uuid(),gen_random_uuid(),99);",'42501','permission denied','runtime forged ordering row')
  self.mark('new-tables-have-no-direct-runtime-ACL')
  pods=json.loads(self.kubernetes.kube('-n','test-ns','get','pods','-o','json'));assert not pods['items'];self.mark('zero-replica-profile-created-no-Pods')
  deadline=time.monotonic()+5
  while True:
   events=self.kubernetes.audit();witness=[e for e in events if e.get('userAgent')=='aprime-observation-witness/v1']
   if len(witness)==6:break
   assert len(witness)<6 and time.monotonic()<deadline,('unexpected Witness audit count',len(witness));time.sleep(.05)
  assert all(e['user']['username']==kind.kube.OBSERVE and e['verb']=='get' and e['requestURI']==kind.kube.TARGET for e in witness)
  assert [e['responseStatus']['code'] for e in witness]==[200,200,200,404,200,200]
  creates=[e for e in events if e.get('userAgent')=='aprime-executor/v1'];assert len(creates)==1 and creates[0]['responseStatus']['code']==201 and creates[0]['responseObject']['metadata']['uid']==old_uid
  self.mark('actual-audit-six-fresh-exact-Witness-GETs-and-one-runtime-Create')


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-observation-match-') as tmp:
   suite=Suite(out,'golang:latest','postgres:latest',Path(tmp),'172.30.223.0/24',kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet='172.30.226.0/24')
   try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions)
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,processes=suite.processes,inspectionProcesses=getattr(suite,'inspect_processes',[]),captures=getattr(suite,'captures',[]),semanticRed=getattr(suite,'semantic_red',[]),commands=suite.run.commands,sqlCommands=suite.stand.commands,sourceDigests=suite.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' captured observation cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
