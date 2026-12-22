#!/usr/bin/env python3
"""Install the independent continuity registry and qualify one approved working Create."""

import argparse
import copy
import ipaddress
import json
import os
from pathlib import Path
import runpy
import shutil
import ssl
import subprocess
import tempfile
import uuid

PROFILE = Path(__file__).resolve().parent
anchored = runpy.run_path(str(PROFILE / 'dispatch-anchor-local.py'))
ops, local, common, kube, q, require, save = (
    anchored[key] for key in ('ops', 'local', 'common', 'kube', 'q', 'require', 'save'))
ROOT, STATE, TRANSITION = (ops[key] for key in ('ROOT', 'STATE', 'CONTINUITY_TRANSITION'))
restore = ops['restore']
TARGET = 'test-app-continuity'
SCOPE = 'coordination-continuity'
MUTATE, OBSERVE = anchored['MUTATE'], anchored['OBSERVE']


class Installed(anchored['Installed']):
    """Extend the anchored local dispatch fixture with a distinct target, scope and
    client directory for the continuity case.

    This keeps its enrolled work identifiable when the existing cluster and approval
    custody are shared.
    """

    target, scope = TARGET, SCOPE
    client_directory = 'client-v2'
    epoch_holder, flow_name = 'local-continuity-dispatch', 'working-continuity-create'


class Registry(restore['Authority']):
    """Own the local continuity registry database and its separately enrolled runtime
    login.

    The registry uses its own migration and privilege scope so the experiment can
    observe continuity decisions independently of the dispatch journal.
    """

    service = 'dispatch-continuity'
    database = 'dispatch_continuity'
    client_mount = '/continuity'
    principal = 'aprime_dispatch_continuity_proxy'
    role = 'aprime_dispatch_continuity_reader'
    migrations = ('sql/dispatchcontinuity/001_dispatch_continuity.sql',)

    def run(self, argv, data=None):
        if argv[:3] == ['docker', 'network', 'create']:
            argv = [*argv[:-1], '--label', local.LABEL, argv[-1]]
        return super().run(argv, data)


def patch(stand, kind, name, path, previous, desired, *scope):
    """Change only the expected Kubernetes field and reject concurrent replacement."""
    if previous != desired:
        change = [dict(op='test', path=path, value=previous), dict(op='replace', path=path, value=desired)]
        stand.kube(*scope, 'patch', kind, name, '--type=json', '-p', json.dumps(change))


def prepare_cluster(suite, previous_deployment):
    """Allow Create for one new name while retaining the previous deployments and audit."""
    stand = suite.kubernetes
    old_name = previous_deployment['Name']
    require(old_name == anchored['TARGET_NAME'] and previous_deployment['Namespace'] == kube.NAMESPACE,
            'unexpected working v2 target')
    policy_name = 'executor-v2-deployment'
    policy = json.loads(stand.kube('get', 'validatingadmissionpolicy', policy_name, '-o', 'json'))
    old = (f"(object.metadata.name == '{old_name}' || "
           f"(request.operation == 'UPDATE' && object.metadata.name == '{kube.NAME}')) && object.spec.replicas == 1")
    new = (f"(object.metadata.name == '{TARGET}' || (request.operation == 'UPDATE' && "
           f"object.metadata.name in ['{kube.NAME}', '{old_name}'])) && object.spec.replicas == 1")
    validations = policy['spec']['validations']
    indexes = [i for i, rule in enumerate(validations) if rule['expression'] in (old, new)]
    require(len(indexes) == 1, 'unexpected exact Create admission rule')
    index = indexes[0]
    patch(stand, 'validatingadmissionpolicy', policy_name, f'/spec/validations/{index}/expression',
          validations[index]['expression'], new)
    scope = ('-n', kube.NAMESPACE)
    quota = json.loads(stand.kube(*scope, 'get', 'resourcequota', 'one-workload', '-o', 'json'))
    pods = quota['spec']['hard']['pods']
    require(pods in ('2', '3'), 'unexpected working Pod quota')
    patch(stand, 'resourcequota', 'one-workload', '/spec/hard/pods', pods, '3', *scope)

    observe = json.loads(stand.kube(*scope, 'get', 'role', 'observe-anchor', '-o', 'json'))['rules']
    rule = dict(apiGroups=['apps'], resources=['deployments'], resourceNames=[old_name], verbs=['get'])
    extended = dict(rule, resourceNames=[old_name, TARGET])
    require(observe in ([rule], [extended]), 'unexpected scoped Observe role')
    patch(stand, 'role', 'observe-anchor', '/rules', observe, [extended], *scope)

    capture_cluster_clients(suite, previous_deployment)

    path = kube.COLLECTION + '?dryRun=All'
    anchored['wait_for'](lambda: stand.request('mutate', 'POST', path, stand.protected)[0] == 201,
                         'exact v3 target admission did not converge')
    for name in (kube.NAME, old_name):
        retired = copy.deepcopy(stand.protected)
        retired['metadata']['name'] = name
        code, result = stand.request('mutate', 'POST', path, retired)
        require(code == 403 and policy_name in result.get('message', ''), 'previous Create target remains allowed')
    require(stand.request('observe', 'GET', kube.COLLECTION + '/' + TARGET)[0] == 404, 'v3 target already exists')
    return dict(newDryRun=201, previousDryRun=403, preCreateObserve=404)


