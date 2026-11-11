#!/usr/bin/env python3
"""Enroll and verify a persistent local delivery contour on the default Docker daemon."""

import argparse
import base64
from contextlib import contextmanager
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / 'tmp/delivery-work'
PROFILE = Path(__file__).resolve().parent / 'compose.yaml'
PROJECT = 'aprime-delivery-work'
PURPOSE = 'observation_witness'
TAG = 'd4aa3ed5'
SOURCE, FLOOR, FEED = (f'{PROJECT}-{part}' for part in ('operationstore', 'floor', 'feed'))
LABEL = f'aprime.delivery.work={PROJECT}'
PUBLISHER, READER, QUEUE, WRITER, OPERATOR = (
    'pod_publish_witness', 'pod_relay_reader', 'pod_relay_enqueuer', 'pod_consumer_floor', 'pod_witness_security',
)
COMPOSE = ['docker', 'compose', '--project-name', PROJECT, '--env-file', str(STATE / 'delivery.env'),
           '--file', str(PROFILE)]
COMPOSE_ENV = {k: v for k, v in os.environ.items() if not k.startswith(('APRIME_', 'COMPOSE_'))}


def docker(*args, data=None, timeout=45):
    argv = ['docker', *args]
    result = subprocess.run(argv, input=data, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'{argv} returned {result.returncode}: {result.stderr[-3000:]}')
    return result.stdout


def compose(*args):
    result = subprocess.run([*COMPOSE, *args], capture_output=True, text=True, timeout=45, env=COMPOSE_ENV)
    if result.returncode:
        raise RuntimeError(result.stderr[-3000:])
    return result.stdout


def sql(container, database, statement, role='postgres'):
    return docker('exec', '-i', '-u', 'postgres', container, 'psql', '-X', '-qAt',
                  '-v', 'ON_ERROR_STOP=1', '-U', role, '-d', database, data=statement).strip()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    path.chmod(0o600)


def read(path):
    return json.loads(path.read_bytes())


def copy_files(source, dest, names):
    dest.mkdir(mode=0o700)
    for name in names:
        shutil.copyfile(source / name, dest / name)
        (dest / name).chmod(0o600)


def bind(source, target, writable=False):
    return ['--mount', f'type=bind,src={source},dst={target}' + ('' if writable else ',readonly')]


def owned(container):
    inspect = json.loads(docker('inspect', container))[0]
    assert inspect['Config']['Labels'].get('aprime.delivery.work') == PROJECT
    return inspect


def await_value(callback, label, seconds=20):
    until = time.monotonic() + seconds
    while True:
        result = callback()
        if result:
            return result
        if time.monotonic() >= until:
            raise RuntimeError(f'timeout waiting for {label}')
        time.sleep(0.2)


