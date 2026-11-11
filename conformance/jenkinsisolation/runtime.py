"""Run a real core Jenkins build in the owned cluster, outside bootstrap authority.

The operator uses a loopback port-forward and keeps its password/crumb and the
single-use inbound agent key in memory. Only the launcher receives a short API
token; the job receives no Kubernetes, controller-admin or deploy credential.
Failure never qualifies a build, and the caller always retires the whole stand.
"""
import base64
import hashlib
import http.cookiejar
import importlib.util
import json
from pathlib import Path
import re
import secrets
import select
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
BUILD_ARTIFACT = 'aprime-verify'


def load(name):
    spec = importlib.util.spec_from_file_location('jenkins_runtime_'+name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


profiles = load('profiles')
api_module = load('api')
require = api_module.require


class Controller:
    """Own one temporary operator channel, never an authority-bearing job node."""
    def __init__(self, stand, report):
        self.stand, self.report = stand, report
        self.password = secrets.token_urlsafe(32)
        self.private = [self.password]
        self.forward = None
        self.crumb = {}
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), api_module.NoRedirect(),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method, path, data=None, content_type=None, expected=200, authenticated=True, limit=1048576):
        require(path.startswith('/') and not path.startswith('//'), 'Jenkins endpoint must stay on loopback')
        headers = dict(self.crumb)
        if authenticated:
            headers['Authorization'] = 'Basic '+base64.b64encode(('operator:'+self.password).encode()).decode()
        if content_type:
            headers['Content-Type'] = content_type
        request = urllib.request.Request(self.url+path, method=method, data=data, headers=headers)
        try:
            with self.opener.open(request, timeout=10) as response:
                status, body = response.status, response.read(limit+1)
        except urllib.error.HTTPError as error:
            status, body = error.code, error.read(limit+1)
        require(status == expected and len(body) <= limit, 'Jenkins HTTP oracle mismatch: '+method+' '+path)
        return body

    def script(self, text):
        return self.request('POST', '/scriptText', urllib.parse.urlencode({'script':text}).encode(),
                            'application/x-www-form-urlencoded').decode()

    def start(self):
        """Install only the repository controller profile on fresh private storage."""
        node = self.stand.name+'-control-plane'
        self.stand.call(['docker', 'exec', node, 'install', '-d', '-o', '1000', '-g', '1000', '-m', '0700', '/data/jenkins-controller-v1'])
        self.stand.kube('create', '-f', '-', data=json.dumps({'apiVersion':'v1', 'kind':'Secret',
            'metadata':{'name':'jenkins-bootstrap', 'namespace':'jenkins'}, 'type':'Opaque', 'stringData':{'password':self.password}}))
        for name in ('controller-storage.yaml', 'controller-init.yaml', 'deployment.yaml', 'service.yaml'):
            self.stand.kube('apply', '-f', str(ROOT/'k8s/jenkins'/name))
        self.stand.call([self.stand.kubectl, '--kubeconfig', str(self.stand.kubeconfig), '--request-timeout=125s',
            '-n', 'jenkins', 'rollout', 'status', 'deployment/jenkins', '--timeout=120s'], timeout=130)
        command = [self.stand.kubectl, '--kubeconfig', str(self.stand.kubeconfig), '-n', 'jenkins',
                   'port-forward', 'service/jenkins', ':8080', '--address=127.0.0.1']
        self.forward = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.stand.env)
        self.stand.commands.append({'command':command, 'exit':'owned-process; closed before cleanup'})
        deadline = time.monotonic()+15
        while time.monotonic() < deadline:
            require(self.forward.poll() is None, 'operator port-forward exited')
            readable, _, _ = select.select([self.forward.stdout], [], [], .2)
            if readable:
                match = re.search(r'Forwarding from 127\.0\.0\.1:(\d+) -> 8080', self.forward.stdout.readline())
                if match:
                    self.url = 'http://127.0.0.1:'+match[1];break
        else:
            raise RuntimeError('loopback operator port-forward not ready')
        crumb = json.loads(self.request('GET', '/crumbIssuer/api/json'))
        self.crumb = {crumb['crumbRequestField']:crumb['crumb']}
        state = json.loads(self.script('''import groovy.json.JsonOutput
def j = jenkins.model.Jenkins.get()
println JsonOutput.toJson([executors:j.numExecutors, signup:j.securityRealm.allowsSignup(),
  users:j.securityRealm.allUsers.collect { it.id }, anonymousRead:j.authorizationStrategy.allowAnonymousRead,
  version:jenkins.model.Jenkins.VERSION, installedPlugins:j.pluginManager.plugins.collect { it.shortName }])'''))
        require(state['executors'] == 0 and state['signup'] is False and state['users'] == ['operator'] and
                state['anonymousRead'] is False and state['installedPlugins'] == [] and state['version'] == '2.580.2',
                'controller bootstrap/isolation postcondition failed')
        self.report['controllerState'] = state
        pods = json.loads(self.stand.kube('-n', 'jenkins', 'get', 'pods', '-l', 'app=jenkins', '-o', 'json'))['items']
        require(len(pods) == 1, 'exactly one controller Pod required')
        self.pod = pods[0]['metadata']['name']
        self.report['controllerPod'] = profiles.safe_pod(pods[0])
        self.stand.kube('-n', 'jenkins', 'exec', self.pod, '--', 'test', '!', '-e', '/var/run/secrets/kubernetes.io/serviceaccount/token')

    def build(self, api, launcher, image):
        """Register one inbound node, build offline, then record only public results."""
        name = 'isolated-'+secrets.token_hex(6)
        key = self.script('''import hudson.slaves.*
def j = jenkins.model.Jenkins.get()
def n = new DumbSlave('''+json.dumps(name)+''', '/workspace', new JNLPLauncher())
n.numExecutors = 1
n.labelString = 'ci-build-isolated'
n.mode = hudson.model.Node.Mode.EXCLUSIVE
j.addNode(n)
println n.toComputer().jnlpMac''').strip()
        require(re.fullmatch('[0-9a-f]{64}', key) is not None, 'one-use Jenkins agent key not returned')
        self.private.append(key)
        body = profiles.build_pod(image, name='ci-agent', connection={
            'JENKINS_URL':'http://jenkins.jenkins.svc.cluster.local:8080', 'JENKINS_AGENT_NAME':name, 'JENKINS_AGENT_SECRET':key})
        api.request(launcher, 'valid-disposable-agent', 'POST', '/api/v1/namespaces/jenkins-build/pods', 201, body)
        self.stand.kube('-n', 'jenkins-build', 'wait', 'pod/ci-agent', '--for=condition=Ready', '--timeout=60s')
        deadline = time.monotonic()+60
        while True:
            state = json.loads(self.request('GET', '/computer/'+name+'/api/json?tree=offline,numExecutors,displayName'))
            if state['offline'] is False:
                break
            require(time.monotonic() < deadline, 'registered disposable agent stayed offline')
            time.sleep(.5)
        require(state['numExecutors'] == 1, 'one disposable executor required')
        command = (ROOT/'scripts/ci-isolated-build.sh').read_text()
        xml = ('<project><description>Owned offline isolation probe</description><keepDependencies>false</keepDependencies>'
               '<properties/><assignedNode>ci-build-isolated</assignedNode><canRoam>false</canRoam><disabled>false</disabled>'
               '<concurrentBuild>false</concurrentBuild><builders><hudson.tasks.Shell><command>'+escape(command)+
               '</command></hudson.tasks.Shell></builders><publishers><hudson.tasks.ArtifactArchiver>'
               f'<artifacts>{BUILD_ARTIFACT}</artifacts><allowEmptyArchive>false</allowEmptyArchive><onlyIfSuccessful>true</onlyIfSuccessful>'
               '<fingerprint>false</fingerprint><defaultExcludes>true</defaultExcludes><caseSensitive>true</caseSensitive>'
               '<followSymlinks>false</followSymlinks></hudson.tasks.ArtifactArchiver></publishers><buildWrappers/></project>')
        self.request('POST', '/createItem?name=isolated-build', xml.encode(), 'application/xml', expected=200)
        self.request('POST', '/job/isolated-build/build', b'', expected=201)
        deadline = time.monotonic()+180
        while True:
            job = json.loads(self.request('GET', '/job/isolated-build/api/json?tree=lastBuild[number,building,result,builtOn,artifacts[fileName,relativePath]]'))
            build = job.get('lastBuild')
            if build and build.get('building') is False:
                break
            require(time.monotonic() < deadline, 'offline build did not finish within declared 180s budget')
            time.sleep(.5)
        console = self.request('GET', '/job/isolated-build/'+str(build['number'])+'/consoleText').decode()
        require(not any(value in console for value in self.private), 'private value in job console')
        self.report['buildConsole'] = console
        require(build['result'] == 'SUCCESS' and build['builtOn'] == name and
                any(a['relativePath'] == BUILD_ARTIFACT for a in build['artifacts']), 'real isolated build/artifact failed')
        artifact = self.request('GET', f"/job/isolated-build/{build['number']}/artifact/{BUILD_ARTIFACT}", limit=32*1024*1024)
        self.report['build'] = dict(build, artifactDigest='sha256:'+hashlib.sha256(artifact).hexdigest())
        actual = json.loads(self.stand.kube('-n', 'jenkins-build', 'get', 'pod', 'ci-agent', '-o', 'json'))
        self.report['actualAgentPod'] = profiles.safe_pod(actual)
        self.report['actualAgentRuntime'] = json.loads(self.stand.kube('-n', 'jenkins-build', 'exec', 'ci-agent', '--', '/usr/local/bin/ci-probe', 'inspect'))
        self.report['jenkinsBuild'] = 'PASSED: real core Freestyle build on disposable agent; no workflow plugins claimed'

    def diagnostics(self):
        """Retain startup failures after removing all private values and token lines."""
        try:
            text = self.stand.kube('-n', 'jenkins', 'logs', 'deployment/jenkins', '--tail=100')
            for value in self.private:
                text = text.replace(value, '[private value omitted]')
            self.report['controllerDiagnostics'] = '\n'.join('[credential-related line omitted]' if any(
                word in line.lower() for word in ('eyj', 'password', 'secret', 'authorization:', 'credential', 'token=')) else line
                for line in text.splitlines())
        except Exception:
            self.report['controllerDiagnosticsUnavailable'] = True

    def close(self):
        """Stop the operator tunnel; stand deletion revokes the temporary node/key."""
        if self.forward is not None:
            self.forward.terminate()
            try:self.forward.wait(timeout=5)
            except subprocess.TimeoutExpired:self.forward.kill();self.forward.wait(timeout=5)
