#!/usr/bin/env python3
"""Regress evidence acceptance, not deployment behavior or independent coverage.

Only disposable report/source trees change. The delivery probe runs its real
main and actual __main__ entry with a fixture Lab; footer probes cover the other
current live runners without claiming a real Docker leak or fresh lab execution.
Inventory probes run the actual gate main on a disposable source tree with
fixture command receipts; they do not substitute for Go/historical/live checks.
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
  """Provide a deterministic harness child for testing propagation of case and cleanup
  status.

  Its synthetic files satisfy fixture wiring while the test selects the exact failure to
  expose at the command boundary.
  """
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
 """Run the delivery entry point against a controlled child to check its exit status.

 A failed case or incomplete cleanup must reach the caller even if other observations
 succeeded.
 """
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

class SourceInventoryTests(unittest.TestCase):
 """Check that the source gate tracks executable inputs, fixtures and schemas and binds
 the receipt to the observed working tree.

 Cases change individual inputs to distinguish a reproducible receipt from a stale one.
 """
 inputs=('main.go','extra.go','go.mod','go.sum','go.work','go.work.sum',
         'cmd/probe/main.go','internal/probe/testdata/vector.json',
         'conformance/probe/state.schema.json','conformance/probe/testdata/digest.sha256',
         'internal/probe/testdata/blob','conformance/probe/go.sum',
         'scripts/fixtures/example.yaml','sql/schema.sql','k8s/argocd/secureworkload-health.lua',
         'k8s/argocd/Kustomization','k8s/argocd/status-rehearsal/platform/access.yaml',
         'internal/aprime/adapters/secureworkload/go.mod','internal/aprime/adapters/secureworkload/testdata/secureworkload.yaml')
 def fixture(self,root):
  for relative in self.inputs:
   path=root/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture input: '+relative+'\n')
  gate=load('source_inventory_probe',ROOT/'scripts/check-aprime.py');gate.ROOT=root;return gate
 def run_gate(self,gate,output,change=None,flags=()):
  def command(args,**kwargs):
   if change:change(args)
   return SimpleNamespace(returncode=0,stdout='',stderr='')
  gate.subprocess=SimpleNamespace(run=command,SubprocessError=subprocess.SubprocessError)
  previous=sys.argv;sys.argv=[str(ROOT/'scripts/check-aprime.py'),'--output',str(output),*flags]
  try:
   with contextlib.redirect_stdout(io.StringIO()):code=gate.main()
  finally:sys.argv=previous
  return code,json.loads((output/'checks.json').read_text())
 def test_inventory_covers_executable_dependencies_fixtures_and_schemas(self):
  with tempfile.TemporaryDirectory(prefix='aprime-source-inventory-') as tmp:
   gate=self.fixture(Path(tmp));inventory=gate.sources()
   for path in self.inputs:
    with self.subTest(path=path):self.assertIn(path,inventory)
 def test_gate_accepts_unchanged_fixture_receipts(self):
  with tempfile.TemporaryDirectory(prefix='aprime-source-unchanged-') as tmp:
   root=Path(tmp);gate=self.fixture(root);code,report=self.run_gate(gate,root/'evidence');self.assertEqual(code,0);self.assertTrue(report['sources_unchanged']);self.assertTrue(report['accepted'])
 def test_envtest_supplies_the_snapshots_checked_by_argocd(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   out=root/'receipts'
   code,report=self.run_gate(self.fixture(root),out,flags=('--envtest-assets',str(root/'bin'),'--argocd','argocd'))
   self.assertEqual(code,0)
   rows={r['name']:r for r in report['checks']}
   writer=rows['secureworkload-envtest']
   self.assertEqual(writer['cwd'],'internal/aprime/adapters/secureworkload')
   self.assertIn('-tags=envtest',writer['command'])
   self.assertIn('PublicationReplayEvidence',writer['command'][-2])
   self.assertIn('StorePublication',writer['command'][-2])
   self.assertEqual(Path(writer['env']['APRIME_STORE_PUBLICATION_DIR']),out/'store-publication')
   self.assertIn('IntakeObservations',writer['command'][-2])
   self.assertEqual(Path(writer['env']['APRIME_INTAKE_OBSERVATIONS']),out/'intake-observations')
   replay=Path(writer['env']['APRIME_STATUS_REPLAY_DIR'])
   self.assertEqual(replay,out/'status-replay')
   self.assertEqual(rows['status-replay-evidence']['command'][4:7],[str(replay/'capture'),'--verified',str(replay/'verified.json')])
   self.assertEqual(writer['env']['APRIME_ENVTEST_ASSETS'],str(root/'bin'))
   rehearsal=rows['secureworkload-rehearsal']
   self.assertEqual(rehearsal['cwd'],writer['cwd'])
   self.assertIn('-tags=rehearsal',rehearsal['command'])
   self.assertEqual(rehearsal['env'],{'APRIME_KUBECTL':str(root/'bin/kubectl'),'APRIME_ARGOCD':'argocd'})
   self.assertEqual(rows['argocd-envtest-health']['command'][-2:],['--snapshots',writer['env']['APRIME_GITOPS_SNAPSHOTS']])
   self.assertEqual(rows['argocd-issued-health']['command'][-2:],['--issued-snapshots',writer['env']['APRIME_GITOPS_SNAPSHOTS']])
   self.assertEqual(rows['argocd-retain-health']['command'][-2:],['--retain-snapshots',str(out/'store-publication/capture')])
 def test_gate_rejects_changed_input_despite_successful_receipts(self):
  for relative in self.inputs:
   with self.subTest(path=relative),tempfile.TemporaryDirectory(prefix='aprime-source-changed-') as tmp:
    root=Path(tmp);gate=self.fixture(root)
    def change(args):
     if args[:2]==['go','build']:(root/relative).write_text('changed during fixture build\n')
    code,report=self.run_gate(gate,root/'evidence',change);self.assertEqual(code,1);self.assertFalse(report['sources_unchanged']);self.assertFalse(report['accepted'])
 def test_gate_rejects_added_and_deleted_input(self):
  for operation in ('add','delete'):
   with self.subTest(operation=operation),tempfile.TemporaryDirectory(prefix='aprime-source-path-change-') as tmp:
    root=Path(tmp);gate=self.fixture(root)
    def change(args):
     if args[:2]!=['go','build']:return
     if operation=='add':(root/'cmd/probe/added.go').write_text('new input\n')
     else:(root/'cmd/probe/main.go').unlink()
    code,report=self.run_gate(gate,root/'evidence',change);self.assertEqual(code,1);self.assertFalse(report['sources_unchanged'])
 def test_gate_retains_drift_seen_between_commands(self):
  with tempfile.TemporaryDirectory(prefix='aprime-source-restored-') as tmp:
   root=Path(tmp);gate=self.fixture(root);path=root/'main.go';original=path.read_bytes()
   def change(args):
    if args[:2]==['go','build']:path.write_bytes(original+b'changed\n')
    if args[:2]==['go','vet']:path.write_bytes(original)
   code,report=self.run_gate(gate,root/'evidence',change);self.assertEqual(code,1);self.assertFalse(report['sources_unchanged']);self.assertEqual(report['sources_before'],report['sources_after'])
 def test_runtime_bytecode_is_not_source_drift(self):
  with tempfile.TemporaryDirectory(prefix='aprime-source-bytecode-') as tmp:
   root=Path(tmp);gate=self.fixture(root)
   def change(args):
    if args[:2]==['go','build']:
     path=root/'scripts/__pycache__/probe.cpython.pyc';path.parent.mkdir(parents=True);path.write_bytes(b'generated bytecode')
   code,report=self.run_gate(gate,root/'evidence',change);self.assertEqual(code,0);self.assertTrue(report['sources_unchanged'])
 def test_output_cannot_hide_inside_source_tree(self):
  with tempfile.TemporaryDirectory(prefix='aprime-source-output-') as tmp:
   root=Path(tmp);gate=self.fixture(root);output=root/'cmd/probe/generated-evidence'
   with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as error:self.run_gate(gate,output)
   self.assertEqual(error.exception.code,2);self.assertFalse(output.exists())

if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='--delivery-child':delivery_child(sys.argv[2],sys.argv[3],bool(int(sys.argv[4])))
 elif len(sys.argv)>1 and sys.argv[1]=='--footer-child':footer_child(sys.argv[2],sys.argv[3],sys.argv[4])
 else:unittest.main()
