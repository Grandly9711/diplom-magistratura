#!/usr/bin/env python3
"""AD-03: stable admitted plan and coordinator-issued per-Attempt sessions.

Only owned disposable historical PostgreSQL is accepted, never an endpoint.
Legacy/new fixture clients expose the same lifetime oracle on their actual APIs;
SQL configuration/signature metadata remains distinct from TLS and cryptography.
"""
import argparse
import difflib
import hashlib
import importlib.util
import json
import tarfile
from pathlib import Path
import time
import uuid

HERE = Path(__file__).resolve()
spec = importlib.util.spec_from_file_location("session_hygiene", HERE.with_name("authority_hygiene.py"))
hygiene = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hygiene)
outcome = hygiene.outcome
scope, ad, base, sql, q = outcome.scope, outcome.ad, outcome.base, outcome.sql, outcome.q
MIGRATION = base.ROOT / "sql/operationstore/012_attempt_sessions.sql"
HYGIENE = base.ROOT / "sql/operationstore/011_authority_hygiene.sql"
VECTORS = base.ROOT / "internal/adapters/postgresql/admissioncodec/testdata/plan-v2.json"
GO_TEST = VECTORS.parent.parent / "plan_v2_test.go"
PREDECESSOR_ARCHIVE = base.ROOT / 'handoff/ATTEMPT-SESSIONS-codex-2026-10-26-evidence/raw-runs.tar.gz'
PREDECESSOR_SHA256 = '8b533ce82911f30baae975ae4c4d324c31c04328c324cf3c744bd9cdcf8941e4'
PROPOSAL_SESSIONS = {}


class Flow(scope.ORIGINAL_FLOW):
    """Capability-separated clients; legacy fixtures use their actual 011 APIs."""
    def __init__(self,c,suffix='a',kind='create',sealed=True,effect=True,guard=True,item=True,
                 legacy=False,ttl=600000,sessions=True,authorization=None):
        self.c,self.legacy,self.kind,self.suffix=c,legacy,kind,suffix
        self.fixture_authorization=authorization or scope.AUTH[suffix]
        self.grants={}
        self.sessions={purpose:c.connect('admit_'+purpose+'_'+suffix) for purpose in ad.PURPOSES}
        self.intake,self.planner,self.worker,self.observer,self.guard=(self.sessions[p] for p in ad.PURPOSES)
        self.coordinator=c.connect('admit_coordinator_'+suffix)
        self.iid,self.sid,self.osid,self.pid,self.aid,self.oid,self.gid=[str(uuid.uuid4()) for _ in range(7)]
        self.body=b'{"spec":{"template":{"spec":{"containers":[{"name":"app","image":"example@sha256:abc"}]}}}}'
        self.doc=dict(intent_id=self.iid,revision=1,stream='session-'+self.iid,request_key='session-'+self.iid,
                      principal='authenticated:test-user',transport='direct_mtls',name='test-app',container='app',
                      payload_digest='template-ref-v1',artifact_digest='sha256:artifact-v1',authorization=self.fixture_authorization,
                      policy='guard-policy-v1',template_hex=self.body.hex())
        self.accept()
        if not legacy:
            self.op=self.planner.value(sql('prepare_admitted_plan',self.iid,1,self.pid))
        if sessions:
            self.issue(self.sid,'worker',ttl)
            self.issue(self.osid,'observer')
        if legacy:
            self.op=self.planner.value(sql('prepare_admitted_plan',self.iid,1,self.sid,self.pid))
        if not item:
            return
        self.append()
        if not sealed:
            return
        self.digest=self.planner.value(sql('seal_admitted_plan',self.pid,1))
        if effect:
            self.create_effect()
            self.propose()
            if guard:
                self.allow()

    def accept(self,head=0):
        self.doc['authorization']=self.fixture_authorization
        return scope.ORIGINAL_FLOW.accept(self,head)

    def issue(self,sid,purpose='worker',ttl=600000,beneficiary=None):
        beneficiary=beneficiary or 'admit_'+purpose+'_'+self.suffix
        epoch=int(self.c.admin.value('SELECT current_epoch FROM pipeline_core.executor_fence;'))
        rid=str(uuid.uuid4())
        self.grants[sid]=dict(beneficiary=beneficiary,epoch=epoch,rid=rid,ttl=ttl)
        if self.legacy:
            return self.sessions[purpose].value(sql('admit_session',self.iid,self.doc['revision'],sid,rid,ttl,'fixture-config','label'))
        return self.coordinator.value(sql('issue_admitted_session',self.iid,self.doc['revision'],beneficiary,epoch,sid,rid,ttl,'fixture-config','label'))

    def create_effect(self):
        self.eid=self.worker.accept(sql('create_admitted_effect',self.pid,0),'ephemeral session killed stable plan')[0]
        PROPOSAL_SESSIONS[self.eid]=self.sid

    def propose(self):
        values=[self.eid,self.aid]+([] if self.legacy else [self.sid])
        self.worker.value(sql('propose_admitted_attempt',*values))

    def allow(self,verdict='allow',reason='test:allowed',ttl=600000):
        self.observer.value(sql('observe_admitted_item',self.pid,0,self.osid,self.oid,'missing','trusted',600000))
        self.guard.value(sql('record_admitted_guard',self.aid,self.oid,self.gid,verdict,reason,ttl))

    def dispatch(self):
        self.step('reserved',0)
        self.step('executing',1)


def wait_expired(f):
    """Observe actual DB-clock expiry; an operator never rewrites session time."""
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        if f.c.admin.value(f"SELECT clock_timestamp()>=valid_until FROM pipeline_core.kube_sessions WHERE kube_session_id='{f.sid}';")=='t':
            return
        time.sleep(0.03)
    raise base.SetupFailure('short session did not expire on DB clock')


def lifetime(c, legacy, failover):
    f=Flow(c,legacy=legacy,ttl=2000,effect=False)
    if failover:
        epoch=int(c.admin.value('SELECT current_epoch FROM pipeline_core.executor_fence;'))
        c.connect('admit_platform').value(sql('manage_admission_epoch',str(uuid.uuid4()),epoch,'advance','test-failover',600000))
    else:
        wait_expired(f)
    f.create_effect()
    f.sid,f.osid=str(uuid.uuid4()),str(uuid.uuid4())
    f.issue(f.sid)
    f.issue(f.osid,'observer')
    f.propose()
    f.allow()
    f.dispatch()
    base.require(c.admin.value(f"SELECT plan_digest FROM pipeline_core.deployment_plans WHERE plan_id='{f.pid}';")==f.digest,
                 'session recovery changed immutable plan digest')


def worker_issuance(c, legacy):
    f=Flow(c,legacy=legacy,effect=False)
    c.connect(f.worker.role).expect(sql('admit_session',f.iid,1,str(uuid.uuid4()),str(uuid.uuid4()),600000,'self-issued','label'),
                    '42501','permission denied','worker still issued its own session')


def finish(f, reason, version=1):
    """Saved non-Allow belongs to workers; every cancellation belongs to coordinator."""
    if reason in ('GuardDenied','GuardNoOp'):
        return f.worker.value(sql('finish_admitted_attempt',f.aid,version,reason))
    return f.coordinator.value(coordinator_call(f,reason,version))


def stable(c):
    f=Flow(c,sessions=False,effect=False)
    base.require(c.admin.value(f"SELECT (h.kube_session_id IS NULL AND o.kube_session_id IS NULL) "
                 f"FROM pipeline_core.deployment_plans h JOIN pipeline_core.operations o ON o.operation_id='{f.op}' "
                 f"WHERE h.plan_id='{f.pid}';")=='t','stable plan requires an ephemeral session')
    f.planner.expect(sql('prepare_admitted_plan',f.iid,1,str(uuid.uuid4())), '23505',
                     'duplicate key','second plan for one revision accepted')
    f.issue(f.sid)
    f.issue(f.osid,'observer')
    f.create_effect(); f.propose(); f.allow(); f.dispatch()


def framing(domain,fields):
    """Independent byte oracle: UTF-8 lengths, NULL distinct from empty, no SQL codec call."""
    result=str(len(domain.encode())).encode()+b':'+domain.encode()
    for field in fields:
        result+=b'-:' if field is None else str(len(field.encode())).encode()+b':'+field.encode()
    return result


def plan_digest(c):
    ad.codec(c)
    for vector in json.loads(VECTORS.read_text()):
        fields='ARRAY['+','.join(q(v) for v in vector['fields'])+']::text[]'
        row=c.admin.value('SELECT encode(pipeline_admission.frame('+q(vector['domain'])+','+fields+"),'hex')||'|'||"
                          'pipeline_admission.digest('+q(vector['domain'])+','+fields+');')
        base.require(row==vector['hex']+'|'+vector['digest'],'plan-v2 SQL/Go golden mismatch')
    f=Flow(c,effect=False,sessions=False)
    fields=json.loads(c.admin.value(f"""SELECT jsonb_build_array(p.intent_id::text,p.revision::text,p.operation_id::text,p.scope_id::text,
        ai.owner_instance_id::text,ai.cluster_identity_id::text,h.strategy,h.inventory_digest,
        p.container,i.principal_ref,i.request_key,i.transport,ai.payload_digest,i.template_digest,ai.artifact_digest,
        ai.artifact_authorization_id::text,ai.guard_policy_digest)::text
      FROM pipeline_admission.plans p JOIN pipeline_core.deployment_plans h USING(plan_id)
        JOIN pipeline_admission.intents i ON i.intent_id=p.intent_id AND i.revision=p.revision
        JOIN pipeline_core.accepted_intents ai ON ai.intent_id=p.intent_id AND ai.revision=p.revision WHERE p.plan_id='{f.pid}';"""))
    expected='sha256:'+hashlib.sha256(framing('aprime/plan/v2',fields)).hexdigest()
    base.require(f.digest==expected,'sealed plan did not use stable v2 identity')


def stale_barrier(c, phase, epoch=False):
    f=Flow(c,ttl=2000)
    if phase=='marker':
        f.step('reserved',0)
    if epoch:
        old=int(c.admin.value('SELECT current_epoch FROM pipeline_core.executor_fence;'))
        c.connect('admit_platform').value(sql('manage_admission_epoch',str(uuid.uuid4()),old,'advance','test',600000))
    else:
        wait_expired(f)
    c.connect(f.worker.role).expect(sql('step_admitted_attempt',f.aid,1 if phase=='marker' else 0,
                        'executing' if phase=='marker' else 'reserved'), '23514',
                    'session capability, beneficiary, epoch or lifetime mismatch','stale session crossed '+phase)


