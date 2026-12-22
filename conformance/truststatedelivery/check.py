#!/usr/bin/env python3
"""Actual root publisher -> isolated read-only mTLS feed -> floor-fenced adoption.

Owned PG/kind/OpenBao, transport PKI/servers and registered TLS fault endpoints.
One transfer only; no active refresh, recurring worker or globally latest claim.
"""
import argparse
import base64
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
from types import SimpleNamespace
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
floor=module('delivery_floor',ROOT/'conformance/checkpointfloor/check.py')
faults=module('delivery_faults',ROOT/'conformance/truststatedelivery/faults.py')
common=floor.common
canonical=floor.canonical

class RedirectAdopted(AssertionError):
 """Named semantic transport failure, never a compilation/setup failure."""
def require_no_redirect_adoption(r):
 if r['exitCode']==0:raise RedirectAdopted('feed-redirect-followed-and-adopted')
 assert r['exitCode']==1 and not r['stdout'],r

def port():
 with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
class Stand(floor.stand.Stand):
 """Extend the publisher fixture with the trust-state delivery command and its dedicated
 feeds.

 The stand supplies the local identities and published responses used by the consumer
 cases.
 """
 def setup(self):super().setup();self.sql((ROOT/'sql/checkpointfloor/002_incarnation_cutover.sql').read_text())