def capture_cluster_clients(suite, previous_deployment, *, observer_seconds=ops['DAYS'] * 86400):
    """Capture the installed mutator and an independent Observe session for an exact qualification."""
    stand = suite.kubernetes
    users = local.read(STATE/'cluster/kind/runtime-audit.json')['rules'][0]['users']
    require(MUTATE in users and OBSERVE in users, 'existing Kubernetes actors are missing from audit')
    observed = 'observe-continuity-' + uuid.uuid4().hex[:8]
    suite.key(observed)
    kube.certificates.Stand.issue(stand, suite.private, observed, OBSERVE, expiration_seconds=observer_seconds)
    stand.clients['observe'] = stand.clients[observed]
    for extension in ('pem', 'key'):
        shutil.copyfile(suite.client/('kube.' + extension), suite.private/('retained-mutator.' + extension))
    trust = ssl.create_default_context(cafile=str(stand.ca))
    trust.load_cert_chain(str(suite.client/'kube.pem'), str(suite.client/'kube.key'))
    stand.clients['mutate'] = trust
    stand.capture_identity(suite.private, mutator='retained-mutator')
    old_session = suite.old_config['Executor']['Session']
    require(stand.identity == old_session['ClusterIdentity'] and stand.credential == old_session['CredentialDigest'],
            'registered cluster or current mutator changed')
    suite.endpoint, suite.api_pin, suite.credential = stand.endpoint, stand.pin, stand.credential
    stand.report['server_version'] = json.loads(stand.kube('get', '--raw', '/version'))
    stand.report['image_loads'] = [dict(reference=stand.image, retainedDeploymentUID=previous_deployment['UID'])]


def provision_registry(suite, subnet):
    """Install the separate PGDATA and mTLS endpoint before switching the active profile."""
    registry = Registry(suite, subnet, storage=STATE/'continuity-data', owner_label=local.LABEL)
    registry.name, registry.network = ops['CONTINUITY_CONTAINER'], ops['CONTINUITY_NETWORK']
    installed = STATE/'continuity-connection.json'
    if installed.exists():
        registry.connection = local.read(installed)
    else:
        require(not local.docker('ps', '-aq', '--filter', f'name=^/{registry.name}$').strip()
                and not local.docker('network', 'ls', '-q', '--filter', f'name=^{registry.network}$').strip()
                and not registry.storage.exists(), 'unrecorded registry resources require inspection')
        registry.storage.mkdir(mode=0o755)
        # STATE stays private. PostgreSQL's own UID must traverse the bind root.
        registry.storage.chmod(0o755)
        registry.setup()
        local.persist_database(registry.name, registry.database, ('ca.pem', 'server.pem', 'server.key'), (registry.principal,))
        local.copy_files(registry.client, STATE/'continuity-client', ops['DB_FILES'])
        local.copy_files(suite.private, STATE/'enrollment/continuity-ca',
                         ('dispatch-continuity-ca.pem', 'dispatch-continuity-ca.key'))
        save(installed, registry.connection)
    current = ops['topology'](True, True)['continuity']
    network = ops['inspect']('network', registry.network)
    container = ops['inspect']('container', registry.name)
    require(registry.connection['Address'] == current['Address'] and registry.connection['User'] == registry.principal
            and network['Labels'].get('aprime.delivery.work') == local.PROJECT
            and [item['Subnet'] for item in network['IPAM']['Config']] == [subnet]
            and container['HostConfig']['RestartPolicy']['Name'] == 'unless-stopped', 'registry endpoint or storage changed')
    registry.sql("ALTER SYSTEM SET log_line_prefix='%m [%p] %u@%d %a '; SELECT pg_reload_conf();")
    return registry