def grant_replay(c):
    f=Flow(c,effect=False,ttl=2000)
    args=f.grants[f.sid]
    before=c.admin.value(f"SELECT valid_until FROM pipeline_core.kube_sessions WHERE kube_session_id='{f.sid}';")
    wait_expired(f)
    command=sql('issue_admitted_session',f.iid,1,args['beneficiary'],args['epoch'],f.sid,args['rid'],args['ttl'],'fixture-config','label')
    base.require(f.coordinator.value(command)==f.sid,'historical grant replay lost identity')
    base.require(c.admin.value(f"SELECT valid_until FROM pipeline_core.kube_sessions WHERE kube_session_id='{f.sid}';")==before,
                 'replay renewed expired session')
    f.create_effect()
    c.connect(f.worker.role).expect(sql('propose_admitted_attempt',f.eid,f.aid,f.sid),'23514','session capability',
                    'replayed expired grant authorized a new Attempt')
    f.coordinator.expect(command.replace("'fixture-config'","'different'"),'23514','session grant replay conflict',
                         'session grant replay changed immutable input')


def foreign_grant(c):
    f=Flow(c,effect=False)
    epoch=f.grants[f.sid]['epoch']
    c.connect('admit_coordinator_b').expect(sql('issue_admitted_session',f.iid,1,'admit_worker_a',epoch,
        str(uuid.uuid4()),str(uuid.uuid4()),600000,'cfg','label'),'42501','session issuer scope denied',
        'foreign coordinator issued session')
    for receiver in ['admit_worker_b','admit_planner_a']:
        f.coordinator.expect(sql('issue_admitted_session',f.iid,1,receiver,epoch,str(uuid.uuid4()),
            str(uuid.uuid4()),600000,'cfg','label'),'42501','session beneficiary scope/purpose denied',
            'coordinator issued foreign or non-runtime session')
    f.create_effect()
    c.connect(f.worker.role).expect(sql('propose_admitted_attempt',f.eid,f.aid,f.osid),'23514','session capability',
                    'Observe session authorized mutation')


def grant_incarnation(c, issuer):
    f=Flow(c,effect=False)
    role='grant_'+uuid.uuid4().hex[:20]
    purpose='coordinator' if issuer else 'worker'
    group='pipeline_coordinator' if issuer else 'pipeline_writer'
    c.admin.ok(f"CREATE ROLE {role} LOGIN; GRANT {group} TO {role}; "
               f"INSERT INTO pipeline_admission.principals(login,purpose,scope_id,role_oid) "
               f"VALUES('{role}','{purpose}','{ad.SCOPE_A}','{role}'::regrole::oid);")
    if issuer: f.coordinator=c.connect(role)
    else: f.worker=c.connect(role)
    receiver='admit_worker_a' if issuer else role
    f.sid=str(uuid.uuid4()); f.issue(f.sid,beneficiary=receiver)
    # Operator scenario: explicit requalification must not rebind old immutable grants.
    c.admin.ok(f'ALTER ROLE {role} RENAME TO {role}_old; CREATE ROLE {role} LOGIN;')
    c.admin.ok(f"GRANT {group} TO {role}; UPDATE pipeline_admission.principals "
               f"SET role_oid='{role}'::regrole::oid WHERE login='{role}';")
    if issuer: f.coordinator=c.connect(role)
    else: f.worker=c.connect(role)
    f.create_effect()
    c.connect(f.worker.role).expect(sql('propose_admitted_attempt',f.eid,f.aid,f.sid),'23514','session capability',
                    'requalified role borrowed old session grant')
    f.sid=str(uuid.uuid4()); f.issue(f.sid,beneficiary=receiver); f.propose()


def denial(c, verdict):
    f=Flow(c,guard=False,ttl=2000)
    f.observer.value(sql('observe_admitted_item',f.pid,0,f.osid,f.oid,'missing','trusted',600000))
    wait_expired(f)
    f.guard.value(sql('record_admitted_guard',f.aid,f.oid,f.gid,verdict,'test:terminal',600000))
    reason='GuardDenied' if verdict=='deny' else 'GuardNoOp'
    c.connect(f.worker.role).expect(sql('finish_admitted_attempt',f.aid,0,'RecoveryBeforeDispatch'),'42501',
                    'worker cannot cancel Attempt','deny/noop became retriable cancellation')
    base.require(finish(f,reason,0)=='1','wrong terminal version')
    base.require(finish(f,reason,0)=='1','termination replay did not return historical version')
    expected='denied' if verdict=='deny' else 'noop'
    base.require(outcome.status(f)==expected+'|true|'+reason,'terminal Guard did not project Operation')
    c.connect(f.worker.role).expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),f.sid),'23514',
                    'operation is not active deploy','terminal Guard permitted retry')


def recovery(c, expired=False, epoch=False):
    f=Flow(c,ttl=2000 if expired else 600000,guard=False)
    f.allow(ttl=2000 if not expired and not epoch else 600000)
    f.step('reserved',0)
    reason='GuardAllowExpiredBeforeDispatch'
    if not expired and not epoch:wait_guard_expired(f)
    if expired:
        wait_expired(f); reason='SessionExpiredBeforeDispatch'
    if epoch:
        old=f.grants[f.sid]['epoch']
        c.connect('admit_platform').value(sql('manage_admission_epoch',str(uuid.uuid4()),old,'advance','test',600000))
        reason='EpochChangedBeforeDispatch'
    base.require(finish(f,reason)=='2','Reserved cancellation lost version')
    base.require(outcome.status(f)=='active|false|','local cancellation closed Operation')
    base.require(c.admin.value(f"SELECT reason_code||'|'||state FROM pipeline_admission.attempt_terminations WHERE attempt_id='{f.aid}';")
                 ==reason+'|cancelled','typed termination proof missing')
    f.sid,f.osid,f.aid,f.oid,f.gid=[str(uuid.uuid4()) for _ in range(5)]
    f.issue(f.sid); f.issue(f.osid,'observer')
    f.propose(); f.allow(); f.dispatch()
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_core.effects WHERE operation_id='{f.op}';")=='1',
                 'retry replaced immutable Effect')


def termination_boundaries(c):
    f=Flow(c)
    f.worker.expect(sql('finish_admitted_attempt',f.aid,0,'RecoveryBeforeDispatch'),'42501',
                    'worker cannot cancel Attempt','worker bypassed coordinator Proposed cancellation')
    f.step('reserved',0)
    f.coordinator.expect(coordinator_call(f,'SessionExpiredBeforeDispatch',0),'23514','attempt version conflict',
                         'stale CAS terminated Attempt')
    f.coordinator.expect(coordinator_call(f,'SessionExpiredBeforeDispatch'),'23514',
                         'not supported by stored facts','forged expiry reason accepted')
    f.step('executing',1)
    f.coordinator.expect(coordinator_call(f,'SessionExpiredBeforeDispatch',2),'23514',
                         'cancellation requires proposed or reserved Attempt','termination erased dispatch marker')


def termination_atomicity(c):
    f=Flow(c,ttl=2000); f.step('reserved',0);wait_expired(f)
    c.admin.ok("CREATE FUNCTION public.break_termination() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN "
               "RAISE EXCEPTION 'injected termination failure' USING ERRCODE='23514'; END $$; "
               "CREATE TRIGGER break_termination BEFORE INSERT ON pipeline_admission.attempt_terminations "
               "FOR EACH ROW EXECUTE FUNCTION public.break_termination();")
    f.coordinator.expect(coordinator_call(f,'SessionExpiredBeforeDispatch'),'23514','injected termination failure',
                         'injected proof failure did not abort')
    base.require(c.admin.value(f"SELECT state||'|'||state_version FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")
                 =='reserved|1','termination failure partially changed Attempt')
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_audit.attempt_transitions WHERE attempt_id='{f.aid}';")=='2',
                 'termination failure left journal row')
    c.admin.ok('DROP TRIGGER break_termination ON pipeline_admission.attempt_terminations;')
    f.coordinator.ok('BEGIN; SET CONSTRAINTS ALL IMMEDIATE;')
    finish(f,'SessionExpiredBeforeDispatch');f.coordinator.ok('COMMIT;')
    f.worker.expect("UPDATE pipeline_admission.attempt_terminations SET reason_code='GuardDenied';",'42501',
                    'permission denied','writer rewrote typed proof')


def authorization_expiry(c):
    """Expire a real Authorizer metadata record; no admin timestamp rewriting."""
    args=scope.authority.release_args(c,artifact='sha256:artifact-v1',
        envelope=uuid.uuid4().bytes,payload=uuid.uuid4().bytes,
        expiry=c.admin.value("SELECT clock_timestamp()+interval '5 seconds';"))
    c.connect('admit_authorizer_a').value(scope.authority.release_command(args))
    f=Flow(c,authorization=args['id']); f.step('reserved',0)
    deadline=time.monotonic()+8
    while c.admin.value(f"SELECT clock_timestamp()>=valid_until FROM pipeline_security.artifact_authorizations "
                       f"WHERE artifact_authorization_id='{args['id']}';")!='t':
        if time.monotonic()>deadline: raise base.SetupFailure('authorization did not expire on DB clock')
        time.sleep(0.03)
    finish(f,'AuthorizationExpiredBeforeDispatch')
    base.require(outcome.status(f)=='rejected|true|AuthorizationExpiredBeforeDispatch',
                 'expired authorization did not close Operation with typed reason')
    c.connect(f.worker.role).expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),f.sid),'23514',
                    'operation is not active deploy','expired authorization permitted retry')


def denial_expired_context(c,verdict):
    """Persist a non-Allow after actual release, observation and worker-session expiry."""
    args=scope.authority.release_args(c,artifact='sha256:artifact-v1',
        envelope=uuid.uuid4().bytes,payload=uuid.uuid4().bytes,
        expiry=c.admin.value("SELECT clock_timestamp()+interval '4 seconds';"))
    c.connect('admit_authorizer_a').value(scope.authority.release_command(args))
    f=Flow(c,authorization=args['id'],guard=False,ttl=2000)
    f.observer.value(sql('observe_admitted_item',f.pid,0,f.osid,f.oid,'missing','trusted',100))
    deadline=time.monotonic()+8
    while c.admin.value(f"SELECT clock_timestamp()>=valid_until FROM pipeline_security.artifact_authorizations "
                       f"WHERE artifact_authorization_id='{args['id']}';")!='t':
        if time.monotonic()>deadline: raise base.SetupFailure('authorization did not expire on DB clock')
        time.sleep(0.03)
    f.guard.expect(sql('record_admitted_guard',f.aid,f.oid,str(uuid.uuid4()),'allow','test',600000),
                   '23514','scoped release authorization is not current','expired context issued Allow')
    f.guard.value(sql('record_admitted_guard',f.aid,f.oid,f.gid,verdict,'test:expired-context',600000))
    reason='GuardDenied' if verdict=='deny' else 'GuardNoOp'
    finish(f,reason,0)
    expected='denied' if verdict=='deny' else 'noop'
    base.require(outcome.status(f)==expected+'|true|'+reason,'expired context blocked saved non-Allow outcome')


