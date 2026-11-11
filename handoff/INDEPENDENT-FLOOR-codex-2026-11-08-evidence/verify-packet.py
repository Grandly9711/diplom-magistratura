#!/usr/bin/env python3
"""Verify saved bytes, Git pins and recorded oracles; no fresh lab or audit."""
import base64
import collections
import hashlib
import json
from pathlib import Path
import subprocess

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
def digest(b):return 'sha256:'+hashlib.sha256(b).hexdigest()
def read(path):return json.loads((BASE/path).read_text())
def events(path):return [json.loads(x) for x in (BASE/path).read_text().splitlines() if x.startswith('{')]

def main():
 m=read('manifest.json')
 assert {str(p.relative_to(BASE)) for p in BASE.rglob('*') if p.is_file() and p!=BASE/'manifest.json'}=={e['path'] for e in m['artifacts']}
 for e in m['artifacts']:assert digest((BASE/e['path']).read_bytes())==e['digest'],e['path']
 inputs={}
 for e in m['sources']:
  b=(BASE/e['snapshot']).read_bytes();assert digest(b)==e['digest'];assert b==subprocess.check_output(['git','show',m['implementationCommit']+':'+e['path']],cwd=ROOT),e['path'];inputs[e['path']]=e['digest']
 r=read('live-qualified/report.json');assert r['passed'] and r['cleanup'] and len(r['checks'])==15
 assert r['sourceRevision']==m['implementationCommit'];assert len(r['sourceDigests'])==m['reportedSourceInputCount']
 for path,value in r['sourceDigests'].items():assert inputs[path]==value,path
 expected={('verify','writer',3):6,('verify','writer',1):15,('verify','recovery',1):1,('adopt','writer',0):6,('adopt','writer',1):6,('recover','recovery',0):6,('recover','writer',1):1}
 assert collections.Counter((e['action'],e['mode'],e['process']['exitCode']) for e in r['fencedProcesses'])==expected
 for e in r['fencedProcesses']:
  p=e['process']
  if p['exitCode']==1:assert not p['stdout']
  if e['action']=='verify' and p['exitCode']==3:assert json.loads(p['stdout'])['Outcome']['CISuccess'] is False
 faults=r['faults'];assert len(faults)==4 and faults[0]['exitCode']==137
 for e in faults[1:]:
  assert e['observedBackendCommit'] and e['process']['exitCode']==1 and not e['process']['stdout']
  assert e['after']['sequence']==e['before']['sequence']+(e['nth']>1)
 assert [e['nth'] for e in faults[1:]]==[1,2,3]
 assert len(r['controls'])==1 and r['controls'][0]['detected'] and r['controls'][0]['diagnostic']=='independent-floor-stale-digest-CAS-accepted'
 assert sum(e['type']=='response' and '/sign/' in e.get('path','') and not e.get('error') for e in r['providerAudit'])==1
 for h in r['finalHeads'].values():
  assert digest(base64.b64decode(h['body']))==h['digest'] and 1<=h['history']<=h['sequence']
 mutants=read('mutants/report.json');assert mutants['passed'] and len(mutants['cases'])==6 and mutants['baseline']['exitCode']==mutants['restored']['exitCode']==0
 for e in mutants['cases']:
  assert e['detected'] and e['exitCode']==1 and inputs[e['path']]==e['sourceDigest']
  assert e['diagnostic'] in (BASE/('mutants/'+e['name']+'.jsonl')).read_text()
  assert any(x.get('Action')=='fail' and x.get('Test')==e['test'] for x in events('mutants/'+e['name']+'.jsonl'))
 root=read('root-checks/report.json');assert root['passed'] and all(e['exitCode']==0 for e in root['checks']);assert (BASE/'root-checks/gofmt.stdout').read_text()==''
 test=events('root-checks/race.stdout');assert sum(e.get('Action')=='pass' and 'Test' not in e for e in test)==43;assert sum(e.get('Action')=='pass' and e.get('Test','').startswith('TestFloor') for e in test)==22
 initial=read('prequalified-live/report.json');assert initial['passed'] and initial['cleanup'] and len(initial['checks'])==15
 assert read('cleanup.json')['passed'] and read('public-material.json')['passed']
 print('PASS: saved Git/source pins, 15 live checks, six Go controls, live SQL control, COMMIT/crash and cleanup evidence')

if __name__=='__main__':main()
