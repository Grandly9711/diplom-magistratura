#!/usr/bin/env python3
"""Owned real Executor/Pod proof/freeze -> OpenBao UBI KMS -> exact v2 envelope.

Separate runtime signer/head/DB and restricted KMS credentials. Only cached
Docker assets; no outcome private key, root token or user cluster is exposed.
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
import shutil
import subprocess
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
freeze=module('pod_sign_freeze',ROOT/'conformance/podoutcome/check.py')
kms=module('pod_sign_kms',ROOT/'conformance/outcomesign/kms.py')
fault=module('pod_sign_fault',Path(__file__).with_name('fault.py'))
common,kind,joined,m,q=freeze.common,freeze.kind,freeze.joined,freeze.m,freeze.q
SIGNER='pod_outcome_signer'


class Suite(freeze.Suite):
 """Typed v2 runtime plus real nonexportable Transit key and sanitized audit."""
 def __init__(self,*args,**kwargs):
  super().__init__(*args,**kwargs);self.transit=None;self.proxy=None;self.sign_processes=[];self.signed=[];self.sign_states=[];self.sign_faults=[];self.sign_controls=[];self.flows=0

 def setup(self):
  super().setup();self.common_digest=common.digest
  self.transit=kms.Transit(self);self.transit.setup();self.proxy=kms.Proxy(self.transit)
  self.spki=base64.b64decode(''.join(line for line in self.transit.public.splitlines() if not line.startswith('-----')))
  (self.private/'bao-outcome.pem').write_text(self.transit.public);(self.out/'public/kms-outcome.pem').write_text(self.transit.public);self.versions['kms']=self.transit.info
  self.stand.script('postgres',f'CREATE ROLE {SIGNER} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT pipeline_pod_controller,pipeline_pod_outcome_signer TO {SIGNER};')
  privilege=f"has_function_privilege('{SIGNER}','pipeline_api.issue_pod_observation(uuid,uuid,uuid,uuid,bigint)','EXECUTE')"
  assert self.stand.script('release_template','SELECT '+privilege+';').strip()=='t','old inherited Controller privilege counterexample absent'
  self.stand.script('postgres',f'GRANT pipeline_pod_controller TO {SIGNER} WITH INHERIT FALSE, SET FALSE;')
  enrollment=json.loads(self.stand.script('release_template',f"SELECT json_build_object('member',pg_has_role('{SIGNER}','pipeline_pod_controller','MEMBER'),'inherit',pg_has_role('{SIGNER}','pipeline_pod_controller','USAGE'),'set',pg_has_role('{SIGNER}','pipeline_pod_controller','SET'),'issue',{privilege},'read',has_function_privilege('{SIGNER}','pipeline_api.read_current_pod_observation(uuid)','EXECUTE'),'clock',has_function_privilege('{SIGNER}','pipeline_api.pod_clock()','EXECUTE'));"))
  assert enrollment==dict(member=True,inherit=False,set=False,issue=False,read=False,clock=True),enrollment
  self.sign_controls.append(dict(name='Controller-membership',oldInheritedIssue=True,enrollment=enrollment))
  self.stand.script('release_template',f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='{SIGNER}';")
  self.cert('pod-signer-db',SIGNER,'clientAuth');hba=self.stand.script('postgres','SHOW hba_file;').strip();path=self.private/'signer-hba.conf'
  roles=['admit_authorizer_a','admit_intake_a','admit_guard_a',joined.EXECUTOR,'opstore_controller','opstore_witness',freeze.terminal.selected.pod.POD_LOGIN,freeze.terminal.selected.LOGIN,freeze.terminal.LOGIN,freeze.LOGIN,SIGNER]
  path.write_text('local all all trust\n'+''.join('hostssl all '+r+' 0.0.0.0/0 cert\n' for r in roles)+'host all all 0.0.0.0/0 reject\n');self.stand.run(['docker','cp',str(path),self.stand.name+':'+hba]);self.stand.script('postgres','SELECT pg_reload_conf();')
  self.sign_client=self.temporary/'v2-outcome-signer';self.sign_client.mkdir(mode=0o700)
  for src,dest in [('ca.pem','ca.pem'),('pod-signer-db.pem','db.pem'),('pod-signer-db.key','db.key'),('kms-client.pem','kms.pem'),('kms-client.key','kms.key'),('witness-root.pem','root.pem'),('pod-outcome-root.pem','outcome-root.pem')]:shutil.copyfile(self.private/src,self.sign_client/dest)
  (self.sign_client/'kms-token').write_text(self.transit.token);(self.sign_client/'kms-token').chmod(0o600);(self.sign_client/'trust.json').write_bytes((self.out/'public/witness-trust.json').read_bytes())
  assert sorted(p.name for p in self.sign_client.glob('*.key'))==['db.key','kms.key']
  self.floor.sql('CREATE ROLE pod_head_signer LOGIN;GRANT aprime_policy_head_reader TO pod_head_signer;');self.key('head-signer');(self.private/'head-signer.ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=clientAuth\n')
  self.openssl(['req','-new','-key','/sign/head-signer.key','-out','/sign/head-signer.csr','-subj','/CN=pod_head_signer']);self.openssl(['x509','-req','-in','/sign/head-signer.csr','-CA','/sign/floor-ca.pem','-CAkey','/sign/floor-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/head-signer.ext','-out','/sign/head-signer.pem'])
  self.sign_head=self.temporary/'signer-head';self.sign_head.mkdir(mode=0o700)
  for src,dest in [('floor-ca.pem','ca.pem'),('head-signer.pem','db.pem'),('head-signer.key','db.key')]:shutil.copyfile(self.private/src,self.sign_head/dest)
  self.run.checked_container([(ROOT,'/src',True),(ROOT/'tmp/security-tools/modcache','/modules',True),(ROOT/'tmp/security-tools/gocache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-pod-outcome-sign','./cmd/aprime-pod-attestation-read'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  src=(ROOT/'sql/operationstore/027_pod_outcome_freeze.sql').read_text();new=(ROOT/'sql/operationstore/028_pod_outcome_signing.sql').read_text()
  for name in ['pod_outcome_observation','pod_outcome_proof','pod_outcome_freeze_context']:
   def body(text,n):
    a=text.index('CREATE FUNCTION pipeline_admission.'+n+'(');return text[a:text.index('END $$;',a)+len('END $$;')]
   old=body(src,name)
   for a,b in [('pod_outcome_actor','pod_signing_actor'),('pod_outcome_observation','pod_signing_observation'),('pod_outcome_proof','pod_signing_proof'),('pod_outcome_freeze_context','pod_signing_freeze_context')]:old=old.replace(a,b)
   assert old==body(new,name.replace('pod_outcome','pod_signing'))
  self.mark('actual-UBI-Transit-nonexportable-P256-restricted-token-distinct-signer-and-literal027-read-rules')
  self.mark('actual-Controller-membership-keeps-enrollment-without-inherited-collection-or-SET-ROLE')

 def configure_pod(self,f,inputs):
  super().configure_pod(f,inputs);self.flows+=1;r=self.records[f.aid]
  self.floor.sql(f"INSERT INTO policy_head_core.principals SELECT rolname,oid,'{r['enrollment']}','executor_policy_v2_reader' FROM pg_roles WHERE rolname='pod_head_signer';")
  cfg=json.loads((self.outcome_client/'config.json').read_text());cfg['Database']['User']=SIGNER;cfg['Authority']['User']='pod_head_signer';(self.sign_client/'config.json').write_bytes(common.encoded(cfg));(self.sign_client/'retained.json').write_bytes(common.encoded(self.pod_expected));self.signer=f.c.connect(SIGNER)
  (self.out/'public'/('signer-'+f.aid+'-bootstrap.json')).write_bytes(common.encoded(dict(Config=cfg,Retained=self.pod_expected),True))

 def authority_policy(self,*args,**kwargs):
  doc=super().authority_policy(*args,**kwargs);doc['keyRef']=kms.REFERENCE;return doc

 def install(self,f,doc,key='pod-outcome-root'):
  frame=super().install(f,doc,key);outer=json.loads((self.outcome_client/'freeze-config.json').read_text());(self.sign_client/'freeze-config.json').write_bytes(common.encoded(outer));(self.sign_client/'outcome-authority.json').write_bytes(frame)
  cfg=dict(Version='aprime-pod-outcome-sign/v2',FreezeFile='/client/freeze-config.json',KMS=dict(Endpoint=self.proxy.endpoint,ServerID=kms.SERVER_ID,Mount=kms.MOUNT,Key=kms.KEY,Version=1,TokenFile='/client/kms-token',TLS=dict(CAFile='/client/ca.pem',CertificateFile='/client/kms.pem',KeyFile='/client/kms.key',LeafSPKIDigest=self.transit.pin,ServerName='bao.fixture.test')))
  (self.sign_client/'sign-config.json').write_bytes(common.encoded(cfg));return frame

 def sign_command(self,binary,*args):
  return ['docker','run','--rm','-i','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={self.sign_client},dst=/client,readonly','--mount',f'type=bind,src={self.sign_head},dst=/authority,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/'+binary,*args]

 def sign_outcome(self,request,ok=True,config=None):
  filename='sign-'+uuid.uuid4().hex+'.json';(self.sign_client/filename).write_bytes(common.encoded(request));path='sign-config.json'
  if config is not None:path='config-'+uuid.uuid4().hex+'.json';(self.sign_client/path).write_bytes(common.encoded(config))
  run=self.run.command(self.sign_command('aprime-pod-outcome-sign','/client/'+path,'/client/retained.json','/client/'+filename),timeout=45);self.sign_processes.append(dict(request=copy.deepcopy(request),process=run));assert run['exitCode']==(0 if ok else 1),run
  if not ok:assert not run['stdout'] and run['stderr'],run
  return run

 def frozen_case(self,label,rounds=3):
  if self.flows:self.kubernetes.absent()
  f,request=self.terminal_case(label);self.process_outcome(request);stored=self.historical(f);f.c.connect(freeze.SECURITY).ok(f"SELECT pipeline_api.fund_pod_outcome_signing('{f.aid}',{rounds});");request['CommandID']=str(uuid.uuid4());return f,request,stored

 def sign_accounting(self,f,label=None):
  value=json.loads(f.c.admin.value(f"SELECT jsonb_build_object('rounds',(SELECT rounds_used FROM pipeline_admission.pod_outcome_signing_budgets WHERE attempt_id='{f.aid}'),'markers',(SELECT count(*) FROM pipeline_admission.pod_outcome_signing_rounds WHERE attempt_id='{f.aid}'),'possibleContacts',(SELECT coalesce(sum(possible_contacts),0) FROM pipeline_admission.pod_outcome_signing_rounds WHERE attempt_id='{f.aid}'),'accepted',(SELECT count(*) FROM pipeline_admission.pod_outcome_attestations WHERE attempt_id='{f.aid}'),'events',(SELECT count(*) FROM pipeline_admission.pod_outcome_attestation_events WHERE attempt_id='{f.aid}'),'bindings',(SELECT count(*) FROM pipeline_core.resource_bindings),'legacyAttestations',(SELECT count(*) FROM pipeline_admission.outcome_attestations),'holds',(SELECT count(*) FROM aprime_gate.holds));"))
  assert value['bindings']==value['legacyAttestations']==0 and value['holds']==1
  if label:self.sign_states.append(dict(database=f.c.name,attempt=f.aid,label=label,value=value))
  return value

 def historical_envelope(self,f):
  run=self.run.command(self.sign_command('aprime-pod-attestation-read','/client/config.json',f.aid),timeout=40);assert run['exitCode']==0,run
  value=json.loads(run['stdout']);assert value['Historical'] is True;self.sign_processes.append(dict(historical=f.aid,process=run));return value['Attestation']

 def accepted(self,f,run,stored):
  result=json.loads(run['stdout']);envelope=base64.b64decode(result['Envelope']);frame=json.loads(envelope);payload=base64.b64decode(frame['payload']);assert payload==base64.b64decode(stored['Payload']) and common.digest(envelope)==result['EnvelopeDigest'] and common.digest(payload)==result['PayloadDigest']
  pae=b'DSSEv1 28 application/vnd.in-toto+json '+str(len(payload)).encode()+b' '+payload;assert common.digest(pae)==stored['SigningInputDigest'];(self.private/'signed.pae').write_bytes(pae);(self.private/'signed.der').write_bytes(base64.b64decode(frame['signatures'][0]['sig']));self.openssl(['dgst','-sha256','-verify','/sign/bao-outcome.pem','-signature','/sign/signed.der','/sign/signed.pae'])
  historical=self.historical_envelope(f);assert base64.b64decode(historical['Envelope'])==envelope
  state=self.sign_accounting(f);assert state['accepted']==state['events']==1;self.signed.append(dict(result=result,state=state));(self.out/'public'/('envelope-'+str(len(self.signed))+'.json')).write_bytes(envelope);return result

 def sign_sql_controls(self,f,request,stored):
  query=f"SELECT pipeline_api.load_pod_outcome_signing('{request['Outcome']['FinalizationID']}','{freeze.AUTHORITY}');"
  definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_admission.pod_signing_actor()'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
  anchor=" OR pg_has_role(SESSION_USER,'pipeline_pod_controller','USAGE') OR pg_has_role(SESSION_USER,'pipeline_pod_controller','SET')";assert definition.count(anchor)==1
  self.stand.script('postgres',f'GRANT pipeline_pod_controller TO {SIGNER} WITH INHERIT TRUE, SET FALSE;')
  try:
   self.signer.expect(query,'42501','signer capability denied','broad Controller signer accepted')
   f.c.admin.ok(definition.replace(anchor,''))
   try:
    try:self.signer.expect(query,'42501','signer capability denied','inherited-Controller-signer-was-accepted')
    except m.base.OracleFailure as error:
     assert str(error).startswith('inherited-Controller-signer-was-accepted:') and 'got 00000:' in str(error),error;self.sign_controls.append(dict(name='signer-membership',detected=True,diagnostic=str(error)))
    else:raise AssertionError('signer membership removal had no RED')
   finally:f.c.admin.ok(definition)
   self.signer.expect(query,'42501','signer capability denied','restored signer membership guard missing')
  finally:self.stand.script('postgres',f'GRANT pipeline_pod_controller TO {SIGNER} WITH INHERIT FALSE, SET FALSE;')
  self.stand.script('postgres',f'GRANT pipeline_pod_controller TO {SIGNER} WITH INHERIT FALSE, SET TRUE;')
  try:self.signer.expect(query,'42501','signer capability denied','SET-capable Controller signer accepted')
  finally:self.stand.script('postgres',f'GRANT pipeline_pod_controller TO {SIGNER} WITH INHERIT FALSE, SET FALSE;')
  frame=dict(payloadType='application/vnd.in-toto+json',payload=base64.b64encode(base64.b64decode(stored['Payload'])+b' ').decode(),signatures=[dict(keyid=freeze.KEY,sig=base64.b64encode(b'not P256 DER').decode())]);blob=common.encoded(frame)
  query=f"SELECT pipeline_api.accept_pod_outcome_envelope('{request['Outcome']['FinalizationID']}','{request['CommandID']}','{freeze.AUTHORITY}',decode('{blob.hex()}','hex'),'{common.digest(blob)}');"
  self.signer.expect(query,'23514','does not bind frozen payload','v2 SQL accepted another payload')
  definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.accept_pod_outcome_envelope(uuid,uuid,uuid,bytea,text)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
  anchor="decode(frame->>'payload','base64') IS DISTINCT FROM decode(info#>>'{frozen,Payload}','base64')";assert definition.count(anchor)==1
  f.c.admin.ok(definition.replace(anchor,'false'))
  try:
   try:self.signer.expect(query,'23514','does not bind frozen payload','foreign-v2-envelope-payload-was-accepted')
   except m.base.OracleFailure as error:
    assert str(error).startswith('foreign-v2-envelope-payload-was-accepted:') and 'got 00000:' in str(error),error;self.sign_controls.append(dict(name='exact-payload',detected=True,diagnostic=str(error)))
   else:raise AssertionError('v2 envelope payload removal had no RED')
  finally:f.c.admin.ok(definition)
  self.signer.expect(query,'23514','does not bind frozen payload','restored v2 payload guard missing')
  role='foreign_pod_signer';self.stand.script('postgres',f'CREATE ROLE {role} LOGIN;GRANT pipeline_pod_outcome_signer TO {role};GRANT pipeline_pod_controller TO {role} WITH INHERIT FALSE, SET FALSE;')
  f.c.admin.ok(f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_B}',NULL FROM pg_roles WHERE rolname='{role}';");foreign=f.c.connect(role);query=f"SELECT pipeline_api.read_pod_outcome_attestation('{f.aid}');"
  foreign.expect(query,'23514','not found in scope','foreign v2 signed history readable')
  definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.read_pod_outcome_attestation(uuid)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
  anchor='p.scope_id=actor.scope_id';assert definition.count(anchor)==1;f.c.admin.ok(definition.replace(anchor,'true'))
  try:
   try:foreign.expect(query,'23514','not found in scope','foreign-v2-attestation-history-was-readable')
   except m.base.OracleFailure as error:
    assert str(error).startswith('foreign-v2-attestation-history-was-readable:') and 'got 00000:' in str(error),error;self.sign_controls.append(dict(name='history-scope',detected=True,diagnostic=str(error)))
   else:raise AssertionError('v2 signed history scope removal had no RED')
  finally:f.c.admin.ok(definition)
  foreign.expect(query,'23514','not found in scope','restored v2 signed history scope missing');foreign.close()
  self.stand.script('postgres',f'DROP ROLE {role};CREATE ROLE {role} LOGIN;GRANT pipeline_pod_controller,pipeline_pod_outcome_signer TO {role};');foreign=f.c.connect(role);foreign.expect('SELECT pipeline_api.pod_clock();','42501','LOGIN/OID/purpose denied','recreated signer inherited enrollment')
  self.mark('actual-v2-payload-and-history-scope-SQL-removal-controls-with-restored-refusal-and-OID-recreation')

 def cases(self):
  f,request,stored=self.frozen_case('v2-real-KMS');start=self.proxy.reset();bad=copy.deepcopy(request);bad['Outcome']['Context']['Expected']['clientRequestID']='foreign';bad['Outcome']['Context']['Intent']['request_key']='foreign';self.sign_outcome(bad,False);assert self.sign_accounting(f)['rounds']==0 and len(self.proxy.calls)==start
  result=self.accepted(f,self.sign_outcome(request),stored);calls=self.proxy.calls[start:];assert [r['method'] for r in calls]==['GET','POST'] and calls[-1]['providerSigned'];assert calls[-1]['profile']==dict(input=base64.b64encode(bytes.fromhex(stored['SigningInputDigest'][7:])).decode(),key_version='1',hash_algorithm='sha2-256',prehashed=True,marshaling_algorithm='asn1')
  self.sign_accounting(f,'first-sign');self.mark('actual-v2-exact-PAE-provider-Sign-and-independent-OpenSSL-envelope-verification')
  replay=self.accepted(f,self.sign_outcome(request),stored);assert replay['Replayed'] and replay['Envelope']==result['Envelope'] and len(self.proxy.calls)==start+2;self.mark('current-verified-v2-replay-preserves-canonical-envelope-with-no-new-KMS-contact');self.sign_sql_controls(f,request,stored)
  for role in ['opstore_controller',freeze.LOGIN,freeze.terminal.LOGIN,freeze.terminal.selected.LOGIN,freeze.terminal.selected.pod.POD_LOGIN]:
   f.c.connect(role).expect(f"SELECT pipeline_api.begin_pod_outcome_signature('{request['Outcome']['FinalizationID']}','{uuid.uuid4()}','{freeze.AUTHORITY}');",'42501','permission denied','old role received v2 signer grant')
  for sql in ['SELECT * FROM pipeline_admission.pod_outcome_attestations;','SELECT pipeline_api.issue_pod_observation(NULL,NULL,NULL,NULL,0);','SELECT pipeline_api.read_current_pod_observation(NULL);','SET ROLE pipeline_pod_controller;',f"SELECT pipeline_api.freeze_pod_outcome('{request['Outcome']['FinalizationID']}','{uuid.uuid4()}','{freeze.AUTHORITY}',NULL,NULL,NULL);",f"SELECT pipeline_api.fund_pod_outcome_signing('{f.aid}',3);",f"SELECT pipeline_api.finalize_pod('{f.aid}','{{}}');"]:self.signer.expect(sql,'42501','permission denied','signer got raw/collection/SET/freeze/funding/terminal privilege')
  self.signer.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;');self.signer.expect(f"SELECT pipeline_api.load_pod_outcome_signing('{request['Outcome']['FinalizationID']}','{freeze.AUTHORITY}');",'25001','READ COMMITTED','signer accepted stale RC');self.signer.ok('ROLLBACK;');self.mark('actual-distinct-signer-no-freeze-fund-terminal-raw-DML-and-RC-refusals')
  for mode in ['wrong-SPKI','bad-DER','wrong-version','lost-sign','read-only-token','late-audit']:
   f,request,stored=self.frozen_case('v2-'+mode);start=self.proxy.reset(mode);cfg=None
   if mode=='read-only-token':
    token=self.sign_client/'read-token';token.write_text(self.transit.read_token);token.chmod(0o600);cfg=json.loads((self.sign_client/'sign-config.json').read_text());cfg['KMS']['TokenFile']='/client/read-token'
   if mode=='late-audit':f.c.admin.ok("CREATE FUNCTION pipeline_admission.pod_sign_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced v2 signing audit fault' USING ERRCODE='23514'; END $$;CREATE TRIGGER pod_sign_fault BEFORE INSERT ON pipeline_admission.pod_outcome_attestation_events FOR EACH ROW EXECUTE FUNCTION pipeline_admission.pod_sign_fault();")
   try:self.sign_outcome(request,False,cfg)
   finally:
    if mode=='late-audit':f.c.admin.ok('DROP TRIGGER pod_sign_fault ON pipeline_admission.pod_outcome_attestation_events;DROP FUNCTION pipeline_admission.pod_sign_fault();')
   a=self.sign_accounting(f,mode);assert [a[k] for k in ['rounds','markers','possibleContacts','accepted','events']]==[1,1,2,0,0]
   calls=self.proxy.calls[start:];assert len(calls)==(1 if mode=='wrong-SPKI' else 2)
   if mode=='read-only-token':assert calls[-1]['status']==403
   elif mode!='wrong-SPKI':assert calls[-1]['providerSigned']
   if mode=='late-audit':assert 'ERROR:  forced v2 signing audit fault' in self.stand.run(['docker','logs',self.stand.name])
   before=self.proxy.reset();self.sign_outcome(request,False);assert len(self.proxy.calls)==before;request['CommandID']=str(uuid.uuid4());self.accepted(f,self.sign_outcome(request),stored);assert self.sign_accounting(f)['rounds']==2 and self.proxy.calls[-1]['profile']['input']==base64.b64encode(bytes.fromhex(stored['SigningInputDigest'][7:])).decode();self.mark('actual-'+mode+'-retains-charge-zero-output-and-explicit-retry-signs-SAME-v2-PAE')
  f,request,stored=self.frozen_case('v2-budget',1);self.proxy.reset('lost-sign');self.sign_outcome(request,False);before=self.proxy.reset();request['CommandID']=str(uuid.uuid4());self.sign_outcome(request,False);assert len(self.proxy.calls)==before;f.c.connect(freeze.SECURITY).expect(f"SELECT pipeline_api.fund_pod_outcome_signing('{f.aid}',3);",'23514','cannot be reset','v2 budget reset');self.sign_accounting(f,'budget-exhausted');self.mark('actual-v2-budget-cannot-reset-refund-or-authorize-new-command-after-uncertainty')
  for needle in ['begin_pod_outcome_signature','accept_pod_outcome_envelope']:
   f,request,stored=self.frozen_case('v2-'+needle);before=self.proxy.reset();private=self.temporary/('fault-'+needle);private.mkdir(mode=0o700)
   for src,dest in [('ca.pem','ca.pem'),('database.pem','database.pem'),('database.key','database.key'),('pod-signer-db.pem','db-client.pem'),('pod-signer-db.key','db-client.key')]:shutil.copyfile(self.private/src,private/dest)
   proxy=fault.SigningCommitLoss(private,self.address,needle);pc=json.loads((self.sign_client/'config.json').read_text());pc['Database'].update(Address='127.0.0.1',Port=proxy.port);(self.sign_client/'proxy.json').write_bytes(common.encoded(pc));fc=json.loads((self.sign_client/'freeze-config.json').read_text());fc['ObservationFile']='/client/proxy.json';(self.sign_client/'freeze-proxy.json').write_bytes(common.encoded(fc));cfg=json.loads((self.sign_client/'sign-config.json').read_text());cfg['FreezeFile']='/client/freeze-proxy.json'
   try:self.sign_outcome(request,False,cfg);assert proxy.committed.wait(3) and not proxy.errors,proxy.errors
   finally:proxy.close()
   state=self.sign_accounting(f,needle);assert state['rounds']==state['markers']==1
   if needle.startswith('begin'):
    assert len(self.proxy.calls)==before and state['accepted']==state['events']==0;self.sign_outcome(request,False);assert len(self.proxy.calls)==before;request['CommandID']=str(uuid.uuid4());self.accepted(f,self.sign_outcome(request),stored)
   else:
    assert len(self.proxy.calls)==before+2 and state['accepted']==state['events']==1;self.historical_envelope(f);r=self.accepted(f,self.sign_outcome(request),stored);assert r['Replayed'] and len(self.proxy.calls)==before+2
   self.mark('actual-lost-'+needle+'-COMMIT-no-repeat-grant-and-stable-exact-envelope-recovery')
  f,request,stored=self.frozen_case('v2-concurrent');other=copy.deepcopy(request);other['CommandID']=str(uuid.uuid4());start=self.proxy.reset('hold-sign')
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   first=pool.submit(self.sign_outcome,request);assert self.proxy.entered.wait(12);second=pool.submit(self.sign_outcome,other);deadline=time.monotonic()+5
   try:
    while int(f.c.admin.value(f"SELECT count(*) FROM pg_stat_activity WHERE datname='{f.c.database}' AND usename='{SIGNER}' AND cardinality(pg_blocking_pids(pid))>0;"))<1:assert time.monotonic()<deadline,'second signer did not block';time.sleep(.03)
   finally:self.proxy.release.set()
   results=[self.accepted(f,p.result(),stored) for p in [first,second]]
  assert results[0]['Envelope']==results[1]['Envelope'] and len(self.proxy.calls)==start+2 and sum(v['Replayed'] for v in results)==1;self.sign_accounting(f,'concurrent');self.mark('actual-concurrent-v2-signers-block-and-accept-one-envelope-one-provider-Sign')
  for contact in [1,2,3]:
   f,request,stored=self.frozen_case('v2-head-revoke-'+str(contact));hook=(lambda n:self.revoke(f) if n==contact else None) if contact<3 else None;start=self.proxy.reset(hook=hook,response_hook=(lambda:self.revoke(f)) if contact==3 else None)
   self.sign_outcome(request,False);assert len(self.proxy.calls)==start+contact-1;state=self.sign_accounting(f,'head-revoke-'+str(contact));assert state['rounds']==1 and state['accepted']==state['events']==0
   self.proxy.reset();self.mark('actual-independent-head-revoke-'+str(contact)+'-prevents-next-write-or-envelope-acceptance')
  f,request,stored=self.frozen_case('v2-authority-revoke');doc=self.authority_policy(revision=2,epoch=10,status='revoked');frame,_=self.dsse('application/vnd.aprime.outcome-authority.v2+json',json.dumps(doc,separators=(',',':')).encode(),'pod-outcome-root');frame=common.encoded(frame);security=f.c.connect(freeze.SECURITY);start=self.proxy.reset('hold-sign')
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   signing=pool.submit(self.sign_outcome,request);assert self.proxy.entered.wait(12);revoking=pool.submit(security.value,self.install_sql(doc,frame,1));deadline=time.monotonic()+5
   try:
    while int(f.c.admin.value(f"SELECT count(*) FROM pg_stat_activity WHERE datname='{f.c.database}' AND usename='{freeze.SECURITY}' AND cardinality(pg_blocking_pids(pid))>0;"))<1:assert time.monotonic()<deadline,'revoker did not block';time.sleep(.03)
   finally:self.proxy.release.set()
   result=self.accepted(f,signing.result(),stored);assert revoking.result()=='2'
  self.proxy.reset();self.sign_outcome(request,False);assert len(self.proxy.calls)==start+2;self.historical_envelope(f);self.sign_accounting(f,'authority-revoked');self.mark('actual-v2-authority-revocation-waits-through-accept-COMMIT-then-blocks-use-with-history-retained')
  f,request,stored=self.frozen_case('v2-DB-accepted-poison');before=self.proxy.reset();cid=request['CommandID'];self.signer.value(f"SELECT pipeline_api.begin_pod_outcome_signature('{request['Outcome']['FinalizationID']}','{cid}','{freeze.AUTHORITY}');");frame=dict(payloadType='application/vnd.in-toto+json',payload=stored['Payload'],signatures=[dict(keyid=freeze.KEY,sig=base64.b64encode(b'not a P256 signature').decode())]);blob=common.encoded(frame)
  (self.out/'public/negative-DB-envelope.json').write_bytes(blob)
  raw=json.loads(self.signer.value(f"SELECT pipeline_api.accept_pod_outcome_envelope('{request['Outcome']['FinalizationID']}','{cid}','{freeze.AUTHORITY}',decode('{blob.hex()}','hex'),'{common.digest(blob)}');"));self.sign_outcome(request,False);assert len(self.proxy.calls)==before;self.sign_controls.append(dict(name='DB-only-fake-envelope',trustedOutcome=False,envelopeDigest=raw['EnvelopeDigest']));self.sign_accounting(f,'DB-only-fake-envelope');self.mark('actual-allowed-DB-accepted-envelope-with-correct-hash-cannot-waive-real-ECDSA')
  self.kubernetes.absent();f,_,sid=self.fresh_selected('v2-frozen-byte-poison');receipt=self.finalize(self.terminal_request(f,sid));request=self.expected_outcome(f,receipt);self.install(f,self.authority_policy());candidate=self.process_outcome(request,action='prepare')['Candidate'];payload=base64.b64decode(candidate['Payload'])+b' ';candidate.update(Payload=base64.b64encode(payload).decode(),PayloadDigest=common.digest(payload),SigningInputDigest=common.digest(b'DSSEv1 28 application/vnd.in-toto+json '+str(len(payload)).encode()+b' '+payload));self.outcome_login.value(self.direct(request,candidate));f.c.connect(freeze.SECURITY).ok(f"SELECT pipeline_api.fund_pod_outcome_signing('{f.aid}',3);");request['CommandID']=str(uuid.uuid4());before=self.proxy.reset();self.sign_outcome(request,False);state=self.sign_accounting(f,'DB-only-frozen-byte-poison');assert [state[k] for k in ['rounds','markers','possibleContacts','accepted','events']]==[0,0,0,0,0] and len(self.proxy.calls)==before;self.sign_controls.append(dict(name='DB-only-frozen-byte-poison',trustedOutcome=False,payloadDigest=candidate['PayloadDigest']));self.mark('actual-allowed-SQL-frozen-byte-poison-cannot-create-marker-or-contact-KMS')
  self.runtime_events=self.pod_events();self.runtime_creates=self.runtime_audit();assert len(self.runtime_events)==8*self.flows and len(self.runtime_creates)==self.flows
  self.mark('actual-running-Pod-path-no-signer-Kube-I-O-no-binding-refund-or-extra-effect')

 def close(self):
  clean=True
  try:
   if self.proxy:self.proxy.close()
   if self.transit:self.provider_audit=self.transit.audit();clean=self.transit.close()
  finally:clean=super().close() and clean
  return clean

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','kind','kubectl','cilium-manifest','oci-directory'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--kind-subnet',required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    def pins():
        paths=[p for name in ('cmd','internal','conformance','sql','scripts') for p in (ROOT/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        paths+=list(ROOT.glob('*.go'))+[ROOT/'go.mod',ROOT/'go.sum',ROOT/'k8s/jenkins/admission.json',ROOT/'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py',args.kind.resolve(),args.kubectl.resolve(),args.cilium_manifest.resolve()]
        return {str(p.resolve()):common.digest(p.read_bytes()) for p in sorted(set(paths))}
    report=dict(passed=False,cleanup=False,sourceDigests=pins(),terminalV2Enabled=True,externalOutcomeV2Enabled=False,activeBindingEnabled=False);suite=None;start=time.monotonic()
    try:
        private=ROOT/'tmp/security-runs';private.mkdir(mode=0o700,parents=True,exist_ok=True);assert private.stat().st_mode&0o777==0o700
        with tempfile.TemporaryDirectory(prefix='pod-outcome-kms-',dir=private) as tmp:
            suite=Suite(out,kind.qualified.GO,kind.qualified.PG,Path(tmp),'172.30.225.0/24',kind=args.kind,kubectl=args.kubectl,subnet=args.kind_subnet,manifest=args.cilium_manifest,oci=args.oci_directory)
            try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigests={p.name:common.digest(p.read_bytes()) for p in suite.binary.iterdir() if p.is_file()})
            finally:
                if suite.all_cases:
                    try:report['allPodAudit']=suite.pod_events()
                    except Exception as error:report['diagnosticsUnavailable']=type(error).__name__
                report['cleanup']=suite.close() is True
    except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error))
    if suite:report.update(signProcesses=suite.sign_processes,signed=suite.signed,signStates=suite.sign_states,signControls=suite.sign_controls,kmsCalls=suite.proxy.calls if suite.proxy else [],providerAudit=getattr(suite,'provider_audit',[]),flows=suite.flows,outcomeProcesses=suite.outcome_processes,outcomeRaces=suite.outcome_races,policies=suite.policies,frozen=suite.frozen,outcomeControls=suite.outcome_controls,outcomeStates=suite.outcome_states,checks=suite.checks,processes=suite.processes,podProcesses=suite.pod_processes,podProofs=suite.pod_proofs,selections=suite.selections,terminalProcesses=suite.terminal_processes,terminalRaces=suite.terminal_races,states=suite.states,receipts=suite.receipts,dbAssertions=suite.db_assertions,badCrypto=suite.bad_crypto,sqlControls=suite.terminal_controls,apiAudit=suite.runtime_events,runtimeCreates=getattr(suite,'runtime_creates',[]),commands=suite.run.commands,authorityCommands=suite.floor.commands,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-start;report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_bytes(common.encoded(report,True));print('PASS: v2 KMS envelope verified and committed; independent consumer/binding remain open' if report['passed'] else 'FAIL: Pod v2 signing or mandatory condition');return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
