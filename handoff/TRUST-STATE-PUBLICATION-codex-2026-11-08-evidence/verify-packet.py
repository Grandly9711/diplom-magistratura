#!/usr/bin/env python3
"""Check saved byte integrity/Git pins and recorded oracles, without rerunning labs.

This is a packet check, not a general audit or a fresh cryptographic/live result.
Run from this repository with the implementation commits available in Git.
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
 m=read('manifest.json')
 assert m['artifacts'] and len(m['sources'])==448 and len(m['protocols'])==2
 actual={str(p.relative_to(BASE)) for p in BASE.rglob('*') if p.is_file() and p.name!='manifest.json'}
 assert actual=={entry['path'] for entry in m['artifacts']},'incomplete artifact inventory'
 for entry in m['artifacts']:
  assert digest((BASE/entry['path']).read_bytes())==entry['digest'],entry['path']
 for entry in m['sources']:
  data=(BASE/entry['snapshot']).read_bytes();assert digest(data)==entry['digest'],entry['path'];assert data==git_file(m['implementationCommit'],entry['path']),entry['path']
 for protocol in m['protocols']:
  r=read(protocol['report']);assert r['passed'] and r['cleanup'],protocol['report']
  for entry in protocol['inputs']:
   data=(BASE/entry['snapshot']).read_bytes();assert digest(data)==r['sourceDigests'][entry['path']]==entry['digest'];assert data==git_file(protocol['commit'],entry['path'])
 r=read('live-qualified/report.json');assert len(r['checks'])==18
 assert len(r['semanticControls'])==1 and r['semanticControls'][0]['detected'] and r['semanticControls'][0]['diagnostic']=='publisher-non-RC-context-accepted'
 assert len(r['faults'])==3 and all(f['observedBackendCommit'] for f in r['faults'])
 exits=collections.Counter(x['process']['exitCode'] for x in r['processes']);assert exits=={3:6,1:4},exits
 for item in r['processes']:
  process=item['process']
  if item['case']['ok']:assert process['exitCode']==3 and json.loads(process['stdout'])['CISuccess'] is False
  else:assert process['exitCode']==1 and process['stdout']==''
 for item in r['publications']:
  p=item['process'];assert p['exitCode'] in (0,1)
  if p['exitCode']==1:assert p['stdout']==''
  else:
   pub=json.loads(p['stdout']);assert pub['State']['status'] in ('suspected','revoked') and pub['State']['revision']==pub['Anchor']['MinimumRevision']
 assert sum(x['type']=='response' and '/sign/' in x.get('path','') and not x.get('error') for x in r['providerAudit'])==1
 mutants=read('mutants-qualified/report.json');assert mutants['passed'] and len(mutants['cases'])==8 and all(c['detected'] and c['exitCode']==1 for c in mutants['cases'])
 checks=read('root-checks/report.json');assert checks['passed'] and all(c['exitCode']==0 for c in checks['checks']);assert (BASE/'root-checks/gofmt.stdout').read_text()==''
 assert read('cleanup.json')['passed'] and read('public-material.json')['passed']
 for name in ('diagnostic-record-alias','diagnostic-OID-wire','diagnostic-rotation-alias'):
  r=read(name+'/report.json');assert not r['passed'] and r['cleanup'];assert digest((BASE/name/'022.sql.snapshot').read_bytes())==r['sourceDigests']['sql/operationstore/022_trust_state_publication.sql']
 print('PASS: packet hashes, implementation Git pins, 18 live checks, 8 Go/1 SQL semantic controls; saved results only')

if __name__=='__main__':main()
