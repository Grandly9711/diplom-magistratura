#!/usr/bin/env python3
"""Require full GREEN → named semantic RED → restored GREEN for each SQL rule.

Each child owns a fresh networkless PostgreSQL and must clean it. A wrong denial,
setup/compile error or unchanged failing restoration never counts as a mutation
detection. No installed user database or historical migration is modified.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def require(ok, message):
    if not ok:raise RuntimeError(message)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=False)
    report={'passed':False,'phases':[]}
    phases=[('green',None,None),('red-scope','foreign-scope','signature-authorization-missing: a->b:valid:bundle-v1'),
            ('restored-scope',None,None),('red-acl','retained-helper','signature-authorization-missing: retained-helper-scope_acl_direct'),
            ('restored-acl',None,None)]
    try:
        for name,mutation,diagnostic in phases:
            command=[sys.executable,'-I','-B',str(Path(__file__).with_name('check.py')),'--output',str(output/name)]
            if mutation:command+=['--mutation',mutation]
            with (output/(name+'.stdout')).open('w') as stdout,(output/(name+'.stderr')).open('w') as stderr:
                result=subprocess.run(command,stdout=stdout,stderr=stderr)
            child=json.loads((output/name/'report.json').read_text())
            report['phases'].append({'phase':name,'mutation':mutation,'exit':result.returncode,'passed':child['passed'],
                'cleanup':child['cleanup'],'sourcesUnchanged':child['sourcesUnchanged'],'diagnostic':child.get('diagnostic')})
            require(child['cleanup'] is True and child['sourcesUnchanged'] is True,name+' mandatory condition failed')
            if mutation:
                require(result.returncode==1 and child['passed'] is False and child.get('errorType')=='ForeignResultAccepted' and
                        child.get('diagnostic')==diagnostic,name+' failed for a nonsemantic reason')
            else:
                require(result.returncode==0 and child['passed'] is True and len(child['positive'])==6 and len(child['denials'])==35,
                        name+' full restoration did not pass')
            print(name+': '+('named RED detected' if mutation else 'GREEN'),flush=True)
        report['passed']=True
    except Exception as error:report['error']=type(error).__name__+': '+str(error)
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return 0 if report['passed'] is True else 1


if __name__=='__main__':raise SystemExit(main())