def other_worker(c):
    f=Flow(c,ttl=2000)
    login='other_'+uuid.uuid4().hex[:20]
    c.admin.ok(f"CREATE ROLE {login} LOGIN; GRANT pipeline_writer TO {login}; "
               f"INSERT INTO pipeline_admission.principals(login,purpose,scope_id,role_oid) "
               f"VALUES('{login}','worker','{ad.SCOPE_A}','{login}'::regrole::oid);")
    other=c.connect(login)
    other.expect(sql('step_admitted_attempt',f.aid,0,'reserved'),'42501','attempt session beneficiary denied',
                 'same-scope worker sent another worker Attempt')
    f.step('reserved',0)
    other.expect(sql('step_admitted_attempt',f.aid,1,'executing'),'42501','attempt session beneficiary denied',
                 'same-scope worker crossed another worker marker')
    other.expect(sql('finish_admitted_attempt',f.aid,1,'RecoveryBeforeDispatch'),'42501','worker cannot cancel Attempt','other worker cancelled Reserved')
    wait_expired(f);finish(f,'SessionExpiredBeforeDispatch')
    f.worker=other
    f.sid,f.aid,f.oid,f.gid=[str(uuid.uuid4()) for _ in range(4)]
    f.issue(f.sid,beneficiary=login); f.propose(); f.allow(); f.dispatch()


def termination_race(c, first, commit):
    f=Flow(c,ttl=3000); f.step('reserved',0)
    marker=sql('step_admitted_attempt',f.aid,1,'executing')
    cancellation=coordinator_call(f,'SessionExpiredBeforeDispatch')
    holder=f.worker if first=='marker' else f.coordinator
    waiter=c.connect(f.coordinator.role if first=='marker' else f.worker.role)
    hp,wp=holder.value('SELECT pg_backend_pid();'),waiter.value('SELECT pg_backend_pid();')
    holder.ok('BEGIN;');worker=None
    try:
        if first=='marker':holder.value(marker);wait_expired(f)
        else:wait_expired(f);holder.value(cancellation)
        worker,result=outcome.finalize.start_call(waiter,cancellation if first=='marker' else marker)
        outcome.finalize.barrier(c,worker,result,hp,wp,'termination crossed uncommitted '+first)
        holder.ok('COMMIT;' if commit else 'ROLLBACK;')
        state,returned=outcome.finalize.completed(worker,result)
        expected='00000' if first=='marker' and not commit else '23514'
        base.require(state==expected,'marker/termination race wrong result: '+str(result))
        if state!='00000':
            base.require(('attempt version conflict' if commit else 'session capability') in result.get('error',''),
                         'race failed for unrelated reason')
        want=('executing|may_have_been_sent' if commit else 'cancelled|not_committed') if first=='marker' else ('cancelled|not_committed' if commit else 'reserved|not_committed')
        base.require(c.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")==want,
                     'marker/termination race lost durable winner')
    finally:
        holder.ok('ROLLBACK;')
        if worker: worker.join(timeout=5)


def install(stand,name,source):
    outcome.install(stand,name,outcome.MIGRATION.read_text())
    stand.script(name,HYGIENE.read_text())
    if source: stand.script(name,source)


def schema_state(c):
    """Include nullability/check constraints changed outside admission schema."""
    return outcome.catalog(c),c.admin.value("""SELECT jsonb_build_object(
      'view',pg_get_viewdef('pipeline_api.operation_status'::regclass,true),
      'use_fact_acls',(SELECT jsonb_agg(jsonb_build_array(c.oid,c.relacl::text,a.attnum,a.attacl::text) ORDER BY c.oid,a.attnum)
        FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid WHERE a.attnum>0 AND NOT a.attisdropped
          AND c.oid IN ('pipeline_core.budget_accounts'::regclass,'pipeline_core.budget_reservations'::regclass,
              'pipeline_core.recovery_episodes'::regclass,'pipeline_core.cooldowns'::regclass)),
      'receipt_triggers',(SELECT jsonb_agg(jsonb_build_array(t.oid,t.tgname,pg_get_triggerdef(t.oid)) ORDER BY t.oid)
        FROM pg_trigger t WHERE t.tgrelid='pipeline_audit.effect_receipts'::regclass),
      'columns',(SELECT jsonb_agg(jsonb_build_array(attrelid,attnum,attnotnull) ORDER BY attrelid,attnum)
        FROM pg_attribute WHERE attrelid IN ('pipeline_core.operations'::regclass,'pipeline_core.deployment_plans'::regclass)),
      'constraints',(SELECT jsonb_agg(jsonb_build_array(oid,conrelid,pg_get_constraintdef(oid)) ORDER BY oid)
        FROM pg_constraint WHERE connamespace IN ('pipeline_core'::regnamespace,'pipeline_admission'::regnamespace)))::text;""")


def refuse_install(c,source,message,with_plan=False):
    if with_plan: scope.ScopedFlow(c,effect=False)
    c.admin.ok('GRANT INSERT,UPDATE ON pipeline_core.budget_accounts TO admit_worker_b; GRANT UPDATE(reserved_value) ON pipeline_core.budget_accounts TO admit_worker_a;')
    before=schema_state(c)
    outcome.refuse_installation(c,source,message)
    base.require(schema_state(c)==before,'refused installation changed column/constraint state')


def installation_checks(stand,out,report,source):
    fault=source.replace('\nCOMMIT;',"\nDO $$ BEGIN RAISE EXCEPTION 'attempt install fault' USING ERRCODE='23514'; END $$;\nCOMMIT;")
    outcome.install(stand,'tpl_without_hygiene',outcome.MIGRATION.read_text())
    checks=[('without_011','tpl_without_hygiene',source,'attempt sessions require authority hygiene 011',False),
            ('with_plan','tpl_before_sessions',source,'attempt sessions require no admitted plans',True),
            ('late_fault','tpl_before_sessions',fault,'attempt install fault',False)]
    for name,template,candidate,message,with_plan in checks:
        record=base.run_case(stand,template,name,lambda c:refuse_install(c,candidate,message,with_plan),out/'installation'/name)
        report['installation'].append(record)
        base.require(record['accepted'],'session install check failed: '+name)
    def install_acl(c):
        c.admin.ok('GRANT INSERT,UPDATE ON pipeline_core.budget_accounts TO admit_worker_b; GRANT UPDATE(reserved_value) ON pipeline_core.budget_accounts TO admit_worker_a;')
        c.stand.run(c.stand.psql(c.database),source)
        use_fact_acl(c)
    record=base.run_case(stand,'tpl_before_sessions','direct_column_grants',install_acl,out/'installation'/'direct_column_grants')
    report['installation'].append(record)
    base.require(record['accepted'],'direct/column grant survived installation')
    marker='ALTER TABLE pipeline_core.deployment_plans ALTER COLUMN kube_session_id DROP NOT NULL;'
    candidate=fault.replace(marker,marker+'\nCOMMIT; BEGIN;')
    record=base.run_case(stand,'tpl_before_sessions','early_commit',lambda c:refuse_install(c,candidate,'attempt install fault'),
                         out/'mutant-early-commit'/'case')
    record['killed']=not record['accepted'] and 'refused installation changed column/constraint state' in record.get('oracle_failure','')
    report['mutants'].append(record)
    base.require(record['killed'],'partial DDL commit survived')


def mutations(stand,out,report,source):
    """A mutation must fail its named behavior oracle, not just fail setup."""
    probes=[
      ('issuer_oid',lambda c:grant_incarnation(c,True),'requalified role borrowed old session grant',
       'issuer.login=g.issuer AND issuer.role_oid=g.issuer_oid AND issuer.purpose=',
       'issuer.login=g.issuer AND issuer.purpose='),
      ('beneficiary_oid',lambda c:grant_incarnation(c,False),'requalified role borrowed old session grant',
       'p.login=g.beneficiary AND p.role_oid=g.beneficiary_oid', 'p.login=g.beneficiary'),
      ('expiry_reason',termination_boundaries,'forged expiry reason accepted',
       "WHEN 'SessionExpiredBeforeDispatch' THEN\n        SELECT ks.valid_until<=clock_timestamp() INTO justified FROM pipeline_core.kube_sessions ks WHERE ks.kube_session_id=binding.session_id;",
       "WHEN 'SessionExpiredBeforeDispatch' THEN justified:=TRUE;"),
    ]
    probes += [
      ('proposed_no_dispatch_barrier',proposed_marker_fault,'Proposed cancellation erased possible dispatch',
       "IF at.dispatch_status<>'not_committed' OR at.dispatched_at IS NOT NULL OR at.response_at IS NOT NULL THEN",
       'IF FALSE THEN'),
      ('proposed_bypass_deny',lambda c:proposed_denial(c,'deny'),'Proposed cancellation bypassed saved deny',
       "IF decision.decision IN ('deny','noop') THEN",'IF FALSE THEN'),
      ('proposed_bypass_noop',lambda c:proposed_denial(c,'noop'),'Proposed cancellation bypassed saved noop',
       "IF decision.decision IN ('deny','noop') THEN",'IF FALSE THEN'),
    ]
    probes += [('reuse_session',retry_fresh_session,'retry reused cancelled session',
                "IF EXISTS(SELECT 1 FROM pipeline_admission.attempt_sessions WHERE session_id=sid) THEN",
                'IF FALSE THEN')]
    probes += [
      ('use_fact_grant',use_fact_acl,'runtime still writes use facts:',
       '\nCOMMIT;', '\nGRANT INSERT,UPDATE ON pipeline_core.budget_accounts,pipeline_core.budget_reservations,pipeline_core.recovery_episodes,pipeline_core.cooldowns TO pipeline_writer;\nCOMMIT;'),
      ('receipt_marker',receipt_before_marker,'worker poisoned Proposed with receipt',
       "IF at.dispatch_status='not_committed' THEN",'IF FALSE THEN'),
      ('receipt_worker',lambda c:receipt_bound_worker(c,True),'foreign worker wrote receipt',
       'IF NOT EXISTS(SELECT 1 FROM pipeline_admission.attempt_sessions b','IF FALSE AND NOT EXISTS(SELECT 1 FROM pipeline_admission.attempt_sessions b'),
      ('source_reason',source_reason_binding,'true predicate accepted reason from foreign source state',
       "IF (at.state='proposed' AND reason NOT IN", "IF FALSE AND ((at.state='proposed' AND reason NOT IN"),
    ]
    probes += [
      ('terminal_priority',terminal_priority,'technical cancellation bypassed final cause',
       "IF reason IN ('SessionExpiredBeforeReserve','EpochChangedBeforeReserve','GuardAllowExpiredBeforeReserve',",
       "IF FALSE AND reason IN ('SessionExpiredBeforeReserve','EpochChangedBeforeReserve','GuardAllowExpiredBeforeReserve',"),
      ('reject_live_attempt',lambda c:rejection_refusals(c,'proposed'),'Operation rejection bypassed proposed Attempt',
       "IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)\n        WHERE e.operation_id=op AND a.state NOT IN ('cancelled'",
       "IF FALSE AND EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)\n        WHERE e.operation_id=op AND a.state NOT IN ('cancelled'"),
      ('reject_false_expiry',rejection_refusals,'false expiry rejected Operation',
       'WHERE aa.artifact_authorization_id=auth_id AND aa.valid_until<=clock_timestamp()) THEN',
       'WHERE aa.artifact_authorization_id=auth_id) THEN'),
    ]
    probes += [
      ('reject_any_dispatch',no_effect_then_expiry,'proved no-effect Operation rejection unavailable',
       "WHERE e.operation_id=op AND a.state<>'failed_no_effect' AND (a.dispatch_status<>'not_committed'",
       "WHERE e.operation_id=op AND (a.dispatch_status<>'not_committed'"),
    ]
    for i,(name,fn,diagnostic,old,new) in enumerate(probes):
        base.require(source.count(old)==1,'ambiguous mutation: '+name)
        candidate=source.replace(old,new)
        if name=='reject_any_dispatch':
            marker="WHERE e.operation_id=op AND a.state<>'failed_no_effect' AND t.to_state IN ('executing','verifying')) THEN"
            base.require(candidate.count(marker)==1,'ambiguous journal no-effect mutation')
            candidate=candidate.replace(marker,"WHERE e.operation_id=op AND t.to_state IN ('executing','verifying')) THEN")
        if name=='source_reason':
            candidate=candidate.replace("'OperationCancelled','OperationSuperseded')) THEN", "'OperationCancelled','OperationSuperseded'))) THEN")
            start=candidate.index('    CONSTRAINT termination_source_reason CHECK(')
            end=candidate.index("    CHECK((state='denied')",start)
            candidate=candidate[:start]+candidate[end:]
        if name=='reuse_session':
            candidate=candidate.replace('    CONSTRAINT one_attempt_per_session UNIQUE(session_id)','    CHECK(TRUE)')
        if name=='beneficiary_oid':
            # Remove all three complementary incarnation comparisons as one semantic defect.
            candidate=candidate.replace(' OR grant_row.beneficiary_oid IS DISTINCT FROM actor.role_oid','')
            candidate=candidate.replace(' AND g.beneficiary_oid=binding.login_oid','')
        directory=out/('mutant-'+name); directory.mkdir()
        (directory/'mutation.diff').write_text(''.join(difflib.unified_diff(source.splitlines(True),candidate.splitlines(True))))
        template='tpl_sessions_mutant_'+str(i); install(stand,template,candidate)
        record=base.run_case(stand,template,name,fn,directory/'case')
        record['killed']=not record['accepted'] and diagnostic in record.get('oracle_failure','')
        report['mutants'].append(record)
        base.require(record['killed'],'mutant survived or wrong reason: '+name)


