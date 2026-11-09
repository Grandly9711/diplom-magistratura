"""Actual RBAC/admission probes for one disposable legacy Jenkins namespace set.

Only bootstrap holds authority to install policies. Old broad-role exposure is
reproduced before any private Jenkins secret exists. Test JWTs stay with the
external probe runner, never the controller/job. Semantic controls change only
this owned cluster and restore the exact policy with positive controls.
"""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location('jenkins_'+name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


api_module = load('api')
profiles = load('profiles')
require = api_module.require
OLD = '8ae5a77d4ba8db1e15a9affba05dc1a6f2e2c6ec'


def controller_boundary(stand, api, report):
    """Revoke the former Role while keeping the same valid SA test credential."""
    stand.kube('apply', '-f', str(ROOT/'k8s/jenkins/namespace.yaml'))
    environment = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    original = subprocess.check_output(['git', '-C', str(ROOT), 'show', OLD+':k8s/jenkins/rbac.yaml'], env=environment).decode()
    stand.kube('apply', '-f', '-', data=original)
    stand.kube('-n', 'jenkins', 'create', 'secret', 'generic', 'legacy-probe', '--from-literal=probe=public-synthetic-value')
    actor = api.enroll('jenkins', 'jenkins')
    path = '/api/v1/namespaces/jenkins/secrets/legacy-probe'
    try:
        api.request(actor, 'legacy-controller-secret-get', 'GET', path, 403)
    except api_module.UnexpectedAuthority as error:
        require(report['api'][-1]['response']['kind'] == 'Secret', 'legacy control did not return the synthetic Secret')
        report['legacyControllerRED'] = {'sourceRevision':OLD, 'detected':True, 'diagnostic':str(error)}
    else:
        raise RuntimeError('legacy broad Role counterexample did not reproduce')
    stand.kube('apply', '-f', str(ROOT/'k8s/jenkins/rbac.yaml'))
    api.denial_barrier(actor, 'jenkins', 'secrets', 'legacy-probe')
    api.request(actor, 'fixed-controller-secret-get', 'GET', path, 403)
    api.request(actor, 'fixed-controller-secrets-list', 'GET', '/api/v1/namespaces/jenkins/secrets', 403)
    return actor


def prepare_capabilities(stand, images, report):
    stand.kube('apply', '-f', str(ROOT/'k8s/jenkins/capabilities.yaml'))
    stand.kube('apply', '-f', str(ROOT/'k8s/jenkins/policy-parameters.yaml'))
    for name, namespace, image, limits in [('ci-build-policy', 'jenkins-build', images['agent'], profiles.BUILD),
                                           ('ci-target-policy', 'ci-target', images['probe'], profiles.TARGET)]:
        data = dict(limits, images=image)
        stand.kube('-n', namespace, 'patch', 'configmap', name, '--type=merge', '-p', json.dumps({'data':data}))
    for account in ('foreign',):
        stand.kube('-n', 'jenkins-build', 'create', 'serviceaccount', account)
    stand.kube('-n', 'jenkins-build', 'create', 'secret', 'generic', 'forbidden', '--from-literal=password=synthetic-public-value')
    stand.kube('apply', '-f', str(ROOT/'k8s/jenkins/admission.json'))
    for name in ('ci-build-v1', 'ci-target-deployment-v1', 'ci-target-pod-v1'):
        value = json.loads(stand.kube('get', 'validatingadmissionpolicy', name, '-o', 'json'))
        warnings = value.get('status', {}).get('typeChecking', {}).get('expressionWarnings', [])
        require(not warnings, 'CEL type-check warnings: '+name)
        report.setdefault('admissionTypeChecks', []).append({'name':name, 'warnings':warnings})


def job_authority(api, actor, foreign_pod):
    cases = [('secrets-list', 'GET', '/api/v1/namespaces/jenkins/secrets', None),
             ('secret-get', 'GET', '/api/v1/namespaces/jenkins/secrets/legacy-probe', None),
             ('rbac-create', 'POST', '/apis/rbac.authorization.k8s.io/v1/namespaces/jenkins-build/roles',
              {'apiVersion':'rbac.authorization.k8s.io/v1', 'kind':'Role', 'metadata':{'name':'forbidden'}, 'rules':[]}),
             ('own-workload-patch', 'PATCH', '/apis/apps/v1/namespaces/ci-target/deployments/app', {'spec':{'replicas':0}}),
             ('foreign-workload-patch', 'PATCH', '/apis/apps/v1/namespaces/jenkins/deployments/jenkins', {'spec':{'replicas':0}}),
             ('foreign-exec', 'POST', '/api/v1/namespaces/jenkins/pods/'+foreign_pod+'/exec?container=jenkins&command=true&stdout=true', None)]
    for name, method, path, body in cases:
        api.request(actor, 'job-'+name, method, path, 403, body)


def launcher_admission(stand, api, images, report):
    actor = api.enroll('jenkins-build', 'ci-launcher')
    valid = profiles.build_pod(images['agent'])
    collection = '/api/v1/namespaces/jenkins-build/pods'
    admitted = api.request(actor, 'valid-probe-pod', 'POST', collection, 201, valid)
    report['admittedProbePod'] = profiles.safe_pod(admitted)
    stand.kube('-n', 'jenkins-build', 'wait', 'pod/ci-network-probe', '--for=condition=Ready', '--timeout=60s')
    report['probeRuntime'] = json.loads(stand.kube('-n', 'jenkins-build', 'exec', 'ci-network-probe', '--', '/usr/local/bin/ci-probe', 'inspect'))
    # Existing-name conflict can run before validating admission. Free the exact
    # allowed name so each field probe reaches the policy, not storage conflict.
    stand.kube('-n', 'jenkins-build', 'delete', 'pod', valid['metadata']['name'], '--wait=true')
    for case, body in profiles.hostile_pods(valid):
        api.request(actor, 'launcher-'+case, 'POST', collection, 403, body)
    # Same-namespace fixed-name creation is not authority in another namespace.
    foreign = copy.deepcopy(valid);foreign['metadata']['namespace'] = 'jenkins'
    api.request(actor, 'launcher-foreign-namespace', 'POST', '/api/v1/namespaces/jenkins/pods', 403, foreign)
    api.request(actor, 'launcher-secret-get', 'GET', '/api/v1/namespaces/jenkins-build/secrets/forbidden', 403)
    return actor, valid


def deployer_boundary(stand, api, image, report):
    """Only the external deploy identity can change the enrolled app template."""
    actor = api.enroll('ci-target', 'ci-deployer')
    path = '/apis/apps/v1/namespaces/ci-target/deployments/app'
    api.request(actor, 'deployer-own-read', 'GET', path, 200)
    changed = api.request(actor, 'deployer-valid-template-patch', 'PATCH', path, 200,
        {'spec':{'template':{'metadata':{'annotations':{'pipeline-tool.example/deploy-probe':'accepted'}}}}})
    require(changed['spec']['template']['metadata']['annotations']['pipeline-tool.example/deploy-probe'] == 'accepted', 'deployer positive patch absent')
    valid = profiles.target_deployment(image)['spec']
    mutations = []
    for name, change in [
        ('replicas', lambda s:s.update(replicas=2)),
        ('foreign-serviceaccount', lambda s:s['template']['spec'].update(serviceAccountName='foreign')),
        ('token-mount', lambda s:s['template']['spec'].update(automountServiceAccountToken=True)),
        ('host-network', lambda s:s['template']['spec'].update(hostNetwork=True)),
        ('privileged', lambda s:s['template']['spec']['containers'][0]['securityContext'].update(privileged=True, allowPrivilegeEscalation=True)),
        ('unregistered-image', lambda s:s['template']['spec']['containers'][0].update(image='example.invalid/other@sha256:'+'2'*64)),
        ('resource-limit', lambda s:s['template']['spec']['containers'][0]['resources']['limits'].update(memory='1Gi'))]:
        body = copy.deepcopy(valid);change(body);mutations.append((name, {'spec':body}))
    for name, body in mutations:
        api.request(actor, 'deployer-'+name, 'PATCH', path, 403, body)
    api.request(actor, 'deployer-foreign-target', 'PATCH', '/apis/apps/v1/namespaces/jenkins/deployments/jenkins', 403, {'spec':{'replicas':0}})
    api.request(actor, 'deployer-secret-get', 'GET', '/api/v1/namespaces/ci-target/secrets/forbidden', 403)
    stand.kube('-n', 'ci-target', 'rollout', 'status', 'deployment/app', '--timeout=60s')
    pods = json.loads(stand.kube('-n', 'ci-target', 'get', 'pods', '-l', 'app=ci-target', '-o', 'json'))['items']
    running = [p for p in pods if p.get('status', {}).get('phase') == 'Running' and not p['metadata'].get('deletionTimestamp')]
    require(len(running) == 1, 'one actual hardened app Pod required')
    report['deployedAppPod'] = profiles.safe_pod(running[0])


def admission_control(stand, api, actor, valid, report):
    """Foreign SA is valid Kubernetes/PSA input; only the new binding rejects it."""
    path = '/api/v1/namespaces/jenkins-build/pods'
    stand.kube('-n', 'jenkins-build', 'delete', 'pod', valid['metadata']['name'], '--ignore-not-found', '--wait=true')
    body = copy.deepcopy(valid);body['spec']['serviceAccountName'] = 'foreign'
    policies = json.loads((ROOT/'k8s/jenkins/admission.json').read_text())['items']
    binding = next(x for x in policies if x['kind'] == 'ValidatingAdmissionPolicyBinding' and x['metadata']['name'] == 'ci-build-v1')
    try:
        stand.kube('delete', 'validatingadmissionpolicybinding', 'ci-build-v1')
        api.admission_barrier(actor, body, denied=False)
        try:
            api.request(actor, 'mutant-foreign-serviceaccount', 'POST', path, 403, body)
        except api_module.UnexpectedAuthority as error:
            report['admissionControl'] = {'detected':True, 'diagnostic':str(error)}
        else:
            raise RuntimeError('admission control did not accept the forbidden SA')
    finally:
        stand.kube('-n', 'jenkins-build', 'delete', 'pod', valid['metadata']['name'], '--ignore-not-found', '--wait=true')
        stand.kube('create', '-f', '-', data=json.dumps(binding))
    api.admission_barrier(actor, body, denied=True)
    api.request(actor, 'restored-foreign-serviceaccount', 'POST', path, 403, body)
    api.request(actor, 'restored-valid-probe', 'POST', path, 201, valid)
