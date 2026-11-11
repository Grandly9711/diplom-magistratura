#!/usr/bin/env python3
"""Exercise automatic v2 publication-to-floor dispatch using owned Docker fixtures."""

import argparse
import copy
import datetime as dt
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
spec = importlib.util.spec_from_file_location('owned_delivery_job', ROOT / 'conformance/deliveryjob/check.py')
delivery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(delivery)
base, cycle, common, q = delivery.base, delivery.cycle, delivery.common, delivery.literal
READER = 'pod_relay_reader'
ENQUEUER = 'pod_relay_enqueuer'
RELAY = 'aprime-pod-trust-state-delivery-relay'
PUBLISHER = 'aprime-pod-trust-state-job'
SOURCE_API = 'pipeline_api.read_pod_trust_state_dispatch'
FLOOR_API = 'floor_api.enqueue_delivery_job'


class Lab(delivery.Lab):
    """Keep all producer, relay and consumer private mounts separate."""

    def __init__(self, out, tmp, args):
        super().__init__(out, tmp, args)
        self.processes = []
        self.policy_wait = self.policy(delay=800, window=15000, attempt=2000)

    def setup(self):
        super().setup()
        self.b.build(['-o', '/bin-out/', './cmd/' + RELAY, './cmd/' + PUBLISHER])
        self.floor.sql((ROOT / 'sql/checkpointfloor/004_v2_delivery_dispatch.sql').read_text())
        self.admin = self.b.f.c.admin
        self.admin.ok(f'CREATE ROLE {READER} LOGIN; GRANT pipeline_pod_trust_state_relay_reader TO {READER};')
        self.floor.sql(f'CREATE ROLE {ENQUEUER} LOGIN; GRANT aprime_floor_delivery_enqueuer TO {ENQUEUER};')
        self.floor.sql(f'GRANT {delivery.CAPABILITY} TO {delivery.WORKER};')
        for group, publisher in base.PUB.items():
            sid = q(self.b.sid(group))
            self.admin.ok(f'INSERT INTO pipeline_admission.pod_trust_state_job_streams VALUES ({sid});'
                          f'GRANT pipeline_pod_trust_state_job_worker TO {publisher};'
                          f'INSERT INTO pipeline_admission.pod_trust_state_relay_readers '
                          f'SELECT {sid},rolname,oid FROM pg_roles WHERE rolname={q(READER)};')
            self.enroll(group, group)
            self.floor.sql(f'INSERT INTO floor_core.delivery_enqueuers SELECT {self.sql_args(group, group)},rolname,oid'
                           f' FROM pg_roles WHERE rolname={q(ENQUEUER)};')
        self.configure_mtls()

    def configure_mtls(self):
        p = self.p
        p.cert(READER, READER, 'clientAuth')
        hba = p.stand.script('postgres', 'SHOW hba_file;').strip()
        path = p.private / 'relay-hba.conf'
        original = (p.private / 'pod-publish-hba.conf').read_text()
        reject = 'host all all 0.0.0.0/0 reject\n'
        assert original.count(reject) == 1
        path.write_text(original.replace(reject, f'hostssl all {READER} 0.0.0.0/0 cert\n' + reject))
        p.stand.run(['docker', 'cp', str(path), p.stand.name + ':' + hba])
        p.stand.script('postgres', 'SELECT pg_reload_conf();')

        p.key(ENQUEUER)
        (p.private / 'relay-floor.ext').write_text('basicConstraints=critical,CA:FALSE\n'
                                                   'keyUsage=critical,digitalSignature\n'
                                                   'extendedKeyUsage=clientAuth\n')
        p.openssl(['req', '-new', '-key', '/sign/' + ENQUEUER + '.key', '-out', '/sign/relay-floor.csr',
                   '-subj', '/CN=' + ENQUEUER])
        p.openssl(['x509', '-req', '-in', '/sign/relay-floor.csr', '-CA', '/sign/floor-ca.pem',
                   '-CAkey', '/sign/floor-ca.key', '-set_serial', str(uuid.uuid4().int), '-days', '1',
                   '-extfile', '/sign/relay-floor.ext', '-out', '/sign/' + ENQUEUER + '.pem'])
        self.relay_config = self.tmp / 'relay-config'
        self.relay_config.mkdir(mode=0o700)
        self.source_credentials = self.client(READER, 'ca.pem')
        self.queue_credentials = self.client(ENQUEUER, 'floor-ca.pem')

    def client(self, role, ca):
        folder = self.tmp / role
        folder.mkdir(mode=0o700)
        for src, dst in ((ca, 'ca.pem'), (role + '.pem', 'db.pem'), (role + '.key', 'db.key')):
            shutil.copyfile(self.p.private / src, folder / dst)
        (folder / 'db.key').chmod(0o600)
        return folder

    def read(self, group, *, purpose=None):
        return f"SELECT {SOURCE_API}({q(self.b.sid(group))},{q(purpose or self.scope(group, group)[4])});"

    def enqueue_query(self, group, publication, *, digest=None):
        state = publication['State']
        pin = [state[k] for k in ('revision', 'epoch', 'status')]
        pin += [digest or publication['Anchor']['EnvelopeDigest'], state['issuedAt'], state['notAfter']]
        return f'SELECT {FLOOR_API}({self.api_args(group, group)},' + ','.join(map(q, pin)) + ');'

    def assert_job_count(self, group, count):
        purpose = q(self.scope(group, group)[4])
        assert self.floor.sql(f'SELECT count(*) FROM floor_core.delivery_jobs WHERE purpose={purpose};').strip() == str(count)

    def gates(self):
        self.reader = self.b.f.c.connect(READER)
        self.writer = self.floor.session(ENQUEUER)
        self.reader.expect(self.read('Outcome', purpose='observation_witness'), '42501', 'LOGIN/OID/stream denied', 'wrong purpose')
        self.reader.expect(f"SELECT pipeline_api.claim_pod_trust_state_job({q(self.b.sid('Outcome'))},4);",
                           '42501', 'permission denied', 'reader cannot claim publication')
        self.reader.expect(f"SELECT pipeline_api.load_pod_trust_state_publication({q(self.b.sid('Outcome'))});",
                           '42501', 'permission denied', 'reader cannot publish')
        self.b.f.c.connect(base.PUB['Outcome']).expect(self.read('Outcome'), '42501', 'permission denied', 'publisher lacks relay authority')

        stale = 'pod_relay_stale'
        self.admin.ok(f'CREATE ROLE {stale} LOGIN; GRANT pipeline_pod_trust_state_relay_reader TO {stale};'
                      f'INSERT INTO pipeline_admission.pod_trust_state_relay_readers SELECT '
                      f'{q(self.b.sid("Outcome"))},{q(stale)},oid FROM pg_roles WHERE rolname={q(base.WSEC)};')
        self.b.f.c.connect(stale).expect(self.read('Outcome'), '42501', 'LOGIN/OID/stream denied', 'stale reader OID')

        self.reader.ok('BEGIN READ ONLY;')
        try:
            self.reader.expect(self.read('Outcome'), '22023', 'writable primary READ COMMITTED', 'read-only source refused')
        finally:
            self.reader.ok('ROLLBACK;')
        scoped = self.api_args('Outcome', 'Outcome')
        self.writer.expect(f'SELECT floor_api.read_delivery_job({scoped},0);',
                           '42501', 'permission denied', 'enqueuer cannot inspect worker status')
        self.writer.expect(f'SELECT floor_api.claim_delivery_job({scoped},4);',
                           '42501', 'permission denied', 'enqueuer cannot claim')
        signature = 'floor_api.advance_head(uuid,uuid,uuid,uuid,bigint,text,bytea,text)'
        assert self.floor.sql(f"SELECT has_function_privilege({q(ENQUEUER)},{q(signature)},'EXECUTE');").strip() == 'f'
        for role, table, query in ((READER, 'pipeline_admission.pod_trust_state_relay_readers', self.admin.value),
                                   (ENQUEUER, 'floor_core.delivery_jobs', self.floor.sql)):
            assert query(f"SELECT has_table_privilege({q(role)},{q(table)},'SELECT,INSERT,UPDATE,DELETE,TRUNCATE');").strip() == 'f'
        self.mark('actual-separated-relay-SQL-capabilities-purpose-LOGIN-OID-and-primary-fence')

    def relay_configuration(self, group, policy=None, port=None):
        scope = dict(zip(('ServiceID', 'IncarnationID', 'CheckpointID', 'EnrollmentID', 'Purpose'),
                         self.scope(group, group), strict=True), SnapshotID=self.b.sid(group))
        source = copy.deepcopy(self.b.c.pc['Database'])
        source['User'] = READER
        source['TLS'].update(CAFile='/source/ca.pem', CertificateFile='/source/db.pem', KeyFile='/source/db.key')
        floor = self.b.c.connection(ENQUEUER, '/queue')
        if port is not None:
            floor.update(Address='127.0.0.1', Port=port)
        return dict(Version='aprime-pod-trust-state-delivery-relay/v2', Policy=policy or self.policy_wait,
                    Scope=scope, Source=source, Floor=floor)

    def relay_command(self, group, policy=None, port=None):
        config = self.relay_configuration(group, policy, port)
        path = self.relay_config / (uuid.uuid4().hex + '.json')
        path.write_bytes(common.encoded(config))
        cmd = ['docker', 'run', '--rm', '--pull=never', '--network', 'host', '--read-only', '--cap-drop=ALL',
               '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}', '--label', self.p.run.label]
        for src, dst in ((self.relay_config, '/config'), (self.source_credentials, '/source'),
                         (self.queue_credentials, '/queue'), (self.p.binary, '/binary')):
            cmd += ['--mount', f'type=bind,src={src},dst={dst},readonly']
        return cmd + [self.p.run.image, '/binary/' + RELAY, '/config/' + path.name]

    def start_worker(self, name, command):
        container = 'aprime-dispatch-' + uuid.uuid4().hex[:10]
        command = command[:2] + ['--name', container] + command[2:]
        child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        handle = dict(name=name, child=child, command=command, container=container, prefix=bytearray(), pending=bytearray())
        self.children.append(handle)
        return handle

    def finish_worker(self, handle, expected=0):
        stdout, stderr = handle['child'].communicate(timeout=45)
        self.children.remove(handle)
        process = dict(argv=handle['command'], exitCode=handle['child'].returncode, stdout=stdout.decode(),
                       stderr=(bytes(handle['prefix']) + stderr).decode())
        return self.record(handle['name'], process, expected)

    def record(self, name, process, expected):
        events = [json.loads(line) for line in process['stderr'].splitlines() if line.startswith('{')]
        result = dict(name=name, process=process, events=events)
        self.processes.append(result)
        assert process['exitCode'] == expected, result
        if expected == 0:
            result['result'] = json.loads(process['stdout'])
            assert 'Token' not in result['result'], result
        else:
            assert not process['stdout'] and process['stderr'], result
        return result

    def publish_job(self, group, revision, *, port=None, expected=0):
        config = dict(Version='aprime-pod-trust-state-publish-until/v2', Policy=self.policy(attempts=2, window=5000),
                      Publisher=copy.deepcopy(self.b.publishers[group]['config']))
        if port is not None:
            config['Publisher']['Publisher']['Database'].update(Address='127.0.0.1', Port=port)
        filename = 'job-' + uuid.uuid4().hex + '.json'
        (self.b.publishers[group]['folder'] / filename).write_bytes(common.encoded(config))
        cmd = self.b.command(group, filename)
        cmd[-2:] = ['/binary/' + PUBLISHER, 'run', '/publisher/' + filename, str(revision)]
        return self.record('publish-' + group, self.p.run.command(cmd, timeout=40), expected)

    def no_publication_report(self):
        before = self.snapshot_pair('Outcome')
        event = self.b.revoke('Outcome')
        publication = self.b.publish('Outcome')
        assert self.b.current_publication('Outcome')['EnvelopeDigest'] == publication['Anchor']['EnvelopeDigest']
        pending = self.finish_worker(self.start_worker('accepted-without-report',
                                     self.relay_command('Outcome', self.policy(attempts=2))), 1)
        assert [e['Stage'] for e in pending['events']].count('pending') == 2, pending
        self.assert_job_count('Outcome', 0)
        assert self.snapshot_pair('Outcome') == before
        self.mark('actual-accepted-envelope-without-completed-publication-report-does-not-queue')
        return event, publication

    def automatic_outcome(self):
        event, publication = self.no_publication_report()
        group = 'Outcome'
        worker = self.start_worker('automatic-Outcome', self.job_command(group, group, 'run-next', policy=self.policy_wait))
        first = self.start_worker('relay-Outcome-one', self.relay_command(group))
        second = self.start_worker('relay-Outcome-two', self.relay_command(group))
        for handle in (worker, first, second):
            self.wait_stage(handle, 'pending')
        report = self.publish_job(group, event['revision'])['result']
        assert report['State'] == 'completed' and report['EnvelopeDigest'] == publication['Anchor']['EnvelopeDigest']
        first = self.finish_worker(first)['result']
        second = self.finish_worker(second)['result']
        result = self.finish_worker(worker)['result']
        assert first == second and first['Pin'] == result['Pin'] and first['EnqueuedAt'] == result['EnqueuedAt']
        self.check_installed(group, group, result, publication)
        self.b.verify_denied(group)
        self.assert_job_count(group, 1)
        self.mark('actual-two-relays-enqueue-one-exact-row-and-run-next-delivers-confirmed-Outcome')

        query = self.enqueue_query(group, publication)
        foreign = query.replace(self.b.sid(group), self.b.sid('Witness'))
        self.writer.expect(foreign, '42501', 'LOGIN/OID/stream denied', 'wrong queue snapshot')
        self.floor.session(delivery.WORKER).expect(query, '42501', 'permission denied', 'worker cannot enqueue')
        stale = 'pod_enqueuer_stale'
        self.floor.sql(f'CREATE ROLE {stale} LOGIN; GRANT aprime_floor_delivery_enqueuer TO {stale};'
                       f'INSERT INTO floor_core.delivery_enqueuers SELECT {self.sql_args(group, group)},'
                       f'{q(stale)},oid FROM pg_roles WHERE rolname={q(delivery.WORKER)};')
        self.floor.session(stale).expect(query, '42501', 'LOGIN/OID/stream denied', 'stale enqueuer OID')
        self.writer.expect(self.enqueue_query(group, publication, digest='sha256:' + 'f' * 64),
                           '23514', 'pin conflict', 'immutable pin conflict')
        assert self.finish_worker(self.start_worker('exact-replay', self.relay_command(group)))['result'] == first
        before = self.snapshot_pair(group)
        idle = self.finish_worker(self.start_worker('completed-job-idle',
                                  self.job_command(group, group, 'run-next', policy=self.policy(attempts=2))), 1)
        assert all(e['Stage'] not in ('fetch-started', 'adoption-started') for e in idle['events'])
        assert self.snapshot_pair(group) == before and self.status('after-replay', group, group) == result
        self.mark('actual-scoped-enqueue-exact-replay-conflict-and-no-automatic-reclaim')
        return publication

    def queue_proxy(self):
        folder = self.tmp / 'relay-queue-proxy'
        folder.mkdir(mode=0o700)
        pairs = [(self.p.private / 'floor-ca.pem', 'ca.pem'), (self.p.private / 'floor-db.pem', 'database.pem'),
                 (self.p.private / 'floor-db.key', 'database.key'), (self.queue_credentials / 'db.pem', 'db-client.pem'),
                 (self.queue_credentials / 'db.key', 'db-client.key')]
        for src, dst in pairs:
            shutil.copyfile(src, folder / dst)
        for key in folder.glob('*.key'):
            key.chmod(0o600)
        proxy = cycle.fault.OnceCommitLoss(folder, self.floor.address, 5432, 'floor.fixture.test', FLOOR_API)
        self.proxies.append(proxy)
        return proxy

    def confirmed_loss(self, proxy, name, sessions):
        assert proxy.committed.wait(3) and not proxy.errors, proxy.errors
        with proxy.lock:
            counts = dict(sqlSessions=proxy.sql_sessions, cancelRequests=proxy.cancel_requests, acceptedSockets=proxy.accepted)
        assert counts['sqlSessions'] == sessions, counts
        self.faults.append(dict(name=name, backendCommitted=True, **counts))
        proxy.close()
        self.proxies.remove(proxy)

    def automatic_witness_after_losses(self):
        group = 'Witness'
        worker = self.start_worker('automatic-Witness', self.job_command(group, group, 'run-next', policy=self.policy_wait))
        queue_proxy = self.queue_proxy()
        relay = self.start_worker('relay-Witness-lost-COMMIT', self.relay_command(group, port=queue_proxy.port))
        for handle in (worker, relay):
            self.wait_stage(handle, 'pending')
        event = self.b.revoke(group, 'suspected')
        publication_proxy = self.proxy('publisher', 'pipeline_api.report_pod_trust_state_job')
        self.publish_job(group, event['revision'], port=publication_proxy.port, expected=1)
        self.confirmed_loss(publication_proxy, 'publication-report', 2)
        refused = self.finish_worker(relay, 1)
        assert sum(e['Stage'] == 'read-confirmed' for e in refused['events']) == 1
        self.confirmed_loss(queue_proxy, 'floor-enqueue', 1)
        result = self.finish_worker(worker)['result']
        publication = json.loads((self.b.publishers[group]['output'] / 'head.json').read_bytes())
        self.b.verify_root(group, publication)
        self.check_installed(group, group, result, publication)
        self.assert_job_count(group, 1)
        assert self.finish_worker(self.start_worker('relay-Witness-reconcile',
                                  self.relay_command(group)))['result']['Pin'] == result['Pin']
        self.mark('actual-lost-publication-report-and-enqueue-COMMIT-reconciled-by-independent-readers')

        self.b.revoke(group, 'revoked')
        refusal = self.finish_worker(self.start_worker('superseded-Witness',
                                     self.relay_command(group, self.policy(attempts=2))), 1)
        assert sum(e['Stage'] == 'pending' for e in refusal['events']) == 2
        self.assert_job_count(group, 1)
        newer = self.b.publish(group)
        sid = q(self.b.sid(group))
        revision = newer['State']['revision']
        publisher = self.b.f.c.connect(base.PUB[group])
        claim = json.loads(publisher.value(f'SELECT pipeline_api.claim_pod_trust_state_job({sid},{revision});'))
        attention = json.loads(publisher.value(f'SELECT pipeline_api.report_pod_trust_state_job('
                                              f"{sid},{revision},{q(claim['Token'])},'');"))
        assert attention['State'] == 'attention_required'
        refused = self.finish_worker(self.start_worker('attention-Witness',
                                     self.relay_command(group, self.policy(attempts=2))), 1)
        assert sum(e['Stage'] == 'pending' for e in refused['events']) == 2
        self.assert_job_count(group, 1)
        self.mark('actual-pending-and-attention-head-hide-older-confirmed-publication')

    def cases(self):
        self.gates()
        outcome = self.automatic_outcome()
        self.automatic_witness_after_losses()
        end = dt.datetime.fromisoformat(outcome['State']['notAfter'])
        delay = max(0, (end - dt.datetime.now(dt.timezone.utc)).total_seconds()) + 0.1
        assert delay < 31
        time.sleep(delay)
        refused = self.finish_worker(self.start_worker('expired-source',
                                     self.relay_command('Outcome', self.policy(attempts=2))), 1)
        assert sum(e['Stage'] == 'pending' for e in refused['events']) == 2
        self.writer.expect(self.enqueue_query('Outcome', outcome), '23514', 'outside original window', 'expiry applies to replay')
        self.assert_job_count('Outcome', 1)
        assert self.p.sign_accounting(self.b.f) == self.baseline_accounting and len(self.p.proxy.calls) == self.kms_calls
        self.mark('actual-original-expiry-refuses-redispatch-and-KMS-accounting-unchanged')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'scratch', 'kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--kind-subnet', required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, cleanup=False, sourceDigests=delivery.pins(args),
                  storageProfile='Independent disposable Docker tmpfs, live COMMIT and re-read')
    lab = None
    try:
        with tempfile.TemporaryDirectory(prefix='delivery-dispatch-', dir=args.scratch) as tmp:
            lab = Lab(out, Path(tmp), args)
            try:
                lab.setup()
                lab.cases()
                report.update(passed=True, versions=lab.p.versions, binaries={
                    name: common.digest((lab.p.binary / name).read_bytes())
                    for name in (RELAY, PUBLISHER, delivery.BINARY)
                })
            finally:
                report['cleanup'] = lab.close()
    except Exception as error:
        report.update(passed=False, diagnostic=str(error), traceback=traceback.format_exc(limit=8))
    if lab is not None:
        report.update(checks=lab.checks, processes=lab.processes, statusReads=lab.jobs, faults=lab.faults,
                      floorStates=lab.floor_before_after, sourceEvents=lab.b.events)
    report['sourcesUnchanged'] = report['sourceDigests'] == delivery.pins(args)
    report['passed'] = report['passed'] and report['cleanup'] and report['sourcesUnchanged']
    (out / 'report.json').write_bytes(common.encoded(report, True))
    print('PASS automated v2 delivery dispatch' if report['passed'] else 'FAIL automated v2 delivery dispatch', flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
