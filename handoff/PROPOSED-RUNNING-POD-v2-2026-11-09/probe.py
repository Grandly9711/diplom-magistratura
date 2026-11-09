#!/usr/bin/env python3
"""Exercise a proposed v2 contract with actually signed allowed/forbidden bodies.

Run only as a standalone Docker/OpenSSL proposal probe. This is not imported by
the application or accepted dispatch path. The test authority is ephemeral, its
public key is independently supplied to verification, and every forbidden policy
fixture has a valid signature. No v1 parser/bytes/schema is changed.
"""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
PROFILE='aprime/deployment-template-bytes/v2'
PAYLOAD_TYPE='application/vnd.aprime.proposed-running-pod.v2+json'


class Refused(ValueError):pass


def require(ok,message):
    if not ok:raise Refused(message)


def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def digest(data):return 'sha256:'+hashlib.sha256(data).hexdigest()
def pae(payload):return b'DSSEv1 '+str(len(PAYLOAD_TYPE)).encode()+b' '+PAYLOAD_TYPE.encode()+b' '+str(len(payload)).encode()+b' '+payload


def decode(data):
    """Reject duplicate keys/nonfinite numbers; no tolerant JSON normalization."""
    if isinstance(data,bytes):
        try:data=data.decode('utf-8')
        except UnicodeError as error:raise Refused('non-UTF8 JSON') from error
    require(not data.startswith('\ufeff'),'JSON BOM')
    def pairs(items):
        value={}
        for key,item in items:
            require(key not in value,'duplicate JSON field');value[key]=item
        return value
    def constant(_):raise Refused('nonfinite JSON number')
    try:return json.loads(data,object_pairs_hook=pairs,parse_constant=constant)
    except (ValueError,UnicodeError) as error:raise Refused('invalid closed JSON') from error


def schema_check(value,schema,root,path='$'):
    """Interpret only the explicit standard schema subset used by this proposal.

    A future runtime must use a qualified parser/codec, not this experiment's
    generic recursive interpreter. The portable schema is the review artifact.
    """
    if '$ref' in schema:
        require(schema['$ref'].startswith('#/$defs/'),'unknown schema reference')
        return schema_check(value,root['$defs'][schema['$ref'].split('/')[-1]],root,path)
    types={'object':dict,'array':list,'string':str,'integer':int,'boolean':bool}
    require(type(value) is types[schema['type']],'type: '+path)
    if 'const' in schema:require(value==schema['const'],'const: '+path)
    if type(value) is dict:
        require(set(schema.get('required',[]))<=value.keys(),'missing field: '+path)
        require(len(value)>=schema.get('minProperties',0) and len(value)<=schema.get('maxProperties',1000000),'object bound: '+path)
        for key,item in value.items():
            rule=schema.get('properties',{}).get(key,schema.get('additionalProperties',True))
            require(rule is not False,'unsupported field: '+path+'.'+key)
            if type(rule) is dict:schema_check(item,rule,root,path+'.'+key)
    if type(value) is list:
        require(len(value)>=schema.get('minItems',0) and len(value)<=schema.get('maxItems',1000000),'array bound: '+path)
        for index,item in enumerate(value):schema_check(item,schema['items'],root,path+'['+str(index)+']')
    if type(value) is str:
        require(len(value)>=schema.get('minLength',0) and len(value)<=schema.get('maxLength',1000000),'string bound: '+path)
        if 'pattern' in schema:require(re.fullmatch(schema['pattern'],value) is not None,'pattern: '+path)


