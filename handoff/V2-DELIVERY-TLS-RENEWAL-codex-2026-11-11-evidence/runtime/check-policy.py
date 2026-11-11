import datetime as dt
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

root = Path.cwd()


def load(name):
    spec = importlib.util.spec_from_file_location(name, root / 'scripts/docker-delivery' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rot = load('rotate-local-tls')
cron = load('renewal-cron')
foreign = 'MAILTO=""\n12 4 * * * /usr/bin/true\n# user comment\n'
added = cron.edit(foreign, cron.block())
assert cron.edit(added, cron.block()) == added and cron.edit(added, '') == foreign
try:
    cron.edit(foreign + cron.BEGIN + '\n', cron.block())
except RuntimeError:
    pass
else:
    raise AssertionError('unterminated marker was accepted')

cutoff = dt.datetime(2026, 12, 1, 12, tzinfo=dt.timezone.utc)
instant = cutoff - dt.timedelta(seconds=1)


class Clock(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return instant


clock = SimpleNamespace(datetime=Clock, timezone=dt.timezone, timedelta=dt.timedelta)
expiry = {'earliest-leaf': cutoff + dt.timedelta(days=7), 'Witness': cutoff + dt.timedelta(days=20)}
with (patch.object(rot, 'PENDING', Path('/nonexistent-aprime-policy-pending')),
      patch.object(rot, 'dt', clock),
      patch.object(rot, 'contour', return_value={'operator.json': {}}),
      patch.object(rot, 'expiries', return_value=expiry),
      patch.object(rot, 'active_delivery', return_value=False) as active,
      patch.object(rot, 'rotate', return_value={'simulated': True}) as rotation):
    assert rot.check(30, 7)['Action'] == 'current'
    active.assert_not_called()
    rotation.assert_not_called()
    instant = cutoff
    active.return_value = True
    assert rot.check(30, 7)['Action'] == 'deferred-live-delivery'
    rotation.assert_not_called()
    active.return_value = False
    assert rot.check(30, 7)['Action'] == 'renewed'
    rotation.assert_called_once_with(30, keep_longer=True)
print('PASS earliest-leaf boundary, busy deferral, scoped cron edit')
