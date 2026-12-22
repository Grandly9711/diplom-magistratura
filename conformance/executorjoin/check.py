#!/usr/bin/env python3
"""Owned operationstore 001-015 -> gate -> real crypto/mTLS Create PEP.

Authorizer/intake/Guard and PEP are separate Go processes with separate client
credentials. Producer/coordinator calls use actual scoped SQL APIs. Enrollment,
current local policy, clock qualification and preflight remain operator fixtures;
the HTTP server is not Kubernetes. No external DB/cluster or image pull is used.
"""
import argparse
import base64
import copy
import datetime as dt
import http.server
import importlib.util
import json
import os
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
admission=module('joined_admission',ROOT/'conformance/releaseadmission/check.py')
pep=module('joined_pep',ROOT/'conformance/executor/check.py')
common,m,q,sql=admission.common,admission.m,admission.q,admission.sql
MIGRATION=ROOT/'sql/operationstore/015_executor_dispatch.sql'
LANE='11111111-0000-0000-0000-000000000001'
CLUSTER=m.ad.ei.binding.CLUSTER
EXECUTOR='joined_executor'

def marker_sql(f):
 return sql('commit_admitted_dispatch',admission.STORE,1,1,CLUSTER,f.aid,1)


class CommitLoss(pep.CommitLoss):
 """Same owned test-PKI fault as PEP conformance, explicit internal DB IP.

 The listener remains loopback; no published port or ambient endpoint is used.
 """
 def serve(self):
  try:
   raw,_=self.listener.accept();raw.settimeout(25);assert self.exact(raw,8)==bytes.fromhex('0000000804d2162f');raw.sendall(b'S')
   p=self.suite.private
   server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.load_cert_chain(str(p/'database.pem'),str(p/'database.key'));server.load_verify_locations(str(p/'ca.pem'));server.verify_mode=ssl.CERT_REQUIRED
   front=server.wrap_socket(raw,server_side=True);self.connections.append(front)
   raw_back=socket.create_connection((self.suite.address,self.suite.port),timeout=25);raw_back.sendall(bytes.fromhex('0000000804d2162f'));assert self.exact(raw_back,1)==b'S'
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


