#!/usr/bin/env python3
"""Owned Executor v2/Pod terminal -> rooted v2 unsigned payload freeze.

Actual separate DB/head credentials and crypto; no KMS or publication port.
Wrong-key DB succeeded and byte-poisoned SQL payloads remain explicitly untrusted.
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
import subprocess
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
terminal=module('pod_outcome_terminal',ROOT/'conformance/podfinalization/check.py')
fault=module('pod_outcome_fault',Path(__file__).with_name('fault.py'))
common,kind,joined,m,q=terminal.common,terminal.kind,terminal.joined,terminal.m,terminal.q
LOGIN='pod_outcome';SECURITY='pod_outcome_security'
AUTHORITY='00000000-0000-0000-0000-00000000fc01';KEY='00000000-0000-0000-0000-00000000fc02'
PREDICATE='https://example.invalid/aprime/verified-outcome/present-pod/v2'


class Suite(terminal.Suite):
    """Separate actual outcome reader/writer and head LOGIN, public roots only."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.outcome_processes=[];self.outcome_races=[];self.policies=[];self.frozen=[];self.outcome_controls=[];self.outcome_states=[]

    def setup(self):
        super().setup()
        self.stand.script('postgres',f"CREATE ROLE {LOGIN} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT pipeline_pod_controller,pipeline_pod_outcome TO {LOGIN};CREATE ROLE {SECURITY} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT pipeline_outcome_security TO {SECURITY};")
        self.stand.script('release_template',f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='{LOGIN}';INSERT INTO pipeline_admission.outcome_security_principals SELECT rolname,oid,'{m.ad.SCOPE_A}' FROM pg_roles WHERE rolname='{SECURITY}';")
        self.cert('pod-outcome-db',LOGIN,'clientAuth')
        hba=self.stand.script('postgres','SHOW hba_file;').strip();path=self.private/'outcome-hba.conf'
        roles=['admit_authorizer_a','admit_intake_a','admit_guard_a',joined.EXECUTOR,'opstore_controller','opstore_witness',terminal.selected.pod.POD_LOGIN,terminal.selected.LOGIN,terminal.LOGIN,LOGIN]
        path.write_text('local all all trust\n'+''.join('hostssl all '+r+' 0.0.0.0/0 cert\n' for r in roles)+'host all all 0.0.0.0/0 reject\n')
        self.stand.run(['docker','cp',str(path),self.stand.name+':'+hba]);self.stand.script('postgres','SELECT pg_reload_conf();')
        self.key('pod-outcome-root');self.openssl(['pkey','-in','/sign/pod-outcome-root.key','-pubout','-out','/sign/pod-outcome-root.pem']);self.openssl(['pkey','-in','/sign/pod-outcome-root.key','-pubout','-outform','DER','-out','/sign/pod-outcome-root.der'])
        self.outcome_root=(self.private/'pod-outcome-root.der').read_bytes()[12:];assert len(self.outcome_root)==32
        self.openssl(['genpkey','-algorithm','EC','-pkeyopt','ec_paramgen_curve:P-256','-out','/sign/pod-outcome-key.key']);self.openssl(['pkey','-in','/sign/pod-outcome-key.key','-pubout','-outform','DER','-out','/sign/pod-outcome-key.der']);self.spki=(self.private/'pod-outcome-key.der').read_bytes()
        self.outcome_client=self.temporary/'outcome';self.outcome_client.mkdir(mode=0o700)
        for src,dest in [('ca.pem','ca.pem'),('pod-outcome-db.pem','db.pem'),('pod-outcome-db.key','db.key'),('witness-root.pem','root.pem'),('pod-outcome-root.pem','outcome-root.pem')]:shutil.copyfile(self.private/src,self.outcome_client/dest)
        (self.outcome_client/'trust.json').write_bytes((self.out/'public/witness-trust.json').read_bytes());shutil.copyfile(self.private/'pod-outcome-root.pem',self.out/'public/outcome-root.pem')
        self.floor.sql('CREATE ROLE pod_head_outcome LOGIN;GRANT aprime_policy_head_reader TO pod_head_outcome;')
        self.key('head-outcome');(self.private/'head-outcome.ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=clientAuth\n')
        self.openssl(['req','-new','-key','/sign/head-outcome.key','-out','/sign/head-outcome.csr','-subj','/CN=pod_head_outcome']);self.openssl(['x509','-req','-in','/sign/head-outcome.csr','-CA','/sign/floor-ca.pem','-CAkey','/sign/floor-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/head-outcome.ext','-out','/sign/head-outcome.pem'])
        self.outcome_head=self.temporary/'outcome-head';self.outcome_head.mkdir(mode=0o700)
        for src,dest in [('floor-ca.pem','ca.pem'),('head-outcome.pem','db.pem'),('head-outcome.key','db.key')]:shutil.copyfile(self.private/src,self.outcome_head/dest)
        self.run.checked_container([(ROOT,'/src',True),(ROOT/'tmp/security-tools/modcache','/modules',True),(ROOT/'tmp/security-tools/gocache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-pod-outcome-prepare','./cmd/aprime-pod-outcome-freeze','./cmd/aprime-pod-outcome-read','./conformance/podoutcome/fixture'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
        self.mark('separate-v2-outcome-LOGIN-head-credential-and-public-root-no-KMS-mount')

    def configure_pod(self,f,inputs):
        super().configure_pod(f,inputs);self.current_case=f;r=self.records[f.aid]
        self.floor.sql(f"INSERT INTO policy_head_core.principals SELECT rolname,oid,'{r['enrollment']}','executor_policy_v2_reader' FROM pg_roles WHERE rolname='pod_head_outcome';")
        cfg=json.loads((self.final_client/'config.json').read_text());cfg['Database']['User']=LOGIN;cfg['Authority']['User']='pod_head_outcome';cfg['Qualification']['Expected']['SeparateKeys']['Outcome']=common.digest(self.outcome_root)
        (self.outcome_client/'config.json').write_bytes(common.encoded(cfg));(self.outcome_client/'retained.json').write_bytes(common.encoded(self.pod_expected));self.outcome_login=f.c.connect(LOGIN)
        (self.out/'public'/('outcome-'+f.aid+'-bootstrap.json')).write_bytes(common.encoded(dict(Config=cfg,Retained=self.pod_expected),True))

    def command_outcome(self,binary,*args):
        return ['docker','run','--rm','-i','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,'--mount',f'type=bind,src={self.outcome_client},dst=/client,readonly','--mount',f'type=bind,src={self.outcome_head},dst=/authority,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/'+binary,*args]

    def authority_policy(self,revision=1,epoch=9,status='active'):
        scope=json.loads((self.outcome_client/'config.json').read_text())['Scope'];now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        return dict(version='aprime-outcome-authority/v2',authorityID=AUTHORITY,controlDomainID='domain-a',scopeID=m.ad.SCOPE_A,scope=scope,purpose='outcome_attestation',status=status,epoch=epoch,revision=revision,keyID=KEY,keyRef='kms://owned-fixture/pod-outcome/versions/1',algorithm='ecdsa-p256-sha256-asn1-der',publicKeySPKI=base64.b64encode(self.spki).decode(),publicKeyDigest=common.digest(self.spki),predicateType=PREDICATE,issuedAt=common.stamp(now-dt.timedelta(seconds=1)),notBefore=common.stamp(now-dt.timedelta(hours=1)),notAfter=common.stamp(now+dt.timedelta(minutes=30)))

    def install_sql(self,doc,frame,previous):
        return f"SELECT pipeline_api.set_pod_outcome_authority({previous},{q(json.dumps(doc))}::jsonb,decode('{frame.hex()}','hex'),'{common.digest(self.outcome_root)}');"

    def install(self,f,doc,key='pod-outcome-root'):
        frame,_=self.dsse('application/vnd.aprime.outcome-authority.v2+json',json.dumps(doc,separators=(',',':')).encode(),key);frame=common.encoded(frame)
        assert f.c.connect(SECURITY).value(self.install_sql(doc,frame,doc['revision']-1))==str(doc['revision']);self.policies.append(dict(database=f.c.name,policy=copy.deepcopy(doc),envelope=base64.b64encode(frame).decode(),bundleDigest=common.digest(frame)))
        now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        cfg=dict(Version='aprime-pod-outcome-process/v2',ObservationFile='/client/config.json',Authority=dict(File='/client/outcome-authority.json',RootPublicKey='/client/outcome-root.pem',Anchor=dict(AuthorityID=AUTHORITY,ScopeID=m.ad.SCOPE_A,ControlDomainID='domain-a',BundleDigest=common.digest(frame),RootKeyDigest=common.digest(self.outcome_root),MinimumEpoch=doc['epoch'],MinimumRevision=doc['revision'],RootNotBefore=common.stamp(now-dt.timedelta(hours=2)),RootNotAfter=common.stamp(now+dt.timedelta(hours=2)))))
        (self.outcome_client/'outcome-authority.json').write_bytes(frame);(self.outcome_client/'freeze-config.json').write_bytes(common.encoded(cfg));return frame

    def expected_outcome(self,f,receipt):
        return dict(CommandID=str(uuid.uuid4()),Outcome=dict(FinalizationID=receipt['CommandID'],PlanID=f.pid,PlanDigest=f.command_body['PlanDigest'],AttemptVersion=receipt['Version'],OperationVersion=receipt['OperationVersion'],Context=copy.deepcopy(self.final_context)))

    def terminal_case(self,label):
        f,_,sid=self.fresh_selected(label);receipt=self.finalize(self.terminal_request(f,sid));request=self.expected_outcome(f,receipt);self.install(f,self.authority_policy());return f,request

    def process_outcome(self,request,success=True,action='freeze',config='freeze-config.json',stage=None):
        (self.outcome_client/'request.json').write_bytes(common.encoded(request))
        args=('/client/'+config,'/client/retained.json','/client/request.json')
        binary='aprime-pod-outcome-'+action
        if stage:binary='fixture';args+= (stage,)
        run=self.run.command(self.command_outcome(binary,*args),timeout=45);self.outcome_processes.append(dict(action=stage or action,request=copy.deepcopy(request),process=run))
        assert run['exitCode']==(0 if success else 1),run
        if not success:assert not run['stdout'] and run['stderr'],run
        return json.loads(run['stdout']) if success else run

    def proposal(self,request):
        name='request-'+request['CommandID']+'.json';(self.outcome_client/name).write_bytes(common.encoded(request));command=self.command_outcome('fixture','/client/freeze-config.json','/client/retained.json','/client/'+name,'prepared')
        child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);self.children.append(child)
        assert select.select([child.stdout],[],[],30)[0],'outcome proposal timeout';line=child.stdout.readline();assert line and json.loads(line)['Stage']=='prepared',(line,child.stderr.read() if child.poll() is not None else '')
        return child,dict(request=copy.deepcopy(request),argv=command,first=json.loads(line))

    def finish(self,handle,success=None):
        child,record=handle;stdout,stderr=child.communicate('continue\n',timeout=45);self.children.remove(child);record.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.outcome_races.append(record)
        if success is not None:assert child.returncode==(0 if success else 1),record
        if child.returncode:assert not stdout and stderr,record
        return record

    def counts(self,f):
        return f.c.admin.value(f"SELECT (SELECT count(*) FROM pipeline_admission.frozen_pod_outcome_payloads WHERE attempt_id='{f.aid}')||'|'||(SELECT count(*) FROM pipeline_admission.pod_outcome_freeze_events WHERE attempt_id='{f.aid}');")

    def historical(self,f):
        run=self.run.command(self.command_outcome('aprime-pod-outcome-read','/client/config.json',f.aid),timeout=40);self.outcome_processes.append(dict(action='historical',attempt=f.aid,process=run));assert run['exitCode']==0,run
        value=json.loads(run['stdout']);assert value['Historical'] is True;stored=value['Frozen'];payload=base64.b64decode(stored['Payload']);assert stored['PayloadDigest']==common.digest(payload)
        assert stored['SigningInputDigest']==common.digest(b'DSSEv1 28 application/vnd.in-toto+json '+str(len(payload)).encode()+b' '+payload)
        self.frozen.append(dict(database=f.c.name,stored=stored));(self.out/'public'/('frozen-'+f.aid+'.json')).write_bytes(common.encoded(stored,True));return stored

    def outcome_state(self,f,label):
        value=self.terminal_state(f,label);assert value['attempt']=='succeeded' and value['holds']==1 and value['bindings']==value['outcomes']==0
        self.outcome_states.append(dict(label=label,attempt=f.aid,counts=self.counts(f),state=value));return value

    def direct(self,request,candidate):
        return f"SELECT pipeline_api.freeze_pod_outcome('{request['Outcome']['FinalizationID']}','{request['CommandID']}','{AUTHORITY}',decode('{base64.b64decode(candidate['Payload']).hex()}','hex'),'{candidate['PayloadDigest']}','{candidate['SigningInputDigest']}');"

    def immutable_control(self,f,request,candidate):
        changed=copy.deepcopy(candidate);payload=base64.b64decode(changed['Payload'])+b' ';changed.update(Payload=base64.b64encode(payload).decode(),PayloadDigest=common.digest(payload),SigningInputDigest=common.digest(b'DSSEv1 28 application/vnd.in-toto+json '+str(len(payload)).encode()+b' '+payload));statement=self.direct(request,changed)
        self.outcome_login.expect(statement,'23514','one immutable Pod outcome','immutable v2 payload accepted conflicting bytes')
        definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.freeze_pod_outcome(uuid,uuid,uuid,bytea,text,text)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
        anchor='old.payload IS DISTINCT FROM bytes';assert definition.count(anchor)==1
        # Remove the whole three-hash conflict to expose an actual false receipt.
        begin=definition.index('IF old.payload IS DISTINCT FROM bytes');end=definition.index(' THEN',begin)
        mutant=definition[:begin]+'IF false'+definition[end:];f.c.admin.ok(mutant)
        try:
            try:self.outcome_login.expect(statement,'23514','one immutable Pod outcome','conflicting-v2-payload-was-accepted')
            except m.base.OracleFailure as error:
                assert str(error).startswith('conflicting-v2-payload-was-accepted:') and 'got 00000:' in str(error),error;self.outcome_controls.append(dict(name='immutable-bytes',detected=True,diagnostic=str(error)))
            else:raise AssertionError('immutable v2 SQL removal had no RED')
        finally:f.c.admin.ok(definition)
        self.outcome_login.expect(statement,'23514','one immutable Pod outcome','restored immutable v2 guard missing');self.mark('actual-immutable-payload-SQL-removal-named-RED-and-restored-refusal')

    def history_scope_control(self,f,request):
        role='foreign_pod_outcome'
        self.stand.script('postgres',f'CREATE ROLE {role} LOGIN;GRANT pipeline_pod_controller,pipeline_pod_outcome TO {role};')
        f.c.admin.ok(f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_B}',NULL FROM pg_roles WHERE rolname='{role}';")
        foreign=f.c.connect(role);statement=f"SELECT pipeline_api.read_frozen_pod_outcome('{f.aid}');"
        foreign.expect(statement,'23514','not found in scope','foreign v2 frozen payload readable')
        definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.read_frozen_pod_outcome(uuid)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
        anchor='p.scope_id=actor.scope_id';assert definition.count(anchor)==1
        f.c.admin.ok(definition.replace(anchor,'true'))
        try:
            try:foreign.expect(statement,'23514','not found in scope','foreign-v2-frozen-payload-was-readable')
            except m.base.OracleFailure as error:
                assert str(error).startswith('foreign-v2-frozen-payload-was-readable:') and 'got 00000:' in str(error),error
                self.outcome_controls.append(dict(name='history-scope',detected=True,diagnostic=str(error)))
            else:raise AssertionError('history scope removal had no RED')
        finally:f.c.admin.ok(definition)
        foreign.expect(statement,'23514','not found in scope','restored v2 history scope missing');foreign.close()
        self.stand.script('postgres',f'DROP ROLE {role};CREATE ROLE {role} LOGIN;GRANT pipeline_pod_controller,pipeline_pod_outcome TO {role};')
        foreign=f.c.connect(role);foreign.expect('SELECT pipeline_api.pod_clock();','42501','LOGIN/OID/purpose denied','recreated outcome LOGIN inherited enrollment')
        security=f.c.connect(SECURITY);doc=self.authority_policy(revision=5,epoch=10);frame,_=self.dsse('application/vnd.aprime.outcome-authority.v2+json',json.dumps(doc,separators=(',',':')).encode(),'pod-outcome-root');frame=common.encoded(frame)
        f.c.admin.ok(f"UPDATE pipeline_admission.outcome_security_principals SET role_oid='opstore_controller'::regrole::OID WHERE login='{SECURITY}';")
        try:security.expect(self.install_sql(doc,frame,4),'42501','SecurityOperator principal denied','outcome operator ignored actual OID')
        finally:f.c.admin.ok(f"UPDATE pipeline_admission.outcome_security_principals SET role_oid='{SECURITY}'::regrole::OID WHERE login='{SECURITY}';")
        f.c.admin.ok(f"UPDATE pipeline_admission.outcome_security_principals SET scope_id='{m.ad.SCOPE_B}' WHERE login='{SECURITY}';")
        try:security.expect(self.install_sql(doc,frame,4),'23514','scope, purpose, time or version denied','outcome operator crossed registered scope')
        finally:f.c.admin.ok(f"UPDATE pipeline_admission.outcome_security_principals SET scope_id='{m.ad.SCOPE_A}' WHERE login='{SECURITY}';")
        self.mark('actual-historical-scope-SQL-removal-OID-recreation-and-SecurityOperator-scope-refusals')

    def cases(self):
        f,request=self.terminal_case('v2-outcome-freeze');positive=self.process_outcome(request,action='prepare');assert positive['Unsigned'] is True and self.counts(f)=='0|0';self.mark('actual-positive-v2-preparation-before-negative-controls');baseline=self.outcome_state(f,'before-freeze')
        for role in ('opstore_controller',terminal.LOGIN,terminal.selected.LOGIN,terminal.selected.pod.POD_LOGIN):f.c.connect(role).expect(f"SELECT pipeline_api.load_pod_outcome_freeze('{request['Outcome']['FinalizationID']}','{AUTHORITY}');",'42501','permission denied','old role obtained v2 outcome capability')
        for sql in ['SELECT * FROM pipeline_admission.frozen_pod_outcome_payloads;','SET ROLE pipeline_owner;',f"SELECT pipeline_api.load_pod_finalization('{f.aid}','{request['Outcome']['FinalizationID']}');"]:self.outcome_login.expect(sql,'42501','permission denied','outcome received raw/owner/finalizer access')
        self.outcome_login.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;');self.outcome_login.expect(f"SELECT pipeline_api.load_pod_outcome_freeze('{request['Outcome']['FinalizationID']}','{AUTHORITY}');",'25001','READ COMMITTED','outcome accepted stale isolation');self.outcome_login.ok('ROLLBACK;')
        for name in ('CI','plan','version'):
            bad=copy.deepcopy(request)
            if name=='CI':bad['Outcome']['Context']['Expected']['clientRequestID']='foreign';bad['Outcome']['Context']['Intent']['request_key']='foreign'
            elif name=='plan':bad['Outcome']['PlanDigest']='sha256:'+'0'*64
            else:bad['Outcome']['AttemptVersion']+=1
            self.process_outcome(bad,False)
        assert self.counts(f)=='0|0' and self.outcome_state(f,'after-retained-refusals')==baseline;self.mark('actual-outcome-role-RC-raw-DML-and-independent-CI-plan-version-refusals')
        # A current DB mirror with an actual foreign root signature is insufficient.
        doc=self.authority_policy(revision=2);self.install(f,doc,'issuer');self.process_outcome(request,False);assert self.counts(f)=='0|0'
        doc=self.authority_policy(revision=3);self.install(f,doc);self.mark('actual-wrong-root-policy-mirror-cannot-produce-v2-payload')
        handle=self.proposal(request);doc=self.authority_policy(revision=4,epoch=10);self.install(f,doc);self.finish(handle,False);assert self.counts(f)=='0|0';self.mark('outcome-policy-change-between-Prepare-and-Freeze-refuses-write')
        f.c.admin.ok("CREATE FUNCTION pipeline_admission.pod_freeze_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced Pod freeze audit fault' USING ERRCODE='23514'; END $$;CREATE TRIGGER pod_freeze_fault BEFORE INSERT ON pipeline_admission.pod_outcome_freeze_events FOR EACH ROW EXECUTE FUNCTION pipeline_admission.pod_freeze_fault();")
        try:self.process_outcome(request,False)
        finally:f.c.admin.ok('DROP TRIGGER pod_freeze_fault ON pipeline_admission.pod_outcome_freeze_events;DROP FUNCTION pipeline_admission.pod_freeze_fault();')
        assert self.counts(f)=='0|0' and self.outcome_state(f,'after-late-audit-fault')==baseline and 'ERROR:  forced Pod freeze audit fault' in self.stand.run(['docker','logs',self.stand.name]);self.mark('actual-late-audit-fault-rolls-back-payload-and-event')
        private=self.temporary/'freeze-fault';private.mkdir(mode=0o700)
        for src,dest in [('ca.pem','ca.pem'),('database.pem','database.pem'),('database.key','database.key'),('pod-outcome-db.pem','db-client.pem'),('pod-outcome-db.key','db-client.key')]:shutil.copyfile(self.private/src,private/dest)
        proxy=fault.FreezeCommitLoss(private,self.address);cfg=json.loads((self.outcome_client/'config.json').read_text());cfg['Database'].update(Address='127.0.0.1',Port=proxy.port);(self.outcome_client/'proxy.json').write_bytes(common.encoded(cfg));outer=json.loads((self.outcome_client/'freeze-config.json').read_text());outer['ObservationFile']='/client/proxy.json';(self.outcome_client/'freeze-proxy.json').write_bytes(common.encoded(outer))
        try:self.process_outcome(request,False,config='freeze-proxy.json');assert proxy.committed.wait(3) and not proxy.errors,proxy.errors
        finally:proxy.close()
        stored=self.historical(f);assert self.counts(f)=='1|1';self.process_outcome(request,True,stage='verify');self.process_outcome(request,False,stage='poison')
        other=copy.deepcopy(request);other['CommandID']=str(uuid.uuid4());receipt=self.process_outcome(other);assert receipt['Replayed'] is True and receipt['CommandID']==request['CommandID'];assert self.historical(f)==stored;self.mark('actual-lost-freeze-COMMIT-historical-exact-byte-recovery-canonical-replay-and-future-guard')
        self.immutable_control(f,request,dict(Payload=stored['Payload'],PayloadDigest=stored['PayloadDigest'],SigningInputDigest=stored['SigningInputDigest']));self.history_scope_control(f,request)
        self.kubernetes.absent();f,request=self.terminal_case('v2-outcome-race');first=self.proposal(request);other=copy.deepcopy(request);other['CommandID']=str(uuid.uuid4());second=self.proposal(other);assert first[1]['first']['Candidate']['Payload']!=second[1]['first']['Candidate']['Payload']
        a=self.finish(first,True);b=self.finish(second,False);assert self.counts(f)=='1|1';self.historical(f);self.outcome_state(f,'after-two-proposals');self.mark('two-preflight-times-one-frozen-payload-and-no-replacement')
        # Actual head lock serializes SecurityOperator revocation through COMMIT.
        self.outcome_login.ok('BEGIN;');self.outcome_login.value(f"SELECT pipeline_api.load_pod_outcome_freeze('{request['Outcome']['FinalizationID']}','{AUTHORITY}');")
        security=f.c.connect(SECURITY);pid=int(security.value('SELECT pg_backend_pid();'));doc=self.authority_policy(revision=2,epoch=10,status='revoked');frame,_=self.dsse('application/vnd.aprime.outcome-authority.v2+json',json.dumps(doc,separators=(',',':')).encode(),'pod-outcome-root');frame=common.encoded(frame)
        worker,result=m.outcome.finalize.start_call(security,self.install_sql(doc,frame,1));deadline=time.monotonic()+5;blocked=False
        while time.monotonic()<deadline:
            if f.c.admin.value(f"SELECT coalesce(wait_event_type,'') FROM pg_stat_activity WHERE pid={pid};")=='Lock':blocked=True;break
            time.sleep(.05)
        assert blocked,'outcome policy writer did not wait on frozen head';self.outcome_login.ok('COMMIT;');worker.join(5);assert not worker.is_alive() and result.get('result',(None,))[0]=='00000',result;self.policies.append(dict(database=f.c.name,policy=copy.deepcopy(doc),envelope=base64.b64encode(frame).decode(),bundleDigest=common.digest(frame)))
        self.process_outcome(request,False);self.historical(f);self.mark('actual-outcome-head-lock-serializes-revocation-and-historical-read-stays-available')
        self.kubernetes.absent();f,request=self.terminal_case('v2-outcome-head-revoke');handle=self.proposal(request);self.revoke(f);self.finish(handle,False);assert self.counts(f)=='0|0';self.mark('independent-head-revocation-after-Prepare-blocks-freeze')
        self.kubernetes.absent();self.forged_signature_case();f=self.current_case;receipt=self.db_assertions[-1]['receipt'];request=self.expected_outcome(f,receipt);self.install(f,self.authority_policy());self.process_outcome(request,False,action='prepare');self.process_outcome(request,False);assert self.counts(f)=='0|0';self.mark('actual-false-DB-succeeded-with-wrong-Witness-key-cannot-prepare-or-freeze-v2')
        self.kubernetes.absent();f,request=self.terminal_case('v2-poisoned-payload');draft=self.process_outcome(request,action='prepare')['Candidate'];payload=base64.b64decode(draft['Payload'])+b' ';draft.update(Payload=base64.b64encode(payload).decode(),PayloadDigest=common.digest(payload),SigningInputDigest=common.digest(b'DSSEv1 28 application/vnd.in-toto+json '+str(len(payload)).encode()+b' '+payload));raw=json.loads(self.outcome_login.value(self.direct(request,draft)));assert raw['PayloadDigest']==draft['PayloadDigest']
        poisoned=self.historical(f);self.process_outcome(request,False,stage='verify');self.process_outcome(request,False);assert self.counts(f)=='1|1';self.outcome_controls.append(dict(name='DB-only-poisoned-bytes',trustedOutcome=False,payloadDigest=poisoned['PayloadDigest']));self.mark('actual-allowed-SQL-noncanonical-payload-remains-untrusted-and-future-guard-refuses')
        self.kubernetes.absent();f,request=self.terminal_case('v2-outcome-key-revoke');handle=self.proposal(request);f.c.connect('opstore_security').ok(f"SELECT pipeline_security.revoke_witness_key('{m.base.KEY}','revoked','Pod-outcome-stand','fixture-operator');");self.finish(handle,False);assert self.counts(f)=='0|0';self.mark('actual-Witness-key-revocation-after-Prepare-blocks-freeze')
        self.runtime_events=self.pod_events();self.runtime_creates=self.runtime_audit();assert len(self.runtime_events)==48 and len(self.runtime_creates)==6,(len(self.runtime_events),len(self.runtime_creates));self.mark('six-real-Creates-forty-eight-Witness-reads-no-binding-hold-release-or-KMS')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','kind','kubectl','cilium-manifest','oci-directory'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--kind-subnet',required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    def pins():
        paths=[p for name in ('cmd','internal','conformance','sql','scripts') for p in (ROOT/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        paths+=list(ROOT.glob('*.go'))+[ROOT/'go.mod',ROOT/'go.sum',ROOT/'k8s/jenkins/admission.json',ROOT/'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py',args.kind.resolve(),args.kubectl.resolve(),args.cilium_manifest.resolve()]
        return {str(p.resolve()):common.digest(p.read_bytes()) for p in sorted(set(paths))}
    report=dict(passed=False,cleanup=False,sourceDigests=pins(),terminalV2Enabled=True,externalOutcomeV2Enabled=False,activeBindingEnabled=False);suite=None;start=time.monotonic()
    try:
        private=ROOT/'tmp/security-runs';private.mkdir(mode=0o700,parents=True,exist_ok=True);assert private.stat().st_mode&0o777==0o700
        with tempfile.TemporaryDirectory(prefix='pod-outcome-',dir=private) as tmp:
            suite=Suite(out,kind.qualified.GO,kind.qualified.PG,Path(tmp),'172.30.224.0/24',kind=args.kind,kubectl=args.kubectl,subnet=args.kind_subnet,manifest=args.cilium_manifest,oci=args.oci_directory)
            try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigests={p.name:common.digest(p.read_bytes()) for p in suite.binary.iterdir() if p.is_file()})
            finally:
                if suite.all_cases:
                    try:report['allPodAudit']=suite.pod_events()
                    except Exception as error:report['diagnosticsUnavailable']=type(error).__name__
                report['cleanup']=suite.close() is True
    except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error))
    if suite:report.update(outcomeProcesses=suite.outcome_processes,outcomeRaces=suite.outcome_races,policies=suite.policies,frozen=suite.frozen,outcomeControls=suite.outcome_controls,outcomeStates=suite.outcome_states,checks=suite.checks,processes=suite.processes,podProcesses=suite.pod_processes,podProofs=suite.pod_proofs,selections=suite.selections,terminalProcesses=suite.terminal_processes,terminalRaces=suite.terminal_races,states=suite.states,receipts=suite.receipts,dbAssertions=suite.db_assertions,badCrypto=suite.bad_crypto,sqlControls=suite.terminal_controls,apiAudit=suite.runtime_events,runtimeCreates=getattr(suite,'runtime_creates',[]),commands=suite.run.commands,authorityCommands=suite.floor.commands,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-start;report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_bytes(common.encoded(report,True));print('PASS: qualified Pod v2 payload frozen; signing/binding remain closed' if report['passed'] else 'FAIL: Pod v2 outcome freeze or mandatory condition');return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
