#!/usr/bin/env python3
"""Qualify registry unavailability, restart and anchor restore on an owned Docker stand."""

import json
from pathlib import Path
import runpy
import subprocess
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
anchored = runpy.run_path(str(ROOT / 'conformance/dispatchanchor/check.py'))
recovery, restore, common, kube, q = (anchored[name] for name in ('recovery', 'restore', 'common', 'kube', 'q'))
GATE_REFUSAL = 'anchor recovery continuity refused or unconfirmed'


class Registry(restore['Authority']):
    """Independent current-incarnation gate, with one scoped mTLS reader."""

    service = 'dispatch-continuity'
    database = 'dispatch_continuity'
    client_mount = '/continuity'
    principal = 'aprime_dispatch_continuity_fixture'
    role = 'aprime_dispatch_continuity_reader'
    migrations = ('sql/dispatchcontinuity/001_dispatch_continuity.sql',)

    def data_mount(self):
        """Keep PGDATA across this registry's stop/start. Docker owns its disposable volume."""
        return ['--mount', 'type=volume,target=/var/lib/postgresql']

    def inspect(self):
        """Read the exact Docker container owned by this fixture."""
        container = json.loads(self.run(['docker', 'inspect', '--type', 'container', self.name]))[0]
        label, owner = self.suite.run.label.split('=', 1)
        assert container['Config']['Labels'].get(label) == owner
        return container

    @staticmethod
    def data_volume(container):
        mounts = [m for m in container['Mounts'] if m['Destination'] == '/var/lib/postgresql']
        assert len(mounts) == 1 and mounts[0]['Type'] == 'volume' and mounts[0]['RW']
        return mounts[0]['Name']

    def identity(self):
        """Read PostgreSQL and LOGIN identity independently from the Docker instance."""
        return json.loads(self.sql(f"""
SELECT jsonb_build_object('systemIdentifier',(pg_control_system()).system_identifier::text,
 'databaseOID',d.oid::text,'loginOID',r.oid::text,'postmasterStartedAt',pg_postmaster_start_time())
FROM pg_database d CROSS JOIN pg_roles r WHERE d.datname=current_database() AND r.rolname={q(self.principal)};
"""))

    def close(self):
        """Remove and verify the owned container, private bridge and anonymous PGDATA."""
        volume = None
        try:
            if self.running:
                volume = self.data_volume(self.inspect())
        finally:
            cleaned = super().close()
        return cleaned and (volume is None or not self.run(['docker', 'volume', 'ls', '-q', '--filter', f'name=^{volume}$']))

    def snapshot(self):
        return json.loads(self.sql("""
SELECT jsonb_build_object('head',(SELECT to_jsonb(h) FROM dispatch_continuity_core.heads h),
 'freezes',(SELECT count(*) FROM dispatch_continuity_core.freezes),
 'permits',(SELECT count(*) FROM dispatch_continuity_core.permits),
 'confirmations',(SELECT count(*) FROM dispatch_continuity_core.confirmations),
 'incarnations',(SELECT jsonb_agg(to_jsonb(i) ORDER BY anchor_id,incarnation) FROM dispatch_continuity_core.incarnations i),
 'principals',(SELECT jsonb_agg(to_jsonb(p) ORDER BY anchor_id,authority_id,lineage_id,scope_id,login)
               FROM dispatch_continuity_core.principals p));
"""))


class Candidate(anchored['Anchor']):
    """Isolated logical restore target with a distinct server and client identity."""

    service = 'dispatch-anchor-restored'
    principal = 'aprime_dispatch_anchor_restored'
    other_principal = 'aprime_dispatch_anchor_other'

    def setup(self):
        super().setup()
        self.sql(f'CREATE ROLE {self.other_principal} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; '
                 f'GRANT {self.role} TO {self.other_principal};')


