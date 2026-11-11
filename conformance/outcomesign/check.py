#!/usr/bin/env python3
"""Owned PG/kind/OpenBao: exact frozen outcome -> real KMS -> verified envelope.

Only new 021 is installed. Runtime uses separate DB mTLS and restricted KMS
credentials, never operator/root/Witness keys. All resources are disposable;
proof currentness, COMMIT faults and contact counts are actual, not SQL labels.
"""
import argparse
import base64
import concurrent.futures
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import socket
import ssl
import tempfile
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
freeze=module('sign_freeze',ROOT/'conformance/outcomefreeze/check.py')
kms=module('sign_kms',ROOT/'conformance/outcomesign/kms.py')
common,kind,joined,m,q=freeze.common,freeze.kind,freeze.joined,freeze.m,freeze.q
MIGRATION=ROOT/'sql/operationstore/021_outcome_kms_signing.sql'
SIGNER='opstore_outcome_signer'


class CommitLoss(joined.CommitLoss):
 """Drop the nth actual PostgreSQL COMMIT completion, preserving earlier replies.

 Both front and backend use the exact signer DB certificate in the owned PKI.
 Marker loss is COMMIT 1; accepted-envelope loss is COMMIT 2 after actual Sign.
 """
 def __init__(self,suite,nth):self.nth=nth;super().__init__(suite)
 def serve(self):
  try:
   raw,_=self.listener.accept();raw.settimeout(25);assert self.exact(raw,8)==bytes.fromhex('0000000804d2162f');raw.sendall(b'S');p=self.suite.private
   server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.load_cert_chain(str(p/'database.pem'),str(p/'database.key'));server.load_verify_locations(str(p/'ca.pem'));server.verify_mode=ssl.CERT_REQUIRED
   front=server.wrap_socket(raw,server_side=True);self.connections.append(front)
   raw_back=socket.create_connection((self.suite.address,self.suite.port),timeout=25);raw_back.sendall(bytes.fromhex('0000000804d2162f'));assert self.exact(raw_back,1)==b'S'
   client=ssl.create_default_context(cafile=str(p/'ca.pem'));client.load_cert_chain(str(p/'signer-db.pem'),str(p/'signer-db.key'));back=client.wrap_socket(raw_back,server_hostname='db.fixture.test');self.connections.append(back)
   size=self.exact(front,4);back.sendall(size+self.exact(front,int.from_bytes(size,'big')-4))
   def forward():
    try:
     while True:
      head=self.exact(front,5);payload=self.exact(front,int.from_bytes(head[1:],'big')-4);back.sendall(head+payload)
    except (OSError,EOFError):pass
   threading.Thread(target=forward,daemon=True).start();commits=0
   while True:
    head=self.exact(back,5);payload=self.exact(back,int.from_bytes(head[1:],'big')-4)
    if head[:1]==b'C' and payload==b'COMMIT\x00':
     commits+=1
     if commits==self.nth:self.committed.set();break
    front.sendall(head+payload)
  except Exception as error:
   if not self.committed.is_set():self.error=str(error)
  finally:
   for conn in self.connections:
    try:conn.shutdown(socket.SHUT_RDWR)
    except OSError:pass
    conn.close()
   self.listener.close()


