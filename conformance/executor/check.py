#!/usr/bin/env python3
"""Owned PostgreSQL gate + real PEP process + owned loopback mTLS HTTP fixture.

This is not Kubernetes or the operationstore 001-014 bridge. Preparation,
qualification, reservation and claim inputs are explicitly privileged fixtures.
No external DB/cluster endpoint, image pull or hidden physical retry is accepted.
"""
import argparse
import base64
import copy
import datetime as dt
import hashlib
import http.server
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
common=module('pep_protocol',ROOT/'conformance/releaseauth/check.py')
gate=module('pep_gate',ROOT/'conformance/dispatchgate/postgresql/check.py')
admission=module('pep_pki',ROOT/'conformance/releaseadmission/check.py')
q=gate.literal


class CommitLoss:
 """Owned TLS-terminating PG fault proxy, not a hostile-network security test.

 It relays the real client's queries and drops only the backend COMMIT completion
 after observing it. Test PKI/credentials stay outside runtime/public evidence.
 """
 def __init__(self,suite):
  self.suite=suite;self.committed=threading.Event();self.error=None;self.connections=[]
  self.listener=socket.socket();self.listener.bind(('127.0.0.1',0));self.listener.listen(1);self.listener.settimeout(25);self.port=self.listener.getsockname()[1]
  self.thread=threading.Thread(target=self.serve,daemon=True);self.thread.start()
 @staticmethod
 def exact(conn,n):
  parts=[]
  while n:
   data=conn.recv(n)
   if not data:raise EOFError('PG proxy peer closed')
   parts.append(data);n-=len(data)
  return b''.join(parts)
 def serve(self):
  try:
   raw,_=self.listener.accept();raw.settimeout(25);assert self.exact(raw,8)==bytes.fromhex('0000000804d2162f');raw.sendall(b'S')
   p=self.suite.private
   server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.load_cert_chain(str(p/'database.pem'),str(p/'database.key'));server.load_verify_locations(str(p/'ca.pem'));server.verify_mode=ssl.CERT_REQUIRED
   front=server.wrap_socket(raw,server_side=True);self.connections.append(front)
   raw_back=socket.create_connection(('127.0.0.1',self.suite.port),timeout=25);raw_back.sendall(bytes.fromhex('0000000804d2162f'));assert self.exact(raw_back,1)==b'S'
   client=ssl.create_default_context(cafile=str(p/'ca.pem'));client.load_cert_chain(str(p/'db-client.pem'),str(p/'db-client.key'));back=client.wrap_socket(raw_back,server_hostname='db.fixture.test');self.connections.append(back)
   length=self.exact(front,4);back.sendall(length+self.exact(front,int.from_bytes(length,'big')-4));commit=threading.Event()
   def forward():
    try:
     while True:
      head=self.exact(front,5);payload=self.exact(front,int.from_bytes(head[1:],'big')-4)
      if head[:1]==b'Q' and payload.rstrip(b'\x00').strip().lower()==b'commit':commit.set()
      back.sendall(head+payload)
    except (OSError,EOFError):pass
   worker=threading.Thread(target=forward,daemon=True);worker.start()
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
 def close(self):self.thread.join(timeout=5)


