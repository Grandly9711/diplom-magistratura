#!/usr/bin/env python3
"""Qualify a fenced OperationStore promotion on an owned Docker/kind stand."""

import json
from pathlib import Path
import runpy
import time

ROOT = Path(__file__).resolve().parents[2]
recovery = runpy.run_path(str(ROOT / 'conformance/dispatchrecovery/check.py'))
common, q = recovery['common'], recovery['q']
REPLICATION_LOGIN = 'aprime_failover_replica'
TLS = '/tmp/release-tls'


def wait_until(check, diagnostic, seconds=25):
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() >= deadline:
            raise RuntimeError(diagnostic)
        time.sleep(.15)


class Suite(recovery['Suite']):
    """Stream to a real standby, withhold later WAL, and fence before promotion."""

    recovered_database = recovery['OLD_DB']

    def __init__(self, out, temporary, args):
        super().__init__(out, temporary, args)
        self.primary_name = self.stand.name
        self.replica_name = self.primary_name + '-standby'

    def owned_container(self, name):
        value = json.loads(self.run.require(['docker', 'inspect', '--type', 'container', name], timeout=10))[0]
        key, label = self.run.label.split('=', 1)
        assert value['Config']['Labels'].get(key) == label and value['Image'] == self.postgres_image, name
        return value

    def replica_exec(self, *args, user='postgres', timeout=60):
        return self.run.require(['docker', 'exec', '-u', user, self.replica_name, *args], timeout=timeout).strip()

    def replica_sql(self, statement, database='postgres'):
        command = self.stand.psql(database)
        command[command.index(self.stand.name)] = self.replica_name
        return self.stand.run(command, statement).strip()

    def write_hba(self, container, data):
        self.stand.run(['docker', 'exec', '-i', '-u', 'postgres', container, 'dd',
                        'of=' + self.hba_path, 'status=none'], data)

    def prepare_tls(self):
        self.cert('standby-database', 'db.fixture.test', 'serverAuth')
        self.cert('standby-replication', REPLICATION_LOGIN, 'clientAuth')
        self.openssl(['pkey', '-in', '/sign/standby-database.key', '-pubout', '-outform', 'DER',
                      '-out', '/sign/standby-database.der'])
        self.replica_pin = common.digest((self.private / 'standby-database.der').read_bytes())
        self.replica_exec('mkdir', '-p', TLS, user='root')
        for source, target in [('ca.pem', 'ca.pem'), ('standby-database.pem', 'database.pem'),
                               ('standby-database.key', 'database.key'), ('standby-replication.pem', 'replication.pem'),
                               ('standby-replication.key', 'replication.key')]:
            self.run.require(['docker', 'cp', str(self.private / source), f'{self.replica_name}:{TLS}/{target}'])
        self.replica_exec('chown', '-R', 'postgres:postgres', TLS, user='root')
        self.replica_exec('chmod', '600', TLS + '/database.key', TLS + '/replication.key', user='root')

    def start_standby(self):
        """Use one temporary Docker PGDATA for backup verification and standby startup."""
        self.data_directory = self.stand.script('postgres', 'SHOW data_directory').strip()
        self.hba_path = self.stand.script('postgres', 'SHOW hba_file').strip()
        assert self.hba_path == self.data_directory + '/pg_hba.conf'
        primary = self.owned_container(self.primary_name)
        self.primary_id = primary['Id']
        assert set(primary['NetworkSettings']['Networks']) == {self.network}
        self.run.require(['docker', 'run', '--detach', '--pull=never', '--name', self.replica_name,
                          '--label', self.run.label, '--network', self.network, '--restart', 'no',
                          *recovery['restore']['pg_storage'](None, '1g', None),
                          '-e', 'PGDATA=' + self.data_directory, '--entrypoint', '/bin/sh', self.postgres_image,
                          '-ceu', 'install -d -m 700 -o postgres -g postgres "$PGDATA"; '
                          'until test -e /tmp/start-standby; do sleep 0.1; done; '
                          'exec gosu postgres postgres -D "$PGDATA"'])
        networks = self.owned_container(self.replica_name)['NetworkSettings']['Networks']
        assert set(networks) == {self.network} and networks[self.network]['NetworkID'] == primary['NetworkSettings']['Networks'][self.network]['NetworkID']
        self.replica_address = networks[self.network]['IPAddress']
        assert self.replica_address and self.replica_address != self.address
        self.prepare_tls()
        self.primary_hba = self.stand.run(['docker', 'exec', '-u', 'postgres', self.primary_id, 'cat', self.hba_path])
        rule = f'hostssl replication {REPLICATION_LOGIN} {self.replica_address}/32 cert\n'
        self.stand.script('postgres', f'CREATE ROLE {REPLICATION_LOGIN} LOGIN REPLICATION;')
        self.write_hba(self.primary_id, rule + self.primary_hba)
        assert self.stand.script('postgres', 'SELECT pg_reload_conf()').strip() == 't'
        # Only the newly owned standby address and its client certificate may stream.
        dsn = (f'host=db.fixture.test hostaddr={self.address} port=5432 user={REPLICATION_LOGIN} '
               f'sslmode=verify-full sslrootcert={TLS}/ca.pem sslcert={TLS}/replication.pem '
               f'sslkey={TLS}/replication.key gssencmode=disable connect_timeout=5')
        self.replica_exec('pg_basebackup', '--pgdata', self.data_directory, '--wal-method=stream',
                          '--write-recovery-conf', '--no-slot', '--checkpoint=fast', '--dbname', dsn)
        self.replica_exec('pg_verifybackup', '--exit-on-error', self.data_directory)
        digest = self.replica_exec('sha256sum', self.data_directory + '/backup_manifest').split()[0]
        self.replica_exec('touch', '/tmp/start-standby', user='root')
        wait_until(lambda: self.run.command(['docker', 'exec', self.replica_name,
                                             'pg_isready', '-U', 'postgres'], timeout=5)['exitCode'] == 0,
                   'physical standby startup')
        wait_until(lambda: self.replica_sql("SELECT EXISTS (SELECT FROM pg_stat_wal_receiver WHERE status='streaming')") == 't',
                   'physical standby WAL receiver never streamed')
        return 'sha256:' + digest

    def take_recovery_point(self):
        """Freeze a proven replication point before the protected Work is created."""
        manifest = self.start_standby()
        system_id = self.stand.script('postgres', 'SELECT system_identifier FROM pg_control_system()').strip()
        assert self.replica_sql('SELECT system_identifier FROM pg_control_system()') == system_id
        timeline = int(self.stand.script('postgres', 'SELECT timeline_id FROM pg_control_checkpoint()').strip())
        flush = self.stand.script('postgres', 'SELECT pg_current_wal_flush_lsn()').strip()
        wait_until(lambda: self.replica_sql(f'SELECT pg_last_wal_replay_lsn()>={q(flush)}::pg_lsn') == 't',
                   'standby never reached the before-Work WAL position')
        assert self.replica_sql('SELECT pg_is_in_recovery()') == 't'
        recovery['rejected'](lambda: self.replica_sql('BEGIN; SET TRANSACTION READ WRITE;'),
                             'cannot set transaction read-write mode during recovery')
        self.mark('verified physical base backup and streaming read-only standby')

        self.write_hba(self.primary_id, self.primary_hba)
        self.stand.script('postgres', f'ALTER ROLE {REPLICATION_LOGIN} NOLOGIN;')
        assert self.stand.script('postgres', 'SELECT pg_reload_conf()').strip() == 't'
        killed = self.stand.script('postgres', f'SELECT pg_terminate_backend(pid,5000) FROM pg_stat_activity '
                                  f'WHERE usename={q(REPLICATION_LOGIN)}').splitlines()
        assert killed == ['t'], killed
        wait_until(lambda: self.replica_sql("SELECT NOT EXISTS (SELECT FROM pg_stat_wal_receiver WHERE status='streaming')") == 't',
                   'old WAL sender remained connected')
        assert self.stand.script('postgres', 'SELECT count(*) FROM pg_stat_replication').strip() == '0'
        replay = self.replica_sql('SELECT pg_last_wal_replay_lsn()')
        return dict(backupManifestDigest=manifest, systemIdentifier=system_id, oldTimeline=timeline,
                    replayLSNBeforeWork=replay, streamedBeforeWork=True)

    def require_fenced_primary(self):
        """Accept only the stopped, network-detached original owned container."""
        primary = self.owned_container(self.primary_id)
        if primary['State']['Running'] or primary['State']['Restarting'] or primary['NetworkSettings']['Networks']:
            raise RuntimeError('prior OperationStore primary is still attached or running')
        assert primary['HostConfig']['RestartPolicy']['Name'] in ('no', '')
        return primary

    def retire_database(self, flow, config):
        recovery['rejected'](self.promote_standby, 'prior OperationStore primary is still attached or running')
        assert self.replica_sql('SELECT pg_is_in_recovery()') == 't'
        marker = self.authority.uses()[0]['marker_id']
        query = f'SELECT count(*) FROM aprime_gate.markers WHERE marker_id={q(marker)};'
        assert flow.c.admin.value(query) == '1'
        assert self.replica_sql(query, self.recovered_database) == '0'
        flush = self.stand.script('postgres', 'SELECT pg_current_wal_flush_lsn()').strip()
        assert self.replica_sql(f'SELECT pg_last_wal_replay_lsn() < {q(flush)}::pg_lsn') == 't'

        receipt = super().retire_database(flow, config)
        self.run.require(['docker', 'network', 'disconnect', self.network, self.primary_id], timeout=20)
        recovery['rejected'](self.promote_standby, 'prior OperationStore primary is still attached or running')
        assert self.replica_sql('SELECT pg_is_in_recovery()') == 't'
        self.run.require(['docker', 'stop', '--time', '15', self.primary_id], timeout=25)
        primary = self.require_fenced_primary()
        assert primary['State']['Status'] == 'exited'
        self.mark('primary route detached and container stopped with stale WAL on standby')
        return dict(receipt, physicalFence=dict(containerID=self.primary_id, address=self.address,
                    status=primary['State']['Status'], endpointCount=len(primary['NetworkSettings']['Networks']),
                    restartPolicy=primary['HostConfig']['RestartPolicy']['Name'],
                    promotionRefusedWhileRunning=True, promotionRefusedAfterNetworkDetach=True,
                    oldPrimaryFlushLSN=flush, oldMarkerCount=1, standbyMarkerCount=0))

    def promote_standby(self):
        """Promote only while the original route is fenced and the external scope closed."""
        self.require_fenced_primary()
        assert self.authority.sql('SELECT epoch,opened FROM dispatch_fence_core.scopes') == '2|f'
        assert self.replica_sql('SELECT pg_is_in_recovery()') == 't'
        self.write_hba(self.replica_name, self.primary_hba)
        assert self.replica_sql('SELECT pg_reload_conf()') == 't'
        assert self.replica_sql('SELECT pg_promote(true,20)') == 't'
        assert self.replica_sql("SELECT pg_is_in_recovery(),current_setting('transaction_read_only')") == 'f|off'

    def recover_operationstore(self, point):
        self.promote_standby()
        self.replica_sql('CHECKPOINT')
        timeline = int(self.replica_sql('SELECT timeline_id FROM pg_control_checkpoint()'))
        assert timeline > point['oldTimeline']
        assert self.replica_sql('SELECT system_identifier FROM pg_control_system()') == point['systemIdentifier']
        assert self.db_pin != self.replica_pin
        self.stand.name, self.address, self.db_pin = self.replica_name, self.replica_address, self.replica_pin
        self.mark('closed scope and physical fence allow promotion on a new PostgreSQL timeline')
        return dict(point, newTimeline=timeline, promotedContainerID=self.owned_container(self.replica_name)['Id'],
                    promotedAddress=self.replica_address, promotedServerSPKI=self.replica_pin)

    def close(self):
        # The inherited runner removes the active instance, then the bridge.
        # Remove the other exact owned instance first, including partial setup.
        other = self.primary_name if self.stand.name == self.replica_name else self.replica_name
        listing = ['docker', 'ps', '-aq', '--filter', f'name=^/{other}$']
        clean = True
        try:
            if self.run.require(listing):
                identity = self.owned_container(other)['Id']
                self.run.require(['docker', 'rm', '-f', '-v', identity], timeout=30)
                clean = not self.run.require(listing)
        finally:
            clean = super().close() is True and clean
        return clean


if __name__ == '__main__':
    raise SystemExit(recovery['restore']['run'](Suite, __doc__, 'dispatch-failover-'))
