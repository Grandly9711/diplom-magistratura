#!/usr/bin/env python3
"""Check saved packet hashes/Git pins and recorded oracles, not fresh runtime.

This does not run a general audit or recreate PG/kind/KMS. Reproduction commands
and exact limitations are in conformance/outcomecurrent/README.md.
"""
import collections
import hashlib
import json
from pathlib import Path
import subprocess

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
def digest(b):return 'sha256:'+hashlib.sha256(b).hexdigest()
def read(path):return json.loads((BASE/path).read_text())
def git_file(commit,path):return subprocess.check_output(['git','show',commit+':'+path],cwd=ROOT)

def main():
 m=read('manifest.json');assert m['artifacts'] and m['sources']
 assert {str(p.relative_to(BASE)) for p in BASE.rglob('*') if p.is_file() and p.name!='manifest.json'}=={e['path'] for e in m['artifacts']}
 for e in m['artifacts']:assert digest((BASE/e['path']).read_bytes())==e['digest'],e['path']
 for e in m['sources']:
  b=(BASE/e['snapshot']).read_bytes();assert digest(b)==e['digest'];assert b==git_file(m['implementationCommit'],e['path']),e['path']
 r=read('live-qualified/report.json');assert r['passed'] and r['cleanup'] and len(r['checks'])==10
 inputs={e['path']:e['digest'] for e in m['sources']};assert len(r['sourceDigests'])==266
 for path,value in r['sourceDigests'].items():assert inputs[path]==value,path
 expected={'aprime-outcome-verify-current':{3:4,1:16},'aprime-trust-state-adopt':{0:10,1:3},'exit-mutant':{0:1}}
 for binary,exits in expected.items():assert collections.Counter(e['process']['exitCode'] for e in r['currentProcesses'] if e['binary']==binary)==exits,binary
 for e in r['currentProcesses']:
  p=e['process']
  if p['exitCode']==1:assert p['stdout']==''
  if e['binary']=='aprime-outcome-verify-current' and p['exitCode']==3:assert json.loads(p['stdout'])['Outcome']['CISuccess'] is False
 assert [e['exitCode'] for e in r['currentRaces']]==[3,0,137]
 assert len(r['controls'])==1 and r['controls'][0]['detected'] and r['controls'][0]['diagnostic']=='current-absence-promoted-to-CI-success'
 assert sum(e['type']=='response' and '/sign/' in e.get('path','') and not e.get('error') for e in r['providerAudit'])==1
 mutants=read('mutants-qualified/report.json');assert mutants['passed'] and len(mutants['cases'])==10 and all(e['detected'] and e['exitCode']==1 for e in mutants['cases'])
 root=read('root-checks/report.json');assert root['passed'] and all(e['exitCode']==0 for e in root['checks']);assert (BASE/'root-checks/gofmt.stdout').read_text()==''
 assert read('stale-reply-red/report.json')['semanticRED'] and read('stale-reply-green/report.json')['exitCode']==0
 initial=read('prequalified-live/report.json');assert initial['passed'] and initial['cleanup'];assert digest((BASE/'stale-reply-red/service.go.before.snapshot').read_bytes())==initial['sourceDigests']['internal/aprime/application/outcomecurrent/service.go']
 assert read('cleanup.json')['passed'] and read('public-material.json')['passed']
 print('PASS: saved packet/Git pins, 10 live checks, 10 Go controls, CLI exit control and self-review RED/GREEN')

if __name__=='__main__':main()
