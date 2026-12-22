#!/usr/bin/env python3
"""Run real release/admission/Guard transactions on an owned Docker PostgreSQL.

Only a new output directory and cached ordinary images are accepted, never a
user DB endpoint. Runtime roles use separate mTLS key mounts. Signing keys stay
outside all runtime mounts. Existing SQL fixtures are metadata, not Kubernetes.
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
import subprocess
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
MIGRATION=ROOT/'sql/operationstore/014_release_context.sql'
CLUSTER='sha256:'+'c'*64
STORE='00000000-0000-0000-0000-000000000202'
ARTIFACT='sha256:'+'a'*64
BUNDLE='sha256:'+'b'*64


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


common=module('release_protocol',ROOT/'conformance/releaseauth/check.py')
m=module('release_sessions',ROOT/'conformance/operationstore/postgresql/attempt_sessions.py')
q,sql=m.q,m.sql


class Suite:
    """Own disposable DB, OpenSSL keys, separate client mounts and process logs.

    Complete context/policy is prepared independently by this fixture operator;
    no production service derives expected claims or public keys from its DB read.
    """
    # Registration lifetime is independent of short-lived release payloads.
    authority_validity = dt.timedelta(hours=1)

    def __init__(self,out,process_image,postgres_image,temporary,subnet):
        self.out,self.temporary=out,temporary
        self.run=common.Run(out,process_image)
        self.run.image=json.loads(self.run.require(['docker','image','inspect',process_image]))[0]['Id']
        pg=json.loads(self.run.require(['docker','image','inspect',postgres_image]))[0]
        self.postgres_image=pg['Id'];self.network='aprime-release-'+uuid.uuid4().hex[:12]
        self.network_created=False;self.checks=[];self.processes=[]
        self.private=temporary/'signer';self.private.mkdir(mode=0o700)
        self.binary=temporary/'binary';self.binary.mkdir()
        self.mount=[(self.private,'/sign',False)]
        suite=self
        class Stand(m.hygiene.Stand):
            """Specialize the disposable release-admission database setup and observe
            selected SQL calls through the harness.

            The suite can relate the worker's result to the database operations it
            actually performed.
            """
            def script(self,database,text):
                result=super().script(database,text)
                if 'INSERT INTO pipeline_core.cluster_identities' in text:
                    super().script(database,f"UPDATE pipeline_core.cluster_identities SET identity_digest='{CLUSTER}' WHERE cluster_identity_id='{m.ad.ei.binding.CLUSTER}';")
                return result
            def up(self):
                suite.run.require(['docker','network','create','--internal','--subnet',subnet,'--label',suite.run.label,suite.network]);suite.network_created=True
                self.created=True
                self.run(['docker','run','--pull=never','--detach','--name',self.name,'--network',suite.network,'--label',suite.run.label,
                    '-e','POSTGRES_HOST_AUTH_METHOD=reject','-e','POSTGRES_PASSWORD=unused-disposable-password',suite.postgres_image])
                deadline=time.monotonic()+45
                while time.monotonic()<deadline:
                    p=subprocess.run(['docker','exec',self.name,'pg_isready','-U','postgres'],capture_output=True)
                    logs=subprocess.run(['docker','logs',self.name],capture_output=True,text=True)
                    if p.returncode==0 and 'PostgreSQL init process complete' in logs.stdout+logs.stderr:break
                    time.sleep(.1)
                else:raise RuntimeError('owned PostgreSQL readiness timeout')
                self.version=self.script('postgres','SELECT version();').strip()
                assert 'PostgreSQL 18.' in self.version,self.version
        self.stand=Stand(out)

    def openssl(self,args):
        return self.run.checked_container(self.mount,['openssl',*args])

    def key(self,name):
        self.openssl(['genpkey','-algorithm','ED25519','-out','/sign/'+name+'.key'])

    def cert(self,name,cn,purpose):
        self.key(name)
        (self.private/(name+'.ext')).write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage='+purpose+'\nsubjectAltName=DNS:'+cn+'\n')
        self.openssl(['req','-new','-key','/sign/'+name+'.key','-out','/sign/'+name+'.csr','-subj','/CN='+cn])
        self.openssl(['x509','-req','-in','/sign/'+name+'.csr','-CA','/sign/ca.pem','-CAkey','/sign/ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/'+name+'.ext','-out','/sign/'+name+'.pem'])

    def setup(self,sql_source=None):
        distro=self.run.checked_container([],['cat','/etc/os-release']);assert 'alpine' not in distro.lower()
        self.versions={'go':self.run.checked_container([],['go','version']).strip(),'openssl':self.run.checked_container([],['openssl','version']).strip(),'os':distro,'processImage':self.run.image,'postgresImage':self.postgres_image}
        cache=self.temporary/'cache';cache.mkdir()
        print('Building real Go integration fixture in Docker',flush=True)
        self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(cache,'/cache',False),(self.binary,'/bin-out',False)],
            ['go','build','-buildvcs=false','-trimpath','-o','/bin-out/release-fixture','./conformance/releaseadmission/fixture'],
            env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
        self.key('ca');self.openssl(['req','-new','-x509','-key','/sign/ca.key','-out','/sign/ca.pem','-days','1','-subj','/CN=release-disposable-root','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign'])
        self.cert('database','db.fixture.test','serverAuth')
        for purpose in ('authorizer','intake','guard'):self.cert(purpose,'admit_'+purpose+'_a','clientAuth')
        self.key('issuer');self.openssl(['pkey','-in','/sign/issuer.key','-pubout','-outform','DER','-out','/sign/issuer.der'])
        self.openssl(['pkey','-in','/sign/database.key','-pubout','-outform','DER','-out','/sign/database.der'])
        der=(self.private/'issuer.der').read_bytes();assert der[:12]==bytes.fromhex('302a300506032b6570032100') and len(der)==44
        self.public=der[12:];self.key_digest=common.digest(self.public);self.db_pin=common.digest((self.private/'database.der').read_bytes())
        self.openssl(['pkey','-in','/sign/issuer.key','-pubout','-out','/sign/issuer-public.pem'])
        public=self.out/'public';public.mkdir()
        # Only this test issuer's PUBLIC KEY and public protocol requests leave
        # the disposable key directory. Runtime client certificates/keys never do.
        (public/'authority-public-key.txt').write_bytes((self.private/'issuer-public.pem').read_bytes())
        self.stand.up();self.versions['postgres']=self.stand.version
        print('Installing unchanged 001–013 and new 014 on owned PostgreSQL',flush=True)
        m.install(self.stand,'release_template',m.MIGRATION.read_text())
        self.stand.script('release_template',(ROOT/'sql/operationstore/013_observation_bytes.sql').read_text())
        # Direct and DEFAULT ACLs must not survive the move to owner-only helpers.
        self.stand.script('release_template',"GRANT USAGE ON SCHEMA pipeline_admission TO admit_intake_a; GRANT EXECUTE ON FUNCTION pipeline_api.admit_intent(jsonb,bigint) TO admit_intake_a; ALTER DEFAULT PRIVILEGES GRANT EXECUTE ON FUNCTIONS TO admit_worker_a; ALTER DEFAULT PRIVILEGES GRANT INSERT ON TABLES TO admit_worker_a;")
        self.stand.script('release_template',sql_source if sql_source is not None else MIGRATION.read_text())
        self.now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        stamp=common.stamp;before=stamp(self.now-dt.timedelta(hours=1));after=stamp(self.now+self.authority_validity)
        for suffix,scope,namespace,domain in [('a',m.ad.SCOPE_A,'test-ns','domain-a'),('b',m.ad.SCOPE_B,'other-ns','domain-b')]:
            self.stand.script('release_template',f"INSERT INTO pipeline_admission.release_domains VALUES('{scope}','{STORE}','{domain}','https://example.invalid/release-authorization/v1','example-spec/v1','[\"https://git.example.test/config\"]'); UPDATE pipeline_admission.release_roots SET bundle_digest='{BUNDLE}' WHERE scope_id='{scope}';")
        signer=m.scope.authority.SIGNER
        self.stand.script('release_template',f"UPDATE pipeline_security.signer_identities SET key_id='release-key',subject='release-bot',public_material_digest='{self.key_digest}',not_before='{before}',not_after='{after}' WHERE signer_id='{signer}';")
        self.policy=dict(store=dict(uuid=STORE,schemaVersion=1,canonicalizationVersion='canon-v1'),scopeID=m.ad.SCOPE_A,clusterIdentity=CLUSTER,namespace='test-ns',predicateType='https://example.invalid/release-authorization/v1',canonicalizationVersion='example-spec/v1',allowedConfigRepositories=['https://git.example.test/config'],bundleVersion=1,bundleDigest=BUNDLE,authority=dict(controlDomainID='domain-a',keyID='release-key',principal='release-bot',purpose='release_authority',status='active',trustEpoch=1,notBefore=before,notAfter=after,publicKeyDigest=self.key_digest))
        self.clients={}
        self.stand.run(['docker','exec',self.stand.name,'mkdir','-p','/tmp/release-tls'])
        for name in ('ca.pem','database.pem','database.key'):self.stand.run(['docker','cp',str(self.private/name),self.stand.name+':/tmp/release-tls/'+name])
        self.stand.run(['docker','exec',self.stand.name,'chown','-R','postgres:postgres','/tmp/release-tls'])
        self.stand.run(['docker','exec',self.stand.name,'chmod','600','/tmp/release-tls/database.key'])
        hba=self.stand.script('postgres','SHOW hba_file;').strip()
        (self.private/'pg_hba.conf').write_text('local all all trust\n'+''.join('hostssl all admit_'+p+'_a 0.0.0.0/0 cert\n' for p in ('authorizer','intake','guard'))+'host all all 0.0.0.0/0 reject\n')
        self.stand.run(['docker','cp',str(self.private/'pg_hba.conf'),self.stand.name+':'+hba])
        self.stand.script('postgres',"ALTER SYSTEM SET ssl='on'; ALTER SYSTEM SET ssl_cert_file='/tmp/release-tls/database.pem'; ALTER SYSTEM SET ssl_key_file='/tmp/release-tls/database.key'; ALTER SYSTEM SET ssl_ca_file='/tmp/release-tls/ca.pem'; SELECT pg_reload_conf();")
        networks=json.loads(self.stand.run(['docker','inspect','--format','{{json .NetworkSettings.Networks}}',self.stand.name]));self.address=networks[self.network]['IPAddress']
        for purpose in ('authorizer','intake','guard'):
            folder=self.temporary/purpose;folder.mkdir(mode=0o700)
            for source,dest in [('ca.pem','ca.pem'),(purpose+'.pem','db.pem'),(purpose+'.key','db.key')]:shutil.copyfile(self.private/source,folder/dest)
            self.clients[purpose]=folder
        self.case=m.base.Case(self.stand,'release_template','release-runtime')

    def input(self,expiry=None):
        doc=dict(intent_id=str(uuid.uuid4()),revision=1,stream='stream-'+uuid.uuid4().hex,request_key='request-'+uuid.uuid4().hex,principal='release-bot',transport='direct_mtls',name='app-'+uuid.uuid4().hex[:12],container='app',payload_digest='sha256:'+'d'*64,artifact_digest=ARTIFACT,authorization=str(uuid.uuid4()),policy='guard-policy-v1')
        body=b'{"spec":{"template":{"spec":{"containers":[{"name":"app","image":"example@sha256:abc"}]}}}}'
        expected=dict(controlDomainID='domain-a',canonicalizationVersion='example-spec/v1',predicateType=self.policy['predicateType'],artifactDigest=ARTIFACT,specDigest=doc['payload_digest'],clusterIdentity=CLUSTER,namespace='test-ns',resourceName='release',deploymentName=doc['name'],container='app',clientRequestID=doc['request_key'],sourceRevision='a'*40,authorizationLocator='locator-'+uuid.uuid4().hex,transportProfile='direct_mtls',allowedConfigRepositories=self.policy['allowedConfigRepositories'],trustEpoch=1)
        predicate={k:expected[k] for k in ('controlDomainID','canonicalizationVersion','specDigest','clusterIdentity','namespace','resourceName','deploymentName','container','clientRequestID','sourceRevision','authorizationLocator','transportProfile')}
        predicate.update(principal='release-bot',releaseAuthorityKeyID='release-key',intentRevision='b'*40,configRepository=self.policy['allowedConfigRepositories'][0],notAfter=expiry or common.stamp(self.now+dt.timedelta(minutes=11)),action='deploy')
        statement={'_type':common.STATEMENT_TYPE,'subject':[{'digest':{'sha256':'a'*64}}],'predicateType':self.policy['predicateType'],'predicate':predicate}
        material=self.sign(statement)
        return dict(Context={'Expected':expected,'Intent':doc},Template=base64.b64encode(body).decode(),Material=material),statement

    def sign(self,statement):
        payload=common.encoded(statement,True);kind=common.PAYLOAD_TYPE.encode();pae=b'DSSEv1 '+str(len(kind)).encode()+b' '+kind+b' '+str(len(payload)).encode()+b' '+payload
        (self.private/'message.pae').write_bytes(pae)
        self.openssl(['pkeyutl','-sign','-rawin','-inkey','/sign/issuer.key','-in','/sign/message.pae','-out','/sign/message.sig'])
        frame={'payloadType':common.PAYLOAD_TYPE,'payload':base64.b64encode(payload).decode(),'signatures':[{'keyid':'misleading-hint','sig':base64.b64encode((self.private/'message.sig').read_bytes()).decode()}]}
        return dict(Envelope=base64.b64encode(common.encoded(frame)).decode(),Payload=base64.b64encode(payload).decode(),PayloadDigest=common.digest(payload))

    def process(self,purpose,stage,inputs,success=True,reason=None,after_verify=None):
        cfg=copy.deepcopy(inputs);cfg.update(Stage=stage,Policy=self.policy,PublicKey=base64.b64encode(self.public).decode())
        public_request=copy.deepcopy(cfg)
        public_request['evidenceNote']='Operator-prepared synthetic intake/spec/observation metadata; exact release signature is real. Database TLS credentials are excluded.'
        (self.out/'public'/f'{len(self.processes):03d}-{purpose}-{stage}.json').write_bytes(common.encoded(public_request,True))
        cfg['Database']=dict(Address=self.address,Port=5432,Name=self.case.database,User='admit_'+purpose+'_a',Purpose=purpose,TLS=dict(CAFile='/client/ca.pem',CertificateFile='/client/db.pem',KeyFile='/client/db.key',ServerName='db.fixture.test',LeafSPKIDigest=self.db_pin))
        client='aprime-release-client-'+uuid.uuid4().hex[:12]
        folder=self.clients[purpose]
        argv=['docker','run','--rm','--pull=never','--name',client,'--label',self.run.label,'--network',self.network,'--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}',
            '--mount',f'type=bind,src={folder},dst=/client,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly']
        if after_verify:
            barrier=self.temporary/('barrier-'+uuid.uuid4().hex);barrier.mkdir(mode=0o700)
            cfg.update(AfterVerifySignal='/barrier/verified',ContinueFile='/barrier/continue')
            argv+=['--mount',f'type=bind,src={barrier},dst=/barrier']
        (folder/'config.json').write_bytes(common.encoded(cfg))
        argv += [self.run.image,'/binary/release-fixture','/client/config.json']
        try:
            if after_verify:
                process=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                try:
                    deadline=time.monotonic()+12
                    while not (barrier/'verified').exists():
                        assert process.poll() is None and time.monotonic()<deadline,'real crypto barrier not reached';time.sleep(.02)
                    assert (barrier/'verified').read_text()=='verified'
                    after_verify();(barrier/'continue').write_text('continue')
                    stdout,stderr=process.communicate(timeout=25)
                    result=dict(argv=argv,exitCode=process.returncode,stdout=stdout,stderr=stderr,realSignatureVerifiedBeforePolicyChange=True)
                    self.run.commands.append(result)
                finally:
                    if process.poll() is None:
                        self.run.command(['docker','rm','--force',client]);process.communicate(timeout=5)
            else:result=self.run.command(argv,timeout=40)
        except BaseException:
            self.run.command(['docker','rm','--force',client]);raise
        self.processes.append(dict(stage=stage,purpose=purpose,**result))
        if success is None:return result
        if success:
            assert result['exitCode']==0 and not result['stderr'],result
            receipt=json.loads(result['stdout']);assert receipt['ID'] and receipt['EnvelopeDigest'];return receipt
        assert result['exitCode']==1 and not result['stdout'],result
        if reason:assert reason in result['stderr'],result
        return result

    def prepared(self,inputs):
        c=self.case;f=m.Flow.__new__(m.Flow)
        f.c,f.legacy,f.kind,f.suffix=c,False,'create','a';f.grants={}
        f.sessions={p:c.connect('admit_'+p+'_a') for p in m.ad.PURPOSES}
        f.intake,f.planner,f.worker,f.observer,f.guard=(f.sessions[p] for p in m.ad.PURPOSES)
        f.coordinator=c.connect('admit_coordinator_a');f.doc=copy.deepcopy(inputs['Context']['Intent']);f.body=base64.b64decode(inputs['Template']);f.doc['template_hex']=f.body.hex()
        f.iid=f.doc['intent_id'];f.sid,f.osid,f.pid,f.aid,f.oid,f.gid=[str(uuid.uuid4()) for _ in range(6)]
        f.op=f.planner.value(sql('prepare_admitted_plan',f.iid,1,f.pid));f.issue(f.sid);f.issue(f.osid,'observer');f.append();f.digest=f.planner.value(sql('seal_admitted_plan',f.pid,1));f.create_effect();f.propose()
        f.observer.value(sql('observe_admitted_item',f.pid,0,f.osid,f.oid,'missing','trusted',600000))
        inputs['Guard']=dict(AttemptID=f.aid,ObservationID=f.oid,DecisionID=f.gid,Reason='policy:allow',TTLMillis=60000)
        return f

    def mark(self,name):self.checks.append(name);print(name+': PASS',flush=True)

    def raw_record(self,inputs):
        """Deliberately bypass Go as a stolen Authorizer DB credential could.

        These rows are explicitly forged metadata, never crypto acceptance. The
        following intake/Guard process must independently reject their bad bytes.
        """
        doc=copy.deepcopy(inputs['Context']['Intent']);doc['template_hex']=base64.b64decode(inputs['Template']).hex()
        material=inputs['Material'];payload=base64.b64decode(material['Payload']);envelope=base64.b64decode(material['Envelope'])
        expiry=json.loads(payload)['predicate']['notAfter']
        text="SELECT pipeline_api.record_contextual_release("+q(json.dumps(doc))+"::jsonb,"+q(json.dumps(inputs['Context']['Expected']))+"::jsonb,decode("+q(envelope.hex())+",'hex'),decode("+q(payload.hex())+",'hex'),"+q(material['PayloadDigest'])+","+q(json.dumps(self.policy))+"::jsonb,"+q(expiry)+");"
        self.case.connect('admit_authorizer_a').value(text)

    def raw_admit(self,inputs):
        self.case.connect('admit_intake_a').value('SELECT pipeline_api.admit_released_intent('+q(inputs['Context']['Intent']['authorization'])+',0,'+q(json.dumps(self.policy))+'::jsonb);')

    def no_record(self,inputs):
        auth=inputs['Context']['Intent']['authorization']
        assert self.case.admin.value(f"SELECT count(*) FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id='{auth}';")=='0'
        assert self.case.admin.value(f"SELECT count(*) FROM pipeline_admission.release_contexts WHERE authorization_id='{auth}';")=='0'

    def negative_crypto(self):
        inputs,statement=self.input()
        frame=json.loads(base64.b64decode(inputs['Material']['Envelope']));sig=bytearray(base64.b64decode(frame['signatures'][0]['sig']));sig[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(sig).decode();inputs['Material']['Envelope']=base64.b64encode(common.encoded(frame)).decode()
        self.process('authorizer','authorize',inputs,False,'signature or encoding rejected');self.no_record(inputs)
        self.mark('invalid-signature-authorizer-publishes-no-rows')
        self.raw_record(inputs)
        self.process('intake','admit',inputs,False,'signature or encoding rejected')
        iid=inputs['Context']['Intent']['intent_id'];assert self.case.admin.value(f"SELECT count(*) FROM pipeline_admission.intents WHERE intent_id='{iid}';")=='0'
        self.mark('forged-valid-metadata-does-not-pass-Go-intake')
        self.raw_admit(inputs)  # Explicit fault fixture; NOT a successful Go intake.
        f=self.prepared(inputs)
        self.process('guard','guard',inputs,False,'signature or encoding rejected')
        assert self.case.admin.value(f"SELECT count(*) FROM pipeline_audit.guard_decisions WHERE attempt_id='{f.aid}';")=='0'
        self.mark('forged-valid-metadata-does-not-pass-Go-Guard')
        inputs,statement=self.input();statement['predicate']['clientRequestID']='foreign-request';inputs['Material']=self.sign(statement)
        self.process('authorizer','authorize',inputs,False,'signed claims differ');self.no_record(inputs)
        self.mark('valid-foreign-signature-refused-before-authorization')

    def expiry_and_refusals(self):
        expiry=common.stamp(dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=12));flows=[]
        for verdict in ('deny','noop'):
            inputs,_=self.input(expiry)
            self.process('authorizer','authorize',inputs);self.process('intake','admit',inputs)
            flows.append((verdict,inputs,self.prepared(inputs)))
        deadline=time.monotonic()+20
        while self.case.admin.value('SELECT clock_timestamp()>='+q(expiry)+'::timestamptz;')!='t':
            assert time.monotonic()<deadline,'DB-clock expiry not observed';time.sleep(.05)
        for verdict,inputs,f in flows:
            self.process('guard','guard',inputs,False)
            assert self.case.admin.value(f"SELECT count(*) FROM pipeline_audit.guard_decisions WHERE attempt_id='{f.aid}';")=='0'
            f.guard.value(sql('record_admitted_guard',f.aid,f.oid,f.gid,verdict,'policy:'+verdict,60000))
            assert self.case.admin.value(f"SELECT decision FROM pipeline_audit.guard_decisions WHERE attempt_id='{f.aid}';")==verdict
        self.mark('expired-release-refuses-Allow-retains-Deny-NoOp')

    def key_change_at_marker(self):
        inputs,_=self.input();self.process('authorizer','authorize',inputs);self.process('intake','admit',inputs)
        f=self.prepared(inputs);self.process('guard','guard',inputs);f.step('reserved',0)
        signer=m.scope.authority.SIGNER
        self.case.admin.ok(f"UPDATE pipeline_security.signer_identities SET public_material_digest='sha256:{'f'*64}' WHERE signer_id='{signer}';")
        try:
            self.process('guard','guard',inputs,False,'current policy mismatch')
            f.worker.expect(sql('step_admitted_attempt',f.aid,1,'executing'),'23514','release context policy pin mismatch','marker accepted changed release key material')
            assert self.case.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")=='reserved|not_committed'
        finally:self.case.admin.ok(f"UPDATE pipeline_security.signer_identities SET public_material_digest='{self.key_digest}' WHERE signer_id='{signer}';")
        self.mark('current-key-material-rechecked-at-Guard-and-marker')

    def changed_admitted_template(self):
        inputs,_=self.input();self.process('authorizer','authorize',inputs);self.process('intake','admit',inputs)
        f=self.prepared(inputs)
        # Operator fault models a future writer/definer bug. Frozen context and
        # the signed original remain unchanged; no runtime UPDATE grant is given.
        self.case.admin.ok(f"ALTER TABLE pipeline_admission.intents DISABLE TRIGGER USER; UPDATE pipeline_admission.intents SET template=decode('666f726569676e','hex') WHERE intent_id='{f.iid}'; ALTER TABLE pipeline_admission.intents ENABLE TRIGGER USER;")
        result=self.process('guard','guard',inputs,success=None)
        if result['exitCode']==0:raise m.base.OracleFailure('Guard accepted changed admitted template')
        assert result['exitCode']==1 and not result['stdout'],result
        assert self.case.admin.value(f"SELECT count(*) FROM pipeline_audit.guard_decisions WHERE attempt_id='{f.aid}';")=='0'
        self.mark('Guard-checks-actual-admitted-template-against-frozen-context')

    def counts(self):
        tables=['pipeline_audit.evidence_objects','pipeline_security.artifact_signature_evidence','pipeline_security.artifact_authorizations','pipeline_admission.release_checks','pipeline_admission.release_contexts','pipeline_core.accepted_intents','pipeline_admission.intents','pipeline_admission.heads','pipeline_audit.guard_decisions','pipeline_admission.events']
        return {table:self.case.admin.value('SELECT count(*) FROM '+table+';') for table in tables}

    def policy_races(self):
        signer=m.scope.authority.SIGNER
        for stage,purpose in [('authorize','authorizer'),('admit','intake'),('guard','guard')]:
            inputs,_=self.input()
            if stage!='authorize':self.process('authorizer','authorize',inputs)
            if stage=='guard':self.process('intake','admit',inputs);self.prepared(inputs)
            before=self.counts()
            def change():self.case.admin.ok(f"UPDATE pipeline_security.signer_identities SET public_material_digest='sha256:{'f'*64}' WHERE signer_id='{signer}';")
            try:self.process(purpose,stage,inputs,False,'release admission store',after_verify=change)
            finally:self.case.admin.ok(f"UPDATE pipeline_security.signer_identities SET public_material_digest='{self.key_digest}' WHERE signer_id='{signer}';")
            assert before==self.counts(),'policy race left partial admission/check/Guard rows'
            self.mark('verified-then-'+stage+'-policy-change-rolls-back')

    def journal_fault(self):
        inputs,_=self.input();before=self.counts()
        self.case.admin.ok("CREATE FUNCTION pipeline_admission.fail_context_test() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$ BEGIN RAISE EXCEPTION 'injected context journal failure' USING ERRCODE='23514'; END $$; CREATE TRIGGER fail_context_test BEFORE INSERT ON pipeline_admission.release_contexts FOR EACH ROW EXECUTE FUNCTION pipeline_admission.fail_context_test();")
        try:self.process('authorizer','authorize',inputs,False,'release admission store')
        finally:self.case.admin.ok('DROP TRIGGER fail_context_test ON pipeline_admission.release_contexts; DROP FUNCTION pipeline_admission.fail_context_test();')
        assert before==self.counts(),'context journal fault left partial evidence/approval/check'
        self.mark('context-journal-failure-rolls-back-entire-authorization')

    def cases(self):
        c=self.case
        inputs,statement=self.input();auth=inputs['Context']['Intent']['authorization']
        first=self.process('authorizer','authorize',inputs);again=self.process('authorizer','authorize',inputs)
        assert first['ID']==again['ID']==auth
        self.mark('real-signature-authorizer-and-idempotent-context')
        changed=copy.deepcopy(inputs);changed['Template']=base64.b64encode(b'foreign template').decode()
        self.process('intake','admit',changed,False,'frozen context mismatch');self.mark('intake-refuses-changed-template')
        self.process('intake','admit',inputs);self.process('intake','admit',inputs)
        assert c.admin.value(f"SELECT count(*) FROM pipeline_admission.events WHERE intent_id='{inputs['Context']['Intent']['intent_id']}' AND kind='accepted';")=='1'
        self.mark('intake-consumes-frozen-context-once')
        f=self.prepared(inputs)
        changed=copy.deepcopy(inputs);changed['Context']['Expected']['authorizationLocator']='other'
        self.process('guard','guard',changed,False,'frozen context mismatch');self.mark('guard-refuses-independent-context-substitution')
        self.process('guard','guard',inputs);self.process('guard','guard',inputs)
        f.step('reserved',0);f.step('executing',1)
        assert c.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")=='executing|may_have_been_sent'
        self.mark('guard-reverifies-and-existing-reserve-marker-pass')
        for helper,login in [('pipeline_admission.admit_intent_before_context(jsonb,bigint)','admit_intake_a'),('pipeline_admission.record_release_before_context(uuid,text,bytea,bytea,bigint,text,timestamp with time zone)','admit_authorizer_a')]:
            assert c.admin.value(f"SELECT has_function_privilege('{login}','{helper}','EXECUTE');")=='f'
        assert c.admin.value("SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='pipeline_api' AND p.proname IN ('release_admission_policy','record_contextual_release','admit_released_intent','read_release_for_intake','read_release_for_guard','record_released_guard') AND has_function_privilege('admit_worker_a',p.oid,'EXECUTE');")=='0'
        c.connect('admit_guard_a').expect(sql('record_admitted_guard',f.aid,f.oid,f.gid,'allow','policy:allow',60000),'42501','contextual release Guard API required','legacy Allow bypassed context API')
        self.mark('legacy-direct-default-acl-bypasses-closed')
        c.connect('admit_intake_b').expect(sql('read_release_for_intake',auth),'23514','release context missing','foreign scope read saved release bytes')
        c.connect('admit_worker_a').expect(sql('read_release_for_intake',auth),'42501','permission denied','worker read intake release bytes')
        self.mark('saved-bytes-read-is-purpose-and-scope-bound')
        self.negative_crypto();self.expiry_and_refusals();self.key_change_at_marker();self.changed_admitted_template()
        self.policy_races();self.journal_fault()

    def close(self):
        # Case sessions are stopped by container removal; no nonexistent Case
        # lifecycle helper may prevent removal of the owned DB/network.
        clean=False
        try:
            try:
                if hasattr(self,'case'):self.case.dispose()
            finally:clean=self.stand.down()
        finally:
            if self.network_created:
                removed=self.run.command(['docker','network','rm',self.network]);clean=clean and removed['exitCode']==0
        return clean


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--process-image',default='golang:latest');parser.add_argument('--postgres-image',default='postgres:latest');parser.add_argument('--subnet',default='172.30.222.0/24',help='explicit unused private Docker /24; no automatic host-network fallback')
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    report={'passed':False};suite=None
    try:
        with tempfile.TemporaryDirectory(prefix='aprime-release-admission-') as temporary:
            suite=Suite(out,args.process_image,args.postgres_image,Path(temporary),args.subnet)
            try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,checks=suite.checks,binaryDigest=common.digest((suite.binary/'release-fixture').read_bytes()))
            finally:report['cleanup']=suite.close()
    except Exception as error:
        report.update(error=type(error).__name__+': '+str(error));raise
    finally:
        if suite:
            report.update(checks=suite.checks,commands=suite.run.commands,processes=suite.processes,sqlCommands=suite.stand.commands)
        report['passed']=report.get('passed',False) and report.get('cleanup',False)
        (out/'report.json').write_bytes(common.encoded(report,True))
    if report.get('passed') is not True or report.get('cleanup') is not True:
     print('FAIL: mandatory checks or cleanup did not pass',flush=True)
     return 1
    print(f"PASS: {len(report['checks'])} integration cases; cleanup={report['cleanup']}",flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
