"""Owned independent PostgreSQL instance/CA/roles, separate from producer state.

Only fixture operator holds CA/server keys. Runtime gets scoped floor client
credentials, never PG data files or producer credentials. close owns its resources.
"""
import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SERVICE='00000000-0000-0000-0000-00000000fb01'
INCARNATION='00000000-0000-0000-0000-00000000fb02'
WRITER='floor_consumer_writer'
RECOVERY='floor_consumer_recovery'
INTRUDER='floor_consumer_intruder'


class Stand:
 """An independent primary with its own anonymous data volume and CA."""
 def __init__(self,lab):
  self.lab=lab;self.p=lab.p;self.name='aprime-floor-'+uuid.uuid4().hex[:12];self.network=self.name+'-net';self.label='aprime.floor-conformance='+uuid.uuid4().hex;self.address='172.30.228.10';self.port=5432;self.created=False;self.network_created=False;self.commands=[];self.sessions=[];self.transcript=[]
 def command(self,args,data=None):
  r=subprocess.run(args,input=data,capture_output=True,text=True,timeout=60);self.commands.append(dict(command=args,exitCode=r.returncode,stdout=r.stdout,stderr=r.stderr));assert r.returncode==0,(args,r.stderr[-1500:],r.stdout[-1500:]);return r.stdout
 def psql(self,database='floor',role='postgres',stop=True):return ['docker','exec','-i','-e','PGOPTIONS=-c statement_timeout=15000',self.name,'psql','-X','-qAt','-v','VERBOSITY=verbose','-v','ON_ERROR_STOP='+('1' if stop else '0'),'-U',role,'-d',database]
 def sql(self,text,database='floor'):return self.command(self.psql(database),text)
 def session(self,role):
  # Use the preserved source's real LOGIN psql journal/oracles, not SET ROLE.
  session=self.lab.Session(self,'floor',role,self.transcript);self.sessions.append(session);return session
 def setup(self):
  p=self.p;p.key('floor-ca');p.openssl(['req','-new','-x509','-key','/sign/floor-ca.key','-out','/sign/floor-ca.pem','-days','1','-subj','/CN=independent-floor-root','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign'])
  for name,cn,purpose in [('floor-db','floor.fixture.test','serverAuth'),('floor-writer',WRITER,'clientAuth'),('floor-recovery',RECOVERY,'clientAuth'),('floor-intruder',INTRUDER,'clientAuth')]:
   p.key(name);(p.private/(name+'.ext')).write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage='+purpose+'\nsubjectAltName=DNS:'+cn+(',DNS:db.fixture.test' if name=='floor-db' else '')+'\n');p.openssl(['req','-new','-key','/sign/'+name+'.key','-out','/sign/'+name+'.csr','-subj','/CN='+cn]);p.openssl(['x509','-req','-in','/sign/'+name+'.csr','-CA','/sign/floor-ca.pem','-CAkey','/sign/floor-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/'+name+'.ext','-out','/sign/'+name+'.pem'])
  p.openssl(['pkey','-in','/sign/floor-db.key','-pubout','-outform','DER','-out','/sign/floor-db.der']);self.pin=self.lab.digest((p.private/'floor-db.der').read_bytes())
  self.command(['docker','network','create','--internal','--subnet','172.30.228.0/24','--label',self.label,self.network]);self.network_created=True
  self.command(['docker','run','--detach','--pull=never','--name',self.name,'--network',self.network,'--ip',self.address,'--label',self.label,'-e','POSTGRES_HOST_AUTH_METHOD=reject','-e','POSTGRES_PASSWORD=unused-floor-fixture',p.postgres_image]);self.created=True
  deadline=time.monotonic()+45
  while True:
   ready=subprocess.run(['docker','exec',self.name,'pg_isready','-U','postgres'],capture_output=True);logs=subprocess.run(['docker','logs',self.name],capture_output=True,text=True)
   if ready.returncode==0 and 'PostgreSQL init process complete' in logs.stdout+logs.stderr:break
   assert time.monotonic()<deadline,'independent floor PG readiness';time.sleep(.1)
  self.sql('CREATE DATABASE floor;','postgres')
  for filename in ('floor-db.pem','floor-db.key','floor-ca.pem'):self.command(['docker','cp',str(p.private/filename),self.name+':/tmp/'+filename])
  self.command(['docker','exec','-u','0',self.name,'chown','postgres:postgres','/tmp/floor-db.pem','/tmp/floor-db.key','/tmp/floor-ca.pem']);self.command(['docker','exec','-u','0',self.name,'chmod','600','/tmp/floor-db.key'])
  self.sql("ALTER SYSTEM SET ssl='on';ALTER SYSTEM SET ssl_cert_file='/tmp/floor-db.pem';ALTER SYSTEM SET ssl_key_file='/tmp/floor-db.key';ALTER SYSTEM SET ssl_ca_file='/tmp/floor-ca.pem';ALTER SYSTEM SET ssl_min_protocol_version='TLSv1.3';")
  hba=self.sql('SHOW hba_file;').strip();path=p.private/'floor-hba.conf';path.write_text('local all all trust\nhostssl floor all 0.0.0.0/0 cert\nhost all all 0.0.0.0/0 reject\n');self.command(['docker','cp',str(path),self.name+':'+hba]);self.sql('SELECT pg_reload_conf();')
  self.sql((ROOT/'sql/checkpointfloor/001_independent_floor.sql').read_text())
  self.sql(f"CREATE ROLE {WRITER} LOGIN;GRANT aprime_floor_writer TO {WRITER};CREATE ROLE {RECOVERY} LOGIN;GRANT aprime_floor_recovery TO {RECOVERY};CREATE ROLE {INTRUDER} LOGIN;GRANT aprime_floor_writer TO {INTRUDER};INSERT INTO floor_core.services VALUES('{SERVICE}','{INCARNATION}');")
  self.info=dict(version=self.sql('SELECT version();').strip(),image=p.postgres_image,address=self.address,service=SERVICE,incarnation=INCARNATION,serverPin=self.pin,independentLabel=self.label);assert 'PostgreSQL 18.' in self.info['version']
 def enroll(self,head,data,digest):
  c,e=head['CheckpointID'],head['EnrollmentID'];self.sql(f"INSERT INTO floor_core.enrollments VALUES('{SERVICE}','{INCARNATION}','{c}','{e}');INSERT INTO floor_core.history VALUES('{SERVICE}','{INCARNATION}','{c}','{e}',{head['Sequence']},decode('{data.hex()}','hex'),'{digest}',clock_timestamp(),SESSION_USER,SESSION_USER::regrole::oid);INSERT INTO floor_core.heads VALUES('{SERVICE}','{INCARNATION}','{c}','{e}',{head['Sequence']});INSERT INTO floor_core.principals SELECT rolname,oid,'{SERVICE}','{INCARNATION}','{c}','{e}',CASE rolname WHEN '{WRITER}' THEN 'writer' ELSE 'recovery' END FROM pg_roles WHERE rolname IN ('{WRITER}','{RECOVERY}');")
 def snapshot(self,cid,eid):return json.loads(self.sql(f"SELECT jsonb_build_object('sequence',h.sequence,'digest',e.digest,'body',replace(encode(e.body,'base64'),E'\\n',''),'history',(SELECT count(*) FROM floor_core.history a WHERE a.checkpoint_id=h.checkpoint_id AND a.enrollment_id=h.enrollment_id)) FROM floor_core.heads h JOIN floor_core.history e USING(service_id,incarnation_id,checkpoint_id,enrollment_id,sequence) WHERE h.checkpoint_id='{cid}' AND h.enrollment_id='{eid}';"))
 def credentials(self,name,mode):
  folder=self.lab.tmp/('floor-client-'+name+'-'+mode);folder.mkdir(mode=0o700);prefix='floor-writer' if mode=='writer' else 'floor-recovery'
  for src,dst in [('floor-ca.pem','ca.pem'),(prefix+'.pem','db.pem'),(prefix+'.key','db.key')]:shutil.copyfile(self.p.private/src,folder/dst)
  (folder/'db.key').chmod(0o600);return folder
 def close(self):
  for s in self.sessions:s.close()
  self.sessions=[];clean=True
  if self.created:
   logs=subprocess.run(['docker','logs',self.name],capture_output=True,text=True);(self.lab.out/'floor-postgres.txt').write_text(logs.stdout+logs.stderr);self.command(['docker','rm','--force','--volumes',self.name]);self.created=False
  if self.network_created:self.command(['docker','network','rm',self.network]);self.network_created=False
  check=subprocess.run(['docker','ps','-aq','--filter','label='+self.label],capture_output=True,text=True);clean=check.returncode==0 and not check.stdout.strip();self.cleaned=clean;return clean
