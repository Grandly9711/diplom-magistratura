#!/usr/bin/env python3
"""Evaluate NeGNU SHUE health with the Argo CD CLI and disposable API captures. No cluster credentials."""
import argparse
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def cases(folder):
    """Only a current observation for this release and this CR may appear healthy."""
    for phase in ('Progressing', 'Degraded'):
        yield phase, json.loads((folder / (phase+'.json')).read_text()), phase
    current = json.loads((folder/'Verified.json').read_text())
    # The CLI replays the UI projection independently of the actual signing clock.
    current['status']['validUntil'] = int(time.time())+60
    yield 'verified', current, 'Healthy'
    for field, value in [('observedGeneration', 0), ('requestUID', 'other'), ('release', 'other'),
                         ('envelope', ''), ('validUntil', 1)]:
        obj = copy.deepcopy(current)
        obj['status'][field] = value
        yield field, obj, 'Progressing'
    del current['status']
    yield 'no observation', current, 'Progressing'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshots', type=Path, required=True)
    parser.add_argument('--argocd', type=Path, required=True)
    args = parser.parse_args()
    binary = args.argocd.resolve()
    source = (ROOT/'k8s/argocd/negnu/health.lua').read_text()
    ok = True
    with tempfile.TemporaryDirectory() as folder:
        d = Path(folder)
        env = dict(PATH=os.defpath, HOME=folder, TMPDIR=folder, ARGOCD_CONFIG_DIR=folder, KUBECONFIG=str(d/'empty'))
        (d/'empty').write_text(json.dumps(dict(apiVersion='v1', kind='Config')))
        for name, kind, data in [('argocd-cm', 'ConfigMap', {
            'resource.customizations.useOpenLibs.verify.negnu.io_DeploymentVerification': 'true',
            'resource.customizations.health.verify.negnu.io_DeploymentVerification': source}), ('argocd-secret', 'Secret', {})]:
            (d/name).write_text(json.dumps(dict(apiVersion='v1', kind=kind, metadata=dict(name=name, namespace='argocd'), data=data)))
        for name, obj, expected in cases(args.snapshots):
            (d/'request.json').write_text(json.dumps(obj))
            p = subprocess.run([binary, 'admin', 'settings', 'resource-overrides', 'health', 'request.json',
                                '--argocd-cm-path', 'argocd-cm', '--argocd-secret-path', 'argocd-secret'],
                               cwd=d, env=env, capture_output=True, text=True, timeout=15)
            observed = [line[8:] for line in p.stdout.splitlines() if line.startswith('STATUS: ')]
            passed = p.returncode == 0 and observed == [expected]
            print(json.dumps(dict(case=name, expected=expected, observed=observed, passed=passed)))
            if p.returncode:
                print(p.stderr[:400])
            ok = ok and passed
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
