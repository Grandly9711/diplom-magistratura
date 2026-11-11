#!/usr/bin/env python3
"""Test scoped signature-result authorization on owned full-chain PostgreSQL.

The regression requires actual own-scope positive calls and rejects a
successful foreign write with a named semantic oracle. Only a fresh Docker DB
and new evidence directory are accepted; infrastructure failure is never denial.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import time

spec = importlib.util.spec_from_file_location('signature_scope_fixtures',Path(__file__).with_name('fixtures.py'))
f = importlib.util.module_from_spec(spec);spec.loader.exec_module(f)


class ForeignResultAccepted(AssertionError):
    """A legitimate scoped Controller actually wrote another scope's result."""


def snapshot(c):
    """Include audit/selection and all Attempt/Operation data, not only a count."""
    return c.admin.value("""SELECT jsonb_build_object(
      'checks',(SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.check_id),'[]') FROM pipeline_audit.evidence_signature_checks x),
      'selections',(SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.selection_id),'[]') FROM pipeline_admission.observation_selections x),
      'attempts',(SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.attempt_id),'[]') FROM pipeline_core.effect_attempts x),
      'operations',(SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.operation_id),'[]') FROM pipeline_core.operations x))::text;""")


def cases(c,report):
    items = {suffix:f.evidence(c,suffix) for suffix in ('a','b')}
    for suffix,e in items.items():
        e['actor'].ok(f.statement(e,'unverifiable'))
        report.setdefault('positive',[]).append({'actor':e['actor'].role,'scope':suffix,'verification':e['verification'],'result':'unverifiable'})
    def deny(actor,statement,fragment,case,state='42501'):
        before=snapshot(c);actor.ok('BEGIN;')
        try:
            actual,_=actor.call(statement)
            report.setdefault('denials',[]).append({'case':case,'actor':actor.role,'sqlstate':actual,'error':actor.error})
            if actual=='00000':raise ForeignResultAccepted('signature-authorization-missing: '+case)
            f.base.require(actual==state and fragment in actor.error,'wrong signature refusal reason: '+case)
        finally:actor.ok('ROLLBACK;')
        f.base.require(snapshot(c)==before,'denied signature call changed ledger/selection/Attempt/Operation: '+case)
    for source,target in [('a','b'),('b','a')]:
        for result in ('valid','invalid','unverifiable'):
            for bundle in (f.base.BUNDLE,'foreign-bundle'):
                deny(items[source]['actor'],f.statement(items[target],result,bundle),'signature check scope denied',source+'->'+target+':'+result+':'+bundle)
    # Nested owner execution must still authenticate the actual LOGIN. This
    # fixture isolates that rule; actual qualified finalization is a live flow.
    c.admin.ok("""CREATE FUNCTION pipeline_api.scope_nested_signature(vid uuid,dgst text,res text,bundle text)
      RETURNS timestamptz LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN
      RETURN pipeline_api.record_evidence_signature_check(vid,'ed25519/dsse-v1','canon-v1',dgst,'"""+f.base.KEY_MATERIAL+"""',res,
        CASE WHEN res='valid' THEN NULL ELSE 'nested fixture' END,'nested-fixture',bundle); END $$;
      ALTER FUNCTION pipeline_api.scope_nested_signature(uuid,text,text,text) OWNER TO pipeline_owner;
      REVOKE ALL ON FUNCTION pipeline_api.scope_nested_signature(uuid,text,text,text) FROM PUBLIC,scope_acl_direct;
      GRANT EXECUTE ON FUNCTION pipeline_api.scope_nested_signature(uuid,text,text,text) TO pipeline_controller;""")
    for source,target in [('a','b'),('b','a')]:
        e=items[source];e['actor'].ok(f.sql('scope_nested_signature',e['verification'],e['content'],'unverifiable','nested-bundle'))
        other=items[target];deny(e['actor'],f.sql('scope_nested_signature',other['verification'],other['content'],'valid',f.base.BUNDLE),
            'signature check scope denied','nested-'+source+'->'+target)
    # Inherited SET ROLE is not a way to replace SESSION_USER with a registered
    # group or another legitimate Controller label.
    a,b=items['a'],items['b']
    c.admin.ok('GRANT scope_controller_b TO scope_controller_a WITH INHERIT FALSE,SET TRUE;')
    for active in ('pipeline_controller','scope_controller_b'):
        a['actor'].ok('SET ROLE '+active+';')
        report.setdefault('setRole',[]).append(a['actor'].value('SELECT session_user||\'|\'||current_user;'))
        a['actor'].ok(f.statement(a,'unverifiable','set-role-bundle'))
        deny(a['actor'],f.statement(b,'valid'),'signature check scope denied','set-role-'+active+'-foreign')
        a['actor'].ok('RESET ROLE;')
    # Unknown, wrong-purpose, removed and recreated LOGINs all retain inherited
    # controller execute capability but must fail the pinned registry barrier.
    for label,registration in [('unknown',None),('purpose','witness'),('deleted','controller'),('recreated','controller')]:
        login='scope_identity_'+label
        c.admin.ok(f'CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT pipeline_controller TO {login};')
        if registration:
            key=f.q(f.base.KEY) if registration=='witness' else 'NULL'
            c.admin.ok(f"INSERT INTO pipeline_admission.observation_principals SELECT '{login}',oid,'{registration}','{f.m.ad.SCOPE_A}',{key} FROM pg_roles WHERE rolname='{login}';")
        session=c.connect(login)
        if label in ('deleted','recreated'):
            session.ok(f.statement(a,'unverifiable','identity-before-'+label))
            if label=='deleted':c.admin.ok(f"DELETE FROM pipeline_admission.observation_principals WHERE login='{login}';")
            else:
                session.close();c.admin.ok(f'DROP ROLE {login};CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;GRANT pipeline_controller TO {login};');session=c.connect(login)
        deny(session,f.statement(a,'unverifiable','identity-after-'+label),'observation principal denied','identity-'+label)
        session.ok('SET ROLE pipeline_controller;')
        deny(session,f.statement(a,'unverifiable','identity-role-'+label),'observation principal denied','identity-set-role-'+label)
        session.ok('RESET ROLE;')
    for login in ('scope_controller_a','scope_controller_b','scope_acl_direct'):
        session=c.connect(login)
        helper=f.statement(a,'unverifiable','helper-bundle').replace('pipeline_api.record_evidence_signature_check','pipeline_admission.record_signature_check_before_scope')
        deny(session,helper,'permission denied','retained-helper-'+login)
        deny(session,f.sql('authorize_signature_check',a['verification']).replace('pipeline_api.','pipeline_admission.'),
             'permission denied','scope-helper-'+login)
    deny(c.connect('scope_acl_direct'),f.statement(a,'unverifiable','direct-default-bundle'),'permission denied','direct-default-public')
    for suffix,e in items.items():
        e['actor'].ok(f.statement(e,'valid'))
        report['positive'].append({'actor':e['actor'].role,'scope':suffix,'verification':e['verification'],'result':'valid'})
        deny(e['actor'],f.statement(e,'valid'),'already final','own-write-once-'+suffix,'23505')
        invalid=f.evidence(c,suffix);invalid['actor'].ok(f.statement(invalid,'invalid','own-incident-bundle'))
        report['positive'].append({'actor':e['actor'].role,'scope':suffix,'verification':invalid['verification'],'result':'invalid-other-bundle'})
        deny(invalid['actor'],f.statement(invalid,'valid'),'previously failed signature verification','own-permanent-invalid-'+suffix,'23514')


