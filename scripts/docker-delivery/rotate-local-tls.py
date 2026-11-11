#!/usr/bin/env python3
"""Rotate the dedicated local contour's TLS and extend its existing Witness root pin."""

import argparse
import base64
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

PROFILE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('local_delivery', PROFILE / 'work-local.py')
local = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local)
STATE = local.STATE
PENDING = STATE / 'tls-rotation-pending.json'
SETTINGS = dict(ssl_ca_file='ca.pem', ssl_cert_file='server.pem', ssl_key_file='server.key')
DBS = {'source': local.SOURCE, 'floor': local.FLOOR}
CONFIGS = ('relay.json', 'follow.json', 'publisher/config.json', 'feed/config.json', 'operator.json')
TLS_FILES = {
    *CONFIGS,
    *(f'{folder}/{name}' for folder in ('source-tls', 'publisher', 'queue-tls', 'floor-tls')
      for name in ('ca.pem', 'db.pem', 'db.key')),
    *(f'feed/{name}' for name in ('ca.pem', 'server.pem', 'server.key')),
    *(f'feed-client/{name}' for name in ('ca.pem', 'reader.pem', 'reader.key')),
}
PG = 'sha256:8bca9649e52d948114ccc8164b55b7ab26b64e729893e420114bb5c87bf7c7cc'
TLS_PATH = re.compile(r'delivery-tls/(?:[a-z0-9-]+/)?(?:ca\.pem|server\.pem|server\.key)')


def require(condition, diagnostic):
    if not condition:
        raise RuntimeError(diagnostic)


