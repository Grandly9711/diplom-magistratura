#!/usr/bin/env python3
"""Verify saved author evidence, not independent acceptance or a fresh PG run.

Pins sources, outcomes and server receipts; distinguishes rejected oracle runs
from the final baseline and controls. No DB/network/Git writes. Checksums attest
byte consistency only, not external authenticity or actual Kubernetes effects.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import re

PACKET = Path(__file__).resolve().parent
ROOT = PACKET.parents[1]


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def main():
    manifest = read(PACKET / 'packaging.json')
    for name, digest in manifest.items():
        require((ROOT / name).is_file() and sha(ROOT / name) == digest, 'packaged bytes changed: ' + name)
    actual = {str(p.relative_to(ROOT)) for p in PACKET.rglob('*') if p.is_file() and p.name != 'packaging.json'}
    require(actual == {n for n in manifest if n.startswith(str(PACKET.relative_to(ROOT)) + '/')}, 'packet file inventory differs')
    spec = importlib.util.spec_from_file_location('uncertainty_writer_packet', ROOT / 'conformance/uncertainpg/run.py')
    runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
    names = {
        'run1-ignore-commit': 'ignore_commit_error',
        'run2-baseline': 'baseline', 'run3-diagnostic': 'baseline', 'run4-baseline': 'baseline',
        'run5-read-only': 'inherit_read_only', 'run6-sync-profile': 'without_sync_profile',
        'run7-ignore-commit': 'ignore_commit_error', 'run8-attempt-cas': 'wrong_attempt_cas',
        'run9-cancel': 'ignore_after_commit_cancel',
    }
    require({p.parent.name for p in PACKET.glob('run*/run.json')} == set(names), 'run inventory differs')
    source = runner.WRITER.read_text()
    sql = (ROOT / 'conformance/uncertainattempt/writer.sql').read_text() + (ROOT / 'conformance/attemptpg/reader.sql').read_text()
    bodies = {n: hashlib.sha256(b.encode()).hexdigest() for n, b in re.findall(r'CREATE OR REPLACE FUNCTION (?:write_api|read_api)\.(\w+)\(.*? AS \$\$(.*?)\$\$;', sql, re.S)}
    final_receipts, all_receipts, final_controls = 0, 0, []
    expected_failed_cases = ['Create', 'Update', 'ForeignDomain', 'Closed', 'Cancelled', 'Superseded', 'Replay', 'NewClaim', 'AfterCommitError', 'CancelAfterCommit']
    for name, variant in names.items():
        directory = PACKET / name
        r = read(directory / 'run.json')
        rejected = name in ['run2-baseline', 'run3-diagnostic']
        final = name not in ['run1-ignore-commit', 'run2-baseline', 'run3-diagnostic']
        require(r['base'] == '5735b4f' and r['variant'] == variant and r['accepted'] == (not rejected), 'run status differs: ' + name)
        require(r['cleanup'] and r['sources_unchanged'] and not r['host_suspended'] and r['sources_before'] == r['sources_after'], 'environment/source change: ' + name)
        for path, digest in r['sources_before'].items():
            require(sha(directory / 'sources' / (path + '.snapshot')) == digest, 'source snapshot mismatch: ' + path)
        if final:
            require(r['sources_before'] == runner.sources(), 'final run differs from current source: ' + name)
        require(r['sources_before']['internal/adapters/postgresql/uncertaintywriter/writer.go'] == sha(runner.WRITER), 'runtime changed during oracle fix')
        require(r['image'] == runner.base.IMAGE and r['postgres_version'].startswith('PostgreSQL 18.6 ') and
                r['go_version'] == 'go version go1.27.1 linux/amd64', 'runtime versions differ')
        for build in ['fixture_build', 'initial_generate', 'uncertainty_build', 'generate', 'test_build']:
            require(r[build]['exit_code'] == 0, 'fixture/test build failed')
        require('-race' in r['test_build']['command'], 'live race binary missing')
        removals = [c for c in r['commands'] if c['command'][:3] == ['docker', 'rm', '--force']]
        require(len(removals) == 1 and removals[0]['exit_code'] == 0 and removals[0]['command'][-1] == r['container'], 'own cleanup receipt missing')
        starts = [c['command'] for c in r['commands'] if c['command'][:2] == ['docker', 'run']]
        require(len(starts) == 1 and starts[0][starts[0].index('--network')+1] == 'none' and starts[0][-1] == runner.base.IMAGE and
                not any(x in starts[0] for x in ['-p', '--publish', '-v', '--volume', '--mount']), 'unexpected stand boundary')
        ev = events(directory / 'tests.jsonl')
        output = ''.join(e.get('Output', '') for e in ev)
        if rejected:
            require(r['error'] == "OracleFailure('live Go uncertainty contract failed')" and r['test']['exit_code'] == 1, 'rejected run reason changed')
            failed = [e.get('Test', 'package') for e in ev if e.get('Action') == 'fail']
            require(sorted(failed) == sorted(['TestUncertaintyWriterPostgreSQL/' + c for c in expected_failed_cases] + ['TestUncertaintyWriterPostgreSQL', 'package']), 'rejected failure inventory differs')
            require(output.count('journal lost authenticated actor/time') == 10 and
                    not any(e.get('Action') == 'skip' for e in ev) and
                    not any(x in output for x in ['panic:', 'DATA RACE', 'test timed out']), 'oracle rejection had unrelated failure')
            if name == 'run3-diagnostic':
                pairs = re.findall(r'actor=(\{.*?\}) expected=(\{.*?\}) recorded=', output)
                require(len(pairs) == 10, 'OID diagnostic missing')
                for actual, expected in pairs:
                    a, e = json.loads(actual), json.loads(expected)
                    require(isinstance(a['actor_role_oid'], str) and isinstance(e['actor_role_oid'], int) and
                            a['actor_role_oid'] == str(e['actor_role_oid']) and a['actor_worker_id'] == e['actor_worker_id'] and
                            a['actor_epoch'] == e['actor_epoch'], 'different actor defect than recorded')
        else:
            v = runner.validate(ev, r['test']['exit_code'], (directory / 'tests-stderr.txt').read_text(), variant)
            require(all(r['test'][k] == value for k, value in v.items()), 'test inventory/semantic reason differs')
            if final and variant != 'baseline': final_controls.append(variant)
        if variant != 'baseline':
            old, new, *_ = runner.VARIANTS[variant]
            mutated = source.replace(old, new)
            require(source.count(old) == 1 and (directory / 'writer.go.snapshot').read_text() == mutated and
                    sha(directory / 'writer.go.snapshot') == r['mutation']['sha256'] and
                    (r['mutation']['old'], r['mutation']['new']) == (old, new), 'negative control changed')
        receipts = read(directory / 'function-receipts.json')
        require(len(receipts) == len(bodies) == 3, 'server receipt count differs')
        for receipt in receipts:
            n = receipt['name']
            require(receipt['body_sha256'] == bodies[n] and receipt['owner'] == 'read_kernel_owner' and receipt['definer'] and
                    receipt['config'] == ['search_path=pg_catalog, pg_temp'] and not receipt['public_execute'] and
                    receipt['volatility'] == ('s' if n == 'load_attempt_document' else 'v') and
                    receipt['writer_execute'] == (n == 'record_dispatch_uncertainty') and
                    receipt['reader_execute'] == (n == 'load_attempt_document'), 'server body/authority mismatch')
            all_receipts += 1
            if final: final_receipts += 1
    require(set(final_controls) == set(runner.VARIANTS) and len(final_controls) == 5 and final_receipts == 18 and all_receipts == 27, 'final evidence count differs')
    review = read(PACKET / 'rollback-control/review.json')
    require(review['accepted'] and review['exit_code'] == 1 and review['sources_unchanged'] and review['source_sha256'] == sha(runner.WRITER), 'rollback control rejected')
    mutated = source.replace('defer tx.Rollback()', '// negative control: transaction leaked')
    require((PACKET / 'rollback-control/writer.go.snapshot').read_text() == mutated and
            sha(PACKET / 'rollback-control/writer.go.snapshot') == review['mutant_sha256'], 'rollback overlay differs')
    ev = events(PACKET / 'rollback-control/tests.jsonl')
    require(sorted(e.get('Test', 'package') for e in ev if e.get('Action') == 'fail') == sorted(['TestFailuresNeverRetryOrConfirm/write', 'TestFailuresNeverRetryOrConfirm', 'package']) and
            not any(e.get('Action') in ['pass', 'skip'] for e in ev) and
            'transaction not released: rollbacks=0 want=1' in ''.join(e.get('Output', '') for e in ev), 'wrong rollback failure')
    common = read(PACKET / 'common/checks.json')
    require(common['accepted'] and common['sources_unchanged'] and common['sources_before'] == common['sources_after'] and
            len(common['checks']) == 16 and all(c['accepted'] and c['exit_code'] == 0 for c in common['checks']), 'common checks rejected')
    for name, digest in common['sources_before'].items():
        require(sha(ROOT / name) == digest, 'checked common source changed: ' + name)
    for c in common['checks']:
        stdout = (PACKET / 'common' / (c['name'] + '.stdout.txt')).read_text()
        if c['name'] not in ['build', 'vet', 'gofmt', 'race', 'driver-vet']:
            require(json.loads(stdout)['accepted'], 'preceding audit rejected')
        if c['name'] == 'gofmt': require(not stdout, 'nonempty format check')
    ev = events(PACKET / 'common/race.stdout.txt')
    require(not any(e.get('Action') == 'fail' for e in ev) and
            sum(e.get('Action') == 'pass' and 'Test' not in e for e in ev) == 20, 'root package test result differs')
    require([e['Test'] for e in ev if e.get('Action') == 'skip' and 'Test' in e] == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected root test SKIP')
    require(sum(e.get('Action') == 'pass' and 'Test' in e and e.get('Package') == 'pipeline-tool/internal/adapters/postgresql/uncertaintywriter' for e in ev) == 26, 'unit test inventory differs')
    print(json.dumps({'accepted': True, 'author_evidence_consistency': True, 'live_cases': 21, 'live_pass_receipts': 22,
                      'live_controls': 5, 'cleanup_control': 1, 'final_function_receipts': final_receipts,
                      'unit_pass_receipts': 26, 'common_checks': 16, 'full_Advance_AttemptStore_C5': False}))


if __name__ == '__main__':
    main()
