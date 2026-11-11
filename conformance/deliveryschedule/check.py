#!/usr/bin/env python3
"""Qualify the shipped v2 schedule on an owned Docker Compose project."""

import argparse
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / 'scripts/docker-delivery'
spec = importlib.util.spec_from_file_location('owned_delivery_dispatch', ROOT / 'conformance/deliverydispatch/check.py')
dispatch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dispatch)
common, delivery = dispatch.common, dispatch.delivery
SERVICES = ('relay', 'consumer')
INTERVAL = 1


class Lab(dispatch.Lab):
    """Run the production Compose profile with temporary credentials and resources."""

    def __init__(self, out, tmp, args):
        super().__init__(out, tmp, args)
        self.project = 'aprime-schedule-' + uuid.uuid4().hex[:12]
        self.env_file = tmp / 'delivery.env'
        self.commands = []
        self.images = {}
        self.containers = {}
        self.revisions = []
        self.started = False
        self.build_attempted = False
        self.engine = {}
        self.cleanup_checks = {}
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(('APRIME_', 'COMPOSE_'))}
        self.compose = ['docker', 'compose', '--project-name', self.project, '--env-file', str(self.env_file),
                        '--file', str(PROFILE / 'compose.yaml')]
        self.args = args

    def command(self, argv, *, expected=0, timeout=30, keep=True, env=None):
        result = subprocess.run(argv, text=True, capture_output=True, timeout=timeout, env=env or self.env)
        record = dict(argv=list(map(str, argv)), exitCode=result.returncode, stdout=result.stdout, stderr=result.stderr)
        if keep:
            self.commands.append(record)
        assert result.returncode == expected, record
        return record

    def docker_compose(self, *args, **kwargs):
        return self.command(self.compose + list(args), **kwargs)

    def image(self, service):
        return f'aprime-v2-delivery-{service}:{self.project}'

    def setup(self):
        self.engine['docker'] = self.command(['docker', 'version', '--format', '{{.Server.Version}}'])['stdout'].strip()
        self.engine['compose'] = self.command(['docker', 'compose', 'version', '--short'])['stdout'].strip()
        for service in SERVICES:
            self.command(['docker', 'image', 'inspect', self.image(service)], expected=1)
        self.build_attempted = True
        self.command([PROFILE / 'build-images.sh', self.args.go_image, ROOT / 'tmp/security-tools/modcache', self.project],
                     timeout=120, env=dict(self.env, APRIME_GO_CACHE=str(ROOT / 'tmp/security-tools/gocache')))
        for service in SERVICES:
            result = self.command(['docker', 'image', 'inspect', '--format', '{{.Id}}', self.image(service)])
            self.images[service] = result['stdout'].strip()
        assert self.images['relay'] != self.images['consumer']
        self.mark('actual-isolated-static-Docker-images-built-offline')

        refusal = self.command(['docker', 'run', '--rm', '--pull=never', '--network', 'none',
                                self.image('relay'), '0s', '/config.json'], expected=2)
        assert not refusal['stdout'] and 'schedule-started' not in refusal['stderr'] and 'интервал от 1s' in refusal['stderr']
        self.mark('actual-invalid-interval-refused-before-worker-launch')

        super().setup()
        group = 'Outcome'
        relay_file, consumer_file = self.tmp / 'relay.json', self.tmp / 'consumer.json'
        policy = self.policy(attempts=8, delay=450, window=8000, attempt=2000)
        relay_file.write_bytes(common.encoded(self.relay_configuration(group, policy)))
        consumer_file.write_bytes(common.encoded(self.job_configuration(group, group, policy=policy)))
        settings = {
            'APRIME_DELIVERY_TAG': self.project,
            'APRIME_DELIVERY_UID': os.getuid(),
            'APRIME_DELIVERY_GID': os.getgid(),
            'APRIME_DELIVERY_PURPOSE': 'outcome_attestation',
            'APRIME_RELAY_INTERVAL': f'{INTERVAL}s',
            'APRIME_RUN_NEXT_INTERVAL': f'{INTERVAL}s',
            'APRIME_RELAY_CONFIG': relay_file,
            'APRIME_RELAY_SOURCE_TLS': self.source_credentials,
            'APRIME_RELAY_FLOOR_TLS': self.queue_credentials,
            'APRIME_CONSUMER_CONFIG': consumer_file,
            'APRIME_CONSUMER_FLOOR_TLS': self.b.c.credentials[delivery.WORKER],
            'APRIME_CONSUMER_FEED_TLS': self.b.feed_client,
            'APRIME_CONSUMER_PUBLIC': self.b.public,
            'APRIME_CONSUMER_CHECKPOINT': self.b.targets[group][0],
        }
        self.env_file.write_text(''.join(f'{k}={json.dumps(str(v))}\n' for k, v in settings.items()))
        self.started = True
        self.docker_compose('up', '--detach', '--no-build', '--pull', 'never')

    def container_id(self, service):
        cid = self.docker_compose('ps', '--all', '--quiet', service, keep=False)['stdout'].strip()
        assert cid and '\n' not in cid, cid
        return cid

    def inspect(self, service):
        result = self.command(['docker', 'inspect', self.container_id(service)], keep=False)
        return json.loads(result['stdout'])[0]

    def verify_mounts(self):
        expected = {
            'relay': {'/config.json': False, '/source': False, '/queue': False},
            'consumer': {'/config.json': False, '/floor-client': False, '/feed': False, '/public': False, '/checkpoint': True},
        }
        for service, mounts in expected.items():
            container = self.inspect(service)
            host, config = container['HostConfig'], container['Config']
            actual = {m['Destination']: m['RW'] for m in container['Mounts'] if m['Type'] == 'bind'}
            assert len(container['Mounts']) == len(mounts) and actual == mounts, actual
            assert host['ReadonlyRootfs'] and host['Init'] and not host['Privileged']
            assert host['CapDrop'] == ['ALL'] and host['SecurityOpt'] == ['no-new-privileges:true']
            assert host['RestartPolicy']['Name'] == 'unless-stopped' and host['NetworkMode'] == 'host'
            assert config['User'] == f'{os.getuid()}:{os.getgid()}' and os.getuid() != 0
            assert not any(key.startswith(('PG', 'KUBECONFIG=')) for key in config['Env'] or ())
            assert container['Image'] == self.images[service] and config['Entrypoint'] == ['/schedule']
            self.containers[service] = dict(id=container['Id'], user=config['User'], mountWritable=actual,
                                            image=container['Image'], command=config['Cmd'])
        self.mark('actual-separate-credential-mounts-readonly-root-and-non-root-workers')

    def logs(self, service):
        info = self.containers.get(service)
        cid = info['id'] if info else self.container_id(service)
        # Read raw application lines without the Compose terminal renderer.
        result = subprocess.run(['docker', 'logs', cid], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=15, env=self.env)
        assert result.returncode == 0, result.stdout
        return result.stdout

    @staticmethod
    def records(text):
        return [json.loads(line) for line in text.splitlines() if line.startswith('{')]

    def wait_for(self, service, predicate):
        deadline = time.monotonic() + 20
        while True:
            logs = self.logs(service)
            value = predicate(self.records(logs))
            if value:
                return value
            assert time.monotonic() < deadline, (service, logs[-4000:])
            time.sleep(0.15)

    @staticmethod
    def has_idle(records):
        return any(r.get('Stage') == 'schedule-exited' and r['ExitCode'] == 1 for r in records)

    def deliver(self):
        group = 'Outcome'
        event = self.b.revoke(group)
        revision = event['revision']
        publisher = self.publish_job(group, revision)['result']
        assert publisher['State'] == 'completed' and publisher['Event']['Revision'] == revision
        result = self.wait_for('consumer', lambda rows: next(
            (r for r in rows if r.get('State') == 'completed' and r['Pin']['Revision'] == revision), None))
        publication = json.loads((self.b.publishers[group]['output'] / 'head.json').read_bytes())
        self.b.verify_root(group, publication)
        self.check_installed(group, group, result, publication)
        self.revisions.append(revision)

    @staticmethod
    def waiting_consumer(rows):
        if rows and rows[-1].get('Stage') in ('pending', 'waiting'):
            return next((r for r in reversed(rows) if r.get('Stage', '').startswith('schedule-')), {}).get('Stage') == 'schedule-started'
        return False

    @staticmethod
    def verify_schedule(rows):
        stage = [r for r in rows if r.get('Stage', '').startswith('schedule-')]
        assert stage, rows
        active, last_exit, starts = None, None, 0
        for r in stage:
            at = dt.datetime.fromisoformat(r['At'])
            if r['Stage'] == 'schedule-started':
                assert active is None and r['Invocation'] == starts + 1, stage
                if last_exit is not None:
                    assert (at - last_exit).total_seconds() >= INTERVAL - 0.05, stage
                active = r['Invocation']
                starts += 1
            else:
                assert r['Stage'] in ('schedule-exited', 'schedule-stopped')
                assert r['Invocation'] == active and isinstance(r['ExitCode'], int) and not r.get('TimedOut'), stage
                active, last_exit = None, at
        assert active is None and starts >= 3, stage
        return stage

    def cases(self):
        self.verify_mounts()
        for service in SERVICES:
            self.wait_for(service, self.has_idle)
        self.assert_job_count('Outcome', 0)
        self.mark('actual-both-schedules-survive-empty-queues-and-pending-publication')
        self.deliver()
        self.deliver()
        assert self.revisions[1] == self.revisions[0] + 1
        self.assert_job_count('Outcome', 2)
        self.b.verify_denied('Outcome')
        assert self.p.sign_accounting(self.b.f) == self.baseline_accounting and len(self.p.proxy.calls) == self.kms_calls
        self.mark('actual-same-running-schedules-deliver-two-confirmed-revisions-in-order')

        before_stop = self.snapshot_pair('Outcome')
        self.wait_for('consumer', self.waiting_consumer)
        self.docker_compose('stop', '--timeout', '10')
        for service in SERVICES:
            stopped = self.inspect(service)
            assert stopped['Id'] == self.containers[service]['id'] and stopped['RestartCount'] == 0
            assert stopped['State']['Status'] == 'exited' and stopped['State']['ExitCode'] == 0
            stage = self.verify_schedule(self.records(self.logs(service)))
            self.containers[service]['schedule'] = stage
            self.containers[service]['exitCode'] = stopped['State']['ExitCode']
        final = self.containers['consumer']['schedule'][-1]
        assert final['Stage'] == 'schedule-stopped' and final['ExitCode'] == 1, final
        assert self.snapshot_pair('Outcome') == before_stop
        self.mark('actual-fixed-delay-without-overlap-and-SIGTERM-reaps-active-consumer')

    def close(self):
        try:
            if self.started:
                for service in SERVICES:
                    try:
                        (self.out / (service + '.log')).write_text(self.logs(service))
                    except Exception as error:
                        self.commands.append(dict(logError=str(error), service=service))
                self.docker_compose('down', '--timeout', '10')
                result = self.command(['docker', 'ps', '-aq', '--filter', 'label=com.docker.compose.project=' + self.project])
                assert not result['stdout'].strip(), result
                self.cleanup_checks['composeContainersAbsent'] = True
        finally:
            try:
                if self.build_attempted:
                    for service in SERVICES:
                        image = self.image(service)
                        probe = subprocess.run(['docker', 'image', 'inspect', image], capture_output=True, env=self.env, timeout=10)
                        if probe.returncode == 0:
                            self.command(['docker', 'image', 'rm', image])
                        self.command(['docker', 'image', 'inspect', image], expected=1)
                    self.cleanup_checks['ownedImageTagsAbsent'] = True
            finally:
                inherited = super().close()
        return inherited


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'scratch', 'kind', 'kubectl', 'cilium-manifest', 'oci-directory'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--kind-subnet', required=True)
    parser.add_argument('--go-image', required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, cleanup=False, sourceDigests=delivery.pins(args),
                  storageProfile='Separate disposable Docker tmpfs databases with live COMMIT and re-read')
    lab = None
    try:
        with tempfile.TemporaryDirectory(prefix='delivery-schedule-', dir=args.scratch) as tmp:
            lab = Lab(out, Path(tmp), args)
            try:
                lab.setup()
                lab.cases()
                report.update(passed=True, versions=lab.p.versions)
            finally:
                report['cleanup'] = lab.close()
    except Exception as error:
        report.update(passed=False, diagnostic=str(error), traceback=traceback.format_exc(limit=10))
    if lab is not None:
        report.update(checks=lab.checks, commands=lab.commands, project=lab.project, images=lab.images,
                      engine=lab.engine, containers=lab.containers, cleanupChecks=lab.cleanup_checks,
                      sourceEvents=lab.b.events, publisher=lab.processes, floorStates=lab.floor_before_after,
                      revisions=lab.revisions)
    report['sourcesUnchanged'] = report['sourceDigests'] == delivery.pins(args)
    report['passed'] = report['passed'] and report['cleanup'] and report['sourcesUnchanged']
    (out / 'report.json').write_bytes(common.encoded(report, True))
    print('PASS scheduled v2 delivery in Docker Compose' if report['passed'] else 'FAIL scheduled v2 delivery in Docker Compose', flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
