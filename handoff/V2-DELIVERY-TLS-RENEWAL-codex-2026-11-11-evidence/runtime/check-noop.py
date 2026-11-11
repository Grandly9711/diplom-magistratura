import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

root = Path.cwd()
out = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location('rotation', root / 'scripts/docker-delivery/rotate-local-tls.py')
rot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rot)
local = rot.local
meta = rot.configured(rot.STATE)['operator.json']


def state():
    return dict(snapshot=rot.snapshot(meta),
                files={rel: hashlib.sha256((rot.STATE / rel).read_bytes()).hexdigest()
                       for rel in sorted(rot.TLS_FILES)},
                workers={role: local.worker_id(role) for role in ('relay', 'consumer')},
                generations=sorted(p.name for p in (rot.STATE / 'tls-rotations').iterdir()))


before = state()
p = subprocess.run([sys.executable, '-I', '-B', 'scripts/docker-delivery/rotate-local-tls.py',
                    'check', '--days', '30', '--renew-before-days', '7'],
                   capture_output=True, text=True, timeout=30, check=True)
result = json.loads(p.stdout)
assert result['Action'] == 'current' and 'Rotation' not in result and result['CheckedAt'] < result['RenewAt']
assert len(result['Deadlines']) == 17 and 'Witness' in result['Deadlines']
assert result['EarliestExpiry'] == min(result['Deadlines'].values())
assert state() == before and not rot.PENDING.exists()
(out / 'baseline.json').write_text(json.dumps(before, indent=2) + '\n')
(out / 'current-check.json').write_text(json.dumps(result, indent=2) + '\n')
print('PASS no-op, all deadlines read, same workers and retained state')
print(result['EarliestExpiry'], result['RenewAt'])