def stamp(t):
    return t.isoformat(timespec='seconds').replace('+00:00', 'Z')


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, indent=2) + '\n').encode()


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.tls-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        sync_directory(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def configured(paths):
    return {path: local.read(paths / path) for path in CONFIGS}


def connections(configs):
    relay = configs['relay.json']
    consumer = configs['follow.json']['Fetch']['Consumer']
    return (
        ('source', 'reader', 'source-tls', relay['Source']),
        ('source', 'publisher', 'publisher', configs['publisher/config.json']['Publisher']['Publisher']['Database']),
        ('floor', 'enqueuer', 'queue-tls', relay['Floor']),
        ('floor', 'writer', 'floor-tls', consumer['FloorAuthority']['Database']),
    )


def anchors(configs):
    return (
        configs['follow.json']['Fetch']['Consumer']['Verification']['Trust']['Witness']['State'],
        configs['publisher/config.json']['Publisher']['Publisher']['Anchor'],
    )


def snapshot(meta):
    scope = meta['scope']
    sid = uuid.UUID(scope['SnapshotID'])
    head = local.floor_head(scope)
    checkpoint = (STATE / 'checkpoint/head.json').read_bytes()
    require(base64.b64decode(head['Body']) == checkpoint, 'local checkpoint disagrees with the independent floor')
    require(head['Digest'] == digest(checkpoint), 'checkpoint digest mismatch')
    source = json.loads(local.sql(local.SOURCE, meta['sourceDatabase'], f"""
SELECT jsonb_build_object('Revision', h.revision, 'Blocked', h.blocked, 'RootDigest', s.root_key_digest,
    'BundleDigest', s.bundle_digest, 'KeyID', s.key_id,
    'EnvelopeDigest', p.envelope_digest, 'ReportedDigest', j.envelope_digest)
FROM pipeline_admission.pod_trust_state_heads h
JOIN pipeline_admission.pod_trust_state_streams s USING(snapshot_id)
LEFT JOIN pipeline_admission.pod_trust_state_publications p USING(snapshot_id,revision)
LEFT JOIN pipeline_admission.pod_trust_state_job_reports j USING(snapshot_id,revision)
WHERE h.snapshot_id='{sid}';"""))
    roles = {}
    for container, names in ((local.SOURCE, (local.READER, local.PUBLISHER, local.OPERATOR)),
                             (local.FLOOR, (local.QUEUE, local.WRITER))):
        keys = ','.join(f"'{name}'" for name in names)
        roles[container] = json.loads(local.sql(container, 'postgres',
            f"SELECT jsonb_object_agg(rolname, oid) FROM pg_roles WHERE rolname IN ({keys});"))
        require(set(roles[container]) == set(names), 'required scoped LOGIN missing')
    retained = ('checkpoint/head.json', 'checkpoint/lock', 'publication/head.json', 'public/witness-root.pem',
                'public/witness-trust.json', 'publisher/root.pem',
                'publisher/baseline.json', 'publisher/delegation.json', 'delivery.env')
    # Keep fingerprints of public/state files in the journal. The signing key
    # stays in place outside every copy and every rotation/probe mount.
    files = {name: digest((STATE / name).read_bytes()) for name in retained}
    return dict(scope=scope, sequence=head['Sequence'], checkpointDigest=head['Digest'],
                checkpointInode=(STATE / 'checkpoint/head.json').stat().st_ino, source=source,
                roleOIDs=roles, retainedDigests=files)


def settings(container):
    fields = ','.join(f"'{key}',current_setting('{key}')" for key in SETTINGS)
    return json.loads(local.sql(container, 'postgres', f'SELECT jsonb_build_object({fields});'))


def validate_settings(values):
    require(values.keys() == SETTINGS.keys() and all(
        TLS_PATH.fullmatch(values[key]) and values[key].endswith('/' + name)
        for key, name in SETTINGS.items()), 'unexpected PostgreSQL TLS path')


def set_settings(container, values):
    validate_settings(values)
    for key, path in values.items():
        local.sql(container, 'postgres', f"ALTER SYSTEM SET {key}='{path}';")
    require(local.sql(container, 'postgres', 'SELECT pg_reload_conf();') == 't', 'PostgreSQL reload refused')
    local.await_value(lambda: settings(container) == values, 'active TLS settings of ' + container)


def stage_db(container, generation, staged):
    pgdata = local.sql(container, 'postgres', 'SHOW data_directory;')
    require(re.fullmatch(r'/var/lib/postgresql/[a-zA-Z0-9/_-]+', pgdata), 'unexpected PostgreSQL data directory')
    relative = 'delivery-tls/' + generation
    dest = pgdata + '/' + relative
    local.docker('exec', '-u', 'postgres', container, 'mkdir', '-m', '700', dest)
    for filename in SETTINGS.values():
        local.docker('exec', '-i', '-u', 'postgres', container, 'sh', '-c', 'umask 077; cat > "$1"', 'copy',
                     dest + '/' + filename, data=(staged / filename).read_text())
    local.docker('exec', '-u', 'postgres', container, 'sync',
                 *(dest + '/' + name for name in SETTINGS.values()), dest, pgdata + '/delivery-tls')
    return {key: relative + '/' + filename for key, filename in SETTINGS.items()}


def command(image, mounts, argv, *, offline=False):
    return ['docker', 'run', '--rm', '--pull=never', '--network', 'none' if offline else 'host',
            '--read-only', '--cap-drop=ALL', '--security-opt', 'no-new-privileges',
            '--user', f'{os.getuid()}:{os.getgid()}', '--tmpfs', '/tmp:rw,noexec,mode=1777',
            *[value for src, dest, rw in mounts for value in local.bind(src, dest, writable=rw)],
            image, *argv]


def run(argv):
    result = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError(f'{argv[0]} operation returned {result.returncode}: {result.stderr[-1800:]}')
    return result.stdout


def prepare(rotation, generation, days, configs, before, *, keep_longer=False, previous_files=None):
    old, new = rotation / 'old', rotation / 'new'
    old.mkdir(mode=0o700)
    new.mkdir(mode=0o700)
    meta = configs['operator.json']
    issuer = configs['feed/config.json']
    hosts = (configs['relay.json']['Source']['TLS']['ServerName'],
             configs['relay.json']['Floor']['TLS']['ServerName'], issuer['ServerName'])
    require(all(re.fullmatch(r'[a-z0-9][a-z0-9.-]*', h) for h in hosts), 'unexpected server name')
    current, publisher = anchors(configs)
    require(current == publisher and current['RootNotAfter'] == meta['rootValidUntil']
            and current['RootKeyDigest'] == before['source']['RootDigest']
            and current['SnapshotID'] == meta['scope']['SnapshotID'] and current['Purpose'] == local.PURPOSE,
            'Witness enrollment pins disagree')
    deadline = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) + dt.timedelta(days=days)
    previous = dt.datetime.fromisoformat(current['RootNotAfter'])
    require(keep_longer or deadline > previous, 'requested date must extend Witness enrollment')
    deadline = max(deadline, previous)

    with tempfile.TemporaryDirectory(prefix='issue-', dir=rotation) as tmp:
        scratch = Path(tmp)
        run(command(meta['processImage'], [(scratch, '/issue', True), (PROFILE / 'issue-local-tls.sh', '/issue.sh', False)],
                    ['sh', '/issue.sh', str(days), *hosts, generation], offline=True))
        pins = {domain: digest((scratch / domain / 'server.spki').read_bytes()) for domain in (*DBS, 'feed')}
        issuer['TLS']['ClientSPKIDigest'] = digest((scratch / 'feed/reader.spki').read_bytes())
        for domain, leaf, folder, connection in connections(configs):
            connection['TLS']['LeafSPKIDigest'] = pins[domain]
            for filename, name in (('ca.pem', 'ca.pem'), ('db.pem', leaf + '.pem'), ('db.key', leaf + '.key')):
                atomic(new / folder / filename, (scratch / domain / name).read_bytes())
        configs['follow.json']['Fetch']['Feed']['TLS']['LeafSPKIDigest'] = pins['feed']
        for folder, files in (
            ('feed', ('ca.pem', 'server.pem', 'server.key')),
            ('feed-client', ('ca.pem', 'reader.pem', 'reader.key')),
        ):
            for filename in files:
                atomic(new / folder / filename, (scratch / 'feed' / filename).read_bytes())
        for domain in DBS:
            for filename in SETTINGS.values():
                atomic(rotation / ('db-' + domain) / filename, (scratch / domain / filename).read_bytes())

    current['RootNotAfter'] = publisher['RootNotAfter'] = meta['rootValidUntil'] = stamp(deadline)
    for filename, config in configs.items():
        atomic(new / filename, encode(config))
    files = [str(p.relative_to(new)) for p in sorted(new.rglob('*')) if p.is_file()]
    require(set(files) == TLS_FILES, 'unexpected staged TLS file inventory')
    previous_files = STATE if previous_files is None else previous_files
    for filename in files:
        source = previous_files / filename
        require(source.is_file() and not source.is_symlink(), 'unexpected previous TLS input type')
        atomic(old / filename, source.read_bytes())
    require(all(digest((new / folder / 'ca.pem').read_bytes()) != digest((old / folder / 'ca.pem').read_bytes())
                for folder in ('source-tls', 'queue-tls', 'feed-client')), 'fresh issuers required')
    return files


