import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

root = Path.cwd()
out = Path(sys.argv[1])
profile = root / 'scripts/docker-delivery'


def load(name):
    spec = importlib.util.spec_from_file_location(name, profile / (name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


rot = load('rotate-local-tls')
start = load('start-renewal-docker')
cron = load('renewal-cron')
local = rot.local
meta = rot.configured(rot.STATE)['operator.json']


def preserved():
    return dict(State=rot.snapshot(meta),
                TLSFiles={name: hashlib.sha256((rot.STATE / name).read_bytes()).hexdigest()
                          for name in sorted(rot.TLS_FILES)},
                Workers={role: local.worker_id(role) for role in ('relay', 'consumer')},
                Authorities={name: local.owned(name)['Id'] for name in (local.SOURCE, local.FLOOR, local.FEED)},
                DBSettings={name: rot.settings(container) for name, container in rot.DBS.items()},
                Rotations=sorted(p.name for p in (rot.STATE / 'tls-rotations').iterdir()))


assert cron.bounds(cron.contents()) is None and not rot.PENDING.exists()
before = preserved()
out.joinpath('before.json').write_text(json.dumps(before, indent=2) + '\n')
run = [sys.executable, '-I', '-B', str(profile / 'start-renewal-docker.py')]
cid = subprocess.check_output(run, text=True, timeout=30).strip()
assert subprocess.check_output(run, text=True, timeout=30).strip() == cid


def checked():
    raw = local.docker('logs', '--tail', '10', cid)
    for line in reversed(raw.splitlines()):
        record = json.loads(line)
        assert record['Event'] != 'failed', record
        if record['Event'] == 'checked':
            return record
    return None


record = local.await_value(checked, 'scheduled Docker renewal check', seconds=30)
assert record['Result']['Action'] == 'current'
assert record['NextCheck'].endswith('+03:00') and len(record['Result']['Deadlines']) == 17
assert preserved() == before and not rot.PENDING.exists()
container = json.loads(local.docker('inspect', cid))[0]
mounts = {m['Destination']: m for m in container['Mounts']}
host = container['HostConfig']
assert container['State']['Running'] and host['NetworkMode'] == 'none'
assert host['RestartPolicy']['Name'] == 'unless-stopped' and host['ReadonlyRootfs']
assert host['Init'] and not host['Privileged'] and host['CapDrop'] == ['ALL']
assert mounts[str(start.SOCKET)]['RW'] is False
assert mounts[str(rot.STATE/'checkpoint')]['RW'] is False
assert mounts[str(rot.STATE/'publisher/root.key')]['Source'].endswith('/.docker-maintenance/empty-file')
for role in ('relay', 'consumer'):
    worker = json.loads(local.docker('inspect', before['Workers'][role]))[0]
    assert all(not m['Destination'].endswith('docker.sock') for m in worker['Mounts'])
    assert worker['State']['Running']
assert local.docker('exec', cid, 'docker', 'compose', 'version', '--short').strip()
for role in ('relay', 'consumer'):
    seen = local.docker('exec', cid, *local.COMPOSE, 'ps', '--quiet', role).strip()
    assert seen == before['Workers'][role]
masked = """import sys
from pathlib import Path
s = Path(sys.argv[1])
assert (s/'publisher/root.key').stat().st_size == 0
assert not any((s/'source-data').iterdir()) and not any((s/'floor-data').iterdir())
"""
local.docker('exec', cid, 'python3', '-I', '-B', '-c', masked, str(rot.STATE))
assert local.queue_status(5)['State'] == 'completed' and local.queue_status(5)['Result']['Sequence'] == 3
assert cron.bounds(cron.contents()) is None
receipt = dict(Container=cid, Checked=record, RestartPolicy=host['RestartPolicy']['Name'], NetworkMode=host['NetworkMode'],
               State=before['State'], Preserved=True, WorkerSocketAbsent=True, ReadOnlyCheckpoint=True,
               MaskedSigningKeyAndPGDATA=True, CronAbsent=True, WorkerIDs=before['Workers'])
out.joinpath('docker-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print('PASS Docker renewal operator checked expiry, floor/checkpoint 3 and worker identities preserved')
print(record['NextCheck'], record['Result']['EarliestExpiry'])
