#!/usr/bin/env python3
"""Owned real PG/kind signed-Pod selection, locked CAS and lost COMMIT recovery.

Runtime processes have only their own explicit Controller/selector and head
credentials. This creates metadata, never success, ownership or an outcome.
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
pod=module('selected_pod_live',ROOT/'conformance/podobservation/check.py')
fault=module('selected_pod_fault',Path(__file__).with_name('fault.py'))
common,kind,joined,m=pod.common,pod.kind,pod.joined,pod.m
LOGIN='pod_selector'


class Suite(pod.Suite):
    """Real old PEP/Pod Witness plus a separately enrolled selector LOGIN."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.selections=[];self.races=[];self.children=[];self.selection_controls=[];self.accounting=[];self.selection_counts=[]

    def setup(self):
        super().setup()
        self.stand.script('postgres',f"CREATE ROLE {LOGIN} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT pipeline_pod_controller,pipeline_pod_selector TO {LOGIN};")
        self.stand.script('release_template',f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='{LOGIN}';")
        self.cert('pod-selector-db',LOGIN,'clientAuth')
        hba=self.stand.script('postgres','SHOW hba_file;').strip();path=self.private/'selector-hba.conf'
        path.write_text('local all all trust\n'+''.join('hostssl all '+role+' 0.0.0.0/0 cert\n' for role in ('admit_authorizer_a','admit_intake_a','admit_guard_a',joined.EXECUTOR,'opstore_controller','opstore_witness',pod.POD_LOGIN,LOGIN))+'host all all 0.0.0.0/0 reject\n')
        self.stand.run(['docker','cp',str(path),self.stand.name+':'+hba]);self.stand.script('postgres','SELECT pg_reload_conf();')
        self.selection_client=self.temporary/'selector';self.selection_client.mkdir(mode=0o700)
        for src,dest in [('ca.pem','ca.pem'),('pod-selector-db.pem','db.pem'),('pod-selector-db.key','db.key'),('witness-root.pem','root.pem')]:shutil.copyfile(self.private/src,self.selection_client/dest)
        (self.selection_client/'trust.json').write_bytes((self.out/'public/witness-trust.json').read_bytes())
        self.run.checked_container([(ROOT,'/src',True),(ROOT/'tmp/security-tools/modcache','/modules',True),(ROOT/'tmp/security-tools/gocache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/','./cmd/aprime-pod-select','./cmd/aprime-pod-selection-read','./conformance/podselection/fixture'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')
        self.mark('separate-selector-LOGIN-no-Kube-signing-or-raw-table-capability')

    def configure_pod(self,f,inputs):
        super().configure_pod(f,inputs)
        config=json.loads((self.pod_clients['controller']/'config.json').read_text());config['Database']['User']=LOGIN
        (self.selection_client/'config.json').write_bytes(common.encoded(config));(self.selection_client/'retained.json').write_bytes(common.encoded(self.pod_expected))
        (self.out/'public'/('selector-'+f.aid+'-bootstrap.json')).write_bytes(common.encoded(dict(Config=config,Retained=self.pod_expected),True))
        self.selector=f.c.connect(LOGIN)

    def command(self,binary,*args):
        return ['docker','run','--rm','-i','--pull=never','--network','host','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--label',self.run.label,
            '--mount',f'type=bind,src={self.selection_client},dst=/client,readonly','--mount',f'type=bind,src={self.pod_heads["controller"]},dst=/authority,readonly','--mount',f'type=bind,src={self.binary},dst=/binary,readonly',self.run.image,'/binary/'+binary,*args]

    def request(self,f):
        current=json.loads(self.selector.value(f"SELECT pipeline_api.load_pod_selection('{f.aid}');"))
        return dict(SelectionID=str(uuid.uuid4()),Conditions=current['Conditions'])

    def record(self,request,success=True,config='config.json'):
        (self.selection_client/'request.json').write_bytes(common.encoded(request))
        run=self.run.command(self.command('aprime-pod-select','/client/'+config,'/client/retained.json','/client/request.json'),timeout=40)
        self.selections.append(dict(request=request,process=run));assert run['exitCode']==(0 if success else 1),run
        if not success:assert not run['stdout'] and run['stderr'],run
        return json.loads(run['stdout']) if success else run

    def read_selection(self,sid):
        run=self.run.command(self.command('aprime-pod-selection-read','/client/config.json',sid),timeout=40)
        self.selections.append(dict(historical=sid,process=run));assert run['exitCode']==0,run
        result=json.loads(run['stdout']);assert result['Historical'] is True and result['Record']['Binding']['SelectionID']==sid,result
        return result['Record']

    def start_proposal(self,request,stage='prepared'):
        name='request-'+request['SelectionID']+'.json';(self.selection_client/name).write_bytes(common.encoded(request))
        command=self.command('fixture','/client/config.json','/client/retained.json','/client/'+name,stage)
        child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1);self.children.append(child)
        assert select.select([child.stdout],[],[],25)[0],'fixture stage timeout'
        line=child.stdout.readline();assert json.loads(line)==dict(Stage=stage),line
        return child,dict(request=request,stage=stage,argv=command,pause=line)

    def finish(self,handle,success):
        child,record=handle;child.stdin.write('continue\n');child.stdin.flush();child.stdin.close();child.stdin=None
        stdout,stderr=child.communicate(timeout=35);self.children.remove(child);record.update(exitCode=child.returncode,stdout=stdout,stderr=stderr);self.races.append(record)
        assert child.returncode==(0 if success else 1),record
        if not success:assert not stdout and stderr,record
        return json.loads(stdout) if success else record

    def count(self,f):
        return int(f.c.admin.value('SELECT count(*) FROM pipeline_admission.pod_selections;'))

    def state(self,f):
        value=json.loads(f.c.admin.value(f"SELECT jsonb_build_object('attempt',a.state,'attemptVersion',a.state_version,'operation',o.state,'operationVersion',o.state_version,'bindings',(SELECT count(*) FROM pipeline_core.resource_bindings),'outcomes',(SELECT count(*) FROM pipeline_admission.outcome_attestations),'holds',(SELECT count(*) FROM aprime_gate.holds)) FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id) JOIN pipeline_core.operations o USING(operation_id) WHERE a.attempt_id='{f.aid}';"));self.accounting.append(value);return value

    def sql_checks(self,f,record):
        command=dict(Binding=copy.deepcopy(record['Binding']),Conditions=self.request(f)['Conditions']);command['Binding']['SelectionID']=str(uuid.uuid4());command['Conditions']['AttemptVersion']+=1
        statement=f"SELECT pipeline_api.record_pod_selection('{f.aid}',{pod.q(json.dumps(command))}::jsonb);"
        self.selector.expect(statement,'40001','CAS conflict','Pod selection ignored caller Attempt version')
        definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.record_pod_selection(uuid,jsonb)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
        anchor="c IS DISTINCT FROM info->'Conditions'";assert definition.count(anchor)==1
        before=self.count(f);f.c.admin.ok(definition.replace(anchor,'false'));self.selector.ok('BEGIN;')
        try:
            try:self.selector.expect(statement,'40001','CAS conflict','Pod-selection-CAS-was-ignored')
            except m.base.OracleFailure as error:
                assert str(error).startswith('Pod-selection-CAS-was-ignored:') and 'got 00000:' in str(error),error
                self.selection_controls.append(dict(name='CAS',detected=True,diagnostic=str(error)))
            else:raise AssertionError('SQL selection CAS removal had no named RED')
        finally:self.selector.ok('ROLLBACK;');f.c.admin.ok(definition)
        assert self.count(f)==before;self.selector.expect(statement,'40001','CAS conflict','restored Pod selection CAS missing')
        for field in ('EnvelopeDigest','TemplateDigest','DeploymentUID','ReplicaSetUID','PodUID','ImageID','NodeName','Head','Qualification'):
            invalid=dict(Binding=copy.deepcopy(record['Binding']),Conditions=self.request(f)['Conditions']);invalid['Binding']['SelectionID']=str(uuid.uuid4())
            if field=='Head':invalid['Binding'][field]['Revision']+=1
            elif field=='Qualification':invalid['Binding'][field]['revision']+=1
            else:invalid['Binding'][field]='sha256:'+'0'*64 if 'Digest' in field else 'foreign-field'
            self.selector.expect(f"SELECT pipeline_api.record_pod_selection('{f.aid}',{pod.q(json.dumps(invalid))}::jsonb);",'23514','exact proof binding conflict','SQL selected a different '+field)
        for role in ('opstore_controller',pod.POD_LOGIN):f.c.connect(role).expect(f"SELECT pipeline_api.load_pod_selection('{f.aid}');",'42501','permission denied','read-only/Witness received selector capability')
        for query in ['SELECT * FROM pipeline_admission.pod_selections;','UPDATE pipeline_admission.pod_selection_heads SET version=0;','SET ROLE pipeline_owner;']:
            self.selector.expect(query,'42501','permission denied','selector obtained raw-table/owner authority')
        self.selector.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;');self.selector.expect(f"SELECT pipeline_api.load_pod_selection('{f.aid}');",'25001','READ COMMITTED','selection accepted stale transaction snapshot');self.selector.ok('ROLLBACK;')
        self.stand.script('postgres','CREATE ROLE foreign_pod_selector LOGIN;GRANT pipeline_pod_controller,pipeline_pod_selector TO foreign_pod_selector;')
        f.c.admin.ok(f"INSERT INTO pipeline_admission.pod_principals SELECT rolname,oid,'controller','{m.ad.SCOPE_B}',NULL FROM pg_roles WHERE rolname='foreign_pod_selector';")
        foreign=f.c.connect('foreign_pod_selector');query=f"SELECT pipeline_api.read_pod_selection('{record['Binding']['SelectionID']}');"
        foreign.expect(query,'42501','not found in scope','foreign selection readable')
        definition=bytes.fromhex(f.c.admin.value("SELECT encode(convert_to(pg_get_functiondef('pipeline_api.read_pod_selection(uuid)'::regprocedure),'UTF8'),'hex');")).decode().rstrip().rstrip(';')+';'
        anchor='AND p.scope_id=actor.scope_id';assert definition.count(anchor)==1;f.c.admin.ok(definition.replace(anchor,''))
        try:
            try:foreign.expect(query,'42501','not found in scope','foreign-Pod-selection-was-readable')
            except m.base.OracleFailure as error:
                assert str(error).startswith('foreign-Pod-selection-was-readable:') and 'got 00000:' in str(error),error
                self.selection_controls.append(dict(name='historical-scope',detected=True,diagnostic=str(error)))
            else:raise AssertionError('history scope removal had no semantic RED')
        finally:f.c.admin.ok(definition)
        foreign.expect(query,'42501','not found in scope','restored historical scope missing')
        foreign.close();self.stand.script('postgres','DROP ROLE foreign_pod_selector;CREATE ROLE foreign_pod_selector LOGIN;GRANT pipeline_pod_controller,pipeline_pod_selector TO foreign_pod_selector;')
        foreign=f.c.connect('foreign_pod_selector');foreign.expect('SELECT pipeline_api.pod_clock();','42501','LOGIN/OID/purpose denied','recreated selector inherited old OID enrollment')
        f.c.admin.ok("UPDATE pipeline_admission.pod_principals SET role_oid='foreign_pod_selector'::regrole::OID WHERE login='foreign_pod_selector';")
        assert json.loads(foreign.value('SELECT pipeline_api.pod_clock();'))['StoreID']==joined.admission.STORE
        self.mark('actual-selector-CAS-scope-RC-ACL-and-two-SQL-removal-controls')

    def cases(self):
        f,_=self.start('qualified-Pod-selection');saved=self.collect_pod(f,self.issue_pod(f));initial=self.state(f)
        request=self.request(f);receipt=self.record(request);record=self.read_selection(request['SelectionID']);assert receipt['Version']==record['Version']==1 and self.state(f)==initial
        self.record(request,False);assert self.count(f)==1
        self.mark('actual-signed-Pod-selection-and-historical-read-with-no-verdict-binding-or-replay')
        handle=self.start_proposal(self.request(f));self.record(self.request(f));self.finish(handle,False);assert self.count(f)==2
        self.mark('prepared-proposal-refuses-concurrent-selection-head-advance')
        handle=self.start_proposal(self.request(f));pending=self.issue_pod(f);self.finish(handle,False);assert self.count(f)==2
        saved=self.collect_pod(f,pending)
        handle=self.start_proposal(self.request(f));saved=self.collect_pod(f,self.issue_pod(f));self.finish(handle,False);assert self.count(f)==2
        receipt=self.record(self.request(f));record=self.read_selection(receipt['SelectionID']);assert self.count(f)==3
        self.mark('newer-pending-and-new-valid-round-cannot-replace-prepared-exact-proof')
        self.sql_checks(f,record)
        request=self.request(f);f.c.admin.ok("CREATE FUNCTION pipeline_admission.pod_head_fault() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced Pod selection head fault' USING ERRCODE='23514'; END $$; CREATE TRIGGER pod_head_fault BEFORE INSERT OR UPDATE ON pipeline_admission.pod_selection_heads FOR EACH ROW EXECUTE FUNCTION pipeline_admission.pod_head_fault();")
        try:self.record(request,False)
        finally:f.c.admin.ok('DROP TRIGGER pod_head_fault ON pipeline_admission.pod_selection_heads;DROP FUNCTION pipeline_admission.pod_head_fault();')
        assert self.count(f)==3;self.mark('late-head-write-failure-rolls-back-immutable-Pod-selection')
        request=self.request(f);cfg=json.loads((self.selection_client/'config.json').read_text());private=self.temporary/'selection-fault';private.mkdir(mode=0o700)
        for src,dest in [('ca.pem','ca.pem'),('database.pem','database.pem'),('database.key','database.key'),('pod-selector-db.pem','db-client.pem'),('pod-selector-db.key','db-client.key')]:shutil.copyfile(self.private/src,private/dest)
        proxy=fault.SelectionCommitLoss(private,self.address);cfg['Database'].update(Address='127.0.0.1',Port=proxy.port);(self.selection_client/'proxy.json').write_bytes(common.encoded(cfg))
        try:self.record(request,False,'proxy.json');assert proxy.committed.wait(3) and not proxy.errors,proxy.errors
        finally:proxy.close()
        recovered=self.read_selection(request['SelectionID']);assert recovered['Version']==4 and self.count(f)==4
        self.record(request,False);assert self.count(f)==4
        self.mark('actual-lost-record-COMMIT-withholds-receipt-and-stable-ID-recovers-once')
        handle=self.start_proposal(self.request(f),'locked');waiter=f.c.connect('opstore_controller');pid=int(waiter.value('SELECT pg_backend_pid();'));rid=str(uuid.uuid4())
        query=f"SELECT pipeline_api.issue_pod_observation('{rid}','{f.aid}','{self.expected['ResourceID']}','{m.base.KEY}',60000);"
        worker,outcome=m.outcome.finalize.start_call(waiter,query);deadline=time.monotonic()+5;blocked=False
        while time.monotonic()<deadline:
            if f.c.admin.value(f"SELECT coalesce(wait_event_type,'') FROM pg_stat_activity WHERE pid={pid};")=='Lock':blocked=True;break
            time.sleep(.05)
        assert blocked,'issuer did not queue behind real selection locks';self.finish(handle,True);worker.join(5);assert not worker.is_alive() and outcome.get('result',(None,))[0]=='00000',outcome
        assert self.count(f)==5;self.inspect_pod();self.mark('actual-queued-new-round-waits-for-selection-COMMIT-then-blocks-old-proof')
        for ordinal in range(1,9):
            if ordinal==1:self.pod_witness.value(f"SELECT pipeline_api.claim_pod_observation('{rid}');")
            self.pod_witness.value(f"SELECT pipeline_api.charge_pod_contact('{rid}',{ordinal});")
        info=json.loads(self.pod_witness.value(f"SELECT pipeline_api.load_pod_observation('{rid}');"));message=json.loads(base64.b64decode(saved['Signed']['Payload']))
        identity=info['Challenge']['identity']
        for key in ('issuedAt','expiresAt'):identity[key]=dt.datetime.fromisoformat(identity[key].replace('Z','+00:00')).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.')+'Z'
        message['challenge']=dict(identity=identity,templateDigest=info['Challenge']['templateDigest']);payload=common.encoded(message);envelope,_=self.dsse('application/vnd.aprime.pod-observation.v1+json',payload,'issuer')
        self.pod_witness.value(f"SELECT pipeline_api.submit_pod_observation('{rid}','{uuid.uuid4()}',decode('{payload.hex()}','hex'),decode('{common.encoded(envelope).hex()}','hex'));")
        self.record(self.request(f),False);assert self.count(f)==5;self.mark('allowed-SQL-byte-admission-with-wrong-key-cannot-create-verified-selection')
        self.collect_pod(f,self.issue_pod(f));receipt=self.record(self.request(f));assert self.count(f)==6 and self.state(f)==initial
        request=self.request(f);self.revoke(f);self.record(request,False);self.read_selection(receipt['SelectionID']);assert self.count(f)==6
        self.selection_counts.append(dict(database=f.c.name,attempt=f.aid,count=self.count(f)))
        self.mark('head-revocation-refuses-new-record-but-historical-lookup-remains-data')
        self.kubernetes.absent();f,_=self.start('selected-Pod-key-revocation');self.collect_pod(f,self.issue_pod(f));receipt=self.record(self.request(f));request=self.request(f)
        f.c.connect('opstore_security').ok(f"SELECT pipeline_security.revoke_witness_key('{m.base.KEY}','revoked','Pod-selection-stand','fixture-operator');")
        self.record(request,False);self.read_selection(receipt['SelectionID']);assert self.count(f)==1,('second isolated case row count',self.count(f))
        self.selection_counts.append(dict(database=f.c.name,attempt=f.aid,count=self.count(f)));assert sum(x['count'] for x in self.selection_counts)==7,self.selection_counts
        self.mark('current-key-revocation-blocks-record-with-historical-metadata-readable')
        self.runtime_events=self.pod_events();self.runtime_creates=self.runtime_audit();assert len(self.runtime_events)==40 and len(self.runtime_creates)==2
        assert all(e['responseStatus']['code']==200 and e['verb'] in ('get','list') for e in self.runtime_events)
        assert all(e['responseStatus']['code']==201 and e['verb']=='create' for e in self.runtime_creates)
        final=self.state(f);assert final['attempt']=='verifying' and final['operation']=='indeterminate' and final['bindings']==final['outcomes']==0
        self.mark('actual-two-Creates-forty-Witness-reads-seven-selections-no-terminal-or-outcome')

    def close(self):
        for child in self.children:
            child.kill();child.communicate(timeout=5)
        self.children=[];return super().close()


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
        with tempfile.TemporaryDirectory(prefix='pod-selection-',dir=private) as tmp:
            suite=Suite(out,kind.qualified.GO,kind.qualified.PG,Path(tmp),'172.30.223.0/24',kind=args.kind,kubectl=args.kubectl,subnet=args.kind_subnet,manifest=args.cilium_manifest,oci=args.oci_directory)
            try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigests={p.name:common.digest(p.read_bytes()) for p in suite.binary.iterdir() if p.is_file()})
            finally:
                if suite.all_cases:
                    try:report['allPodAudit']=suite.pod_events()
                    except Exception as error:report['diagnosticsUnavailable']=type(error).__name__
                report['cleanup']=suite.close() is True
    except Exception as error:report.update(passed=False,errorType=type(error).__name__,diagnostic=str(error))
    if suite:report.update(checks=suite.checks,processes=suite.processes,podProcesses=suite.pod_processes,podProofs=suite.pod_proofs,selections=suite.selections,races=suite.races,selectionCounts=suite.selection_counts,accounting=suite.accounting,apiAudit=suite.runtime_events,runtimeCreates=getattr(suite,'runtime_creates',[]),sqlControls=suite.selection_controls,commands=suite.run.commands,authorityCommands=suite.floor.commands,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-start;report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_bytes(common.encoded(report,True));print('PASS: qualified Pod selection; terminal v2 remains closed' if report['passed'] else 'FAIL: qualified Pod selection or mandatory condition');return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
