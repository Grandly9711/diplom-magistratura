#!/usr/bin/env python3
"""Regress evidence acceptance, not deployment behavior or independent coverage.

Only disposable report/source trees change. The delivery probe runs its real
main and actual __main__ entry with a fixture Lab; footer probes cover the other
current live runners without claiming a real Docker leak or fresh lab execution.
"""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[1]
RUNNERS=tuple('conformance/'+name+'/check.py' for name in (
 'absencefinalization','checkpointfloor','executor','executorjoin','executorkind',
 'executorpolicy','floorrecovery','observationmatch','observationselection',
 'outcomecurrent','outcomefreeze','outcomepreparation','outcomesign','outcomeverify',
 'releaseadmission','truststatedelivery','truststatepublish'))

def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def entry(path,namespace):
 """Execute the real source entry, including whether it propagates main's return."""
 tree=ast.parse(path.read_text());guard=tree.body[-1]
 if not isinstance(guard,ast.If):raise RuntimeError('runner entry changed')
 namespace['__name__']='__main__'
 exec(compile(ast.Module(body=[guard],type_ignores=[]),str(path),'exec',optimize=0),namespace)

def delivery_child(output,cleanup,case_failure):
 path=ROOT/'conformance/truststatedelivery/check.py';runner=load('delivery_acceptance_probe',path)
 class FinishedLab:
  def __init__(self,out,tmp,args):
   self.current_binary=tmp;(tmp/'aprime-trust-state-fetch').write_bytes(b'fixture-not-a-production-binary')
   self.p=SimpleNamespace(versions={},source_digests={},run=SimpleNamespace(commands=[]),stand=SimpleNamespace(commands=[]));self.floor=SimpleNamespace(commands=[])
   self.checks=['fixture-required-check-finished'];self.final_heads=self.expiry=self.feed_pins={}
   self.fetch_processes=self.feed_processes=self.fenced_processes=[];self.delivery_faults=self.delivery_controls=self.source_events=self.publications=[]
  def setup(self):pass
  def cases_delivery(self):
   if case_failure:raise RuntimeError('fixture required check failed')
  def close(self):
   if cleanup=='exception':raise RuntimeError('fixture cleanup exception')
   return cleanup=='true'
 runner.Lab=FinishedLab;sys.argv=[str(path),'--output',output,'--kind','/unused','--kubectl','/unused'];entry(path,runner.__dict__)

def footer_child(relative,value,cleanup):
 path=ROOT/relative;tree=ast.parse(path.read_text());main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main');last_try=max(i for i,n in enumerate(main.body) if isinstance(n,ast.Try));main.body=main.body[last_try+1:]
 main.args=ast.arguments(posonlyargs=[],args=[],vararg=None,kwonlyargs=[],kw_defaults=[],kwarg=None,defaults=[])
 report={'checks':['fixture'],'cases':['fixture']}
 if value!='missing':report['passed']=json.loads(value)
 if cleanup!='missing':report['cleanup']=json.loads(cleanup)
 namespace={'report':report};exec(compile(ast.fix_missing_locations(ast.Module(body=[main],type_ignores=[])),str(path),'exec',optimize=0),namespace);entry(path,namespace)

class RunnerExitTests(unittest.TestCase):
 def test_actual_delivery_main_rejects_false_cleanup(self):
  self.probe_delivery('false',False,False)
 def test_actual_delivery_main_accepts_complete_success(self):
  self.probe_delivery('true',False,True)
 def test_actual_delivery_main_rejects_required_case_failure(self):
  self.probe_delivery('true',True,False)
 def test_actual_delivery_main_rejects_cleanup_exception(self):
  self.probe_delivery('exception',False,False)
 def probe_delivery(self,cleanup,bad_case,want_success):
  with tempfile.TemporaryDirectory(prefix='aprime-exit-probe-') as tmp:
   out=Path(tmp)/'result';r=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--delivery-child',str(out),cleanup,str(int(bad_case))],capture_output=True,text=True,timeout=20);report=json.loads((out/'report.json').read_text())
   self.assertEqual(report['passed'],want_success)
   if want_success:self.assertEqual(r.returncode,0,r.stderr);self.assertIn('PASS:',r.stdout)
   else:self.assertEqual(r.returncode,1,r.stdout+r.stderr);self.assertNotIn('PASS:',r.stdout)
 def test_all_current_live_footer_and_entry_statuses(self):
  for path in RUNNERS:
   for passed,cleanup,success in [('true','true',True),('false','false',False),('true','false',False),('missing','true',False),('1','true',False),('"false"','true',False)]:
    with self.subTest(runner=path,passed=passed,cleanup=cleanup):
     r=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--footer-child',path,passed,cleanup],capture_output=True,text=True,timeout=10)
     self.assertEqual(r.returncode,0 if success else 1,r.stdout+r.stderr)
     self.assertIn('PASS:' if success else 'FAIL:',r.stdout)
     if not success:self.assertNotIn('PASS:',r.stdout)

if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='--delivery-child':delivery_child(sys.argv[2],sys.argv[3],bool(int(sys.argv[4])))
 elif len(sys.argv)>1 and sys.argv[1]=='--footer-child':footer_child(sys.argv[2],sys.argv[3],sys.argv[4])
 else:unittest.main()