def install_gate(suite, registry, transition):
    """Bind the existing journal to its actual anchor incarnation and one registry LOGIN."""
    previous = suite.previous
    authority = suite.authority
    anchor = anchored['anchor_fixture']['Anchor'](suite, registry.subnet)
    anchor.name, anchor.aid = ops['ANCHOR_CONTAINER'], previous['Anchor']['ID']
    anchor.database, anchor.principal = (previous['Anchor']['Database'][k] for k in ('Name', 'User'))
    anchor.connection = previous['Anchor']['Database']
    aid, incarnation = q(anchor.aid), q(transition['Incarnation'])
    if anchor.sql("SELECT to_regclass('dispatch_anchor_core.incarnation_heads') IS NOT NULL") == 'f':
        anchor.sql((ROOT/'sql/dispatchanchor/002_recoverable_incarnation.sql').read_text())
    if authority.sql("SELECT to_regprocedure('dispatch_fence_core.anchor_journal(uuid)') IS NOT NULL") == 'f':
        authority.sql((ROOT/'sql/dispatchfence/004_recoverable_proxy.sql').read_text())
    instance = anchor.sql('SELECT dispatch_anchor_core.instance()')
    anchor.sql(f"""
BEGIN;
INSERT INTO dispatch_anchor_core.incarnations VALUES ({aid},{incarnation},{q(instance)}) ON CONFLICT DO NOTHING;
INSERT INTO dispatch_anchor_core.incarnation_heads VALUES ({aid},{incarnation}) ON CONFLICT DO NOTHING;
COMMIT;
""")
    old_pin = previous['Scope']
    pin = dict(old_pin, ScopeID=SCOPE)
    old, scope = map(anchored['journal_key'], (old_pin, pin))
    if not authority.sql(f'SELECT 1 FROM dispatch_fence_core.scopes WHERE (authority_id,lineage_id,scope_id)=({scope})'):
        reconciliation = common.digest(common.encoded(dict(Target=TARGET, Observed=404), True))
        fencing = common.digest(common.encoded(dict(Topology=ops['topology'](True, True), PreviousCreate=403), True))
        authority.sql(f"""
BEGIN;
INSERT INTO dispatch_fence_core.scopes(authority_id,lineage_id,scope_id,store_id,domain_id)
SELECT {scope},store_id,domain_id FROM dispatch_fence_core.scopes WHERE (authority_id,lineage_id,scope_id)=({old});
INSERT INTO dispatch_fence_core.principals
SELECT {scope},rolname,oid,1 FROM pg_roles WHERE rolname={q(authority.principal)};
SELECT dispatch_fence_core.open_scope({scope},1,{q(transition['Ceremony'])},{q(fencing)},{q(reconciliation)});
COMMIT;
""")
    require(authority.sql(f'SELECT epoch,opened FROM dispatch_fence_core.scopes WHERE (authority_id,lineage_id,scope_id)=({scope})')
            == '1|t', 'continuity journal scope is unavailable')
    baseline = anchored['enroll_anchor'](authority, anchor, pin, retired=False)
    anchor.sql(f"""
SELECT dispatch_anchor_core.halt({aid},{old})
WHERE EXISTS (SELECT 1 FROM dispatch_anchor_core.scopes
              WHERE (anchor_id,authority_id,lineage_id,scope_id)=({aid},{old}) AND halted_at IS NULL);
""")
    registry.sql(f"""
BEGIN;
INSERT INTO dispatch_continuity_core.incarnations VALUES ({aid},{incarnation},{q(instance)}) ON CONFLICT DO NOTHING;
INSERT INTO dispatch_continuity_core.heads(anchor_id,incarnation) VALUES ({aid},{incarnation}) ON CONFLICT DO NOTHING;
INSERT INTO dispatch_continuity_core.principals
SELECT {aid},{scope},rolname,oid FROM pg_roles WHERE rolname={q(registry.principal)} ON CONFLICT DO NOTHING;
COMMIT;
""")
    acl = 'uuid,uuid,text,bigint,uuid,uuid,text,text,text,text,uuid,text,uuid'
    require(authority.sql(f"""
SELECT has_function_privilege({q(authority.principal)},'dispatch_fence_api.burn_anchored({acl})','EXECUTE'),
       has_function_privilege({q(authority.principal)},'dispatch_fence_api.burn_recoverable({acl})','EXECUTE');
""") == 'f|t', 'old journal API still grants the runtime')
    require(anchor.sql(f"""
SELECT has_function_privilege({q(anchor.principal)},'dispatch_anchor_api.advance(uuid,uuid,uuid,text,text,text)','EXECUTE'),
       has_function_privilege({q(anchor.principal)},'dispatch_anchor_api.advance_recoverable(uuid,uuid,uuid,text,text,text,uuid,text)','EXECUTE');
""") == 'f|t', 'old anchor API still grants the runtime')
    require(registry.sql(f"""
SELECT has_schema_privilege({q(registry.principal)},'dispatch_continuity_core','USAGE'),
       has_function_privilege({q(registry.principal)},'dispatch_continuity_core.confirm(uuid,uuid,uuid,uuid,text,text,text,text)','EXECUTE'),
       has_function_privilege({q(registry.principal)},'dispatch_continuity_api.require_active(uuid,uuid,text,uuid,uuid,text)','EXECUTE');
""") == 'f|f|t', 'registry runtime has unexpected authority')
    config = dict(ID=anchor.aid, Incarnation=transition['Incarnation'], Instance=instance,
                  Database=anchor.connection, Continuity=registry.connection)
    receipt = ops['retained_continuity'](dict(Work=pin, Anchor=config))
    return pin, baseline, config, receipt