@contextmanager
def maintenance(*, allow_pending=False):
    """Serialize local verification and certificate maintenance on this contour."""
    fd = os.open(STATE / '.maintenance.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError('local contour maintenance is already running') from error
        if not allow_pending and (STATE / 'tls-rotation-pending.json').exists():
            raise RuntimeError('finish pending TLS rotation recovery before other maintenance')
        yield


def fixture(args, workspace):
    """Use the existing real producer once, retaining only databases and scoped files."""
    spec = importlib.util.spec_from_file_location('local_dispatch_enrollment',
                                                  ROOT / 'conformance/deliverydispatch/check.py')
    dispatch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dispatch)
    out = workspace / 'bootstrap'
    out.mkdir(mode=0o700)
    lab = dispatch.Lab(out, workspace, args)
    p, floor = lab.p, lab.p.floor
    p.stand.name, p.network = SOURCE, PROJECT + '-source-net'
    floor.name, floor.network = FLOOR, PROJECT + '-floor-net'

    def storage(call, name, folder, address=None):
        # PostgreSQL changes UID inside the image before opening PGDATA.
        # The outer workspace directory protects these separate bind roots.
        folder.mkdir(mode=0o755)

        def invoke(command, *pos, **kw):
            if command[:2] == ['docker', 'run'] and '--name' in command and command[command.index('--name') + 1] == name:
                cmd = command.copy()
                cmd[cmd.index('--label') + 1] = LABEL
                options = bind(folder, '/var/lib/postgresql', writable=True)
                if address:
                    options += ['--ip', address]
                command = cmd[:2] + options + cmd[2:]
            if command[:2] == ['docker', 'cp'] and command[-1].startswith(name + ':/var/lib/postgresql/'):
                source = Path(command[2])
                dest = command[-1].split(':', 1)[1]
                assert source.is_relative_to(p.private) and dest.endswith('/pg_hba.conf') and not pos
                return call(['docker', 'exec', '-i', name, 'dd', 'of=' + dest, 'status=none'], source.read_text(), **kw)
            return call(command, *pos, **kw)

        return invoke

    # Use the original fixture transports with separate bind-backed PostgreSQL
    # data directories. The disposable variant would use tmpfs for both.
    p.stand.run = storage(type(p.stand).run.__get__(p.stand), SOURCE, STATE / 'source-data', '172.30.225.10')
    floor.command = storage(type(floor).command.__get__(floor), FLOOR, STATE / 'floor-data')

    openssl = p.openssl

    def local_certificates(argv):
        argv = list(argv)
        if '-days' in argv and argv[argv.index('-days') + 1] == '1':
            argv[argv.index('-days') + 1] = '7'
        return openssl(argv)

    p.openssl = local_certificates
    enroll = lab.b.c.enroll
    horizon = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) + dt.timedelta(days=7)
    valid_until = horizon.isoformat().replace('+00:00', 'Z')

    def local_enrollment():
        enroll()
        # The local operator pins the freshly created Witness root for this
        # contour. Signed delegation and snapshot bytes keep their own windows.
        lab.b.c.config['Trust']['Witness']['State']['RootNotAfter'] = valid_until

    lab.b.c.enroll = local_enrollment
    retained = False
    try:
        lab.setup()
        group = 'Witness'
        publisher = lab.b.publishers[group]
        policy = lab.policy(attempts=12, delay=500, window=8000, attempt=2000)
        relay = lab.relay_configuration(group, policy)
        follow = lab.job_configuration(group, group, policy=policy)
        # Adoption uses public inputs and the floor writer. The local schedule
        # carries no active policy head credential or path.
        follow['Fetch']['Consumer'].pop('HeadAuthority', None)
        save(STATE / 'relay.json', relay)
        save(STATE / 'follow.json', follow)
        for source, dest, names in (
            (lab.source_credentials, 'source-tls', ('ca.pem', 'db.pem', 'db.key')),
            (lab.queue_credentials, 'queue-tls', ('ca.pem', 'db.pem', 'db.key')),
            (lab.b.c.credentials[WRITER], 'floor-tls', ('ca.pem', 'db.pem', 'db.key')),
            (lab.b.feed_client, 'feed-client', ('ca.pem', 'reader.pem', 'reader.key')),
            (lab.b.public, 'public', ('authority.json', 'outcome-root.pem', 'outcome-state.json', 'platform-root.pem',
                                     'witness-root.pem', 'witness-state.json', 'witness-trust.json')),
            (lab.b.targets[group][0], 'checkpoint', ('head.json', 'lock')),
            (publisher['folder'], 'publisher', ('baseline.json', 'delegation.json', 'root.pem', 'root.key', 'ca.pem', 'db.pem', 'db.key')),
            (publisher['output'], 'publication', ('head.json', 'lock')),
            (lab.b.feeds[group]['folder'], 'feed', ('ca.pem', 'server.pem', 'server.key', 'config.json')),
            (p.binary, 'bin', ('aprime-trust-state-serve', 'aprime-pod-trust-state-job')),
        ):
            copy_files(source, STATE / dest, names)
        for executable in (STATE / 'bin').iterdir():
            executable.chmod(0o500)
        save(STATE / 'publisher/config.json', dict(Version='aprime-pod-trust-state-publish-until/v2',
                                                  Policy=policy, Publisher=publisher['config']))
        db = relay['Source']['Name']
        assert re.fullmatch(r'[a-z0-9_]+', db) and relay['Source']['User'] == READER
        meta = dict(project=PROJECT, sourceDatabase=db, purpose=PURPOSE,
                    witnessKey=str(uuid.UUID(lab.b.c.states[group][0]['keyID'])), scope=relay['Scope'],
                    processImage=p.run.image, postgres=p.versions['postgres'],
                    rootValidUntil=valid_until, feedPort=follow['Fetch']['Feed']['Port'],
                    sourceNetwork=p.network, floorNetwork=floor.network)
        # Bootstrap services can be removed once the consumer and publisher
        # inputs have been copied. Preserve only the two enrolled databases.
        p.stand.created = p.network_created = floor.created = floor.network_created = False
        retained = True
    finally:
        clean = lab.close()
        if not retained and (out / 'postgres.txt').is_file():
            shutil.copyfile(out / 'postgres.txt', STATE / 'bootstrap-postgres.log')
        assert clean, 'bootstrap cleanup failed'
    assert retained and read(out / 'kind-report.json')['cleaned']
    return meta