def current_outcome_sql(name,*args):
    """Adapt the retired proposal signature, preserving the old outcome oracle.

    Only the explicit session input changes. The old tests must still reach
    inactive-Operation rejection, rather than pass on the removed API's ACL.
    """
    if name=='propose_admitted_attempt' and len(args)==2:
        effect,attempt=args
        if effect not in PROPOSAL_SESSIONS:
            raise base.SetupFailure('outcome fixture has no proposal session')
        return sql(name,effect,attempt,PROPOSAL_SESSIONS[effect])
    return sql(name,*args)


def epoch(f):
    return int(f.c.admin.value('SELECT current_epoch FROM pipeline_core.executor_fence;'))


def cancel_call(f,reason,version=0,current=None):
    return sql('cancel_proposed_attempt',f.aid,version,epoch(f) if current is None else current,reason)


def cancel(f,reason,version=0,current=None,session=None):
    """Actual coordinator LOGIN calls the current-epoch cleanup API, never a worker."""
    rows=(session or f.coordinator).accept(cancel_call(f,reason,version,current),'Proposed cancellation unavailable')
    base.require(rows==[str(version+1)],'Proposed cancellation returned wrong CAS version')


def wait_guard_expired(f):
    deadline=time.monotonic()+8
    while f.c.admin.value(f"SELECT valid_until<=clock_timestamp() FROM pipeline_audit.guard_decisions WHERE guard_decision_id='{f.gid}';")!='t':
        if time.monotonic()>deadline:raise base.SetupFailure('Guard did not expire on DB clock')
        time.sleep(0.03)


def fresh_attempt(f):
    digest=f.digest
    old=f.aid
    f.sid,f.osid,f.aid,f.oid,f.gid=[str(uuid.uuid4()) for _ in range(5)]
    f.issue(f.sid); f.issue(f.osid,'observer'); f.propose()
    c=f.c
    c.connect(f.worker.role).expect(sql('step_admitted_attempt',f.aid,0,'reserved'),'23514','admitted allow required',
                                   'fresh Attempt reused old Allow')
    f.allow(); f.dispatch()
    base.require(c.admin.value(f"SELECT plan_digest FROM pipeline_core.deployment_plans WHERE plan_id='{f.pid}';")==digest,
                 'Proposed recovery changed plan identity')
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_core.effect_attempts WHERE effect_id='{f.eid}';")=='2',
                 'Proposed recovery did not retain Effect with a fresh Attempt')
    base.require(c.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{old}';")
                 =='cancelled|not_committed','retry altered cancelled history')


def before_reserve(c,kind,guard=True):
    f=Flow(c,ttl=2000 if kind=='session' else 600000,guard=False)
    if guard: f.allow(ttl=2000 if kind=='guard' else 600000)
    reason={'session':'SessionExpiredBeforeReserve','guard':'GuardAllowExpiredBeforeReserve','epoch':'EpochChangedBeforeReserve'}[kind]
    if kind=='session':wait_expired(f)
    elif kind=='guard':wait_guard_expired(f)
    else:
        previous=epoch(f)
        c.connect('admit_platform').value(sql('manage_admission_epoch',str(uuid.uuid4()),previous,'advance','test-failover',600000))
        f.coordinator.expect(cancel_call(f,reason,current=previous),'40001','coordinator epoch conflict','stale coordinator cancelled Attempt')
    cancel(f,reason)
    cancel(f,reason)
    base.require(outcome.status(f)=='active|false|','technical cancellation closed Operation')
    base.require(c.admin.value(f"SELECT from_state||'|'||reason_code||'|'||(coordinator_epoch={epoch(f)}) "
                 f"FROM pipeline_admission.attempt_terminations WHERE attempt_id='{f.aid}';")
                 =='proposed|'+reason+'|true','typed coordinator proof missing')
    fresh_attempt(f)


def proposed_denial(c,verdict):
    f=Flow(c,guard=False,ttl=2000)
    f.allow(verdict=verdict)
    wait_expired(f)
    f.coordinator.expect(cancel_call(f,'SessionExpiredBeforeReserve'),'23514','saved Deny/NoOp must finish without cancellation',
                         'Proposed cancellation bypassed saved '+verdict)
    finish(f,'GuardDenied' if verdict=='deny' else 'GuardNoOp',0)
    base.require(outcome.status(f)==('denied|true|GuardDenied' if verdict=='deny' else 'noop|true|GuardNoOp'),
                 'saved non-Allow was not terminal')


def proposed_closed(c,authorization=False):
    if authorization:
        args=scope.authority.release_args(c,artifact='sha256:artifact-v1',envelope=uuid.uuid4().bytes,payload=uuid.uuid4().bytes,
            expiry=c.admin.value("SELECT clock_timestamp()+interval '4 seconds';"))
        c.connect('admit_authorizer_a').value(scope.authority.release_command(args))
        f=Flow(c,authorization=args['id'])
        deadline=time.monotonic()+8
        while c.admin.value(f"SELECT valid_until<=clock_timestamp() FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id='{args['id']}';")!='t':
            if time.monotonic()>deadline:raise base.SetupFailure('release did not expire on DB clock')
            time.sleep(0.03)
        reason='AuthorizationExpiredBeforeReserve'
    else:
        f=Flow(c);f.intake.value(sql('cancel_admitted_operation',f.pid));reason='OperationCancelled'
    cancel(f,reason)
    base.require(outcome.status(f)==('rejected|true|AuthorizationExpiredBeforeReserve' if authorization else 'cancelled|true|AdmissionClosedAfterClassification'),'closed operation lost final status')
    c.connect(f.worker.role).expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),f.sid),'23514',
                                   'operation is not active deploy','admission cancellation permitted retry')


def proposed_refusals(c):
    f=Flow(c)
    command=cancel_call(f,'SessionExpiredBeforeReserve')
    f.worker.expect(command,'42501','permission denied','worker cancelled Proposed')
    c.admin.ok('GRANT EXECUTE ON FUNCTION pipeline_api.cancel_proposed_attempt(uuid,bigint,bigint,text) TO admit_worker_a;')
    f.worker.expect(command,'42501','admission principal','accidental grant let worker cancel Proposed')
    c.connect('admit_coordinator_b').expect(command,'42501','cancellation coordinator scope denied','foreign coordinator cancelled Proposed')
    for reason in ['SessionExpiredBeforeReserve','EpochChangedBeforeReserve','GuardAllowExpiredBeforeReserve',
                   'AuthorizationExpiredBeforeReserve','OperationCancelled','OperationSuperseded']:
        f.coordinator.expect(cancel_call(f,reason),'23514','proposed cancellation reason is not supported by stored facts',
                             'caller forged proposed cancellation reason')
    f.coordinator.expect(cancel_call(f,'RecoveryBeforeDispatch'),'22023','reason does not match Attempt source state',
                         'generic recovery bypassed typed Proposed predicates')
    f.coordinator.expect(cancel_call(f,'SessionExpiredBeforeReserve',version=1),'23514','attempt version conflict','stale CAS cancelled Proposed')
    f.coordinator.expect(cancel_call(f,'SessionExpiredBeforeReserve',current=epoch(f)+1),'40001','coordinator epoch conflict',
                         'stale/unknown coordinator epoch accepted')
    f.dispatch()
    f.coordinator.expect(cancel_call(f,'SessionExpiredBeforeReserve',version=2),'23514','cancellation requires proposed Attempt',
                         'coordinator cancelled after marker')


def proposed_platform(c):
    f=Flow(c,ttl=2000);wait_expired(f)
    cancel(f,'SessionExpiredBeforeReserve',session=c.connect('admit_platform'))


def proposed_marker_fault(c):
    """Operator projection fault isolates the API barrier from redundant CHECKs.

    This is deliberately impossible for runtime DML. Keep the marker and let
    the state machine run on the subsequent API call: removing its pre-dispatch
    predicate must violate the named oracle rather than hit a different CHECK.
    """
    f=Flow(c,ttl=2000);wait_expired(f)
    c.admin.ok("""DO $$ DECLARE r record; BEGIN FOR r IN SELECT conname FROM pg_constraint
      WHERE conrelid='pipeline_core.effect_attempts'::regclass AND contype='c'
      AND position('dispatch_status' IN pg_get_constraintdef(oid))>0 LOOP
      EXECUTE format('ALTER TABLE pipeline_core.effect_attempts DROP CONSTRAINT %I',r.conname); END LOOP; END $$;""")
    c.admin.ok(f"BEGIN; SET LOCAL session_replication_role=replica; UPDATE pipeline_core.effect_attempts "
               f"SET dispatch_status='may_have_been_sent',dispatched_at=clock_timestamp() WHERE attempt_id='{f.aid}'; COMMIT;")
    f.coordinator.expect(cancel_call(f,'SessionExpiredBeforeReserve'),'23514','proposed cancellation requires not_committed without marker/use',
                         'Proposed cancellation erased possible dispatch')


