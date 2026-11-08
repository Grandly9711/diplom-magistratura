#!/usr/bin/env python3
"""Qualify owner search paths and admission role identity on disposable 001-011.

Only a new output directory is accepted. Database TEMP privileges are operator
bootstrap policy, applied separately to every cloned database. Shadow tests
deliberately restore TEMP to show that qualified owner APIs remain correct.
"""
import argparse
import difflib
import importlib.util
import json
from pathlib import Path
import time
import uuid

HERE=Path(__file__).resolve()
spec=importlib.util.spec_from_file_location('hygiene_outcome',HERE.with_name('operation_outcome.py'))
outcome=importlib.util.module_from_spec(spec)
spec.loader.exec_module(outcome)
scope,ad,base,sql,q=outcome.scope,outcome.ad,outcome.base,outcome.sql,outcome.q
MIGRATION=base.ROOT/'sql/operationstore/011_authority_hygiene.sql'
OWNED="n.nspname IN ('pipeline_core','pipeline_audit','pipeline_security','pipeline_api','pipeline_admission')"
SHADOW="""DO $$ DECLARE r RECORD; BEGIN
  FOR r IN SELECT DISTINCT c.relname FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
    WHERE (n.nspname='pg_catalog' OR n.nspname LIKE 'pipeline\\_%') AND c.relkind IN ('r','v','m','p','f') LOOP
    EXECUTE pg_catalog.format('CREATE TEMP TABLE %I(shadow_marker int)', r.relname);
  END LOOP; END $$;"""


class Stand(outcome.finalize.Stand):
    """Keep runtime diagnostics and SQLSTATE markers in one container stream.

    Docker can deliver separate stdout/stderr frames out of order. Redirecting
    inside the container preserves error-before-marker ordering without dropping
    diagnostics or changing the SQLSTATE oracle. Batch installation keeps its
    separate stderr and ON_ERROR_STOP contract. No external endpoint is accepted.
    """
    def psql(self,database,role='postgres',stop=True):
        command=super().psql(database,role,stop)
        if not stop:
            index=command.index('psql')
            command=command[:index]+['sh','-c','exec "$@" 2>&1','aprime-psql']+command[index:]
        return command


def owner_paths(c):
    """All managed-schema functions, regardless of owner/definer flag, need a safe path."""
    rows=c.admin.ok(f"""SELECT p.oid::regprocedure::text||E'\\t'||coalesce(array_to_string(p.proconfig,E'\\t'),'')
      FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
      WHERE {OWNED};""")
    unsafe=[]
    for row in rows:
        name,*config=row.split('\t')
        configured=[item.removeprefix('search_path=') for item in config if item.startswith('search_path=')]
        parts=[p.strip() for p in configured[0].split(',')] if len(configured)==1 else []
        if not parts or parts[0]!='pg_catalog' or parts[-1]!='pg_temp' or any(
            p not in ('pg_catalog','pg_temp','pipeline_core','pipeline_audit','pipeline_security','pipeline_api','pipeline_admission') for p in parts):
            unsafe.append(name)
    base.require(bool(rows),'owner function inventory was empty')
    base.require(not unsafe,'owner function search_path unsafe: '+str(unsafe))


def temporary_policy(c):
    """Operator bootstrap removes TEMP from PUBLIC and all fixture runtime LOGINs."""
    rows=c.admin.ok("""SELECT rolname FROM pg_catalog.pg_roles WHERE rolcanlogin AND NOT rolsuper
      AND has_database_privilege(oid,current_database(),'TEMPORARY');""")
    base.require(not rows,'runtime LOGIN still has TEMPORARY: '+str(rows))