def persist_database(container, database, tls_files, users, operator=False):
    """Keep server TLS files with PGDATA and narrow the local contour's HBA."""
    data = sql(container, 'postgres', 'SHOW data_directory;')
    assert data.startswith('/var/lib/postgresql/')
    directory = data + '/delivery-tls'
    docker('exec', '-u', 'postgres', container, 'mkdir', '-m', '700', directory)
    for key, filename in zip(('ssl_ca_file', 'ssl_cert_file', 'ssl_key_file'), tls_files, strict=True):
        source = sql(container, 'postgres', 'SHOW ' + key + ';')
        assert source.startswith('/tmp/')
        docker('exec', '-u', 'postgres', container, 'install', '-m', '600', source, directory + '/' + filename)
        sql(container, 'postgres', f"ALTER SYSTEM SET {key}='delivery-tls/{filename}';")
    hba = 'local all postgres peer\n'
    if operator:
        hba += f'local {database} {OPERATOR} peer map=delivery_operator\n'
        ident = sql(container, 'postgres', 'SHOW ident_file;')
        docker('exec', '-i', '-u', 'postgres', container, 'tee', ident,
               data=f'delivery_operator postgres {OPERATOR}\n')
    hba += 'local all all reject\n'
    hba += ''.join(f'hostssl {database} {user} 0.0.0.0/0 cert\n' for user in users)
    hba += 'host all all 0.0.0.0/0 reject\nhost all all ::0/0 reject\n'
    docker('exec', '-i', '-u', 'postgres', container, 'tee', sql(container, 'postgres', 'SHOW hba_file;'), data=hba)
    assert sql(container, 'postgres', 'SELECT pg_reload_conf();') == 't'
    assert sql(container, 'postgres', 'SELECT count(*) FROM pg_hba_file_rules WHERE error IS NOT NULL;') == '0'
    docker('update', '--restart', 'unless-stopped', container)


