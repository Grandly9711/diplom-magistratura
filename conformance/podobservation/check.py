#!/usr/bin/env python3
"""Actual Executor v2 / separate signed Pod Witness / independent current head.

Owned cached Docker/kind/Cilium only. Raw proof includes public synthetic lab
objects, never user resources. All outputs remain nonterminal; no outcome/KMS
profile is extended. Cleanup and frozen source inventories are mandatory.
"""
import argparse
import base64
import copy
import datetime as dt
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
from types import SimpleNamespace
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
kind=module('pod_live_kind',ROOT/'conformance/executorv2kind/check.py')
common,joined,m,q=kind.common,kind.joined,kind.m,kind.q
POD_USER='aprime-pod-observer'
POD_LOGIN='pod_witness'


class PodStand(kind.kube.Stand):
    """The same owned Cilium stand with explicit new read actor audit at boot."""
    def call(self,command,data=None,timeout=90,allow_export_failure=False):
        if command[:3]==[self.kind,'create','cluster']:
            config=Path(command[command.index('--config')+1]);value=json.loads(config.read_text());audit=self.path/'pod-audit.json'
            audit.write_text(json.dumps(dict(apiVersion='audit.k8s.io/v1',kind='Policy',omitStages=['RequestReceived'],rules=[dict(level='RequestResponse',users=[kind.kube.MUTATE,kind.kube.OBSERVE,POD_USER]),dict(level='None')])))
            node=value['nodes'][0];node['extraMounts'].append(dict(hostPath=str(audit),containerPath='/etc/kubernetes/pod-audit/policy.json',readOnly=True))
            node['kubeadmConfigPatches']=['kind: ClusterConfiguration\napiServer:\n  extraArgs:\n    audit-policy-file: /etc/kubernetes/pod-audit/policy.json\n    audit-log-path: "-"\n  extraVolumes:\n  - name: pod-audit\n    hostPath: /etc/kubernetes/pod-audit\n    mountPath: /etc/kubernetes/pod-audit\n    readOnly: true\n    pathType: DirectoryOrCreate\n']
            config.write_text(json.dumps(value))
            return kind.kube.owned.Stand.call(self,command,data,timeout,allow_export_failure)
        return super().call(command,data,timeout,allow_export_failure)


class ChargeCommitLoss(joined.CommitLoss):
    """Owned test-PKI PG proxy drops the actual first contact COMMIT completion.

    Earlier bootstrap/clock/claim transactions pass. The server-side committed
    charge, withheld client result and zero Kubernetes GETs are separate oracles.
    """
    def serve(self):
        try:
            raw,_=self.listener.accept();raw.settimeout(25);assert self.exact(raw,8)==bytes.fromhex('0000000804d2162f');raw.sendall(b'S')
            p=self.suite.private
            server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.load_cert_chain(str(p/'database.pem'),str(p/'database.key'));server.load_verify_locations(str(p/'ca.pem'));server.verify_mode=ssl.CERT_REQUIRED
            front=server.wrap_socket(raw,server_side=True);self.connections.append(front)
            raw_back=socket.create_connection((self.suite.address,self.suite.port),timeout=25);raw_back.sendall(bytes.fromhex('0000000804d2162f'));assert self.exact(raw_back,1)==b'S'
            client=ssl.create_default_context(cafile=str(p/'ca.pem'));client.load_cert_chain(str(p/'db-client.pem'),str(p/'db-client.key'));back=client.wrap_socket(raw_back,server_hostname='db.fixture.test');self.connections.append(back)
            length=self.exact(front,4);back.sendall(length+self.exact(front,int.from_bytes(length,'big')-4));armed=threading.Event();commit=threading.Event()
            def forward():
                try:
                    while True:
                        head=self.exact(front,5);payload=self.exact(front,int.from_bytes(head[1:],'big')-4)
                        if head[:1] in (b'Q',b'P') and b'charge_pod_contact' in payload:armed.set()
                        if armed.is_set() and head[:1]==b'Q' and payload.rstrip(b'\x00').strip().lower()==b'commit':commit.set()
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
            for connection in self.connections:
                try:connection.shutdown(socket.SHUT_RDWR)
                except OSError:pass
                connection.close()
            self.listener.close()