def proposed_artifact(c,kind):
    """No historical reservation (including consumed/released) or send receipt is absent by inference."""
    f=Flow(c,ttl=2000);wait_expired(f)
    if kind=='journal':
        c.admin.ok(f"INSERT INTO pipeline_audit.attempt_transitions VALUES('{f.aid}',99,'proposed','reserved','fixture','fixture',1,clock_timestamp());")
    elif kind=='receipt':
        # Clone an admissible receipt shape from catalog columns rather than assert a send.
        c.admin.ok(f"BEGIN; SET LOCAL session_replication_role=replica; INSERT INTO pipeline_audit.effect_receipts(receipt_id,attempt_id,ordinal,receipt_kind,outcome,observed_effect_status,schema_version,envelope_digest,observed_at) "
                   f"VALUES('{uuid.uuid4()}','{f.aid}',0,'api_response','unknown','unknown','fixture-v1','fixture-receipt',clock_timestamp()); COMMIT;")
    else:
        episode,budget,reservation=[str(uuid.uuid4()) for _ in range(3)]
        c.admin.ok(f"INSERT INTO pipeline_core.recovery_episodes(episode_id,intent_id,intent_revision,kube_session_id,started_at,deadline_at,state) "
                   f"VALUES('{episode}','{f.iid}',1,'{f.sid}',clock_timestamp(),clock_timestamp()+interval '1 hour','active'); "
                   f"INSERT INTO pipeline_core.budget_accounts(budget_id,episode_id,budget_kind,limit_value,state) VALUES('{budget}','{episode}','attempts',1,'open'); "
                   f"INSERT INTO pipeline_core.budget_reservations VALUES('{reservation}','{budget}','{f.aid}',1,'{kind}',clock_timestamp(),"
                   +('NULL' if kind=='reserved' else 'clock_timestamp()')+');')
    f.coordinator.expect(cancel_call(f,'SessionExpiredBeforeReserve'),'23514','proposed cancellation has reservation/marker/use history',
                         'Proposed cancellation ignored reservation/use artifact')


def proposed_atomic(c):
    f=Flow(c,ttl=2000);wait_expired(f)
    c.admin.ok("CREATE FUNCTION public.break_cancel() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'cancel proof fault' "
               "USING ERRCODE='23514'; END $$; CREATE TRIGGER break_cancel BEFORE INSERT ON pipeline_admission.attempt_terminations "
               "FOR EACH ROW EXECUTE FUNCTION public.break_cancel();")
    f.coordinator.expect(cancel_call(f,'SessionExpiredBeforeReserve'),'23514','cancel proof fault','proof fault did not abort Proposed cancellation')
    base.require(c.admin.value(f"SELECT state||'|'||state_version FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")=='proposed|0',
                 'Proposed cancellation partially committed')
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_audit.attempt_transitions WHERE attempt_id='{f.aid}';")=='1',
                 'failed Proposed cancellation left journal row')
    c.admin.ok('DROP TRIGGER break_cancel ON pipeline_admission.attempt_terminations;')
    f.coordinator.ok('BEGIN; SET CONSTRAINTS ALL IMMEDIATE;');cancel(f,'SessionExpiredBeforeReserve');f.coordinator.ok('COMMIT;')


def proposed_race(c,other,first,commit,verdict='deny'):
    f=Flow(c,ttl=3000,guard=other=='reserve')
    if other=='guard':
        f.observer.value(sql('observe_admitted_item',f.pid,0,f.osid,f.oid,'missing','trusted',600000))
    if other=='reserve' and first=='other':
        holder=f.worker
    elif other=='guard' and first=='other':holder=f.guard
    else:holder=f.coordinator
    peer=c.connect(f.coordinator.role if first=='other' else (f.worker.role if other=='reserve' else f.guard.role))
    hp,wp=holder.value('SELECT pg_backend_pid();'),peer.value('SELECT pg_backend_pid();')
    other_call=sql('step_admitted_attempt',f.aid,0,'reserved') if other=='reserve' else sql('record_admitted_guard',f.aid,f.oid,f.gid,verdict,'test:race',600000)
    cancellation=cancel_call(f,'SessionExpiredBeforeReserve')
    worker=None;holder.ok('BEGIN;')
    try:
        if other=='reserve' and first=='other':
            holder.value(other_call);wait_expired(f)
        else:
            wait_expired(f);holder.value(other_call if first=='other' else cancellation)
        worker,result=outcome.finalize.start_call(peer,cancellation if first=='other' else other_call)
        outcome.finalize.barrier(c,worker,result,hp,wp,'Proposed cancel crossed '+other+' parent lock')
        holder.ok('COMMIT;' if commit else 'ROLLBACK;')
        state,rows=outcome.finalize.completed(worker,result)
        if first=='other':
            expected='23514' if commit else '00000'
            message='attempt version conflict' if other=='reserve' else 'saved Deny/NoOp must finish without cancellation'
        elif other=='reserve':
            expected='23514';message='attempt version conflict' if commit else 'session capability'
        else:
            expected='23514' if commit else '00000';message='new Guard requires proposed Attempt'
        base.require(state==expected,'Proposed race wrong SQLSTATE: '+str(result))
        if expected!='00000':base.require(message in result.get('error',''),'Proposed race wrong refusal: '+str(result))
        at=c.admin.value(f"SELECT state||'|'||dispatch_status FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")
        if first=='other':want=('reserved|not_committed' if other=='reserve' else 'proposed|not_committed') if commit else 'cancelled|not_committed'
        else:want='cancelled|not_committed' if commit else 'proposed|not_committed'
        base.require(at==want,'Proposed race lost durable winner: '+at)
        if other=='guard':
            count=c.admin.value(f"SELECT count(*) FROM pipeline_audit.guard_decisions WHERE attempt_id='{f.aid}';")
            base.require(count==('1' if (first=='other')==commit else '0'),'Proposed cancellation bypassed Guard race winner')
    finally:
        holder.ok('ROLLBACK;')
        if worker:worker.join(timeout=5)


def retry_fresh_session(c):
    f=Flow(c,guard=False)
    f.allow(ttl=2000);wait_guard_expired(f);cancel(f,'GuardAllowExpiredBeforeReserve')
    f.worker.expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),f.sid),'23514',
                    'attempt session is already bound','retry reused cancelled session')
    fresh_attempt(f)


def coordinator_call(f,reason,version=1,current=None):
    return sql('cancel_admitted_attempt',f.aid,version,epoch(f) if current is None else current,reason)


def reserved_technical(c,kind):
    f=Flow(c,ttl=2000 if kind=='session' else 600000,guard=False)
    f.allow(ttl=2000 if kind=='guard' else 600000);f.step('reserved',0)
    if kind=='session':wait_expired(f)
    elif kind=='guard':wait_guard_expired(f)
    else:
        old=epoch(f)
        c.connect('admit_platform').value(sql('manage_admission_epoch',str(uuid.uuid4()),old,'advance','owner-2',600000))
        f.coordinator.expect(coordinator_call(f,'EpochChangedBeforeDispatch',current=old),'40001','coordinator epoch conflict','stale coordinator cancelled Reserved')
    f.worker.expect(sql('step_admitted_attempt',f.aid,1,'executing'),'23514',
                    'session capability' if kind!='guard' else 'guard expired','expired authority crossed marker')
    reason={'session':'SessionExpiredBeforeDispatch','guard':'GuardAllowExpiredBeforeDispatch','epoch':'EpochChangedBeforeDispatch'}[kind]
    rows=f.coordinator.accept(coordinator_call(f,reason),'coordinator Reserved cancellation unavailable')
    base.require(rows==['2'],'Reserved cancellation returned wrong version')
    base.require(f.coordinator.value(coordinator_call(f,reason))=='2','Reserved replay lost historical version')
    base.require(outcome.status(f)=='active|false|','technical Reserved cancellation closed Operation')
    fresh_attempt(f)


def use_fact_acl(c):
    hygiene.owner_paths(c)
    tables=['budget_accounts','budget_reservations','recovery_episodes','cooldowns']
    for role in ['admit_worker_a','admit_worker_b','opstore_writer']:
        for table in tables:
            for privilege in ['INSERT','UPDATE','DELETE','TRUNCATE']:
                base.require(c.admin.value(f"SELECT has_table_privilege('{role}','pipeline_core.{table}','{privilege}');")=='f',
                             'runtime still writes use facts: '+role+':'+table+':'+privilege)
            for privilege in ['INSERT','UPDATE']:
                base.require(c.admin.value(f"SELECT has_any_column_privilege('{role}','pipeline_core.{table}','{privilege}');")=='f',
                             'runtime still writes use fact columns: '+role+':'+table+':'+privilege)
            c.connect(role).expect(f'UPDATE pipeline_core.{table} SET '+('state=state' if table!='cooldowns' else 'action_key=action_key')+' WHERE false;',
                                   '42501','permission denied','worker rewrote use fact '+table)


def receipt_insert(f):
    return (f"INSERT INTO pipeline_audit.effect_receipts(receipt_id,attempt_id,ordinal,receipt_kind,outcome,observed_effect_status,schema_version,envelope_digest,observed_at) "
            f"VALUES('{uuid.uuid4()}','{f.aid}',0,'api_response','unknown','unknown','fixture-v1','receipt-{uuid.uuid4()}',clock_timestamp());")


def receipt_before_marker(c,foreign=False):
    f=Flow(c,suffix='b' if foreign else 'a',ttl=2000)
    worker=c.connect('admit_worker_a') if foreign else f.worker
    worker.expect(receipt_insert(f),'23514','receipt requires dispatch marker','worker poisoned Proposed with receipt')
    wait_expired(f);cancel(f,'SessionExpiredBeforeReserve');fresh_attempt(f)


