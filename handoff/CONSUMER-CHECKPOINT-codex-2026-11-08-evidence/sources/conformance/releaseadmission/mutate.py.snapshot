#!/usr/bin/env python3
"""Focused solo self-review: named Go/real-PostgreSQL semantic mutants.

Only disposable source copies and owned Docker stands are mutated. Build/setup
errors never count as kills. This runner does not invoke the historical audit.
"""
import argparse
import difflib
import json
from pathlib import Path
import shutil
import tempfile


HERE=Path(__file__).resolve().parent
import importlib.util
spec=importlib.util.spec_from_file_location('admission_integration',HERE/'check.py')
integration=importlib.util.module_from_spec(spec);spec.loader.exec_module(integration)
common,ROOT=integration.common,integration.ROOT
APP='internal/aprime/application/releaseadmission/service.go'
AUTH='internal/aprime/application/releaseauth/service.go'
MUTANTS=[
 ('context',APP,'if !equalContext(saved.Context, wanted) {','if false && !equalContext(saved.Context, wanted) {','TestFrozenContextCannotBeSubstituted/Intent/Template','substituted frozen context granted'),
 ('store-pin',APP,'!samePolicy(policy, mirror)','false && !samePolicy(policy, mirror)','TestPolicyAndCommitFailuresHaveNoReceipt/store','failed transaction yielded receipt'),
 ('principal',APP,'if verified.Claims().Principal != wanted.Intent.Principal {','if false && verified.Claims().Principal != wanted.Intent.Principal {','TestIntentPrincipalCannotBeForged','foreign intake principal authorized'),
 ('database-policy-source',APP,'s.policies.Current(ctx, s.scope)','mirror, error(nil)','TestEachUseVerifiesCurrentPolicyAndBytes','cached result bypassed current verification'),
 ('ambiguous-commit-receipt',APP,'if err != nil {\n\t\treturn Receipt{}, err\n\t}\n\treturn receipt, nil','if err != nil {\n\t\treturn receipt, err\n\t}\n\treturn receipt, nil','TestPolicyAndCommitFailuresHaveNoReceipt/commit','failed transaction yielded receipt'),
 ('stale-db-time',AUTH,'now, err = s.clock.Now(ctx)','now, err = now, nil','TestPolicyAndCommitFailuresHaveNoReceipt/expired-during-verify','failed transaction yielded receipt'),
 ('implicit-adoption',APP,'return e.ExpectedDeploymentUID == "" && reference(i.ID)','return reference(i.ID)','TestAdoptionCannotBecomeImplicitCreate','unsupported retained adoption reached admission'),
]


def go_checks(out,image):
    out.mkdir();run=common.Run(out,image);run.image=json.loads(run.require(['docker','image','inspect',image]))[0]['Id'];records=[]
    with tempfile.TemporaryDirectory(prefix='aprime-admission-go-mutants-') as temporary:
        temporary=Path(temporary);original=temporary/'original';original.mkdir();cache=temporary/'cache';cache.mkdir()
        for path in ('internal/aprime/application/releaseadmission','internal/aprime/application/releaseauth','internal/aprime/target'):
            shutil.copytree(ROOT/path,original/path)
        for path in ('go.mod','go.sum'):shutil.copy2(ROOT/path,original/path)
        env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/tmp/modules','GOCACHE=/cache','CGO_ENABLED=0']
        package='./internal/aprime/application/releaseadmission'
        run.checked_container([(original,'/src',True),(cache,'/cache',False)],['go','test','-buildvcs=false','-count=1',package],env=env,work='/src')
        for name,path,old,new,test,diagnostic in MUTANTS:
            source=temporary/name;shutil.copytree(original,source);target=source/path;before=target.read_text();assert before.count(old)==1,('ambiguous mutation',name)
            after=before.replace(old,new,1);target.write_text(after)
            selected='/'.join('^'+part+'$' for part in test.split('/'))
            result=run.container([(source,'/src',True),(cache,'/cache',False)],['go','test','-buildvcs=false','-count=1','-json','-run',selected,package],env=env,work='/src')
            events=[json.loads(line) for line in result['stdout'].splitlines()]
            ran=any(e.get('Action')=='run' and e.get('Test')==test for e in events);failed=any(e.get('Action')=='fail' and e.get('Test')==test for e in events)
            killed=result['exitCode']==1 and ran and failed and diagnostic in result['stdout']
            records.append(dict(name=name,test=test,killed=killed,commandIndex=len(run.commands)-1,originalDigest=common.digest(before.encode()),mutantDigest=common.digest(after.encode())))
            (out/(name+'.json')).write_bytes(common.encoded(dict(diff=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile=path,tofile=path))),True))
            (out/'report.json').write_bytes(common.encoded(dict(passed=len(records)==len(MUTANTS) and all(r['killed'] for r in records),mutants=records,commands=run.commands),True))
            assert killed,('mutant survived or invalid',name,result)
            print('Go '+name+': KILLED',flush=True)
    (out/'report.json').write_bytes(common.encoded(dict(passed=True,mutants=records,commands=run.commands),True))
    return records


