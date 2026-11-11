"""Observe the real schedule watchdog on a blocked local configuration read."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

out = Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=False)
name = 'aprime-schedule-watchdog-' + uuid.uuid4().hex[:10]
commands = []


def run(argv, *, keep=True):
    p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=15)
    if keep:
        commands.append(dict(argv=argv, exitCode=p.returncode, output=p.stdout))
    assert p.returncode == 0, (argv, p.stdout)
    return p.stdout


with tempfile.TemporaryDirectory(prefix='blocked-worker-', dir=out) as tmp:
    pipe = Path(tmp) / 'config.json'
    os.mkfifo(pipe, 0o600)
    run(['docker', 'run', '-d', '--name', name, '--pull=never', '--network', 'none', '--read-only',
         '--cap-drop=ALL', '--security-opt', 'no-new-privileges', '--init', '--user',
         f'{os.getuid()}:{os.getgid()}', '--mount', f'type=bind,src={pipe},dst=/config.json,readonly',
         'aprime-v2-delivery-relay:schedule-smoke-20261111', '1s', '/config.json'])
    try:
        deadline = time.monotonic() + 65
        while True:
            logs = run(['docker', 'logs', name], keep=False)
            events = [json.loads(line) for line in logs.splitlines() if line.startswith('{')]
            if any(e['Stage'] == 'schedule-started' and e['Invocation'] == 2 for e in events):
                break
            assert time.monotonic() < deadline, logs
            time.sleep(0.5)
        started, expired, following = events[:3]
        assert expired['Stage'] == 'schedule-exited' and expired['Invocation'] == 1
        assert expired['TimedOut'] is True and expired['ExitCode'] == -1
        time_to_kill = (dt.datetime.fromisoformat(expired['At']) - dt.datetime.fromisoformat(started['At'])).total_seconds()
        delay = (dt.datetime.fromisoformat(following['At']) - dt.datetime.fromisoformat(expired['At'])).total_seconds()
        assert 49 <= time_to_kill <= 55 and delay >= 0.95, events
        run(['docker', 'stop', '--time', '10', name])
        exit_code = int(run(['docker', 'inspect', '--format', '{{.State.ExitCode}}', name]).strip())
        assert exit_code == 0
        (out / 'worker.log').write_text(run(['docker', 'logs', name], keep=False))
    finally:
        run(['docker', 'rm', '-f', name])
(out / 'report.json').write_text(json.dumps(dict(commands=commands, watchdogElapsedSeconds=time_to_kill,
    nextStartDelaySeconds=delay, schedulerExitCode=exit_code), indent=2) + '\n')
print('PASS blocked worker deadline and clean schedule stop', flush=True)
