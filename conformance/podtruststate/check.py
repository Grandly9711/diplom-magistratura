#!/usr/bin/env python3
"""Actual v2 SecurityOperator ->029 publisher ->mTLS feed ->fenced v2 consumer.

Compose one qualified real Executor/Witness/KMS producer. New source capture,
roles, RC locks and commit losses are actual PostgreSQL; transport reuses the
production feed. No image/dependency downloads or user cluster/credentials.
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
import socket
import subprocess
import tempfile
import time
import traceback
from types import SimpleNamespace
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v);return v
consumer=module('pod_state_consumer',ROOT/'conformance/podoutcomeverify/check.py')
commit=module('pod_state_publisher_commit',ROOT/'conformance/outcomesign/check.py')
floorfault=module('pod_state_floor_commit',ROOT/'conformance/podoutcomeverify/fault.py')
common=consumer.common
PUB={'Outcome':'pod_publish_outcome','Witness':'pod_publish_witness'}
WSEC='pod_witness_security';ATTACKER='pod_unenrolled_security'
SECURITY=consumer.producer.freeze.SECURITY
MIGRATION=ROOT/'sql/operationstore/029_pod_trust_state_publication.sql'
RC_GUARD=" IF current_setting('transaction_isolation')<>'read committed' THEN\n  RAISE EXCEPTION 'trust state publication requires READ COMMITTED' USING ERRCODE='22023'; END IF;\n"

class NonRCAccepted(AssertionError):
 """Named SQL semantic failure; setup/DDL/connection errors never detect it."""
def require_rc(state):
 if state=='00000':raise NonRCAccepted('pod-publisher-non-RC-context-accepted')
 assert state=='22023',('wrong RC refusal',state)
def port():
 with socket.socket()as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]

class Lab:
 """Own public feeds, separately scoped publishers, and actual floor recipients."""
 def __init__(self,out,tmp,args):
  self.c=consumer.Lab(out,tmp,args);self.p=self.c.p;self.out=out;self.tmp=tmp;self.public=self.c.public;self.checks=[];self.publishers={};self.publications=[];self.events=[];self.feeds={};self.feed_processes=[];self.fetches=[];self.faults=[];self.races=[];self.children=[];self.controls=[];self.closed=False
 def mark(self,name):self.checks.append(name);print(name+': PASS',flush=True)
 def build(self,args):
  p=self.p;p.run.checked_container([(ROOT,'/src',True),(ROOT/'tmp/security-tools/modcache','/modules',True),(ROOT/'tmp/security-tools/gocache','/cache',False),(p.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath',*args],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
 def setup(self):
  p=self.p;p.setup();assert p.stand.script('release_template',"SELECT to_regprocedure('pipeline_api.load_pod_trust_state_publication(uuid)') IS NOT NULL;").strip()=='t','base installer did not include029'
  for role,group in [(r,'pipeline_pod_trust_state_publisher')for r in PUB.values()]+[(WSEC,'pipeline_incident_responder'),(ATTACKER,'pipeline_incident_responder')]:p.stand.script('postgres',f'CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT {group} TO {role};')
  for group,role in PUB.items():p.cert('publish-'+group.lower(),role,'clientAuth')
  hba=p.stand.script('postgres','SHOW hba_file;').strip();path=p.private/'pod-publish-hba.conf';old=(p.private/'signer-hba.conf').read_text();path.write_text(old.replace('host all all 0.0.0.0/0 reject\n',''.join('hostssl all '+r+' 0.0.0.0/0 cert\n'for r in PUB.values())+'host all all 0.0.0.0/0 reject\n'));p.stand.run(['docker','cp',str(path),p.stand.name+':'+hba]);p.stand.script('postgres','SELECT pg_reload_conf();')
  self.build(['-o','/bin-out/','./cmd/aprime-pod-trust-state-publish','./cmd/aprime-pod-trust-state-fetch','./cmd/aprime-trust-state-serve'])
  self.build(['-o','/bin-out/pod-trust-fixture','./conformance/podtruststate/fixture'])
  self.prepare_feed_pki();self.c.enroll();self.f=self.c.f
  self.prepare_publishers()
  for group in PUB:self.start_feed(group)
  self.targets={name:self.c.checkpoint(name)for name in ['Outcome','Witness','unseen','uncertain']}
  folder,cfg,_=self.targets['Outcome'];self.c.current('initial-current-v2-positive','verify',folder,cfg,'/public/valid-expected.json','/public/valid-envelope.json');self.c.state('initial-positive',folder,cfg)
  self.c.offline(self.c.cases[0]);self.mark('actual-v2-KMS-independent-current-and-offline-positive-before-revocation')
 def prepare_publishers(self):
  p=self.p;c=self.c;f=self.f;policy=c.policy
  for group,(state,key)in c.states.items():
   anchor=c.config['Trust'][group]['State'];sid=state['snapshotID'];aid=consumer.producer.q(policy['authorityID'])+'::uuid'if group=='Outcome'else'NULL'
   f.c.admin.ok(f"INSERT INTO pipeline_admission.pod_trust_state_streams VALUES('{sid}','{policy['scopeID']}','{state['purpose']}','{state['keyID']}','{state['keyDigest']}','{state['bundleDigest']}','{anchor['RootKeyDigest']}',{aid},3,{state['epoch']},{consumer.producer.q(json.dumps(state))}::jsonb);INSERT INTO pipeline_admission.pod_trust_state_heads VALUES('{sid}',3,FALSE);INSERT INTO pipeline_admission.pod_trust_state_publishers SELECT '{PUB[group]}',oid,'{sid}' FROM pg_roles WHERE rolname='{PUB[group]}';")
   folder=self.tmp/('publisher-'+group.lower());folder.mkdir(mode=0o700);output=folder/'state';output.mkdir(mode=0o700)
   for src,dst in [(group.lower()+'-state.json','baseline.json'),('authority.json'if group=='Outcome'else'witness-trust.json','delegation.json'),(group.lower()+'-root.pem','root.pem')]:shutil.copyfile(self.public/src,folder/dst)
   for src,dst in [(key+'.key','root.key'),('publish-'+group.lower()+'.pem','db.pem'),('publish-'+group.lower()+'.key','db.key'),('ca.pem','ca.pem')]:shutil.copyfile(p.private/src,folder/dst)
   for name in ['root.key','db.key']:(folder/name).chmod(0o600)
   initial=dict(State=state,Anchor=anchor,Envelope=base64.b64encode((folder/'baseline.json').read_bytes()).decode(),PayloadDigest='',Source=dict(Kind='',ID='',Actor='',Revision=0,ActorOID=0,RecordedAt='0001-01-01T00:00:00Z'))
   (output/'head.json').write_bytes(common.encoded(initial));(output/'head.json').chmod(0o600);(output/'lock').touch(mode=0o600)
   database=copy.deepcopy(c.pc['Database']);database['User']=PUB[group];database['TLS'].update(CAFile='/publisher/ca.pem',CertificateFile='/publisher/db.pem',KeyFile='/publisher/db.key')
   config=dict(Version='aprime-pod-trust-state-publish/v2',Publisher=dict(Anchor=copy.deepcopy(anchor),AuthorityID=policy['authorityID']if group=='Outcome'else'',RootPublicKey='/publisher/root.pem',RootPrivateKey='/publisher/root.key',BaselineFile='/publisher/baseline.json',DelegationFile='/publisher/delegation.json',OutputDirectory='/state',Database=database))
   (folder/'config.json').write_bytes(common.encoded(config));self.publishers[group]=dict(folder=folder,output=output,config=config,initial=initial)
  f.c.admin.ok(f"INSERT INTO pipeline_admission.pod_witness_state_operators SELECT '{WSEC}',oid,'{c.states['Witness'][0]['keyID']}' FROM pg_roles WHERE rolname='{WSEC}';")
 def sid(self,group):return self.c.states[group][0]['snapshotID']
 def command(self,group,config='config.json',stage=None):
  p=self.publishers[group];return ['docker','run','--rm']+(['-i']if stage else[])+['--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label,'--mount',f'type=bind,src={p["folder"]},dst=/publisher,readonly','--mount',f'type=bind,src={p["output"]},dst=/state','--mount',f'type=bind,src={self.p.binary},dst=/binary,readonly',self.p.run.image,'/binary/'+('pod-trust-fixture'if stage else'aprime-pod-trust-state-publish'),'/publisher/'+config]+([stage]if stage else[])
 def publish(self,group,ok=True,cfg=None):
  filename='config.json'
  if cfg is not None:filename='override.json';(self.publishers[group]['folder']/filename).write_bytes(common.encoded(cfg))
  r=self.p.run.command(self.command(group,filename),timeout=25);self.publications.append(dict(group=group,process=r));assert r['exitCode']==(0 if ok else 1),r
  if not ok:assert not r['stdout'];return r
  pub=json.loads(r['stdout']);assert pub==json.loads((self.publishers[group]['output']/'head.json').read_bytes());self.verify_root(group,pub);return pub
 def verify_root(self,group,pub):
  frame=json.loads(base64.b64decode(pub['Envelope']));payload=base64.b64decode(frame['payload']);assert payload==consumer.canonical(pub['State'])and frame['payloadType']==consumer.STATE_TYPE
  typ=frame['payloadType'].encode();pae=b'DSSEv1 '+str(len(typ)).encode()+b' '+typ+b' '+str(len(payload)).encode()+b' '+payload
  (self.p.private/'publish-check.pae').write_bytes(pae);(self.p.private/'publish-check.sig').write_bytes(base64.b64decode(frame['signatures'][0]['sig']));key='pod-outcome-root'if group=='Outcome'else'witness-root';self.p.openssl(['pkeyutl','-verify','-rawin','-pubin','-inkey','/sign/'+key+'.pem','-in','/sign/publish-check.pae','-sigfile','/sign/publish-check.sig'])
  dest=self.out/'snapshots';dest.mkdir(exist_ok=True);(dest/(group.lower()+'-'+str(pub['State']['revision'])+'.json')).write_bytes(common.encoded(pub,True))
 def revoke(self,group,status='revoked'):
  if group=='Outcome':
   current=json.loads(self.f.c.admin.value(f"SELECT definition FROM pipeline_admission.pod_outcome_authority_events WHERE authority_id='{self.c.policy['authorityID']}' ORDER BY revision DESC LIMIT 1;"));doc=self.p.authority_policy(revision=current['revision']+1,epoch=current['epoch']+1,status='revoked');frame,_=self.p.dsse('application/vnd.aprime.outcome-authority.v2+json',consumer.canonical(doc),'pod-outcome-root');blob=common.encoded(frame);assert self.f.c.connect(SECURITY).value(self.p.install_sql(doc,blob,current['revision']))==str(doc['revision'])
  else:self.f.c.connect(WSEC).value(f"SELECT pipeline_security.revoke_witness_key('{self.c.states[group][0]['keyID']}','{status}','v2 publication fixture','spoofed actor ignored');")
  event=json.loads(self.f.c.admin.value(f"SELECT row_to_json(e) FROM pipeline_admission.pod_trust_state_outbox e WHERE snapshot_id='{self.sid(group)}' ORDER BY revision DESC LIMIT 1;"));self.events.append(dict(group=group,event=event));return event
 def current_publication(self,group):return json.loads(self.f.c.connect(PUB[group]).value(f"SELECT pipeline_api.load_pod_trust_state_publication('{self.sid(group)}');"))
 def accounting(self,group):return self.f.c.admin.value(f"SELECT (SELECT revision FROM pipeline_admission.pod_trust_state_heads WHERE snapshot_id='{self.sid(group)}')||'|'||(SELECT count(*) FROM pipeline_admission.pod_trust_state_outbox WHERE snapshot_id='{self.sid(group)}')||'|'||(SELECT count(*) FROM pipeline_admission.pod_trust_state_payloads WHERE snapshot_id='{self.sid(group)}')||'|'||(SELECT count(*) FROM pipeline_admission.pod_trust_state_publications WHERE snapshot_id='{self.sid(group)}');")
 def start(self,group,stage):
  command=self.command(group,stage=stage);child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.children.append(child);assert select.select([child.stdout],[],[],20)[0],'fixture did not pause';line=child.stdout.readline();assert line,(child.poll(),child.stderr.read()if child.poll()is not None else'');assert json.loads(line)['Stage']==stage;return child,dict(group=group,stage=stage,command=command,paused=json.loads(line))
 def finish(self,handle,ok):
  child,r=handle;stdout,stderr=child.communicate('continue\n',timeout=25);self.children.remove(child);r.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.races.append(r);assert child.returncode==(0 if ok else 1),r
  if not ok:assert not stdout,r
  return r
 def prepare_feed_pki(self):
  p=self.p;p.key('feed-ca');p.openssl(['req','-new','-x509','-key','/sign/feed-ca.key','-out','/sign/feed-ca.pem','-days','1','-subj','/CN=v2-feed-CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign']);self.feed_pins={}
  for name,cn,purpose in [('feed-witness','witness.feed.fixture.test','serverAuth'),('feed-outcome','outcome.feed.fixture.test','serverAuth'),('feed-reader','feed_reader','clientAuth'),('feed-intruder','feed_intruder','clientAuth')]:
   p.key(name);(p.private/(name+'.ext')).write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage='+purpose+'\nsubjectAltName=DNS:'+cn+'\n');p.openssl(['req','-new','-key','/sign/'+name+'.key','-out','/sign/'+name+'.csr','-subj','/CN='+cn]);p.openssl(['x509','-req','-in','/sign/'+name+'.csr','-CA','/sign/feed-ca.pem','-CAkey','/sign/feed-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/'+name+'.ext','-out','/sign/'+name+'.pem']);p.openssl(['pkey','-in','/sign/'+name+'.key','-pubout','-outform','DER','-out','/sign/'+name+'.der']);self.feed_pins[name]=common.digest((p.private/(name+'.der')).read_bytes())
  self.feed_client=self.tmp/'feed-reader';self.feed_client.mkdir(mode=0o700)
  for src,dst in [('feed-ca.pem','ca.pem'),('feed-reader.pem','reader.pem'),('feed-reader.key','reader.key'),('ca.pem','wrong-ca.pem')]:shutil.copyfile(p.private/src,self.feed_client/dst)
  (self.feed_client/'reader.key').chmod(0o600)
 def start_feed(self,group):
  if group not in self.feeds:
   folder=self.tmp/('feed-'+group.lower());folder.mkdir(mode=0o700)
   for src,dst in [('feed-ca.pem','ca.pem'),('feed-'+group.lower()+'.pem','server.pem'),('feed-'+group.lower()+'.key','server.key')]:shutil.copyfile(self.p.private/src,folder/dst)
   (folder/'server.key').chmod(0o600);cfg=dict(Address='127.0.0.1',Port=port(),ServerName=group.lower()+'.feed.fixture.test',StreamID=self.sid(group),Directory='/state',TLS=dict(CAFile='/feed/ca.pem',CertificateFile='/feed/server.pem',KeyFile='/feed/server.key',ClientSPKIDigest=self.feed_pins['feed-reader']));(folder/'config.json').write_bytes(common.encoded(cfg));self.feeds[group]=dict(folder=folder,config=cfg)
  feed=self.feeds[group];name='aprime-pod-feed-'+uuid.uuid4().hex[:10];cmd=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label,'--name',name]
  for src,dst in [(feed['folder'],'/feed'),(self.publishers[group]['output'],'/state'),(self.p.binary,'/binary')]:cmd+=['--mount',f'type=bind,src={src},dst={dst},readonly']
  cmd +=[self.p.run.image,'/binary/aprime-trust-state-serve','/feed/config.json'];child=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);feed.update(child=child,name=name,command=cmd,ready=None);assert select.select([child.stdout],[],[],20)[0],'feed readiness absent';line=child.stdout.readline();assert line,(child.poll(),child.stderr.read()if child.poll()is not None else'');ready=json.loads(line);assert ready==dict(Stage='listening',StreamID=self.sid(group));feed['ready']=ready
 def stop_feed(self,group,clean=True):
  feed=self.feeds[group];child=feed.get('child')
  if child is None:return
  if child.poll()is None:self.p.run.require(['docker','stop','--time','5',feed['name']])
  stdout,stderr=child.communicate(timeout=10);self.feed_processes.append(dict(group=group,command=feed['command'],ready=feed['ready'],exitCode=child.returncode,stdout=stdout,stderr=stderr));feed['child']=None
  if clean:assert child.returncode==0,self.feed_processes[-1]
 def fetch_config(self,name,group):
  return dict(Version='aprime-pod-trust-state-fetch/v2',Consumer=copy.deepcopy(self.targets[name][1]),Feed=dict(Address='127.0.0.1',Port=self.feeds[group]['config']['Port'],TLS=dict(CAFile='/feed/ca.pem',CertificateFile='/feed/reader.pem',KeyFile='/feed/reader.key',ServerName=group.lower()+'.feed.fixture.test',LeafSPKIDigest=self.feed_pins['feed-'+group.lower()])))
 def fetch(self,name,group,ok=True,cfg=None,purpose=None):
  cfg=cfg or self.fetch_config(name,group);path=self.c.live/('fetch-'+uuid.uuid4().hex+'.json');path.write_bytes(common.encoded(cfg));folder=self.targets[name][0];command=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label]
  # Fetch gets neither head credentials nor publisher/root/producer/KMS keys.
  for src,dst,ro in [(self.public,'/public',True),(self.c.live,'/live',True),(self.p.binary,'/binary',True),(self.feed_client,'/feed',True),(self.c.credentials[consumer.FLOOR_USER],'/floor-client',True),(folder,'/checkpoint',False)]:command+=['--mount',f'type=bind,src={src},dst={dst}'+(',readonly'if ro else'')]
  command +=[self.p.run.image,'/binary/aprime-pod-trust-state-fetch','/live/'+path.name,purpose or self.c.states[group][0]['purpose']];r=self.p.run.command(command,timeout=30);self.fetches.append(dict(target=name,group=group,config=copy.deepcopy(cfg),process=r));assert r['exitCode']==(0 if ok else 1),r
  if not ok:assert not r['stdout'];return r
  result=json.loads(r['stdout']);remote=self.p.floor.snapshot(cfg['Consumer']['Floor']['CheckpointID'],cfg['Consumer']['Floor']['EnrollmentID']);assert result['Floor']['Sequence']==remote['sequence']and result['Floor']['Digest']==remote['digest']and result[group]['Status']in('suspected','revoked');assert common.digest(consumer.canonical(json.loads((folder/'head.json').read_bytes())))==remote['digest'];return result
 def unchanged_refusal(self,name,group,cfg=None,purpose=None):
  folder,c,raw=self.targets[name];before=self.p.floor.snapshot(c['Floor']['CheckpointID'],c['Floor']['EnrollmentID']);local=(folder/'head.json').read_bytes();r=self.fetch(name,group,False,cfg,purpose);assert before==self.p.floor.snapshot(c['Floor']['CheckpointID'],c['Floor']['EnrollmentID'])and local==(folder/'head.json').read_bytes();return r
 def verify_denied(self,name):
  folder,cfg,_=self.targets[name];self.c.current(name+'-known-deny-no-CI','verify',folder,cfg,'/public/valid-expected.json','/public/valid-envelope.json',ok=False)
 def recover(self,name):
  folder,cfg,_=self.targets[name];recovery=copy.deepcopy(cfg);recovery['FloorAuthority']['Database']['User']=consumer.RECOVERY_USER;self.c.current(name+'-explicit-recovery','recover',folder,recovery);return self.c.state(name+'-recovered',folder,cfg)
 def cases(self):
  f=self.f;key=self.c.states['Witness'][0]['keyID']
  for group in PUB:self.publish(group,False)
  self.unchanged_refusal('Witness','Witness')
  f.c.connect(ATTACKER).expect(f"SELECT pipeline_security.revoke_witness_key('{key}','revoked','bad enrollment','{WSEC}');",'42501','enrolled Witness SecurityOperator denied','v2 actor_ref cannot enroll');assert self.accounting('Witness')=='3|0|0|0'
  f.c.admin.ok("CREATE FUNCTION public.fail_pod_state_outbox() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'owned v2 late outbox failure';END $$;CREATE TRIGGER owned_outbox_fail AFTER INSERT ON pipeline_admission.pod_trust_state_outbox FOR EACH ROW EXECUTE FUNCTION public.fail_pod_state_outbox();")
  f.c.connect(WSEC).expect(f"SELECT pipeline_security.revoke_witness_key('{key}','revoked','late failure','ignored');",'P0001','owned v2 late outbox failure','v2 source-outbox rollback');assert self.accounting('Witness')=='3|0|0|0'and f.c.admin.value(f"SELECT status FROM pipeline_security.witness_keys WHERE witness_key_id='{key}';")=='active';f.c.admin.ok('DROP TRIGGER owned_outbox_fail ON pipeline_admission.pod_trust_state_outbox;DROP FUNCTION public.fail_pod_state_outbox();');self.mark('actual029-Witness-LOGIN-OID-authorization-and-source-outbox-atomic-rollback')
  self.denies={}
  for group in PUB:
   event=self.revoke(group,'suspected'if group=='Witness'else'revoked');info=self.current_publication(group);assert info['Revision']==4 and not info['Envelope']
   pub=self.publish(group);self.denies[group]=pub;assert pub['State']['revision']==4 and pub['State']['bundleDigest']==self.c.states[group][0]['bundleDigest']and pub['Source']['Actor']==(SECURITY if group=='Outcome'else WSEC)and pub['Source']['ActorOID']==int(event['actor_oid'])and pub['Source']['Kind']==('pod_outcome_authority'if group=='Outcome'else'witness_key')
   assert self.publish(group)==pub and self.accounting(group)=='4|1|1|1'
   receipt=self.fetch(group,group);assert receipt[group]['EnvelopeDigest']==common.digest(base64.b64decode(pub['Envelope']));self.verify_denied(group)
   self.c.state(group+'-real-source-deny',self.targets[group][0],self.targets[group][1]);self.mark('actual-'+group+'-event-root-signed-publisher-mTLS-feed-independent-floor-v2-denial')
  self.revoke('Witness');stronger=self.publish('Witness');self.denies['Witness']=stronger;assert self.fetch('Witness','Witness')['Witness']['Status']=='revoked'
  f.c.connect(WSEC).expect(f"SELECT pipeline_security.revoke_witness_key('{key}','suspected','weaken','ignored');",'23514','cannot be weakened','v2 revoked cannot weaken');self.mark('actual029-Witness-suspected-to-revoked-and-downgrade-refusal')
  # Input hints outside the signed state cannot select any authority/status.
  path=self.publishers['Witness']['output']/'head.json';saved=path.read_bytes();hints=json.loads(saved);hints['State']['status']='active';hints['Anchor']['RootKeyDigest']='sha256:'+'f'*64;hints['Source']['Actor']='untrusted';path.write_bytes(common.encoded(hints));assert self.fetch('Witness','Witness')['Witness']['Status']=='revoked';path.write_bytes(saved)
  bad=json.loads(saved);frame=json.loads(base64.b64decode(bad['Envelope']));sig=bytearray(base64.b64decode(frame['signatures'][0]['sig']));sig[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(sig).decode();bad['Envelope']=base64.b64encode(common.encoded(frame)).decode();path.write_bytes(common.encoded(bad));self.unchanged_refusal('Witness','Witness');path.write_bytes(saved);self.fetch('Witness','Witness')
  for field,value in [('LeafSPKIDigest','sha256:'+'f'*64),('ServerName','foreign.feed.fixture.test'),('CAFile','/feed/wrong-ca.pem')]:cfg=self.fetch_config('Witness','Witness');cfg['Feed']['TLS'][field]=value;self.unchanged_refusal('Witness','Witness',cfg)
  cfg=self.fetch_config('Witness','Witness');cfg['Version']='aprime-trust-state-fetch/v1';self.unchanged_refusal('Witness','Witness',cfg)
  self.unchanged_refusal('Witness','Witness',purpose='outcome_attestation');self.unchanged_refusal('Witness','Witness',purpose='release_authority')
  self.mark('actual-v2-feed-untrusted-hints-bad-root-TLS-pins-explicit-profile-and-purpose-refusals')
  self.fetch('uncertain','Witness');folder,cfg,raw=self.targets['uncertain'];before=self.p.floor.snapshot(cfg['Floor']['CheckpointID'],cfg['Floor']['EnrollmentID']);local=(folder/'head.json').read_bytes();private=self.tmp/'floor-loss';private.mkdir(mode=0o700)
  for src,dst in [(self.p.private/'floor-ca.pem','ca.pem'),(self.p.private/'floor-db.pem','database.pem'),(self.p.private/'floor-db.key','database.key'),(self.c.credentials[consumer.FLOOR_USER]/'db.pem','db-client.pem'),(self.c.credentials[consumer.FLOOR_USER]/'db.key','db-client.key')]:shutil.copyfile(src,private/dst)
  proxy=floorfault.FloorCommitLoss(private,self.p.floor.address,'floor_api.advance');broken=self.fetch_config('uncertain','Witness');broken['Consumer']['FloorAuthority']['Database'].update(Address='127.0.0.1',Port=proxy.port)
  try:r=self.fetch('uncertain','Witness',False,broken);assert proxy.committed.wait(3)and not proxy.errors,proxy.errors
  finally:proxy.close()
  remote=self.p.floor.snapshot(cfg['Floor']['CheckpointID'],cfg['Floor']['EnrollmentID']);assert remote['sequence']==before['sequence']+1 and local==(folder/'head.json').read_bytes();self.fetch('uncertain','Witness',False);self.recover('uncertain');self.fetch('uncertain','Witness');self.faults.append(dict(kind='floor-CAS-COMMIT-loss-after-HTTPS',before=before,after=remote,process=r,observedBackendCommit=True));self.mark('actual-v2-HTTPS-complete-floor-COMMIT-loss-no-receipt-no-repeat-explicit-recovery')
  # Local/feed rollback cannot clear the independently retained actual deny.
  folder,cfg,raw=self.targets['Outcome'];(folder/'head.json').write_bytes(raw);(folder/'head.json').chmod(0o600);self.verify_denied('Outcome');remote,local=self.recover('Outcome');assert base64.b64decode(local['OutcomeEnvelope'])==base64.b64decode(self.denies['Outcome']['Envelope']);self.verify_denied('Outcome')
  original=path.read_bytes();path.write_bytes(common.encoded(self.publishers['Witness']['initial']));self.unchanged_refusal('Witness','Witness');path.write_bytes(original);self.fetch('Witness','Witness');self.mark('actual-v2-local-and-feed-rollback-cannot-remove-SecurityOperator-deny')
  self.sql_boundaries();self.publisher_faults();self.publisher_races();self.source_changes()
  assert self.p.sign_accounting(f)==self.c.inputs['producerAccounting'],'publication/delivery changed producer accounting'
  self.runtime_events=self.p.pod_events();self.runtime_creates=self.p.runtime_audit();assert len(self.runtime_events)==8 and len(self.runtime_creates)==1;self.mark('actual-one-Executor-Create-eight-independent-Witness-reads-no-publisher-Kube-or-KMS-contacts')
  # Expiry is actual wall clock, not a caller-supplied AsOf. Known replay keeps
  # exact bytes/window; a different recipient cannot learn a stale first deny.
  path.write_bytes(common.encoded(self.denies['Witness']))
  expiry=max(dt.datetime.fromisoformat(self.denies['Witness']['State']['notAfter'].replace('Z','+00:00')),dt.datetime.fromisoformat(self.current_publication('Outcome')['NotAfter'].replace('Z','+00:00')));before=dt.datetime.now(dt.timezone.utc);delay=max(0,(expiry-before).total_seconds())+.05
  assert delay<31
  while dt.datetime.now(dt.timezone.utc)<=expiry:time.sleep(min(.5,max(.01,(expiry-dt.datetime.now(dt.timezone.utc)).total_seconds())))
  self.publish('Outcome',False)
  self.unchanged_refusal('unseen','Witness');receipt=self.fetch('Witness','Witness');assert receipt['Witness']['EnvelopeDigest']==common.digest(base64.b64decode(self.denies['Witness']['Envelope']));self.expiry=dict(NotAfter=expiry.isoformat(),Before=before.isoformat(),After=dt.datetime.now(dt.timezone.utc).isoformat(),maximumWaitSeconds=delay);self.verify_denied('Witness');self.mark('actual-v2-expired-unseen-deny-refused-known-exact-deny-replay-retained')
  self.close();self.c.offline(self.c.cases[0]);self.mark('actual-v2-historical-offline-AsOf-replay-after-all-live-services-close')
 def sql_boundaries(self):
  f=self.f;pub=f.c.connect(PUB['Witness']);sid=self.sid('Witness')
  for sql in [f"SELECT pipeline_api.load_trust_state_publication('{sid}');",'UPDATE pipeline_admission.pod_trust_state_heads SET revision=1;',f"SELECT pipeline_security.revoke_witness_key('{self.c.states['Witness'][0]['keyID']}','revoked','forbidden','ignored');"]:pub.expect(sql,'42501','permission denied','v2 publisher capability separation')
  f.c.connect('opstore_controller').expect(f"SELECT pipeline_api.load_pod_trust_state_publication('{sid}');",'42501','permission denied','Controller cannot publish v2');f.c.connect(PUB['Outcome']).expect(f"SELECT pipeline_api.load_pod_trust_state_publication('{sid}');",'42501','LOGIN/OID/stream denied','v2 wrong publisher stream')
  assert f.c.admin.value('SELECT (SELECT count(*) FROM pipeline_admission.trust_state_outbox)||\'|\'||(SELECT count(*) FROM pipeline_admission.trust_state_payloads);')=='0|0','v2 source was reinterpreted as legacy publication'
  def non_rc():
   pub.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;')
   try:return pub.call(f"SELECT pipeline_api.load_pod_trust_state_publication('{sid}');")[0]
   finally:pub.ok('ROLLBACK;')
  self.revoke('Witness');self.publish('Witness');require_rc(non_rc())
  text=f.c.admin.value("SELECT replace(encode(convert_to(pg_get_functiondef('pipeline_admission.pod_trust_state_context(uuid)'::regprocedure),'UTF8'),'base64'),E'\\n','');");original=base64.b64decode(text).decode();assert original.count(RC_GUARD)==1;changed=original.replace(RC_GUARD,'',1)
  f.c.admin.ok(changed+';')
  try:
   state=non_rc()
   try:require_rc(state)
   except NonRCAccepted as error:self.controls.append(dict(name='029-READ-COMMITTED',detected=True,sqlstate=state,diagnostic=str(error),sourceDigest=common.digest(original.encode()),mutantDigest=common.digest(changed.encode())))
   else:raise AssertionError('SQL RC removal was not detected')
  finally:f.c.admin.ok(original+';')
  require_rc(non_rc())
  role=PUB['Witness'];parked=role+'_parked';f.c.admin.ok(f'ALTER ROLE {role} RENAME TO {parked};CREATE ROLE {role} LOGIN;GRANT pipeline_pod_trust_state_publisher TO {role};')
  try:self.publish('Witness',False)
  finally:f.c.admin.ok(f'DROP ROLE {role};ALTER ROLE {parked} RENAME TO {role};')
  self.publish('Witness');self.mark('actual029-exclusive-roles-stream-OID-non-RC-semantic-removal-and-restored-refusal')
 def publisher_faults(self):
  # Proxy sees and withholds each actual backend COMMIT, not an injected error.
  private=self.tmp/'publisher-loss';private.mkdir(mode=0o700)
  for src,dst in [('ca.pem','ca.pem'),('database.pem','database.pem'),('database.key','database.key'),('publish-witness.pem','signer-db.pem'),('publish-witness.key','signer-db.key')]:shutil.copyfile(self.p.private/src,private/dst)
  facade=SimpleNamespace(private=private,address=self.p.address,port=self.p.port)
  for nth in [1,2,3]:
   self.revoke('Witness');before=(self.publishers['Witness']['output']/'head.json').read_bytes();proxy=commit.CommitLoss(facade,nth);cfg=copy.deepcopy(self.publishers['Witness']['config']);cfg['Publisher']['Database'].update(Address='127.0.0.1',Port=proxy.port)
   try:r=self.publish('Witness',False,cfg);proxy.thread.join(3);assert proxy.committed.is_set()and not proxy.error,proxy.error
   finally:proxy.close()
   info=self.current_publication('Witness');assert info['Payload']and bool(info['Envelope'])==(nth>1)
   if nth<3:assert before==(self.publishers['Witness']['output']/'head.json').read_bytes()
   else:assert json.loads((self.publishers['Witness']['output']/'head.json').read_bytes())['State']['revision']==info['Revision']
   recovered=self.publish('Witness');assert recovered['State']['revision']==info['Revision']
   if nth>1:assert base64.b64decode(recovered['Envelope'])==base64.b64decode(info['Envelope'])
   self.faults.append(dict(kind='publisher-COMMIT-loss',nth=nth,observedBackendCommit=True,process=r,current=info,recovered=recovered))
  self.mark('actual029-freeze-accept-delivery-COMMIT-loss-zero-confirmation-exact-replay')
 def publisher_races(self):
  self.revoke('Witness');h=self.start('Witness','signed');self.revoke('Witness');self.finish(h,False);self.publish('Witness');self.mark('actual029-prepared-signature-refused-after-new-SecurityOperator-event')
  self.revoke('Witness');h=self.start('Witness','delivery');security=self.f.c.connect(WSEC);pid=int(security.value('SELECT pg_backend_pid();'))
  with concurrent.futures.ThreadPoolExecutor(max_workers=1)as pool:
   pending=pool.submit(security.value,f"SELECT pipeline_security.revoke_witness_key('{self.c.states['Witness'][0]['keyID']}','revoked','blocked during delivery','ignored');");deadline=time.monotonic()+3
   while self.f.c.admin.value(f'SELECT cardinality(pg_blocking_pids({pid}));')=='0':assert time.monotonic()<deadline,'source event did not block';time.sleep(.01)
   self.finish(h,True);pending.result()
  assert not self.current_publication('Witness')['Envelope'];self.publish('Witness');self.mark('actual029-new-source-event-blocked-until-locked-file-delivery-completes')
 def source_changes(self):
  # A scoped real operator may change source policy/root, but that cannot silently
  # retarget an already enrolled stream. Both events must block the old stream.
  f=self.f;aid=self.c.policy['authorityID'];original_count=f.c.admin.value(f"SELECT count(*) FROM pipeline_admission.pod_trust_state_outbox WHERE snapshot_id='{self.sid('Outcome')}';")
  for fault in ['foreign-target','foreign-root']:
   old=json.loads(f.c.admin.value(f"SELECT definition FROM pipeline_admission.pod_outcome_authority_events WHERE authority_id='{aid}' ORDER BY revision DESC LIMIT 1;"));doc=self.p.authority_policy(revision=old['revision']+1,epoch=old['epoch']+1,status='revoked')
   if fault=='foreign-target':doc['scope']['Deployment']='foreign-app'
   key='witness-root'if fault=='foreign-root'else'pod-outcome-root';root=self.c.config['Trust']['Witness'if fault=='foreign-root'else'Outcome']['State']['RootKeyDigest'];frame,_=self.p.dsse('application/vnd.aprime.outcome-authority.v2+json',consumer.canonical(doc),key);blob=common.encoded(frame)
   sql=f"SELECT pipeline_api.set_pod_outcome_authority({old['revision']},{consumer.producer.q(json.dumps(doc))}::jsonb,decode('{blob.hex()}','hex'),'{root}');";assert f.c.connect(SECURITY).value(sql)==str(doc['revision'])
   assert f.c.admin.value(f"SELECT blocked FROM pipeline_admission.pod_trust_state_heads WHERE snapshot_id='{self.sid('Outcome')}';")=='t';assert f.c.admin.value(f"SELECT count(*) FROM pipeline_admission.pod_trust_state_outbox WHERE snapshot_id='{self.sid('Outcome')}';")==original_count;self.publish('Outcome',False)
   self.controls.append(dict(name='source-'+fault,actualSecurityOperator=True,policy=doc,sourceRoot=root,streamBlocked=True))
  self.revoke('Outcome');self.publish('Outcome');self.mark('actual029-target-and-root-source-changes-block-enrolled-stream-and-explicit-later-revoke-recovers')
 def close(self):
  if self.closed:return self.cleanup
  for child in self.children:
   if child.poll()is None:child.kill();child.communicate(timeout=5)
  self.children=[]
  for group in self.feeds:self.stop_feed(group,False)
  self.cleanup=self.c.close();self.closed=True;return self.cleanup


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 for name in ['output','kind','kubectl','cilium-manifest','oci-directory']:parser.add_argument('--'+name,type=Path,required=True)
 parser.add_argument('--kind-subnet',required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);lab=None
 def pins():
  paths=[p for name in ['cmd','internal','conformance','sql','scripts']for p in(ROOT/name).rglob('*')if p.is_file()and'__pycache__'not in p.parts]+list(ROOT.glob('*.go'))+[ROOT/'go.mod',ROOT/'go.sum',ROOT/'k8s/jenkins/admission.json',ROOT/'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py',args.kind.resolve(),args.kubectl.resolve(),args.cilium_manifest.resolve()]
  return{str(p.resolve()):common.digest(p.read_bytes())for p in sorted(set(paths))}
 report=dict(passed=False,cleanup=False,sourceDigests=pins())
 try:
  private=ROOT/'tmp/security-runs';assert private.stat().st_mode&0o777==0o700
  with tempfile.TemporaryDirectory(prefix='pod-trust-state-',dir=private)as tmp:
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.cases();report.update(passed=True,versions=lab.p.versions,binaryDigests={p.name:common.digest(p.read_bytes())for p in lab.p.binary.iterdir()if p.is_file()})
   finally:report['cleanup']=lab.close()
 except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error),traceback=traceback.format_exc(limit=6))
 if lab:
  p=lab.p;c=lab.c;report.update(checks=lab.checks,publications=lab.publications,sourceEvents=lab.events,fetches=lab.fetches,feedProcesses=lab.feed_processes,faults=lab.faults,races=lab.races,controls=lab.controls,currentProcesses=c.current_processes,currentStates=c.current_states,offlineProcesses=c.processes,inputs=c.inputs,expiry=getattr(lab,'expiry',None),producerRuntime=getattr(c,'runtime',None),producerChecks=p.checks,providerAudit=getattr(p,'provider_audit',[]),commands=p.run.commands,authorityCommands=p.floor.commands,authorityTranscript=p.floor.transcript,sqlSessions=[dict(name=c.name,transcript=c.transcript)for c in p.all_cases],apiAudit=getattr(lab,'runtime_events',[]),runtimeCreates=getattr(lab,'runtime_creates',[]),podProofs=p.pod_proofs,policies=p.policies,frozen=p.frozen,signed=p.signed,kmsCalls=p.proxy.calls if p.proxy else [])
 report['sourcesUnchanged']=report['sourceDigests']==pins();report['passed']=report['passed']is True and report['cleanup']is True and report['sourcesUnchanged'];(out/'report.json').write_bytes(common.encoded(report,True));print('PASS: v2 source publication and fenced delivery'if report['passed']else'FAIL: v2 publication/delivery or mandatory condition',flush=True);return 0 if report['passed']else 1
if __name__=='__main__':raise SystemExit(main())