class Suite:
 """Own test keys/DB/API and log only public protocol evidence and receipts."""
 openssl=admission.Suite.openssl
 key=admission.Suite.key
 cert=admission.Suite.cert
 def __init__(self,out,temporary,process_image,postgres_image):
  self.out,self.temporary=out,temporary;self.run=common.Run(out,process_image)
  self.run.image=json.loads(self.run.require(['docker','image','inspect',process_image]))[0]['Id']
  self.pg_image=json.loads(self.run.require(['docker','image','inspect',postgres_image]))[0]['Id']
  self.private=temporary/'signer';self.private.mkdir(mode=0o700);self.mount=[(self.private,'/sign',False)]
  self.binary=temporary/'binary';self.binary.mkdir();self.client=temporary/'client';self.client.mkdir(mode=0o700)
  self.hits=[];self.hits_lock=threading.Lock();self.mode='created';self.cases=[];self.processes=[];self.sessions=[];self.state_reads=[];self.handshake_hook=None;self.server=None
  inputs=list((ROOT/'internal').rglob('*.go'))+list((ROOT/'conformance/executor').rglob('*.go'))+[ROOT/p for p in ('go.mod','go.sum','conformance/executor/check.py','conformance/executor/mutate.py','conformance/releaseauth/check.py','conformance/releaseadmission/check.py','conformance/dispatchgate/postgresql/check.py','sql/dispatchgate/roles.sql','sql/dispatchgate/001_gate.sql','sql/dispatchgate/003_executor_pep.sql')]
  self.source_digests={str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in sorted(inputs)}
  suite=self
  class Stand(gate.Stand):
   """Start the executor fixture's disposable database with its test enrollment and
   record ownership of the process for cleanup.

   The enclosing suite obtains its own connection and records the observed executor
   operations.
   """
   def up(self):
    self.created=True
    self.run(['docker','run','--pull=never','--detach','--name',self.name,'--publish','127.0.0.1::5432','--label',suite.run.label,'-e','POSTGRES_HOST_AUTH_METHOD=reject','-e','POSTGRES_PASSWORD=unused-disposable-password',suite.pg_image])
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
     ready=subprocess.run(['docker','exec',self.name,'pg_isready','-U','postgres'],capture_output=True);logs=subprocess.run(['docker','logs',self.name],capture_output=True,text=True)
     if ready.returncode==0 and 'PostgreSQL init process complete' in logs.stdout+logs.stderr:break
     assert time.monotonic()<deadline;time.sleep(.1)
    self.version=self.script('postgres','SELECT version();').strip();assert 'PostgreSQL 18.' in self.version
    self.script('postgres',(ROOT/'sql/dispatchgate/roles.sql').read_text())
    self.script('postgres',"CREATE ROLE gate_worker_a LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; CREATE ROLE gate_worker_b LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; CREATE ROLE gate_platform LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; CREATE ROLE gate_platform_other LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT aprime_gate_executor TO gate_worker_a,gate_worker_b; GRANT aprime_gate_platform TO gate_platform,gate_platform_other;")
  self.stand=Stand(out)

 def setup(self):
  self.versions={'go':self.run.checked_container([],['go','version']).strip(),'openssl':self.run.checked_container([],['openssl','version']).strip(),'processImage':self.run.image,'postgresImage':self.pg_image}
  assert 'alpine' not in self.run.checked_container([],['cat','/etc/os-release']).lower()
  cache=self.temporary/'cache';cache.mkdir()
  print('Building Executor PEP process in ordinary Docker',flush=True)
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(cache,'/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/pep','./conformance/executor/process'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  self.key('ca');self.openssl(['req','-new','-x509','-key','/sign/ca.key','-out','/sign/ca.pem','-days','1','-subj','/CN=pep-disposable-root','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign'])
  self.cert('database','db.fixture.test','serverAuth');self.cert('db-client','gate_worker_a','clientAuth');self.cert('api','api.fixture.test','serverAuth');self.cert('mutate','executor','clientAuth')
  for name in ('release','artifact'):
   self.key(name);self.openssl(['pkey','-in','/sign/'+name+'.key','-pubout','-outform','DER','-out','/sign/'+name+'.der'])
  self.public={name:(self.private/(name+'.der')).read_bytes()[12:] for name in ('release','artifact')};assert all(len(v)==32 for v in self.public.values())
  self.openssl(['pkey','-in','/sign/api.key','-pubout','-outform','DER','-out','/sign/api.der']);self.api_pin=common.digest((self.private/'api.der').read_bytes())
  self.openssl(['pkey','-in','/sign/database.key','-pubout','-outform','DER','-out','/sign/database.der']);self.db_pin=common.digest((self.private/'database.der').read_bytes())
  self.openssl(['x509','-in','/sign/mutate.pem','-outform','DER','-out','/sign/mutate.der']);self.credential=common.digest((self.private/'mutate.der').read_bytes())
  self.stand.up();self.versions['postgres']=self.stand.version
  self.stand.database('gate_pep',(ROOT/'sql/dispatchgate/001_gate.sql').read_text())
  self.stand.script('gate_pep',(ROOT/'sql/dispatchgate/003_executor_pep.sql').read_text())
  self.stand.script('gate_pep',"INSERT INTO aprime_gate.executor_oid_pins SELECT rolname,oid FROM pg_roles WHERE rolname IN ('gate_worker_a','gate_worker_b');")
  self.stand.run(['docker','exec',self.stand.name,'mkdir','-p','/tmp/pep-tls'])
  for name in ('ca.pem','database.pem','database.key'):self.stand.run(['docker','cp',str(self.private/name),self.stand.name+':/tmp/pep-tls/'+name])
  self.stand.run(['docker','exec',self.stand.name,'chown','-R','postgres:postgres','/tmp/pep-tls']);self.stand.run(['docker','exec',self.stand.name,'chmod','600','/tmp/pep-tls/database.key'])
  hba=self.stand.script('postgres','SHOW hba_file;').strip();(self.private/'pg_hba.conf').write_text('local all all trust\nhostssl all gate_worker_a 0.0.0.0/0 cert\nhost all all 0.0.0.0/0 reject\n');self.stand.run(['docker','cp',str(self.private/'pg_hba.conf'),self.stand.name+':'+hba])
  self.stand.script('postgres',"ALTER SYSTEM SET ssl='on'; ALTER SYSTEM SET ssl_cert_file='/tmp/pep-tls/database.pem'; ALTER SYSTEM SET ssl_key_file='/tmp/pep-tls/database.key'; ALTER SYSTEM SET ssl_ca_file='/tmp/pep-tls/ca.pem'; SELECT pg_reload_conf();")
  self.port=int(json.loads(self.stand.run(['docker','inspect','--format','{{json .NetworkSettings.Ports}}',self.stand.name]))['5432/tcp'][0]['HostPort'])
  suite=self
  class API(http.server.BaseHTTPRequestHandler):
   """Handle local Kubernetes requests for the executor experiment.

   Recording the method and request body at the server lets the test distinguish a TLS
   connection from an actual application request.
   """
   protocol_version='HTTP/1.1'
   def do_POST(self):
    body=self.rfile.read(int(self.headers.get('Content-Length','0')))
    with suite.hits_lock:suite.hits.append(dict(method=self.command,uri=self.path,bodyDigest=common.digest(body)))
    if suite.mode=='lost':self.connection.shutdown(2);self.connection.close();return
    code={'created':201,'redirect':307,'exists':409}[suite.mode];data=b'{"kind":"Deployment"}'
    self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
    if suite.mode=='redirect':self.send_header('Location','/must-not-follow')
    self.end_headers();self.wfile.write(data)
   def do_GET(self):raise AssertionError('Executor changed POST to GET')
   def log_message(self,*args):pass
  self.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),API)
  tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.minimum_version=ssl.TLSVersion.TLSv1_3;tls.load_cert_chain(str(self.private/'api.pem'),str(self.private/'api.key'));tls.load_verify_locations(str(self.private/'ca.pem'));tls.verify_mode=ssl.CERT_REQUIRED
  tls.set_servername_callback(lambda *_:self.handshake_hook() if self.handshake_hook else None)
  self.server.socket=tls.wrap_socket(self.server.socket,server_side=True);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.endpoint='https://127.0.0.1:'+str(self.server.server_port)
  for src,dest in [('ca.pem','ca.pem'),('db-client.pem','db.pem'),('db-client.key','db.key'),('mutate.pem','kube.pem'),('mutate.key','kube.key')]:shutil.copyfile(self.private/src,self.client/dest)
  (self.out/'public').mkdir()

 def sign(self,doc,key):
  payload=common.encoded(doc,True);kind=common.PAYLOAD_TYPE.encode();frame=b'DSSEv1 '+str(len(kind)).encode()+b' '+kind+b' '+str(len(payload)).encode()+b' '+payload;(self.private/'message.pae').write_bytes(frame)
  self.openssl(['pkeyutl','-sign','-rawin','-inkey','/sign/'+key+'.key','-in','/sign/message.pae','-out','/sign/message.sig'])
  envelope=common.encoded(dict(payloadType=common.PAYLOAD_TYPE,payload=base64.b64encode(payload).decode(),signatures=[dict(keyid='misleading-untrusted-hint',sig=base64.b64encode((self.private/'message.sig').read_bytes()).decode())]))
  return dict(Envelope=base64.b64encode(envelope).decode(),Payload=base64.b64encode(payload).decode(),PayloadDigest=common.digest(payload))

 def prepared(self,name,fault=None):
  c=gate.Case(self.stand,'gate_pep',name);self.sessions.append(c)
  now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0);stamp=common.stamp;expiry=stamp(now+dt.timedelta(minutes=10));artifact='sha256:'+'a'*64
  body=common.encoded(dict(apiVersion='apps/v1',kind='Deployment',metadata=dict(name='app-1',namespace='ns',annotations={'example.invalid/owner':'owner'}),spec=dict(replicas=1,selector=dict(matchLabels={'app':'sample'}),template=dict(metadata=dict(labels={'app':'sample'}),spec=dict(containers=[dict(name='app',image='registry.example.test/app@'+artifact)])))))
  session=dict(ID='session',Digest='session-digest',CredentialDigest=self.credential,Capability='mutate_owned',ClusterIdentity='sha256:'+'c'*64,EndpointDigest=common.digest(self.endpoint.encode()),LeafSPKIDigest=self.api_pin,Profile='direct_mtls')
  if fault=='pin':session['LeafSPKIDigest']='sha256:'+'f'*64
  expected=dict(controlDomainID='domain',canonicalizationVersion='aprime/deployment-template-bytes/v1',predicateType='https://example.invalid/release/v1',artifactDigest=artifact,specDigest=common.digest(body),clusterIdentity=session['ClusterIdentity'],namespace='ns',resourceName='release',deploymentName='app-1',container='app',clientRequestID='request',sourceRevision='a'*40,authorizationLocator='locator',transportProfile='direct_mtls',allowedConfigRepositories=['https://git.example.test/config'],trustEpoch=1)
  intent=dict(intent_id='intent',revision=1,stream='stream',request_key='request',principal='release-bot',transport='direct_mtls',name='app-1',container='app',payload_digest=expected['specDigest'],artifact_digest=artifact,authorization='authorization',policy='guard-policy')
  command=dict(Key=dict(Store=dict(UUID=gate.STORE,SchemaVersion=1,CanonicalizationVersion=1),Scope=dict(ControlDomainID='domain',PlacementID='placement-1',CoordinationID='coord-1'),WorkerID='worker-a',Epoch=7,Identity=dict(OperationID='operation-1',EffectID='effect-1',PlanID='plan-1')),AttemptID='attempt-1',CommandRef='command-1',GuardRef='guard-1',ReservationRef='reservation-1',Generation=dict(Version=1,AdmissionEpoch=1),RosterVersion=1,ClusterGeneration=1,PlanDigest='plan-digest',ActionDigest='action-digest',PreconditionDigest='precondition-digest',Kind='create',OwnerRef='owner',OwnerAnnotation='example.invalid/owner',Session=session,Context=dict(Expected=expected,Intent=intent))
  def authority(purpose,principal,key):return dict(controlDomainID='domain',keyID=key+'-key',principal=principal,purpose=purpose,status='active',trustEpoch=1,notBefore=stamp(now-dt.timedelta(hours=1)),notAfter=stamp(now+dt.timedelta(hours=1)),publicKeyDigest=common.digest(self.public[key]))
  release_authority=authority('release_authority','release-bot','release');artifact_authority=authority('artifact','artifact-issuer','artifact')
  pred={k:expected[k] for k in ('controlDomainID','canonicalizationVersion','specDigest','clusterIdentity','namespace','resourceName','deploymentName','container','clientRequestID','sourceRevision','authorizationLocator','transportProfile')};pred.update(principal='release-bot',releaseAuthorityKeyID='release-key',intentRevision='b'*40,configRepository=expected['allowedConfigRepositories'][0],notAfter=expiry,action='deploy')
  statement=lambda uri,p:dict(_type=common.STATEMENT_TYPE,subject=[dict(digest=dict(sha256='a'*64))],predicateType=uri,predicate=p)
  release=self.sign(statement(expected['predicateType'],pred),'release')
  art=self.sign(statement('https://example.invalid/artifact-permission/v1',dict(controlDomainID='domain',issuer='artifact-issuer',authorityKeyID='artifact-key',policyVersion='artifact-policy/v1',trustEpoch=1,notAfter=expiry,action='deploy')),'artifact')
  if fault=='release-signature':
   frame=json.loads(base64.b64decode(release['Envelope']));sig=bytearray(base64.b64decode(frame['signatures'][0]['sig']));sig[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(sig).decode();release['Envelope']=base64.b64encode(common.encoded(frame)).decode()
  trust=dict(Policy=dict(Release=release_authority,Artifact=dict(Authority=artifact_authority,Envelope=art['Envelope'],PayloadDigest=art['PayloadDigest'],PredicateType='https://example.invalid/artifact-permission/v1',PolicyVersion='artifact-policy/v1'),Session=session,ProfileRef='P0',QualificationRef='synthetic-qualified-P0'),ReleasePublicKey=base64.b64encode(self.public['release']).decode(),ArtifactPublicKey=base64.b64encode(self.public['artifact']).decode())
  if fault=='artifact-purpose':trust['Policy']['Artifact']['Authority']['purpose']='release_authority'
  binding=dict(command=command,template=base64.b64encode(body).decode(),release=release,guardNotAfter=expiry,sessionNotAfter=expiry,guardDecision='deny' if fault=='guard-deny' else 'allow')
  c.admin.ok('UPDATE aprime_gate.prepared_attempts SET bindings='+q(json.dumps(binding))+'::jsonb WHERE '+c.where()+" AND attempt_id='attempt-1';")
  c.admin.ok('INSERT INTO aprime_gate.executor_preparation_pins SELECT store_uuid,cluster_id,attempt_id,\'gate_worker_a\',(SELECT oid FROM pg_roles WHERE rolname=\'gate_worker_a\'),\'sha256:\'||encode(sha256(convert_to(bindings::text,\'UTF8\')),\'hex\') FROM aprime_gate.prepared_attempts WHERE '+c.where()+" AND attempt_id='attempt-1';")
  marker=c.connect('gate_worker_a').value(c.marker())
  wanted=dict(Marker=dict(Gate=dict(Store=command['Key']['Store'],Cluster=c.cluster),MarkerID=marker['marker_id']),InvocationID='invocation-1',Command=command)
  if fault=='foreign-command':wanted=copy.deepcopy(wanted);wanted['Command']['CommandRef']='foreign'
  options=lambda cert,key,pin,server:dict(CAFile='/client/ca.pem',CertificateFile='/client/'+cert,KeyFile='/client/'+key,ServerName=server,LeafSPKIDigest=pin)
  cfg=dict(Expected=wanted,Template=base64.b64encode(body).decode(),PolicyFile='/client/policy.json',Endpoint=self.endpoint,KubernetesTLS=options('kube.pem','kube.key',self.api_pin,'api.fixture.test'),Database=dict(Address='127.0.0.1',Port=self.port,Name='gate_pep',User='gate_worker_a',TLS=options('db.pem','db.key',self.db_pin,'db.fixture.test')))
  if fault=='pin':cfg['KubernetesTLS']['LeafSPKIDigest']=session['LeafSPKIDigest']
  return c,cfg,trust

 def invoke(self,cfg,trust):
  (self.client/'config.json').write_bytes(common.encoded(cfg));self.write_policy(trust)
  public=dict(Expected=cfg['Expected'],Template=cfg['Template'],Trust=trust);(self.out/'public'/f'{len(self.processes):03d}.json').write_bytes(common.encoded(public,True))
  command=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={self.client},dst=/client,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/pep','/client/config.json']
  result=self.run.command(command,timeout=45);self.processes.append(result);return result,json.loads(result['stdout']) if result['stdout'] else None
 def write_policy(self,trust):
  temp=self.client/'policy.next';temp.write_bytes(common.encoded(trust));temp.replace(self.client/'policy.json')
 def state(self,c):
  statement='SELECT jsonb_build_object(\'states\',(SELECT jsonb_agg(state ORDER BY ledger_version) FROM aprime_gate.use_events WHERE '+c.where()+'),\'holds\',(SELECT count(*) FROM aprime_gate.holds WHERE '+c.where()+'));'
  value=c.admin.value(statement);self.state_reads.append(dict(cluster=c.cluster,statement=statement,value=value));return value
 def mark(self,name):self.cases.append(name);print(name+': PASS',flush=True)

 def cases_run(self):
  c,cfg,trust=self.prepared('one-create');before=len(self.hits);r,result=self.invoke(cfg,trust)
  assert r['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==201 and len(self.hits)==before+1,r
  assert self.hits[-1]['uri']=='/apis/apps/v1/namespaces/ns/deployments?fieldManager=a-prime-executor'
  assert self.hits[-1]['bodyDigest']==common.digest(base64.b64decode(cfg['Template']))
  state=self.state(c);assert state['states']==['unused','use_authorized'] and state['holds']==1
  for invocation in ('invocation-1','new-invocation'):
   cfg['Expected']['InvocationID']=invocation;r,result=self.invoke(cfg,trust);assert r['exitCode']==1 and not result['UseCommitted'] and len(self.hits)==before+1
  self.mark('fresh-confirmed-consume-one-exact-POST-no-replay')
  for fault in ('release-signature','artifact-purpose','foreign-command','guard-deny','pin'):
   c,cfg,trust=self.prepared(fault,fault);before=len(self.hits);r,result=self.invoke(cfg,trust);assert r['exitCode']==1 and len(self.hits)==before,r
   used=fault=='pin';assert result and result['UseCommitted']==used,(fault,r)
   assert self.state(c)['states']==(['unused','use_authorized'] if used else ['unused'])
   self.mark(fault+'-refuses-HTTP')
  for mode in ('redirect','exists','lost'):
   c,cfg,trust=self.prepared(mode);self.mode=mode;before=len(self.hits);r,result=self.invoke(cfg,trust);assert result['UseCommitted'] and len(self.hits)==before+1
   assert r['exitCode']==(1 if mode=='lost' else 0),r
   r,_=self.invoke(cfg,trust);assert r['exitCode']==1 and len(self.hits)==before+1
   self.mark(mode+'-does-not-retry-or-release-hold')
  self.mode='created'
  c,cfg,trust=self.prepared('revoke-during-tls');before=len(self.hits)
  def revoke():
   changed=copy.deepcopy(trust);changed['Policy']['Artifact']['Authority']['status']='revoked';self.write_policy(changed)
  self.handshake_hook=revoke
  try:r,result=self.invoke(cfg,trust)
  finally:self.handshake_hook=None
  assert r['exitCode']==1 and result['UseCommitted'] and len(self.hits)==before,r
  self.mark('current-artifact-revocation-after-TLS-stops-HTTP')
  for fault in ('closed','lease','worker','oid'):
   c,cfg,trust=self.prepared('stale-'+fault);before=len(self.hits)
   if fault=='closed':c.connect('gate_platform').value(c.close_sql())
   elif fault=='lease':c.admin.ok('UPDATE aprime_gate.claims SET lease_until=clock_timestamp()-interval \'1 second\' WHERE '+c.where()+';')
   elif fault=='worker':c.admin.ok('UPDATE aprime_gate.claims SET worker_id=\'worker-b\',epoch=8 WHERE '+c.where()+';')
   else:c.admin.ok("UPDATE aprime_gate.executor_oid_pins SET role_oid=1 WHERE login='gate_worker_a';")
   try:r,result=self.invoke(cfg,trust)
   finally:
    if fault=='oid':c.admin.ok("UPDATE aprime_gate.executor_oid_pins SET role_oid='gate_worker_a'::regrole::oid WHERE login='gate_worker_a';")
   assert r['exitCode']==1 and not result['UseCommitted'] and len(self.hits)==before and self.state(c)['states']==['unused'],r
   self.mark('stale-'+fault+'-stops-before-consume')
  c,cfg,trust=self.prepared('lost-commit');before=len(self.hits);proxy=CommitLoss(self);cfg['Database']['Port']=proxy.port
  try:r,result=self.invoke(cfg,trust)
  finally:proxy.close()
  assert proxy.committed.is_set() and not proxy.error,(proxy.error,r)
  assert r['exitCode']==1 and not result['UseCommitted'] and len(self.hits)==before and self.state(c)['states']==['unused','use_authorized'],r
  cfg['Database']['Port']=self.port;r,_=self.invoke(cfg,trust);assert r['exitCode']==1 and len(self.hits)==before
  self.mark('real-lost-COMMIT-response-consumes-without-HTTP-or-replay')

 def close(self):
  if self.server:self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)
  for case in self.sessions:
   for session in case.sessions:session.close()
  return self.stand.down()


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--image',default='golang:latest');parser.add_argument('--postgres-image',default='postgres:latest');args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
 report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-pep-') as temporary:
   suite=Suite(out,Path(temporary),args.image,args.postgres_image)
   try:suite.setup();suite.cases_run();report.update(passed=True,versions=suite.versions,binaryDigest=common.digest((suite.binary/'pep').read_bytes()))
   finally:report['cleanup']=suite.close()
 finally:
  if suite:report.update(cases=suite.cases,requests=suite.hits,commands=suite.run.commands,sqlCommands=suite.stand.commands,processes=suite.processes,stateReads=suite.state_reads,sourceDigests=suite.source_digests)
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['cases']))+' PEP cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
