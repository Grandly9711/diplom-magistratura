#!/usr/bin/env python3
"""Qualify local Witness renewal and TLS journal recovery on an owned Docker stand."""

import argparse
from contextlib import contextmanager
import datetime as dt
import importlib.util
from ipaddress import IPv4Network
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import traceback
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / 'scripts/docker-delivery'
INTERRUPTED = 73
DAYS = 30
EXPIRED_TLS_PROBE = r"""
import json
import socket
import ssl
import struct
import sys

address, port, server = sys.argv[1:]
context = ssl.create_default_context(cafile='/tls/ca.pem')
context.minimum_version = ssl.TLSVersion.TLSv1_3
context.load_cert_chain('/tls/db.pem', '/tls/db.key')
with socket.create_connection((address, int(port)), timeout=4) as raw:
    # Negotiate PostgreSQL TLS before checking the server certificate.
    raw.sendall(struct.pack('!II', 8, 80877103))
    if raw.recv(1) != b'S':
        raise RuntimeError('PostgreSQL refused TLS negotiation')
    try:
        with context.wrap_socket(raw, server_hostname=server):
            raise RuntimeError('expired test certificate accepted')
    except ssl.SSLCertVerificationError as error:
        if error.verify_code != 10:
            raise
        print(json.dumps({'VerifyCode': error.verify_code, 'Diagnostic': error.verify_message}))
        sys.exit(3)
"""


