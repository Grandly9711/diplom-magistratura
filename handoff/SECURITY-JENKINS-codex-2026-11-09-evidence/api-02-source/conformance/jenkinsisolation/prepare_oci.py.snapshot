#!/usr/bin/env python3
"""Prepare public OCI transport without changing published platform manifests.

Registry index pins select exactly Linux/amd64. Crane runs in the cached Debian
Go container with no user credentials; local OCI reference annotations identify
the same published child digest. Layout blobs and config IDs are verified before
deterministic tar creation. No Kubernetes operation or CI credential exists here.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile

LOCK = json.loads(Path(__file__).with_name('preparation.json').read_text())
GO = 'sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    with path.open('rb') as stream:
        return 'sha256:'+hashlib.file_digest(stream, 'sha256').hexdigest()


def canonical(reference):
    name, digest = reference.split('@')
    repository = name.rsplit(':', 1)[0]
    if repository.startswith('jenkins/'):
        repository = 'docker.io/'+repository
    return repository+'@'+digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tools', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    tools = args.tools.resolve();output = args.output.resolve()
    require(sha(tools/'crane') == LOCK['crane']['binaryDigest'], 'crane binary differs from lock')
    output.mkdir(mode=0o755, parents=False, exist_ok=False)
    command = ['docker', 'run', '--rm', '--pull=never', '--network', 'host', '--read-only', '--cap-drop=ALL',
               '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
               '--tmpfs', '/tmp:mode=1777', '--mount', f'type=bind,src={tools},dst=/tools,readonly',
               '--mount', f'type=bind,src={output},dst=/output', GO, '/tools/crane']
    report = {'passed':False, 'publicImages':[], 'commands':[]}
    try:
        for item, image in zip(LOCK['oci'], LOCK['images'], strict=True):
            raw = subprocess.check_output(command+['manifest', item['indexReference']], timeout=60)
            expected = item['indexReference'].split('@')[1]
            if 'sha256:'+hashlib.sha256(raw).hexdigest() != expected and raw.endswith(b'\n'):
                raw = raw[:-1]  # CLI output terminator, not a manifest byte change.
            require('sha256:'+hashlib.sha256(raw).hexdigest() == expected, 'published index digest mismatch')
            index = json.loads(raw)
            selected = [m for m in index['manifests'] if m.get('platform', {}).get('os') == 'linux' and
                        m.get('platform', {}).get('architecture') == 'amd64']
            require(len(selected) == 1 and selected[0]['digest'] == item['platformDigest'], 'platform descriptor changed')
            (output/(item['name']+'-published-index.json')).write_bytes(raw)
            cmd = command+['pull', '--platform', 'linux/amd64', '--format=oci', item['platformReference'], '/output/'+item['name']]
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            report['commands'].append({'command':cmd, 'exitCode':run.returncode})
            require(run.returncode == 0, 'public OCI pull failed')
            layout = output/item['name']
            for blob in (layout/'blobs/sha256').iterdir():
                require(blob.is_file() and not blob.is_symlink() and sha(blob) == 'sha256:'+blob.name, 'OCI blob changed')
            root = json.loads((layout/'index.json').read_text())
            require(len(root['manifests']) == 1 and root['manifests'][0]['digest'] == item['platformDigest'], 'wrong OCI image')
            manifest = json.loads((layout/'blobs/sha256'/item['platformDigest'].split(':')[1]).read_text())
            require(manifest['config']['digest'] == image['imageID'], 'published config differs from prepared Docker image')
            root['manifests'][0]['annotations'] = {
                'org.opencontainers.image.ref.name':canonical(item['platformReference']),
                'io.containerd.image.name':canonical(item['platformReference'])}
            (layout/'index.json').write_text(json.dumps(root, separators=(',', ':')))
            archive = output/(item['name']+'.tar')
            with tarfile.open(archive, 'w', format=tarfile.USTAR_FORMAT) as tar:
                for path in sorted(layout.rglob('*')):
                    if not path.is_file():
                        continue
                    info = tar.gettarinfo(str(path), arcname=str(path.relative_to(layout)))
                    info.mtime = info.uid = info.gid = 0;info.uname = info.gname = '';info.mode = 0o644
                    with path.open('rb') as stream:
                        tar.addfile(info, stream)
            report['publicImages'].append(dict(item, canonicalReference=canonical(item['platformReference']), archiveDigest=sha(archive), imageID=image['imageID']))
            print('prepared immutable OCI '+item['name'], flush=True)
        report['passed'] = True
    finally:
        (output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
