"""Owned OpenBao Transit lab and explicit TLS fault boundary, never production.

The server generates the nonexportable P-256 key. Init/unseal/root and runtime
tokens stay in temporary memory/files, outside command journals and evidence.
Only sanitized request facts, public SPKI and image/version are retained.
"""
import base64
import copy
import http.client
import http.server
import json
import os
import shutil
import socket
import ssl
import threading
import time
import uuid

IMAGE='quay.io/openbao/openbao-ubi:2.7.2'
SERVER_ID='00000000-0000-0000-0000-00000000e003'
MOUNT='outcome-transit'
KEY='outcome'
REFERENCE=f'openbao-transit://{SERVER_ID}/{MOUNT}/keys/{KEY}/versions/1'


class Connection(http.client.HTTPSConnection):
 """Literal lab IP with normal chain/name validation for the explicit DNS SAN."""
 def connect(self):
  self.sock=self._context.wrap_socket(socket.create_connection((self.host,self.port),self.timeout),server_hostname='bao.fixture.test')


class Transit:
 """One non-dev, TLS 1.3/mTLS OpenBao server in the suite's owned Docker network.

 The operator fixture alone initializes/unseals and installs a narrow token.
 Runtime has only one-key read/sign at explicit version 1; no root/key export.
 Failures raise and the owner must call close even after incomplete setup.
 """
 def __init__(self,suite):
  self.suite=suite;self.name='aprime-kms-'+uuid.uuid4().hex[:12];self.created=False;self.root=None;self.token=None;self.read_token=None;self.info={};self.folder=suite.temporary/'kms';self.folder.mkdir(mode=0o700);self.address=suite.address.rsplit('.',1)[0]+'.20';self.port=8200

 def request(self,method,path,body=None,token=None):
  c=Connection(self.address,self.port,timeout=30,context=self.context)
  try:
   c.request(method,'/v1/'+path,body=None if body is None else json.dumps(body).encode(),headers={'X-Vault-Token':token or '', 'Content-Type':'application/json'})
   r=c.getresponse();raw=r.read(65537);assert len(raw)<=65536,'oversize owned KMS reply'
   return r.status,json.loads(raw) if raw else {}
  finally:c.close()

 def require(self,method,path,body=None,token=None):
  status,result=self.request(method,path,body,token)
  assert status in (200,204),('owned KMS setup request failed',method,path,status,result.get('errors'))
  return result

 def setup(self):
  s=self.suite;s.cert('bao','bao.fixture.test','serverAuth');s.cert('kms-client','outcome-kms-client','clientAuth')
  s.openssl(['pkey','-in','/sign/bao.key','-pubout','-outform','DER','-out','/sign/bao.der']);self.pin=s.common_digest((s.private/'bao.der').read_bytes())
  for name in ('bao.pem','bao.key','ca.pem'):shutil.copyfile(s.private/name,self.folder/name)
  (self.folder/'state').mkdir(mode=0o700);(self.folder/'audit').mkdir(mode=0o700)
  config='''ui = false
storage "raft" {
 path = "/owned/state"
 node_id = "owned-outcome-kms"
}
audit "file" "owned-requests" {
 options { file_path = "/owned/audit/requests.jsonl" }
}
listener "tcp" {
 address = "0.0.0.0:8200"
 tls_cert_file = "/owned/bao.pem"
 tls_key_file = "/owned/bao.key"
 tls_client_ca_file = "/owned/ca.pem"
 tls_require_and_verify_client_cert = true
 tls_min_version = "tls13"
}
api_addr = "https://'''+self.address+''':8200"
cluster_addr = "https://'''+self.address+''':8201"
'''
  (self.folder/'config.hcl').write_text(config)
  inspect=json.loads(s.run.require(['docker','image','inspect',IMAGE]))[0];self.image=inspect['Id'];self.info.update(image=self.image,repoDigests=inspect['RepoDigests'])
  common=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','-e','GOMAXPROCS=2','-e','GOMEMLIMIT=192MiB']
  self.info.update(version=s.run.require(common+['--entrypoint','/usr/bin/bao',self.image,'version']).strip(),os=s.run.require(common+['--entrypoint','cat',self.image,'/etc/os-release']).strip());assert 'alpine' not in self.info['os'].lower()
  self.created=True;s.run.require(['docker','run','--detach','--pull=never','--name',self.name,'--label',s.run.label,'--network',s.network,'--ip',self.address,'--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','-e','GOMAXPROCS=2','-e','GOMEMLIMIT=192MiB','--tmpfs','/tmp:rw,nosuid,nodev,mode=1777','--mount',f'type=bind,src={self.folder},dst=/owned','--entrypoint','/usr/bin/bao',self.image,'server','-config=/owned/config.hcl'])
  self.context=ssl.create_default_context(cafile=str(s.private/'ca.pem'));self.context.minimum_version=ssl.TLSVersion.TLSv1_3;self.context.load_cert_chain(str(s.private/'kms-client.pem'),str(s.private/'kms-client.key'))
  deadline=time.monotonic()+20
  while True:
   try:
    status,_=self.request('GET','sys/health')
    if status==501:break
   except (OSError,ssl.SSLError):pass
   assert time.monotonic()<deadline,'OpenBao did not listen';time.sleep(.05)
  init=self.require('PUT','sys/init',dict(secret_shares=1,secret_threshold=1));self.root=init['root_token'];unseal=init['keys_base64'][0]
  self.require('PUT','sys/unseal',dict(key=unseal));del init,unseal
  deadline=time.monotonic()+15
  while self.request('GET','sys/health')[0]!=200:
   assert time.monotonic()<deadline,'owned Raft node did not become active';time.sleep(.05)
  assert 'owned-requests/' in self.require('GET','sys/audit',token=self.root)
  self.require('POST','sys/mounts/'+MOUNT,dict(type='transit'),self.root)
  self.require('POST',f'{MOUNT}/keys/{KEY}',dict(type='ecdsa-p256',exportable=False,allow_plaintext_backup=False),self.root)
  metadata=self.require('GET',f'{MOUNT}/keys/{KEY}',token=self.root)['data'];self.public=metadata['keys']['1']['public_key'];self.info['keyMetadata']=metadata
  for label,capability in (('signer','read-sign'),('reader','read')):
   policy=f'path "{MOUNT}/keys/{KEY}" {{ capabilities = ["read"] }}\n'
   if capability=='read-sign':
    policy+=f'''path "{MOUNT}/sign/{KEY}/sha2-256" {{
 capabilities = ["update"]
 required_parameters = ["input", "key_version", "prehashed", "hash_algorithm", "marshaling_algorithm"]
 allowed_parameters = {{ "input" = [], "key_version" = ["1"], "prehashed" = [true], "hash_algorithm" = ["sha2-256"], "marshaling_algorithm" = ["asn1"] }}
}}
'''
   self.require('PUT','sys/policies/acl/outcome-'+label,dict(policy=policy),self.root)
   if label=='signer':self.info['policy']=policy
   token=self.require('POST','auth/token/create',dict(policies=['outcome-'+label],no_default_policy=True,ttl='1h',renewable=False),self.root)['auth']['client_token']
   if label=='signer':self.token=token
   else:self.read_token=token
  # Metadata read with runtime credential proves the actual narrow policy works.
  assert self.require('GET',f'{MOUNT}/keys/{KEY}',token=self.token)['data']['type']=='ecdsa-p256'
  for path in (f'{MOUNT}/export/signing-key/{KEY}/1',f'{MOUNT}/keys/{KEY}/rotate','sys/mounts'):
   status,_=self.request('POST' if path.endswith('/rotate') else 'GET',path,token=self.token);assert status==403,('runtime KMS privilege leak',path,status)
  profile=dict(input=base64.b64encode(bytes(32)).decode(),key_version='1',prehashed=True,hash_algorithm='sha2-256',marshaling_algorithm='asn1');self.info['parameterRefusals']=[]
  for field,value in [('key_version','0'),('key_version','2'),('key_version',1),('key_version',None),('prehashed',False),('hash_algorithm','sha2-512'),('marshaling_algorithm','jws')]:
   body=dict(profile)
   if value is None:del body[field]
   else:body[field]=value
   status,_=self.request('POST',f'{MOUNT}/sign/{KEY}/sha2-256',body,self.token);assert status==403,('KMS parameter ACL leak',field,value,status);self.info['parameterRefusals'].append(dict(field=field,value=value,status=status))
  return self

 def audit(self):
  """Strip HMAC'd secret fields too; retain only provider request identity/result."""
  path=self.folder/'audit/requests.jsonl';records=[]
  if path.exists():
   for line in path.read_text().splitlines():
    row=json.loads(line);req=row.get('request',{});records.append(dict(type=row['type'],id=req.get('id'),path=req.get('path'),operation=req.get('operation'),error=row.get('error')))
  return records

 def close(self):
  if self.created:self.suite.run.require(['docker','rm','--force',self.name]);self.created=False
  return not self.suite.run.require(['docker','ps','-aq','--filter','name=^/'+self.name+'$']).strip()


