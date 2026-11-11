#!/usr/bin/env python3
"""Qualify operator-controlled scope reopening on an owned Docker/kind stand."""

import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import runpy
import select
import shutil
import subprocess
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
restore = runpy.run_path(str(ROOT / 'conformance/dispatchrestore/check.py'))
common, kube, q = (restore[name] for name in ('common', 'kube', 'q'))
OLD_LOGIN, NEW_LOGIN = restore['LOGIN'], 'aprime_dispatch_proxy_b'
NEW_MUTATOR = 'aprime-v2-executor-next'
OLD_DB, RESTORED_DB = 'dispatch_origin', 'dispatch_recovered'


def rejected(call, diagnostic):
    """Require a particular SQL rejection from an owned operation."""
    try:
        call()
    except RuntimeError as error:
        assert diagnostic in str(error), error
    else:
        raise AssertionError('expected SQL rejection: ' + diagnostic)


class Suite(restore['Suite']):
    """Restore the actual pre-dispatch database and reopen only after fencing."""

    recovered_database = RESTORED_DB

    def stand_factory(self, path, *args):
        return kube.DataBackedStand(path, *args, node_storage=self.temporary / 'kind-data',
                                    owner_label=self.run.label, additional_audit_users=(NEW_MUTATOR,))

    def psql(self, network, connection, directory):
        tls = connection['TLS']
        env = dict(PGHOST=tls['ServerName'], PGHOSTADDR=connection['Address'], PGPORT=connection['Port'],
                   PGDATABASE=connection['Name'], PGUSER=connection['User'], PGSSLMODE='verify-full',
                   PGSSLROOTCERT='/client/ca.pem', PGSSLCERT='/client/db.pem', PGSSLKEY='/client/db.key',
                   PGGSSENCMODE='disable', PGCONNECT_TIMEOUT=5, PGOPTIONS='-c statement_timeout=5000')
        command = ['docker', 'run', '--rm', '-i', '--pull=never', '--network', network, '--read-only',
                   '--cap-drop=ALL', '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
                   '--label', self.run.label, '--mount', f'type=bind,src={directory},dst=/client,readonly']
        for key, value in env.items():
            command.extend(['-e', f'{key}={value}'])
        return command + ['--entrypoint', 'psql', self.postgres_image, '-X', '-qAt', '-v', 'ON_ERROR_STOP=1']

    @contextlib.contextmanager
    def retained_session(self, command, user):
        """Keep an authenticated session open across the operator fence."""
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True) as process:
            try:
                process.stdin.write('SELECT pg_backend_pid(), session_user;\n')
                process.stdin.flush()
                assert select.select([process.stdout], [], [], 12)[0], 'retained PostgreSQL session did not respond'
                reply = process.stdout.readline().strip()
                if not reply:
                    _, diagnostic = process.communicate(timeout=5)
                    raise AssertionError('retained PostgreSQL session refused: ' + diagnostic.strip())
                backend, principal = reply.split('|')
                assert principal == user, principal
                yield process, int(backend)
            finally:
                if process.poll() is None:
                    if not process.stdin.closed:
                        process.stdin.close()
                    try:
                        process.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                        raise

    def retire_sessions(self, sql, selector, process, backend):
        killed = sql(f'SELECT pid, pg_terminate_backend(pid, 5000) FROM pg_stat_activity WHERE {selector}')
        assert f'{backend}|t' in killed.splitlines(), killed
        assert all(row.endswith('|t') for row in killed.splitlines()), killed
        assert sql(f'SELECT count(*) FROM pg_stat_activity WHERE {selector}').strip() == '0'
        out, err = process.communicate('SELECT 1;\n', timeout=12)
        assert process.returncode != 0 and not out.strip(), (process.returncode, out, err)
        assert ('terminating connection due to administrator command' in err or
                'server closed the connection unexpectedly' in err), err

    def refused_connection(self, command, diagnostic):
        result = self.run.command(command + ['-c', 'SELECT 1'], timeout=15)
        assert result['exitCode'] != 0 and diagnostic in result['stderr'], result
        return dict(exitCode=result['exitCode'], diagnostic=diagnostic)

    def retire_database(self, flow, config):
        connection = config['Executor']['Database']
        (self.client / 'db.key').chmod(0o600)
        command = self.psql(self.network, connection, self.client)
        flow.c.dispose()
        selector = f'datname={q(OLD_DB)}'
        with self.retained_session(command, connection['User']) as (process, backend):
            self.stand.script('postgres', f'ALTER DATABASE {OLD_DB} ALLOW_CONNECTIONS false;')
            sql = lambda statement: self.stand.script('postgres', statement)
            self.retire_sessions(sql, selector, process, backend)
        refusal = self.refused_connection(command, 'is not currently accepting connections')
        return dict(database=OLD_DB, terminatedBackend=backend, refused=refusal)

    def rotate_store_certificate(self, config):
        """Require a fresh client CN for the existing scoped LOGIN on the restored DB."""
        connection = dict(config['Executor']['Database'], Address=self.address, Name=self.recovered_database)
        login = connection['User']
        identity = login + '_recovered'
        self.cert('dispatch-db-client-next', identity, 'clientAuth')
        directory = self.temporary / 'operationstore-client-next'
        directory.mkdir(mode=0o700)
        shutil.copyfile(self.client / 'ca.pem', directory / 'ca.pem')
        for suffix in ('pem', 'key'):
            target = directory / ('db.' + suffix)
            shutil.copyfile(self.private / ('dispatch-db-client-next.' + suffix), target)
            target.chmod(0o600)

        exec_pg = ['docker', 'exec', '-i', '-u', 'postgres', self.stand.name]
        hba = self.stand.script('postgres', 'SHOW hba_file').strip()
        ident = self.stand.script('postgres', 'SHOW ident_file').strip()
        previous = self.stand.run(exec_pg + ['cat', hba])
        before = f'hostssl all {login} 0.0.0.0/0 cert\n'
        after = f'hostssl {self.recovered_database} {login} 0.0.0.0/0 cert map=dispatch_recovery\n'
        assert previous.count(before) == 1, 'expected one original OperationStore executor route'
        self.stand.run(exec_pg + ['dd', 'of=' + ident, 'status=none'],
                       f'dispatch_recovery {identity} {login}\n')
        self.stand.run(exec_pg + ['dd', 'of=' + hba, 'status=none'], previous.replace(before, after))
        for view in ('pg_ident_file_mappings', 'pg_hba_file_rules'):
            assert self.stand.script('postgres', f'SELECT count(*) FROM {view} WHERE error IS NOT NULL').strip() == '0'
        assert self.stand.script('postgres', 'SELECT pg_reload_conf()').strip() == 't'
        next_client = self.psql(self.network, connection, directory)
        result = self.run.command(next_client + ['-c', 'SELECT session_user,current_database()'], timeout=15)
        assert result['exitCode'] == 0 and result['stdout'].strip() == f'{login}|{self.recovered_database}', result
        old_client = self.psql(self.network, connection, self.client)
        refusal = self.refused_connection(old_client, 'certificate authentication failed')
        for name in ('db.pem', 'db.key'):
            shutil.copyfile(directory / name, self.client / name)
        return dict(clientCN=identity, database=self.recovered_database, login=login, oldCertificateRefused=refusal)

    def retire_authority_login(self, config):
        authority = self.authority
        command = self.psql(authority.network, config['Fence'], authority.client)
        with self.retained_session(command, OLD_LOGIN) as (process, backend):
            authority.sql(f'ALTER ROLE {OLD_LOGIN} NOLOGIN; REVOKE aprime_dispatch_fence_proxy FROM {OLD_LOGIN};')
            self.retire_sessions(authority.sql, f'usename={q(OLD_LOGIN)}', process, backend)
        refusal = self.refused_connection(command, 'is not permitted to log in')
        return dict(login=OLD_LOGIN, terminatedBackend=backend, refused=refusal)

    def rotate_kubernetes_login(self):
        stand = self.kubernetes
        path = kube.COLLECTION + '?dryRun=All'
        headers = {'Content-Type': 'application/json', 'User-Agent': 'aprime-dispatch-recovery/probe'}
        connection = http.client.HTTPSConnection(stand.server_name, 6443, context=stand.clients['mutate'], timeout=8)
        with contextlib.closing(connection) as conn:
            conn.request('GET', '/version', headers=headers)
            response = conn.getresponse()
            response.read()
            assert response.status == 200 and conn.sock is not None, 'old mTLS channel did not stay open'
            old_channel = conn.sock
            conn.auto_open = 0
            stand.kube('-n', kube.NAMESPACE, 'delete', 'rolebinding', 'mutate')
            deadline = time.monotonic() + 10
            while True:
                code, status = stand.request('mutate', 'POST', path, stand.protected)
                if code == 403 and 'cannot create resource' in status.get('message', ''):
                    break
                assert code in (201, 409) and time.monotonic() < deadline, (code, status)
                time.sleep(.1)
            conn.request('POST', path, body=common.encoded(stand.protected), headers=headers)
            response = conn.getresponse()
            status = json.loads(response.read())
            assert response.status == 403 and 'cannot create resource' in status.get('message', ''), status
            assert conn.sock is old_channel, 'the old TLS session changed during the refusal'

        cluster, credential = stand.identity, stand.credential
        self.key('mutate-next')
        kube.certificates.Stand.issue(stand, self.private, 'mutate-next', NEW_MUTATOR)
        stand.kube('apply', '-f', '-', data=json.dumps(stand.role_binding('mutate', NEW_MUTATOR)))
        stand.capture_identity(self.private, mutator='mutate-next')
        assert stand.identity == cluster and stand.credential != credential
        for suffix in ('pem', 'key'):
            shutil.copyfile(self.private / ('mutate-next.' + suffix), self.client / ('kube.' + suffix))
        self.credential = stand.credential
        return dict(oldPrincipal=kube.MUTATE, newPrincipal=NEW_MUTATOR,
                    freshConnectionStatus=code, retainedConnectionStatus=response.status,
                    oldCredentialDigest=credential, newCredentialDigest=stand.credential)

    def prepare_next_login(self, scope, epoch):
        authority = self.authority
        authority.sql(f'CREATE ROLE {NEW_LOGIN} NOLOGIN; GRANT aprime_dispatch_fence_proxy TO {NEW_LOGIN};')
        authority.sql('INSERT INTO dispatch_fence_core.principals '
                      f'SELECT {scope},rolname,oid,{epoch} FROM pg_roles WHERE rolname={q(NEW_LOGIN)};')
        authority.issue_certificate('dispatch-login-next', NEW_LOGIN, 'clientAuth')
        directory = self.temporary / 'dispatch-client-next'
        directory.mkdir(mode=0o700)
        authority.copy_client('dispatch-login-next', directory)
        return directory

    def activate_next_login(self, directory):
        authority = self.authority
        authority.sql(f'ALTER ROLE {NEW_LOGIN} LOGIN;')
        authority.allow_client(NEW_LOGIN)
        assert authority.sql("SELECT count(*) FROM pg_hba_file_rules WHERE error IS NOT NULL") == '0'
        assert authority.sql('SELECT pg_reload_conf()') == 't'
        old_command = self.psql(authority.network, authority.connection, authority.client)
        authority.client = directory
        authority.connection = dict(authority.connection, User=NEW_LOGIN)
        command = self.psql(authority.network, authority.connection, directory)
        result = self.run.command(command + ['-c', 'SELECT session_user'], timeout=15)
        assert result['exitCode'] == 0 and result['stdout'].strip() == NEW_LOGIN, result
        return self.refused_connection(old_command, 'pg_hba.conf rejects connection')

    def create(self, config, principal, count):
        run, result = self.send(config)
        assert run['exitCode'] == 0 and result['UseCommitted'] and result['Response']['StatusCode'] == 201, run
        status, observed = self.kubernetes.request('observe', 'GET', kube.TARGET)
        audit = self.runtime_audit()
        assert status == 200 and len(audit) == count, (status, audit)
        event = audit[-1]
        assert event['verb'] == 'create' and event['requestURI'] == kube.COLLECTION + '?fieldManager=a-prime-executor'
        assert event['user']['username'] == principal and event['responseStatus']['code'] == 201, event
        assert 'system:masters' not in event['user']['groups'], event
        uid = observed['metadata']['uid']
        assert event['responseObject']['metadata']['uid'] == uid, event
        return uid

    def take_recovery_point(self):
        return self.backup(OLD_DB)

    def recover_operationstore(self, backup):
        self.restore(backup, self.recovered_database)
        return dict(backupDigest='sha256:' + hashlib.sha256(backup).hexdigest())

    def cases(self, report):
        self.stand.script('postgres', f'CREATE DATABASE {OLD_DB} TEMPLATE release_template;')
        point = self.take_recovery_point()
        first, inputs = self.flow('before-recovery', database=OLD_DB)
        config, work = self.protect(first, inputs, True)
        assert self.authority.uses() == []
        old_uid = self.create(config, kube.MUTATE, 1)
        uses = self.authority.uses()
        assert len(uses) == 1 and uses[0]['epoch'] == 1 and uses[0]['used_by'] == OLD_LOGIN
        assert uses[0]['work_id'] == config['Work']['WorkID'] and uses[0]['command_digest'] == work['CommandDigest']
        pin = config['Work']
        scope = ','.join(map(q, (pin['AuthorityID'], pin['LineageID'], pin['ScopeID'])))
        close_ceremony, open_ceremony = str(uuid.uuid4()), str(uuid.uuid4())
        epoch = int(self.authority.sql(f'SELECT dispatch_fence_core.close_scope({scope},1,{q(close_ceremony)})'))
        assert epoch == 2 and self.authority.uses() == uses
        self.mark('epoch one closed after one confirmed Create and external Use')

        self.revoke(first)
        policy = self.records[first.aid]
        head = self.floor.sql('SELECT revision, active FROM policy_head_core.heads '
                              'JOIN policy_head_core.history USING (enrollment_id, revision) '
                              f'WHERE enrollment_id={q(policy["enrollment"])}').strip()
        assert head == f'{policy["revision"]}|f', head
        db_fence = self.retire_database(first, config)
        login_fence = self.retire_authority_login(config)
        kube_fence = self.rotate_kubernetes_login()
        self.mark('retired SQL sessions and fresh connections refused; old Kubernetes TLS channel loses Create')

        recovery = self.recover_operationstore(point)
        markers = self.stand.script(self.recovered_database, 'SELECT count(*) FROM aprime_gate.markers '
                                    f'WHERE marker_id={q(uses[0]["marker_id"])}').strip()
        assert markers == '0' and self.authority.uses() == uses
        db_fence['restoredRoute'] = self.rotate_store_certificate(config)
        status, observed = self.kubernetes.request('observe', 'GET', kube.TARGET)
        assert status == 200 and observed['metadata']['uid'] == old_uid
        self.kubernetes.absent()  # Explicit operator cleanup of the reconciled fixture Deployment.
        fence = dict(operationStore=db_fence, dispatchAuthority=login_fence, kubernetes=kube_fence,
                     revokedPolicy=dict(enrollmentID=policy['enrollment'], revision=policy['revision']))
        reconcile = dict(recovery, restoredDatabase=self.recovered_database, oldMarkerCount=int(markers), priorUse=uses[0],
                         observedDeploymentUID=old_uid, observedAfterOperatorDeletion=404)
        self.mark('old marker absent and old OperationStore certificate refused on the recovered route')

        directory = self.prepare_next_login(scope, epoch)
        fence_digest = common.digest(common.encoded(fence, True))
        reconciliation_digest = common.digest(common.encoded(reconcile, True))
        opening = (f'SELECT dispatch_fence_core.open_scope({scope},{epoch},{q(open_ceremony)},'
                   f'{q(fence_digest)},{q(reconciliation_digest)})')
        rejected(lambda: self.authority.sql(opening), 'fresh proxy enrollment required')
        state = self.authority.sql('SELECT epoch,opened FROM dispatch_fence_core.scopes')
        assert state == f'{epoch}|f', state
        assert self.authority.sql(f'SELECT count(*) FROM dispatch_fence_core.recovery WHERE ceremony={q(open_ceremony)}') == '0'
        login_fence['routeRefusal'] = self.activate_next_login(directory)
        # Commit receipts that include the verified replacement HBA route.
        fence_digest = common.digest(common.encoded(fence, True))
        self.authority.sql(f'SELECT dispatch_fence_core.open_scope({scope},{epoch},{q(open_ceremony)},'
                           f'{q(fence_digest)},{q(reconciliation_digest)})')
        assert self.authority.sql('SELECT epoch,opened FROM dispatch_fence_core.scopes') == f'{epoch}|t'
        rejected(lambda: self.authority.enroll(work, False, epoch=epoch), 'one_registration_per_request')
        self.mark('NOLOGIN enrollment keeps epoch closed; active replacement opens it without re-enrolling old work')

        fresh, inputs = self.flow('after-recovery', database=self.recovered_database)
        config, new_work = self.protect(fresh, inputs, False, epoch=epoch)
        assert new_work['RequestID'] != work['RequestID'] and config['Executor']['Database']['Name'] == self.recovered_database
        new_uid = self.create(config, NEW_MUTATOR, 2)
        records = self.authority.uses()
        assert len(records) == 2 and records[0] == uses[0] and new_uid != old_uid
        new = records[1]
        assert new['sequence'] > uses[0]['sequence'] and new['used_oid'] != uses[0]['used_oid']
        assert new['epoch'] == epoch and new['used_by'] == NEW_LOGIN and new['work_id'] == config['Work']['WorkID']
        assert new['command_digest'] == new_work['CommandDigest']
        history = json.loads(self.authority.sql('SELECT jsonb_agg(to_jsonb(r) ORDER BY epoch, event) '
                                                'FROM dispatch_fence_core.recovery r'))
        assert (history[0]['epoch'], history[0]['event']) == (1, 'opened')
        assert [(r['epoch'], r['event'], r['ceremony']) for r in history[1:]] == [
            (epoch, 'closed', close_ceremony), (epoch, 'opened', open_ceremony)]
        assert history[-1]['fence_digest'] == fence_digest and history[-1]['reconciliation_digest'] == reconciliation_digest
        report.update(fence=fence, reconciliation=reconcile, recovery=history, uses=records,
                      newDeploymentUID=new_uid, createAudit=self.runtime_audit(), duplicateOldRequestRefused=True)
        self.mark('distinct approved Work from restored database creates once under new epoch and credentials')

    def close(self):
        clean = super().close()
        storage = self.temporary / 'kind-data'
        if storage.exists():
            assert self.kubernetes.report.get('cleaned') is True and storage.resolve().parent == self.temporary
            result = self.run.command(['docker', 'run', '--rm', '--pull=never', '--network', 'none', '--read-only',
                '--cap-drop=ALL', '--cap-add=DAC_OVERRIDE', '--cap-add=FOWNER', '--security-opt', 'no-new-privileges',
                '--label', self.run.label, '--mount', f'type=bind,src={storage},dst=/owned',
                '--entrypoint', 'find', self.run.image, '/owned', '-xdev', '-mindepth', '1', '-delete'], timeout=90)
            clean = clean and result['exitCode'] == 0 and not any(storage.iterdir())
        return clean


if __name__ == '__main__':
    raise SystemExit(restore['run'](Suite, __doc__, 'dispatch-recovery-'))