def setup(args):
    assert not STATE.exists(), f'local contour already initialized at {STATE}'
    for name in (SOURCE, FLOOR, FEED):
        assert not docker('ps', '-aq', '--filter', f'name=^/{name}$').strip()
    assert not docker('ps', '-aq', '--filter', f'label=com.docker.compose.project={PROJECT}').strip()
    for role in ('relay', 'consumer'):
        docker('image', 'inspect', '--format', '{{.Id}}', f'aprime-v2-delivery-{role}:{TAG}')
    assert STATE.parent.resolve() == ROOT / 'tmp' and os.getuid() != 0
    STATE.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix='work-enrollment-', dir=STATE) as tmp:
        meta = fixture(args, Path(tmp))
    persist_database(SOURCE, meta['sourceDatabase'], ('ca.pem', 'server.pem', 'server.key'), (READER, PUBLISHER), operator=True)
    persist_database(FLOOR, 'floor', ('ca.pem', 'server.pem', 'server.key'), (QUEUE, WRITER))

    env = dict(APRIME_DELIVERY_TAG=TAG, APRIME_DELIVERY_PURPOSE=PURPOSE,
               APRIME_DELIVERY_UID=os.getuid(), APRIME_DELIVERY_GID=os.getgid(),
               APRIME_RELAY_INTERVAL='2s', APRIME_RUN_NEXT_INTERVAL='2s',
               APRIME_RELAY_CONFIG=STATE / 'relay.json', APRIME_RELAY_SOURCE_TLS=STATE / 'source-tls',
               APRIME_RELAY_FLOOR_TLS=STATE / 'queue-tls', APRIME_CONSUMER_CONFIG=STATE / 'follow.json',
               APRIME_CONSUMER_FLOOR_TLS=STATE / 'floor-tls', APRIME_CONSUMER_FEED_TLS=STATE / 'feed-client',
               APRIME_CONSUMER_PUBLIC=STATE / 'public', APRIME_CONSUMER_CHECKPOINT=STATE / 'checkpoint')
    env_file = STATE / 'delivery.env'
    env_file.write_text(''.join(f'{key}={json.dumps(str(value))}\n' for key, value in env.items()))
    env_file.chmod(0o600)
    save(STATE / 'operator.json', meta)
    docker('run', '-d', '--pull=never', '--name', FEED, '--label', LABEL, '--network', 'host',
           '--restart', 'unless-stopped', '--read-only', '--cap-drop=ALL', '--security-opt', 'no-new-privileges',
           '--log-driver', 'local', '--user', f'{os.getuid()}:{os.getgid()}',
           *bind(STATE / 'feed', '/feed'), *bind(STATE / 'publication', '/state'),
           *bind(STATE / 'bin/aprime-trust-state-serve', '/service'),
           meta['processImage'], '/service', '/feed/config.json')
    await_value(lambda: '"Stage":"listening"' in docker('logs', FEED), 'loopback mTLS feed')
    compose('up', '-d', '--no-build', '--pull', 'never')
    print(f'Local delivery environment started at {env_file}', flush=True)


def worker_id(service):
    cid = compose('ps', '-q', service).strip()
    assert re.fullmatch(r'[a-f0-9]{64}', cid), cid
    return cid


def queue_status(revision):
    return read_json(docker('exec', worker_id('consumer'), '/worker', 'status', '/config.json', PURPOSE, str(revision)))


def read_json(value):
    return json.loads(value)


def floor_head(scope):
    selector = ','.join(f"'{uuid.UUID(scope[k])}'" for k in ('ServiceID', 'IncarnationID', 'CheckpointID', 'EnrollmentID'))
    statement = f"""SELECT jsonb_build_object('Sequence',h.sequence,'Digest',h.digest,'Body',encode(h.body,'base64'))
FROM floor_core.heads p JOIN floor_core.history h USING(service_id,incarnation_id,checkpoint_id,enrollment_id,sequence)
WHERE (p.service_id,p.incarnation_id,p.checkpoint_id,p.enrollment_id)=({selector});"""
    return read_json(sql(FLOOR, 'floor', statement))