class Proxy:
 """Owned mTLS test boundary forwards to the REAL Transit server before faults.

 No outcome private key or synthetic signature exists here. Lost/bad responses
 occur only after actual backend Sign. Handshake hooks model changes before HTTP.
 Reports contain digest/version/profile facts, never headers, tokens or secrets.
 """
 def __init__(self,transit):
  self.transit=transit;self.mode='pass';self.calls=[];self.handshakes=0;self.hook=None;self.response_hook=None;self.entered=threading.Event();self.release=threading.Event();self.error=None
  owner=self
  class Handler(http.server.BaseHTTPRequestHandler):
   """Receive the fixture's KMS HTTP calls and route them through the local proxy.

   The enclosing test controls the replies and observes what request was made before
   assessing the signing result.
   """
   protocol_version='HTTP/1.1'
   def do_GET(self):self.handle_api()
   def do_POST(self):self.handle_api()
   def handle_api(self):
    try:
     body=self.rfile.read(int(self.headers.get('Content-Length','0')));doc=json.loads(body) if body else None;path=self.path.removeprefix('/v1/');record=dict(method=self.command,path=path,profile=copy.deepcopy(doc));owner.calls.append(record)
     token=self.headers.get('X-Vault-Token');status,result=transit.request(self.command,path,doc,token);record['status']=status
     if self.command=='POST' and '/sign/' in path and status==200:
      record['providerSigned']=True
      if owner.response_hook:owner.response_hook()
      if owner.mode=='hold-sign':owner.entered.set();assert owner.release.wait(15),'KMS pause release timeout'
      if owner.mode=='lost-sign':self.connection.shutdown(socket.SHUT_RDWR);self.connection.close();return
      if owner.mode=='bad-DER':result['data']['signature']='vault:v1:'+base64.b64encode(b'invalid DER').decode()
      if owner.mode=='wrong-version':result['data']['signature']=result['data']['signature'].replace('vault:v1:','vault:v2:',1)
     if self.command=='GET' and owner.mode=='wrong-SPKI' and status==200:
      # A real unrelated P-256 public key generated by the same provider.
      result['data']['keys']['1']['public_key']=owner.wrong_public
     raw=json.dumps(result).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    except (BrokenPipeError,ConnectionResetError):pass
    except Exception as error:owner.error=type(error).__name__+': '+str(error);self.connection.close()
   def log_message(self,*args):pass
  self.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
  p=transit.suite.private;tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.minimum_version=ssl.TLSVersion.TLSv1_3;tls.load_cert_chain(str(p/'bao.pem'),str(p/'bao.key'));tls.load_verify_locations(str(p/'ca.pem'));tls.verify_mode=ssl.CERT_REQUIRED
  def handshake(*_):
   owner.handshakes+=1
   if owner.hook:owner.hook(owner.handshakes)
  tls.set_servername_callback(handshake);self.server.socket=tls.wrap_socket(self.server.socket,server_side=True);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.endpoint='https://127.0.0.1:'+str(self.server.server_port)
  transit.require('POST',f'{MOUNT}/keys/unrelated',dict(type='ecdsa-p256'),transit.root);self.wrong_public=transit.require('GET',f'{MOUNT}/keys/unrelated',token=transit.root)['data']['keys']['1']['public_key']

 def reset(self,mode='pass',hook=None,response_hook=None):
  assert self.error is None,self.error
  self.mode=mode;self.hook=hook;self.response_hook=response_hook;self.handshakes=0;self.entered.clear();self.release.clear();return len(self.calls)

 def close(self):
  self.release.set();self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)
