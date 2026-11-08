#!/usr/bin/env python3
"""Owned logical-backup restore -> externally pinned complete incarnation cutover.

Actual PG dump/restore, roots, new transport CA/SPKI, LOGIN/OID, SQL locking and
COMMIT loss. The independently retained exact floors/roster and owner permit are
trusted. No whole-world rollback, physical restore or HA claim is made.
"""
import argparse
import base64
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from types import SimpleNamespace
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
floor=module('restore_floor',ROOT/'conformance/checkpointfloor/check.py')
common=floor.common
canonical=floor.canonical
q=floor.q
SERVICE=floor.stand.SERVICE
PRIOR=floor.stand.INCARNATION
NEXT='00000000-0000-0000-0000-00000000fd03'
LOST='00000000-0000-0000-0000-00000000fd04'
WRITER='floor_restored_writer'
READER='floor_restored_reader'
OPERATOR='floor_restore_operator'

class RestorePermitAccepted(AssertionError):
 """Named semantic oracle; setup/compile/other SQL refusals are not detections."""
class RetiredIncarnationAccepted(AssertionError):
 """An old valid scoped LOGIN must not read/advance a retired incarnation."""
def require_permit(state):
 if state=='00000':raise RestorePermitAccepted('unpermitted-restore-seed-accepted')
 assert state=='42501',('wrong restore permit refusal',state)
def require_retired(state):
 if state=='00000':raise RetiredIncarnationAccepted('retired-floor-incarnation-accepted')
 assert state=='23514',('wrong retired incarnation refusal',state)

class Stand(floor.stand.Stand):
 """Prepare future transport outside the old DB backup, before validity clocks."""
 def setup(self):
  super().setup();self.sql((ROOT/'sql/checkpointfloor/002_incarnation_cutover.sql').read_text())
  self.sql(f'CREATE ROLE {WRITER} LOGIN;GRANT aprime_floor_writer TO {WRITER};CREATE ROLE {READER} LOGIN;GRANT aprime_floor_recovery TO {READER};CREATE ROLE {OPERATOR} LOGIN;GRANT aprime_floor_restore TO {OPERATOR};')
  p=self.p;p.key('restore-ca');p.openssl(['req','-new','-x509','-key','/sign/restore-ca.key','-out','/sign/restore-ca.pem','-days','1','-subj','/CN=restored-floor-root','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign'])
  for name,cn,purpose in [('restore-db','restored.floor.fixture.test','serverAuth'),('restore-writer',WRITER,'clientAuth'),('restore-reader',READER,'clientAuth'),('restore-operator',OPERATOR,'clientAuth')]:
   p.key(name);(p.private/(name+'.ext')).write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage='+purpose+'\nsubjectAltName=DNS:'+cn+(',DNS:db.fixture.test' if name=='restore-db' else '')+'\n');p.openssl(['req','-new','-key','/sign/'+name+'.key','-out','/sign/'+name+'.csr','-subj','/CN='+cn]);p.openssl(['x509','-req','-in','/sign/'+name+'.csr','-CA','/sign/restore-ca.pem','-CAkey','/sign/restore-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/'+name+'.ext','-out','/sign/'+name+'.pem'])
  p.openssl(['pkey','-in','/sign/restore-db.key','-pubout','-outform','DER','-out','/sign/restore-db.der']);self.next_pin=common.digest((p.private/'restore-db.der').read_bytes());assert self.next_pin!=self.pin
 def rotate(self):
  for name in ('restore-db.pem','restore-db.key','restore-ca.pem'):self.command(['docker','cp',str(self.p.private/name),self.name+':/tmp/'+name])
  self.command(['docker','exec','-u','0',self.name,'chown','postgres:postgres','/tmp/restore-db.pem','/tmp/restore-db.key','/tmp/restore-ca.pem']);self.command(['docker','exec','-u','0',self.name,'chmod','600','/tmp/restore-db.key'])
  self.sql("ALTER SYSTEM SET ssl_cert_file='/tmp/restore-db.pem';ALTER SYSTEM SET ssl_key_file='/tmp/restore-db.key';ALTER SYSTEM SET ssl_ca_file='/tmp/restore-ca.pem';",'postgres')
  hba=self.sql('SHOW hba_file;','postgres').strip();p=self.p.private/'restore-hba.conf';p.write_text('local all all trust\nhostssl all all 0.0.0.0/0 cert\nhost all all 0.0.0.0/0 reject\n');self.command(['docker','cp',str(p),self.name+':'+hba]);self.sql('SELECT pg_reload_conf();','postgres')

