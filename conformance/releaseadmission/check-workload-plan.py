#!/usr/bin/env python3
"""Exercise the draft planner with synthetic CR observations on a disposable private primary."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import time
import uuid

fixture = runpy.run_path(str(Path(__file__).with_name('check-workload-intake.py')))
require, record, encode, digest = (fixture[key] for key in ('require', 'record', 'encode', 'digest'))


def new_id():
    return str(uuid.uuid4())


def install(stand, name, binary):
    """Copy one locally built static test client into this stand's tmpfs only."""
    stand.execute('sh', '-ec', 'umask 077; cat > "$1"; chmod 700 "$1"', 'install', '/tmp/' + name,
                  data=binary.read_bytes())


def exercise(s):
    """Use a real release signature, separate LOGINs and concurrent CLI processes. No Kubernetes calls."""
    s.sql("""ALTER DATABASE postgres SET track_functions='pl';
        CREATE ROLE fixture_draft LOGIN;
        GRANT pipeline_secureworkload_planner TO fixture_draft;
        INSERT INTO pipeline_admission.principals(login,role_oid,purpose,scope_id)
            VALUES ('fixture_draft','fixture_draft'::regrole::oid,'planner',:'scope');""",
          variables=[('scope', fixture['SCOPE'])])
    folder = '/tmp/identity/'
    tls = dict(CAFile=folder+'ca.pem', CertificateFile=folder+'fixture_draft.pem', KeyFile=folder+'fixture_draft.key',
               ServerName='db.fixture.test', LeafSPKIDigest=s.server_pin)
    db = dict(Address='127.0.0.1:5432', CADigest=digest(s.execute('cat', tls['CAFile']).stdout),
              CredentialDigest=digest(s.execute('openssl', 'x509', '-in', tls['CertificateFile'], '-outform', 'DER').stdout),
              TLS=tls)

    def cli(req, refused=False):
        config = dict(Version='aprime-secureworkload-planner/v1', Database=db, DatabaseName='postgres',
                      DatabaseUser='fixture_draft', Request=req)
        result = s.execute('sh', '-ec', 'umask 077; cat > "$1"; exec env -i /tmp/intake plan "$1"',
                           'plan', '/tmp/profile-'+new_id(), data=encode(config), check=False, timeout=20)
        if refused:
            require(result.returncode == 1 and not result.stdout and result.stderr.strip() == b'SecureWorkload plan unavailable',
                    'unexpected planner refusal')
            return
        require(result.returncode == 0 and not result.stderr, f'planner failed {result.stderr!r}')
        return json.loads(result.stdout)

    iid, uid = new_id(), new_id()

    def issue(rev):
        spec = dict(clientRequestID='plan-'+str(rev), revision=str(rev))
        rel = s.release(spec, iid, 'workload/plan', rev)
        receipt = s.process('authorize', 'fixture_authorizer', rel)
        req = dict(StoreID=s.policy['store']['uuid'], ScopeID=fixture['SCOPE'], IntentID=iid, Revision=rev,
                   AuthorizationID=rel['Context']['Intent']['authorization'], PlanID=new_id(),
                   ReleaseEnvelopeDigest=receipt['EnvelopeDigest'])
        origin = dict(clusterIdentity=s.cluster_identity, namespace='test-ns', name='release', uid=uid,
                      generation=rev, clientRequestID=spec['clientRequestID'], specDigest=digest(encode(spec)))
        return req, rel, origin

    def counts():
        return s.sql("""SELECT (SELECT count(*) FROM pipeline_admission.plans),
            (SELECT count(*) FROM pipeline_core.operations),
            (SELECT count(*) FROM pipeline_admission.events WHERE kind='prepared'),
            (SELECT count(*) FROM pipeline_admission.items), (SELECT count(*) FROM pipeline_admission.effects)""")

    req, rel, origin = issue(1)
    query = """SELECT pipeline_api.prepare_secureworkload_plan(:'StoreID',:'ScopeID',:'IntentID',:Revision,
        :'AuthorizationID',:'ReleaseEnvelopeDigest',:'PlanID')"""
    args = [(k, str(v)) for k, v in req.items()]
    require(json.loads(s.sql(query, 'fixture_draft', variables=args)) == {'Pending': True} and counts() == '0|0|0|0|0',
            'admission wait created state')
    s.sql(query, 'fixture_intake', ('42501', 'permission denied for function prepare_secureworkload_plan'), args)
    s.sql("SELECT pipeline_api.prepare_admitted_plan(:'IntentID',1,:'PlanID')", 'fixture_draft',
          ('42501', 'permission denied for function prepare_admitted_plan'), args)
    record('pending_and_role_isolation', rows=counts())
    s.process('admit-workload', 'fixture_intake', rel, origin)
    for key in ('StoreID', 'ScopeID', 'AuthorizationID', 'ReleaseEnvelopeDigest'):
        cli({**req, key: digest(b'wrong') if key == 'ReleaseEnvelopeDigest' else new_id()}, refused=True)
    require(counts() == '0|0|0|0|0', 'wrong release created state')
    record('mismatched_registration', rows=counts())

    def check_changed_policy():
        # Simulate an operator changing the mirror on this private stand.
        change = "UPDATE pipeline_admission.release_domains SET spec_version=:'version' WHERE scope_id=:'scope'"
        s.sql(change, variables=[('version', 'fixture/changed'), ('scope', req['ScopeID'])])
        try:
            cli(req, refused=True)
            s.sql(query, 'fixture_draft', ('23514', 'release context policy pin mismatch'), args)
        finally:
            s.sql(change, variables=[('version', s.policy['canonicalizationVersion']), ('scope', req['ScopeID'])])

    check_changed_policy()
    require(counts() == '0|0|0|0|0', 'stale policy created a plan')
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(cli, [req, req]))
    op = json.loads(s.sql("SELECT pipeline_api.read_secureworkload_operation(:'IntentID',1)", 'fixture_intake',
                          variables=args))
    want = dict(Pending=False, Request=req, OperationID=op['OperationID'], UID=uid, Generation=1)
    require(op['PlanID'] == req['PlanID'] and results == [want, want] and cli(req) == want,
            'concurrent planners or restart changed operation')
    check_changed_policy()
    cli({**req, 'PlanID': new_id()}, refused=True)
    require(counts() == '1|1|1|0|0', 'duplicate plan, inventory or effect')
    record('concurrent_restart_and_policy_change', rows=counts(), operation=op['OperationID'])
    newer, rel, origin = issue(2)

    def calls():
        return int(s.sql("""SELECT coalesce(sum(calls),0) FROM pg_stat_user_functions
            WHERE schemaname='pipeline_api' AND funcname='prepare_secureworkload_plan'"""))

    before = calls()
    with ThreadPoolExecutor(max_workers=1) as pool:
        waiting = pool.submit(cli, newer)
        deadline = time.monotonic() + 8
        while calls() == before and time.monotonic() < deadline:
            time.sleep(0.1)
        require(calls() > before and not waiting.done() and counts() == '1|1|1|0|0', 'planner did not wait for admission')
        s.process('admit-workload', 'fixture_intake', rel, origin, head=1)
        result = waiting.result(timeout=10)
    cli(req, refused=True)
    cli({**newer, 'PlanID': req['PlanID']}, refused=True)
    require(result['Generation'] == 2 and result['OperationID'] != op['OperationID'] and counts() == '2|2|2|0|0',
            'stale replay altered next generation')
    record('waiting_superseded_and_new_generation', rows=counts())
    legacy, rel, _ = issue(3)
    s.process('admit', 'fixture_legacy', rel, head=2)
    cli(legacy, refused=True)
    require(counts() == '2|2|2|0|0', 'legacy intake gained CR plan')
    record('legacy_refused', rows=counts())


