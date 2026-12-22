#!/usr/bin/env python3
"""Install an independent anchor and verify one new Create in the local contour."""

import argparse
import base64
from contextlib import contextmanager
import copy
import datetime as dt
import ipaddress
import json
import os
from pathlib import Path
import runpy
import shutil
import ssl
import subprocess
import tempfile
import time
from types import SimpleNamespace
import uuid

PROFILE = Path(__file__).resolve().parent
ops = runpy.run_path(str(PROFILE / 'dispatch-local.py'))
ROOT, STATE, TRANSITION = (ops[name] for name in ('ROOT', 'STATE', 'TRANSITION'))
local, common, kube, require = (ops[name] for name in ('local', 'common', 'kube', 'require'))
restore = ops['restore']
anchor_fixture = runpy.run_path(str(ROOT / 'conformance/dispatchanchor/check.py'))
q = restore['q']
source = ops['CONTAINERS']['operationstore']
fence = ops['CONTAINERS']['fence']
TARGET_NAME = 'test-app-anchor'
SCOPE = 'coordination-anchored'
MUTATE = 'aprime-dispatch-proxy-v2'
OBSERVE = 'aprime-dispatch-witness-v2'


def save(path, value):
    """Publish a private operator record atomically on the project filesystem."""
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='dispatch-record-', delete=False) as handle:
        staging = Path(handle.name)
        handle.write(common.encoded(value, True))
        handle.flush()
        os.fsync(handle.fileno())
    try:
        staging.replace(path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        staging.unlink(missing_ok=True)


def wait_for(check, diagnostic, seconds=30):
    until = time.monotonic() + seconds
    while not check():
        require(time.monotonic() < until, diagnostic)
        time.sleep(.15)


def source_sql(database, sql):
    return local.sql(source, database, sql)


class Installed(ops['Bootstrap']):
    """Prepare an anchored dispatch against the existing local installation.

    Reuse the enrolled database and policy-head endpoints and pins, select this
    fixture's target and scope, and supply the independent anchor when constructing its
    command profile.
    """

    target, scope = TARGET_NAME, SCOPE
    client_directory = 'client'
    epoch_holder, flow_name = 'local-anchored-dispatch', 'working-anchored-create'

    def __init__(self, output, scratch, kubectl, previous, old_config, old_request):
        args = SimpleNamespace(kind=kubectl, kubectl=kubectl, cilium_manifest=output, oci_directory=output,
                               source_subnet='172.30.231.0/24', policy_subnet='172.30.232.0/24',
                               kind_subnet='172.30.233.0/24', fence_subnet='172.30.234.0/24')
        super().__init__(output, scratch, args, {})
        self.database = previous['Route']['Database']['Name']
        self.address, self.port = (previous['Route']['Database'][key] for key in ('Address', 'Port'))
        self.db_pin = previous['Route']['Database']['TLS']['LeafSPKIDigest']
        policy_db = previous['Route']['Authority']
        self.floor.address, self.floor.port = policy_db['Address'], policy_db['Port']
        self.floor.pin = policy_db['TLS']['LeafSPKIDigest']
        self.authority.aid = previous['Scope']['AuthorityID']
        self.authority.lid = previous['Scope']['LineageID']
        self.authority.connection = previous['Fence']
        self.authority.client = STATE / 'fence-client'
        self.authority_client = STATE / 'policy-client'
        self.now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        self.previous = previous
        self.old_config = old_config
        self.old_request = old_request
        # Scoped Unix peer sessions are enabled only for this operator phase.
        def as_postgres(psql):
            def peer_command(*args, **kwargs):
                command = psql(*args, **kwargs)
                return command[:3] + ['-u', 'postgres'] + command[3:]
            return peer_command

        self.stand.psql = as_postgres(self.stand.psql)
        self.floor.psql = as_postgres(self.floor.psql)

    def load_custody(self):
        custody = STATE / 'enrollment'
        self.clients = {}
        for purpose in ('authorizer', 'intake', 'guard'):
            folder = self.temporary / purpose
            local.copy_files(custody / purpose, folder, ops['DB_FILES'])
            self.clients[purpose] = folder
        self.client = self.temporary / 'executor'
        local.copy_files(STATE / self.client_directory, self.client, ops['CLIENT_FILES'])
        for name in ('issuer', 'artifact', 'policy-root-v2', 'platform-root-v2'):
            shutil.copyfile(custody / 'signers' / (name + '.key'), self.private / (name + '.key'))
            self.openssl(['pkey', '-in', f'/sign/{name}.key', '-pubout', '-outform', 'DER', '-out', f'/sign/{name}.der'])
        public = lambda name: (self.private / (name + '.der')).read_bytes()[12:]
        self.public, self.artifact_public, self.policy_public, self.platform_public = (
            public(name) for name in ('issuer', 'artifact', 'policy-root-v2', 'platform-root-v2'))
        self.policy = local.read(STATE / 'enrollment-evidence/public/000-authorizer-authorize.json')['Policy']
        self.key_digest = common.digest(self.public)
        cfg = self.old_config['Executor']
        policy = cfg['Policy']
        self.platform_anchor = policy['PlatformAnchor']
        self.unused = {name: policy[name] for name in ('WitnessKeyDigest', 'OutcomeKeyDigest')}
        old_work = ops['work_directory'](self.previous['QualificationWork'])
        capsule = local.read(old_work / 'capsule.json')
        doc = json.loads(base64.b64decode(capsule['payload']))
        frame = json.loads(base64.b64decode(doc['QualificationEnvelope']))
        self.qualification = json.loads(base64.b64decode(frame['payload']))
        self.qualification_revision = self.qualification['revision']
        require(self.key_digest == self.policy['authority']['publicKeyDigest']
                and self.policy_public == base64.b64decode(policy['Anchor']['PublicKey'], validate=True)
                and self.platform_public == base64.b64decode(cfg['PlatformPublicKey'])
                and common.digest(self.artifact_public) == doc['Policy']['Value']['Artifact']['Authority']['publicKeyDigest'],
                'retained operator signing custody differs from its pins')

    def attach_cluster(self, kubectl):
        stand = kube.Stand(STATE / 'cluster/kind', kubectl, kubectl, None, self.out, self.out, self.out,
                           client_certificate_seconds=ops['DAYS'] * 86400, additional_audit_users=(MUTATE, OBSERVE))
        stand.name = ops['prefix'] + '-kind'
        stand.endpoint = self.old_config['Executor']['Kubernetes']['Endpoint']
        stand.server_name = self.old_config['Executor']['Kubernetes']['TLS']['ServerName']
        stand.ca = STATE / 'client/kube-ca.pem'
        stand.image = self.old_config['Executor']['Policy']['ExpectedPlatform']['target']['image']
        stand.protected = json.loads(base64.b64decode(self.old_request['Template']))
        require(stand.protected['metadata']['name'] == self.old_config['Executor']['Policy']['ExpectedPlatform']['target']['deployment']
                and stand.protected['metadata']['namespace'] == kube.NAMESPACE, 'unexpected retained Kubernetes workload')
        stand.protected['metadata']['name'] = self.target
        stand.protected['spec']['selector']['matchLabels'] = {'app': self.target}
        stand.protected['spec']['template']['metadata']['labels'] = {'app': self.target}
        self.kubernetes = stand

    def input(self):
        """Use a new signed revision of a staged intent only before any local consume."""
        value = super().input()
        cluster = q(str(uuid.UUID(self.old_request['Expected']['Marker']['Gate']['Cluster'])))
        head = source_sql(self.database, f"""
SELECT jsonb_build_object('IntentID',h.intent_id,'Stream',h.stream,'Version',h.version,
 'Revision',h.revision,'Consumed',EXISTS (
    SELECT 1 FROM pipeline_admission.plans p
    JOIN pipeline_admission.effects e USING(plan_id)
    JOIN pipeline_core.effect_attempts a USING(effect_id)
    JOIN aprime_gate.markers m ON m.attempt_id=a.attempt_id::text
    JOIN aprime_gate.use_events u USING(store_uuid,cluster_id,marker_id)
    WHERE p.intent_id=h.intent_id AND u.state='use_authorized'))
FROM pipeline_admission.heads h JOIN pipeline_core.accepted_intents i
  ON (h.intent_id,h.revision)=(i.intent_id,i.revision)
WHERE i.cluster_identity_id={cluster} AND i.owner_instance_id={q(kube.OWNER)}
  AND i.namespace={q(kube.NAMESPACE)} AND i.workload_name={q(self.target)} AND i.container_name='app';
""")
        if head:
            current = json.loads(head)
            require(not current['Consumed'] and current['Version']==current['Revision'],
                    'staged intent requires reconciliation before another release')
            value['Context']['Intent'].update(intent_id=current['IntentID'], stream=current['Stream'],
                                              revision=current['Revision']+1)
            value['Head'] = current['Version']
        return value

    def reserve(self, flow):
        joined = restore['owned'].joined
        text = flow.worker.value(joined.sql('reserve_admitted_dispatch', flow.aid, self.lane, flow.command, flow.episode, 0))
        flow.command_body = json.loads(text)
        return text


def prepare_cluster(suite, previous_uid, transition):
    """Keep the old Deployment and switch exact-name Create authority to v2."""
    stand = suite.kubernetes
    old = json.loads(stand.kube('-n', kube.NAMESPACE, 'get', 'deployment', kube.NAME, '-o', 'json'))
    require(old['metadata']['uid'] == previous_uid and old['spec']['template']['spec']['containers'][0]['image'] == stand.image,
            'retained deployment or pinned image changed')
    binding = stand.role_binding('mutate', MUTATE)
    stand.kube('apply', '-f', '-', data=json.dumps(binding))
    rule = {'apiGroups': ['apps'], 'resources': ['deployments'], 'resourceNames': [TARGET_NAME], 'verbs': ['get']}
    observe = stand.role_binding('observe-anchor', OBSERVE)
    role = {'apiVersion': 'rbac.authorization.k8s.io/v1', 'kind': 'Role', 'metadata': observe['metadata'], 'rules': [rule]}
    stand.kube('apply', '-f', '-', data=json.dumps({'apiVersion': 'v1', 'kind': 'List', 'items': [role, observe]}))

    policy_name = 'executor-v2-deployment'
    policy = json.loads(stand.kube('get', 'validatingadmissionpolicy', policy_name, '-o', 'json'))
    rules = policy['spec']['validations']
    old_rule = f"object.metadata.name == '{kube.NAME}' && object.spec.replicas == 1"
    new_rule = (f"(object.metadata.name == '{TARGET_NAME}' || "
                f"(request.operation == 'UPDATE' && object.metadata.name == '{kube.NAME}')) && object.spec.replicas == 1")
    indexes = [i for i, item in enumerate(rules) if item['expression'] in (old_rule, new_rule)]
    require(len(indexes) == 1, 'exact enrolled Deployment admission rule changed')
    if rules[indexes[0]]['expression'] == old_rule:
        patch = [{'op': 'replace', 'path': f'/spec/validations/{indexes[0]}/expression', 'value': new_rule}]
        stand.kube('patch', 'validatingadmissionpolicy', policy_name, '--type=json', '-p', json.dumps(patch))
    quota = json.loads(stand.kube('-n', kube.NAMESPACE, 'get', 'resourcequota', 'one-workload', '-o', 'json'))
    require(quota['spec']['hard'].get('pods') in ('1', '2'), 'unexpected enrolled quota')
    if quota['spec']['hard']['pods'] == '1':
        stand.kube('-n', kube.NAMESPACE, 'patch', 'resourcequota', 'one-workload', '--type=merge',
                   '-p', '{"spec":{"hard":{"pods":"2"}}}')

    if not transition.get('AuditReady'):
        audit_path = STATE / 'cluster/kind/runtime-audit.json'
        audit = local.read(audit_path)
        users = audit['rules'][0]['users']
        require(set(users) in ({kube.MUTATE, kube.OBSERVE}, {kube.MUTATE, kube.OBSERVE, MUTATE, OBSERVE}),
                'unexpected audit principals')
        audit['rules'][0]['users'] = [kube.MUTATE, kube.OBSERVE, MUTATE, OBSERVE]
        # The node's read-only bind refers to this inode.
        audit_path.write_bytes(common.encoded(audit))
        local.docker('restart', '--time', '15', ops['CONTAINERS']['kubernetes'], timeout=45)
        def ready():
            try:
                return stand.kube('get', '--raw', '/readyz').strip() == 'ok'
            except RuntimeError:
                return False
        wait_for(ready, 'registered Kubernetes API did not restart', 60)
        stand.call([stand.kubectl, '--kubeconfig', str(stand.kubeconfig), '--request-timeout=65s',
                    '-n', 'kube-system', 'rollout', 'status', 'daemonset/cilium', '--timeout=60s'], timeout=70)
        require(ops['topology']() == suite.previous['Topology'], 'restarted cluster lost its registration')
        transition['AuditReady'] = True
        save(TRANSITION, transition)
    stand.report['server_version'] = json.loads(stand.kube('get', '--raw', '/version'))
    stand.report['image_loads'] = [dict(reference=stand.image, retainedDeploymentUID=previous_uid)]

    retired = ssl.create_default_context(cafile=str(stand.ca))
    retired.load_cert_chain(str(STATE/'client/kube.pem'), str(STATE/'client/kube.key'))
    stand.clients['retired'] = retired
    path = kube.COLLECTION + '?dryRun=All'
    code, status = stand.request('retired', 'POST', path, stand.protected)
    require(code == 403 and 'cannot create resource' in status.get('message', ''), 'old Create credential remains active')
    credentials = {}
    for purpose, user in (('mutate', MUTATE), ('observe', OBSERVE)):
        name = purpose + '-anchor-' + uuid.uuid4().hex[:8]
        suite.key(name)
        kube.certificates.Stand.issue(stand, suite.private, name, user, expiration_seconds=ops['DAYS'] * 86400)
        stand.clients[purpose] = stand.clients[name]
        credentials[purpose] = name
    stand.capture_identity(suite.private, mutator=credentials['mutate'])
    original = suite.old_config['Executor']['Session']
    require(stand.identity == original['ClusterIdentity'] and stand.credential != original['CredentialDigest'],
            'cluster registration or new client identity differs')
    suite.endpoint, suite.api_pin, suite.credential = stand.endpoint, stand.pin, stand.credential
    for extension in ('pem', 'key'):
        shutil.copyfile(suite.private / (credentials['mutate'] + '.' + extension), suite.client / ('kube.' + extension))
    wait_for(lambda: stand.request('mutate', 'POST', path, stand.protected)[0] == 201,
             'new exact Create admission did not converge')
    wrong = copy.deepcopy(stand.protected)
    wrong['metadata']['name'] = kube.NAME
    code, status = stand.request('mutate', 'POST', path, wrong)
    require(code == 403 and policy_name in status.get('message', ''), 'new credential can Create the retired target')
    require(stand.request('observe', 'GET', kube.COLLECTION + '/' + TARGET_NAME)[0] == 404, 'new target already exists')


@contextmanager
def local_roles(suite):
    """Permit only the local PostgreSQL OS operator to open exact scoped LOGIN sessions."""
    roles = ('opstore_writer', 'opstore_controller', 'opstore_witness', 'admit_platform',
             'admit_intake_a', 'admit_planner_a', 'admit_worker_a', 'admit_observer_a', 'admit_guard_a',
             'admit_coordinator_a', restore['owned'].joined.EXECUTOR)
    hba = source_sql('postgres', 'SHOW hba_file')
    ident = source_sql('postgres', 'SHOW ident_file')
    command = ['exec', '-i', '-u', 'postgres', source]
    pending = STATE / 'anchor-peer-restore.json'

    def write(path, data):
        local.docker(*command, 'dd', 'of=' + path, 'status=none', data=data)

    def restore_peer(original):
        require(set(original) == {hba, ident}, 'peer restore paths changed')
        for path, data in original.items():
            write(path, data)
        require(source_sql('postgres', 'SELECT pg_reload_conf()') == 't', 'restore of peer policy failed')
        require(all(local.docker(*command, 'cat', path) == data for path, data in original.items()),
                'OperationStore peer policy was not restored')
        pending.unlink()

    if pending.exists():
        restore_peer(local.read(pending))
    original = {path: local.docker(*command, 'cat', path) for path in (hba, ident)}
    require('local all all reject\n' in original[hba] and 'dispatch_local_operator' not in original[ident],
            'unexpected OperationStore peer policy')
    rule = f'local {suite.database} {",".join(roles)} peer map=dispatch_local_operator\n'
    save(pending, original)
    try:
        write(ident, original[ident] + '\n' + ''.join(f'dispatch_local_operator postgres {role}\n' for role in roles))
        write(hba, original[hba].replace('local all all reject\n', rule + 'local all all reject\n', 1))
        for view in ('pg_hba_file_rules', 'pg_ident_file_mappings'):
            require(source_sql('postgres', f'SELECT count(*) FROM {view} WHERE error IS NOT NULL') == '0',
                    'invalid scoped peer configuration')
        require(source_sql('postgres', 'SELECT pg_reload_conf()') == 't', 'OperationStore reload failed')
        def ready():
            try:
                return local.sql(source, suite.database, 'SELECT session_user', role='admit_platform') == 'admit_platform'
            except RuntimeError:
                return False
        wait_for(ready, 'scoped local coordinator LOGIN is unavailable', 6)
        yield
    finally:
        for case in suite.all_cases:
            case.dispose()
        restore_peer(original)


def provision_lane(suite, transition):
    """Append separate target membership and lane. Existing scope rows are retained."""
    old = q(suite.previous['Scope']['ScopeID'])
    sid, lane = q(suite.scope), q(transition['LaneID'])
    suite.lane = transition['LaneID']
    source_sql(suite.database, f"""
BEGIN;
WITH enrolled AS (
 INSERT INTO aprime_gate.scopes(store_uuid,cluster_id,domain_id,placement_id,coordination_id,namespace,deployment)
 SELECT store_uuid,cluster_id,domain_id,placement_id,{sid},namespace,{q(suite.target)}
 FROM aprime_gate.scopes WHERE coordination_id={old}
 ON CONFLICT DO NOTHING RETURNING store_uuid,cluster_id
)
UPDATE aprime_gate.gates g SET scope_set_version=g.scope_set_version+1
FROM enrolled e WHERE (g.store_uuid,g.cluster_id)=(e.store_uuid,e.cluster_id);
INSERT INTO aprime_gate.executor_scopes
 SELECT login,store_uuid,cluster_id,domain_id,placement_id,{sid}
 FROM aprime_gate.executor_scopes WHERE coordination_id={old} ON CONFLICT DO NOTHING;
INSERT INTO pipeline_admission.dispatch_lanes
 SELECT {lane},scope_id,store_uuid,cluster_id,domain_id,placement_id,{sid},
        worker_login,worker_oid,executor_login,executor_oid,owner_annotation
 FROM pipeline_admission.dispatch_lanes WHERE coordination_id={old} ON CONFLICT DO NOTHING;
COMMIT;
""")
    require(source_sql(suite.database, f"""
SELECT count(*) FROM aprime_gate.scopes s JOIN pipeline_admission.dispatch_lanes l
USING(store_uuid,cluster_id,domain_id,placement_id,coordination_id)
WHERE l.lane_id={lane} AND s.coordination_id={sid} AND s.deployment={q(suite.target)};
""") == '1', 'new scope membership or producer lane differs')


def provision_anchor(suite, transition, subnet):
    anchor = anchor_fixture['Anchor'](suite, subnet, storage=STATE / 'anchor-data', owner_label=local.LABEL)
    anchor.name, anchor.network, anchor.aid = ops['ANCHOR_CONTAINER'], ops['ANCHOR_NETWORK'], transition['AnchorID']
    installed = STATE / 'anchor-connection.json'
    if installed.exists():
        anchor.connection = local.read(installed)
        require(anchor.connection['Address'] == ops['topology'](True)['anchor']['Address'], 'anchor endpoint changed')
        return anchor
    require(not local.docker('ps', '-aq', '--filter', f'name=^/{anchor.name}$').strip()
            and not local.docker('network', 'ls', '-q', '--filter', f'name=^{anchor.network}$').strip(),
            'unrecorded anchor resources require inspection')
    anchor.storage.mkdir(mode=0o755, exist_ok=True)
    anchor.setup()
    local.persist_database(anchor.name, anchor.database, ('ca.pem', 'server.pem', 'server.key'), (anchor.principal,))
    local.copy_files(anchor.client, STATE/'anchor-client', ops['DB_FILES'])
    local.copy_files(suite.private, STATE/'enrollment/anchor-ca', ('dispatch-anchor-ca.pem', 'dispatch-anchor-ca.key'))
    save(installed, anchor.connection)
    return anchor


def journal_key(pin):
    return ','.join(q(pin[name]) for name in ('AuthorityID', 'LineageID', 'ScopeID'))


def enroll_anchor(authority, anchor, pin, *, retired):
    """Bind one reconciled journal head, never reseed an existing anchor."""
    scope = journal_key(pin)
    key = f'{q(anchor.aid)},{scope}'
    bound = authority.sql(f"""
SELECT anchor_id FROM dispatch_fence_core.anchored_scopes
WHERE (authority_id,lineage_id,scope_id)=({scope});
""")
    if bound:
        require(bound == anchor.aid, 'journal already bound to a different anchor')
        baseline = authority.sql(f'SELECT dispatch_fence_core.journal_head({scope})')
    else:
        baseline = authority.sql(f'SELECT dispatch_fence_core.bind_anchor({scope},{q(anchor.aid)})')
    require(baseline.startswith('sha256:') and len(baseline) == 71, 'missing source journal head')
    existing = anchor.sql(f"""
SELECT h.digest FROM dispatch_anchor_core.scopes s JOIN dispatch_anchor_core.history h
USING(anchor_id,authority_id,lineage_id,scope_id,revision)
WHERE (s.anchor_id,s.authority_id,s.lineage_id,s.scope_id)=({key})
  AND s.revision=1 AND (s.halted_at IS NOT NULL)={str(retired).upper()};
""")
    if existing:
        require(existing == baseline, 'anchor already differs from the reconciled baseline')
        return baseline
    enrollment = (f'SELECT dispatch_anchor_core.halt({key});' if retired else
                  f'INSERT INTO dispatch_anchor_core.principals SELECT {key},rolname,oid FROM pg_roles WHERE rolname={q(anchor.principal)};')
    anchor.sql(f"""
BEGIN;
INSERT INTO dispatch_anchor_core.scopes(anchor_id,authority_id,lineage_id,scope_id) VALUES ({key});
INSERT INTO dispatch_anchor_core.history(anchor_id,authority_id,lineage_id,scope_id,revision,digest) VALUES ({key},1,{q(baseline)});
{enrollment}
COMMIT;
""")
    return baseline


def enroll_journal(suite, anchor, transition, prior):
    authority = suite.authority
    if authority.sql("SELECT to_regclass('dispatch_fence_core.anchored_scopes') IS NOT NULL") == 'f':
        authority.sql((ROOT/'sql/dispatchfence/003_journal_continuity.sql').read_text())
    require(authority.uses() == [prior['Retained']['Fence']['Use']], 'unreconciled prior dispatch history')
    old_pin = suite.previous['Scope']
    retired = enroll_anchor(authority, anchor, old_pin, retired=True)
    pin = dict(old_pin, ScopeID=SCOPE)
    scope = journal_key(pin)
    current = authority.sql(f'SELECT epoch,opened FROM dispatch_fence_core.scopes WHERE (authority_id,lineage_id,scope_id)=({scope})')
    if not current:
        fence_digest = common.digest(common.encoded(dict(cluster=suite.kubernetes.registration, retiredBaseline=retired,
                                                          oldCreateStatus=403, topology=ops['topology'](True))))
        reconciliation = common.digest(common.encoded(dict(target=TARGET_NAME, observed=404, prior=prior['Deployment'])))
        authority.sql(f"""
BEGIN;
INSERT INTO dispatch_fence_core.scopes(authority_id,lineage_id,scope_id,store_id,domain_id)
 SELECT {scope},store_id,domain_id FROM dispatch_fence_core.scopes
 WHERE (authority_id,lineage_id,scope_id)=({journal_key(old_pin)});
INSERT INTO dispatch_fence_core.principals
 SELECT {scope},rolname,oid,1 FROM pg_roles WHERE rolname={q(authority.principal)};
SELECT dispatch_fence_core.open_scope({scope},1,{q(transition['Ceremony'])},{q(fence_digest)},{q(reconciliation)});
COMMIT;
""")
    else:
        require(current == '1|t', 'new journal scope is unavailable')
    return pin, enroll_anchor(authority, anchor, pin, retired=False), retired


def revoke_previous_policy(suite):
    """Retire the old policy head using the separately controlled publisher."""
    enrollment = q(suite.old_config['Executor']['Policy']['Head']['EnrollmentID'])
    previous = suite.floor.sql(f"""
SELECT h.revision,e.payload_digest,e.active
FROM policy_head_core.heads h JOIN policy_head_core.history e USING(enrollment_id,revision)
WHERE h.enrollment_id={enrollment};
""").strip().split('|')
    require(len(previous)==3 and previous[2] in ('t','f'), 'prior policy head cannot be reconciled')
    revision, digest, active = previous
    if active=='t':
        suite.floor.sql(f"SELECT policy_head_api.publish({enrollment},{int(revision)},{q(digest)},{q(digest)},false);")


def fresh_work(suite, transition, *, record=TRANSITION):
    provision_lane(suite, transition)
    with local_roles(suite):
        epoch, current = source_sql(suite.database, f"""
SELECT f.current_epoch,e.state='active' AND e.holder_id={q(suite.epoch_holder)}
    AND e.lease_expires_at>clock_timestamp()+interval '3 minutes'
FROM pipeline_core.executor_fence f JOIN pipeline_core.executor_epochs e ON e.epoch=f.current_epoch;
""").split('|')
        if current!='t':
            new = local.sql(source, suite.database, f"""
SELECT pipeline_api.manage_admission_epoch(gen_random_uuid(),{int(epoch)},'advance',{q(suite.epoch_holder)},600000);
""", role='admit_platform')
            require(int(new) == int(epoch) + 1, 'OperationStore executor epoch did not advance')
        previous = transition.get('QualificationRevision', suite.qualification_revision)
        suite.qualification_revision = previous
        transition['QualificationRevision'] = previous + 1
        save(record, transition)
        flow, inputs = suite.flow(suite.flow_name, database=suite.database)
        return suite.protect(flow, inputs, False)


def build_proxy(suite, revision):
    mounts = [(ROOT, '/src', True), (ROOT/'tmp/security-tools/modcache', '/modules', True),
              (ROOT/'tmp/security-tools/gocache', '/cache', False), (suite.binary, '/bin-out', False)]
    env = ['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0']
    for name, package in (('release-fixture','./conformance/releaseadmission/fixture'),
                          ('aprime-dispatch-proxy','./cmd/aprime-dispatch-proxy')):
        suite.run.checked_container(mounts,
            ['go','build','-buildvcs=false','-trimpath','-o','/bin-out/'+name,package], env=env, work='/src')
    return ops['build_image'](suite, revision)


def run(args):
    require(ops['operator_file']().name == 'operator.json', 'anchored profile is already active')
    previous = local.read(STATE/'operator.json')
    old = previous['QualificationWork']
    old_folder = ops['work_directory'](old)
    config = ops['approved_config'](previous, old, old_folder)
    old_request = local.read(old_folder/'request.json')
    prior = ops['verify_create'](args.kubectl, legacy=True)
    before = ops['delivery_snapshot']()
    require(not local.docker('ps','-q','--filter','label=com.docker.compose.service=dispatch-proxy').strip(),
            'a proxy job is still running')
    revision = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    ids = ('AnchorID', 'LaneID', 'Ceremony')
    transition = local.read(TRANSITION) if TRANSITION.exists() else {name:str(uuid.uuid4()) for name in ids}
    require('AttemptedWork' not in transition, 'a previous launch requires reconciliation before any new Create')
    save(TRANSITION, transition)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.output/'public').mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix='anchor-rollout-', dir=STATE) as directory:
        suite = Installed(args.output, Path(directory), args.kubectl, previous, config, old_request)
        suite.load_custody()
        image = build_proxy(suite, revision)
        anchor = provision_anchor(suite, transition, args.anchor_subnet)
        suite.attach_cluster(args.kubectl)
        prepare_cluster(suite, prior['Deployment']['UID'], transition)
        revoke_previous_policy(suite)
        pin, baseline, retired = enroll_journal(suite, anchor, transition, prior)
        cfg, work = fresh_work(suite, transition)
        cfg.update(Version='aprime-dispatch-proxy/v2', Anchor=dict(ID=anchor.aid, Database=anchor.connection))
        cfg['Executor']['Policy']['PolicyFile'] = '/work/capsule.json'
        work_id = cfg['Work']['WorkID']
        require(cfg['Work'] == dict(pin, WorkID=work_id), 'fresh work scope changed')
        installed = dict(Version=ops['V2'], Project=local.PROJECT, Image=image, Topology=ops['topology'](True),
                         ComposeDigest=ops['compose_digest'](True), Scope=pin, Fence=cfg['Fence'], Anchor=cfg['Anchor'],
                         Route={key:cfg['Executor'][key] for key in ('Kubernetes','Database','Authority')}, QualificationWork=work_id)
        next_client = STATE/'client-v2'
        if next_client.exists():
            require({p.name for p in next_client.iterdir()} == set(ops['CLIENT_FILES']), 'unexpected staged client directory')
            for name in ops['CLIENT_FILES']:
                shutil.copyfile(suite.client/name,next_client/name)
        else:
            local.copy_files(suite.client, next_client, ops['CLIENT_FILES'])
        folder = STATE/'work'/work_id
        local.copy_files(suite.client, folder, ('request.json','capsule.json'))
        save(folder/'proxy.json',cfg)
        save(args.output/'prepared-operator.json',installed)
        transition['AttemptedWork'] = work_id
        save(TRANSITION,transition)

        process, job = ops['run_work'](installed,work_id)
        result = json.loads(process.stdout)
        save(args.output/'first-job.json', dict(Job=job, Result=result, Diagnostic=process.stderr.strip()))
        require(process.returncode==0 and result['UseCommitted'] and result['Response']['StatusCode']==201,
                'anchored Create refused: ' + process.stderr.strip())
        uses = suite.authority.uses()
        require(len(uses)==2 and uses[0]==prior['Retained']['Fence']['Use'] and uses[1]['work_id']==work_id
                and uses[1]['command_digest']==work['CommandDigest'], 'unexpected journal Use after Create')
        events = [e for e in suite.runtime_audit() if e['user']['username']==MUTATE]
        require(len(events)==1 and events[0]['verb']=='create' and events[0]['responseStatus']['code']==201,
                'anchored Create audit is missing or ambiguous')
        event = events[0]
        uid = event['responseObject']['metadata']['uid']
        target = kube.COLLECTION + '/' + TARGET_NAME
        status, deployment = suite.kubernetes.request('observe','GET',target)
        require(status==200 and deployment['metadata']['uid']==uid, 'independent Observe UID differs')
        head = suite.authority.sql(f'SELECT dispatch_fence_core.journal_head({journal_key(pin)})')
        anchor_receipt = dict(Revision=2,Baseline=baseline,Head=head)
        retained = ops['retained_anchor'](cfg,anchor_receipt)
        require(retained['Revision']==2 and head!=baseline,'the anchor did not advance once')
        replay, replay_job = ops['run_work'](installed,work_id)
        repeat = json.loads(replay.stdout)
        require(replay.returncode==1 and not repeat['UseCommitted'] and repeat['Response']['StatusCode']==0
                and suite.authority.uses()==uses and [e for e in suite.runtime_audit() if e['user']['username']==MUTATE]==events,
                'replay advanced the journal or reached Kubernetes')
        suite.kubernetes.kube('-n',kube.NAMESPACE,'rollout','status','deployment/'+TARGET_NAME,'--timeout=45s')
        old_live = ops['verify_create'](args.kubectl,legacy=True)
        require(old_live['Deployment']==prior['Deployment'] and old_live['Retained']['Fence']['Use']==uses[0],
                'prior Deployment or Use changed')
        require(ops['delivery_snapshot']()==before, 'delivery floor, checkpoint or containers changed')
        report = dict(passed=True,revision=revision,workID=work_id,image=image,deploymentUID=uid,
                      dispatchUse=uses[1],priorUse=uses[0],priorDeployment=old_live['Deployment'],
                      anchorReceipt=anchor_receipt,retiredScopeBaseline=retired,firstJob=job,replayJob=replay_job,
                      witnessGET=status,audit={key:event[key] for key in ('auditID','verb','requestURI','userAgent','responseStatus','stageTimestamp')})
        save(STATE/'rollout-v2.json',report)
        save(STATE/'operator-v2.json',installed)
        save(args.output/'rollout.json',report)
        save(args.output/'verify.json',ops['verify_create'](args.kubectl))
        print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kubectl',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--anchor-subnet',default='172.30.239.0/24')
    args=parser.parse_args()
    subnet=ipaddress.IPv4Network(args.anchor_subnet)
    require(__debug__ and subnet.is_private and subnet.prefixlen==24 and os.getuid()!=0
            and not any(os.getenv(k) for k in ('DOCKER_HOST','DOCKER_CONTEXT'))
            and local.docker('context','show').strip()=='default','expected a local Docker operator and a private /24')
    require(args.output.resolve().is_relative_to(ROOT/'tmp') and not args.output.exists(),
            'expected a new report directory inside project tmp')
    with ops['dispatch_lock']():
        run(args)


if __name__=='__main__':
    main()
