#!/usr/bin/env python3
"""Prove unchanged v1 accepts its old body and refuses the proposed v2 body.

Only an isolated source copy gets the fixture test. This command never edits the
production codec or enables a profile, and requires a real successful Go test;
compile/setup failures return nonzero. The public cache grants no authority.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
IMAGE='sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    v1=(HERE/'v1-body.example.json').read_bytes();v2=(HERE/'v2-body.example.json').read_bytes();old=json.loads(v1)
    c=old['spec']['template']['spec']['containers'][0];meta=old['metadata'];annotation,owner=next(iter(meta['annotations'].items()))
    literal=lambda s:json.dumps(s)
    source='package executorcodec\nimport("testing"; "pipeline-tool/internal/aprime/application/executor")\n'+\
      'func TestProposedBodyRequiresExplicitVersion(t *testing.T){\n w:=executor.Wire{Namespace:'+literal(meta['namespace'])+',Name:'+literal(meta['name'])+\
      ',Container:'+literal(c['name'])+',ArtifactDigest:'+literal(c['image'].split('@')[1])+',OwnerRef:'+literal(owner)+',OwnerAnnotation:'+literal(annotation)+\
      ',Body:[]byte('+literal(v1.decode())+')}\n if err:=ValidateCreate(w);err!=nil{t.Fatal("v1 positive refused",err)}\n'+\
      'w.Body=[]byte('+literal(v2.decode())+')\n if ValidateCreate(w)==nil{t.Fatal("v2 silently entered v1")}\n}\n'
    report={'passed':False,'cleanup':False};temporary=ROOT/'tmp/security-runs'
    try:
        if temporary.stat().st_mode&0o777!=0o700:raise RuntimeError('private temporary root required')
        with tempfile.TemporaryDirectory(prefix='candidate-v1-',dir=temporary) as tmp:
            p=Path(tmp);shutil.copytree(ROOT/'internal',p/'internal')
            for name in ('go.mod','go.sum'):shutil.copyfile(ROOT/name,p/name)
            (p/'internal/aprime/adapters/executorcodec/proposal_compat_test.go').write_text(source)
            command=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--user',f'{os.getuid()}:{os.getgid()}',
                '--tmpfs','/tmp:rw,exec,mode=1777','--mount',f'type=bind,src={p},dst=/src,readonly',
                '--mount',f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly',
                '--mount',f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache','--workdir','/src']
            for value in ('GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache'):command+=['--env',value]
            command += [IMAGE,'go','test','-race','-json','-count=1','-run','^TestProposedBodyRequiresExplicitVersion$','./internal/aprime/adapters/executorcodec']
            result=subprocess.run(command,capture_output=True,text=True,timeout=60)
            (out/'go.jsonl').write_text(result.stdout);(out/'go.stderr').write_text(result.stderr)
            events=[json.loads(line) for line in result.stdout.splitlines()]
            if result.returncode!=0 or not any(e['Action']=='pass' and e.get('Test')=='TestProposedBodyRequiresExplicitVersion' for e in events) or any(e['Action']=='fail' for e in events):raise RuntimeError('v1 compatibility proof failed')
            report.update(command=command,exit=result.returncode,testSourceDigest='sha256:'+hashlib.sha256(source.encode()).hexdigest())
        report.update(passed=True,cleanup=True,unchangedV1AcceptsV1=True,unchangedV1RefusesV2=True)
    except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: unchanged v1 accepts old body and refuses proposed v2' if report['passed'] else 'FAIL: v1 compatibility probe')
    return 0 if report['passed'] and report['cleanup'] else 1


if __name__=='__main__':raise SystemExit(main())
