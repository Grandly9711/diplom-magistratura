#!/usr/bin/env python3
"""Require GREEN → semantic expiry RED → restored GREEN in isolated source copies.

Only current copied Go sources are changed. Missing Docker/cache, compilation,
TLS setup, timeout or an unrelated test failure is never an expiry detection.
The user's working tree and historical delivery mutation runner stay untouched.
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
SERVER='internal/aprime/adapters/truststatehttp/server.go'
IMAGE='sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c'


def require(ok,message):
    if not ok:raise RuntimeError(message)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    paths=list((ROOT/'internal').rglob('*'))+list((ROOT/'conformance/observationmatch').rglob('*'))+[ROOT/'go.mod',ROOT/'go.sum',Path(__file__)]
    paths=sorted(p for p in paths if p.is_file() and '__pycache__' not in p.parts)
    pins=lambda:{str(p.relative_to(ROOT)):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    report={'passed':False,'cleanup':False,'sourceDigests':pins(),'phases':[]};temporary=ROOT/'tmp/security-runs'
    original=(ROOT/SERVER).read_text();anchor='if !authenticatedChainCurrent(r.TLS, clock()) {'
    require(original.count(anchor)==2,'ambiguous pre/post expiry guard')
    first=original.replace(anchor,'if false && !authenticatedChainCurrent(r.TLS, clock()) {',1)
    index=original.rindex(anchor);second=original[:index]+original[index:].replace(anchor,'if false && !authenticatedChainCurrent(r.TLS, clock()) {',1)
    ca_anchor='for _, certificate := range chain {';require(original.count(ca_anchor)==1,'ambiguous chain-time loop')
    leaf_only=original.replace(ca_anchor,'for index, certificate := range chain {\n if index > 0 { break }',1)
    mutants=[('before-read',first,'TestDeliveryExpiryPersistentAuthenticatedChain/leaf','expired authenticated chain reached Reader.Read'),
             ('after-read',second,'TestDeliveryExpiryAfterBlockedRead/leaf','authenticated-certificate-time-refusal-missing'),
             ('whole-chain',leaf_only,'TestDeliveryExpiryPersistentAuthenticatedChain/CA','authenticated-certificate-time-refusal-missing')]
    try:
        temporary.mkdir(mode=0o700,parents=True,exist_ok=True)
        require(temporary.stat().st_mode&0o777==0o700,'private temporary root required')
        with tempfile.TemporaryDirectory(prefix='tls-expiry-mutants-',dir=temporary) as tmp:
            source=Path(tmp)/'source';source.mkdir();shutil.copytree(ROOT/'internal',source/'internal')
            shutil.copytree(ROOT/'conformance/observationmatch',source/'conformance/observationmatch')
            for name in ('go.mod','go.sum'):shutil.copyfile(ROOT/name,source/name)
            command=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges',
                '--user',f'{os.getuid()}:{os.getgid()}','--mount',f'type=bind,src={source},dst=/src,readonly',
                '--mount',f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly',
                '--mount',f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache','--tmpfs','/tmp:rw,exec,nosuid,nodev,mode=1777','--workdir','/src']
            for value in ('GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache'):
                command+=['--env',value]
            command += [IMAGE,'go','test','-race','-buildvcs=false','-count=1','-json']
            def run(name,test=None):
                args=command+['-run','^'+test+'$' if test else 'TestDelivery|TestAuthenticatedChain',
                    './conformance/observationmatch','./internal/aprime/adapters/truststatehttp']
                result=subprocess.run(args,capture_output=True,text=True,timeout=90)
                (out/(name+'.jsonl')).write_text(result.stdout);(out/(name+'.stderr')).write_text(result.stderr)
                events=[json.loads(line) for line in result.stdout.splitlines()]
                report['phases'].append({'name':name,'command':args,'exit':result.returncode})
                return result,events
            result,events=run('green')
            require(result.returncode==0 and not any(e['Action']=='fail' for e in events),'initial expiry suite not green')
            for name,changed,test,diagnostic in mutants:
                (source/SERVER).write_text(changed);(out/(name+'.go.snapshot')).write_text(changed)
                try:
                    result,events=run('red-'+name,test)
                    require(result.returncode==1 and diagnostic in result.stdout and any(e['Action']=='fail' and e.get('Test')==test for e in events)
                        and '[build failed]' not in result.stdout,'expiry mutant failed for a nonsemantic reason: '+name)
                    report['phases'][-1].update(detected=True,test=test,diagnostic=diagnostic,
                        mutantDigest='sha256:'+hashlib.sha256(changed.encode()).hexdigest())
                finally:(source/SERVER).write_text(original)
                result,events=run('restored-'+name)
                require(result.returncode==0 and not any(e['Action']=='fail' for e in events),'full expiry suite failed after restoration: '+name)
                print(name+': GREEN → named RED → restored GREEN',flush=True)
        report['cleanup']=True;report['passed']=True
    except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
    report['sourcesUnchanged']=report['sourceDigests']==pins()
    report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged']
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return 0 if report['passed'] is True else 1


if __name__=='__main__':raise SystemExit(main())
