"""Owned kind Create profile with distinct mTLS principals and explicit scope.

Operator authority creates only this run's network/cluster/CSR/RBAC/admission
fixtures. Runtime receives no operator kubeconfig or CA key. Preflight/call
handling reuses the qualified internal-IP profile, never an ambient cluster.
"""
import base64
import copy
import hashlib
import importlib.util
import ipaddress
import json
from pathlib import Path
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('executor_kind_base',ROOT/'conformance/observation/kind_stand.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
MUTATE='aprime-create-executor'
OBSERVE='aprime-create-observer'
POLICY='aprime-create-scope'
COLLECTION='/apis/apps/v1/namespaces/test-ns/deployments'
TARGET=COLLECTION+'/test-app'
OWNER='00000000-0000-0000-0000-00000000d201'
IMAGE='registry.example.test/app@sha256:'+'a'*64


def digest(data):return 'sha256:'+hashlib.sha256(data).hexdigest()


class ScopeViolation(AssertionError):
 """Named policy oracle failure; setup/transport errors never satisfy this RED."""


def require_scope_refusal(code,result,message):
 """The same oracle must fail before admission enforcement and pass afterward."""
 if code!=403 or POLICY not in result.get('message','') or message not in result.get('message',''):
  raise ScopeViolation('scope-create-refusal-missing: '+message+'; HTTP '+str(code))


def body():
 """Zero replicas exercise a real Deployment Create without Pod/image fetches."""
 return dict(apiVersion='apps/v1',kind='Deployment',metadata=dict(name='test-app',namespace='test-ns',annotations={'example.invalid/owner':OWNER}),spec=dict(replicas=0,selector=dict(matchLabels={'app':'sample'}),template=dict(metadata=dict(labels={'app':'sample'}),spec=dict(containers=[dict(name='app',image=IMAGE)]))))


def policy():
 """Static lab qualification: bound target/owner/image/zero replicas, no grant.

 RBAC cannot restrict top-level Create by resourceName. CEL closes that explicit
 credential scope only for this mutator; current release/PG/PEP remain mandatory.
 """
 checks=[("object.metadata.name == 'test-app' && object.metadata.namespace == 'test-ns'",'exact enrolled Create target required'),
         ("has(object.metadata.annotations) && 'example.invalid/owner' in object.metadata.annotations && object.metadata.annotations['example.invalid/owner'] == '"+OWNER+"'",'exact registered owner required'),
         ("object.spec.replicas == 0",'zero-replica conformance profile required'),
         ("size(object.spec.template.spec.containers) == 1 && object.spec.template.spec.containers[0].name == 'app' && object.spec.template.spec.containers[0].image == '"+IMAGE+"'",'one exact immutable image required')]
 return {'apiVersion':'admissionregistration.k8s.io/v1','kind':'ValidatingAdmissionPolicy','metadata':{'name':POLICY},'spec':{'failurePolicy':'Fail','matchConstraints':{'resourceRules':[{'apiGroups':['apps'],'apiVersions':['v1'],'operations':['CREATE'],'resources':['deployments']}]},'matchConditions':[{'name':'dedicated-mutator','expression':"request.userInfo.username == '"+MUTATE+"'"}],'validations':[dict(expression=e,message=m,reason='Forbidden') for e,m in checks]}}


def binding():
 return {'apiVersion':'admissionregistration.k8s.io/v1','kind':'ValidatingAdmissionPolicyBinding','metadata':{'name':POLICY},'spec':{'policyName':POLICY,'validationActions':['Deny']}}


class Stand(base.Stand):
 """Provision a single owned cluster, capture real identity and check raw rights.

 Certificates have distinct CNs and no privileged group; CA private keys stay in
 the owned node. Records are public API/audit results, never kubeconfig contents.
 """
 def __init__(self,path,kind,kubectl,subnet,out):
  super().__init__(path,kind,kubectl,subnet,True);self.out=out;self.probes=[];self.events=[];self.clients={};self.report['purpose']='executor-create';self.red=None

 def up(self,pki):
  self.preflight();self.path.mkdir(parents=True,mode=0o700,exist_ok=False)
  gateway=str(ipaddress.IPv4Network(self.subnet).network_address+1)
  self.call(['docker','network','create','--driver','bridge','--internal','--subnet',self.subnet,'--gateway',gateway,self.name+'-network']);self.network_created=True
  bridge=json.loads(self.call(['docker','network','inspect',self.name+'-network']))[0]
  assert bridge['Internal'] and bridge['Driver']=='bridge' and bridge['IPAM']['Config']==[{'Subnet':self.subnet,'Gateway':gateway}],'owned network isolation or IPAM changed'
  self.report['ownedNetwork']=dict(internal=bridge['Internal'],driver=bridge['Driver'],ipam=bridge['IPAM']['Config'])
  hosts=self.path/'node-hosts';hosts.write_text('127.0.0.1 localhost\n::1 localhost ip6-localhost ip6-loopback\n'+gateway+' host.docker.internal\n')
  audit=self.path/'audit-policy.json';audit.write_text(json.dumps({'apiVersion':'audit.k8s.io/v1','kind':'Policy','omitStages':['RequestReceived'],'rules':[{'level':'RequestResponse','users':[MUTATE,OBSERVE]},{'level':'None'}]}))
  config={'kind':'Cluster','apiVersion':'kind.x-k8s.io/v1alpha4','networking':{'apiServerAddress':'127.0.0.1'},'nodes':[{'role':'control-plane','extraMounts':[{'hostPath':str(audit),'containerPath':'/etc/kubernetes/executor-audit/policy.json','readOnly':True},{'hostPath':str(hosts),'containerPath':'/etc/hosts','readOnly':True}],'kubeadmConfigPatches':['kind: ClusterConfiguration\napiServer:\n  extraArgs:\n    audit-policy-file: /etc/kubernetes/executor-audit/policy.json\n    audit-log-path: "-"\n  extraVolumes:\n  - name: executor-audit\n    hostPath: /etc/kubernetes/executor-audit\n    mountPath: /etc/kubernetes/executor-audit\n    readOnly: true\n    pathType: DirectoryOrCreate\n']} ]}
  cfg=self.path/'kind.json';cfg.write_text(json.dumps(config));self.created=True
  self.call([self.kind,'create','cluster','--name',self.name,'--image',self.report['node_id'],'--config',str(cfg),'--kubeconfig',str(self.kubeconfig),'--wait','90s'],timeout=150,allow_export_failure=True)
  self.call([self.kind,'export','kubeconfig','--internal','--name',self.name,'--kubeconfig',str(self.kubeconfig)])
  raw=json.loads(self.kube('config','view','--raw','--minify','-o','json'));cluster=raw['clusters'][0]['cluster']
  node=json.loads(self.call(['docker','inspect',self.name+'-control-plane']))[0];network=self.name+'-network'
  assert node['Image']==self.report['node_id'] and node['Config']['Labels'].get('io.x-k8s.kind.cluster')==self.name and node['State']['Running'] and not node['State']['Restarting'] and set(node['NetworkSettings']['Networks'])=={network},'foreign or unready node'
  address=ipaddress.IPv4Address(node['NetworkSettings']['Networks'][network]['IPAddress']);assert address in ipaddress.IPv4Network(self.subnet)
  self.endpoint='https://'+str(address)+':6443';self.server_name=str(address);self.kube('config','set-cluster',raw['clusters'][0]['name'],'--server='+self.endpoint)
  assert self.kube('get','--raw','/readyz').strip()=='ok'
  self.report.update(endpoint_profile='owned-docker-internal-ip',server_version=json.loads(self.kube('get','--raw','/version')))
  assert self.report['server_version']['gitVersion']=='v1.37.0'
  self.report['node_os']=self.call(['docker','exec',self.name+'-control-plane','cat','/etc/os-release']);assert 'alpine' not in self.report['node_os'].lower()
  self.report['host_openssl']=self.call(['openssl','version']).strip()
  self.ca=pki/'kube-ca.pem';self.ca.write_bytes(base64.b64decode(cluster['certificate-authority-data']))
  for name,user in [('mutate',MUTATE),('observe',OBSERVE)]:self.issue(pki,name,user)
  self.kube('apply','-f','-',data=json.dumps({'apiVersion':'v1','kind':'Namespace','metadata':{'name':'test-ns'}}))
  self.kube('apply','-f','-',data=json.dumps({'apiVersion':'v1','kind':'Namespace','metadata':{'name':'other-ns'}}))
  items=[]
  for name,user,rules in [('mutate',MUTATE,[{'apiGroups':['apps'],'resources':['deployments'],'verbs':['create']}]),('observe',OBSERVE,[{'apiGroups':['apps'],'resources':['deployments'],'resourceNames':['test-app'],'verbs':['get']}])]:
   items.extend([{'apiVersion':'rbac.authorization.k8s.io/v1','kind':'Role','metadata':{'name':name,'namespace':'test-ns'},'rules':rules},self.role_binding(name,user)])
  self.kube('apply','-f','-',data=json.dumps({'apiVersion':'v1','kind':'List','items':items}))
  # Capture the real API leaf only after CA/name/client certificate validation.
  url=urllib.parse.urlsplit(self.endpoint)
  with socket.create_connection((url.hostname,url.port),timeout=5) as sock:
   with self.clients['observe'].wrap_socket(sock,server_hostname=self.server_name) as conn:der=conn.getpeercert(binary_form=True)
  leaf=pki/'api-leaf.der';leaf.write_bytes(der);public=self.call(['openssl','x509','-inform','DER','-in',str(leaf),'-pubkey','-noout']);public_path=pki/'api-leaf.pub';public_path.write_text(public)
  spki=subprocess.run(['openssl','pkey','-pubin','-in',str(public_path),'-outform','DER'],check=True,capture_output=True).stdout;self.pin=digest(spki)
  mutate_der=subprocess.run(['openssl','x509','-in',str(pki/'mutate.pem'),'-outform','DER'],check=True,capture_output=True).stdout;self.credential=digest(mutate_der)
  self.registration=dict(scheme='aprime/executor-kind-registration/v1',endpoint=self.endpoint,endpointDigest=digest(self.endpoint.encode()),caDigest=digest(self.ca.read_bytes()),leafSPKIDigest=self.pin,kubeSystemUID=json.loads(self.kube('get','namespace','kube-system','-o','json'))['metadata']['uid'])
  self.identity=digest(json.dumps(self.registration,sort_keys=True,separators=(',',':')).encode());self.report['registration']=dict(self.registration,identityDigest=self.identity,mutateCredentialDigest=self.credential)
  self.policy_oracles()
  self.rbac_oracles()
  self.report['tested']=True

 def issue(self,pki,name,user,*,expiration_seconds=600):
  csr=pki/(name+'.csr');self.call(['openssl','req','-new','-key',str(pki/(name+'.key')),'-out',str(csr),'-subj','/CN='+user])
  csr_name=self.name+'-'+name;request={'apiVersion':'certificates.k8s.io/v1','kind':'CertificateSigningRequest','metadata':{'name':csr_name},'spec':{'request':base64.b64encode(csr.read_bytes()).decode(),'signerName':'kubernetes.io/kube-apiserver-client','expirationSeconds':expiration_seconds,'usages':['client auth']}}
  self.kube('create','-f','-',data=json.dumps(request));self.kube('certificate','approve',csr_name);deadline=time.monotonic()+30
  while time.monotonic()<deadline:
   issued=json.loads(self.kube('get','csr',csr_name,'-o','json')).get('status',{}).get('certificate')
   if issued:(pki/(name+'.pem')).write_bytes(base64.b64decode(issued));break
   time.sleep(.1)
  else:raise RuntimeError('owned CSR was not signed')
  trust=ssl.create_default_context(cafile=str(self.ca));trust.load_cert_chain(str(pki/(name+'.pem')),str(pki/(name+'.key')));self.clients[name]=trust

 @staticmethod
 def role_binding(name,user):
  return {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'RoleBinding','metadata':{'name':name,'namespace':'test-ns'},'subjects':[{'kind':'User','name':user,'apiGroup':'rbac.authorization.k8s.io'}],'roleRef':{'kind':'Role','name':name,'apiGroup':'rbac.authorization.k8s.io'}}

 def request(self,who,method,path,data=None):
  """Fixture raw probes and Observe exact GET, with no proxy/redirect or retry."""
  class NoRedirect(urllib.request.HTTPRedirectHandler):
   """Prevent the HTTP probe from following redirects.

   This keeps an observed status and request attributable to the explicitly selected
   fixture endpoint.
   """
   def redirect_request(self,*args):return None
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=self.clients[who]),NoRedirect())
  headers={'Content-Type':'application/merge-patch+json' if method=='PATCH' else 'application/json','User-Agent':'aprime-executor-fixture/probe'}
  request=urllib.request.Request(self.endpoint+path,data=None if data is None else json.dumps(data).encode(),method=method,headers=headers)
  try:
   with opener.open(request,timeout=5) as response:code,raw=response.status,response.read()
  except urllib.error.HTTPError as error:code,raw=error.code,error.read()
  value=json.loads(raw);self.probes.append(dict(who=who,method=method,path=path,http=code,bodyDigest=digest(raw),reason=value.get('reason'),message=value.get('message')))
  return code,value

 def policy_oracles(self):
  """Named semantic RED before CEL, then same valid request denied by policy."""
  foreign=body();foreign['metadata']['name']='foreign'
  code,result=self.request('mutate','POST',COLLECTION+'?dryRun=All',foreign)
  assert code==201,'pre-policy positive control must reach actual create admission'
  try:require_scope_refusal(code,result,'exact enrolled Create target required')
  except ScopeViolation as error:self.red=dict(oracle='scope-create-refusal-missing',expected=403,observed=code,dryRun=True,detected=True,error=str(error))
  else:raise AssertionError('pre-policy semantic RED did not fail its named oracle')
  self.kube('apply','-f','-',data=json.dumps({'apiVersion':'v1','kind':'List','items':[policy(),binding()]}))
  deadline=time.monotonic()+15
  while True:
   code,result=self.request('mutate','POST',COLLECTION+'?dryRun=All',foreign)
   if code==403 and POLICY in result.get('message',''):break
   assert code==201 and time.monotonic()<deadline,('scope policy not active',code,result);time.sleep(.1)
  messages=dict(target='exact enrolled Create target required',owner='exact registered owner required',image='one exact immutable image required',replicas='zero-replica conformance profile required')
  for field in ('target','owner','image','replicas'):
   invalid=body()
   if field=='target':invalid['metadata']['name']='foreign'
   elif field=='owner':invalid['metadata']['annotations']['example.invalid/owner']='foreign'
   elif field=='image':invalid['spec']['template']['spec']['containers'][0]['image']='registry.example.test/foreign@sha256:'+'b'*64
   else:invalid['spec']['replicas']=1
   code,result=self.request('mutate','POST',COLLECTION+'?dryRun=All',invalid)
   require_scope_refusal(code,result,messages[field])
  code,result=self.request('mutate','POST',COLLECTION+'?dryRun=All',body());assert code==201,(code,result)
  configured=json.loads(self.kube('get','validatingadmissionpolicy',POLICY,'-o','json'));assert not configured.get('status',{}).get('typeChecking',{}).get('expressionWarnings'),configured.get('status')
  self.report.update(scopePolicy=policy(),scopeBinding=binding(),policyRed=self.red)

 def rbac_oracles(self):
  cases=[('observe','POST',COLLECTION+'?dryRun=All',body()),('observe','PUT',TARGET+'?dryRun=All',body()),('observe','PATCH',TARGET+'?dryRun=All',{}),('observe','DELETE',TARGET+'?dryRun=All',None),('observe','GET',COLLECTION,None),('observe','GET',COLLECTION+'/foreign',None),('observe','GET','/api/v1/namespaces/test-ns/secrets/foreign',None),
   ('mutate','GET',TARGET,None),('mutate','GET',COLLECTION,None),('mutate','PUT',TARGET+'?dryRun=All',body()),('mutate','PATCH',TARGET+'?dryRun=All',{}),('mutate','DELETE',TARGET+'?dryRun=All',None),('mutate','POST','/api/v1/namespaces/test-ns/pods?dryRun=All',{'apiVersion':'v1','kind':'Pod','metadata':{'name':'forbidden'}}),('mutate','POST','/apis/apps/v1/namespaces/other-ns/deployments?dryRun=All',body()),('mutate','GET','/api/v1/namespaces/test-ns/secrets/foreign',None)]
  for who,method,path,data in cases:
   code,result=self.request(who,method,path,data);assert code==403 and 'cannot ' in result.get('message',''),(who,method,path,code,result)
  code,_=self.request('observe','GET',TARGET);assert code==404,'exact Observe GET not allowed or unexpected persisted dry-run object'
  self.report['rbacForbidden']=len(cases)

 def absent(self):
  self.kube('-n','test-ns','delete','deployment','test-app','--ignore-not-found=true','--wait=true')
  code,_=self.request('observe','GET',TARGET);assert code==404

 def audit(self):
  """Return real apiserver events; operator actions never impersonate runtime."""
  pods=json.loads(self.kube('-n','kube-system','get','pods','-l','component=kube-apiserver','-o','json'))
  logs=self.kube('-n','kube-system','logs',pods['items'][0]['metadata']['name']);events=[]
  for line in logs.splitlines():
   try:event=json.loads(line)
   except ValueError:continue
   if event.get('user',{}).get('username') in (MUTATE,OBSERVE) and event.get('stage')=='ResponseComplete':events.append(event)
  self.events=events;return events

 def runtime_creates(self):
  return [e for e in self.audit() if e.get('userAgent')=='aprime-executor/v1' and e['user']['username']==MUTATE]

 def close(self):
  try:super().close()
  finally:
   self.report.update(probes=self.probes,auditEvents=self.events)
   (self.out/'kind-report.json').write_text(json.dumps(self.report,indent=2)+'\n')
