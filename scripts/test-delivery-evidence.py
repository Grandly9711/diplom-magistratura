#!/usr/bin/env python3
"""Tamper disposable packet copies and synthetic Go traces, never old evidence.

Rehashing models internal producer consistency; no log signature, independent
coverage or fresh Docker/KMS run is inferred. The same oracles may explicitly
run the historical checker to reproduce EV-03 before the current policy.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
PACKET='TRUST-STATE-DELIVERY-implementation-2026-11-08-evidence'
archive=runpy.run_path(str(ROOT/'scripts/archived-evidence.py'))
spec=importlib.util.spec_from_file_location('go_evidence_policy',ROOT/'scripts/evidence_policy.py');policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
LEGACY='--legacy' in sys.argv
if LEGACY:sys.argv.remove('--legacy')

def event(action,**extra):return dict(Action=action,Package='probe',**extra)
def green():return [event('start'),event('run',Test='TestA'),event('pass',Test='TestA'),event('run',Test='TestSkip'),event('skip',Test='TestSkip'),event('pass')]
class GoLifecycleTests(unittest.TestCase):
 """Exercise parsing of Go test events and the recorded process status.

 Package or test failure must remain visible even if other expected pass events are
 present.
 """
 def check_trace(self,data,code=0,**kwargs):
  with tempfile.TemporaryDirectory(prefix='aprime-json-go-') as tmp:
   p=Path(tmp)/'go.jsonl';p.write_text('\n'.join(json.dumps(x) for x in data)+'\n');return policy.validate_go(p,code,**kwargs)
 def test_green_pass_and_real_skip(self):self.assertEqual(self.check_trace(green()),dict(packages=1,test_pass=1,test_skip=1,test_fail=0))
 def test_green_rejects_fail_even_when_all_passes_remain(self):
  with self.assertRaises(policy.EvidenceError):self.check_trace(green()+[event('fail',Test='TestContradiction')])
 def test_green_rejects_package_fail(self):
  with self.assertRaises(policy.EvidenceError):self.check_trace(green()+[event('fail')])
 def test_green_rejects_open_package_or_test(self):
  for data in [green()[:-1],green()[:2],green()+[dict(Action='start',Package='unfinished')]]:
   with self.subTest(data=data),self.assertRaises(policy.EvidenceError):self.check_trace(data)
 def test_green_rejects_duplicate_or_missing_test_terminal(self):
  for data in [green()[:3]+[event('pass',Test='TestA')]+green()[3:],[green()[0],green()[2],green()[-1]],[green()[0],green()[1],green()[-1]]]:
   with self.subTest(data=data),self.assertRaises(policy.EvidenceError):self.check_trace(data)
 def test_green_rejects_failure_frame_with_pass_action(self):
  data=green();data.insert(-1,event('output',Output='FAIL\tprobe\n',OutputType='frame'))
  with self.assertRaises(policy.EvidenceError):self.check_trace(data)
 def test_output_requires_active_test(self):
  data=green();data.insert(-1,event('output',Test='TestNotRun',Output='stray output'))
  with self.assertRaises(policy.EvidenceError):self.check_trace(data)
 def test_build_and_malformed_events_are_not_semantic_red(self):
  for item in [dict(Action='build-fail',ImportPath='probe'),dict(Action='unknown',Package='probe')]:
   with self.subTest(item=item),self.assertRaises(policy.EvidenceError):self.check_trace([item],1,failed_test='TestA',diagnostic='named')
 def test_named_red_closes_test_and_package(self):
  data=[event('start'),event('run',Test='TestA'),event('output',Test='TestA',Output='named semantic assertion\n'),event('fail',Test='TestA'),event('fail')];self.assertEqual(self.check_trace(data,1,failed_test='TestA',diagnostic='named semantic assertion')['test_fail'],1)
  for changed in [data[:-1],[e for e in data if e.get('Action')!='output']]:
   with self.subTest(changed=changed),self.assertRaises(policy.EvidenceError):self.check_trace(changed,1,failed_test='TestA',diagnostic='named semantic assertion')
 def test_wrong_receipt_and_raw_json_corruption_refuse(self):
  with self.assertRaises(policy.EvidenceError):self.check_trace(green(),1)
  for text in ['not JSON\n','{"Action":"start","Action":"pass","Package":"probe"}\n','{"Action":']:
   with tempfile.TemporaryDirectory(prefix='aprime-bad-json-') as tmp:
    p=Path(tmp)/'go.jsonl';p.write_text(text)
    with self.assertRaises(policy.EvidenceError):policy.validate_go(p,0)

class PacketRegressionTests(unittest.TestCase):
 """Check acceptance of the original delivery packet and rejection after controlled
 changes to its event history.

 Rehashing an altered input alone cannot make the run a successful delivery result.
 """
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix='aprime-packet-policy-');self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)/'handoff'/PACKET;archive['export'](PACKET,self.base)
 def run_checker(self,optimized=False):
  environment=dict(os.environ,GIT_DIR=archive['git_bytes']('rev-parse','--absolute-git-dir').decode().strip(),GIT_WORK_TREE=self.tmp.name,GIT_OPTIONAL_LOCKS='0')
  command=[sys.executable,'-I','-B']+(['-O'] if optimized else [])
  command+=[str(self.base/'verify-packet.py')] if LEGACY else [str(ROOT/'scripts/check-delivery-evidence.py'),'--packet',str(self.base)]
  return subprocess.run(command,cwd=ROOT,env=environment,capture_output=True,text=True,timeout=30)
 def rehash(self,relative):
  p=self.base/'manifest.json';m=json.loads(p.read_text());b=(self.base/relative).read_bytes();item=next(e for e in m['artifacts'] if e['path']==relative);item.update(digest='sha256:'+hashlib.sha256(b).hexdigest(),bytes=len(b));p.write_text(json.dumps(m,indent=2)+'\n')
 def append(self,path,items):
  with (self.base/path).open('a') as f:
   for e in items:f.write(json.dumps(e)+'\n')
  self.rehash(path)
 def require_rejection(self):
  r=self.run_checker();self.assertEqual(r.returncode,1,r.stdout+r.stderr);self.assertNotIn('PASS:',r.stdout)
 def test_original_packet_remains_accepted(self):
  r=self.run_checker();self.assertEqual(r.returncode,0,r.stderr);self.assertIn('PASS:',r.stdout)
 def test_rehashed_root_fail_is_rejected(self):
  self.append('root-checks/race.stdout',[event('fail',Test='TestContradictoryFailure')]);self.require_rejection()
 def test_rehashed_incomplete_extra_lifecycle_is_rejected(self):
  self.append('root-checks/race.stdout',[dict(Action='start',Package='unfinished'),dict(Action='run',Package='unfinished',Test='TestNotFinished')]);self.require_rejection()
 def test_rehashed_restored_mutant_fail_is_rejected(self):
  self.append('mutants-qualified/restored.jsonl',[event('fail',Test='TestContradiction')]);self.require_rejection()
 def test_rehashed_green_route_fail_is_rejected(self):
  self.append('route-green/test.jsonl',[event('fail',Test='TestContradiction')]);self.require_rejection()
 def test_rehashed_source_still_must_match_git(self):
  p=self.base/'manifest.json';m=json.loads(p.read_text());e=next(x for x in m['sources'] if x['path']=='internal/aprime/adapters/truststatehttp/client.go');f=self.base/e['snapshot'];f.write_bytes(f.read_bytes()+b'\n// changed source\n');e['digest']='sha256:'+hashlib.sha256(f.read_bytes()).hexdigest();p.write_text(json.dumps(m,indent=2)+'\n');self.rehash(e['snapshot']);self.require_rejection()
 @unittest.skipIf(LEGACY,'new policy must not execute untrusted replacement checker')
 def test_rehashed_checker_is_not_executed(self):
  sentinel=Path(self.tmp.name)/'executed';(self.base/'verify-packet.py').write_text('from pathlib import Path\nPath('+repr(str(sentinel))+').write_text("executed")\n');self.rehash('verify-packet.py');self.require_rejection();self.assertFalse(sentinel.exists())
 @unittest.skipIf(LEGACY,'historical assertions are preserved, not optimized')
 def test_python_optimization_does_not_remove_policy(self):
  self.append('root-checks/race.stdout',[event('fail',Test='TestContradiction')]);r=self.run_checker(optimized=True);self.assertEqual(r.returncode,1,r.stdout+r.stderr);self.assertNotIn('PASS:',r.stdout)

if __name__=='__main__':unittest.main()
