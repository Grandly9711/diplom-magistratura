#!/usr/bin/env python3
"""Qualify zero Create after a real Dispatch Authority restore on an owned stand."""

import copy
import json
from pathlib import Path
import runpy
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
recovery = runpy.run_path(str(ROOT / 'conformance/dispatchrecovery/check.py'))
restore, common, kube, q = (recovery[name] for name in ('restore', 'common', 'kube', 'q'))
MISMATCH = 'dispatch journal rollback or divergence detected'
UNCONFIRMED = 'dispatch journal continuity refused or unconfirmed'


def scope(pin):
    return ','.join(q(pin[field]) for field in ('AuthorityID', 'LineageID', 'ScopeID'))


class Anchor(restore['Authority']):
    """Own a fourth PostgreSQL authority, separate even from the policy head."""

    service = 'dispatch-anchor'
    database = 'dispatch_anchor'
    client_mount = '/anchor'
    principal = 'aprime_dispatch_anchor_fixture'
    role = 'aprime_dispatch_anchor_writer'
    migrations = ('sql/dispatchanchor/001_dispatch_anchor.sql',)

    def seed(self, pin, baseline):
        key = f'{q(self.aid)},{scope(pin)}'
        self.sql(f'''BEGIN;
INSERT INTO dispatch_anchor_core.scopes(anchor_id,authority_id,lineage_id,scope_id) VALUES ({key});
INSERT INTO dispatch_anchor_core.history(anchor_id,authority_id,lineage_id,scope_id,revision,digest)
VALUES ({key},1,{q(baseline)});
INSERT INTO dispatch_anchor_core.principals
SELECT {key},rolname,oid FROM pg_roles WHERE rolname={q(self.principal)};
COMMIT;''')

    def snapshot(self):
        return json.loads(self.sql("""
SELECT jsonb_build_object('revision',revision,'haltedAt',halted_at,'reason',halt_reason,
    'history',(SELECT jsonb_agg(digest ORDER BY revision) FROM dispatch_anchor_core.history))
FROM dispatch_anchor_core.scopes;
"""))


