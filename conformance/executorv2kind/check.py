#!/usr/bin/env python3
"""Explicit Executor v2 -> owned Kubernetes -> independent signed Deployment GET.

Uses unchanged 001-023 admission/Guard/PEP and independent policy-head PG. The new
inspection is nonterminal; old v1 selection/outcome must refuse v2. Pod/runtime
checks are separate operator probes, never promoted into signed Witness claims.
"""
import argparse
import base64
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


qualified = module('v2_live_qualified', ROOT / 'conformance/executorqualified/check.py')
kube = module('v2_live_stand', Path(__file__).with_name('stand.py'))
matching = module('v2_live_observation', ROOT / 'conformance/observationmatch/check.py')
facts_codec = module('v2_live_facts', ROOT / 'conformance/platformqualification/check.py')
common, joined = qualified.common, qualified.legacy
m, q = joined.m, joined.m.q


class Suite(qualified.Suite):
    """Own all credentials/instances and compose real, separately scoped binaries.

    Operator enrollment/facts publication stays a privileged fixture. Runtime
    receives only its own client/public mounts; uncertainty/use are retained.
    """
    dsse = matching.Suite.dsse
    process_match = matching.Suite.process_match
    issue = matching.Suite.issue
    capture = matching.Suite.capture

    def __init__(self, *args, kind, kubectl, subnet, manifest, oci):
        super().__init__(*args)
        self.cluster_args = kind, kubectl, subnet, manifest, oci
        self.kubernetes = None
        self.inspect_processes, self.captures, self.runtime_events = [], [], []
        self.qualification_revision = 0

    def setup(self):
        super().setup()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.server = None
        self.key('observe')
        self.kubernetes = getattr(self, 'stand_factory', kube.Stand)(self.temporary / 'cluster/kind', *self.cluster_args, self.out)
        self.kubernetes.up(self.private)
        self.endpoint, self.api_pin, self.credential = self.kubernetes.endpoint, self.kubernetes.pin, self.kubernetes.credential
        self.policy['clusterIdentity'] = self.kubernetes.identity
        self.stand.script('release_template', f"""
ALTER TABLE pipeline_core.cluster_identities DISABLE TRIGGER admission_provenance_immutable;
UPDATE pipeline_core.cluster_identities SET identity_scheme='aprime/executor-kind-v2-registration/v1',identity_digest='{self.kubernetes.identity}',
 endpoint_digest='{common.digest(self.endpoint.encode())}',ca_or_spki_digest='{self.api_pin}',kube_system_uid='{self.kubernetes.registration['kubeSystemUID']}'
 WHERE cluster_identity_id='{joined.CLUSTER}';
ALTER TABLE pipeline_core.cluster_identities ENABLE TRIGGER admission_provenance_immutable;
""")
        shutil.copyfile(self.kubernetes.ca, self.private / 'kube-ca.pem')
        for src, dest in [('mutate.pem', 'kube.pem'), ('kube-ca.pem', 'kube-ca.pem')]:
            shutil.copyfile(self.private / src, self.client / dest)
        self.setup_observation()
        self.run.checked_container([(ROOT, '/src', True), (ROOT / 'tmp/security-tools/modcache', '/modules', True),
            (ROOT / 'tmp/security-tools/gocache', '/cache', False), (self.binary, '/bin-out', False)],
            ['go', 'build', '-buildvcs=false', '-trimpath', '-o', '/bin-out/', './cmd/aprime-witness-capture',
             './cmd/aprime-observation-inspect', './cmd/aprime-observation-inspect-v2', './cmd/aprime-observation-check',
             './cmd/aprime-observation-select', './cmd/aprime-outcome-prepare'],
            env=['GOTOOLCHAIN=local', 'GOPROXY=off', 'GOSUMDB=off', 'GOMODCACHE=/modules', 'GOCACHE=/cache', 'CGO_ENABLED=0'], work='/src')
        self.mark('owned-kind-Cilium-distinct-mTLS-RBAC-and-named-server-admission-control')

    def input(self):
        value = super().input()
        if self.kubernetes is None:
            return value
        body = common.encoded(self.kubernetes.protected)
        e, intent = value['Context']['Expected'], value['Context']['Intent']
        artifact = self.kubernetes.image.split('@')[1]
        name = self.kubernetes.protected['metadata']['name']
        intent['name'] = e['deploymentName'] = name
        e.update(clusterIdentity=self.kubernetes.identity, artifactDigest=artifact, specDigest=common.digest(body))
        intent.update(payload_digest=e['specDigest'], artifact_digest=artifact)
        value['Template'] = base64.b64encode(body).decode()
        statement = json.loads(base64.b64decode(value['Material']['Payload']))
        statement['subject'][0]['digest']['sha256'] = artifact.removeprefix('sha256:')
        statement['predicate'].update(clusterIdentity=e['clusterIdentity'], specDigest=e['specDigest'], deploymentName=name)
        value['Material'] = self.sign(statement)
        return value

    def platform_facts(self):
        """Capture actual policy/SA/runtime tuple; no synthesized namespace/UID."""
        get = lambda *args: json.loads(self.kubernetes.kube('get', *args, '-o', 'json'))
        project = facts_codec.projection
        ns, sa = get('namespace', kube.NAMESPACE), get('serviceaccount', 'app-runtime', '-n', kube.NAMESPACE)
        node = get('nodes')['items'][0]
        cni = get('daemonset', 'cilium', '-n', 'kube-system')
        assert cni['metadata']['labels']['helm.sh/chart'] == 'cilium-1.20.4', cni['metadata']['labels']
        public = dict(namespace=project(ns), serviceAccount=project(sa), nodeInfo=node['status']['nodeInfo'],
            cni=project(cni),
            admission={name: [project(get('validatingadmissionpolicy', name)), project(get('validatingadmissionpolicybinding', name)),
                project(get('configmap', 'executor-v2-policy', '-n', kube.NAMESPACE)), project(ns)]
                for name in ('executor-v2-deployment', 'executor-v2-pod')},
            network=[project(v) for v in get('networkpolicy', '-n', kube.NAMESPACE)['items']],
            quota=project(get('resourcequota', 'one-workload', '-n', kube.NAMESPACE)),
            rbac={kind: [project(v) for v in get(kind, '--all-namespaces')['items']]
                for kind in ('roles', 'rolebindings', 'clusterroles', 'clusterrolebindings')},
            runtimeConfig={name: self.kubernetes.call(['docker', 'exec', self.kubernetes.name + '-control-plane', 'cat', path])
                for name, path in [('containerd', '/etc/containerd/config.toml'), ('kubelet', '/var/lib/kubelet/config.yaml')]})
        h = lambda v: common.digest(common.encoded(v, True))
        target = dict(clusterIdentity=self.kubernetes.identity, endpointDigest=common.digest(self.endpoint.encode()),
            caDigest=common.digest(self.kubernetes.ca.read_bytes()), leafSPKIDigest=self.api_pin, namespace=kube.NAMESPACE,
            namespaceUID=ns['metadata']['uid'], deployment=self.kubernetes.protected['metadata']['name'], container='app', ownerAnnotation='example.invalid/owner',
            ownerRef=kube.OWNER, serviceAccount='app-runtime', serviceAccountUID=sa['metadata']['uid'],
            image=self.kubernetes.image, artifactDigest=self.kubernetes.image.split('@')[1])
        platform = dict(kubernetesVersion=self.kubernetes.report['server_version']['gitVersion'], runtimeName='containerd',
            runtimeVersion=node['status']['nodeInfo']['containerRuntimeVersion'], cniName='cilium', cniVersion=cni['metadata']['labels']['helm.sh/chart'].removeprefix('cilium-'),
            psaLevel=ns['metadata']['labels']['pod-security.kubernetes.io/enforce'],
            psaVersion=ns['metadata']['labels']['pod-security.kubernetes.io/enforce-version'],
            deploymentAdmissionDigest=h(public['admission']['executor-v2-deployment']), podAdmissionDigest=h(public['admission']['executor-v2-pod']),
            networkPolicyDigest=h(public['network']), quotaDigest=h(public['quota']),
            serviceAccountPolicyDigest=h([public['serviceAccount'], public['rbac']]), runtimePolicyDigest=h([public['nodeInfo'], public['runtimeConfig'], public['cni']]),
            evidenceDigest=h(dict(probes=self.kubernetes.probes, registration=self.kubernetes.registration, images=self.kubernetes.report['image_loads'])))
        (self.out / 'public' / ('platform-facts-' + str(self.qualification_revision) + '.json')).write_bytes(common.encoded(public, True))
        return dict(profile=qualified.PROFILE, schemaDigest=qualified.SCHEMA, policyVersion='owned-kind-reference-1', target=target, platform=platform)

    def publish_qualification(self, database='release_template'):
        self.qualification_revision += 1
        self.spec = self.platform_facts()
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        self.qualification.update(qualificationID='qualified-owned-kind', revision=self.qualification_revision,
            issuedAt=common.stamp(now - dt.timedelta(seconds=1)), expiresAt=common.stamp(now + dt.timedelta(seconds=90)), spec=self.spec)
        self.qualification_blob, self.qualification_digest = self.sign_document(self.qualification, 'application/vnd.aprime.platform-qualification.v1+json', 'platform-root-v2')
        self.binding = dict(qualificationID=self.qualification['qualificationID'], revision=self.qualification_revision, payloadDigest=self.qualification_digest)
        raw = (self.binding['qualificationID'] + '\0' + str(self.binding['revision']) + '\0' + self.binding['payloadDigest']).encode()
        self.qualification_ref = 'aprime-platform-qualification/v1:' + common.digest(raw)
        self.stand.script(database, f"UPDATE aprime_gate.gates SET qualification_ref='{self.qualification_ref}';")

    def flow(self, *args, **kwargs):
        self.publish_qualification(kwargs.get('database') or 'release_template')
        return super().flow(*args, **kwargs)

    def prepared(self, inputs, observation_ttl=600000):
        target = kube.COLLECTION + '/' + self.kubernetes.protected['metadata']['name']
        code, status = self.kubernetes.request('observe', 'GET', target)
        assert code == 404, ('actual pre-read must be absent', code, status)
        return super().prepared(inputs, observation_ttl)

    def configuration(self, f, inputs, commit=True):
        cfg, trust = super().configuration(f, inputs, commit)
        cfg['KubernetesTLS'].update(CAFile='/client/kube-ca.pem', ServerName=self.kubernetes.server_name)
        r = self.records[f.aid]
        artifact = json.loads(base64.b64decode(trust['Policy']['Artifact']['Envelope']))
        statement = json.loads(base64.b64decode(artifact['payload']))
        statement['subject'][0]['digest']['sha256'] = inputs['Context']['Expected']['artifactDigest'].removeprefix('sha256:')
        signed = joined.pep.Suite.sign(self, statement, 'artifact')
        trust['Policy']['Artifact'].update(Envelope=signed['Envelope'], PayloadDigest=signed['PayloadDigest'])
        r['doc'].update(Revision=2, ServerName=self.kubernetes.server_name,
            Policy=dict(Value=trust['Policy'], ReleasePublicKey=trust['ReleasePublicKey'], ArtifactPublicKey=trust['ArtifactPublicKey']))
        r['blob'], digest = self.sign_document(r['doc'], 'application/vnd.aprime.executor-policy.v2+json', 'policy-root-v2')
        self.floor.sql(f"SELECT policy_head_api.publish('{r['enrollment']}',1,'{r['digest']}','{digest}',true);")
        r.update(revision=2, digest=digest)
        r['bootstrap']['Kubernetes'] = dict(Endpoint=self.endpoint, TLS=cfg['KubernetesTLS'])
        r['bootstrap']['Policy']['Head'].update(MinimumRevision=2, MinimumDigest=digest)
        return cfg, trust

    def setup_observation(self):
        self.key('witness-root')
        public = self.key_public('witness-signing')
        self.witness_key_digest = common.digest(public)
        self.unused['WitnessKeyDigest'] = self.witness_key_digest
        self.cert('witness-db', 'opstore_witness', 'clientAuth')
        self.cert('controller-db', 'opstore_controller', 'clientAuth')
        self.openssl(['pkey', '-in', '/sign/witness-root.key', '-pubout', '-out', '/sign/witness-root.pem'])
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        trust = dict(version='aprime-witness-trust/v1', keyId=m.base.KEY, purpose='observation_witness',
            publicKey=base64.b64encode(public).decode(), epoch=1, notBefore=common.stamp(now-dt.timedelta(hours=1)), notAfter=common.stamp(now+dt.timedelta(hours=1)))
        frame, _ = self.dsse('application/vnd.aprime.witness-trust.v1+json', json.dumps(trust, separators=(',', ':')).encode(), 'witness-root')
        bundle = common.encoded(frame)
        self.bundle = common.digest(bundle)
        (self.out / 'public/witness-root.pem').write_bytes((self.private / 'witness-root.pem').read_bytes())
        (self.out / 'public/witness-trust.json').write_bytes(bundle)
        self.stand.script('release_template', f"UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest={q(self.bundle)}; UPDATE pipeline_security.witness_keys SET public_material_digest={q(self.witness_key_digest)} WHERE witness_key_id={q(m.base.KEY)}; INSERT INTO pipeline_admission.observation_principals SELECT 'opstore_witness',oid,'witness','{m.ad.SCOPE_A}','{m.base.KEY}' FROM pg_roles WHERE rolname='opstore_witness'; INSERT INTO pipeline_admission.observation_principals SELECT 'opstore_controller',oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='opstore_controller';")
        hba = self.stand.script('postgres', 'SHOW hba_file;').strip()
        path = self.private / 'witness-hba.conf'
        path.write_text('local all all trust\n' + ''.join('hostssl all ' + role + ' 0.0.0.0/0 cert\n' for role in
            ('admit_authorizer_a', 'admit_intake_a', 'admit_guard_a', joined.EXECUTOR, 'opstore_controller', 'opstore_witness')) + 'host all all 0.0.0.0/0 reject\n')
        self.stand.run(['docker', 'cp', str(path), self.stand.name + ':' + hba])
        self.stand.script('postgres', 'SELECT pg_reload_conf();')
        self.observation_clients = {}
        options = lambda ca, cert, key, pin, name: dict(CAFile='/client/' + ca, CertificateFile='/client/' + cert, KeyFile='/client/' + key, LeafSPKIDigest=pin, ServerName=name)
        for purpose in ('witness', 'controller'):
            folder = self.temporary / ('v2-' + purpose)
            folder.mkdir(mode=0o700)
            self.observation_clients[purpose] = folder
            for src, dest in [('ca.pem', 'ca.pem'), (purpose + '-db.pem', 'db.pem'), (purpose + '-db.key', 'db.key'), ('witness-root.pem', 'root.pem')]:
                shutil.copyfile(self.private / src, folder / dest)
            (folder / 'trust.json').write_bytes(bundle)
            cfg = dict(Purpose=purpose, Scope=dict(StoreID=joined.admission.STORE, ClusterID=joined.CLUSTER, Namespace=kube.NAMESPACE,
                Deployment=kube.NAME, Container='app', EndpointDigest=common.digest(self.endpoint.encode()), LeafSPKIDigest=self.api_pin),
                TrustFile='/client/trust.json', TrustDigest=self.bundle, RootPublicKey='/client/root.pem',
                Database=dict(Address=self.address, Port=5432, Name='', User='opstore_' + purpose, TLS=options('ca.pem', 'db.pem', 'db.key', self.db_pin, 'db.fixture.test')))
            if purpose == 'witness':
                for src, dest in [('observe.pem', 'kube.pem'), ('observe.key', 'kube.key'), ('kube-ca.pem', 'kube-ca.pem'), ('witness-signing.key', 'signing.key')]:
                    shutil.copyfile(self.private / src, folder / dest)
                cfg.update(WitnessPrivateKey='/client/signing.key', Kubernetes=dict(Endpoint=self.endpoint, TLS=options('kube-ca.pem', 'kube.pem', 'kube.key', self.api_pin, self.kubernetes.server_name)))
            (folder / 'config.json').write_bytes(common.encoded(cfg))

    def observation_work(self, f, inputs):
        resource, target = f.c.admin.value(f"SELECT resource_id||'|'||target_digest FROM pipeline_core.effects WHERE effect_id='{f.eid}';").split('|')
        self.expected = dict(StoreID=joined.admission.STORE, OperationID=f.op, EffectID=f.eid, AttemptID=f.aid, ResourceID=resource,
            TargetDigest=target, TemplateDigest=common.digest(f.body), OwnerAnnotation='example.invalid/owner', OwnerRef=kube.OWNER, ExpectedUID='', Template=base64.b64encode(f.body).decode())
        for purpose, folder in self.observation_clients.items():
            cfg = json.loads((folder / 'config.json').read_text())
            cfg['Database']['Name'] = f.c.database
            (folder / 'config.json').write_bytes(common.encoded(cfg))
            (self.out / 'public' / ('observation-' + purpose + '-bootstrap.json')).write_bytes(common.encoded(cfg, True))
        (self.observation_clients['controller'] / 'expected.json').write_bytes(common.encoded(self.expected))
        (self.out / 'public/independent-v2-work.json').write_bytes(common.encoded(dict(Context=inputs['Context'], Work=self.expected), True))

    def inspect(self, desired=None):
        run = self.process_match('controller', '/binary/aprime-observation-inspect-v2', '/client/config.json', '/client/expected.json')
        if desired:
            assert run['exitCode'] == 0, run
            result = json.loads(run['stdout'])
            assert result['Profile'] == 'aprime/deployment-owned-fields/v2' and result['DesiredState'] == desired and result['EffectHistory'] == 'unknown', result
            assert result['Incarnation'] == ('absent' if desired == 'currently_absent' else 'unbound'), result
        else:
            assert run['exitCode'] == 1 and not run['stdout'], run
        return run

    def runtime_audit(self):
        return [e for e in self.kubernetes.audit() if e.get('userAgent') == 'aprime-executor/v2']

    def forged_valid(self, f, saved):
        """Submit a well-formed wrong-key signature and real Controller valid label.

        This deliberately exercises allowed metadata APIs. Only actual runtime
        crypto must prevent the new latest round from becoming trusted evidence.
        """
        rid = self.issue(f)
        info = json.loads(f.c.witness.value(f"SELECT pipeline_api.load_observation_context('{rid}','{m.base.KEY}');"))
        message = json.loads(base64.b64decode(saved['saved']['payload']))
        challenge = message['challenge']
        for key, value in info['challenge'].items():
            if key in ('issuedAt', 'expiresAt'):
                value = dt.datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.') + 'Z'
            challenge[key] = value
        payload = json.dumps(message, separators=(',', ':')).encode()
        envelope, signature = self.dsse('application/vnd.aprime.observation.v1+json', payload, 'issuer')
        envelope = common.encoded(envelope)
        body, snapshot = base64.b64decode(saved['responseBody']), message['snapshot']
        vid, eid = str(uuid.uuid4()), str(uuid.uuid4())
        args = [q(rid), q(m.base.KEY), q(vid), q(eid), q(challenge['nonce']), q(snapshot['presence']), q(snapshot['uid']),
            q(snapshot['resourceVersion']), q(snapshot['responseDigest']), q(snapshot['observedAt']),
            "decode('" + payload.hex() + "','hex')", "decode('" + envelope.hex() + "','hex')", q(common.digest(signature)), "decode('" + body.hex() + "','hex')"]
        f.c.witness.ok('SELECT pipeline_api.submit_captured_observation(' + ','.join(args) + ');')
        f.c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{vid}','ed25519/dsse-v1','aprime-observation/v1','{common.digest(payload)}','{self.witness_key_digest}','valid',NULL,'hostile-controller-fixture','{self.bundle}');")
        self.inspect()
        self.mark('real-Controller-valid-label-cannot-authorize-latest-wrong-key-v2-observation')

    def cases(self):
        f, inputs = self.flow('v2-real-Create')
        cfg, trust = self.configuration(f, inputs)
        run, result = self.invoke(cfg, trust)
        assert run['exitCode'] == 0 and result['UseCommitted'] and result['Response']['StatusCode'] == 201, run
        self.kubernetes.kube('-n', kube.NAMESPACE, 'rollout', 'status', 'deployment/' + kube.NAME, '--timeout=60s')
        pods = json.loads(self.kubernetes.kube('-n', kube.NAMESPACE, 'get', 'pods', '-o', 'json'))['items']
        assert len(pods) == 1 and pods[0]['status']['phase'] == 'Running', pods
        pod = pods[0]
        wanted = self.kubernetes.protected['spec']['template']['spec']
        assert pod['spec']['securityContext'] == wanted['securityContext'] and pod['spec']['automountServiceAccountToken'] is False and not pod['spec'].get('volumes'), pod
        for field in ('name', 'image', 'imagePullPolicy', 'resources', 'securityContext'):
            assert pod['spec']['containers'][0][field] == wanted['containers'][0][field], field
        runtime = json.loads(self.kubernetes.kube('-n', kube.NAMESPACE, 'exec', pod['metadata']['name'], '--', '/ci-probe', 'inspect'))
        self.runtime_pod, self.runtime_probe = pod, runtime
        assert runtime['uid'] == runtime['gid'] == 10001 and runtime['effective_capabilities'] == '0000000000000000', runtime
        assert all(value is False for name, value in runtime.items() if name.startswith(('path_present_', 'env_present_'))), runtime
        assert pod['spec']['serviceAccountName'] == 'app-runtime', pod
        state = self.state(f)
        assert state['attempt'] == 'executing' and state['operation'] == 'indeterminate' and state['holds'] == 1 and state['uses'] == ['unused', 'use_authorized'] and state['reservations'] == ['consumed', 'consumed'], state
        run, _ = self.invoke(cfg, trust)
        assert run['exitCode'] == 1 and self.state(f) == state and len(self.runtime_audit()) == 1, run
        self.mark('actual-qualified-v2-Create-one-POST-Running-protected-Pod-and-no-replay')
        f.step('verifying', 2)
        self.observation_work(f, inputs)
        _, saved = self.capture(f, self.issue(f))
        self.inspect('fields_match')
        actual = json.loads(base64.b64decode(saved['responseBody']))
        self.created_uid = actual['metadata']['uid']
        parent = next(p for p in pod['metadata']['ownerReferences'] if p['controller'])
        rs = json.loads(self.kubernetes.kube('-n', kube.NAMESPACE, 'get', 'replicaset', parent['name'], '-o', 'json'))
        assert parent['kind'] == 'ReplicaSet' and parent['uid'] == rs['metadata']['uid']
        assert any(p['controller'] and p['kind'] == 'Deployment' and p['uid'] == self.created_uid for p in rs['metadata']['ownerReferences']), rs
        self.replica_set = rs
        self.mark('independent-exact-Witness-GET-real-signature-defaulted-v2-fields-match-unbound')
        old = self.process_match('controller', '/binary/aprime-observation-inspect', '/client/config.json', '/client/expected.json')
        assert old['exitCode'] == 1 and not old['stdout'], old
        pending = self.issue(f)
        self.inspect()
        self.capture(f, pending)
        self.inspect('fields_match')
        self.mark('v1-inspector-refuses-v2-and-latest-pending-round-blocks-old-match')
        # Trusted fixture changes the actual Deployment only while this stand's
        # one binding is absent. Witness must authenticate and report the drift.
        binding = next(i for i in self.kubernetes.policy['items'] if i['kind'] == 'ValidatingAdmissionPolicyBinding' and i['metadata']['name'] == kube.POLICY)
        self.kubernetes.kube('delete', 'validatingadmissionpolicybinding', kube.POLICY)
        try:
            self.kubernetes.binding_barrier(False)
            self.kubernetes.kube('-n', kube.NAMESPACE, 'patch', 'deployment', kube.NAME, '--type=json', '-p', json.dumps([dict(op='replace', path='/spec/template/spec/dnsPolicy', value='Default')]))
            self.capture(f, self.issue(f))
            self.inspect('differs')
        finally:
            try:
                self.kubernetes.kube('-n', kube.NAMESPACE, 'patch', 'deployment', kube.NAME, '--type=json', '-p', json.dumps([dict(op='replace', path='/spec/template/spec/dnsPolicy', value='ClusterFirst')]))
            finally:
                self.kubernetes.kube('create', '-f', '-', data=json.dumps(binding))
        self.kubernetes.binding_barrier(True)
        self.capture(f, self.issue(f))
        self.inspect('fields_match')
        self.mark('actual-resigned-default-drift-refuses-matching-and-restoration-matches')
        self.kubernetes.absent()
        vid, absent = self.capture(f, self.issue(f))
        self.inspect('currently_absent')
        selected = dict(SelectionID=str(uuid.uuid4()), Work=self.expected,
            Conditions=dict(AttemptState='verifying', AttemptVersion=3, OperationVersion=1, FenceEpoch=1, SelectionVersion=0))
        folder = self.observation_clients['controller']
        (folder / 'selection.json').write_bytes(common.encoded(selected))
        denied = self.process_match('controller', '/binary/aprime-observation-select', '/client/config.json', '/client/selection.json')
        assert denied['exitCode'] == 1 and not denied['stdout'], denied
        prepared = dict(FinalizationID=str(uuid.uuid4()), PlanID=f.pid, PlanDigest=f.digest, AttemptVersion=4, OperationVersion=2,
            Context=inputs['Context'], Work=self.expected)
        (folder / 'outcome.json').write_bytes(common.encoded(prepared))
        denied = self.process_match('controller', '/binary/aprime-outcome-prepare', '/client/config.json', '/client/outcome.json')
        assert denied['exitCode'] == 1 and not denied['stdout'] and 'observed absence outcome preparation rejected' in denied['stderr'], denied
        check = self.process_match('controller', '/binary/aprime-observation-check', '--config', '/client/config.json', '--verification', vid)
        assert check['exitCode'] == 0 and json.loads(check['stdout'])['signatureStatus'] == 'valid', check
        f.c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{vid}');", '23514', 'collection-only', 'v2 collection became a terminal outcome')
        assert f.c.admin.value('SELECT count(*) FROM pipeline_admission.observation_selections;') == '0'
        assert f.c.admin.value("SELECT count(*) FROM pipeline_core.resource_bindings WHERE state='active';") == '0'
        self.mark('signed-current-absence-still-refuses-v1-selection-terminal-proof-and-outcome')
        self.forged_valid(f, absent)
        vid, _ = self.capture(f, self.issue(f))
        self.inspect('currently_absent')
        check = self.process_match('controller', '/binary/aprime-observation-check', '--config', '/client/config.json', '--verification', vid)
        assert check['exitCode'] == 0 and json.loads(check['stdout'])['signatureStatus'] == 'valid', check
        # A DB valid label remains insufficient after actual current revocation.
        security = f.c.connect('opstore_security')
        security.ok(f"SELECT pipeline_security.revoke_witness_key('{m.base.KEY}','revoked','v2-owned-stand-test','fixture-operator');")
        self.inspect()
        self.mark('current-Witness-key-revocation-refuses-preceding-real-valid-proof')
        f, inputs = self.flow('v2-head-revoked')
        cfg, trust = self.configuration(f, inputs)
        before = len(self.runtime_audit())
        state = self.state(f)
        self.revoke(f)
        run, result = self.invoke(cfg, trust)
        assert run['exitCode'] == 1 and not result['UseCommitted'] and len(self.runtime_audit()) == before and self.state(f) == state, run
        self.mark('independent-head-revoke-refuses-restored-capsule-before-real-Kubernetes')
        events = self.kubernetes.audit()
        runtime = [e for e in events if e.get('userAgent') == 'aprime-executor/v2']
        witness = [e for e in events if e.get('userAgent') == 'aprime-observation-witness/v1']
        assert len(runtime) == 1 and runtime[0]['user']['username'] == kube.MUTATE and runtime[0]['verb'] == 'create' and runtime[0]['requestURI'] == kube.COLLECTION + '?fieldManager=a-prime-executor' and runtime[0]['responseStatus']['code'] == 201, runtime
        assert runtime[0]['responseObject']['metadata']['uid'] == self.created_uid
        assert len(witness) == 6 and all(e['user']['username'] == kube.OBSERVE and e['verb'] == 'get' and e['requestURI'] == kube.TARGET for e in witness), witness
        assert [e['responseStatus']['code'] for e in witness] == [200, 200, 200, 200, 404, 404]
        assert all('system:masters' not in e['user'].get('groups', []) for e in runtime + witness)
        self.runtime_events = runtime + witness
        self.mark('actual-apiserver-audit-one-v2-Create-six-distinct-Witness-GETs')

    def close(self):
        clean = True
        try:
            if self.kubernetes:
                self.kubernetes.close()
                clean = self.kubernetes.report.get('cleaned') is True
        finally:
            clean = super().close() is True and clean
        return clean


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--kind-subnet', required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)

    def pins():
        paths = [p for name in ('cmd', 'internal', 'conformance', 'sql', 'scripts') for p in (ROOT / name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        paths += list(ROOT.glob('*.go')) + [ROOT / 'go.mod', ROOT / 'go.sum', ROOT / 'k8s/jenkins/admission.json',
            ROOT / 'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py', args.kind.resolve(), args.kubectl.resolve(), args.cilium_manifest.resolve()]
        return {str(p.resolve()): common.digest(p.read_bytes()) for p in sorted(set(paths))}

    report = dict(passed=False, cleanup=False, sourceDigests=pins(), terminalV2Enabled=False)
    suite = None
    start = time.monotonic()
    try:
        private = ROOT / 'tmp/security-runs'
        private.mkdir(mode=0o700, parents=True, exist_ok=True)
        assert private.stat().st_mode & 0o777 == 0o700
        with tempfile.TemporaryDirectory(prefix='executor-v2-kind-', dir=private) as tmp:
            suite = Suite(out, qualified.GO, qualified.PG, Path(tmp), '172.30.223.0/24', kind=args.kind, kubectl=args.kubectl,
                subnet=args.kind_subnet, manifest=args.cilium_manifest, oci=args.oci_directory)
            try:
                suite.setup()
                suite.cases()
                report.update(passed=True, versions=suite.versions,
                    binaryDigests={p.name: common.digest(p.read_bytes()) for p in sorted(suite.binary.iterdir()) if p.is_file()})
            finally:
                report['cleanup'] = suite.close() is True
    except Exception as error:
        report.update(passed=False, errorType=type(error).__name__, diagnostic=str(error))
    if suite:
        report.update(checks=suite.checks, processes=suite.processes, observationProcesses=suite.inspect_processes, captures=suite.captures,
            runtimeAudit=suite.runtime_events, actualPod=getattr(suite, 'runtime_pod', None), runtimeProbe=getattr(suite, 'runtime_probe', None),
            actualReplicaSet=getattr(suite, 'replica_set', None),
            commands=suite.run.commands, stateReads=suite.state_reads, authorityCommands=suite.floor.commands,
            sqlSessions=[dict(name=c.name, transcript=c.transcript) for c in suite.all_cases])
    report['sourcesUnchanged'] = report['sourceDigests'] == pins()
    report['seconds'] = time.monotonic() - start
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out / 'report.json').write_bytes(common.encoded(report, True))
    print('PASS: actual qualified v2 Kubernetes/independent Witness; terminal v2 remains closed' if report['passed'] else 'FAIL: v2 kind or mandatory condition')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
