#!/usr/bin/env python3
"""Exercise the offline feed checker with ephemeral X.509 test identities."""

import base64
import copy
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

CHECK = Path(__file__).with_name('check-feed-tunnel.py')
profile = runpy.run_path(str(CHECK))
ROOT, TEMPLATES = profile['ROOT'], profile['TEMPLATES']
EXAMPLES = ROOT / 'scripts/docker-delivery/profiles/i2p'
openssl = profile['openssl']


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def make_ca(folder, name):
    cert, key = folder / f'{name}.pem', folder / f'{name}.key'
    openssl('req', '-x509', '-newkey', 'ed25519', '-noenc', '-days', '2', '-subj', f'/CN={name}',
            '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign',
            '-keyout', key, '-out', cert)
    return cert, key


def make_leaf(folder, name, issuer, extensions):
    csr, key = folder / f'{name}.csr', folder / f'{name}.key'
    cert, ext = folder / f'{name}.pem', folder / f'{name}.ext'
    openssl('req', '-new', '-newkey', 'ed25519', '-noenc', '-subj', f'/CN={name}', '-keyout', key, '-out', csr)
    ext.write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n' + extensions)
    ca, ca_key = issuer
    openssl('x509', '-req', '-in', csr, '-CA', ca, '-CAkey', ca_key, '-set_serial', '1',
            '-days', '1', '-extfile', ext, '-out', cert)
    return cert


def write_json(path, value):
    path.write_text(json.dumps(value) + '\n')


def check_fixture(folder):
    feed = json.loads((EXAMPLES / 'feed.json.example').read_bytes())
    follow = json.loads((EXAMPLES / 'follow.json.example').read_bytes())
    route = follow['Fetch']['Feed']['I2P']
    exported = route['Destination']
    feed_destination = folder / 'feed.b64'
    workload_destination = folder / 'workload.b64'
    feed_destination.write_text(exported + '\n')
    raw = bytearray(base64.b64decode(exported, altchars=b'-~', validate=True))
    raw[0] ^= 1
    other = base64.b64encode(raw, altchars=b'-~').decode()
    workload_destination.write_text(other + '\n')

    private, server, client = (folder / name for name in ('pki', 'server-public', 'reader-public'))
    for directory in (private, server, client):
        directory.mkdir(mode=0o700)
    name = feed['ServerName']
    server_ca = make_ca(private, 'test-feed-ca')
    client_ca = make_ca(private, 'test-reader-ca')
    feed_cert = make_leaf(private, 'server', server_ca, f'extendedKeyUsage=serverAuth\nsubjectAltName=DNS:{name}\n')
    reader_cert = make_leaf(private, 'reader', client_ca, 'extendedKeyUsage=clientAuth\n')
    shutil.copyfile(feed_cert, server / 'server.pem')
    shutil.copyfile(client_ca[0], server / 'ca.pem')
    shutil.copyfile(reader_cert, client / 'reader.pem')
    shutil.copyfile(server_ca[0], client / 'ca.pem')
    server_spki = digest(openssl('pkey', '-in', private / 'server.key', '-pubout', '-outform', 'DER'))
    reader_spki = digest(openssl('pkey', '-in', private / 'reader.key', '-pubout', '-outform', 'DER'))
    reader_der = digest(openssl('x509', '-in', reader_cert, '-outform', 'DER'))
    feed['TLS']['ClientSPKIDigest'] = reader_spki
    route['TLS']['LeafSPKIDigest'] = server_spki
    route['CADigest'] = digest((client / 'ca.pem').read_bytes())
    route['CredentialDigest'] = reader_der
    route['RouteDigest'] = digest('\n'.join(
        ('aprime/i2p-destination-route/v1', '3.1', route['SAMAddress'], exported, name, server_spki)).encode())

    feed_path, follow_path, tunnel = (folder / name for name in ('feed.json', 'follow.json', 'feed.conf'))
    original_tunnel = (TEMPLATES / 'i2pd-feed-tunnel.conf').read_text()
    argv = [sys.executable, '-I', '-B', str(CHECK), '--tunnel', str(tunnel),
            '--feed', str(feed_path), '--follow', str(follow_path), '--feed-destination', str(feed_destination),
            '--workload-destination', str(workload_destination), '--feed-tls-dir', str(server), '--reader-tls-dir', str(client)]

    def reset():
        write_json(feed_path, feed)
        write_json(follow_path, follow)
        tunnel.write_text(original_tunnel)
        feed_destination.write_text(exported + '\n')
        shutil.copyfile(server_ca[0], client / 'ca.pem')

    def run(reason=None):
        result = subprocess.run(argv, capture_output=True, text=True, timeout=15)
        if reason is not None:
            assert result.returncode == 1 and not result.stdout and reason in result.stderr, result
            print(f'PASS refused {reason}')
        else:
            assert result.returncode == 0 and not result.stderr, result
            report = json.loads(result.stdout)
            assert report['passed'] and report['live'] == 'NOT RUN' and report['routeDigest'] == route['RouteDigest']
            print('PASS matched separate Destination, server/reader TLS pins and both certificate chains')

    reset()
    run()
    for old, new, reason in [
        ('port = 8444', 'port = 8443', 'feed tunnel must forward to 127.0.0.1:8444'),
        ('aprime-i2p-feed-destination.dat', 'aprime-lab-destination.dat', 'reuse an i2pd key file'),
    ]:
        assert original_tunnel.count(old) == 1
        tunnel.write_text(original_tunnel.replace(old, new))
        run(reason)
        reset()
    feed_destination.write_text(other + '\n')
    run('reuses the workload Destination')
    reset()
    wrong = copy.deepcopy(feed)
    wrong['TLS']['ClientSPKIDigest'] = server_spki
    write_json(feed_path, wrong)
    run('feed client SPKI pin differs')
    for section, field, value, reason in [
        ('TLS', 'ServerName', 'foreign.example.test', 'configured TLS names disagree'),
        ('TLS', 'LeafSPKIDigest', reader_spki, 'run-next server SPKI pin differs'),
        (None, 'CADigest', server_spki, 'run-next CA file digest mismatch'),
        (None, 'CredentialDigest', server_spki, 'run-next credential DER digest mismatch'),
        (None, 'RouteDigest', server_spki, 'run-next SAM route digest mismatch'),
    ]:
        reset()
        wrong = copy.deepcopy(follow)
        pin = wrong['Fetch']['Feed']['I2P']
        (pin[section] if section else pin)[field] = value
        write_json(follow_path, wrong)
        run(reason)
    reset()
    shutil.copyfile(client_ca[0], client / 'ca.pem')
    wrong = copy.deepcopy(follow)
    wrong['Fetch']['Feed']['I2P']['CADigest'] = digest((client / 'ca.pem').read_bytes())
    write_json(follow_path, wrong)
    run('OpenSSL verify failed')
    reset()
    extensions = private / 'foreign-name.ext'
    extensions.write_text('extendedKeyUsage=serverAuth\nsubjectAltName=DNS:foreign.example.test\n')
    openssl('x509', '-req', '-in', private / 'server.csr', '-CA', server_ca[0], '-CAkey', server_ca[1],
            '-set_serial', '2', '-days', '1', '-extfile', extensions, '-out', server / 'server.pem')
    run('feed certificate is missing the exact I2P DNS SAN')
    shutil.copyfile(feed_cert, server / 'server.pem')
    run()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='aprime-feed-pins-') as directory:
        check_fixture(Path(directory))
