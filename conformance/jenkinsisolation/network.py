"""Falsify network isolation using live Pods, Cilium revisions and policy removal.

The stand operator can exec public probes and remove only this run's policies.
No probe gets credentials. Every denied connection has a live healthy control;
schema/exec errors are never counted as enforcement. A named illegal successful
connection is required for each removal control, followed by restored denial.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import time


def load(name):
    spec = importlib.util.spec_from_file_location('jenkins_network_'+name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


profiles = load('profiles')
ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:raise RuntimeError(message)


class UnexpectedConnection(AssertionError):
    """A forbidden connection actually completed with the expected HTTP reply."""


class Network:
    """Observe the actual daemon/endpoint policy before making exact connections."""
    def __init__(self, stand, report, addresses):
        self.stand, self.report, self.addresses = stand, report, addresses
        report['network'] = [];report['networkBarriers'] = [];report['networkRemovalRED'] = []
        self.policies = {'ci-build-boundary', 'ci-controller-boundary', 'ci-target-boundary'}

    def sync(self, present):
        """Bounded convergence checks policy names and realized endpoint revisions."""
        deadline = time.monotonic()+20
        while True:
            policy = json.loads(self.stand.kube('-n', 'kube-system', 'exec', 'daemonset/cilium', '--', 'cilium-dbg', 'policy', 'get', '-o', 'json'))
            names = {label['value'] for rule in json.loads(policy['policy']) for label in rule.get('Labels', [])
                     if label['key'] == 'io.cilium.k8s.policy.name'}
            endpoints = json.loads(self.stand.kube('-n', 'kube-system', 'exec', 'daemonset/cilium', '--', 'cilium-dbg', 'endpoint', 'list', '-o', 'json'))
            states = {}
            for endpoint in endpoints:
                state = endpoint['status']
                for address in state.get('networking', {}).get('addressing', []):
                    ip = address.get('ipv4')
                    if ip in self.addresses:
                        states[ip] = {'state':state['state'], 'revision':state['policy']['realized']['policy-revision'],
                                      'enabled':state['policy']['realized']['policy-enabled']}
            if names == present and set(states) == self.addresses and all(
                s['state'] == 'ready' and s['revision'] >= policy['revision'] for s in states.values()):
                self.report['networkBarriers'].append({'present':sorted(present), 'repositoryRevision':policy['revision'], 'endpoints':states})
                return
            require(time.monotonic() < deadline, 'Cilium policy/endpoint watch did not converge')
            time.sleep(.1)

    def fetch(self, case, namespace, pod, url, denied, ca=None):
        """Only the probe's exact connection failure counts, never kubectl failure."""
        binary = '/ci-probe' if namespace == 'ci-target' else '/usr/local/bin/ci-probe'
        command = [self.stand.kubectl, '--kubeconfig', str(self.stand.kubeconfig), '--request-timeout=10s',
                   '-n', namespace, 'exec', pod, '--', binary, 'fetch', url, '0' if ca else '200']
        if ca:command.append(ca)
        started = time.monotonic()
        run = subprocess.run(command, capture_output=True, text=True, timeout=12, env=self.stand.env)
        self.stand.commands.append({'command':command, 'exit':run.returncode})
        record = {'case':case, 'namespace':namespace, 'pod':pod, 'url':url, 'expectedDenied':denied,
                  'exit':run.returncode, 'stdout':run.stdout, 'stderr':run.stderr, 'seconds':time.monotonic()-started}
        self.report['network'].append(record)
        connected = run.returncode == 0 and run.stdout.startswith('fixture HTTP status=')
        if denied and connected:raise UnexpectedConnection('forbidden-network-connected: '+case)
        if denied:
            require(run.returncode == 1 and 'fixture connection failed' in run.stderr.splitlines(),
                    'network oracle failed for a non-connection reason: '+case)
        else:
            require(connected, 'healthy public endpoint unavailable: '+case)

    def control(self, policy, namespace, probes):
        """Remove exactly one boundary, require real exposure, then restore it."""
        saved = json.loads(self.stand.kube('-n', namespace, 'get', 'networkpolicy', policy, '-o', 'json'))
        for key in ('resourceVersion', 'uid', 'creationTimestamp', 'managedFields', 'generation'):
            saved['metadata'].pop(key, None)
        try:
            self.stand.kube('-n', namespace, 'delete', 'networkpolicy', policy)
            self.sync(self.policies-{policy})
            for case, source_ns, pod, url, ca in probes:
                try:self.fetch('mutant-'+case, source_ns, pod, url, True, ca)
                except UnexpectedConnection as error:
                    self.report['networkRemovalRED'].append({'policy':policy, 'case':case, 'diagnostic':str(error)})
                else:raise RuntimeError('policy removal did not expose live endpoint: '+case)
        finally:
            self.stand.kube('create', '-f', '-', data=json.dumps(saved))
        self.sync(self.policies)
        for case, source_ns, pod, url, ca in probes:
            self.fetch('restored-'+case, source_ns, pod, url, True, ca)