def stop():
    local.compose('stop', '--timeout', '10', 'relay', 'consumer')
    local.owned(local.FEED)
    local.docker('stop', '--time', '10', local.FEED)


def logs(container):
    result = subprocess.run(['docker', 'logs', '--tail', '160', container], text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
    require(result.returncode == 0, 'worker logs unavailable')
    return [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]


def start():
    local.docker('start', local.FEED)
    started = local.owned(local.FEED)['State']['StartedAt']
    local.await_value(lambda: '"Stage":"listening"' in local.docker('logs', '--since', started, local.FEED),
                      'rotated feed')
    # Atomic file replacement changes the inode. Compose rebinds each config
    # file by recreating only the two scheduled containers.
    local.compose('up', '-d', '--force-recreate', '--no-build', '--pull', 'never', 'relay', 'consumer')
    return {role: local.worker_id(role) for role in ('relay', 'consumer')}


FEED_PROBE = r"""
import base64
import hashlib
import http.client
import json
import socket
import ssl
import subprocess
import sys
host, port, stream, pin = sys.argv[1:5]
ctx = ssl.create_default_context(cafile='/trust/ca.pem')
ctx.minimum_version = ssl.TLSVersion.TLSv1_3
ctx.load_cert_chain('/client/reader.pem', '/client/reader.key')
try:
    with socket.create_connection(('127.0.0.1', int(port)), timeout=5) as raw:
        with ctx.wrap_socket(raw, server_hostname=host) as sock:
            cert = sock.getpeercert(binary_form=True)
            pem = subprocess.check_output(['openssl','x509','-inform','DER','-pubkey','-noout'], input=cert)
            spki = subprocess.check_output(['openssl','pkey','-pubin','-outform','DER'], input=pem)
            actual = 'sha256:' + hashlib.sha256(spki).hexdigest()
            if actual != pin:
                raise RuntimeError('feed SPKI mismatch')
            sock.sendall(f'GET /v1/trust-state/{stream} HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n'.encode())
            res = http.client.HTTPResponse(sock)
            res.begin()
            body = res.read(65537)
            if res.status != 200:
                raise RuntimeError(f'feed returned HTTP {res.status}')
            if len(body) > 65536:
                raise RuntimeError('feed response outside bound')
            raw_env = base64.b64decode(json.loads(body)['Envelope'], validate=True)
            print(json.dumps({'SPKI': actual, 'HTTPStatus': res.status, 'EnvelopeDigest': 'sha256:' + hashlib.sha256(raw_env).hexdigest()}))
except ssl.SSLError as err:
    if isinstance(err, ssl.SSLCertVerificationError):
        raise
    print(json.dumps({'TLSAlert': str(err)}))
    sys.exit(3)
"""


def probes(configs, worker_ids, old=None):
    for service, cid in worker_ids.items():
        local.await_value(lambda: any(e.get('Stage') in ('pending', 'read-confirmed') for e in logs(cid)), service + ' SQL read')
    meta = configs['operator.json']
    results = {}
    for domain, _, folder, conn in connections(configs):
        def db_argv(client):
            ssl = conn['TLS']
            require(all(re.fullmatch(r'[a-zA-Z0-9_.:-]+', str(conn[k])) for k in ('Address', 'Port', 'Name', 'User')),
                    'unexpected local SQL selector')
            dsn = (f"host={ssl['ServerName']} hostaddr={conn['Address']} port={conn['Port']} dbname={conn['Name']}"
                   f" user={conn['User']} sslmode=verify-full sslrootcert=/trust/ca.pem sslcert=/client/db.pem"
                   " sslkey=/client/db.key ssl_min_protocol_version=TLSv1.3 connect_timeout=4")
            mounts = [(STATE / folder / 'ca.pem', '/trust/ca.pem', False),
                      (client / 'db.pem', '/client/db.pem', False), (client / 'db.key', '/client/db.key', False)]
            return command(PG, mounts, ['psql', '-X', '-w', '-qAt', dsn, '-c',
                            "SELECT session_user || '|' || version FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl;"])
        observed = run(db_argv(STATE / folder)).strip()
        require(observed == conn['User'] + '|TLSv1.3', 'actual TLS SQL identity mismatch')
        results[folder] = {'LOGIN': conn['User'], 'Protocol': 'TLSv1.3'}
        if old:
            started = dt.datetime.now(dt.timezone.utc).isoformat()
            denied = subprocess.run(db_argv(old / folder), capture_output=True, text=True, timeout=12)
            require(denied.returncode != 0 and not denied.stdout, 'prior SQL client was accepted')
            message = denied.stderr.lower()
            refusal = next((fragment for fragment in ('alert unknown ca', 'alert bad certificate',
                            'certificate authentication failed', 'requires a valid client certificate')
                            if fragment in message), None)
            if not refusal:
                # libpq can report only EOF even when the server records an
                # explicit issuer failure for the certificate it received.
                def issuer_refusal():
                    result = subprocess.run(['docker', 'logs', '--since', started, DBS[domain]], text=True,
                                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=8)
                    require(result.returncode == 0, 'PostgreSQL TLS log unavailable')
                    subject = f'subject "/CN={conn["User"]}"'
                    return ('unable to get local issuer certificate' in result.stdout and subject in result.stdout)
                local.await_value(issuer_refusal, f'refused prior issuer for {conn["User"]}', seconds=5)
                refusal = 'PostgreSQL could not verify the prior client issuer'
            results[folder].update(PriorClientRejected=True, PriorClientExitCode=denied.returncode,
                                   PriorClientRefusal=refusal)

    feed = configs['follow.json']['Fetch']['Feed']
    def feed_argv(client):
        return command(meta['processImage'], [(STATE / 'feed-client', '/trust', False), (client, '/client', False)],
                       ['python3', '-I', '-B', '-c', FEED_PROBE, feed['TLS']['ServerName'], str(feed['Port']),
                        meta['scope']['SnapshotID'], feed['TLS']['LeafSPKIDigest']])
    observed = json.loads(run(feed_argv(STATE / 'feed-client')))
    require(observed['EnvelopeDigest'] == local.read(STATE / 'publication/head.json')['Anchor']['EnvelopeDigest'],
            'feed returned a different envelope')
    results['feed'] = observed
    if old:
        denied = subprocess.run(feed_argv(old / 'feed-client'), capture_output=True, text=True, timeout=12)
        require(denied.returncode == 3, 'prior HTTPS client chain was not refused')
        alert = json.loads(denied.stdout)['TLSAlert']
        require(any(reason in alert.lower() for reason in ('unknown ca', 'bad certificate', 'certificate required')),
                'HTTPS refusal did not report a certificate alert')
        observed.update(PriorClientRejected=True, PriorClientExitCode=denied.returncode, PriorClientRefusal=alert)
    return results


def apply(rotation, files, db_settings):
    require(len(files) == len(TLS_FILES) and set(files) == TLS_FILES, 'invalid rotation file inventory')
    require(db_settings.keys() == DBS.keys(), 'invalid rotation database inventory')
    for values in db_settings.values():
        validate_settings(values)
    for name in files:
        path = STATE / name
        require(path.parent.resolve() == path.parent, 'unexpected TLS destination directory')
        atomic(path, (rotation / name).read_bytes())
    for domain, container in DBS.items():
        set_settings(container, db_settings[domain])


def accept(rotation, name):
    os.replace(PENDING, rotation / name)
    sync_directory(STATE)
    sync_directory(rotation)


def recover(plan, *, days=30):
    """Resume the pending journal using a current coherent TLS generation.

    Keep a valid previous generation for rollback. An expired one requires the
    prepared generation or a fresh issue. Failure retains a pending plan.
    """
    generation = plan['Generation']
    require(re.fullmatch(r'tls-[0-9]{8}t[0-9]{6}z-[a-f0-9]{8}', generation), 'invalid rotation journal')
    rotation = STATE / 'tls-rotations' / generation
    directory = rotation / 'old'
    configs = configured(directory)
    meta = contour_meta(configs)
    require(meta['scope'] == plan['Before']['scope'], 'rotation journal scope mismatch')
    for container in DBS.values():
        require(local.owned(container)['State']['Running'], 'local database is not running')
    stop()
    before = snapshot(meta)

    db_settings = plan['OldDB']
    outcome, receipt_name = 'RolledBack', 'rolled-back.json'
    if min(expiries(configs, directory=directory, db_settings=db_settings).values()) <= dt.datetime.now(dt.timezone.utc):
        previous_anchor, _ = anchors(configs)
        directory = rotation / 'new'
        configs = configured(directory)
        new_meta = contour_meta(configs)
        new_anchor, _ = anchors(configs)
        require(dict(new_meta, rootValidUntil=meta['rootValidUntil']) == meta
                and dict(new_anchor, RootNotAfter=previous_anchor['RootNotAfter']) == previous_anchor
                and dt.datetime.fromisoformat(new_meta['rootValidUntil']) >= dt.datetime.fromisoformat(meta['rootValidUntil']),
                'prepared rotation enrollment mismatch')
        db_settings = plan['NewDB']
        if min(expiries(configs, directory=directory, db_settings=db_settings).values()) <= dt.datetime.now(dt.timezone.utc):
            # Reissue from the coherent prepared configuration. The live files
            # can contain a mix of both generations after an interrupted apply.
            prior = plan
            rotation, plan = stage_rotation(configs, before, days, keep_longer=True,
                                            previous_files=directory, previous_db=db_settings)
            plan['Replaces'] = prior['Generation']
            atomic(rotation / 'previous-plan.json', encode(prior))
            atomic(PENDING, encode(plan))
            directory, db_settings = rotation / 'new', plan['NewDB']
        outcome, receipt_name = 'Completed', 'recovered.json'

    try:
        verified = activate(directory, plan['Files'], db_settings, configs, before)
    except BaseException:
        stop()
        raise
    report = {outcome: plan['Generation'], **verified}
    if 'Replaces' in plan:
        report['Replaces'] = plan['Replaces']
    atomic(rotation / 'recovery-result.json', encode(report))
    accept(rotation, receipt_name)
    return report


def contour_meta(configs):
    meta = configs['operator.json']
    require(meta['project'] == local.PROJECT and meta['purpose'] == local.PURPOSE
            and configs['relay.json']['Scope'] == meta['scope'], 'local contour mismatch')
    return meta


def contour():
    configs = configured(STATE)
    contour_meta(configs)
    for container in (*DBS.values(), local.FEED):
        require(local.owned(container)['State']['Running'], 'local authority is not running')
    return configs


def stage_rotation(configs, before, days, *, keep_longer=False, previous_files=None, previous_db=None):
    """Prepare one complete cutover before its caller replaces the journal."""
    generation = 'tls-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dt%H%M%Sz') + '-' + uuid.uuid4().hex[:8]
    rotation = STATE / 'tls-rotations' / generation
    rotation.mkdir(parents=True, mode=0o700)
    files = prepare(rotation, generation, days, configs, before, keep_longer=keep_longer,
                    previous_files=previous_files)
    old_db = {domain: settings(container) for domain, container in DBS.items()} if previous_db is None else previous_db
    new_db = {domain: stage_db(container, generation, rotation / ('db-' + domain)) for domain, container in DBS.items()}
    for directory in (rotation / 'old', rotation / 'new', rotation, rotation.parent):
        sync_directory(directory)
    return rotation, dict(Generation=generation, Files=files, Before=before, OldDB=old_db, NewDB=new_db)