class Suite(freeze.Suite):
 """Own an actual KMS generated key, distinct signer LOGIN and exact receipts."""
 common_digest=staticmethod(common.digest)
 def use_build_cache(self,path):
  """Reuse only Go's content-addressed build cache, never runtime policy state.

   Actual Docker mounts remain in the command journal. This optional caller-owned
   cache contains no authority/config/credential and does not replace source pins.
  """
  path=path.resolve();path.mkdir(parents=True,exist_ok=True);original=self.run.container
  def container(mounts,args,**kwargs):
   return original([(path if target=='/cache' else source,target,readonly) for source,target,readonly in mounts],args,**kwargs)
  self.run.container=container
 def setup(self):
  self.transit=None;self.proxy=None;self.sign_processes=[];self.signed=[];self.sign_faults=[];self.flows=0
  super().setup();self.stand.script('release_template',MIGRATION.read_text())
  self.stand.script('postgres',f'CREATE ROLE {SIGNER} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT pipeline_controller,pipeline_outcome_signer TO {SIGNER};')
  self.stand.script('release_template',f"INSERT INTO pipeline_admission.observation_principals SELECT '{SIGNER}',oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='{SIGNER}';")
  self.cert('signer-db',SIGNER,'clientAuth')
  hba=self.stand.script('postgres','SHOW hba_file;').strip();path=self.private/'sign-hba.conf';path.write_text('local all all trust\n'+''.join('hostssl all '+role+' 0.0.0.0/0 cert\n' for role in ('admit_authorizer_a','admit_intake_a','admit_guard_a',joined.EXECUTOR,'opstore_controller','opstore_witness',SIGNER))+'host all all 0.0.0.0/0 reject\n');self.stand.run(['docker','cp',str(path),self.stand.name+':'+hba]);self.stand.script('postgres','SELECT pg_reload_conf();')
  self.transit=kms.Transit(self);self.transit.setup();self.proxy=kms.Proxy(self.transit);self.versions['openbao']=self.transit.info
  (self.private/'bao-outcome.pem').write_text(self.transit.public);self.openssl(['pkey','-pubin','-in','/sign/bao-outcome.pem','-outform','DER','-out','/sign/bao-outcome.der']);self.spki=(self.private/'bao-outcome.der').read_bytes();(self.out/'public/openbao-outcome.pem').write_text(self.transit.public)
  folder=self.temporary/'outcome-signer';folder.mkdir(mode=0o700);controller=self.observation_clients['controller']
  for filename in ('ca.pem','root.pem','trust.json','outcome-root.pem'):shutil.copyfile(controller/filename,folder/filename)
  for src,dst in (('signer-db.pem','db.pem'),('signer-db.key','db.key'),('kms-client.pem','kms.pem'),('kms-client.key','kms.key')):shutil.copyfile(self.private/src,folder/dst)
  token=folder/'kms-token';token.write_text(self.transit.token);token.chmod(0o600)
  config=json.loads((controller/'config.json').read_text());config['Database']['User']=SIGNER;(folder/'config.json').write_bytes(common.encoded(config));self.observation_clients['signer']=folder
  assert sorted(p.name for p in folder.glob('*.key'))==['db.key','kms.key'],'runtime mounted a signing/operator key'
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.temporary/'policy-cache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/aprime-outcome-sign','./cmd/aprime-outcome-sign'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  paths=[MIGRATION,Path(__file__),ROOT/'conformance/outcomesign/kms.py']+list((ROOT/'cmd/aprime-outcome-sign').glob('*.go'));self.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})
  self.mark('actual-UBI-OpenBao-TLS13-mTLS-server-generated-nonexportable-P256-key-and-no-export-rotate-admin-token')

 def authority_policy(self,*args,**kwargs):
  doc=super().authority_policy(*args,**kwargs);doc['keyRef']=kms.REFERENCE;return doc

 def issue(self,f,ttl=None):
  return super().issue(f,ttl if ttl is not None else getattr(self,'observation_ttl',60000))

 def configure(self,doc,frame):
  cfg=super().configure(doc,frame);folder=self.observation_clients['signer'];base=json.loads((folder/'config.json').read_text());cfg=copy.deepcopy(cfg);cfg['Observation']=base
  (folder/'outcome-authority.json').write_bytes(frame)
  cfg=dict(Freeze=cfg,KMS=dict(Endpoint=self.proxy.endpoint,ServerID=kms.SERVER_ID,Mount=kms.MOUNT,Key=kms.KEY,Version=1,TokenFile='/client/kms-token',TLS=dict(CAFile='/client/ca.pem',CertificateFile='/client/kms.pem',KeyFile='/client/kms.key',LeafSPKIDigest=self.transit.pin,ServerName='bao.fixture.test')))
  (folder/'sign-config.json').write_bytes(common.encoded(cfg));return cfg

 def frozen_case(self,name,rounds=3):
  f,request=self.terminal_case(name);self.flows+=1;doc=self.authority_policy();frame=self.install(f,doc);self.configure(doc,frame);run=self.freeze(request);assert run['exitCode']==0,run;frozen=self.read_frozen(f);f.c.connect(freeze.SECURITY).ok(f"SELECT pipeline_api.fund_outcome_signing('{f.aid}',{rounds});");request['CommandID']=str(uuid.uuid4());return f,request,frozen

 def sign_outcome(self,request,config=None):
  folder=self.observation_clients['signer'];name='sign-'+uuid.uuid4().hex+'.json';(folder/name).write_bytes(common.encoded(request))
  path='sign-config.json'
  if config is not None:path='sign-config-'+uuid.uuid4().hex+'.json';(folder/path).write_bytes(common.encoded(config))
  run=self.process_match('signer','/binary/aprime-outcome-sign','/client/'+path,'/client/'+name);self.sign_processes.append(dict(request=copy.deepcopy(request),process=run));return run

 def accounting(self,f):
  return json.loads(f.c.admin.value(f"SELECT jsonb_build_object('rounds',(SELECT rounds_used FROM pipeline_admission.outcome_signing_budgets WHERE attempt_id='{f.aid}'),'markers',(SELECT count(*) FROM pipeline_admission.outcome_signing_rounds WHERE attempt_id='{f.aid}'),'possibleContacts',(SELECT coalesce(sum(possible_contacts),0) FROM pipeline_admission.outcome_signing_rounds WHERE attempt_id='{f.aid}'),'accepted',(SELECT count(*) FROM pipeline_admission.outcome_attestations WHERE attempt_id='{f.aid}'),'events',(SELECT count(*) FROM pipeline_admission.outcome_attestation_events WHERE attempt_id='{f.aid}'));"))

 def accepted(self,f,run,frozen):
  assert run['exitCode']==0,run;result=json.loads(run['stdout']);envelope=base64.b64decode(result['Envelope']);assert result['EnvelopeDigest']==common.digest(envelope);frame=json.loads(envelope);payload=base64.b64decode(frame['payload']);assert payload==base64.b64decode(frozen['Payload']) and result['PayloadDigest']==common.digest(payload)
  pae=b'DSSEv1 28 application/vnd.in-toto+json '+str(len(payload)).encode()+b' '+payload;assert common.digest(pae)==frozen['SigningInputDigest']
  (self.private/'remote.pae').write_bytes(pae);(self.private/'remote.sig').write_bytes(base64.b64decode(frame['signatures'][0]['sig']));self.openssl(['dgst','-sha256','-verify','/sign/bao-outcome.pem','-signature','/sign/remote.sig','/sign/remote.pae'])
  historical=json.loads(f.c.connect(SIGNER).value(f"SELECT pipeline_api.read_outcome_attestation('{f.aid}');"));assert base64.b64decode(historical['Envelope'])==envelope
  assert self.accounting(f)['accepted']==self.accounting(f)['events']==1
  self.signed.append(dict(result=result,accounting=self.accounting(f)));(self.out/'public'/('envelope-'+str(len(self.signed))+'.json')).write_bytes(envelope);return result

 def refused(self,request,config=None):
  run=self.sign_outcome(request,config);assert run['exitCode']==1 and not run['stdout'],run;return run

 def wait_until_expired(self,f,until,remaining=0):
  deadline=time.monotonic()+12
  while f.c.admin.value(f"SELECT clock_timestamp()+({remaining}*interval '1 second')>={q(until)}::TIMESTAMPTZ;")!='t':
   assert time.monotonic()<deadline,'owned short proof did not expire on DB clock';time.sleep(.03)

 def cases(self):
  f,request,frozen=self.frozen_case('remote-sign');before=self.projection(f);start=self.proxy.reset()
  bad=copy.deepcopy(request);bad['Outcome']['Context']['Expected']['clientRequestID']='foreign-client';self.refused(bad);assert self.accounting(f)==dict(rounds=0,markers=0,possibleContacts=0,accepted=0,events=0) and len(self.proxy.calls)==start;self.mark('independent-CI-client-mismatch-refuses-before-marker-and-any-KMS-I-O')
  run=self.sign_outcome(request);result=self.accepted(f,run,frozen)
  calls=self.proxy.calls[start:];assert [c['method'] for c in calls]==['GET','POST'] and calls[1]['providerSigned'];profile=calls[1]['profile'];assert profile==dict(input=base64.b64encode(bytes.fromhex(frozen['SigningInputDigest'][7:])).decode(),key_version='1',hash_algorithm='sha2-256',prehashed=True,marshaling_algorithm='asn1'),profile
  assert self.accounting(f)==dict(rounds=1,markers=1,possibleContacts=2,accepted=1,events=1);self.mark('actual-Transit-signs-binary-exact-DSSE-PAE-digest-explicit-version-and-independent-OpenSSL-verifies-envelope')
  replay=self.accepted(f,self.sign_outcome(request),frozen);assert replay['Replayed'] and replay['Envelope']==result['Envelope'] and len(self.proxy.calls)==start+2 and before==self.projection(f);self.mark('canonical-accepted-envelope-replay-rechecks-current-proof-without-new-KMS-contact-or-state-transition')
  for role in ('opstore_controller','opstore_witness','opstore_security',joined.EXECUTOR):
   f.c.connect(role).expect(f"SELECT pipeline_api.begin_outcome_signature('{request['Outcome']['FinalizationID']}','{uuid.uuid4()}','{freeze.AUTHORITY}');",'42501','permission denied','foreign runtime started KMS round')
   f.c.connect(role).expect(f"SELECT pipeline_api.fund_outcome_signing('{f.aid}',3);",'42501','permission denied','runtime self-funded KMS')
  for table in ('outcome_signing_budgets','outcome_signing_rounds','outcome_attestations','outcome_attestation_events'):f.c.connect(SIGNER).expect('SELECT * FROM pipeline_admission.'+table+';','42501','permission denied','signer direct table access')
  for isolation in ('REPEATABLE READ','SERIALIZABLE'):
   signer=f.c.connect(SIGNER);signer.ok('BEGIN ISOLATION LEVEL '+isolation+';')
   try:signer.expect(f"SELECT pipeline_api.load_outcome_signing('{request['Outcome']['FinalizationID']}','{freeze.AUTHORITY}');",'22023','requires READ COMMITTED','signing stale snapshot accepted')
   finally:signer.ok('ROLLBACK;')
  self.mark('separate-signer-and-budget-capabilities-direct-ACL-and-current-RC-isolation-enforced')
  for change in (f"scope_id='{m.ad.SCOPE_B}'","role_oid='admit_guard_a'::regrole::OID"):
   f.c.admin.ok(f"UPDATE pipeline_admission.observation_principals SET {change} WHERE login='{SIGNER}';");start=self.proxy.reset()
   try:self.refused(request);assert len(self.proxy.calls)==start and self.accounting(f)['rounds']==1
   finally:f.c.admin.ok(f"UPDATE pipeline_admission.observation_principals SET scope_id='{m.ad.SCOPE_A}',role_oid='{SIGNER}'::regrole::OID WHERE login='{SIGNER}';")
  self.mark('actual-signer-mTLS-LOGIN-OID-and-enrolled-scope-cannot-be-replaced-by-group-membership')
  # Owner-only byte poison simulates forged DB labels while retaining a valid
  # frozen payload. Runtime must verify actual saved ECDSA, not accepted status.
  exact=base64.b64decode(result['Envelope']);bad=json.loads(exact);signature=bytearray(base64.b64decode(bad['signatures'][0]['sig']));signature[-1]^=1;bad['signatures'][0]['sig']=base64.b64encode(signature).decode();poison=common.encoded(bad)
  def replace_envelope(blob):
   f.c.admin.ok(f"ALTER TABLE pipeline_admission.outcome_attestations DISABLE TRIGGER immutable_outcome_signing; UPDATE pipeline_admission.outcome_attestations SET envelope=decode('{blob.hex()}','hex'),envelope_digest='{common.digest(blob)}' WHERE attempt_id='{f.aid}'; ALTER TABLE pipeline_admission.outcome_attestations ENABLE TRIGGER immutable_outcome_signing;")
  start=self.proxy.reset();replace_envelope(poison)
  try:self.refused(request);assert len(self.proxy.calls)==start and self.accounting(f)['rounds']==1
  finally:replace_envelope(exact)
  self.mark('forged-accepted-DB-label-and-correct-byte-hash-cannot-replace-actual-saved-ECDSA-verification')
  for fault in ('wrong-SPKI','bad-DER','wrong-version','lost-sign','read-only-token','late-audit'):
   f,request,frozen=self.frozen_case(fault);before=self.projection(f);start=self.proxy.reset(fault);cfg=None
   if fault=='read-only-token':
    folder=self.observation_clients['signer'];token=folder/'read-token';token.write_text(self.transit.read_token);token.chmod(0o600);cfg=json.loads((folder/'sign-config.json').read_text());cfg['KMS']['TokenFile']='/client/read-token'
   if fault=='late-audit':f.c.admin.ok("CREATE FUNCTION pipeline_admission.sign_audit_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced late signing audit fault' USING ERRCODE='23514'; END $$; CREATE TRIGGER sign_audit_fault BEFORE INSERT ON pipeline_admission.outcome_attestation_events FOR EACH ROW EXECUTE FUNCTION pipeline_admission.sign_audit_fault();")
   try:self.refused(request,cfg)
   finally:
    if fault=='late-audit':f.c.admin.ok('DROP TRIGGER sign_audit_fault ON pipeline_admission.outcome_attestation_events; DROP FUNCTION pipeline_admission.sign_audit_fault();')
   a=self.accounting(f);assert a==dict(rounds=1,markers=1,possibleContacts=2,accepted=0,events=0),a
   first=self.proxy.calls[start:];assert len(first)==(1 if fault=='wrong-SPKI' else 2)
   if fault=='read-only-token':assert first[-1]['status']==403
   elif fault!='wrong-SPKI':assert first[-1]['providerSigned']
   start2=self.proxy.reset();self.refused(request);assert len(self.proxy.calls)==start2
   request['CommandID']=str(uuid.uuid4());self.accepted(f,self.sign_outcome(request),frozen);assert self.accounting(f)==dict(rounds=2,markers=2,possibleContacts=4,accepted=1,events=1) and before==self.projection(f)
   retry=self.proxy.calls[start2:];assert retry[-1]['profile']['input']==base64.b64encode(bytes.fromhex(frozen['SigningInputDigest'][7:])).decode();assert self.read_frozen(f)['Payload']==frozen['Payload']
   self.mark('actual-'+fault+'-refuses-output-keeps-charge-and-explicit-retry-signs-SAME-frozen-PAE')
  for contact in (1,2,3):
   self.observation_ttl=10000
   try:f,request,frozen=self.frozen_case('expiry-'+str(contact))
   finally:self.observation_ttl=60000
   until=json.loads(base64.b64decode(frozen['Payload']))['predicate']['terminal']['Binding']['ValidUntil'];self.wait_until_expired(f,until,remaining=2)
   def expire(n):
    if n==contact:self.wait_until_expired(f,until)
   start=self.proxy.reset(hook=expire if contact<3 else None,response_hook=(lambda:self.wait_until_expired(f,until)) if contact==3 else None)
   self.refused(request);assert self.proxy.error is None,self.proxy.error;assert len(self.proxy.calls)==start+contact-1
   self.proxy.reset()
   assert self.accounting(f)==dict(rounds=1,markers=1,possibleContacts=2,accepted=0,events=0)
   self.refused(request);assert len(self.proxy.calls)==start+contact-1
   request['CommandID']=str(uuid.uuid4());self.refused(request);assert len(self.proxy.calls)==start+contact-1 and self.read_frozen(f)['Payload']==frozen['Payload']
   if contact==3:assert self.proxy.calls[-1]['providerSigned']
   self.mark('actual-DB-clock-proof-expiry-'+('in-TLS-handshake-'+str(contact)+'-prevents-next-HTTP-write' if contact<3 else 'after-real-Sign-prevents-envelope-acceptance'))
  f,request,frozen=self.frozen_case('contact-budget',rounds=1);start=self.proxy.reset('lost-sign');self.refused(request);assert len(self.proxy.calls)==start+2
  start=self.proxy.reset();request['CommandID']=str(uuid.uuid4());self.refused(request);assert len(self.proxy.calls)==start
  f.c.connect(freeze.SECURITY).expect(f"SELECT pipeline_api.fund_outcome_signing('{f.aid}',3);",'23514','cannot be reset','outcome budget reset after uncertain KMS reply');assert self.accounting(f)==dict(rounds=1,markers=1,possibleContacts=2,accepted=0,events=0)
  self.mark('actual-exhausted-KMS-contact-budget-cannot-be-refunded-reset-or-bypassed-by-new-command')
  for nth in (1,2):
   f,request,frozen=self.frozen_case('commit-loss-'+str(nth));start=self.proxy.reset();proxy=CommitLoss(self,nth);cfg=json.loads((self.observation_clients['signer']/'sign-config.json').read_text());cfg['Freeze']['Observation']['Database'].update(Address='127.0.0.1',Port=proxy.port)
   try:self.refused(request,cfg);assert proxy.committed.wait(3) and proxy.error is None,proxy.error
   finally:proxy.close()
   a=self.accounting(f);assert a==dict(rounds=1,markers=1,possibleContacts=2,accepted=nth-1,events=nth-1),a
   if nth==1:
    assert len(self.proxy.calls)==start;self.refused(request);assert len(self.proxy.calls)==start
    request['CommandID']=str(uuid.uuid4());self.accepted(f,self.sign_outcome(request),frozen);assert self.accounting(f)['rounds']==2
   else:
    assert len(self.proxy.calls)==start+2;result=self.accepted(f,self.sign_outcome(request),frozen);assert result['Replayed'] and len(self.proxy.calls)==start+2 and self.accounting(f)['rounds']==1
   self.mark('actual-lost-'+('marker' if nth==1 else 'accepted-envelope')+'-COMMIT-reply-does-not-authorize-repeated-KMS-I-O')
  f,request,frozen=self.frozen_case('concurrent-signers');other=copy.deepcopy(request);other['CommandID']=str(uuid.uuid4());start=self.proxy.reset('hold-sign')
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   a=pool.submit(self.sign_outcome,request);assert self.proxy.entered.wait(10),'first Sign did not reach real KMS';b=pool.submit(self.sign_outcome,other);deadline=time.monotonic()+5
   try:
    while int(f.c.admin.value(f"SELECT count(*) FROM pg_stat_activity WHERE datname='{f.c.database}' AND application_name='aprime-observation/v1' AND cardinality(pg_blocking_pids(pid))>0;"))<1:assert time.monotonic()<deadline,'second signer did not block on current parent';time.sleep(.02)
   finally:self.proxy.release.set()
   results=[self.accepted(f,h.result(),frozen) for h in (a,b)]
  assert results[0]['Envelope']==results[1]['Envelope'] and len(self.proxy.calls)==start+2 and sum(r['Replayed'] for r in results)==1;a=self.accounting(f);assert 1<=a['rounds']<=2 and a['markers']==a['rounds'] and a['possibleContacts']==2*a['rounds'] and a['accepted']==a['events']==1
  self.mark('actually-blocked-concurrent-signers-accept-one-exact-envelope-and-one-provider-Sign')
  f,request,frozen=self.frozen_case('revoke-during-KMS');doc=self.authority_policy(revision=2,epoch=10,status='revoked');frame=self.frame(doc);security=f.c.connect(freeze.SECURITY);start=self.proxy.reset('hold-sign')
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   signing=pool.submit(self.sign_outcome,request);assert self.proxy.entered.wait(10),'Sign pause missing';revoking=pool.submit(security.value,self.install_statement(doc,frame,1));deadline=time.monotonic()+5
   try:
    while int(f.c.admin.value(f"SELECT count(*) FROM pg_stat_activity WHERE datname='{f.c.database}' AND usename='{freeze.SECURITY}' AND cardinality(pg_blocking_pids(pid))>0;"))<1:assert time.monotonic()<deadline,'authority revocation did not wait on signing locks';time.sleep(.02)
    assert not revoking.done(),'revocation passed current signing locks'
   finally:self.proxy.release.set()
   result=self.accepted(f,signing.result(),frozen);assert revoking.result()=='2'
  self.proxy.reset();self.refused(request);assert len(self.proxy.calls)==start+2 and self.accounting(f)==dict(rounds=1,markers=1,possibleContacts=2,accepted=1,events=1);assert self.read_frozen(f)['Payload']==frozen['Payload'];historical=json.loads(f.c.connect(SIGNER).value(f"SELECT pipeline_api.read_outcome_attestation('{f.aid}');"));assert historical['Envelope'].replace('\n','')==result['Envelope']
  self.mark('actual-authority-revocation-waits-through-KMS-and-acceptance-COMMIT-then-refuses-new-use-with-history-retained')
  events=self.kubernetes.audit();creates=[e for e in events if e.get('userAgent')=='aprime-executor/v1'];gets=[e for e in events if e.get('userAgent')=='aprime-observation-witness/v1'];assert len(creates)==len(gets)==self.flows and all(e['verb']=='create' and e['responseStatus']['code']==201 for e in creates) and all(e['verb']=='get' and e['requestURI']==kind.kube.TARGET and e['responseStatus']['code']==404 for e in gets)
  assert not json.loads(self.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.mark('actual-Kubernetes-audit-no-signer-Kube-I-O-no-extra-Create-or-Pods')

 def close(self):
  clean=True
  try:
   if self.proxy:self.proxy.close()
   if self.transit:
    self.provider_audit=self.transit.audit();clean=self.transit.close()
  finally:clean=super().close() and clean
  return clean


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);parser.add_argument('--build-cache',type=Path);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-outcome-sign-') as tmp:
   suite=Suite(out,'golang:latest','postgres:latest',Path(tmp),'172.30.223.0/24',kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet='172.30.226.0/24')
   if args.build_cache:suite.use_build_cache(args.build_cache)
   try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigest=common.digest((suite.binary/'aprime-outcome-sign').read_bytes()))
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,signProcesses=suite.sign_processes,signed=suite.signed,signFaults=suite.sign_faults,kmsCalls=suite.proxy.calls if suite.proxy else [],providerAudit=getattr(suite,'provider_audit',[]),captures=getattr(suite,'captures',[]),frozen=getattr(suite,'frozen',[]),policies=getattr(suite,'policies',[]),commands=suite.run.commands,sqlCommands=suite.stand.commands,sourceDigests=suite.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' KMS/envelope cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
