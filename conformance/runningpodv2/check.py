#!/usr/bin/env python3
"""Qualify native v2 body parsing against actual signed requests and Kubernetes.

Reuse the frozen candidate stand/policies, but require the product Go codec and
actual Go DSSE verification BEFORE issuing a test Mutate identity. This is body/
admission conformance only: current production v2 dispatch stays closed pending
independent signed platform qualification. No user cluster is accepted.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
PROPOSAL=ROOT/'handoff/PROPOSED-RUNNING-POD-v2-2026-11-09'
spec=importlib.util.spec_from_file_location('native_v2_frozen_probe',PROPOSAL/'probe_live.py')
prototype=importlib.util.module_from_spec(spec);spec.loader.exec_module(prototype)
GO=prototype.GO


def require(ok,message):
    if not ok:raise RuntimeError(message)


def qualify(stand,out,report,binary):
    original=prototype.api_module.API
    def verified_api(*args):
        command=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges',
            '--user',f'{os.getuid()}:{os.getgid()}','--mount',f'type=bind,src={binary},dst=/binary,readonly',
            '--mount',f'type=bind,src={out}/requests,dst=/public,readonly',GO,'/binary/native-v2',
            '/public/context.json','/public/fixture-public.pem','/public/requests.json']
        run=subprocess.run(command,capture_output=True,text=True,timeout=30)
        report['nativeClient']={'command':command,'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr}
        require(run.returncode==0 and not run.stderr,'native signed-body check failed before test Mutate identity')
        values=json.loads(run.stdout)
        require(len(values)==17 and all(v['SignatureVerified'] is True and v['BodyAccepted']==(v['Case']=='allowed') for v in values),
                'native signed-body inventory/oracle mismatch')
        return original(*args)
    # The frozen probe creates API only after public signed fixtures are ready;
    # this orchestration hook requires native verification before TokenRequest.
    prototype.api_module.API=verified_api
    try:prototype.qualify(stand,out,report)
    finally:prototype.api_module.API=original


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','kind','kubectl','cilium-manifest','oci-directory'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--kind-subnet',required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    def pins():
        paths=[p for name in ('internal','conformance/runningpodv2') for p in (ROOT/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        paths += [PROPOSAL/name for name in ('probe.py','probe_live.py','profile.schema.json')]
        paths += [ROOT/'conformance/jenkinsisolation'/name for name in ('stand.py','api.py','images.py','profiles.py','preparation.json')]
        paths += [ROOT/'conformance/observation/kind_stand.py',ROOT/'k8s/jenkins/admission.json',ROOT/'go.mod',ROOT/'go.sum',args.kind.resolve(),args.kubectl.resolve(),args.cilium_manifest.resolve()]
        return {str(p.resolve()):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}
    report={'passed':False,'cleanup':False,'sourceDigests':pins(),'v2DispatchEnabled':False,'qualificationAuthority':'NOT IMPLEMENTED'};started=time.monotonic()
    try:
        temporary=ROOT/'tmp/security-runs';temporary.mkdir(mode=0o700,parents=True,exist_ok=True)
        require(temporary.stat().st_mode&0o777==0o700,'private temporary root required')
        with tempfile.TemporaryDirectory(prefix='native-v2-',dir=temporary) as tmp:
            binary=Path(tmp)/'binary';binary.mkdir()
            command=['docker','run','--rm','--pull=never','--network','none','--read-only','--user',f'{os.getuid()}:{os.getgid()}',
                '--tmpfs','/tmp:rw,exec,mode=1777','--mount',f'type=bind,src={ROOT},dst=/src,readonly',
                '--mount',f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly',
                '--mount',f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache','--mount',f'type=bind,src={binary},dst=/output','--workdir','/src']
            for value in ('GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'):command+=['--env',value]
            command += [GO,'go','build','-trimpath','-buildvcs=false','-o','/output/native-v2','./conformance/runningpodv2/fixture']
            run=subprocess.run(command,capture_output=True,text=True,timeout=90);report['build']={'command':command,'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr}
            require(run.returncode==0,'native fixture build failed')
            report['nativeBinaryDigest']='sha256:'+hashlib.sha256((binary/'native-v2').read_bytes()).hexdigest()
            stand=prototype.owned.Stand(Path(tmp)/'cluster/kind',args.kind,args.kubectl,args.kind_subnet,args.cilium_manifest,args.oci_directory)
            try:stand.up();qualify(stand,out,report,binary);report['passed']=True
            finally:
                try:stand.close()
                finally:report.update(cleanup=stand.report.get('cleaned') is True,stand=stand.report)
    except Exception as error:report.update(passed=False,errorType=type(error).__name__)
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['seconds']=time.monotonic()-started
    report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: native v2 codec/DSSE/direct API/running Pod; dispatch remains closed' if report['passed'] else 'FAIL: native v2 body conformance or mandatory condition')
    return 0 if report['passed'] is True else 1


if __name__=='__main__':raise SystemExit(main())