def register(c,purpose='worker',platform=False):
    """Operator fixture registers one disposable role without touching bootstrap LOGINs."""
    login='hygiene_'+uuid.uuid4().hex[:20]
    group='pipeline_coordinator' if platform else 'pipeline_writer'
    target=scope.PLATFORM_SCOPE if platform else ad.SCOPE_A
    c.admin.ok(f'CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT {group} TO {login};')
    pinned=c.admin.value("SELECT EXISTS(SELECT 1 FROM pg_catalog.pg_attribute WHERE attrelid='pipeline_admission.principals'::regclass AND attname='role_oid');")=='t'
    if pinned:
        c.admin.ok(f"INSERT INTO pipeline_admission.principals(login,purpose,scope_id,role_oid) SELECT '{login}','{purpose}','{target}',oid FROM pg_catalog.pg_roles WHERE rolname='{login}';")
    else:
        c.admin.ok(f"INSERT INTO pipeline_admission.principals VALUES('{login}','{purpose}','{target}');")
    if platform:
        if pinned:
            c.admin.ok(f"INSERT INTO pipeline_admission.platform_coordinators(login,role_oid) SELECT '{login}',oid FROM pg_catalog.pg_roles WHERE rolname='{login}';")
        else:
            c.admin.ok(f"INSERT INTO pipeline_admission.platform_coordinators(login) VALUES('{login}');")
    return login,group,pinned


def recreate(c,login,group):
    """Role-admin event on a fresh stand: recreate the label, preserving no registry pin."""
    c.admin.ok(f'DROP ROLE {login}; CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT {group} TO {login};')


def role_recreated(c,session=False):
    f=scope.ScopedFlow(c,effect=False)
    login,group,_=register(c)
    first=c.connect(login)
    if session:
        first.value(sql('admit_session',f.iid,1,str(uuid.uuid4()),str(uuid.uuid4()),600000,'before-recreate','label'))
    else:
        first.value(sql('create_admitted_effect',f.pid,0))
    first.close()
    recreate(c,login,group)
    query=sql('admit_session',f.iid,1,str(uuid.uuid4()),str(uuid.uuid4()),600000,'after-recreate','label') if session else sql('create_admitted_effect',f.pid,0)
    c.connect(login).expect(query,'42501','admission principal','recreated role inherited registration')


def platform_pin(c):
    """Explicit principal requalification does not silently renew a global registry pin."""
    login,group,pinned=register(c,'coordinator',True)
    first=c.connect(login)
    epoch=int(c.admin.value('SELECT current_epoch FROM pipeline_core.executor_fence;'))
    first.value(sql('manage_admission_epoch',str(uuid.uuid4()),epoch,'advance','before-recreate',600000))
    first.close()
    recreate(c,login,group)
    if pinned:
        c.admin.ok(f"UPDATE pipeline_admission.principals SET role_oid=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='{login}') WHERE login='{login}';")
    epoch=int(c.admin.value('SELECT current_epoch FROM pipeline_core.executor_fence;'))
    c.connect(login).expect(sql('manage_admission_epoch',str(uuid.uuid4()),epoch,'advance','after-recreate',600000),
                            '42501','global platform coordinator required','recreated role inherited global platform pin')


def private_session_acl(c):
    """A retained direct grant must not expose the legacy NAME-only issuer."""
    f=scope.ScopedFlow(c,effect=False)
    c.admin.ok("UPDATE pipeline_admission.principals SET role_oid=0 WHERE login='admit_worker_a';")
    f.worker.expect(sql('admit_session',f.iid,1,str(uuid.uuid4()),str(uuid.uuid4()),600000,'public-control','label'),
                    '42501','admission principal','public session issuer missed stale OID')
    query=sql('admit_session_by_name',f.iid,1,str(uuid.uuid4()),str(uuid.uuid4()),600000,'private-bypass','label').replace('pipeline_api.','pipeline_admission.')
    f.worker.expect(query,'42501','permission denied for function','retained helper ACL bypassed OID wrapper')


class ShadowCase:
    """Test-only stronger attacker: TEMP is explicitly restored per runtime LOGIN."""
    def __init__(self,c):
        self.case=c

    def __getattr__(self,name):
        return getattr(self.case,name)

    def connect(self,login):
        self.case.admin.ok(f'GRANT TEMPORARY ON DATABASE {self.case.database} TO {login};')
        session=self.case.connect(login)
        session.ok(SHADOW)
        return session


