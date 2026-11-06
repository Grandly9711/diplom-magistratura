#!/usr/bin/env python3
"""Check the saved author review; no fresh DB, independent acceptance or writes.

Source/event/receipt hashes prove consistency of this packet, not authenticity
of a third-party observation, production deployment or a Kubernetes outcome.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import re

PACKET = Path(__file__).resolve().parent
ROOT = PACKET.parents[1]


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def main():
    manifest = read(PACKET / 'packaging.json')
    for name, digest in manifest.items():
        require((ROOT / name).is_file() and sha(ROOT / name) == digest, 'packaged bytes changed: ' + name)
    actual = {str(p.relative_to(ROOT)) for p in PACKET.rglob('*') if p.is_file() and p.name != 'packaging.json'}
    require(actual == {p for p in manifest if p.startswith(str(PACKET.relative_to(ROOT)) + '/')}, 'packet inventory changed')
    runner = load('uncertainty_flow_runner', ROOT / 'conformance/uncertaintyflowpg/run.py')
    review = load('uncertainty_flow_review', ROOT / 'conformance/uncertaintyflowpg/review.py')
    names = {'run1-baseline': 'baseline', 'run2-op-cas': 'wrong_operation_cas', 'run3-attempt-cas': 'wrong_attempt_cas'}
    require({p.parent.name for p in PACKET.glob('run*/run.json')} == set(names), 'run inventory changed')
    sql = (ROOT / 'conformance/uncertainattempt/writer.sql').read_text() + (ROOT / 'conformance/attemptpg/reader.sql').read_text()
    bodies = {n: hashlib.sha256(b.encode()).hexdigest() for n, b in re.findall(r'CREATE OR REPLACE FUNCTION (?:write_api|read_api)\.(\w+)\(.*? AS \$\$(.*?)\$\$;', sql, re.S)}
    receipts_count = 0
    for name, variant in names.items():
        directory = PACKET / name
        r = read(directory / 'run.json')
        require(r['accepted'] and r['base'] == '5735b4f' and r['variant'] == variant, 'run rejected: ' + name)
        require(r['sources_unchanged'] and r['sources_before'] == r['sources_after'] == runner.sources(), 'checked source changed: ' + name)
        for path, digest in r['sources_before'].items():
            require(sha(directory / 'sources' / (path + '.snapshot')) == digest, 'snapshot changed: ' + path)
        require(r['cleanup'] and not r['host_suspended'] and r['image'] == runner.base.IMAGE and
                r['postgres_version'].startswith('PostgreSQL 18.6 ') and r['go_version'] == 'go version go1.27.1 linux/amd64', 'environment mismatch')
        for build in ['fixture_build', 'initial_generate', 'uncertainty_build', 'generate', 'test_build']:
            require(r[build]['exit_code'] == 0, 'build/setup failed')
        require('-race' in r['test_build']['command'], 'race binary missing')
        removes = [c for c in r['commands'] if c['command'][:3] == ['docker', 'rm', '--force']]
        starts = [c['command'] for c in r['commands'] if c['command'][:2] == ['docker', 'run']]
        require(len(removes) == 1 and removes[0]['exit_code'] == 0 and removes[0]['command'][-1] == r['container'], 'cleanup differs')
        require(len(starts) == 1 and starts[0][starts[0].index('--network')+1] == 'none' and starts[0][-1] == runner.base.IMAGE and
                not any(x in starts[0] for x in ['-p', '--publish', '-v', '--volume', '--mount']), 'stand boundary changed')
        validated = runner.validate(events(directory / 'tests.jsonl'), r['test']['exit_code'], (directory / 'tests-stderr.txt').read_text(), variant)
        require(all(r['test'][k] == v for k, v in validated.items()), 'test outcome changed')
        if variant != 'baseline':
            old, new, *_ = runner.VARIANTS[variant]
            require(runner.WRITER.read_text().count(old) == 1 and (directory / 'writer.go.snapshot').read_text() == runner.WRITER.read_text().replace(old, new) and
                    r['mutation'] == {'old': old, 'new': new, 'sha256': sha(directory / 'writer.go.snapshot')}, 'live mutation changed')
        receipts = read(directory / 'function-receipts.json')
        require(len(receipts) == len(bodies) == 3, 'receipt count changed')
        for x in receipts:
            n = x['name']
            require(x['body_sha256'] == bodies[n] and x['owner'] == 'read_kernel_owner' and x['definer'] and
                    x['config'] == ['search_path=pg_catalog, pg_temp'] and not x['public_execute'] and
                    x['volatility'] == ('s' if n == 'load_attempt_document' else 'v') and
                    x['writer_execute'] == (n == 'record_dispatch_uncertainty') and x['reader_execute'] == (n == 'load_attempt_document'), 'server receipt differs')
            receipts_count += 1
    source = review.SOURCE.read_text()
    for name in ['controls1', 'controls2']:
        directory = PACKET / name
        r = read(directory / 'review.json')
        rejected = name == 'controls1'
        require(r['accepted'] == (not rejected) and r['sources_before'] == r['sources_after'], 'control outcome changed')
        for p, digest in r['sources_before'].items():
            actual = directory / 'review.py.snapshot' if rejected and p.endswith('/review.py') else ROOT / p
            require(sha(actual) == digest, 'control input changed')
        expected_names = list(review.CONTROLS)[:4] if rejected else list(review.CONTROLS)
        require([c['name'] for c in r['controls']] == expected_names, 'control inventory changed')
        for c in r['controls']:
            old, new, test, message = review.CONTROLS[c['name']]
            bad_oracle = rejected and c['name'] == 'wrong_event'
            if bad_oracle: message = 'invalid attempt transition'
            require((c['old'], c['new'], c['test'], c['message']) == (old, new, test, message), 'control definition changed')
            require(source.count(old) == 1 and (directory / (c['name'] + '.go.snapshot')).read_text() == source.replace(old, new) and
                    c['sha256'] == sha(directory / (c['name'] + '.go.snapshot')), 'control overlay changed')
            ev = events(directory / (c['name'] + '.jsonl'))
            failed = [e.get('Test', 'package') for e in ev if e.get('Action') == 'fail']
            output = ''.join(e.get('Output', '') for e in ev) + (directory / (c['name'] + '.stderr.txt')).read_text()
            require(c['exit_code'] == 1 and sorted(failed) == sorted([test, test.split('/')[0], 'package']) == sorted(c['fail']) and
                    not any(e.get('Action') in ['pass', 'skip'] for e in ev) and not any(x in output for x in ['build failed', 'panic:', 'DATA RACE', 'test timed out']), 'wrong control failure')
            require(c['accepted'] == (not bad_oracle) and (message in output) == (not bad_oracle), 'wrong control reason')
            if bad_oracle: require('invalid effect attempt transition' in output, 'US-01 evidence differs')
        if rejected: require(r['error'] == "RuntimeError('wrong mutation failure: wrong_event')", 'rejected run reason changed')
    common = read(PACKET / 'common/checks.json')
    require(common['accepted'] and common['sources_unchanged'] and common['sources_before'] == common['sources_after'] and
            len(common['checks']) == 17 and all(x['accepted'] and x['exit_code'] == 0 for x in common['checks']), 'common checks rejected')
    for p, digest in common['sources_before'].items():
        require(sha(ROOT / p) == digest, 'common source changed: ' + p)
    for c in common['checks']:
        stdout = (PACKET / 'common' / (c['name'] + '.stdout.txt')).read_text()
        if c['name'] not in ['build', 'vet', 'gofmt', 'race', 'driver-vet']: require(json.loads(stdout)['accepted'], 'prior audit rejected')
        if c['name'] == 'gofmt': require(not stdout, 'format check not empty')
    ev = events(PACKET / 'common/race.stdout.txt')
    require(not any(e.get('Action') == 'fail' for e in ev) and sum(e.get('Action') == 'pass' and 'Test' not in e for e in ev) == 21, 'root test inventory differs')
    require([e['Test'] for e in ev if e.get('Action') == 'skip' and 'Test' in e] == ['TestGroovyRuntimePreservesShellCommand'], 'unexpected test SKIP')
    require(sum(e.get('Action') == 'pass' and 'Test' in e and e.get('Package') == 'pipeline-tool/internal/usecases/uncertainty' for e in ev) == 43, 'service test inventory differs')
    print(json.dumps({'accepted': True, 'author_evidence_consistency': True, 'live_cases': 20, 'live_pass_receipts': 22,
                      'live_controls': 2, 'service_controls': 9, 'server_function_receipts': receipts_count,
                      'unit_pass_receipts': 43, 'common_checks': 17, 'independent_review': False, 'full_Advance_AttemptStore_C5': False}))


if __name__ == '__main__':
    main()
