#!/usr/bin/env python3
"""Exercise the offline feed checker with ephemeral X.509 test identities."""

import argparse
import base64
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

CHECK = Path(__file__).with_name('check-feed-tunnel.py')
profile = runpy.run_path(str(CHECK))
ROOT, TEMPLATES = profile['ROOT'], profile['TEMPLATES']
EXAMPLES = ROOT / 'scripts/docker-delivery/profiles/i2p'
openssl = profile['openssl']


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def issue_certificate(folder, ca_key, not_before, not_after, *args):
    result = subprocess.run(['openssl', 'ca', '-batch', '-notext', '-config', 'ca.cnf',
                             '-keyfile', ca_key.name, '-startdate', certificate_date(not_before),
                             '-enddate', certificate_date(not_after), *map(str, args)],
                            cwd=folder, capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise ValueError(f'OpenSSL fixture CA failed: {result.stderr.strip()}')


def certificate_date(at):
    return at.strftime('%Y%m%d%H%M%SZ')


def prepare_ca_config(folder):
    (folder / 'ca.cnf').write_text(
        '[ca]\ndefault_ca = fixture\n'
        '[fixture]\ndatabase = index.txt\nserial = serial\nnew_certs_dir = .\n'
        'default_md = default\npolicy = subject\nunique_subject = no\n'
        '[subject]\ncommonName = supplied\n'
        '[root]\nbasicConstraints = critical,CA:TRUE\nkeyUsage = critical,keyCertSign\n')
    (folder / 'index.txt').touch()
    (folder / 'serial').write_text('10\n')


def make_ca(folder, name, now):
    # Backdate the synthetic issuer to overlap the expired fixtures.
    cert, key, csr = (folder / f'{name}.{ext}' for ext in ('pem', 'key', 'csr'))
    openssl('req', '-new', '-newkey', 'ed25519', '-noenc', '-subj', f'/CN={name}',
            '-keyout', key, '-out', csr)
    issue_certificate(folder, key, now - timedelta(days=1), now + timedelta(days=2),
                      '-selfsign', '-extensions', 'root', '-in', csr.name, '-out', cert.name)
    return cert, key


def make_leaf_request(folder, name, extensions):
    csr, key = folder / f'{name}.csr', folder / f'{name}.key'
    ext = folder / f'{name}.ext'
    openssl('req', '-new', '-newkey', 'ed25519', '-noenc', '-subj', f'/CN={name}', '-keyout', key, '-out', csr)
    ext.write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n' + extensions)
    return csr, ext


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
    now = datetime.now(timezone.utc)
    leaf_start, leaf_end = now - timedelta(hours=3), now + timedelta(days=1)
    expired_end = now - timedelta(hours=1)
    historical_time = int((now - timedelta(hours=2)).timestamp())
    prepare_ca_config(private)
    server_ca = make_ca(private, 'test-feed-ca', now)
    client_ca = make_ca(private, 'test-reader-ca', now)
    feed_csr, feed_ext = make_leaf_request(private, 'server', f'extendedKeyUsage=serverAuth\nsubjectAltName=DNS:{name}\n')
    feed_cert = private / 'server.pem'
    feed_signing = ('-cert', server_ca[0].name, '-in', feed_csr.name, '-extfile', feed_ext.name)
    issue_certificate(private, server_ca[1], leaf_start, leaf_end, *feed_signing, '-out', feed_cert.name)
    reader_csr, reader_ext = make_leaf_request(private, 'reader', 'extendedKeyUsage=clientAuth\n')
    reader_cert = private / 'reader.pem'
    reader_signing = ('-cert', client_ca[0].name, '-in', reader_csr.name, '-extfile', reader_ext.name)
    issue_certificate(private, client_ca[1], leaf_start, leaf_end, *reader_signing, '-out', reader_cert.name)
    shutil.copyfile(feed_cert, server / 'server.pem')
    shutil.copyfile(client_ca[0], server / 'ca.pem')
    shutil.copyfile(reader_cert, client / 'reader.pem')
    shutil.copyfile(server_ca[0], client / 'ca.pem')
    server_spki = digest(openssl('pkey', '-in', private / 'server.key', '-pubout', '-outform', 'DER'))
    reader_spki = digest(openssl('pkey', '-in', private / 'reader.key', '-pubout', '-outform', 'DER'))
    reader_der = digest(openssl('x509', '-in', reader_cert, '-outform', 'DER'))

    # Keep both substitutions usable for mTLS so the Go cases isolate the
    # pinned CA bytes and reader DER rather than PEM or key-pair errors.
    replacement = folder / 'replacement-public'
    replacement.mkdir(mode=0o700)
    replacement_ca, replacement_reader = replacement / 'ca.pem', replacement / 'reader.pem'
    replacement_ca.write_bytes(server_ca[0].read_bytes() + client_ca[0].read_bytes())
    issue_certificate(private, client_ca[1], leaf_start, leaf_end,
                      *reader_signing, '-out', replacement_reader.resolve())
    profile['verify_certificate'](feed_cert, replacement_ca, 'sslserver', name)
    profile['verify_certificate'](replacement_reader, client_ca[0], 'sslclient')
    other_der, other_spki = profile['certificate_pins'](replacement_reader)
    assert other_der != reader_der and other_spki == reader_spki

    # Keep the reader key, issuer and validity window, but issue serverAuth only.
    wrong_reader_ext = private / 'reader-server-auth.ext'
    wrong_reader_ext.write_text(reader_ext.read_text().replace('clientAuth', 'serverAuth'))
    wrong_reader_eku = (replacement / 'reader-server-auth.pem').resolve()
    issue_certificate(private, client_ca[1], leaf_start, leaf_end,
                      '-cert', client_ca[0].name, '-in', reader_csr.name,
                      '-extfile', wrong_reader_ext.name, '-out', wrong_reader_eku)
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', client_ca[0],
            '-purpose', 'sslserver', wrong_reader_eku)

    # Keep the feed key, SAN, issuer and validity window, but issue clientAuth only.
    wrong_feed_ext = private / 'feed-client-auth.ext'
    wrong_feed_ext.write_text(feed_ext.read_text().replace('serverAuth', 'clientAuth'))
    wrong_feed_eku = (replacement / 'feed-client-auth.pem').resolve()
    issue_certificate(private, server_ca[1], leaf_start, leaf_end,
                      '-cert', server_ca[0].name, '-in', feed_csr.name,
                      '-extfile', wrong_feed_ext.name, '-out', wrong_feed_eku)
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', server_ca[0],
            '-purpose', 'sslclient', '-verify_hostname', name, wrong_feed_eku)

    # Reuse the feed CSR and extensions so the expired leaf keeps the name,
    # issuer, key and serverAuth. Verify its chain inside its former window.
    expired_feed = (replacement / 'expired-server.pem').resolve()
    issue_certificate(private, server_ca[1], leaf_start, expired_end, *feed_signing, '-out', expired_feed)
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', server_ca[0],
            '-attime', historical_time, '-purpose', 'sslserver',
            '-verify_hostname', name, expired_feed)
    assert profile['certificate_pins'](expired_feed)[1] == server_spki

    # Issue a leaf that starts in the future without changing the CA, SAN or key.
    future_start = now + timedelta(hours=1)
    future_feed = (replacement / 'future-server.pem').resolve()
    issue_certificate(private, server_ca[1], future_start, leaf_end, *feed_signing, '-out', future_feed)
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', server_ca[0],
            '-attime', int(future_start.timestamp()), '-purpose', 'sslserver',
            '-verify_hostname', name, future_feed)
    assert profile['certificate_pins'](future_feed)[1] == server_spki

    # Keep the regular leaf and move only the trust anchor's validity window.
    future_feed_ca = (replacement / 'future-feed-ca.pem').resolve()
    issue_certificate(private, server_ca[1], future_start, now + timedelta(days=2),
                      '-selfsign', '-extensions', 'root', '-in', 'test-feed-ca.csr', '-out', future_feed_ca)
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', future_feed_ca,
            '-attime', int(future_start.timestamp()), '-purpose', 'sslserver',
            '-verify_hostname', name, feed_cert)
    future_reader_ca = (replacement / 'future-reader-ca.pem').resolve()
    issue_certificate(private, client_ca[1], future_start, now + timedelta(days=2),
                      '-selfsign', '-extensions', 'root', '-in', 'test-reader-ca.csr', '-out', future_reader_ca)
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', future_reader_ca,
            '-attime', int(future_start.timestamp()), '-purpose', 'sslclient', reader_cert)

    # Reissue the same trust anchor with a shorter validity window. The
    # regular feed leaf must chain to it before expiry without changing keys.
    expired_feed_ca = (replacement / 'expired-feed-ca.pem').resolve()
    issue_certificate(private, server_ca[1], now - timedelta(days=1), expired_end,
                      '-selfsign', '-extensions', 'root', '-in', 'test-feed-ca.csr', '-out', expired_feed_ca)
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', expired_feed_ca,
            '-attime', historical_time, '-purpose', 'sslserver',
            '-verify_hostname', name, feed_cert)
    expired_reader_ca = (replacement / 'expired-reader-ca.pem').resolve()
    issue_certificate(private, client_ca[1], now - timedelta(days=1), expired_end,
                      '-selfsign', '-extensions', 'root', '-in', 'test-reader-ca.csr', '-out', expired_reader_ca)
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', expired_reader_ca,
            '-attime', historical_time, '-purpose', 'sslclient', reader_cert)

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

    def generate(output, reason=None):
        result = subprocess.run([*argv, '--output-dir', str(output)], capture_output=True, text=True, timeout=15)
        if reason is not None:
            assert result.returncode == 1 and not result.stdout and reason in result.stderr, result
        else:
            assert result.returncode == 0 and not result.stderr, result
            report = json.loads(result.stdout)
            assert report['passed'] and report['live'] == 'NOT RUN' and report['outputDirectory'] == str(output)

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
    wrong_name = folder / 'wrong-name'
    generate(wrong_name, 'feed certificate is missing the exact I2P DNS SAN')
    assert not wrong_name.exists()
    print('PASS generation refused wrong DNS SAN without producing files')
    shutil.copyfile(feed_cert, server / 'server.pem')
    run()

    # Simulate an already provisioned consumer and stale/missing transport pins.
    # The original expected digests were derived from independent public inputs.
    expected_feed, expected_follow = copy.deepcopy(feed), copy.deepcopy(follow)
    consumer = expected_follow['Fetch']['Consumer']
    stream = 'ba012345-0123-4123-a123-0123456789ab'
    consumer['Verification']['Trust']['Outcome']['State']['SnapshotID'] = stream
    consumer['Floor']['Sequence'] = 7
    expected_feed['StreamID'] = stream
    feed_seed, follow_seed = copy.deepcopy(feed), copy.deepcopy(expected_follow)
    del feed_seed['TLS']['ClientSPKIDigest']
    feed_seed['ServerName'] = 'unconfigured'
    seed_route = follow_seed['Fetch']['Feed']['I2P']
    seed_route['Destination'] = other
    del seed_route['CADigest']
    seed_route['CredentialDigest'] = 'stale'
    del seed_route['RouteDigest']
    seed_route['TLS']['ServerName'] = 'unconfigured'
    del seed_route['TLS']['LeafSPKIDigest']
    write_json(feed_path, feed_seed)
    write_json(follow_path, follow_seed)
    seeds = {file: file.read_bytes() for file in (feed_path, follow_path)}

    output = folder / 'generated'
    generate(output)
    files = {file.name: file.read_bytes() for file in output.iterdir()}
    assert set(files) == {'feed.json', 'follow.json'}
    assert json.loads(files['feed.json']) == expected_feed
    assert json.loads(files['follow.json']) == expected_follow
    assert output.stat().st_mode & 0o777 == 0o700
    assert all(file.stat().st_mode & 0o777 == 0o600 for file in output.iterdir())
    assert all(file.read_bytes() == content for file, content in seeds.items())
    verify = [str(output / 'feed.json') if arg == str(feed_path) else
              str(output / 'follow.json') if arg == str(follow_path) else arg for arg in argv]
    checked = subprocess.run(verify, capture_output=True, text=True, timeout=15)
    assert checked.returncode == 0 and not checked.stderr and json.loads(checked.stdout)['passed'], checked
    print('PASS generated pair passed check mode and preserved consumer enrollment and source files')

    generate(output, 'File exists')
    assert {file.name: file.read_bytes() for file in output.iterdir()} == files
    second = folder / 'generated-again'
    generate(second)
    assert {file.name: file.read_bytes() for file in second.iterdir()} == files
    print('PASS generation is reproducible and refused to overwrite the existing pair')

    failed = folder / 'failed-write'
    real_open = os.open

    def refuse_second_write(path, flags, mode):
        if path.name == 'follow.json':
            assert (failed / 'feed.json').is_file()
            raise OSError('simulated second file write failure')
        return real_open(path, flags, mode)

    with patch.object(os, 'open', side_effect=refuse_second_write):
        try:
            profile['write_pair'](failed, expected_feed, expected_follow)
        except OSError as error:
            assert str(error) == 'simulated second file write failure', error
        else:
            raise AssertionError('generation ignored the failed write')
    assert not failed.exists()
    print('PASS generation removed the partial pair after a failed write')

    refused = folder / 'refused'
    feed_destination.write_text(other + '\n')
    generate(refused, 'reuses the workload Destination')
    assert not refused.exists()
    feed_destination.write_text(exported + '\n')
    wrong = copy.deepcopy(follow_seed)
    wrong['Fetch']['Feed']['Address'] = '127.0.0.1'
    write_json(follow_path, wrong)
    generate(refused, 'without a direct endpoint')
    assert not refused.exists()
    wrong = copy.deepcopy(follow_seed)
    wrong['Fetch']['Feed']['I2P']['SAMAddress'] = 'sam.invalid:7656'
    write_json(follow_path, wrong)
    generate(refused, 'SAM address must be an exact numeric peer')
    assert not refused.exists()
    write_json(follow_path, follow_seed)
    shutil.copyfile(server_ca[0], server / 'ca.pem')
    generate(refused, 'OpenSSL verify failed')
    assert not refused.exists()
    shutil.copyfile(client_ca[0], server / 'ca.pem')
    print('PASS generation refused reused Destination, mixed profile, DNS SAM and foreign reader CA')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-dir', type=Path, help='new private scratch directory for the Go loader check')
    args = parser.parse_args()
    if args.fixture_dir is not None:
        args.fixture_dir.mkdir(mode=0o700)
        check_fixture(args.fixture_dir)
    else:
        with tempfile.TemporaryDirectory(prefix='aprime-feed-pins-') as directory:
            check_fixture(Path(directory))


if __name__ == '__main__':
    main()
