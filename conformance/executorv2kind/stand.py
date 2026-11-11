"""Owned kind/Cilium reference profile for explicit Executor v2 and exact GET.

The fixture operator owns only a newly created cluster/network. Separate CSR
principals get Create-only and exact Deployment GET-only RBAC. Signing/CA/admin
keys never enter runtime mounts. Current qualification publication is a test
operator assertion over recorded live facts, not a production issuer service.
"""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import time
import urllib.parse
import uuid

ROOT = Path(__file__).resolve().parents[2]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


owned = module('v2_kind_cilium', ROOT / 'conformance/jenkinsisolation/stand.py')
images = module('v2_kind_images', ROOT / 'conformance/jenkinsisolation/images.py')
certificates = module('v2_kind_certificates', ROOT / 'conformance/executorkind/stand.py')
proposal = module('v2_kind_security_rules', ROOT / 'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py')
MUTATE, OBSERVE = 'aprime-v2-executor', 'aprime-v2-witness'
NAMESPACE, NAME = 'test-ns', 'test-app'
OWNER = '00000000-0000-0000-0000-00000000d201'
COLLECTION = '/apis/apps/v1/namespaces/test-ns/deployments'
TARGET = COLLECTION + '/test-app'
POLICY = 'executor-v2-deployment'


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


class ScopeViolation(AssertionError):
    """A forbidden actual API Create succeeded; setup/transport errors do not count."""


def require_scope_refusal(code, status):
    if code != 403 or POLICY not in status.get('message', ''):
        raise ScopeViolation('v2-server-scope-was-bypassed: HTTP ' + str(code))


