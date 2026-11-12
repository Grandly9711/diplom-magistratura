#!/usr/bin/env python3
"""Start the trusted local Docker operator for scheduled registry backups."""

import json
import os
from pathlib import Path
import re
import runpy
import shutil
import stat

PROFILE = Path(__file__).resolve().parent
backup = runpy.run_path(str(PROFILE / 'dispatch-continuity-backup.py'))
ops, local, ROOT = backup['ops'], backup['local'], backup['ROOT']
require, SCHEDULED = backup['require'], backup['SCHEDULED']
renewal = runpy.run_path(str(PROFILE / 'start-renewal-docker.py'))
NAME = ops['CONTINUITY_CONTAINER'] + '-backup'
LABEL = 'aprime.dispatch.continuity.backup'
SOCKET = Path('/var/run/docker.sock')
PYTHON = '/usr/bin/python3'
ENTRY = ['-I', '-B', str(PROFILE / 'dispatch-continuity-backup-loop.py')]


def mount_plan():
    """Expose the operator metadata read-only, the shared locks and the private backup directory."""
    docker_cli = shutil.which('docker')
    compose_cli = Path(local.docker(
        'info', '--format', '{{range .ClientInfo.Plugins}}{{if eq .Name "compose"}}{{.Path}}{{end}}{{end}}').strip())
    require(docker_cli and compose_cli.is_absolute() and compose_cli.is_file(), 'local Docker Compose is required')
    dispatch, delivery = ops['STATE'], local.STATE
    empty, placeholder = renewal['masks']()
    # The dispatch helpers load these public fixtures when the worker imports.
    probe = ROOT / 'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py'
    mounts = [
        (ROOT / 'scripts', ROOT / 'scripts', False),
        (ROOT / 'conformance', ROOT / 'conformance', False),
        (ROOT / 'sql', ROOT / 'sql', False),
        (probe, probe, False),
        (dispatch, dispatch, False),
        (delivery, delivery, False),
        (SCHEDULED, SCHEDULED, True),
        (SOCKET, SOCKET, False),
        (Path(docker_cli).resolve(), Path('/usr/local/bin/docker'), False),
        (compose_cli.resolve(), Path('/usr/local/lib/docker/cli-plugins/docker-compose'), False),
    ]
    for lock in (dispatch / '.dispatch.lock', delivery / '.maintenance.lock'):
        require(lock.is_file() and not lock.is_symlink(), 'expected an existing operator lock')
        mounts.append((lock, lock, True))
    # The directory mounts see atomic metadata updates. Hide currently present
    # PGDATA, work, and private credential directories from direct file reads.
    for state, visible in ((dispatch, set()), (delivery, {'checkpoint', 'publication', 'public', 'publisher', 'feed'})):
        mounts.extend((empty, child, False) for child in sorted(state.iterdir())
                      if child.is_dir() and child.name not in visible)
    mounts.extend((placeholder, delivery / secret, False)
                  for secret in ('publisher/root.key', 'publisher/db.key', 'feed/server.key'))
    return mounts


def main():
    require(__debug__ and os.getuid() != 0 and not any(os.getenv(key) for key in ('DOCKER_HOST','DOCKER_CONTEXT'))
            and local.docker('context', 'show').strip() == 'default', 'expected the local Docker operator')
    for directory in (ops['STATE'], local.STATE):
        backup['private_directory'](directory)
    operator = local.read(ops['operator_file']())
    require(operator['Version'] == ops['V3'], 'expected the enrolled proxy v3 profile')
    ops['installed_image'](operator)
    meta = local.read(local.STATE / 'operator.json')
    image = meta['processImage']
    require(meta['project'] == local.PROJECT and meta['purpose'] == local.PURPOSE
            and re.fullmatch(r'sha256:[a-f0-9]{64}', image), 'unexpected local delivery operator image')
    sock = SOCKET.stat()
    require(stat.S_ISSOCK(sock.st_mode), 'expected local Docker socket')
    user, group = f'{os.getuid()}:{os.getgid()}', str(sock.st_gid)
    SCHEDULED.parent.mkdir(mode=0o700, exist_ok=True)
    require(SCHEDULED.parent.resolve() == SCHEDULED.parent, 'unexpected backup parent')
    SCHEDULED.mkdir(mode=0o700, exist_ok=True)
    backup['private_directory'](SCHEDULED)
    mounts = mount_plan()
    existing = local.docker('ps', '-aq', '--no-trunc', '--filter', f'name=^/{NAME}$').strip()
    if existing:
        require(re.fullmatch(r'[a-f0-9]{64}', existing), 'ambiguous registry backup container')
        info = ops['inspect']('container', existing)
        config, host = info['Config'], info['HostConfig']
        expected = {(str(source), str(target), writable) for source, target, writable in mounts}
        actual = {(m['Source'], m['Destination'], m['RW']) for m in info['Mounts'] if m['Type'] == 'bind'}
        require(config['Labels'].get(LABEL) == local.PROJECT and info['Image'] == image
                and config['Entrypoint'] == [PYTHON] and config['Cmd'] == ENTRY
                and config['User'] == user and config['WorkingDir'] == str(ROOT)
                and host['GroupAdd'] == [group] and host['NetworkMode'] == 'none' and host['ReadonlyRootfs']
                and not host['Privileged'] and host['CapDrop'] == ['ALL'] and not host['CapAdd']
                and host['SecurityOpt'] == ['no-new-privileges'] and host['Init']
                and host['RestartPolicy']['Name'] == 'unless-stopped'
                and expected == actual and len(info['Mounts']) == len(mounts),
                'registry backup container identity or mounts changed')
        if not info['State']['Running']:
            local.docker('start', existing)
        print(existing)
        return

    binds = [part for source, target, writable in mounts for part in local.bind(source, target, writable=writable)]
    cid = local.docker('run', '-d', '--pull=never', '--name', NAME, '--label', LABEL + '=' + local.PROJECT,
                       '--network', 'none', '--restart', 'unless-stopped', '--init', '--stop-timeout', '250',
                       '--read-only', '--cap-drop=ALL', '--security-opt', 'no-new-privileges',
                       '--user', user, '--group-add', group, '--tmpfs', '/tmp:rw,nosuid,nodev,mode=1777',
                       '--log-driver', 'local', '--log-opt', 'max-size=5m', '--log-opt', 'max-file=2',
                       '--env', 'DOCKER_CONFIG=/tmp/aprime-docker', '--workdir', str(ROOT),
                       *binds, '--entrypoint', PYTHON, image, *ENTRY)
    print(cid.strip())


if __name__ == '__main__':
    main()