class PlanStand(fixture['Stand']):
    """Label only disposable, read-only input copies on SELinux hosts. Never relabel the checkout."""

    def start(self, stage):
        root = fixture['ROOT']
        mounts = []
        for name, source, pattern in (
                ('base', root/'handoff/witness-signature-check-2026-09-28', '*.sql'),
                ('gate', root/'sql/dispatchgate', '*.sql'),
                ('migrations', root/'sql/operationstore', '[0-9][0-9][0-9]_*.sql'),
                ('fixtures', fixture['FIXTURES'], 'workload-primary.sh')):
            folder = stage / name
            folder.mkdir(mode=0o755)
            folder.chmod(0o755)
            for item in source.glob(pattern):
                shutil.copyfile(item, folder/item.name)
                (folder/item.name).chmod(0o644)
            mounts.extend(['-v', f'{folder}:/{name}:ro,Z'])
        script = stage/'install-store.sh'
        shutil.copyfile(root/'conformance/gitopshealth/testdata/install-store.sh', script)
        script.chmod(0o644)
        fixture['run'](['docker', 'run', '--rm', '--init', '--pull=never', '-d', '--name', self.name,
                        '--label', 'aprime.fixture=workload-plan', '--network', 'none', '--read-only',
                        '--cap-drop=ALL', '--security-opt=no-new-privileges', '--user', 'postgres',
                        '--tmpfs', '/tmp:rw,exec,mode=1777', '--tmpfs', '/var/lib/postgresql',
                        *mounts, '-v', f'{script}:/install-store.sh:ro,Z', '--entrypoint', 'sleep', fixture['PG'], '900'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('fixture', 'intake'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='aprime-plan-') as stage:
        stand = PlanStand()
        stand.start(Path(stage))
        try:
            install(stand, 'fixture', args.fixture)
            install(stand, 'intake', args.intake)
            stand.install_database(client_installed=True)
            stand.enroll('fixture-endpoint', 'fixture-ca')
            exercise(stand)
        finally:
            fixture['run'](['docker', 'stop', '--time=2', stand.name])


if __name__ == '__main__':
    main()
