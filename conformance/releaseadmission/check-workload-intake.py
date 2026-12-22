#!/usr/bin/env python3
"""Exercise first CR admission and planning on a private PostgreSQL using three real envtest GETs."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).with_name('testdata')
GO = 'golang@sha256:5b84eb2e384a72edcde80ff00651b4236c44313cee5df7246c53d0d030aa8f5e'
PG = 'postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c'
CLUSTER = 'sha256:' + 'c' * 64
SCOPE = '00000000-0000-0000-0000-000000000401'
PAYLOAD_TYPE = 'application/vnd.in-toto+json'
STORE_REFUSAL = b'release admission store unavailable or request refused'


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def b64(raw):
    return base64.b64encode(raw).decode()


def stamp(t):
    return t.isoformat(timespec='seconds').replace('+00:00', 'Z')


def record(case, **data):
    print(json.dumps({'case': case, **data}), flush=True)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def mount(src, dst):
    return ['--mount', f'type=bind,src={src},dst={dst},readonly']


def run(cmd, data=None, check=True, timeout=45):
    proc = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout)
    if check and proc.returncode:
        raise RuntimeError(f'{cmd[0]} exited {proc.returncode}: {proc.stderr.decode(errors="replace")[-2200:]}')
    return proc


class Stand:
    """Owns the runtime container. The host transports public JSON and pipes the built executable between containers."""
    def __init__(self, cluster_identity=CLUSTER):
        self.name = 'aprime-intake-' + uuid.uuid4().hex
        self.cluster_identity = cluster_identity

    def execute(self, *args, data=None, check=True, timeout=45):
        return run(['docker', 'exec', '-i', self.name, *args], data, check, timeout)

    def sql(self, query, user='postgres', error=None, variables=(), *, client_cert=False):
        database = 'postgres'
        if client_cert:
            database = ('dbname=postgres host=db.fixture.test hostaddr=127.0.0.1 sslmode=verify-full '
                        'sslrootcert=/tmp/identity/ca.pem '
                        f'sslcert=/tmp/identity/{user}.pem sslkey=/tmp/identity/{user}.key')
        argv = ['psql', '-XqAt', '-h', '/tmp', '-U', user, '-d', database, '-v', 'ON_ERROR_STOP=1', '-v', 'VERBOSITY=verbose']
        for k, v in variables:
            argv.extend(['-v', k + '=' + v])
        p = self.execute(*argv, data=query.encode(), check=error is None)
        if error:
            state, reason = error
            require(p.returncode == 3 and not p.stdout and ('ERROR:  ' + state + ': ' + reason).encode() in p.stderr,
                    f'unexpected SQL result for {user}: {p.returncode} {p.stderr.decode()[:800]}')
            return {'sqlstate': state, 'diagnostic': reason}
        return p.stdout.decode().strip()

    def install_binary(self, package='./conformance/releaseadmission/fixture', name='fixture'):
        cache = ROOT / 'tmp/aprime-go-modcache/cache/download'
        argv = ['docker', 'run', '--rm', '--init', '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges',
                '--user', f'{os.getuid()}:{os.getgid()}', '--label', 'aprime.fixture=workload-intake',
                *mount(ROOT, '/source'), '--tmpfs', '/source/tmp', '--tmpfs', '/tmp:rw,exec,mode=1777', '-w', '/source',
                '-e', 'GOENV=off', '-e', 'GOTOOLCHAIN=local', '-e', 'GOWORK=off', '-e', 'GOCACHE=/tmp/build',
                '-e', 'GOPATH=/tmp/go', '-e', 'GOTELEMETRY=off', '-e', 'CGO_ENABLED=0']
        if cache.is_dir():
            argv.extend([*mount(cache, '/modules'), '-e', 'GOPROXY=file:///modules|https://proxy.golang.org'])
        argv.extend([GO, 'sh', '-ec', 'go build -buildvcs=false -mod=readonly -o /tmp/fixture "$1" && cat /tmp/fixture', 'build', package])
        with subprocess.Popen(argv, stdout=subprocess.PIPE) as build:
            try:
                subprocess.run(['docker', 'exec', '-i', self.name, 'sh', '-ec', 'cat > "$1" && chmod 700 "$1"', 'install', '/tmp/' + name],
                               stdin=build.stdout, check=True, timeout=240)
            finally:
                build.stdout.close()
            require(build.wait(timeout=10) == 0, 'Go fixture build failed')

    def start(self):
        run(['docker', 'run', '--rm', '--init', '-d', '--name', self.name, '--label', 'aprime.fixture=workload-intake',
             '--network', 'none', '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges', '--user', 'postgres',
             '--tmpfs', '/tmp:rw,exec,mode=1777', '--tmpfs', '/var/lib/postgresql',
             *mount(ROOT / 'handoff/witness-signature-check-2026-09-28', '/base'), *mount(ROOT / 'sql/dispatchgate', '/gate'),
             *mount(ROOT / 'sql/operationstore', '/migrations'), *mount(ROOT / 'conformance/gitopshealth/testdata/install-store.sh', '/install-store.sh'),
             *mount(FIXTURES, '/fixtures'), '--entrypoint', 'sleep', PG, '900'], timeout=180)

    def prepare(self):
        self.install_database()
        self.enroll('fixture-endpoint', 'fixture-ca')

    def install_database(self, *, client_installed=False):
        """Install the fixed schemas and fixture client before enrolling the local target."""
        setup = self.execute('sh', '/fixtures/workload-primary.sh', timeout=90)
        print(setup.stderr.decode(), file=sys.stderr, end='')
        if not client_installed:
            self.install_binary()
        public_der = self.execute('openssl', 'pkey', '-in', '/tmp/identity/issuer.key', '-pubout', '-outform', 'DER').stdout
        require(len(public_der) == 44 and public_der[:12] == bytes.fromhex('302a300506032b6570032100'), 'invalid Ed25519 public key')
        self.public = public_der[12:]
        self.server_pin = digest(self.execute('openssl', 'pkey', '-in', '/tmp/identity/database.key', '-pubout', '-outform', 'DER').stdout)

    def enroll(self, endpoint_digest, server_spki, *, spec_profile='fixture/secureworkload-spec/v1'):
        """Provision this new store once with the chosen cluster pins and independent release key."""
        self.now = datetime.now(timezone.utc).replace(microsecond=0)
        before, after = stamp(self.now - timedelta(hours=1)), stamp(self.now + timedelta(hours=1))
        self.policy = dict(store=dict(uuid='00000000-0000-0000-0000-000000000202', schemaVersion=1, canonicalizationVersion='canon-v1'),
                           scopeID=SCOPE, clusterIdentity=self.cluster_identity, namespace='test-ns', predicateType='https://example.invalid/release-authorization/v1',
                           canonicalizationVersion=spec_profile, allowedConfigRepositories=['https://git.example.test/config'],
                           bundleVersion=1, bundleDigest='sha256:' + 'b' * 64,
                           authority=dict(controlDomainID='domain-a', keyID='release-key', principal='release-bot', purpose='release_authority',
                                          status='active', trustEpoch=1, notBefore=before, notAfter=after, publicKeyDigest=digest(self.public)))
        self.sql((FIXTURES / 'workload-seed.sql').read_text(), variables=[('public_digest', digest(self.public)), ('not_before', before),
                                                                         ('not_after', after), ('cluster', self.cluster_identity),
                                                                         ('endpoint', endpoint_digest), ('server_spki', server_spki),
                                                                         ('spec_profile', spec_profile)])
        record('primary', version=self.sql('SHOW server_version'), network='none', release_key_digest=digest(self.public))

    def release(self, spec, iid, stream, revision, deployment='application', policy=None, *, template=None, resource_name='release'):
        # The independently expected spec is supplied by the test release issuer.
        # The observer derives its digest separately from persisted API GET bytes.
        policy = self.policy if policy is None else policy
        artifact = 'sha256:' + 'a' * 64
        templ = template if template is not None else encode({'spec': {'template': {'spec': {
            'containers': [{'name': 'app', 'image': 'example/app@' + artifact}]}}}})
        expected = dict(controlDomainID='domain-a', canonicalizationVersion=self.policy['canonicalizationVersion'], predicateType=self.policy['predicateType'],
                        artifactDigest=artifact, specDigest=digest(templ if template is not None else encode(spec)), clusterIdentity=policy['clusterIdentity'], namespace=policy['namespace'], resourceName=resource_name,
                        deploymentName=deployment, container='app', clientRequestID=spec['clientRequestID'], sourceRevision='a' * 40,
                        authorizationLocator='locator-' + str(uuid.uuid4()), transportProfile='direct_mtls',
                        allowedConfigRepositories=self.policy['allowedConfigRepositories'], trustEpoch=1)
        intent = dict(intent_id=iid, revision=revision, stream=stream, request_key=expected['clientRequestID'], principal='release-bot', transport='direct_mtls',
                      name=deployment, container='app', payload_digest=expected['specDigest'], artifact_digest=artifact, authorization=str(uuid.uuid4()), policy='guard-policy-v1')
        predicate = {k: expected[k] for k in ('controlDomainID', 'canonicalizationVersion', 'specDigest', 'clusterIdentity', 'namespace', 'resourceName',
                                              'deploymentName', 'container', 'clientRequestID', 'sourceRevision', 'authorizationLocator', 'transportProfile')}
        predicate.update(principal='release-bot', releaseAuthorityKeyID='release-key', intentRevision='b' * 40,
                         configRepository=expected['allowedConfigRepositories'][0], notAfter=stamp(self.now + timedelta(minutes=20)), action='deploy')
        material = self.sign_statement({'_type': 'https://in-toto.io/Statement/v1', 'subject': [{'digest': {'sha256': artifact[7:]}}],
                                        'predicateType': expected['predicateType'], 'predicate': predicate}, 'issuer')
        return dict(Context={'Expected': expected, 'Intent': intent}, Template=b64(templ), Policy=policy, PublicKey=b64(self.public),
                    Material=material)

    def sign_statement(self, statement, key):
        """Sign one locally issued DSSE statement using the selected key in the private stand."""
        payload = encode(statement)
        pae = b' '.join([b'DSSEv1', str(len(PAYLOAD_TYPE)).encode(), PAYLOAD_TYPE.encode(), str(len(payload)).encode(), payload])
        keyid = {'issuer': 'release-key', 'artifact': 'artifact-key'}[key]
        sig = self.execute('sh', '-ec', 'cat > /tmp/message && openssl pkeyutl -sign -rawin -inkey "$1" -in /tmp/message',
                           'sign', '/tmp/identity/' + key + '.key', data=pae).stdout
        envelope = encode(dict(payloadType=PAYLOAD_TYPE, payload=b64(payload), signatures=[dict(keyid=keyid, sig=b64(sig))]))
        return dict(Envelope=b64(envelope), Payload=b64(payload), PayloadDigest=digest(payload))

    def process(self, stage, login, release, origin=None, head=0, error=None):
        tls = dict(CAFile='/tmp/identity/ca.pem', CertificateFile=f'/tmp/identity/{login}.pem', KeyFile=f'/tmp/identity/{login}.key',
                   ServerName='db.fixture.test', LeafSPKIDigest=self.server_pin)
        purpose = {'authorize': 'authorizer', 'admit': 'intake', 'admit-workload': 'intake', 'guard': 'guard',
                   'recheck-use': 'executor'}[stage]
        db = dict(Address='127.0.0.1', Port=5432, Name='postgres', User=login, Purpose=purpose, TLS=tls)
        config = {**release, 'Stage': stage, 'Head': head, 'Database': db, 'Origin': origin}
        path = '/tmp/request-' + uuid.uuid4().hex
        p = self.execute('sh', '-ec', 'umask 077; cat > "$1" && exec env -i /tmp/fixture "$1"', 'fixture', path,
                         data=encode(config), check=False)
        if error is not None:
            require(p.returncode == 1 and not p.stdout and p.stderr.strip() == error, f'{stage}: {p.returncode} {p.stderr!r}')
            return {'exit': p.returncode, 'stdout_bytes': len(p.stdout), 'diagnostic': error.decode()}
        require(p.returncode == 0 and not p.stderr, f'{stage} {login}: {p.returncode} {p.stderr!r}')
        return json.loads(p.stdout)

    def refused_gateway(self, release, origin, head, reason, login='fixture_intake', state='23514'):
        """Confirm the database reason with the same enrolled LOGIN after a Go refusal."""
        return self.sql("SELECT pipeline_api.admit_secureworkload(:'auth',:head,:'pin'::jsonb,:'origin'::jsonb)",
                        login, (state, reason), [('auth', release['Context']['Intent']['authorization']), ('head', str(head)),
                                                 ('pin', encode(release['Policy']).decode()), ('origin', encode(origin).decode())])


def observation(directory, phase, cluster_identity=CLUSTER, *, resource_name='release'):
    cr = json.loads((directory / (phase + '.json')).read_bytes())
    meta, spec = cr['metadata'], cr['spec']
    require(cr['apiVersion'] == 'aprime.example.test/v1alpha1' and cr['kind'] == 'SecureWorkload' and not meta.get('deletionTimestamp'), 'unexpected CR')
    require(meta['namespace'] == 'test-ns' and meta['name'] == resource_name and str(uuid.UUID(meta['uid'])) == meta['uid'], 'unexpected object identity')
    return dict(clusterIdentity=cluster_identity, namespace=meta['namespace'], name=meta['name'], uid=meta['uid'], generation=meta['generation'],
                clientRequestID=spec['clientRequestID'], specDigest=digest(encode(spec)))


def legacy_commit_race(stand, release, origin):
    """Hold a legitimate legacy acceptance open until PostgreSQL observes the CR intake waiting on it."""
    intent = release['Context']['Intent']
    command = ['docker', 'exec', '-i', stand.name, 'psql', '-XqAt', '-h', '/tmp', '-U', 'fixture_legacy', '-d', 'postgres',
               '-v', 'ON_ERROR_STOP=1', '-v', 'auth=' + intent['authorization'], '-v', 'pin=' + encode(release['Policy']).decode()]
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as holder:
        try:
            holder.stdin.write(b"BEGIN;\nSELECT pipeline_api.admit_released_intent(:'auth',0,:'pin'::jsonb);\n")
            holder.stdin.flush()
            ready, _, _ = select.select([holder.stdout], [], [], 10)
            require(ready and holder.stdout.readline().strip().decode() == intent['intent_id'], 'legacy transaction did not accept the intent')
            waiting = pool.submit(stand.process, 'admit-workload', 'fixture_intake', release, origin, 0, STORE_REFUSAL)
            deadline = time.monotonic() + 8
            while True:
                blocked = stand.sql("""SELECT EXISTS (SELECT FROM pg_stat_activity w JOIN pg_stat_activity h
                    ON h.pid=ANY(pg_blocking_pids(w.pid)) WHERE w.usename='fixture_intake'
                    AND w.wait_event_type='Lock' AND h.usename='fixture_legacy')""")
                if blocked == 't':
                    break
                require(not waiting.done() and time.monotonic() < deadline, 'database did not observe the expected waiter')
                time.sleep(.03)
            holder.stdin.write(b'COMMIT;\n')
            holder.stdin.close()
            require(holder.wait(timeout=10) == 0, 'legacy commit was not confirmed')
            return waiting.result(timeout=10)
        finally:
            if not holder.stdin.closed:
                holder.stdin.close()  # EOF rolls back an incomplete transaction and releases the waiter.


def exercise(s, observations):
    first, next_gen, recreated = [observation(observations, p) for p in ('first', 'next', 'recreated')]
    require(first['uid'] == next_gen['uid'] != recreated['uid'] and {**first, 'uid': recreated['uid']} == recreated and
            [x['generation'] for x in (first, next_gen, recreated)] == [1, 2, 1], 'incomplete update/recreation observations')
    iid, stream = str(uuid.uuid4()), 'workload/release'
    rel = s.release({'revision': 'one', 'clientRequestID': 'request-one'}, iid, stream, 1)
    authorized = s.process('authorize', 'fixture_authorizer', rel)
    release_digest = digest(base64.b64decode(rel['Material']['Envelope'], validate=True))
    require(authorized['EnvelopeDigest'] == release_digest, 'wrong release envelope')
    def admit(origin, **kw):
        return s.process('admit-workload', 'fixture_intake', rel, origin, **kw)
    def rows():
        return json.loads(s.sql("SELECT json_build_object('bindings',(SELECT count(*) FROM pipeline_admission.secureworkload_intakes),'intents',(SELECT count(*) FROM pipeline_admission.intents),'plans',(SELECT count(*) FROM pipeline_admission.plans),'operations',(SELECT count(*) FROM pipeline_core.operations),'accepted',(SELECT count(*) FROM pipeline_admission.events WHERE kind='accepted'))"))
    def lookup(rev):
        return f"SELECT pipeline_api.read_secureworkload_operation('{iid}',{rev})"
    before = rows()
    wrong = admit({**first, 'namespace': 'other-ns'}, error=b'release admission: frozen context mismatch')
    require(rows() == before, 'mismatched observation created state')
    record('different_observation', before=before, after=rows(), **wrong)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(admit, [first, first]))
    require(all(x['ID'] == iid and x['EnvelopeDigest'] == release_digest for x in results), 'concurrent admission changed identity')
    accepted = rows()
    require(accepted == dict(bindings=1,intents=1,plans=0,operations=0,accepted=1), 'concurrent submissions did not converge')
    no_plan = s.sql(lookup(1), 'fixture_intake', ('23514','no planned SecureWorkload in scope'))
    record('first_and_duplicate', before=before, after=accepted, exits=[0,0], uid=first['uid'], generation=1, before_plan=no_plan)
    def plan(rev, origin, proof):
        pid = str(uuid.uuid4())
        operation = s.sql(f"SELECT pipeline_api.prepare_admitted_plan('{iid}',{rev},'{pid}')", 'fixture_planner')
        result = json.loads(s.sql(lookup(rev), 'fixture_intake'))
        require(result == dict(Target=dict(ClusterIdentity=CLUSTER, Namespace='test-ns', Name='release', UID=origin['uid'], Generation=origin['generation']),
                               IntentID=iid, Revision=rev, PlanID=pid, OperationID=operation, ClientRequestID=origin['clientRequestID'], SpecDigest=origin['specDigest'],
                               ReleaseEnvelopeDigest=proof, Principal='release-bot'), 'wrong stored association')
        record('planned_generation', row=result)
        return result
    original = plan(1,first,release_digest)
    enrolled_login = s.sql("""SELECT accepted_by FROM pipeline_admission.secureworkload_intakes
        WHERE intent_id=:'iid' AND revision=1 AND accepted_role_oid=accepted_by::regrole::oid""", variables=[('iid',iid)])
    require(enrolled_login == 'fixture_intake', 'wrong durable intake identity')
    record('intake_identity', db_login=enrolled_login, release_principal=original['Principal'])
    after_plan = rows()
    for case, origin in [('recreated_same_spec',recreated), ('changed_generation_same_release',{**first,'generation':2})]:
        refused = admit(origin, error=STORE_REFUSAL)
        gateway = s.refused_gateway(rel, origin, 0, 'SecureWorkload first admission differs or is no longer current')
        require(rows() == after_plan and json.loads(s.sql(lookup(1),'fixture_intake')) == original, 'refusal changed accepted work')
        record(case, uid=origin['uid'], generation=origin['generation'], before=after_plan, after=rows(), gateway=gateway, **refused)
    foreign = s.sql(lookup(1), 'fixture_foreign', ('23514','no planned SecureWorkload in scope'))
    status = s.sql(lookup(1), 'fixture_status', ('42501','permission denied for function read_secureworkload_operation'))
    bare = s.sql("SELECT pipeline_api.admit_released_intent(NULL,0,NULL)",'fixture_intake',('42501','permission denied for function admit_released_intent'))
    record('scoped_roles', foreign=foreign, status=status, bare_admission=bare)
    newer = s.release({'revision':'two','clientRequestID':'request-two'}, iid, stream, 2)
    registered = s.process('authorize','fixture_authorizer',newer)
    s.process('admit-workload','fixture_intake',newer,next_gen,head=1)
    current = plan(2,next_gen,registered['EnvelopeDigest'])
    require(original['OperationID'] != current['OperationID'] and json.loads(s.sql(lookup(1),'fixture_intake')) == original,
            'new generation lost the historical operation or reused it')
    stale = admit(first, error=STORE_REFUSAL)
    require(rows() == dict(bindings=2,intents=2,plans=2,operations=2,accepted=2), 'stale replay changed history')
    record('stale_replay', old_operation=original['OperationID'], new_operation=current['OperationID'], after=rows(),
           gateway=s.refused_gateway(rel,first,0,'SecureWorkload stream changed or generation regressed'), **stale)

    # These two synthetic submissions isolate the storage uniqueness rules.
    # The ordinary 014 acceptance would otherwise advance its stream head.
    collision = s.release({'revision':'three','clientRequestID':'request-three'},iid,stream,3)
    s.process('authorize','fixture_authorizer',collision)
    wanted = collision['Context']['Expected']
    duplicate_gen = {**next_gen,'clientRequestID':wanted['clientRequestID'],'specDigest':wanted['specDigest']}
    before_conflict = rows()
    refused = s.process('admit-workload','fixture_intake',collision,duplicate_gen,head=2,error=STORE_REFUSAL)
    gateway = s.refused_gateway(collision,duplicate_gen,2,'duplicate key value violates unique constraint "secureworkload_generation_once"',state='23505')
    def current_state():
        return s.sql("SELECT state FROM pipeline_core.operations WHERE operation_id=:'op'", variables=[('op',current['OperationID'])])
    require(rows()==before_conflict and current_state()=='active' and
            s.sql("SELECT revision FROM pipeline_admission.heads WHERE scope_id=:'scope' AND stream=:'stream'",variables=[('scope',SCOPE),('stream',stream)])=='2',
            'generation conflict advanced or superseded committed work')
    record('generation_conflict_rollback', before=before_conflict, after=rows(), current_operation_state=current_state(), gateway=gateway, **refused)

    other = s.release({'revision':'one','clientRequestID':'request-one'},str(uuid.uuid4()),'other/fixture',1,
                      policy={**s.policy,'namespace':'other-ns','scopeID':'00000000-0000-0000-0000-000000000402'})
    s.process('authorize','fixture_authorizer_b',other)
    other_origin = {**first,'namespace':'other-ns','uid':str(uuid.uuid4())}
    refused = s.process('admit-workload','fixture_foreign',other,other_origin,error=STORE_REFUSAL)
    gateway = s.refused_gateway(other,other_origin,0,'duplicate key value violates unique constraint "secureworkload_request_once"',
                                login='fixture_foreign',state='23505')
    require(rows()==before_conflict and s.sql("SELECT count(*) FROM pipeline_admission.heads WHERE stream='other/fixture'")=='0',
            'duplicate domain request left an intent or stream')
    record('domain_request_conflict_rollback', before=before_conflict, after=rows(), gateway=gateway, **refused)
    legacy = s.release({'revision':'legacy','clientRequestID':'request-legacy'},str(uuid.uuid4()),'legacy/fixture',1,'legacy-application')
    s.process('authorize','fixture_authorizer',legacy)
    e = legacy['Context']['Expected']
    moved = {**next_gen,'generation':3,'clientRequestID':e['clientRequestID'],'specDigest':e['specDigest']}
    refused = s.process('admit-workload','fixture_intake',legacy,moved,error=STORE_REFUSAL)
    require(rows() == before_conflict, 'alternate stream acquired the existing physical UID')
    record('same_uid_other_stream', after=rows(),
           gateway=s.refused_gateway(legacy,moved,0,'SecureWorkload stream changed or generation regressed'), **refused)
    s.process('admit','fixture_legacy',legacy)
    before_late = rows()
    late_origin = {**recreated,'clientRequestID':e['clientRequestID'],'specDigest':e['specDigest']}
    late = s.process('admit-workload','fixture_intake',legacy,late_origin,error=STORE_REFUSAL)
    require(rows()==before_late and before_late['bindings']==2 and before_late['intents']==3, 'legacy work retroactively acquired a CR')
    record('legacy_cannot_be_enrolled_later', before=before_late, after=rows(),
           gateway=s.refused_gateway(legacy,late_origin,0,'SecureWorkload first admission differs or is no longer current'), **late)

    race = s.release({'revision':'race','clientRequestID':'request-race'},str(uuid.uuid4()),'legacy/race',1,'race-application')
    s.process('authorize','fixture_authorizer',race)
    expected = race['Context']['Expected']
    racing_origin = {**recreated,'clientRequestID':expected['clientRequestID'],'specDigest':expected['specDigest']}
    before_race = rows()
    refused = legacy_commit_race(s,race,racing_origin)
    require(rows() == {**before_race,'intents':before_race['intents']+1,'accepted':before_race['accepted']+1},
            'the waiting intake attached a CR to the legacy commit')
    record('legacy_wins_concurrent_first_admission', before=before_race, after=rows(),
           observed_blocker='fixture_legacy', observed_waiter='fixture_intake', **refused)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observations', type=Path, required=True, help='directory produced by TestIntakeObservationsEnvtest')
    args = parser.parse_args()
    s = Stand()
    s.start()
    try:
        s.prepare()
        exercise(s,args.observations)
    finally:
        run(['docker','stop','--time=2',s.name])


if __name__ == '__main__':
    main()
