#!/usr/bin/env python3
"""Rehashed disposable packet controls exercise the actual core verifier.

The ordinary verify.py entrypoint additionally requires this saved control
receipt; core is invoked directly here to avoid a circular receipt dependency.
Original logs, sources, manifests and live evidence are never mutated.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
HERE=Path(__file__).resolve().parent

def seal(packet):
 files=[p for p in sorted(packet.rglob('*'))if p.is_file()and p.name!='MANIFEST.sha256'];(packet/'MANIFEST.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(packet))+'\n'for p in files))
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repo',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();report=dict(passed=False,cleanup=False,phases=[])
 try:
  with tempfile.TemporaryDirectory(prefix='pod-state-evidence-controls-')as tmp:
   packet=Path(tmp)/'packet';shutil.copytree(HERE,packet)
   def run(name,diagnostic=''):
    seal(packet);code="import pathlib,runpy,sys\nv=runpy.run_path(sys.argv[1])\ntry:\n v['check_core'](pathlib.Path(sys.argv[2])); print('PASS: packet core')\nexcept (ValueError,KeyError,OSError,TypeError,IndexError) as error:\n print('FAIL:',error);sys.exit(1)\n"
    cmd=[sys.executable,'-I','-B','-c',code,str(packet/'verify.py'),str(args.repo.resolve())];p=subprocess.run(cmd,capture_output=True,text=True,timeout=40);record=dict(name=name,command=cmd,exit=p.returncode,stdout=p.stdout,stderr=p.stderr,diagnostic=diagnostic);report['phases'].append(record);assert p.returncode==int(name.startswith('red-'))and not p.stderr,record
    if diagnostic:assert diagnostic in p.stdout,record
    else:assert p.stdout.startswith('PASS:'),record
   run('green')
   for name,diagnostic in [('go-fail','unexpected Go failure'),('cleanup','live-03 mandatory condition'),('source','current-gate source binding')]:
    path=packet/({'go-fail':'current-gate-02/race.stdout.txt','cleanup':'live-03/report.json','source':'current-gate-02/checks.json'}[name]);original=path.read_bytes()
    try:
     if name=='go-fail':path.write_bytes(original+b'{"Action":"fail","Package":"pipeline-tool/conformance/truststatepublish"}\n')
     elif name=='cleanup':r=json.loads(original);r['cleanup']=False;path.write_text(json.dumps(r)+'\n')
     else:r=json.loads(original);key='cmd/aprime-pod-trust-state-fetch/main.go';r['sources_before'][key]=r['sources_after'][key]='0'*64;path.write_text(json.dumps(r)+'\n')
     run('red-'+name,diagnostic)
    finally:path.write_bytes(original)
    run('restored-'+name)
  report.update(passed=True,cleanup=True)
 except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
 args.output.write_text(json.dumps(report,indent=2)+'\n');print('PASS: packet explicit-FAIL/cleanup/source controls'if report['passed']else'FAIL: packet control');return 0 if report['passed']else 1
if __name__=='__main__':raise SystemExit(main())
