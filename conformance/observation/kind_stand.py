"""Owned, opt-in kind stand. No installer, image pull or ambient kubeconfig.

Only the externally prepared pinned node image is accepted. Missing tools/image
abort in preflight, before creating a cluster. Audit records are metadata only.
The caller always invokes close, including on a partially failed cluster create.
"""
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import ssl
import subprocess
import time
import urllib.error
import urllib.request
import uuid

IMAGE='kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5'
USER='aprime-observation-witness'

class MissingPreparation(RuntimeError):
    """Signal that the designated observation stand lacks a required prerequisite.

    The runner can distinguish a case that could not start from a workload observation
    produced during a completed test.
    """
    pass

class Stand:
    """Own the named, disposable kind cluster and network for an observation experiment.

    It provisions the witness identity, applies controlled presence changes and collects
    audit evidence. Command records retain status while keeping credential-bearing
    command output out of the report.
    """
    def __init__(self,path,kind,kubectl,subnet=None,internal_endpoint=False):
        self.path=path;self.kind=str(kind);self.kubectl=str(kubectl);self.name='aprime-observation-'+uuid.uuid4().hex[:12];self.created=False;self.network_created=False;self.commands=[]
        self.subnet=subnet
        self.internal_endpoint=internal_endpoint
        self.kubeconfig=path/'operator.kubeconfig';self.env=dict(os.environ,KUBECONFIG=str(self.kubeconfig),KIND_EXPERIMENTAL_PROVIDER='docker',KIND_EXPERIMENTAL_DOCKER_NETWORK=self.name+'-network')
        self.report={'tested':False,'node_image':IMAGE,'commands':self.commands}
    def call(self,command,data=None,timeout=90,allow_export_failure=False):
        p=subprocess.run(command,input=data,capture_output=True,text=True,timeout=timeout,env=self.env)
        # kubeconfig/CSR replies may carry private authentication data. Keep
        # exact commands/status, but never archive arbitrary command stdout.
        self.commands.append({'command':command,'exit':p.returncode})
        if p.returncode:
            expected=(allow_export_failure and self.internal_endpoint and command[:3]==[self.kind,'create','cluster'] and p.returncode==1
                      and 'failed to get api server port:' in p.stderr and '6443/tcp' in p.stderr and 'template parsing error:' in p.stderr)
            if not expected:raise RuntimeError('owned kind command failed: '+str(command[:3])+': '+p.stderr[-1000:])
            # Docker internal bridges may omit published ports. This explicit
            # profile preserves the CLI failure and independently verifies the
            # owned node identity, API TLS, readiness, RBAC and real audit below.
            self.report['external_export_failure']={'exit_code':p.returncode,'reason':p.stderr[-1400:]}
        return p.stdout
    def kube(self,*args,data=None):return self.call([self.kubectl,'--kubeconfig',str(self.kubeconfig),'--request-timeout=15s',*args],data)
    def preflight(self):
        # Only this run's internal bridge may receive an operator-selected /24;
        # daemon defaults and pre-existing networks are never modified.
        try:
            network=ipaddress.ip_network(self.subnet,strict=True)
            private=[ipaddress.ip_network(cidr) for cidr in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']]
            if network.version!=4 or network.prefixlen!=24 or not any(network.subnet_of(parent) for parent in private):raise ValueError('private /24 required')
        except ValueError as error:raise MissingPreparation('kind subnet must be a private IPv4 /24; supply --kind-subnet') from error
        self.subnet=str(network)
        self.report['docker_subnet']=self.subnet
        for tool in [self.kind,self.kubectl]:
            p=Path(tool)
            if not p.is_file() or not os.access(p,os.X_OK):raise MissingPreparation('tool must be installed by owner: '+tool)
        self.report['tool_sha256']={t:hashlib.sha256(Path(t).read_bytes()).hexdigest() for t in [self.kind,self.kubectl]}
        p=subprocess.run(['docker','image','inspect',IMAGE],capture_output=True,text=True,timeout=10)
        if p.returncode:raise MissingPreparation('pinned node image is absent; no download attempted: '+IMAGE)
        info=json.loads(p.stdout)[0];self.report['node_id']=info['Id']
        self.report['kind_version']=self.call([self.kind,'version']).strip()
        if not self.report['kind_version'].startswith('kind v0.33.0 '):raise MissingPreparation('kind v0.33.0 required')
        self.report['kubectl_version']=self.kube('version','--client','-o','json').strip()
    def up(self,pki):
        self.preflight();self.path.mkdir(parents=True,mode=0o700,exist_ok=False)
        gateway=str(ipaddress.IPv4Network(self.subnet).network_address+1)
        network=['docker','network','create','--driver','bridge','--internal','--subnet',self.subnet,'--gateway',gateway]
        self.call(network+[self.name+'-network']);self.network_created=True
        # An internal bridge has no default route. The pinned kind entrypoint
        # otherwise substitutes an empty docker_host_ip into its DNS iptables
        # rules and exits before init. Supply only this bridge's gateway through
        # a read-only hosts file mounted in this run's node; host DNS is untouched.
        bridge=json.loads(self.call(['docker','network','inspect',self.name+'-network']))[0]
        ipv4=[item for item in bridge['IPAM']['Config'] if ':' not in item['Subnet']]
        if len(ipv4)!=1:raise RuntimeError('one owned IPv4 bridge required')
        if ipv4[0].get('Gateway')!=gateway:raise RuntimeError('owned bridge gateway differs from requested address')
        gateway=ipaddress.IPv4Address(gateway)
        if gateway not in ipaddress.IPv4Network(ipv4[0]['Subnet']):raise RuntimeError('owned gateway outside subnet')
        hosts=self.path/'node-hosts';hosts.write_text('127.0.0.1 localhost\n::1 localhost ip6-localhost ip6-loopback\n'+str(gateway)+' host.docker.internal\n')
        self.report['docker_gateway']=str(gateway)
        policy=self.path/'audit-policy.json';policy.write_text(json.dumps({'apiVersion':'audit.k8s.io/v1','kind':'Policy','omitStages':['RequestReceived'],'rules':[{'level':'Metadata','users':[USER]},{'level':'None'}]}))
        config={'kind':'Cluster','apiVersion':'kind.x-k8s.io/v1alpha4','networking':{'apiServerAddress':'127.0.0.1'},'nodes':[{'role':'control-plane','extraMounts':[{'hostPath':str(policy),'containerPath':'/etc/kubernetes/observation-audit/policy.json','readOnly':True}],'kubeadmConfigPatches':['kind: ClusterConfiguration\napiServer:\n  extraArgs:\n    audit-policy-file: /etc/kubernetes/observation-audit/policy.json\n    audit-log-path: "-"\n  extraVolumes:\n  - name: observation-audit\n    hostPath: /etc/kubernetes/observation-audit\n    mountPath: /etc/kubernetes/observation-audit\n    readOnly: true\n    pathType: DirectoryOrCreate\n']} ]}
        config['nodes'][0]['extraMounts'].append({'hostPath':str(hosts),'containerPath':'/etc/hosts','readOnly':True})
        cfg=self.path/'kind.json';cfg.write_text(json.dumps(config));self.created=True
        self.call([self.kind,'create','cluster','--name',self.name,'--image',self.report['node_id'],'--config',str(cfg),'--kubeconfig',str(self.kubeconfig),'--wait','90s'],timeout=150,allow_export_failure=self.internal_endpoint)
        if self.internal_endpoint:
            self.call([self.kind,'export','kubeconfig','--internal','--name',self.name,'--kubeconfig',str(self.kubeconfig)])
        raw=json.loads(self.kube('config','view','--raw','--minify','-o','json'))
        cluster=raw['clusters'][0]['cluster'];self.endpoint=cluster['server'];self.server_name='127.0.0.1'
        if self.internal_endpoint:
            node=json.loads(self.call(['docker','inspect',self.name+'-control-plane']))[0]
            network_name=self.name+'-network'
            if node['Image']!=self.report['node_id'] or node['Config']['Labels'].get('io.x-k8s.kind.cluster')!=self.name or not node['State']['Running'] or node['State']['Restarting'] or set(node['NetworkSettings']['Networks'])!={network_name}:
                raise RuntimeError('internal API requires this run\'s exact live node')
            address=ipaddress.IPv4Address(node['NetworkSettings']['Networks'][network_name]['IPAddress'])
            if address not in ipaddress.IPv4Network(self.subnet):raise RuntimeError('node address outside owned subnet')
            self.endpoint='https://'+str(address)+':6443';self.server_name=str(address)
            self.kube('config','set-cluster',raw['clusters'][0]['name'],'--server='+self.endpoint)
            self.report['endpoint_profile']='owned-docker-internal-ip'
        else:self.report['endpoint_profile']='loopback-published-port'
        if self.kube('get','--raw','/readyz').strip()!='ok':raise RuntimeError('owned API is not ready')
        self.report['server_version']=json.loads(self.kube('get','--raw','/version'))
        ca=pki.path/'kube-ca.pem';ca.write_bytes(base64.b64decode(cluster['certificate-authority-data']))
        # No CA private key leaves the control plane. The owned operator approves
        # one short-lived CSR, with a dedicated CN and no privileged groups.
        csr=pki.path/'observe.csr';self.call(['openssl','req','-new','-key',str(pki.path/'observe.key'),'-out',str(csr),'-subj','/CN='+USER])
        csr_name=self.name+'-witness';request={'apiVersion':'certificates.k8s.io/v1','kind':'CertificateSigningRequest','metadata':{'name':csr_name},'spec':{'request':base64.b64encode(csr.read_bytes()).decode(),'signerName':'kubernetes.io/kube-apiserver-client','expirationSeconds':600,'usages':['client auth']}}
        self.kube('create','-f','-',data=json.dumps(request));self.kube('certificate','approve',csr_name)
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            issued=json.loads(self.kube('get','csr',csr_name,'-o','json')).get('status',{}).get('certificate')
            if issued:(pki.path/'observe.pem').write_bytes(base64.b64decode(issued));break
            time.sleep(.1)
        else:raise RuntimeError('owned CSR was not signed')
        manifests=[{'apiVersion':'v1','kind':'Namespace','metadata':{'name':'test-ns'}},
            {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'Role','metadata':{'name':'observation-get','namespace':'test-ns'},'rules':[{'apiGroups':['apps'],'resources':['deployments'],'resourceNames':['test-app'],'verbs':['get']}]},
            {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'RoleBinding','metadata':{'name':'observation-get','namespace':'test-ns'},'subjects':[{'kind':'User','name':USER,'apiGroup':'rbac.authorization.k8s.io'}],'roleRef':{'kind':'Role','name':'observation-get','apiGroup':'rbac.authorization.k8s.io'}}]
        self.kube('apply','-f','-',data=json.dumps({'apiVersion':'v1','kind':'List','items':manifests}))
        self.set_presence('present')
        # Retrieve the actual leaf public key using normal CA/name validation.
        trust=ssl.create_default_context(cafile=str(ca));trust.load_cert_chain(str(pki.path/'observe.pem'),str(pki.path/'observe.key'))
        import socket
        from urllib.parse import urlsplit
        u=urlsplit(self.endpoint)
        with socket.create_connection((u.hostname,u.port),timeout=5) as sock:
            with trust.wrap_socket(sock,server_hostname=self.server_name) as conn:der=conn.getpeercert(binary_form=True)
        leaf=pki.path/'api-leaf.der';leaf.write_bytes(der)
        public=self.call(['openssl','x509','-inform','DER','-in',str(leaf),'-pubkey','-noout'])
        public_path=pki.path/'api-leaf.pub';public_path.write_text(public)
        spki=subprocess.run(['openssl','pkey','-pubin','-in',str(public_path),'-outform','DER'],check=True,capture_output=True).stdout
        self.pin='sha256:'+hashlib.sha256(spki).hexdigest();self.client_tls=trust
        self.rbac_oracles()
        return self.endpoint,self.pin,self.server_name
    def set_presence(self,presence):
        if presence=='present':
            deployment={'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':'test-app','namespace':'test-ns'},'spec':{'replicas':0,'selector':{'matchLabels':{'app':'observation-fixture'}},'template':{'metadata':{'labels':{'app':'observation-fixture'}},'spec':{'automountServiceAccountToken':False,'containers':[{'name':'app','image':'example.invalid/unused@sha256:'+'1'*64}]}}}}
            self.kube('apply','-f','-',data=json.dumps(deployment))
        else:self.kube('-n','test-ns','delete','deployment','test-app','--wait=true')
    def rbac_oracles(self):
        base='/apis/apps/v1/namespaces/test-ns/deployments';body=json.dumps({'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':'forbidden','namespace':'test-ns'}}).encode()
        tests=[('create','POST',base,body),('update','PUT',base+'/test-app',body),('patch','PATCH',base+'/test-app',b'{}'),('delete','DELETE',base+'/test-app',None),('secret','GET','/api/v1/namespaces/test-ns/secrets/forbidden',None)]
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=self.client_tls))
        results=[]
        for name,method,path,data in tests:
            request=urllib.request.Request(self.endpoint+path,data=data,method=method,headers={'Content-Type':'application/merge-patch+json' if method=='PATCH' else 'application/json'})
            try:
                with opener.open(request,timeout=5) as response:code=response.status
            except urllib.error.HTTPError as error:code=error.code
            assert code==403,(name,code);results.append({'action':name,'http':code})
        self.report['rbac']=results
    def audit(self):
        pods=json.loads(self.kube('-n','kube-system','get','pods','-l','component=kube-apiserver','-o','json'))
        logs=self.kube('-n','kube-system','logs',pods['items'][0]['metadata']['name'])
        events=[]
        for line in logs.splitlines():
            try:event=json.loads(line)
            except ValueError:continue
            if event.get('user',{}).get('username')==USER and event.get('verb')=='get' and event.get('objectRef',{}).get('resource')=='deployments':events.append(event)
        assert len(events)>=2,'no actual Witness GETs in apiserver audit log'
        assert all(e['requestURI']=='/apis/apps/v1/namespaces/test-ns/deployments/test-app' for e in events),'stale or broad GET in audit log'
        (self.path.parent.parent/'kind-audit.json').write_text(json.dumps(events,indent=2));self.report['tested']=True;return self.report
    def close(self):
        if self.created:self.call([self.kind,'delete','cluster','--name',self.name,'--kubeconfig',str(self.kubeconfig)],timeout=90)
        if self.network_created:self.call(['docker','network','rm',self.name+'-network'])
        names=self.call([self.kind,'get','clusters']).splitlines();self.report['cleaned']=self.name not in names
        (self.path.parent.parent/'kind-report.json').write_text(json.dumps(self.report,indent=2))
        assert self.report['cleaned'],'owned kind cluster survived cleanup'
