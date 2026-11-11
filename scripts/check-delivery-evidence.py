#!/usr/bin/env python3
"""Add strict log/result consistency to the preserved November delivery packet.

The original packet/verifier stay byte-for-byte historical. This current checker
pins that verifier to its evidence commit, runs its original assertions with
optimization disabled, then validates every claimed-green Go trace and named RED
separately. Rehashed manifests are not external signatures or proof of execution.
"""
import argparse
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
PACKET = 'TRUST-STATE-DELIVERY-implementation-2026-11-08-evidence'
archive = runpy.run_path(str(ROOT / 'scripts/archived-evidence.py'))
EVIDENCE_COMMIT = 'd073571e165421f0a25d2ad96ea67b713320627c'
IMPLEMENTATION = '28dc85de8ecead3556d0bd9430b298e94d370e00'
spec = importlib.util.spec_from_file_location('delivery_evidence_policy', Path(__file__).with_name('evidence_policy.py'))
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)

def git_bytes(revision, path):
    return archive['git_bytes']('show', revision + ':' + path)

def safe_file(base, relative):
    policy.require(isinstance(relative, str) and relative and not Path(relative).is_absolute()
                   and str(Path(relative)) == relative and '..' not in Path(relative).parts,
                   'unsafe packet path')
    path = base / relative
    policy.require(path.is_file() and not any((base / Path(*Path(relative).parts[:i])).is_symlink()
                                            for i in range(1, len(Path(relative).parts) + 1)),
                   'missing/symlink packet file: ' + relative)
    return path

def check(packet):
    """Check a packet or disposable copy against trusted Git and raw Go events."""
    packet = packet.resolve()
    policy.require(packet.is_dir(), 'packet missing')
    for path in packet.rglob('*'):
        policy.require(not path.is_symlink(), 'symlink in packet')
    manifest = json.loads(safe_file(packet, 'manifest.json').read_text())
    policy.require(manifest.get('implementationCommit') == IMPLEMENTATION, 'unexpected implementation revision')
    for item in manifest['artifacts']:
        safe_file(packet, item['path'])
    for item in manifest['sources']:
        safe_file(packet, item['snapshot'])
        policy.require(isinstance(item['path'], str) and '..' not in Path(item['path']).parts
                       and not Path(item['path']).is_absolute(), 'unsafe source path')
    trusted = archive['read_file'](PACKET, 'verify-packet.py', revision=EVIDENCE_COMMIT)
    policy.require(safe_file(packet, 'verify-packet.py').read_bytes() == trusted,
                   'historical verifier differs from pinned evidence commit')
    namespace = {'__name__':'preserved_delivery_checker', '__file__':str(packet/'verify-packet.py')}
    exec(compile(trusted, str(packet/'verify-packet.py'), 'exec', optimize=0), namespace)
    namespace['ROOT'] = ROOT
    namespace['subprocess'] = SimpleNamespace(check_output=lambda args, **kw: git_bytes(*args[2].split(':', 1)))
    with contextlib.redirect_stdout(io.StringIO()):
        namespace['main']()
    results = {}
    for directory in ('root-checks', 'root-before-route'):
        report = json.loads(safe_file(packet, directory+'/report.json').read_text())
        receipt = next(e for e in report['checks'] if e['name'] == 'race')
        results[directory] = policy.validate_go(safe_file(packet, directory+'/race.stdout'), receipt['exitCode'])
    for directory in ('mutants-qualified', 'mutants-before-route'):
        report = json.loads(safe_file(packet, directory+'/report.json').read_text())
        for phase in ('baseline', 'restored'):
            results[directory+'/'+phase] = policy.validate_go(safe_file(packet, directory+'/'+phase+'.jsonl'), report[phase]['exitCode'])
        for case in report['cases']:
            policy.validate_go(safe_file(packet, directory+'/'+case['name']+'.jsonl'), case['exitCode'],
                               failed_test=case['test'], diagnostic=case['diagnostic'])
    green = json.loads(safe_file(packet, 'route-green/report.json').read_text())
    results['route-green'] = policy.validate_go(safe_file(packet, 'route-green/test.jsonl'), green['exitCode'])
    red = json.loads(safe_file(packet, 'route-red/report.json').read_text())
    policy.validate_go(safe_file(packet, 'route-red/test.jsonl'), red['exitCode'],
                       failed_test='TestDeliveryServerCanonicalRequestTarget',
                       diagnostic='noncanonical feed route accepted: empty-query')
    return results

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet', type=Path)
    args = parser.parse_args()
    try:
        if args.packet is not None:
            results = check(args.packet)
        else:
            with tempfile.TemporaryDirectory(prefix='aprime-delivery-evidence-') as directory:
                packet = Path(directory) / PACKET
                archive['export'](PACKET, packet)
                results = check(packet)
    except (policy.EvidenceError, AssertionError, OSError, ValueError, KeyError, StopIteration,
            RuntimeError, tarfile.TarError, subprocess.SubprocessError) as error:
        print('FAIL: saved delivery evidence rejected: '+str(error), file=sys.stderr)
        return 1
    print('PASS: preserved delivery Git/hash pins, '+str(len(results))+' complete green Go streams and separate named RED controls')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
