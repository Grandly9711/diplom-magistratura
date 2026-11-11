#!/usr/bin/env python3
"""Verify saved Git/source pins and recorded oracles; no fresh lab/general audit."""
import base64
import collections
import datetime as dt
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
 m=read('manifest.json');assert m['sources'] and m['artifacts']
 assert {str(p.relative_to(BASE)) for p in BASE.rglob('*') if p.is_file() and p!=BASE/'manifest.json'}=={e['path'] for e in m['artifacts']}
 for e in m['artifacts']:assert digest((BASE/e['path']).read_bytes())==e['digest'],e['path']
 inputs={}
 for e in m['sources']:
  b=(BASE/e['snapshot']).read_bytes();assert digest(b)==e['digest'];assert b==subprocess.check_output(['git','show',m['implementationCommit']+':'+e['path']],cwd=ROOT),e['path'];inputs[e['path']]=e['digest']
 r=read('live-qualified/report.json');assert r['passed'] and r['cleanup'] and len(r['checks'])==17 and r['sourceRevision']==m['implementationCommit']
 assert len(r['sourceDigests'])==m['reportedSourceInputCount']==291
 for path,d in r['sourceDigests'].items():assert inputs[path]==d,path
 assert collections.Counter((e['binary'],e['process']['exitCode']) for e in r['fetchProcesses'])=={('aprime-trust-state-fetch',0):10,('aprime-trust-state-fetch',1):21,('redirect-mutant',0):1}
 assert collections.Counter((e['action'],e['mode'],e['process']['exitCode']) for e in r['fencedProcesses'])=={('verify','writer',3):3,('verify','writer',1):3,('recover','recovery',0):1}
 for e in r['fetchProcesses']+r['fencedProcesses']:
  p=e['process']
  if p['exitCode']==1:assert not p['stdout']
  if e.get('action')=='verify' and p['exitCode']==3:assert json.loads(p['stdout'])['Outcome']['CISuccess'] is False
 assert len(r['feedProcesses'])==3 and all(e['exitCode']==0 and e['ready']['Stage']=='listening' for e in r['feedProcesses'])
 for e in r['feedProcesses']:
  cmd=e['command'];assert '--read-only' in cmd
  mounts=[cmd[i+1] for i,x in enumerate(cmd) if x=='--mount'];assert len(mounts)==3 and any('dst=/state,readonly' in x for x in mounts) and all(x.endswith(',readonly') for x in mounts)
 faults=r['faults'];assert len(faults)==8
 for e in faults[:-1]:assert len(e['requests'])==1 and e['requests'][0]['tls']=='TLSv1.3' and e['process']['exitCode']==1 and not e['process']['stdout']
 lost=faults[-1];assert lost['observedBackendCommit'] and lost['process']['exitCode']==1 and lost['after']['sequence']==lost['before']['sequence']+1
 assert len(r['controls'])==1;c=r['controls'][0];assert c['detected'] and c['diagnostic']=='feed-redirect-followed-and-adopted' and c['process']['exitCode']==0 and len(c['requests'])==3 and c['after']['sequence']==c['before']['sequence']+1
 assert c['sourceDigest']==inputs['internal/aprime/adapters/truststatehttp/client.go']
 assert dt.datetime.fromisoformat(r['expiry']['After'])>dt.datetime.fromisoformat(r['expiry']['NotAfter'])
 for h in r['finalHeads'].values():assert digest(base64.b64decode(h['body']))==h['digest']
 assert sum(e['type']=='response' and '/sign/' in e.get('path','') and not e.get('error') for e in r['providerAudit'])==1
 controls=read('mutants-qualified/report.json');assert controls['passed'] and len(controls['cases'])==7 and controls['baseline']['exitCode']==controls['restored']['exitCode']==0
 for e in controls['cases']:
  assert e['detected'] and e['exitCode']==1 and inputs[e['path']]==e['sourceDigest']
  assert e['diagnostic'] in (BASE/('mutants-qualified/'+e['name']+'.jsonl')).read_text()
  assert any(x.get('Action')=='fail' and x.get('Test')==e['test'] for x in events('mutants-qualified/'+e['name']+'.jsonl'))
 root=read('root-checks/report.json');assert root['passed'] and all(e['exitCode']==0 for e in root['checks']) and not (BASE/'root-checks/gofmt.stdout').read_text()
 tests=events('root-checks/race.stdout');assert sum(e.get('Action')=='pass' and 'Test' not in e for e in tests)==43;assert sum(e.get('Action')=='pass' and 'Test' in e for e in tests)==2119;assert sum(e.get('Action')=='pass' and e.get('Test','').startswith('TestDelivery') for e in tests)==21
 assert read('route-red/report.json')['semanticRED'] and read('route-green/report.json')['exitCode']==0
 initial=read('prequalified-live/report.json');assert initial['passed'] and initial['cleanup'] and len(initial['checks'])==17
 assert digest((BASE/'prequalified-live/server.go.before-route.snapshot').read_bytes())==initial['sourceDigests']['internal/aprime/adapters/truststatehttp/server.go']
 assert read('cleanup.json')['passed'] and read('public-material.json')['passed']
 print('PASS: saved Git/source pins, 17 live checks, seven Go controls, compiled redirect, raw TLS route RED/GREEN, COMMIT/expiry/cleanup')
if __name__=='__main__':main()
