import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

root = Path.cwd()
out = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location('rotation', root / 'scripts/docker-delivery/rotate-local-tls.py')
rot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rot)
local = rot.local
r = json.loads((out / 'rotate-03.stdout').read_bytes())
cfg = rot.configured(rot.STATE)
meta = cfg['operator.json']
scope = meta['scope']
archive = rot.STATE / 'tls-rotations' / r['Generation']
plan = local.read(archive / 'accepted.json')
assert not rot.PENDING.exists() and not list(archive.glob('issue-*'))
assert not list(archive.rglob('ca.key'))
assert plan['Before'] == r['Preserved'] == rot.snapshot(meta)
anchor, publisher = rot.anchors(cfg)
assert anchor == publisher and anchor['RootNotAfter'] == meta['rootValidUntil'] == r['RootValidUntil']
old_anchor, _ = rot.anchors(rot.configured(archive / 'old'))
assert {k:v for k,v in anchor.items() if k != 'RootNotAfter'} == {
    k:v for k,v in old_anchor.items() if k != 'RootNotAfter'}
assert r['PreviousRootValidUntil'] == old_anchor['RootNotAfter']
assert r['Preserved']['sequence'] == 3 and r['Preserved']['source']['Revision'] == 5
prior = json.loads((root / 'tmp/delivery-work-20261111-checks/verify.stdout').read_bytes())['revisions'][-1]
assert local.queue_status(5) == prior['consumer']
assert local.floor_head(scope) == prior['floor']
assert local.sql(local.SOURCE, meta['sourceDatabase'],
                 f"SELECT status FROM pipeline_security.witness_keys WHERE witness_key_id='{uuid.UUID(meta['witnessKey'])}';") == 'revoked'
persistence = {}
for domain, container in rot.DBS.items():
    expected = plan['NewDB'][domain]
    persisted = json.loads(local.sql(container, 'postgres', """
SELECT jsonb_object_agg(name,setting) FROM pg_file_settings
WHERE applied AND name IN ('ssl_cert_file','ssl_key_file','ssl_ca_file');"""))
    assert persisted == rot.settings(container) == expected
    persistence[domain] = persisted

certificates = {
    'source-server': archive / 'db-source/server.pem',
    'floor-server': archive / 'db-floor/server.pem',
    'feed-server': rot.STATE / 'feed/server.pem',
    'relay-reader': rot.STATE / 'source-tls/db.pem',
    'relay-enqueuer': rot.STATE / 'queue-tls/db.pem',
    'consumer-writer': rot.STATE / 'floor-tls/db.pem',
    'publisher': rot.STATE / 'publisher/db.pem',
    'feed-reader': rot.STATE / 'feed-client/reader.pem',
}
args = ['openssl', 'x509', '-noout', '-enddate', '-in', '/cert.pem']
expiries = {}
for name, cert in certificates.items():
    raw = rot.run(rot.command(meta['processImage'], [(cert, '/cert.pem', False)], args, offline=True)).strip()
    assert raw.startswith('notAfter=')
    t = dt.datetime.strptime(raw.removeprefix('notAfter='), '%b %d %H:%M:%S %Y %Z').replace(tzinfo=dt.timezone.utc)
    assert dt.datetime.fromisoformat(r['RootValidUntil']) <= t
    expiries[name] = rot.stamp(t)

cli = [sys.executable, '-I', '-B', str(root / 'scripts/docker-delivery/rotate-local-tls.py'), 'rotate', '--days', '30']
with local.maintenance():
    refused = subprocess.run(cli, capture_output=True, text=True, timeout=10)
assert refused.returncode == 1 and 'maintenance is already running' in refused.stderr and not refused.stdout
assert not rot.PENDING.exists() and rot.snapshot(meta) == plan['Before']
workers = {role: local.worker_id(role) for role in ('relay', 'consumer')}
assert workers == r['WorkerContainers']
for container in (local.SOURCE, local.FLOOR, local.FEED):
    assert local.owned(container)['State']['Running']
proof = dict(Passed=True, WitnessStatus='revoked', RootValidUntil=meta['rootValidUntil'], CertificateExpiry=expiries,
             FloorSequence=3, Revision=5, WorkerContainers=workers, PostgreSQLPersistedTLS=persistence,
             LockRefusalExitCode=refused.returncode, LockRefusal='maintenance is already running')
(out / 'post-rotation.json').write_text(json.dumps(proof, indent=2) + '\n')
print('PASS retained revoked status, completed revision 5, floor/checkpoint 3 and durable TLS configuration')
