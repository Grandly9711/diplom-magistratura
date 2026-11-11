#!/usr/bin/env python3
"""Owned PG/kind/KMS producer -> actual revoke -> signed deny -> public consumer.

Only 022 is new. Separate purpose-specific publisher mTLS/root-file mounts and
actual source LOGINs are used. Fault proxies drop actual COMMIT completions;
paused real service fixtures expose source races without production pause hooks.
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
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('publication_offline',ROOT/'conformance/outcomeverify/check.py')
offline=importlib.util.module_from_spec(spec);spec.loader.exec_module(offline)
common,producer=offline.common,offline.producer
q=producer.q
MIGRATION=ROOT/'sql/operationstore/022_trust_state_publication.sql'
PUB={'Outcome':'opstore_publish_outcome','Witness':'opstore_publish_witness'}
WSEC='opstore_witness_security'
ATTACKER='opstore_unenrolled_security'
RC_GUARD=" IF current_setting('transaction_isolation')<>'read committed' THEN\n  RAISE EXCEPTION 'trust state publication requires READ COMMITTED' USING ERRCODE='22023'; END IF;\n"


class NonRCContextAccepted(AssertionError):
 """Named semantic SQL failure; compile/setup errors cannot satisfy it."""


def require_rc_refusal(state):
 if state=='00000':raise NonRCContextAccepted('publisher-non-RC-context-accepted')
 assert state=='22023',('wrong isolation refusal',state)


class Lab(offline.Lab):
 """Compose the producer, retaining only public evidence outside temporary PKI.

  General audits and the older adversarial re-sign suite are not rerun here.
  Active snapshots are operator enrollment fixtures, never publisher output.
 """
 def __init__(self,*args):
  super().__init__(*args);self.publishers={};self.publications=[];self.races=[];self.faults=[];self.source_events=[];self.children=[];self.semantic_controls=[]
  inputs=[Path(__file__),MIGRATION]+list((ROOT/'cmd/aprime-trust-state-publish').glob('*.go'))+list((ROOT/'conformance/truststatepublish').rglob('*.go'))+[ROOT/'conformance/truststatepublish/mutate.py']
  self.p.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in inputs})

 def setup(self):
  p=self.p;p.setup();p.stand.script('release_template',MIGRATION.read_text())
  for role,group in [(r,'pipeline_trust_state_publisher') for r in PUB.values()]+[(WSEC,'pipeline_incident_responder'),(ATTACKER,'pipeline_incident_responder')]:
   p.stand.script('postgres',f'CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT {group} TO {role};')
  for group,role in PUB.items():p.cert('publish-'+group.lower(),role,'clientAuth')
  hba=p.stand.script('postgres','SHOW hba_file;').strip();path=p.private/'publication-hba.conf';path.write_text('local all all trust\n'+''.join('hostssl all '+role+' 0.0.0.0/0 cert\n' for role in ('admit_authorizer_a','admit_intake_a','admit_guard_a',producer.joined.EXECUTOR,'opstore_controller','opstore_witness',producer.SIGNER,*PUB.values()))+'host all all 0.0.0.0/0 reject\n');p.stand.run(['docker','cp',str(path),p.stand.name+':'+hba]);p.stand.script('postgres','SELECT pg_reload_conf();')
  # Build before event validity clocks start. Keep consumer binary mount alone.
  p.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.tmp/'policy-cache','/cache',False),(p.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-trust-state-publish','./conformance/truststatepublish/fixture'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  p.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.tmp/'policy-cache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/aprime-outcome-verify','./cmd/aprime-outcome-verify'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  f,request,frozen=p.frozen_case('trust-state-publication');self.flow=f;self.expected=copy.deepcopy(request['Outcome']);self.runtime=p.sign_outcome(request);assert self.runtime['exitCode']==0,self.runtime;self.envelope=base64.b64decode(json.loads(self.runtime['stdout'])['Envelope']);self.inputs=dict(independentExpected=copy.deepcopy(self.expected),producerFrozen=frozen,producerResult=json.loads(self.runtime['stdout']))
  folder=p.observation_clients['controller'];fc=json.loads((folder/'freeze-config.json').read_text());wc=json.loads((folder/'config.json').read_text());policy=p.policies[-1]['policy']
  for src,dst in (('outcome-root.pem','outcome-root.pem'),('root.pem','witness-root.pem'),('outcome-authority.json','authority.json'),('trust.json','witness-trust.json')):shutil.copyfile(folder/src,self.public/dst)
  p.openssl(['pkey','-pubin','-in','/sign/witness-root.pem','-outform','DER','-out','/sign/publication-root.der']);wroot=(p.private/'publication-root.der').read_bytes()[12:];assert len(wroot)==32
  wb=json.loads(base64.b64decode(json.loads((self.public/'witness-trust.json').read_bytes())['payload']));now_text=self.now();now=dt.datetime.fromisoformat(now_text.replace('Z','+00:00')).replace(microsecond=0)
  self.config=dict(AsOf=now_text,MaxSnapshotAgeMilliseconds=30000,MaxEvidenceAgeMilliseconds=300000,Scope=copy.deepcopy(wc['Scope']),Outcome=dict(AuthorityFile='/public/authority.json',StateFile='/public/outcome-state.json',RootPublicKey='/public/outcome-root.pem',Authority=copy.deepcopy(fc['Authority']['Anchor'])),Witness=dict(TrustFile='/public/witness-trust.json',TrustDigest=wc['TrustDigest'],StateFile='/public/witness-state.json',RootPublicKey='/public/witness-root.pem'))
  self.states={}
  for group,purpose,key_id,key_digest,bundle,epoch,root,key,sid in (
   ('Outcome','outcome_attestation',policy['keyID'],policy['publicKeyDigest'],fc['Authority']['Anchor']['BundleDigest'],policy['epoch'],fc['Authority']['Anchor']['RootKeyDigest'],'outcome-root','00000000-0000-0000-0000-00000000f001'),
   ('Witness','observation_witness',wb['keyId'],common.digest(base64.b64decode(wb['publicKey'])),wc['TrustDigest'],wb['epoch'],common.digest(wroot),'witness-root','00000000-0000-0000-0000-00000000f002')):
   state=dict(version=offline.STATE_VERSION,snapshotID=sid,controlDomainID=policy['controlDomainID'],scopeID=policy['scopeID'],scope=copy.deepcopy(wc['Scope']),purpose=purpose,epoch=epoch,revision=3,keyID=key_id,keyDigest=key_digest,bundleDigest=bundle,status='active',issuedAt=common.stamp(now),notBefore=common.stamp(now-dt.timedelta(seconds=1)),notAfter=common.stamp(now+dt.timedelta(seconds=30)))
   pin=self.seal_state(group.lower()+'-state.json',state,key);anchor=dict(SnapshotID=sid,ScopeID=policy['scopeID'],ControlDomainID=policy['controlDomainID'],Purpose=purpose,EnvelopeDigest=pin,RootKeyDigest=root,MinimumEpoch=epoch,MinimumRevision=3,RootNotBefore=fc['Authority']['Anchor']['RootNotBefore'],RootNotAfter=fc['Authority']['Anchor']['RootNotAfter']);self.config[group]['State']=anchor;self.states[group]=(state,key)
   authority=q(policy['authorityID'])+'::uuid' if group=='Outcome' else 'NULL'
   f.c.admin.ok(f"INSERT INTO pipeline_admission.trust_state_streams VALUES('{sid}','{policy['scopeID']}','{purpose}','{key_id}','{key_digest}','{bundle}','{root}',{authority},3,{epoch},{q(json.dumps(state))}::jsonb);INSERT INTO pipeline_admission.trust_state_heads VALUES('{sid}',3,FALSE);INSERT INTO pipeline_admission.trust_state_publishers SELECT '{PUB[group]}',oid,'{sid}' FROM pg_roles WHERE rolname='{PUB[group]}';")
   pf=self.tmp/('publisher-'+group.lower());pf.mkdir(mode=0o700);out=pf/'state';out.mkdir(mode=0o700)
   for src,dst in ((group.lower()+'-state.json','baseline.json'),(('authority.json' if group=='Outcome' else 'witness-trust.json'),'delegation.json'),(group.lower()+'-root.pem','root.pem')):shutil.copyfile(self.public/src,pf/dst)
   for src,dst in ((key+'.key','root.key'),('publish-'+group.lower()+'.pem','db.pem'),('publish-'+group.lower()+'.key','db.key'),('ca.pem','ca.pem')):shutil.copyfile(p.private/src,pf/dst)
   (pf/'root.key').chmod(0o600);(pf/'db.key').chmod(0o600)
   baseline=dict(State=state,Anchor=anchor,Envelope=base64.b64encode((pf/'baseline.json').read_bytes()).decode(),PayloadDigest='',Source=dict(Kind='',ID='',Actor='',Revision=0,ActorOID=0,RecordedAt='0001-01-01T00:00:00Z'))
   (out/'head.json').write_bytes(common.encoded(baseline));(out/'head.json').chmod(0o600);(out/'lock').touch(mode=0o600)
   database=copy.deepcopy(wc['Database']);database['User']=PUB[group];database['TLS'].update(CAFile='/publisher/ca.pem',CertificateFile='/publisher/db.pem',KeyFile='/publisher/db.key')
   config=dict(Anchor=anchor,AuthorityID=policy['authorityID'] if group=='Outcome' else '',RootPublicKey='/publisher/root.pem',RootPrivateKey='/publisher/root.key',BaselineFile='/publisher/baseline.json',DelegationFile='/publisher/delegation.json',OutputDirectory='/state',Database=database)
   (pf/'config.json').write_bytes(common.encoded(config));self.publishers[group]=dict(folder=pf,output=out,config=config)
  state=self.states['Witness'][0];f.c.admin.ok(f"INSERT INTO pipeline_admission.witness_state_operators SELECT '{WSEC}',oid,'{state['keyID']}' FROM pg_roles WHERE rolname='{WSEC}';")
  self.vector('before-revocation',ok=True);self.consume(self.cases[-1]);self.mark('actual-KMS-outcome-before-revocation-verified-by-public-network-none-consumer')

 def now(self):return self.flow.c.admin.value("SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"');")
 def consume(self,case):
  previous=self.config;self.config=json.loads((self.public/(case['name']+'-config.json')).read_bytes())
  try:return super().consume(case)
  finally:self.config=previous
 def sid(self,group):return self.states[group][0]['snapshotID']
 def command(self,group,config='config.json',stage=None):
  p=self.publishers[group];return ['docker','run','--rm']+(['-i'] if stage else [])+['--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label,'--mount',f'type=bind,src={p["folder"]},dst=/publisher,readonly','--mount',f'type=bind,src={p["output"]},dst=/state','--mount',f'type=bind,src={self.p.binary},dst=/binary,readonly',self.p.run.image,'/binary/'+('fixture' if stage else 'aprime-trust-state-publish'),'/publisher/'+config]+([stage] if stage else [])
 def publish(self,group,config=None,ok=True):
  filename='config.json'
  if config is not None:filename='override.json';(self.publishers[group]['folder']/filename).write_bytes(common.encoded(config))
  result=self.p.run.command(self.command(group,filename),timeout=25);self.publications.append(dict(group=group,process=result))
  if ok:
   assert result['exitCode']==0,result;pub=json.loads(result['stdout']);stored=json.loads((self.publishers[group]['output']/'head.json').read_bytes());assert stored==pub,'stdout differs from installed bundle';assert pub['State']['status'] in ('suspected','revoked') and pub['Anchor']['MinimumRevision']==pub['State']['revision'];self.verify_root(group,pub);return pub
  assert result['exitCode']==1 and not result['stdout'],result;return result
 def verify_root(self,group,pub):
  frame=json.loads(base64.b64decode(pub['Envelope']));payload=base64.b64decode(frame['payload']);assert frame['payloadType']==offline.STATE_TYPE and payload==offline.canonical(pub['State']);assert common.digest(base64.b64decode(pub['Envelope']))==pub['Anchor']['EnvelopeDigest']
  media=frame['payloadType'].encode();pae=b'DSSEv1 '+str(len(media)).encode()+b' '+media+b' '+str(len(payload)).encode()+b' '+payload;(self.p.private/'publish-check.pae').write_bytes(pae);(self.p.private/'publish-check.sig').write_bytes(base64.b64decode(frame['signatures'][0]['sig']));root='outcome-root.pem' if group=='Outcome' else 'witness-root.pem';self.p.openssl(['pkeyutl','-verify','-rawin','-pubin','-inkey','/sign/'+root,'-in','/sign/publish-check.pae','-sigfile','/sign/publish-check.sig'])
  target=self.out/'snapshots';target.mkdir(exist_ok=True);(target/(group.lower()+'-'+str(pub['State']['revision'])+'.json')).write_bytes(common.encoded(pub,True))
 def revoke(self,group,status='revoked'):
  f=self.flow
  if group=='Outcome':
   current=json.loads(f.c.admin.value(f"SELECT definition FROM pipeline_admission.outcome_authority_events WHERE authority_id='{producer.freeze.AUTHORITY}' ORDER BY revision DESC LIMIT 1;"));doc=self.p.authority_policy(revision=current['revision']+1,epoch=current['epoch']+1,status='revoked');frame=self.p.frame(doc);value=f.c.connect(producer.freeze.SECURITY).value(self.p.install_statement(doc,frame,current['revision']));assert value==str(doc['revision'])
  else:
   key=self.states[group][0]['keyID'];f.c.connect(WSEC).value(f"SELECT pipeline_security.revoke_witness_key('{key}','{status}','owned publication test','spoofed actor ignored');")
  source=json.loads(f.c.admin.value(f"SELECT row_to_json(e) FROM pipeline_admission.trust_state_outbox e WHERE snapshot_id='{self.sid(group)}' ORDER BY revision DESC LIMIT 1;"));self.source_events.append(dict(group=group,event=source));return source
 def current(self,group):return self.flow.c.connect(PUB[group]).value(f"SELECT pipeline_api.load_trust_state_publication('{self.sid(group)}');")
 def accounting(self,group):return self.flow.c.admin.value(f"SELECT (SELECT revision FROM pipeline_admission.trust_state_heads WHERE snapshot_id='{self.sid(group)}')||'|'||(SELECT count(*) FROM pipeline_admission.trust_state_outbox WHERE snapshot_id='{self.sid(group)}')||'|'||(SELECT count(*) FROM pipeline_admission.trust_state_payloads WHERE snapshot_id='{self.sid(group)}')||'|'||(SELECT count(*) FROM pipeline_admission.trust_state_publications WHERE snapshot_id='{self.sid(group)}');")
 def start(self,group,stage):
  command=self.command(group,stage=stage);child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.children.append(child);assert select.select([child.stdout],[],[],20)[0],'publisher fixture did not pause';line=child.stdout.readline();assert line and json.loads(line)['Stage']==stage,(line,child.stderr.read() if child.poll() is not None else '');return child,dict(group=group,stage=stage,command=command,paused=json.loads(line))
 def finish(self,handle,ok):
  child,record=handle;stdout,stderr=child.communicate('continue\n',timeout=25);self.children.remove(child);record.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.races.append(record);assert (child.returncode==0)==ok,record
  if not ok:assert not stdout,record
  return record

 def cases_live(self):
  f=self.flow
  for group in PUB:self.publish(group,ok=False)
  key=self.states['Witness'][0]['keyID'];s=f.c.connect(ATTACKER);s.expect(f"SELECT pipeline_security.revoke_witness_key('{key}','revoked','bad enrollment','{WSEC}');",'42501','enrolled Witness SecurityOperator denied','actor-ref-cannot-enroll');assert self.accounting('Witness')=='3|0|0|0'
  # Source mutation and outbox are one transaction, including late failure.
  f.c.admin.ok("CREATE FUNCTION public.fail_publication_outbox() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'owned late outbox failure';END $$;CREATE TRIGGER owned_outbox_fail AFTER INSERT ON pipeline_admission.trust_state_outbox FOR EACH ROW EXECUTE FUNCTION public.fail_publication_outbox();")
  f.c.connect(WSEC).expect(f"SELECT pipeline_security.revoke_witness_key('{key}','revoked','late failure','ignored');",'P0001','owned late outbox failure','outbox-atomic-rollback');assert f.c.admin.value(f"SELECT status FROM pipeline_security.witness_keys WHERE witness_key_id='{key}';")=='active' and self.accounting('Witness')=='3|0|0|0';f.c.admin.ok('DROP TRIGGER owned_outbox_fail ON pipeline_admission.trust_state_outbox;DROP FUNCTION public.fail_publication_outbox();');self.mark('actual-Witness-LOGIN-OID-enrollment-and-source-outbox-late-failure-rollback')
  for group in PUB:
   event=self.revoke(group,status='suspected' if group=='Witness' else 'revoked');current=json.loads(self.current(group));assert current['Envelope']=='' and current['Revision']==4
   if group=='Witness':
    f.c.admin.ok("CREATE FUNCTION public.fail_publication_accept() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'owned late acceptance failure';END $$;CREATE TRIGGER owned_accept_fail AFTER INSERT ON pipeline_admission.trust_state_publications FOR EACH ROW EXECUTE FUNCTION public.fail_publication_accept();")
    self.publish(group,ok=False);assert self.accounting(group)=='4|1|1|0';assert json.loads((self.publishers[group]['output']/'head.json').read_bytes())['State']['revision']==3;f.c.admin.ok('DROP TRIGGER owned_accept_fail ON pipeline_admission.trust_state_publications;DROP FUNCTION public.fail_publication_accept();');self.mark('actual-late-acceptance-failure-keeps-frozen-bytes-without-envelope-or-file-delivery')
   pub=self.publish(group);assert pub['State']['revision']==4 and pub['Source']['Actor']==(producer.freeze.SECURITY if group=='Outcome' else WSEC) and pub['Source']['ActorOID']>0 and pub['Source']['Revision']==event['source_revision'];assert pub['State']['bundleDigest']==self.states[group][0]['bundleDigest'];assert pub['State']['epoch']==(10 if group=='Outcome' else 1)
   again=self.publish(group);assert pub==again and self.accounting(group)=='4|1|1|1'
   # Positive control at the SAME external AsOf with old pins isolates the deny
   # status from candidate/freshness errors. New pins are adopted externally.
   config=copy.deepcopy(self.config);config['AsOf']=self.now();self.vector(group.lower()+'-old-pins',config=config,ok=True);self.consume(self.cases[-1]);config[group]['State']=pub['Anchor'];filename=group.lower()+'-published.json';(self.public/filename).write_bytes(base64.b64decode(pub['Envelope']));config[group]['StateFile']='/public/'+filename;self.vector(group.lower()+'-published-deny',config=config);self.consume(self.cases[-1]);self.mark('actual-'+group+'-revoke-root-signed-monotonic-file-and-offline-consumer-denial')
  self.revoke('Witness');pub=self.publish('Witness');assert pub['State']['revision']==5 and pub['State']['status']=='revoked';self.mark('actual-Witness-suspected-to-revoked-advances-revision-without-inventing-epoch-bump')
  f.c.connect(WSEC).expect(f"SELECT pipeline_security.revoke_witness_key('{key}','suspected','weaken','ignored');",'23514','cannot be weakened','revoked-to-suspected');assert self.accounting('Witness')=='5|2|2|2'
  # A prepared actual signature loses to a newly committed revocation event.
  self.revoke('Witness');h=self.start('Witness','signed');self.revoke('Witness');self.finish(h,False);assert self.accounting('Witness')=='7|4|3|2';pub=self.publish('Witness');assert pub['State']['revision']==7;self.mark('actual-signed-stale-revision-refused-after-new-SecurityOperator-event')
  self.revoke('Witness');h=self.start('Witness','delivery');security=f.c.connect(WSEC);pid=int(security.value('SELECT pg_backend_pid();'))
  with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
   future=pool.submit(security.value,f"SELECT pipeline_security.revoke_witness_key('{key}','revoked','queued event','ignored');")
   deadline=time.monotonic()+2
   while f.c.admin.value(f'SELECT cardinality(pg_blocking_pids({pid}));')=='0':assert time.monotonic()<deadline,'source event did not block';time.sleep(.01)
   self.finish(h,True);future.result()
  cur=json.loads(self.current('Witness'));assert cur['Revision']==9 and cur['Envelope']=='';self.publish('Witness');self.mark('actual-source-event-waits-through-locked-file-installation-then-invalidates-current-publication')
  # Fault proxy owns fixture PKI only and authenticates as the exact publisher.
  proxy_private=self.tmp/'publisher-proxy';proxy_private.mkdir(mode=0o700)
  for src,dst in (('ca.pem','ca.pem'),('database.pem','database.pem'),('database.key','database.key'),('publish-witness.pem','signer-db.pem'),('publish-witness.key','signer-db.key')):shutil.copyfile(self.p.private/src,proxy_private/dst)
  facade=SimpleNamespace(private=proxy_private,address=self.p.address,port=self.p.port)
  for nth in (1,2,3):
   self.revoke('Witness');before=json.loads((self.publishers['Witness']['output']/'head.json').read_bytes());proxy=producer.CommitLoss(facade,nth);cfg=copy.deepcopy(self.publishers['Witness']['config']);cfg['Database'].update(Address='127.0.0.1',Port=proxy.port)
   try:r=self.publish('Witness',config=cfg,ok=False);proxy.thread.join(3);assert proxy.committed.is_set() and not proxy.error,proxy.error
   finally:proxy.close()
   current=json.loads(self.current('Witness'));head=json.loads((self.publishers['Witness']['output']/'head.json').read_bytes());assert current['Payload'] and bool(current['Envelope'])==(nth>1)
   if nth<3:assert head==before
   else:assert head['State']['revision']==current['Revision']
   recovered=self.publish('Witness');assert recovered['State']['revision']==current['Revision']
   if nth>1:assert base64.b64decode(recovered['Envelope'])==base64.b64decode(current['Envelope'])
   self.faults.append(dict(nth=nth,observedBackendCommit=True,process=r,current=current,recovered=recovered));self.mark('actual-lost-'+str(nth)+'-publisher-COMMIT-no-success-and-exact-recovery')
  # SQL acceptance deliberately authenticates metadata only. A publisher DB
  # credential without a valid root signature can poison a row, never deliver it.
  self.revoke('Witness');before=(self.publishers['Witness']['output']/'head.json').read_bytes();h=self.start('Witness','signed');current=json.loads(self.current('Witness'));frame=common.encoded(dict(payloadType=offline.STATE_TYPE,payload=current['Payload'].replace('\n',''),signatures=[dict(sig=base64.b64encode(bytes(64)).decode())]));f.c.connect(PUB['Witness']).value(f"SELECT pipeline_api.accept_trust_state('{self.sid('Witness')}',decode('{frame.hex()}','hex'),'{common.digest(frame)}');");self.finish(h,False);self.publish('Witness',ok=False);assert (self.publishers['Witness']['output']/'head.json').read_bytes()==before;self.revoke('Witness');self.publish('Witness');self.mark('actual-SQL-accepted-invalid-root-signature-cannot-be-delivered-and-new-source-event-recovers')
  # Publisher has no source/KMS/effect authority or raw table mutation.
  pub=f.c.connect(PUB['Witness']);pub.expect(f"SELECT pipeline_security.revoke_witness_key('{key}','revoked','forbidden','ignored');",'42501','permission denied','publisher-cannot-revoke');pub.expect('UPDATE pipeline_admission.trust_state_heads SET revision=1;','42501','permission denied','publisher-cannot-reset-head')
  controller=f.c.connect('opstore_controller');controller.expect(f"SELECT pipeline_api.load_trust_state_publication('{self.sid('Witness')}');",'42501','permission denied','controller-cannot-publish')
  foreign=f.c.connect(PUB['Outcome']);foreign.expect(f"SELECT pipeline_api.load_trust_state_publication('{self.sid('Witness')}');",'42501','LOGIN/OID/stream denied','publisher-purpose-enrollment')
  def non_rc():
   pub.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;')
   try:return pub.call(f"SELECT pipeline_api.load_trust_state_publication('{self.sid('Witness')}');")[0]
   finally:pub.ok('ROLLBACK;')
  require_rc_refusal(non_rc())
  encoded=f.c.admin.value("SELECT replace(encode(convert_to(pg_get_functiondef('pipeline_admission.trust_state_context(uuid)'::regprocedure),'UTF8'),'base64'),E'\\n','');");original=base64.b64decode(encoded).decode();assert original.count(RC_GUARD)==1;mutant=original.replace(RC_GUARD,'',1);detected=False
  f.c.admin.ok(mutant+';')
  try:
   assert f.c.admin.value("SELECT position('requires READ COMMITTED' IN prosrc)=0 FROM pg_proc WHERE oid='pipeline_admission.trust_state_context(uuid)'::regprocedure;")=='t','mutant DDL not installed'
   state=non_rc()
   try:require_rc_refusal(state)
   except NonRCContextAccepted as error:detected=True;self.semantic_controls.append(dict(name='SQL-READ-COMMITTED',detected=True,sqlstate=state,diagnostic=str(error),sourceDigest=common.digest(original.encode()),mutantDigest=common.digest(mutant.encode())))
   assert detected,'SQL isolation mutant was not detected'
  finally:f.c.admin.ok(original+';')
  assert f.c.admin.value("SELECT position('requires READ COMMITTED' IN prosrc)>0 FROM pg_proc WHERE oid='pipeline_admission.trust_state_context(uuid)'::regprocedure;")=='t','original DDL not restored'
  require_rc_refusal(non_rc());self.mark('actual-non-RC-gateway-refusal-SQL-semantic-removal-detected-and-restored')
  # Reusing the enrolled name and certificate with a different role OID must
  # not inherit enrollment. Restore the original owned role after the probe.
  role=PUB['Witness'];old_oid=f.c.admin.value(f"SELECT oid FROM pg_roles WHERE rolname='{role}';");parked=role+'_parked'
  f.c.admin.ok(f'ALTER ROLE {role} RENAME TO {parked};CREATE ROLE {role} LOGIN;GRANT pipeline_trust_state_publisher TO {role};')
  try:
   assert f.c.admin.value(f"SELECT oid FROM pg_roles WHERE rolname='{role}';")!=old_oid;self.publish('Witness',ok=False)
  finally:f.c.admin.ok(f'DROP ROLE {role};ALTER ROLE {parked} RENAME TO {role};')
  self.publish('Witness');self.mark('actual-recreated-LOGIN-with-same-name-certificate-and-group-cannot-inherit-publisher-OID-enrollment')
  f.c.connect(WSEC).value("SELECT pipeline_security.rotate_witness_trust_bundle('sha256:"+'f'*64+"','unsupported rotation','ignored');");pub.expect(f"SELECT pipeline_api.load_trust_state_publication('{self.sid('Witness')}');",'23514','current deny event unavailable','rotation-blocks-publication');self.publish('Witness',ok=False);self.mark('actual-separated-role-purpose-enrollment-ACL-and-unsupported-rotation-fail-closed')
  self.revoke('Outcome');event=json.loads(self.current('Outcome'));remaining=dt.datetime.fromisoformat(event['NotAfter'].replace('Z','+00:00'))-dt.datetime.fromisoformat(self.now().replace('Z','+00:00'));time.sleep(max(0,remaining.total_seconds())+.1);self.publish('Outcome',ok=False);self.mark('actual-event-time-thirty-second-expiry-cannot-be-renewed-by-replay')
  events=self.p.kubernetes.audit();creates=[e for e in events if e.get('userAgent')=='aprime-executor/v1'];gets=[e for e in events if e.get('userAgent')=='aprime-observation-witness/v1'];assert len(creates)==len(gets)==1 and creates[0]['responseStatus']['code']==201 and gets[0]['responseStatus']['code']==404;assert not json.loads(self.p.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.mark('actual-producer-Create201-Witness404-no-publisher-Kube-I-O-and-no-Pods')
  self.close();self.mark('producer-closed-before-final-public-only-offline-denial')
  for case in self.cases:self.consume(case)

 def close(self):
  for child in self.children:
   if child.poll() is None:child.kill();child.communicate(timeout=5)
  self.children=[]
  return super().close()


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);parser.add_argument('--build-cache',type=Path);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);lab=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-trust-publication-') as tmp:
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.cases_live();report.update(passed=True,versions=lab.p.versions,binaryDigests={name:common.digest((lab.p.binary/name).read_bytes()) for name in ('aprime-trust-state-publish','fixture')})
   finally:report['cleanup']=lab.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if lab:report.update(checks=lab.checks,cases=lab.cases,processes=lab.processes,publications=lab.publications,races=lab.races,faults=lab.faults,sourceEvents=lab.source_events,semanticControls=lab.semantic_controls,inputs=lab.inputs,producerRuntime=getattr(lab,'runtime',None),providerAudit=getattr(lab.p,'provider_audit',[]),commands=lab.p.run.commands,sqlCommands=lab.p.stand.commands,sourceDigests=lab.p.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in lab.p.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' publication checks; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
