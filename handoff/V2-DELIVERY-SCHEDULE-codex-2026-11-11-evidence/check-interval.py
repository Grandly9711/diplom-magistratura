"""Check the observed Docker interval with a single isolated timing mutation."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

root = Path.cwd()
out = Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=False)
uid = f'{os.getuid()}:{os.getgid()}'
builder = 'sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'
original = 'aprime-v2-delivery-relay:schedule-smoke-20261111'
name = 'aprime-interval-control-' + uuid.uuid4().hex[:10]
mutant = 'aprime-v2-delivery-relay:' + name
journal = []


def run(argv, *, keep=True):
    p = subprocess.run(argv, text=True, capture_output=True, timeout=40)
    if keep:
        journal.append(dict(argv=argv, exitCode=p.returncode, stdout=p.stdout, stderr=p.stderr))
    assert p.returncode == 0, (argv, p.stdout, p.stderr)
    return p.stdout + p.stderr


def trace(label, image):
    container = name + '-' + label
    run(['docker', 'run', '-d', '--name', container, '--pull=never', '--network', 'none', '--read-only',
         '--cap-drop=ALL', '--security-opt', 'no-new-privileges', '--init', '--user', uid, image, '1s', '/absent.json'])
    try:
        deadline = time.monotonic() + 10
        while True:
            text = run(['docker', 'logs', container], keep=False)
            events = [json.loads(line) for line in text.splitlines() if line.startswith('{')]
            completed = [e for e in events if e['Stage'] == 'schedule-exited']
            if len(completed) >= 3:
                break
            assert time.monotonic() < deadline, text[-2000:]
            time.sleep(0.05)
        assert all(e['ExitCode'] == 1 for e in completed)
        (out / (label + '.log')).write_text(text)
        start = next(e for e in events if e['Stage'] == 'schedule-started' and e['Invocation'] == 2)
        finish = next(e for e in events if e['Stage'] == 'schedule-exited' and e['Invocation'] == 1)
        gap = (dt.datetime.fromisoformat(start['At']) - dt.datetime.fromisoformat(finish['At'])).total_seconds()
        return dict(image=image, firstGapSeconds=gap, intervalAccepted=gap >= 0.95)
    finally:
        run(['docker', 'stop', '--time', '10', container])
        run(['docker', 'rm', container])


def build(mutated, context):
    run(['docker', 'create', '--name', name, original, '1s', '/absent.json'])
    try:
        run(['docker', 'cp', name + ':/worker', str(context / 'aprime-pod-trust-state-delivery-relay')])
    finally:
        run(['docker', 'rm', name])
    run(['docker', 'run', '--rm', '--pull=never', '--network', 'none', '--read-only', '--cap-drop=ALL',
         '--security-opt', 'no-new-privileges', '--user', uid, '--tmpfs', '/tmp:rw,exec,mode=1777',
         '--mount', f'type=bind,src={mutated},dst=/src,readonly', '--mount', f'type=bind,src={context},dst=/out',
         '--mount', f'type=bind,src={root / "tmp/security-tools/gocache"},dst=/cache',
         '-e', 'GOCACHE=/cache', '-e', 'GOTOOLCHAIN=local', '-e', 'CGO_ENABLED=0', '-e', 'GOPROXY=off',
         '-w', '/src', builder, 'go', 'build', '-trimpath', '-buildvcs=false', '-o',
         '/out/aprime-v2-delivery-schedule', './cmd/aprime-v2-delivery-schedule'])
    run(['docker', 'build', '--network', 'none', '--pull=false', '--target', 'relay', '-t', mutant,
         '-f', str(root / 'scripts/docker-delivery/Dockerfile'), str(context)])


source_name = 'internal/aprime/bootstrap/deliveryschedule/run.go'
main_name = 'cmd/aprime-v2-delivery-schedule/main.go'
before = (root / source_name).read_bytes()
needle = b'time.After(delay)'
assert before.count(needle) == 1
after = before.replace(needle, b'time.After(time.Millisecond)')
stages = {}
try:
    stages['green'] = trace('green', original)
    with tempfile.TemporaryDirectory(prefix='interval-control-', dir=out) as temp:
        temp = Path(temp)
        copy = temp / 'src'
        context = temp / 'context'
        context.mkdir()
        for file in (source_name, main_name):
            (copy / file).parent.mkdir(parents=True)
        (copy / 'go.mod').write_text('module pipeline-tool\n\ngo 1.26\n')
        (copy / source_name).write_bytes(after)
        shutil.copyfile(root / main_name, copy / main_name)
        build(copy, context)
    try:
        stages['red'] = trace('red', mutant)
    finally:
        run(['docker', 'image', 'rm', mutant])
    stages['restoredGreen'] = trace('restored-green', original)
    assert [s['intervalAccepted'] for s in stages.values()] == [True, False, True], stages
    assert (root / source_name).read_bytes() == before
    print('PASS interval control GREEN RED restored GREEN', flush=True)
finally:
    (out / 'report.json').write_text(json.dumps(dict(stages=stages, commands=journal,
        sourceSHA256=hashlib.sha256(before).hexdigest(), mutantSHA256=hashlib.sha256(after).hexdigest()), indent=2) + '\n')
