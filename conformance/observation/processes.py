"""Actual separate Go processes over mTLS PostgreSQL and a labelled fake API.

This fixture never substitutes for kind/audit/RBAC evidence. Fixture PKI and
operator trust keys are generated offline with OpenSSL and removed on cleanup.
Runtime containers mount separate private directories; no tool/image is pulled.
"""
import base64
import datetime
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import threading
import uuid


def digest(data):return 'sha256:'+hashlib.sha256(data).hexdigest()
def pae(kind,payload):
    b=kind.encode();return b'DSSEv1 '+str(len(b)).encode()+b' '+b+b' '+str(len(payload)).encode()+b' '+payload

def execute(command, data=None):
    p=subprocess.run(command,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
    if p.returncode:raise RuntimeError('fixture command failed: '+str(command[:3])+': '+p.stderr.decode()[-1000:])
    return p.stdout

class PKI:
    """Owned one-run authority; keys live only in the disposable secret directory."""
    def __init__(self,path):
        self.path=path;path.mkdir(mode=0o700)
        self.key('ca')
        execute(['openssl','req','-new','-x509','-key',str(path/'ca.key'),'-out',str(path/'ca.pem'),'-days','1','-subj','/CN=observation-fixture-root','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign'])
    def key(self,name):
        path=self.path/(name+'.key');execute(['openssl','genpkey','-algorithm','ED25519','-out',str(path)]);path.chmod(0o600);return path
    def certificate(self,name,cn,purpose):
        key=self.key(name);csr=self.path/(name+'.csr');cert=self.path/(name+'.pem');ext=self.path/(name+'.ext')
        ext.write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage='+purpose+'\nsubjectAltName=DNS:'+cn+'\n')
        execute(['openssl','req','-new','-key',str(key),'-out',str(csr),'-subj','/CN='+cn])
        execute(['openssl','x509','-req','-in',str(csr),'-CA',str(self.path/'ca.pem'),'-CAkey',str(self.path/'ca.key'),'-set_serial',str(uuid.uuid4().int),'-days','1','-extfile',str(ext),'-out',str(cert)])
        return cert,key
    def public_der(self,name):return execute(['openssl','pkey','-in',str(self.path/(name+'.key')),'-pubout','-outform','DER'])


def run(c,stand,m,out,root,image,kind=None):
    """Run isolated Witness/checker binaries in a preflight-frozen local image.

    The caller supplies the image ID, owned DB and optional owned kind stand.
    Failed process checks raise; cleanup removes this run's private key mounts.
    """
    secret=out/'private-runtime';secret.mkdir(mode=0o700)
    pki=PKI(secret/'pki');server=None;thread=None;runtime_case=None;record={'api':'owned fake HTTPS API; NOT kind','checks':[]}
    try:
        pki.certificate('api','api.fixture.test','serverAuth');pki.certificate('database','db.fixture.test','serverAuth')
        pki.certificate('observe','observation-witness','clientAuth')
        pki.certificate('witness-db','opstore_witness','clientAuth');pki.certificate('controller-db','opstore_controller','clientAuth')
        pki.key('signing');pki.key('operator')
        public=pki.public_der('signing')[-32:]
        execute(['openssl','pkey','-in',str(pki.path/'operator.key'),'-pubout','-out',str(pki.path/'operator.pem')])
        now=datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
        stamp=lambda dt:dt.isoformat().replace('+00:00','Z')
        doc={'version':'aprime-witness-trust/v1','keyId':m.base.KEY,'purpose':'observation_witness','publicKey':base64.b64encode(public).decode(),'epoch':1,'notBefore':stamp(now-datetime.timedelta(minutes=5)),'notAfter':stamp(now+datetime.timedelta(hours=1))}
        payload=json.dumps(doc,separators=(',',':')).encode();trust_type='application/vnd.aprime.witness-trust.v1+json'
        frame=pki.path/'trust.pae';frame.write_bytes(pae(trust_type,payload))
        signature=execute(['openssl','pkeyutl','-sign','-rawin','-inkey',str(pki.path/'operator.key'),'-in',str(frame)])
        trust=json.dumps({'payloadType':trust_type,'payload':base64.b64encode(payload).decode(),'signatures':[{'keyid':'operator','sig':base64.b64encode(signature).decode()}]},separators=(',',':')).encode()
        (pki.path/'trust.json').write_bytes(trust)
        class API(http.server.BaseHTTPRequestHandler):
            """Supply the local Kubernetes GET response used by the witness processes.

            The fixture records incoming requests so transport observations can be
            compared with what the witness submitted.
            """
            def do_GET(self):
                if self.path!='/apis/apps/v1/namespaces/test-ns/deployments/test-app':self.send_error(400);return
                record['uris'].append(self.path)
                if record['presence']=='present':
                    value={'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':'test-app','namespace':'test-ns','uid':'preexisting-incarnation','resourceVersion':'42-opaque','generation':1,'creationTimestamp':stamp(now-datetime.timedelta(hours=1)),'managedFields':[{'manager':'fixture-operator'}]}};status=200
                else:value={'apiVersion':'v1','kind':'Status','reason':'NotFound','code':404,'details':{'name':'test-app','group':'apps','kind':'deployments'}};status=404
                body=json.dumps(value,separators=(',',':')).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            def log_message(self,*args):pass
        record.update(uris=[],presence='present')
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),API)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_3;ctx.load_cert_chain(str(pki.path/'api.pem'),str(pki.path/'api.key'));ctx.load_verify_locations(str(pki.path/'ca.pem'));ctx.verify_mode=ssl.CERT_REQUIRED
        server.socket=ctx.wrap_socket(server.socket,server_side=True);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        endpoint='https://127.0.0.1:'+str(server.server_port);api_pin=digest(pki.public_der('api'));api_name='api.fixture.test'
        shutil.copyfile(pki.path/'ca.pem',pki.path/'kube-ca.pem')
        if kind:
            endpoint,api_pin,api_name=kind.up(pki);record['api']='owned kind API';server.shutdown();server.server_close();server=None
        db_pin=digest(pki.public_der('database'));bundle=digest(trust)
        stand.bootstrap_pins=(digest(endpoint.encode()),api_pin)
        try:
            m.install(stand,'runtime_template',m.MIGRATION.read_text())
            stand.script('runtime_template',(root/'sql/operationstore/013_observation_bytes.sql').read_text())
        finally:del stand.bootstrap_pins
        runtime_case=m.base.Case(stand,'runtime_template','actual-runtime');c=runtime_case
        c.admin.ok(f"UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest='{bundle}'; UPDATE pipeline_security.witness_keys SET public_material_digest='{digest(public)}' WHERE witness_key_id='{m.base.KEY}';")
        c.admin.ok(f"INSERT INTO pipeline_admission.observation_principals SELECT 'opstore_witness',oid,'witness','{m.ad.SCOPE_A}','{m.base.KEY}' FROM pg_roles WHERE rolname='opstore_witness'; INSERT INTO pipeline_admission.observation_principals SELECT 'opstore_controller',oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='opstore_controller';")
        stand.run(['docker','exec',stand.name,'mkdir','-p','/tmp/observation-tls'])
        for name in ['ca.pem','database.pem','database.key']:stand.run(['docker','cp',str(pki.path/name),stand.name+':/tmp/observation-tls/'+name])
        stand.run(['docker','exec',stand.name,'chown','-R','postgres:postgres','/tmp/observation-tls'])
        stand.run(['docker','exec',stand.name,'chmod','600','/tmp/observation-tls/database.key'])
        hba=stand.script('postgres','SHOW hba_file;').strip();local_hba=secret/'pg_hba.conf';local_hba.write_text('local all all trust\nhostssl all opstore_witness 0.0.0.0/0 cert\nhostssl all opstore_controller 0.0.0.0/0 cert\nhost all all 0.0.0.0/0 reject\n')
        stand.run(['docker','cp',str(local_hba),stand.name+':'+hba])
        stand.script('postgres',"ALTER SYSTEM SET ssl='on';\nALTER SYSTEM SET ssl_cert_file='/tmp/observation-tls/database.pem';\nALTER SYSTEM SET ssl_key_file='/tmp/observation-tls/database.key';\nALTER SYSTEM SET ssl_ca_file='/tmp/observation-tls/ca.pem';\nSELECT pg_reload_conf();")
        ports=json.loads(stand.run(['docker','inspect',stand.name]))[0]['NetworkSettings']['Ports']['5432/tcp'];port=int(ports[0]['HostPort'])
        store_id=c.admin.value('SELECT store_uuid FROM pipeline_core.store_metadata;');cluster=m.ad.ei.binding.CLUSTER
        binary=out/'bin';binary.mkdir();env=dict(os.environ,GOTOOLCHAIN='local',GOPROXY='off',GOSUMDB='off',GOMODCACHE='/tmp/aprime-pg-modcache',GOCACHE=str(root/'tmp/go-cache'),CGO_ENABLED='0')
        for name in ['aprime-witness','aprime-observation-check']:
            result=subprocess.run(['/usr/local/go/bin/go','build','-trimpath','-o',str(binary/name),'./cmd/'+name],cwd=root,env=env,capture_output=True,text=True,timeout=120)
            if result.returncode:raise RuntimeError('offline runtime build failed: '+result.stderr)
        def tls_options(cert,key,pin,name,ca='ca.pem'):return dict(CAFile='/run/client/'+ca,CertificateFile='/run/client/'+cert,KeyFile='/run/client/'+key,ServerName=name,LeafSPKIDigest=pin)
        configs={}
        for purpose,db in [('witness','witness-db'),('controller','controller-db')]:
            folder=secret/purpose;folder.mkdir(mode=0o700)
            for source,dest in [('ca.pem','ca.pem'),('operator.pem','operator.pem'),('trust.json','trust.json'),(db+'.pem','db.pem'),(db+'.key','db.key')]:shutil.copyfile(pki.path/source,folder/dest)
            cfg=dict(Purpose=purpose,Scope=dict(StoreID=store_id,ClusterID=cluster,Namespace='test-ns',Deployment='test-app',Container='app',EndpointDigest=digest(endpoint.encode()),LeafSPKIDigest=api_pin),TrustFile='/run/client/trust.json',TrustDigest=bundle,RootPublicKey='/run/client/operator.pem',Database=dict(Address='127.0.0.1',Port=port,Name=c.database,User='opstore_'+purpose,TLS=tls_options('db.pem','db.key',db_pin,'db.fixture.test')))
            if purpose=='witness':
                for source,dest in [('observe.pem','kube.pem'),('observe.key','kube.key'),('signing.key','signing.key'),('kube-ca.pem','kube-ca.pem')]:shutil.copyfile(pki.path/source,folder/dest)
                cfg.update(WitnessPrivateKey='/run/client/signing.key',Kubernetes=dict(Endpoint=endpoint,TLS=tls_options('kube.pem','kube.key',api_pin,api_name,'kube-ca.pem')))
            for path in folder.iterdir():path.chmod(0o600)
            (folder/'config.json').write_text(json.dumps(cfg));configs[purpose]=folder
        def container(purpose,command,success=True):
            cmd=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',str(os.getuid())+':'+str(os.getgid()),'--mount','type=bind,src='+str(configs[purpose])+',dst=/run/client,readonly','--mount','type=bind,src='+str(binary)+',dst=/opt/aprime,readonly',image,*command]
            result=subprocess.run(cmd,capture_output=True,text=True,timeout=45);record.setdefault('processes',[]).append({'purpose':purpose,'command':command,'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
            if success and result.returncode:raise RuntimeError('runtime process refused: '+result.stderr)
            return result
        record['runtime_image_id']=image
        record['runtime_go_version']=container('controller',['go','version']).stdout.strip()
        denied=container('controller',['sh','-c','cat /run/client/signing.key'],False);assert denied.returncode!=0,'Controller read Witness signing key';record['checks'].append('Controller cannot read Witness key in separate mount')
        f=m.Flow(c);f.dispatch();f.step('verifying',2);resource=c.admin.value(f"SELECT resource_id FROM pipeline_core.effects WHERE effect_id='{f.eid}';")
        for presence in ['present','absent']:
            record['presence']=presence
            if kind:kind.set_presence(presence)
            request=str(uuid.uuid4());c.controller.value(f"SELECT nonce FROM pipeline_api.issue_observation_request('{request}','{f.aid}','{resource}','deployment-read-v1','aprime-observation/v1',60000);")
            reply=container('witness',['/opt/aprime/aprime-witness','--config','/run/client/config.json','--request',request]);receipt=json.loads(reply.stdout);vid=receipt['VerificationID']
            raw=json.loads(c.controller.value(f"SELECT pipeline_api.read_signed_observation('{vid}');"));signed_payload=base64.b64decode(raw['payload']);envelope=json.loads(base64.b64decode(raw['envelope']));signature=base64.b64decode(envelope['signatures'][0]['sig'])
            frame=secret/'observation.pae';frame.write_bytes(pae(envelope['payloadType'],signed_payload));sigfile=secret/'observation.sig';sigfile.write_bytes(signature)
            execute(['openssl','pkey','-in',str(pki.path/'signing.key'),'-pubout','-out',str(secret/'witness.pub')])
            execute(['openssl','pkeyutl','-verify','-pubin','-inkey',str(secret/'witness.pub'),'-rawin','-in',str(frame),'-sigfile',str(sigfile)])
            reply=container('controller',['/opt/aprime/aprime-observation-check','--config','/run/client/config.json','--verification',vid]);assert json.loads(reply.stdout)['signatureStatus']=='valid'
            assert c.admin.value(f"SELECT result FROM pipeline_audit.evidence_signature_checks WHERE verification_id='{vid}';")=='valid'
            assert raw['verdict']==('unavailable' if presence=='present' else 'currently_absent')
            c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{vid}');",'23514','collection-only' if presence=='absent' else 'supported final verdict','runtime collection finalized')
            record['checks'].append(presence+': Go collect, saved bytes, OpenSSL, Go check, terminal proof refused')
        pki.key('controller-signing')
        for fault in ['controller-key','payload-type','changed-signature']:
            request=str(uuid.uuid4());nonce=c.controller.value(f"SELECT nonce FROM pipeline_api.issue_observation_request('{request}','{f.aid}','{resource}','deployment-read-v1','aprime-observation/v1',60000);")
            message=json.loads(signed_payload);old_request=message['challenge']['requestId'];old_nonce=message['challenge']['nonce']
            # Preserve the accepted Go canonical byte order/time encoding. Only
            # fixed ASCII UUID/nonce values change; these cases must fail in the
            # cryptographic port, before any later context-comparison refusal.
            bad_payload=signed_payload.replace(old_request.encode(),request.encode()).replace(old_nonce.encode(),nonce.encode())
            payload_type='application/vnd.aprime.observation.v1+json' if fault!='payload-type' else 'application/vnd.aprime.controller.v1+json'
            frame=secret/'invalid.pae';frame.write_bytes(pae(payload_type,bad_payload))
            signing='controller-signing' if fault=='controller-key' else 'signing'
            bad_signature=execute(['openssl','pkeyutl','-sign','-rawin','-inkey',str(pki.path/(signing+'.key')),'-in',str(frame)])
            if fault=='changed-signature':bad_signature=bytes([bad_signature[0]^1])+bad_signature[1:]
            bad_envelope=json.dumps({'payloadType':payload_type,'payload':base64.b64encode(bad_payload).decode(),'signatures':[{'keyid':m.base.KEY,'sig':base64.b64encode(bad_signature).decode()}]},separators=(',',':')).encode()
            proof,evidence=str(uuid.uuid4()),str(uuid.uuid4())
            args=[request,m.base.KEY,proof,evidence,nonce,'absent','','',raw['actualDigest']]
            c.witness.value('SELECT pipeline_api.submit_signed_observation('+','.join(m.q(v) for v in args)+",clock_timestamp(),decode('"+bad_payload.hex()+"','hex'),decode('"+bad_envelope.hex()+"','hex'),"+m.q(digest(bad_signature))+');')
            reply=container('controller',['/opt/aprime/aprime-observation-check','--config','/run/client/config.json','--verification',proof],False)
            assert reply.returncode==1 and json.loads(reply.stdout)['signatureStatus']=='invalid'
            assert c.admin.value(f"SELECT result||'|'||failure_reason FROM pipeline_audit.evidence_signature_checks WHERE verification_id='{proof}';")=='invalid|signature or encoding rejected'
            c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{proof}');",'23514','no current valid signature check','invalid cryptographic evidence finalized')
            record['checks'].append(fault+': actual Go check records invalid; finalizer refuses')
        assert c.admin.value(f"SELECT state FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")=='verifying'
        record['checks'].append('Attempt remains verifying; no desired match or no-effect claim')
        if kind:record['kind']=kind.audit()
        (out/'process-report.json').write_text(json.dumps(record,indent=2))
        return record
    finally:
        cleanup_error=None
        if kind:
            try:kind.close()
            except Exception as error:cleanup_error=error
        if runtime_case:
            runtime_case.dispose();(out/'runtime-sql-transcript.json').write_text(json.dumps(runtime_case.transcript,indent=2))
        if server:server.shutdown();server.server_close()
        if thread:thread.join(timeout=5)
        shutil.rmtree(secret)
        record['private_files_removed']=not secret.exists()
        if cleanup_error:record['cleanup_error']=str(cleanup_error)
        (out/'process-report.json').write_text(json.dumps(record,indent=2))
        if cleanup_error:raise cleanup_error
