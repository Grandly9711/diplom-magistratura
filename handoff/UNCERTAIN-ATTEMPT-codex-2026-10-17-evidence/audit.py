#!/usr/bin/env python3
"""Check the saved author packet, not independently rerun SQL or grant acceptance.

Validates pinned source/result bytes, exact scenario/control inventories, actual
server function receipts and the recorded shared checks. No DB/network/Git writes.
Any mismatch exits nonzero; a successful checksum is not a cryptographic proof of
the experiment's origin or an independent review.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import re

PACKET = Path(__file__).resolve().parent
ROOT = PACKET.parents[1]


def require(value, why):
    if not value:
        raise RuntimeError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    manifest = read(PACKET / 'packaging.json')
    for name, digest in manifest.items():
        path = ROOT / name
        require(path.is_file() and sha(path) == digest, 'packaged bytes differ: ' + name)
    packaged = {str(p.relative_to(ROOT)) for p in PACKET.rglob('*') if p.is_file() and p.name != 'packaging.json'}
    require(packaged == {n for n in manifest if n.startswith(str(PACKET.relative_to(ROOT)) + '/')}, 'packet inventory differs')
    source = (ROOT / 'conformance/uncertainattempt/writer.sql').read_text()
    spec = importlib.util.spec_from_file_location('uncertainty_packet_runner', ROOT / 'conformance/uncertainattempt/run.py')
    runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
    old, live = read(PACKET / 'run1/run.json'), read(PACKET / 'run2/run.json')
    for label, r in [('run1', old), ('run2', live)]:
        require(r['cleanup'] and r['sources_unchanged'] and not r['host_suspended'] and
                r['sources_before'] == r['sources_after'], label + ' rejected environment/source condition')
        for name, digest in r['sources_before'].items():
            require(sha(PACKET / label / 'sources' / (name + '.snapshot')) == digest, label + ' source snapshot mismatch')
        require(all(x['exit_code'] == 0 for x in r['builds']), label + ' fixture build failed')
        cleanup = [c for c in r['commands'] if c['command'][:3] == ['docker', 'rm', '--force']]
        require(len(cleanup) == 1 and cleanup[0]['exit_code'] == 0, label + ' cleanup receipt missing')
    require(not old['accepted'] and old['error'] == 'SetupFailure("expected one row: [\'f\', \'f\']")' and
            len(old['mutants']) == 11 and not old['green'], 'rejected run1 classification changed')
    require(old['sources_before']['conformance/uncertainattempt/writer.sql'] == sha(ROOT / 'conformance/uncertainattempt/writer.sql'),
            'SQL changed between rejected observer and accepted run')
    require(live['accepted'] and not live.get('error') and live['base'] == '0da2c3f', 'live report rejected')
    require(live['image'] == runner.base.IMAGE and live['postgres_version'].startswith('PostgreSQL 18.6 ') and
            live['go_version'] == 'go version go1.27.1 linux/amd64', 'observed versions changed')
    require(live['sources_before'] == runner.sources(), 'accepted run no longer matches current sources')
    cases, controls = runner.cases(), runner.variants(source)
    require(len(cases) == 38 and [c['case'] for c in live['green']] == list(cases), 'GREEN inventory differs')
    require(len(controls) == 14 and [c['name'] for c in live['mutants']] == ['mutant_' + v[0] for v in controls], 'control inventory differs')
    require(live['red']['name'] == 'red_without_journal', 'expected RED missing')
    all_results = [live['red'], *live['mutants'], *live['green']]
    require({p.parent.name for p in (PACKET / 'run2').glob('*/case.json')} == {r['name'] for r in all_results}, 'case file inventory differs')
    sql_calls = checks = barriers = receipts = 0
    expected_controls = {('mutant_' + n): (o, v, reason) for n, _, o, v, reason in controls}
    expected_controls['red_without_journal'] = controls[0][2:]
    for result in all_results:
        folder = PACKET / 'run2' / result['name']
        disk = read(folder / 'case.json')
        require(disk['result'] == result and result['accepted'], 'case report differs: ' + result['name'])
        expected_sql = source
        if result['name'] in expected_controls:
            old_text, new_text, diagnostic = expected_controls[result['name']]
            expected_sql = source.replace(old_text, new_text)
            require(result['expected_oracle_failure'] == diagnostic and result['oracle_failure'].startswith(diagnostic), 'wrong mutant oracle')
        else:
            require(result['expected_oracle_failure'] is None and not result.get('oracle_failure'), 'GREEN contains failure')
        require((folder / 'writer.sql.snapshot').read_text() == expected_sql and sha(folder / 'writer.sql.snapshot') == result['sql_sha256'], 'applied SQL differs')
        functions = {n.split('.')[1]: hashlib.sha256(b.encode()).hexdigest() for n, b in re.findall(r'CREATE OR REPLACE FUNCTION (write_api\.\w+)\(.*? AS \$\$(.*?)\$\$;', expected_sql, re.S)}
        require(len(result['receipts']) == len(functions) == 2, 'function receipt count differs')
        for receipt in result['receipts']:
            require(receipt['hash'] == functions[receipt['name']] and receipt['owner'] == 'read_kernel_owner' and
                    receipt['definer'] and receipt['volatility'] == 'v' and receipt['config'] == ['search_path=pg_catalog, pg_temp'] and
                    not receipt['public_execute'] and receipt['runtime_execute'] == (receipt['name'] == 'record_dispatch_uncertainty'), 'server body/authority differs')
            receipts += 1
        for barrier in result['barriers']:
            require(barrier['holder'] != barrier['waiter'] and all(isinstance(v, int) and v > 0 for v in barrier.values()), 'invalid PID barrier')
            query = f"SELECT {barrier['holder']}=ANY(pg_blocking_pids({barrier['waiter']}));"
            require(any(s['sql'] == query and s['sqlstate'] == '00000' and s['output'] == ['t'] for s in disk['sql']), 'barrier has no server receipt')
            barriers += 1
        for check in result['verifications']:
            require(check['exit_code'] == 0 and check['stdout'] == 'verified uncertainty\n' and not check['stderr'] and
                    (folder / check['file']).is_file(), 'Go verification failed')
            checks += 1
        sql_calls += len(disk['sql'])
    require((receipts, barriers, checks, sql_calls) == (106, 7, 13, 1207), 'recorded check counts differ')
    common = read(PACKET / 'common/checks.json')
    require(common['accepted'] and common['sources_unchanged'] and common['sources_before'] == common['sources_after'], 'common source/check failure')
    require(len(common['checks']) == 15 and all(c['accepted'] and c['exit_code'] == 0 for c in common['checks']), 'common checks incomplete')
    for name, digest in common['sources_before'].items():
        require(sha(ROOT / name) == digest, 'shared checked source changed: ' + name)
    for check in common['checks']:
        stdout = (PACKET / 'common' / (check['name'] + '.stdout.txt')).read_text()
        if check['name'] not in ['build', 'vet', 'gofmt', 'race', 'driver-vet']:
            require(json.loads(stdout)['accepted'], 'preceding audit not accepted')
        elif check['name'] == 'gofmt':
            require(not stdout, 'format check not empty')
    events = [json.loads(l) for l in (PACKET / 'common/race.stdout.txt').read_text().splitlines()]
    require(not any(e.get('Action') == 'fail' for e in events), 'race test failed')
    require(sum(e.get('Action') == 'pass' and 'Test' not in e for e in events) == 19, 'tested package inventory differs')
    require([e['Test'] for e in events if e.get('Action') == 'skip' and 'Test' in e] == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected test SKIP')
    print(json.dumps({'accepted': True, 'author_evidence_consistency': True, 'green_scenarios': 38, 'controls': 14,
                      'expected_red': 1, 'function_receipts': receipts, 'server_barriers': barriers,
                      'go_replay_checks': checks, 'common_checks': 15, 'full_Advance_AttemptStore_C5': False}))


if __name__ == '__main__':
    main()
