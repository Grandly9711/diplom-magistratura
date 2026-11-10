#!/usr/bin/env python3
"""Real qualified v2 KMS -> independent public offline and floor/head live consumers.

Compose the existing producer without overriding its fixture methods. Real-KMS
adversarial re-signatures are operator tests, not production marker issuance.
Only cached Docker assets; private credentials stay in the owned temporary tree.
"""
import argparse
import base64
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v);return v
producer=module('pod_consumer_producer',ROOT/'conformance/podoutcomesign/check.py')
common=producer.common
canonical=lambda v:json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
STATE_TYPE='application/vnd.aprime.offline-trust-state.v1+json'
STATE_VERSION='aprime-offline-trust-state/v1'
FLOOR_USER='pod_consumer_floor';RECOVERY_USER='pod_consumer_recovery';HEAD_USER='pod_consumer_head'


class Lab:
 """Own one real producer and public consumers, never a private-key mount to CI."""
 def __init__(self,out,tmp,args):
  self.out,self.tmp,self.args=out,tmp,args;self.closed=False;self.checks=[];self.processes=[];self.cases=[];self.resigns=[];self.inputs={};self.current_processes=[];self.current_states=[]
  self.p=producer.Suite(out,producer.kind.qualified.GO,producer.kind.qualified.PG,tmp,'172.30.225.0/24',kind=args.kind,kubectl=args.kubectl,subnet=args.kind_subnet,manifest=args.cilium_manifest,oci=args.oci_directory)
  self.public=out/'consumer';self.public.mkdir();self.live=tmp/'consumer-live';self.live.mkdir(mode=0o700);self.caches=tmp/'checkpoints';self.caches.mkdir(mode=0o700)
 def mark(self,name):self.checks.append(name);print(name+': PASS',flush=True)
 def seal(self,name,doc,key):
  frame,_=self.p.dsse(STATE_TYPE,canonical(doc),key);blob=common.encoded(frame);(self.public/name).write_bytes(blob);return common.digest(blob)
 def resign(self,payload,typ='application/vnd.in-toto+json'):
  t=typ.encode();pae=b'DSSEv1 '+str(len(t)).encode()+b' '+t+b' '+str(len(payload)).encode()+b' '+payload
  body=dict(input=base64.b64encode(hashlib.sha256(pae).digest()).decode(),key_version='1',hash_algorithm='sha2-256',prehashed=True,marshaling_algorithm='asn1')
  result=self.p.transit.require('POST','outcome-transit/sign/outcome/sha2-256',body,self.p.transit.token);signature=result['data']['signature'];assert signature.startswith('vault:v1:')
  raw=common.encoded(dict(payloadType=typ,payload=base64.b64encode(payload).decode(),signatures=[dict(keyid='untrusted-hint',sig=signature.removeprefix('vault:v1:'))]));self.resigns.append(dict(payloadDigest=common.digest(payload),PAEDigest=common.digest(pae),envelopeDigest=common.digest(raw),profile=body));return raw
 def vector(self,name,expected=None,config=None,envelope=None,ok=False):
  cfg=copy.deepcopy(config or self.config);e=copy.deepcopy(expected or self.expected);raw=envelope if envelope is not None else self.envelope
  for suffix,data in [('config.json',common.encoded(cfg)),('expected.json',common.encoded(e)),('envelope.json',raw)]: (self.public/(name+'-'+suffix)).write_bytes(data)
  self.cases.append(dict(name=name,ok=ok,configDigest=common.digest(common.encoded(cfg)),expectedDigest=common.digest(common.encoded(e)),envelopeDigest=common.digest(raw)))
 def prepare(self):
  """Provision one real producer/enrollment; callers add their own independent checks.

  No consumer failure scenario is skipped by setup: it calls this method then
  the original complete current/offline matrix. Other suites compose this
  preparation explicitly, without overriding producer fixture methods.
  """
  self.p.setup();self.enroll()
 def enroll(self):
  """Build/enroll after the owned producer is provisioned; no scenarios run here."""
  p=self.p
  p.run.checked_container([(ROOT,'/src',True),(ROOT/'tmp/security-tools/modcache','/modules',True),(ROOT/'tmp/security-tools/gocache','/cache',False),(p.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-pod-outcome-verify','./cmd/aprime-pod-outcome-current'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  self.configure_roles()
  f,request,frozen=p.frozen_case('v2-independent-consumer');self.f=f;self.request=request;self.expected=copy.deepcopy(request['Outcome']);self.expected['Pod']=copy.deepcopy(p.pod_expected)
  before=common.digest(common.encoded(self.expected));pc=json.loads((p.sign_client/'config.json').read_text());fc=json.loads((p.sign_client/'freeze-config.json').read_text());self.pc=pc;self.policy=copy.deepcopy(p.policies[-1]['policy'])
  self.runtime=p.sign_outcome(request);self.result=p.accepted(f,self.runtime,frozen);self.envelope=base64.b64decode(self.result['Envelope']);assert base64.b64decode(json.loads(self.envelope)['payload'])==base64.b64decode(frozen['Payload']) and before==common.digest(common.encoded(self.expected))
  self.inputs=dict(expectedBeforeEnvelope=before,independentExpected=copy.deepcopy(self.expected),producerResult=self.result,producerFrozen=frozen,producerAccounting=p.sign_accounting(f))
  for src,dest in [('outcome-root.pem','outcome-root.pem'),('root.pem','witness-root.pem'),('trust.json','witness-trust.json'),('outcome-authority.json','authority.json')]:shutil.copyfile(p.sign_client/src,self.public/dest)
  p.openssl(['pkey','-pubin','-inform','DER','-in','/sign/platform-root-v2.der','-out','/sign/consumer-platform-root.pem']);shutil.copyfile(p.private/'consumer-platform-root.pem',self.public/'platform-root.pem')
  p.openssl(['pkey','-pubin','-in','/sign/witness-root.pem','-outform','DER','-out','/sign/consumer-witness-root.der']);wroot=(p.private/'consumer-witness-root.der').read_bytes()[12:];assert len(wroot)==32
  bundle=json.loads(base64.b64decode(json.loads((self.public/'witness-trust.json').read_bytes())['payload']))
  text=f.c.admin.value("SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"');");now=dt.datetime.fromisoformat(text.replace('Z','+00:00')).replace(microsecond=0);self.now=now
  trust=dict(AsOf=text,MaxSnapshotAgeMilliseconds=30000,MaxEvidenceAgeMilliseconds=60000,Scope=copy.deepcopy(pc['Scope']),Outcome=dict(AuthorityFile='/public/authority.json',StateFile='/public/outcome-state.json',RootPublicKey='/public/outcome-root.pem',Authority=copy.deepcopy(fc['Authority']['Anchor'])),Witness=dict(TrustFile='/public/witness-trust.json',TrustDigest=pc['TrustDigest'],StateFile='/public/witness-state.json',RootPublicKey='/public/witness-root.pem'))
  self.config=dict(Version='aprime-pod-outcome-consumer/v2',Trust=trust,Qualification=dict(RootPublicKey='/public/platform-root.pem',Anchor=copy.deepcopy(pc['Qualification']['Anchor']),Expected=copy.deepcopy(pc['Qualification']['Expected'])))
  self.states={}
  for group,purpose,kid,kdigest,bdigest,epoch,rdigest,key,sid in [
   ('Outcome','outcome_attestation',self.policy['keyID'],self.policy['publicKeyDigest'],fc['Authority']['Anchor']['BundleDigest'],self.policy['epoch'],fc['Authority']['Anchor']['RootKeyDigest'],'pod-outcome-root','00000000-0000-0000-0000-00000000f001'),
   ('Witness','observation_witness',bundle['keyId'],common.digest(base64.b64decode(bundle['publicKey'])),pc['TrustDigest'],bundle['epoch'],common.digest(wroot),'witness-root','00000000-0000-0000-0000-00000000f002')]:
   doc=dict(version=STATE_VERSION,snapshotID=sid,controlDomainID=self.policy['controlDomainID'],scopeID=self.policy['scopeID'],scope=copy.deepcopy(pc['Scope']),purpose=purpose,epoch=epoch,revision=3,keyID=kid,keyDigest=kdigest,bundleDigest=bdigest,status='active',issuedAt=common.stamp(now),notBefore=common.stamp(now-dt.timedelta(seconds=1)),notAfter=common.stamp(now+dt.timedelta(seconds=30)))
   digest=self.seal(group.lower()+'-state.json',doc,key);trust[group]['State']=dict(SnapshotID=sid,ScopeID=self.policy['scopeID'],ControlDomainID=self.policy['controlDomainID'],Purpose=purpose,EnvelopeDigest=digest,RootKeyDigest=rdigest,MinimumEpoch=epoch,MinimumRevision=3,RootNotBefore=fc['Authority']['Anchor']['RootNotBefore'],RootNotAfter=fc['Authority']['Anchor']['RootNotAfter']);self.states[group]=(doc,key)
  self.p.floor.sql(f"INSERT INTO policy_head_core.principals SELECT rolname,oid,'{pc['Head']['EnrollmentID']}','executor_policy_v2_reader' FROM pg_roles WHERE rolname='{HEAD_USER}';")
  self.vector('valid',ok=True)
 def setup(self):
  self.prepare();p=self.p;f=self.f
  self.offline(self.cases[0]);self.current_cases();self.build_vectors()
  assert p.sign_accounting(f)==self.inputs['producerAccounting'],'consumer or operator re-sign changed runtime accounting'
  assert not list(self.public.glob('*.key'));self.mark('actual-v2-KMS-envelope-independent-CI-roots-and-no-producer-runtime-accounting-change')
 def configure_roles(self):
  p=self.p;p.floor.sql(f'CREATE ROLE {FLOOR_USER} LOGIN;GRANT aprime_floor_writer TO {FLOOR_USER};CREATE ROLE {RECOVERY_USER} LOGIN;GRANT aprime_floor_recovery TO {RECOVERY_USER};CREATE ROLE {HEAD_USER} LOGIN;GRANT aprime_policy_head_reader TO {HEAD_USER};')
  self.credentials={}
  for role in [FLOOR_USER,RECOVERY_USER,HEAD_USER]:
   p.key(role);(p.private/(role+'.ext')).write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=clientAuth\n');p.openssl(['req','-new','-key','/sign/'+role+'.key','-out','/sign/'+role+'.csr','-subj','/CN='+role]);p.openssl(['x509','-req','-in','/sign/'+role+'.csr','-CA','/sign/floor-ca.pem','-CAkey','/sign/floor-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/'+role+'.ext','-out','/sign/'+role+'.pem'])
   folder=self.tmp/role;folder.mkdir(mode=0o700)
   for src,dest in [('floor-ca.pem','ca.pem'),(role+'.pem','db.pem'),(role+'.key','db.key')]:shutil.copyfile(p.private/src,folder/dest)
   (folder/'db.key').chmod(0o600);self.credentials[role]=folder
 def connection(self,role,mount):
  p=self.p;return dict(Address=p.floor.address,Port=5432,Name='floor',User=role,TLS=dict(CAFile=mount+'/ca.pem',CertificateFile=mount+'/db.pem',KeyFile=mount+'/db.key',LeafSPKIDigest=p.floor.pin,ServerName='floor.fixture.test'))
 def checkpoint(self,name):
  folder=self.caches/name;folder.mkdir(mode=0o700);cid,eid=str(uuid.uuid4()),str(uuid.uuid4());h=dict(Version='aprime-consumer-checkpoint/v1',CheckpointID=cid,EnrollmentID=eid,Sequence=1,CheckedAt=common.stamp(self.now),OutcomeEnvelope=base64.b64encode((self.public/'outcome-state.json').read_bytes()).decode(),WitnessEnvelope=base64.b64encode((self.public/'witness-state.json').read_bytes()).decode());raw=canonical(h);digest=common.digest(raw)
  for filename,data in [('lock',b''),('head.json',raw)]:path=folder/filename;path.write_bytes(data);path.chmod(0o600)
  info=self.p.floor.info;svc,inc=info['service'],info['incarnation'];self.p.floor.sql(f"INSERT INTO floor_core.enrollments VALUES('{svc}','{inc}','{cid}','{eid}');INSERT INTO floor_core.history VALUES('{svc}','{inc}','{cid}','{eid}',1,decode('{raw.hex()}','hex'),'{digest}',clock_timestamp(),SESSION_USER,SESSION_USER::regrole::oid);INSERT INTO floor_core.heads VALUES('{svc}','{inc}','{cid}','{eid}',1);INSERT INTO floor_core.principals SELECT rolname,oid,'{svc}','{inc}','{cid}','{eid}',CASE rolname WHEN '{FLOOR_USER}' THEN 'writer' ELSE 'recovery' END FROM pg_roles WHERE rolname IN ('{FLOOR_USER}','{RECOVERY_USER}');")
  cfg=dict(Version='aprime-pod-outcome-current/v2',CheckpointDirectory='/checkpoint',Floor=dict(CheckpointID=cid,EnrollmentID=eid,Sequence=1,Digest=digest),Verification=copy.deepcopy(self.config),FloorAuthority=dict(ServiceID=svc,IncarnationID=inc,Database=self.connection(FLOOR_USER,'/floor-client')),HeadAuthority=dict(Pin=copy.deepcopy(self.pc['HeadPin']),Database=self.connection(HEAD_USER,'/head-client')));cfg['Verification']['Trust'].pop('AsOf');return folder,cfg,raw
 def current(self,name,action,folder,cfg,arg1='',arg2='',ok=True):
  tag=name+'-'+uuid.uuid4().hex;path=self.live/(tag+'.json');path.write_bytes(common.encoded(cfg));args=[action,'/live/'+path.name]+([arg1,arg2] if action!='recover' else []);role=cfg['FloorAuthority']['Database']['User'];command=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label]
  for src,dst,ro in [(self.public,'/public',True),(self.live,'/live',True),(self.p.binary,'/binary',True),(folder,'/checkpoint',False),(self.credentials[role],'/floor-client',True),(self.credentials[HEAD_USER],'/head-client',True)]:command+=['--mount',f'type=bind,src={src},dst={dst}'+(',readonly' if ro else '')]
  command+=[self.p.run.image,'/binary/aprime-pod-outcome-current',*args];r=self.p.run.command(command,timeout=45);self.current_processes.append(dict(name=name,action=action,config=copy.deepcopy(cfg),process=r));assert r['exitCode']==(0 if ok else 1),(name,r)
  if not ok:assert not r['stdout'] and r['stderr'],(name,r)
  else:
   result=json.loads(r['stdout'])
   if action=='verify':assert result['Outcome']['CISuccess'] is True and result['Outcome']['CurrentTrust'] is True and result['Outcome']['Ownership']=='unbound' and result['Outcome']['Identity']['attemptID']==self.expected['Pod']['Work']['AttemptID']
  return r
 def state(self,label,folder,cfg):
  remote=self.p.floor.snapshot(cfg['Floor']['CheckpointID'],cfg['Floor']['EnrollmentID']);local=json.loads((folder/'head.json').read_text());self.current_states.append(dict(label=label,remote=remote,local=local));return remote,local
 def offline(self,case):
  name=case['name'];cmd=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label,'--mount',f'type=bind,src={self.public},dst=/public,readonly','--mount',f'type=bind,src={self.p.binary},dst=/binary,readonly',self.p.run.image,'/binary/aprime-pod-outcome-verify','/public/'+name+'-config.json','/public/'+name+'-expected.json','/public/'+name+'-envelope.json'];r=self.p.run.command(cmd,timeout=25);self.processes.append(dict(case=copy.deepcopy(case),process=r));assert r['exitCode']==(0 if case['ok'] else 1),(name,r)
  if case['ok']:
   value=json.loads(r['stdout']);assert value['CISuccess'] is True and value['CurrentTrust'] is False and value['Ownership']=='unbound' and value['EffectHistory']=='unknown' and value['EnvelopeDigest']==case['envelopeDigest'] and value['Identity']['attemptID']==self.expected['Pod']['Work']['AttemptID']
  else:assert not r['stdout'] and r['stderr'],(name,r)
  return r
 def current_cases(self):
  p=self.p;folder,cfg,original=self.checkpoint('positive');self.current('current-positive','verify',folder,cfg,'/public/valid-expected.json','/public/valid-envelope.json');remote,local=self.state('positive-confirmed',folder,cfg);assert remote['sequence']==local['Sequence']==2
  bad=copy.deepcopy(self.expected);bad['Context']['Expected']['clientRequestID']='foreign-ci';bad['Context']['Intent']['request_key']='foreign-ci';(self.public/'foreign-current-expected.json').write_bytes(common.encoded(bad));self.current('current-foreign-CI','verify',folder,cfg,'/public/foreign-current-expected.json','/public/valid-envelope.json',ok=False)
  invalid=copy.deepcopy(cfg);invalid['Verification']['Trust']['AsOf']=self.config['Trust']['AsOf'];self.current('current-config-cannot-set-AsOf','verify',folder,invalid,'/public/valid-expected.json','/public/valid-envelope.json',ok=False)
  invalid=copy.deepcopy(cfg);invalid['FloorAuthority']['Database']['Port']=1;self.current('no-floor-no-offline-fallback','verify',folder,invalid,'/public/valid-expected.json','/public/valid-envelope.json',ok=False)
  assert self.p.floor.snapshot(cfg['Floor']['CheckpointID'],cfg['Floor']['EnrollmentID'])['sequence']==2;self.mark('actual-v2-current-exact-CI-time-and-mandatory-independent-floor')
  floor=p.floor.session(FLOOR_USER);head=p.floor.session(HEAD_USER)
  for sql in ['SELECT * FROM floor_core.heads;','SELECT * FROM policy_head_core.heads;','SET ROLE aprime_floor_owner;']:floor.expect(sql,'42501','permission denied','consumer floor identity got broad authority')
  head.expect('SELECT * FROM floor_core.heads;','42501','permission denied','head reader got floor capability');self.mark('actual-distinct-mTLS-floor-writer-recovery-head-reader-LOGIN-and-denied-raw-owner-grants')
  # Actual remote CAS COMMIT succeeds, while the TLS proxy withholds its reply.
  folder,uncertain,raw=self.checkpoint('uncertain');private=self.tmp/'floor-commit-loss';private.mkdir(mode=0o700)
  for src,dst in [(p.private/'floor-ca.pem','ca.pem'),(p.private/'floor-db.pem','database.pem'),(p.private/'floor-db.key','database.key'),(self.credentials[FLOOR_USER]/'db.pem','db-client.pem'),(self.credentials[FLOOR_USER]/'db.key','db-client.key')]:shutil.copyfile(src,private/dst)
  fault=module('pod_consumer_commit_fault',Path(__file__).with_name('fault.py'));proxy=fault.FloorCommitLoss(private,p.floor.address,'floor_api.advance')
  broken=copy.deepcopy(uncertain);broken['FloorAuthority']['Database'].update(Address='127.0.0.1',Port=proxy.port)
  try:self.current('lost-independent-floor-COMMIT','verify',folder,broken,'/public/valid-expected.json','/public/valid-envelope.json',ok=False);assert proxy.committed.wait(3) and not proxy.errors,proxy.errors
  finally:proxy.close()
  remote,local=self.state('lost-floor-COMMIT',folder,uncertain);assert remote['sequence']==2 and local['Sequence']==1
  self.current('uncertain-cache-cannot-verify-again','verify',folder,uncertain,'/public/valid-expected.json','/public/valid-envelope.json',ok=False);assert p.floor.snapshot(uncertain['Floor']['CheckpointID'],uncertain['Floor']['EnrollmentID'])['sequence']==2
  self.current('writer-cannot-recover','recover',folder,uncertain,ok=False)
  recovery=copy.deepcopy(uncertain);recovery['FloorAuthority']['Database']['User']=RECOVERY_USER;self.current('explicit-read-only-recovery','recover',folder,recovery);remote,local=self.state('recovered-exact-floor',folder,uncertain);assert remote['sequence']==local['Sequence']==2
  self.current('verify-after-confirmed-recovery','verify',folder,uncertain,'/public/valid-expected.json','/public/valid-envelope.json');self.mark('actual-floor-lost-COMMIT-zero-output-no-repeat-and-read-only-forward-recovery')
  folder,denycfg,raw=self.checkpoint('deny');doc,key=self.states['Outcome'];deny=copy.deepcopy(doc);deny.update(status='revoked',epoch=doc['epoch']+1,revision=doc['revision']+1,notBefore=doc['issuedAt']);pin=self.seal('outcome-deny-state.json',deny,key);blob=(self.public/'outcome-deny-state.json').read_bytes();(self.public/'outcome-deny-publication.json').write_bytes(common.encoded(dict(Envelope=base64.b64encode(blob).decode())))
  self.current('adopt-v2-outcome-deny','adopt',folder,denycfg,'outcome_attestation','/public/outcome-deny-publication.json');self.current('known-deny-refuses-current-success','verify',folder,denycfg,'/public/valid-expected.json','/public/valid-envelope.json',ok=False);self.state('deny-persisted',folder,denycfg)
  (folder/'head.json').write_bytes(raw);(folder/'head.json').chmod(0o600);self.current('restored-old-cache-cannot-clear-deny','verify',folder,denycfg,'/public/valid-expected.json','/public/valid-envelope.json',ok=False)
  recovery=copy.deepcopy(denycfg);recovery['FloorAuthority']['Database']['User']=RECOVERY_USER;self.current('restore-signed-deny-from-independent-floor','recover',folder,recovery);self.current('recovered-deny-remains-deny','verify',folder,denycfg,'/public/valid-expected.json','/public/valid-envelope.json',ok=False);remote,local=self.state('deny-recovered',folder,denycfg);assert remote['sequence']==local['Sequence']==2 and base64.b64decode(local['OutcomeEnvelope'])==blob
  self.mark('actual-v2-known-root-signed-deny-survives-old-config-local-rollback-and-recovery')
  p.revoke(self.f);self.current('fresh-head-revoked-no-current-success','verify',self.caches/'positive',cfg,'/public/valid-expected.json','/public/valid-envelope.json',ok=False);self.mark('actual-independent-head-revocation-refuses-valid-v2-signature')
  (self.public/'current-public-invalid.json').write_bytes(common.encoded(dict(Version='wrong-profile')))
 def build_vectors(self):
  p=self.p;original=json.loads(base64.b64decode(json.loads(self.envelope)['payload']))
  for fault in ['client','principal','revision','transport','attempt','plan','terminal-version','node','head','qualification','physical-cluster']:
   e=copy.deepcopy(self.expected)
   if fault=='client':e['Context']['Expected']['clientRequestID']='other-ci';e['Context']['Intent']['request_key']='other-ci'
   elif fault=='principal':e['Context']['Intent']['principal']='foreign-bot'
   elif fault=='revision':e['Context']['Expected']['sourceRevision']='b'*40
   elif fault=='transport':e['Context']['Expected']['transportProfile']='tor_onion_mtls';e['Context']['Intent']['transport']='tor_onion_mtls'
   elif fault=='attempt':e['Pod']['Work']['AttemptID']=str(uuid.uuid4())
   elif fault=='plan':e['PlanDigest']='sha256:'+'b'*64
   elif fault=='terminal-version':e['AttemptVersion']+=1
   elif fault=='node':e['Pod']['NodeName']='foreign-node'
   elif fault=='head':e['Pod']['Head']['Revision']+=1
   elif fault=='qualification':e['Pod']['Qualification']['revision']+=1
   elif fault=='physical-cluster':e['Context']['Expected']['clusterIdentity']='sha256:'+'b'*64
   self.vector('expected-'+fault,expected=e)
  for fault in ['subject','subjects','verdict','ownership','history','target','identity','plan','client','terminal-context','terminal-version','terminal-uid','terminal-expiry','nested-signature','foreign-Witness-attempt','unsafe-Pod','qualification-signature','issuedAt','v1-predicate','noncanonical','duplicate','unknown','non-JSON','wrong-type']:
   d=copy.deepcopy(original);v=d['predicate'];typ='application/vnd.in-toto+json'
   if fault=='subject':d['subject'][0]['digest']['sha256']='b'*64
   elif fault=='subjects':d['subject'].append(copy.deepcopy(d['subject'][0]))
   elif fault=='verdict':v['verdict']='reconciled_absent'
   elif fault=='ownership':v['ownership']='owned'
   elif fault=='history':v['effectHistory']='no_effect'
   elif fault=='target':v['target']['deployment']='foreign-app'
   elif fault=='identity':v['identity']['attemptID']=str(uuid.uuid4())
   elif fault=='plan':v['identity']['planDigest']='sha256:'+'b'*64
   elif fault=='client':v['request']['Expected']['clientRequestID']='other-ci';v['request']['Intent']['request_key']='other-ci'
   elif fault=='terminal-context':v['terminal']['Context']['Intent']['principal']='foreign-bot'
   elif fault=='terminal-version':v['terminal']['Version']+=1
   elif fault=='terminal-uid':v['terminal']['Binding']['PodUID']=str(uuid.uuid4())
   elif fault=='terminal-expiry':v['terminal']['Binding']['ValidUntil']=common.stamp(self.now+dt.timedelta(minutes=10))
   elif fault=='nested-signature':
    frame=json.loads(base64.b64decode(v['witness']['envelope']));sig=bytearray(base64.b64decode(frame['signatures'][0]['sig']));sig[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(sig).decode();raw=common.encoded(frame);v['witness']['envelope']=base64.b64encode(raw).decode();v['terminal']['Binding']['EnvelopeDigest']=common.digest(raw)
   elif fault in ('foreign-Witness-attempt','unsafe-Pod'):
    message=json.loads(base64.b64decode(v['witness']['payload']))
    if fault=='foreign-Witness-attempt':message['challenge']['identity']['attemptId']=str(uuid.uuid4())
    else:
     pod=json.loads(base64.b64decode(message['responses']['Pod']));pod['spec']['hostNetwork']=True;message['responses']['Pod']=base64.b64encode(canonical(pod)).decode()
    raw=canonical(message);frame,_=p.dsse('application/vnd.aprime.pod-observation.v1+json',raw,'witness-signing');env=common.encoded(frame);v['witness']['payload']=base64.b64encode(raw).decode();v['witness']['envelope']=base64.b64encode(env).decode();v['terminal']['Binding']['PayloadDigest']=common.digest(raw);v['terminal']['Binding']['EnvelopeDigest']=common.digest(env)
   elif fault=='qualification-signature':
    frame=json.loads(base64.b64decode(v['qualificationEnvelope']));sig=bytearray(base64.b64decode(frame['signatures'][0]['sig']));sig[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(sig).decode();v['qualificationEnvelope']=base64.b64encode(common.encoded(frame)).decode()
   elif fault=='issuedAt':v['issuedAt']=common.stamp(self.now+dt.timedelta(minutes=1))
   elif fault=='v1-predicate':d['predicateType']='https://example.invalid/aprime/verified-outcome/v1'
   elif fault=='wrong-type':typ='application/json'
   raw=canonical(d)
   if fault=='noncanonical':raw+=b' '
   elif fault=='duplicate':raw=raw.replace(b'"ownership":"unbound"',b'"ownership":"unbound","ownership":"unbound"',1)
   elif fault=='unknown':raw=raw.replace(b'"ownership":"unbound"',b'"ownership":"unbound","unchecked":true',1)
   elif fault=='non-JSON':raw=b'not JSON'
   self.vector('signed-'+fault,envelope=self.resign(raw,typ))
  for group,fault in [('Outcome','revoked'),('Witness','revoked'),('Outcome','stale'),('Witness','scope'),('Outcome','epoch'),('Witness','purpose'),('Outcome','floor')]:
   d,key=self.states[group];d=copy.deepcopy(d);cfg=copy.deepcopy(self.config)
   if fault=='revoked':d['status']='revoked'
   elif fault=='stale':d['issuedAt']=common.stamp(self.now-dt.timedelta(seconds=31));d['notBefore']=common.stamp(self.now-dt.timedelta(minutes=1))
   elif fault=='scope':d['scope']['Namespace']='foreign-ns'
   elif fault=='epoch':d['epoch']+=1
   elif fault=='purpose':d['purpose']='release_authority'
   elif fault=='floor':cfg['Trust'][group]['State']['MinimumRevision']+=1
   filename=group.lower()+'-'+fault+'-state.json';pin=self.seal(filename,d,key);cfg['Trust'][group]['StateFile']='/public/'+filename;cfg['Trust'][group]['State']['EnvelopeDigest']=pin;self.vector('state-'+group.lower()+'-'+fault,config=cfg)
  later=self.now+dt.timedelta(seconds=61);cfg=copy.deepcopy(self.config);cfg['Trust']['AsOf']=common.stamp(later)
  for group in ['Outcome','Witness']:
   d,key=self.states[group];d=copy.deepcopy(d);d.update(issuedAt=common.stamp(later),notBefore=common.stamp(later),notAfter=common.stamp(later+dt.timedelta(seconds=30)));name='later-'+group.lower()+'.json';cfg['Trust'][group]['State']['EnvelopeDigest']=self.seal(name,d,key);cfg['Trust'][group]['StateFile']='/public/'+name
  self.vector('old-proof-not-renewed-by-fresh-states',config=cfg)
  frame=json.loads(self.envelope);frame['signatures'][0]['keyid']='attacker-hint';self.vector('wire-key-hint',envelope=common.encoded(frame),ok=True)
  frame=json.loads(self.envelope);frame['signatures'][0]['sig']=base64.b64encode(b'accepted DB label is not ECDSA').decode();frame['accepted']=True;self.vector('false-DB-accepted-label',envelope=common.encoded(frame))
  for fault in ['version','AsOf','inline-root','unknown-field']:
   cfg=copy.deepcopy(self.config)
   if fault=='version':cfg['Version']='aprime-outcome-verify/v1'
   elif fault=='AsOf':cfg['Trust'].pop('AsOf')
   elif fault=='inline-root':cfg['Qualification']['Anchor']['PublicKey']='YWJj'
   elif fault=='unknown-field':cfg['Database']={'Address':'attacker'}
   self.vector('config-'+fault,config=cfg)
 def run(self):
  self.runtime_events=self.p.pod_events();self.runtime_creates=self.p.runtime_audit();assert len(self.runtime_events)==8 and len(self.runtime_creates)==1
  first=self.processes[0]['process']['stdout'];self.close();self.mark('producer-OperationStore-kind-KMS-and-independent-floor-head-closed-before-offline-matrix')
  for case in self.cases:self.offline(case)
  assert self.processes[1]['process']['stdout']==first;self.mark('public-only-network-none-offline-replay-identical-after-all-services-close')
 def close(self):
  if not self.closed:self.cleanup=self.p.close();self.closed=True
  assert self.cleanup,'mandatory producer cleanup failed';return self.cleanup


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 for n in ['output','kind','kubectl','cilium-manifest','oci-directory']:parser.add_argument('--'+n,type=Path,required=True)
 parser.add_argument('--kind-subnet',required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);lab=None
 def pins():
  paths=[p for name in ['cmd','internal','conformance','sql','scripts'] for p in (ROOT/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]+list(ROOT.glob('*.go'))+[ROOT/'go.mod',ROOT/'go.sum',ROOT/'k8s/jenkins/admission.json',ROOT/'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py',args.kind.resolve(),args.kubectl.resolve(),args.cilium_manifest.resolve()]
  return {str(p.resolve()):common.digest(p.read_bytes())for p in sorted(set(paths))}
 report=dict(passed=False,cleanup=False,sourceDigests=pins())
 try:
  private=ROOT/'tmp/security-runs';assert private.stat().st_mode&0o777==0o700
  with tempfile.TemporaryDirectory(prefix='pod-outcome-consumer-',dir=private)as tmp:
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.run();report.update(passed=True,versions=lab.p.versions,binaryDigests={p.name:common.digest(p.read_bytes())for p in lab.p.binary.iterdir()if p.is_file()})
   finally:report['cleanup']=lab.close()
 except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error))
 if lab:
  p=lab.p;report.update(checks=lab.checks,cases=lab.cases,processes=lab.processes,currentProcesses=lab.current_processes,currentStates=lab.current_states,adversarialOperatorKMSResigns=lab.resigns,inputs=lab.inputs,producerRuntime=getattr(lab,'runtime',None),producerChecks=p.checks,providerAudit=getattr(p,'provider_audit',[]),commands=p.run.commands,authorityCommands=p.floor.commands,authorityTranscript=p.floor.transcript,sqlSessions=[dict(name=c.name,transcript=c.transcript)for c in p.all_cases],apiAudit=getattr(lab,'runtime_events',[]),runtimeCreates=getattr(lab,'runtime_creates',[]),podProofs=p.pod_proofs,policies=p.policies,frozen=p.frozen,signed=p.signed,kmsCalls=p.proxy.calls if p.proxy else [])
 report['sourcesUnchanged']=report['sourceDigests']==pins();report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged'];(out/'report.json').write_bytes(common.encoded(report,True));print('PASS: independent v2 offline/current consumer' if report['passed'] else 'FAIL: v2 consumer or mandatory condition');return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
