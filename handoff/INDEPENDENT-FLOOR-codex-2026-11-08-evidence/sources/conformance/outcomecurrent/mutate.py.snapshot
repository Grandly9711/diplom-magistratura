#!/usr/bin/env python3
"""Disposable rule removals must fail named semantic assertions, never compilation.

Only copied current sources change; baseline and restored tests must pass. The
shared Go cache contains build products only, not authority or runtime state.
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
APP='internal/aprime/application/outcomecurrent/service.go'
MUTANTS=[
 ('confirmed-head',APP,'actual == want','(true || actual == want)','TestCurrentRejectsStalePersistenceReply/adopt','current returned stale persistence reply: adopt'),
 ('restore-sequence',APP,'h.Sequence < f.Sequence','false && h.Sequence < f.Sequence','TestCurrentExternalRestoreFloor/rollback','checkpoint adoption refusal missing: restore-rollback'),
 ('restore-digest',APP,'h.Sequence == f.Sequence && d != f.Digest','false && h.Sequence == f.Sequence && d != f.Digest','TestCurrentExternalRestoreFloor/fork','checkpoint adoption refusal missing: restore-fork'),
 ('state-epoch',APP,'accepted.Epoch < old.Epoch','false && accepted.Epoch < old.Epoch','TestCurrentDenyAdoptionRefusals/epoch','checkpoint adoption refusal missing: epoch'),
 ('deny-weakening',APP,'rank(accepted.Status) < rank(old.Status)','false && rank(accepted.Status) < rank(old.Status)','TestCurrentDenyAdoptionRefusals/weaken','checkpoint adoption refusal missing: weaken'),
 ('revision-fork',APP,'replay && !slices.Equal(envelope, previous)','false && replay && !slices.Equal(envelope, previous)','TestCurrentDenyAdoptionRefusals/fork','checkpoint adoption refusal missing: fork'),
 ('state-scope',APP,'v.Scope == s.c.Trust.Scope','(true || v.Scope == s.c.Trust.Scope)','TestCurrentDenyAdoptionRefusals/scope','checkpoint adoption refusal missing: scope'),
 ('exclusive-age',APP,'now.Sub(v.IssuedAt) < time.Duration(s.c.Trust.MaxSnapshotAgeMilliseconds)*time.Millisecond','now.Sub(v.IssuedAt) <= time.Duration(s.c.Trust.MaxSnapshotAgeMilliseconds)*time.Millisecond','TestCurrentDenyFreshnessExclusiveBoundary','checkpoint adoption refusal missing: exclusive-age-boundary'),
 ('actual-root','internal/aprime/adapters/dsse/envelope.go','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) || len(signature)==ed25519.SignatureSize {','TestCurrentDenyAdoptionRefusals/root','checkpoint adoption refusal missing: root'),
 ('deny-fallback',APP,'if err != nil || os.Status != "active" || ws.Status != "active" {','if err == nil { h.OutcomeEnvelope=slices.Clone(s.c.Trust.OutcomeStateEnvelope); h.WitnessEnvelope=slices.Clone(s.c.Trust.WitnessStateEnvelope); os,err=s.baseline(ctx,Outcome); if err==nil { ws,err=s.baseline(ctx,Witness) } }; if err != nil || os.Status != "active" || ws.Status != "active" {','TestCurrentStickyDenyAcrossReopenAndExpiry/outcome_attestation','current verification refusal missing: known-deny'),
]

def digest(b):return 'sha256:'+hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);args=p.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);image=json.loads(subprocess.check_output(['docker','image','inspect','golang:latest']))[0]['Id'];report=dict(passed=False,image=image,cases=[])
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-current-mutants-') as tmp:
   source=Path(tmp)/'source';source.mkdir();shutil.copytree(ROOT/'internal',source/'internal');shutil.copytree(ROOT/'conformance/observationmatch',source/'conformance/observationmatch')
   for name in ('go.mod','go.sum'):shutil.copyfile(ROOT/name,source/name)
   command=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--mount',f'type=bind,src={source},dst=/src,readonly','--mount','type=bind,src=/tmp/aprime-pg-modcache,dst=/modules,readonly','--mount','type=bind,src=/tmp/diplom-go-cache,dst=/cache','--tmpfs','/tmp:rw,exec,nosuid,nodev,mode=1777','--workdir','/src']
   for e in ('GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','GOMAXPROCS=4','GOFLAGS=-p=4'):command+=['-e',e]
   command += [image,'go','test','-buildvcs=false','-count=1','-json']
   def run(name,test=None):
    cmd=command+(['-run','^'+test+'$'] if test else ['-run','^TestCurrent'])+['./conformance/observationmatch'];r=subprocess.run(cmd,capture_output=True,text=True,timeout=120);(out/(name+'.jsonl')).write_text(r.stdout);(out/(name+'.stderr')).write_text(r.stderr);return cmd,r
   cmd,r=run('baseline');assert r.returncode==0,r.stderr;report['baseline']=dict(command=cmd,exitCode=r.returncode)
   for name,path,anchor,replacement,test,diagnostic in MUTANTS:
    original=(ROOT/path).read_bytes();assert original.count(anchor.encode())==1,(name,'ambiguous anchor');changed=original.replace(anchor.encode(),replacement.encode(),1);(source/path).write_bytes(changed)
    try:
     cmd,r=run(name,test);events=[json.loads(line) for line in r.stdout.splitlines() if line.startswith('{')];detected=r.returncode==1 and diagnostic in r.stdout and any(e.get('Action')=='fail' and e.get('Test')==test for e in events) and '[build failed]' not in r.stdout
     (out/(name+'.go.snapshot')).write_bytes(changed);record=dict(name=name,path=path,test=test,diagnostic=diagnostic,sourceDigest=digest(original),mutantDigest=digest(changed),command=cmd,exitCode=r.returncode,detected=detected);report['cases'].append(record);print(name+': '+('DETECTED' if detected else 'FAILED HARNESS'),flush=True);assert detected,record
    finally:(source/path).write_bytes(original)
   cmd,r=run('restored');assert r.returncode==0,r.stderr;report['restored']=dict(command=cmd,exitCode=r.returncode);report['passed']=True
 finally:(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':main()