def sql_checks(out,image,pg_image,subnet):
    source=integration.MIGRATION.read_text();records=[]
    cases=[('template','Guard accepted changed admitted template',integration.Suite.changed_admitted_template),('pin','marker accepted changed release key material',integration.Suite.key_change_at_marker)]
    phases=[('baseline',source,None),
        ('template',source.replace("r.document->>'template_hex'","encode(i.template,'hex')",1),'Guard accepted changed admitted template'),
        ('pin',source.replace('x IS DISTINCT FROM y OR','FALSE OR',1),'marker accepted changed release key material')]
    assert source.count("r.document->>'template_hex'")==1 and source.count('x IS DISTINCT FROM y OR')==1
    for phase,candidate,diagnostic in phases:
        directory=out/phase;directory.mkdir(parents=True)
        report=dict(phase=phase,originalDigest=common.digest(source.encode()),mutantDigest=common.digest(candidate.encode()),diff=''.join(difflib.unified_diff(source.splitlines(True),candidate.splitlines(True))))
        with tempfile.TemporaryDirectory(prefix='aprime-admission-sql-mutant-') as temporary:
            suite=integration.Suite(directory,image,pg_image,Path(temporary),subnet)
            try:
                suite.setup(candidate)
                if phase=='baseline':
                    for _,_,fn in cases:fn(suite)
                    report.update(passed=True)
                else:
                    fn=next(fn for name,_,fn in cases if name==phase)
                    try:fn(suite)
                    except integration.m.base.OracleFailure as error:
                        report.update(oracle=str(error),killed=diagnostic in str(error))
                    assert report.get('killed'),('SQL mutant survived or wrong reason',phase,report)
            finally:
                report.update(cleanup=suite.close(),commands=suite.run.commands,sqlCommands=suite.stand.commands,processes=suite.processes)
                (directory/'report.json').write_bytes(common.encoded(report,True))
        assert report['cleanup'],'SQL mutant cleanup failed';records.append({k:report[k] for k in ('phase','cleanup','passed','killed') if k in report})
        print('SQL '+phase+': '+('PASS' if phase=='baseline' else 'KILLED'),flush=True)
    return records


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--image',default='golang:latest');parser.add_argument('--postgres-image',default='postgres:latest');parser.add_argument('--subnet',default='172.30.222.0/24')
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    go=go_checks(out/'go',args.image);sql=sql_checks(out/'sql',args.image,args.postgres_image,args.subnet)
    (out/'summary.json').write_bytes(common.encoded(dict(passed=True,go=go,sql=sql),True))
    print('PASS: 7 Go and 2 SQL semantic mutants; SQL baseline passed',flush=True)


if __name__=='__main__':main()