def shadow_vertical(c):
    proxy=ShadowCase(c)
    for login,session in [('opstore_controller',c.controller),('opstore_witness',c.witness)]:
        c.admin.ok(f'GRANT TEMPORARY ON DATABASE {c.database} TO {login};')
        session.ok(SHADOW)
    f=scope.ScopedFlow(proxy)
    base.require(f.worker.value('SELECT count(*) FROM pg_temp.pg_roles;')=='0','catalog shadow fixture missing')
    base.require(f.worker.value('SELECT count(*) FROM pg_temp.effect_attempts;')=='0','table shadow fixture missing')
    f.step('reserved',0); f.step('executing',1); f.step('verifying',2)
    outcome.classify(f)
    base.require(outcome.status(f)=='succeeded|true|Succeeded','shadowed vertical changed verified metadata outcome')
    other=scope.ScopedFlow(proxy,suffix='b')
    other.step('reserved',0)
    other.intake.value(sql('cancel_admitted_operation',other.pid))
    base.require(outcome.status(other).startswith('cancelled|true|'),'shadowed cancel changed outcome')


def prepare(c,source,temporary=True):
    """Apply candidate after cloning: database ACLs are not inherited from a template."""
    c.admin.ok("GRANT USAGE ON SCHEMA pipeline_admission TO admit_worker_a,admit_platform,outcome_acl_extra;")
    c.admin.ok("GRANT EXECUTE ON FUNCTION pipeline_api.admit_session(uuid,bigint,uuid,uuid,integer,text,text) TO admit_worker_a;")
    c.stand.script(c.database,source)
    # Platform bootstrap, deliberately outside the schema migration.
    if temporary:
        c.admin.ok(f'REVOKE TEMPORARY ON DATABASE {c.database} FROM PUBLIC;')


def run_case(stand,name,fn,directory,source=None,temporary=True):
    def call(c):
        if source is not None:
            prepare(c,source,temporary)
        fn(c)
    return base.run_case(stand,'tpl_hygiene_before',name,call,directory)


def regression_cases():
    """Reuse the accepted 010 behavior oracles without editing their historical inputs."""
    result={**ad.CASES,**scope.CASES,
            **{'same_item_'+state:(lambda c,state=state:outcome.same_item(c,state)) for state in ('executing','indeterminate','succeeded')},
            'isolated_head':outcome.isolated_head,'owned_update':scope.owned,
            'owned_key_revoke_commit':lambda c:scope.owned(c,'commit'),
            'owned_key_revoke_rollback':lambda c:scope.owned(c,'rollback')}
    for name,fn in scope.authority.CASES.items():
        result['authority_'+name]=lambda c,fn=fn:fn(scope.PlatformCase(c))
    result['authority_atomic']=scope.authority_atomic
    result.update({'outcome_'+name:fn for name,fn in outcome.CASES.items()})
    result.update({'outcome_'+name:fn for name,fn in outcome.ACL_CASES.items()})
    return result


