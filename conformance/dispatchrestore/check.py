#!/usr/bin/env python3
"""Verify the protected Create through a real backup restore and external burn."""

import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('owned_executor', ROOT / 'conformance/executorv2kind/check.py')
owned = importlib.util.module_from_spec(spec)
spec.loader.exec_module(owned)
gate_spec = importlib.util.spec_from_file_location('source_gate', ROOT / 'scripts/check-aprime.py')
gate = importlib.util.module_from_spec(gate_spec)
gate_spec.loader.exec_module(gate)
common, kube, q = owned.common, owned.kube, owned.q
LOGIN = 'aprime_dispatch_proxy_a'


def pg_storage(directory, capacity, label):
    """Choose a durable operator-owned bind or a disposable test allocation."""
    if directory is None:
        return ['--tmpfs', f'/var/lib/postgresql:rw,size={capacity},mode=0755']
    return ['--mount', f'type=bind,src={directory},dst=/var/lib/postgresql', '--label', label]


class Authority:
    """Own a disposable PostgreSQL authority with its own CA, LOGIN and data."""

    service = 'dispatch'
    database = 'dispatch_fence'
    client_mount = '/fence'
    principal = LOGIN
    role = 'aprime_dispatch_fence_proxy'
    migrations = ('sql/dispatchfence/001_dispatch_fence.sql', 'sql/dispatchfence/002_live_proxy_enrollment.sql')

    def __init__(self, suite, subnet, *, storage=None, owner_label=None):
        self.suite = suite
        self.storage, self.owner_label = storage, owner_label
        self.subnet = subnet
        self.name = 'aprime-' + self.service + '-' + uuid.uuid4().hex[:10]
        self.network = self.name + '-net'
        self.running = self.network_created = False
        self.client = suite.temporary / (self.service + '-client')
        self.client.mkdir(mode=0o700)
        self.aid, self.lid = str(uuid.uuid4()), str(uuid.uuid4())

    def run(self, argv, data=None):
        result = subprocess.run(argv, input=data, text=True, capture_output=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr[-1500:])
        return result.stdout.strip()

    def sql(self, statement, *, database=None):
        return self.run(['docker', 'exec', '-i', '-u', 'postgres', self.name, 'psql',
                         '-X', '-qAt', '-v', 'ON_ERROR_STOP=1', '-d', database or self.database], statement)

    def data_mount(self):
        """Use this stand's explicit bind or the default disposable PostgreSQL tmpfs."""
        return pg_storage(self.storage, '512m', self.owner_label)

    def setup(self):
        suite = self.suite
        self.run(['docker', 'network', 'create', '--internal', '--subnet', self.subnet, '--label', suite.run.label, self.network])
        self.network_created = True
        self.run(['docker', 'run', '--detach', '--pull=never', '--name', self.name, '--label', suite.run.label,
                  '--network', self.network, *self.data_mount(),
                  '-e', 'POSTGRES_DB=' + self.database, '-e', 'POSTGRES_PASSWORD=disposable-local-only',
                  '-e', 'POSTGRES_HOST_AUTH_METHOD=reject', suite.postgres_image])
        self.running = True
        deadline = time.monotonic() + 35
        while 'PostgreSQL init process complete' not in self.run(['docker', 'logs', self.name]):
            assert time.monotonic() < deadline, self.service + ' authority readiness'
            time.sleep(0.1)
        self.sql('SELECT 1')
        private = suite.private
        ca, server, client = (self.service + suffix for suffix in ('-ca', '-db', '-login'))
        dns = self.service + '.fixture.test'
        suite.key(ca)
        suite.openssl(['req', '-new', '-x509', '-key', f'/sign/{ca}.key', '-out', f'/sign/{ca}.pem',
                       '-days', '1', '-subj', '/CN=' + self.service + '-only', '-addext', 'basicConstraints=critical,CA:TRUE',
                       '-addext', 'keyUsage=critical,keyCertSign,cRLSign'])
        self.issue_certificate(server, dns, 'serverAuth')
        self.issue_certificate(client, self.principal, 'clientAuth')
        suite.openssl(['pkey', '-in', f'/sign/{server}.key', '-pubout', '-outform', 'DER', '-out', f'/sign/{server}.der'])
        for name in (ca + '.pem', server + '.pem', server + '.key'):
            self.run(['docker', 'cp', str(private / name), self.name + ':/tmp/' + name])
            self.run(['docker', 'exec', self.name, 'chown', 'postgres:postgres', '/tmp/' + name])
            self.run(['docker', 'exec', self.name, 'chmod', '600', '/tmp/' + name])
        self.allow_client(self.principal)
        self.sql(f"ALTER SYSTEM SET ssl='on'; ALTER SYSTEM SET ssl_cert_file='/tmp/{server}.pem'; "
                 f"ALTER SYSTEM SET ssl_key_file='/tmp/{server}.key'; ALTER SYSTEM SET ssl_ca_file='/tmp/{ca}.pem'; "
                 "ALTER SYSTEM SET ssl_min_protocol_version='TLSv1.3'; SELECT pg_reload_conf();")
        for migration in self.migrations:
            self.sql((ROOT / migration).read_text())
        self.sql(f'CREATE ROLE {self.principal} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; '
                 f'GRANT {self.role} TO {self.principal};')
        self.copy_client(client, self.client)
        address = self.run(['docker', 'inspect', '--format', '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}', self.name])
        folder = self.client_mount
        self.connection = dict(Address=address, Port=5432, Name=self.database, User=self.principal,
                               TLS=dict(CAFile=folder + '/ca.pem', CertificateFile=folder + '/db.pem', KeyFile=folder + '/db.key',
                                        ServerName=dns, LeafSPKIDigest=common.digest((private / (server + '.der')).read_bytes())))

    def issue_certificate(self, leaf, name, usage):
        suite, private = self.suite, self.suite.private
        suite.key(leaf)
        (private / (leaf + '.ext')).write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n'
                                               f'extendedKeyUsage={usage}\nsubjectAltName=DNS:{name}\n')
        suite.openssl(['req', '-new', '-key', '/sign/' + leaf + '.key', '-out', '/sign/' + leaf + '.csr', '-subj', '/CN=' + name])
        suite.openssl(['x509', '-req', '-in', '/sign/' + leaf + '.csr', '-CA', f'/sign/{self.service}-ca.pem',
                       '-CAkey', f'/sign/{self.service}-ca.key', '-set_serial', str(uuid.uuid4().int), '-days', '1',
                       '-extfile', '/sign/' + leaf + '.ext', '-out', '/sign/' + leaf + '.pem'])

    def allow_client(self, login):
        hba = self.sql('SHOW hba_file')
        self.run(['docker', 'exec', '-i', '-u', 'postgres', self.name, 'dd', 'of=' + hba, 'status=none'],
                 f'local all postgres trust\nhostssl {self.database} {login} 0.0.0.0/0 cert\nhost all all 0.0.0.0/0 reject\n')

    def copy_client(self, leaf, directory):
        private = self.suite.private
        for source, target in [(self.service + '-ca.pem', 'ca.pem'), (leaf + '.pem', 'db.pem'), (leaf + '.key', 'db.key')]:
            shutil.copyfile(private / source, directory / target)
            (directory / target).chmod(0o600)

    def enroll(self, work, first, opening=None, *, epoch=1):
        scope = ','.join(map(q, (self.aid, self.lid, work['ScopeID'])))
        if first:
            assert epoch == 1, 'initial scope enrollment requires epoch one'
            self.sql(f'INSERT INTO dispatch_fence_core.scopes(authority_id,lineage_id,scope_id,store_id,domain_id) '
                     f'VALUES ({scope},{q(work["StoreID"])},{q(work["DomainID"])});')
            self.sql(f'INSERT INTO dispatch_fence_core.principals SELECT {scope},rolname,oid,1 FROM pg_roles WHERE rolname={q(LOGIN)};')
            fence, reconcile = opening or (
                common.digest(b'owned protected Kubernetes route and private mounts'),
                common.digest(b'initial owned empty target'),
            )
            self.sql(f'SELECT dispatch_fence_core.open_scope({scope},1,{q(str(uuid.uuid4()))},{q(fence)},{q(reconcile)});')
        wid = str(uuid.uuid4())
        self.sql(f'INSERT INTO dispatch_fence_core.work VALUES ({scope},{q(wid)},{epoch},{q(work["Principal"])},'
                 f'{q(work["RequestID"])},{q(work["CommandDigest"])});')
        return dict(AuthorityID=self.aid, LineageID=self.lid, ScopeID=work['ScopeID'], WorkID=wid, Epoch=epoch)

    def uses(self):
        return json.loads(self.sql("SELECT coalesce(jsonb_agg(to_jsonb(u) ORDER BY sequence),'[]') FROM dispatch_fence_core.uses u"))

    def close(self):
        if self.running:
            self.run(['docker', 'rm', '-f', '-v', self.name])
        if self.network_created:
            self.run(['docker', 'network', 'rm', self.network])
        return not self.run(['docker', 'ps', '-aq', '--filter', f'name=^/{self.name}$']) and not self.run(
            ['docker', 'network', 'ls', '-q', '--filter', f'name=^{self.network}$'])


