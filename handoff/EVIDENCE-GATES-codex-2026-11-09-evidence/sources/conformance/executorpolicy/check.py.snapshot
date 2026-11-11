#!/usr/bin/env python3
"""Owned PG + signed policy source + sealed TLS, optionally real kind.

The separate policy authority signs outside runtime mounts. A pre-provisioned
rollback directory is the only writable runtime mount. Missing/legacy/foreign
inputs never select an unsigned policy fallback or reset the floor.
"""
import argparse
import base64
import copy
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
joined=module('policy_joined',ROOT/'conformance/executorjoin/check.py')
kind=module('policy_kind',ROOT/'conformance/executorkind/check.py')
common=joined.common


class Signed:
 """Trusted fixture publisher; it freezes a capsule before request tampering.

 This is an offline authority fixture, not an automatic production publisher or
 credential enrollment service. The actual runtime source is production code.
 """
 def setup(self):
  super().setup();self.snapshots={};self.policy_heads=[];self.state_dir=self.temporary/'policy-state';self.state_dir.mkdir(mode=0o700)
  self.key('policy-root');self.openssl(['pkey','-in','/sign/policy-root.key','-pubout','-outform','DER','-out','/sign/policy-root.der']);self.policy_root=(self.private/'policy-root.der').read_bytes()[12:];assert len(self.policy_root)==32
  cache=self.temporary/'policy-cache';cache.mkdir()
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(cache,'/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/executor','./cmd/aprime-executor'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  self.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in list((ROOT/'cmd/aprime-executor').glob('*.go'))+list(Path(__file__).parent.glob('*.py'))})

 def sign_policy(self,doc,key='policy-root'):
  payload=common.encoded(doc,True);kind=b'application/vnd.aprime.executor-policy.v1+json';pae=b'DSSEv1 '+str(len(kind)).encode()+b' '+kind+b' '+str(len(payload)).encode()+b' '+payload
  (self.private/'policy.pae').write_bytes(pae);self.openssl(['pkeyutl','-sign','-rawin','-inkey','/sign/'+key+'.key','-in','/sign/policy.pae','-out','/sign/policy.sig'])
  envelope=common.encoded(dict(payloadType=kind.decode(),payload=base64.b64encode(payload).decode(),signatures=[dict(keyid='not-authority',sig=base64.b64encode((self.private/'policy.sig').read_bytes()).decode())]))
  return envelope,common.digest(payload)

 def configuration(self,f,inputs,commit=True):
  cfg,trust=super().configuration(f,inputs,commit);now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0);stamp=common.stamp
  ca_file=self.client/('kube-ca.pem' if hasattr(self,'kubernetes') else 'ca.pem')
  doc=dict(Version='aprime-executor-policy/v1',PolicyID='policy:'+f.aid,ControlDomainID=self.policy['authority']['controlDomainID'],AuthorityKeyID='policy-root',Revision=1,IssuedAt=stamp(now-dt.timedelta(seconds=1)),ExpiresAt=stamp(now+dt.timedelta(seconds=90)),Active=True,Command=copy.deepcopy(cfg['Expected']['Command']),BodyDigest=common.digest(base64.b64decode(cfg['Template'])),CADigest=common.digest(ca_file.read_bytes()),ServerName=cfg['KubernetesTLS']['ServerName'],Policy=dict(Value=trust['Policy'],ReleasePublicKey=trust['ReleasePublicKey'],ArtifactPublicKey=trust['ArtifactPublicKey']))
  blob,digest=self.sign_policy(doc)
  checkpoint=self.state_dir/f.aid;checkpoint.mkdir(mode=0o700);(checkpoint/'lock').write_bytes(b'');(checkpoint/'lock').chmod(0o600);(checkpoint/'head.json').write_bytes(common.encoded(dict(PolicyID=doc['PolicyID'],Revision=1,Digest=digest)));(checkpoint/'head.json').chmod(0o600)
  bootstrap=dict(Version='aprime-executor/v1',PolicyFile='/client/capsule.json',CheckpointDirectory='/state/'+f.aid,Anchor=dict(PolicyID=doc['PolicyID'],ControlDomainID=doc['ControlDomainID'],KeyID='policy-root',PublicKey=base64.b64encode(self.policy_root).decode(),NotBefore=self.policy['authority']['notBefore'],NotAfter=self.policy['authority']['notAfter']),Session=copy.deepcopy(cfg['Expected']['Command']['Session']),Kubernetes=dict(Endpoint=cfg['Endpoint'],TLS=copy.deepcopy(cfg['KubernetesTLS'])),Database=copy.deepcopy(cfg['Database']))
  self.snapshots[f.aid]=dict(doc=doc,blob=blob,bootstrap=bootstrap,checkpoint=checkpoint)
  return cfg,trust

 def publish(self,aid,doc):
  blob,_=self.sign_policy(doc);self.snapshots[aid].update(doc=copy.deepcopy(doc),blob=blob)
  temp=self.client/'capsule.next';temp.write_bytes(blob);temp.replace(self.client/'capsule.json')

 def invoke(self,cfg,trust):
  aid=cfg['Expected']['Command']['AttemptID'];snapshot=self.snapshots[aid]
  request=dict(Expected=cfg['Expected'],Template=cfg['Template'],MarkerVersion=cfg.get('CommitMarkerVersion',0))
  (self.client/'bootstrap.json').write_bytes(common.encoded(snapshot['bootstrap']));(self.client/'request.json').write_bytes(common.encoded(request));(self.client/'capsule.json').write_bytes(snapshot['blob'])
  public=dict(Bootstrap=snapshot['bootstrap'],Request=request,Capsule=base64.b64encode(snapshot['blob']).decode(),CheckpointBefore=json.loads((snapshot['checkpoint']/'head.json').read_text()))
  (self.out/'public'/f'signed-{len(self.processes):03d}.json').write_bytes(common.encoded(public,True))
  cmd=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={self.client},dst=/client,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly','--mount',f'type=bind,src={self.state_dir},dst=/state',self.run.image,'/binary/executor','/client/bootstrap.json','/client/request.json']
  result=self.run.command(cmd,timeout=45);self.processes.append(dict(stage='signed-executor',**result));self.policy_heads.append(dict(attempt=aid,head=json.loads((snapshot['checkpoint']/'head.json').read_text())));return result,json.loads(result['stdout']) if result['stdout'] else None