class Stand(owned.Stand):
    """Install pinned Cilium/security fixtures and record actual runtime actors.

    Bootstrap alone has admin access. Runtime certs have no privileged group.
    Every caller must close even after partial setup; no existing cluster is used.
    """
    def __init__(self, path, kind, kubectl, subnet, manifest, oci, out, *,
                 client_certificate_seconds=600, additional_audit_users=()):
        super().__init__(path, kind, kubectl, subnet, manifest, oci)
        self.out, self.clients, self.probes, self.events = out, {}, [], []
        self.client_certificate_seconds = client_certificate_seconds
        self.audit_users = (MUTATE, OBSERVE, *additional_audit_users)

    def call(self, command, data=None, timeout=90, allow_export_failure=False):
        if command[:3] == [self.kind, 'create', 'cluster']:
            # Add audit before kubeadm starts, only in this run's private config.
            config = Path(command[command.index('--config') + 1])
            value = json.loads(config.read_text())
            audit = self.path / 'runtime-audit.json'
            audit.write_text(json.dumps({'apiVersion': 'audit.k8s.io/v1', 'kind': 'Policy',
                'omitStages': ['RequestReceived'], 'rules': [
                    {'level': 'RequestResponse', 'users': self.audit_users}, {'level': 'None'}]}))
            node = value['nodes'][0]
            node['extraMounts'].append({'hostPath': str(audit), 'containerPath': '/etc/kubernetes/v2-audit/policy.json', 'readOnly': True})
            node['kubeadmConfigPatches'] = ['kind: ClusterConfiguration\napiServer:\n  extraArgs:\n'
                '    audit-policy-file: /etc/kubernetes/v2-audit/policy.json\n    audit-log-path: "-"\n'
                '  extraVolumes:\n  - name: v2-audit\n    hostPath: /etc/kubernetes/v2-audit\n'
                '    mountPath: /etc/kubernetes/v2-audit\n    readOnly: true\n    pathType: DirectoryOrCreate\n']
            config.write_text(json.dumps(value))
        return super().call(command, data, timeout, allow_export_failure)

    def up(self, pki):
        super().up()
        self.image = images.load_owned(self, 'aprime-running-pod-candidate:20261109-v2', proposal.IMAGE)
        self.server_name = urllib.parse.urlsplit(self.endpoint).hostname
        for name, user in [('mutate', MUTATE), ('observe', OBSERVE)]:
            certificates.Stand.issue(self, pki, name, user, expiration_seconds=self.client_certificate_seconds)
        self.protected = json.loads((ROOT / 'internal/aprime/adapters/executorcodec/testdata/create-v2.json').read_text())
        self.protected['metadata'].update(name=NAME, namespace=NAMESPACE, annotations={'example.invalid/owner': OWNER})
        self.protected['spec']['selector']['matchLabels'] = {'app': NAME}
        self.protected['spec']['template']['metadata']['labels'] = {'app': NAME}
        self.protected['spec']['template']['spec']['containers'][0]['image'] = self.image
        items = [{'apiVersion': 'v1', 'kind': 'Namespace', 'metadata': {'name': NAMESPACE, 'labels': {
            'pipeline-tool.example/candidate-profile': 'running-v2', 'pod-security.kubernetes.io/enforce': 'restricted',
            'pod-security.kubernetes.io/enforce-version': 'v1.37'}}},
            {'apiVersion': 'v1', 'kind': 'Namespace', 'metadata': {'name': 'other-ns'}},
            {'apiVersion': 'v1', 'kind': 'ServiceAccount', 'metadata': {'name': 'app-runtime', 'namespace': NAMESPACE}, 'automountServiceAccountToken': False},
            {'apiVersion': 'v1', 'kind': 'ConfigMap', 'metadata': {'name': 'executor-v2-policy', 'namespace': NAMESPACE},
             'data': dict(proposal.profiles.TARGET, images=self.image)},
            {'apiVersion': 'v1', 'kind': 'ResourceQuota', 'metadata': {'name': 'one-workload', 'namespace': NAMESPACE}, 'spec': {'hard': {'pods': '1'}}},
            {'apiVersion': 'networking.k8s.io/v1', 'kind': 'NetworkPolicy', 'metadata': {'name': 'default-deny', 'namespace': NAMESPACE},
             'spec': {'podSelector': {}, 'policyTypes': ['Ingress', 'Egress'], 'ingress': [], 'egress': []}}]
        for name, user, rules in [('mutate', MUTATE, [{'apiGroups': ['apps'], 'resources': ['deployments'], 'verbs': ['create']}]),
            ('observe', OBSERVE, [{'apiGroups': ['apps'], 'resources': ['deployments'], 'resourceNames': [NAME], 'verbs': ['get']}])]:
            items += [{'apiVersion': 'rbac.authorization.k8s.io/v1', 'kind': 'Role', 'metadata': {'name': name, 'namespace': NAMESPACE}, 'rules': rules}, self.role_binding(name, user)]
        self.kube('apply', '-f', '-', data=json.dumps({'apiVersion': 'v1', 'kind': 'List', 'items': items}))
        self.policy = proposal.policies()
        for item in self.policy['items']:
            item['metadata']['name'] = item['metadata']['name'].replace('candidate-', 'executor-v2-').removesuffix('-v2')
            if item['kind'] == 'ValidatingAdmissionPolicyBinding':
                item['spec']['policyName'] = item['metadata']['name']
                item['spec']['paramRef'].update(name='executor-v2-policy', namespace=NAMESPACE)
            else:
                for rule in item['spec']['validations']:
                    rule['expression'] = rule['expression'].replace("object.metadata.name == 'app'", "object.metadata.name == 'test-app'")
                    rule['expression'] = rule['expression'].replace("object.metadata.name.startsWith('app-')", "object.metadata.name.startsWith('test-app-')")
                    rule['expression'] = rule['expression'].replace('candidate-owner', OWNER)
        (self.out / 'applied-admission.json').write_text(json.dumps(self.policy, indent=2) + '\n')
        # With only RBAC, names cannot restrict Create. Exercise that same oracle
        # before installing the new scope/security bindings, without persistence.
        foreign = copy.deepcopy(self.protected)
        foreign['metadata']['name'] = 'foreign'
        code, status = self.request('mutate', 'POST', COLLECTION + '?dryRun=All', foreign)
        assert code == 201, (code, status)
        try:
            require_scope_refusal(code, status)
        except ScopeViolation as error:
            self.report['scopeRemovalRED'] = {'detected': True, 'diagnostic': str(error), 'dryRun': True}
        else:
            raise RuntimeError('scope control did not expose actual forbidden Create')
        self.kube('apply', '-f', '-', data=json.dumps(self.policy))
        deadline = time.monotonic() + 10
        while True:
            code, status = self.request('mutate', 'POST', COLLECTION + '?dryRun=All', foreign)
            if code == 403 and POLICY in status.get('message', ''):
                break
            assert code == 201 and time.monotonic() < deadline, (code, status)
            time.sleep(.05)
        require_scope_refusal(code, status)
        assert self.request('mutate', 'POST', COLLECTION + '?dryRun=All', self.protected)[0] == 201
        self.profile_oracles()
        self.rbac_oracles()
        self.capture_identity(pki)
        for item in self.policy['items']:
            if item['kind'] == 'ValidatingAdmissionPolicy':
                actual = json.loads(self.kube('get', 'validatingadmissionpolicy', item['metadata']['name'], '-o', 'json'))
                assert not actual.get('status', {}).get('typeChecking', {}).get('expressionWarnings'), actual.get('status')

    role_binding = staticmethod(certificates.Stand.role_binding)
    request = certificates.Stand.request
    absent = certificates.Stand.absent

    def capture_identity(self, pki, *, mutator='mutate'):
        with socket.create_connection((self.server_name, 6443), timeout=10) as connection:
            with self.clients['observe'].wrap_socket(connection, server_hostname=self.server_name) as channel:
                certificate = channel.getpeercert(binary_form=True)
        path = pki / 'v2-api-leaf.der'
        path.write_bytes(certificate)
        public = self.call(['openssl', 'x509', '-inform', 'DER', '-in', str(path), '-pubkey', '-noout'])
        path = pki / 'v2-api-public.pem'
        path.write_text(public)
        spki = subprocess.run(['openssl', 'pkey', '-pubin', '-in', str(path), '-outform', 'DER'], check=True, capture_output=True).stdout
        self.pin = digest(spki)
        der = subprocess.run(['openssl', 'x509', '-in', str(pki / (mutator + '.pem')), '-outform', 'DER'], check=True, capture_output=True).stdout
        self.credential = digest(der)
        self.registration = dict(endpoint=self.endpoint, endpointDigest=digest(self.endpoint.encode()), caDigest=digest(self.ca.read_bytes()),
            leafSPKIDigest=self.pin, kubeSystemUID=json.loads(self.kube('get', 'namespace', 'kube-system', '-o', 'json'))['metadata']['uid'])
        self.identity = digest(json.dumps(self.registration, sort_keys=True, separators=(',', ':')).encode())
        self.report['registration'] = dict(self.registration, identityDigest=self.identity, mutateCredentialDigest=self.credential)

    def rbac_oracles(self):
        for who, method, path, body in [('observe', 'POST', COLLECTION + '?dryRun=All', self.protected),
            ('observe', 'GET', COLLECTION, None), ('observe', 'GET', COLLECTION + '/foreign', None),
            ('observe', 'GET', '/api/v1/namespaces/test-ns/secrets/forbidden', None),
            ('observe', 'PATCH', TARGET, {}), ('observe', 'DELETE', TARGET, None),
            ('mutate', 'GET', TARGET, None), ('mutate', 'PATCH', TARGET, {}), ('mutate', 'DELETE', TARGET, None),
            ('mutate', 'POST', '/api/v1/namespaces/test-ns/pods?dryRun=All', {'apiVersion': 'v1', 'kind': 'Pod', 'metadata': {'name': 'forbidden'}}),
            ('mutate', 'POST', '/apis/apps/v1/namespaces/other-ns/deployments?dryRun=All', self.protected),
            ('mutate', 'GET', '/api/v1/namespaces/test-ns/secrets/forbidden', None)]:
            code, status = self.request(who, method, path, body)
            assert code == 403 and 'cannot ' in status.get('message', ''), (who, path, code, status)
        assert self.request('observe', 'GET', TARGET)[0] == 404

    def profile_oracles(self):
        """Valid hostile API bodies must hit this exact security/scope policy."""
        for fault in ('token', 'serviceaccount', 'capability', 'command', 'environment', 'volume', 'image', 'resources', 'replicas'):
            body = copy.deepcopy(self.protected)
            pod = body['spec']['template']['spec']
            container = pod['containers'][0]
            if fault == 'token':
                pod['automountServiceAccountToken'] = True
            elif fault == 'serviceaccount':
                pod['serviceAccountName'] = 'foreign'
            elif fault == 'capability':
                container['securityContext']['capabilities']['add'] = ['NET_ADMIN']
            elif fault == 'command':
                container['command'] = ['/ci-probe']
            elif fault == 'environment':
                container['env'] = [{'name': 'BAD', 'value': 'bad'}]
            elif fault == 'volume':
                pod['volumes'] = [{'name': 'bad', 'emptyDir': {'sizeLimit': '16Mi'}}]
            elif fault == 'image':
                container['image'] = 'registry.invalid/foreign@' + self.image.split('@')[1]
            elif fault == 'resources':
                container['resources']['limits']['memory'] = '128Mi'
            else:
                body['spec']['replicas'] = 2
            code, status = self.request('mutate', 'POST', COLLECTION + '?dryRun=All', body)
            require_scope_refusal(code, status)

    def binding_barrier(self, bound):
        """Observe admission watch convergence using only a foreign dry-run.

        Only actual201 or this exact policy's403 is transitional. No workload
        mutation is retried, and other failure causes abort the fixture.
        """
        foreign = copy.deepcopy(self.protected)
        foreign['metadata']['name'] = 'foreign'
        deadline = time.monotonic() + 5
        while True:
            code, status = self.request('mutate', 'POST', COLLECTION + '?dryRun=All', foreign)
            if code == 403:
                require_scope_refusal(code, status)
            else:
                assert code == 201, (code, status)
            if (code == 403) == bound:
                return
            assert time.monotonic() < deadline, 'actual admission binding watch did not converge'
            time.sleep(.05)

    def audit(self):
        pods = json.loads(self.kube('-n', 'kube-system', 'get', 'pods', '-l', 'component=kube-apiserver', '-o', 'json'))
        text = self.kube('-n', 'kube-system', 'logs', pods['items'][0]['metadata']['name'])
        self.events = []
        for line in text.splitlines():
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if value.get('user', {}).get('username') in self.audit_users and value.get('stage') == 'ResponseComplete':
                self.events.append(value)
        return self.events

    def close(self):
        try:
            super().close()
        finally:
            self.report.update(probes=self.probes, auditEvents=self.events)
            (self.out / 'kind-report.json').write_text(json.dumps(self.report, indent=2) + '\n')


