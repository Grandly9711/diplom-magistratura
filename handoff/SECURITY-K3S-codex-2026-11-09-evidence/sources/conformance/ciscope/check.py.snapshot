#!/usr/bin/env python3
"""Qualify the legacy CI observer on an owned disposable kind API.

Only the prepared pinned Debian node image and explicit tools/subnet are used.
No ambient cluster, real user credential, build/deploy authority or NetworkPolicy
claim. Token/admin files stay in the private temporary tree and are not evidence.
Actual HTTP statuses, safe Status bodies, public metadata and cleanup are saved.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('owned_ci_kind', ROOT/'conformance/observation/kind_stand.py')
kind = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kind)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class UnexpectedAccess(RuntimeError):
    """Named oracle: an actual forbidden API returned the expected public object."""


def deployment(namespace, name):
    return {'apiVersion':'apps/v1', 'kind':'Deployment', 'metadata':{'name':name, 'namespace':namespace},
            'spec':{'replicas':0, 'selector':{'matchLabels':{'app':name}}, 'template':{
                'metadata':{'labels':{'app':name}}, 'spec':{'automountServiceAccountToken':False,
                    'containers':[{'name':'app', 'image':'example.invalid/unused@sha256:'+'1'*64}]}}}}


def qualify(stand, directory, report):
    """Exercise actual limited credentials; infrastructure errors are never 403."""
    for namespace in ('ci-demo', 'ci-other'):
        stand.kube('create', 'namespace', namespace)
        for name in ('app', 'other'):
            stand.kube('create', '-f', '-', data=json.dumps(deployment(namespace, name)))
    stand.kube('-n', 'ci-demo', 'create', 'secret', 'generic', 'probe-secret', '--from-literal=fixture=public-synthetic-value')
    stand.kube('apply', '-f', str(ROOT/'k8s/ci/observer.yaml'))
    request = stand.kube('-n', 'ci-demo', 'create', 'token', 'ci-observer', '--duration=10m', '-o', 'json')
    credential = directory/'ci-client'
    command = [sys.executable, '-I', '-B', str(ROOT/'scripts/ci-observer-config.py'), '--server', stand.endpoint,
               '--ca-file', str(directory/'pki/kube-ca.pem'), '--namespace', 'ci-demo', '--output', str(credential)]
    run = subprocess.run(command, input=request, capture_output=True, text=True, timeout=20)
    report['config_writer'] = {'command':command, 'exitCode':run.returncode}
    require(run.returncode == 0, 'private CI config writer failed')
    config = json.loads((credential/'client.json').read_text())
    require(config['users'] == [{'name':'ci-observer', 'user':{'tokenFile':'token'}}], 'unexpected embedded CI credentials')
    require(credential.stat().st_mode & 0o777 == 0o700 and all(
        p.stat().st_mode & 0o777 == 0o600 and p.stat().st_uid == os.getuid() for p in credential.iterdir()),
        'CI private file metadata failed')
    # A real client-go read also proves that relative public CA/tokenFile paths
    # resolve without copying any operator certificate/key into the CI config.
    positive = json.loads(stand.call([stand.kubectl, '--kubeconfig', str(credential/'client.json'),
                                     '-n', 'ci-demo', 'get', 'deployment', 'app', '-o', 'json']))
    require(positive['metadata']['name'] == 'app', 'client-go positive control missing')
    report['credential_profile'] = {'privateDirectoryMode':'0700', 'privateFileModes':'0600',
                                    'tokenFileOnly':True, 'writerReceipt':json.loads(run.stdout)}
    trust = ssl.create_default_context(cafile=str(credential/'ca.crt'))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=trust))
    token = (credential/'token').read_text()

    def request_api(name, method, path, expected, body=None):
        headers = {'Authorization':'Bearer '+token}
        if body is not None:
            headers['Content-Type'] = 'application/json' if method != 'PATCH' else 'application/merge-patch+json'
        call = urllib.request.Request(stand.endpoint+path, method=method, headers=headers,
                                      data=None if body is None else json.dumps(body).encode())
        try:
            with opener.open(call, timeout=10) as response:
                status, data = response.status, response.read(65537)
        except urllib.error.HTTPError as error:
            status, data = error.code, error.read(65537)
        value = json.loads(data)
        # Only actual failure Status responses or our public Deployment metadata
        # enter the packet. An unexpected secret-bearing response is never saved.
        safe = value if status == 403 and value.get('kind') == 'Status' else {'kind':value.get('kind'), 'name':value.get('metadata', {}).get('name')}
        record = {'name':name, 'method':method, 'path':path, 'status':status, 'expected':expected, 'response':safe}
        report['api'].append(record)
        if expected == 403 and status == 200 and value.get('kind') in ('Secret', 'Deployment'):
            raise UnexpectedAccess('forbidden-object-readable: '+name)
        require(status == expected and (expected != 403 or value.get('reason') == 'Forbidden'), 'real API authorization mismatch: '+name)
        return value

    own = '/apis/apps/v1/namespaces/ci-demo/deployments/app'
    request_api('own-positive', 'GET', own, 200)
    denied = [('secrets-list', 'GET', '/api/v1/namespaces/ci-demo/secrets', None),
              ('secret-get', 'GET', '/api/v1/namespaces/ci-demo/secrets/probe-secret', None),
              ('other-target-get', 'GET', '/apis/apps/v1/namespaces/ci-demo/deployments/other', None),
              ('deployment-list', 'GET', '/apis/apps/v1/namespaces/ci-demo/deployments', None),
              ('foreign-namespace-get', 'GET', '/apis/apps/v1/namespaces/ci-other/deployments/app', None),
              ('own-patch', 'PATCH', own, {'metadata':{'annotations':{'forbidden-probe':'true'}}}),
              ('foreign-patch', 'PATCH', '/apis/apps/v1/namespaces/ci-other/deployments/app', {'spec':{'replicas':1}}),
              ('rbac-create', 'POST', '/apis/rbac.authorization.k8s.io/v1/namespaces/ci-demo/roles',
               {'apiVersion':'rbac.authorization.k8s.io/v1', 'kind':'Role', 'metadata':{'name':'forbidden'}, 'rules':[]}),
              ('foreign-exec', 'POST', '/api/v1/namespaces/ci-other/pods/forbidden/exec?command=true&stdout=true', None),
              ('mint-token', 'POST', '/api/v1/namespaces/ci-demo/serviceaccounts/ci-observer/token',
               {'apiVersion':'authentication.k8s.io/v1', 'kind':'TokenRequest', 'spec':{'expirationSeconds':600}})]
    for name, method, path, body in denied:
        request_api(name, method, path, 403, body)
    after = request_api('own-positive-after-denials', 'GET', own, 200)
    require(after['metadata']['uid'] == positive['metadata']['uid'] and
            'forbidden-probe' not in after['metadata'].get('annotations', {}), 'denial mutated target')
    report['effectiveRole'] = json.loads(stand.kube('-n', 'ci-demo', 'get', 'role', 'ci-observer', '-o', 'json'))
    original = report['effectiveRole']['rules']
    report['controls'] = []
    for name, rules, path in [
        ('secret-grant', original+[{'apiGroups':[''], 'resources':['secrets'], 'verbs':['get']}], '/api/v1/namespaces/ci-demo/secrets/probe-secret'),
        ('target-name-removed', [{'apiGroups':['apps'], 'resources':['deployments'], 'verbs':['get']}], '/apis/apps/v1/namespaces/ci-demo/deployments/other')]:
        try:
            stand.kube('-n', 'ci-demo', 'patch', 'role', 'ci-observer', '--type=merge', '-p', json.dumps({'rules':rules}))
            try:
                request_api('mutant-'+name, 'GET', path, 403)
            except UnexpectedAccess as error:
                report['controls'].append({'name':name, 'detected':True, 'diagnostic':str(error)})
            else:
                raise RuntimeError('semantic RBAC mutation not detected')
        finally:
            stand.kube('-n', 'ci-demo', 'patch', 'role', 'ci-observer', '--type=merge', '-p', json.dumps({'rules':original}))
        request_api('restored-'+name, 'GET', path, 403)
        request_api('restored-positive-'+name, 'GET', own, 200)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--kind', type=Path, required=True)
    parser.add_argument('--kubectl', type=Path, required=True)
    parser.add_argument('--kind-subnet', required=True)
    args = parser.parse_args()
    output = args.output.resolve();output.mkdir(parents=True, exist_ok=False)
    inputs = [Path(__file__), ROOT/'conformance/observation/kind_stand.py', ROOT/'k8s/ci/observer.yaml', ROOT/'scripts/ci-observer-config.py']
    report = {'passed':False, 'cleanup':False, 'api':[], 'stage':'preparation', 'sourceDigests':{
        str(p.relative_to(ROOT)):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}}
    stand = None
    try:
        with tempfile.TemporaryDirectory(prefix='aprime-ci-scope-') as tmp:
            directory = Path(tmp);pki = directory/'pki';pki.mkdir(mode=0o700)
            subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                            '-out', str(pki/'observe.key')], check=True, capture_output=True, timeout=15)
            stand = kind.Stand(directory/'cluster'/'kind', args.kind, args.kubectl, args.kind_subnet, internal_endpoint=True)
            try:
                report['stage'] = 'owned-kind-up'
                stand.up(SimpleNamespace(path=pki))
                report['stage'] = 'ci-scope'
                qualify(stand, directory, report)
                report['passed'] = True
            finally:
                try:
                    stand.close()
                finally:
                    report.update(cleanup=stand.report.get('cleaned') is True, stand=stand.report)
    except Exception as error:
        # Exception text can carry kubectl config/token stdout; save only type.
        report.update(passed=False, errorType=type(error).__name__)
    report['sourcesUnchanged'] = report['sourceDigests'] == {
        str(p.relative_to(ROOT)):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print('PASS: limited CI observer and actual API denials; cleanup=True' if report['passed'] else
          'FAIL: CI scope qualification or mandatory cleanup failed', flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