def receipt_bound_worker(c,foreign=False,recreated=False):
    f=Flow(c,effect=not recreated)
    if recreated:
        # PostgreSQL roles are cluster-wide, unlike cloned databases. Never
        # recreate a shared bootstrap LOGIN and poison later fixture templates.
        login='receipt_old_'+uuid.uuid4().hex[:16]
        c.admin.ok(f"CREATE ROLE {login} LOGIN; GRANT pipeline_writer TO {login}; "
                   f"INSERT INTO pipeline_admission.principals(login,purpose,scope_id,role_oid) VALUES('{login}','worker','{ad.SCOPE_A}','{login}'::regrole::oid);")
        f.worker=c.connect(login);f.sid=str(uuid.uuid4());f.issue(f.sid,beneficiary=login)
        f.create_effect();f.propose();f.allow();f.dispatch()
        c.admin.ok(f"ALTER ROLE {login} RENAME TO {login}_retired; CREATE ROLE {login} LOGIN; GRANT pipeline_writer TO {login}; "
                   f"UPDATE pipeline_admission.principals SET role_oid='{login}'::regrole::oid WHERE login='{login}';")
        c.connect(login).expect(receipt_insert(f),'23514','receipt worker binding denied','recreated worker borrowed receipt authority')
        return
    f.dispatch()
    if foreign:
        c.connect('admit_worker_b').expect(receipt_insert(f),'23514','receipt worker binding denied','foreign worker wrote receipt')
    else:
        login='receipt_'+uuid.uuid4().hex[:18]
        c.admin.ok(f"CREATE ROLE {login} LOGIN; GRANT pipeline_writer TO {login}; INSERT INTO pipeline_admission.principals(login,purpose,scope_id,role_oid) "
                   f"VALUES('{login}','worker','{ad.SCOPE_A}','{login}'::regrole::oid);")
        c.connect(login).expect(receipt_insert(f),'23514','receipt worker binding denied','same-scope worker wrote foreign receipt')
    f.worker.ok(receipt_insert(f))
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_audit.effect_receipts WHERE attempt_id='{f.aid}';")=='1','bound worker receipt missing')


def owner_matrix_refusals(c):
    f=Flow(c);f.step('reserved',0)
    for reason in ['RecoveryBeforeDispatch','SessionExpiredBeforeDispatch','OperationCancelled']:
        f.worker.expect(sql('finish_admitted_attempt',f.aid,1,reason),'42501','worker cannot cancel Attempt','worker cancelled Reserved')
    f.worker.expect(coordinator_call(f,'SessionExpiredBeforeDispatch'),'42501','permission denied','worker invoked coordinator cancellation')
    c.admin.ok('GRANT EXECUTE ON FUNCTION pipeline_api.cancel_admitted_attempt(uuid,bigint,bigint,text) TO admit_worker_a;')
    f.worker.expect(coordinator_call(f,'SessionExpiredBeforeDispatch'),'42501','admission principal','accidental grant let worker cancel Reserved')
    for reason in ['SessionExpiredBeforeReserve','EpochChangedBeforeReserve','GuardAllowExpiredBeforeReserve','AuthorizationExpiredBeforeReserve','RecoveryBeforeDispatch']:
        f.coordinator.expect(coordinator_call(f,reason),'22023','reason does not match Attempt source state','foreign-state reason cancelled Reserved')
    for reason in ['SessionExpiredBeforeDispatch','EpochChangedBeforeDispatch','GuardAllowExpiredBeforeDispatch','AuthorizationExpiredBeforeDispatch','OperationCancelled','OperationSuperseded']:
        f.coordinator.expect(coordinator_call(f,reason),'23514','cancellation reason is not supported by stored facts','forged Reserved reason accepted')
    c.connect('admit_coordinator_b').expect(coordinator_call(f,'SessionExpiredBeforeDispatch'),'42501','cancellation coordinator scope denied','foreign coordinator cancelled Reserved')
    base.require(c.admin.value(f"SELECT state||'|'||state_version FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")=='reserved|1','refusal changed Reserved')


def reserved_operation_cancelled(c):
    f=Flow(c);f.step('reserved',0)
    f.intake.value(sql('cancel_admitted_operation',f.pid))
    base.require(f.coordinator.value(coordinator_call(f,'OperationCancelled'))=='2','Reserved operation cancellation unavailable')
    base.require(outcome.status(f).startswith('cancelled|true|'),'Reserved cancellation reopened Operation')
    f.worker.expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),f.sid),'23514','operation is not active deploy','OperationCancelled permitted retry')


def source_reason_binding(c,reserved=True):
    f=Flow(c,ttl=2000)
    if reserved:f.step('reserved',0)
    wait_expired(f)
    reason='SessionExpiredBeforeReserve' if reserved else 'SessionExpiredBeforeDispatch'
    f.coordinator.expect(coordinator_call(f,reason,1 if reserved else 0),'22023','reason does not match Attempt source state',
                         'true predicate accepted reason from foreign source state')
    base.require(c.admin.value(f"SELECT state FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")==('reserved' if reserved else 'proposed'),
                 'foreign-state reason changed Attempt')


def superseded_cancellation(c,reserved=False):
    f=Flow(c)
    if reserved:f.step('reserved',0)
    version=1 if reserved else 0
    f.coordinator.expect(coordinator_call(f,'OperationSuperseded',version),'23514','cancellation reason is not supported by stored facts','supersede accepted while head stayed N')
    f.supersede()
    base.require(f.coordinator.value(coordinator_call(f,'OperationSuperseded',version))==str(version+1),'head N+1 did not justify cancellation')
    base.require(outcome.status(f).startswith('superseded|true|'),'supersede lost terminal Operation')
    f.worker.expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),f.sid),'23514','intent revision is not current','superseded cancellation permitted retry')


def expiry_flow(c,attempt=True,ttl=600000,seconds=5):
    args=scope.authority.release_args(c,artifact='sha256:artifact-v1',envelope=uuid.uuid4().bytes,payload=uuid.uuid4().bytes,
        expiry=c.admin.value(f"SELECT clock_timestamp()+interval '{seconds} seconds';"))
    c.connect('admit_authorizer_a').value(scope.authority.release_command(args))
    f=Flow(c,authorization=args['id'],effect=attempt,ttl=ttl)
    if not attempt:f.create_effect()
    return f,args['id']


def wait_authorization(f,authorization):
    deadline=time.monotonic()+12
    while f.c.admin.value(f"SELECT valid_until<=clock_timestamp() FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id='{authorization}';")!='t':
        if time.monotonic()>deadline:raise base.SetupFailure('authorization did not expire on DB clock')
        time.sleep(0.03)


def operation_version(f):
    return int(f.c.admin.value(f"SELECT state_version FROM pipeline_core.operations WHERE operation_id='{f.op}';"))


def reject_call(f,version=None,current=None):
    return sql('reject_expired_operation',f.op,operation_version(f) if version is None else version,epoch(f) if current is None else current)


def expired_operation(c,after_cancel=False):
    f,authorization=expiry_flow(c,attempt=after_cancel,ttl=2000,seconds=6)
    if after_cancel:
        wait_expired(f);cancel(f,'SessionExpiredBeforeReserve')
        base.require(outcome.status(f)=='active|false|','technical cancellation was not initially eligible')
    wait_authorization(f,authorization)
    command=reject_call(f)
    expected=operation_version(f)+1
    rows=f.coordinator.accept(command,'expired Operation rejection unavailable')
    base.require(rows==[str(expected)],'rejection returned wrong Operation version')
    base.require(f.coordinator.value(command)==str(expected),'rejection replay lost historical identity')
    base.require(outcome.status(f)=='rejected|true|AuthorizationExpiredBeforeReserve','expired Operation did not become rejected')
    if after_cancel:
        base.require(c.admin.value(f"SELECT reason_code FROM pipeline_admission.attempt_terminations WHERE attempt_id='{f.aid}';")=='SessionExpiredBeforeReserve',
                     'Operation rejection rewrote technical Attempt history')
    sid=str(uuid.uuid4());f.issue(sid)
    f.worker.expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),sid),'23514','operation is not active deploy','rejected Operation admitted retry')


def terminal_priority(c,reserved=False,closure=None):
    if closure:
        f=Flow(c,ttl=2000)
        if reserved:f.step('reserved',0)
        if closure=='superseded':f.supersede()
        else:f.intake.value(sql('cancel_admitted_operation',f.pid))
        wait_expired(f)
        final='OperationSuperseded' if closure=='superseded' else 'OperationCancelled'
    else:
        f,authorization=expiry_flow(c,ttl=2000)
        if reserved:f.step('reserved',0)
        wait_authorization(f,authorization)
        final='AuthorizationExpiredBeforeDispatch' if reserved else 'AuthorizationExpiredBeforeReserve'
    version=1 if reserved else 0
    reason='SessionExpiredBeforeDispatch' if reserved else 'SessionExpiredBeforeReserve'
    f.coordinator.expect(coordinator_call(f,reason,version),'23514','terminal cause requires final reason','technical cancellation bypassed final cause')
    base.require(c.admin.value(f"SELECT count(*) FROM pipeline_admission.attempt_terminations WHERE attempt_id='{f.aid}';")=='0','rejected technical cause left a proof')
    base.require(f.coordinator.value(coordinator_call(f,final,version))==str(version+1),'final cancellation unavailable')
    base.require(outcome.status(f).split('|')[0] in ['rejected','cancelled','superseded'],'final cause left Operation active')


def rejection_refusals(c,live=None):
    f,authorization=expiry_flow(c,attempt=live is not None)
    version=operation_version(f);command=reject_call(f,version)
    for role in ['admit_worker_a','admit_coordinator_a','opstore_writer']:
        for privilege in ['INSERT','UPDATE','DELETE','TRUNCATE']:
            base.require(c.admin.value(f"SELECT has_table_privilege('{role}','pipeline_admission.operation_rejections','{privilege}');")=='f',
                         'runtime writes Operation rejection proof')
    if live:
        if live=='reserved':f.step('reserved',0)
        if live=='marker':f.dispatch()
        wait_authorization(f,authorization)
        command=reject_call(f)
        f.coordinator.expect(command,'23514','no dispatch history' if live=='marker' else 'no live Attempt',
                             'Operation rejection bypassed '+live+' Attempt')
        return
    f.worker.expect(command,'42501','permission denied','worker rejected Operation')
    c.admin.ok('GRANT EXECUTE ON FUNCTION pipeline_api.reject_expired_operation(uuid,bigint,bigint) TO admit_worker_a;')
    f.worker.expect(command,'42501','admission principal','accidental grant let worker reject Operation')
    c.connect('admit_coordinator_b').expect(command,'42501','rejection coordinator scope denied','foreign coordinator rejected Operation')
    f.coordinator.expect(reject_call(f,version+1),'23514','operation version conflict','stale Operation CAS accepted')
    f.coordinator.expect(reject_call(f,version,current=epoch(f)+1),'40001','coordinator epoch conflict','stale rejection epoch accepted')
    f.coordinator.expect(command,'23514','authorization is not expired','false expiry rejected Operation')
    base.require(outcome.status(f)=='active|false|','refusal partially closed Operation')
    wait_authorization(f,authorization)
    base.require(c.connect('admit_platform').value(command)==str(version+1),'platform could not reject expired Operation')