class DataBackedStand(Stand):
    """Keep the owned kind node's large /var on an explicit host data path."""

    def __init__(self, *args, node_storage, owner_label, **kwargs):
        super().__init__(*args, **kwargs)
        self.node_storage = node_storage
        self.owner_label = owner_label

    def seed_node_storage(self, image):
        storage = self.node_storage
        storage.mkdir(mode=0o755)
        seed = self.name + '-seed-' + uuid.uuid4().hex[:8]
        # Docker populates the empty named volume from the cached node image.
        # Its device is the directory later mounted directly by kind.
        self.call(['docker', 'volume', 'create', '--label', self.owner_label, '--driver', 'local',
                   '--opt', 'type=none', '--opt', 'o=bind', '--opt', 'device=' + str(storage), seed])
        volume = json.loads(self.call(['docker', 'volume', 'inspect', seed]))[0]
        label, owner = self.owner_label.split('=', 1)
        if volume['Options']['device'] != str(storage) or volume['Labels'].get(label) != owner:
            raise RuntimeError('unexpected kind seed volume')
        try:
            container = self.call(['docker', 'create', '--pull=never', '--name', seed, '--label', self.owner_label,
                                   '--network', 'none', '--mount', f'type=volume,src={seed},dst=/var',
                                   '--entrypoint', '/bin/true', image]).strip()
            self.call(['docker', 'rm', container])
        finally:
            self.call(['docker', 'volume', 'rm', seed])
        if not (storage / 'lib' / 'containerd').is_dir():
            raise RuntimeError('kind image did not initialize its node storage')

    def call(self, command, data=None, timeout=90, allow_export_failure=False):
        if command[:3] == [self.kind, 'create', 'cluster']:
            self.seed_node_storage(command[command.index('--image') + 1])
            path = Path(command[command.index('--config') + 1])
            config = json.loads(path.read_bytes())
            config['nodes'][0]['extraMounts'].append(dict(hostPath=str(self.node_storage), containerPath='/var'))
            path.write_text(json.dumps(config))
        return super().call(command, data, timeout, allow_export_failure)
