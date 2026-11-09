#!/usr/bin/env python3
"""Exercise a proposal-only hardened Pod with signed client and direct API probes.

Only a fresh owned Cilium stand is used. The candidate gets a distinct namespace,
policy names, explicit Mutate SA and credential-free app SA. No production v1
codec, signed type or dispatch is extended; acceptance still belongs to the owner.
"""
import argparse
import base64
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
GO='sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'
IMAGE='sha256:e7d8f92bf1981be8e7affdf3818be610c3cd403819bc4fbacefa0961900758a7'


def load(name):
    spec=importlib.util.spec_from_file_location('proposal_live_'+name,ROOT/'conformance/jenkinsisolation'/(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


owned,images,api_module,profiles=(load(n) for n in ('stand','images','api','profiles'))
require=owned.require


def policies():
    """Copy qualified security predicates into explicitly different candidate policy.

    This experiment does not change the legacy reference policy or promise full
    signed-profile admission. The actual A-prime v2 PEP/attested prerequisites
    and complete default-aware server schema remain future implementation gates.
    """
    source=json.loads((ROOT/'k8s/jenkins/admission.json').read_text())['items'];items=[]
    for item in source:
        if not item['metadata']['name'].startswith('ci-target-'):continue
        item=copy.deepcopy(item);old=item['metadata']['name'];new=old.replace('ci-target-','candidate-').replace('-v1','-v2');item['metadata']['name']=new
        if item['kind']=='ValidatingAdmissionPolicyBinding':
            item['spec']['policyName']=new
            item['spec']['matchResources']['namespaceSelector']['matchLabels']={'pipeline-tool.example/candidate-profile':'running-v2'}
            item['spec']['paramRef'].update(name='candidate-policy',namespace='aprime-pod-v2')
        else:
            rules=["(!has(variables.p.volumes) || size(variables.p.volumes) == 0)",
                   "variables.c.imagePullPolicy == 'IfNotPresent' && (!has(variables.c.command) || size(variables.c.command)==0) && (!has(variables.c.args) || size(variables.c.args)==0) && (!has(variables.c.env) || size(variables.c.env)==0) && (!has(variables.c.envFrom) || size(variables.c.envFrom)==0) && (!has(variables.c.volumeMounts) || size(variables.c.volumeMounts)==0)"]
            if 'deployment' in new:
                rules += ["object.metadata.annotations == {'example.invalid/owner':'candidate-owner'}",
                          "object.spec.strategy.type == 'Recreate' && !has(object.spec.strategy.rollingUpdate)"]
            item['spec']['validations'] += [{'expression':rule,'message':'candidate-v2: exact proposed security profile required','reason':'Forbidden'} for rule in rules]
        items.append(item)
    require(len(items)==4,'candidate policy source inventory changed')
    return {'apiVersion':'v1','kind':'List','items':items}


def qualify(stand,out,report):
    image=images.load_owned(stand,'aprime-running-pod-candidate:20261109-v2',IMAGE)
    request_dir=out/'requests'
    command=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--user',f'{os.getuid()}:{os.getgid()}',
        '--tmpfs','/tmp:rw,mode=1777','--mount',f'type=bind,src={HERE},dst=/proposal,readonly','--mount',f'type=bind,src={out},dst=/output',GO,
        'python3','-I','-B','/proposal/probe.py','--image',image,'--output','/output/requests']
    run=subprocess.run(command,capture_output=True,text=True,timeout=30);report['contractProbe']={'command':command,'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr}
    require(run.returncode==0,'correctly signed candidate contract probes failed')
    requests=json.loads((request_dir/'requests.json').read_text());report['contract']=json.loads((request_dir/'report.json').read_text())
    bodies={name:json.loads(base64.b64decode(value['Body'])) for name,value in requests.items()}
    items=[{'apiVersion':'v1','kind':'Namespace','metadata':{'name':'aprime-pod-v2','labels':{
        'pipeline-tool.example/candidate-profile':'running-v2','pod-security.kubernetes.io/enforce':'restricted','pod-security.kubernetes.io/enforce-version':'v1.37'}}},
        {'apiVersion':'v1','kind':'Namespace','metadata':{'name':'other'}}]
    for name in ('app-runtime','foreign','candidate-mutator'):
        items.append({'apiVersion':'v1','kind':'ServiceAccount','metadata':{'name':name,'namespace':'aprime-pod-v2'},'automountServiceAccountToken':False})
    items += [{'apiVersion':'rbac.authorization.k8s.io/v1','kind':'Role','metadata':{'name':'candidate-mutator','namespace':'aprime-pod-v2'},'rules':[
        {'apiGroups':['apps'],'resources':['deployments'],'verbs':['create']},
        {'apiGroups':[''],'resources':['configmaps'],'resourceNames':['candidate-policy'],'verbs':['get']}]},
        {'apiVersion':'rbac.authorization.k8s.io/v1','kind':'RoleBinding','metadata':{'name':'candidate-mutator','namespace':'aprime-pod-v2'},
         'subjects':[{'kind':'ServiceAccount','name':'candidate-mutator','namespace':'aprime-pod-v2'}],
         'roleRef':{'apiGroup':'rbac.authorization.k8s.io','kind':'Role','name':'candidate-mutator'}},
        {'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'candidate-policy','namespace':'aprime-pod-v2'},'data':dict(profiles.TARGET,images=image)},
        {'apiVersion':'v1','kind':'Secret','metadata':{'name':'forbidden','namespace':'aprime-pod-v2'},'stringData':{'password':'public synthetic fixture'}},
        {'apiVersion':'v1','kind':'ResourceQuota','metadata':{'name':'one-candidate','namespace':'aprime-pod-v2'},'spec':{'hard':{'pods':'1'}}},
        {'apiVersion':'networking.k8s.io/v1','kind':'NetworkPolicy','metadata':{'name':'candidate-default-deny','namespace':'aprime-pod-v2'},
         'spec':{'podSelector':{},'policyTypes':['Ingress','Egress'],'ingress':[],'egress':[]}}]
    stand.kube('apply','-f','-',data=json.dumps({'apiVersion':'v1','kind':'List','items':items}))
    policy=policies();(out/'applied-candidate-admission.json').write_text(json.dumps(policy,indent=2)+'\n')
    stand.kube('apply','-f','-',data=json.dumps(policy))
    api=api_module.API(stand,report);actor=api.enroll('aprime-pod-v2','candidate-mutator')
    path='/apis/apps/v1/namespaces/aprime-pod-v2/deployments'
    def barrier(denied):
        deadline=time.monotonic()+5
        while True:
            value=api.request(actor,'candidate-binding-watch-dry-run','POST',path+'?dryRun=All',(201,403),bodies['foreign-serviceaccount'])
            status=report['api'][-1]['status']
            if status==403:require("ValidatingAdmissionPolicy 'candidate-deployment-v2'" in value.get('message',''),'candidate watch failed for another reason')
            if (status==403)==denied:return
            require(time.monotonic()<deadline,'candidate binding watch did not converge');time.sleep(.05)
    barrier(True)
    for name,body in bodies.items():
        if name=='allowed':continue
        target='/apis/apps/v1/namespaces/'+body['metadata']['namespace']+'/deployments'
        api.request(actor,'signed-forbidden-'+name,'POST',target,403,body)
    binding=next(x for x in policy['items'] if x['kind']=='ValidatingAdmissionPolicyBinding' and x['metadata']['name']=='candidate-deployment-v2')
    try:
        stand.kube('delete','validatingadmissionpolicybinding','candidate-deployment-v2');barrier(False)
        try:api.request(actor,'removed-candidate-binding','POST',path,403,bodies['foreign-serviceaccount'])
        except api_module.UnexpectedAuthority as error:report['admissionRemovalRED']={'detected':True,'diagnostic':str(error)}
        else:raise RuntimeError('removed candidate binding did not expose expected API call')
    finally:
        stand.kube('-n','aprime-pod-v2','delete','deployment','app','--ignore-not-found','--wait=true')
        stand.kube('create','-f','-',data=json.dumps(binding))
    barrier(True)
    api.request(actor,'restored-foreign-serviceaccount','POST',path,403,bodies['foreign-serviceaccount'])
    api.request(actor,'allowed-proposed-workload','POST',path,201,bodies['allowed'])
    stand.kube('-n','aprime-pod-v2','rollout','status','deployment/app','--timeout=60s')
    pods=json.loads(stand.kube('-n','aprime-pod-v2','get','pods','-o','json'))['items']
    require(len(pods)==1 and pods[0]['status']['phase']=='Running','one actual candidate Pod required')
    pod=pods[0];report['actualPod']=pod
    report['runtime']=json.loads(stand.kube('-n','aprime-pod-v2','exec',pod['metadata']['name'],'--','/ci-probe','inspect'))
    require(pod['spec']['automountServiceAccountToken'] is False and pod['spec']['serviceAccountName']=='app-runtime' and
        not pod['spec'].get('volumes') and pod['spec']['securityContext']['runAsUser']==10001 and
        pod['spec']['containers'][0]['securityContext']['readOnlyRootFilesystem'] is True,'actual candidate profile differs')
    expected=bodies['allowed']['spec']['template']['spec'];actual=pod['spec']
    require(actual['securityContext']==expected['securityContext'],'actual Pod UID/GID/nonroot/seccomp differs')
    for field in ('name','image','imagePullPolicy','securityContext','resources'):
        require(actual['containers'][0][field]==expected['containers'][0][field],'actual container field differs: '+field)
    report['health']=stand.kube('-n','aprime-pod-v2','exec',pod['metadata']['name'],'--','/ci-probe','fetch','http://127.0.0.1:8080/','200').strip()
    for name in ('candidate-deployment-v2','candidate-pod-v2'):
        value=json.loads(stand.kube('get','validatingadmissionpolicy',name,'-o','json'))
        require(not value.get('status',{}).get('typeChecking',{}).get('expressionWarnings',[]),'candidate CEL type warnings')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','kind','kubectl','cilium-manifest','oci-directory'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--kind-subnet',required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    paths=list(HERE.glob('*.py'))+[HERE/'profile.schema.json',HERE/'running-probe.Dockerfile',ROOT/'k8s/jenkins/admission.json']
    paths += [ROOT/'conformance/jenkinsisolation'/name for name in ('stand.py','api.py','images.py','profiles.py','preparation.json')]
    paths += [ROOT/'conformance/observation/kind_stand.py',args.kind.resolve(),args.kubectl.resolve(),args.cilium_manifest.resolve()]
    pins=lambda:{str(p.resolve()):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    report={'passed':False,'cleanup':False,'candidateOnly':True,'acceptedRuntimeProfile':False,'sourceDigests':pins()};start=time.monotonic()
    try:
        temporary=ROOT/'tmp/security-runs';temporary.mkdir(mode=0o700,parents=True,exist_ok=True)
        require(temporary.stat().st_mode&0o777==0o700,'private run root required')
        with tempfile.TemporaryDirectory(prefix='proposed-pod-v2-',dir=temporary) as tmp:
            stand=owned.Stand(Path(tmp)/'cluster/kind',args.kind,args.kubectl,args.kind_subnet,args.cilium_manifest,args.oci_directory)
            try:stand.up();qualify(stand,out,report);report['passed']=True
            finally:
                try:stand.close()
                finally:report.update(cleanup=stand.report.get('cleaned') is True,stand=stand.report)
    except Exception as error:report.update(passed=False,errorType=type(error).__name__)
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-start
    report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: proposal-only signed client/direct API/running Pod probes' if report['passed'] else 'FAIL: candidate probe or mandatory condition')
    return 0 if report['passed'] is True else 1


if __name__=='__main__':raise SystemExit(main())
