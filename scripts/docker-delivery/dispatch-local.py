#!/usr/bin/env python3
"""Install a durable local Create scope and run one approved work item in Docker."""
import argparse
from contextlib import contextmanager
import datetime as dt
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[2]
PROFILE = Path(__file__).resolve().parent
COMPOSE = PROFILE / 'dispatch-compose.yaml'
ANCHOR_COMPOSE = PROFILE / 'dispatch-anchor-compose.yaml'
CONTINUITY_COMPOSE = PROFILE / 'dispatch-continuity-compose.yaml'
STATE = ROOT / 'tmp/dispatch-work'
rotation = runpy.run_path(str(PROFILE / 'rotate-local-tls.py'))
local = rotation['local']
restore = runpy.run_path(str(ROOT / 'conformance/dispatchrestore/check.py'))
common, kube = restore['common'], restore['kube']
prefix = local.PROJECT + '-dispatch'
CONTAINERS = {role: prefix + '-' + role for role in ('operationstore', 'policy-head', 'fence')}
CONTAINERS['kubernetes'] = prefix + '-kind-control-plane'
NETWORKS = {role: name + '-net' for role, name in CONTAINERS.items()}
NETWORKS['kubernetes'] = prefix + '-kind-network'
ANCHOR_CONTAINER = prefix + '-anchor'
ANCHOR_NETWORK = ANCHOR_CONTAINER + '-net'
CONTINUITY_CONTAINER = prefix + '-continuity'
CONTINUITY_NETWORK = CONTINUITY_CONTAINER + '-net'
V1, V2, V3 = (f'aprime-dispatch-docker/v{version}' for version in (1, 2, 3))
TRANSITION = STATE / 'anchor-transition.json'
CONTINUITY_TRANSITION = STATE / 'continuity-transition.json'
REGISTRY_RECOVERY_PENDING = STATE / 'continuity-recovery-pending.json'
REGISTRY_RECOVERY_DATA = re.compile(r'continuity-restore-[0-9a-f]{32}-data')
REGISTRY_RECOVERY_CLIENT = re.compile(r'continuity-restore-[0-9a-f]{32}-(main|probe)-client')
MOUNTS = {'/client': 'client', '/authority': 'policy-client', '/fence': 'fence-client'}
DB_FILES = ('ca.pem', 'db.pem', 'db.key')
CLIENT_FILES = DB_FILES + ('kube-ca.pem', 'kube.pem', 'kube.key')
WORK_FILES = ('proxy.json', 'request.json', 'capsule.json')
DAYS = 30


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def inspect(kind, name):
    return json.loads(local.docker(kind, 'inspect', name))[0]


def delivery_snapshot():
    """Read the enrolled delivery state and all six existing container identities."""
    meta = rotation['contour_meta'](rotation['contour']())
    names = (local.SOURCE, local.FLOOR, local.FEED, local.worker_id('relay'),
             local.worker_id('consumer'), local.PROJECT + '-maintenance')
    containers = {}
    for name in names:
        info = inspect('container', name)
        require(info['State']['Running'] and not info['State']['Restarting'], 'delivery service unavailable')
        containers[info['Name']] = (info['Id'], info['State']['StartedAt'])
    return rotation['snapshot'](meta), containers


class Bootstrap(restore['Suite']):
    """Enroll the explicit local dispatch scope through release admission and Guard.

    The fixture owns the Kubernetes target and distinct store, policy-head and fence
    connections used to exercise a registered Create. The selected identities are
    supplied to the working commands.
    """

    authority_validity = dt.timedelta(days=DAYS)

    def __init__(self, output, scratch, args, storage):
        super().__init__(output, scratch, args, storage=storage, owner_label=local.LABEL)
        self.stand.name, self.network = CONTAINERS['operationstore'], NETWORKS['operationstore']
        self.floor.name, self.floor.network = CONTAINERS['policy-head'], NETWORKS['policy-head']
        self.authority.name, self.authority.network = CONTAINERS['fence'], NETWORKS['fence']
        self.stand_factory = self.cluster
        execute = self.run.command

        def isolate_build(argv, timeout=180):
            if argv[:2] == ['docker', 'run'] and '--workdir' in argv and argv[argv.index('--workdir') + 1] == '/src':
                argv = argv[:2] + ['--tmpfs', '/src/tmp:ro'] + argv[2:]
            return execute(argv, timeout)

        self.run.command = isolate_build

    def openssl(self, argv):
        argv = list(argv)
        if '-days' in argv and argv[argv.index('-days') + 1] == '1':
            argv[argv.index('-days') + 1] = str(DAYS)
        return super().openssl(argv)

    def cluster(self, _path, *args):
        stand = kube.DataBackedStand(STATE / 'cluster/kind', *args, node_storage=STATE / 'kind-data',
                                     owner_label=local.LABEL, client_certificate_seconds=DAYS * 86400)
        stand.name = prefix + '-kind'
        stand.env['KIND_EXPERIMENTAL_DOCKER_NETWORK'] = NETWORKS['kubernetes']
        return stand


