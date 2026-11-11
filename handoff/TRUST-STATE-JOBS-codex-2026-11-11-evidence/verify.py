#!/usr/bin/env python3
"""Validate the saved job checks, exact manifest and implementation source pins."""

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

PACKET = Path(__file__).resolve().parent
ROOT = PACKET.parents[1]
spec = importlib.util.spec_from_file_location('job_evidence_policy', ROOT / 'scripts/evidence_policy.py')
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)
require = policy.require


def read(name):
    return json.loads((PACKET / name).read_text())


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def verify_manifest():
    manifest = {}
    for line in (PACKET / 'MANIFEST.sha256').read_text().splitlines():
        digest, name = line.split('  ', 1)
        require(name not in manifest, 'duplicate manifest entry')
        manifest[name] = digest
    actual = {str(p.relative_to(PACKET)) for p in PACKET.rglob('*')
              if p.is_file() and p != PACKET / 'MANIFEST.sha256'}
    require(manifest.keys() == actual, 'packet inventory mismatch')
    for name in actual:
        require(sha256((PACKET / name).read_bytes()) == manifest[name], 'digest mismatch: ' + name)


def main():
    verify_manifest()
    commands = read('invocations.json')
    require({name: run['exit'] for name, run in commands.items()} ==
            {'live-01': 1, 'live-02': 0, 'current-gate-02': 1, 'mutations-02': 0},
            'unexpected invocation exit')
    earlier = read('live-01/report.json')
    live = read('live-02/report.json')
    require(earlier['passed'] is False and earlier['cleanup'] is True, 'first run must remain failed')
    require(live['passed'] is True and live['cleanup'] is True and live['sourcesUnchanged'] is True,
            'live requirements incomplete')
    require(len(live['checks']) == 11 and len(set(live['checks'])) == 11, 'incomplete live oracles')
    require('FAIL' not in (PACKET / 'live-02.stdout').read_text(), 'live failure output')
    require({f['name']: (f['backendCommitted'], f['connections']) for f in live['faults']} ==
            {'lost-claim': (True, 1), 'lost-report': (True, 2)}, 'lost-COMMIT observations incomplete')
    jobs = {j['name']: j for j in live['jobs']}
    require(len(jobs) == len(live['jobs']) == 23, 'job CLI inventory mismatch')
    for label in ('lost-claim', 'lost-report', 'claimed-job-retry-refused', 'retry-completed-job-refused'):
        p = jobs[label]['process']
        require(p['exitCode'] == 1 and p['stdout'] == '', 'uncertain or repeated run released output')
    require(jobs['inspect-lost-claim']['result']['State'] == 'claimed' and
            'ReportedAt' not in jobs['inspect-lost-claim']['result'], 'claim inspection mismatch')
    require(jobs['inspect-lost-report']['result']['State'] == 'completed' and
            jobs['inspect-lost-report']['result'] == jobs['after-completed-rerun']['result'], 'report inspection mismatch')
    require(read('live-02/kind-report.json')['cleaned'] is True, 'kind cleanup incomplete')
    cleanup = read('cleanup-observation.json')
    require([r['run'] for r in cleanup] == ['live-01', 'live-02'], 'cleanup inventory mismatch')
    for run in cleanup:
        require(run['cleaned'] is True and run['privateDirectoryRemoved'] is True and len(run['observations']) == 4 and
                all(r['exit'] == 0 and r['stdout'] == '' for r in run['observations']), 'stand cleanup incomplete')
    signatures = read('saved-signatures.json')
    require(signatures['passed'] is True and len(signatures['signatures']) == 2 and
            all(r['verifiedExit'] == 0 and r['damagedSignatureExit'] == 1 for r in signatures['signatures']),
            'saved signature checks incomplete')

    gate = read('current-gate-02/checks.json')
    checks = {c['name']: c for c in gate['checks']}
    require(len(checks) == len(gate['checks']) == 13 and gate['accepted'] is False and
            gate['sources_unchanged'] is True, 'gate result mismatch')
    require(all(c['source_changes'] == [] for c in checks.values()), 'gate source drift')
    require(all(c['accepted'] is True and c['exit_code'] == 0 for name, c in checks.items() if name != 'historical-protocol'),
            'current gate failure')
    history = read('current-gate-02/history/report.json')
    require(checks['historical-protocol']['exit_code'] == 1 and history['protocol_evidence_verified'] is False and
            '45512a800a3db5471acf5e532b513176fa11b4a1' in history['error'], 'historical blocker changed')
    alternate = read('historical-protocol-with-main.json')
    require(alternate['exit'] == 0 and alternate['report']['revision'] == history['revision'] and
            alternate['report']['protocol_evidence_verified'] is True, 'historical rerun mismatch')
    counts = policy.validate_go(PACKET / 'current-gate-02/race.stdout.txt', checks['race']['exit_code'])
    require(counts['test_pass'] > 0 and counts['test_fail'] == 0, 'missing current race test passes')

    mutations = read('mutations-02/report.json')
    require(mutations['passed'] is True and mutations['cleanup'] is True, 'mutation requirements incomplete')
    require([p['name'] for p in mutations['phases']] ==
            ['green', 'red-unconfirmed-claim', 'red-unpinned-event', 'red-unconfirmed-report', 'restored-green'],
            'mutation phases mismatch')
    for phase in mutations['phases']:
        observed = policy.validate_go(PACKET / ('mutations-02/' + phase['name'] + '.jsonl'), phase['exit'],
                                      failed_test=phase['failedTest'], diagnostic=phase['diagnostic'])
        require(observed == phase['counts'], 'mutation Go lifecycle mismatch')

    binding = read('source-binding.json')
    root = Path(binding['recordedRoot'])
    changed = subprocess.check_output(
        ['git', 'diff-tree', '--no-commit-id', '--name-only', '-r', binding['commit']], cwd=ROOT, text=True)
    require(binding['files'] and set(changed.splitlines()) == binding['files'].keys(),
            'implementation source inventory mismatch')
    for name, digest in binding['files'].items():
        data = subprocess.check_output(['git', 'show', binding['commit'] + ':' + name], cwd=ROOT)
        require(sha256(data) == digest == gate['sources_before'][name], 'current gate source mismatch: ' + name)
        require(live['sourceDigests'][str(root / name)] == 'sha256:' + digest, 'live source mismatch: ' + name)
        if name in mutations['sourceDigests']:
            require(mutations['sourceDigests'][name] == digest, 'mutation source mismatch: ' + name)
    for name in ('conformance/truststatejob/check.py', 'internal/aprime/application/truststatejob/service.go'):
        snapshot = PACKET / ('live-01-inputs/' + name + '.snapshot')
        require(earlier['sourceDigests'][str(root / name)] == 'sha256:' + sha256(snapshot.read_bytes()),
                'first live source snapshot mismatch: ' + name)
    print(json.dumps(dict(passed=True, liveChecks=len(live['checks']), jobInvocations=len(jobs),
                          goRace=counts, semanticMutations=3)))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit('FAIL job evidence: ' + str(error)) from error
