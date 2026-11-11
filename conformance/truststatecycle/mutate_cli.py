#!/usr/bin/env python3
"""Compiled bounded v2 worker CLI refusals: GREEN ->named RED ->restored GREEN.

Only copied command error exits change. Network-none malformed-config probes
have public inputs, no root key, credential, floor, feed or production capability.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
ROOT=Path(__file__).resolve().parents[2]
GO='sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'
def digest(b):return 'sha256:'+hashlib.sha256(b).hexdigest()
def require(ok,message):
 if not ok:raise RuntimeError(message)
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);out=parser.parse_args().output.resolve();out.mkdir(parents=True,exist_ok=False)
 def pins():
  return{str(p.relative_to(ROOT)):digest(p.read_bytes())for name in ['internal','cmd']for p in sorted((ROOT/name).rglob('*.go'))}|{name:digest((ROOT/name).read_bytes())for name in ['go.mod','go.sum']}|{str(Path(__file__).resolve().relative_to(ROOT)):digest(Path(__file__).read_bytes())}
 report=dict(passed=False,cleanup=False,sourceDigests=pins(),phases=[])
 try:
  with tempfile.TemporaryDirectory(prefix='pod-state-cli-',dir=ROOT/'tmp/security-runs')as tmp:
   folder=Path(tmp);source=folder/'src';source.mkdir();binary=folder/'binary';binary.mkdir();inputs=folder/'inputs';inputs.mkdir();(inputs/'config.json').write_text('{"Version":"wrong-profile"}\n')
   for name in ['internal','cmd']:shutil.copytree(ROOT/name,source/name)
   for name in ['go.mod','go.sum']:shutil.copyfile(ROOT/name,source/name)
   common=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--tmpfs','/tmp:rw,exec,mode=1777']
   build=common+['--mount',f'type=bind,src={source},dst=/src,readonly','--mount',f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly','--mount',f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache','--mount',f'type=bind,src={binary},dst=/binary','--workdir','/src']
   for env in ['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0']:build+=['--env',env]
   for target in ['publish-until','follow']:
    name='aprime-pod-trust-state-'+target;path=source/'cmd'/name/'main.go';original=path.read_bytes();anchor=b'os.Exit(1)';require(original.count(anchor)==1,'ambiguous CLI error exit');changed=original.replace(anchor,b'return',1);(out/(target+'-mutant.go.snapshot')).write_bytes(changed)
    for phase,content in [('green',original),('red',changed),('restored',original)]:
     path.write_bytes(content);cmd=build+[GO,'go','build','-buildvcs=false','-trimpath','-o','/binary/'+name,'./cmd/'+name];p=subprocess.run(cmd,capture_output=True,text=True,timeout=180);require(p.returncode==0,'CLI mutant build failure')
     runtime=common+['--mount',f'type=bind,src={binary},dst=/binary,readonly','--mount',f'type=bind,src={inputs},dst=/input,readonly',GO,'/binary/'+name,'/input/config.json']+(['observation_witness']if target=='follow'else[])
     r=subprocess.run(runtime,capture_output=True,text=True,timeout=20);record=dict(name=phase+'-'+target,buildCommand=cmd,buildExit=p.returncode,command=runtime,exit=r.returncode,stdout=r.stdout,stderr=r.stderr,binaryDigest=digest((binary/name).read_bytes()));report['phases'].append(record)
     require(r.returncode==(0 if phase=='red'else 1)and not r.stdout and bool(r.stderr),'CLI refusal oracle failed')
     if phase=='red':record.update(detected=True,diagnostic='v2-'+target+'-failed-config-promoted-to-admin-success')
    require(report['phases'][-3]['binaryDigest']==report['phases'][-1]['binaryDigest']!=report['phases'][-2]['binaryDigest'],'CLI restore binary mismatch')
  report.update(passed=True,cleanup=True)
 except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
 report['sourcesUnchanged']=report['sourceDigests']==pins();report['passed']=report['passed']is True and report['cleanup']is True and report['sourcesUnchanged'];(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS: two compiled bounded administrative CLI exit controls'if report['passed']else'FAIL: CLI exit control');return 0 if report['passed']else 1
if __name__=='__main__':raise SystemExit(main())