def rejection_atomic(c):
    f,authorization=expiry_flow(c,attempt=False,seconds=3);wait_authorization(f,authorization)
    version=operation_version(f);command=reject_call(f,version)
    c.admin.ok("CREATE FUNCTION public.break_rejection() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN "
               "IF NEW.state='cancelled' THEN RAISE EXCEPTION 'reject projection fault' USING ERRCODE='23514'; END IF; RETURN NEW; END $$; "
               "CREATE TRIGGER zzz_break_rejection BEFORE UPDATE ON pipeline_core.operations FOR EACH ROW EXECUTE FUNCTION public.break_rejection();")
    f.coordinator.expect(command,'23514','reject projection fault','Operation rejection partially committed')
    base.require(outcome.status(f)=='active|false|' and operation_version(f)==version,'rejection fault changed Operation')
    for table in ['operation_rejections','operation_closures']:
        base.require(c.admin.value(f"SELECT count(*) FROM pipeline_admission.{table} WHERE operation_id='{f.op}';")=='0','rejection fault left '+table)
    c.admin.ok('DROP TRIGGER zzz_break_rejection ON pipeline_core.operations;')
    f.coordinator.ok('BEGIN; SET CONSTRAINTS ALL IMMEDIATE;')
    f.coordinator.value(command);f.coordinator.ok('COMMIT;')
    f.worker.expect('UPDATE pipeline_admission.operation_rejections SET from_version=from_version;','42501','permission denied','worker rewrote operation refusal proof')


def rejection_race(c,first,commit):
    f,authorization=expiry_flow(c,attempt=False,seconds=4)
    version=operation_version(f)
    proposal=sql('propose_admitted_attempt',f.eid,f.aid,f.sid)
    rejection=reject_call(f,version)
    holder=f.worker if first=='propose' else f.coordinator
    peer=c.connect(f.coordinator.role if first=='propose' else f.worker.role)
    hp,wp=holder.value('SELECT pg_backend_pid();'),peer.value('SELECT pg_backend_pid();')
    thread=None;holder.ok('BEGIN;')
    try:
        if first=='propose':holder.value(proposal);wait_authorization(f,authorization)
        else:wait_authorization(f,authorization);holder.value(rejection)
        thread,result=outcome.finalize.start_call(peer,rejection if first=='propose' else proposal)
        outcome.finalize.barrier(c,thread,result,hp,wp,'Operation rejection crossed uncommitted '+first)
        holder.ok('COMMIT;' if commit else 'ROLLBACK;')
        state,rows=outcome.finalize.completed(thread,result)
        want='00000' if first=='propose' and not commit else '23514'
        base.require(state==want,'rejection/proposal race wrong result: '+str(result))
        if first=='propose' and commit:base.require('no live Attempt' in result.get('error',''),'rejection failed on unrelated CAS')
        closed=(first=='propose')!=commit
        base.require(outcome.status(f).startswith('rejected|true|' if closed else 'active|false|'),'rejection/proposal race lost winner')
    finally:
        holder.ok('ROLLBACK;')
        if thread:thread.join(timeout=5)


def no_effect_then_expiry(c,witness=False,unknown=False):
    """010 admits retry after definitive no-effect; expiry must instead end admission.

    Receipt and Witness paths use their existing SQL proof checks. Witness valid
    remains fixture metadata, not an Ed25519 claim. No terminal history is rewritten.
    """
    f,authorization=expiry_flow(c,seconds=8 if unknown else 6);f.dispatch()
    if witness:
        f.step('verifying',2)
        scope.witness_proof(f,'no_effect_proven')
        f.step('failed_no_effect',3)
    else:
        f.worker.ok(f"INSERT INTO pipeline_audit.effect_receipts(receipt_id,attempt_id,ordinal,receipt_kind,outcome,observed_effect_status,schema_version,envelope_digest,observed_at) "
                    f"VALUES('{uuid.uuid4()}','{f.aid}',0,'api_response','rejected','absence_proven','fixture-v1','no-effect-{uuid.uuid4()}',clock_timestamp());")
        f.step('failed_no_effect',2)
    base.require(outcome.status(f)=='active|false|','010 did not retain safe-retry eligibility')
    def history(aid=None):
        aid=aid or f.aid
        return c.admin.value(f"SELECT jsonb_build_object('attempt',(SELECT to_jsonb(a) FROM pipeline_core.effect_attempts a WHERE attempt_id='{aid}'),"
                             f"'journal',(SELECT jsonb_agg(to_jsonb(t) ORDER BY seq) FROM pipeline_audit.attempt_transitions t WHERE attempt_id='{aid}'))::text;")
    before=history();old=f.aid
    if unknown:
        f.sid,f.aid,f.oid,f.gid=[str(uuid.uuid4()) for _ in range(4)]
        f.issue(f.sid);f.propose();f.allow();f.dispatch()
        wait_authorization(f,authorization)
        f.coordinator.expect(reject_call(f),'23514','no dispatch history','one no-effect proof hid another unresolved send')
        base.require(outcome.status(f)=='indeterminate|false|OutcomePendingClassification','rejection erased sent UNKNOWN')
        base.require(history(old)==before,'rejection changed earlier no-effect proof')
        return
    wait_authorization(f,authorization)
    sid=str(uuid.uuid4());f.issue(sid)
    f.worker.expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),sid),'23514','scoped release authorization is not current',
                    'expired release allowed retry after failed_no_effect')
    command=reject_call(f);version=operation_version(f)
    base.require(f.coordinator.accept(command,'proved no-effect Operation rejection unavailable')==[str(version+1)],'wrong rejection version after no effect')
    base.require(outcome.status(f)=='rejected|true|AuthorizationExpiredBeforeReserve','proved no-effect expiry left Operation active')
    base.require(history()==before,'Operation refusal rewrote failed_no_effect history')
    base.require(f.coordinator.value(command)==str(version+1),'no-effect rejection replay lost version')
    f.worker.expect(sql('propose_admitted_attempt',f.eid,str(uuid.uuid4()),sid),'23514','operation is not active deploy',
                    'rejected Operation allowed retry after failed_no_effect')


def expiry_cases():
    cases={'no_effect_then_unknown':lambda c:no_effect_then_expiry(c,unknown=True),
           'no_effect_then_expiry':no_effect_then_expiry,'witness_no_effect_then_expiry':lambda c:no_effect_then_expiry(c,True),
           'authorization_before_attempt':expired_operation,'authorization_after_technical':lambda c:expired_operation(c,True),
           'terminal_priority_proposed':terminal_priority,'terminal_priority_reserved':lambda c:terminal_priority(c,True),
           'rejection_refusals':rejection_refusals,'rejection_live_proposed':lambda c:rejection_refusals(c,'proposed'),
           'rejection_live_reserved':lambda c:rejection_refusals(c,'reserved'),'rejection_marked':lambda c:rejection_refusals(c,'marker'),
           'rejection_atomic':rejection_atomic}
    for closed in ['cancelled','superseded']:
        cases['terminal_priority_'+closed]=lambda c,k=closed:terminal_priority(c,closure=k)
    for first in ['propose','reject']:
        for commit in [False,True]:
            cases[f'rejection_race_{first}_{commit}']=lambda c,f=first,co=commit:rejection_race(c,f,co)
    return cases


def proposed_cases():
    cases={'allow_expired_before_reserve':lambda c:before_reserve(c,'guard'),
           'session_expired_before_reserve':lambda c:before_reserve(c,'session'),
           'session_expired_without_guard':lambda c:before_reserve(c,'session',False),
           'epoch_changed_before_reserve':lambda c:before_reserve(c,'epoch'),
           'proposed_deny_precedence':lambda c:proposed_denial(c,'deny'),
           'proposed_noop_precedence':lambda c:proposed_denial(c,'noop'),
           'proposed_operation_cancelled':proposed_closed,'proposed_authorization_expired':lambda c:proposed_closed(c,True),
           'proposed_refusals':proposed_refusals,'proposed_platform':proposed_platform,
           'proposed_marker_fault':proposed_marker_fault,'proposed_atomic':proposed_atomic,'retry_fresh_session':retry_fresh_session,
 'use_fact_acl':use_fact_acl,'receipt_before_marker':receipt_before_marker,
 'foreign_receipt_before_marker':lambda c:receipt_before_marker(c,True),
 'receipt_same_scope':receipt_bound_worker,'receipt_foreign':lambda c:receipt_bound_worker(c,True),
 'receipt_role_recreated':lambda c:receipt_bound_worker(c,recreated=True),
 'owner_matrix_refusals':owner_matrix_refusals,
 'reserved_operation_cancelled':reserved_operation_cancelled,
 'reserved_source_reason':source_reason_binding,'proposed_source_reason':lambda c:source_reason_binding(c,False),
 'proposed_superseded':superseded_cancellation,'reserved_superseded':lambda c:superseded_cancellation(c,True),
 **{'reserved_technical_'+k:lambda c,kind=k:reserved_technical(c,kind) for k in ['session','guard','epoch']}}
    for kind in ['reserved','consumed','released','journal','receipt']:
        cases['proposed_artifact_'+kind]=lambda c,k=kind:proposed_artifact(c,k)
    for other in ['reserve','guard']:
        for first in ['cancel','other']:
            for commit in [False,True]:
                cases[f'proposed_race_{other}_{first}_{commit}']=lambda c,o=other,f=first,co=commit:proposed_race(c,o,f,co)
    for first in ['cancel','other']:
        cases['proposed_race_noop_'+first]=lambda c,f=first:proposed_race(c,'guard',f,True,'noop')
    cases.update(expiry_cases())
    return cases


def predecessor_sql():
    """Read the pinned ce202a7 source from its immutable packet, also in git archives.

    Never extract archive paths to disk. Only this regular, bounded member with
    the literal predecessor SHA-256 can supply the missing-feature RED baseline.
    """
    with tarfile.open(PREDECESSOR_ARCHIVE) as archive:
        member=archive.getmember('run10/sources/sql/operationstore/012_attempt_sessions.sql.snapshot')
        if not member.isfile() or member.size>1048576:
            raise base.SetupFailure('invalid predecessor member')
        data=archive.extractfile(member).read()
    if hashlib.sha256(data).hexdigest()!=PREDECESSOR_SHA256:
        raise base.SetupFailure('predecessor source hash mismatch')
    return data.decode('utf-8')