def body(context):
    return {'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':context['name'],'namespace':context['namespace'],
        'annotations':{context['ownerAnnotation']:context['ownerRef']}},'spec':{'replicas':1,'strategy':{'type':'Recreate'},
        'selector':{'matchLabels':{'app':context['name']}},'template':{'metadata':{'labels':{'app':context['name']}},'spec':{
            'serviceAccountName':'app-runtime','automountServiceAccountToken':False,
            'securityContext':{'runAsNonRoot':True,'runAsUser':10001,'runAsGroup':10001,'seccompProfile':{'type':'RuntimeDefault'}},
            'containers':[{'name':context['container'],'image':context['image'],'imagePullPolicy':'IfNotPresent',
                'securityContext':{'runAsNonRoot':True,'runAsUser':10001,'runAsGroup':10001,'allowPrivilegeEscalation':False,
                    'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}},
                'resources':{'requests':{'cpu':'10m','memory':'16Mi','ephemeral-storage':'16Mi'},
                             'limits':{'cpu':'100m','memory':'64Mi','ephemeral-storage':'64Mi'}}}]}}}}


def mutations(valid):
    result=[]
    def add(name,change):
        value=copy.deepcopy(valid);change(value);result.append((name,value))
    pod=lambda b:b['spec']['template']['spec']
    container=lambda b:pod(b)['containers'][0]
    add('token-mount',lambda b:pod(b).update(automountServiceAccountToken=True))
    add('foreign-serviceaccount',lambda b:pod(b).update(serviceAccountName='foreign'))
    add('root-uid',lambda b:pod(b)['securityContext'].update(runAsUser=0))
    add('privileged',lambda b:container(b)['securityContext'].update(privileged=True,allowPrivilegeEscalation=True))
    add('hostpath',lambda b:pod(b).update(volumes=[{'name':'host','hostPath':{'path':'/'}}]))
    for field in ('hostNetwork','hostPID','hostIPC'):add(field,lambda b,field=field:pod(b).update({field:True}))
    add('extra-capability',lambda b:container(b)['securityContext']['capabilities'].update(add=['NET_ADMIN']))
    add('secret-volume',lambda b:pod(b).update(volumes=[{'name':'bad','secret':{'secretName':'forbidden'}}]))
    add('secret-env',lambda b:container(b).update(env=[{'name':'BAD','valueFrom':{'secretKeyRef':{'name':'forbidden','key':'password'}}}]))
    add('unregistered-image',lambda b:container(b).update(image='example.invalid/other@sha256:'+'2'*64))
    add('resource-limit',lambda b:container(b)['resources']['limits'].update(memory='1Gi'))
    add('replica-limit',lambda b:b['spec'].update(replicas=2))
    add('foreign-name',lambda b:b['metadata'].update(name='other'))
    add('foreign-namespace',lambda b:b['metadata'].update(namespace='other'))
    return result


def openssl(arguments):
    return subprocess.run(['openssl',*arguments],capture_output=True)


def verify_signature(request,public,temporary):
    """Authenticate exact PAE with the separately retained fixture public key."""
    envelope=decode(base64.b64decode(request['Envelope'],validate=True))
    require(set(envelope)=={'payloadType','payload','signatures'} and envelope['payloadType']==PAYLOAD_TYPE and len(envelope['signatures'])==1,'closed DSSE profile')
    payload=base64.b64decode(envelope['payload'],validate=True)
    signature=base64.b64decode(envelope['signatures'][0]['sig'],validate=True)
    (temporary/'pae').write_bytes(pae(payload));(temporary/'signature').write_bytes(signature)
    result=openssl(['pkeyutl','-verify','-pubin','-inkey',str(public),'-rawin','-in',str(temporary/'pae'),'-sigfile',str(temporary/'signature')])
    require(result.returncode==0,'actual signature refused')
    return decode(payload)


