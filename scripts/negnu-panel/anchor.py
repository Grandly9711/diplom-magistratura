#!/usr/bin/env python3
"""Verify the raw database chain against a pinned, external Ed25519 witness."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
PRIVATE = ROOT / 'private'
PUBLIC = PRIVATE / 'vault.pub'
TOOLS = ROOT / 'tools'
NAME = 'shue-live-vault'
VOLUME = 'shue-live-receipts'
ENGINE = ['docker', '--host', 'unix:///var/run/docker.sock']
LABEL = 'io.negnu.teaching'


def command(*args, data=None):
    return subprocess.run(args, input=data, capture_output=True, check=True, timeout=25).stdout


def docker(*args, data=None):
    return command(*ENGINE, *args, data=data)


def vault(action, data=None):
    return docker('exec', '-i', NAME, '/vault', action, '/receipts', data=data)


def owned():
    label = (PRIVATE / 'id').read_text().strip()
    meta = json.loads(docker('inspect', NAME))[0]
    if (meta['Config']['Labels'].get(LABEL) != label or
            meta['HostConfig']['NetworkMode'] != 'none' or
            not any(m.get('Name') == VOLUME and m['Destination'] == '/receipts' for m in meta['Mounts'])):
        raise RuntimeError('Неверный контейнер контрольных точек')
    return meta['State']['Running']


def initialize():
    """Explicit bootstrap only. Never silently create a replacement vault."""
    label = (PRIVATE / 'id').read_text().strip()
    if PUBLIC.exists() or docker('volume', 'ls', '-q', '--filter', 'name=^'+VOLUME+'$').strip():
        raise RuntimeError('Хранилище уже существует')
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        (folder/'vault').write_bytes((TOOLS/'vault').read_bytes())
        (folder/'vault').chmod(0o755)
        (folder/'Dockerfile').write_text('FROM scratch\nCOPY vault /vault\nENTRYPOINT ["/vault","idle"]\n')
        docker('build', '--network=none', '-t', 'shue-vault:local', temp)
    docker('volume', 'create', '--label', LABEL+'='+label, VOLUME)
    docker('run','-d','--name',NAME,'--label',LABEL+'='+label,'--network','none',
           '--cap-drop','ALL','--security-opt','no-new-privileges','--read-only',
           '--mount','type=volume,source='+VOLUME+',target=/receipts','shue-vault:local')
    key = vault('init')
    if len(key)!=32:
        raise RuntimeError('Ошибка регистрации ключа')
    with PUBLIC.open('xb') as f:
        f.write(key)


def verified(raw):
    return json.loads(command(TOOLS/'vault','verify',PUBLIC,data=raw))


def checkpoint(bootstrap=False):
    """Check both the previous receipt and the complete log before advancing."""
    with (PRIVATE/'anchor.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if bootstrap:
            previous = dict(entries=0, head='0'*64)
            path = PRIVATE/'audit-checkpoint.json'
            if not path.exists():
                raise RuntimeError('Требуется исходная контрольная точка')
        else:
            previous = verified(vault('latest'))
        with tempfile.NamedTemporaryFile(mode='w',dir=PRIVATE) as f:
            if not bootstrap:
                json.dump(dict(previous,valid=True),f)
                f.flush()
                path=f.name
            result = json.loads(command(TOOLS/'negnu','audit-check',PRIVATE/'audit-reader.url',path))
        if not (result['valid'] and result['checkpoint_valid']):
            raise RuntimeError('Цепочка не совпала')
        current = previous
        if result['entries']>previous['entries']:
            proposal = dict(entries=result['entries'],head=result['head'],
                            previous={k:previous[k] for k in ('entries','head')})
            current=verified(vault('put',json.dumps(proposal).encode()))
        if (current['entries'],current['head'])!=(result['entries'],result['head']) or 'signature' not in current:
            raise RuntimeError('Неверный ответ хранилища')
        return dict(result,external=current)


def main(action):
    os.umask(0o077)
    if action=='init':
        initialize()
        return checkpoint(True)
    if action=='start':
        if not owned():
            docker('start',NAME)
    elif action=='stop':
        if owned():
            docker('stop','--timeout','5',NAME)
        return {}
    elif action=='watch':
        while True:
            try:
                checkpoint()
            except Exception:
                print('Ошибка внешней сверки журнала',file=sys.stderr,flush=True)
            time.sleep(15)
    elif action!='check':
        raise RuntimeError('Ожидалась команда init, start, stop, watch или check')
    return checkpoint()


if __name__=='__main__':
    try:
        print(json.dumps(main(sys.argv[1] if len(sys.argv)>1 else 'check')))
    except Exception as error:
        print('Контрольная точка не подтверждена.',type(error).__name__,file=sys.stderr)
        if isinstance(error,subprocess.CalledProcessError) and error.stderr:
            print(error.stderr.decode(errors='replace')[-400:],file=sys.stderr)
        sys.exit(1)