def publish_probe(meta, status):
    """Create one deny event for the locally generated Witness key and run its publisher."""
    source_db, key = meta['sourceDatabase'], uuid.UUID(meta['witnessKey'])
    assert status in ('suspected', 'revoked')
    assert sql(SOURCE, source_db, 'SELECT session_user;', OPERATOR) == OPERATOR
    before = floor_head(meta['scope'])
    sql(SOURCE, source_db, f"SELECT pipeline_security.revoke_witness_key('{key}','{status}','local delivery check','');", OPERATOR)
    sid = uuid.UUID(meta['scope']['SnapshotID'])
    revision = int(sql(SOURCE, source_db, f"SELECT revision FROM pipeline_admission.pod_trust_state_heads WHERE snapshot_id='{sid}';"))
    raw = docker('run', '--rm', '--pull=never', '--network', 'host', '--read-only', '--cap-drop=ALL',
                 '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
                 *bind(STATE / 'publisher', '/publisher'), *bind(STATE / 'publication', '/state', writable=True),
                 *bind(STATE / 'bin/aprime-pod-trust-state-job', '/service'),
                 meta['processImage'], '/service', 'run', '/publisher/config.json', str(revision))
    publisher = read_json(raw)
    assert publisher['State'] == 'completed' and publisher['Event']['Revision'] == revision
    assert publisher['Event']['Status'] == status and publisher['Event']['Source']['Actor'] == OPERATOR

    def completed():
        # A job can be absent while the relay is still waiting. Inspect only.
        result = subprocess.run(['docker', 'exec', worker_id('consumer'), '/worker', 'status',
                                 '/config.json', PURPOSE, str(revision)], capture_output=True, text=True, timeout=10)
        if result.returncode:
            assert result.returncode == 1 and not result.stdout, result.stderr
            return None
        value = read_json(result.stdout)
        if value['State'] == 'completed':
            return value
        assert value['State'] in ('queued', 'claimed'), value
        return None

    consumer = await_value(completed, f'delivery revision {revision}')
    assert consumer == queue_status(revision)
    publication = read(STATE / 'publication/head.json')
    remote = floor_head(meta['scope'])
    local = (STATE / 'checkpoint/head.json').read_bytes()
    envelope = base64.b64decode(publication['Envelope'], validate=True)
    digest = 'sha256:' + hashlib.sha256(envelope).hexdigest()
    assert consumer['Pin']['EnvelopeDigest'] == publisher['EnvelopeDigest'] == publication['Anchor']['EnvelopeDigest'] == digest
    assert read_json(local)['WitnessEnvelope'] == publication['Envelope']
    assert base64.b64decode(remote['Body']) == local
    assert remote['Digest'] == 'sha256:' + hashlib.sha256(local).hexdigest()
    assert consumer['Result'] == {k: remote[k] for k in ('Sequence', 'Digest')}
    assert remote['Sequence'] == before['Sequence'] + 1
    return dict(publisher=publisher, consumer=consumer, publication=publication, floor=remote)


def verify():
    meta = read(STATE / 'operator.json')
    assert meta['project'] == PROJECT and meta['purpose'] == PURPOSE
    for container in (SOURCE, FLOOR, FEED):
        assert owned(container)['State']['Running']
    workers = {role: worker_id(role) for role in ('relay', 'consumer')}
    assert sql(SOURCE, meta['sourceDatabase'], 'SELECT session_user;', OPERATOR) == OPERATOR
    key = uuid.UUID(meta['witnessKey'])
    current = sql(SOURCE, meta['sourceDatabase'], f"SELECT status FROM pipeline_security.witness_keys WHERE witness_key_id='{key}';")
    assert current in ('active', 'suspected', 'revoked')
    first = publish_probe(meta, 'suspected' if current == 'active' else 'revoked')
    started = {name: owned(name)['State']['StartedAt'] for name in (SOURCE, FLOOR, FEED)}
    docker('restart', '--time', '10', SOURCE, FLOOR, FEED)
    for name in started:
        assert owned(name)['State']['StartedAt'] != started[name]
    for name, database in ((SOURCE, meta['sourceDatabase']), (FLOOR, 'floor')):
        def ready():
            try:
                return sql(name, database, 'SELECT 1;') == '1'
            except RuntimeError:
                return False
        await_value(ready, name)
    assert floor_head(meta['scope']) == first['floor']
    second = publish_probe(meta, 'revoked')
    assert second['consumer']['Pin']['Revision'] == first['consumer']['Pin']['Revision'] + 1
    assert all(worker_id(role) == cid for role, cid in workers.items())
    print(json.dumps(dict(passed=True, workerContainers=workers, revisions=[first, second], scope=meta['scope'],
                          restarted=[SOURCE, FLOOR, FEED], postgres=meta['postgres'],
                          rootValidUntil=meta['rootValidUntil']), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    init = actions.add_parser('init')
    for name in ('kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        init.add_argument('--' + name, type=Path, required=True)
    init.add_argument('--kind-subnet', required=True)
    actions.add_parser('verify')
    args = parser.parse_args()
    assert docker('context', 'show').strip() == 'default'
    assert not any(os.getenv(k) for k in ('DOCKER_HOST', 'DOCKER_CONTEXT'))
    if args.action == 'init':
        setup(args)
    else:
        with maintenance():
            verify()


if __name__ == '__main__':
    main()
