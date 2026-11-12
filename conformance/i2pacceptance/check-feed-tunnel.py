#!/usr/bin/env python3
"""Verify the feed tunnel and run-next pins using public artifacts only."""

import argparse
import base64
import configparser
import hashlib
import ipaddress
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / 'handoff/TRANSPORT-LAB-2026-11-12/templates'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def destination(path):
    text = path.read_text(encoding='ascii').strip()
    raw = base64.b64decode(text, altchars=b'-~', validate=True)
    require(387 <= len(raw) <= 2048 and len(raw) == 387 + int.from_bytes(raw[385:387], 'big')
            and base64.b64encode(raw, altchars=b'-~').decode('ascii') == text,
            'expected a full canonical I2P Destination')
    name = base64.b32encode(hashlib.sha256(raw).digest()).decode('ascii').rstrip('=').lower() + '.b32.i2p'
    return text, name


def tunnel(path, section):
    config = configparser.ConfigParser(interpolation=None)
    with path.open() as stream:
        config.read_file(stream)
    require(not config.defaults(), 'expected a standalone tunnel section')
    return config[section]


def public_file(directory, configured_path):
    path = PurePosixPath(configured_path)
    require(path.parent == PurePosixPath('/feed') and path.name not in ('', '..'),
            'TLS public file must be in the /feed mount')
    return directory / path.name


def openssl(*args, data=None):
    result = subprocess.run(['openssl', *map(str, args)], input=data, capture_output=True, timeout=15)
    if result.returncode != 0:
        raise ValueError(f'OpenSSL {args[0]} failed')
    return result.stdout


def certificate_pins(certificate):
    der = openssl('x509', '-in', certificate, '-outform', 'DER')
    key = openssl('x509', '-inform', 'DER', '-pubkey', '-noout', data=der)
    spki = openssl('pkey', '-pubin', '-outform', 'DER', data=key)
    return digest(der), digest(spki)


def verify_certificate(certificate, ca, purpose, hostname=None):
    flags = []
    if hostname:
        san = openssl('x509', '-in', certificate, '-noout', '-ext', 'subjectAltName').decode('ascii')
        names = san.splitlines()[1:]
        require(f'DNS:{hostname}' in [name.strip() for line in names for name in line.split(',')],
                'feed certificate is missing the exact I2P DNS SAN')
        flags = ['-verify_hostname', hostname]
    else:
        usage = openssl('x509', '-in', certificate, '-noout', '-ext', 'extendedKeyUsage').decode('ascii')
        require('TLS Web Client Authentication' in usage, 'reader certificate requires clientAuth EKU')
    openssl('verify', '-no-CApath', '-no-CAstore', '-CAfile', ca, '-untrusted', certificate,
            '-purpose', purpose, *flags, certificate)


def load_config(path):
    def unique_fields(pairs):
        fields = dict(pairs)
        require(len(fields) == len(pairs) and all(value is not None for value in fields.values()),
                'duplicate or null JSON field')
        return fields

    return json.loads(path.read_bytes(), object_pairs_hook=unique_fields)


