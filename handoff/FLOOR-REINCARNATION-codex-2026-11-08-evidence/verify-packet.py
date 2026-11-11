#!/usr/bin/env python3
"""Verify saved bytes/Git pins and recorded oracles; no fresh lab/general audit."""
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
def canonical(x):return json.dumps(x,separators=(',',':'),ensure_ascii=False).encode()

def main():
 m=read('manifest.json');assert m['sources'] and m['artifacts']
 assert {str(p.relative_to(BASE)) for p in BASE.rglob('*') if p.is_file() and p!=BASE/'manifest.json'}=={e['path'] for e in m['artifacts']}
 for e in m['artifacts']:assert digest((BASE/e['path']).read_bytes())==e['digest'],e['path']
 inputs={}
 for e in m['sources']:
  b=(BASE/e['snapshot']).read_bytes();assert digest(b)==e['digest'];assert b==subprocess.check_output(['git','show',m['implementationCommit']+':'+e['path']],cwd=ROOT),e['path'];inputs[e['path']]=e['digest']
 r=read('live-qualified/report.json');assert r['passed'] and r['cleanup'] and len(r['checks'])==15 and r['sourceRevision']==m['implementationCommit']
 assert len(r['sourceDigests'])==m['reportedSourceInputCount']==284
 for path,d in r['sourceDigests'].items():assert inputs[path]==d,path
 expected={'export/0':5,'prepare/0':2,'prepare/1':2,'install/1':4,'install-locked/0':1,'confirm/0':3,'confirm/1':2}
 assert collections.Counter(e['action']+'/'+str(e['process']['exitCode']) for e in r['recoveryProcesses'])==expected
 for e in r['recoveryProcesses']+r['fencedProcesses']:
  p=e['process']
  if p['exitCode']==1:assert not p['stdout']
  if e['action']=='verify' and p['exitCode']==3:assert json.loads(p['stdout'])['Outcome']['CISuccess'] is False
 assert len(r['fencedProcesses'])==17
 assert {e['diagnostic'] for e in r['controls'] if e['detected']}=={'unpermitted-restore-seed-accepted','retired-floor-incarnation-accepted'}
 faults=r['restoreFaults'];assert len(faults)==2 and faults[0]['observed'] and faults[0]['process']['exitCode']==0
 lost=faults[1];assert lost['observedBackendCommit'] and lost['process']['exitCode']==1 and not lost['process']['stdout'] and lost['before']['cutovers']==0 and lost['after']['cutovers']==1
 assert lost['confirmed']['IncarnationID']==lost['after']['current'][0]['incarnation_id']
 ev=r['restoreEvents'];dump=next(e for e in ev if e['kind']=='pg_dump');assert dump['exitCode']==0 and dump['bytes']>0
 restores=[e for e in ev if e['kind']=='pg_restore'];assert len(restores)==2 and all(e['exitCode']==0 and e['inputDigest']==dump['digest'] for e in restores)
 assert next(e for e in ev if e['kind']=='source-fenced')['state']==dict(allowConnections=False,sessions=0)
 assert r['newServerPin']!=r['authority']['serverPin']
 prepared=read('live-qualified/prepared-plan.json');assert prepared['PlanDigest']==digest(canonical(prepared['Plan'])) and len(prepared['Plan']['Entries'])==5
 retained=read('live-qualified/retained-records.json');assert retained['Version']=='aprime-floor-retained/v1' and len(retained['Records'])==5
 for item in retained['Records']:assert digest(canonical(item['Head']))==item['Floor']['Digest']
 final=r['final'];assert len(final)==2 and all(x['catalog']['cutovers']==1 and len(x['heads'])==5 for x in final.values())
 for h in final['floor_lost']['heads'].values():assert digest(base64.b64decode(h['body']))==h['digest']
 assert sum(e['type']=='response' and '/sign/' in e.get('path','') and not e.get('error') for e in r['providerAudit'])==1
 mutants=read('mutants-qualified/report.json');assert mutants['passed'] and len(mutants['cases'])==6 and mutants['baseline']['exitCode']==mutants['restored']['exitCode']==0
 for e in mutants['cases']:
  assert e['detected'] and e['exitCode']==1 and inputs[e['path']]==e['sourceDigest']
  assert e['diagnostic'] in (BASE/('mutants-qualified/'+e['name']+'.jsonl')).read_text()
  assert any(x.get('Action')=='fail' and x.get('Test')==e['test'] for x in events('mutants-qualified/'+e['name']+'.jsonl'))
 root=read('root-checks/report.json');assert root['passed'] and all(e['exitCode']==0 for e in root['checks']) and not (BASE/'root-checks/gofmt.stdout').read_text()
 test=events('root-checks/race.stdout');assert sum(e.get('Action')=='pass' and 'Test' not in e for e in test)==43;assert sum(e.get('Action')=='pass' and 'Test' in e for e in test)==2098;assert sum(e.get('Action')=='pass' and e.get('Test','').startswith('TestReincarnation') for e in test)==23
 assert read('framing-red/report.json')['semanticRED'] and read('framing-green/report.json')['exitCode']==0
 assert not read('framing-overlay-setup-failure/report.json')['semanticRED']
 for name in ('failed-live-1','failed-live-2'):assert not read(name+'/report.json')['passed'] and read(name+'/report.json')['cleanup']
 assert read('prequalified-live/report.json')['passed'] and read('prequalified-live/report.json')['cleanup']
 assert digest((BASE/'prequalified-live/service.go.before-sort.snapshot').read_bytes())==read('prequalified-live/report.json')['sourceDigests']['internal/aprime/application/floorrecovery/service.go']
 assert read('sql-smoke/report.json')['passed'] and read('cutover-sql-smoke/report.json')['passed']
 assert read('cleanup.json')['passed'] and read('public-material.json')['passed']
 print('PASS: saved Git/source pins, 15 restore checks, six Go/two live SQL controls, framing RED/GREEN, actual restore/COMMIT/cleanup')
if __name__=='__main__':main()
