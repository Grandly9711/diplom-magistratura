#!/usr/bin/env python3
"""Check 030 through the owned v2 source, job CLI, publisher and separate consumer."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import copy
import datetime as dt
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('job_owned_fixture', ROOT / 'conformance/truststatecycle/check.py')
cycle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cycle)
base, common = cycle.base, cycle.common
CAPABILITY = 'pipeline_pod_trust_state_job_worker'


class Lab(cycle.Lab):
    """Use the existing owned producer and test one job authority per stream.

    Each real CLI call gets the enrolled publisher mount. The independent feed
    reader keeps its existing mounts. Any failed oracle aborts qualification.
    """

    def __init__(self, out, tmp, args):
        super().__init__(out, tmp, args)
        self.jobs = []
        self.final_accounting = {}

    def setup(self):
        self.b.setup()
        self.b.build(['-o', '/bin-out/', './cmd/aprime-pod-trust-state-job'])
        self.admin = self.b.f.c.admin
        self.initial_accounting = self.p.sign_accounting(self.b.f)
        self.initial_kms_contacts = len(self.p.proxy.calls)
        assert self.admin.value("SELECT to_regprocedure('pipeline_api.claim_pod_trust_state_job(uuid,bigint)') IS NOT NULL;") == 't'

    def call_job(self, name, group, action, revision=None, *, expected=0, change=None):
        publisher = self.b.publishers[group]
        config = dict(Version='aprime-pod-trust-state-publish-until/v2',
                      Policy=self.policy(attempts=2, window=5000), Publisher=copy.deepcopy(publisher['config']))
        if change:
            change(config['Publisher']['Publisher'])
        filename = 'job-' + uuid.uuid4().hex + '.json'
        (publisher['folder'] / filename).write_bytes(common.encoded(config))
        command = self.b.command(group, filename)
        command[-2] = '/binary/aprime-pod-trust-state-job'
        command.insert(-1, action)
        if revision is not None:
            command.append(str(revision))
        process = self.p.run.command(command, timeout=45)
        record = dict(name=name, group=group, action=action, revision=revision, process=process)
        self.jobs.append(record)
        if expected is not None:
            assert process['exitCode'] == expected, record
        if process['exitCode'] == 0:
            record['result'] = json.loads(process['stdout'])
            assert 'Token' not in record['result'], record
        else:
            assert not process['stdout'] and process['stderr'], record
        return record

    def status(self, name, group, revision=None, **kwargs):
        return self.call_job(name, group, 'status', revision, **kwargs).get('result')

    def installed(self, group, report, event):
        publication = json.loads((self.b.publishers[group]['output'] / 'head.json').read_bytes())
        self.b.verify_root(group, publication)
        source = report['Event']['Source']
        assert report['State'] == 'completed' and report['Worker'] == base.PUB[group], report
        assert report['Event']['SnapshotID'] == event['snapshot_id'] and report['Event']['Revision'] == event['revision']
        assert source == publication['Source'] and source['Revision'] == event['source_revision'], source
        assert source['Actor'] == event['actor'] and source['ActorOID'] == int(event['actor_oid']), source
        assert publication['State']['revision'] == event['revision'] and publication['State']['epoch'] == event['epoch']
        assert report['EnvelopeDigest'] == common.digest(base64.b64decode(publication['Envelope']))
        return publication

    def state_query(self, group):
        sid = self.b.sid(group)
        return f"SELECT pipeline_api.read_pod_trust_state_job('{sid}',0);"

    def enrollment(self):
        # An event already captured by 029 remains visible to its one-shot
        # publisher. Opting in creates jobs for later events only.
        previous = self.b.revoke('Witness', 'suspected')
        outcome = self.b.f.c.connect(base.PUB['Outcome'])
        outcome.expect(self.state_query('Outcome'), '42501', 'permission denied for function', 'missing job membership')
        for group, worker in base.PUB.items():
            self.admin.ok(f"INSERT INTO pipeline_admission.pod_trust_state_job_streams VALUES ('{self.b.sid(group)}');")
            self.admin.ok(f'GRANT {CAPABILITY} TO {worker};')
        self.status('no-backfill', 'Witness', previous['revision'], expected=1)
        assert self.b.accounting('Witness') == '4|1|0|0'
        self.mark('actual-explicit-enrollment-without-historical-backfill')

        outcome.expect(self.state_query('Witness'), '42501', 'LOGIN/OID/stream denied', 'worker stream scope')
        outcome.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;')
        try:
            outcome.expect(self.state_query('Outcome'), '22023', 'require READ COMMITTED', 'job isolation')
        finally:
            outcome.ok('ROLLBACK;')
        stale = 'job_worker_stale_oid'
        self.admin.ok(f'CREATE ROLE {stale} LOGIN; GRANT {CAPABILITY}, pipeline_pod_trust_state_publisher TO {stale};')
        self.admin.ok(f"INSERT INTO pipeline_admission.pod_trust_state_publishers SELECT '{stale}',oid,'{self.b.sid('Outcome')}' FROM pg_roles WHERE rolname='{base.WSEC}';")
        self.b.f.c.connect(stale).expect(self.state_query('Outcome'), '42501', 'LOGIN/OID/stream denied', 'stale job worker OID')
        for suffix in ('streams', 'jobs', 'claims', 'reports'):
            table = 'pod_trust_state_jobs' if suffix == 'jobs' else 'pod_trust_state_job_' + suffix
            assert self.admin.value(f"SELECT has_table_privilege('{base.PUB['Outcome']}','pipeline_admission.{table}','SELECT,INSERT,UPDATE,DELETE,TRUNCATE');") == 'f'
        self.mark('actual-job-worker-membership-scope-OID-isolation-and-private-tables')

    def failed_enqueue(self):
        self.admin.ok("""