def activate(directory, files, db_settings, configs, before, *, previous=None):
    apply(directory, files, db_settings)
    workers = start()
    results = probes(configs, workers, previous)
    require(snapshot(configs['operator.json']) == before, 'TLS switch changed the floor, checkpoint or enrollment')
    return dict(WorkerContainers=workers, TLS=results, Preserved=before)


def rotate(days, *, keep_longer=False):
    configs = contour()
    meta = configs['operator.json']
    for role in ('relay', 'consumer'):
        local.worker_id(role)
    before = snapshot(meta)
    rotation, plan = stage_rotation(configs, before, days, keep_longer=keep_longer)
    atomic(PENDING, encode(plan))
    start_at = time.monotonic()
    try:
        stop()
        require(snapshot(meta) == before, 'contour advanced while preparing rotation')
        verified = activate(rotation / 'new', plan['Files'], plan['NewDB'], configs, before, previous=rotation / 'old')
        report = dict(Generation=plan['Generation'], PreviousRootValidUntil=local.read(rotation / 'old/operator.json')['rootValidUntil'],
                      RootValidUntil=meta['rootValidUntil'], CutoverSeconds=round(time.monotonic() - start_at, 3), **verified)
        atomic(rotation / 'result.json', encode(report))
    except BaseException:
        recover(plan, days=days)
        raise
    accept(rotation, 'accepted.json')
    return report


