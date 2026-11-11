#!/usr/bin/env python3
"""Write a private CI client from a short-lived TokenRequest on stdin.

The operator provisions a separate observer SA/Role and public endpoint/CA.
This tool does not copy an admin kubeconfig, contact a cluster, grant authority
or verify RBAC. The API validates the token; the operator checks effective ACL
and real negative requests. Never run this in an untrusted build workspace.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import sys
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server', required=True)
    parser.add_argument('--ca-file', type=Path, required=True)
    parser.add_argument('--namespace', required=True)
    parser.add_argument('--output', type=Path, required=True, help='new private directory')
    args = parser.parse_args()
    created = False
    try:
        url = urlsplit(args.server)
        if (url.scheme != 'https' or not url.hostname or url.username or url.password or
                url.query or url.fragment or url.path not in ('', '/') or
                not re.fullmatch(r'[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?', args.namespace)):
            raise ValueError('invalid public endpoint/namespace')
        ca = args.ca_file.read_text()
        certificates = re.findall(r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', ca, re.S)
        if not certificates or re.sub(r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', '', ca, flags=re.S).strip():
            raise ValueError('CA input must contain public certificates only')
        ssl.create_default_context(cadata=ca)
        raw = sys.stdin.read(65537)
        if len(raw) > 65536:
            raise ValueError('TokenRequest too large')
        request = json.loads(raw)
        if request['apiVersion'] != 'authentication.k8s.io/v1' or request['kind'] != 'TokenRequest':
            raise ValueError('expected TokenRequest')
        status = request['status']
        expiry = dt.datetime.fromisoformat(status['expirationTimestamp'])
        lifetime = (expiry - dt.datetime.now(dt.timezone.utc)).total_seconds()
        token = status['token']
        if not 30 < lifetime <= 600 or not isinstance(token, str) or not token or len(token) > 16384 or any(c.isspace() for c in token):
            raise ValueError('token must have a bounded remaining lifetime and no whitespace')
        output = args.output.absolute()
        output.mkdir(mode=0o700, parents=False, exist_ok=False)
        created = True
        config = {'apiVersion':'v1', 'kind':'Config', 'clusters':[{'name':'ci', 'cluster':{
            'server':args.server, 'certificate-authority':'ca.crt'}}],
            'users':[{'name':'ci-observer', 'user':{'tokenFile':'token'}}],
            'contexts':[{'name':'ci-observer', 'context':{'cluster':'ci', 'user':'ci-observer', 'namespace':args.namespace}}],
            'current-context':'ci-observer'}
        for name, content in [('ca.crt', ca), ('token', token), ('client.json', json.dumps(config)+'\n')]:
            with os.fdopen(os.open(output/name, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600), 'w') as stream:
                stream.write(content)
    except (OSError, ValueError, KeyError, TypeError, ssl.SSLError):
        if created:
            shutil.rmtree(output)
        print('FAIL: private CI config refused; require a new directory, public HTTPS/CA and a 10 minute TokenRequest', file=sys.stderr)
        return 1
    print(json.dumps({'stage':'private-ci-config-written', 'namespace':args.namespace,
                      'expiresAt':status['expirationTimestamp'], 'authority':'determined by API/RBAC, not this receipt'}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
