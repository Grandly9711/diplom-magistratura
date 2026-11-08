#!/usr/bin/env python3
"""Actual owned kind Create through joined admission/Guard/Executor PEP.

No external endpoint or ambient kubeconfig. The real object and server audit are
observed with separate read-only credentials; neither is signed Witness evidence
or a terminal verdict. Enrollment, current policy and SQL clock remain lab inputs.
"""
import argparse
import base64
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
joined=module('kind_joined',ROOT/'conformance/executorjoin/check.py')
kube=module('kind_create_stand',Path(__file__).with_name('stand.py'))
common,m,sql=joined.common,joined.m,joined.sql


class Suite(joined.Suite):
 """Replace only the owned fake endpoint with the actual enrolled kind API.

 Real SQL producers, separate Go auth/intake/Guard/PEP, signed bytes, budgets
 and one-use semantics are reused without changing either kernel or runtime.
 """
 def __init__(self,*args,kind,kubectl,kind_subnet):
  super().__init__(*args);self.kind_args=(kind,kubectl,kind_subnet);self.kubernetes=None;self.observations=[];self.runtime_events=[]
  inputs=list((ROOT/'conformance/operationstore/postgresql').glob('*.py'))+[ROOT/'conformance/observation/kind_stand.py',Path(__file__),Path(__file__).with_name('stand.py')]
  self.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in inputs})

 def setup(self):
  super().setup()
  self.server.shutdown();self.server.server_close();self.thread.join(timeout=3);self.server=None
  self.key('observe')
  path=self.temporary/'kind-runtime'/'kind';self.kubernetes=kube.Stand(path,*self.kind_args,self.out);self.kubernetes.up(self.private)
  self.endpoint,self.api_pin,self.credential=self.kubernetes.endpoint,self.kubernetes.pin,self.kubernetes.credential
  self.policy['clusterIdentity']=self.kubernetes.identity
  self.stand.script('release_template',f"""
ALTER TABLE pipeline_core.cluster_identities DISABLE TRIGGER admission_provenance_immutable;
UPDATE pipeline_core.cluster_identities SET identity_scheme='aprime/executor-kind-registration/v1',identity_digest='{self.kubernetes.identity}',
 endpoint_digest='{common.digest(self.endpoint.encode())}',ca_or_spki_digest='{self.api_pin}',kube_system_uid='{self.kubernetes.registration['kubeSystemUID']}' WHERE cluster_identity_id='{joined.CLUSTER}';
ALTER TABLE pipeline_core.cluster_identities ENABLE TRIGGER admission_provenance_immutable;
""")
  for src,dest in [('mutate.pem','kube.pem'),('kube-ca.pem','kube-ca.pem')]:shutil.copyfile(self.private/src,self.client/dest)
  self.mark('real-kind-CSR-distinct-roles-scope-policy-and-RBAC')

 def input(self):
  inputs=super().input();body=common.encoded(kube.body());expected=inputs['Context']['Expected'];intent=inputs['Context']['Intent']
  expected['clusterIdentity']=self.kubernetes.identity;intent['payload_digest']=expected['specDigest']=common.digest(body);inputs['Template']=base64.b64encode(body).decode()
  statement=json.loads(base64.b64decode(inputs['Material']['Payload']));statement['predicate'].update(clusterIdentity=expected['clusterIdentity'],specDigest=expected['specDigest']);inputs['Material']=self.sign(statement)
  return inputs

 def prepared(self,inputs,observation_ttl=600000):
  # This is a real authenticated absent pre-read performed by the test producer.
  # Its SQL observation is a derived assertion, not an ObservationWitness proof.
  code,value=self.kubernetes.request('observe','GET',kube.TARGET);assert code==404,('preflight must observe absence',code)
  self.observations.append(dict(stage='preflight',http=code,requestID=inputs['Context']['Intent']['request_key']))
  return super().prepared(inputs,observation_ttl)

 def configuration(self,f,inputs,commit=True):
  cfg,trust=super().configuration(f,inputs,commit)
  cfg['KubernetesTLS'].update(CAFile='/client/kube-ca.pem',ServerName=self.kubernetes.server_name,LeafSPKIDigest=f.command_body['Session']['LeafSPKIDigest'])
  return cfg,trust

 def count(self):return len(self.kubernetes.runtime_creates())

 def event(self,index,code):
  deadline=time.monotonic()+5
  while True:
   events=self.kubernetes.runtime_creates()
   if len(events)>index:break
   assert time.monotonic()<deadline,'actual PEP request missing from Kubernetes audit';time.sleep(.05)
  assert len(events)==index+1 and events[-1]['verb']=='create' and events[-1]['requestURI']==kube.COLLECTION+'?fieldManager=a-prime-executor' and events[-1]['responseStatus']['code']==code,events[-1]
  assert 'system:masters' not in events[-1]['user'].get('groups',[])
  self.runtime_events.append(events[-1]);return events[-1]

 def observed(self):
  code,obj=self.kubernetes.request('observe','GET',kube.TARGET);assert code==200,(code,obj)
  self.observations.append(dict(stage='post-read',http=code,object=obj));return obj

 def charged(self,f):
  state=self.state(f);assert state['attempt']=='executing' and state['operation']=='indeterminate' and state['dispatch']=='may_have_been_sent' and state['uses']==['unused','use_authorized'] and state['holds']==1 and state['reservations']==['consumed','consumed'] and all(a['consumed']==1 and a['reserved']==0 for a in state['accounts']),state
  return state

 def cases(self):
  self.kubernetes.absent();f,inputs=self.flow('actual-create');cfg,trust=self.configuration(f,inputs);before=self.count();run,result=self.invoke(cfg,trust)
  assert run['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==201,run
  event=self.event(before,201);obj=self.observed();assert obj['metadata']['uid'] and obj['metadata']['annotations']['example.invalid/owner']==kube.OWNER and obj['spec']['replicas']==0 and obj['spec']['template']['spec']['containers'][0]['image']==kube.IMAGE,obj
  request=event['requestObject'];assert request['metadata']['name']=='test-app' and request['metadata']['namespace']=='test-ns' and request['spec']['replicas']==0 and request['spec']['template']['spec']['containers'][0]['image']==kube.IMAGE,request
  assert event['responseObject']['metadata']['uid']==obj['metadata']['uid']
  assert any(e['manager']=='a-prime-executor' and e['operation']=='Update' for e in obj['metadata']['managedFields'])
  state=self.charged(f);self.mark('actual-Deployment-created-once-by-PEP-with-independent-exact-GET')
  for invocation in ('fresh-invocation','new-invocation'):
   cfg['Expected']['InvocationID']=invocation;run,result=self.invoke(cfg,trust);assert run['exitCode']==1 and self.count()==before+1 and self.state(f)==state,run
  assert self.observed()['metadata']['uid']==obj['metadata']['uid'];self.mark('marker-and-consume-replay-no-second-Kubernetes-request-or-debit')
  self.kubernetes.absent();f,inputs=self.flow('actual-AlreadyExists-race');cfg,trust=self.configuration(f,inputs)
  foreign=copy.deepcopy(kube.body());foreign['metadata']['annotations']['example.invalid/owner']='foreign';foreign['spec']['template']['spec']['containers'][0]['image']='registry.example.test/foreign@sha256:'+'b'*64
  self.kubernetes.kube('create','-f','-',data=json.dumps(foreign));old=self.observed();before=self.count();run,result=self.invoke(cfg,trust)
  assert run['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==409,run
  self.event(before,409);current=self.observed();assert current['metadata']['uid']==old['metadata']['uid'] and current['metadata']['annotations']['example.invalid/owner']=='foreign' and current['spec']['template']['spec']['containers'][0]['image']==foreign['spec']['template']['spec']['containers'][0]['image'],current
  self.charged(f);run,_=self.invoke(cfg,trust);assert run['exitCode']==1 and self.count()==before+1,run
  self.mark('real-AlreadyExists-preserves-foreign-UID-owner-image-no-SSA-fallback')
  self.kubernetes.absent();f,inputs=self.flow('actual-RBAC-revocation');cfg,trust=self.configuration(f,inputs);self.kubernetes.kube('-n','test-ns','delete','rolebinding','mutate')
  deadline=time.monotonic()+10
  while True:
   code,status=self.kubernetes.request('mutate','POST',kube.COLLECTION+'?dryRun=All',kube.body())
   if code==403 and 'cannot create' in status.get('message',''):break
   assert code==201 and time.monotonic()<deadline,(code,status);time.sleep(.1)
  before=self.count();run,result=self.invoke(cfg,trust);assert run['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==403,run
  self.event(before,403);self.charged(f);assert self.kubernetes.request('observe','GET',kube.TARGET)[0]==404
  run,_=self.invoke(cfg,trust);assert run['exitCode']==1 and self.count()==before+1,run
  self.kubernetes.kube('apply','-f','-',data=json.dumps(self.kubernetes.role_binding('mutate',kube.MUTATE)))
  self.mark('real-RBAC-403-retains-uncertainty-charges-no-retry')
  self.kubernetes.absent();f,inputs=self.flow('actual-forged-valid',forged=True);cfg,trust=self.configuration(f,inputs);before=self.count();run,result=self.invoke(cfg,trust)
  assert run['exitCode']==1 and result and not result['UseCommitted'] and self.count()==before and self.state(f)['uses']==['unused'] and self.kubernetes.request('observe','GET',kube.TARGET)[0]==404,run
  self.mark('forged-Controller-DB-valid-cannot-reach-real-Kubernetes')
  self.kubernetes.absent();f,inputs=self.flow('actual-foreign-command');cfg,trust=self.configuration(f,inputs);cfg['Expected']['Command']['CommandRef']='foreign';before=self.count();run,result=self.invoke(cfg,trust)
  assert run['exitCode']==1 and result and not result['UseCommitted'] and self.count()==before and self.state(f)['uses']==['unused'],run
  self.mark('foreign-retained-command-refuses-before-real-HTTP')
  self.kubernetes.absent();f,inputs=self.flow('actual-pin-mismatch',reserve=False)
  f.c.admin.ok(f"ALTER TABLE pipeline_core.cluster_identities DISABLE TRIGGER admission_provenance_immutable; UPDATE pipeline_core.cluster_identities SET ca_or_spki_digest='sha256:{'f'*64}' WHERE cluster_identity_id='{joined.CLUSTER}'; ALTER TABLE pipeline_core.cluster_identities ENABLE TRIGGER admission_provenance_immutable;")
  self.reserve(f);cfg,trust=self.configuration(f,inputs);before=self.count();run,result=self.invoke(cfg,trust)
  assert run['exitCode']==1 and result and result['UseCommitted'] and self.count()==before and self.kubernetes.request('observe','GET',kube.TARGET)[0]==404,run
  self.charged(f);self.mark('bad-operator-leaf-pin-refuses-real-TLS-before-HTTP')
  self.kubernetes.audit()
  assert len(self.kubernetes.runtime_creates())==3 and [e['responseStatus']['code'] for e in self.runtime_events]==[201,409,403]
  assert not json.loads(self.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'],'zero-replica profile unexpectedly ran Pods'
  self.mark('server-audit-exactly-three-runtime-Creates-no-update-or-Pods')

 def close(self):
  clean=True
  try:
   if self.kubernetes:self.kubernetes.close();clean=self.kubernetes.report.get('cleaned',False)
  finally:clean=super().close() and clean
  return clean


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);parser.add_argument('--kind-subnet',default='172.30.226.0/24');parser.add_argument('--postgres-subnet',default='172.30.223.0/24');args=parser.parse_args()
 out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-executor-kind-') as temp:
   suite=Suite(out,'golang:latest','postgres:latest',Path(temp),args.postgres_subnet,kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet=args.kind_subnet)
   try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigest=common.digest((suite.binary/'pep').read_bytes()))
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,processes=suite.processes,commands=suite.run.commands,sqlCommands=suite.stand.commands,stateReads=suite.state_reads,sourceDigests=suite.source_digests,observations=suite.observations,runtimeAudit=suite.runtime_events,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' kind Create cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
