#!/usr/bin/env python3
"""Check the prepared CNI bootstrap tuple on an owned node, then remove it.

Readiness is not NetworkPolicy proof. No CI, agent-connection or deploy token
is enrolled here. Unknown bootstrap or mandatory cleanup errors return failure.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import time

spec = importlib.util.spec_from_file_location('owned_jenkins_cni', Path(__file__).with_name('stand.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--kind', type=Path, required=True)
    parser.add_argument('--kubectl', type=Path, required=True)
    parser.add_argument('--kind-subnet', required=True)
    parser.add_argument('--cilium-manifest', type=Path, required=True)
    parser.add_argument('--oci-directory', type=Path, required=True)
    parser.add_argument('--temporary-root', type=Path, default=module.ROOT/'tmp/security-runs')
    args = parser.parse_args()
    output = args.output.resolve();output.mkdir(parents=True, exist_ok=False)
    report = {'passed':False, 'cleanup':False, 'networkPolicyEnforcement':'NOT TESTED', 'stage':'preparation'}
    started = time.monotonic()
    paths = [Path(__file__), Path(__file__).with_name('stand.py'), Path(__file__).with_name('preparation.json'),
             module.ROOT/'conformance/observation/kind_stand.py', args.cilium_manifest.resolve(),
             args.kind.resolve(), args.kubectl.resolve()]
    report['sourceDigests'] = {str(p):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    try:
        temporary_root = args.temporary_root.resolve()
        temporary_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if temporary_root.stat().st_mode & 0o777 != 0o700:
            raise RuntimeError('private temporary root must be 0700')
        with tempfile.TemporaryDirectory(prefix='aprime-jenkins-bootstrap-', dir=temporary_root) as tmp:
            stand = module.Stand(Path(tmp)/'cluster'/'kind', args.kind, args.kubectl, args.kind_subnet, args.cilium_manifest, args.oci_directory)
            try:
                report['stage'] = 'cni-bootstrap'
                stand.up()
                report['passed'] = True
            finally:
                if report['passed'] is not True:
                    stand.diagnostics()
                try:
                    stand.close()
                finally:
                    report.update(cleanup=stand.report.get('cleaned') is True, stand=stand.report)
    except Exception as error:
        report.update(passed=False, errorType=type(error).__name__)
    report['sourcesUnchanged'] = report['sourceDigests'] == {str(p):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    report['seconds'] = time.monotonic()-started
    (output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print('PASS: owned Cilium bootstrap readiness and cleanup; NetworkPolicy not yet qualified' if report['passed'] else
          'FAIL: Cilium bootstrap or mandatory cleanup failed', flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