class Suite(kind.Suite):
    """Compose new protocol with real older Guard/PEP and separately enrolled RO.

    Publication, primary clock health and authority custody remain trusted fixture
    inputs. The SQL roles cannot manufacture a trusted signature or terminal proof.
    """
    stand_factory=PodStand
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.pod_processes=[];self.pod_proofs=[];self.pod_states=[];self.sql_controls=[]

    def setup(self):
        super().setup()
        self.key('pod-observe');kind.kube.certificates.Stand.issue(self.kubernetes,self.private,'pod-observe',POD_USER)
        items=[{'apiVersion':'rbac.authorization.k8s.io/v1','kind':'ClusterRole','metadata':{'name':self.kubernetes.name+'-pod-namespace'},'rules':[{'apiGroups':[''],'resources':['namespaces'],'resourceNames':[kind.kube.NAMESPACE],'verbs':['get']}]},
            {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'ClusterRoleBinding','metadata':{'name':self.kubernetes.name+'-pod-namespace'},'subjects':[{'kind':'User','name':POD_USER,'apiGroup':'rbac.authorization.k8s.io'}],'roleRef':{'kind':'ClusterRole','name':self.kubernetes.name+'-pod-namespace','apiGroup':'rbac.authorization.k8s.io'}},
            {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'Role','metadata':{'name':'pod-observe','namespace':kind.kube.NAMESPACE},'rules':[
                {'apiGroups':['apps'],'resources':['deployments'],'resourceNames':[kind.kube.NAME],'verbs':['get']},
                {'apiGroups':['apps'],'resources':['replicasets'],'verbs':['get','list']},
                {'apiGroups':[''],'resources':['pods'],'verbs':['get','list']},
                {'apiGroups':[''],'resources':['serviceaccounts'],'resourceNames':['app-runtime'],'verbs':['get']}]},self.kubernetes.role_binding('pod-observe',POD_USER)]
        self.kubernetes.kube('apply','-f','-',data=json.dumps(dict(apiVersion='v1',kind='List',items=items)))
        for method,path,body in [('GET','/api/v1/namespaces/test-ns/secrets/forbidden',None),('GET','/api/v1/namespaces/other-ns',None),('GET','/api/v1/namespaces',None),('POST',kind.kube.COLLECTION+'?dryRun=All',self.kubernetes.protected),('PATCH',kind.kube.TARGET+'?dryRun=All',{}),('DELETE',kind.kube.TARGET+'?dryRun=All',None)]:
            code,status=self.kubernetes.request('pod-observe',method,path,body);assert code==403 and 'cannot ' in status.get('message',''),(method,path,code,status)
        self.stand.script('postgres',f"CREATE ROLE {POD_LOGIN} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT pipeline_pod_witness TO {POD_LOGIN};GRANT pipeline_pod_controller TO opstore_controller;")
        self.stand.script('postgres',f"ALTER ROLE {POD_LOGIN} SET log_statement='all';")
        self.stand.script('release_template',f"INSERT INTO pipeline_admission.pod_principals SELECT '{POD_LOGIN}',oid,'witness','{m.ad.SCOPE_A}','{m.base.KEY}' FROM pg_roles WHERE rolname='{POD_LOGIN}';INSERT INTO pipeline_admission.pod_principals SELECT 'opstore_controller',oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='opstore_controller';")
        self.cert('pod-witness-db',POD_LOGIN,'clientAuth')
        hba=self.stand.script('postgres','SHOW hba_file;').strip();path=self.private/'pod-hba.conf'
        path.write_text('local all all trust\n'+''.join('hostssl all '+role+' 0.0.0.0/0 cert\n' for role in ('admit_authorizer_a','admit_intake_a','admit_guard_a',joined.EXECUTOR,'opstore_controller','opstore_witness',POD_LOGIN))+'host all all 0.0.0.0/0 reject\n')
        self.stand.run(['docker','cp',str(path),self.stand.name+':'+hba]);self.stand.script('postgres','SELECT pg_reload_conf();')
        self.pod_clients={};self.pod_heads={}
        for purpose,login in [('witness','pod_head_witness'),('controller','pod_head_controller')]:
            self.floor.sql(f"CREATE ROLE {login} LOGIN;GRANT aprime_policy_head_reader TO {login};")
            name='head-'+purpose;self.key(name)
            (self.private/(name+'.ext')).write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=clientAuth\n')
            self.openssl(['req','-new','-key','/sign/'+name+'.key','-out','/sign/'+name+'.csr','-subj','/CN='+login])
            self.openssl(['x509','-req','-in','/sign/'+name+'.csr','-CA','/sign/floor-ca.pem','-CAkey','/sign/floor-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/'+name+'.ext','-out','/sign/'+name+'.pem'])
            folder=self.temporary/('pod-'+purpose);folder.mkdir(mode=0o700);self.pod_clients[purpose]=folder
            head=self.temporary/('pod-head-'+purpose);head.mkdir(mode=0o700);self.pod_heads[purpose]=head
            for src,dest in [('floor-ca.pem','ca.pem'),(name+'.pem','db.pem'),(name+'.key','db.key')]:shutil.copyfile(self.private/src,head/dest)
            db='pod-witness-db' if purpose=='witness' else 'controller-db'
            for src,dest in [('ca.pem','ca.pem'),(db+'.pem','db.pem'),(db+'.key','db.key'),('witness-root.pem','root.pem')]:shutil.copyfile(self.private/src,folder/dest)
            (folder/'trust.json').write_bytes((self.out/'public/witness-trust.json').read_bytes())
            if purpose=='witness':
                for src,dest in [('pod-observe.pem','kube.pem'),('pod-observe.key','kube.key'),('kube-ca.pem','kube-ca.pem'),('witness-signing.key','signing.key')]:shutil.copyfile(self.private/src,folder/dest)
        self.run.checked_container([(ROOT,'/src',True),(ROOT/'tmp/security-tools/modcache','/modules',True),(ROOT/'tmp/security-tools/gocache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-pod-witness','./cmd/aprime-pod-inspect'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
        self.mark('new-Pod-protocol-separate-LOGIN-Kube-CSR-and-read-only-enrollment')

    def configure_pod(self,f,inputs):
        self.observation_work(f,inputs)
        r=self.records[f.aid];node=json.loads(self.kubernetes.kube('get','nodes','-o','json'))['items'][0]['metadata']['name']
        head=dict(ServiceID=r['bootstrap']['Policy']['Head']['ServiceID'],IncarnationID=r['bootstrap']['Policy']['Head']['IncarnationID'],EnrollmentID=r['enrollment'],PolicyID=r['doc']['PolicyID'],Revision=r['revision'],Digest=r['digest'])
        self.pod_expected=dict(Work=self.expected,NodeName=node,Head=head,Qualification=self.binding)
        for purpose,login in [('witness','pod_head_witness'),('controller','pod_head_controller')]:
            self.floor.sql(f"INSERT INTO policy_head_core.principals SELECT rolname,oid,'{r['enrollment']}','executor_policy_v2_reader' FROM pg_roles WHERE rolname='{login}';")
            base=json.loads((self.observation_clients[purpose]/'config.json').read_text())
            database=base['Database'];database['User']=POD_LOGIN if purpose=='witness' else 'opstore_controller'
            cfg=dict(Version='aprime-pod-process/v1',Purpose=purpose,NodeName=node,Scope=base['Scope'],TrustFile='/client/trust.json',TrustDigest=self.bundle,RootPublicKey='/client/root.pem',Database=database,Authority=copy.deepcopy(r['bootstrap']['Authority']),HeadPin=copy.deepcopy(r['bootstrap']['Policy']['Head']),Head=head,Qualification=dict(Anchor=self.platform_anchor,PublicKey=base64.b64encode(self.platform_public).decode(),Expected=dict(ControlDomainID=self.policy['authority']['controlDomainID'],Binding=self.binding,Spec=self.spec,SeparateKeys=dict(Release=common.digest(self.public),Artifact=common.digest(self.artifact_public),ExecutorPolicy=common.digest(self.policy_public),Witness=self.witness_key_digest,Outcome=self.unused['OutcomeKeyDigest'])),Envelope=base64.b64encode(self.qualification_blob).decode()))
            cfg['Authority']['User']=login
            if purpose=='witness':cfg.update(WitnessPrivateKey='/client/signing.key',Kubernetes=base['Kubernetes'])
            folder=self.pod_clients[purpose];(folder/'config.json').write_bytes(common.encoded(cfg));(folder/'retained.json').write_bytes(common.encoded(self.pod_expected))
            (self.out/'public'/('pod-'+f.aid+'-'+purpose+'-bootstrap.json')).write_bytes(common.encoded(dict(Config=cfg,Retained=self.pod_expected),True))
        self.pod_witness=f.c.connect(POD_LOGIN)

    def process_pod(self,purpose,binary,*args):
        command=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,
            '--mount',f'type=bind,src={self.pod_clients[purpose]},dst=/client,readonly','--mount',f'type=bind,src={self.pod_heads[purpose]},dst=/authority,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/'+binary,*args]
        result=self.run.command(command,timeout=40);self.pod_processes.append(dict(purpose=purpose,binary=binary,**result));return result

    def issue_pod(self,f):
        rid=str(uuid.uuid4());info=json.loads(f.c.controller.value(f"SELECT pipeline_api.issue_pod_observation('{rid}','{f.aid}','{self.expected['ResourceID']}','{m.base.KEY}',60000);"));assert info['RequestState']=='issued' and info['ContactCount']==0
        return rid

    def collect_pod(self,f,rid):
        run=self.process_pod('witness','aprime-pod-witness','/client/config.json','/client/retained.json',rid);assert run['exitCode']==0,run
        saved=json.loads(f.c.controller.value(f"SELECT pipeline_api.read_current_pod_observation('{f.aid}');"));assert saved['Receipt']['VerificationID']==json.loads(run['stdout'])['VerificationID']
        self.pod_proofs.append(saved);(self.out/'public'/('pod-proof-'+str(len(self.pod_proofs))+'.json')).write_bytes(common.encoded(saved,True));return saved

    def inspect_pod(self,state=None):
        run=self.process_pod('controller','aprime-pod-inspect','/client/config.json','/client/retained.json')
        if state:
            assert run['exitCode']==0,run;v=json.loads(run['stdout']);assert v['Profile']=='aprime/deployment-pod-owned-fields/v1' and v['DesiredState']==state and v['EffectHistory']=='unknown',v
        else:assert run['exitCode']==1 and not run['stdout'],run
        return run

    def pod_state(self,f,rid):
        value=json.loads(f.c.admin.value(f"SELECT jsonb_build_object('state',state,'contacts',contacts,'claim',claim_login,'answers',(SELECT count(*) FROM pipeline_admission.pod_answers WHERE request_id='{rid}')) FROM pipeline_admission.pod_requests WHERE request_id='{rid}';"));self.pod_states.append(value);return value

    def pod_events(self):
        # The base audit policy records its two original principals. Add this
        # explicit read-only actor to the policy before the first workload flow.
        text=self.kubernetes.kube('-n','kube-system','logs',json.loads(self.kubernetes.kube('-n','kube-system','get','pods','-l','component=kube-apiserver','-o','json'))['items'][0]['metadata']['name'])
        events=[]
        for line in text.splitlines():
            try:value=json.loads(line)
            except ValueError:continue
            if value.get('stage')=='ResponseComplete' and value.get('user',{}).get('username')==POD_USER and value.get('userAgent')=='aprime-pod-observation/v1':events.append(value)
        return events

    def ready(self):
        self.kubernetes.kube('-n',kind.kube.NAMESPACE,'rollout','status','deployment/'+kind.kube.NAME,'--timeout=60s')
        self.kubernetes.kube('-n',kind.kube.NAMESPACE,'wait','pod','-l','app='+kind.kube.NAME,'--for=condition=Ready','--timeout=60s')

    def start(self,label):
        f,inputs=self.flow(label);cfg,trust=self.configuration(f,inputs);run,result=self.invoke(cfg,trust);assert run['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==201,run
        self.ready();f.step('verifying',2);self.configure_pod(f,inputs);return f,inputs

    def cases(self):
        f,inputs=self.start('signed-Pod-reference')
        rid=self.issue_pod(f)
        previous_reads=len([e for e in self.kubernetes.audit() if e.get('userAgent')=='aprime-observation-witness/v1'])
        legacy=self.process_match('witness','/binary/aprime-witness-capture','/client/config.json',rid)
        assert legacy['exitCode']==1 and not legacy['stdout'] and self.pod_state(f,rid)==dict(state='issued',contacts=0,claim=None,answers=0) and len([e for e in self.kubernetes.audit() if e.get('userAgent')=='aprime-observation-witness/v1'])==previous_reads,legacy
        self.mark('legacy-Deployment-collector-refuses-new-Pod-request-before-Kubernetes')
        saved=self.collect_pod(f,rid);self.inspect_pod('fields_match')
        assert self.pod_state(f,rid)==dict(state='answered',contacts=8,claim=POD_LOGIN,answers=1)
        before=len(self.pod_events());run=self.process_pod('witness','aprime-pod-witness','/client/config.json','/client/retained.json',rid);assert run['exitCode']==1 and len(self.pod_events())==before,run
        self.mark('actual-eight-confirmed-GETs-signed-UID-linked-Pod-proof-and-no-nonce-replay')
        pending=self.issue_pod(f);self.inspect_pod()
        cfg_path=self.pod_clients['witness']/'config.json';cfg=json.loads(cfg_path.read_text());original=cfg_path.read_bytes()
        fault=self.temporary/'pod-commit-fault';fault.mkdir(mode=0o700)
        for src,dest in [('ca.pem','ca.pem'),('database.pem','database.pem'),('database.key','database.key'),('pod-witness-db.pem','db-client.pem'),('pod-witness-db.key','db-client.key')]:shutil.copyfile(self.private/src,fault/dest)
        proxy=ChargeCommitLoss(SimpleNamespace(private=fault,address=self.address,port=5432));cfg['Database'].update(Address='127.0.0.1',Port=proxy.port);cfg_path.write_bytes(common.encoded(cfg))
        before=len(self.pod_events())
        try:run=self.process_pod('witness','aprime-pod-witness','/client/config.json','/client/retained.json',pending)
        finally:proxy.close();cfg_path.write_bytes(original)
        assert proxy.committed.is_set() and not proxy.error,(proxy.error,run)
        assert run['exitCode']==1 and len(self.pod_events())==before and self.pod_state(f,pending)==dict(state='collecting',contacts=1,claim=POD_LOGIN,answers=0),run
        run=self.process_pod('witness','aprime-pod-witness','/client/config.json','/client/retained.json',pending);assert run['exitCode']==1 and len(self.pod_events())==before,run
        self.mark('actual-lost-contact-COMMIT-burns-one-charge-no-GET-and-no-resume')
        self.pod_witness.expect(f"SELECT pipeline_api.charge_pod_contact('{pending}',1);",'40001','ordinal CAS rejected','duplicate Pod contact accepted')
        definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.charge_pod_contact(uuid,bigint)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
        anchor="ordinal<>(info->>'ContactCount')::BIGINT+1";assert definition.count(anchor)==1
        f.c.admin.ok(definition.replace(anchor,'false'))
        try:
            try:self.pod_witness.expect(f"SELECT pipeline_api.charge_pod_contact('{pending}',1);",'40001','ordinal CAS rejected','duplicate-Pod-contact-was-accepted')
            except m.base.OracleFailure as error:
                assert str(error).startswith('duplicate-Pod-contact-was-accepted:') and 'got 00000:' in str(error),error
                self.sql_controls.append(dict(name='contact-CAS',detected=True,diagnostic=str(error)))
            else:raise AssertionError('contact-CAS removal did not expose duplicate charge')
        finally:f.c.admin.ok(definition)
        self.pod_witness.expect(f"SELECT pipeline_api.charge_pod_contact('{pending}',1);",'40001','ordinal CAS rejected','restored Pod charge CAS failed for another reason')
        for ordinal in range(2,9):self.pod_witness.value(f"SELECT pipeline_api.charge_pod_contact('{pending}',{ordinal});")
        self.pod_witness.expect(f"SELECT pipeline_api.charge_pod_contact('{pending}',9);",'40001','ordinal CAS rejected','Pod contact limit exceeded')
        self.mark('actual-contact-ordinal-CAS-and-eight-contact-limit')
        info=json.loads(self.pod_witness.value(f"SELECT pipeline_api.load_pod_observation('{pending}');"));message=json.loads(base64.b64decode(saved['Signed']['Payload']))
        identity=info['Challenge']['identity']
        for key in ('issuedAt','expiresAt'):identity[key]=dt.datetime.fromisoformat(identity[key].replace('Z','+00:00')).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.')+'Z'
        message['challenge']=dict(identity=identity,templateDigest=info['Challenge']['templateDigest'])
        payload=json.dumps(message,separators=(',',':')).encode();frame,_=self.dsse('application/vnd.aprime.pod-observation.v1+json',payload,'issuer');envelope=common.encoded(frame)
        self.pod_witness.value(f"SELECT pipeline_api.submit_pod_observation('{pending}','{uuid.uuid4()}',decode('{payload.hex()}','hex'),decode('{envelope.hex()}','hex'));")
        self.inspect_pod();self.mark('actual-Witness-DB-metadata-admission-cannot-forge-a-trusted-Pod-signature')
        self.collect_pod(f,self.issue_pod(f));self.inspect_pod('fields_match')
        self.mark('fresh-explicit-round-recovers-without-reusing-older-Pod-proof')
        self.sql_boundaries(f)
        pod_name=json.loads(self.kubernetes.kube('-n',kind.kube.NAMESPACE,'get','pods','-o','json'))['items'][0]['metadata']['name']
        self.kubernetes.kube('-n',kind.kube.NAMESPACE,'patch','pod',pod_name,'--type=json','-p',json.dumps([dict(op='add',path='/spec/tolerations/-',value=dict(key='example.invalid/unapproved',operator='Exists',effect='NoSchedule'))]))
        self.collect_pod(f,self.issue_pod(f));self.inspect_pod('differs');self.mark('actual-signed-Pod-default-expansion-is-not-a-match')
        self.kubernetes.kube('-n',kind.kube.NAMESPACE,'delete','pod',pod_name,'--wait=true');self.ready()
        self.collect_pod(f,self.issue_pod(f));self.inspect_pod('fields_match')
        self.mark('fresh-controller-recreated-Pod-restores-fields-with-new-UID-not-causality')
        before=len(self.pod_events());self.revoke(f);self.inspect_pod();rid=self.issue_pod(f)
        run=self.process_pod('witness','aprime-pod-witness','/client/config.json','/client/retained.json',rid)
        assert run['exitCode']==1 and len(self.pod_events())==before and self.pod_state(f,rid)==dict(state='collecting',contacts=0,claim=POD_LOGIN,answers=0),run
        self.mark('independent-head-revocation-refuses-saved-proof-and-new-GETs')
        self.kubernetes.absent()
        f,inputs=self.start('signed-Pod-key-revocation');self.collect_pod(f,self.issue_pod(f));self.inspect_pod('fields_match')
        security=f.c.connect('opstore_security');security.ok(f"SELECT pipeline_security.revoke_witness_key('{m.base.KEY}','revoked','Pod-owned-stand','fixture-operator');")
        self.inspect_pod();self.mark('actual-current-Witness-revocation-invalidates-signed-Pod-proof')
        self.runtime_events=self.pod_events();assert len(self.runtime_events)==40,len(self.runtime_events)
        creates=self.runtime_audit();assert len(creates)==2 and all(e['verb']=='create' and e['responseStatus']['code']==201 and e['user']['username']==kind.kube.MUTATE and e['requestURI']==kind.kube.COLLECTION+'?fieldManager=a-prime-executor' for e in creates),creates
        self.runtime_creates=creates
        assert all(e['verb'] in ('get','list') and e['responseStatus']['code']==200 and 'system:masters' not in e['user'].get('groups',[]) for e in self.runtime_events)
        assert f.c.admin.value('SELECT count(*) FROM pipeline_core.resource_bindings;')=='0'
        self.mark('actual-audit-forty-GETs-two-Creates-no-terminal-binding-or-outcome')

    def sql_boundaries(self,f):
        for name,scope in [('pod_other',m.ad.SCOPE_B),('pod_sibling',m.ad.SCOPE_A)]:
            self.stand.script('postgres',f"CREATE ROLE {name} LOGIN;GRANT pipeline_pod_witness TO {name};")
            f.c.admin.ok(f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'witness','{scope}','{m.base.KEY}' FROM pg_roles WHERE rolname='{name}';")
        other=f.c.connect('pod_other');sibling=f.c.connect('pod_sibling');rid=self.pod_proofs[-1]['Context']['Challenge']['identity']['requestId']
        other.expect(f"SELECT pipeline_api.load_pod_observation('{rid}');",'42501','scope denied','cross-scope Pod request readable')
        sibling.expect(f"SELECT pipeline_api.load_pod_observation('{rid}');",'42501','another LOGIN/OID','same-key sibling stole Pod claim')
        self.stand.script('postgres','CREATE ROLE pod_other_controller LOGIN;GRANT pipeline_pod_controller TO pod_other_controller;')
        f.c.admin.ok(f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_B}',NULL FROM pg_roles WHERE rolname='pod_other_controller';")
        foreign=f.c.connect('pod_other_controller');query=f"SELECT pipeline_api.read_current_pod_observation('{f.aid}');"
        foreign.expect(query,'42501','scope denied','foreign-Pod-proof-was-readable')
        definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_admission.pod_context(uuid,text)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
        anchor='AND p.scope_id=actor.scope_id';assert definition.count(anchor)==1
        f.c.admin.ok(definition.replace(anchor,''))
        try:
            try:foreign.expect(query,'42501','scope denied','foreign-Pod-proof-was-readable')
            except m.base.OracleFailure as error:
                assert str(error).startswith('foreign-Pod-proof-was-readable:') and 'got 00000:' in str(error),error
                self.sql_controls.append(dict(name='scope',detected=True,diagnostic=str(error)))
            else:raise AssertionError('scope removal did not expose foreign proof')
        finally:f.c.admin.ok(definition)
        foreign.expect(query,'42501','scope denied','restored Pod scope failed for another reason')
        assert json.loads(f.c.controller.value(query))['Receipt']['VerificationID']==self.pod_proofs[-1]['Receipt']['VerificationID']
        for role in (POD_LOGIN,'opstore_controller'):
            session=f.c.connect(role)
            for statement in ['SELECT * FROM pipeline_admission.pod_answers;','TRUNCATE pipeline_admission.pod_requests;','SET ROLE pipeline_owner;']:
                session.expect(statement,'42501','permission denied','Pod role obtained raw/owner capability')
        other.close();self.stand.script('postgres','DROP ROLE pod_other;CREATE ROLE pod_other LOGIN;GRANT pipeline_pod_witness TO pod_other;')
        other=f.c.connect('pod_other');other.expect('SELECT pipeline_api.pod_clock();','42501','LOGIN/OID/purpose denied','recreated Pod LOGIN inherited registration')
        f.c.admin.ok("UPDATE pipeline_admission.pod_principals SET role_oid='pod_other'::regrole::OID WHERE login='pod_other';")
        assert json.loads(other.value('SELECT pipeline_api.pod_clock();'))['StoreID']==joined.admission.STORE
        self.mark('actual-Pod-LOGIN-OID-scope-claim-owner-and-no-direct-table-ACL')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','kind','kubectl','cilium-manifest','oci-directory'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--kind-subnet',required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    def pins():
        paths=[p for name in ('cmd','internal','conformance','sql','scripts') for p in (ROOT/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        paths+=list(ROOT.glob('*.go'))+[ROOT/'go.mod',ROOT/'go.sum',ROOT/'k8s/jenkins/admission.json',ROOT/'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py',args.kind.resolve(),args.kubectl.resolve(),args.cilium_manifest.resolve()]
        return {str(p.resolve()):common.digest(p.read_bytes()) for p in sorted(set(paths))}
    report=dict(passed=False,cleanup=False,sourceDigests=pins(),terminalV2Enabled=False);suite=None;start=time.monotonic()
    try:
        private=ROOT/'tmp/security-runs';private.mkdir(mode=0o700,parents=True,exist_ok=True);assert private.stat().st_mode&0o777==0o700
        with tempfile.TemporaryDirectory(prefix='signed-pod-',dir=private) as tmp:
            suite=Suite(out,kind.qualified.GO,kind.qualified.PG,Path(tmp),'172.30.223.0/24',kind=args.kind,kubectl=args.kubectl,subnet=args.kind_subnet,manifest=args.cilium_manifest,oci=args.oci_directory)
            try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigests={p.name:common.digest(p.read_bytes()) for p in suite.binary.iterdir() if p.is_file()})
            finally:
                if suite.all_cases:
                    try:
                        report['finalPodRows']=json.loads(suite.all_cases[-1].admin.value("SELECT coalesce(json_agg(row_to_json(p)),'[]'::json) FROM pipeline_admission.pod_requests p;"))
                        report['allPodAudit']=suite.pod_events()
                    except Exception as error:report['diagnosticsUnavailable']=type(error).__name__
                report['cleanup']=suite.close() is True
    except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error))
    if suite:report.update(checks=suite.checks,processes=suite.processes,podProcesses=suite.pod_processes,podProofs=suite.pod_proofs,podStates=suite.pod_states,apiAudit=suite.runtime_events,runtimeCreates=getattr(suite,'runtime_creates',[]),sqlControls=suite.sql_controls,commands=suite.run.commands,authorityCommands=suite.floor.commands,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-start;report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_bytes(common.encoded(report,True));print('PASS: signed current Pod proof; terminal v2 remains closed' if report['passed'] else 'FAIL: signed Pod proof or mandatory condition');return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
