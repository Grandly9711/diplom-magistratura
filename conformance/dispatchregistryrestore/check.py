#!/usr/bin/env python3
"""Restore the registry in a separate Docker primary and qualify its fail-closed activation."""

import json
from pathlib import Path
import runpy
import uuid

ROOT = Path(__file__).resolve().parents[2]
v3 = runpy.run_path(str(ROOT/'conformance/dispatchanchorrestore/check.py'))
backup = runpy.run_path(str(ROOT/'scripts/docker-delivery/dispatch-continuity-backup.py'))
restore, anchored, recovery, q, kube = (v3[k] for k in ('restore','anchored','recovery','q','kube'))


class Candidate(v3['Registry']):
    """Own a separate PostgreSQL, TLS chain and fresh restored reader for the test."""

    service = 'dispatch-continuity-restored'
    fresh = 'aprime_dispatch_continuity_recovered'
    migrations = v3['Registry'].migrations + ('sql/dispatchcontinuity/002_registry_recovery.sql',)

    def setup(self):
        super().setup()
        self.sql(f'CREATE ROLE {self.fresh} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; '
                 f'GRANT {self.role} TO {self.fresh};')
        self.fresh_client = self.suite.temporary/'restored-reader'
        self.fresh_client.mkdir(mode=0o700)
        self.issue_certificate('fresh-registry-reader',self.fresh,'clientAuth')
        self.copy_client('fresh-registry-reader',self.fresh_client)

    def databases(self):
        """Expose only the two owned restore candidates to exact test LOGINs."""
        databases = ('older_registry','recovered_registry','sealed_registry')
        for database in databases:
            self.sql('CREATE DATABASE ' + database, database='postgres')
        hba = self.sql('SHOW hba_file')
        rules = (f'local all postgres trust\nhostssl {",".join(databases)} {self.principal},{self.fresh} 0.0.0.0/0 cert\n'
                 'host all all 0.0.0.0/0 reject\n')
        self.run(['docker','exec','-i','-u','postgres',self.name,'dd','of='+hba,'status=none'],rules)
        assert self.sql('SELECT count(*) FROM pg_hba_file_rules WHERE error IS NOT NULL') == '0'
        assert self.sql('SELECT pg_reload_conf()') == 't'
        return tuple((self.name,database) for database in databases)