class Loopback(Signed,joined.Suite):
 """Real primary/mTLS with deterministic post-TLS signed revocation and restart."""
 def cases(self):
  f,inputs=self.flow('signed-current');cfg,trust=self.configuration(f,inputs);before=len(self.hits);run,result=self.invoke(cfg,trust)
  assert run['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==201 and len(self.hits)==before+1,run
  run,_=self.invoke(cfg,trust);assert run['exitCode']==1 and len(self.hits)==before+1,run
  self.mark('signed-capsule-captured-session-real-PG-one-HTTP-no-replay')
  f,inputs=self.flow('signed-post-TLS-revoke');cfg,trust=self.configuration(f,inputs);before=len(self.hits);accepts=len(self.tls_accepts);snapshot=self.snapshots[f.aid];revoked=copy.deepcopy(snapshot['doc']);revoked.update(Revision=2,Active=False);revoked_blob,_=self.sign_policy(revoked)
  def revoke():
   temp=self.client/'capsule.next';temp.write_bytes(revoked_blob);temp.replace(self.client/'capsule.json')
  self.handshake_hook=revoke
  try:run,result=self.invoke(cfg,trust)
  finally:self.handshake_hook=None
  assert run['exitCode']==1 and result['UseCommitted'] and len(self.hits)==before and len(self.tls_accepts)==accepts+1,run
  assert json.loads((snapshot['checkpoint']/'head.json').read_text())['Revision']==2,'post-TLS current source was not reached'
  assert self.state(f)['uses']==['unused','use_authorized'];self.mark('signed-revocation-after-completed-TLS-advances-floor-no-HTTP')
  # invoke writes the old active revision 1; a fresh process must keep revocation.
  run,result=self.invoke(cfg,trust);assert run['exitCode']==1 and not result['UseCommitted'] and len(self.hits)==before and self.policy_heads[-1]['head']['Revision']==2,run
  self.mark('separate-process-restart-refuses-active-policy-rollback')
  for fault in ('legacy','bad-signature','foreign-command','fork'):
   f,inputs=self.flow(fault);cfg,trust=self.configuration(f,inputs);snapshot=self.snapshots[f.aid];before=len(self.hits)
   if fault=='legacy':snapshot['blob']=common.encoded(trust)
   elif fault=='bad-signature':snapshot['blob']=self.sign_policy(snapshot['doc'],'issuer')[0]
   elif fault=='foreign-command':cfg['Expected']['Command']['CommandRef']='foreign'
   else:
    doc=copy.deepcopy(snapshot['doc']);doc['Policy']['Value']['ProfileRef']='fork';snapshot['blob']=self.sign_policy(doc)[0]
   run,result=self.invoke(cfg,trust);assert run['exitCode']==1 and not result['UseCommitted'] and len(self.hits)==before and self.state(f)['uses'] is None,run
   self.mark(fault+'-refused-before-marker-without-unsigned-fallback')


class Kubernetes(Signed,kind.Suite):
 """Same strict production entry point performs actual kind Create and denials."""
 def cases(self):
  self.kubernetes.absent();f,inputs=self.flow('signed-kind-create');cfg,trust=self.configuration(f,inputs);before=self.count();run,result=self.invoke(cfg,trust)
  assert run['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==201,run
  event=self.event(before,201);obj=self.observed();assert obj['metadata']['uid']==event['responseObject']['metadata']['uid'] and obj['metadata']['annotations']['example.invalid/owner']==kind.kube.OWNER and obj['spec']['replicas']==0 and obj['spec']['template']['spec']['containers'][0]['image']==kind.kube.IMAGE;self.charged(f)
  run,_=self.invoke(cfg,trust);assert run['exitCode']==1 and self.count()==before+1,run
  self.mark('production-entry-signed-source-real-kind-Create-and-replay-refusal')
  self.kubernetes.absent();f,inputs=self.flow('signed-kind-exists');cfg,trust=self.configuration(f,inputs)
  foreign=kind.kube.body();foreign['metadata']['annotations']['example.invalid/owner']='foreign';self.kubernetes.kube('create','-f','-',data=json.dumps(foreign));old=self.observed();before=self.count();run,result=self.invoke(cfg,trust)
  assert run['exitCode']==0 and result['Response']['StatusCode']==409,run
  self.event(before,409);now=self.observed();assert now['metadata']['uid']==old['metadata']['uid'] and now['metadata']['annotations']['example.invalid/owner']=='foreign';self.charged(f);self.mark('signed-source-real-409-never-adopts-or-falls-back')
  self.kubernetes.absent();f,inputs=self.flow('signed-kind-RBAC');cfg,trust=self.configuration(f,inputs);self.kubernetes.kube('-n','test-ns','delete','rolebinding','mutate');deadline=time.monotonic()+15
  while True:
   code,status=self.kubernetes.request('mutate','POST',kind.kube.COLLECTION+'?dryRun=All',kind.kube.body())
   if code==403 and 'cannot create' in status.get('message',''):break
   assert code==201 and time.monotonic()<deadline,(code,status);time.sleep(.1)
  before=self.count();run,result=self.invoke(cfg,trust)
  assert run['exitCode']==0 and result['Response']['StatusCode']==403,run
  self.event(before,403);self.charged(f);self.kubernetes.kube('apply','-f','-',data=json.dumps(self.kubernetes.role_binding('mutate',kind.kube.MUTATE)));self.mark('signed-source-real-403-preserves-unknown-and-charges')
  assert self.kubernetes.request('observe','GET',kind.kube.TARGET)[0]==404
  assert len(self.kubernetes.runtime_creates())==3 and [event['responseStatus']['code'] for event in self.runtime_events]==[201,409,403]
  pods=json.loads(self.kubernetes.kube('-n','test-ns','get','pods','-o','json'));assert not pods['items'],'zero-replica profile created a Pod'
  self.mark('exactly-three-audited-runtime-Creates-no-Pods')


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path);parser.add_argument('--kubectl',type=Path);parser.add_argument('--kind-subnet',default='172.30.226.0/24');parser.add_argument('--postgres-subnet',default='172.30.223.0/24');args=parser.parse_args()
 if bool(args.kind)!=bool(args.kubectl):parser.error('--kind and --kubectl must be supplied together')
 out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-executor-policy-') as temp:
   options=dict(kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet=args.kind_subnet) if args.kind and args.kubectl else {}
   suite=(Kubernetes if options else Loopback)(out,'golang:latest','postgres:latest',Path(temp),args.postgres_subnet,**options)
   try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigest=common.digest((suite.binary/'executor').read_bytes()))
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,processes=suite.processes,commands=suite.run.commands,stateReads=suite.state_reads,heads=getattr(suite,'policy_heads',[]),sourceDigests=suite.source_digests,observations=getattr(suite,'observations',[]),runtimeAudit=getattr(suite,'runtime_events',[]),sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' signed source cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
