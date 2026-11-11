"""Record the running contour's scoped Docker and PostgreSQL configuration."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

root = Path.cwd()
state = root / 'tmp/delivery-work'
out = Path(sys.argv[1])
verification = json.loads((out / 'verify.stdout').read_text())
config = json.loads((state / 'operator.json').read_text())
assert verification['passed'] and config['scope'] == verification['scope']
assert state.stat().st_mode & 0o777 == 0o700
assert (state / 'delivery.env').stat().st_mode & 0o777 == 0o600


def run(argv, *, merge=False):
    p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merge else subprocess.PIPE,
                       text=True, timeout=20)
    assert p.returncode == 0, (argv, p.stderr)
    return p.stdout


def inspect(name):
    return json.loads(run(['docker', 'inspect', name]))[0]


worker_mounts = {
    'relay': {'/config.json': ('relay.json', False), '/source': ('source-tls', False), '/queue': ('queue-tls', False)},
    'consumer': {'/config.json': ('follow.json', False), '/floor-client': ('floor-tls', False),
                 '/feed': ('feed-client', False), '/public': ('public', False), '/checkpoint': ('checkpoint', True)},
}
images = {}
schedules = {}
for role, cid in verification['workerContainers'].items():
    c = inspect(cid)
    h = c['HostConfig']
    actual = {m['Destination']: (m['Source'], m['RW']) for m in c['Mounts']}
    expected = {key: (str(state / value), rw) for key, (value, rw) in worker_mounts[role].items()}
    assert actual == expected and all(m['Type'] == 'bind' for m in c['Mounts']), (actual, expected)
    assert h['ReadonlyRootfs'] and h['CapDrop'] == ['ALL'] and not h['Privileged']
    assert h['RestartPolicy']['Name'] == 'unless-stopped' and h['NetworkMode'] == 'host'
    assert c['Config']['User'] == f'{os.getuid()}:{os.getgid()}' and c['State']['Running']
    assert c['Config']['Cmd'][0] == '2s' and c['RestartCount'] == 0
    logs = run(['docker', 'logs', '--tail', '400', cid], merge=True)
    (out / (role + '.log')).write_text(logs)
    records = [json.loads(line) for line in logs.splitlines() if line.startswith('{')]
    if role == 'relay':
        for result in verification['revisions']:
            pin = result['consumer']['Pin']
            assert any(row.get('Pin') == pin and row.get('Scope') == config['scope'] for row in records), pin
    else:
        for result in verification['revisions']:
            assert result['consumer'] in records, result['consumer']['Pin']
    exits = {event['Invocation']: dt.datetime.fromisoformat(event['At']) for event in records
             if event.get('Stage') == 'schedule-exited'}
    gaps = [(dt.datetime.fromisoformat(row['At']) - exits[row['Invocation'] - 1]).total_seconds()
            for row in records if row.get('Stage') == 'schedule-started' and row['Invocation'] - 1 in exits]
    assert len(gaps) >= 2 and min(gaps) >= 1.95, gaps
    images[role] = c['Image']
    schedules[role] = dict(id=cid, running=True, interval=c['Config']['Cmd'][0], mounts=actual,
                           confirmedTransitions=len(gaps), minimumGapSeconds=min(gaps))

databases = {}
for part, folder in (('operationstore', 'source-data'), ('floor', 'floor-data')):
    name = 'aprime-delivery-work-' + part
    c = inspect(name)
    assert c['State']['Running'] and c['HostConfig']['RestartPolicy']['Name'] == 'unless-stopped'
    assert not c['HostConfig']['PortBindings']
    assert [(m['Type'], m['Source'], m['Destination'], m['RW']) for m in c['Mounts']] == [
        ('bind', str(state / folder), '/var/lib/postgresql', True)]
    rules = """SELECT json_agg(json_build_object('type',type,'database',database,'users',user_name,'method',auth_method)
        ORDER BY line_number) FROM pg_hba_file_rules;"""
    hba = json.loads(run(['docker', 'exec', '-u', 'postgres', name, 'psql', '-X', '-qAt', '-U', 'postgres',
                         '-d', 'postgres', '-c', rules]))
    assert not any(rule['method'] == 'trust' for rule in hba)
    assert {r['method'] for r in hba if r['type'] == 'hostssl'} == {'cert'}
    databases[part] = dict(id=c['Id'], running=True, source=folder, image=c['Image'], hba=hba)

feed = inspect('aprime-delivery-work-feed')
assert feed['State']['Running'] and feed['HostConfig']['RestartPolicy']['Name'] == 'unless-stopped'
assert {m['Destination']: m['RW'] for m in feed['Mounts']} == {'/feed': False, '/state': False, '/service': False}
assert set(run(['docker', 'ps', '--format', '{{.Names}}', '--filter', 'label=aprime.delivery.work=aprime-delivery-work']).splitlines()) == {
    'aprime-delivery-work-operationstore', 'aprime-delivery-work-floor', 'aprime-delivery-work-feed'}
assert not list(state.glob('work-enrollment-*'))
assert re.fullmatch(r'sha256:[a-f0-9]{64}', verification['revisions'][-1]['floor']['Digest'])
meta = dict(passed=True, schedules=schedules, databases=databases, images=images,
            feed=dict(id=feed['Id'], running=True, port=config['feedPort']),
            envSHA256=hashlib.sha256((state / 'delivery.env').read_bytes()).hexdigest(),
            workerOnlyCredentialMounts=True)
(out / 'running.json').write_text(json.dumps(meta, indent=2) + '\n')
print('PASS live mounts, durable databases, schedule and publication receipts')