class Suite(v3['Suite']):
    """Exercise the deployed v3 binary against real, restored registry databases."""

    candidate_type = Candidate

    def __init__(self, out, temporary, args):
        super().__init__(out, temporary, args)
        self.registry.migrations += ('sql/dispatchcontinuity/002_registry_recovery.sql',)
        self.authority.migrations += ('sql/dispatchfence/005_registry_backups.sql',)

    def send(self, config):
        route = config['Anchor']['Continuity']
        if route == self.registry.connection:
            reader = self.registry.client
        else:
            assert route['Address'] == self.candidate.connection['Address']
            reader = self.candidate.fresh_client if route['User'] == self.candidate.fresh else self.candidate.client
        return restore['Suite'].send(self,config,extra_mounts=((self.anchor.client,'/anchor'),(reader,'/continuity')))

    def refuse(self, label, route, audit, uses):
        flow, inputs = self.flow(label)
        cfg, _ = self.protect(flow, inputs, False)
        cfg['Anchor']['Continuity'] = route
        return self.require_refusal(cfg, v3['GATE_REFUSAL'], audit, uses)

    def fence_registry(self):
        """Remove only the original fixture's Docker route and retain its identity."""
        original = self.registry.inspect()
        assert original['State']['Running'] and set(original['NetworkSettings']['Networks']) == {self.registry.network}
        self.registry.run(['docker','network','disconnect',self.registry.network,original['Id']])
        assert not self.registry.inspect()['NetworkSettings']['Networks']
        return original['Id']

    def cases(self, report):
        self.check_recovery_acl()
        initial, inputs = self.flow('before-registry-restore')
        config, work = self.protect(initial, inputs, True)
        self.seed(config)
        uid = self.create(config,kube.MUTATE,1)
        audit, uses = self.runtime_audit(), self.authority.uses()
        assert len(uses) == 1 and uses[0]['command_digest'] == work['CommandDigest']
        self.mark('initial proxy v3 Create through the enrolled registry')
        self.kubernetes.absent()

        registry = self.registry.name, self.registry.database
        anchor = self.anchor.name, self.anchor.database
        fence = self.authority.name, self.authority.database
        older, latest = self.temporary/'older-backup', self.temporary/'latest-backup'
        old_receipt = backup['backup'](registry,anchor,fence,self.anchor.aid,older)
        scope = anchored['scope'](dict(config['Work'],ScopeID='retained-scope'))
        self.registry.sql(f"""
INSERT INTO dispatch_continuity_core.principals
SELECT {q(self.anchor.aid)},{scope},rolname,oid FROM pg_roles WHERE rolname={q(self.registry.principal)};
""")
        new_receipt = backup['backup'](registry,anchor,fence,self.anchor.aid,latest)
        assert old_receipt['sequence'] < new_receipt['sequence']
        assert old_receipt['journal_digest'] == new_receipt['journal_digest']
        assert old_receipt['anchor_checkpoint'] == new_receipt['anchor_checkpoint']
        assert old_receipt['checkpoint_digest'] != new_receipt['checkpoint_digest']
        self.mark('Docker backups share a surviving journal but capture different exact registry states')

        stale_db, fresh_db, sealed_db = self.candidate.databases()
        registry_id = new_receipt['registry_id']
        stale = backup['restore_archive'](stale_db,fence,registry_id,older)
        restored = backup['restore_archive'](fresh_db,fence,registry_id,latest)
        assert stale['Checkpoint'] == old_receipt['checkpoint_digest']
        assert restored['Checkpoint'] == new_receipt['checkpoint_digest']
        assert restored['BoundInstance'] == new_receipt['instance'] != restored['Instance']
        source_oid = self.registry.identity()['loginOID']
        assert self.candidate.identity()['loginOID'] == source_oid, 'preserve actual old LOGIN/OID for the negative control'
        previous_route = dict(self.candidate.connection,Name=fresh_db[1])
        refused = self.refuse('exact-registry-copy-before-confirmation',previous_route,audit,uses)
        self.mark('exact restored registry refuses a qualified Create even with the copied scoped LOGIN/OID')

        recovery_id = str(uuid.uuid4())
        pin = config['Work']
        readers = [dict(anchor_id=self.anchor.aid,authority_id=pin['AuthorityID'],lineage_id=pin['LineageID'],
                        scope_id=pin['ScopeID'],login=self.candidate.fresh)]
        def confirm(db, package, roster=readers):
            return backup['confirm_restore'](db,anchor,fence,registry_id,package,recovery_id,roster)

        recovery['rejected'](lambda:confirm(stale_db,older),'archive does not match the independently retained registry receipt')
        recovery['rejected'](lambda:confirm(stale_db,latest),'restored registry does not match the independent checkpoint or instance')
        recovery['rejected'](lambda:confirm(fresh_db,latest),'old registry still has a Docker route')
        self.mark('stale backup, wrong restored state and an unfenced prior route cannot confirm')

        late = anchored['scope'](dict(pin,ScopeID='unrelated-live'))
        self.registry.sql(f"""
INSERT INTO dispatch_continuity_core.principals
SELECT {q(self.anchor.aid)},{late},rolname,oid FROM pg_roles WHERE rolname={q(self.registry.principal)};
""")
        fenced = self.fence_registry()
        recovery['rejected'](lambda:confirm(fresh_db,latest),'fenced registry changed since the latest retained backup')
        assert self.authority.sql('SELECT count(*) FROM dispatch_fence_core.registry_backup_fences') == '0'
        self.mark('an unarchived change on the fenced source invalidates the previously latest receipt')

        sealed_package = self.temporary/'sealed-backup'
        sealed_receipt = backup['backup'](registry,anchor,fence,self.anchor.aid,sealed_package)
        assert sealed_receipt['journal_digest'] == new_receipt['journal_digest']
        assert sealed_receipt['checkpoint_digest'] != new_receipt['checkpoint_digest']
        sealed_state = backup['restore_archive'](sealed_db,fence,registry_id,sealed_package)
        assert sealed_state['Checkpoint'] == sealed_receipt['checkpoint_digest']
        final_previous = dict(previous_route,Name=sealed_db[1])
        next_route = dict(final_previous,User=self.candidate.fresh)
        sealed_refusal = self.refuse('sealed-registry-copy-before-confirmation',final_previous,audit,uses)
        seal = backup['seal_source'](fence,sealed_receipt)
        assert seal['source']['Running'] and seal['source']['NetworkEndpoints'] == 0
        self.registry.run(['docker','stop','--time','20',fenced])
        assert self.registry.inspect()['State']['Status'] == 'exited'
        self.mark('the final fenced checkpoint is retained independently before the original database stops')

        recovery['rejected'](lambda:confirm(sealed_db,sealed_package,[dict(readers[0],login=self.candidate.principal)]),
                             'fresh scoped registry LOGIN roster required')
        assert self.candidate.sql('SELECT count(*) FROM dispatch_continuity_core.registry_activations',database=sealed_db[1]) == '0'
        confirmed = confirm(sealed_db,sealed_package)
        assert confirmed['sourceFence']['ContainerID'] == fenced and confirmed['sourceFence']['NetworkEndpoints'] == 0
        assert not confirmed['sourceFence']['Running'] and confirmed['fenceReceipt'] == seal['receipt']
        assert confirmed['confirmed']['Instance'] == confirmed['confirmed']['BoundInstance'] == sealed_state['Instance']
        assert confirmed['confirmed']['Heads'] == sealed_state['Heads']
        assert self.candidate.sql('SELECT count(*) FROM dispatch_continuity_core.registry_activations',database=sealed_db[1]) == '1'
        retired = self.refuse('archived-registry-reader-after-confirmation',final_previous,audit,uses)
        self.mark('exact independent confirmation activates only the fresh scoped registry LOGIN')

        fresh, inputs = self.flow('new-approved-work-after-registry-recovery')
        cfg, new_work = self.protect(fresh,inputs,False)
        cfg['Anchor']['Continuity'] = next_route
        new_uid = self.create(cfg,kube.MUTATE,2)
        current = self.authority.uses()
        assert new_uid != uid and len(current) == 2 and current[0] == uses[0]
        assert current[-1]['work_id'] == cfg['Work']['WorkID'] and current[-1]['command_digest'] == new_work['CommandDigest']
        assert self.heads(self.anchor)[0]['Revision'] == 3
        report.update(olderReceipt=old_receipt,intermediateReceipt=new_receipt,latestReceipt=sealed_receipt,
                      restoredState=sealed_state,beforeConfirmation=refused,sealedBeforeConfirmation=sealed_refusal,
                      finalSourceSeal=seal,retiredReader=retired,confirmation=confirmed,
                      deploymentUIDs=[uid,new_uid],uses=current,createAudit=self.runtime_audit())
        self.mark('fresh approved work creates once through the independently confirmed restored registry')


if __name__ == '__main__':
    raise SystemExit(restore['run'](Suite,__doc__,'dispatch-registry-restore-',
        extra_subnets=('anchor-subnet','continuity-subnet','candidate-subnet')))