@contextmanager
def dispatch_lock():
    """Serialize one working job or profile transition within this scope."""
    fd = os.open(STATE / '.dispatch.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def compose_files(anchored, continuity=False):
    if continuity:
        return COMPOSE, ANCHOR_COMPOSE, CONTINUITY_COMPOSE
    return (COMPOSE, ANCHOR_COMPOSE) if anchored else (COMPOSE,)


def compose_digest(anchored, continuity=False):
    files = compose_files(anchored, continuity)
    if len(files) == 1:
        return common.digest(files[0].read_bytes())
    return common.digest(common.encoded([common.digest(path.read_bytes()) for path in files]))


def operator_file(legacy=False, *, anchor_v2=False):
    if legacy:
        return STATE / 'operator.json'
    anchored = STATE / 'operator-v2.json'
    if anchor_v2:
        return anchored
    recoverable = STATE / 'operator-v3.json'
    if recoverable.is_file():
        return recoverable
    return anchored if anchored.is_file() else STATE / 'operator.json'


def topology(anchored=False, continuity=False):
    """Bind each persisted service to its internal Docker network and storage."""
    result = {}
    containers, networks = dict(CONTAINERS), dict(NETWORKS)
    if anchored or continuity:
        containers['anchor'], networks['anchor'] = ANCHOR_CONTAINER, ANCHOR_NETWORK
    if continuity:
        containers['continuity'], networks['continuity'] = CONTINUITY_CONTAINER, CONTINUITY_NETWORK
    for role, name in containers.items():
        service = inspect('container', name)
        network = inspect('network', networks[role])
        attachment = service['NetworkSettings']['Networks']
        require(service['State']['Running'] and not service['State']['Restarting']
                and network['Internal'] and network['Driver'] == 'bridge' and set(attachment) == {network['Name']},
                'unexpected dispatch topology: ' + role)
        endpoint = attachment[network['Name']]
        require(endpoint['NetworkID'] == network['Id'] and bool(ipaddress.IPv4Address(endpoint['IPAddress'])),
                'unexpected dispatch network attachment: ' + role)
        if role == 'kubernetes':
            data = [item for item in service['Mounts'] if item['Destination'] == '/var']
            require(service['Config']['Labels'].get('io.x-k8s.kind.cluster') == prefix + '-kind'
                    and len(data) == 1 and data[0]['Type'] == 'bind' and data[0]['RW']
                    and Path(data[0]['Source']) == STATE / 'kind-data', 'unexpected Kubernetes identity or storage')
        else:
            data = [item for item in service['Mounts'] if item['Destination'] == '/var/lib/postgresql']
            require(service['Config']['Labels'].get('aprime.delivery.work') == local.PROJECT
                    and not service['HostConfig']['PortBindings'] and len(data) == 1
                    and data[0]['Type'] == 'bind' and data[0]['RW'], 'unexpected PostgreSQL storage or route: ' + role)
            storage = Path(data[0]['Source'])
            restored = role == 'continuity' and storage.parent == STATE and REGISTRY_RECOVERY_DATA.fullmatch(storage.name)
            require((storage == STATE / (role + '-data') or restored) and storage.resolve() == storage,
                    'unexpected PostgreSQL storage: ' + role)
        result[role] = dict(Name=name, ID=service['Id'], Network=network['Name'], NetworkID=network['Id'],
                            Address=endpoint['IPAddress'])
        if role == 'continuity' and restored:
            result[role]['Storage'] = storage.name
    require(len({item['NetworkID'] for item in result.values()}) == len(containers), 'shared dispatch network')
    return result


def build_image(suite, revision):
    build = suite.temporary / 'dispatch-image'
    build.mkdir()
    binary = build / 'aprime-dispatch-proxy'
    shutil.copyfile(suite.binary / binary.name, binary)
    binary.chmod(0o555)
    tag = 'aprime-dispatch-proxy:' + revision[:12]
    local.docker('build', '--network', 'none', '--pull=false', '--quiet', '--tag', tag,
                 '--file', str(PROFILE / 'dispatch.Dockerfile'), str(build), timeout=60)
    image = local.docker('image', 'inspect', '--format', '{{.Id}}', tag).strip()
    return dict(Tag=tag, ID=image, BinaryDigest=common.digest(binary.read_bytes()))


def copy_clients(suite):
    local.copy_files(suite.client, STATE / 'client', CLIENT_FILES)
    for source, name in ((suite.authority_client, 'policy-client'), (suite.authority.client, 'fence-client')):
        local.copy_files(source, STATE / name, DB_FILES)
    custody = STATE / 'enrollment'
    custody.mkdir(mode=0o700)
    local.copy_files(suite.private, custody / 'signers', ('issuer.key', 'artifact.key', 'policy-root-v2.key', 'platform-root-v2.key'))
    for purpose, folder in suite.clients.items():
        local.copy_files(folder, custody / purpose, DB_FILES)


def work_directory(work_id):
    directory = STATE / 'work' / str(uuid.UUID(str(work_id)))
    require(directory.is_dir() and directory.resolve() == directory and directory.stat().st_mode & 0o077 == 0,
            'expected an operator-owned work directory')
    return directory


def mounted_clients(directory, anchored=False, continuity=False, *, registry_client='continuity-client'):
    result = {target: STATE / name for target, name in MOUNTS.items()}
    result['/work'] = directory
    expected = {'/client': CLIENT_FILES, '/authority': DB_FILES, '/fence': DB_FILES, '/work': WORK_FILES}
    if anchored or continuity:
        result.update({'/client': STATE / 'client-v2', '/anchor': STATE / 'anchor-client'})
        expected['/anchor'] = DB_FILES
    if continuity:
        require(registry_client == 'continuity-client' or REGISTRY_RECOVERY_CLIENT.fullmatch(registry_client),
                'unexpected continuity credential directory')
        result['/continuity'] = STATE / registry_client
        expected['/continuity'] = DB_FILES
    for target, source in result.items():
        require(source.is_dir() and source.resolve() == source and source.stat().st_mode & 0o077 == 0,
                'expected a private dispatch mount')
        members = list(source.iterdir())
        require({path.name for path in members} == set(expected[target])
                and all(path.is_file() and not path.is_symlink() and path.stat().st_mode & 0o077 == 0 for path in members),
                'dispatch mount must contain only its scoped files: ' + target)
    return result


def installed_image(operator):
    """Require the installed local enrollment, Compose profile and image identity."""
    version = operator['Version']
    anchored, continuity = version in (V2, V3), version == V3
    require(operator['Project'] == local.PROJECT and version in (V1, V2, V3)
            and operator['Topology'] == topology(anchored, continuity)
            and operator['ComposeDigest'] == compose_digest(anchored, continuity),
            'dispatch enrollment, Compose profile or Docker identity changed')
    image = operator['Image']
    require(local.docker('image', 'inspect', '--format', '{{.Id}}', image['Tag']).strip() == image['ID'],
            'installed proxy image changed')
    return image


def approved_config(operator, work_id, work):
    """Check a retained work configuration against the installed route and scope."""
    config = local.read(work / 'proxy.json')
    route = {key: config['Executor'][key] for key in ('Kubernetes', 'Database', 'Authority')}
    profile = {V1: 'aprime-dispatch-proxy/v1', V2: 'aprime-dispatch-proxy/v2', V3: 'aprime-dispatch-proxy/v3'}
    require(config['Version'] == profile[operator['Version']]
            and (config.get('Anchor') == operator['Anchor'] if operator['Version'] in (V2, V3) else 'Anchor' not in config)
            and route == operator['Route'] and config['Fence'] == operator['Fence']
            and config['Executor']['Policy']['PolicyFile'] == '/work/capsule.json'
            and config['Work'] == dict(operator['Scope'], WorkID=str(work_id)),
            'approved work does not match the installed dispatch scope')
    return config


def run_work(operator, work_id):
    """Submit one Docker job with the enrolled route, image and private work files."""
    image = installed_image(operator)
    work = work_directory(work_id)
    anchored, continuity = operator['Version'] in (V2, V3), operator['Version'] == V3
    mounts = mounted_clients(work, anchored, continuity,
                             registry_client=operator.get('ContinuityClient','continuity-client'))
    approved_config(operator, work_id, work)
    networks = {role: service['Network'] for role, service in operator['Topology'].items()}
    user = f'{os.getuid()}:{os.getgid()}'
    environment = dict(local.COMPOSE_ENV, COMPOSE_IGNORE_ORPHANS='true',
                       APRIME_DISPATCH_IMAGE=image['Tag'], APRIME_DISPATCH_USER=user,
                       APRIME_DISPATCH_CLIENT=str(mounts['/client']), APRIME_DISPATCH_POLICY=str(mounts['/authority']),
                       APRIME_DISPATCH_FENCE=str(mounts['/fence']), APRIME_DISPATCH_WORK=str(work),
                       APRIME_DISPATCH_SOURCE_NETWORK=NETWORKS['operationstore'],
                       APRIME_DISPATCH_POLICY_NETWORK=NETWORKS['policy-head'],
                       APRIME_DISPATCH_FENCE_NETWORK=NETWORKS['fence'], APRIME_DISPATCH_KUBE_NETWORK=NETWORKS['kubernetes'])
    files = [part for path in compose_files(anchored, continuity) for part in ('--file', str(path))]
    if anchored:
        environment.update(APRIME_DISPATCH_ANCHOR=str(mounts['/anchor']), APRIME_DISPATCH_ANCHOR_NETWORK=networks['anchor'])
    if continuity:
        environment.update(APRIME_DISPATCH_CONTINUITY=str(mounts['/continuity']),
                           APRIME_DISPATCH_CONTINUITY_NETWORK=networks['continuity'])
    name = prefix + '-job-' + uuid.uuid4().hex[:12]
    argv = ['docker', 'compose', '--env-file', '/dev/null', '--project-name', local.PROJECT,
            *files, 'run', '--no-deps', '--no-TTY', '--interactive=false', '--name', name, 'dispatch-proxy']
    process = subprocess.run(argv, cwd=ROOT, env=environment, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=55)
    job = inspect('container', name)
    actual = {item['Destination']: Path(item['Source']) for item in job['Mounts']
              if item['Type'] == 'bind' and not item['RW']}
    labels, host, state = job['Config']['Labels'], job['HostConfig'], job['State']
    require(job['Image'] == image['ID'] and job['Path'] == '/proxy' and job['Config']['User'] == user
            and labels.get('com.docker.compose.project') == local.PROJECT
            and labels.get('com.docker.compose.service') == 'dispatch-proxy'
            and host['ReadonlyRootfs'] and not host['Privileged'] and 'ALL' in host['CapDrop']
            and any(item.startswith('no-new-privileges') for item in host['SecurityOpt'])
            and host['RestartPolicy']['Name'] in ('', 'no') and not host['PortBindings']
            and set(job['NetworkSettings']['Networks']) == set(networks.values())
            and actual == mounts and len(job['Mounts']) == len(mounts)
            and job['Args'] == ['run', '/work/proxy.json', '/work/request.json']
            and state['Status'] == 'exited' and state['ExitCode'] == process.returncode,
            'unexpected proxy job configuration or exit')
    return process, dict(Name=name, ID=job['Id'], ExitCode=state['ExitCode'],
                         ReadOnlyMounts=sorted(actual), Networks=sorted(networks.values()))


def prepare_work(suite, image, topology_before):
    flow, inputs = suite.flow('working-protected-create')
    code, _ = suite.kubernetes.request('observe', 'GET', kube.TARGET)
    require(code == 404 and not suite.runtime_audit(), 'expected an empty protected target')
    profile_digest = common.digest(COMPOSE.read_bytes())
    fence = common.digest(common.encoded(dict(topology=topology_before, probes=suite.kubernetes.probes,
                                               compose=profile_digest, image=image['ID']), True))
    reconciled = common.digest(common.encoded(dict(target=kube.TARGET, http=code, creates=0), True))
    cfg, work = suite.protect(flow, inputs, True, opening=(fence, reconciled))
    cfg['Executor']['Policy']['PolicyFile'] = '/work/capsule.json'
    work_id = cfg['Work']['WorkID']
    folder = STATE / 'work' / work_id
    folder.mkdir(mode=0o700)
    for file in ('request.json', 'capsule.json'):
        path = folder / file
        shutil.copyfile(suite.client / file, path)
        path.chmod(0o600)
    local.save(folder / 'proxy.json', cfg)
    operator = dict(Version='aprime-dispatch-docker/v1', Project=local.PROJECT, Image=image, Topology=topology_before,
                    ComposeDigest=profile_digest,
                    Scope={key: value for key, value in cfg['Work'].items() if key != 'WorkID'},
                    Route={key: cfg['Executor'][key] for key in ('Kubernetes', 'Database', 'Authority')},
                    Fence=cfg['Fence'], QualificationWork=work_id)
    return operator, work_id, work


def seal_databases(database):
    """Persist server TLS beside each dedicated PGDATA and narrow TCP LOGINs."""
    primary = restore['owned'].joined.EXECUTOR
    authority = restore['owned'].qualified.authority
    local.persist_database(CONTAINERS['operationstore'], database, ('ca.pem', 'server.pem', 'server.key'),
                           ('admit_authorizer_a', 'admit_intake_a', 'admit_guard_a', primary))
    local.persist_database(CONTAINERS['policy-head'], 'floor', ('ca.pem', 'server.pem', 'server.key'), (authority.WRITER,))
    local.persist_database(CONTAINERS['fence'], 'dispatch_fence', ('ca.pem', 'server.pem', 'server.key'), (restore['LOGIN'],))


def qualify(suite, operator, work_id, work):
    process, first = run_work(operator, work_id)
    result = json.loads(process.stdout)
    require(process.returncode == 0 and result['UseCommitted'] and result['Response']['StatusCode'] == 201,
            'protected Create did not complete: ' + process.stderr.strip())
    audit = suite.runtime_audit()
    uses = suite.authority.uses()
    require(len(audit) == 1 and len(uses) == 1 and uses[0]['work_id'] == work_id
            and uses[0]['command_digest'] == work['CommandDigest'] and audit[0]['verb'] == 'create'
            and audit[0]['user']['username'] == kube.MUTATE and audit[0]['responseStatus']['code'] == 201,
            'Create or independent burn evidence differs')
    code, observed = suite.kubernetes.request('observe', 'GET', kube.TARGET)
    uid = audit[0]['responseObject']['metadata']['uid']
    require(code == 200 and observed['metadata']['uid'] == uid, 'independent Kubernetes GET differs')
    replay_process, replay = run_work(operator, work_id)
    refused = json.loads(replay_process.stdout)
    require(replay_process.returncode == 1 and not refused['UseCommitted'] and refused['Response']['StatusCode'] == 0
            and suite.runtime_audit() == audit and suite.authority.uses() == uses, 'replay reached the target')
    event = audit[0]
    return dict(firstJob=first, replayJob=replay, creates=1, witnessGET=code, deploymentUID=uid,
                audit={key: event[key] for key in ('auditID', 'requestURI', 'verb', 'userAgent', 'responseStatus', 'stageTimestamp')},
                dispatchUse=uses[0], kubernetes=suite.kubernetes.report['server_version']['gitVersion'],
                images=suite.versions)


def read_installed_record(role, database, statement):
    """Read one structured record from a dedicated primary as the local operator."""
    name = {**CONTAINERS, 'anchor': ANCHOR_CONTAINER, 'continuity': CONTINUITY_CONTAINER}[role]
    raw = local.sql(name, database, f'BEGIN READ ONLY; {statement}; COMMIT;')
    require(bool(raw), 'retained dispatch record missing: ' + role)
    return json.loads(raw)


def retained_create(operator, report, config, request):
    """Bind the recorded Create to the three actual, independent stores."""
    expected = request['Expected']
    marker = expected['Marker']
    store, cluster, marker_id = (uuid.UUID(value) for value in
                                 (marker['Gate']['Store']['UUID'], marker['Gate']['Cluster'], marker['MarkerID']))
    database = config['Executor']['Database']['Name']
    operation = read_installed_record('operationstore', database, f"""
SELECT jsonb_build_object('AttemptID', m.attempt_id, 'ClusterIdentity', c.identity_digest,
       'KubeSystemUID', c.kube_system_uid, 'GateStage', g.stage, 'GateVersion', g.gate_version, 'Uses',
       (SELECT jsonb_agg(jsonb_build_object('Version', u.ledger_version,
                'State', u.state, 'InvocationID', u.invocation_id) ORDER BY u.ledger_version)
        FROM aprime_gate.use_events u WHERE (u.store_uuid, u.cluster_id, u.marker_id) =
                                             (m.store_uuid, m.cluster_id, m.marker_id)))
FROM aprime_gate.markers m
JOIN aprime_gate.gates g USING (store_uuid, cluster_id)
JOIN pipeline_core.cluster_identities c ON c.cluster_identity_id = m.cluster_id
WHERE (m.store_uuid, m.cluster_id, m.marker_id) = ('{store}', '{cluster}', '{marker_id}')
""")
    uses = operation['Uses'] or []
    require(operation['AttemptID'] == expected['Command']['AttemptID']
            and operation['ClusterIdentity'] == config['Executor']['Session']['ClusterIdentity']
            and [item['State'] for item in uses] == ['unused', 'use_authorized']
            and uses[-1]['InvocationID'] == expected['InvocationID'],
            'the recorded local marker and consume did not survive')
    work = config['Work']
    authority_id, lineage_id, work_id = (uuid.UUID(work[key]) for key in ('AuthorityID', 'LineageID', 'WorkID'))
    scope_id = restore['q'](work['ScopeID'])
    fence = read_installed_record('fence', operator['Fence']['Name'], f"""
SELECT jsonb_build_object('Epoch', s.epoch, 'Opened', s.opened, 'StoreID', s.store_id, 'Use', to_jsonb(u),
       'UseCount', (SELECT count(*) FROM dispatch_fence_core.uses x
                    WHERE (x.authority_id, x.lineage_id, x.scope_id) = (s.authority_id, s.lineage_id, s.scope_id)))
FROM dispatch_fence_core.scopes s
JOIN dispatch_fence_core.uses u USING (authority_id, lineage_id, scope_id)
WHERE (s.authority_id, s.lineage_id, s.scope_id, u.work_id) = ('{authority_id}', '{lineage_id}', {scope_id}, '{work_id}')
""")
    receipt = fence['Use']
    require(fence['Epoch'] == work['Epoch'] and fence['Opened'] and fence['StoreID'] == str(store)
            and receipt == report['dispatchUse'] and receipt['marker_id'] == str(marker_id)
            and receipt['invocation_id'] == expected['InvocationID'],
            'the recorded independent dispatch use or epoch changed')
    pin = config['Executor']['Policy']['Head']
    enrollment, minimum = uuid.UUID(pin['EnrollmentID']), int(pin['MinimumRevision'])
    policy = read_installed_record('policy-head', config['Executor']['Authority']['Name'], f"""
SELECT jsonb_build_object('ServiceID', i.service_id, 'IncarnationID', i.incarnation_id,
       'PolicyID', e.policy_id, 'MinimumDigest', pinned.payload_digest, 'Revision', latest.revision,
       'Digest', latest.payload_digest, 'Active', latest.active)
FROM policy_head_core.identity i CROSS JOIN policy_head_core.enrollments e
JOIN policy_head_core.heads h USING (enrollment_id)
JOIN policy_head_core.history latest USING (enrollment_id, revision)
JOIN policy_head_core.history pinned ON pinned.enrollment_id = e.enrollment_id AND pinned.revision = {minimum}
WHERE i.singleton AND e.enrollment_id = '{enrollment}'
""")
    require(all(policy[key] == pin[key] for key in ('ServiceID', 'IncarnationID', 'PolicyID', 'MinimumDigest'))
            and policy['Revision'] >= minimum, 'the retained policy-head enrollment or pin changed')
    return dict(MarkerID=str(marker_id), Operation=operation, Fence=fence, Policy=policy)


def retained_anchor(config, recorded, *, historical=False):
    """Read the independently retained baseline and current head for this scope."""
    work, anchor = config['Work'], config['Anchor']
    aid, lid, enrolled = (uuid.UUID(value) for value in (work['AuthorityID'], work['LineageID'], anchor['ID']))
    sid = restore['q'](work['ScopeID'])
    state = read_installed_record('anchor', anchor['Database']['Name'], f"""
SELECT jsonb_build_object('Revision', s.revision, 'Halted', s.halted_at IS NOT NULL,
 'Head', latest.digest, 'Baseline', baseline.digest, 'CreateHead', create_head.digest)
FROM dispatch_anchor_core.scopes s
JOIN dispatch_anchor_core.history latest USING (anchor_id, authority_id, lineage_id, scope_id, revision)
JOIN dispatch_anchor_core.history baseline USING (anchor_id, authority_id, lineage_id, scope_id)
JOIN dispatch_anchor_core.history create_head USING (anchor_id, authority_id, lineage_id, scope_id)
WHERE (s.anchor_id, s.authority_id, s.lineage_id, s.scope_id) = ('{enrolled}','{aid}','{lid}',{sid})
  AND baseline.revision=1 AND create_head.revision={int(recorded['Revision'])}
""")
    journal = local.sql(CONTAINERS['fence'], config['Fence']['Name'],
        f"BEGIN READ ONLY; SELECT dispatch_fence_core.journal_head('{aid}','{lid}',{sid}); COMMIT;")
    require((historical or not state['Halted']) and state['Baseline'] == recorded['Baseline'] and state['CreateHead'] == recorded['Head']
            and state['Head'] == journal and state['Revision'] >= recorded['Revision'], 'anchored journal changed or stopped')
    return state


def live_deployment(config, retained, uid, kubectl):
    """Read the original Deployment through the explicit operator kubeconfig."""
    kubeconfig = STATE / 'cluster/kind/operator.kubeconfig'
    require(kubeconfig.is_file() and kubeconfig.resolve() == kubeconfig, 'operator kubeconfig unavailable')
    endpoint = config['Executor']['Kubernetes']['Endpoint']
    argv = [str(kubectl.resolve(strict=True)), '--kubeconfig', str(kubeconfig), '--server', endpoint, '--request-timeout=8s']

    def get(*args):
        return subprocess.check_output([*argv, *args], text=True, timeout=12)

    require(get('get', '--raw', '/readyz').strip() == 'ok', 'registered Kubernetes is not ready')
    namespace = json.loads(get('get', 'namespace', 'kube-system', '-o', 'json'))
    require(namespace['metadata']['uid'] == retained['Operation']['KubeSystemUID'], 'registered Kubernetes identity changed')
    target = config['Executor']['Policy']['ExpectedPlatform']['target']
    deployment = json.loads(get('-n', target['namespace'], 'get', 'deployment', target['deployment'], '-o', 'json'))
    metadata, status = deployment['metadata'], deployment['status']
    replicas = deployment['spec']['replicas']
    require(metadata['uid'] == uid and status.get('observedGeneration') == metadata['generation']
            and replicas > 0 and status.get('availableReplicas') == replicas,
            'the recorded Deployment is missing, replaced or unavailable')
    return dict(Namespace=metadata['namespace'], Name=metadata['name'], UID=uid, AvailableReplicas=replicas)


def retained_continuity(config):
    """Check the scoped registry LOGIN, active pin and actual anchor instance as the local operator."""
    work, anchor = config['Work'], config['Anchor']
    q = restore['q']
    aid, lid, enrolled = (uuid.UUID(value) for value in (work['AuthorityID'], work['LineageID'], anchor['ID']))
    sid, login = q(work['ScopeID']), q(anchor['Continuity']['User'])
    state = read_installed_record('continuity', anchor['Continuity']['Name'], f"""
SELECT jsonb_build_object('AnchorID',h.anchor_id,'Incarnation',h.incarnation,'Instance',i.instance,
       'Pending',h.pending,'Login',r.rolname,'LoginOID',r.oid::text)
FROM dispatch_continuity_core.heads h JOIN dispatch_continuity_core.incarnations i USING(anchor_id,incarnation)
JOIN dispatch_continuity_core.principals p USING(anchor_id)
JOIN pg_roles r ON (r.rolname,r.oid)=(p.login,p.login_oid)
WHERE (h.anchor_id,p.authority_id,p.lineage_id,p.scope_id,p.login)=('{enrolled}','{aid}','{lid}',{sid},{login})
  AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
  AND pg_has_role(r.oid,'aprime_dispatch_continuity_reader','MEMBER')
  AND NOT pg_has_role(r.oid,'aprime_dispatch_continuity_owner','MEMBER')
""")
    database = anchor['Continuity']['Name']
    if local.sql(CONTINUITY_CONTAINER, database, "SELECT to_regclass('dispatch_continuity_core.registry_identity') IS NOT NULL;") == 't':
        recovered = read_installed_record('continuity', database, f"""
SELECT jsonb_build_object('Active',i.instance=dispatch_continuity_core.registry_instance(),
 'LoginAllowed',i.recovery_id IS NULL OR EXISTS (
    SELECT 1 FROM dispatch_continuity_core.registry_readers r
    WHERE (r.recovery_id,r.anchor_id,r.authority_id,r.lineage_id,r.scope_id,r.login,r.login_oid)=
          (i.recovery_id,'{enrolled}','{aid}','{lid}',{sid},{login},{int(state['LoginOID'])})
 ))
FROM dispatch_continuity_core.registry_identity i WHERE i.singleton
""")
        require(recovered['Active'] and recovered['LoginAllowed'], 'registry instance or restored LOGIN is unconfirmed')
    actual = read_installed_record('anchor', anchor['Database']['Name'], f"""
SELECT jsonb_build_object('Incarnation',h.incarnation,'Instance',i.instance,'ActualInstance',dispatch_anchor_core.instance())
FROM dispatch_anchor_core.incarnation_heads h JOIN dispatch_anchor_core.incarnations i USING(anchor_id,incarnation)
WHERE h.anchor_id='{enrolled}'
""")
    require(state['Pending'] is None and state['Incarnation'] == actual['Incarnation'] == anchor['Incarnation']
            and state['Instance'] == actual['Instance'] == actual['ActualInstance'] == anchor['Instance'],
            'recoverable anchor is frozen or its enrolled instance changed')
    return state


def verify_record(kubectl, operator, report, *, historical=False):
    """Verify the selected receipt against live state before or after publishing the operator record."""
    version = operator['Version']
    image = installed_image(operator)
    work_id = operator['QualificationWork']
    require(report['passed'] is True and report['workID'] == work_id and report['image'] == image,
            'the enrolled Create report changed')
    work = work_directory(work_id)
    recovery = operator.get('RegistryRecovery')
    recorded = operator
    if recovery is not None:
        require(version == V3 and recovery['WorkID'] == work_id, 'registry recovery references a different Create')
        recorded = dict(operator, Anchor=dict(operator['Anchor'], Continuity=recovery['QualificationContinuity']))
    config = approved_config(recorded, work_id, work)
    retained = retained_create(operator, report, config, local.read(work / 'request.json'))
    deployment = live_deployment(config, retained, report['deploymentUID'], kubectl)
    if version in (V2, V3):
        retained['Anchor'] = retained_anchor(config, report['anchorReceipt'], historical=historical)
    if version == V3:
        active = dict(config, Anchor=operator['Anchor'])
        retained['Continuity'] = retained_continuity(active)
        receipt = report['continuityReceipt'] if recovery is None else recovery['ContinuityReceipt']
        require(retained['Continuity'] == receipt, 'the registered continuity pin changed')
        if recovery is not None:
            activation = read_installed_record('continuity', active['Anchor']['Continuity']['Name'], """
SELECT jsonb_build_object('RecoveryID',a.recovery_id,'BackupID',a.backup_id,'Instance',i.instance)
FROM dispatch_continuity_core.registry_identity i JOIN dispatch_continuity_core.registry_activations a USING(recovery_id)
WHERE i.singleton AND i.instance=a.instance
""")
            require(activation == recovery['Activation'], 'the registered recovery activation changed')
            retained['RegistryRecovery'] = activation
    floor, containers = delivery_snapshot()
    return dict(Verified=True, WorkID=work_id, Deployment=deployment, Retained=retained,
                Floor=dict(Sequence=floor['sequence'], Digest=floor['checkpointDigest'],
                           CheckpointInode=floor['checkpointInode'], SourceRevision=floor['source']['Revision']),
                DeliveryContainers=len(containers))


def verify_create(kubectl, *, legacy=False, anchor_v2=False):
    """Read the recorded Create and verify its live continuity without running a job."""
    operator = local.read(operator_file(legacy, anchor_v2=anchor_v2))
    name = {V1: 'rollout.json', V2: 'rollout-v2.json', V3: 'rollout-v3.json'}[operator['Version']]
    return verify_record(kubectl, operator, local.read(STATE / name), historical=anchor_v2)


def setup(args):
    require(not STATE.exists() and STATE.parent.resolve() == ROOT / 'tmp', 'dispatch scope already exists or has unsafe state')
    subnets = [ipaddress.IPv4Network(getattr(args, field)) for field in ('source_subnet', 'policy_subnet', 'fence_subnet', 'kind_subnet')]
    require(all(net.prefixlen == 24 for net in subnets)
            and len(set(subnets)) == len(subnets), 'expected four distinct /24 networks')
    for name in CONTAINERS.values():
        require(not local.docker('ps', '-aq', '--filter', f'name=^/{name}$').strip(), 'dispatch container already exists')
    for name in NETWORKS.values():
        require(not local.docker('network', 'ls', '-q', '--filter', f'name=^{name}$').strip(), 'dispatch network already exists')
    before = delivery_snapshot()
    STATE.mkdir(mode=0o700)
    output = STATE / 'enrollment-evidence'
    output.mkdir(mode=0o700)
    (STATE / 'work').mkdir(mode=0o700)
    storage = {role: STATE / (role + '-data') for role in ('operationstore', 'policy-head', 'fence')}
    for path in storage.values():
        path.mkdir(mode=0o755)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix='bootstrap-', dir=STATE) as tmp:
        suite = Bootstrap(output, Path(tmp), args, storage)
        attempted = False
        try:
            suite.setup()
            suite.kubernetes.kubeconfig.chmod(0o600)
            image = build_image(suite, revision)
            copy_clients(suite)
            enrolled = topology()
            operator, work_id, work = prepare_work(suite, image, enrolled)
            seal_databases(operator['Route']['Database']['Name'])
            local.docker('update', '--restart', 'unless-stopped', CONTAINERS['kubernetes'])
            local.save(STATE / 'attempt.json', dict(WorkID=work_id, Revision=revision))
            attempted = True
            proof = qualify(suite, operator, work_id, work)
            after = delivery_snapshot()
            require(after == before, 'delivery floor, checkpoint or services changed')
            require(all(inspect('container', name)['HostConfig']['RestartPolicy']['Name'] == 'unless-stopped'
                        for name in CONTAINERS.values()), 'dispatch service is not configured to persist')
            current = after[0]
            proof.update(passed=True, revision=revision, image=image, workID=work_id, topology=enrolled,
                         floorAndCheckpoint=dict(Sequence=current['sequence'], Digest=current['checkpointDigest'],
                                                 Inode=current['checkpointInode'], SourceRevision=current['source']['Revision'],
                                                 Identical=True, DeliveryContainers=len(after[1])))
            local.save(STATE / 'rollout.json', proof)
            local.save(STATE / 'operator.json', operator)
            print(json.dumps(proof, indent=2), flush=True)
        finally:
            if attempted:
                for case in suite.all_cases:
                    case.dispose()
            else:
                require(suite.close(), 'incomplete dispatch bootstrap cleanup')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    init = actions.add_parser('init')
    for name in ('kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        init.add_argument('--' + name, type=Path, required=True)
    for name, octet in (('source', 231), ('policy', 232), ('kind', 233), ('fence', 234)):
        init.add_argument('--' + name + '-subnet', default=f'172.30.{octet}.0/24')
    launch = actions.add_parser('run')
    launch.add_argument('work_id', type=uuid.UUID)
    verify = actions.add_parser('verify')
    verify.add_argument('--kubectl', type=Path, required=True)
    previous = verify.add_mutually_exclusive_group()
    previous.add_argument('--legacy', action='store_true')
    previous.add_argument('--anchor-v2', action='store_true')
    args = parser.parse_args()
    require(__debug__ and os.getuid() != 0 and not any(os.getenv(k) for k in ('DOCKER_HOST', 'DOCKER_CONTEXT'))
            and local.docker('context', 'show').strip() == 'default', 'expected the local default Docker operator')
    if args.action == 'init':
        with local.maintenance():
            setup(args)
        return 0
    if args.action == 'verify':
        print(json.dumps(verify_create(args.kubectl, legacy=args.legacy, anchor_v2=args.anchor_v2), indent=2))
        return 0
    with dispatch_lock():
        require(not REGISTRY_RECOVERY_PENDING.exists(), 'registry recovery is pending')
        operator = local.read(operator_file())
        require(operator['Version'] in (V2, V3) or not TRANSITION.exists(), 'anchored rollout is pending')
        require(operator['Version'] == V3 or not CONTINUITY_TRANSITION.exists(), 'continuity rollout is pending')
        process, _ = run_work(operator, args.work_id)
    sys.stdout.write(process.stdout)
    sys.stderr.write(process.stderr)
    return process.returncode


if __name__ == '__main__':
    raise SystemExit(main())
