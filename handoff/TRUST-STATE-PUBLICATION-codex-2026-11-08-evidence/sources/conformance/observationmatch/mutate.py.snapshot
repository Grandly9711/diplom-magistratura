#!/usr/bin/env python3
"""Offline semantic removals: require the intended Go assertion, never build errors."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
CODEC='internal/aprime/adapters/observationprojection/compare.go'
APP='internal/aprime/application/observationmatch/service.go'
UNIT='TestForeignStaleOrAmbiguousEvidenceRefuses/'
MUTANTS=[
 ('signature','internal/aprime/adapters/dsse/envelope.go','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) || len(signature)==ed25519.SignatureSize {',UNIT+'signature','foreign/stale/ambiguous evidence accepted: signature'),
 ('response-digest',CODEC,'digest(body) != s.ResponseDigest','false && digest(body) != s.ResponseDigest',UNIT+'body','foreign/stale/ambiguous evidence accepted: body'),
 ('template-digest',CODEC,'digest(e.Template) != e.TemplateDigest','false && digest(e.Template) != e.TemplateDigest',UNIT+'template','foreign/stale/ambiguous evidence accepted: template'),
 ('signed-metadata',CODEC,'decoded.UID != s.UID','false && decoded.UID != s.UID',UNIT+'signed-metadata','foreign/stale/ambiguous evidence accepted: signed-metadata'),
 ('effect-scope',APP,'q.TargetDigest != expected.TargetDigest','false && q.TargetDigest != expected.TargetDigest',UNIT+'effect-scope','foreign/stale/ambiguous evidence accepted: effect-scope'),
 ('UID-incarnation',APP,'message.Snapshot.UID != expected.ExpectedUID','false && message.Snapshot.UID != expected.ExpectedUID','TestForeignAndUnboundIncarnations','foreign incarnation matched'),
 ('image',CODEC,'got["image"] != container["image"]','false && got["image"] != container["image"]','TestDesiredFieldDrift/image','field drift accepted'),
 ('replicas',CODEC,'!reflect.DeepEqual(replicas, at(actual, "spec", "replicas"))','false && !reflect.DeepEqual(replicas, at(actual, "spec", "replicas"))','TestDesiredFieldDrift/replicas','field drift accepted'),
 ('duplicate',CODEC,'strings.EqualFold(existing, key)','false && strings.EqualFold(existing, key)',UNIT+'duplicate-image','foreign/stale/ambiguous evidence accepted: duplicate-image'),
 ('challenge-expiry','internal/aprime/application/observation/service.go','!stored.Context.DatabaseNow.Before(m.Challenge.ExpiresAt)','false && !stored.Context.DatabaseNow.Before(m.Challenge.ExpiresAt)',UNIT+'expired-challenge','foreign/stale/ambiguous evidence accepted: expired-challenge'),
]

def digest(data):return 'sha256:'+hashlib.sha256(data).hexdigest()


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
 image=json.loads(subprocess.check_output(['docker','image','inspect','golang:latest']))[0]['Id'];report=dict(passed=False,image=image,cases=[])
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-observation-match-mutants-') as tmp:
   temp=Path(tmp);source=temp/'source';source.mkdir();shutil.copytree(ROOT/'internal',source/'internal');shutil.copytree(ROOT/'conformance/observationmatch',source/'conformance/observationmatch')
   for path in ('go.mod','go.sum'):shutil.copyfile(ROOT/path,source/path)
   cache=temp/'cache';cache.mkdir()
   for name,path,anchor,replacement,test,diagnostic in MUTANTS:
    original=(ROOT/path).read_bytes();assert original.count(anchor.encode())==1,(name,'ambiguous mutation anchor');changed=original.replace(anchor.encode(),replacement.encode(),1);(source/path).write_bytes(changed)
    command=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--mount',f'type=bind,src={source},dst=/src,readonly','--mount','type=bind,src=/tmp/aprime-pg-modcache,dst=/modules,readonly','--mount',f'type=bind,src={cache},dst=/cache','--tmpfs','/tmp:rw,exec,nosuid,nodev,mode=1777','--workdir','/src']
    for env in ['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','GOMAXPROCS=4']:command+=['-e',env]
    command += [image,'go','test','-buildvcs=false','-count=1','-json','-run','^'+test+'$','./conformance/observationmatch']
    try:
     run=subprocess.run(command,capture_output=True,text=True,timeout=180);events=[json.loads(line) for line in run.stdout.splitlines() if line.startswith('{')];detected=run.returncode==1 and diagnostic in run.stdout and any(e.get('Action')=='fail' and e.get('Test')==test for e in events) and '[build failed]' not in run.stdout
     (out/(name+'.jsonl')).write_text(run.stdout);(out/(name+'.go.snapshot')).write_bytes(changed);report['cases'].append(dict(name=name,test=test,path=path,sourceDigest=digest(original),mutantDigest=digest(changed),command=command,exitCode=run.returncode,stderr=run.stderr,detected=detected));print(name+': '+('DETECTED' if detected else 'FAILED HARNESS'),flush=True);assert detected,report['cases'][-1]
    finally:(source/path).write_bytes(original)
  report['passed']=True
 finally:(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
