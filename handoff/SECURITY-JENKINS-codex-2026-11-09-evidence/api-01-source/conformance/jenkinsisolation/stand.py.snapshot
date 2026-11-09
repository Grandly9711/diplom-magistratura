"""Owned kind/Cilium fixture with no fallback or ambient Kubernetes credential.

Bootstrap may install trusted privileged CNI in this run's node only. CI tokens
are not enrolled by this module. Prepared image/chart/tool pins must match; failed
readiness/cleanup is failure, not a NetworkPolicy detection or a weaker profile.
"""
import base64
import hashlib
import importlib.util
import ipaddress
import json
from pathlib import Path
import subprocess
import tarfile
import uuid

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('jenkins_kind_base', ROOT/'conformance/observation/kind_stand.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
LOCK = json.loads(Path(__file__).with_name('preparation.json').read_text())


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class Stand(base.Stand):
    """Keep bootstrap capabilities outside the controller and every job Pod."""

    def __init__(self, path, kind, kubectl, subnet, cilium_manifest, oci_directory):
        super().__init__(path, kind, kubectl, subnet, internal_endpoint=True)
        self.name = 'aprime-jenkins-'+uuid.uuid4().hex[:12]
        self.env['KIND_EXPERIMENTAL_DOCKER_NETWORK'] = self.name+'-network'
        self.manifest = Path(cilium_manifest)
        self.oci_directory = Path(oci_directory)

    def up(self):
        self.preflight()
        require('sha256:'+hashlib.sha256(self.manifest.read_bytes()).hexdigest() == LOCK['ciliumManifestDigest'],
                'prepared Cilium manifest differs from lock')
        for image in LOCK['images']:
            info = json.loads(self.call(['docker', 'image', 'inspect', image['reference']]))[0]
            require(info['Id'] == image['imageID'], 'prepared image differs from lock')
        for image in LOCK['oci']:
            with (self.oci_directory/(image['name']+'.tar')).open('rb') as stream:
                require('sha256:'+hashlib.file_digest(stream, 'sha256').hexdigest() == image['archiveDigest'], 'OCI transport differs from lock')
        self.path.mkdir(parents=True, mode=0o700, exist_ok=False)
        gateway = str(ipaddress.IPv4Network(self.subnet).network_address+1)
        self.call(['docker', 'network', 'create', '--driver', 'bridge', '--internal', '--subnet', self.subnet,
                   '--gateway', gateway, self.name+'-network'])
        self.network_created = True
        hosts = self.path/'node-hosts'
        hosts.write_text('127.0.0.1 localhost\n::1 localhost\n'+gateway+' host.docker.internal\n')
        configuration = {'kind':'Cluster', 'apiVersion':'kind.x-k8s.io/v1alpha4', 'networking':{
            'apiServerAddress':'127.0.0.1', 'disableDefaultCNI':True}, 'nodes':[{'role':'control-plane',
                'extraMounts':[{'hostPath':str(hosts), 'containerPath':'/etc/hosts', 'readOnly':True}]}]}
        config = self.path/'kind.json';config.write_text(json.dumps(configuration))
        self.created = True
        self.call([self.kind, 'create', 'cluster', '--name', self.name, '--image', self.report['node_id'],
                   '--config', str(config), '--kubeconfig', str(self.kubeconfig), '--wait', '0s'],
                  timeout=150, allow_export_failure=True)
        self.call([self.kind, 'export', 'kubeconfig', '--internal', '--name', self.name, '--kubeconfig', str(self.kubeconfig)])
        node = json.loads(self.call(['docker', 'inspect', self.name+'-control-plane']))[0]
        require(node['Image'] == self.report['node_id'] and node['Config']['Labels'].get('io.x-k8s.kind.cluster') == self.name
                and node['State']['Running'] and not node['State']['Restarting'] and
                set(node['NetworkSettings']['Networks']) == {self.name+'-network'}, 'not this run\'s isolated live node')
        address = ipaddress.IPv4Address(node['NetworkSettings']['Networks'][self.name+'-network']['IPAddress'])
        require(address in ipaddress.IPv4Network(self.subnet), 'node outside owned subnet')
        self.endpoint = 'https://'+str(address)+':6443'
        raw = json.loads(self.kube('config', 'view', '--raw', '--minify', '-o', 'json'))
        cluster = raw['clusters'][0]
        self.kube('config', 'set-cluster', cluster['name'], '--server='+self.endpoint)
        self.ca = self.path/'api-ca.crt';self.ca.write_bytes(base64.b64decode(cluster['cluster']['certificate-authority-data']))
        require(self.kube('get', '--raw', '/readyz').strip() == 'ok', 'owned API not ready')
        self.report['server_version'] = json.loads(self.kube('get', '--raw', '/version'))
        require(self.report['server_version']['gitVersion'].startswith('v1.37.'), 'only the registered 1.37 bootstrap tuple may proceed')
        self.report['endpoint_profile'] = 'owned-docker-internal-ip'
        self.report['cilium_lock'] = LOCK
        self.report['image_loads'] = []
        for image in LOCK['oci'][:2]:
            self.load_published_image(image)
        template = self.manifest.read_text()
        require(template.count('OWNED_API_HOST') == 4, 'Cilium must use the explicitly enrolled owned API')
        applied = self.path/'cilium.yaml'
        applied.write_text(template.replace('OWNED_API_HOST', str(address)))
        self.report['cilium_bootstrap_api'] = {'endpoint':self.endpoint, 'implicitServiceVIP':False,
                                              'appliedManifestDigest':'sha256:'+hashlib.sha256(applied.read_bytes()).hexdigest()}
        self.kube('apply', '-f', str(applied))
        for workload in ('daemonset/cilium', 'deployment/cilium-operator'):
            self.call([self.kubectl, '--kubeconfig', str(self.kubeconfig), '--request-timeout=125s',
                       '-n', 'kube-system', 'rollout', 'status', workload, '--timeout=120s'], timeout=130)
        self.kube('wait', 'node', self.name+'-control-plane', '--for=condition=Ready', '--timeout=60s')
        self.report['cilium_ready'] = True

    def load_image(self, reference):
        """Preload only a caller-selected cached public/owned image, never pull."""
        info = json.loads(self.call(['docker', 'image', 'inspect', reference]))[0]
        self.call([self.kind, 'load', 'docker-image', '--name', self.name, reference], timeout=180)
        self.report['image_loads'].append({'reference':reference, 'imageID':info['Id']})

    def load_published_image(self, item):
        """Preserve published child/config digests and verify the CRI cache name.

        Docker-save transport drops a digest-only cache name. OCI import uses
        the exact pinned manifest, not a mutable tag or forged digest alias.
        """
        archive = self.oci_directory/(item['name']+'.tar')
        with tarfile.open(archive) as tar:
            index = json.load(tar.extractfile('index.json'))
            require(len(index['manifests']) == 1 and index['manifests'][0]['digest'] == item['platformDigest'] and
                    index['manifests'][0]['annotations']['org.opencontainers.image.ref.name'] == item['canonicalReference'], 'OCI reference differs from published platform')
            raw = tar.extractfile('blobs/sha256/'+item['platformDigest'].split(':')[1]).read()
            require('sha256:'+hashlib.sha256(raw).hexdigest() == item['platformDigest'] and
                    json.loads(raw)['config']['digest'] == item['imageID'], 'OCI published image identity differs')
        # The transfer-API importer in this prepared node leaves a dangling
        # generic index alias used by CRI checkpoint detection. Local OCI import
        # with one explicit repository/name preserves the same published bytes.
        node = self.name+'-control-plane'
        repository = item['canonicalReference'].split('@')[0]
        command = ['docker', 'exec', '-i', node, 'ctr', '--namespace', 'k8s.io', 'images', 'import', '--local',
                   '--platform', 'linux/amd64', '--snapshotter', 'overlayfs', '--base-name', repository,
                   '--digests', '--skip-digest-for-named', '--label', 'io.cri-containerd.image=managed', '-']
        # Stream instead of docker cp into the node's runtime-mounted /tmp.
        # Only pinned public image bytes enter stdin; ctr checks content digests.
        with archive.open('rb') as stream:
            run = subprocess.run(command, stdin=stream, capture_output=True, text=True, timeout=180, env=self.env)
        self.commands.append({'command':command, 'exit':run.returncode, 'publicImageStderr':run.stderr})
        require(run.returncode == 0, 'local OCI import failed')
        actual = json.loads(self.call(['docker', 'exec', self.name+'-control-plane', 'crictl', 'inspecti', item['canonicalReference']]))
        require(actual['status']['id'] == item['imageID'] and item['canonicalReference'] in actual['status']['repoDigests'], 'CRI did not retain exact published image')
        by_id = json.loads(self.call(['docker', 'exec', node, 'crictl', 'inspecti', item['imageID']]))
        require(by_id['status']['id'] == item['imageID'], 'CRI config lookup disagrees')
        self.report['image_loads'].append({'reference':item['canonicalReference'], 'imageID':item['imageID'], 'archiveDigest':item['archiveDigest']})

    def diagnostics(self):
        """Save public bootstrap failures; never archive credential-related lines."""
        try:
            self.report['pod_status'] = self.kube('get', 'pods', '-A', '-o', 'wide')
            self.report['events'] = self.kube('-n', 'kube-system', 'get', 'events', '-o', 'json')
            pods = json.loads(self.kube('-n', 'kube-system', 'get', 'pods', '-o', 'json'))['items']
            self.report['cilium_bootstrap_logs'] = []
            for pod in pods:
                if not pod['metadata']['name'].startswith('cilium'):
                    continue
                statuses = pod.get('status', {}).get('initContainerStatuses', []) + pod.get('status', {}).get('containerStatuses', [])
                for status in statuses:
                    if status.get('ready') or not (status.get('restartCount') or status.get('state', {}).get('running')):
                        continue
                    try:
                        text = self.kube('-n', 'kube-system', 'logs', pod['metadata']['name'], '-c', status['name'], '--tail=60')
                    except Exception:
                        continue
                    if 'PRIVATE KEY' in text:
                        text = '[credential-related log omitted]'
                    else:
                        text = '\n'.join('[credential-related line omitted]' if any(word in line.lower() for word in (
                            'token', 'password', 'secret', 'authorization', 'credential', 'eyj')) else line for line in text.splitlines())
                    self.report['cilium_bootstrap_logs'].append({'pod':pod['metadata']['name'], 'container':status['name'], 'text':text})
            self.report['node_routes'] = self.call(['docker', 'exec', self.name+'-control-plane', 'ip', '-j', 'route'])
        except Exception:
            self.report['diagnostics_unavailable'] = True
