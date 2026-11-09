#!/usr/bin/env python3
"""Qualify API capability/field boundaries before Jenkins job integration.

An owned Cilium node and synthetic identities/objects are used. This does not
claim a running Jenkins build or NetworkPolicy enforcement. Every failure or
mandatory cleanup error returns nonzero; test credentials never enter artifacts.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import time


def load(name):
    spec = importlib.util.spec_from_file_location('jenkins_api_'+name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


stand_module, scope, images = load('stand'), load('scope'), load('images')
ROOT = stand_module.ROOT
require = stand_module.require


def qualify(stand, report):
    fixture_images = {'agent':images.load_owned(stand, 'aprime-jenkins-agent:20261109',
        'sha256:fe7f9444818571e4adbb99aee3dcd281897c2b48730c3b49732b38a776728a32'),
        'probe':images.load_owned(stand, 'aprime-jenkins-probe:20261109',
        'sha256:817846c233fa4d4ed79808fd36a096d0013dd37f4d16e55f70716ee4afdf41be')}
    api = scope.api_module.API(stand, report)
    controller = scope.controller_boundary(stand, api, report)
    scope.prepare_capabilities(stand, fixture_images, report)
    stand.kube('create', '-f', '-', data=json.dumps(scope.profiles.target_deployment(fixture_images['probe'])))
    foreign = scope.profiles.build_pod(fixture_images['agent'], name='foreign-controller')
    foreign['metadata']['namespace'] = 'jenkins';foreign['spec']['serviceAccountName'] = 'jenkins'
    foreign['spec']['containers'][0]['name'] = 'jenkins'
    stand.kube('create', '-f', '-', data=json.dumps(foreign))
    job = api.enroll('jenkins-build', 'ci-build')
    scope.job_authority(api, job, 'foreign-controller')
    actor, valid = scope.launcher_admission(stand, api, fixture_images, report)
    scope.admission_control(stand, api, actor, valid, report)
    scope.deployer_boundary(stand, api, fixture_images['probe'], report)
    report['effectiveControllerRole'] = json.loads(stand.kube('-n', 'jenkins', 'get', 'role', 'jenkins', '-o', 'json'))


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
    paths = list(Path(__file__).parent.glob('*.py'))+[Path(__file__).with_name('preparation.json')]
    paths += list((ROOT/'k8s/jenkins').glob('*'))+[ROOT/'conformance/observation/kind_stand.py', args.cilium_manifest, args.kind, args.kubectl]
    paths = sorted({p.resolve() for p in paths if p.is_file()})
    def pins():return {str(p):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    report = {'passed':False, 'cleanup':False, 'stage':'preparation', 'sourceDigests':pins(),
              'jenkinsBuild':'NOT TESTED', 'networkPolicyEnforcement':'NOT TESTED'}
    started = time.monotonic()
    try:
        directory = ROOT/'tmp/security-runs';directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(directory.stat().st_mode & 0o777 == 0o700, 'private run directory required')
        with tempfile.TemporaryDirectory(prefix='jenkins-api-', dir=directory) as tmp:
            stand = stand_module.Stand(Path(tmp)/'cluster'/'kind', args.kind, args.kubectl, args.kind_subnet, args.cilium_manifest, args.oci_directory)
            try:
                report['stage'] = 'cni-bootstrap';stand.up()
                report['stage'] = 'capability-probes';qualify(stand, report)
                report['passed'] = True
            finally:
                try:stand.close()
                finally:report.update(cleanup=stand.report.get('cleaned') is True, stand=stand.report)
    except Exception as error:
        report.update(passed=False, errorType=type(error).__name__)
    report['sourcesUnchanged'] = report['sourceDigests'] == pins()
    report['passed'] = report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    report['seconds'] = time.monotonic()-started
    (output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print('PASS: scoped API/admission controls and cleanup' if report['passed'] else 'FAIL: scoped API/admission or cleanup failed')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
