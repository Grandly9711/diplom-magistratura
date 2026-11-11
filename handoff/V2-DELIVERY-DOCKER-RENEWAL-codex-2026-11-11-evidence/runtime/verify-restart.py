import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

root = Path.cwd()
out = Path(sys.argv[1])
profile = root / 'scripts/docker-delivery'


def load(name):
    spec = importlib.util.spec_from_file_location(name, profile / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rot = load('rotate-local-tls')
loop = load('renewal-loop')
cron = load('renewal-cron')
local = rot.local
receipt = json.loads((out / 'docker-receipt.json').read_bytes())
baseline = json.loads((out / 'before.json').read_bytes())
cid = receipt['Container']

at = dt.datetime(2026, 11, 11, 20, 59, 59, tzinfo=dt.timezone.utc)
assert loop.next_slot(at).isoformat() == '2026-11-12T00:00:00+03:00'
assert loop.next_slot(at + dt.timedelta(seconds=1)).isoformat() == '2026-11-12T06:00:00+03:00'
with patch.object(loop.subprocess, 'run', return_value=SimpleNamespace(returncode=1, stdout='', stderr='bad check')):
    assert loop.check_once() == {'Event': 'failed', 'ExitCode': 1, 'Diagnostic': 'bad check'}
with patch.object(loop.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='{}', stderr='')):
    assert loop.check_once()['Event'] == 'failed'

stage = """import importlib.util,json,sys,tempfile
from pathlib import Path
source=Path(sys.argv[1])
spec=importlib.util.spec_from_file_location('rotation',source)
rot=importlib.util.module_from_spec(spec)
spec.loader.exec_module(rot)
cfg=rot.configured(rot.STATE)
before=rot.snapshot(cfg['operator.json'])
with tempfile.TemporaryDirectory(prefix='docker-tls-stage-probe-',dir=rot.STATE) as path:
    stage=Path(path)
    files=rot.prepare(stage,'tls-docker-stage-probe',30,cfg,before,keep_longer=True)
    assert set(files)==rot.TLS_FILES and not list(stage.rglob('ca.key'))
    assert rot.snapshot(cfg['operator.json'])==before and not rot.PENDING.exists()
    assert (rot.STATE/'publisher/root.key').stat().st_size==0
    print(json.dumps(dict(CandidateFiles=len(files),Preserved=before,Issuers=3)))
"""
candidate = json.loads(local.docker('exec', cid, 'python3', '-I', '-B', '-c', stage,
                                    str(profile / 'rotate-local-tls.py')))
assert candidate['CandidateFiles'] == 23 and candidate['Preserved'] == baseline['State']
old_start = json.loads(local.docker('inspect', cid))[0]['State']['StartedAt']
local.docker('restart', '--time', '10', cid)
start = json.loads(local.docker('inspect', cid))[0]['State']['StartedAt']
assert start != old_start


def checked():
    for line in reversed(local.docker('logs', '--since', start, cid).splitlines()):
        row = json.loads(line)
        assert row['Event'] != 'failed', row
        if row['Event'] == 'checked':
            return row
    return None


recheck = local.await_value(checked, 'Docker check after restart', seconds=30)
assert recheck['Result']['Action'] == 'current' and recheck['NextCheck'] == receipt['Checked']['NextCheck']
meta = rot.configured(rot.STATE)['operator.json']
assert rot.snapshot(meta) == baseline['State']
assert all(hashlib.sha256((rot.STATE / name).read_bytes()).hexdigest() == value for name, value in baseline['TLSFiles'].items())
assert {role: local.worker_id(role) for role in baseline['Workers']} == baseline['Workers']
assert {name: local.owned(name)['Id'] for name in baseline['Authorities']} == baseline['Authorities']
assert {domain: rot.settings(container) for domain, container in rot.DBS.items()} == baseline['DBSettings']
assert sorted(p.name for p in (rot.STATE / 'tls-rotations').iterdir()) == baseline['Rotations']
assert not rot.PENDING.exists() and cron.bounds(cron.contents()) is None
assert local.queue_status(5)['State'] == 'completed' and local.queue_status(5)['Result']['Sequence'] == 3
out.joinpath('restart-receipt.json').write_text(json.dumps(dict(Preparation=candidate, Checked=recheck, SameOperator=cid,
    WorkerIDs=baseline['Workers'], MoscowCalendarChecked=True, FailedCheckHandled=True,
    NoTLSChange=True, CronAbsent=True), indent=2) + '\n')
print('PASS nested Docker TLS preparation, restart catch-up, Moscow schedule and unchanged live state')