class Suite(owned.Suite):
    """Reuse actual v2 authorization and Kubernetes. Remap only owned lab storage and routes."""
    def __init__(self, out, tmp, args, *, storage=None, owner_label=None):
        super().__init__(out, owned.qualified.GO, owned.qualified.PG, tmp, args.source_subnet,
                         kind=args.kind, kubectl=args.kubectl, subnet=args.kind_subnet,
                         manifest=args.cilium_manifest, oci=args.oci_directory)
        storage = storage or {}
        self.authority = Authority(self, args.fence_subnet, storage=storage.get('fence'), owner_label=owner_label)
        self.floor.address = args.policy_subnet.rsplit('.', 1)[0] + '.10'
        for key, service, call, size in [('operationstore', self.stand, 'run', '4g'),
                                         ('policy-head', self.floor, 'command', '1g')]:
            original = getattr(service, call)
            def relocate(argv, *values, owner=service, run=original, capacity=size, directory=storage.get(key), **options):
                if argv[:3] == ['docker', 'network', 'create'] and argv[-1] == self.floor.network:
                    argv = list(argv)
                    argv[argv.index('--subnet') + 1] = args.policy_subnet
                if argv[:2] == ['docker', 'run'] and owner.name in argv:
                    argv = argv[:2] + pg_storage(directory, capacity, owner_label) + argv[2:]
                if argv[:2] == ['docker', 'cp'] and argv[-1].startswith(owner.name + ':/var/lib/postgresql/'):
                    source, destination = Path(argv[2]), argv[-1].split(':', 1)[1]
                    assert source.is_relative_to(self.private) and destination.endswith('/pg_hba.conf') and not values
                    argv = ['docker', 'exec', '-i', owner.name, 'dd', 'of=' + destination, 'status=none']
                    options['data'] = source.read_text()
                return run(argv, *values, **options)
            setattr(service, call, relocate)

    def setup(self):
        super().setup()
        self.authority.setup()
        self.run.checked_container([(ROOT, '/src', True), (ROOT / 'tmp/security-tools/modcache', '/modules', True),
                                    (ROOT / 'tmp/security-tools/gocache', '/cache', False), (self.binary, '/bin-out', False)],
                                   ['go', 'build', '-buildvcs=false', '-trimpath', '-o', '/bin-out/', './cmd/aprime-dispatch-proxy'],
                                   env=['GOTOOLCHAIN=local', 'GOPROXY=off', 'GOSUMDB=off', 'GOMODCACHE=/modules',
                                        'GOCACHE=/cache', 'CGO_ENABLED=0'], work='/src')

    def protect(self, flow, inputs, first, *, opening=None, epoch=1):
        cfg, _ = self.configuration(flow, inputs, commit=False)
        saved = self.records[flow.aid]
        request = dict(Expected=cfg['Expected'], Template=cfg['Template'], MarkerVersion=0)
        public = self.out / 'public'
        path = public / ('work-' + flow.aid + '.json')
        path.write_bytes(common.encoded(request))
        work = json.loads(self.run.checked_container([(public, '/inputs', True), (self.binary, '/binary', True)],
                                  ['/binary/aprime-dispatch-proxy', 'describe-work', '/inputs/' + path.name]))
        pin = self.authority.enroll(work, first, opening, epoch=epoch)
        (self.client / 'request.json').write_bytes(common.encoded(request))
        (self.client / 'capsule.json').write_bytes(saved['blob'])
        return dict(Version='aprime-dispatch-proxy/v1', Executor=saved['bootstrap'],
                    Fence=self.authority.connection, Work=pin), work

    def send(self, config, *, extra_mounts=()):
        (self.client / 'proxy.json').write_bytes(common.encoded(config))
        mounts = [(self.client, '/client'), (self.authority_client, '/authority'), (self.authority.client, '/fence'), (self.binary, '/binary'), *extra_mounts]
        command = ['docker', 'run', '--rm', '--pull=never', '--network', 'host', '--read-only', '--cap-drop=ALL',
                   '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}', '--label', self.run.label]
        for source, target in mounts:
            command += ['--mount', f'type=bind,src={source},dst={target},readonly']
        result = self.run.command(command + [self.run.image, '/binary/aprime-dispatch-proxy', 'run',
                                              '/client/proxy.json', '/client/request.json'], timeout=35)
        return result, json.loads(result['stdout'])

    def backup(self, database):
        return subprocess.check_output(['docker', 'exec', '-u', 'postgres', self.stand.name,
                                        'pg_dump', '-U', 'postgres', '-Fc', database], timeout=20)

    def restore(self, data, database):
        self.stand.script('postgres', 'CREATE DATABASE ' + database)
        proc = subprocess.run(['docker', 'exec', '-i', '-u', 'postgres', self.stand.name, 'pg_restore',
                               '-U', 'postgres', '--exit-on-error', '-d', database], input=data, capture_output=True, timeout=25)
        assert proc.returncode == 0, proc.stderr.decode()[-1600:]

    def cases(self, report):
        flow, inputs = self.flow('protected-initial')
        cfg, work = self.protect(flow, inputs, True)
        retained = json.loads((self.client / 'request.json').read_bytes())
        marker = retained['Expected']['Marker']['MarkerID']
        backup = self.backup(flow.c.database)
        assert not self.authority.uses() and not self.runtime_audit()
        first, result = self.send(cfg)
        assert first['exitCode'] == 0 and result['UseCommitted'] and result['Response']['StatusCode'] == 201, first
        uses = self.authority.uses()
        assert len(uses) == 1 and uses[0]['command_digest'] == work['CommandDigest'] and uses[0]['marker_id'] == marker
        created = json.loads(self.kubernetes.kube('-n', kube.NAMESPACE, 'get', 'deployment', kube.NAME, '-o', 'json'))
        first_audit = self.runtime_audit()
        assert len(first_audit) == 1 and first_audit[0]['verb'] == 'create' and first_audit[0]['responseStatus']['code'] == 201
        self.mark('one independently burned protected Create reached Kubernetes')

        replayed, replay_result = self.send(cfg)
        assert replayed['exitCode'] == 1 and not replay_result['UseCommitted']
        assert len(self.runtime_audit()) == 1 and self.authority.uses() == uses
        self.mark('ordinary proxy process restart refuses local replay')

        self.restore(backup, 'restored_dispatch')
        query = f"SELECT count(*) FROM aprime_gate.use_events WHERE marker_id={q(marker)} AND state='use_authorized'"
        assert self.stand.script('restored_dispatch', query).strip() == '0'
        self.kubernetes.kube('-n', kube.NAMESPACE, 'delete', 'deployment', kube.NAME, '--wait=true', '--timeout=15s')
        assert self.kubernetes.request('observe', 'GET', kube.TARGET)[0] == 404
        restored = copy.deepcopy(cfg)
        restored['Executor']['Database']['Name'] = 'restored_dispatch'
        denied, result = self.send(restored)
        assert denied['exitCode'] == 1 and 'independent dispatch use refused or unconfirmed' in denied['stderr'], denied
        assert result['UseCommitted'] and result['Response']['StatusCode'] == 0, result
        assert self.stand.script('restored_dispatch', query).strip() == '1'
        assert self.runtime_audit() == first_audit and self.authority.uses() == uses
        assert self.kubernetes.request('observe', 'GET', kube.TARGET)[0] == 404
        report['restore'] = dict(backupBytes=len(backup), backupDigest='sha256:' + hashlib.sha256(backup).hexdigest(),
                                 firstUID=created['metadata']['uid'], markerID=marker, restoredLocalUseCommitted=True,
                                 proxyExit=denied['exitCode'], proxyDiagnostic=denied['stderr'].strip(),
                                 createsBeforeRestore=1, createsAfterRestore=len(self.runtime_audit()), externalUses=len(uses))
        self.mark('restored local use committed with zero repeat POST on an absent target')

        try:
            self.authority.enroll(work, False)
        except RuntimeError as error:
            assert 'one_registration_per_request' in str(error), error
        else:
            raise AssertionError('duplicate request accepted a new WorkID')
        self.mark('one authenticated request cannot obtain a second WorkID')

        fresh, inputs = self.flow('protected-distinct-request')
        cfg, fresh_work = self.protect(fresh, inputs, False)
        assert fresh_work['RequestID'] != work['RequestID']
        accepted, result = self.send(cfg)
        assert accepted['exitCode'] == 0 and result['Response']['StatusCode'] == 201, accepted
        assert len(self.runtime_audit()) == 2 and len(self.authority.uses()) == 2
        self.mark('independently approved distinct work still reaches Kubernetes')
        uses = self.authority.uses()
        pin = cfg['Work']
        scope = ','.join(map(q, (pin['AuthorityID'], pin['LineageID'], pin['ScopeID'])))
        epoch = self.authority.sql(f"SELECT dispatch_fence_core.close_scope({scope},1,{q(str(uuid.uuid4()))})")
        assert epoch == '2' and self.authority.uses() == uses
        receipt = common.digest(b'owned recovery receipt fixture')
        try:
            self.authority.sql(f"SELECT dispatch_fence_core.open_scope({scope},2,{q(str(uuid.uuid4()))},{q(receipt)},{q(receipt)})")
        except RuntimeError as error:
            assert 'fresh proxy enrollment required' in str(error), error
        else:
            raise AssertionError('closed scope accepted reopening without fresh enrollment')
        self.kubernetes.absent()
        binding = self.kubernetes.role_binding('mutate', kube.MUTATE)['metadata']['name']
        self.kubernetes.kube('-n', kube.NAMESPACE, 'delete', 'rolebinding', binding)
        deadline = time.monotonic() + 5
        while True:
            code, status = self.kubernetes.request('mutate', 'POST', kube.COLLECTION + '?dryRun=All',
                                                    self.kubernetes.protected)
            if code == 403 and 'cannot create resource' in status['message']:
                break
            assert code == 201 and time.monotonic() < deadline, (code, status)
            time.sleep(0.1)
        audit = self.runtime_audit()
        assert len(audit) == 2 and self.authority.uses() == uses
        report['createAudit'] = audit
        report['dispatchUses'] = uses
        report['recoveryFence'] = dict(epoch=2, requiresNewEnrollment=True, retiredKubernetesIdentityStatus=code)
        self.mark('closed epoch preserves uses and retired Kubernetes route refuses')

    def close(self):
        try:
            clean = self.authority.close()
        finally:
            base_clean = super().close()
        return clean is True and base_clean is True


def run(suite_type, description, temporary_prefix, *, extra_subnets=()):
    parser = argparse.ArgumentParser(description=description)
    for name in ('output', 'scratch', 'kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('kind-subnet', 'source-subnet', 'policy-subnet', 'fence-subnet', *extra_subnets):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error('assertions are required')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = gate.sources()
    report = dict(passed=False, cleanup=False, sourceInputs=len(before),
                  revision=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip())
    suite = None
    try:
        with tempfile.TemporaryDirectory(prefix=temporary_prefix, dir=args.scratch) as tmp:
            suite = suite_type(out, Path(tmp), args)
            try:
                suite.setup()
                suite.cases(report)
                report['passed'] = True
            finally:
                report['cleanup'] = suite.close()
    except Exception as error:
        report.update(error=type(error).__name__, diagnostic=str(error))
        traceback.print_exc()
    if suite is not None:
        report['checks'] = suite.checks
        report['versions'] = getattr(suite, 'versions', {})
    report['sourcesUnchanged'] = gate.sources() == before
    report['passed'] = report['passed'] and report['cleanup'] and report['sourcesUnchanged']
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(run(Suite, __doc__, 'dispatch-restore-'))