class Suite(anchored['Suite']):
    """Use the real proxy and API audit to prove the external recovery fence."""

    candidate_type = Candidate

    def __init__(self, out, temporary, args):
        super().__init__(out, temporary, args)
        self.authority.migrations += ('sql/dispatchfence/004_recoverable_proxy.sql',)
        self.anchor.migrations += ('sql/dispatchanchor/002_recoverable_incarnation.sql',)
        self.registry = Registry(self, args.continuity_subnet)
        self.candidate = self.candidate_type(self, args.candidate_subnet)
        self.previous, self.next, self.recovery_id = (str(uuid.uuid4()) for _ in range(3))

    def setup(self):
        super().setup()
        self.registry.setup()
        self.candidate.setup()

    def protect(self, flow, inputs, first, *, anchor=None, incarnation=None):
        config, work = super().protect(flow, inputs, first)
        database = anchor or self.anchor
        instance = database.sql('SELECT dispatch_anchor_core.instance()')
        config.update(Version='aprime-dispatch-proxy/v3', Anchor=dict(
            ID=self.anchor.aid, Incarnation=incarnation or self.previous, Instance=instance,
            Database=database.connection, Continuity=self.registry.connection))
        return config, work

    def send(self, config):
        connection = config['Anchor']['Database']
        server = self.anchor if connection == self.anchor.connection else self.candidate
        assert connection == server.connection
        return restore['Suite'].send(self, config, extra_mounts=((server.client, '/anchor'),
                                                                (self.registry.client, '/continuity')))

    def checkpoint(self, anchor):
        return anchor.sql(f'SELECT dispatch_anchor_core.checkpoint({q(self.anchor.aid)})')

    def journal(self):
        return json.loads(self.authority.sql(f'SELECT dispatch_fence_core.anchor_journal({q(self.anchor.aid)})'))

    def heads(self, anchor):
        """Return the complete active and halted scope inventory and exact head."""
        return json.loads(anchor.sql(f"""
SELECT jsonb_agg(jsonb_build_object('AuthorityID',s.authority_id,'LineageID',s.lineage_id,
 'ScopeID',s.scope_id,'Digest',h.digest,'Revision',s.revision,'Halted',s.halted_at IS NOT NULL)
 ORDER BY s.authority_id,s.lineage_id,s.scope_id COLLATE "C")
FROM dispatch_anchor_core.scopes s JOIN dispatch_anchor_core.history h
USING(anchor_id,authority_id,lineage_id,scope_id,revision) WHERE s.anchor_id={q(self.anchor.aid)};
"""))

    def seed(self, config):
        pin = config['Work']
        scope = anchored['scope'](pin)
        a, old, instance = map(q, (self.anchor.aid, self.previous, config['Anchor']['Instance']))
        self.anchor.sql(f"""
BEGIN;
INSERT INTO dispatch_anchor_core.incarnations VALUES ({a},{old},{instance});
INSERT INTO dispatch_anchor_core.incarnation_heads VALUES ({a},{old});
COMMIT;
""")
        baseline = self.authority.sql(f'SELECT dispatch_fence_core.bind_anchor({scope},{a})')
        self.anchor.seed(pin, baseline)

        for scope_id in ('retained-scope', 'unrelated-live'):
            extra = dict(pin, ScopeID=scope_id)
            key = anchored['scope'](extra)
            proof = q(common.digest(scope_id.encode()))
            self.authority.sql(f"""
BEGIN;
INSERT INTO dispatch_fence_core.scopes(authority_id,lineage_id,scope_id,store_id,domain_id)
SELECT {key},store_id,domain_id FROM dispatch_fence_core.scopes WHERE (authority_id,lineage_id,scope_id)=({scope});
INSERT INTO dispatch_fence_core.principals
SELECT {key},rolname,oid,1 FROM pg_roles WHERE rolname={q(self.authority.principal)};
SELECT dispatch_fence_core.open_scope({key},1,gen_random_uuid(),{proof},{proof});
COMMIT;
""")
            self.anchor.seed(extra, self.authority.sql(f'SELECT dispatch_fence_core.bind_anchor({key},{a})'))
        self.registry.sql(f"""
BEGIN;
INSERT INTO dispatch_continuity_core.incarnations VALUES ({a},{old},{instance});
INSERT INTO dispatch_continuity_core.heads(anchor_id,incarnation) VALUES ({a},{old});
INSERT INTO dispatch_continuity_core.principals
SELECT {a},{scope},rolname,oid FROM pg_roles WHERE rolname={q(self.registry.principal)};
COMMIT;
""")
        return anchored['scope'](dict(pin, ScopeID='retained-scope'))

    def backup_anchor(self):
        return subprocess.check_output(['docker', 'exec', '-u', 'postgres', self.anchor.name,
                                        'pg_dump', '-U', 'postgres', '-Fc', self.anchor.database], timeout=25)

    def restore_archive(self, backup, database):
        candidate = self.candidate
        candidate.sql('CREATE DATABASE ' + database, database='postgres')
        argv = ['docker', 'exec', '-i', '-u', 'postgres', candidate.name, 'pg_restore',
                '-U', 'postgres', '--exit-on-error', '-d', database]
        restored = subprocess.run(argv, input=backup, capture_output=True, timeout=25)
        assert restored.returncode == 0, restored.stderr.decode()[-1600:]
        candidate.sql('GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO aprime_dispatch_anchor_owner',
                      database=database)

    def fence_original(self):
        name, network = self.anchor.name, self.anchor.network
        inspect = lambda: json.loads(self.anchor.run(['docker', 'inspect', '--type', 'container', name]))[0]
        before = inspect()
        label, owner = self.run.label.split('=', 1)
        assert before['Config']['Labels'].get(label) == owner and before['State']['Running']
        assert set(before['NetworkSettings']['Networks']) == {network}
        self.anchor.run(['docker', 'network', 'disconnect', network, before['Id']])
        after = inspect()
        assert after['Id'] == before['Id'] and not after['NetworkSettings']['Networks']
        return dict(containerID=before['Id'], network=network, endpoints=0)

    def require_no_create(self, label, audit, uses, **kwargs):
        flow, inputs = self.flow(label)
        config, _ = self.protect(flow, inputs, False, **kwargs)
        return self.require_refusal(config, GATE_REFUSAL, audit, uses)

    def check_recovery_acl(self):
        arguments = 'uuid,uuid,text,bigint,uuid,uuid,text,text,text,text,uuid,text,uuid'
        login = q(self.authority.principal)
        assert self.authority.sql(f"""
SELECT has_function_privilege({login},'dispatch_fence_api.burn_anchored({arguments})','EXECUTE'),
       has_function_privilege({login},'dispatch_fence_api.burn_recoverable({arguments})','EXECUTE');
""") == 'f|t'
        login = q(self.anchor.principal)
        assert self.anchor.sql(f"""
SELECT has_function_privilege({login},'dispatch_anchor_api.advance(uuid,uuid,uuid,text,text,text)','EXECUTE'),
       has_function_privilege({login},'dispatch_anchor_api.advance_recoverable(uuid,uuid,uuid,text,text,text,uuid,text)','EXECUTE');
""") == 'f|t'
        login = q(self.registry.principal)
        assert self.registry.sql(f"""
SELECT has_function_privilege({login},'dispatch_continuity_core.confirm(uuid,uuid,uuid,uuid,text,text,text,text)','EXECUTE'),
       has_function_privilege({login},'dispatch_continuity_api.require_active(uuid,uuid,text,uuid,uuid,text)','EXECUTE');
""") == 'f|t'

    def active_registry_tls(self, config):
        """Verify actual TLS and the scoped registry API before and after restart."""
        registry = self.registry
        anchor, pin = config['Anchor'], config['Work']
        args = ','.join(q(value) for value in (anchor['ID'], anchor['Incarnation'], anchor['Instance'],
                                               pin['AuthorityID'], pin['LineageID'], pin['ScopeID']))
        sql = f"""
SELECT jsonb_build_object('login',session_user,'tls',version,
 'active',dispatch_continuity_api.require_active({args}))
FROM pg_stat_ssl WHERE pid=pg_backend_pid();
"""
        command = self.psql(registry.network, registry.connection, registry.client)
        result = self.run.command(command + ['-c', sql], timeout=15)
        assert result['exitCode'] == 0, result
        observed = json.loads(result['stdout'])
        assert observed == dict(login=registry.principal, tls='TLSv1.3', active=True), observed
        return observed

    def registry_outage(self, flow, config):
        """Stop only this registry and restart the same PostgreSQL against the same PGDATA."""
        registry = self.registry
        before = registry.inspect()
        attachment = before['NetworkSettings']['Networks']
        assert before['State']['Running'] and set(attachment) == {registry.network}
        assert attachment[registry.network]['IPAddress'] == registry.connection['Address']
        volume = registry.data_volume(before)
        identity, state = registry.identity(), registry.snapshot()
        tls = self.active_registry_tls(config)
        anchor_checkpoint, journal = self.checkpoint(self.anchor), self.journal()
        creates = lambda: [event for event in self.kubernetes.audit() if event['verb'] == 'create']
        prior_creates = creates()
        assert not self.runtime_audit() and not self.authority.uses()

        request = json.loads((self.client/'request.json').read_bytes())['Expected']
        marker = request['Marker']
        store, cluster, marker_id = map(q, (marker['Gate']['Store']['UUID'], marker['Gate']['Cluster'], marker['MarkerID']))
        use_query = f"""
SELECT jsonb_agg(jsonb_build_object('state',state,'invocation',invocation_id) ORDER BY ledger_version)
FROM aprime_gate.use_events WHERE (store_uuid,cluster_id,marker_id)=({store},{cluster},{marker_id});
"""
        local_uses = lambda: json.loads(self.stand.script(flow.c.database, use_query))
        assert [row['state'] for row in local_uses()] == ['unused']
        registry.run(['docker', 'stop', '--time', '20', before['Id']])
        try:
            stopped = registry.inspect()
            assert stopped['Id'] == before['Id'] and stopped['State']['Status'] == 'exited'
            assert stopped['State']['ExitCode'] == 0 and registry.data_volume(stopped) == volume
            refused = self.require_refusal(config, GATE_REFUSAL, [], [])
            consumed = local_uses()
            assert [row['state'] for row in consumed] == ['unused', 'use_authorized']
            assert consumed[-1]['invocation'] == request['InvocationID']
            assert creates() == prior_creates and self.checkpoint(self.anchor) == anchor_checkpoint and self.journal() == journal
            self.mark('unavailable registry refuses approved work with zero Kubernetes Create and zero independent Use')
        finally:
            registry.run(['docker', 'start', before['Id']])

        deadline = time.monotonic() + 20
        ready = ['docker', 'exec', '-u', 'postgres', before['Id'], 'pg_isready', '-t', '1', '-d', registry.database]
        while subprocess.run(ready, capture_output=True, timeout=5).returncode != 0:
            assert time.monotonic() < deadline, 'restarted registry is not ready'
            time.sleep(0.1)
        after = registry.inspect()
        assert after['Id'] == before['Id'] and after['State']['Running']
        assert after['State']['StartedAt'] != before['State']['StartedAt'] and registry.data_volume(after) == volume
        networks = after['NetworkSettings']['Networks']
        assert set(networks) == {registry.network}
        assert networks[registry.network]['NetworkID'] == attachment[registry.network]['NetworkID']
        assert networks[registry.network]['IPAddress'] == registry.connection['Address']
        current = registry.identity()
        assert current['postmasterStartedAt'] != identity['postmasterStartedAt']
        assert dict(current, postmasterStartedAt=identity['postmasterStartedAt']) == identity
        assert registry.snapshot() == state and self.active_registry_tls(config) == tls
        assert self.checkpoint(self.anchor) == anchor_checkpoint and self.journal() == journal
        self.mark('registry restart preserves PGDATA, incarnation, LOGIN and TLS route')

        repeat, result = self.send(config)
        assert repeat['exitCode'] == 1 and 'executor: command already used or absent' in repeat['stderr'], repeat
        assert not result['UseCommitted'] and result['Response']['StatusCode'] == 0
        assert local_uses() == consumed and creates() == prior_creates and not self.authority.uses()
        assert self.kubernetes.request('observe', 'GET', kube.TARGET)[0] == 404
        self.mark('restarting the registry does not release the already consumed work')
        return dict(refusal=refused, markerID=marker['MarkerID'], workID=config['Work']['WorkID'], localUses=consumed,
                    containerID=before['Id'], dataVolume=volume, dockerStarts=[before['State']['StartedAt'],after['State']['StartedAt']],
                    postgresBefore=identity, postgresAfter=current, retainedRegistry=state, retainedAnchor=anchor_checkpoint,
                    retainedJournal=journal, tls=tls, replayExitCode=repeat['exitCode'], replayDiagnostic=repeat['stderr'].strip())

    def cases(self, report):
        self.check_recovery_acl()
        blocked, inputs = self.flow('approved-while-registry-unavailable')
        config, blocked_work = self.protect(blocked, inputs, True)
        retained = self.seed(config)
        initial_id = config['Anchor']['Instance']
        outage = self.registry_outage(blocked, config)
        report['registryOutage'] = outage

        first, inputs = self.flow('fresh-approved-work-after-registry-restart')
        cfg, work = self.protect(first, inputs, False)
        assert cfg['Anchor'] == config['Anchor'] and cfg['Work']['WorkID'] != config['Work']['WorkID']
        assert work['RequestID'] != blocked_work['RequestID']
        first_uid = self.create(cfg, kube.MUTATE, 1)
        uses, audit = self.authority.uses(), self.runtime_audit()
        assert len(uses) == 1 and uses[0]['work_id'] == cfg['Work']['WorkID'] and uses[0]['command_digest'] == work['CommandDigest']
        assert uses[0]['marker_id'] != outage['markerID'] and self.heads(self.anchor)[0]['Revision'] == 2
        report['createAfterRegistryRestart'] = dict(workID=cfg['Work']['WorkID'], requestID=work['RequestID'],
                                                   markerID=uses[0]['marker_id'], httpStatus=201,
                                                   observeStatus=200, deploymentUID=first_uid, journalUseCount=1)
        self.mark('fresh approved work creates once after registry restart')

        stale = self.backup_anchor()
        stale_digest = self.checkpoint(self.anchor)
        a, old, next_id, operation = map(q, (self.anchor.aid, self.previous, self.next, self.recovery_id))
        self.anchor.sql(f'SELECT dispatch_anchor_core.halt({a},{retained})')
        self.registry.sql(f'SELECT dispatch_continuity_core.freeze({a},{old},{operation})')
        frozen = self.registry.snapshot()
        assert frozen['head']['incarnation'] == self.previous and frozen['head']['pending'] == self.recovery_id
        self.kubernetes.absent()
        before_restore = self.require_no_create('frozen-before-restore', audit, uses)
        latest = self.backup_anchor()
        checkpoint = self.checkpoint(self.anchor)
        expected_heads = self.heads(self.anchor)
        journal = self.journal()
        assert [{key: value for key, value in row.items() if key not in ('Halted', 'Revision')} for row in expected_heads] == journal
        assert [(row['ScopeID'], row['Halted']) for row in expected_heads] == [
            ('coordination', False), ('retained-scope', True), ('unrelated-live', False)]
        assert stale_digest != checkpoint
        fence = self.fence_original()
        source_digest = common.digest(common.encoded(journal, True))
        fence_digest = common.digest(common.encoded(fence, True))
        self.mark('external freeze blocks new work before backup restore and original route is fenced')

        candidate = self.candidate
        self.restore_archive(stale, 'stale_anchor')
        self.restore_archive(latest, 'recovered_anchor')
        candidate.database = 'recovered_anchor'
        candidate.allow_client(candidate.principal)
        assert candidate.sql('SELECT pg_reload_conf()') == 't'
        candidate.connection = dict(candidate.connection, Name=candidate.database)
        instance = candidate.sql('SELECT dispatch_anchor_core.instance()')
        assert instance != initial_id
        self.registry.sql(f"""
INSERT INTO dispatch_continuity_core.permits(anchor_id,recovery_id,next_incarnation,next_instance,
 checkpoint_digest,journal_digest,fence_digest)
VALUES({a},{operation},{next_id},{q(instance)},{q(checkpoint)},{q(source_digest)},{q(fence_digest)});
""")
        writers = [
            dict(authority_id=row['AuthorityID'], lineage_id=row['LineageID'], scope_id=row['ScopeID'], login=login)
            for row, login in zip((head for head in expected_heads if not head['Halted']),
                                  (candidate.principal, candidate.other_principal), strict=True)
        ]

        def stage(database, identity, roster):
            return candidate.sql(f"""
SELECT dispatch_anchor_core.prepare_restore({a},{operation},{old},{next_id},{q(identity)},
    {q(checkpoint)},{q(json.dumps(roster))}::jsonb);
""", database=database)
        stale_instance = candidate.sql('SELECT dispatch_anchor_core.instance()', database='stale_anchor')
        assert candidate.sql(f'SELECT dispatch_anchor_core.checkpoint({a})', database='stale_anchor') == stale_digest
        recovery['rejected'](lambda: stage('stale_anchor', stale_instance, writers),
                             'restored anchor does not match the independent checkpoint or instance')
        assert candidate.sql('SELECT count(*) FROM dispatch_anchor_core.restores', database='stale_anchor') == '0'
        assert self.registry.snapshot()['head'] == frozen['head']
        self.mark('older backup at the same journal heads cannot erase the independently retained halt')

        assert self.checkpoint(candidate) == checkpoint
        recovery['rejected'](lambda: stage(candidate.database, instance, writers[:1]), 'exact fresh writer roster required')
        recovery['rejected'](lambda: stage(candidate.database, instance, [writers[0], dict(writers[1], login=candidate.principal)]),
                             'duplicate key value violates unique constraint')
        assert candidate.sql('SELECT count(*) FROM dispatch_anchor_core.restores') == '0'
        stage(candidate.database, instance, writers)
        receipt = json.loads(candidate.sql(f"""
SELECT jsonb_build_object('Previous',r.previous_incarnation,'Next',r.incarnation,'Instance',i.instance,
 'RecoveryID',r.recovery_id,'Checkpoint',r.checkpoint_digest)
FROM dispatch_anchor_core.restores r JOIN dispatch_anchor_core.incarnations i USING(anchor_id,incarnation)
JOIN dispatch_anchor_core.incarnation_heads h USING(anchor_id,incarnation)
WHERE (r.anchor_id,r.recovery_id)=({a},{operation});
"""))
        assert (receipt['Previous'], receipt['Next'], receipt['Instance'], receipt['RecoveryID'], receipt['Checkpoint']) == (
            self.previous, self.next, instance, self.recovery_id, checkpoint)
        observed_writers = json.loads(candidate.sql(f"""
SELECT jsonb_agg(to_jsonb(w) - 'anchor_id' - 'incarnation' ORDER BY w.scope_id COLLATE "C")
FROM dispatch_anchor_core.restore_writers w WHERE (w.anchor_id,w.incarnation)=({a},{next_id});
"""))
        assert [{k: v for k, v in row.items() if k != 'login_oid'} for row in observed_writers] == writers
        assert len({row['login_oid'] for row in observed_writers}) == len(writers)
        assert self.heads(candidate) == expected_heads
        self.mark('restore requires one fresh writer per active scope and preserves the halted scope')
        pending = self.require_no_create('exact-backup-before-confirmation', audit, uses, anchor=candidate, incarnation=self.next)
        assert self.heads(candidate) == expected_heads
        self.mark('exact prepared restore still cannot Create before independent confirmation')

        def confirm(digest):
            self.registry.sql(f"""
SELECT dispatch_continuity_core.confirm({a},{q(receipt['RecoveryID'])},{q(receipt['Previous'])},
 {q(receipt['Next'])},{q(receipt['Instance'])},{q(digest)},{q(source_digest)},{q(fence_digest)});
""")
        recovery['rejected'](lambda: confirm(stale_digest), 'exact pending continuity permit required')
        assert self.registry.snapshot()['head'] == frozen['head']
        assert self.journal() == journal and self.heads(candidate) == expected_heads
        confirm(receipt['Checkpoint'])
        confirmed = self.registry.snapshot()
        assert confirmed['head']['incarnation'] == self.next and confirmed['head']['pending'] is None
        assert confirmed['freezes'] == confirmed['permits'] == confirmed['confirmations'] == 1
        old_refusal = self.require_no_create('retired-incarnation-after-confirmation', audit, uses)
        self.mark('exact confirmation moves the registry and keeps the previous incarnation refused')

        fresh, inputs = self.flow('new-authorized-work-after-confirmation')
        cfg, new_work = self.protect(fresh, inputs, False, anchor=candidate, incarnation=self.next)
        new_uid = self.create(cfg, kube.MUTATE, 2)
        current_uses = self.authority.uses()
        assert len(current_uses) == 2 and current_uses[0] == uses[0] and new_uid != first_uid
        assert current_uses[1]['command_digest'] == new_work['CommandDigest']
        restored_heads = self.heads(candidate)
        assert restored_heads[0]['Revision'] == 3 and restored_heads[1:] == expected_heads[1:]
        assert [{k:v for k,v in row.items() if k not in ('Halted','Revision')} for row in restored_heads] == self.journal()
        report.update(frozen=frozen, confirmed=confirmed, originalInstance=initial_id, candidate=receipt,
                      candidateWriters=observed_writers,
                      staleBackupDigest=common.digest(stale), backupDigest=common.digest(latest),
                      staleCheckpoint=stale_digest, retainedCheckpoint=checkpoint, journalDigest=source_digest,
                      fence=fence, fenceDigest=fence_digest, beforeRestore=before_restore, beforeConfirmation=pending,
                      retiredRefusal=old_refusal, priorHeads=expected_heads, currentHeads=restored_heads,
                      deploymentUIDs=[first_uid,new_uid], uses=current_uses, createAudit=self.runtime_audit())
        self.mark('newly approved work after confirmation creates once on the recovered anchor')

    def close(self):
        try:
            candidate = self.candidate.close()
        finally:
            try:
                registry = self.registry.close()
            finally:
                original = super().close()
        return candidate is True and registry is True and original is True


if __name__ == '__main__':
    raise SystemExit(restore['run'](Suite, __doc__, 'dispatch-anchor-restore-',
        extra_subnets=('anchor-subnet', 'continuity-subnet', 'candidate-subnet')))