def public_tls_files(configs, directory, db_settings):
    """Read public leaves and CAs from active paths or a journal generation."""
    require(db_settings is None or db_settings.keys() == DBS.keys(), 'invalid rotation database inventory')
    files = {}
    prefixes = {'source-tls': '/source', 'publisher': '/publisher', 'queue-tls': '/queue', 'floor-tls': '/floor-client'}
    for _, _, folder, connection in connections(configs):
        for field, name in (('CAFile', 'ca.pem'), ('CertificateFile', 'db.pem')):
            require(connection['TLS'][field] == f'{prefixes[folder]}/{name}', 'unexpected local TLS path')
            files[f'{folder}-{name}'] = (directory / folder / name).read_bytes()
    feed_tls = configs['feed/config.json']['TLS']
    client_tls = configs['follow.json']['Fetch']['Feed']['TLS']
    require(feed_tls['CAFile'] == client_tls['CAFile'] == '/feed/ca.pem'
            and feed_tls['CertificateFile'] == '/feed/server.pem'
            and client_tls['CertificateFile'] == '/feed/reader.pem', 'unexpected feed TLS path')
    for folder, leaf in (('feed', 'server.pem'), ('feed-client', 'reader.pem')):
        for name in ('ca.pem', leaf):
            files[f'{folder}-{name}'] = (directory / folder / name).read_bytes()
    for domain, container in DBS.items():
        pgdata = local.sql(container, 'postgres', 'SHOW data_directory;')
        require(re.fullmatch(r'/var/lib/postgresql/[a-zA-Z0-9/_-]+', pgdata), 'unexpected PostgreSQL data directory')
        values = settings(container) if db_settings is None else db_settings[domain]
        validate_settings(values)
        for key in ('ssl_ca_file', 'ssl_cert_file'):
            path = values[key]
            files[f'{domain}-{SETTINGS[key]}'] = local.docker('exec', '-u', 'postgres', container,
                                                               'cat', pgdata + '/' + path).encode()
    return files


