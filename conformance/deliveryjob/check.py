#!/usr/bin/env python3
"""Qualify one pinned delivery job through the real v2 feed and independent floor."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('delivery_owned_fixture', ROOT / 'conformance/truststatecycle/check.py')
cycle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cycle)
base, common = cycle.base, cycle.common
WORKER = base.consumer.FLOOR_USER
CAPABILITY = 'aprime_floor_delivery_worker'
BINARY = 'aprime-pod-trust-state-delivery-job'


def literal(value):
    if isinstance(value, int):
        return str(value)
    return "'" + value.replace("'", "''") + "'"


class Lab(cycle.Lab):
    """Own the producer/feed and floor fixtures, with disjoint worker mounts."""

    def __init__(self, out, tmp, args):
        super().__init__(out, tmp, args)
        self.jobs = []
        self.floor_before_after = []

    def setup(self):
        self.b.setup()
        self.b.build(['-o', '/bin-out/', './cmd/' + BINARY])
        self.floor = self.p.floor
        for number in ('002_incarnation_cutover.sql', '003_v2_delivery_jobs.sql'):
            self.floor.sql((ROOT / 'sql/checkpointfloor' / number).read_text())
        for target in ('cas', 'mismatch', 'expiry', 'stale-oid'):
            self.b.targets[target] = self.b.c.checkpoint(target)
        self.baseline_accounting = self.p.sign_accounting(self.b.f)
        self.kms_calls = len(self.p.proxy.calls)

    def scope(self, target, group):
        _, cfg, _ = self.b.targets[target]
        floor, authority = cfg['Floor'], cfg['FloorAuthority']
        return (authority['ServiceID'], authority['IncarnationID'], floor['CheckpointID'], floor['EnrollmentID'],
                self.b.c.states[group][0]['purpose'])

    def sql_args(self, target, group):
        return ','.join(map(literal, self.scope(target, group)))

    def api_args(self, target, group):
        return self.sql_args(target, group) + ',' + literal(self.b.sid(group))

    def enroll(self, target, group, oid_login=WORKER):
        self.floor.sql(f"INSERT INTO floor_core.delivery_streams SELECT {self.sql_args(target, group)},"
                       f"{literal(self.b.sid(group))},{literal(WORKER)},oid FROM pg_roles WHERE rolname={literal(oid_login)};")

    def enqueue(self, target, group, publication):
        state = publication['State']
        values = [state[k] for k in ('revision', 'epoch', 'status')]
        values += [publication['Anchor']['EnvelopeDigest'], state['issuedAt'], state['notAfter']]
        self.floor.sql("INSERT INTO floor_core.delivery_jobs(service_id,incarnation_id,checkpoint_id,enrollment_id,purpose,"
                       "revision,epoch,deny_status,envelope_digest,issued_at,not_after) VALUES ("
                       + self.sql_args(target, group) + ',' + ','.join(map(literal, values)) + ');')
        return state['revision']

    def job_configuration(self, target, group, *, port=None, policy=None):
        cfg = dict(Version='aprime-pod-trust-state-follow/v2', Policy=policy or self.policy(attempts=2, window=8000),
                   Fetch=self.b.fetch_config(target, group))
        if port is not None:
            cfg['Fetch']['Consumer']['FloorAuthority']['Database'].update(Address='127.0.0.1', Port=port)
        return cfg

    def job_command(self, target, group, action, revision=None, *, port=None, policy=None):
        cfg = self.job_configuration(target, group, port=port, policy=policy)
        path = self.b.c.live / ('delivery-' + uuid.uuid4().hex + '.json')
        path.write_bytes(common.encoded(cfg))
        command = ['docker', 'run', '--rm', '--pull=never', '--network', 'host', '--read-only', '--cap-drop=ALL',
                   '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}', '--label', self.p.run.label]
        mounts = [(self.b.c.live, '/live', True), (self.p.binary, '/binary', True),
                  (self.b.c.credentials[WORKER], '/floor-client', True)]
        if action != 'status':
            mounts.extend([(self.b.public, '/public', True), (self.b.feed_client, '/feed', True),
                           (self.b.targets[target][0], '/checkpoint', False)])
        for source, dest, readonly in mounts:
            command += ['--mount', f'type=bind,src={source},dst={dest}' + (',readonly' if readonly else '')]
        command += [self.p.run.image, '/binary/' + BINARY, action, '/live/' + path.name, self.scope(target, group)[4]]
        if revision is not None:
            command.append(str(revision))
        return command

    def call_job(self, name, target, group, action, revision=None, *, expect=0, port=None):
        command = self.job_command(target, group, action, revision, port=port)
        p = self.p.run.command(command, timeout=45)
        events = [json.loads(line) for line in p['stderr'].splitlines() if line.startswith('{')]
        record = dict(name=name, target=target, purpose=group, action=action, revision=revision, process=p, events=events)
        self.jobs.append(record)
        if expect is not None:
            assert p['exitCode'] == expect, record
        if p['exitCode'] == 0:
            record['result'] = json.loads(p['stdout'])
            assert 'Token' not in record['result']
        else:
            assert not p['stdout'] and p['stderr'], record
        return record

    def status(self, name, target, group, revision=None, **kwargs):
        return self.call_job(name, target, group, 'status', revision, **kwargs).get('result')

    def run_job(self, name, target, group, revision, **kwargs):
        return self.call_job(name, target, group, 'run', revision, **kwargs)

    def snapshot_pair(self, target):
        _, _, cid, eid, _ = self.scope(target, 'Outcome')
        remote = self.floor.snapshot(cid, eid)
        local = json.loads((self.b.targets[target][0] / 'head.json').read_bytes())
        return dict(remote=remote, local=local)

    def check_installed(self, target, group, saved, publication):
        pair = self.snapshot_pair(target)
        wanted = publication['Envelope']
        assert pair['local'][group + 'Envelope'] == wanted
        remote = json.loads(base64.b64decode(pair['remote']['body']))
        assert pair['local'] == remote
        assert saved['State'] == 'completed' and saved['Pin']['EnvelopeDigest'] == publication['Anchor']['EnvelopeDigest']
        assert saved['Result'] == dict(Sequence=pair['remote']['sequence'], Digest=pair['remote']['digest'])
        assert saved['PreviousSequence'] + 1 == saved['Result']['Sequence']
        self.floor_before_after.append(dict(target=target, phase='completed', pair=pair))

    def gates(self):
        worker = self.floor.session(WORKER)
        read = f"SELECT floor_api.read_delivery_job({self.api_args('Outcome', 'Outcome')},0);"
        worker.expect(read, '42501', 'permission denied for function', 'delivery membership required')
        self.floor.sql(f'GRANT {CAPABILITY} TO {WORKER};')
        worker.expect(read, '42501', 'LOGIN/OID/stream denied', 'explicit stream enrollment')
        for target in ('Outcome', 'unseen', 'uncertain', 'cas', 'mismatch'):
            self.enroll(target, 'Outcome')
        for target in ('Witness', 'expiry'):
            self.enroll(target, 'Witness')
        self.enroll('stale-oid', 'Outcome', base.consumer.RECOVERY_USER)
        stale = f"SELECT floor_api.read_delivery_job({self.api_args('stale-oid', 'Outcome')},0);"
        worker.expect(stale, '42501', 'LOGIN/OID/stream denied', 'stale worker OID')
        foreign = read.replace(self.b.sid('Outcome'), self.b.sid('Witness'))
        worker.expect(foreign, '42501', 'LOGIN/OID/stream denied', 'wrong configured snapshot')
        worker.ok('BEGIN ISOLATION LEVEL REPEATABLE READ;')
        try:
            worker.expect(read, '22023', 'writable primary READ COMMITTED', 'delivery isolation')
        finally:
            worker.ok('ROLLBACK;')
        self.floor.session(base.consumer.RECOVERY_USER).expect(read, '42501', 'permission denied for function', 'recovery has no job authority')
        for table in ('delivery_streams', 'delivery_jobs', 'delivery_claims', 'delivery_reports'):
            statement = f"SELECT has_table_privilege('{WORKER}','floor_core.{table}','SELECT,INSERT,UPDATE,DELETE,TRUNCATE');"
            assert self.floor.sql(statement).strip() == 'f'
        self.mark('actual-job-membership-incarnation-scoped-worker-OID-and-RC-gates')

    def report_refusals(self, revision):
        worker = self.floor.session(WORKER)
        scoped = self.api_args('Outcome', 'Outcome') + ',' + str(revision)
        worker.ok('BEGIN;')
        try:
            claim = json.loads(worker.value(f'SELECT floor_api.claim_delivery_job({scoped});'))
            worker.ok('SAVEPOINT report;')
            worker.expect(f"SELECT floor_api.report_delivery_job({scoped},'{uuid.uuid4()}',0,'');",
                          '42501', 'claim denied', 'report token')
            worker.ok('ROLLBACK TO SAVEPOINT report;')
            fake = 'sha256:' + 'a' * 64
            missing_sequence = claim['Job']['PreviousSequence'] + 1
            worker.expect(f"SELECT floor_api.report_delivery_job({scoped},'{claim['Token']}',{missing_sequence},'{fake}');",
                          '23514', 'floor receipt mismatch', 'report requires actual floor advance')
        finally:
            worker.ok('ROLLBACK;')
        assert self.status('rolled-back-claim', 'Outcome', 'Outcome', revision)['State'] == 'queued'
        self.mark('actual-report-requires-original-token-and-retained-floor-advance')

    def lose(self, name, target, revision, statement, connections):
        proxy = self.proxy('floor', 'floor_api.' + statement)
        try:
            result = self.run_job(name, target, 'Outcome', revision, expect=1, port=proxy.port)
            assert proxy.committed.wait(3) and not proxy.errors, proxy.errors
            with proxy.lock:
                counts = dict(sqlSessions=proxy.sql_sessions, cancelRequests=proxy.cancel_requests,
                              acceptedSockets=proxy.accepted)
            assert counts['sqlSessions'] == connections, counts
            self.faults.append(dict(name=name, backendCommitted=True, statement=statement, **counts))
            return result
        finally:
            proxy.close()
            self.proxies.remove(proxy)

    def cases(self):
        self.gates()
        self.b.revoke('Outcome')
        outcome = self.b.publish('Outcome')
        revision = outcome['State']['revision']
        for target in ('Outcome', 'unseen', 'uncertain', 'cas', 'mismatch'):
            assert self.enqueue(target, 'Outcome', outcome) == revision
        self.report_refusals(revision)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.run_job, f'race-{i}', 'Outcome', 'Outcome', revision, expect=None) for i in (1, 2)]
            calls = [future.result() for future in futures]
        assert sorted(r['process']['exitCode'] for r in calls) == [0, 1]
        winner, = (r for r in calls if r['process']['exitCode'] == 0)
        loser, = (r for r in calls if r['process']['exitCode'] == 1)
        assert not loser['events']
        self.check_installed('Outcome', 'Outcome', winner['result'], outcome)
        assert self.status('completed-status-only', 'Outcome', 'Outcome') == winner['result']
        self.b.verify_denied('Outcome')
        self.mark('actual-one-claim-one-v2-floor-advance-and-independent-CI-denial')

        before = self.snapshot_pair('unseen')
        refused = self.lose('lost-claim', 'unseen', revision, 'claim_delivery_job', 1)
        assert not refused['events']
        pending = self.status('inspect-lost-claim', 'unseen', 'Outcome', revision)
        assert pending['State'] == 'claimed' and 'ReportedAt' not in pending
        assert not self.run_job('lost-claim-retry', 'unseen', 'Outcome', revision, expect=1)['events']
        assert self.snapshot_pair('unseen') == before
        self.mark('actual-lost-claim-COMMIT-stops-before-fetch-and-no-reclaim')

        refused = self.lose('lost-report', 'uncertain', revision, 'report_delivery_job', 2)
        assert sum(e['Stage'] == 'adoption-confirmed' for e in refused['events']) == 1
        saved = self.status('inspect-lost-report', 'uncertain', 'Outcome', revision)
        self.check_installed('uncertain', 'Outcome', saved, outcome)
        assert not self.run_job('reported-retry', 'uncertain', 'Outcome', revision, expect=1)['events']
        self.mark('actual-lost-report-COMMIT-inspected-without-adoption-replay')

        before = self.snapshot_pair('cas')
        refused = self.lose('lost-floor-cas', 'cas', revision, 'advance_head', 2)
        after = self.snapshot_pair('cas')
        assert before['local'] == after['local'] and after['remote']['sequence'] == before['remote']['sequence'] + 1
        assert sum(e['Stage'] == 'adoption-started' for e in refused['events']) == 1 and refused['events'][-1]['Stage'] == 'adoption-rejected-or-uncertain'
        attention = self.status('inspect-lost-floor-cas', 'cas', 'Outcome', revision)
        assert attention['State'] == 'attention_required' and attention['ReportedAt'] and 'Result' not in attention
        assert not self.run_job('lost-floor-cas-retry', 'cas', 'Outcome', revision, expect=1)['events']
        self.floor_before_after.append(dict(target='cas', before=before, after=after))
        self.b.recover('cas')
        repaired = self.snapshot_pair('cas')
        assert repaired['remote'] == after['remote'] and repaired['local']['Sequence'] == after['remote']['sequence']
        self.mark('actual-uncertain-floor-CAS-terminal-and-explicit-read-only-recovery')

        self.b.revoke('Outcome')
        newer = self.b.publish('Outcome')
        assert newer['State']['revision'] > revision
        before = self.snapshot_pair('mismatch')
        refused = self.run_job('foreign-complete-envelope', 'mismatch', 'Outcome', revision, expect=1)
        assert sum(e['Stage'] == 'fetch-started' for e in refused['events']) == 1
        assert refused['events'][-1]['Stage'] == 'adoption-rejected-or-uncertain'
        assert self.snapshot_pair('mismatch') == before
        assert self.status('mismatch-attention', 'mismatch', 'Outcome', revision)['State'] == 'attention_required'
        self.mark('actual-other-valid-signed-revision-refused-before-floor-CAS')

        self.b.revoke('Witness', 'suspected')
        witness = self.b.publish('Witness')
        wanted = self.enqueue('Witness', 'Witness', witness)
        self.enqueue('expiry', 'Witness', witness)
        completed = self.run_job('witness-delivery', 'Witness', 'Witness', wanted)['result']
        self.check_installed('Witness', 'Witness', completed, witness)
        self.mark('actual-separate-Witness-root-and-stream-delivered')

        end = dt.datetime.fromisoformat(witness['State']['notAfter'])
        delay = (end - dt.datetime.now(dt.timezone.utc)).total_seconds()
        assert 0 < delay < 30
        time.sleep(delay + .1)
        assert self.status('expired-unclaimed', 'expiry', 'Witness', wanted)['State'] == 'expired'
        assert not self.run_job('expired-no-transfer', 'expiry', 'Witness', wanted, expect=1)['events']
        expired_claim = self.status('orphaned-claim-expired', 'unseen', 'Outcome', revision)
        assert expired_claim['State'] == 'attention_required' and expired_claim['ClaimedAt'] == pending['ClaimedAt']
        assert 'ReportedAt' not in expired_claim and 'Result' not in expired_claim
        assert self.p.sign_accounting(self.b.f) == self.baseline_accounting and len(self.p.proxy.calls) == self.kms_calls
        self.mark('actual-expiry-keeps-original-claim-and-distinct-unclaimed-state')


def pins(args):
    files = [p for folder in ('cmd', 'internal', 'conformance', 'sql', 'scripts', 'k8s', 'testdata', 'vendor')
             for p in (ROOT / folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    files += [ROOT / n for n in ('go.mod', 'go.sum', 'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py')]
    files += [args.kind, args.kubectl, args.cilium_manifest]
    return {str(p.resolve()): common.digest(p.read_bytes()) for p in sorted(set(files))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--scratch', type=Path, default=ROOT / 'tmp')
    parser.add_argument('--kind-subnet', required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, cleanup=False, sourceDigests=pins(args),
                  storageProfile='Independent disposable Docker tmpfs floor and primary, COMMIT/re-read')
    lab = None
    try:
        with tempfile.TemporaryDirectory(prefix='delivery-job-', dir=args.scratch) as tmp:
            report['privateRuntimeDirectory'] = tmp
            lab = Lab(out, Path(tmp), args)
            try:
                lab.setup()
                lab.cases()
                report.update(passed=True, versions=lab.p.versions,
                              binaryDigest=common.digest((lab.p.binary / BINARY).read_bytes()))
            finally:
                report['cleanup'] = lab.close()
    except Exception as error:
        report.update(passed=False, diagnostic=str(error), traceback=traceback.format_exc(limit=8))
    if lab is not None:
        report.update(checks=lab.checks, jobs=lab.jobs, faults=lab.faults, producerChecks=lab.p.checks,
                      sourceEvents=lab.b.events, floorStates=lab.floor_before_after)
    report['sourcesUnchanged'] = report['sourceDigests'] == pins(args)
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out / 'report.json').write_bytes(common.encoded(report, True))
    print('PASS independent v2 delivery jobs' if report['passed'] else 'FAIL independent v2 delivery jobs', flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