def load_operator():
    spec = importlib.util.spec_from_file_location('renewal_operator', PROFILE / 'rotate-local-tls.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Stand:
    """Run the real operator and delivery entry points with disposable identities and storage."""

    def __init__(self, args):
        self.args = args
        self.rotation = load_operator()
        self.local = self.rotation.local
        self.project = 'aprime-renewal-' + uuid.uuid4().hex[:10]
        self.state = ROOT / 'tmp' / self.project
        self.owns_resources = False
        local = self.local
        local.PROJECT, local.STATE = self.project, self.state
        local.SOURCE, local.FLOOR, local.FEED = (self.project + '-' + role for role in ('operationstore', 'floor', 'feed'))
        local.LABEL = 'aprime.delivery.work=' + self.project
        local.COMPOSE = ['docker', 'compose', '--project-name', self.project, '--env-file',
                         str(self.state / 'delivery.env'), '--file', str(PROFILE / 'compose.yaml')]
        self.rotation.STATE = self.state
        self.rotation.PENDING = self.state / 'tls-rotation-pending.json'
        self.rotation.DBS = {'source': local.SOURCE, 'floor': local.FLOOR}
        self.subnets = {self.project + '-source-net': args.source_subnet, self.project + '-floor-net': args.floor_subnet}
        self.addresses = {local.SOURCE: str(args.source_subnet[10]), local.FLOOR: str(args.floor_subnet[10])}

    def setup(self):
        """Remap only the fixed fixture addresses to this stand's private networks."""
        spec_from_file = importlib.util.spec_from_file_location
        run = subprocess.run

        def spec_for_stand(name, location, *args, **kwargs):
            spec = spec_from_file(name, location, *args, **kwargs)
            if name != 'local_dispatch_enrollment':
                return spec
            original = spec.loader.exec_module

            def load_dispatch(module):
                original(module)
                producer = module.delivery.base.consumer.producer

                class LocalSuite(producer.Suite):
                    """Run the existing publication fixture against the subnet and floor
                    address owned by this delivery-renewal stand.

                    Its constructor checks the fixture's expected default before
                    substituting the disposable stand's addresses.
                    """
                    def __init__(suite, out, go, pg, tmp, source_subnet, **options):
                        assert source_subnet == '172.30.225.0/24'
                        super().__init__(out, go, pg, tmp, str(self.args.source_subnet), **options)
                        suite.floor.address = self.addresses[self.local.FLOOR]

                producer.Suite = LocalSuite

            spec.loader.exec_module = load_dispatch
            return spec

        def docker_on_owned_networks(argv, *args, **kwargs):
            if argv[:3] == ['docker', 'network', 'create'] and argv[-1] in self.subnets:
                argv = list(argv)
                argv[argv.index('--subnet') + 1] = str(self.subnets[argv[-1]])
            if argv[:2] == ['docker', 'run'] and '--name' in argv and '--ip' in argv:
                name = argv[argv.index('--name') + 1]
                if name in self.addresses:
                    argv = list(argv)
                    argv[argv.index('--ip') + 1] = self.addresses[name]
            return run(argv, *args, **kwargs)

        assert not self.state.exists()
        assert not self.local.docker('ps', '-aq', '--filter', 'name=' + self.project).strip()
        for network in self.subnets:
            assert not self.local.docker('network', 'ls', '-q', '--filter', f'name=^{network}$').strip()
        self.owns_resources = True
        with patch.object(importlib.util, 'spec_from_file_location', spec_for_stand), patch.object(subprocess, 'run', docker_on_owned_networks):
            self.local.setup(self.args)

    def snapshot(self):
        return self.rotation.snapshot(self.local.read(self.state / 'operator.json'))

    @contextmanager
    def short_issuer(self, seconds):
        """Give fixture leaves real short lifetimes without altering the daemon clock."""
        with tempfile.TemporaryDirectory(prefix='short-issuer-', dir=self.state) as directory:
            issuer = (PROFILE / 'issue-local-tls.sh').read_text()
            anchor = '-days "$days" -extfile'
            assert issuer.count(anchor) == 1
            issuer = issuer.replace(anchor, '-not_before "$start" -not_after "$end" -extfile')
            issuer = issuer.replace('generation=$5\n', 'generation=$5\n'
                                    'start=$(date -u -d "-5 seconds" +%Y%m%d%H%M%SZ)\n'
                                    f'end=$(date -u -d "+{seconds} seconds" +%Y%m%d%H%M%SZ)\n')
            (Path(directory) / 'issue-local-tls.sh').write_text(issuer)
            with patch.object(self.rotation, 'PROFILE', Path(directory)):
                yield

    def interrupt(self):
        """Terminate the rotation after the source TLS reload, leaving its durable journal."""
        rotation = self.rotation
        original = rotation.set_settings

        def reload_then_interrupt(container, settings):
            original(container, settings)
            assert container == self.local.SOURCE
            os._exit(INTERRUPTED)

        pid = os.fork()
        if pid == 0:
            try:
                with self.local.maintenance(), patch.object(rotation, 'set_settings', reload_then_interrupt):
                    rotation.rotate(DAYS, keep_longer=True)
            except BaseException:
                traceback.print_exc()
            os._exit(1)
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == INTERRUPTED, 'rotation missed the interruption boundary'
        plan = self.local.read(rotation.PENDING)
        assert rotation.settings(self.local.SOURCE) == plan['NewDB']['source']
        assert rotation.settings(self.local.FLOOR) == plan['OldDB']['floor']
        assert not self.local.owned(self.local.FEED)['State']['Running']
        return plan

    def expiry(self, plan, generation):
        folder = self.state / 'tls-rotations' / plan['Generation'] / generation
        db = plan['OldDB' if generation == 'old' else 'NewDB']
        dates = self.rotation.expiries(self.rotation.configured(folder), directory=folder, db_settings=db)
        return min(dates.values())

    def expired_sql(self, plan, generation, folder, role):
        """Require an actual certificate-expiry refusal on the partially switched database."""
        root = self.state / 'tls-rotations' / plan['Generation'] / generation
        configs = self.rotation.configured(root)
        database = next(conn for _, _, path, conn in self.rotation.connections(configs) if path == folder)
        assert database['User'] == role
        tls = root / folder
        command = self.rotation.command(configs['operator.json']['processImage'], [(tls, '/tls', False)],
                                        ['python3', '-I', '-B', '-c', EXPIRED_TLS_PROBE, database['Address'],
                                         str(database['Port']), database['TLS']['ServerName']])
        probe = subprocess.run(command, capture_output=True, text=True, timeout=12)
        assert probe.returncode == 3, probe.stderr
        receipt = json.loads(probe.stdout)
        assert receipt['VerifyCode'] == 10, receipt
        return dict(ExitCode=probe.returncode, **receipt)

    def cases(self, checks):
        rotation, local = self.rotation, self.local
        meta = local.read(self.state / 'operator.json')
        first = local.publish_probe(meta, 'suspected')
        before = self.snapshot()
        with local.maintenance():
            renewal = rotation.rotate(DAYS)
        assert renewal['Preserved'] == self.snapshot() == before
        meta = local.read(self.state / 'operator.json')
        assert meta['rootValidUntil'] > first['publication']['Anchor']['RootNotAfter']
        delivered = local.publish_probe(meta, 'revoked')
        assert delivered['publication']['Anchor']['RootNotAfter'] == meta['rootValidUntil']
        assert delivered['publication']['Anchor']['RootKeyDigest'] == first['publication']['Anchor']['RootKeyDigest']
        assert delivered['floor']['Sequence'] == before['sequence'] + 1
        checks['renewedWitnessDelivery'] = dict(OldRevision=first['consumer']['Pin']['Revision'],
                                                NewRevision=delivered['consumer']['Pin']['Revision'],
                                                SequenceBefore=before['sequence'], SequenceAfter=delivered['floor']['Sequence'],
                                                RootNotAfter=meta['rootValidUntil'], FloorPreservedDuringRotation=True)
        print('PASS Witness extension and next confirmed delivery', flush=True)

        before = self.snapshot()
        for both_expired in (False, True):
            with self.short_issuer(40), local.maintenance():
                short = rotation.rotate(DAYS, keep_longer=True)
            assert short['Preserved'] == before
            if both_expired:
                with self.short_issuer(20):
                    plan = self.interrupt()
            else:
                plan = self.interrupt()
            assert self.snapshot() == before
            old_end, prepared_end = (self.expiry(plan, name) for name in ('old', 'new'))
            expired_by = max(old_end, prepared_end) if both_expired else old_end
            delay = (expired_by - dt.datetime.now(dt.timezone.utc)).total_seconds() + 0.2
            assert delay < 45
            time.sleep(max(0, delay))
            refusals = [self.expired_sql(plan, 'old', 'queue-tls', local.QUEUE)]
            if both_expired:
                refusals.append(self.expired_sql(plan, 'new', 'source-tls', local.READER))
            with local.maintenance(allow_pending=True):
                if both_expired:
                    receipt = rotation.recover(plan)
                else:
                    check = rotation.check(DAYS, 7)
                    assert check['Action'] == 'current'
                    receipt = check['Recovery']
            assert not rotation.PENDING.exists() and receipt['Preserved'] == self.snapshot() == before
            completed = receipt['Completed']
            assert (completed != plan['Generation']) == both_expired
            folder = self.state / 'tls-rotations' / completed
            confirmed = local.read(folder / 'recovered.json')
            if both_expired:
                assert receipt['Replaces'] == plan['Generation'] and local.read(folder / 'previous-plan.json') == plan
            for domain, container in rotation.DBS.items():
                assert rotation.settings(container) == confirmed['NewDB'][domain]
            name = 'bothExpiredReissued' if both_expired else 'expiredPreviousRecovered'
            checks[name] = dict(Interrupted=plan['Generation'], Completed=completed, ChildExit=INTERRUPTED,
                                OldExpiry=rotation.stamp(old_end), PreparedExpiry=rotation.stamp(prepared_end),
                                SqlExpiryRefusals=refusals, CheckpointDigest=before['checkpointDigest'],
                                FloorSequence=before['sequence'], ProbeCount=len(receipt['TLS']))
            print('PASS ' + name, flush=True)

        plan = self.interrupt()
        with local.maintenance(allow_pending=True):
            receipt = rotation.recover(plan)
        assert receipt['RolledBack'] == plan['Generation'] and not rotation.PENDING.exists()
        assert receipt['Preserved'] == self.snapshot() == before
        for domain, container in rotation.DBS.items():
            assert rotation.settings(container) == plan['OldDB'][domain]
        checks['currentPreviousRolledBack'] = dict(FloorSequence=before['sequence'], CheckpointDigest=before['checkpointDigest'])
        print('PASS still-current previous generation rollback', flush=True)

    def close(self):
        """Remove only this stand's named containers, bridges and bind-backed fixture."""
        if not self.owns_resources:
            return
        local = self.local
        if (self.state / 'delivery.env').is_file():
            local.compose('down', '--timeout', '10')
        for container in (local.FEED, local.FLOOR, local.SOURCE):
            if local.docker('ps', '-aq', '--filter', f'name=^/{container}$').strip():
                local.owned(container)
                local.docker('rm', '-f', '-v', container)
        for network in self.subnets:
            if local.docker('network', 'ls', '-q', '--filter', f'name=^{network}$').strip():
                local.docker('network', 'rm', network)
        if self.state.exists():
            local.docker('run', '--rm', '--pull=never', '--network', 'none',
                         *local.bind(self.state, '/stand', writable=True),
                         '--entrypoint', '/bin/rm', self.rotation.PG, '-rf', '/stand/source-data', '/stand/floor-data')
            shutil.rmtree(self.state)
        assert not local.docker('ps', '-aq', '--filter', 'name=' + self.project).strip()
        assert not local.docker('network', 'ls', '-q', '--filter', 'name=' + self.project).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('kind-subnet', 'source-subnet', 'floor-subnet'):
        parser.add_argument('--' + name, type=IPv4Network, required=True)
    args = parser.parse_args()
    subnets = {args.kind_subnet, args.source_subnet, args.floor_subnet}
    if len(subnets) != 3 or any(n.prefixlen != 24 or not n.is_private for n in subnets):
        parser.error('supply three distinct unused private /24 networks')
    args.kind_subnet = str(args.kind_subnet)
    args.output.mkdir(parents=True, exist_ok=False)
    stand = Stand(args)
    report = dict(Passed=False, Cleanup=False, Checks={}, Project=stand.project)
    try:
        stand.setup()
        meta = stand.local.read(stand.state / 'operator.json')
        report.update(PostgreSQL=meta['postgres'], ProcessImage=meta['processImage'],
                      PublisherDigest=stand.rotation.digest((stand.state / 'bin/aprime-pod-trust-state-job').read_bytes()))
        stand.cases(report['Checks'])
        report['Passed'] = True
    except Exception as error:
        report['Error'] = str(error)
        traceback.print_exc()
    finally:
        try:
            stand.close()
            report['Cleanup'] = True
        except Exception as error:
            report['CleanupError'] = str(error)
            traceback.print_exc()
        report['Passed'] = report['Passed'] and report['Cleanup']
        (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['Passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
