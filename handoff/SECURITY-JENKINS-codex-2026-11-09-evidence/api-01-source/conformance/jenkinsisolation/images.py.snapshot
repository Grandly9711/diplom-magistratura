"""Enroll locally built public fixtures by the actual imported manifest digest.

Source image/config IDs are checked before import. Docker-save is used only for
our credential-free fixture images; published images use verified OCI transport.
No digest alias points at different content and no registry lookup is attempted.
"""
import hashlib
import json
import subprocess


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def load_owned(stand, reference, expected_id):
    info = json.loads(stand.call(['docker', 'image', 'inspect', reference]))[0]
    require(info['Id'] == expected_id, 'owned fixture image changed')
    repository = 'docker.io/library/'+reference.split(':')[0]
    node = stand.name+'-control-plane'
    save = ['docker', 'image', 'save', reference]
    command = ['docker', 'exec', '-i', node, 'ctr', '--namespace', 'k8s.io', 'images', 'import', '--local',
               '--platform', 'linux/amd64', '--snapshotter', 'overlayfs', '--base-name', repository,
               '--digests', '--skip-digest-for-named', '--label', 'io.cri-containerd.image=managed', '-']
    producer = subprocess.Popen(save, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        run = subprocess.run(command, stdin=producer.stdout, capture_output=True, text=True, timeout=180, env=stand.env)
        producer.stdout.close();_, error = producer.communicate(timeout=15)
        stand.commands.extend([{'command':save, 'exit':producer.returncode},
                               {'command':command, 'exit':run.returncode, 'publicImageStderr':run.stderr}])
        require(run.returncode == 0 and producer.returncode == 0, 'owned image transport failed')
    finally:
        if producer.poll() is None:
            producer.kill();producer.wait()
    tagged = repository+':'+reference.split(':')[1]
    listing = stand.call(['docker', 'exec', node, 'ctr', '--namespace', 'k8s.io', 'images', 'list'])
    rows = [line.split() for line in listing.splitlines() if line.split() and line.split()[0] == tagged]
    require(len(rows) == 1, 'imported fixture tag not found')
    digest = rows[0][2]
    raw = stand.call(['docker', 'exec', node, 'ctr', '--namespace', 'k8s.io', 'content', 'get', digest]).encode()
    require('sha256:'+hashlib.sha256(raw).hexdigest() == digest and json.loads(raw)['config']['digest'] == expected_id,
            'imported fixture manifest/config mismatch')
    canonical = repository+'@'+digest
    stand.call(['docker', 'exec', node, 'ctr', '--namespace', 'k8s.io', 'images', 'tag', tagged, canonical])
    actual = json.loads(stand.call(['docker', 'exec', node, 'crictl', 'inspecti', canonical]))
    require(actual['status']['id'] == expected_id, 'CRI fixture content mismatch')
    stand.report['image_loads'].append({'source':reference, 'imageID':expected_id, 'qualifiedReference':canonical,
                                      'publishedRegistrySignatureClaim':False})
    return canonical
