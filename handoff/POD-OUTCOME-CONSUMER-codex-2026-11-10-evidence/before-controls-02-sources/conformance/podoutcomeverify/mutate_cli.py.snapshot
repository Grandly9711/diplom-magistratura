#!/usr/bin/env python3
"""Compiled exit-policy controls using public-only network-none invalid v2 inputs."""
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
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--public',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);public=args.public.resolve()
 def pins():return {str(p.relative_to(ROOT)):digest(p.read_bytes())for folder in ['internal','cmd']for p in sorted((ROOT/folder).rglob('*'))if p.is_file()and '__pycache__'not in p.parts}|{n:digest((ROOT/n).read_bytes())for n in ['go.mod','go.sum','conformance/podoutcomeverify/mutate_cli.py']}
 report=dict(passed=False,cleanup=False,sourceDigests=pins(),publicInputs={str(p.relative_to(public)):digest(p.read_bytes())for p in sorted(public.rglob('*'))if p.is_file()},phases=[])
 try:
  with tempfile.TemporaryDirectory(prefix='pod-consumer-cli-',dir=ROOT/'tmp/security-runs')as tmp:
   tmp=Path(tmp);source=tmp/'source';source.mkdir();binary=tmp/'binary';binary.mkdir()
   for n in ['internal','cmd']:shutil.copytree(ROOT/n,source/n)
   for n in ['go.mod','go.sum']:shutil.copyfile(ROOT/n,source/n)
   base=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}']
   for name,command,args2 in [('offline','aprime-pod-outcome-verify',['/public/false-DB-accepted-label-config.json','/public/false-DB-accepted-label-expected.json','/public/false-DB-accepted-label-envelope.json']),('current','aprime-pod-outcome-current',['verify','/public/current-public-invalid.json','/public/valid-expected.json','/public/valid-envelope.json'])]:
    path=source/'cmd'/command/'main.go';original=path.read_text();assert original.count('os.Exit(1)')==1
    def run(phase,mutated=False):
     build=base+['--tmpfs','/tmp:rw,exec,mode=1777','--mount',f'type=bind,src={source},dst=/src,readonly','--mount',f'type=bind,src={binary},dst=/binary','--mount',f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly','--mount',f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache','--workdir','/src']
     for e in ['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0']:build+=['--env',e]
     build+=[GO,'go','build','-buildvcs=false','-trimpath','-o','/binary/'+command,'./cmd/'+command];b=subprocess.run(build,capture_output=True,text=True,timeout=120);assert b.returncode==0,(phase,b.stderr)
     cmd=base+['--mount',f'type=bind,src={binary},dst=/binary,readonly','--mount',f'type=bind,src={public},dst=/public,readonly',GO,'/binary/'+command,*args2];p=subprocess.run(cmd,capture_output=True,text=True,timeout=20);r=dict(name=phase,buildCommand=build,buildExit=b.returncode,command=cmd,exit=p.returncode,stdout=p.stdout,stderr=p.stderr,binaryDigest=digest((binary/command).read_bytes()))
     if mutated:r.update(detected=p.returncode==0 and p.stdout=='',diagnostic='invalid-v2-'+name+'-input-promoted-to-CI-success')
     report['phases'].append(r);assert p.returncode==(0 if mutated else 1) and not p.stdout and p.stderr,(phase,r)
    run('green-'+name);path.write_text(original.replace('os.Exit(1)','os.Exit(0)',1))
    try:run('red-'+name,True)
    finally:path.write_text(original)
    run('restored-'+name)
  report.update(passed=True,cleanup=True)
 except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
 report['sourcesUnchanged']=report['sourceDigests']==pins();report['passed']=report['passed']is True and report['cleanup']is True and report['sourcesUnchanged'];(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS: compiled invalid-v2 CLI exit policies detected/restored' if report['passed']else'FAIL: CLI controls');return 0 if report['passed']else 1
if __name__=='__main__':raise SystemExit(main())
