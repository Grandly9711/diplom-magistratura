#!/usr/bin/env python3
"""Seven copied-source GREEN/named semantic RED/full restored GREEN controls."""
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
PACKAGES=['./conformance/podobservation','./internal/architecture']


def require(ok,message):
    if not ok:raise RuntimeError(message)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);out=parser.parse_args().output.resolve();out.mkdir(parents=True,exist_ok=False)
    def pins():
        paths=[p for name in ('cmd','internal','conformance/podobservation') for p in (ROOT/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]+[ROOT/'go.mod',ROOT/'go.sum',Path(__file__).resolve()]
        return {str(p.relative_to(ROOT)):'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}
    report=dict(passed=False,cleanup=False,sourceDigests=pins(),phases=[])
    try:
        def change(path,before,after):
            original=(ROOT/path).read_text();require(original.count(before)==1,'ambiguous mutation anchor: '+path);return path,original,original.replace(before,after,1)
        app='internal/aprime/application/podoutcomeverify/service.go'
        live='internal/aprime/application/outcomecurrent/pod.go'
        mutants=[
            ('independent-CI',change(app,'intake.SameContext(e.Context, p.Request)','true'),
             'TestPodConsumerSignedSemanticRefusals/client','actual outer signature waived invalid v2 proof:'),
            ('actual-outer-ECDSA',change('internal/aprime/adapters/outcomecrypto/envelope.go','!valid || ctx.Err() != nil','false && !valid || ctx.Err() != nil'),
             'TestPodConsumerAuthenticatesBeforeParsing','unauthenticated v2 Statement parsed or accepted:'),
            ('actual-inner-Ed25519',change('internal/aprime/adapters/dsse/envelope.go','if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature)','if true || ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature)'),
             'TestPodConsumerSignedSemanticRefusals/nested-signature','actual outer signature waived invalid v2 proof:'),
            ('physical-qualification',change('internal/aprime/application/platformqualification/service.go','if d.Spec != e.Spec','if false && d.Spec != e.Spec'),
             'TestPodConsumerSignedSemanticRefusals/qualification-signed-foreign','actual outer signature waived invalid v2 proof:'),
            ('current-floor',change('internal/aprime/application/outcomecurrent/service.go','h.Sequence < f.Sequence','false && h.Sequence < f.Sequence'),
             'TestPodConsumerCurrentPersistenceAndTimeRefusals/restored-two-steps-below-floor','unconfirmed/stale v2 current result released:'),
            ('post-persistence-head',change(live,'now.Before(saved.CheckedAt) || !now.Before(result.ValidUntil) || !s.head(ctx, e)','now.Before(saved.CheckedAt) || !now.Before(result.ValidUntil)'),
             'TestPodConsumerCurrentHeadRechecks/after-persistence','stale v2 current head produced success:'),
            ('post-receipt-expiry',change(live,'end.Before(now) || !end.Before(result.ValidUntil) || ctx.Err() != nil','end.Before(now) || ctx.Err() != nil'),
             'TestPodConsumerCurrentPersistenceAndTimeRefusals/expires-after-receipt','unconfirmed/stale v2 current result released:')]
        private=ROOT/'tmp/security-runs';private.mkdir(mode=0o700,parents=True,exist_ok=True);require(private.stat().st_mode&0o777==0o700,'private runtime root required')
        with tempfile.TemporaryDirectory(prefix='pod-outcome-consumer-mutants-',dir=private) as tmp:
            source=Path(tmp)/'source';source.mkdir()
            for name in ('internal','cmd'):shutil.copytree(ROOT/name,source/name)
            for name in ('podobservation',):shutil.copytree(ROOT/'conformance'/name,source/'conformance'/name)
            for name in ('go.mod','go.sum'):shutil.copyfile(ROOT/name,source/name)
            command=['docker','run','--rm','--pull=never','--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}','--tmpfs','/tmp:rw,exec,mode=1777','--mount',f'type=bind,src={source},dst=/src,readonly','--mount',f'type=bind,src={ROOT}/tmp/security-tools/modcache,dst=/modules,readonly','--mount',f'type=bind,src={ROOT}/tmp/security-tools/gocache,dst=/cache','--workdir','/src']
            for env in ('GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache'):command+=['--env',env]
            command+=[GO,'go','test','-race','-buildvcs=false','-count=1','-json']
            def run(name,test=None):
                args=command+(['-run','^'+test+'$'] if test else [])+PACKAGES;p=subprocess.run(args,capture_output=True,text=True,timeout=300)
                (out/(name+'.jsonl')).write_text(p.stdout);(out/(name+'.stderr')).write_text(p.stderr);events=[json.loads(line) for line in p.stdout.splitlines()]
                report['phases'].append(dict(name=name,exit=p.returncode,command=args));return p,events
            p,events=run('green');require(p.returncode==0 and not any(e.get('Action')=='fail' for e in events),'initial suite not green')
            for name,(path,original,changed),test,diagnostic in mutants:
                (source/path).write_text(changed);(out/(name+'.go.snapshot')).write_text(changed)
                try:
                    p,events=run('red-'+name,test);failed=[e for e in events if e.get('Action')=='fail']
                    require(p.returncode==1 and diagnostic in p.stdout and '[build failed]' not in p.stdout and any(e.get('Test')==test for e in failed) and all(not e.get('Test') or e['Test']==test or test.startswith(e['Test']+'/') for e in failed),'nonsemantic RED: '+name)
                    report['phases'][-1].update(detected=True,test=test,diagnostic=diagnostic,mutantDigest='sha256:'+hashlib.sha256(changed.encode()).hexdigest())
                finally:(source/path).write_text(original)
                p,events=run('restored-'+name);require(p.returncode==0 and not any(e.get('Action')=='fail' for e in events),'restored suite failed: '+name)
                print(name+': GREEN -> named RED -> restored GREEN',flush=True)
        report.update(passed=True,cleanup=True)
    except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
    report['sourcesUnchanged']=report['sourceDigests']==pins();report['passed']=report['passed'] is True and report['cleanup'] is True and report['sourcesUnchanged'];(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
