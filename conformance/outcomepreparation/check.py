#!/usr/bin/env python3
"""Owned ordinary Docker PG/kind: qualified proof -> unsigned Statement only.

CI context is retained before dispatch. No KMS/signing/publication capability is
introduced; process output and every negative case must leave state unchanged.
"""
import argparse
import copy
import datetime as dt
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('outcome_absence',ROOT/'conformance/absencefinalization/check.py')
absence=importlib.util.module_from_spec(spec);spec.loader.exec_module(absence)
common,kind,joined,m,q=absence.common,absence.kind,absence.joined,absence.m,absence.q
MIGRATION=ROOT/'sql/operationstore/019_absence_outcome_read.sql'


class Suite(absence.Suite):
 """Own a new terminal case; actual runtime roles never gain private-key mounts."""
 def setup(self):
  super().setup();self.preparations=[];self.prepared_statements=[];self.forged_terminal=None
  self.stand.script('release_template',MIGRATION.read_text())
  paths=[MIGRATION,Path(__file__)]+list((ROOT/'cmd/aprime-outcome-prepare').glob('*.go'))
  self.source_digests.update({str(p.relative_to(ROOT)):common.digest(p.read_bytes()) for p in paths})
  self.run.checked_container([(ROOT,'/src',True),(Path('/tmp/aprime-pg-modcache'),'/modules',True),(self.temporary/'policy-cache','/cache',False),(self.binary,'/bin-out',False)],['go','build','-buildvcs=false','-trimpath','-o','/bin-out/aprime-outcome-prepare','./cmd/aprime-outcome-prepare'],env=['GOTOOLCHAIN=local','GOPROXY=off','GOSUMDB=off','GOMODCACHE=/modules','GOCACHE=/cache','CGO_ENABLED=0'],work='/src')

 def flow(self,*args,**kwargs):
  f,inputs=super().flow(*args,**kwargs);self.retained=copy.deepcopy(inputs['Context']);return f,inputs

 def prepare(self,request):
  (self.observation_clients['controller']/'prepare.json').write_bytes(common.encoded(request));run=self.process_match('controller','/binary/aprime-outcome-prepare','/client/config.json','/client/prepare.json');self.preparations.append(dict(request=copy.deepcopy(request),process=run));return run

 def refuse(self,request):
  run=self.prepare(request);assert run['exitCode']==1 and not run['stdout'],run

 def cases(self):
  f,sid=self.flow_absence('unsigned-outcome');terminal=self.final_request(f,sid)
  request=dict(FinalizationID=terminal['CommandID'],PlanID=f.pid,PlanDigest=f.digest,AttemptVersion=4,OperationVersion=2,Context=copy.deepcopy(self.retained),Work=copy.deepcopy(self.expected))
  self.refuse(request);self.mark('nonterminal-selected-proof-produces-no-outcome-statement')
  run=self.finalize(terminal);assert run['exitCode']==0,run;receipt=json.loads(run['stdout']);request['OperationVersion']=receipt['OperationVersion'];self.terminal_state(f,terminal['CommandID'])
  before=self.projection(f);run=self.prepare(request);assert run['exitCode']==0,run
  first=json.loads(run['stdout']);assert first['unsigned'] is True and first['payloadType']=='application/vnd.in-toto+json';statement=first['statement'];p=statement['predicate'];b=p['terminal']['Binding']
  assert statement['_type']=='https://in-toto.io/Statement/v1' and statement['subject']==[dict(name='oci-artifact',digest=dict(sha256='a'*64))]
  assert p['verdict']=='reconciled_absent' and p['observedState']=='currently_absent' and p['effectHistory']=='unknown' and p['target']['presence']=='absent' and 'uid' not in p['target']
  captured=self.captures[-1];assert p['witness']['payload']==captured['saved']['payload'].replace('\n','') and p['witness']['envelope']==captured['saved']['envelope'].replace('\n','') and p['witness']['responseBody']==captured['responseBody'].replace('\n','')
  # The hash covers the exact inner bytes emitted by the production process.
  text=run['stdout'];start=text.index('"statement":')+len('"statement":');_,length=json.JSONDecoder().raw_decode(text[start:]);exact=text[start:start+length].encode();assert common.digest(exact)==first['digest'];self.prepared_statements.append(dict(digest=first['digest'],statement=statement))
  (self.out/'statement.json').write_bytes(exact);(self.out/'independent-request.json').write_bytes(common.encoded(request,True));self.mark('production-preparation-reverifies-exact-proof-and-retained-CI-context')
  time.sleep(.05);again=self.prepare(request);assert again['exitCode']==0 and again['stdout']==run['stdout'],again;self.mark('repeated-production-read-keeps-exact-statement-bytes-and-digest')
  faults={
   'client':('Context','Expected','clientRequestID'), 'principal':('Context','Intent','principal'),
   'revision':('Context','Expected','sourceRevision'), 'transport':('Context','Expected','transportProfile'),
   'attempt':('Work','AttemptID'), 'plan':('PlanDigest',), 'target':('Work','TargetDigest'),
   'artifact':('Context','Expected','artifactDigest'), 'terminal-version':('AttemptVersion',),
  }
  for name,path in faults.items():
   bad=copy.deepcopy(request);parent=bad
   for key in path[:-1]:parent=parent[key]
   value=parent[path[-1]];parent[path[-1]]=value+1 if isinstance(value,int) else ('b'*40 if name=='revision' else 'foreign')
   self.refuse(bad)
  self.mark('foreign-client-principal-revision-transport-attempt-plan-target-artifact-and-version-refused')
  for isolation in ('REPEATABLE READ','SERIALIZABLE'):
   f.c.controller.ok('BEGIN ISOLATION LEVEL '+isolation+';')
   try:f.c.controller.expect(f"SELECT pipeline_api.read_absence_outcome('{terminal['CommandID']}');",'22023','requires READ COMMITTED','outcome stale snapshot accepted')
   finally:f.c.controller.ok('ROLLBACK;')
  self.mark('outcome-loader-refuses-unsupported-snapshot-isolation')
  for role in ('opstore_witness','admit_worker_a',joined.EXECUTOR):f.c.connect(role).expect(f"SELECT pipeline_api.read_absence_outcome('{terminal['CommandID']}');",'42501','permission denied','foreign runtime read qualified outcome')
  self.mark('only-scoped-Controller-can-resolve-qualified-terminal-proof')
  for fault,change,diagnostic,state in (
   ('scope',f"scope_id='{m.ad.SCOPE_B}'",'qualified absence outcome missing in scope','23514'),
   ('OID',"role_oid='admit_guard_a'::regrole::oid",'observation principal denied','42501')):
   f.c.admin.ok("UPDATE pipeline_admission.observation_principals SET "+change+" WHERE login='opstore_controller';")
   try:f.c.controller.expect(f"SELECT pipeline_api.read_absence_outcome('{terminal['CommandID']}');",state,diagnostic,'foreign Controller '+fault+' resolved proof')
   finally:f.c.admin.ok(f"UPDATE pipeline_admission.observation_principals SET scope_id='{m.ad.SCOPE_A}',role_oid='opstore_controller'::regrole::oid WHERE login='opstore_controller';")
  self.mark('Controller-registration-scope-and-actual-LOGIN-OID-are-enforced')
  # Terminal valid is historically write-once in this bundle. Prove that rule,
  # then use the actual SecurityOperator revocation API for a later trust change.
  saved=captured['saved'];f.c.controller.expect(f"SELECT pipeline_api.record_evidence_signature_check('{saved['receipt']['verificationId']}','ed25519/dsse-v1','aprime-observation/v1','{saved['payloadDigest']}','{self.witness_key_digest}','invalid','outcome refusal test','outcome-preparation','{self.bundle}');",'23505','signature check already final','terminal valid check overwritten')
  assert before==self.projection(f);self.mark('same-bundle-terminal-valid-check-cannot-be-overwritten')
  f.c.connect('opstore_security').ok(f"SELECT pipeline_security.revoke_witness_key('{m.base.KEY}','revoked','outcome preparation refusal','test-operator');")
  changed=self.projection(f);self.refuse(request);assert changed==self.projection(f);self.mark('actual-SecurityOperator-key-revocation-blocks-preparation-without-state-write')
  bp,cp=json.loads(before),json.loads(changed)
  assert all(bp[k]==cp[k] for k in ('attempt','operation','journal','qualified','proofs'));self.mark('all-preparation-processes-leave-terminal-state-journal-and-proofs-unchanged')
  # Hostile byte admission uses the Witness DB capability but an unrelated
  # issuer key. Controller DB APIs then forge valid/selection/terminal metadata.
  # This deliberately demonstrates why those rows cannot confer signing trust.
  badf,oldsid=self.flow_absence('forged-terminal-outcome');old=self.captures[-1];pending=self.issue(badf);self.bad_answer(badf,pending,old)
  live=json.loads(badf.c.controller.value(f"SELECT pipeline_api.load_observation_selection('{badf.aid}');"));saved=live['current']['saved'];ctx=saved['context'];challenge=ctx['challenge'];sid=str(uuid.uuid4())
  binding=copy.deepcopy(json.loads(badf.c.controller.value(f"SELECT pipeline_api.read_observation_selection('{oldsid}');"))['Binding'])
  until=min(dt.datetime.fromisoformat(challenge['expiresAt'].replace('Z','+00:00')),dt.datetime.fromisoformat(saved['receipt']['receivedAt'].replace('Z','+00:00'))+dt.timedelta(milliseconds=ctx['maxAgeMilliseconds']))
  binding.update(SelectionID=sid,Round=live['current']['round'],RequestID=pending,VerificationID=saved['receipt']['verificationId'],PayloadDigest=saved['payloadDigest'],SignatureDigest=saved['signatureDigest'],ResponseDigest=saved['actualDigest'],ValidUntil=until.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f').rstrip('0').rstrip('.')+'Z')
  badf.c.controller.ok(f"SELECT pipeline_api.record_observation_selection('{badf.aid}',{q(json.dumps(dict(Binding=binding,Conditions=live['conditions'])))}::jsonb);")
  terminal=self.final_request(badf,sid);command=dict(CommandID=terminal['CommandID'],SelectionID=sid,Binding=binding,Conditions=terminal['Conditions'])
  receipt=json.loads(badf.c.controller.value(f"SELECT pipeline_api.finalize_observed_absence('{badf.aid}',{q(json.dumps(command))}::jsonb);"))
  self.forged_terminal=json.loads(badf.c.controller.value(f"SELECT pipeline_api.read_absence_outcome('{terminal['CommandID']}');"));assert self.forged_terminal['attemptState']=='reconciled_absent'
  request=dict(FinalizationID=terminal['CommandID'],PlanID=badf.pid,PlanDigest=badf.digest,AttemptVersion=receipt['Version'],OperationVersion=receipt['OperationVersion'],Context=copy.deepcopy(self.retained),Work=copy.deepcopy(self.expected))
  before=self.projection(badf);self.refuse(request);assert before==self.projection(badf);self.mark('forged-valid-selected-and-qualified-terminal-metadata-cannot-replace-actual-Witness-crypto')
  events=self.kubernetes.audit();creates=[e for e in events if e.get('userAgent')=='aprime-executor/v1'];gets=[e for e in events if e.get('userAgent')=='aprime-observation-witness/v1'];assert len(creates)==2 and all(e['verb']=='create' and e['responseStatus']['code']==201 for e in creates);assert len(gets)==2 and all(e['verb']=='get' and e['requestURI']==kind.kube.TARGET and e['responseStatus']['code']==404 for e in gets)
  assert not json.loads(self.kubernetes.kube('-n','test-ns','get','pods','-o','json'))['items'];self.mark('actual-audit-two-Creates-two-exact-404-GETs-no-preparation-I-O-or-Pods')


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--kind',type=Path,required=True);parser.add_argument('--kubectl',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False);report=dict(passed=False);suite=None
 try:
  with tempfile.TemporaryDirectory(prefix='aprime-outcome-preparation-') as tmp:
   suite=Suite(out,'golang:latest','postgres:latest',Path(tmp),'172.30.223.0/24',kind=str(args.kind.resolve()),kubectl=str(args.kubectl.resolve()),kind_subnet='172.30.226.0/24')
   try:suite.setup();suite.cases();report.update(passed=True,versions=suite.versions,binaryDigest=common.digest((suite.binary/'aprime-outcome-prepare').read_bytes()))
   finally:report['cleanup']=suite.close()
 except Exception as error:report['error']=type(error).__name__+': '+str(error);raise
 finally:
  if suite:report.update(checks=suite.checks,preparations=getattr(suite,'preparations',[]),statements=getattr(suite,'prepared_statements',[]),forgedTerminal=getattr(suite,'forged_terminal',None),terminalProcesses=getattr(suite,'terminal_processes',[]),completions=getattr(suite,'completions',[]),captures=getattr(suite,'captures',[]),commands=suite.run.commands,sqlCommands=suite.stand.commands,sourceDigests=suite.source_digests,sqlSessions=[dict(name=c.name,transcript=c.transcript) for c in suite.all_cases])
  report['passed']=report['passed'] and report.get('cleanup',False);(out/'report.json').write_bytes(common.encoded(report,True))
 if report.get('passed') is not True or report.get('cleanup') is not True:
  print('FAIL: mandatory checks or cleanup did not pass',flush=True)
  return 1
 print('PASS: '+str(len(report['checks']))+' outcome preparation cases; cleanup='+str(report['cleanup']),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
