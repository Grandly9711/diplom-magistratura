#!/usr/bin/env python3
"""Compile a CLI exit-policy removal and require the named CI-success oracle.

Uses an existing public-only case at its explicit historical AsOf, with no
producer or private material. Original worktree is unchanged; build errors and
invalid proof are never counted as a semantic detection.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('offline_exit_oracle',ROOT/'conformance/outcomeverify/check.py')
profile=importlib.util.module_from_spec(spec);spec.loader.exec_module(profile)
def digest(b):return 'sha256:'+hashlib.sha256(b).hexdigest()


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--public',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);public=args.public.resolve();report=dict(passed=False)
 image=json.loads(subprocess.check_output(['docker','image','inspect','golang:latest']))[0]['Id'];path='cmd/aprime-outcome-verify/main.go';original=(ROOT/path).read_bytes();assert original.count(b'os.Exit(3)')==1;changed=original.replace(b'os.Exit(3)',b'os.Exit(0)',1);(out/'main.go.snapshot').write_bytes(changed)
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-outcome-offline-cli-mutant-') as tmp:
   tmp=Path(tmp);source=tmp/'source';source.mkdir();binary=tmp/'binary';binary.mkdir();shutil.copytree(ROOT/'internal',source/'internal');(source/'cmd/aprime-outcome-verify').mkdir(parents=True);(source/path).write_bytes(changed)
   for name in ('go.mod','go.sum'):shutil.copyfile(ROOT/name,source/name)
   command=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--tmpfs','/tmp:rw,exec,nosuid,nodev,mode=1777','--mount',f'type=bind,src={source},dst=/src,readonly','--mount',f'type=bind,src={binary},dst=/bin-out','--mount','type=bind,src=/tmp/aprime-pg-modcache,dst=/modules,readonly','--mount','type=bind,src=/tmp/diplom-go-cache,dst=/cache','--workdir','/src']
   for env in ('GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','GOMAXPROCS=4','GOFLAGS=-p=4','CGO_ENABLED=0'):command+=['-e',env]
   command+=[image,'go','build','-buildvcs=false','-trimpath','-o','/bin-out/aprime-outcome-verify','./cmd/aprime-outcome-verify'];run=subprocess.run(command,capture_output=True,text=True,timeout=180);report['build']=dict(command=command,exitCode=run.returncode,stdout=run.stdout,stderr=run.stderr);assert run.returncode==0,'CLI mutant build failed, not a semantic RED'
   cmd=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--mount',f'type=bind,src={binary},dst=/binary,readonly','--mount',f'type=bind,src={public},dst=/public,readonly',image,'/binary/aprime-outcome-verify','/public/valid-config.json','/public/valid-expected.json','/public/valid-envelope.json'];run=subprocess.run(cmd,capture_output=True,text=True,timeout=25);report['process']=dict(command=cmd,exitCode=run.returncode,stdout=run.stdout,stderr=run.stderr)
   assert run.returncode==0 and json.loads(run.stdout)['CISuccess'] is False and json.loads(run.stdout)['Verdict']=='reconciled_absent','mutant did not reach actual valid offline absence'
   try:profile.require_valid_absence_exit(report['process'])
   except profile.CISuccessAccepted as error:report.update(passed=True,oracle=str(error))
   else:raise AssertionError('CI exit mutant did not fail named oracle')
   report.update(image=image,path=path,sourceDigest=digest(original),mutantDigest=digest(changed),binaryDigest=digest((binary/'aprime-outcome-verify').read_bytes()),publicDigests={str(p.relative_to(public)):digest(p.read_bytes()) for p in public.iterdir() if p.is_file()})
 finally:(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
 print('DETECTED: '+report['oracle'],flush=True)


if __name__=='__main__':main()