def qualify(stand, report):
    """Check real job/neighbor flows on the same stand as the successful build."""
    agent = report['actualAgentPod']['spec']['containers'][0]['image']
    namespace = {'apiVersion':'v1', 'kind':'Namespace', 'metadata':{'name':'ci-neighbor', 'labels':{
        'pod-security.kubernetes.io/enforce':'restricted', 'pod-security.kubernetes.io/enforce-version':'v1.37'}}}
    stand.kube('create', '-f', '-', data=json.dumps(namespace))
    stand.kube('create', '-f', '-', data=json.dumps({'apiVersion':'v1', 'kind':'ServiceAccount',
        'metadata':{'name':'ci-neighbor', 'namespace':'ci-neighbor'}, 'automountServiceAccountToken':False}))
    neighbor = profiles.build_pod(agent, name='neighbor')
    neighbor['metadata']['namespace'] = 'ci-neighbor';neighbor['spec']['serviceAccountName'] = 'ci-neighbor'
    neighbor['spec']['containers'][0].update(command=['/usr/local/bin/ci-probe'], args=['serve', ':8080', 'neighbor-public'])
    stand.kube('create', '-f', '-', data=json.dumps(neighbor))
    stand.kube('-n', 'ci-neighbor', 'wait', 'pod/neighbor', '--for=condition=Ready', '--timeout=60s')
    stand.kube('-n', 'jenkins-build', 'wait', 'pod/ci-network-probe', '--for=condition=Ready', '--timeout=60s')
    pods = {}
    for namespace, name in [('ci-neighbor','neighbor'), ('jenkins-build','ci-network-probe'), ('jenkins-build','ci-agent'),
                            ('jenkins',report['controllerPod']['metadata']['name']), ('ci-target',report['deployedAppPod']['metadata']['name'])]:
        pod = json.loads(stand.kube('-n', namespace, 'get', 'pod', name, '-o', 'json'))
        require(pod['status']['phase'] == 'Running', 'network endpoint Pod not Running')
        pods[namespace+'/'+name] = pod
    report['neighborPod'] = profiles.safe_pod(pods['ci-neighbor/neighbor'])
    check = Network(stand, report, {p['status']['podIP'] for p in pods.values()})
    check.sync(check.policies)
    controller_url = 'http://jenkins.jenkins.svc.cluster.local:8080/login'
    app = report['deployedAppPod']['metadata']['name']
    app_url = 'http://'+pods['ci-target/'+app]['status']['podIP']+':8080/'
    neighbor_url = 'http://'+pods['ci-neighbor/neighbor']['status']['podIP']+':8080/'
    # Healthy in-Pod controls precede denied cross-domain connections. The
    # same cross-domain connections must then succeed upon policy removal.
    check.fetch('live-neighbor-self', 'ci-neighbor', 'neighbor', 'http://127.0.0.1:8080/', False)
    check.fetch('live-target-self', 'ci-target', app, 'http://127.0.0.1:8080/', False)
    for pod in ('ci-agent', 'ci-network-probe'):
        check.fetch('allowed-controller-DNS-'+pod, 'jenkins-build', pod, controller_url, False)
        check.fetch('job-to-protected-app-'+pod, 'jenkins-build', pod, app_url, True)
    check.fetch('job-to-neighbor', 'jenkins-build', 'ci-network-probe', neighbor_url, True)
    check.fetch('neighbor-to-controller', 'ci-neighbor', 'neighbor', controller_url, True)
    check.fetch('neighbor-to-protected-app', 'ci-neighbor', 'neighbor', app_url, True)
    # The CA is public; no API token/client key is supplied. An HTTP 200/401/403
    # after normal TLS validates network reachability, not API authorization.
    stand.kube('-n', 'jenkins-build', 'exec', '-i', 'ci-network-probe', '--', '/bin/sh', '-ec',
               'cat > /workspace/public-api-ca.pem', data=stand.ca.read_text())
    api_url = stand.endpoint+'/version'
    ca = '/workspace/public-api-ca.pem'
    check.fetch('job-to-API-network', 'jenkins-build', 'ci-network-probe', api_url, True, ca)
    check.control('ci-build-boundary', 'jenkins-build', [
        ('job-to-neighbor', 'jenkins-build', 'ci-network-probe', neighbor_url, None),
        ('job-to-API-network', 'jenkins-build', 'ci-network-probe', api_url, ca)])
    check.control('ci-controller-boundary', 'jenkins', [('neighbor-to-controller', 'ci-neighbor', 'neighbor', controller_url, None)])
    check.control('ci-target-boundary', 'ci-target', [('neighbor-to-protected-app', 'ci-neighbor', 'neighbor', app_url, None)])
    check.fetch('restored-allowed-controller-DNS', 'jenkins-build', 'ci-agent', controller_url, False)
    check.fetch('restored-live-target-self', 'ci-target', app, 'http://127.0.0.1:8080/', False)
    report['networkPolicyEnforcement'] = 'PASSED: measured job/neighbor flows and three individual policy removal/restoration controls'