def mutation_checks(stand,out,report,source,checks):
    """Require named semantic failures; setup errors never prove sensitivity."""
    mutations=[
        ('skip_owner_paths','owner_paths','owner function search_path unsafe',
         "WHERE n.nspname IN",
         "WHERE FALSE AND n.nspname IN"),
        ('definers_only','owner_paths','owner function search_path unsafe',
         "WHERE n.nspname IN",
         "WHERE p.prosecdef AND n.nspname IN"),
        ('pipeline_owner_only','owner_paths','owner function search_path unsafe',
         "WHERE n.nspname IN",
         "WHERE p.proowner='pipeline_owner'::regrole AND n.nspname IN"),
        ('actor_name_only','role_recreated','recreated role inherited registration',
         'WHERE p.login=SESSION_USER AND p.role_oid=SESSION_USER::regrole::oid\n        AND p.purpose=$1',
         'WHERE p.login=SESSION_USER\n        AND p.purpose=$1'),
        ('platform_name_only','platform_pin','recreated role inherited global platform pin',
         'WHERE login=SESSION_USER AND role_oid=SESSION_USER::regrole::oid',
         'WHERE login=SESSION_USER'),
        ('retain_private_acl','private_session_acl','retained helper ACL bypassed OID wrapper',
         "p.proname IN ('actor','admit_session_by_name','manage_admission_epoch_by_name')",
         "p.proname IN ('actor','manage_admission_epoch_by_name')"),
    ]
    for name,case,diagnostic,old,new in mutations:
        base.require(source.count(old)==1,'ambiguous hygiene mutation: '+name)
        changed=source.replace(old,new)
        directory=out/('mutant-'+name)
        directory.mkdir()
        (directory/'mutation.diff').write_text(''.join(difflib.unified_diff(source.splitlines(True),changed.splitlines(True))))
        record=run_case(stand,case,checks[case],directory/'case',changed)
        record.update(mutant=name,killed=not record['accepted'] and diagnostic in record.get('oracle_failure',''))
        report['mutants'].append(record)
        base.require(record['killed'],'hygiene mutant survived or wrong reason: '+name)
    record=run_case(stand,'temporary_policy',temporary_policy,out/'mutant-keep-public-temp'/'case',source,temporary=False)
    record.update(mutant='keep_public_temp',killed=not record['accepted'] and 'runtime LOGIN still has TEMPORARY' in record.get('oracle_failure',''))
    report['mutants'].append(record)
    base.require(record['killed'],'TEMP bootstrap mutant survived or wrong reason')


def installation_checks(stand,out,report,source):
    """Preflight refusals and late faults retain the complete original catalog."""
    def columns(c):
        return c.admin.value("""SELECT jsonb_agg(jsonb_build_array(attrelid,attnum,attname,atttypid,attnotnull,attisdropped) ORDER BY attrelid,attnum)::text
          FROM pg_catalog.pg_attribute WHERE attnum>0 AND attrelid IN
          ('pipeline_admission.principals'::regclass,'pipeline_admission.platform_coordinators'::regclass);""")

    def refuse(c,candidate,message,with_plan=False):
        before=columns(c)
        outcome.refuse_installation(c,candidate,message,with_plan)
        base.require(columns(c)==before,'refused upgrade changed registry columns')

    scope.install(stand,'tpl_hygiene_without_outcome',scope.MIGRATION.read_text())
    record=base.run_case(stand,'tpl_hygiene_without_outcome','without_010',
                         lambda c:refuse(c,source,'authority hygiene requires operation outcome 010'),out/'installation'/'without_010')
    report['installation'].append(record)
    base.require(record['accepted'],'hygiene accepted installation without 010')
    tests=[('existing_plan',source,'authority hygiene requires no admitted plans',True),
           ('late_fault',source.replace('\nCOMMIT;',"\nDO $$ BEGIN RAISE EXCEPTION 'hygiene install fault' USING ERRCODE='23514'; END $$;\nCOMMIT;"),
            'hygiene install fault',False)]
    for name,candidate,message,with_plan in tests:
        fn=lambda c,candidate=candidate,message=message,with_plan=with_plan:refuse(c,candidate,message,with_plan)
        record=run_case(stand,name,fn,out/'installation'/name)
        report['installation'].append(record)
        base.require(record['accepted'],'hygiene installation failed: '+name)
    def unexpected_path(c):
        c.admin.ok('ALTER FUNCTION pipeline_admission.check_plan(uuid,boolean) SET search_path TO public;')
        refuse(c,source,'untrusted owner function search_path')
    record=run_case(stand,'untrusted_path',unexpected_path,out/'installation'/'untrusted_path')
    report['installation'].append(record)
    base.require(record['accepted'],'hygiene accepted untrusted owner search_path')
    fault=tests[1][1]
    anchor='ALTER TABLE pipeline_admission.principals ADD COLUMN role_oid OID;'
    base.require(fault.count(anchor)==1,'ambiguous install commit mutation')
    changed=fault.replace(anchor,anchor+'\nCOMMIT;\nBEGIN;')
    directory=out/'mutant-commit-registry-column'
    directory.mkdir()
    (directory/'mutation.diff').write_text(''.join(difflib.unified_diff(fault.splitlines(True),changed.splitlines(True))))
    record=run_case(stand,'commit_registry_column',lambda c:refuse(c,changed,'hygiene install fault'),directory/'case')
    record.update(mutant='commit_registry_column',killed=not record['accepted'] and
                  'refused upgrade changed registry columns' in record.get('oracle_failure',''))
    report['mutants'].append(record)
    base.require(record['killed'],'partial registry DDL commit escaped rollback oracle')


