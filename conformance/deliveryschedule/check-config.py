#!/usr/bin/env python3
"""Render both overlay schedules and publication profiles with no Docker engine."""

import json
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / 'scripts/docker-delivery'
I2P = PROFILE / 'profiles/i2p'
TOR = PROFILE / 'profiles/tor'
TOR_ENV = TOR / 'delivery.env.example'
TOR_PUBLICATION_ENV = TOR / 'publication.env.example'
TOR_PUBLICATION_COMPOSE = TOR / 'publication-compose.yaml'
I2P_ENV = I2P / 'delivery.env.example'
PUBLICATION_ENV = I2P / 'publication.env.example'
PUBLICATION_COMPOSE = I2P / 'publication-compose.yaml'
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
PUBLICATION = {
    'publisher': (['status', '/publisher/publish-until.json'], {
        '/publisher': ('publisher', True),
        '/state': ('publication', False),
    }),
    'feed': (['/feed/feed.json'], {
        '/feed': ('feed', True),
        '/state': ('publication', True),
    }),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def render(env_file, env, compose=PROFILE / 'compose.yaml', *options):
    return subprocess.run(
        ['docker', 'compose', '--env-file', str(env_file), '-f', str(compose), *options,
         'config', '--format', 'json'],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=15,
    )


def verify(result, project, base, tag, services):
    require(result.returncode == 0 and not result.stderr, result.stderr)
    model = json.loads(result.stdout)
    require(model['name'] == project, f'wrong Compose project, expected {project}')
    require(set(model['services']) == set(services), f'{project} has the wrong service set')
    for name, (command, mounts) in services.items():
        worker = model['services'][name]
        require(worker['command'] == command, f'wrong {name} schedule command')
        require(worker['image'] == f'aprime-v2-delivery-{name}:{tag}' and worker['pull_policy'] == 'never',
                f'{name} must use its local worker image')
        require(worker['user'] == '1000:1000' and worker['read_only'] is True and worker['init'] is True,
                f'{name} must use the unprivileged read-only schedule')
        require(worker['cap_drop'] == ['ALL'] and worker['security_opt'] == ['no-new-privileges:true'],
                f'{name} has unexpected capabilities')
        restart = 'no' if name == 'publisher' else 'unless-stopped'
        require(worker['network_mode'] == 'host' and worker['restart'] == restart,
                f'{name} has unexpected network or restart policy')
        require(not any(worker.get(key) for key in ('privileged', 'ports', 'devices', 'environment', 'build')),
                f'{name} has extra container authority')
        volumes = worker['volumes']
        actual = {v['target']: (v['source'], v.get('read_only', False)) for v in volumes}
        expected = {target: (base + source, read_only)
                    for target, (source, read_only) in mounts.items()}
        require(len(volumes) == len(mounts) and actual == expected, f'{name} has unexpected binds')
        require(all(v['type'] == 'bind' and v.get('bind', {}).get('create_host_path') is not True for v in volumes),
                f'{name} can create a missing credential or checkpoint path')


def main():
    with tempfile.TemporaryDirectory(prefix='aprime-compose-offline-') as tmp:
        socket = Path(tmp) / 'absent.sock'
        env = dict(PATH=os.defpath, HOME=tmp, DOCKER_CONFIG=tmp, DOCKER_HOST=f'unix://{socket}')
        version = subprocess.check_output(['docker', 'compose', 'version', '--short'], env=env, text=True).strip()
        verify(render(TOR_ENV, env), 'aprime-tor-outcome-delivery', '/srv/aprime/tor-outcome/', 'tor-lab', SERVICES)
        verify(render(I2P_ENV, env), 'aprime-i2p-outcome-delivery', '/srv/aprime/i2p-outcome/', 'i2p-lab', SERVICES)
        for overlay, template, compose in (
            ('i2p', PUBLICATION_ENV, PUBLICATION_COMPOSE),
            ('tor', TOR_PUBLICATION_ENV, TOR_PUBLICATION_COMPOSE),
        ):
            source = f'aprime-{overlay}-outcome-source'
            directory = f'/srv/aprime/{overlay}-outcome-source/'
            tag = f'{overlay}-lab'
            verify(render(template, env, compose), source, directory, tag, {'feed': PUBLICATION['feed']})
            verify(render(template, env, compose, '--profile', 'publish'), source, directory, tag, PUBLICATION)
        for template, compose, field in (
            (TOR_ENV, PROFILE / 'compose.yaml', 'APRIME_CONSUMER_FEED_TLS'),
            (TOR_ENV, PROFILE / 'compose.yaml', 'APRIME_CONSUMER_CHECKPOINT'),
            (I2P_ENV, PROFILE / 'compose.yaml', 'APRIME_CONSUMER_FEED_TLS'),
            (PUBLICATION_ENV, PUBLICATION_COMPOSE, 'APRIME_I2P_PUBLICATION'),
            (TOR_PUBLICATION_ENV, TOR_PUBLICATION_COMPOSE, 'APRIME_TOR_PUBLICATION'),
            (TOR_PUBLICATION_ENV, TOR_PUBLICATION_COMPOSE, 'APRIME_TOR_FEED'),
        ):
            missing = Path(tmp) / 'missing-bind.env'
            lines = template.read_text().splitlines()
            missing.write_text('\n'.join(line for line in lines if not line.startswith(field + '=')) + '\n')
            denied = render(missing, env, compose)
            require(denied.returncode != 0 and not denied.stdout and field in denied.stderr,
                    f'Compose did not refuse missing {field}')
        require(not socket.exists(), 'unexpected engine socket')
    print(f'PASS offline Tor and I2P schedules and publication profiles (Compose {version}).')


if __name__ == '__main__':
    main()