def expiries(configs, *, directory=None, db_settings=None):
    """Read deadlines for every leaf, CA and Witness registration in one generation."""
    directory = STATE if directory is None else directory
    state, publisher = anchors(configs)
    meta = configs['operator.json']
    require(state == publisher and state['RootNotAfter'] == meta['rootValidUntil']
            and state['SnapshotID'] == meta['scope']['SnapshotID'] and state['Purpose'] == local.PURPOSE,
            'Witness registration disagrees between workers')
    witness = dt.datetime.fromisoformat(state['RootNotAfter'])
    require(witness.utcoffset() == dt.timedelta(0), 'expected a UTC Witness registration')
    dates = {'Witness': witness}
    with tempfile.TemporaryDirectory(prefix='tls-expiry-', dir=STATE) as tmp:
        scratch = Path(tmp)
        for name, raw in public_tls_files(configs, directory, db_settings).items():
            chain = re.findall(rb'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', raw, re.S)
            require(chain, 'empty certificate chain for ' + name)
            for i, pem in enumerate(chain, 1):
                (scratch / f'{name}.{i}.pem').write_bytes(pem + b'\n')
        shell = ('export LC_ALL=C; for cert in /certs/*.pem; do '
                 'printf "%s\t" "${cert##*/}"; openssl x509 -noout -enddate -in "$cert"; done')
        output = run(command(meta['processImage'], [(scratch, '/certs', False)],
                             ['sh', '-ec', shell], offline=True))
        for line in output.splitlines():
            name, date = line.split('\t', 1)
            require(date.startswith('notAfter='), 'malformed OpenSSL expiry')
            dates[name] = dt.datetime.strptime(date.removeprefix('notAfter='), '%b %d %H:%M:%S %Y %Z').replace(
                tzinfo=dt.timezone.utc)
        require(len(dates) == 1 + len(list(scratch.glob('*.pem'))), 'missing certificate expiry')
    return dates