def proxy_events(suite):
    return [event for event in suite.runtime_audit() if event['user']['username'] == MUTATE]


def registry_event(registry, since):
    """Read the actual scoped SQL event without copying PostgreSQL credentials or raw logs."""
    process = subprocess.run(['docker', 'logs', '--since', since, registry.name], check=True,
                             capture_output=True, text=True, timeout=10)
    lines = (process.stdout + process.stderr).splitlines()
    prefix = f'{registry.principal}@{registry.database} aprime-dispatch-continuity/v1 '
    gates = [line for line in lines if prefix in line and 'SELECT dispatch_continuity_api.require_active(' in line]
    checked = [line for line in lines if prefix in line and 'SELECT TRUE' in line]
    require(len(gates) == len(checked) == 1, 'registry session evidence missing or ambiguous')
    return dict(RequireActive=gates[0], CommitLiveness=checked[0])


def qualify(suite, registry, operator, config, work, old_uses, baseline, output):
    """Dispatch once, join the registry event with the Kubernetes and journal receipts, then test replay."""
    wid = operator['QualificationWork']
    audit = proxy_events(suite)
    since = registry.sql("SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"')")
    registry.sql(f"ALTER ROLE {registry.principal} IN DATABASE {registry.database} SET log_statement='all';")
    try:
        process, job = ops['run_work'](operator, wid)
        result = json.loads(process.stdout)
        save(output/'first-job.json', dict(Job=job, Result=result, Diagnostic=process.stderr.strip()))
        require(process.returncode == 0 and result['UseCommitted'] and result['Response']['StatusCode'] == 201,
                'protected v3 Create refused: ' + process.stderr.strip())
        registry_proof = registry_event(registry, since)
    finally:
        registry.sql(f'ALTER ROLE {registry.principal} IN DATABASE {registry.database} RESET log_statement;')
    uses = suite.authority.uses()
    require(uses[:-1] == old_uses and uses[-1]['work_id'] == wid and uses[-1]['command_digest'] == work['CommandDigest'],
            'unexpected Dispatch Authority Use after v3 Create')
    events = proxy_events(suite)
    require(events[:-1] == audit and len(events) == len(audit)+1 and events[-1]['verb'] == 'create'
            and events[-1]['responseStatus']['code'] == 201
            and events[-1]['objectRef']['namespace'] == kube.NAMESPACE and events[-1]['objectRef']['name'] == suite.target,
            'exact v3 Kubernetes Create audit missing')
    event = events[-1]
    uid = event['responseObject']['metadata']['uid']
    status, deployment = suite.kubernetes.request('observe', 'GET', kube.COLLECTION + '/' + suite.target)
    require(status == 200 and deployment['metadata']['uid'] == uid, 'independent Observe UID differs')
    head = suite.authority.sql(f"SELECT dispatch_fence_core.journal_head({anchored['journal_key'](config['Work'])})")
    receipt = dict(Revision=2, Baseline=baseline, Head=head)
    require(ops['retained_anchor'](config, receipt)['Revision'] == 2 and head != baseline, 'anchor did not advance once')
    repeat, repeat_job = ops['run_work'](operator, wid)
    result = json.loads(repeat.stdout)
    require(repeat.returncode == 1 and not result['UseCommitted'] and result['Response']['StatusCode'] == 0
            and suite.authority.uses() == uses and proxy_events(suite) == events, 'repeat dispatched v3 work')
    suite.kubernetes.kube('-n', kube.NAMESPACE, 'rollout', 'status', 'deployment/'+suite.target, '--timeout=45s')
    return dict(passed=True, workID=wid, image=operator['Image'], deploymentUID=uid, dispatchUse=uses[-1],
                priorUses=old_uses, anchorReceipt=receipt, registrySession=registry_proof, firstJob=job,
                replayJob=repeat_job, witnessGET=status, kubernetes=suite.kubernetes.report['server_version']['gitVersion'],
                audit={key:event[key] for key in ('auditID','verb','user','requestURI','userAgent','responseStatus','stageTimestamp')})


def run(args):
    """Stage one transition under the dispatch lock and publish only a verified v3 route."""
    require(ops['operator_file']().name == 'operator-v2.json', 'expected the installed proxy v2 profile')
    previous = local.read(STATE/'operator-v2.json')
    revision = subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip()
    old = ops['work_directory'](previous['QualificationWork'])
    config = ops['approved_config'](previous, previous['QualificationWork'], old)
    prior = ops['verify_create'](args.kubectl, anchor_v2=True)
    legacy = ops['verify_create'](args.kubectl, legacy=True)
    require(not local.docker('ps', '-q', '--filter', f'label=com.docker.compose.project={local.PROJECT}',
                             '--filter', 'label=com.docker.compose.service=dispatch-proxy').strip(),
            'a dispatch job is still running')
    digest = common.digest((STATE/'operator-v2.json').read_bytes())
    if TRANSITION.exists():
        transition = local.read(TRANSITION)
        require(transition['Previous'] == digest and transition['Subnet'] == args.continuity_subnet,
                'continuity installation plan changed')
        require('AttemptedWork' not in transition, 'a previous v3 launch requires reconciliation before any new Create')
    else:
        transition = {name:str(uuid.uuid4()) for name in ('Incarnation', 'LaneID', 'Ceremony')}
        transition.update(Previous=digest, Subnet=args.continuity_subnet)
        save(TRANSITION, transition)
    before = ops['delivery_snapshot']()
    kind_started = ops['inspect']('container', ops['CONTAINERS']['kubernetes'])['State']['StartedAt']
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.output/'public').mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix='continuity-rollout-', dir=STATE) as directory:
        suite = Installed(args.output, Path(directory), args.kubectl, previous, config, local.read(old/'request.json'))
        suite.load_custody()
        image = anchored['build_proxy'](suite, revision)
        registry = provision_registry(suite, args.continuity_subnet)
        suite.attach_cluster(args.kubectl)
        probes = prepare_cluster(suite, prior['Deployment'])
        uses = suite.authority.uses()
        require(uses == [legacy['Retained']['Fence']['Use'], prior['Retained']['Fence']['Use']],
                'unreconciled working dispatch history')
        pin, baseline, anchor, continuity = install_gate(suite, registry, transition)
        anchored['revoke_previous_policy'](suite)
        cfg, work = anchored['fresh_work'](suite, transition, record=TRANSITION)
        cfg.update(Version='aprime-dispatch-proxy/v3', Anchor=anchor)
        cfg['Executor']['Policy']['PolicyFile'] = '/work/capsule.json'
        wid = cfg['Work']['WorkID']
        require(cfg['Work'] == dict(pin, WorkID=wid), 'approved v3 work scope changed')
        operator = dict(Version=ops['V3'], Project=local.PROJECT, Image=image, Topology=ops['topology'](True, True),
                        ComposeDigest=ops['compose_digest'](True, True), Scope=pin, Fence=cfg['Fence'], Anchor=anchor,
                        Route={key:cfg['Executor'][key] for key in ('Kubernetes','Database','Authority')}, QualificationWork=wid)
        folder = STATE/'work'/wid
        local.copy_files(suite.client, folder, ('request.json','capsule.json'))
        save(folder/'proxy.json', cfg)
        save(args.output/'prepared-operator.json', operator)
        transition['AttemptedWork'] = wid
        save(TRANSITION, transition)

        report = qualify(suite, registry, operator, cfg, work, uses, baseline, args.output)
        report.update(revision=revision, continuityReceipt=continuity, admissionProbes=probes)
        active = ops['verify_record'](args.kubectl, operator, report)
        older = [ops['verify_create'](args.kubectl, anchor_v2=True), ops['verify_create'](args.kubectl, legacy=True)]
        require([v['Deployment'] for v in older] == [prior['Deployment'], legacy['Deployment']]
                and [v['Retained']['Fence']['Use'] for v in older] == list(reversed(uses))
                and older[0]['Retained']['Anchor'] == dict(prior['Retained']['Anchor'], Halted=True)
                and not older[0]['Retained']['Policy']['Active'], 'previous Deployments, Uses or anchor history changed')
        require(ops['delivery_snapshot']() == before
                and ops['inspect']('container', ops['CONTAINERS']['kubernetes'])['State']['StartedAt'] == kind_started,
                'working delivery or Kubernetes container changed')
        report.update(previousDeployments=[v['Deployment'] for v in older], previousAnchor=older[0]['Retained']['Anchor'],
                      floor=active['Floor'], floorAndCheckpointUnchanged=True, deliveryContainers=active['DeliveryContainers'],
                      kubernetesRestarted=False)
        save(args.output/'rollout.json', report)
        save(args.output/'verify.json', active)
        save(STATE/'rollout-v3.json', report)
        save(STATE/'operator-v3.json', operator)
        print(json.dumps(report,ensure_ascii=False,indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kubectl', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--continuity-subnet', default='172.30.243.0/24')
    args = parser.parse_args()
    subnet = ipaddress.IPv4Network(args.continuity_subnet)
    require(__debug__ and subnet.is_private and subnet.prefixlen == 24 and os.getuid() != 0
            and not any(os.getenv(k) for k in ('DOCKER_HOST','DOCKER_CONTEXT'))
            and local.docker('context','show').strip() == 'default', 'expected a local Docker operator and a private /24')
    require(args.output.resolve().is_relative_to(ROOT/'tmp') and not args.output.exists(),
            'expected a new report directory inside project tmp')
    with ops['dispatch_lock']():
        run(args)


if __name__ == '__main__':
    main()
