#!/usr/bin/env python3
"""Test one uncertainty transition on an owned, pinned, disposable PostgreSQL.

Actual LOGIN sessions, exact raw footprint, Go Replay, and server-observed waits
check the SQL contract. No external endpoint, image pull, runtime dispatcher or
general Advance adapter. Setup failures never count as negative-control kills.
"""
import argparse
import copy
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("writer.sql")
spec = importlib.util.spec_from_file_location("uncertainty_initial", ROOT / "conformance/initialattempt/run.py")
initial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(initial)
projection, base = initial.projection, initial.base
ROLE = {n: "uncertain_" + n for n in initial.ROLE}


def sources():
    paths = set(initial.sources()) | {str(Path(__file__).relative_to(ROOT)), str(SOURCE.relative_to(ROOT))}
    paths |= {str(p.relative_to(ROOT)) for p in (SOURCE.parent / "fixture").glob("*.go")}
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sorted(paths)}


class Case(initial.Case):
    """Reuse frozen session/inventory/barrier transport, with independent oracles.

    The operator installs scalar fixture rows and observes all 16 tables. Only
    separately enrolled LOGINs invoke the writer. Each case has its own DB.
    """
    def __init__(self, stand, number, source, post, out, binary, desc, docs, proposals):
        self.stand, self.database = stand, "a_prime_test_uncertain_" + str(number)
        self.out, self.binary, self.desc, self.docs, self.proposals = out, binary, copy.deepcopy(desc), docs, proposals
        self.sql, self.sessions, self.clients, self.verifications, self.barriers, self.times = [], [], {}, [], [], {}
        stand.script("postgres", "CREATE DATABASE " + self.database + " TEMPLATE a_prime_test_uncertain_template;")
        stand.script(self.database, "SET ROLE read_kernel_owner;" + initial.functions(source) + post + "RESET ROLE;")
        self.admin, self.observer = self.connect("postgres"), self.connect("postgres")
        self.oids = json.loads(self.admin.value("SELECT jsonb_object_agg(rolname,oid) FROM pg_roles WHERE rolname LIKE 'uncertain_%';"))
        self.receipts = json.loads(self.admin.value("SELECT jsonb_agg(jsonb_build_object('name',p.proname,'hash',encode(sha256(convert_to(p.prosrc,'UTF8')),'hex'),'owner',p.proowner::regrole::text,'definer',p.prosecdef,'volatility',p.provolatile,'config',p.proconfig,'public_execute',EXISTS(SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),'runtime_execute',has_function_privilege('uncertainty_writer',p.oid,'EXECUTE')) ORDER BY p.proname) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='write_api' AND p.proname IN ('lock_uncertainty_context','record_dispatch_uncertainty');"))
        expected = {n.split('.')[1]: hashlib.sha256(b.encode()).hexdigest() for n, b in re.findall(r"CREATE OR REPLACE FUNCTION (write_api\.\w+)\(.*? AS \$\$(.*?)\$\$;", source, re.S)}
        if len(self.receipts) != len(expected) or len(expected) != 2:
            raise base.SetupFailure("function receipt inventory differs")
        for r in self.receipts:
            if not (r['hash'] == expected[r['name']] and r['owner'] == 'read_kernel_owner' and r['definer'] and r['volatility'] == 'v' and
                    r['config'] == ['search_path=pg_catalog, pg_temp'] and not r['public_execute'] and
                    r['runtime_execute'] == (r['name'] == 'record_dispatch_uncertainty')):
                raise base.SetupFailure("function body/authority receipt differs")

    def predicate(self, name="create"):
        k = self.desc[name]['Key']
        return " AND ".join(k + "=" + projection.literal(v) for k, v in {
            'domain_id': k['Scope']['ControlDomainID'], 'placement_id': k['Scope']['PlacementID'],
            'operation_id': k['Identity']['OperationID'], 'effect_id': k['Identity']['EffectID']}.items())

    def args(self, name="create"):
        return projection.arguments(self.desc[name])[:-1] + [10, 3, self.desc[name]['AttemptID'], 2]

    def command(self, name="create", args=None):
        return "SELECT write_api.record_dispatch_uncertainty(" + ",".join(projection.literal(v) for v in (self.args(name) if args is None else args)) + ");"

    def begin(self, name="create", role=None):
        role = role or ROLE[name]
        self.times[role] = datetime.datetime.fromisoformat(self.admin.value("SELECT clock_timestamp();"))
        s = self.client(role)
        s.ok("BEGIN READ WRITE ISOLATION LEVEL READ COMMITTED; SET LOCAL synchronous_commit=on; SET LOCAL lock_timeout='4s';")
        return s

    def accept(self, name="create", args=None, session=None):
        s = session or self.client(ROLE[name])
        code, _ = s.call(self.command(name, args))
        if code in ['PDU01', 'PDU02', 'PDU03', 'PWC02']:
            raise base.OracleFailure("valid uncertainty refused: " + code)
        if code != '00000':
            raise base.SetupFailure("unexpected uncertainty SQLSTATE: " + code + " " + s.error)

    def reject(self, setup="", args=None, code="PDU03", message="invalid uncertainty accepted", role=None, fragment="uncertainty"):
        if setup:
            self.admin.ok(setup)
        before = self.inventory()
        s = self.begin(role=role)
        s.expect(self.command(args=args), code, fragment, message)
        s.ok("ROLLBACK;")
        base.require(self.inventory() == before, "rejected uncertainty changed records")

    def read(self, name="create", expected="uncertain", role=None):
        s = self.connect(role or ROLE[name])
        s.ok("BEGIN READ ONLY ISOLATION LEVEL READ COMMITTED;")
        raw = s.value("SELECT read_api.load_finalization_document(" + ",".join(projection.literal(v) for v in projection.arguments(self.desc[name])) + ");")
        s.ok("COMMIT;")
        path = self.out / ("read-" + str(len(self.verifications)) + ".json")
        path.write_text(raw + "\n")
        cmd = [str(self.binary), '-mode', 'verify', '-input', str(self.out.parent / 'fixtures' / (name + '-' + expected + '.json')), '-output', str(path)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        self.verifications.append({'command': cmd, 'exit_code': r.returncode, 'stdout': r.stdout, 'stderr': r.stderr, 'file': path.name})
        if r.returncode not in [0, 1] or (r.returncode == 1 and not r.stderr.startswith(('decode: ', 'query: ', 'uncertainty proposal differs', 'uncertainty allowed retry:'))):
            raise base.SetupFailure('typed uncertainty checker failed unexpectedly: ' + r.stderr)
        if r.returncode == 0 and (r.stdout != 'verified uncertainty\n' or r.stderr):
            raise base.SetupFailure('typed checker confirmation missing')
        base.require(r.returncode == 0, 'SQL uncertainty differs from Go Replay')

    def committed(self, before, name="create", role=None):
        role = role or ROLE[name]
        after, expected = self.inventory(), copy.deepcopy(before)
        k = self.desc[name]['Key']
        chain = {'domain_id': k['Scope']['ControlDomainID'], 'placement_id': k['Scope']['PlacementID'],
                 'operation_id': k['Identity']['OperationID'], 'effect_id': k['Identity']['EffectID']}
        match = lambda r: all(r[n] == v for n, v in chain.items())
        for table in ['read_core.effects', 'read_core.attempts']:
            replacement = [r for t, r in projection.rows(self.proposals[name]) if 'read_core.' + t == table]
            expected[table] = [r for r in expected[table] if not match(r)] + replacement
        new = [r for r in after['read_core.journal'] if match(r) and r['seq'] == 4]
        base.require(len(new) == 1, 'uncertainty footprint differs')
        payload = new[0]['payload']
        base.require(set(payload) == {'actor_worker_id', 'actor_epoch', 'actor_role_oid', 'recorded_at'}, 'uncertainty footprint differs')
        now = datetime.datetime.fromisoformat(self.admin.value('SELECT clock_timestamp();'))
        recorded = datetime.datetime.fromisoformat(payload['recorded_at'])
        base.require(self.times[role] <= recorded <= now and payload['actor_worker_id'] == k['WorkerID'] and
                     payload['actor_epoch'] == k['Epoch'] and payload['actor_role_oid'] == self.oids[role], 'uncertainty footprint differs')
        entry = next(r for t, r in projection.rows(self.proposals[name]) if t == 'journal' and r['seq'] == 4)
        entry['payload'] = payload
        expected['read_core.journal'].append(entry)
        base.require(after == initial.normalized(expected), 'uncertainty footprint differs')
        self.read(name, role=role)


def ready(c, name='create', setup=''):
    if setup:
        c.admin.ok(setup)
    before = c.inventory()
    s = c.begin(name)
    c.accept(name)
    s.ok('COMMIT;')
    c.committed(before, name)


def rollback(c):
    before = c.inventory()
    s = c.begin(); c.accept(); s.ok('ROLLBACK;')
    base.require(c.inventory() == before, 'uncertainty rollback changed records')
    c.read(expected='executing')


def bindings(c):
    for index in range(16):
        args = c.args()
        args[index] = None
        code = 'PDU03' if index in [13, 14, 15] else 'PDU02' if index in [8, 12] else 'PWC02'
        c.reject(args=args, code=code, fragment='write context' if code == 'PWC02' else 'uncertainty')
    for index, value, code, message in [(12, 9, 'PDU02', 'stale Operation accepted'), (13, 2, 'PDU03', 'stale Effect accepted'),
                                      (15, 1, 'PDU03', 'stale Attempt accepted'), (8, 6, 'PDU02', 'stale epoch accepted'),
                                      (0, c.desc['foreign']['Key']['Store']['UUID'], 'PWC02', 'foreign store accepted')]:
        args = c.args(); args[index] = value
        c.reject(args=args, code=code, message=message, fragment='write context' if code == 'PWC02' else 'uncertainty')


def authority(c):
    for role, code, fragment in [('uncertain_no_grant', 'PWC02', 'write context'), ('uncertain_foreign', 'PWC02', 'write context'),
                                 ('uncertain_readonly', '42501', 'permission denied')]:
        c.reject(role=role, code=code, fragment=fragment, message='unauthorized uncertainty accepted')


def profiles(c):
    for profile in ['READ ONLY ISOLATION LEVEL READ COMMITTED', 'READ WRITE ISOLATION LEVEL REPEATABLE READ']:
        s = c.client(ROLE['create']); s.ok('BEGIN ' + profile + ';')
        s.expect(c.command(), 'PDU01', 'uncertainty profile', 'bad transaction profile accepted'); s.ok('ROLLBACK;')
    s = c.begin(); s.ok('SET LOCAL synchronous_commit=off;')
    s.expect(c.command(), 'PDU01', 'uncertainty profile', 'sync-off call accepted'); s.ok('ROLLBACK;')


def corrupt(c, statement):
    # Operator-only corruption; runtime has neither private DML nor trigger DDL.
    before = c.inventory()
    c.admin.ok('BEGIN; ALTER TABLE read_core.journal DISABLE TRIGGER initial_journal_rows;' + statement +
               'ALTER TABLE read_core.journal ENABLE TRIGGER initial_journal_rows; COMMIT;')
    c.reject(message='corrupt prefix accepted')
    # Each corruption case has a fresh clone; original retained for investigation.
    (c.out / 'before-corruption.json').write_text(json.dumps(before, indent=2) + '\n')


def repeated(c):
    ready(c)
    c.reject(code='PDU02', message='repeated uncertainty accepted')


def new_claim(c):
    c.admin.ok("UPDATE read_core.coordination_scopes SET holder_worker_id='recovery-worker',epoch=epoch+1;")
    c.reject(code='PDU02', message='old worker accepted')
    c.desc['create']['Key'].update(WorkerID='recovery-worker', Epoch=8)
    before = c.inventory(); s = c.begin(role='uncertain_recovery')
    c.accept(session=s); s.ok('COMMIT;')
    c.committed(before, role='uncertain_recovery')


def fault(c):
    c.admin.ok("CREATE FUNCTION public.uncertain_fault() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'injected journal fault' USING ERRCODE='PDU99'; END; $$; CREATE TRIGGER uncertain_fault BEFORE INSERT ON read_core.journal FOR EACH ROW EXECUTE FUNCTION public.uncertain_fault();")
    c.reject(code='PDU99', fragment='injected journal fault', message='journal fault ignored')


def commit_profile(c, immediate=False):
    before = c.inventory(); s = c.begin(); c.accept()
    if immediate:
        s.ok('SET CONSTRAINTS ALL IMMEDIATE;')
    s.ok('SET LOCAL synchronous_commit=off;')
    if immediate:
        s.ok('COMMIT;'); c.committed(before)
    else:
        s.expect('COMMIT;', 'PIA04', 'commit profile rejected', 'post-call sync off committed')
        base.require(c.inventory() == before, 'profile refusal did not roll back')


def finish_thread(thread, result, code, message):
    thread.join(6)
    if thread.is_alive() or 'exception' in result:
        raise base.SetupFailure('writer thread did not finish: ' + repr(result))
    actual = result.get('state')
    if actual != code:
        if actual in ['00000', 'PDU02', 'PWC02']:
            raise base.OracleFailure(message + ': ' + str(actual))
        raise base.SetupFailure('wrong race rejection: ' + repr(result))


def race(c, commit):
    before = c.inventory()
    a = c.begin(); c.accept()
    b = c.connect(ROLE['create']); b.ok("BEGIN READ WRITE ISOLATION LEVEL READ COMMITTED; SET LOCAL lock_timeout='4s';")
    thread, result = c.wait(a, b, c.command())
    a.ok('COMMIT;' if commit else 'ROLLBACK;')
    finish_thread(thread, result, 'PDU02' if commit else '00000', 'wrong concurrent writer outcome')
    b.ok('ROLLBACK;' if commit else 'COMMIT;')
    c.committed(before)


def wait_change(c, kind):
    k = c.desc['create']['Key']
    scope = 'domain_id=' + projection.literal(k['Scope']['ControlDomainID']) + ' AND scope_id=' + projection.literal(k['Scope']['CoordinationID'])
    if kind in ['lease_parent', 'lease_dml']:
        c.admin.ok("UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '1 second' WHERE " + scope + ';')
    if kind == 'lease_dml':
        c.admin.ok("CREATE FUNCTION public.uncertain_wait() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN PERFORM pg_advisory_xact_lock(97417,1); RETURN NEW; END; $$; CREATE TRIGGER uncertain_wait AFTER UPDATE ON read_core.attempts FOR EACH ROW EXECUTE FUNCTION public.uncertain_wait();")
    before = c.inventory()
    c.admin.ok('BEGIN;')
    if kind == 'lease_dml':
        c.admin.ok('SELECT pg_advisory_xact_lock(97417,1);')
    else:
        c.admin.ok("SELECT version FROM read_core.gates WHERE domain_id=" + projection.literal(k['Scope']['ControlDomainID']) + ' AND cluster_id=' + projection.literal(c.desc['create']['Gate']['Cluster']) + ' FOR UPDATE;')
    s = c.begin(); thread, result = c.wait(c.admin, s, c.command())
    try:
        if kind.startswith('lease_'):
            end = time.monotonic() + 2
            while c.observer.value('SELECT lease_expires_at<=clock_timestamp() FROM read_core.coordination_scopes WHERE ' + scope + ';') != 't':
                if time.monotonic() > end:
                    raise base.SetupFailure('server lease did not expire')
                time.sleep(.01)
        elif kind == 'grant':
            c.admin.ok("DELETE FROM read_security.write_scope_grants WHERE role_oid='uncertain_create'::regrole::oid;")
        elif kind == 'cas':
            c.admin.ok('UPDATE read_core.operations SET version=version+1;')
        c.admin.ok('COMMIT;')
    finally:
        if thread.is_alive():
            c.admin.ok('ROLLBACK;')
        thread.join(6)
    finish_thread(thread, result, 'PWC02' if kind == 'grant' else 'PDU02', 'post-wait protection lost')
    s.ok('ROLLBACK;')
    after = c.inventory()
    if kind.startswith('lease_'):
        base.require(after == before, 'expired write changed records')
    else:
        for table in before:
            if table not in ['read_security.write_scope_grants', 'read_core.operations']:
                base.require(after[table] == before[table], 'post-wait rejection changed records')


def permissions(c):
    s = c.begin()
    for statement in ['SELECT * FROM read_core.attempts;', "UPDATE read_core.attempts SET state='failed_no_effect';", 'SET ROLE read_kernel_owner;']:
        s.expect(statement, '42501', 'permission denied', 'private authority exposed')
        s.ok('ROLLBACK;'); s = c.begin()
    s.ok('ROLLBACK;')


def cases():
    result = {'create': ready, 'update': lambda c: ready(c, 'update'), 'foreign': lambda c: ready(c, 'foreign'),
        'closed': lambda c: ready(c, setup="UPDATE read_core.gates SET stage='closed',version=version+1;"),
        'suspended': lambda c: ready(c, setup="UPDATE read_core.gates SET stage='suspended_untrusted',incident_ref='incident';"),
        'cancelled': lambda c: ready(c, setup="UPDATE read_core.operations SET state='cancelled',cancel_requested=true;"),
        'superseded': lambda c: ready(c, setup="UPDATE read_core.operations SET state='superseded',superseded=true;"),
        'rollback': rollback, 'bindings': bindings, 'authority': authority, 'profiles': profiles,
        'retired': lambda c: c.reject("UPDATE read_core.physical_clusters SET state='retired';", code='PDU02'),
        'expired': lambda c: c.reject("UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()-interval '1 second';", code='PDU02'),
        'replaced': lambda c: c.reject('UPDATE read_core.coordination_scopes SET epoch=epoch+1;', code='PDU02'),
        'new_claim': new_claim,
        'effect_version': lambda c: c.reject('UPDATE read_core.effects SET version=4;', code='PDU02', message='stale stored Effect accepted'),
        'completed': lambda c: c.reject("UPDATE read_core.operations SET state='completed';", code='PDU02'),
        'intent': lambda c: c.reject("UPDATE read_core.operations SET accepted_intent=jsonb_set(accepted_intent,'{IntentRef}','\"changed\"');", code='PDU02'),
        'plan': lambda c: c.reject("UPDATE read_core.plans SET payload=payload||'{\"unknown\":true}';", code='PDU02'),
        'repeated': repeated, 'fault': fault, 'commit_profile': commit_profile,
        'immediate_boundary': lambda c: commit_profile(c, True), 'permissions': permissions,
        'race_commit': lambda c: race(c, True), 'race_rollback': lambda c: race(c, False),
        'lease_parent': lambda c: wait_change(c, 'lease_parent'), 'lease_dml': lambda c: wait_change(c, 'lease_dml'),
        'grant_wait': lambda c: wait_change(c, 'grant'), 'cas_wait': lambda c: wait_change(c, 'cas')}
    for label, sql in {
        'journal_gap': 'DELETE FROM read_core.journal WHERE seq=1;',
        'journal_input': "UPDATE read_core.journal SET input_value=input_value||'{\"unexpected\":0}' WHERE seq=2;",
        'journal_binding': "UPDATE read_core.journal SET input_value=jsonb_set(input_value,'{Basis,Binding,PlanID}','\"foreign\"') WHERE seq=3;",
        'state': "UPDATE read_core.attempts SET state='succeeded';",
        'dispatch': "UPDATE read_core.attempts SET dispatch='not_committed';",
        'attempt_version': 'UPDATE read_core.attempts SET version=1;',
        'basis': "UPDATE read_core.attempts SET command_basis=jsonb_set(command_basis,'{Kind}','\"receipt\"');",
        'reservation': "UPDATE read_core.attempts SET reservation_ref='';",
    }.items():
        result[label] = lambda c, sql=sql: corrupt(c, sql)
    return result


def variants(source):
    last = '  PERFORM write_api.lock_uncertainty_context(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,p_operation_version,4);'
    start, end = source.index('  INSERT INTO read_core.journal('), source.index('  -- DML/trigger waits')
    return [
        ('no_journal', 'create', source[start:end], '', 'uncertainty footprint differs'),
        ('terminal_state', 'create', "SET state='indeterminate'", "SET state='failed_no_effect'", 'uncertainty footprint differs'),
        ('clear_dispatch', 'create', "SET state='indeterminate',version=version+1", "SET state='indeterminate',dispatch='not_committed',version=version+1", 'uncertainty footprint differs'),
        ('wrong_event', 'create', "'Event','dispatch_uncertain'", "'Event','no_effect_proven'", 'uncertainty footprint differs'),
        ('no_attempt_increment', 'create', "SET state='indeterminate',version=version+1", "SET state='indeterminate',version=version", 'uncertainty footprint differs'),
        ('wrong_actor', 'create', "'actor_role_oid',SESSION_USER::", "'actor_role_oid',CURRENT_USER::", 'uncertainty footprint differs'),
        ('no_journal_check', 'journal_gap', 'IF history IS DISTINCT FROM expected_history THEN', 'IF false THEN', 'corrupt prefix accepted'),
        ('no_attempt_cas', 'attempt_version', 'a.version<>p_attempt_version OR ', '', 'corrupt prefix accepted'),
        ('no_operation_cas', 'bindings', 'operation_row.version<>p_operation_version OR ', '', 'stale Operation accepted'),
        ('no_effect_cas', 'effect_version', 'effect_row.version<>p_effect_version OR', 'false OR', 'stale stored Effect accepted'),
        ('no_scope_check', 'authority', '  PERFORM write_api.require_scope(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_operation,p_effect,p_plan);', '  NULL; -- weakened scoped authority', 'unauthorized uncertainty accepted'),
        ('open_gate_only', 'closed', 'WHERE domain_id=p_domain AND cluster_id=p_cluster FOR UPDATE;', "WHERE domain_id=p_domain AND cluster_id=p_cluster AND stage='open' FOR UPDATE;", 'valid uncertainty refused: PDU02'),
        ('no_final_fence', 'lease_dml', last, '  NULL; -- omitted final fence', 'post-wait protection lost'),
        ('active_only', 'cancelled', "operation_row.state NOT IN ('active','cancelled','superseded')", "operation_row.state<>'active'", 'valid uncertainty refused: PDU02'),
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--output', type=Path, required=True)
    out = p.parse_args().output.resolve(); out.mkdir(parents=True, exist_ok=False)
    pins, source = sources(), SOURCE.read_text()
    for path in pins:
        dest = out / 'sources' / (path + '.snapshot'); dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes((ROOT / path).read_bytes())
    stand, number = base.Stand(out), 0
    report = {'accepted': False, 'base': '0da2c3f', 'sources_before': pins, 'image': base.IMAGE, 'green': [], 'mutants': [], 'builds': []}
    start, wall = time.monotonic(), time.time()
    try:
        with tempfile.TemporaryDirectory(prefix='aprime-uncertainty-') as temp:
            helper, old = Path(temp) / 'fixture', Path(temp) / 'initial'
            def run_tool(command):
                r = subprocess.run(command, cwd=ROOT, env=dict(os.environ, GOCACHE='/tmp/diplom-go-cache'), capture_output=True, text=True, timeout=120)
                report['builds'].append({'command': command, 'exit_code': r.returncode, 'stdout': r.stdout, 'stderr': r.stderr})
                if r.returncode:
                    raise base.SetupFailure('fixture tool failed: ' + r.stderr)
            run_tool(['go', 'build', '-buildvcs=false', '-o', str(old), './conformance/initialattempt/fixture'])
            run_tool(['go', 'build', '-buildvcs=false', '-o', str(helper), './conformance/uncertainattempt/fixture'])
            run_tool([str(old), '-mode', 'generate', '-dir', str(out / 'initial-fixtures')])
            run_tool([str(helper), '-mode', 'generate', '-input', str(out / 'initial-fixtures'), '-output', str(out / 'fixtures')])
            report['go_version'] = subprocess.check_output(['go', 'version'], text=True).strip()
            desc = {d['Name']: d for d in json.loads((out / 'initial-fixtures/descriptors.json').read_text())}
            docs = {n: json.loads((out / 'fixtures' / (n + '-executing.json')).read_text()) for n in desc}
            proposals = {n: json.loads((out / 'fixtures' / (n + '-uncertain.json')).read_text()) for n in desc}
            stand.up(); report['postgres_version'], report['container'] = stand.version, stand.name
            stand.script('postgres', 'CREATE DATABASE a_prime_test_uncertain_template;')
            for path in [projection.AUTHORITY, initial.PROJECTION, initial.CONTEXT, initial.SOURCE, SOURCE]:
                stand.script('a_prime_test_uncertain_template', path.read_text())
            seed = 'BEGIN;'
            for doc in docs.values():
                seed += ''.join(projection.insert('read_core.' + t, r) for t, r in projection.rows(doc))
            seed += "UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()+interval '1 hour';"
            for role, name, execute, grant in [(ROLE[n], n, True, True) for n in desc] + [('uncertain_no_grant', 'create', True, False), ('uncertain_readonly', 'create', False, False), ('uncertain_recovery', 'create', True, True)]:
                k = desc[name]['Key']; s = k['Scope']
                seed += 'CREATE ROLE ' + role + ' LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader TO ' + role + "; ALTER ROLE " + role + " SET idle_in_transaction_session_timeout='10s';"
                if execute:
                    seed += 'GRANT uncertainty_writer TO ' + role + ';'
                worker = 'recovery-worker' if role == 'uncertain_recovery' else k['WorkerID']
                seed += 'INSERT INTO read_security.principals VALUES(' + projection.literal(role) + '::regrole::oid,' + projection.literal(worker) + ');'
                values = projection.literal(role) + '::regrole::oid,' + ','.join(projection.literal(s[n]) for n in ['ControlDomainID', 'PlacementID', 'CoordinationID'])
                seed += 'INSERT INTO read_security.scope_grants VALUES(' + values + ');'
                if grant:
                    seed += 'INSERT INTO read_security.write_scope_grants VALUES(' + values + ');'
            stand.script('a_prime_test_uncertain_template', seed + 'COMMIT;')
            scenarios = cases()
            def execute(name, case, old=None, new=None, expected=None):
                nonlocal number
                text = source
                if old is not None:
                    count = 2 if name == 'mutant_no_scope_check' else 1
                    if text.count(old) != count:
                        raise base.SetupFailure('mutation anchor differs: ' + name)
                    text = text.replace(old, new)
                number += 1; directory = out / name; directory.mkdir()
                (directory / 'writer.sql.snapshot').write_text(text)
                c = Case(stand, number, text, '', directory, helper, desc, docs, proposals)
                result = {'name': name, 'case': case, 'accepted': False, 'expected_oracle_failure': expected, 'sql_sha256': hashlib.sha256(text.encode()).hexdigest(), 'receipts': c.receipts}
                try:
                    try:
                        scenarios[case](c)
                    except base.OracleFailure as exc:
                        result['oracle_failure'] = str(exc)
                        if expected is None or not str(exc).startswith(expected):
                            raise
                    else:
                        if expected:
                            raise base.OracleFailure('uncertainty variant survived: ' + name)
                    result['accepted'] = True
                    return result
                finally:
                    c.close(); result['verifications'], result['barriers'] = c.verifications, c.barriers
                    (directory / 'case.json').write_text(json.dumps({'result': result, 'sql': c.sql}, indent=2) + '\n')
            controls = variants(source)
            _, case, old_text, new_text, expected = controls[0]
            report['red'] = execute('red_without_journal', case, old_text, new_text, expected)
            for name, case, old_text, new_text, expected in controls:
                report['mutants'].append(execute('mutant_' + name, case, old_text, new_text, expected))
            for name in scenarios:
                report['green'].append(execute('green_' + name, name))
            report['accepted'] = True
    except Exception as exc:
        report['error'] = repr(exc)
    finally:
        report['cleanup'], report['commands'] = stand.down(), stand.commands
        report['sources_after'] = sources(); report['sources_unchanged'] = pins == report['sources_after']
        report['seconds'] = time.monotonic() - start
        report['host_suspended'] = abs(time.time() - wall - report['seconds']) > 5
        report['accepted'] &= report['cleanup'] and report['sources_unchanged'] and not report['host_suspended']
        (out / 'run.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report.get(k) for k in ['accepted', 'error', 'cleanup', 'seconds', 'host_suspended']} | {'green': len(report['green']), 'mutants': len(report['mutants'])}))
    return 0 if report['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