def active_delivery(meta):
    """Defer maintenance for a live current publication without a floor receipt."""
    scope = meta['scope']
    sid = uuid.UUID(scope['SnapshotID'])
    source = local.sql(local.SOURCE, meta['sourceDatabase'], f"""
SELECT jsonb_build_object('Revision',event.revision,'Digest',report.envelope_digest)
FROM pipeline_admission.pod_trust_state_heads head
JOIN pipeline_admission.pod_trust_state_outbox event USING(snapshot_id,revision)
LEFT JOIN pipeline_admission.pod_trust_state_job_reports report USING(snapshot_id,revision)
WHERE head.snapshot_id='{sid}' AND NOT head.blocked
AND clock_timestamp() >= event.issued_at AND clock_timestamp() < event.not_after;""")
    if not source:
        return False
    revision = json.loads(source)
    pin = revision['Digest']
    if pin is None:
        return True
    require(re.fullmatch(r'sha256:[a-f0-9]{64}', pin) and revision['Revision'] > 0, 'invalid current publication')
    selector = ','.join(f"'{uuid.UUID(scope[k])}'" for k in ('ServiceID', 'IncarnationID', 'CheckpointID', 'EnrollmentID'))
    delivered = local.sql(local.FLOOR, 'floor', f"""
SELECT EXISTS (
 SELECT 1 FROM floor_core.delivery_jobs j JOIN floor_core.delivery_reports r USING(job_id)
 WHERE (j.service_id,j.incarnation_id,j.checkpoint_id,j.enrollment_id)=({selector})
 AND j.purpose='{local.PURPOSE}' AND j.revision={int(revision['Revision'])}
 AND j.envelope_digest='{pin}' AND r.sequence IS NOT NULL
);""")
    require(delivered in ('t', 'f'), 'floor receipt check unavailable')
    return delivered == 'f'


