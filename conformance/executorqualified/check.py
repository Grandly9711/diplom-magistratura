#!/usr/bin/env python3
"""Real 001-023 admission/Guard/PEP + independent read-only head + loopback mTLS.

Two owned PostgreSQL instances/CA/credentials/storage are distinct. Platform facts
and qualification issuer are explicit fixtures, not Kubernetes conformance or a
production qualification publisher. Runtime gets only its own public/client files.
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
import time
from types import SimpleNamespace
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
legacy=module('qualified_joined',ROOT/'conformance/executorjoin/check.py')
authority=module('qualified_head_stand',ROOT/'conformance/checkpointfloor/stand.py')
sqlbase=module('qualified_head_sessions',ROOT/'conformance/operationstore/postgresql/check.py')
common=legacy.common
PROFILE='aprime/deployment-template-bytes/v2'
SCHEMA='sha256:b0d8adac5f4948949efaab7e7b0113496b9556eda3e6c878daf8fe03100884e7'
GO='sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'
PG='sha256:8bca9649e52d948114ccc8164b55b7ab26b64e729893e420114bb5c87bf7c7cc'


class Suite(legacy.Suite):
    """Reuse unchanged production producer APIs; add a separately owned authority."""
    Session=sqlbase.Session
    digest=staticmethod(common.digest)
    def __init__(self,*args):
        super().__init__(*args)
        self.tmp=self.temporary
        self.p=SimpleNamespace(private=self.private,postgres_image=self.postgres_image,key=self.key,openssl=self.openssl)
        self.floor=authority.Stand(self);self.authority_ready=False;self.records={};self.sql_controls=[]
        original=self.run.container
        def container(mounts,args,**options):
            prepared=[]
            for source,target,readonly in mounts:
                if target=='/modules':source=ROOT/'tmp/security-tools/modcache'
                elif target=='/cache':source=ROOT/'tmp/security-tools/gocache'
                prepared.append((source,target,readonly))
            return original(prepared,args,**options)
        self.run.container=container

    def key_public(self,name):
        self.key(name);self.openssl(['pkey','-in','/sign/'+name+'.key','-pubout','-outform','DER','-out','/sign/'+name+'.der'])
        public=(self.private/(name+'.der')).read_bytes()[12:]
        assert len(public)==32
        return public

    def sign_document(self,document,kind,key):
        payload=common.encoded(document,True);kind=kind.encode();pae=b'DSSEv1 '+str(len(kind)).encode()+b' '+kind+b' '+str(len(payload)).encode()+b' '+payload
        (self.private/'qualified.pae').write_bytes(pae)
        self.openssl(['pkeyutl','-sign','-rawin','-inkey','/sign/'+key+'.key','-in','/sign/qualified.pae','-out','/sign/qualified.sig'])
        envelope=common.encoded(dict(payloadType=kind.decode(),payload=base64.b64encode(payload).decode(),signatures=[dict(keyid='untrusted-hint',sig=base64.b64encode((self.private/'qualified.sig').read_bytes()).decode())]))
        return envelope,common.digest(payload)

    def setup(self):
        super().setup()
        for path in sorted((ROOT/'sql/operationstore').glob('*.sql')):
            if int(path.name.split('_')[0])>=16:self.stand.script('release_template',path.read_text())
        self.policy['canonicalizationVersion']=PROFILE
        self.stand.script('release_template',f"UPDATE pipeline_admission.release_domains SET spec_version='{PROFILE}' WHERE scope_id='{legacy.m.ad.SCOPE_A}';")
        self.policy_public=self.key_public('policy-root-v2');self.platform_public=self.key_public('platform-root-v2')
        witness=self.key_public('unused-witness-root');outcome=self.key_public('unused-outcome-root')
        self.floor.setup();self.authority_ready=True
        self.floor.sql((ROOT/'sql/policyhead/001_current_capsule.sql').read_text())
        self.floor.sql(f"REVOKE aprime_floor_writer FROM {authority.WRITER},{authority.INTRUDER};REVOKE aprime_floor_recovery FROM {authority.RECOVERY};GRANT aprime_policy_head_reader TO {authority.WRITER},{authority.INTRUDER};INSERT INTO policy_head_core.identity VALUES(true,1,'{authority.SERVICE}','{authority.INCARNATION}');")
        self.authority_client=self.floor.credentials('qualified','writer')
        self.run.checked_container([(ROOT,'/src',True),(ROOT/'tmp/security-tools/modcache','/modules',True),(ROOT/'tmp/security-tools/gocache','/cache',False),(self.binary,'/bin-out',False)],
            ['go','build','-buildvcs=false','-trimpath','-o','/bin-out/executor-v2','./cmd/aprime-executor-v2'],
            env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
        seed=self.input();e=seed['Context']['Expected'];target=dict(clusterIdentity=e['clusterIdentity'],endpointDigest=common.digest(self.endpoint.encode()),caDigest=common.digest((self.client/'ca.pem').read_bytes()),leafSPKIDigest=self.api_pin,namespace=e['namespace'],namespaceUID='10000000-0000-0000-0000-000000000001',deployment=e['deploymentName'],container=e['container'],ownerAnnotation='example.invalid/owner',ownerRef=legacy.m.ad.OWNER,serviceAccount='app-runtime',serviceAccountUID='20000000-0000-0000-0000-000000000001',image='registry.example.test/app@'+e['artifactDigest'],artifactDigest=e['artifactDigest'])
        h=lambda c:'sha256:'+c*64
        self.spec=dict(profile=PROFILE,schemaDigest=SCHEMA,policyVersion='loopback-fixture-1',target=target,
            platform=dict(kubernetesVersion='loopback-fixture',runtimeName='fixture',runtimeVersion='1',cniName='fixture',cniVersion='1',psaLevel='restricted',psaVersion='v1.37',deploymentAdmissionDigest=h('1'),podAdmissionDigest=h('2'),networkPolicyDigest=h('3'),quotaDigest=h('4'),serviceAccountPolicyDigest=h('5'),runtimePolicyDigest=h('6'),evidenceDigest=h('7')))
        now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0);stamp=common.stamp
        self.platform_anchor=dict(ControlDomainID=e['controlDomainID'],KeyID='platform-root-v2',Principal='fixture-platform-issuer',Purpose='platform_qualification',Status='active',TrustEpoch=1,PublicKeyDigest=common.digest(self.platform_public),NotBefore=stamp(now-dt.timedelta(minutes=1)),NotAfter=stamp(now+self.authority_validity))
        self.qualification=dict(version='aprime-platform-qualification/v1',qualificationID='qualified-loopback-profile',controlDomainID=e['controlDomainID'],authorityKeyID='platform-root-v2',principal='fixture-platform-issuer',trustEpoch=1,revision=1,issuedAt=stamp(now-dt.timedelta(seconds=1)),expiresAt=stamp(now+dt.timedelta(seconds=90)),active=True,spec=self.spec)
        self.qualification_blob,self.qualification_digest=self.sign_document(self.qualification,'application/vnd.aprime.platform-qualification.v1+json','platform-root-v2')
        self.binding=dict(qualificationID=self.qualification['qualificationID'],revision=1,payloadDigest=self.qualification_digest)
        raw=(self.binding['qualificationID']+'\0'+str(self.binding['revision'])+'\0'+self.binding['payloadDigest']).encode()
        self.qualification_ref='aprime-platform-qualification/v1:'+common.digest(raw)
        self.unused=dict(WitnessKeyDigest=common.digest(witness),OutcomeKeyDigest=common.digest(outcome))
        self.stand.script('release_template',f"UPDATE aprime_gate.gates SET profile_ref='{PROFILE}',qualification_ref='{self.qualification_ref}';")

    def input(self):
        value=super().input();statement=json.loads(base64.b64decode(value['Material']['Payload']));e=value['Context']['Expected']
        body=json.loads((ROOT/'internal/aprime/adapters/executorcodec/testdata/create-v2.json').read_text())
        body['metadata'].update(name=e['deploymentName'],namespace=e['namespace'],annotations={'example.invalid/owner':legacy.m.ad.OWNER})
        body['spec']['selector']['matchLabels']={'app':e['deploymentName']};body['spec']['template']['metadata']['labels']={'app':e['deploymentName']}
        body['spec']['template']['spec']['containers'][0].update(name=e['container'],image='registry.example.test/app@'+e['artifactDigest'])
        raw=common.encoded(body);value['Template']=base64.b64encode(raw).decode()
        value['Context']['Intent']['payload_digest']=e['specDigest']=common.digest(raw)
        e['canonicalizationVersion']=PROFILE;statement['predicate'].update(specDigest=e['specDigest'],canonicalizationVersion=PROFILE)
        value['Material']=self.sign(statement)
        return value

    def configuration(self,f,inputs,commit=True):
        cfg,trust=super().configuration(f,inputs,commit)
        trust['Policy'].update(ProfileRef=PROFILE,QualificationRef=self.qualification_ref)
        now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0);stamp=common.stamp
        expiry=min(now+dt.timedelta(seconds=30),dt.datetime.fromisoformat(self.qualification['expiresAt']))
        doc=dict(Version='aprime-executor-policy/v2',PolicyID='policy:'+f.aid,ControlDomainID=self.policy['authority']['controlDomainID'],AuthorityKeyID='policy-root-v2',Principal='fixture-policy-issuer',TrustEpoch=1,Revision=1,IssuedAt=stamp(now-dt.timedelta(seconds=1)),ExpiresAt=stamp(expiry),Active=True,Command=copy.deepcopy(cfg['Expected']['Command']),BodyDigest=common.digest(base64.b64decode(cfg['Template'])),CADigest=self.spec['target']['caDigest'],ServerName=cfg['KubernetesTLS']['ServerName'],Policy=dict(Value=trust['Policy'],ReleasePublicKey=trust['ReleasePublicKey'],ArtifactPublicKey=trust['ArtifactPublicKey']),Qualification=self.binding,QualificationEnvelope=base64.b64encode(self.qualification_blob).decode(),PlatformRoot=dict(KeyID=self.platform_anchor['KeyID'],PublicKeyDigest=self.platform_anchor['PublicKeyDigest'],TrustEpoch=1))
        blob,digest=self.sign_document(doc,'application/vnd.aprime.executor-policy.v2+json','policy-root-v2')
        enrollment=str(uuid.uuid4());pin=dict(ServiceID=authority.SERVICE,IncarnationID=authority.INCARNATION,EnrollmentID=enrollment,PolicyID=doc['PolicyID'],MinimumRevision=1,MinimumDigest=digest)
        self.floor.sql(f"INSERT INTO policy_head_core.enrollments VALUES('{enrollment}','{doc['PolicyID']}');INSERT INTO policy_head_core.history(enrollment_id,revision,payload_digest,active) VALUES('{enrollment}',1,'{digest}',true);INSERT INTO policy_head_core.heads VALUES('{enrollment}',1);INSERT INTO policy_head_core.principals SELECT rolname,oid,'{enrollment}','executor_policy_v2_reader' FROM pg_roles WHERE rolname='{authority.WRITER}';")
        anchor=dict(PolicyID=doc['PolicyID'],ControlDomainID=doc['ControlDomainID'],KeyID='policy-root-v2',Principal='fixture-policy-issuer',Purpose='executor_policy',Status='active',TrustEpoch=1,PublicKey=base64.b64encode(self.policy_public).decode(),NotBefore=self.platform_anchor['NotBefore'],NotAfter=self.platform_anchor['NotAfter'])
        platform=copy.deepcopy(self.platform_anchor)
        # The application Anchor omits key bytes on JSON wire. The driving
        # config has a separately trusted explicit key, never from the capsule.
        policy=dict(PolicyFile='/client/capsule.json',Anchor=anchor,Head=pin,PlatformAnchor=platform,ExpectedPlatform=self.spec,**self.unused)
        bootstrap=dict(Version='aprime-executor/v2',Policy=policy,PlatformPublicKey=base64.b64encode(self.platform_public).decode(),Session=cfg['Expected']['Command']['Session'],Kubernetes=dict(Endpoint=cfg['Endpoint'],TLS=cfg['KubernetesTLS']),Database=cfg['Database'],Authority=dict(Address=self.floor.address,Port=self.floor.port,Name='floor',User=authority.WRITER,TLS=dict(CAFile='/authority/ca.pem',CertificateFile='/authority/db.pem',KeyFile='/authority/db.key',ServerName='floor.fixture.test',LeafSPKIDigest=self.floor.pin)))
        self.records[f.aid]=dict(doc=doc,blob=blob,bootstrap=bootstrap,enrollment=enrollment,digest=digest,revision=1)
        return cfg,trust

    def invoke(self,cfg,trust):
        r=self.records[cfg['Expected']['Command']['AttemptID']]
        request=dict(Expected=cfg['Expected'],Template=cfg['Template'],MarkerVersion=cfg.get('CommitMarkerVersion',0))
        (self.client/'bootstrap.json').write_bytes(common.encoded(r['bootstrap']));(self.client/'request.json').write_bytes(common.encoded(request));(self.client/'capsule.json').write_bytes(r['blob'])
        (self.out/'public'/f'qualified-{len(self.processes):03d}.json').write_bytes(common.encoded(dict(Bootstrap=r['bootstrap'],Request=request,Capsule=base64.b64encode(r['blob']).decode()),True))
        command=['docker','run','--rm','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,
            '--mount',f'type=bind,src={self.client},dst=/client,readonly','--mount',f'type=bind,src={self.authority_client},dst=/authority,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/executor-v2','/client/bootstrap.json','/client/request.json']
        result=self.run.command(command,timeout=45);self.processes.append(dict(stage='qualified-executor',**result))
        return result,json.loads(result['stdout']) if result['stdout'] else None

    def revoke(self,f):
        r=self.records[f.aid]
        self.floor.sql(f"SELECT policy_head_api.publish('{r['enrollment']}',{r['revision']},'{r['digest']}','{r['digest']}',false);")
        r['revision']+=1

    def cases(self):
        f,inputs=self.flow('qualified-create');cfg,trust=self.configuration(f,inputs);before=len(self.hits)
        run,result=self.invoke(cfg,trust)
        assert run['exitCode']==0 and result['UseCommitted'] and result['Response']['StatusCode']==201 and len(self.hits)==before+1,run
        state=self.state(f);assert state['uses']==['unused','use_authorized'] and state['holds']==1 and state['operation']=='indeterminate' and state['dispatch']=='may_have_been_sent' and state['reservations']==['consumed','consumed'],state
        assert self.hits[-1]['bodyDigest']==common.digest(base64.b64decode(cfg['Template']))
        run,result=self.invoke(cfg,trust);assert run['exitCode']==1 and len(self.hits)==before+1 and self.state(f)==state,run
        self.mark('real-001-023-admission-Guard-marker-consume-qualified-v2-frozen-POST-and-no-replay')
        f,inputs=self.flow('independent-revocation');cfg,trust=self.configuration(f,inputs);before=len(self.hits);accepts=len(self.tls_accepts)
        self.handshake_hook=lambda:self.revoke(f)
        try:run,result=self.invoke(cfg,trust)
        finally:self.handshake_hook=None
        assert run['exitCode']==1 and result['UseCommitted'] and len(self.hits)==before and len(self.tls_accepts)==accepts+1,run
        state=self.state(f);assert state['uses']==['unused','use_authorized'] and state['holds']==1 and state['reservations']==['consumed','consumed'],state
        self.mark('actual-independent-head-revocation-after-completed-TLS-burns-use-and-refuses-HTTP')
        run,result=self.invoke(cfg,trust)
        assert run['exitCode']==1 and not result['UseCommitted'] and len(self.hits)==before and self.state(f)==state,run
        self.mark('fresh-process-with-restored-local-capsule-config-cannot-roll-back-independent-head')
        f,inputs=self.flow('lost-head-read-COMMIT');cfg,trust=self.configuration(f,inputs);r=self.records[f.aid];before=len(self.hits);state=self.state(f)
        proxy_dir=self.temporary/'head-read-fault';proxy_dir.mkdir(mode=0o700)
        for src,dest in [('floor-ca.pem','ca.pem'),('floor-db.pem','database.pem'),('floor-db.key','database.key'),('floor-writer.pem','db-client.pem'),('floor-writer.key','db-client.key')]:shutil.copyfile(self.private/src,proxy_dir/dest)
        proxy=legacy.CommitLoss(SimpleNamespace(private=proxy_dir,address=self.floor.address,port=self.floor.port))
        r['bootstrap']['Authority'].update(Address='127.0.0.1',Port=proxy.port)
        try:run,result=self.invoke(cfg,trust)
        finally:proxy.close()
        assert proxy.committed.is_set() and not proxy.error,(proxy.error,run)
        assert run['exitCode']==1 and result and not result['UseCommitted'] and len(self.hits)==before and self.state(f)==state,run
        self.mark('actual-lost-current-head-read-COMMIT-withholds-result-before-marker-and-spend')
        for fault in ('policy-signature','platform-signature','foreign-command','old-policy','foreign-policy-head'):
            f,inputs=self.flow(fault);cfg,trust=self.configuration(f,inputs);r=self.records[f.aid];before=len(self.hits)
            if fault=='foreign-command':cfg['Expected']['Command']['CommandRef']='foreign'
            elif fault=='old-policy':r['blob']=common.encoded(dict(Version='aprime-executor-policy/v1'))
            elif fault=='foreign-policy-head':r['bootstrap']['Policy']['Head']['IncarnationID']=str(uuid.uuid4())
            else:
                if fault=='platform-signature':
                    blob=base64.b64decode(r['doc']['QualificationEnvelope']);frame=json.loads(blob);signature=bytearray(base64.b64decode(frame['signatures'][0]['sig']));signature[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(signature).decode();r['doc']['QualificationEnvelope']=base64.b64encode(common.encoded(frame)).decode()
                    # Correct policy signature/current exact head, bad INNER signature.
                    r['doc']['Revision']=2
                    r['blob'],new=self.sign_document(r['doc'],'application/vnd.aprime.executor-policy.v2+json','policy-root-v2')
                    self.floor.sql(f"SELECT policy_head_api.publish('{r['enrollment']}',1,'{r['digest']}','{new}',true);")
                    r.update(revision=2,digest=new)
                else:
                    frame=json.loads(r['blob']);signature=bytearray(base64.b64decode(frame['signatures'][0]['sig']));signature[0]^=1;frame['signatures'][0]['sig']=base64.b64encode(signature).decode();r['blob']=common.encoded(frame)
            run,result=self.invoke(cfg,trust)
            assert run['exitCode']==1 and result and not result['UseCommitted'] and len(self.hits)==before and self.state(f)['uses'] is None,run
            self.mark('actual-'+fault+'-refused-before-marker-consume-and-target-TLS')
        self.head_acl_controls()

    def head_acl_controls(self):
        """Real LOGIN/OID/scope/CAS denials, with two semantic removal controls."""
        aid,bid=str(uuid.uuid4()),str(uuid.uuid4());ha='sha256:'+'a'*64;hb='sha256:'+'b'*64
        for eid,policy,who in [(aid,'acl-a',authority.WRITER),(bid,'acl-b',authority.INTRUDER)]:
            self.floor.sql(f"INSERT INTO policy_head_core.enrollments VALUES('{eid}','{policy}');INSERT INTO policy_head_core.history(enrollment_id,revision,payload_digest,active) VALUES('{eid}',1,'{ha}',true);INSERT INTO policy_head_core.heads VALUES('{eid}',1);INSERT INTO policy_head_core.principals SELECT rolname,oid,'{eid}','executor_policy_v2_reader' FROM pg_roles WHERE rolname='{who}';")
        a,b=self.floor.session(authority.WRITER),self.floor.session(authority.INTRUDER)
        query=lambda eid,policy:f"SELECT row_to_json(h) FROM policy_head_api.current_head('{authority.SERVICE}','{authority.INCARNATION}','{eid}','{policy}') h;"
        qa,qb=query(aid,'acl-a'),query(bid,'acl-b')
        assert json.loads(a.value(qa))['revision']==1 and json.loads(b.value(qb))['revision']==1
        a.expect(qb,'42501','principal scope rejected','policy-head-foreign-enrollment-was-readable')
        b.expect(qa,'42501','principal scope rejected','policy-head-reverse-enrollment-was-readable')
        a.ok('SET ROLE aprime_policy_head_reader;');a.expect(qb,'42501','principal scope rejected','SET ROLE replaced actual LOGIN scope');a.ok('RESET ROLE;')
        for statement in [f"SELECT policy_head_api.publish('{aid}',1,'{ha}','{hb}',true);",'SELECT * FROM policy_head_core.heads;',f"INSERT INTO policy_head_core.enrollments VALUES('{uuid.uuid4()}','self-enrolled');",'TRUNCATE policy_head_core.history;','SET ROLE aprime_policy_head_owner;']:
            a.expect(statement,'42501','permission denied','reader obtained publisher/data/owner authority')
        # An accidental direct EXECUTE grant must still not replace actual
        # publisher identity inside the SECURITY DEFINER function.
        self.floor.sql(f"GRANT EXECUTE ON FUNCTION policy_head_api.publish(uuid,bigint,text,text,boolean) TO {authority.WRITER};")
        try:a.expect(f"SELECT policy_head_api.publish('{aid}',1,'{ha}','{hb}',true);",'42501','trusted policy head publisher required','direct EXECUTE substituted publisher identity')
        finally:self.floor.sql(f"REVOKE EXECUTE ON FUNCTION policy_head_api.publish(uuid,bigint,text,text,boolean) FROM {authority.WRITER};")
        a.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;');a.expect(qa,'25001','primary READ COMMITTED','stale reader transaction accepted');a.ok('ROLLBACK;')
        a.expect(query(aid,'wrong-policy'),'23514','identity/enrollment unavailable','foreign policy label accepted')
        # Dropped/recreated LOGIN with the same name/group/certificate subject is
        # not the registered OID. Explicit operator re-enrollment restores it.
        b.close();self.floor.sql(f"DROP ROLE {authority.INTRUDER};CREATE ROLE {authority.INTRUDER} LOGIN;GRANT aprime_policy_head_reader TO {authority.INTRUDER};")
        b=self.floor.session(authority.INTRUDER);b.expect(qb,'42501','principal scope rejected','recreated OID inherited enrollment')
        self.floor.sql(f"UPDATE policy_head_core.principals SET login_oid='{authority.INTRUDER}'::regrole::oid WHERE login_name='{authority.INTRUDER}';")
        assert json.loads(b.value(qb))['revision']==1
        owner=self.floor.session('postgres')
        owner.expect(f"SELECT policy_head_api.publish('{aid}',1,'{hb}','{hb}',true);",'23514','CAS rejected','wrong prior digest published')
        assert owner.value(f"SELECT policy_head_api.publish('{aid}',1,'{ha}','{hb}',true);")=='2'
        owner.expect(f"SELECT policy_head_api.publish('{aid}',1,'{ha}','{ha}',true);",'23514','CAS rejected','old revision published')
        assert json.loads(a.value(qa))['revision']==2
        self.mark('actual-read-only-LOGIN-OID-enrollment-primary-RC-and-owner-only-monotonic-CAS')
        definition=self.floor.sql("SELECT pg_get_functiondef('policy_head_api.current_head(uuid,uuid,uuid,text)'::regprocedure);").rstrip().rstrip(';')+';'
        anchor='AND p.enrollment_id=wanted_enrollment';assert definition.count(anchor)==1
        try:
            self.floor.sql(definition.replace(anchor,''))
            try:a.expect(qb,'42501','principal scope rejected','policy-head-foreign-enrollment-was-readable')
            except sqlbase.OracleFailure as error:
                assert 'policy-head-foreign-enrollment-was-readable' in str(error);self.sql_controls.append(dict(name='foreign-enrollment',detected=True,diagnostic=str(error)))
            else:raise RuntimeError('scope removal did not expose foreign head')
        finally:self.floor.sql(definition)
        a.expect(qb,'42501','principal scope rejected','restored head scope rejected for wrong reason')
        assert json.loads(a.value(qa))['revision']==2
        self.mark('head-scope-GREEN-named-RED-restored-GREEN')
        definition=self.floor.sql("SELECT pg_get_functiondef('policy_head_api.publish(uuid,bigint,text,text,boolean)'::regprocedure);").rstrip().rstrip(';')+';'
        anchor='previous.payload_digest IS DISTINCT FROM old_digest';assert definition.count(anchor)==1
        owner.ok('BEGIN;');owner.ok(definition.replace(anchor,'false'))
        try:
            try:owner.expect(f"SELECT policy_head_api.publish('{aid}',2,'{ha}','{ha}',false);",'23514','CAS rejected','policy-head-stale-digest-CAS-was-accepted')
            except sqlbase.OracleFailure as error:
                assert 'policy-head-stale-digest-CAS-was-accepted' in str(error);self.sql_controls.append(dict(name='digest-CAS',detected=True,diagnostic=str(error)))
            else:raise RuntimeError('CAS removal did not expose stale publication')
        finally:owner.ok('ROLLBACK;')
        owner.expect(f"SELECT policy_head_api.publish('{aid}',2,'{ha}','{ha}',false);",'23514','CAS rejected','restored CAS rejected for wrong reason')
        assert json.loads(a.value(qa))['revision']==2
        self.mark('head-CAS-GREEN-named-RED-transaction-restored-GREEN')

    def close(self):
        clean=True
        try:clean=self.floor.close() is True
        finally:clean=super().close() is True and clean
        return clean


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    def pins():
        files=[p for name in ('cmd','internal','conformance','sql','scripts') for p in (ROOT/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]+list(ROOT.glob('*.go'))+[ROOT/'go.mod',ROOT/'go.sum']
        return {str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in sorted(set(files))}
    report=dict(passed=False,cleanup=False,sourceDigests=pins());suite=None;start=time.monotonic()
    try:
        private=ROOT/'tmp/security-runs';private.mkdir(mode=0o700,parents=True,exist_ok=True);assert private.stat().st_mode&0o777==0o700
        with tempfile.TemporaryDirectory(prefix='executor-qualified-',dir=private) as tmp:
            suite=Suite(out,GO,PG,Path(tmp),'172.30.223.0/24')
            try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigest=common.digest((suite.binary/'executor-v2').read_bytes()))
            finally:report['cleanup']=suite.close() is True
    except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error))
    if suite:report.update(checks=suite.checks,processes=suite.processes,hits=suite.hits,tlsAccepts=suite.tls_accepts,stateReads=suite.state_reads,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases],authorityCommands=suite.floor.commands,authoritySQL=suite.floor.transcript,sqlControls=suite.sql_controls,commands=suite.run.commands)
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-start
    report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_bytes(common.encoded(report,True))
    print('PASS: qualified v2 dual-root/independent-head/real PG/loopback mTLS' if report['passed'] else 'FAIL: qualified v2 or mandatory condition')
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