def acl(c):
    """Inventory PUBLIC/default/direct/inherited rights and real role objects."""
    return json.loads(c.admin.value("""SELECT jsonb_build_object(
      'functions',(SELECT jsonb_agg(jsonb_build_object('signature',p.oid::regprocedure::text,'owner',pg_get_userbyid(p.proowner),
        'definer',p.prosecdef,'config',p.proconfig,'acl',coalesce(p.proacl,acldefault('f',p.proowner))::text))
        FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname IN ('pipeline_api','pipeline_admission') AND p.proname LIKE '%signature_check%'),
      'effective',(SELECT jsonb_agg(jsonb_build_object('login',r.rolname,'oid',r.oid,'canLogin',r.rolcanlogin,
        'inherit',r.rolinherit,'memberController',pg_has_role(r.oid,'pipeline_controller','MEMBER'),
        'setController',pg_has_role(r.oid,'pipeline_controller','SET'),
        'execute',has_function_privilege(r.oid,'pipeline_api.record_evidence_signature_check(uuid,text,text,text,text,text,text,text,text)','EXECUTE')) ORDER BY r.rolname)
        FROM pg_roles r WHERE r.rolname !~ '^pg_'),
      'memberships',(SELECT jsonb_agg(jsonb_build_object('role',pg_get_userbyid(roleid),'member',pg_get_userbyid(member),
        'inherit',inherit_option,'set',set_option,'admin',admin_option)) FROM pg_auth_members),
      'defaults',(SELECT coalesce(jsonb_agg(to_jsonb(a)),'[]') FROM pg_default_acl a),
      'registry',(SELECT jsonb_agg(to_jsonb(p)) FROM pipeline_admission.observation_principals p))::text;"""))


