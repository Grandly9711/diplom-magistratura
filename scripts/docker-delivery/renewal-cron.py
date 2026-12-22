#!/usr/bin/env python3
"""Install, inspect or remove this contour's two lines in the operator's crontab."""

import argparse
import os
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / 'tmp/delivery-work'
BEGIN = '# BEGIN A-PRIME LOCAL DELIVERY TLS'
END = '# END A-PRIME LOCAL DELIVERY TLS'
ENV = dict(os.environ, LC_ALL='C')


def crontab(*args, data=None):
    return subprocess.run(['/usr/bin/crontab', *args], input=data, text=True, capture_output=True,
                          env=ENV, timeout=10)


def contents():
    result = crontab('-l')
    if result.returncode == 0:
        return result.stdout
    if result.returncode == 1 and 'no crontab for ' in result.stderr:
        return ''
    raise RuntimeError(result.stderr.strip())


def block():
    script = ROOT / 'scripts/docker-delivery/rotate-local-tls.py'
    log = STATE / 'tls-renewal.log'
    if any(c in str(ROOT) for c in '%\n\r'):
        raise RuntimeError('unexpected crontab path character')
    argv = ['/usr/bin/env', '-u', 'DOCKER_HOST', '-u', 'DOCKER_CONTEXT',
            'PATH=/usr/bin:/bin', '/usr/bin/python3', '-I', '-B', str(script),
            'check', '--days', '30', '--renew-before-days', '7']
    cmd = 'umask 077; exec >/dev/null 2>&1; ' + shlex.join(argv) + ' >>' + shlex.quote(str(log)) + ' 2>&1'
    return BEGIN + '\n' + '@reboot ' + cmd + '\n' + '0 0,6,12,18 * * * ' + cmd + '\n' + END + '\n'


def bounds(text):
    lines = text.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    begins = [i for i, line in enumerate(lines) if line.rstrip('\n') == BEGIN]
    ends = [i for i, line in enumerate(lines) if line.rstrip('\n') == END]
    if not begins and not ends:
        return None
    if len(begins) != 1 or len(ends) != 1 or begins[0] >= ends[0]:
        raise RuntimeError('invalid NeGNU SHUE crontab markers')
    return offsets[begins[0]], offsets[ends[0] + 1]


def edit(before, replacement):
    pos = bounds(before)
    if pos is None:
        if not replacement:
            return before
        newline = '\n' if before and not before.endswith('\n') else ''
        return before + newline + replacement
    start, stop = pos
    return before[:start] + replacement + before[stop:]


def install_log():
    if not (STATE / 'operator.json').is_file() or STATE.resolve() != STATE:
        raise RuntimeError('expected the enrolled local contour')
    fd = os.open(STATE / 'tls-renewal.log', os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('install', 'status', 'remove'))
    action = parser.parse_args().action
    if os.getuid() == 0:
        raise RuntimeError('use the local contour operator account')
    before = contents()
    pos = bounds(before)
    if action == 'status':
        if pos is None:
            print('NeGNU SHUE TLS renewal schedule is absent')
        else:
            print(before[pos[0]:pos[1]], end='')
        return
    if action == 'install':
        install_log()
    updated = edit(before, block() if action == 'install' else '')
    if updated != before:
        if contents() != before:
            raise RuntimeError('crontab changed while preparing the update')
        result = crontab('-', data=updated)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        if contents() != updated:
            raise RuntimeError('installed crontab does not match the requested change')
    print('NeGNU SHUE TLS renewal schedule ' + ('installed' if action == 'install' else 'removed'))


if __name__ == '__main__':
    main()
