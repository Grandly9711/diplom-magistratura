#!/usr/bin/env python3
"""Owned real Executor/Pod Witness/selection -> qualified terminal metadata.

Separate actual finalizer/head LOGINS, real crypto, RC locks, atomic receipts,
lost COMMIT and adversarial DB assertions. No binding or external CI outcome.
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
selected=module('terminal_selected_pod',ROOT/'conformance/podselection/check.py')
fault=module('terminal_commit_fault',Path(__file__).with_name('fault.py'))
common,kind,joined,m,q=selected.common,selected.kind,selected.joined,selected.m,selected.pod.q
LOGIN='pod_finalizer'


class Suite(selected.Suite):
    """Add one explicit finalizer and distinct independent-head read credential."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.terminal_processes=[];self.terminal_races=[];self.states=[];self.terminal_controls=[];self.bad_crypto=[];self.receipts=[];self.db_assertions=[]

    def setup(self):
        super().setup()
        self.stand.script('postgres',f"CREATE ROLE {LOGIN} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT pipeline_pod_controller,pipeline_pod_finalizer TO {LOGIN};")
        self.stand.script('release_template',f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='{LOGIN}';")
        self.cert('pod-finalizer-db',LOGIN,'clientAuth')
        hba=self.stand.script('postgres','SHOW hba_file;').strip();path=self.private/'finalizer-hba.conf'
        path.write_text('local all all trust\n'+''.join('hostssl all '+role+' 0.0.0.0/0 cert\n' for role in ('admit_authorizer_a','admit_intake_a','admit_guard_a',joined.EXECUTOR,'opstore_controller','opstore_witness',selected.pod.POD_LOGIN,selected.LOGIN,LOGIN))+'host all all 0.0.0.0/0 reject\n')
        self.stand.run(['docker','cp',str(path),self.stand.name+':'+hba]);self.stand.script('postgres','SELECT pg_reload_conf();')
        self.final_client=self.temporary/'finalizer';self.final_client.mkdir(mode=0o700)
        for src,dest in [('ca.pem','ca.pem'),('pod-finalizer-db.pem','db.pem'),('pod-finalizer-db.key','db.key'),('witness-root.pem','root.pem')]:shutil.copyfile(self.private/src,self.final_client/dest)
        (self.final_client/'trust.json').write_bytes((self.out/'public/witness-trust.json').read_bytes())
        self.floor.sql('CREATE ROLE pod_head_finalizer LOGIN;GRANT aprime_policy_head_reader TO pod_head_finalizer;')
        self.key('head-finalizer');(self.private/'head-finalizer.ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=clientAuth\n')
        self.openssl(['req','-new','-key','/sign/head-finalizer.key','-out','/sign/head-finalizer.csr','-subj','/CN=pod_head_finalizer'])
        self.openssl(['x509','-req','-in','/sign/head-finalizer.csr','-CA','/sign/floor-ca.pem','-CAkey','/sign/floor-ca.key','-set_serial',str(uuid.uuid4().int),'-days','1','-extfile','/sign/head-finalizer.ext','-out','/sign/head-finalizer.pem'])
        self.final_head=self.temporary/'finalizer-head';self.final_head.mkdir(mode=0o700)
        for src,dest in [('floor-ca.pem','ca.pem'),('head-finalizer.pem','db.pem'),('head-finalizer.key','db.key')]:shutil.copyfile(self.private/src,self.final_head/dest)
        mounts=[(ROOT,'/src',True),(ROOT/'tmp/security-tools/modcache','/modules',True),(ROOT/'tmp/security-tools/gocache','/cache',False),(self.binary,'/bin-out',False)]
        env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0']
        self.run.checked_container(mounts,['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-pod-finalize','./cmd/aprime-pod-finalization-read'],env=env,work='/src')
        self.run.checked_container(mounts,['go','build','-buildvcs=false','-trimpath','-o','/bin-out/pod-terminal-fixture','./conformance/podfinalization/fixture'],env=env,work='/src')
        source=(ROOT/'sql/operationstore/004_witness_evidence_binding.sql').read_text();start=source.index('CREATE OR REPLACE FUNCTION pipeline_core.require_attempt_verdict_proof()');end=source.index('COMMENT ON FUNCTION pipeline_core.require_attempt_verdict_proof()',start)
        legacy=source[start:end];current=(ROOT/'sql/operationstore/026_qualified_pod_finalization.sql').read_text();start=current.index('CREATE OR REPLACE FUNCTION pipeline_core.require_attempt_verdict_proof()');end=current.index('COMMENT ON FUNCTION pipeline_core.require_attempt_verdict_proof()',start)
        prefix="    IF NEW.state='succeeded' AND OLD.state='verifying' AND pipeline_admission.pod_terminal_bound(NEW.attempt_id,OLD.state_version,NEW.state_version) THEN\n        RETURN NEW;\n    END IF;\n"
        assert current[start:end].count(prefix)==1 and current[start:end].replace(prefix,'',1)==legacy
        self.mark('explicit-finalizer-LOGIN-no-selector-Kube-or-signing-grant-and-literal-legacy-guard')

    def configure_pod(self,f,inputs):
        super().configure_pod(f,inputs);r=self.records[f.aid];self.final_context=copy.deepcopy(inputs['Context'])
        self.floor.sql(f"INSERT INTO policy_head_core.principals SELECT rolname,oid,'{r['enrollment']}','executor_policy_v2_reader' FROM pg_roles WHERE rolname='pod_head_finalizer';")
        cfg=json.loads((self.selection_client/'config.json').read_text());cfg['Database']['User']=LOGIN;cfg['Authority']['User']='pod_head_finalizer'
        (self.final_client/'config.json').write_bytes(common.encoded(cfg));(self.final_client/'retained.json').write_bytes(common.encoded(self.pod_expected))
        (self.out/'public'/('finalizer-'+f.aid+'-bootstrap.json')).write_bytes(common.encoded(dict(Config=cfg,Retained=self.pod_expected,Context=self.final_context),True))
        self.finalizer=f.c.connect(LOGIN)

    def terminal_command(self,binary,*args):
        return ['docker','run','--rm','-i','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,
            '--mount',f'type=bind,src={self.final_client},dst=/client,readonly','--mount',f'type=bind,src={self.final_head},dst=/authority,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/'+binary,*args]

    def terminal_request(self,f,sid):
        info=json.loads(self.finalizer.value(f"SELECT pipeline_api.load_pod_finalization('{f.aid}','{sid}');"))
        return dict(CommandID=str(uuid.uuid4()),SelectionID=sid,PlanID=f.pid,PlanDigest=f.command_body['PlanDigest'],Context=copy.deepcopy(self.final_context),Conditions=info['Live']['Conditions'])

    def finalize(self,request,success=True,config='config.json'):
        (self.final_client/'request.json').write_bytes(common.encoded(request))
        run=self.run.command(self.terminal_command('aprime-pod-finalize','/client/'+config,'/client/retained.json','/client/request.json'),timeout=40);self.terminal_processes.append(dict(request=request,process=run))
        assert run['exitCode']==(0 if success else 1),run
        if not success:assert not run['stdout'] and run['stderr'],run
        if success:self.receipts.append(json.loads(run['stdout']))
        return json.loads(run['stdout']) if success else run

    def completion(self,cid):
        run=self.run.command(self.terminal_command('aprime-pod-finalization-read','/client/config.json',cid),timeout=40);self.terminal_processes.append(dict(historical=cid,process=run));assert run['exitCode']==0,run
        result=json.loads(run['stdout']);assert result['Historical'] is True and result['Completion']['CommandID']==cid,result;return result['Completion']

    def authorize(self,request,stage='authorized'):
        name='request-'+request['CommandID']+'.json';(self.final_client/name).write_bytes(common.encoded(request));command=self.terminal_command('pod-terminal-fixture','/client/config.json','/client/retained.json','/client/'+name,stage)
        child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1);self.children.append(child)
        assert select.select([child.stdout],[],[],25)[0],'terminal fixture stage timeout';line=child.stdout.readline();assert line and json.loads(line)==dict(Stage=stage),line
        return child,dict(request=request,stage=stage,argv=command,pause=line)

    def continue_terminal(self,handle):
        child,_=handle;child.stdin.write('continue\n');child.stdin.flush();child.stdin.close();child.stdin=None

    def finish_terminal(self,handle,success,resume=True):
        if resume:self.continue_terminal(handle)
        child,record=handle;stdout,stderr=child.communicate(timeout=35);self.children.remove(child);record.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.terminal_races.append(record)
        assert child.returncode==(0 if success else 1),record
        if not success:assert not stdout and stderr,record
        if success:self.receipts.append(json.loads(stdout))
        return json.loads(stdout) if success else record

    def terminal_state(self,f,label):
        value=json.loads(f.c.admin.value(f"SELECT jsonb_build_object('attempt',a.state,'attemptVersion',a.state_version,'operation',o.state,'operationVersion',o.state_version,'bindings',(SELECT count(*) FROM pipeline_core.resource_bindings),'outcomes',(SELECT count(*) FROM pipeline_admission.outcome_attestations),'holds',(SELECT count(*) FROM aprime_gate.holds),'qualifications',(SELECT count(*) FROM pipeline_admission.pod_finalizations),'receipts',(SELECT count(*) FROM pipeline_admission.pod_finalization_receipts),'terminalJournal',(SELECT count(*) FROM pipeline_audit.attempt_transitions WHERE attempt_id='{f.aid}' AND to_state='succeeded')) FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id) JOIN pipeline_core.operations o USING(operation_id) WHERE a.attempt_id='{f.aid}';"));self.states.append(dict(label=label,database=f.c.name,attempt=f.aid,value=value));return value

    def fresh_selected(self,label):
        f,_=self.start(label);saved=self.collect_pod(f,self.issue_pod(f));receipt=self.record(self.request(f));return f,saved,receipt['SelectionID']

    def raw_command(self,f,request):
        info=json.loads(self.finalizer.value(f"SELECT pipeline_api.load_pod_finalization('{f.aid}','{request['SelectionID']}');"))
        return dict(CommandID=request['CommandID'],SelectionID=request['SelectionID'],Binding=info['Selected']['Binding'],Conditions=info['Live']['Conditions'],PlanID=info['PlanID'],PlanDigest=info['PlanDigest'],Context=info['Context'])

    def context_control(self,f,request):
        command=self.raw_command(f,request);command['Context']['Expected']['clientRequestID']='foreign-request';command['Context']['Intent']['request_key']='foreign-request'
        statement=f"SELECT pipeline_api.finalize_pod('{f.aid}',{q(json.dumps(command))}::jsonb);"
        self.finalizer.expect(statement,'40001','context or CAS conflict','terminal SQL ignored retained CI request')
        definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.finalize_pod(uuid,jsonb)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
        anchor="command->'Context' IS DISTINCT FROM info->'Context'";assert definition.count(anchor)==1
        f.c.admin.ok(definition.replace(anchor,'false'));self.finalizer.ok('BEGIN;')
        try:
            try:self.finalizer.expect(statement,'40001','context or CAS conflict','foreign-CI-context-terminal-was-accepted')
            except m.base.OracleFailure as error:
                assert str(error).startswith('foreign-CI-context-terminal-was-accepted:') and 'got 00000:' in str(error),error
                self.terminal_controls.append(dict(name='retained-context',detected=True,diagnostic=str(error)))
            else:raise AssertionError('terminal context removal had no named RED')
        finally:self.finalizer.ok('ROLLBACK;');f.c.admin.ok(definition)
        self.finalizer.expect(statement,'40001','context or CAS conflict','restored terminal context guard missing')
        self.mark('actual-retained-CI-context-SQL-removal-and-restored-refusal')

    def history_scope_control(self,f,cid):
        self.stand.script('postgres','CREATE ROLE foreign_pod_finalizer LOGIN;GRANT pipeline_pod_controller,pipeline_pod_finalizer TO foreign_pod_finalizer;')
        f.c.admin.ok(f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_B}',NULL FROM pg_roles WHERE rolname='foreign_pod_finalizer';")
        foreign=f.c.connect('foreign_pod_finalizer');query=f"SELECT pipeline_api.read_pod_finalization('{cid}');";foreign.expect(query,'42501','not found in scope','foreign completion readable')
        definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.read_pod_finalization(uuid)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
        anchor='AND p.scope_id=actor.scope_id';assert definition.count(anchor)==1;f.c.admin.ok(definition.replace(anchor,''))
        try:
            try:foreign.expect(query,'42501','not found in scope','foreign-terminal-history-was-readable')
            except m.base.OracleFailure as error:
                assert str(error).startswith('foreign-terminal-history-was-readable:') and 'got 00000:' in str(error),error
                self.terminal_controls.append(dict(name='history-scope',detected=True,diagnostic=str(error)))
            else:raise AssertionError('terminal history scope removal had no RED')
        finally:f.c.admin.ok(definition)
        foreign.expect(query,'42501','not found in scope','restored terminal history scope missing')
        foreign.close();self.stand.script('postgres','DROP ROLE foreign_pod_finalizer;CREATE ROLE foreign_pod_finalizer LOGIN;GRANT pipeline_pod_controller,pipeline_pod_finalizer TO foreign_pod_finalizer;')
        foreign=f.c.connect('foreign_pod_finalizer');foreign.expect('SELECT pipeline_api.pod_clock();','42501','LOGIN/OID/purpose denied','recreated finalizer inherited enrollment')
        self.mark('actual-historical-completion-scope-OID-and-semantic-removal-control')

    def forged_signature_case(self):
        f,saved,sid=self.fresh_selected('terminal-wrong-key');rid=self.issue_pod(f)
        self.pod_witness.value(f"SELECT pipeline_api.claim_pod_observation('{rid}');")
        for ordinal in range(1,9):self.pod_witness.value(f"SELECT pipeline_api.charge_pod_contact('{rid}',{ordinal});")
        info=json.loads(self.pod_witness.value(f"SELECT pipeline_api.load_pod_observation('{rid}');"));message=json.loads(base64.b64decode(saved['Signed']['Payload']))
        # Preserve the Go frame's existing field order and canonical UTC times;
        # the wrong key is deliberate, not a malformed/unknown-field trick.
        for key,value in info['Challenge']['identity'].items():
            if key in ('issuedAt','expiresAt'):value=dt.datetime.fromisoformat(value.replace('Z','+00:00')).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.')+'Z'
            message['challenge']['identity'][key]=value
        payload=common.encoded(message);frame,_=self.dsse('application/vnd.aprime.pod-observation.v1+json',payload,'issuer');envelope=common.encoded(frame);vid=str(uuid.uuid4())
        self.pod_witness.value(f"SELECT pipeline_api.submit_pod_observation('{rid}','{vid}',decode('{payload.hex()}','hex'),decode('{envelope.hex()}','hex'));")
        current=json.loads(self.selector.value(f"SELECT pipeline_api.load_pod_selection('{f.aid}');"));b=self.read_selection(sid)['Binding'];b.update(SelectionID=str(uuid.uuid4()),RequestID=rid,VerificationID=vid,PayloadDigest=common.digest(payload),EnvelopeDigest=common.digest(envelope))
        parse=lambda s:dt.datetime.fromisoformat(s.replace('Z','+00:00'))
        qualification=json.loads(base64.b64decode(json.loads(self.qualification_blob)['payload']))
        limits=[parse(info['Challenge']['identity']['expiresAt']),parse(current['Current']['Receipt']['ReceivedAt'])+dt.timedelta(milliseconds=info['MaxAgeMilliseconds']),parse(current['LeaseUntil']),parse(current['KeyNotAfter']),parse(qualification['expiresAt'])]
        b['ValidUntil']=min(limits).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.')+'Z'
        command=dict(Binding=b,Conditions=current['Conditions'])
        self.selector.value(f"SELECT pipeline_api.record_pod_selection('{f.aid}',{q(json.dumps(command))}::jsonb);")
        request=self.terminal_request(f,b['SelectionID']);baseline=self.terminal_state(f,'before-wrong-key-runtime');self.finalize(request,False);assert self.terminal_state(f,'after-wrong-key-runtime')==baseline
        trust=json.loads(base64.b64decode(json.loads((self.out/'public/witness-trust.json').read_text())['payload']));public=bytes.fromhex('302a300506032b6570032100')+base64.b64decode(trust['publicKey'])
        typ=frame['payloadType'].encode();pae=b'DSSEv1 '+str(len(typ)).encode()+b' '+typ+b' '+str(len(payload)).encode()+b' '+payload
        folder=self.temporary/'bad-public-signature';folder.mkdir(mode=0o700);(folder/'public.der').write_bytes(public);(folder/'pae').write_bytes(pae);(folder/'signature').write_bytes(base64.b64decode(frame['signatures'][0]['sig']))
        run=subprocess.run(['openssl','pkeyutl','-verify','-rawin','-pubin','-inkey',str(folder/'public.der'),'-keyform','DER','-in',str(folder/'pae'),'-sigfile',str(folder/'signature')],capture_output=True,text=True,timeout=10)
        assert run.returncode==1 and 'Signature Verification Failure' in run.stdout,(run.stdout,run.stderr)
        self.bad_crypto.append(dict(exit=run.returncode,stdout=run.stdout,stderr=run.stderr,payloadDigest=common.digest(payload)))
        (self.out/'public/negative-wrong-key-frame.json').write_bytes(common.encoded(dict(Payload=base64.b64encode(payload).decode(),Envelope=base64.b64encode(envelope).decode(),WitnessPublicKey=trust['publicKey']),True))
        self.mark('actual-wrong-key-selected-metadata-refused-by-runtime-and-independent-OpenSSL')
        # Explicit threat boundary: an authorized DB credential can assert SQL
        # metadata without running Go. This MUST NOT be presented as CI trust.
        raw=self.raw_command(f,request);receipt=json.loads(self.finalizer.value(f"SELECT pipeline_api.finalize_pod('{f.aid}',{q(json.dumps(raw))}::jsonb);"))
        state=self.terminal_state(f,'db-only-untrusted-assertion');assert state['attempt']=='succeeded' and state['bindings']==state['outcomes']==0
        self.db_assertions.append(dict(trustedOutcome=False,receipt=receipt,state=state))
        expected=dict(FinalizationID=request['CommandID'],PlanID=request['PlanID'],PlanDigest=request['PlanDigest'],AttemptVersion=4,OperationVersion=2,Context=self.final_context,Work=self.expected)
        (self.observation_clients['controller']/'v2-outcome.json').write_bytes(common.encoded(expected))
        denied=self.process_match('controller','/binary/aprime-outcome-prepare','/client/config.json','/client/v2-outcome.json');assert denied['exitCode']==1 and not denied['stdout'],denied
        self.mark('DB-only-succeeded-assertion-remains-untrusted-no-binding-or-v1-outcome')

    def cases(self):
        f,saved,sid=self.fresh_selected('qualified-Pod-terminal');baseline=self.terminal_state(f,'before-authorize')
        for role in ('opstore_controller',selected.LOGIN,selected.pod.POD_LOGIN):f.c.connect(role).expect(f"SELECT pipeline_api.load_pod_finalization('{f.aid}','{sid}');",'42501','permission denied','non-finalizer received terminal capability')
        for statement in ['SELECT * FROM pipeline_admission.pod_finalizations;','UPDATE pipeline_core.effect_attempts SET state=\'succeeded\';','SET ROLE pipeline_owner;']:
            self.finalizer.expect(statement,'42501','permission denied','finalizer obtained raw DML/owner')
        self.finalizer.expect(f"SELECT pipeline_api.load_pod_selection('{f.aid}');",'42501','permission denied','finalizer got selector writer capability')
        self.finalizer.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;');self.finalizer.expect(f"SELECT pipeline_api.load_pod_finalization('{f.aid}','{sid}');",'25001','READ COMMITTED','terminal accepted stale transaction snapshot');self.finalizer.ok('ROLLBACK;')
        request=self.terminal_request(f,sid)
        for fault_name in ('client','plan','version'):
            bad=copy.deepcopy(request)
            if fault_name=='client':bad['Context']['Expected']['clientRequestID']='foreign';bad['Context']['Intent']['request_key']='foreign'
            elif fault_name=='plan':bad['PlanDigest']='sha256:'+'0'*64
            else:bad['Conditions']['AttemptVersion']+=1
            self.finalize(bad,False)
        assert self.terminal_state(f,'after-context-refusals')==baseline
        self.mark('actual-finalizer-role-RC-raw-DML-and-retained-request-refusals')
        handle=self.authorize(request);self.record(self.request(f));self.finish_terminal(handle,False)
        sid=self.read_selection(self.selections[-1]['request']['SelectionID'])['Binding']['SelectionID'];request=self.terminal_request(f,sid)
        handle=self.authorize(request);self.collect_pod(f,self.issue_pod(f));new=self.record(self.request(f));self.finish_terminal(handle,False);sid=new['SelectionID'];request=self.terminal_request(f,sid)
        assert self.terminal_state(f,'after-supersession')==baseline;self.mark('new-selection-and-new-signed-round-refuse-frozen-terminal-authorization')
        self.context_control(f,request);assert self.terminal_state(f,'after-rolled-back-mutant')==baseline
        f.c.admin.ok("CREATE FUNCTION pipeline_admission.pod_receipt_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced Pod terminal receipt fault' USING ERRCODE='23514'; END $$;CREATE TRIGGER pod_receipt_fault BEFORE INSERT ON pipeline_admission.pod_finalization_receipts FOR EACH ROW EXECUTE FUNCTION pipeline_admission.pod_receipt_fault();")
        try:self.finalize(request,False)
        finally:f.c.admin.ok('DROP TRIGGER pod_receipt_fault ON pipeline_admission.pod_finalization_receipts;DROP FUNCTION pipeline_admission.pod_receipt_fault();')
        assert self.terminal_state(f,'after-late-receipt-failure')==baseline;self.mark('actual-late-receipt-error-rolls-back-qualification-state-journal-and-projection')
        private=self.temporary/'terminal-fault';private.mkdir(mode=0o700)
        for src,dest in [('ca.pem','ca.pem'),('database.pem','database.pem'),('database.key','database.key'),('pod-finalizer-db.pem','db-client.pem'),('pod-finalizer-db.key','db-client.key')]:shutil.copyfile(self.private/src,private/dest)
        proxy=fault.TerminalCommitLoss(private,self.address);cfg=json.loads((self.final_client/'config.json').read_text());cfg['Database'].update(Address='127.0.0.1',Port=proxy.port);(self.final_client/'proxy.json').write_bytes(common.encoded(cfg))
        try:self.finalize(request,False,'proxy.json');assert proxy.committed.wait(3) and not proxy.errors,proxy.errors
        finally:proxy.close()
        completed=self.completion(request['CommandID']);assert completed['State']=='succeeded' and completed['Version']==4 and completed['OperationState']=='succeeded' and completed['OperationVersion']==2,completed
        self.finalize(request,False);state=self.terminal_state(f,'after-lost-COMMIT');assert state==dict(attempt='succeeded',attemptVersion=4,operation='succeeded',operationVersion=2,bindings=0,outcomes=0,holds=1,qualifications=1,receipts=1,terminalJournal=1),state
        self.receipts.append({key:completed[key] for key in ('CommandID','SelectionID','VerificationID','State','Version','OperationState','OperationVersion','FinalizedAt')})
        self.mark('actual-terminal-COMMIT-loss-zero-receipt-stable-ID-recovery-and-no-reopen')
        self.history_scope_control(f,request['CommandID']);self.revoke(f);assert self.completion(request['CommandID'])==completed
        self.mark('historical-receipt-remains-exact-after-independent-head-revocation')
        self.kubernetes.absent();f,saved,sid=self.fresh_selected('terminal-race');request=self.terminal_request(f,sid)
        other=self.authorize(self.terminal_request(f,sid));winner=self.authorize(request,'locked');self.continue_terminal(other)
        waiter=f.c.connect('opstore_controller');pid=int(waiter.value('SELECT pg_backend_pid();'));rid=str(uuid.uuid4())
        worker,outcome=m.outcome.finalize.start_call(waiter,f"SELECT pipeline_api.issue_pod_observation('{rid}','{f.aid}','{self.expected['ResourceID']}','{m.base.KEY}',60000);")
        deadline=time.monotonic()+5;blocked=False
        while time.monotonic()<deadline:
            if f.c.admin.value(f"SELECT coalesce(wait_event_type,'') FROM pg_stat_activity WHERE pid={pid};")=='Lock':blocked=True;break
            time.sleep(.05)
        assert blocked,'issuer was not blocked by terminal locks';receipt=self.finish_terminal(winner,True);self.finish_terminal(other,False,False);worker.join(5)
        assert not worker.is_alive() and outcome.get('result',(None,))[0]=='23514',outcome
        state=self.terminal_state(f,'after-race');assert state['qualifications']==state['receipts']==state['terminalJournal']==1 and state['attempt']=='succeeded',state
        assert self.completion(receipt['CommandID'])['State']=='succeeded';self.mark('two-authorizations-one-terminal-event-and-queued-issuer-refuses-closed-Attempt')
        self.kubernetes.absent();f,saved,sid=self.fresh_selected('terminal-head-revocation');baseline=self.terminal_state(f,'before-head-revoke');handle=self.authorize(self.terminal_request(f,sid));self.revoke(f);self.finish_terminal(handle,False)
        assert self.terminal_state(f,'after-head-revoke')==baseline;self.mark('head-revocation-between-Authorize-and-Finalize-refuses-state-write')
        self.kubernetes.absent();self.forged_signature_case()
        self.kubernetes.absent();f,saved,sid=self.fresh_selected('terminal-key-revocation');baseline=self.terminal_state(f,'before-key-revoke');handle=self.authorize(self.terminal_request(f,sid))
        f.c.connect('opstore_security').ok(f"SELECT pipeline_security.revoke_witness_key('{m.base.KEY}','revoked','Pod-terminal-stand','fixture-operator');")
        self.finish_terminal(handle,False);assert self.terminal_state(f,'after-key-revoke')==baseline;self.mark('Witness-key-revocation-between-Authorize-and-Finalize-refuses-state-write')
        self.runtime_events=self.pod_events();self.runtime_creates=self.runtime_audit();assert len(self.runtime_events)==48 and len(self.runtime_creates)==5,(len(self.runtime_events),len(self.runtime_creates))
        assert all(e['responseStatus']['code']==200 and e['verb'] in ('get','list') for e in self.runtime_events)
        assert all(e['responseStatus']['code']==201 and e['verb']=='create' for e in self.runtime_creates)
        self.mark('actual-five-Creates-forty-eight-Witness-reads-terminal-metadata-with-no-binding-or-outcome')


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
        with tempfile.TemporaryDirectory(prefix='pod-terminal-',dir=private) as tmp:
            suite=Suite(out,kind.qualified.GO,kind.qualified.PG,Path(tmp),'172.30.223.0/24',kind=args.kind,kubectl=args.kubectl,subnet=args.kind_subnet,manifest=args.cilium_manifest,oci=args.oci_directory)
            try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigests={p.name:common.digest(p.read_bytes()) for p in suite.binary.iterdir() if p.is_file()})
            finally:
                if suite.all_cases:
                    try:report['allPodAudit']=suite.pod_events()
                    except Exception as error:report['diagnosticsUnavailable']=type(error).__name__
                report['cleanup']=suite.close() is True
    except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error))
    if suite:report.update(checks=suite.checks,processes=suite.processes,podProcesses=suite.pod_processes,podProofs=suite.pod_proofs,selections=suite.selections,terminalProcesses=suite.terminal_processes,terminalRaces=suite.terminal_races,states=suite.states,receipts=suite.receipts,dbAssertions=suite.db_assertions,badCrypto=suite.bad_crypto,sqlControls=suite.terminal_controls,apiAudit=suite.runtime_events,runtimeCreates=getattr(suite,'runtime_creates',[]),commands=suite.run.commands,authorityCommands=suite.floor.commands,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-start;report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_bytes(common.encoded(report,True));print('PASS: qualified Pod terminal metadata; binding/outcome v2 remain closed' if report['passed'] else 'FAIL: qualified Pod terminal or mandatory condition');return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