class Suite(recovery['Suite']):
    """Run the real v2 proxy before and after a restore under the same route and pins."""

    def __init__(self, out, temporary, args):
        super().__init__(out, temporary, args)
        self.authority.migrations += ('sql/dispatchfence/003_journal_continuity.sql',)
        self.anchor = Anchor(self, args.anchor_subnet)

    def setup(self):
        super().setup()
        self.anchor.setup()

    def protect(self, flow, inputs, first):
        config, work = super().protect(flow, inputs, first)
        config.update(Version='aprime-dispatch-proxy/v2', Anchor=dict(ID=self.anchor.aid, Database=self.anchor.connection))
        return config, work

    def send(self, config):
        return super().send(config, extra_mounts=((self.anchor.client, '/anchor'),))

    def journal_head(self, config):
        return self.authority.sql(f'SELECT dispatch_fence_core.journal_head({scope(config["Work"])})')

    def backup_journal(self):
        return subprocess.check_output(['docker', 'exec', '-u', 'postgres', self.authority.name,
                                        'pg_dump', '-U', 'postgres', '-Fc', self.authority.database], timeout=25)

    def restore_journal(self, backup):
        authority = self.authority
        authority.sql('CREATE DATABASE stale_journal', database='postgres')
        command = ['docker', 'exec', '-i', '-u', 'postgres', authority.name, 'pg_restore',
                   '-U', 'postgres', '--exit-on-error', '-d', 'stale_journal']
        restored = subprocess.run(command, input=backup, capture_output=True, timeout=25)
        assert restored.returncode == 0, restored.stderr.decode()[-1600:]
        self.swap_journal('stale_journal', 'retained_journal')

    def swap_journal(self, source, retained):
        active = self.authority.database
        self.authority.sql(f'ALTER DATABASE {active} RENAME TO {retained}; '
                           f'ALTER DATABASE {source} RENAME TO {active};', database='postgres')

    def check_authority_acl(self):
        arguments = 'uuid,uuid,text,bigint,uuid,uuid,text,text,text,text,uuid,text'
        login = self.authority.principal
        values = self.authority.sql(f"""
SELECT has_function_privilege({q(login)},'dispatch_fence_api.burn({arguments})','EXECUTE'),
       has_function_privilege({q(login)},'dispatch_fence_api.burn_anchored({arguments},uuid)','EXECUTE');
""")
        assert values == 'f|t', values
        login = self.anchor.principal
        values = self.anchor.sql(f"""
SELECT has_table_privilege({q(login)},'dispatch_anchor_core.scopes','UPDATE'),
       has_function_privilege({q(login)},'dispatch_anchor_core.halt(uuid,uuid,uuid,text)','EXECUTE'),
       has_function_privilege({q(login)},'dispatch_anchor_api.advance(uuid,uuid,uuid,text,text,text)','EXECUTE');
""")
        assert values == 'f|f|t', values

    def require_refusal(self, config, diagnostic, audit, uses):
        run, result = self.send(config)
        assert run['exitCode'] == 1 and diagnostic in run['stderr'], run
        assert result['UseCommitted'] and result['Response']['StatusCode'] == 0, result
        assert self.runtime_audit() == audit and self.authority.uses() == uses
        assert self.kubernetes.request('observe', 'GET', kube.TARGET)[0] == 404
        return dict(exitCode=run['exitCode'], diagnostic=run['stderr'].strip(), localUseCommitted=True,
                    createCount=len(audit), journalUseCount=len(uses), observeStatus=404)

    def refuse_unavailable_anchor(self, config, initial):
        """Hold only this stand's anchor offline and require zero committed send."""
        name = self.anchor.name
        inspect = lambda: json.loads(self.anchor.run(['docker', 'inspect', '--type', 'container', name]))[0]
        before = inspect()
        label, owner = self.run.label.split('=', 1)
        assert before['Config']['Labels'].get(label) == owner and before['State']['Running']
        started = time.monotonic()
        self.anchor.run(['docker', 'pause', before['Id']])
        try:
            assert inspect()['State']['Paused'] is True
            refused = self.require_refusal(config, UNCONFIRMED, [], [])
        finally:
            self.anchor.run(['docker', 'unpause', before['Id']])
        after = inspect()
        assert after['Id'] == before['Id'] and after['State']['StartedAt'] == before['State']['StartedAt']
        assert after['State']['Running'] and not after['State']['Paused']
        assert self.anchor.snapshot() == initial
        return dict(refused, workID=config['Work']['WorkID'], paused=True, unpaused=True,
                    anchorRevision=initial['revision'], journalHead=self.journal_head(config),
                    seconds=round(time.monotonic()-started, 3))

    def cases(self, report):
        self.check_authority_acl()
        unavailable, inputs = self.flow('anchor-unavailable')
        config, work = self.protect(unavailable, inputs, True)
        pin = config['Work']
        baseline = self.authority.sql(f'SELECT dispatch_fence_core.bind_anchor({scope(pin)},{q(self.anchor.aid)})')
        assert baseline == self.journal_head(config)
        self.anchor.seed(pin, baseline)
        close = f'SELECT dispatch_fence_core.close_scope({scope(pin)},1,gen_random_uuid())'
        recovery['rejected'](lambda: self.authority.sql(close), 'independent anchor controls this scope lifecycle')
        assert self.authority.sql('SELECT epoch,opened FROM dispatch_fence_core.scopes') == '1|t'
        initial = self.anchor.snapshot()
        assert initial == dict(revision=1, haltedAt=None, reason=None, history=[baseline])
        without_anchor = dict(config)
        del without_anchor['Anchor']
        run, result = self.send(without_anchor)
        assert run['exitCode'] == 1 and 'конфигурация Executor отклонена' in run['stderr'] and not result['UseCommitted'], run
        assert not self.authority.uses() and not self.runtime_audit() and self.anchor.snapshot() == initial
        self.mark('anchored profile requires its separate capability and journal denies the legacy burn role')

        outage = self.refuse_unavailable_anchor(config, initial)
        assert outage['journalHead'] == baseline
        self.mark('an unavailable anchor rolls back the provisional Use and prevents the approved Create')
        first, inputs = self.flow('first-anchored-create')
        config, fresh_work = self.protect(first, inputs, False)
        assert config['Work']['WorkID'] != outage['workID'] and fresh_work['RequestID'] != work['RequestID']
        work = fresh_work
        first_uid = self.create(config, kube.MUTATE, 1)
        first_use = self.authority.uses()
        head_one = self.journal_head(config)
        assert len(first_use) == 1 and first_use[0]['command_digest'] == work['CommandDigest']
        assert self.anchor.snapshot() == dict(revision=2, haltedAt=None, reason=None, history=[baseline, head_one])
        self.kubernetes.absent()
        second, inputs = self.flow('second-anchored-create')
        config, work = self.protect(second, inputs, False)
        old_journal = self.backup_journal()
        old_store = self.backup(second.c.database)
        retained_request = (self.client/'request.json').read_bytes()
        retained_capsule = (self.client/'capsule.json').read_bytes()
        second_uid = self.create(config, kube.MUTATE, 2)
        assert second_uid != first_uid
        committed = self.authority.uses()
        head_two = self.journal_head(config)
        anchored = self.anchor.snapshot()
        assert len(committed) == 2 and committed[0] == first_use[0] and committed[1]['command_digest'] == work['CommandDigest']
        assert anchored == dict(revision=3, haltedAt=None, reason=None, history=[baseline, head_one, head_two])
        audit = self.runtime_audit()
        self.mark('two qualified Creates advance the independent anchor and journal together')

        self.restore_journal(old_journal)
        assert self.authority.uses() == first_use and self.journal_head(config) == head_one
        assert self.authority.sql('SELECT epoch,opened FROM dispatch_fence_core.scopes') == '1|t'
        assert self.anchor.snapshot() == anchored
        self.kubernetes.absent()
        fresh, inputs = self.flow('fresh-work-against-restored-journal')
        fresh_config, fresh_work = self.protect(fresh, inputs, False)
        assert fresh_work['RequestID'] != work['RequestID'] and fresh_config['Fence'] == config['Fence']
        mismatch = self.require_refusal(fresh_config, MISMATCH, audit, first_use)
        stopped = self.anchor.snapshot()
        assert stopped['haltedAt'] and stopped['reason'] == 'journal_mismatch'
        assert stopped['history'] == anchored['history'] and stopped['revision'] == anchored['revision']
        assert self.journal_head(config) == head_one
        self.mark('restored journal latches independent stop and rolls back the provisional Use with zero POST')

        self.restore(old_store, 'restored_origin')
        (self.client/'request.json').write_bytes(retained_request)
        (self.client/'capsule.json').write_bytes(retained_capsule)
        replay = copy.deepcopy(config)
        replay['Executor']['Database']['Name'] = 'restored_origin'
        refused_replay = self.require_refusal(replay, UNCONFIRMED, audit, first_use)
        assert self.anchor.snapshot() == stopped
        self.mark('confirmed local consume after restoring both journals still emits no Create')

        self.swap_journal('retained_journal', 'rejected_journal')
        assert self.authority.uses() == committed and self.journal_head(config) == head_two
        after, inputs = self.flow('fresh-work-after-replacing-stale-journal')
        latest, _ = self.protect(after, inputs, False)
        blocked = self.require_refusal(latest, UNCONFIRMED, audit, committed)
        assert self.anchor.snapshot() == stopped
        self.mark('restoring the latest journal cannot clear the independently latched stop')
        report.update(anchorUnavailable=outage, journalBackupDigest=common.digest(old_journal), localBackupDigest=common.digest(old_store),
                      anchorBeforeRollback=anchored, anchorAfterRollback=stopped, uses=committed, createAudit=audit,
                      staleJournalUseCount=len(first_use), freshWorkAfterRollback=mismatch,
                      replayAfterBothRestores=refused_replay, freshWorkAfterLatestRestore=blocked,
                      observedUIDs=[first_uid, second_uid], authorityConnectionUnchanged=True)

    def close(self):
        try:
            clean = self.anchor.close()
        finally:
            rest = super().close()
        return clean is True and rest is True


if __name__ == '__main__':
    raise SystemExit(restore['run'](Suite, __doc__, 'dispatch-anchor-', extra_subnets=('anchor-subnet',)))