def sources():
    paths={**hygiene.sources(),str(HERE.relative_to(base.ROOT)):base.digest(HERE),
           str(HYGIENE.relative_to(base.ROOT)):base.digest(HYGIENE)}
    paths_to_check=[base.ROOT/'handoff/OPERATION-EXPIRY-codex-2026-10-28-evidence/raw-runs.tar.gz',base.ROOT/'handoff/CANCELLATION-MATRIX-codex-2026-10-28-evidence/raw-runs.tar.gz',base.ROOT/'handoff/ATTEMPT-SESSIONS-codex-2026-10-26-evidence/owner-decision/raw-runs.tar.gz',PREDECESSOR_ARCHIVE,VECTORS,GO_TEST,base.ROOT/'handoff/diagrams/09-effect-attempt-state.mmd']
    paths_to_check += list((base.ROOT/'internal/aprime/attempt').glob('*.go'))+list((base.ROOT/'internal/aprime/effect').glob('*.go'))
    for path in paths_to_check:
        paths[str(path.relative_to(base.ROOT))]=base.digest(path)
    if MIGRATION.exists():
        paths[str(MIGRATION.relative_to(base.ROOT))]=base.digest(MIGRATION)
    return paths


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--only',help='run named case(s), comma-separated; never claim the full profile')
    parser.add_argument('--proposed-baseline',action='store_true',help='reproduce the missing coordinator edge on ce202a7')
    parser.add_argument('--no-effect-baseline',action='store_true',help='reproduce SE-03 on the pinned 8fe1d64 SQL')
    parser.add_argument('--expiry-baseline',action='store_true',help='reproduce SE-02 on the verified 6f265ec snapshot')
    parser.add_argument('--owner-baseline',action='store_true',help='reproduce owner-2/SE-01 gaps on 97e3a56 snapshot')
    parser.add_argument('--baseline',action='store_true',help='reproduce exact AD-03 failures on 011')
    args=parser.parse_args()
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    stand=hygiene.Stand(out)
    report={'accepted':False,'sources_before':sources(),'red':[],'cases':[],'mutants':[],'installation':[],
            'regression':[],'image':base.IMAGE,'baseline_only':any((args.baseline,args.proposed_baseline,args.owner_baseline,args.expiry_baseline,args.no_effect_baseline)),'selected_case':args.only,
            'scope':'AD-03/AD-04 both owner decisions 26.10 plus SE-01/SE-02/SE-03; historical SQL profile, global fence, unjoined gate refused'}
    start=time.monotonic()
    report['source_dependencies']={p:h for p,h in report['sources_before'].items() if p.endswith('.tar.gz')}
    for path in report['sources_before']:
        if path in report['source_dependencies']:continue
        target=out/'sources'/(path+'.snapshot')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((base.ROOT/path).read_bytes())
    try:
        stand.up()
        report['postgres_version']=stand.version
        outcome.install(stand,'tpl_before_sessions',outcome.MIGRATION.read_text())
        stand.script('tpl_before_sessions',HYGIENE.read_text())
        probes=[('session_expiry',lambda c:lifetime(c,True,False),'ephemeral session killed stable plan'),
                ('epoch_change',lambda c:lifetime(c,True,True),'ephemeral session killed stable plan'),
                ('worker_issuance',lambda c:worker_issuance(c,True),'worker still issued its own session')]
        for name,fn,diagnostic in probes:
            record=base.run_case(stand,'tpl_before_sessions',name,fn,out/('red-'+name))
            report['red'].append(record)
            base.require(not record['accepted'] and diagnostic in record.get('oracle_failure',''),'wrong session RED: '+name)
        predecessor=predecessor_sql()
        (out/'predecessor-012.snapshot.sql').write_text(predecessor)
        stand.script('postgres','CREATE DATABASE tpl_before_proposed TEMPLATE tpl_before_sessions;')
        stand.script('tpl_before_proposed',predecessor)
        record=base.run_case(stand,'tpl_before_proposed','proposed_session_red',lambda c:before_reserve(c,'session'),out/'red-proposed')
        report['red'].append(record)
        base.require(not record['accepted'] and 'Proposed cancellation unavailable: got 42883' in record.get('oracle_failure',''),
                     'wrong Proposed baseline failure')
        owner_archive=base.ROOT/'handoff/ATTEMPT-SESSIONS-codex-2026-10-26-evidence/owner-decision/raw-runs.tar.gz'
        with tarfile.open(owner_archive) as archive:
            member=archive.getmember('owner-run3/sources/sql/operationstore/012_attempt_sessions.sql.snapshot')
            if not member.isfile() or member.size>1048576:raise base.SetupFailure('invalid owner predecessor member')
            owner_before=archive.extractfile(member).read()
        if hashlib.sha256(owner_before).hexdigest()!='9211932aaeef0c112163a1f82fc8d770f1dfc9d82e0b6d615a5a30d26f7c11d9':
            raise base.SetupFailure('owner predecessor source mismatch')
        install(stand,'tpl_owner_before',owner_before.decode())
        for name,fn,diagnostic in [('use_fact_acl',use_fact_acl,'runtime still writes use facts:'),
                                 ('reserved_coordinator',lambda c:reserved_technical(c,'session'),'coordinator Reserved cancellation unavailable: got 42883'),
                                 ('receipt_before_marker',receipt_before_marker,'worker poisoned Proposed with receipt')]:
            record=base.run_case(stand,'tpl_owner_before',name,fn,out/('red-owner-'+name))
            report['red'].append(record)
            base.require(not record['accepted'] and diagnostic in record.get('oracle_failure',''),'wrong owner-2 RED: '+name)
        matrix_archive=base.ROOT/'handoff/CANCELLATION-MATRIX-codex-2026-10-28-evidence/raw-runs.tar.gz'
        with tarfile.open(matrix_archive) as archive:
            member=archive.getmember('owner2-run3/sources/sql/operationstore/012_attempt_sessions.sql.snapshot')
            if not member.isfile() or member.size>1048576:raise base.SetupFailure('invalid expiry predecessor member')
            expiry_before=archive.extractfile(member).read()
        if hashlib.sha256(expiry_before).hexdigest()!='b0a05682475fb1e54e21f8c8a65cbc4f616237f20607b88daac794f78b926d90':raise base.SetupFailure('expiry predecessor source mismatch')
        install(stand,'tpl_expiry_before',expiry_before.decode())
        for name,fn,diagnostic in [('before_attempt',expired_operation,'expired Operation rejection unavailable: got 42883'),
                                 ('after_technical',lambda c:expired_operation(c,True),'expired Operation rejection unavailable: got 42883'),
                                 ('terminal_priority',terminal_priority,'technical cancellation bypassed final cause')]:
            record=base.run_case(stand,'tpl_expiry_before',name,fn,out/('red-expiry-'+name))
            report['red'].append(record)
            base.require(not record['accepted'] and diagnostic in record.get('oracle_failure',''),'wrong SE-02 RED: '+name)
        no_effect_archive=base.ROOT/'handoff/OPERATION-EXPIRY-codex-2026-10-28-evidence/raw-runs.tar.gz'
        with tarfile.open(no_effect_archive) as archive:
            member=archive.getmember('expiry-run1/sources/sql/operationstore/012_attempt_sessions.sql.snapshot')
            if not member.isfile() or member.size>1048576:raise base.SetupFailure('invalid no-effect predecessor member')
            no_effect_before=archive.extractfile(member).read()
        if hashlib.sha256(no_effect_before).hexdigest()!='e21b21b3405d8d8fc3d57352f59f9d2a903eddf9246eaf96a0cdc2eb07d6cd6b':raise base.SetupFailure('no-effect predecessor source mismatch')
        install(stand,'tpl_no_effect_before',no_effect_before.decode())
        for name,fn in [('receipt',no_effect_then_expiry),('witness',lambda c:no_effect_then_expiry(c,True))]:
            record=base.run_case(stand,'tpl_no_effect_before',name,fn,out/('red-no-effect-'+name))
            report['red'].append(record)
            base.require(not record['accepted'] and 'proved no-effect Operation rejection unavailable: got 23514' in record.get('oracle_failure',''),
                         'wrong SE-03 RED: '+name)
        if not args.baseline and not args.proposed_baseline and not args.owner_baseline and not args.expiry_baseline and not args.no_effect_baseline:
            source=MIGRATION.read_text()
            install(stand,'tpl_sessions',source)
            tests=[('happy',lambda c:Flow(c).dispatch()),
                   ('session_expiry',lambda c:lifetime(c,False,False)),
                   ('epoch_change',lambda c:lifetime(c,False,True)),
                   ('worker_issuance',lambda c:worker_issuance(c,False)),('stable',stable),('plan_digest',plan_digest),
                   ('grant_replay',grant_replay),('foreign_grant',foreign_grant),
                   ('issuer_incarnation',lambda c:grant_incarnation(c,True)),
                   ('beneficiary_incarnation',lambda c:grant_incarnation(c,False)),
                   ('deny_dead_end',lambda c:denial(c,'deny')),('noop',lambda c:denial(c,'noop')),
                   ('recovery',recovery),('reserved_dead_end',lambda c:recovery(c,True)),
                   ('recovery_epoch',lambda c:recovery(c,epoch=True)),
                   ('termination_boundaries',termination_boundaries),('termination_atomicity',termination_atomicity),
                   ('authorization_expiry',authorization_expiry),('other_worker',other_worker)]
            tests += [('expired_context_'+verdict,lambda c,v=verdict:denial_expired_context(c,v)) for verdict in ['deny','noop']]
            tests += [(f'stale_{phase}_{epoch}',lambda c,p=phase,e=epoch:stale_barrier(c,p,e))
                      for phase in ['reserve','marker'] for epoch in [False,True]]
            tests += [(f'race_{first}_{commit}',lambda c,f=first,co=commit:termination_race(c,f,co))
                      for first in ['marker','cancel'] for commit in [False,True]]
            tests+=list(proposed_cases().items())
            if args.only:
                selected=set(args.only.split(','))
                base.require(selected <= {n for n,f in tests},'unknown selected case')
                tests=[(n,f) for n,f in tests if n in selected]
            for name,fn in tests:
                record=base.run_case(stand,'tpl_sessions',name,fn,out/name)
                report['cases'].append(record)
                print(name+': '+('PASS' if record['accepted'] else 'FAIL'),flush=True)
                base.require(record['accepted'],'attempt session case failed: '+name)
            if not args.only:
                installation_checks(stand,out,report,source)
                mutations(stand,out,report,source)
                # Adapt only fixture construction; retain accepted outcome behavior oracles verbatim.
                ad.Flow,ad.witness_proof=Flow,scope.witness_proof
                outcome.sql=current_outcome_sql
                for name,fn in outcome.CASES.items():
                    record=base.run_case(stand,'tpl_sessions',name,fn,out/'regression'/name)
                    report['regression'].append(record)
                    base.require(record['accepted'],'outcome regression failed: '+name)
        report['accepted']=True
    except Exception as error:
        report['error']=type(error).__name__+': '+str(error)
    finally:
        report['cleanup']=stand.down()
        report['sources_after']=sources()
        report['sources_unchanged']=report['sources_before']==report['sources_after']
        report['seconds']=time.monotonic()-start
        report['accepted'] &= report['cleanup'] and report['sources_unchanged']
        (out/'run.json').write_text(json.dumps(report,indent=2)+'\n')
        (out/'commands.json').write_text(json.dumps(stand.commands,indent=2)+'\n')
    print(json.dumps({k:report.get(k) for k in ('accepted','error','cleanup','sources_unchanged')}))
    return 0 if report['accepted'] else 1


if __name__=='__main__':
    raise SystemExit(main())