class Lab(floor.Lab):
 """Own two actual restores of one stale dump and an independent exact plan."""
 def __init__(self,*args):
  super().__init__(*args);self.floor=Stand(self);self.active_db='floor';self.active_inc=PRIOR;self.recovery_processes=[];self.recovery_sessions=[];self.restore_events=[];self.restore_controls=[];self.restore_faults=[];self.retained=[];self.final={};self.backup=None
  paths=[Path(__file__),ROOT/'sql/checkpointfloor/002_incarnation_cutover.sql',ROOT/'conformance/floorrecovery/mutate.py',ROOT/'conformance/observationmatch/reincarnation_test.go']+list((ROOT/'cmd/aprime-floor-recovery').glob('*.go'))
  self.p.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})
 def setup(self):
  self.build(['-o','/bin-out/aprime-floor-recovery','./cmd/aprime-floor-recovery']);super().setup()
 def snapshot_at(self,database,inc,name):
  f=self.caches[name]['config']['Floor'];return json.loads(self.floor.sql(f"SELECT jsonb_build_object('sequence',h.sequence,'digest',e.digest,'body',replace(encode(e.body,'base64'),E'\\n',''),'history',(SELECT count(*) FROM floor_core.history a WHERE a.service_id=h.service_id AND a.incarnation_id=h.incarnation_id AND a.checkpoint_id=h.checkpoint_id AND a.enrollment_id=h.enrollment_id)) FROM floor_core.heads h JOIN floor_core.history e USING(service_id,incarnation_id,checkpoint_id,enrollment_id,sequence) WHERE h.service_id='{SERVICE}' AND h.incarnation_id='{inc}' AND h.checkpoint_id='{f['CheckpointID']}' AND h.enrollment_id='{f['EnrollmentID']}';",database))
 def snapshot(self,name):return self.snapshot_at(self.active_db,self.active_inc,name)
 def catalog(self,db):return self.floor.sql("SELECT jsonb_build_object('current',(SELECT jsonb_agg(h) FROM floor_core.service_heads h),'services',(SELECT count(*) FROM floor_core.services),'history',(SELECT count(*) FROM floor_core.history),'principals',(SELECT count(*) FROM floor_core.principals),'cutovers',(SELECT count(*) FROM floor_core.cutovers));",db).strip()
 def session(self,db,role):
  journal=[];s=floor.sqlbase.Session(self.floor,db,role,journal);self.floor.sessions.append(s);self.recovery_sessions.append(dict(database=db,role=role,transcript=journal));return s
 def tool_args(self,action,config,credential,records=None):
  cmd=['docker','run','--rm','--pull=never','--network','none' if action=='prepare' else 'host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.floor.label,'--mount',f'type=bind,src={self.public},dst=/public,readonly','--mount',f'type=bind,src={credential},dst=/authority,readonly','--mount',f'type=bind,src={self.current_binary},dst=/binary,readonly']
  if records:cmd+=['--mount',f'type=bind,src={records},dst=/retained,readonly']
  return cmd+[self.p.run.image,'/binary/aprime-floor-recovery',action,'/authority/'+config]+(['/retained/records.json'] if records else [])
 def tool(self,action,config,credential,records=None,ok=True):
  r=self.p.run.command(self.tool_args(action,config,credential,records),timeout=30);self.recovery_processes.append(dict(action=action,process=r))
  assert r['exitCode']==(0 if ok else 1),r
  if not ok:assert not r['stdout'];return r
  return json.loads(r['stdout'])
 def make_backup(self):
  cmd=['docker','exec',self.floor.name,'pg_dump','-U','postgres','-Fc','-d','floor'];r=subprocess.run(cmd,capture_output=True,timeout=30);assert r.returncode==0,r.stderr;self.backup=r.stdout;self.restore_events.append(dict(kind='pg_dump',command=cmd,exitCode=r.returncode,bytes=len(r.stdout),digest=common.digest(r.stdout),stderr=r.stderr.decode()));self.backup_heads={n:self.snapshot(n) for n in self.caches};(self.out/'backup-heads.json').write_bytes(common.encoded(self.backup_heads,True))
  cmd=['docker','exec','-i',self.floor.name,'pg_restore','--list'];r=subprocess.run(cmd,input=self.backup,capture_output=True,timeout=15);assert r.returncode==0;r_text=r.stdout.decode();(self.out/'backup.toc').write_text(r_text);self.restore_events.append(dict(kind='pg_restore-list',command=cmd,exitCode=r.returncode,stdout=r_text,stderr=r.stderr.decode()))
 def restore(self,database):
  self.floor.sql('CREATE DATABASE '+database+';','postgres');cmd=['docker','exec','-i',self.floor.name,'pg_restore','-U','postgres','--exit-on-error','-d',database];r=subprocess.run(cmd,input=self.backup,capture_output=True,timeout=30);self.restore_events.append(dict(kind='pg_restore',database=database,command=cmd,exitCode=r.returncode,inputDigest=common.digest(self.backup),stdout=r.stdout.decode(),stderr=r.stderr.decode()));assert r.returncode==0,r.stderr
  assert {n:self.snapshot_at(database,PRIOR,n) for n in self.caches}==self.backup_heads
  self.floor.sql(f"INSERT INTO floor_core.restore_principals SELECT rolname,oid,'{SERVICE}' FROM pg_roles WHERE rolname='{OPERATOR}';",database)
 def credentials(self,name):
  path=self.tmp/('restore-client-'+name);path.mkdir(mode=0o700);prefix={'operator':'restore-operator','writer':'restore-writer','recovery':'restore-reader'}[name]
  for a,b in [('restore-ca.pem','ca.pem'),(prefix+'.pem','db.pem'),(prefix+'.key','db.key')]:shutil.copyfile(self.p.private/a,path/b)
  (path/'db.key').chmod(0o600);return path
 def tls(self):return dict(CAFile='/authority/ca.pem',CertificateFile='/authority/db.pem',KeyFile='/authority/db.key',ServerName='restored.floor.fixture.test',LeafSPKIDigest=self.floor.next_pin)
 def restore_config(self,database,inc):
  targets=[]
  for name,r in zip(self.caches,self.retained):
   c=copy.deepcopy(self.caches[name]['config']);c['CheckpointDirectory']='';c['Floor']=r['Floor'];targets.append(dict(Consumer=c,Writer=WRITER,Recovery=READER))
  return dict(ServiceID=SERVICE,PreviousIncarnationID=PRIOR,NextIncarnationID=inc,Enrollments=targets,Database=dict(Address=self.floor.address,Port=self.floor.port,Name=database,User=OPERATOR,TLS=self.tls()))
 def permit(self,database,plan):
  self.floor.sql(f"INSERT INTO floor_core.restore_permits VALUES('{plan['ServiceID']}','{plan['PreviousIncarnationID']}','{plan['NextIncarnationID']}','{common.digest(canonical(plan))}');",database)
 def install_sql(self,plan):return "SELECT * FROM floor_admin.reincarnate(decode('"+canonical(plan).hex()+"','hex'));"
 def definition(self,name):return base64.b64decode(self.floor.sql("SELECT replace(encode(convert_to(pg_get_functiondef('"+name+"'::regprocedure),'UTF8'),'base64'),E'\\n','');",'floor_restored').strip()).decode()
 def cases_restore(self):
  self.make_backup()
  for group in ('Witness','Outcome'):
   self.revoke(group,status='suspected' if group=='Witness' else 'revoked');pub=self.publish(group);(self.public/(group.lower()+'-floor-bundle.json')).write_bytes(common.encoded(pub));self.adopt_floor(group.lower(),group)
  for name in self.caches:self.retained.append(self.tool('export','config.json',self.clients[name]['recovery']['folder']))
  self.mark('actual-read-only-export-rechecks-roots-and-exact-independent-heads')
  self.records=self.tmp/'retained-public';self.records.mkdir();(self.records/'records.json').write_bytes(common.encoded(dict(Version='aprime-floor-retained/v1',Records=self.retained)));(self.out/'retained-records.json').write_bytes(common.encoded(dict(Version='aprime-floor-retained/v1',Records=self.retained),True))
  self.floor.sql("ALTER DATABASE floor ALLOW_CONNECTIONS false;SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='floor' AND pid<>pg_backend_pid();",'postgres')
  fenced=json.loads(self.floor.sql("SELECT jsonb_build_object('allowConnections',(SELECT datallowconn FROM pg_database WHERE datname='floor'),'sessions',(SELECT count(*) FROM pg_stat_activity WHERE datname='floor'));",'postgres'));assert fenced==dict(allowConnections=False,sessions=0);self.restore_events.append(dict(kind='source-fenced',state=fenced))
  for db in ('floor_restored','floor_lost'):self.restore(db)
  self.floor.rotate();self.operator=self.credentials('operator');self.plan_public=self.tmp/'restore-plan-public';self.plan_public.mkdir();cfg=self.restore_config('floor_restored',NEXT);(self.operator/'config.json').write_bytes(common.encoded(cfg));(self.plan_public/'config.json').write_bytes(common.encoded(cfg))
  self.prepared=self.tool('prepare','config.json',self.plan_public,self.records);assert self.prepared['PlanDigest']==common.digest(canonical(self.prepared['Plan']));(self.out/'prepared-plan.json').write_bytes(common.encoded(self.prepared,True));self.plan=self.prepared['Plan']
  self.mark('actual-stale-logical-dump-restored-twice-source-fenced-new-CA-SPKI-and-public-only-plan')
  bad=self.tmp/'incomplete-public';bad.mkdir();(bad/'records.json').write_bytes(common.encoded(dict(Version='aprime-floor-retained/v1',Records=self.retained[:-1])));self.tool('prepare','config.json',self.plan_public,bad,ok=False)
  old=copy.deepcopy(self.retained);old[0]['Head']=json.loads(base64.b64decode(self.backup_heads['outcome']['body']));old[0]['Floor'].update(Sequence=self.backup_heads['outcome']['sequence'],Digest=self.backup_heads['outcome']['digest']);(bad/'records.json').write_bytes(common.encoded(dict(Version='aprime-floor-retained/v1',Records=old)));self.tool('prepare','config.json',self.plan_public,bad,ok=False)
  op=self.session('floor_restored',OPERATOR);baseline=self.catalog('floor_restored');op.expect(self.install_sql(self.plan),'42501','exact independent restore permit','no-restore-without-permit');assert self.catalog('floor_restored')==baseline
  self.permit('floor_restored',self.plan)
  for number,fault in enumerate(('partial','old-login','rollback','fork'),0x20):
   p=copy.deepcopy(self.plan);p['NextIncarnationID']=f'00000000-0000-0000-0000-{number:012x}'
   if fault=='partial':p['Entries'].pop()
   elif fault=='old-login':p['Entries'][0]['Writer']=floor.stand.WRITER
   else:
    e=next(e for e in p['Entries'] if e['Floor']['CheckpointID']==self.retained[0]['Floor']['CheckpointID']);h=json.loads(base64.b64decode(e['Body']))
    if fault=='rollback':h['Sequence']=self.backup_heads['outcome']['sequence']-1
    else:h=json.loads(base64.b64decode(self.backup_heads['outcome']['body']));h['CheckedAt']=self.retained[0]['Head']['CheckedAt']
    body=canonical(h);e['Body']=base64.b64encode(body).decode();e['Floor'].update(Sequence=h['Sequence'],Digest=common.digest(body))
   self.permit('floor_restored',p);op.expect(self.install_sql(p),'23514',{'partial':'complete unique','old-login':'fresh scoped','rollback':'rollback or fork','fork':'rollback or fork'}[fault],'restore-'+fault);assert self.catalog('floor_restored')==baseline
  writer=self.session('floor_restored',floor.stand.WRITER);writer.expect(self.install_sql(self.plan),'42501','permission denied','writer-cannot-cutover');op.expect('DELETE FROM floor_core.restore_permits;','42501','permission denied','restore-cannot-mint-or-reset-permit')
  op.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;');op.expect(self.install_sql(self.plan),'22023','writable primary READ COMMITTED','restore-non-RC');op.ok('ROLLBACK;');foreign=copy.deepcopy(self.plan);foreign['ServiceID']='00000000-0000-0000-0000-00000000ffff';op.expect(self.install_sql(foreign),'42501','restore LOGIN/OID/service denied','restore-foreign-service')
  self.mark('actual-owner-permit-complete-roster-forward-exact-heads-and-new-LOGINs-required')
  self.permit_control(op)
  self.floor.sql("CREATE FUNCTION public.restore_fail() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN RAISE EXCEPTION 'owned late cutover failure';END$$;CREATE TRIGGER owned_restore_failure AFTER INSERT ON floor_core.cutovers FOR EACH ROW EXECUTE FUNCTION public.restore_fail();",'floor_restored')
  self.tool('install','config.json',self.operator,self.records,ok=False);assert self.catalog('floor_restored')==baseline
  self.floor.sql('DROP TRIGGER owned_restore_failure ON floor_core.cutovers;DROP FUNCTION public.restore_fail();','floor_restored');self.mark('actual-late-cutover-failure-rolls-back-all-heads-principals-pointer-and-receipt')
  self.locked_cutover(writer)
  self.retired_control(writer)
  self.active_db='floor_restored';self.active_inc=NEXT;self.install_clients()
  self.tool('install','config.json',self.operator,self.records,ok=False);confirmed=self.tool('confirm','config.json',self.operator,self.records);assert confirmed['PlanDigest']==self.prepared['PlanDigest'] and confirmed['IncarnationID']==NEXT
  for name in ('outcome','witness'):
   (self.caches[name]['folder']/'head.json').write_bytes(self.caches[name]['initial']);self.verify_floor(name);self.recover_floor(name);self.verify_floor(name)
  self.adopt_floor('witness','Witness');self.recover_floor('witness',ok=False,mode='writer');self.verify_floor('witness',mode='recovery');self.mark('actual-new-incarnation-recovers-retained-deny-and-old-runtime-scope-refuses')
  self.floor.sql(f'ALTER ROLE {WRITER} RENAME TO restored_writer_parked;CREATE ROLE {WRITER} LOGIN;GRANT aprime_floor_writer TO {WRITER};','postgres')
  try:self.adopt_floor('witness','Witness',ok=False)
  finally:self.floor.sql(f'DROP ROLE {WRITER};ALTER ROLE restored_writer_parked RENAME TO {WRITER};','postgres')
  self.adopt_floor('witness','Witness');self.mark('actual-new-incarnation-still-binds-runtime-LOGIN-OID')
  self.lost_commit()
  self.floor.sql(f'ALTER ROLE {OPERATOR} RENAME TO restore_operator_parked;CREATE ROLE {OPERATOR} LOGIN;GRANT aprime_floor_restore TO {OPERATOR};','postgres')
  try:self.tool('confirm','lost.json',self.operator,self.records,ok=False)
  finally:self.floor.sql(f'DROP ROLE {OPERATOR};ALTER ROLE restore_operator_parked RENAME TO {OPERATOR};','postgres')
  self.tool('confirm','lost.json',self.operator,self.records);self.mark('actual-restore-operator-LOGIN-recreation-does-not-inherit-OID-enrollment')
  self.final={db:dict(catalog=json.loads(self.catalog(db)),heads={n:self.snapshot_at(db,inc,n) for n in self.caches}) for db,inc in [('floor_restored',NEXT),('floor_lost',LOST)]}
  assert not json.loads(self.p.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.mark('actual-restored-authorities-retain-exact-exported-heads-and-no-workload-pods')
 def permit_control(self,op):
  p=copy.deepcopy(self.plan);e=next(e for e in p['Entries'] if e['Floor']['CheckpointID']==self.retained[1]['Floor']['CheckpointID']);h=json.loads(base64.b64decode(e['Body']));h['WitnessEnvelope']=json.loads(base64.b64decode(self.backup_heads['witness']['body']))['WitnessEnvelope'];body=canonical(h);e['Body']=base64.b64encode(body).decode();e['Floor']['Digest']=common.digest(body);statement=self.install_sql(p);require_permit(op.call(statement)[0]);original=self.definition('floor_admin.reincarnate(bytea)');anchor='AND p.plan_digest=d';assert original.count(anchor)==1;mutant=original.replace(anchor,'AND (TRUE OR p.plan_digest=d)',1);self.floor.sql(mutant+';','floor_restored');op.ok('BEGIN;')
  try:
   try:require_permit(op.call(statement)[0])
   except RestorePermitAccepted as e:self.restore_controls.append(dict(name='exact-permit',detected=True,diagnostic=str(e),sourceDigest=common.digest(original.encode()),mutantDigest=common.digest(mutant.encode())))
   else:raise AssertionError('permit mutant not detected')
  finally:op.ok('ROLLBACK;');self.floor.sql(original+';','floor_restored')
  require_permit(op.call(statement)[0]);self.mark('actual-installed-plan-permit-removal-accepts-old-active-seed-and-named-oracle-detects')
 def locked_cutover(self,writer):
  f=self.retained[0]['Floor'];statement=f"SELECT * FROM floor_api.read_head('{SERVICE}','{PRIOR}','{f['CheckpointID']}','{f['EnrollmentID']}');";writer.ok('BEGIN;');pid=int(writer.ok('SELECT pg_backend_pid();')[0]);writer.ok(statement);cmd=self.tool_args('install','config.json',self.operator,self.records);child=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.extra_children.append(child);deadline=time.monotonic()+2.5;observed=False
  try:
   while time.monotonic()<deadline:
    found=self.floor.sql(f"SELECT EXISTS(SELECT 1 FROM pg_stat_activity a WHERE a.usename='{OPERATOR}' AND a.datname='floor_restored' AND a.wait_event_type='Lock' AND {pid}=ANY(pg_blocking_pids(a.pid)));",'postgres').strip()
    if found=='t':observed=True;break
    assert child.poll() is None,'restore crossed old shared incarnation lock';time.sleep(.03)
   assert observed,'actual incarnation blocker not observed (setup failure)';assert child.poll() is None
  finally:writer.ok('COMMIT;')
  stdout,stderr=child.communicate(timeout=25);self.extra_children.remove(child);r=dict(command=cmd,exitCode=child.returncode,stdout=stdout,stderr=stderr);self.recovery_processes.append(dict(action='install-locked',process=r));assert child.returncode==0,r;receipt=json.loads(stdout);assert receipt['PlanDigest']==self.prepared['PlanDigest'] and receipt['EnrollmentCount']==5;self.restore_faults.append(dict(kind='actual-service-row-lock-barrier',blockedByBackend=pid,observed=observed,process=r));self.mark('actual-cutover-waits-for-old-incarnation-transaction-COMMIT')
 def retired_control(self,writer):
  f=self.retained[0]['Floor'];statement=f"SELECT * FROM floor_api.read_head('{SERVICE}','{PRIOR}','{f['CheckpointID']}','{f['EnrollmentID']}');";require_retired(writer.call(statement)[0]);original=self.definition('floor_core.actor(uuid,uuid,uuid,uuid,boolean)');anchor='AND h.incarnation_id=inc FOR SHARE';assert original.count(anchor)==1;mutant=original.replace(anchor,'FOR SHARE',1);self.floor.sql(mutant+';','floor_restored')
  try:
   try:require_retired(writer.call(statement)[0])
   except RetiredIncarnationAccepted as e:self.restore_controls.append(dict(name='current-incarnation',detected=True,diagnostic=str(e),sourceDigest=common.digest(original.encode()),mutantDigest=common.digest(mutant.encode())))
   else:raise AssertionError('retired incarnation mutant not detected')
  finally:self.floor.sql(original+';','floor_restored')
  require_retired(writer.call(statement)[0]);self.mark('actual-installed-current-incarnation-removal-detected-and-restored')
 def install_clients(self):
  # Old CA/pin/credential cannot reconnect even when pointed at restored DB.
  old=copy.deepcopy(self.clients['witness']['writer']['config']);old['Authority']['Database']['Name']='floor_restored';self.verify_floor('witness',config=old)
  self.runtime_credentials={mode:self.credentials(mode) for mode in ('writer','recovery')}
  for name,record in zip(self.caches,self.retained):
   for mode in ('writer','recovery'):
    path=self.tmp/('restored-'+name+'-'+mode);shutil.copytree(self.runtime_credentials[mode],path);cfg=copy.deepcopy(self.clients[name][mode]['config']);cfg['Consumer']['Floor']=record['Floor'];cfg['Authority'].update(IncarnationID=NEXT);cfg['Authority']['Database'].update(Name='floor_restored',User=WRITER if mode=='writer' else READER,TLS=self.tls());(path/'config.json').write_bytes(common.encoded(cfg));self.clients[name][mode]=dict(folder=path,config=cfg)
 def lost_commit(self):
  cfg=self.restore_config('floor_lost',LOST);(self.operator/'lost.json').write_bytes(common.encoded(cfg));(self.plan_public/'lost.json').write_bytes(common.encoded(cfg));prepared=self.tool('prepare','lost.json',self.plan_public,self.records);self.permit('floor_lost',prepared['Plan']);before=self.catalog('floor_lost');self.tool('confirm','lost.json',self.operator,self.records,ok=False)
  private=self.tmp/'restore-proxy';private.mkdir(mode=0o700)
  for a,b in [('restore-ca.pem','ca.pem'),('restore-db.pem','database.pem'),('restore-db.key','database.key'),('restore-operator.pem','signer-db.pem'),('restore-operator.key','signer-db.key')]:shutil.copyfile(self.p.private/a,private/b)
  facade=SimpleNamespace(private=private,address=self.floor.address,port=self.floor.port);proxy=floor.current.publication.producer.CommitLoss(facade,1);override=copy.deepcopy(cfg);override['Database'].update(Address='127.0.0.1',Port=proxy.port);(self.operator/'lost-proxy.json').write_bytes(common.encoded(override))
  try:r=self.tool('install','lost-proxy.json',self.operator,self.records,ok=False);proxy.thread.join(3);assert proxy.committed.is_set() and not proxy.error,proxy.error
  finally:proxy.close()
  after=self.catalog('floor_lost');assert before!=after;self.tool('install','lost.json',self.operator,self.records,ok=False);receipt=self.tool('confirm','lost.json',self.operator,self.records);assert receipt['PlanDigest']==prepared['PlanDigest'] and receipt['IncarnationID']==LOST;assert self.catalog('floor_lost')==after;self.restore_faults.append(dict(kind='actual-cutover-lost-COMMIT',observedBackendCommit=True,before=json.loads(before),after=json.loads(after),process=r,confirmed=receipt));self.mark('actual-lost-cutover-COMMIT-no-receipt-no-retry-exact-explicit-confirm')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--kind',type=Path,required=True);p.add_argument('--kubectl',type=Path,required=True);p.add_argument('--build-cache',type=Path);args=p.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);lab=None;report=dict(passed=False,sourceRevision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip())
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-floor-recovery-') as tmp:
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.cases_restore();report.update(passed=True,versions=lab.p.versions,authority=lab.floor.info,newServerPin=lab.floor.next_pin,final=lab.final,binaryDigest=common.digest((lab.current_binary/'aprime-floor-recovery').read_bytes()))
   finally:report['cleanup']=lab.close()
 except Exception as e:report['error']=type(e).__name__+': '+str(e);raise
 finally:
  if lab:report.update(checks=lab.checks,recoveryProcesses=lab.recovery_processes,fencedProcesses=lab.fenced_processes,restoreEvents=lab.restore_events,restoreFaults=lab.restore_faults,controls=lab.restore_controls,recoverySessions=lab.recovery_sessions,sourceDigests=lab.p.source_digests,commands=lab.p.run.commands,sqlCommands=lab.p.stand.commands,floorCommands=lab.floor.commands,sourceEvents=lab.source_events,publications=lab.publications,providerAudit=getattr(lab.p,'provider_audit',[]))
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' restore checks; cleanup='+str(report['cleanup']),flush=True)
 return 0
if __name__=='__main__':raise SystemExit(main())
