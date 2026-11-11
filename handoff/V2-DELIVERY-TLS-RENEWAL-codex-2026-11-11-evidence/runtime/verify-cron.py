import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time

root = Path.cwd()
out = Path(sys.argv[1])


def load(name):
    spec = importlib.util.spec_from_file_location(name, root / 'scripts/docker-delivery' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cron = load('renewal-cron')
rot = load('rotate-local-tls')
meta = rot.configured(rot.STATE)['operator.json']
before = cron.contents()
original = cron.edit(before, '')
installer = [sys.executable, '-I', '-B', str(root / 'scripts/docker-delivery/renewal-cron.py'), 'install']
subprocess.run(installer, check=True, timeout=15)
production = cron.contents()
assert production == cron.edit(before, cron.block())
assert cron.edit(production, '') == original
observed = rot.snapshot(meta)
workers = {role: rot.local.worker_id(role) for role in ('relay', 'consumer')}
log = cron.STATE / 'tls-renewal.log'
offset = log.stat().st_size
now = dt.datetime.now().astimezone()
start = now.replace(second=0, microsecond=0) + dt.timedelta(minutes=1)
if (start - now).total_seconds() < 25:
    start += dt.timedelta(minutes=1)
regular = next(line for line in cron.block().splitlines() if line.startswith('0 0,6,12,18 '))
command = regular.split(' ', 5)[5]
guard = r'test "$(/usr/bin/date +\%s)" -lt ' + str(int(start.timestamp()) + 90) + ' && '
trial = f'{start.minute} {start.hour} {start.day} {start.month} * {guard}{command}\n'
test_block = cron.block().replace(cron.END + '\n', trial + cron.END + '\n')
test_tab = cron.edit(production, test_block)
assert cron.contents() == production
result = cron.crontab('-', data=test_tab)
assert result.returncode == 0, result.stderr
try:
    assert cron.contents() == test_tab
    until = time.monotonic() + (start - now).total_seconds() + 40
    while True:
        with log.open('rb') as f:
            f.seek(offset)
            new = f.read()
        try:
            receipt = json.loads(new)
        except ValueError:
            assert time.monotonic() < until, new[-3000:]
            time.sleep(1)
            continue
        assert receipt['Action'] == 'current', receipt
        checked = dt.datetime.fromisoformat(receipt['CheckedAt'])
        assert checked >= start and checked < start + dt.timedelta(seconds=40)
        break
finally:
    current = cron.contents()
    assert current == test_tab
    result = cron.crontab('-', data=production)
    assert result.returncode == 0, result.stderr

assert cron.contents() == production
assert cron.edit(production, '') == original
assert rot.snapshot(meta) == observed
assert {role: rot.local.worker_id(role) for role in workers} == workers
assert log.stat().st_mode & 0o777 == 0o600 and not rot.PENDING.exists()
(out / 'cron-receipt.json').write_text(json.dumps(dict(
    ProbeScheduledFor=start.isoformat(), Receipt=receipt, Installed=cron.block(),
    OtherCrontabSHA256=hashlib.sha256(original.encode()).hexdigest(),
    OtherEntriesUnchanged=True, ProbeEntryRemoved=True, Workers=workers,
    Preserved=observed), indent=2) + '\n')
print('PASS actual cron dispatch, production schedule installed, other entries and contour unchanged')
