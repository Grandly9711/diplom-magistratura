#!/usr/bin/env python3
"""Qualify a real Jenkins controller/agent build with separate API capabilities.

The owned Cilium stand has no ambient user-cluster access. Its operator provisions
fresh storage and private temporary credentials; the untrusted build receives
only a disposable Jenkins agent connection. A failed build, API check, source
pin or mandatory cleanup makes the command fail. Network probes are a separate
qualification and are never inferred from a successful build.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import time


def load(name):
    spec = importlib.util.spec_from_file_location('jenkins_live_'+name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


stand_module, scope, images, runtime = (load(n) for n in ('stand', 'scope', 'images', 'runtime'))
ROOT, require = stand_module.ROOT, stand_module.require


def qualify(stand, report):
    fixture_images = {'agent':images.load_owned(stand, 'aprime-jenkins-agent:20261109-network-v1',
        'sha256:52450c8360fe3e033bda8d3435f020df2e5cabbd9160c8677f02477df1466965'),
        'probe':images.load_owned(stand, 'aprime-jenkins-probe:20261109',
        'sha256:817846c233fa4d4ed79808fd36a096d0013dd37f4d16e55f70716ee4afdf41be')}
    api = scope.api_module.API(stand, report)
    scope.controller_boundary(stand, api, report)
    scope.prepare_capabilities(stand, fixture_images, report)
    stand.kube('create', '-f', '-', data=json.dumps(scope.profiles.target_deployment(fixture_images['probe'])))
    launcher, valid = scope.launcher_admission(stand, api, fixture_images, report)
    scope.admission_control(stand, api, launcher, valid, report)
    scope.deployer_boundary(stand, api, fixture_images['probe'], report)
    stand.load_published_image(stand_module.LOCK['oci'][2])
    controller = runtime.Controller(stand, report)
    try:
        report['stage'] = 'real-controller-startup'
        controller.start()
        scope.job_authority(api, api.enroll('jenkins-build', 'ci-build'), controller.pod)
        stand.kube('apply', '-f', str(ROOT/'k8s/jenkins/network-policy.yaml'))
        report['stage'] = 'real-isolated-jenkins-build'
        controller.build(api, launcher, fixture_images['agent'])
        report['ciliumPolicyState'] = json.loads(stand.kube('-n', 'kube-system', 'exec', 'daemonset/cilium', '--', 'cilium-dbg', 'policy', 'get', '-o', 'json'))
        report['ciliumEndpointState'] = json.loads(stand.kube('-n', 'kube-system', 'exec', 'daemonset/cilium', '--', 'cilium-dbg', 'endpoint', 'list', '-o', 'json'))
    except Exception:
        controller.diagnostics()
        raise
    finally:
        controller.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--kind', type=Path, required=True)
    parser.add_argument('--kubectl', type=Path, required=True)
    parser.add_argument('--kind-subnet', required=True)
    parser.add_argument('--cilium-manifest', type=Path, required=True)
    parser.add_argument('--oci-directory', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve();output.mkdir(parents=True, exist_ok=False)
    def pins():
        paths = [p for root in (Path(__file__).parent, ROOT/'k8s/jenkins') for p in root.rglob('*')
                 if p.is_file() and '__pycache__' not in p.parts]
        paths += [ROOT/'conformance/observation/kind_stand.py', ROOT/'scripts/ci-isolated-build.sh',
                  args.cilium_manifest.resolve(), args.kind.resolve(), args.kubectl.resolve()]
        return {str(p.resolve()):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}
    report = {'passed':False, 'cleanup':False, 'stage':'preparation', 'sourceDigests':pins(),
              'jenkinsBuild':'NOT TESTED', 'networkPolicyEnforcement':'NOT TESTED'}
    started = time.monotonic()
    try:
        directory = ROOT/'tmp/security-runs';directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(directory.stat().st_mode & 0o777 == 0o700, 'private run directory required')
        with tempfile.TemporaryDirectory(prefix='jenkins-runtime-', dir=directory) as tmp:
            stand = stand_module.Stand(Path(tmp)/'cluster'/'kind', args.kind, args.kubectl, args.kind_subnet, args.cilium_manifest, args.oci_directory)
            try:
                report['stage'] = 'cni-bootstrap';stand.up()
                report['stage'] = 'capability-probes';qualify(stand, report)
                report['passed'] = True
            finally:
                if not report['passed']:stand.diagnostics()
                try:stand.close()
                finally:report.update(cleanup=stand.report.get('cleaned') is True, stand=stand.report)
    except Exception as error:
        report.update(passed=False, errorType=type(error).__name__)
        # RuntimeError diagnostics are generated by our oracles, not arbitrary
        # HTTP bodies. Do not serialize exception text containing private data.
    report['sourcesUnchanged'] = report['sourceDigests'] == pins()
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    report['seconds'] = time.monotonic()-started
    (output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print('PASS: real isolated Jenkins build, scoped API controls and cleanup' if report['passed'] else 'FAIL: Jenkins runtime/API or cleanup failed')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