class Suite(admission.Suite):
 """Own both schemas and an enrolled lab target; retain complete public receipts."""
 def __init__(self,*args):
  super().__init__(*args);self.hits=[];self.hits_lock=threading.Lock();self.state_reads=[];self.all_cases=[];self.server=None;self.handshake_hook=None;self.tls_accepts=[];self.tls_probe={}
  inputs=list((ROOT/'internal').rglob('*.go'))+list((ROOT/'conformance/executor').rglob('*.go'))+list((ROOT/'sql/operationstore').glob('*.sql'))+[ROOT/p for p in ('go.mod','go.sum','conformance/executorjoin/check.py','conformance/executor/check.py','conformance/releaseadmission/check.py','conformance/releaseadmission/fixture/main.go','sql/dispatchgate/001_gate.sql','sql/dispatchgate/003_executor_pep.sql','sql/dispatchgate/roles.sql')]
  self.source_digests={str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in sorted(inputs)}

 def setup(self,source=None):
  super().setup();self.case.dispose()
  cache=self.temporary/'pep-cache';cache.mkdir()
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(cache,'/cache',False),(self.binary,'/bin-out',False)],
   ['go','build','-buildvcs=false','-trimpath','-o','/bin-out/pep','./conformance/executor/process'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  self.cert('api','api.fixture.test','serverAuth');self.cert('mutate','mutator','clientAuth');self.cert('db-client',EXECUTOR,'clientAuth');self.key('artifact')
  self.openssl(['pkey','-in','/sign/artifact.key','-pubout','-outform','DER','-out','/sign/artifact.der']);self.artifact_public=(self.private/'artifact.der').read_bytes()[12:]
  self.openssl(['pkey','-in','/sign/api.key','-pubout','-outform','DER','-out','/sign/api.der']);self.api_pin=common.digest((self.private/'api.der').read_bytes())
  self.openssl(['x509','-in','/sign/mutate.pem','-outform','DER','-out','/sign/mutate.der']);self.credential=common.digest((self.private/'mutate.der').read_bytes())
  suite=self
  class API(http.server.BaseHTTPRequestHandler):
   """Handle the fixture's Create request and return the synthetic Deployment response.

   The suite records the POST separately from the TLS accept so a connection alone
   cannot count as a dispatched operation.
   """
   protocol_version='HTTP/1.1'
   def do_POST(self):
    body=self.rfile.read(int(self.headers['Content-Length']))
    with suite.hits_lock:suite.hits.append(dict(uri=self.path,bodyDigest=common.digest(body)))
    data=b'{"kind":"Deployment"}';self.send_response(201);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
   def log_message(self,*args):pass
  class Server(http.server.ThreadingHTTPServer):
   """Record the negotiated TLS version and authenticated peer subject when a fixture
   connection is accepted.

   The HTTP handler separately records whether that connection delivered a Create
   request.
   """
   def get_request(self):
    conn,address=super().get_request();suite.tls_accepts.append(dict(version=conn.version(),peer=conn.getpeercert()['subject']));return conn,address
  self.server=Server(('127.0.0.1',0),API)
  tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.minimum_version=ssl.TLSVersion.TLSv1_3;tls.load_cert_chain(str(self.private/'api.pem'),str(self.private/'api.key'));tls.load_verify_locations(str(self.private/'ca.pem'));tls.verify_mode=ssl.CERT_REQUIRED
  def handshake(*_):
   if self.handshake_hook:self.handshake_hook()
  tls.set_servername_callback(handshake)
  self.server.socket=tls.wrap_socket(self.server.socket,server_side=True);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.endpoint='https://127.0.0.1:'+str(self.server.server_port)
  self.port=5432
  self.stand.script('postgres',(ROOT/'sql/dispatchgate/roles.sql').read_text()+f"CREATE ROLE {EXECUTOR} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;")
  for path in ('sql/dispatchgate/001_gate.sql','sql/dispatchgate/003_executor_pep.sql'):
   self.stand.script('release_template',(ROOT/path).read_text())
  self.stand.script('release_template',source if source is not None else MIGRATION.read_text())
  self.stand.script('release_template',f"GRANT pipeline_pep_executor,aprime_gate_executor TO {EXECUTOR};")
  self.stand.script('postgres',f"ALTER ROLE {EXECUTOR} SET log_statement='all';")
  self.policy['canonicalizationVersion']='aprime/deployment-template-bytes/v1'
  self.stand.script('release_template',f"""
UPDATE pipeline_admission.release_domains SET spec_version='aprime/deployment-template-bytes/v1' WHERE scope_id='{m.ad.SCOPE_A}';
ALTER TABLE pipeline_core.cluster_identities DISABLE TRIGGER admission_provenance_immutable;
UPDATE pipeline_core.cluster_identities SET endpoint_digest='{common.digest(self.endpoint.encode())}',ca_or_spki_digest='{self.api_pin}' WHERE cluster_identity_id='{CLUSTER}';
ALTER TABLE pipeline_core.cluster_identities ENABLE TRIGGER admission_provenance_immutable;
INSERT INTO aprime_gate.store_identity VALUES('{admission.STORE}',1,1);
INSERT INTO aprime_gate.gates(store_uuid,cluster_id,stage,profile_ref,scope_set_version,qualification_ref) VALUES('{admission.STORE}','{CLUSTER}','open','P0',1,'operator-lab-P0');
INSERT INTO aprime_gate.scopes(store_uuid,cluster_id,domain_id,placement_id,coordination_id,namespace,deployment) VALUES('{admission.STORE}','{CLUSTER}','domain-a','placement','coordination','test-ns','test-app');
INSERT INTO aprime_gate.principals VALUES('{EXECUTOR}','executor','executor-a');
INSERT INTO aprime_gate.principals VALUES('admit_coordinator_a','platform',NULL);
INSERT INTO aprime_gate.platform_clusters VALUES('admit_coordinator_a','{admission.STORE}','{CLUSTER}');
GRANT aprime_gate_platform TO admit_coordinator_a;
INSERT INTO aprime_gate.executor_oid_pins SELECT rolname,oid FROM pg_roles WHERE rolname='{EXECUTOR}';
INSERT INTO aprime_gate.executor_scopes VALUES('{EXECUTOR}','{admission.STORE}','{CLUSTER}','domain-a','placement','coordination');
INSERT INTO pipeline_admission.dispatch_lanes SELECT '{LANE}','{m.ad.SCOPE_A}','{admission.STORE}','{CLUSTER}','domain-a','placement','coordination','admit_worker_a','admit_worker_a'::regrole::OID,'{EXECUTOR}','{EXECUTOR}'::regrole::OID,'example.invalid/owner';
""")
  hba=self.stand.script('postgres','SHOW hba_file;').strip();(self.private/'joined-hba.conf').write_text('local all all trust\n'+''.join('hostssl all '+role+' 0.0.0.0/0 cert\n' for role in ('admit_authorizer_a','admit_intake_a','admit_guard_a',EXECUTOR))+'host all all 0.0.0.0/0 reject\n')
  self.stand.run(['docker','cp',str(self.private/'joined-hba.conf'),self.stand.name+':'+hba]);self.stand.script('postgres','SELECT pg_reload_conf();')
  self.client=self.temporary/'executor';self.client.mkdir(mode=0o700)
  for src,dest in [('ca.pem','ca.pem'),('db-client.pem','db.pem'),('db-client.key','db.key'),('mutate.pem','kube.pem'),('mutate.key','kube.key')]:shutil.copyfile(self.private/src,self.client/dest)

 def input(self):
  value,statement=super().input();e=value['Context']['Expected'];i=value['Context']['Intent'];i['name']='test-app';e['deploymentName']='test-app'
  body=common.encoded(dict(apiVersion='apps/v1',kind='Deployment',metadata=dict(name='test-app',namespace='test-ns',annotations={'example.invalid/owner':m.ad.OWNER}),spec=dict(replicas=1,selector=dict(matchLabels={'app':'sample'}),template=dict(metadata=dict(labels={'app':'sample'}),spec=dict(containers=[dict(name='app',image='registry.example.test/app@'+admission.ARTIFACT)])))))
  i['payload_digest']=e['specDigest']=common.digest(body);value['Template']=base64.b64encode(body).decode();e['canonicalizationVersion']=self.policy['canonicalizationVersion']
  statement['predicate'].update(deploymentName='test-app',specDigest=e['specDigest'],canonicalizationVersion=e['canonicalizationVersion']);value['Material']=self.sign(statement)
  return value

 def prepared(self,inputs,observation_ttl=600000):
  """Use actual planner/session/observer APIs, with bounded expiry for its oracle."""
  c=self.case;f=m.Flow.__new__(m.Flow);f.c,f.legacy,f.kind,f.suffix=c,False,'create','a';f.grants={}
  f.sessions={p:c.connect('admit_'+p+'_a') for p in m.ad.PURPOSES}
  f.intake,f.planner,f.worker,f.observer,f.guard=(f.sessions[p] for p in m.ad.PURPOSES);f.coordinator=c.connect('admit_coordinator_a')
  f.doc=copy.deepcopy(inputs['Context']['Intent']);f.body=base64.b64decode(inputs['Template']);f.doc['template_hex']=f.body.hex();f.iid=f.doc['intent_id']
  f.sid,f.osid,f.pid,f.aid,f.oid,f.gid=[str(uuid.uuid4()) for _ in range(6)]
  f.op=f.planner.value(sql('prepare_admitted_plan',f.iid,f.doc['revision'],f.pid));f.issue(f.sid);f.issue(f.osid,'observer');f.append();f.digest=f.planner.value(sql('seal_admitted_plan',f.pid,1));f.create_effect();f.propose()
  f.observer.value(sql('observe_admitted_item',f.pid,0,f.osid,f.oid,'missing','trusted',observation_ttl));inputs['Guard']=dict(AttemptID=f.aid,ObservationID=f.oid,DecisionID=f.gid,Reason='policy:allow',TTLMillis=60000)
  return f

 def flow(self,name,limits=(3,3),reserve=True,forged=False,observation_ttl=600000,*,database=None):
  if self.all_cases:self.all_cases[-1].dispose()
  self.case=m.base.Case(self.stand,'release_template',name,database=database);self.all_cases.append(self.case)
  inputs=self.input()
  if forged:
   frame=json.loads(base64.b64decode(inputs['Material']['Envelope']));signature=bytearray(base64.b64decode(frame['signatures'][0]['sig']));signature[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(signature).decode();inputs['Material']['Envelope']=base64.b64encode(common.encoded(frame)).decode()
   self.raw_record(inputs);self.raw_admit(inputs)
  else:self.process('authorizer','authorize',inputs);self.process('intake','admit',inputs)
  f=self.prepared(inputs,observation_ttl)
  if forged:
   f.guard.value('SELECT pipeline_api.record_released_guard('+','.join([q(f.aid),q(f.oid),q(f.gid),q('fixture-forged-valid'),'60000',q(json.dumps(self.policy))+'::jsonb'])+');')
  else:self.process('guard','guard',inputs)
  f.episode,f.command=[str(uuid.uuid4()) for _ in range(2)]
  f.coordinator.value(sql('pin_dispatch_session',f.sid,self.credential));f.coordinator.value(sql('fund_dispatch_budget',f.episode,f.iid,f.doc['revision'],f.sid,*limits,600000))
  if reserve:self.reserve(f)
  return f,inputs

 def reserve(self,f):
  text=f.worker.value(sql('reserve_admitted_dispatch',f.aid,LANE,f.command,f.episode,0));f.command_body=json.loads(text)
  return text

 def configuration(self,f,inputs,commit=True):
  command=copy.deepcopy(f.command_body);command['Context']=copy.deepcopy(inputs['Context'])
  expected=dict(Marker=dict(Gate=dict(Store=command['Key']['Store'],Cluster=CLUSTER),MarkerID=''),InvocationID='fresh-invocation',Command=command)
  artifact=dict(_type=common.STATEMENT_TYPE,subject=[dict(digest=dict(sha256='a'*64))],predicateType='https://example.invalid/artifact-permission/v1',predicate=dict(controlDomainID='domain-a',issuer='artifact-issuer',authorityKeyID='artifact-key',policyVersion='artifact-policy/v1',trustEpoch=1,notAfter=common.stamp(self.now+dt.timedelta(minutes=9)),action='deploy'))
  signed=pep.Suite.sign(self,artifact,'artifact');authority=copy.deepcopy(self.policy['authority']);authority.update(keyID='artifact-key',principal='artifact-issuer',purpose='artifact',publicKeyDigest=common.digest(self.artifact_public))
  trust=dict(Policy=dict(Release=self.policy['authority'],Artifact=dict(Authority=authority,Envelope=signed['Envelope'],PayloadDigest=signed['PayloadDigest'],PredicateType=artifact['predicateType'],PolicyVersion='artifact-policy/v1'),Session=copy.deepcopy(command['Session']),ProfileRef='P0',QualificationRef='operator-lab-P0'),ReleasePublicKey=base64.b64encode(self.public).decode(),ArtifactPublicKey=base64.b64encode(self.artifact_public).decode())
  options=lambda cert,key,pin,name:dict(CAFile='/client/ca.pem',CertificateFile='/client/'+cert,KeyFile='/client/'+key,ServerName=name,LeafSPKIDigest=pin)
  cfg=dict(Expected=expected,Template=inputs['Template'],PolicyFile='/client/policy.json',Endpoint=self.endpoint,KubernetesTLS=options('kube.pem','kube.key',self.api_pin,'api.fixture.test'),Database=dict(Address=self.address,Port=self.port,Name=f.c.database,User=EXECUTOR,TLS=options('db.pem','db.key',self.db_pin,'db.fixture.test')))
  if commit:cfg['CommitMarkerVersion']=1
  else:
   receipt=json.loads(f.c.connect(EXECUTOR).value(marker_sql(f)));cfg['Expected']['Marker']['MarkerID']=receipt['marker_id']
  return cfg,trust

 def invoke(self,cfg,trust):
  (self.client/'config.json').write_bytes(common.encoded(cfg));(self.client/'policy.json').write_bytes(common.encoded(trust))
  public=dict(Expected=cfg['Expected'],Template=cfg['Template'],Trust=trust,CommitMarkerVersion=cfg.get('CommitMarkerVersion'))
  (self.out/'public'/f'pep-{len(self.processes):03d}.json').write_bytes(common.encoded(public,True))
  cmd=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={self.client},dst=/client,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/pep','/client/config.json']
  result=self.run.command(cmd,timeout=40);self.processes.append(dict(stage='pep',**result));return result,json.loads(result['stdout']) if result['stdout'] else None

 def state(self,f):
  query=f"""SELECT jsonb_build_object('attempt',(SELECT state FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}'),
   'dispatch',(SELECT dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}'),'operation',(SELECT state FROM pipeline_core.operations WHERE operation_id='{f.op}'),
   'accounts',(SELECT jsonb_agg(jsonb_build_object('kind',budget_kind,'reserved',reserved_value,'consumed',consumed_value,'limit',limit_value) ORDER BY budget_kind) FROM pipeline_core.budget_accounts WHERE episode_id='{f.episode}'),
   'reservations',(SELECT jsonb_agg(state ORDER BY budget_reservation_id) FROM pipeline_core.budget_reservations WHERE attempt_id='{f.aid}'),
   'uses',(SELECT jsonb_agg(u.state ORDER BY u.ledger_version) FROM aprime_gate.use_events u JOIN aprime_gate.markers m USING(store_uuid,cluster_id,marker_id) WHERE m.attempt_id='{f.aid}'),
   'holds',(SELECT count(*) FROM aprime_gate.holds WHERE attempt_id='{f.aid}'));"""
  result=json.loads(f.c.admin.value(query));self.state_reads.append(dict(query=query,value=result));return result

 def snapshot_reads(self):
  """Count actual client queries from this owned LOGIN's PostgreSQL statement log."""
  record=self.run.command(['docker','logs',self.stand.name]);assert record['exitCode']==0
  return (record['stdout']+record['stderr']).count('SELECT aprime_gate_api.read_executor_dispatch(')

 def cases(self,selected='all'):
  f,inputs=self.flow('one-real-create');cfg,trust=self.configuration(f,inputs);before=len(self.hits);run,result=self.invoke(cfg,trust)
  assert run['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==201 and len(self.hits)==before+1,run
  assert self.hits[-1]==dict(uri='/apis/apps/v1/namespaces/test-ns/deployments?fieldManager=a-prime-executor',bodyDigest=common.digest(base64.b64decode(inputs['Template'])))
  state=self.state(f);assert state['attempt']=='executing' and state['dispatch']=='may_have_been_sent' and state['operation']=='indeterminate' and state['uses']==['unused','use_authorized'] and state['holds']==1 and state['reservations']==['consumed','consumed'],state
  assert all(a['reserved']==0 and a['consumed']==1 for a in state['accounts'])
  for invocation in ('fresh-invocation','another-invocation'):
   cfg['Expected']['InvocationID']=invocation;run,result=self.invoke(cfg,trust);assert run['exitCode']==1 and len(self.hits)==before+1 and self.state(f)==state,run
  self.mark('real-admission-Guard-reserve-marker-consume-exact-POST-no-replay')
  for fault in ('attempt','budget','observation','release-pin','epoch','closed'):
   if selected not in ('all',fault):continue
   f,inputs=self.flow('stale-'+fault,observation_ttl=10000 if fault=='observation' else 600000);cfg,trust=self.configuration(f,inputs,commit=False);before=len(self.hits)
   if fault=='attempt':f.worker.value(sql('step_admitted_attempt',f.aid,2,'indeterminate'))
   elif fault=='budget':f.c.admin.ok(f"UPDATE pipeline_core.budget_accounts SET state='frozen' WHERE episode_id='{f.episode}';")
   elif fault=='observation':
    deadline=time.monotonic()+15
    while f.c.admin.value(f"SELECT clock_timestamp()>=stale_after FROM pipeline_audit.observations WHERE observation_id='{f.oid}';")!='t':
     assert time.monotonic()<deadline,'observation did not expire on primary clock';time.sleep(.05)
   elif fault=='release-pin':f.c.admin.ok(f"UPDATE pipeline_admission.release_roots SET bundle_digest='sha256:{'e'*64}' WHERE scope_id='{m.ad.SCOPE_A}';")
   elif fault=='epoch':
    current=int(f.c.admin.value('SELECT current_epoch FROM pipeline_core.executor_fence;'));f.c.connect('admit_platform').value(sql('manage_admission_epoch',str(uuid.uuid4()),current,'advance','new-holder',600000))
   else:f.coordinator.value(f"SELECT aprime_gate_api.close_for_change('{admission.STORE}',1,1,'{CLUSTER}',1,1,'close','P0','P1');")
   run,result=self.invoke(cfg,trust)
   assert run['exitCode']==1 and result and not result['UseCommitted'] and len(self.hits)==before,'actual-'+fault+'-bypassed-PEP: '+str(run)
   state=self.state(f);assert state['uses']==['unused'] and state['holds']==1 and state['reservations']==['consumed','consumed'],state
   self.mark('actual-'+fault+'-rechecked-before-consume')
  if selected!='all':return
  f,inputs=self.flow('post-TLS-real-revocation');cfg,trust=self.configuration(f,inputs);before=len(self.hits)
  accepts_before=len(self.tls_accepts)
  def revoke():
   self.tls_probe['readsAtSNI']=self.snapshot_reads();f.c.admin.ok(f"UPDATE pipeline_admission.release_roots SET bundle_digest='sha256:{'e'*64}' WHERE scope_id='{m.ad.SCOPE_A}';")
  self.handshake_hook=revoke
  try:run,result=self.invoke(cfg,trust)
  finally:self.handshake_hook=None
  assert run['exitCode']==1 and result and result['UseCommitted'] and len(self.hits)==before,run
  deadline=time.monotonic()+3
  while self.snapshot_reads()<=self.tls_probe['readsAtSNI']:
   assert time.monotonic()<deadline,'post-TLS real primary recheck was never reached';time.sleep(.05)
  assert len(self.tls_accepts)==accepts_before+1,'TLS did not complete before primary recheck'
  self.tls_probe.update(readsAfter=self.snapshot_reads(),completedTLS=self.tls_accepts[-1],httpRequests=0)
  assert self.state(f)['uses']==['unused','use_authorized'];self.mark('actual-release-pin-change-after-TLS-keeps-use-without-HTTP')
  f,inputs=self.flow('forged-DB-valid',forged=True);cfg,trust=self.configuration(f,inputs);before=len(self.hits);run,result=self.invoke(cfg,trust)
  assert run['exitCode']==1 and result and not result['UseCommitted'] and len(self.hits)==before,run
  state=self.state(f);assert state['uses']==['unused'] and state['operation']=='indeterminate' and state['reservations']==['consumed','consumed'],state
  self.mark('forged-Controller-DB-valid-cannot-replace-PEP-release-signature')
  f,inputs=self.flow('exhausted',limits=(0,1),reserve=False)
  f.worker.expect(sql('reserve_admitted_dispatch',f.aid,LANE,f.command,f.episode,0),'23514','dispatch budget ledger or availability mismatch','exhausted budget reserved')
  state=self.state(f);assert state['attempt']=='proposed' and state['uses'] is None and state['reservations'] is None and state['holds']==0 and all(a['reserved']==a['consumed']==0 for a in state['accounts']),state
  self.mark('exhaustion-leaves-no-reservation-preparation-or-marker')
  f,inputs=self.flow('atomic-marker-failure');cfg,trust=self.configuration(f,inputs);before=len(self.hits)
  f.c.admin.ok("CREATE FUNCTION public.join_fault() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'joined fault after marker'; END $$; CREATE TRIGGER join_fault BEFORE INSERT ON pipeline_admission.dispatch_markers FOR EACH ROW EXECUTE FUNCTION public.join_fault();")
  run,result=self.invoke(cfg,trust);assert run['exitCode']==1 and result is None and len(self.hits)==before,run
  state=self.state(f);assert state['attempt']=='reserved' and state['dispatch']=='not_committed' and state['uses'] is None and state['holds']==0 and state['reservations']==['reserved','reserved'] and all(a['reserved']==1 and a['consumed']==0 for a in state['accounts']),state
  f.c.admin.ok('DROP TRIGGER join_fault ON pipeline_admission.dispatch_markers;');run,result=self.invoke(cfg,trust);assert run['exitCode']==0 and result['UseCommitted'] and len(self.hits)==before+1,run
  self.mark('marker-budget-Attempt-gate-hold-roll-back-together')
  for stage in ('marker','consume'):
   f,inputs=self.flow('lost-'+stage+'-COMMIT');cfg,trust=self.configuration(f,inputs,commit=stage=='marker');before=len(self.hits);proxy=CommitLoss(self);cfg['Database']['Address']='127.0.0.1';cfg['Database']['Port']=proxy.port
   try:run,result=self.invoke(cfg,trust)
   finally:proxy.close()
   assert proxy.committed.is_set() and not proxy.error,(proxy.error,run)
   assert run['exitCode']==1 and len(self.hits)==before and (result is None if stage=='marker' else not result['UseCommitted']),run
   state=self.state(f);assert state['attempt']=='executing' and state['operation']=='indeterminate' and state['reservations']==['consumed','consumed'] and state['holds']==1,state
   assert state['uses']==(['unused'] if stage=='marker' else ['unused','use_authorized']),state
   if stage=='consume':
    cfg['Database'].update(Address=self.address,Port=self.port);run,_=self.invoke(cfg,trust);assert run['exitCode']==1 and len(self.hits)==before,run
   self.mark('real-lost-'+stage+'-COMMIT-stops-HTTP-and-retains-charges')
  self.acls()
  self.races()
  f,inputs=self.flow('foreign-marker-pin');cfg,trust=self.configuration(f,inputs);cfg['Expected']['Marker']['Gate']['Store']['UUID']=str(uuid.uuid4());before=len(self.hits)
  run,result=self.invoke(cfg,trust);assert run['exitCode']==1 and result is None and len(self.hits)==before,run
  state=self.state(f);assert state['attempt']=='reserved' and state['holds']==0 and state['uses'] is None and state['reservations']==['reserved','reserved'],state
  self.mark('external-marker-store-pin-rejected-before-spend')

 def acls(self):
  f,inputs=self.flow('authority-ACL');e=f.c.connect(EXECUTOR)
  e.expect(sql('reserve_admitted_dispatch',f.aid,LANE,f.command,f.episode,0),'42501','permission denied','executor prepared itself')
  e.expect(sql('fund_dispatch_budget',str(uuid.uuid4()),f.iid,1,f.sid,99,99,600000),'42501','permission denied','executor funded itself')
  f.worker.expect(marker_sql(f),'42501','permission denied','producer issued marker')
  for table in ('dispatch_lanes','dispatch_session_pins','dispatch_budgets','dispatch_preparations','dispatch_markers'):
   assert f.c.admin.value(f"SELECT has_table_privilege('{EXECUTOR}','pipeline_admission.{table}','INSERT,UPDATE,DELETE,TRUNCATE');")=='f'
  assert f.c.admin.value(f"SELECT has_function_privilege('{EXECUTOR}','aprime_gate_api.commit_marker(uuid,integer,integer,uuid,text,text,text,text,text,bigint,bigint,bigint,bigint,bigint,text,text,text)','EXECUTE');")=='f'
  assert f.c.admin.value(f"SELECT has_function_privilege('{EXECUTOR}','pipeline_admission.validate_dispatch_link(uuid,uuid,uuid)','EXECUTE');")=='f'
  assert f.c.admin.value(f"SELECT has_function_privilege('{EXECUTOR}','pipeline_api.record_released_guard(uuid,uuid,uuid,text,integer,jsonb)','EXECUTE');")=='f'
  self.mark('executor-producer-coordinator-and-private-ACLs-separated')

 def races(self):
  """Observe both marker/close lock orders, commit and rollback on the real DB."""
  for first in ('marker','close'):
   for commit in (True,False):
    f,_=self.flow('race-'+first+'-'+str(commit));executor=f.c.connect(EXECUTOR);coordinator=f.coordinator
    marker=marker_sql(f);close=f"SELECT aprime_gate_api.close_for_change('{admission.STORE}',1,1,'{CLUSTER}',1,1,'close','P0','P1');"
    holder,waiter=(executor,coordinator) if first=='marker' else (coordinator,executor)
    hp,wp=holder.value('SELECT pg_backend_pid();'),waiter.value('SELECT pg_backend_pid();');holder.ok('BEGIN;');worker=None
    try:
     holder.value(marker if first=='marker' else close)
     worker,result=m.outcome.finalize.start_call(waiter,close if first=='marker' else marker)
     m.outcome.finalize.barrier(f.c,worker,result,hp,wp,'joined marker/close crossed uncommitted '+first)
     holder.ok('COMMIT;' if commit else 'ROLLBACK;');state,returned=m.outcome.finalize.completed(worker,result)
     assert state==('23514' if first=='close' and commit else '00000'),result
     if state!='00000':assert 'dispatch marker binding or version mismatch' in result.get('error',''),result
     snapshot=self.state(f);sent=first=='marker' and commit or first=='close' and not commit
     assert snapshot['attempt']==('executing' if sent else 'reserved') and snapshot['holds']==(1 if sent else 0),snapshot
     assert snapshot['reservations']==(['consumed','consumed'] if sent else ['reserved','reserved']),snapshot
     self.mark('marker-close-'+first+'-'+('commit' if commit else 'rollback')+'-serialized')
    finally:
     holder.ok('ROLLBACK;')
     if worker:worker.join(timeout=5)

 def close(self):
  if self.server:self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)
  for case in self.all_cases:case.dispose()
  return super().close()


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path);parser.add_argument('--process-image',default='golang:latest');parser.add_argument('--postgres-image',default='postgres:latest');parser.add_argument('--subnet',default='172.30.223.0/24');parser.add_argument('--case',default='all',choices=('all','attempt','budget'));parser.add_argument('--mutant',choices=('link','budget'));args=parser.parse_args()
 out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-executor-join-') as temp:
   suite=Suite(out,args.process_image,args.postgres_image,Path(temp),args.subnet)
   source=MIGRATION.read_text()
   if args.mutant:
    anchor,replacement={ 'link':('PERFORM pipeline_admission.validate_dispatch_link(p_store,p_cluster,p_marker);','NULL;'),
                         'budget':("PERFORM pipeline_admission.check_dispatch_budget(prep.episode_id,prep.attempt_id,'consumed');",'NULL;')}[args.mutant]
    assert source.count(anchor)==1;source=source.replace(anchor,replacement,1);(out/'mutant.sql.snapshot').write_text(source)
   try:suite.setup(source);suite.cases(args.case);report.update(passed=True,versions=suite.versions,binaryDigest=common.digest((suite.binary/'pep').read_bytes()))
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,processes=suite.processes,commands=suite.run.commands,sqlCommands=suite.stand.commands,requests=suite.hits,stateReads=suite.state_reads,sourceDigests=suite.source_digests,tlsProbe=suite.tls_probe,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' joined cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