def sources():
    return {**outcome.sources(),str(HERE.relative_to(base.ROOT)):base.digest(HERE),
            str(MIGRATION.relative_to(base.ROOT)):base.digest(MIGRATION)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    out=args.output.resolve(); out.mkdir(parents=True,exist_ok=False)
    stand=Stand(out)
    report={'accepted':False,'sources_before':sources(),'red':[],'cases':[],'mutants':[],'installation':[],'regression':[],'image':base.IMAGE}
    wall,mono=time.time(),time.monotonic()
    source=MIGRATION.read_text()
    for path in report['sources_before']:
        dest=out/'sources'/(path+'.snapshot'); dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes((base.ROOT/path).read_bytes())
    try:
        stand.up(); report['postgres_version']=stand.version
        outcome.install(stand,'tpl_hygiene_before',outcome.MIGRATION.read_text(),legacy_grants=True)
        ad.Flow,ad.witness_proof,ad.raw_guard=scope.ScopedFlow,scope.witness_proof,scope.raw_guard
        scope.authority.extra.ad.Flow,scope.authority.extra.ad.witness_proof=scope.ScopedFlow,scope.witness_proof
        checks={'owner_paths':owner_paths,'temporary_policy':temporary_policy,'role_recreated':role_recreated,
                'session_role_recreated':lambda c:role_recreated(c,True),'platform_pin':platform_pin,
                'private_session_acl':private_session_acl,'shadow_vertical':shadow_vertical}
        for name,diagnostic in [('owner_paths','owner function search_path unsafe'),('role_recreated','recreated role inherited registration'),
                                ('session_role_recreated','recreated role inherited registration'),('platform_pin','recreated role inherited global platform pin')]:
            record=run_case(stand,name,checks[name],out/('red-'+name))
            report['red'].append(record)
            base.require(not record['accepted'] and diagnostic in record.get('oracle_failure',''),'wrong hygiene RED: '+name)
        for name,fn in checks.items():
            record=run_case(stand,name,fn,out/name,source)
            report['cases'].append(record)
            print(name+': '+('PASS' if record['accepted'] else 'FAIL'),flush=True)
            base.require(record['accepted'],'authority hygiene failed: '+name)
        mutation_checks(stand,out,report,source,checks)
        installation_checks(stand,out,report,source)
        for name,fn in regression_cases().items():
            record=run_case(stand,name,fn,out/'regression'/name,source)
            report['regression'].append(record)
            base.require(record['accepted'],'hygiene regression failed: '+name)
        report['accepted']=True
    except Exception as error:
        report['error']=type(error).__name__+': '+str(error)
    finally:
        try: report['cleanup']=stand.down()
        except Exception as error: report['cleanup'],report['cleanup_error']=False,str(error)
        report['sources_after']=sources(); report['sources_unchanged']=report['sources_before']==report['sources_after']
        report['seconds']=time.monotonic()-mono; report['host_suspended']=abs(time.time()-wall-report['seconds'])>60
        report['accepted'] &= report['cleanup'] and report['sources_unchanged'] and not report['host_suspended']
        (out/'run.json').write_text(json.dumps(report,indent=2)+'\n'); (out/'commands.json').write_text(json.dumps(stand.commands,indent=2)+'\n')
    print(json.dumps({k:report.get(k) for k in ('accepted','error','cleanup','sources_unchanged')}))
    return 0 if report['accepted'] else 1


if __name__=='__main__':
    raise SystemExit(main())