def main():
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--without-scope-migration',action='store_true',help='explicit historical RED control, never a runtime mode')
    parser.add_argument('--mutation',choices=('foreign-scope','retained-helper'),help='test-only owned-schema semantic removal')
    args=parser.parse_args()
    if args.without_scope_migration and args.mutation:parser.error('baseline and mutation are distinct controls')
    args.output.mkdir(parents=True,exist_ok=False)
    paths = list((f.ROOT/'sql/operationstore').glob('*.sql'))+list((f.ROOT/'sql/dispatchgate').glob('*.sql'))+list(Path(__file__).parent.glob('*.py'))
    paths += list((f.ROOT/'conformance/operationstore/postgresql').glob('*.py'))+[f.base.BASE/name for name in f.base.BASE_FILES]+[f.base.FIXTURES]
    pins = lambda:{str(p.relative_to(f.ROOT)):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}
    report={'passed':False,'cleanup':False,'sourceDigests':pins(),'cryptoClaim':False,'stage':'setup'};started=time.monotonic()
    stand=f.m.hygiene.Stand(args.output);c=None
    try:
        stand.up();report['postgres']=stand.version;report['postgresImageID']=stand.image['Id']
        f.install(stand,'scope_template')
        f.seed_acl_probes(stand,'scope_template')
        if not args.without_scope_migration:
            source=f.MIGRATION.read_text()
            if args.mutation=='foreign-scope':
                anchor='AND p.scope_id=actor.scope_id';f.base.require(source.count(anchor)==1,'scope mutant anchor changed')
                changed=source.replace(anchor,'AND TRUE /* owned test-only scope removal */')
                report['mutation']={'name':args.mutation,'originalDigest':'sha256:'+hashlib.sha256(source.encode()).hexdigest(),
                    'mutatedDigest':'sha256:'+hashlib.sha256(changed.encode()).hexdigest(),'removed':anchor}
                source=changed
            stand.script('scope_template',source)
            if args.mutation=='retained-helper':
                # The retained direct-grant fixture already has schema USAGE.
                # Regranting only EXECUTE to a role without USAGE is still
                # blocked, so it cannot demonstrate this ACL bypass.
                grant='GRANT EXECUTE ON FUNCTION pipeline_admission.record_signature_check_before_scope(uuid,text,text,text,text,text,text,text,text) TO scope_acl_direct;'
                stand.script('scope_template',grant);report['mutation']={'name':args.mutation,'grant':grant}
        c=f.base.Case(stand,'scope_template','full-chain-scope')
        report['installedACL']=acl(c)
        report['stage']='scope-cases';cases(c,report);report['passed']=True
    except Exception as error:
        report.update(errorType=type(error).__name__,diagnostic=str(error))
    finally:
        if c:
            c.dispose();(args.output/'transcript.json').write_text(json.dumps(c.transcript,indent=2)+'\n')
        try:report['cleanup']=stand.down() is True
        except Exception as error:report['cleanupError']=str(error)
        report['commands']=stand.commands
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-started
    report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: full-chain signature scope' if report['passed'] else 'FAIL: '+report.get('errorType','mandatory condition'))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
