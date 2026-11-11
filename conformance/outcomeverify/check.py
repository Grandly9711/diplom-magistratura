#!/usr/bin/env python3
"""Actual KMS outcome -> public-only, network-none standalone offline consumer.

The producer owns disposable PG/kind/OpenBao resources. Operator fixtures prepare
root-signed key states and deliberately malicious real-KMS-signed vectors; these
resigns are NOT production marker-backed issuance. After preparation, all producer
services close before the final consumer run. No private material is exported.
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
import tempfile

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
producer=module('offline_producer',ROOT/'conformance/outcomesign/check.py')
common=producer.common
STATE_TYPE='application/vnd.aprime.offline-trust-state.v1+json'
STATE_VERSION='aprime-offline-trust-state/v1'
MEDIA='application/vnd.in-toto+json'

def canonical(value):return json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()


class CISuccessAccepted(AssertionError):
 """Named semantic failure, never a compile/setup error."""


def require_valid_absence_exit(result):
 if result['exitCode']==0:raise CISuccessAccepted('verified-absence-promoted-to-CI-success')
 assert result['exitCode']==3,result


class Lab:
 """Compose the existing producer without overriding inherited fixture methods.

 The consumer mount is public-only and has its own single binary. Case inputs,
 independent expectation hashes and results are retained; credentials stay in
 producer temporary directories. close must run even on preparation failure.
 """
 def __init__(self,out,tmp,args):
  self.out=out;self.tmp=tmp;self.processes=[];self.resigns=[];self.checks=[];self.cases=[];self.closed=False;self.inputs={}
  self.p=producer.Suite(out,'golang:latest','postgres:latest',tmp,'172.30.223.0/24',kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet='172.30.226.0/24')
  if args.build_cache:self.p.use_build_cache(args.build_cache)
  self.public=out/'consumer';self.public.mkdir();self.binary=tmp/'offline-binary';self.binary.mkdir()

 def mark(self,name):self.checks.append(name);print(name+': PASS',flush=True)

 def seal_state(self,name,doc,key):
  payload=canonical(doc);frame,_=self.p.dsse(STATE_TYPE,payload,key);raw=common.encoded(frame);(self.public/name).write_bytes(raw);return common.digest(raw)

 def resign(self,payload,payload_type=MEDIA):
  """Adversarial operator fixture only: actual KMS signs test bytes, no DB grant.

   This models a valid outer signature on semantically bad claims. It is never
   counted as a producer runtime contact or a verified publication.
  """
  kind=payload_type.encode();pae=b'DSSEv1 '+str(len(kind)).encode()+b' '+kind+b' '+str(len(payload)).encode()+b' '+payload
  body=dict(input=base64.b64encode(hashlib.sha256(pae).digest()).decode(),key_version='1',prehashed=True,hash_algorithm='sha2-256',marshaling_algorithm='asn1')
  result=self.p.transit.require('POST','outcome-transit/sign/outcome/sha2-256',body,self.p.transit.token);signature=result['data']['signature'];assert signature.startswith('vault:v1:')
  envelope=common.encoded(dict(payload=base64.b64encode(payload).decode(),payloadType=payload_type,signatures=[dict(keyid='not-an-authority',sig=signature.removeprefix('vault:v1:'))]));self.resigns.append(dict(payloadDigest=common.digest(payload),PAEDigest=common.digest(pae),envelopeDigest=common.digest(envelope),profile=body));return envelope

 def vector(self,name,expected=None,config=None,envelope=None,ok=False):
  c=copy.deepcopy(config or self.config);e=copy.deepcopy(expected or self.expected);blob=envelope or self.envelope
  (self.public/(name+'-config.json')).write_bytes(common.encoded(c));(self.public/(name+'-expected.json')).write_bytes(common.encoded(e));(self.public/(name+'-envelope.json')).write_bytes(blob)
  self.cases.append(dict(name=name,ok=ok,expectedDigest=common.digest(common.encoded(e)),configDigest=common.digest(common.encoded(c)),envelopeDigest=common.digest(blob)))

 def setup(self):
  p=self.p;p.setup();f,request,frozen=p.frozen_case('offline-consumer');self.expected=copy.deepcopy(request['Outcome']);expected_digest=common.digest(common.encoded(self.expected));self.runtime=p.sign_outcome(request);assert self.runtime['exitCode']==0,self.runtime;result=json.loads(self.runtime['stdout']);self.envelope=base64.b64decode(result['Envelope']);assert base64.b64decode(json.loads(self.envelope)['payload'])==base64.b64decode(frozen['Payload'])
  assert expected_digest==common.digest(common.encoded(self.expected));self.inputs=dict(expectedBeforeEnvelope=expected_digest,producerResult=result,producerFrozen=frozen,independentExpected=copy.deepcopy(self.expected))
  # Public trust is copied from producer's independently fixed bootstrap, never
  # selected by an outcome's keyid or candidate policy fields.
  folder=p.observation_clients['controller'];fc=json.loads((folder/'freeze-config.json').read_text());wc=json.loads((folder/'config.json').read_text())
  for source,dest in (('outcome-root.pem','outcome-root.pem'),('root.pem','witness-root.pem'),('outcome-authority.json','authority.json'),('trust.json','witness-trust.json')):shutil.copyfile(folder/source,self.public/dest)
  p.openssl(['pkey','-pubin','-in','/sign/witness-root.pem','-outform','DER','-out','/sign/offline-root.der']);wroot=(p.private/'offline-root.der').read_bytes()[12:];assert len(wroot)==32
  policy=copy.deepcopy(p.policies[-1]['policy']);witness_bundle=json.loads(base64.b64decode(json.loads((self.public/'witness-trust.json').read_bytes())['payload']))
  now_text=f.c.admin.value("SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"');");now=dt.datetime.fromisoformat(now_text.replace('Z','+00:00')).replace(microsecond=0)
  # The owned SQL baseline's evidence policy is explicitly five minutes. The
  # one-minute challenge and shorter status snapshots still cap effective use.
  # This consumer policy is fixed here, never selected from candidate claims.
  self.config=dict(AsOf=now_text,MaxSnapshotAgeMilliseconds=30000,MaxEvidenceAgeMilliseconds=300000,Scope=copy.deepcopy(wc['Scope']),Outcome=dict(AuthorityFile='/public/authority.json',StateFile='/public/outcome-state.json',RootPublicKey='/public/outcome-root.pem',Authority=copy.deepcopy(fc['Authority']['Anchor'])),Witness=dict(TrustFile='/public/witness-trust.json',TrustDigest=wc['TrustDigest'],StateFile='/public/witness-state.json',RootPublicKey='/public/witness-root.pem'))
  self.states={}
  for group,purpose,key_id,key_digest,bundle_digest,epoch,root_digest,key,sid in (
   ('Outcome','outcome_attestation',policy['keyID'],policy['publicKeyDigest'],fc['Authority']['Anchor']['BundleDigest'],policy['epoch'],fc['Authority']['Anchor']['RootKeyDigest'],'outcome-root','00000000-0000-0000-0000-00000000f001'),
   ('Witness','observation_witness',witness_bundle['keyId'],common.digest(base64.b64decode(witness_bundle['publicKey'])),wc['TrustDigest'],witness_bundle['epoch'],common.digest(wroot),'witness-root','00000000-0000-0000-0000-00000000f002')):
   doc=dict(version=STATE_VERSION,snapshotID=sid,controlDomainID=policy['controlDomainID'],scopeID=policy['scopeID'],scope=copy.deepcopy(wc['Scope']),purpose=purpose,epoch=epoch,revision=3,keyID=key_id,keyDigest=key_digest,bundleDigest=bundle_digest,status='active',issuedAt=common.stamp(now),notBefore=common.stamp(now-dt.timedelta(seconds=1)),notAfter=common.stamp(now+dt.timedelta(seconds=30)))
   filename=group.lower()+'-state.json';pin=self.seal_state(filename,doc,key);anchor=dict(SnapshotID=sid,ScopeID=policy['scopeID'],ControlDomainID=policy['controlDomainID'],Purpose=purpose,EnvelopeDigest=pin,RootKeyDigest=root_digest,MinimumEpoch=epoch,MinimumRevision=3,RootNotBefore=fc['Authority']['Anchor']['RootNotBefore'],RootNotAfter=fc['Authority']['Anchor']['RootNotAfter']);self.config[group]['State']=anchor;self.states[group]=(doc,key)
  self.vector('valid',ok=True)
  for fault in ('client','principal','revision','transport','attempt','artifact','terminal-version'):
   e=copy.deepcopy(self.expected)
   if fault=='client':e['Context']['Expected']['clientRequestID']='another-ci';e['Context']['Intent']['request_key']='another-ci'
   elif fault=='principal':e['Context']['Intent']['principal']='another-principal'
   elif fault=='revision':e['Context']['Expected']['sourceRevision']='b'*40
   elif fault=='transport':e['Context']['Expected']['transportProfile']='tor_onion_mtls';e['Context']['Intent']['transport']='tor_onion_mtls'
   elif fault=='attempt':e['Work']['AttemptID']='00000000-0000-0000-0000-00000000ffff'
   elif fault=='artifact':e['Context']['Expected']['artifactDigest']='sha256:'+'b'*64;e['Context']['Intent']['artifact_digest']='sha256:'+'b'*64
   elif fault=='terminal-version':e['AttemptVersion']+=1
   self.vector('expected-'+fault,expected=e)
  original=json.loads(base64.b64decode(json.loads(self.envelope)['payload']))
  for fault in ('subject','verdict','target','identity','plan','body','nested-signature','foreign-Witness-attempt','terminal-binding','issuedAt','noncanonical','non-JSON','wrong-type'):
   doc=copy.deepcopy(original);pred=doc['predicate'];payload_type=MEDIA
   if fault=='subject':doc['subject'][0]['digest']['sha256']='b'*64
   elif fault=='verdict':pred['verdict']='succeeded'
   elif fault=='target':pred['target']['deployment']='another-app'
   elif fault=='identity':pred['identity']['attemptID']='00000000-0000-0000-0000-00000000ffff'
   elif fault=='plan':pred['identity']['planDigest']='sha256:'+'b'*64
   elif fault=='body':pred['witness']['responseBody']=base64.b64encode(b'{"kind":"Status","code":404}').decode()
   elif fault=='nested-signature':
    frame=json.loads(base64.b64decode(pred['witness']['envelope']));sig=bytearray(base64.b64decode(frame['signatures'][0]['sig']));sig[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(sig).decode();pred['witness']['envelope']=base64.b64encode(common.encoded(frame)).decode();pred['terminal']['Binding']['SignatureDigest']=common.digest(sig)
   elif fault=='foreign-Witness-attempt':
    wm=json.loads(base64.b64decode(pred['witness']['payload']));wm['challenge']['attemptId']='00000000-0000-0000-0000-00000000ffff';raw=canonical(wm);frame,sig=p.dsse('application/vnd.aprime.observation.v1+json',raw,'witness-signing');pred['witness']['payload']=base64.b64encode(raw).decode();pred['witness']['envelope']=base64.b64encode(common.encoded(frame)).decode();pred['terminal']['Binding']['PayloadDigest']=common.digest(raw);pred['terminal']['Binding']['SignatureDigest']=common.digest(sig)
   elif fault=='terminal-binding':pred['terminal']['Binding']['ValidUntil']=common.stamp(now+dt.timedelta(minutes=10))
   elif fault=='issuedAt':pred['issuedAt']=common.stamp(now+dt.timedelta(minutes=1))
   elif fault=='wrong-type':payload_type='application/json'
   payload=canonical(doc)
   if fault=='noncanonical':payload=json.dumps(doc,indent=2).encode()
   elif fault=='non-JSON':payload=b'not JSON at all'
   self.vector('signed-'+fault,envelope=self.resign(payload,payload_type))
  for group,fault in [('Outcome','revoked'),('Witness','revoked'),('Outcome','stale'),('Witness','scope'),('Outcome','epoch'),('Witness','purpose'),('Outcome','floor')]:
   doc,key=self.states[group];doc=copy.deepcopy(doc);cfg=copy.deepcopy(self.config)
   if fault=='revoked':doc['status']='revoked'
   elif fault=='stale':doc['issuedAt']=common.stamp(now-dt.timedelta(seconds=31));doc['notBefore']=common.stamp(now-dt.timedelta(minutes=1))
   elif fault=='scope':doc['scope']['Namespace']='other-ns'
   elif fault=='epoch':doc['epoch']+=1
   elif fault=='purpose':doc['purpose']='release_authority'
   elif fault=='floor':cfg[group]['State']['MinimumRevision']+=1
   name=group.lower()+'-'+fault;filename=name+'-state.json';pin=self.seal_state(filename,doc,key);cfg[group]['StateFile']='/public/'+filename;cfg[group]['State']['EnvelopeDigest']=pin;self.vector('state-'+name,config=cfg)
  # Fresh root snapshots at a later declared assessment do not renew old proof.
  later=now+dt.timedelta(seconds=61);cfg=copy.deepcopy(self.config);cfg['AsOf']=common.stamp(later)
  for group in ('Outcome','Witness'):
   doc,key=self.states[group];doc=copy.deepcopy(doc);doc.update(issuedAt=common.stamp(later),notBefore=common.stamp(later-dt.timedelta(seconds=1)),notAfter=common.stamp(later+dt.timedelta(seconds=30)));filename='later-'+group.lower()+'.json';cfg[group]['StateFile']='/public/'+filename;cfg[group]['State']['EnvelopeDigest']=self.seal_state(filename,doc,key)
  self.vector('expired-proof-fresh-status',config=cfg)
  # Outer DSSE metadata/encoding do not choose trust or change verified payload.
  for variant in ('keyid','unknown','url-base64','raw-base64','multiple-signatures'):
   frame=json.loads(self.envelope)
   if variant=='keyid':frame['signatures'][0]['keyid']='attacker-hint'
   elif variant=='unknown':frame['extension']={'note':'unauthenticated metadata'}
   elif variant in ('url-base64','raw-base64'):
    encode=base64.urlsafe_b64encode if variant=='url-base64' else base64.b64encode
    for parent,key in ((frame,'payload'),(frame['signatures'][0],'sig')):
     raw=base64.b64decode(parent[key]);parent[key]=encode(raw).decode()
     if variant=='raw-base64':parent[key]=parent[key].rstrip('=')
   elif variant=='multiple-signatures':frame['signatures'].insert(0,dict(sig='YQ==',keyid='wrong'))
   self.vector('wire-'+variant,envelope=common.encoded(frame),ok=True)
  p.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.tmp/'policy-cache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/aprime-outcome-verify','./cmd/aprime-outcome-verify'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
  paths=[Path(__file__),ROOT/'cmd/aprime-outcome-verify/main.go'];p.source_digests.update({str(path.relative_to(ROOT)):common.digest(path.read_bytes()) for path in paths})
  assert not list(self.public.glob('*.key'))
  self.mark('actual-joined-KMS-envelope-and-independent-retained-CI-with-separate-root-signed-key-states-prepared')

 def consume(self,case):
  name=case['name'];cmd=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.p.run.label,'--mount',f'type=bind,src={self.public},dst=/public,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.p.run.image,'/binary/aprime-outcome-verify','/public/'+name+'-config.json','/public/'+name+'-expected.json','/public/'+name+'-envelope.json'];result=self.p.run.command(cmd,timeout=25);self.processes.append(dict(case=copy.deepcopy(case),process=result))
  if case['ok']:
   require_valid_absence_exit(result)
   r=json.loads(result['stdout']);assert r['Verdict']=='reconciled_absent' and r['ObservedState']=='currently_absent' and r['EffectHistory']=='unknown' and r['CISuccess'] is False and r['Identity']['attemptID']==self.expected['Work']['AttemptID'];assert r['EnvelopeDigest']==case['envelopeDigest'];assert r['OutcomeEpoch']==9 and r['WitnessEpoch']==1;assert dt.datetime.fromisoformat(r['AsOf'].replace('Z','+00:00'))==dt.datetime.fromisoformat(self.config['AsOf'].replace('Z','+00:00'))
  else:assert result['exitCode']==1 and not result['stdout'],(name,'negative emitted output',result)
  return result

 def run(self):
  first=self.consume(self.cases[0]);p=self.p;events=p.kubernetes.audit();creates=[e for e in events if e.get('userAgent')=='aprime-executor/v1'];gets=[e for e in events if e.get('userAgent')=='aprime-observation-witness/v1'];assert len(creates)==len(gets)==1 and creates[0]['responseStatus']['code']==201 and gets[0]['responseStatus']['code']==404
  self.close();self.mark('producer-PG-kind-KMS-closed-before-final-network-none-consumer')
  for case in self.cases:self.consume(case);self.mark(case['name'])
  assert self.processes[1]['process']['stdout']==first['stdout'];self.mark('exact-offline-replay-after-producer-shutdown-is-identical-and-never-CI-success')

 def close(self):
  if not self.closed:self.cleanup=self.p.close();self.closed=True
  assert self.cleanup,'producer cleanup failed'
  return self.cleanup


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);parser.add_argument('--build-cache',type=Path);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);lab=None;report=dict(passed=False)
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-outcome-offline-') as tmp:
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.run();report.update(passed=True,versions=lab.p.versions,binaryDigest=common.digest((lab.binary/'aprime-outcome-verify').read_bytes()))
   finally:report['cleanup']=lab.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if lab:report.update(checks=lab.checks,cases=lab.cases,processes=lab.processes,adversarialOperatorKMSResigns=lab.resigns,inputs=lab.inputs,producerRuntime=getattr(lab,'runtime',None),providerAudit=getattr(lab.p,'provider_audit',[]),commands=lab.p.run.commands,sqlCommands=lab.p.stand.commands,sourceDigests=lab.p.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in lab.p.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['cases']))+' public-only offline cases; producer cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