def check(args):
    backend = tunnel(args.tunnel, 'aprime-i2p-outcome-feed')
    workload = tunnel(args.workload_tunnel, 'aprime-tls')
    require(backend['type'] == 'server' and backend['host'] == '127.0.0.1' and backend.getint('port') == 8444,
            'feed tunnel must forward to 127.0.0.1:8444')
    require(backend['keys'] and workload['keys'] and backend['keys'] != workload['keys'],
            'feed and workload tunnels reuse an i2pd key file')
    exported, name = destination(args.feed_destination)
    other, _ = destination(args.workload_destination)
    require(exported != other, 'feed reuses the workload Destination')

    feed = load_config(args.feed)
    follow = load_config(args.follow)
    fetch = follow['Fetch']
    reader = fetch['Feed']
    route = reader['I2P']
    consumer = fetch['Consumer']
    require(follow['Version'] == 'aprime-pod-trust-state-follow/v2'
            and fetch['Version'] == 'aprime-pod-trust-state-fetch/v2'
            and consumer['Version'] == 'aprime-pod-outcome-current/v2'
            and consumer['Verification']['Version'] == 'aprime-pod-outcome-consumer/v2'
            and reader['Profile'] == 'i2p_destination_tls'
            and not reader.get('Address') and not reader.get('Port')
            and not any(reader.get('TLS', {}).values()),
            'run-next must select the v2 I2P feed without a direct endpoint')
    require((feed['Address'], feed['Port'], feed['AuthorityPort']) == ('127.0.0.1', 8444, 443),
            'feed listener or HTTPS authority port differs from the tunnel profile')
    require(route['Destination'] == exported and route['TLS']['ServerName'] == name and feed['ServerName'] == name,
            'exported feed Destination and configured TLS names disagree')
    stream = feed['StreamID']
    require(str(uuid.UUID(stream)) == stream and stream == consumer['Verification']['Trust']['Outcome']['State']['SnapshotID'],
            'feed and run-next select different outcome streams')

    sam = route['SAMAddress']
    host, port = sam.rsplit(':', 1)
    peer = ipaddress.ip_address(host.strip('[]'))
    canonical = f'[{peer}]' if peer.version == 6 else str(peer)
    require(sam == f'{canonical}:{int(port)}' and 0 < int(port) < 65536
            and not peer.is_unspecified and not peer.is_multicast
            and not getattr(peer, 'ipv4_mapped', None) and not getattr(peer, 'scope_id', None),
            'SAM address must be an exact numeric peer')

    feed_tls, reader_tls = feed['TLS'], route['TLS']
    feed_cert = public_file(args.feed_tls_dir, feed_tls['CertificateFile'])
    reader_cert = public_file(args.reader_tls_dir, reader_tls['CertificateFile'])
    feed_ca = public_file(args.feed_tls_dir, feed_tls['CAFile'])
    reader_ca = public_file(args.reader_tls_dir, reader_tls['CAFile'])
    _, server_spki = certificate_pins(feed_cert)
    reader_der, reader_spki = certificate_pins(reader_cert)
    require(server_spki == reader_tls['LeafSPKIDigest'], 'run-next server SPKI pin differs from the feed certificate')
    require(reader_spki == feed_tls['ClientSPKIDigest'], 'feed client SPKI pin differs from the run-next certificate')
    require(reader_spki != server_spki, 'feed and reader certificates reuse the same TLS key')
    require(reader_der == route['CredentialDigest'], 'run-next credential DER digest mismatch')
    ca_digest = digest(reader_ca.read_bytes())
    require(ca_digest == route['CADigest'], 'run-next CA file digest mismatch')
    expected_route = digest('\n'.join(('aprime/i2p-destination-route/v1', '3.1', sam, exported, name, server_spki)).encode())
    require(route['RouteDigest'] == expected_route, 'run-next SAM route digest mismatch')
    verify_certificate(feed_cert, reader_ca, 'sslserver', name)
    verify_certificate(reader_cert, feed_ca, 'sslclient')
    return {
        'backend': '127.0.0.1:8444', 'serverName': name, 'streamID': stream, 'routeDigest': expected_route,
        'serverSPKI': server_spki, 'readerSPKI': reader_spki, 'readerCredentialDigest': reader_der,
        'readerCADigest': ca_digest,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tunnel', type=Path, default=TEMPLATES / 'i2pd-feed-tunnel.conf')
    parser.add_argument('--workload-tunnel', type=Path, default=TEMPLATES / 'i2pd-target-tunnel.conf')
    for arg in ('feed', 'follow', 'feed-destination', 'workload-destination', 'feed-tls-dir', 'reader-tls-dir'):
        parser.add_argument('--' + arg, type=Path, required=True)
    try:
        result = check(parser.parse_args())
    except (ValueError, KeyError, TypeError, AttributeError, OSError, configparser.Error, subprocess.TimeoutExpired) as error:
        print(f'FAIL offline I2P feed pins: {error}', file=sys.stderr)
        return 1
    print(json.dumps({'passed': True, **result, 'live': 'NOT RUN'}, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