def validate(request,context,schema,public,temporary):
    signed=verify_signature(request,public,temporary)
    raw=base64.b64decode(request['Body'],validate=True);value=decode(raw)
    require(0<len(raw)<=1048576,'bounded wire body')
    require(signed=={'profile':PROFILE,'schemaDigest':context['schemaDigest'],'bodyDigest':digest(raw)},'signed body/profile/schema mismatch')
    schema_check(value,schema,schema)
    require(value['metadata']=={'name':context['name'],'namespace':context['namespace'],'annotations':{context['ownerAnnotation']:context['ownerRef']}},'foreign target/owner')
    spec=value['spec'];pod=spec['template']['spec']
    require(spec['selector']['matchLabels']==spec['template']['metadata']['labels']=={'app':context['name']},'selector/Pod identity mismatch')
    require(pod['containers'][0]['name']==context['container'] and pod['containers'][0]['image']==context['image'],'unregistered artifact/container')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--image',default='example.invalid/public-probe@sha256:'+'1'*64);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    schema=decode((HERE/'profile.schema.json').read_bytes())
    context={'namespace':'aprime-pod-v2','name':'app','container':'app','ownerAnnotation':'example.invalid/owner',
             'ownerRef':'candidate-owner','image':args.image,'schemaDigest':digest((HERE/'profile.schema.json').read_bytes())}
    report={'passed':False,'candidateOnly':True,'acceptedRuntimeProfile':False,'cryptographicallyValidPolicyRefusals':[]}
    with tempfile.TemporaryDirectory(prefix='candidate-v2-keys-') as tmp:
        private=Path(tmp);key=private/'key';public=out/'fixture-public.pem'
        require(openssl(['genpkey','-algorithm','ED25519','-out',str(key)]).returncode==0,'fixture signing setup failed')
        require(openssl(['pkey','-in',str(key),'-pubout','-out',str(public)]).returncode==0,'fixture public key setup failed')
        def sign(value):
            raw=encoded(value);payload=encoded({'profile':PROFILE,'schemaDigest':context['schemaDigest'],'bodyDigest':digest(raw)})
            (private/'pae').write_bytes(pae(payload))
            require(openssl(['pkeyutl','-sign','-inkey',str(key),'-rawin','-in',str(private/'pae'),'-out',str(private/'signature')]).returncode==0,'fixture signing failed')
            envelope={'payloadType':PAYLOAD_TYPE,'payload':base64.b64encode(payload).decode(),'signatures':[{'keyid':'untrusted-hint','sig':base64.b64encode((private/'signature').read_bytes()).decode()}]}
            return {'Body':base64.b64encode(raw).decode(),'Envelope':base64.b64encode(encoded(envelope)).decode()}
        valid=body(context);requests={'allowed':sign(valid)}
        validate(requests['allowed'],context,schema,public,private)
        for name,value in mutations(valid):
            request=sign(value);requests[name]=request
            verify_signature(request,public,private) # Must be true before policy denial.
            try:validate(request,context,schema,public,private)
            except Refused as error:report['cryptographicallyValidPolicyRefusals'].append({'case':name,'reason':str(error)})
            else:raise Refused('candidate-policy-refusal-missing: '+name)
        # Signature corruption is a separate control, not a policy rejection.
        forged=copy.deepcopy(requests['allowed']);envelope=decode(base64.b64decode(forged['Envelope']));signature=bytearray(base64.b64decode(envelope['signatures'][0]['sig']));signature[0]^=1
        envelope['signatures'][0]['sig']=base64.b64encode(signature).decode();forged['Envelope']=base64.b64encode(encoded(envelope)).decode()
        try:verify_signature(forged,public,private)
        except Refused:report['corruptSignatureRefused']=True
        else:raise Refused('corrupt signature accepted')
        mutant=copy.deepcopy(schema);mutant['properties']['spec']['properties']['template']['properties']['spec']['properties']['automountServiceAccountToken'].pop('const')
        validate(requests['token-mount'],context,mutant,public,private)
        report['semanticControl']='removing token opt-out constraint accepts the correctly signed forbidden body; unchanged schema refuses it'
        (out/'requests.json').write_bytes(encoded(requests));(out/'context.json').write_bytes(encoded(context))
        report['passed']=True
    (out/'report.json').write_bytes(encoded(report));print('PASS: proposal-only schema/PAE/signature and16 signed policy refusals')


if __name__=='__main__':main()
