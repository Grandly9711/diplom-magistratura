#!/usr/bin/env python3
"""Test scoped signature-result authorization on owned full-chain PostgreSQL.

This initial reproducer requires actual own-scope positive calls and rejects a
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
    for source,target in [('a','b'),('b','a')]:
        e,actor = items[target],items[source]['actor']
        before = snapshot(c)
        actor.ok('BEGIN;')
        try:
            state,_ = actor.call(f.statement(e,'invalid','foreign-bundle'))
            report.setdefault('foreign',[]).append({'actor':actor.role,'targetScope':target,'sqlstate':state,'error':actor.error})
            if state == '00000':raise ForeignResultAccepted('foreign-signature-result-accepted: '+source+'->'+target)
            f.base.require(state == '42501' and 'signature check scope denied' in actor.error,'wrong scope refusal reason')
        finally:actor.ok('ROLLBACK;')
        f.base.require(snapshot(c) == before,'refused foreign result changed persistent state')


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
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    paths = list((f.ROOT/'sql/operationstore').glob('*.sql'))+list((f.ROOT/'sql/dispatchgate').glob('*.sql'))+list(Path(__file__).parent.glob('*.py'))
    paths += list((f.ROOT/'conformance/operationstore/postgresql').glob('*.py'))+[f.base.BASE/name for name in f.base.BASE_FILES]+[f.base.FIXTURES]
    pins = lambda:{str(p.relative_to(f.ROOT)):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}
    report={'passed':False,'cleanup':False,'sourceDigests':pins(),'cryptoClaim':False,'stage':'setup'};started=time.monotonic()
    stand=f.m.hygiene.Stand(args.output);c=None
    try:
        stand.up();report['postgres']=stand.version;report['postgresImageID']=stand.image['Id']
        f.install(stand,'scope_template')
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