CREATE FUNCTION public.refuse_job_fixture() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'owned job enqueue refused'; END $$;
CREATE TRIGGER refuse_job_fixture BEFORE INSERT ON pipeline_admission.pod_trust_state_jobs
FOR EACH ROW EXECUTE FUNCTION public.refuse_job_fixture();
""")
        security = self.b.f.c.connect(base.WSEC)
        key = self.b.c.states['Witness'][0]['keyID']
        security.expect(f"SELECT pipeline_security.revoke_witness_key('{key}','revoked','enqueue control','ignored');",
                        'P0001', 'owned job enqueue refused', 'source and outbox rollback on enqueue failure')
        assert self.b.accounting('Witness') == '4|1|0|0'
        assert self.admin.value(f"SELECT status FROM pipeline_security.witness_keys WHERE witness_key_id='{key}';") == 'suspected'
        self.status('rolled-back-job-absent', 'Witness', expected=1)
        self.admin.ok('DROP TRIGGER refuse_job_fixture ON pipeline_admission.pod_trust_state_jobs; DROP FUNCTION public.refuse_job_fixture();')
        self.mark('actual-enqueue-failure-rolls-back-SecurityOperator-and-outbox')

    def refused_reports(self, revision):
        sid = self.b.sid('Outcome')
        worker = self.b.f.c.connect(base.PUB['Outcome'])
        worker.ok('BEGIN;')
        try:
            claim = json.loads(worker.value(f"SELECT pipeline_api.claim_pod_trust_state_job('{sid}',{revision});"))
            assert claim['Job']['State'] == 'claimed'
            worker.ok('SAVEPOINT before_report;')
            report = f"SELECT pipeline_api.report_pod_trust_state_job('{sid}',{revision},"
            worker.expect(report + f"'{uuid.uuid4()}','');", '42501', 'claim denied', 'wrong report token')
            worker.ok('ROLLBACK TO SAVEPOINT before_report;')
            worker.expect(report + f"'{claim['Token']}','sha256:{'a' * 64}');", '23514', 'publication mismatch', 'completion without accepted envelope')
        finally:
            worker.ok('ROLLBACK;')
        assert self.status('claim-rolled-back', 'Outcome', revision)['State'] == 'queued'
        self.mark('actual-report-token-and-accepted-envelope-required')

    def success(self):
        event = self.b.revoke('Outcome')
        revision = event['revision']
        queued = self.status('queued-outcome', 'Outcome')
        assert queued['State'] == 'queued' and 'ClaimedAt' not in queued and 'ReportedAt' not in queued
        self.refused_reports(revision)
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(self.call_job, f'claim-racer-{i}', 'Outcome', 'run', revision, expected=None) for i in (1, 2)]
            results = [attempt.result() for attempt in attempts]
        assert sorted(result['process']['exitCode'] for result in results) == [0, 1], results
        winner, = (result for result in results if result['process']['exitCode'] == 0)
        loser, = (result for result in results if result['process']['exitCode'] == 1)
        assert 'publication-started' not in loser['process']['stderr'], loser
        report = winner['result']
        self.installed('Outcome', report, event)
        assert self.status('status-without-root-file', 'Outcome', change=lambda c: c.update(RootPrivateKey='/absent')) == report
        assert self.b.accounting('Outcome') == f'{revision}|1|1|1'
        receipt = self.b.fetch('Outcome', 'Outcome')
        assert receipt['Outcome']['EnvelopeDigest'] == report['EnvelopeDigest']
        self.b.verify_denied('Outcome')
        self.mark('actual-one-claim-one-accepted-envelope-independent-v2-consumer-denial')

    def lose_commit(self, name, group, revision, statement, connections):
        # Use the original database certificate and this job's scoped LOGIN.
        folder = self.tmp / ('job-proxy-' + name)
        folder.mkdir(mode=0o700)
        for source, destination in [('ca.pem', 'ca.pem'), ('database.pem', 'database.pem'), ('database.key', 'database.key'),
                                    (f'publish-{group.lower()}.pem', 'db-client.pem'), (f'publish-{group.lower()}.key', 'db-client.key')]:
            path = folder / destination
            shutil.copyfile(self.p.private / source, path)
            if path.suffix == '.key':
                path.chmod(0o600)
        proxy = cycle.fault.OnceCommitLoss(folder, self.p.address, self.p.port, 'db.fixture.test', statement)
        try:
            result = self.call_job(name, group, 'run', revision, expected=1,
                                   change=lambda c: c['Database'].update(Address='127.0.0.1', Port=proxy.port))
            assert proxy.committed.wait(3) and not proxy.errors, proxy.errors
            assert proxy.accepted == connections, proxy.accepted
            self.faults.append(dict(name=name, statement=statement, backendCommitted=True, connections=proxy.accepted))
            return result
        finally:
            proxy.close()

    def report_loss_and_supersession(self):
        stale = self.b.revoke('Outcome')['revision']
        event = self.b.revoke('Outcome')
        revision = event['revision']
        assert self.status('superseded-queued-job', 'Outcome', stale)['State'] == 'superseded'
        old = self.call_job('superseded-refused', 'Outcome', 'run', stale, expected=1)
        assert 'publication-started' not in old['process']['stderr']
        self.mark('actual-superseded-job-cannot-claim-or-start-publication')
        self.lose_commit('lost-report', 'Outcome', revision, 'pipeline_api.report_pod_trust_state_job', 2)
        report = self.status('inspect-lost-report', 'Outcome', revision)
        self.installed('Outcome', report, event)
        rerun = self.call_job('retry-completed-job-refused', 'Outcome', 'run', revision, expected=1)
        assert 'publication-started' not in rerun['process']['stderr']
        assert self.status('after-completed-rerun', 'Outcome', revision) == report
        self.mark('actual-lost-report-COMMIT-visible-by-status-without-job-replay')

    def attention_and_expiry(self):
        before = (self.b.publishers['Outcome']['output'] / 'head.json').read_bytes()
        revision = self.b.revoke('Outcome')['revision']
        self.call_job('missing-root-credential', 'Outcome', 'run', revision, expected=1,
                      change=lambda c: c.update(RootPrivateKey='/absent'))
        attention = self.status('explicit-attention', 'Outcome', revision)
        assert attention['State'] == 'attention_required' and attention['ReportedAt'] and not attention['EnvelopeDigest']
        assert (self.b.publishers['Outcome']['output'] / 'head.json').read_bytes() == before
        self.call_job('attention-retry-refused', 'Outcome', 'run', revision, expected=1)
        self.mark('actual-publisher-failure-records-attention-without-file-change')

        witness_path = self.b.publishers['Witness']['output'] / 'head.json'
        before = witness_path.read_bytes()
        witness = self.b.revoke('Witness')['revision']
        result = self.lose_commit('lost-claim', 'Witness', witness, 'pipeline_api.claim_pod_trust_state_job', 1)
        assert 'publication-started' not in result['process']['stderr']
        claimed = self.status('inspect-lost-claim', 'Witness', witness)
        assert claimed['State'] == 'claimed' and 'ReportedAt' not in claimed
        self.call_job('claimed-job-retry-refused', 'Witness', 'run', witness, expected=1)
        assert self.b.accounting('Witness') == f'{witness}|2|0|0' and witness_path.read_bytes() == before
        self.mark('actual-lost-claim-COMMIT-prevents-publisher-and-second-claim')

        unclaimed = self.b.revoke('Outcome')['revision']
        queued = self.status('before-expiry-unclaimed', 'Outcome', unclaimed)
        assert queued['State'] == 'queued'
        expiry = dt.datetime.fromisoformat(queued['Event']['NotAfter'])
        delay = (expiry - dt.datetime.now(dt.timezone.utc)).total_seconds()
        assert 0 < delay < 30
        time.sleep(delay + .1)
        assert self.status('expired-unclaimed', 'Outcome', unclaimed)['State'] == 'expired'
        self.call_job('expired-job-refused', 'Outcome', 'run', unclaimed, expected=1)
        orphan = self.status('expired-claim-attention', 'Witness', witness)
        assert orphan['State'] == 'attention_required' and 'ReportedAt' not in orphan and orphan['ClaimedAt'] == claimed['ClaimedAt']
        self.mark('actual-expiry-preserves-claim-and-distinguishes-unclaimed-work')

    def cases(self):
        self.enrollment()
        self.failed_enqueue()
        self.success()
        self.report_loss_and_supersession()
        self.attention_and_expiry()
        self.final_accounting = self.p.sign_accounting(self.b.f)
        assert self.final_accounting == self.initial_accounting and len(self.p.proxy.calls) == self.initial_kms_contacts
        self.runtime_events = self.p.pod_events()
        self.runtime_creates = self.p.runtime_audit()
        assert len(self.runtime_events) == 8 and len(self.runtime_creates) == 1
        self.mark('actual-job-worker-leaves-Executor-Witness-and-outcome-KMS-accounting-intact')


def source_pins(args):
    paths = [p for name in ('cmd', 'internal', 'conformance', 'sql', 'scripts', 'k8s', 'testdata', 'vendor')
             for p in (ROOT / name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    paths += list(ROOT.glob('*.go')) + [ROOT / name for name in (
        'go.mod', 'go.sum', 'go.work', 'go.work.sum', 'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py')
        if (ROOT / name).is_file()]
    paths += [args.kind, args.kubectl, args.cilium_manifest]
    return {str(p.resolve()): common.digest(p.read_bytes()) for p in sorted(set(paths))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--kind-subnet', required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, cleanup=False, sourceDigests=source_pins(args),
                  storageProfile='Separate disposable Docker tmpfs primary (4 GiB) and floor (1 GiB)')
    lab = None
    try:
        with tempfile.TemporaryDirectory(prefix='trust-state-job-', dir='/tmp') as temporary:
            report['privateRuntimeDirectory'] = temporary
            lab = Lab(out, Path(temporary), args)
            try:
                lab.setup()
                lab.cases()
                report.update(passed=True, versions=lab.p.versions,
                              binaryDigest=common.digest((lab.p.binary / 'aprime-pod-trust-state-job').read_bytes()))
            finally:
                report['cleanup'] = lab.close()
    except Exception as error:
        report.update(passed=False, diagnostic=str(error), traceback=traceback.format_exc(limit=8))
    if lab:
        report.update(checks=lab.checks, jobs=lab.jobs, sourceEvents=lab.b.events, faults=lab.faults,
                      producerChecks=lab.p.checks, producerAccounting=lab.final_accounting,
                      independentFetches=lab.b.fetches, baseChecks=lab.b.checks,
                      apiAudit=getattr(lab, 'runtime_events', []), runtimeCreates=getattr(lab, 'runtime_creates', []))
    report['sourcesUnchanged'] = report['sourceDigests'] == source_pins(args)
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out / 'report.json').write_bytes(common.encoded(report, True))
    print('PASS v2 publication jobs' if report['passed'] else 'FAIL v2 publication jobs', flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