def check(days, renew_before):
    """Resume interrupted maintenance, then rotate only inside the renewal window."""
    report = {}
    if PENDING.is_file():
        report['Recovery'] = recover(local.read(PENDING), days=days)
    configs = contour()
    deadlines = expiries(configs)
    earliest = min(deadlines.values())
    due = earliest - dt.timedelta(days=renew_before)
    now = dt.datetime.now(dt.timezone.utc)
    report.update(CheckedAt=stamp(now), EarliestExpiry=stamp(earliest), RenewAt=stamp(due),
                  Deadlines={name: stamp(value) for name, value in sorted(deadlines.items())})
    if now < due:
        report['Action'] = 'current'
    elif active_delivery(configs['operator.json']):
        report['Action'] = 'deferred-live-delivery'
    else:
        report.update(Action='renewed', Rotation=rotate(days, keep_longer=True))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    command_parser = actions.add_parser('rotate')
    command_parser.add_argument('--days', type=int, default=30)
    scheduled = actions.add_parser('check')
    scheduled.add_argument('--days', type=int, default=30)
    scheduled.add_argument('--renew-before-days', type=int, default=7)
    actions.add_parser('recover')
    args = parser.parse_args()
    require(__debug__ and os.getuid() != 0 and STATE.resolve() == STATE, 'expected the private local contour')
    require(not any(os.getenv(k) for k in ('DOCKER_HOST', 'DOCKER_CONTEXT'))
            and local.docker('context', 'show').strip() == 'default', 'expected local Docker context')
    if args.action != 'recover':
        require(1 <= args.days <= 365, 'TLS lifetime must be between 1 and 365 days')
    with local.maintenance(allow_pending=args.action in ('check', 'recover')):
        if args.action == 'recover':
            require(PENDING.is_file(), 'no pending TLS rotation')
            result = recover(local.read(PENDING))
        elif args.action == 'check':
            require(1 <= args.renew_before_days < args.days, 'renewal reserve must be smaller than certificate lifetime')
            result = check(args.days, args.renew_before_days)
        else:
            result = rotate(args.days)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
