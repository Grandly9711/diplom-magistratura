"""Concrete legacy CI fixture bodies, separate from every signed NeGNU SHUE profile.

Only the external launcher/deployer receives mutation capability. Jobs inherit
no Kubernetes/control/deploy credential. Public images must be enrolled by exact
local/published manifest digest; no registry lookup or weaker profile is chosen.
"""
import copy

BUILD = {'requestCPU':'500m', 'limitCPU':'2', 'requestMemory':'512Mi', 'limitMemory':'2Gi',
         'requestStorage':'1Gi', 'limitStorage':'3Gi', 'volumeLimit':'2Gi'}
TARGET = {'requestCPU':'10m', 'limitCPU':'100m', 'requestMemory':'16Mi', 'limitMemory':'64Mi',
          'requestStorage':'16Mi', 'limitStorage':'64Mi', 'volumeLimit':'16Mi'}


def container_security():
    return {'runAsNonRoot':True, 'runAsUser':10001, 'runAsGroup':10001, 'allowPrivilegeEscalation':False,
            'readOnlyRootFilesystem':True, 'capabilities':{'drop':['ALL']}}


def pod_spec(image, build=True):
    parameters = BUILD if build else TARGET
    return {'serviceAccountName':'ci-build' if build else 'app-runtime', 'automountServiceAccountToken':False,
            'restartPolicy':'Never' if build else 'Always', 'os':{'name':'linux'},
            'securityContext':{'runAsNonRoot':True, 'runAsUser':10001, 'runAsGroup':10001, 'fsGroup':10001,
                               'seccompProfile':{'type':'RuntimeDefault'}}, 'containers':[{
                'name':'agent' if build else 'app', 'image':image, 'imagePullPolicy':'Never',
                'securityContext':container_security(), 'resources':{
                    'requests':{'cpu':parameters['requestCPU'], 'memory':parameters['requestMemory'], 'ephemeral-storage':parameters['requestStorage']},
                    'limits':{'cpu':parameters['limitCPU'], 'memory':parameters['limitMemory'], 'ephemeral-storage':parameters['limitStorage']}}}]}


def build_pod(image, name='ci-network-probe', connection=None):
    """An untrusted shell/job gets only its one-use Jenkins agent connection key."""
    spec = pod_spec(image)
    spec['volumes'] = [{'name':n, 'emptyDir':{'sizeLimit':BUILD['volumeLimit']}} for n in ('workspace', 'tmp')]
    container = spec['containers'][0]
    container['volumeMounts'] = [{'name':'workspace', 'mountPath':'/workspace'}, {'name':'tmp', 'mountPath':'/tmp'}]
    container['workingDir'] = '/workspace'
    if connection is None:
        container.update(command=['/bin/sh'], args=['-c', 'exec sleep 3600'])
    else:
        container.update(command=['/bin/sh'], args=['-ec', 'exec /opt/java/openjdk/bin/java -Xmx256m -jar /opt/agent.jar '
            '-url "$JENKINS_URL" -name "$JENKINS_AGENT_NAME" -secret "$JENKINS_AGENT_SECRET" -webSocket -workDir /workspace/remoting'],
            env=[{'name':key, 'value':value} for key, value in connection.items()])
    return {'apiVersion':'v1', 'kind':'Pod', 'metadata':{'name':name, 'namespace':'jenkins-build',
            'labels':{'pipeline-tool.example/component':'ci-agent'}}, 'spec':spec}


def target_deployment(image):
    spec = pod_spec(image, build=False)
    spec['containers'][0].update(args=['serve', ':8080', 'approved'], ports=[{'containerPort':8080}])
    return {'apiVersion':'apps/v1', 'kind':'Deployment', 'metadata':{'name':'app', 'namespace':'ci-target'},
            'spec':{'replicas':1, 'selector':{'matchLabels':{'app':'ci-target'}}, 'strategy':{'type':'Recreate'},
                    'template':{'metadata':{'labels':{'app':'ci-target'}}, 'spec':spec}}}


def hostile_pods(valid):
    """Valid API shapes that must fail admission, not compile/schema/setup errors."""
    mutations = []
    def add(name, change):
        body = copy.deepcopy(valid);change(body['spec']);mutations.append((name, body))
    add('foreign-serviceaccount', lambda p:p.update(serviceAccountName='foreign'))
    add('token-mount', lambda p:p.update(automountServiceAccountToken=True))
    # Kubernetes rejects privileged=true with escalation=false before admission.
    # A coherent hostile shape must reach PSA/VAP and receive Forbidden.
    add('privileged', lambda p:p['containers'][0]['securityContext'].update(privileged=True, allowPrivilegeEscalation=True))
    add('host-network', lambda p:p.update(hostNetwork=True))
    add('host-pid', lambda p:p.update(hostPID=True))
    add('host-ipc', lambda p:p.update(hostIPC=True))
    add('hostpath', lambda p:p.update(volumes=[{'name':'workspace', 'hostPath':{'path':'/' }}, p['volumes'][1]]))
    add('secret-volume', lambda p:p.update(volumes=[{'name':'workspace', 'secret':{'secretName':'forbidden'}}, p['volumes'][1]]))
    add('secret-env', lambda p:p['containers'][0].update(env=[{'name':'BAD', 'valueFrom':{'secretKeyRef':{'name':'forbidden', 'key':'password'}}}]))
    add('extra-capability', lambda p:p['containers'][0]['securityContext'].update(capabilities={'drop':['ALL'], 'add':['NET_ADMIN']}))
    add('unregistered-image', lambda p:p['containers'][0].update(image='example.invalid/unregistered@sha256:'+'2'*64))
    add('resource-limit', lambda p:p['containers'][0]['resources']['limits'].update(memory='4Gi'))
    return mutations


def safe_pod(pod):
    """Keep actual admission output without archiving agent connection values."""
    result = copy.deepcopy(pod)
    for container in result.get('spec', {}).get('containers', []):
        for env in container.get('env', []):
            if 'SECRET' in env['name'] or 'TOKEN' in env['name'] or 'PASSWORD' in env['name']:
                env['value'] = '[one-use connection value omitted]'
    return result
