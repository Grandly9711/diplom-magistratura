#!/usr/bin/env python3
"""Start the separate Docker operator for the enrolled local delivery contour."""

import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat

PROFILE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('local_delivery', PROFILE / 'work-local.py')
local = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local)
STATE = local.STATE
NAME = local.PROJECT + '-maintenance'
LABEL = 'aprime.delivery.maintenance'
SOCKET = Path('/var/run/docker.sock')
ENTRY = ['-I', '-B', str(PROFILE / 'renewal-loop.py')]


def require(value, text):
    if not value:
        raise RuntimeError(text)


def masks():
    """Create empty bind sources that hide DB data and the Witness private key."""
    folder = STATE / '.docker-maintenance'
    require(not folder.is_symlink(), 'unexpected maintenance directory link')
    folder.mkdir(mode=0o700, exist_ok=True)
    empty = folder / 'empty'
    require(not empty.is_symlink(), 'unexpected file mask link')
    empty.mkdir(mode=0o700, exist_ok=True)
    require(not any(empty.iterdir()), 'maintenance directory mask is not empty')
    placeholder = folder / 'empty-file'
    fd = os.open(placeholder, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_size == 0, 'unexpected file mask contents')
    finally:
        os.close(fd)
    return empty, placeholder


def main():
    require(__debug__ and os.getuid() != 0 and STATE.resolve() == STATE, 'expected the local contour operator')
    require(not any(os.getenv(k) for k in ('DOCKER_HOST', 'DOCKER_CONTEXT'))
            and local.docker('context', 'show').strip() == 'default', 'expected local Docker context')
    meta = local.read(STATE / 'operator.json')
    require(meta['project'] == local.PROJECT and meta['purpose'] == local.PURPOSE
            and re.fullmatch(r'sha256:[a-f0-9]{64}', meta['processImage']), 'unexpected local contour')
    for container in (local.SOURCE, local.FLOOR, local.FEED):
        local.owned(container)
    sock = SOCKET.stat()
    require(stat.S_ISSOCK(sock.st_mode), 'expected local Docker socket')
    existing = local.docker('ps', '-aq', '--no-trunc', '--filter', f'name=^/{NAME}$').strip()
    if existing:
        require(re.fullmatch(r'[a-f0-9]{64}', existing), 'ambiguous maintenance container')
        info = json.loads(local.docker('inspect', existing))[0]
        host = info['HostConfig']
        mounted = {m['Destination']: m for m in info['Mounts']}
        protected = (str(SOCKET), *(str(STATE / name) for name in (
            'checkpoint', 'publication', 'source-data', 'floor-data', 'publisher/root.key',
        )))
        require(info['Config']['Labels'].get(LABEL) == local.PROJECT
                and info['Config']['Cmd'] == ENTRY and info['Image'] == meta['processImage']
                and host['NetworkMode'] == 'none' and host['ReadonlyRootfs'] and not host['Privileged']
                and host['RestartPolicy']['Name'] == 'unless-stopped'
                and all(dest in mounted and not mounted[dest]['RW'] for dest in protected)
                and all(mounted[str(STATE / name)]['Source'] == str(STATE / '.docker-maintenance/empty')
                        for name in ('source-data', 'floor-data'))
                and mounted[str(STATE / 'publisher/root.key')]['Source'] == str(STATE / '.docker-maintenance/empty-file'),
                'maintenance name is already in use')
        if not info['State']['Running']:
            local.docker('start', existing)
        print(existing)
        return

    docker_cli = shutil.which('docker')
    compose_cli = local.docker(
        'info', '--format', '{{range .ClientInfo.Plugins}}{{if eq .Name "compose"}}{{.Path}}{{end}}{{end}}').strip()
    require(docker_cli and Path(compose_cli).is_absolute() and Path(compose_cli).is_file(), 'local Docker Compose is required')
    empty, placeholder = masks()
    mounts = [
        (PROFILE, PROFILE, False),
        (STATE, STATE, True),
        (SOCKET, SOCKET, False),
        (Path(docker_cli).resolve(), '/usr/local/bin/docker', False),
        (Path(compose_cli).resolve(), '/usr/local/lib/docker/cli-plugins/docker-compose', False),
        (empty, STATE / 'source-data', False),
        (empty, STATE / 'floor-data', False),
        (placeholder, STATE / 'publisher/root.key', False),
    ]
    mounts.extend((STATE / path, STATE / path, False) for path in (
        'checkpoint', 'publication', 'public', 'bin', 'delivery.env',
        'publisher/baseline.json', 'publisher/delegation.json', 'publisher/root.pem',
    ))
    args = [part for src, dest, rw in mounts for part in local.bind(src, dest, writable=rw)]
    cid = local.docker('run', '-d', '--pull=never', '--name', NAME, '--label', LABEL + '=' + local.PROJECT,
                       '--network', 'none', '--restart', 'unless-stopped', '--init', '--stop-timeout', '250',
                       '--read-only', '--cap-drop=ALL', '--security-opt', 'no-new-privileges',
                       '--user', f'{os.getuid()}:{os.getgid()}', '--group-add', str(sock.st_gid),
                       '--tmpfs', '/tmp:rw,nosuid,nodev,mode=1777',
                       '--log-driver', 'local', '--log-opt', 'max-size=5m', '--log-opt', 'max-file=2',
                       '--env', 'DOCKER_CONFIG=/tmp/aprime-docker', '--workdir', str(local.ROOT),
                       *args, '--entrypoint', '/usr/bin/python3', meta['processImage'], *ENTRY)
    print(cid.strip())


if __name__ == '__main__':
    main()