class Lab(floor.Lab):
 """Own feed-only credentials/mounts, consumer credentials and precise fault logs."""
 def __init__(self,*args):
  super().__init__(*args);self.floor=Stand(self);self.feeds={};self.fetch_processes=[];self.feed_processes=[];self.delivery_faults=[];self.delivery_controls=[];self.responders=[];self.feed_children=[]
  paths=[Path(__file__),ROOT/'conformance/truststatedelivery/faults.py',ROOT/'conformance/truststatedelivery/mutate.py',ROOT/'conformance/observationmatch/delivery_test.go',ROOT/'sql/checkpointfloor/002_incarnation_cutover.sql']+list((ROOT/'cmd/aprime-trust-state-fetch').glob('*.go'))+list((ROOT/'cmd/aprime-trust-state-serve').glob('*.go'));self.p.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})
 def setup(self):
  self.build(['-o','/bin-out/','./cmd/aprime-trust-state-fetch','./cmd/aprime-trust-state-serve']);source=ROOT/'internal/aprime/adapters/truststatehttp/client.go';original=source.read_bytes();anchor=b'return http.ErrUseLastResponse';assert original.count(anchor)==1;changed=original.replace(anchor,b'return nil',1);overlay=self.tmp/'redirect-overlay';overlay.mkdir();(overlay/'client.go').write_bytes(changed);(overlay/'overlay.json').write_text(json.dumps(dict(Replace={'/src/internal/aprime/adapters/truststatehttp/client.go':'/overlay/client.go'})));self.build(['-overlay','/overlay/overlay.json','-o','/bin-out/redirect-mutant','./cmd/aprime-trust-state-fetch'],[(overlay,'/overlay',True)]);(self.out/'redirect-mutant.go.snapshot').write_bytes(changed);self.redirect_metadata=dict(sourceDigest=common.digest(original),mutantDigest=common.digest(changed),binaryDigest=common.digest((self.current_binary/'redirect-mutant').read_bytes()))
  self.prepare_pki();super().setup()
  for group in ('Witness','Outcome'):self.start_feed(group)
 def prepare_pki(self):
  p=self.p;p.key('feed-ca');p.openssl(['req','-new','-x509','-key','/sign/feed-ca.key','-out','/sign/feed-ca.pem','-days','1','-subj','/CN=public-feed-CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign']);self.feed_pins={}
  for name,cn,purpose in [('feed-witness','witness.feed.fixture.test','serverAuth'),('feed-outcome','outcome.feed.fixture.test','serverAuth'),('feed-reader','feed_reader','clientAuth'),('feed-intruder','feed_intruder','clientAuth')]:
   p.key(name);(p.private/(name+'.ext')).write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage='+purpose+'\nsubjectAltName=DNS:'+cn+'\n');p.openssl(['req','-new','-key','/sign/'+name+'.key','-out','/sign/'+name+'.csr','-subj','/CN='+cn]);p.openssl(['x509','-req','-in','/sign/'+name+'.csr','-CA','/sign/feed-ca.pem','-CAkey','/sign/feed-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/'+name+'.ext','-out','/sign/'+name+'.pem']);p.openssl(['pkey','-in','/sign/'+name+'.key','-pubout','-outform','DER','-out','/sign/'+name+'.der']);self.feed_pins[name]=common.digest((p.private/(name+'.der')).read_bytes())
  self.feed_client=self.tmp/'feed-reader-client';self.feed_client.mkdir(mode=0o700)
  for a,b in [('feed-ca.pem','ca.pem'),('feed-reader.pem','reader.pem'),('feed-reader.key','reader.key')]:shutil.copyfile(p.private/a,self.feed_client/b)
  (self.feed_client/'reader.key').chmod(0o600);shutil.copyfile(p.private/'ca.pem',self.feed_client/'wrong-ca.pem') if (p.private/'ca.pem').exists() else None
 def start_feed(self,group):
  if group not in self.feeds:
   folder=self.tmp/('feed-server-'+group.lower());folder.mkdir(mode=0o700)
   for a,b in [('feed-ca.pem','ca.pem'),('feed-'+group.lower()+'.pem','server.pem'),('feed-'+group.lower()+'.key','server.key')]:shutil.copyfile(self.p.private/a,folder/b)
   (folder/'server.key').chmod(0o600);cfg=dict(Address='127.0.0.1',Port=port(),ServerName=group.lower()+'.feed.fixture.test',StreamID=self.sid(group),Directory='/state',TLS=dict(CAFile='/feed/ca.pem',CertificateFile='/feed/server.pem',KeyFile='/feed/server.key',ClientSPKIDigest=self.feed_pins['feed-reader']));(folder/'config.json').write_bytes(common.encoded(cfg));self.feeds[group]=dict(folder=folder,config=cfg)
  feed=self.feeds[group];name='aprime-feed-'+uuid.uuid4().hex[:10];cmd=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.floor.label,'--name',name,'--mount',f'type=bind,src={feed["folder"]},dst=/feed,readonly','--mount',f'type=bind,src={self.publishers[group]["output"]},dst=/state,readonly','--mount',f'type=bind,src={self.current_binary},dst=/binary,readonly',self.p.run.image,'/binary/aprime-trust-state-serve','/feed/config.json'];child=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.feed_children.append(child);feed.update(child=child,name=name,command=cmd,ready=None);assert select.select([child.stdout],[],[],20)[0],'feed readiness absent';line=child.stdout.readline();assert line,(child.poll(),child.stderr.read() if child.poll() is not None else '');ready=json.loads(line);assert ready==dict(Stage='listening',StreamID=self.sid(group));feed.update(child=child,name=name,command=cmd,ready=ready)
 def stop_feed(self,group,require_clean_exit=True):
  feed=self.feeds[group];child=feed.get('child')
  if child is None:return
  if child.poll() is None:self.p.run.require(['docker','stop','--time','5',feed['name']])
  stdout,stderr=child.communicate(timeout=10);self.feed_children.remove(child);self.feed_processes.append(dict(group=group,command=feed['command'],ready=feed['ready'],exitCode=child.returncode,stdout=stdout,stderr=stderr));feed['child']=None
  if require_clean_exit:assert child.returncode==0,self.feed_processes[-1]
 def fetch_config(self,name,group):
  return dict(Consumer=copy.deepcopy(self.clients[name]['writer']['config']),Feed=dict(Address='127.0.0.1',Port=self.feeds[group]['config']['Port'],TLS=dict(CAFile='/feed/ca.pem',CertificateFile='/feed/reader.pem',KeyFile='/feed/reader.key',ServerName=group.lower()+'.feed.fixture.test',LeafSPKIDigest=self.feed_pins['feed-'+group.lower()])))
 def fetch(self,name,group,ok=True,cfg=None,binary='aprime-trust-state-fetch',env=(),oracle=True):
  cfg=cfg or self.fetch_config(name,group);folder=self.clients[name]['writer']['folder'];(folder/'fetch-config.json').write_bytes(common.encoded(cfg));cmd=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.floor.label]
  for value in env:cmd+=['-e',value]
  cmd+=['--mount',f'type=bind,src={self.public},dst=/public,readonly','--mount',f'type=bind,src={folder},dst=/authority,readonly','--mount',f'type=bind,src={self.feed_client},dst=/feed,readonly','--mount',f'type=bind,src={self.caches[name]["folder"]},dst=/checkpoint','--mount',f'type=bind,src={self.current_binary},dst=/binary,readonly',self.p.run.image,'/binary/'+binary,'/authority/fetch-config.json','observation_witness' if group=='Witness' else 'outcome_attestation'];before=dt.datetime.now(dt.timezone.utc);r=self.p.run.command(cmd,timeout=30);after=dt.datetime.now(dt.timezone.utc);self.fetch_processes.append(dict(cache=name,group=group,binary=binary,before=before.isoformat(),after=after.isoformat(),process=r))
  if not oracle:return r
  assert r['exitCode']==(0 if ok else 1),r
  if not ok:assert not r['stdout'];return r
  receipt=json.loads(r['stdout']);snapshot=self.snapshot(name);assert receipt['Floor']['Sequence']==snapshot['sequence'] and receipt['Floor']['Digest']==snapshot['digest'];assert common.digest(canonical(self.head(name)))==snapshot['digest'];assert receipt[group]['Status'] in ('suspected','revoked');return receipt
 def unchanged_refusal(self,name,group,cfg):
  before=self.snapshot(name);local=(self.caches[name]['folder']/'head.json').read_bytes();r=self.fetch(name,group,ok=False,cfg=cfg);assert self.snapshot(name)==before and (self.caches[name]['folder']/'head.json').read_bytes()==local;return r
 def cases_delivery(self):
  # A healthy TLS feed serving the signed active baseline still cannot refresh it.
  self.fetch('stale','Witness',ok=False);self.mark('actual-public-only-mTLS-feed-active-baseline-does-not-authorize-refresh')
  self.revoke('Witness',status='suspected');pub=self.publish('Witness');self.witness_publication=pub;self.fetch('witness','Witness');self.verify_floor('witness');self.mark('actual-SecurityOperator-root-publication-HTTPS-and-independent-durable-deny')
  shutil.copyfile(self.p.private/'ca.pem',self.feed_client/'wrong-ca.pem')
  for field,value in [('LeafSPKIDigest','sha256:'+'f'*64),('ServerName','foreign.feed.fixture.test'),('CAFile','/feed/wrong-ca.pem')]:cfg=self.fetch_config('witness','Witness');cfg['Feed']['TLS'][field]=value;self.unchanged_refusal('witness','Witness',cfg)
  cfg=self.fetch_config('witness','Witness')
  for a,b in [('feed-intruder.pem','reader.pem'),('feed-intruder.key','reader.key')]:shutil.copyfile(self.p.private/a,self.feed_client/b)
  try:self.unchanged_refusal('witness','Witness',cfg)
  finally:
   for a,b in [('feed-reader.pem','reader.pem'),('feed-reader.key','reader.key')]:shutil.copyfile(self.p.private/a,self.feed_client/b)
  self.fetch('witness','Witness');self.mark('actual-feed-CA-name-server-SPKI-and-unenrolled-client-SPKI-refuse-with-positive-replay')
  # Feed is untrusted public storage: actual consumer crypto remains mandatory.
  path=self.publishers['Witness']['output']/'head.json';original=path.read_bytes();bad=json.loads(original);frame=json.loads(base64.b64decode(bad['Envelope']));sig=bytearray(base64.b64decode(frame['signatures'][0]['sig']));sig[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(sig).decode();bad['Envelope']=base64.b64encode(common.encoded(frame)).decode();path.write_bytes(common.encoded(bad));self.unchanged_refusal('witness','Witness',self.fetch_config('witness','Witness'));path.write_bytes(b'not JSON');self.unchanged_refusal('witness','Witness',self.fetch_config('witness','Witness'));path.write_bytes(original);self.fetch('witness','Witness');self.mark('actual-HTTPS-200-bad-root-and-malformed-public-file-cannot-advance-checkpoint')
  hints=json.loads(original);hints['State']['status']='active';hints['State']['purpose']='outcome_attestation';hints['Anchor']['RootKeyDigest']='sha256:'+'f'*64;hints['Source']['Actor']='caller-controlled-hint';path.write_bytes(common.encoded(hints));receipt=self.fetch('witness','Witness');assert receipt['Witness']['Status']=='suspected' and receipt['Witness']['EnvelopeDigest']==common.digest(base64.b64decode(pub['Envelope']));path.write_bytes(original);self.mark('actual-unsigned-feed-hints-cannot-select-root-purpose-or-status')
  self.http_faults(original)
  self.revoke('Outcome');published=self.publish('Outcome');self.fetch('outcome','Outcome');self.verify_floor('outcome');self.mark('actual-independent-outcome-purpose-delivered-through-its-own-route-and-root')
  self.stop_feed('Witness');self.unchanged_refusal('witness','Witness',self.fetch_config('witness','Witness'));self.start_feed('Witness');self.fetch('witness','Witness');self.mark('actual-feed-outage-no-file-fallback-and-explicit-server-restart')
  # Real authority CAS reply loss AFTER a complete verified HTTP response.
  facade=SimpleNamespace(private=self.p.private,address=self.floor.address,port=self.floor.port)
  private=self.tmp/'delivery-floor-proxy';private.mkdir(mode=0o700)
  for a,b in [('floor-ca.pem','ca.pem'),('floor-db.pem','database.pem'),('floor-db.key','database.key'),('floor-writer.pem','signer-db.pem'),('floor-writer.key','signer-db.key')]:shutil.copyfile(self.p.private/a,private/b)
  facade.private=private;proxy=floor.current.publication.producer.CommitLoss(facade,2);cfg=self.fetch_config('witness','Witness');cfg['Consumer']['Authority']['Database'].update(Address='127.0.0.1',Port=proxy.port);before=self.snapshot('witness');local=(self.caches['witness']['folder']/'head.json').read_bytes()
  try:r=self.fetch('witness','Witness',ok=False,cfg=cfg);proxy.thread.join(3);assert proxy.committed.is_set() and not proxy.error,proxy.error
  finally:proxy.close()
  after=self.snapshot('witness');assert after['sequence']==before['sequence']+1 and (self.caches['witness']['folder']/'head.json').read_bytes()==local;self.fetch('witness','Witness',ok=False);self.recover_floor('witness');self.fetch('witness','Witness');self.delivery_faults.append(dict(kind='actual-floor-CAS-COMMIT-loss-after-HTTPS',observedBackendCommit=True,before=before,after=after,process=r));self.mark('actual-network-delivery-lost-floor-COMMIT-requires-explicit-read-only-recovery')
  # Restoring the served old active bytes cannot undo a retained deny.
  backup=path.read_bytes();baseline=dict(Envelope=base64.b64encode((self.public/'witness-state.json').read_bytes()).decode());path.write_bytes(common.encoded(baseline));self.unchanged_refusal('witness','Witness',self.fetch_config('witness','Witness'));path.write_bytes(backup);self.fetch('witness','Witness');self.mark('actual-restored-feed-active-replay-cannot-clear-independent-retained-deny')
  assert not json.loads(self.p.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.cleanup=floor.current.Lab.close(self);self.mark('producer-closed-while-read-only-feeds-and-floor-remain-available')
  expiry=dt.datetime.fromisoformat(pub['State']['notAfter'].replace('Z','+00:00'));before_wait=dt.datetime.now(dt.timezone.utc);delay=max(0,(expiry-before_wait).total_seconds())+.1;assert delay<32;time.sleep(delay);self.expiry=dict(NotAfter=expiry.isoformat(),Before=before_wait.isoformat(),After=dt.datetime.now(dt.timezone.utc).isoformat(),waitSeconds=delay);self.fetch('race','Witness',ok=False);self.fetch('witness','Witness');self.verify_floor('witness');self.mark('actual-expired-unseen-deny-refuses-known-replay-retains-exact-window-after-producer-close');self.final_heads={name:self.snapshot(name) for name in self.caches}
 def http_faults(self,body):
  for mode in ('status','not-modified','content-type','gzip','oversized','truncated','slow'):
   responder=faults.Responder(self.p.private,'Witness',body,mode);self.responders.append(responder);cfg=self.fetch_config('witness','Witness');cfg['Feed']['Port']=responder.port
   try:r=self.unchanged_refusal('witness','Witness',cfg)
   finally:responder.close();self.responders.remove(responder)
   assert len(responder.requests)==1;self.delivery_faults.append(dict(kind='actual-TLS-HTTP-'+mode,requests=responder.requests,process=r))
  self.mark('actual-TLS-status-304-type-gzip-size-truncation-and-timeout-refuse-without-adoption')
  responder=faults.Responder(self.p.private,'Witness',body,'redirect');self.responders.append(responder);cfg=self.fetch_config('witness','Witness');cfg['Feed']['Port']=responder.port
  try:
   r=self.unchanged_refusal('witness','Witness',cfg);require_no_redirect_adoption(r);before=self.snapshot('witness');bad=self.fetch('witness','Witness',cfg=cfg,binary='redirect-mutant',oracle=False);after=self.snapshot('witness');assert bad['exitCode']==0 and after['sequence']==before['sequence']+1 and len(responder.requests)==3,bad
   try:require_no_redirect_adoption(bad)
   except RedirectAdopted as e:self.delivery_controls.append(dict(name='compiled-no-redirect',detected=True,diagnostic=str(e),**self.redirect_metadata,process=bad,before=before,after=after,requests=copy.deepcopy(responder.requests)))
   else:raise AssertionError('redirect mutant not detected')
   self.unchanged_refusal('witness','Witness',cfg);self.mark('actual-compiled-redirect-removal-follows-second-GET-and-adopts-detected-by-named-oracle')
  finally:responder.close();self.responders.remove(responder)
  # A proxy environment must not redirect a valid registered direct TLS fetch.
  proxy=faults.Responder(self.p.private,'Witness',body,'status');self.responders.append(proxy)
  try:self.fetch('witness','Witness',env=['HTTPS_PROXY=http://127.0.0.1:'+str(proxy.port),'HTTP_PROXY=http://127.0.0.1:'+str(proxy.port),'ALL_PROXY=http://127.0.0.1:'+str(proxy.port),'NO_PROXY=']);assert not proxy.requests
  finally:proxy.close();self.responders.remove(proxy)
  self.mark('actual-fetch-ignores-ambient-proxy-with-direct-positive-deny-replay')
 def close(self):
  for r in self.responders:r.close()
  self.responders=[]
  for group in self.feeds:self.stop_feed(group,False)
  return super().close()

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--kind',type=Path,required=True);p.add_argument('--kubectl',type=Path,required=True);p.add_argument('--build-cache',type=Path);args=p.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);lab=None;report=dict(passed=False,sourceRevision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip())
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-trust-delivery-') as tmp:
   lab=Lab(out,Path(tmp),args)
   try:lab.setup();lab.cases_delivery();report.update(passed=True,versions=lab.p.versions,finalHeads=lab.final_heads,expiry=lab.expiry,feedPins=lab.feed_pins,binaryDigest=common.digest((lab.current_binary/'aprime-trust-state-fetch').read_bytes()))
   finally:report['cleanup']=lab.close()
 except Exception as e:report['error']=type(e).__name__+': '+str(e);raise
 finally:
  if lab:report.update(checks=lab.checks,fetchProcesses=lab.fetch_processes,feedProcesses=lab.feed_processes,fencedProcesses=lab.fenced_processes,faults=lab.delivery_faults,controls=lab.delivery_controls,sourceDigests=lab.p.source_digests,commands=lab.p.run.commands,sqlCommands=lab.p.stand.commands,floorCommands=lab.floor.commands,sourceEvents=lab.source_events,publications=lab.publications,providerAudit=getattr(lab.p,'provider_audit',[]))
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' delivery checks; cleanup='+str(report['cleanup']),flush=True)
 return 0
if __name__=='__main__':raise SystemExit(main())
