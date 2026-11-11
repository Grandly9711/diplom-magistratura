#!/usr/bin/env python3
"""Verify the saved delivery job checks and exact Git source binding."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

PACKET = Path(__file__).resolve().parent
ROOT = PACKET.parents[1]
spec = importlib.util.spec_from_file_location('delivery_evidence_policy', ROOT / 'scripts/evidence_policy.py')
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)
require = policy.require


def read(path):
    return json.loads((PACKET / path).read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_manifest():
    entries = {}
    for line in (PACKET / 'MANIFEST.sha256').read_text().splitlines():
        digest, name = line.split('  ', 1)
        require(name not in entries, 'duplicate manifest entry')
        entries[name] = digest
    paths = {str(p.relative_to(PACKET)) for p in PACKET.rglob('*')
             if p.is_file() and p != PACKET / 'MANIFEST.sha256'}
    require(entries.keys() == paths, 'manifest inventory differs')
    for name, expected in entries.items():
        path = PACKET / name
        require(not path.is_symlink() and sha(path.read_bytes()) == expected, 'file digest differs: ' + name)


def main():
    verify_manifest()
    invocations = read('invocations.json')
    require({name: r['exit'] for name, r in invocations.items()} ==
            {'live-01': 1, 'live-02': 1, 'live-03': 0, 'gate-03': 0, 'mutations-03': 0}, 'invocation exits differ')
    failed = read('live-01/report.json')
    second = read('live-02/report.json')
    require(second['passed'] is False and second['cleanup'] is True and
            'proxy.accepted == connections' in second['traceback'], 'second live refusal missing')
    live = read('live-03/report.json')
    require(failed['passed'] is False and failed['cleanup'] is True and
            'invalid delivery job report' in failed['diagnostic'], 'first live refusal missing')
    require(live['passed'] is True and live['cleanup'] is True and live['sourcesUnchanged'] is True,
            'final live requirements incomplete')
    require(len(live['checks']) == len(set(live['checks'])) == 9, 'live check inventory differs')
    require('FAIL' not in (PACKET / 'live-03/runner.stdout').read_text(), 'live failure marker')
    require({r['name']: (r['backendCommitted'], r['sqlSessions']) for r in live['faults']} ==
            {'lost-claim': (True, 1), 'lost-report': (True, 2), 'lost-floor-cas': (True, 2)}, 'COMMIT fault observations differ')
    jobs = {r['name']: r for r in live['jobs']}
    require(len(jobs) == len(live['jobs']) == 19, 'CLI invocation inventory differs')
    for name in ('lost-claim', 'lost-report', 'lost-floor-cas', 'reported-retry',
                 'lost-floor-cas-retry', 'foreign-complete-envelope', 'expired-no-transfer'):
        p = jobs[name]['process']
        require(p['exitCode'] == 1 and p['stdout'] == '', 'failed job released output: ' + name)
    require(not jobs['lost-claim']['events'] and not jobs['lost-claim-retry']['events'], 'uncertain claim started work')
    require(jobs['inspect-lost-report']['result']['State'] == 'completed', 'lost report completion missing')
    require(jobs['inspect-lost-floor-cas']['result']['State'] == 'attention_required', 'lost CAS attention missing')
    require(jobs['foreign-complete-envelope']['events'][-1]['Stage'] == 'adoption-rejected-or-uncertain',
            'different signed revision accepted')
    require(all(r['exit'] == 0 and not r['stdout'] for r in read('cleanup-observation.json')),
            'owned Docker resources remain')

    gate = read('gate-03/checks.json')
    require(gate['accepted'] is True and gate['sources_unchanged'] is True and len(gate['checks']) == 13,
            'source gate incomplete')
    require(all(c['accepted'] is True and c['exit_code'] == 0 and c['source_changes'] == [] for c in gate['checks']),
            'source gate failed or drifted')
    require(read('gate-03/history/report.json')['protocol_evidence_verified'] is True, 'historical protocol failed')
    counts = policy.validate_go(PACKET / 'gate-03/race.stdout.txt', 0)
    require(counts['test_pass'] > 0 and counts['test_fail'] == 0, 'invalid race results')

    mutations = read('mutations-03/report.json')
    require(mutations['passed'] is True and mutations['cleanup'] is True and
            [p['name'] for p in mutations['phases']] ==
            ['green', 'red-claim-commit', 'red-authenticated-pin', 'red-report-commit', 'restored-green'],
            'mutation results incomplete')
    for p in mutations['phases']:
        result = policy.validate_go(PACKET / ('mutations-03/' + p['name'] + '.jsonl'), p['exit'],
                                    failed_test=p['failedTest'], diagnostic=p['diagnostic'])
        require(result == p['counts'], 'mutation result count differs')

    binding = read('source-binding.json')
    names = subprocess.check_output(['git', 'diff-tree', '--no-commit-id', '--name-only', '-r', binding['commit']],
                                    cwd=ROOT, text=True).splitlines()
    require(set(names) == binding['files'].keys() and len(names) == 14, 'feature source inventory differs')
    original = Path(binding['recordedRoot'])
    for name, expected in binding['files'].items():
        data = subprocess.check_output(['git', 'show', binding['commit'] + ':' + name], cwd=ROOT)
        require(sha(data) == expected, 'Git source binding differs: ' + name)
        if name != 'README.md':
            require(gate['sources_before'][name] == expected and
                    live['sourceDigests'][str(original / name)] == 'sha256:' + expected,
                    'tested source binding differs: ' + name)
    for name, report in (('live-01', failed), ('live-02', second)):
        draft = PACKET / (name + '/check.py.snapshot')
        require(report['sourceDigests'][str(original / 'conformance/deliveryjob/check.py')] == 'sha256:' + sha(draft.read_bytes()),
                'draft live runner binding differs: ' + name)
        proxy = PACKET / 'live-02/fault.py.snapshot'
        require(report['sourceDigests'][str(original / 'conformance/truststatecycle/fault.py')] == 'sha256:' + sha(proxy.read_bytes()),
                'draft fault proxy binding differs: ' + name)
    print(json.dumps(dict(passed=True, liveChecks=len(live['checks']), jobInvocations=len(jobs),
                          goRace=counts, mutations=3)))


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit('FAIL delivery evidence: ' + str(error)) from error
