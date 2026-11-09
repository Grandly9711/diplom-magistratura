#!/usr/bin/env python3
"""Verify signed platform assertions over captured owned-stand facts.

The issuer is a test-only independent key fixture, not a qualified production
publisher. Real CLI processes have public read-only inputs/network none. Actual
SA recreation must invalidate the old assertion under fresh independent pins.
Production v2 dispatch stays closed; no user cluster or credentials are accepted.
"""
import argparse
import base64
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
PROPOSAL = ROOT / 'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09'
spec = importlib.util.spec_from_file_location('qualification_owned_candidate', PROPOSAL / 'probe_live.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
GO = probe.GO


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def projection(value):
    """Keep policy content/identity; exclude volatile API bookkeeping/status."""
    meta = value.get('metadata', {})
    out = {'apiVersion': value['apiVersion'], 'kind': value['kind'], 'metadata': {
        k: meta[k] for k in ('name', 'namespace', 'uid', 'generation', 'labels') if k in meta}}
    for key in ('spec', 'data', 'rules', 'subjects', 'roleRef', 'aggregationRule', 'automountServiceAccountToken'):
        if key in value:
            out[key] = value[key]
    return out


def facts(stand, out, report):
    def get(*args):
        return json.loads(stand.kube('get', *args, '-o', 'json'))
    namespace = get('namespace', 'aprime-pod-v2')
    sa = get('serviceaccount', 'app-runtime', '-n', 'aprime-pod-v2')
    system = get('namespace', 'kube-system')
    node = get('nodes')['items'][0]
    policies = {name: get('validatingadmissionpolicy', name) for name in ('candidate-deployment-v2', 'candidate-pod-v2')}
    bindings = {name: get('validatingadmissionpolicybinding', name) for name in policies}
    param = get('configmap', 'candidate-policy', '-n', 'aprime-pod-v2')
    quota = get('resourcequota', 'one-candidate', '-n', 'aprime-pod-v2')
    network = get('networkpolicy', '-n', 'aprime-pod-v2')['items']
    rbac = {kind: get(kind, '--all-namespaces')['items'] for kind in ('roles', 'rolebindings', 'clusterroles', 'clusterrolebindings')}
    runtime = {name: stand.call(['docker', 'exec', stand.name + '-control-plane', 'cat', path]) for name, path in (
        ('containerd', '/etc/containerd/config.toml'), ('kubelet', '/var/lib/kubelet/config.yaml'))}
    # Authenticate the actual endpoint with its explicit CA before pinning SPKI.
    host = stand.endpoint.removeprefix('https://').rsplit(':', 1)[0]
    trust = ssl.create_default_context(cafile=str(stand.ca))
    trust.minimum_version = ssl.TLSVersion.TLSv1_3
    with socket.create_connection((host, 6443), timeout=10) as connection:
        with trust.wrap_socket(connection, server_hostname=host) as channel:
            certificate = channel.getpeercert(binary_form=True)
    openssl = ['docker', 'run', '-i', '--rm', '--pull=never', '--network', 'none', '--read-only', '--cap-drop=ALL',
               '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}', GO, 'openssl']
    pem = subprocess.run(openssl + ['x509', '-inform', 'DER', '-pubkey', '-noout'], input=certificate, capture_output=True, timeout=10)
    require(pem.returncode == 0, 'actual API certificate refused')
    spki = subprocess.run(openssl + ['pkey', '-pubin', '-outform', 'DER'], input=pem.stdout, capture_output=True, timeout=10)
    require(spki.returncode == 0, 'actual API SPKI refused')
    body = json.loads(base64.b64decode(json.loads((out / 'requests/requests.json').read_text())['allowed']['Body']))
    image = body['spec']['template']['spec']['containers'][0]['image']
    public = {'namespace': projection(namespace), 'serviceAccount': projection(sa), 'nodeInfo': node['status']['nodeInfo'],
        'admission': {name: [projection(policies[name]), projection(bindings[name]), projection(param), projection(namespace)] for name in policies},
        'network': [projection(p) for p in network], 'quota': projection(quota),
        'rbac': {k: [projection(p) for p in values] for k, values in rbac.items()},
        'runtimeConfig': runtime, 'apiCertificateDER': base64.b64encode(certificate).decode()}
    (out / 'public-facts.json').write_bytes(encoded(public))
    evidence = {k: report[k] for k in ('contract', 'api', 'actualPod', 'runtime', 'health')}
    (out / 'candidate-evidence.json').write_bytes(encoded(evidence))
    value = {'profile': 'aprime/deployment-template-bytes/v2',
        'schemaDigest': digest((PROPOSAL / 'profile.schema.json').read_bytes()), 'policyVersion': 'running-pod-reference-1',
        'target': {'clusterIdentity': digest(encoded([stand.endpoint, digest(stand.ca.read_bytes()), system['metadata']['uid']])),
            'endpointDigest': digest(stand.endpoint.encode()), 'caDigest': digest(stand.ca.read_bytes()), 'leafSPKIDigest': digest(spki.stdout),
            'namespace': 'aprime-pod-v2', 'namespaceUID': namespace['metadata']['uid'], 'deployment': 'app', 'container': 'app',
            'ownerAnnotation': 'example.invalid/owner', 'ownerRef': 'candidate-owner', 'serviceAccount': 'app-runtime',
            'serviceAccountUID': sa['metadata']['uid'], 'image': image, 'artifactDigest': image.split('@')[1]},
        'platform': {'kubernetesVersion': stand.report['server_version']['gitVersion'], 'runtimeName': 'containerd',
            'runtimeVersion': node['status']['nodeInfo']['containerRuntimeVersion'], 'cniName': 'cilium', 'cniVersion': '1.20.4',
            'psaLevel': namespace['metadata']['labels']['pod-security.kubernetes.io/enforce'],
            'psaVersion': namespace['metadata']['labels']['pod-security.kubernetes.io/enforce-version'],
            'deploymentAdmissionDigest': digest(encoded(public['admission']['candidate-deployment-v2'])),
            'podAdmissionDigest': digest(encoded(public['admission']['candidate-pod-v2'])),
            'networkPolicyDigest': digest(encoded(public['network'])), 'quotaDigest': digest(encoded(public['quota'])),
            'serviceAccountPolicyDigest': digest(encoded([public['serviceAccount'], public['rbac']])),
            'runtimePolicyDigest': digest(encoded([public['nodeInfo'], runtime])), 'evidenceDigest': digest(encoded(evidence))}}
    (out / 'qualification-spec.json').write_bytes(encoded(value))
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--kind-subnet', required=True)
    args = parser.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    def pins():
        paths = [p for name in ('cmd', 'internal', 'conformance/platformqualification') for p in (ROOT / name).rglob('*')
                 if p.is_file() and '__pycache__' not in p.parts]
        paths += [PROPOSAL / name for name in ('probe.py', 'probe_live.py', 'profile.schema.json')]
        paths += [ROOT / 'conformance/jenkinsisolation' / name for name in ('stand.py', 'api.py', 'images.py', 'profiles.py', 'preparation.json')]
        paths += [ROOT / 'conformance/observation/kind_stand.py', ROOT / 'k8s/jenkins/admission.json', ROOT / 'go.mod', ROOT / 'go.sum', args.kind.resolve(), args.kubectl.resolve(), args.cilium_manifest.resolve()]
        return {str(p.resolve()): digest(p.read_bytes()) for p in sorted(set(paths))}
    report = {'passed': False, 'cleanup': False, 'sourceDigests': pins(), 'v2DispatchEnabled': False,
        'issuer': 'test-only in-memory Ed25519 root; no production publisher/floor claim', 'processes': []}
    start = time.monotonic()
    try:
        private = ROOT / 'tmp/security-runs'; private.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(private.stat().st_mode & 0o777 == 0o700, 'private runtime root required')
        with tempfile.TemporaryDirectory(prefix='platform-qualification-', dir=private) as tmp:
            binary = Path(tmp) / 'binary'; binary.mkdir()
            common = ['docker', 'run', '--rm', '--pull=never', '--network', 'none', '--read-only', '--cap-drop=ALL',
                '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}']
            build = common + ['--tmpfs', '/tmp:rw,exec,mode=1777', '--mount', f'type=bind,src={ROOT},dst=/src,readonly',
                '--mount', f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly',
                '--mount', f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache', '--mount', f'type=bind,src={binary},dst=/binary', '--workdir', '/src']
            for env in ('GOTOOLCHAIN=local', 'GOPROXY=off', 'GOSUMDB=off', 'GOMODCACHE=/modules', 'GOCACHE=/cache', 'CGO_ENABLED=0'):
                build += ['--env', env]
            report['builds'] = []
            report['binaryDigests'] = {}
            for name, package in [('platform-verify', './cmd/aprime-platform-verify'), ('fixture', './conformance/platformqualification/fixture')]:
                command = build + [GO, 'go', 'build', '-trimpath', '-buildvcs=false', '-o', '/binary/' + name, package]
                run = subprocess.run(command, capture_output=True, text=True, timeout=90)
                report['builds'].append({'command': command, 'exit': run.returncode, 'stderr': run.stderr})
                require(run.returncode == 0, 'native build failed')
                report['binaryDigests'][name] = digest((binary / name).read_bytes())
            runtime = common + ['--mount', f'type=bind,src={binary},dst=/binary,readonly', '--mount', f'type=bind,src={out},dst=/public']
            stand = probe.owned.Stand(Path(tmp) / 'cluster/kind', args.kind, args.kubectl, args.kind_subnet, args.cilium_manifest, args.oci_directory)
            try:
                stand.up(); probe.qualify(stand, out, report)
                captured = facts(stand, out, report)
                command = runtime + [GO, '/binary/fixture', '/public/qualification-spec.json', '/public/signed']
                run = subprocess.run(command, capture_output=True, text=True, timeout=30)
                report['issuerProcess'] = {'exit': run.returncode, 'stdout': run.stdout, 'stderr': run.stderr}
                require(run.returncode == 0, 'issuer fixture failed')
                cases = json.loads((out / 'signed/cases.json').read_text())
                # CLI gets only public read-only files, no cache, source or test admin mount.
                run_cli = common + ['--mount', f'type=bind,src={binary},dst=/binary,readonly', '--mount', f'type=bind,src={out}/signed,dst=/public,readonly', GO, '/binary/platform-verify']
                def verify(name, config, envelope, error):
                    command = run_cli + ['/public/' + config, '/public/' + envelope]
                    run = subprocess.run(command, capture_output=True, text=True, timeout=20)
                    report['processes'].append({'case': name, 'command': command, 'exit': run.returncode, 'stdout': run.stdout, 'stderr': run.stderr})
                    require(run.returncode == (1 if error else 0), 'CLI exit mismatch: ' + name)
                    if error: require(not run.stdout and run.stderr.strip() == error, 'CLI wrong denial cause: ' + name)
                    else:
                        result = json.loads(run.stdout)
                        expected = json.loads((out / 'signed' / config).read_text())['Expected']
                        frame = json.loads((out / 'signed' / envelope).read_text())
                        document = json.loads(base64.b64decode(frame['payload']))
                        date = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
                        require(not run.stderr and result['Profile'] == expected['Spec']['profile']
                            and result['SchemaDigest'] == expected['Spec']['schemaDigest']
                            and result['Binding'] == expected['Binding']
                            and date(result['ValidUntil']) == date(document['expiresAt'])
                            and date(document['issuedAt']) <= date(result['CheckedAt']) < date(result['ValidUntil']),
                            'CLI positive result invalid')
                for case in cases:
                    require(case['SignatureVerified'] is True, 'semantic negative lacks actual valid signature')
                    verify(case['Name'], case['Config'], case['Envelope'], case['ExpectedError'])
                old = captured['target']['serviceAccountUID']
                stand.kube('-n', 'aprime-pod-v2', 'delete', 'serviceaccount', 'app-runtime')
                stand.kube('create', '-f', '-', data=json.dumps({'apiVersion': 'v1', 'kind': 'ServiceAccount', 'metadata': {'name': 'app-runtime', 'namespace': 'aprime-pod-v2'}, 'automountServiceAccountToken': False}))
                new = json.loads(stand.kube('-n', 'aprime-pod-v2', 'get', 'serviceaccount', 'app-runtime', '-o', 'json'))['metadata']['uid']
                require(old != new, 'real SA recreation did not change UID')
                config = json.loads((out / 'signed/allowed-config.json').read_text())
                config['Expected']['Spec']['target']['serviceAccountUID'] = new
                (out / 'signed/recreated-sa-config.json').write_text(json.dumps(config))
                verify('actual-SA-recreation', 'recreated-sa-config.json', 'allowed-envelope.json', 'platform qualification: signed claims differ from enrollment')
                report.update(passed=True, serviceAccountRecreation={'oldUID': old, 'newUID': new, 'autoEnrollment': False})
            finally:
                try: stand.close()
                finally: report.update(cleanup=stand.report.get('cleaned') is True, stand=stand.report)
    except Exception as error:
        report.update(passed=False, errorType=type(error).__name__, diagnostic=str(error))
    report['sourcesUnchanged'] = report['sourceDigests'] == pins()
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    report['seconds'] = time.monotonic() - start
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('PASS: signed qualification/real CLI/actual SA recreation; v2 dispatch closed' if report['passed'] else 'FAIL: qualification or mandatory condition')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
