#!/usr/bin/env python3
"""Collect offline I2P preflight evidence with cached modules and synthetic peers."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
MODULE = 'pipeline-tool/'
CASES = {
    'internal/aprime/application/releaseauth': (
        'TestI2PReleaseRequiresV2',
    ),
    'internal/aprime/adapters/i2proute': (
        'TestSAMTLSStreamOwnsControlSession',
        'TestSAMAndTLSRefuseBeforeReturningStream',
        'TestDialRefusesForeignHTTPSAuthorityBeforeSAM',
    ),
    'internal/aprime/adapters/kubemutate': (
        'TestI2PQualifiedCreateAfterTLSRecheck',
        'TestI2PQualifiedCreateAfterTLSRecheck/created',
        'TestI2PQualifiedCreateAfterTLSRecheck/continuity_refused',
        'TestI2PQualifiedCreateAfterTLSRecheck/policy_changed',
    ),
    'internal/aprime/adapters/kubeobserve': (
        'TestI2PPodReaderChargedReads',
        'TestI2PPodReaderChargedReads/success',
        'TestI2PPodReaderChargedReads/SAM_refused',
        'TestI2PPodReaderChargedReads/wrong_TLS_pin',
        'TestI2PPodReaderChargedReads/redirect',
        'TestI2PPodReaderChargedReads/charge_refused',
        'TestI2PPodReaderChargedReads/foreign_cluster',
        'TestI2PPodReaderChargedReads/expired_challenge',
        'TestI2PPodReaderChargedReads/expired_client',
    ),
    'conformance/podobservation': (
        'TestI2PReaderValidityBeforeSAM',
        'TestDirectAndI2PWorkerBeforeClaim',
        'TestDirectAndI2PWorkerBeforeClaim/i2p_empty_sam',
        'TestDirectAndI2PWorkerBeforeClaim/i2p_wrong_route_digest',
        'TestDirectAndI2PWorkerBeforeClaim/i2p_malformed_spki',
        'TestDirectAndI2PWorkerBeforeClaim/i2p_control',
        'TestI2POutcomeIssuedEnvelopeAtIndependentConsumer',
        'TestI2POutcomeRejectsSignedTransportAndRouteSubstitution',
        'TestI2POutcomeRejectsSignedTransportAndRouteSubstitution/unknown_profile',
        'TestI2POutcomeRejectsSignedTransportAndRouteSubstitution/terminal_transport',
        'TestI2POutcomeRejectsSignedTransportAndRouteSubstitution/outcome_route',
        'TestI2POutcomeRejectsSignedTransportAndRouteSubstitution/witness_route',
        'TestI2POutcomeRejectsSignedTransportAndRouteSubstitution/independent_route',
        'TestI2POutcomeChangedWitnessRouteRefusesBeforeKMS',
        'TestI2POutcomePublicationRelayAndRunNext',
        'TestI2POutcomePublicationRelayAndRunNext/exact',
        'TestI2POutcomePublicationRelayAndRunNext/foreign_route',
        'TestI2POutcomePublicationRelayAndRunNext/expired_publication',
        'TestI2POutcomePublicationRelayAndRunNext/generated_pair',
        'TestI2POutcomePublicationRelayAndRunNext/generated_foreign_route',
        'TestI2POutcomePublicationRelayAndRunNext/generated_SAM_refused',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_server_pin',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_reader_pin',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_Destination',
        'TestI2POutcomePublicationRelayAndRunNext/generated_rebound_Destination',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_SAM_address',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_CA_file',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_reader_certificate',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_TLS_ServerName',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_RouteDigest',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_CADigest',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_CredentialDigest',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_reader_key',
        'TestI2POutcomePublicationRelayAndRunNext/generated_expired_reader_certificate',
        'TestI2POutcomePublicationRelayAndRunNext/generated_expired_feed_certificate',
        'TestI2POutcomePublicationRelayAndRunNext/generated_expired_feed_CA',
        'TestI2POutcomePublicationRelayAndRunNext/generated_expired_reader_CA',
        'TestI2POutcomePublicationRelayAndRunNext/generated_reader_before_NotBefore',
        'TestI2POutcomePublicationRelayAndRunNext/generated_feed_before_NotBefore',
        'TestI2POutcomePublicationRelayAndRunNext/generated_feed_CA_before_NotBefore',
        'TestI2POutcomePublicationRelayAndRunNext/generated_reader_CA_before_NotBefore',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_reader_EKU',
        'TestI2POutcomePublicationRelayAndRunNext/generated_wrong_feed_EKU',
    ),
    'conformance/observationmatch': (
        'TestI2PFeedFetchPinsSAMTLSAndStream',
        'TestI2PFeedFetchPinsSAMTLSAndStream/claimed_follower',
        'TestI2PFeedFetchPinsSAMTLSAndStream/wrong_TLS_key',
        'TestI2PFeedFetchPinsSAMTLSAndStream/wrong_reader_key',
        'TestI2PFeedFetchPinsSAMTLSAndStream/wrong_stream',
        'TestI2PFeedFetchPinsSAMTLSAndStream/unreachable_Destination',
    ),
    'conformance/truststatepublish': (
        'TestPodPublicationSharedHeadAndWindow',
    ),
    'internal/aprime/bootstrap/deliverydispatch': (
        'TestI2PScheduleProfile',
        'TestI2PPublicationProfile',
    ),
}


def read_tests(log):
    """Reject failures and require every named case and package to finish."""
    actions = Counter()
    with log.open() as stream:
        for line in stream:
            event = json.loads(line)
            actions[event['Package'], event.get('Test', ''), event['Action']] += 1
    required = [(MODULE + package, name) for package, tests in CASES.items() for name in ('', *tests)]
    incomplete = [f'{package} {name}'.strip() for package, name in required
                  if actions[package, name, 'pass'] != 1]
    rejected = [f'{package} {name} {action}'.strip() for package, name, action in actions
                if action in ('fail', 'skip')]
    return incomplete, rejected


def run(argv, out, err, env, timeout):
    with out.open('wb') as stdout, err.open('wb') as stderr:
        try:
            return subprocess.run(argv, cwd=ROOT, env=env, stdout=stdout, stderr=stderr, timeout=timeout).returncode
        except (OSError, subprocess.TimeoutExpired) as failure:
            stderr.write((str(failure) + '\n').encode())
            return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path, help='new evidence directory')
    parser.add_argument('--module-cache', required=True, type=Path, help='existing offline Go module cache')
    parser.add_argument('--build-cache', required=True, type=Path, help='existing Go build cache directory')
    args = parser.parse_args()
    for path in (args.module_cache, args.build_cache):
        if not path.is_dir():
            parser.error(f'cache directory unavailable: {path}')
    out = args.output.resolve()
    out.mkdir()
    env = dict(PATH=os.environ.get('PATH', os.defpath), TMPDIR=tempfile.gettempdir(),
               GOENV='off', GOWORK='off', GOTOOLCHAIN='local',
               GOPROXY='off', GOSUMDB='off', GOMAXPROCS='4', CGO_ENABLED='1',
               GOMODCACHE=str(args.module_cache.resolve()), GOCACHE=str(args.build_cache.resolve()))
    cases = sorted({name.partition('/')[0] for tests in CASES.values() for name in tests})
    pattern = '^(' + '|'.join(map(re.escape, cases)) + ')$'
    go = ['go', 'test', '-mod=readonly', '-buildvcs=false', '-count=1', '-race', '-json', '-run', pattern,
          *('./' + package for package in CASES)]
    compose = [sys.executable, '-I', '-B', 'conformance/deliveryschedule/check-config.py']
    report = {
        'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'goVersion': subprocess.check_output(['go', 'version'], cwd=ROOT, env=env, text=True).strip(),
        'live': 'NOT RUN',
        'requiredTests': CASES,
        'commands': {},
    }
    with tempfile.TemporaryDirectory(prefix='aprime-i2p-preflight-') as scratch:
        fixture = str(Path(scratch) / 'fixture')
        feed = [sys.executable, '-I', '-B', 'conformance/i2pacceptance/test-feed-tunnel.py', '--fixture-dir', fixture]
        loader = ['go', 'run', '-mod=readonly', '-buildvcs=false', '-race', './conformance/i2pacceptance', fixture]
        commands = [('feed-tunnel', feed, 45), ('generated-config', loader, 180), ('go', go, 180), ('compose', compose, 45)]
        for label, command, limit in commands:
            if label == 'generated-config' and report['commands']['feed-tunnel']['exitCode'] != 0:
                report['commands'][label] = {'argv': command, 'exitCode': None, 'reason': 'fixture generation failed'}
                continue
            stdout = out / ('go.jsonl' if label == 'go' else label + '.log')
            stderr = out / (label + '.stderr')
            command_env = env
            if label == 'go' and report['commands']['generated-config']['exitCode'] == 0:
                command_env = dict(env, APRIME_I2P_PREFLIGHT_FIXTURE=fixture)
            code = run(command, stdout, stderr, command_env, limit)
            report['commands'][label] = {'argv': command, 'exitCode': code, 'stdout': stdout.name, 'stderr': stderr.name}
    try:
        report['missingPass'], report['refusedActions'] = read_tests(out / 'go.jsonl')
    except (ValueError, KeyError) as failure:
        report['goLogError'] = str(failure)
    report['passed'] = (all(command['exitCode'] == 0 for command in report['commands'].values())
                        and 'goLogError' not in report and not report['missingPass'] and not report['refusedActions'])
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('PASS offline I2P preflight' if report['passed'] else 'FAIL offline I2P preflight')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
