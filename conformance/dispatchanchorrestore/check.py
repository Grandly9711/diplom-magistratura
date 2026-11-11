#!/usr/bin/env python3
"""Qualify a logically restored dispatch anchor behind an independent frozen gate."""

import json
from pathlib import Path
import runpy
import subprocess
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

    def snapshot(self):
        return json.loads(self.sql("""
SELECT jsonb_build_object('head',(SELECT to_jsonb(h) FROM dispatch_continuity_core.heads h),
 'freezes',(SELECT count(*) FROM dispatch_continuity_core.freezes),
 'permits',(SELECT count(*) FROM dispatch_continuity_core.permits),
 'confirmations',(SELECT count(*) FROM dispatch_continuity_core.confirmations));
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

    def __init__(self, out, temporary, args):
        super().__init__(out, temporary, args)
        self.authority.migrations += ('sql/dispatchfence/004_recoverable_proxy.sql',)
        self.anchor.migrations += ('sql/dispatchanchor/002_recoverable_incarnation.sql',)
        self.registry = Registry(self, args.continuity_subnet)
        self.candidate = Candidate(self, args.candidate_subnet)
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

    def cases(self, report):
        self.check_recovery_acl()
        first, inputs = self.flow('initial-recoverable-create')
        config, work = self.protect(first, inputs, True)
        retained = self.seed(config)
        initial_id = config['Anchor']['Instance']
        first_uid = self.create(config, kube.MUTATE, 1)
        uses, audit = self.authority.uses(), self.runtime_audit()
        assert len(uses) == 1 and uses[0]['command_digest'] == work['CommandDigest']
        assert self.heads(self.anchor)[0]['Revision'] == 2
        self.mark('original registered incarnation performs one Create')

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
