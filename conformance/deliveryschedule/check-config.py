#!/usr/bin/env python3
"""Render and check the I2P delivery schedule with an unreachable engine socket."""

import json
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / 'scripts/docker-delivery'
ENV_FILE = PROFILE / 'profiles/i2p/delivery.env.example'
SERVICES = {
    'relay': (['2s', '/config.json'], {
        '/config.json': ('relay.json', True),
        '/source': ('relay-source-tls', True),
        '/queue': ('relay-queue-tls', True),
    }),
    'consumer': (['2s', 'run-next', '/config.json', 'outcome_attestation'], {
        '/config.json': ('follow.json', True),
        '/floor-client': ('consumer-floor-tls', True),
        '/feed': ('consumer-feed-tls', True),
        '/public': ('public', True),
        '/checkpoint': ('checkpoint', False),
    }),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def render(env_file, env):
    return subprocess.run(
        ['docker', 'compose', '--env-file', str(env_file), '-f', str(PROFILE / 'compose.yaml'),
         'config', '--format', 'json'],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=15,
    )


def verify(result):
    require(result.returncode == 0 and not result.stderr, result.stderr)
    model = json.loads(result.stdout)
    require(model['name'] == 'aprime-i2p-outcome-delivery', 'wrong I2P Compose project')
    require(set(model['services']) == set(SERVICES), 'wrong scheduled service set')
    for name, (command, mounts) in SERVICES.items():
        worker = model['services'][name]
        require(worker['command'] == command, f'wrong {name} schedule command')
        require(worker['image'] == f'aprime-v2-delivery-{name}:i2p-lab' and worker['pull_policy'] == 'never',
                f'{name} must use its local worker image')
        require(worker['user'] == '1000:1000' and worker['read_only'] is True and worker['init'] is True,
                f'{name} must use the unprivileged read-only schedule')
        require(worker['cap_drop'] == ['ALL'] and worker['security_opt'] == ['no-new-privileges:true'],
                f'{name} has unexpected capabilities')
        require(worker['network_mode'] == 'host' and worker['restart'] == 'unless-stopped',
                f'{name} has unexpected network or restart policy')
        require(not any(worker.get(key) for key in ('privileged', 'ports', 'devices', 'environment', 'build')),
                f'{name} has extra container authority')
        volumes = worker['volumes']
        actual = {v['target']: (v['source'], v.get('read_only', False)) for v in volumes}
        expected = {target: ('/srv/aprime/i2p-outcome/' + source, read_only)
                    for target, (source, read_only) in mounts.items()}
        require(len(volumes) == len(mounts) and actual == expected, f'{name} has unexpected binds')
        require(all(v['type'] == 'bind' and v.get('bind', {}).get('create_host_path') is not True for v in volumes),
                f'{name} can create a missing credential or checkpoint path')


def main():
    with tempfile.TemporaryDirectory(prefix='aprime-compose-offline-') as tmp:
        socket = Path(tmp) / 'absent.sock'
        env = dict(PATH=os.defpath, HOME=tmp, DOCKER_CONFIG=tmp, DOCKER_HOST=f'unix://{socket}')
        version = subprocess.check_output(['docker', 'compose', 'version', '--short'], env=env, text=True).strip()
        verify(render(ENV_FILE, env))
        missing = Path(tmp) / 'missing-feed.env'
        lines = ENV_FILE.read_text().splitlines()
        missing.write_text('\n'.join(line for line in lines if not line.startswith('APRIME_CONSUMER_FEED_TLS=')) + '\n')
        denied = render(missing, env)
        require(denied.returncode != 0 and not denied.stdout and 'APRIME_CONSUMER_FEED_TLS' in denied.stderr,
                'Compose did not refuse a missing I2P feed TLS mount')
        require(not socket.exists(), 'unexpected engine socket')
    print(f'PASS offline I2P schedule config (Compose {version}). Missing feed TLS mount refused.')


if __name__ == '__main__':
    main()
