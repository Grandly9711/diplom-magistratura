#!/usr/bin/env python3
"""Offline checks for the collect-only Witness runtime, never an existing cluster.

--unit uses loopback TLS and mutation copies. --postgres creates and removes an
owned container using an already cached image (--pull=never). Neither mode
installs tools, downloads modules or contacts a user database/cluster.
"""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
GO='/usr/local/go/bin/go'
MIGRATION=ROOT/'sql/operationstore/013_observation_bytes.sql'

def run(command, cwd, env=None):
    p=subprocess.run(command,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=180)
    return {'command':command,'exit':p.returncode,'output':p.stdout}

def local_images(postgres_ref,process_ref):
    """Freeze two operator-selected cached images before creating any stand.

    Mutable tags, including latest, are inspected once and then replaced by
    immutable local IDs. Missing images fail preparation; this runner never pulls.
    Only public image identifiers are recorded, not image environment variables.
    """
    images={}
    for purpose,reference in [('postgres',postgres_ref),('process',process_ref)]:
        try:
            result=subprocess.run(['docker','image','inspect',reference],capture_output=True,text=True,timeout=20)
            if result.returncode:raise ValueError('image unavailable')
            info=json.loads(result.stdout)
            if len(info)!=1 or not re.fullmatch(r'sha256:[0-9a-f]{64}',info[0]['Id']):raise ValueError('invalid image ID')
            images[purpose]={'requested':reference,'Id':info[0]['Id'],'RepoDigests':info[0].get('RepoDigests',[])}
        except (OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError) as error:
            raise RuntimeError('local Docker image unavailable: '+reference) from error
    return images

def unit(out):
    env=dict(os.environ,GOTOOLCHAIN='local',GOPROXY='off',GOSUMDB='off',GOMODCACHE='/tmp/aprime-pg-modcache',GOCACHE=str(ROOT/'tmp/go-cache'))
    image_tests=run([sys.executable,'-I','-B',str(ROOT/'conformance/observation/test_images.py')],ROOT,env)
    (out/'image-unit.json').write_text(json.dumps(image_tests,indent=2));assert image_tests['exit']==0,image_tests['output']
    network_tests=run([sys.executable,'-I','-B',str(ROOT/'conformance/observation/test_kind_stand.py')],ROOT,env)
    (out/'kind-unit.json').write_text(json.dumps(network_tests,indent=2));assert network_tests['exit']==0,network_tests['output']
    green=run([GO,'test','-count=1','-race','./conformance/observation','./internal/aprime/application/observation','./internal/aprime/adapters/observationstore','./internal/aprime/bootstrap/observation','./internal/architecture'],ROOT,env)
    (out/'unit.json').write_text(json.dumps(green,indent=2));assert green['exit']==0,green['output']
    mutants=[
      ('pin','internal/aprime/adapters/securetls/config.go','if "sha256:"+hex.EncodeToString(actual[:]) != o.LeafSPKIDigest {','if false && "sha256:"+hex.EncodeToString(actual[:]) != o.LeafSPKIDigest {','./conformance/observation','TestTLSBeforeHTTPRequest/pin','trust failure sent an HTTP request'),
      ('fresh','internal/aprime/adapters/kubeobserve/reader.go','http.MethodGet, endpoint, nil','http.MethodGet, endpoint+"?resourceVersion=0", nil','./conformance/observation','TestFreshExactRead','fresh exact read lost identity or URI'),
      ('timeout','internal/aprime/adapters/kubeobserve/reader.go','response, err := r.client.Do(request)\n\tif err != nil {\n\t\treturn obs.Snapshot{}, ErrRead','response, err := r.client.Do(request)\n\tif err != nil {\n\t\treturn obs.Snapshot{Presence:"absent"}, nil','./conformance/observation','TestReadFailuresNeverMeanAbsence/timeout','timeout became absence'),
      ('binding','internal/aprime/application/observation/service.go','message.Challenge != stored.Context.Challenge || ','','./internal/aprime/application/observation','TestEverySignedBinding/request','foreign binding accepted'),
      ('verify','internal/aprime/application/observation/service.go','message, err := c.verifier.Verify(ctx, cloneSigned(stored.Signed), c.trust)','message, err := stored.Signed.Message, error(nil)','./internal/aprime/application/observation','TestExactBytesBeforeValid/tampered','wrong check'),
      ('driver-import','internal/architecture/architecture_test.go','if layer == "adapter" && !isTest && strings.Contains(strings.Split(dependency, "/")[0], ".") {','if false && layer == "adapter" && !isTest && strings.Contains(strings.Split(dependency, "/")[0], ".") {','./internal/architecture','TestRuntimeDriverImports','driver boundary'),
    ]
    result=[]
    for name,path,old,new,package,test,diagnostic in mutants:
        scratch=out/('mutant-'+name);scratch.mkdir()
        for folder in ['internal','cmd']:
            shutil.copytree(ROOT/folder,scratch/folder)
        shutil.copytree(ROOT/'conformance/observation',scratch/'conformance/observation')
        for file in ['go.mod','go.sum']:shutil.copyfile(ROOT/file,scratch/file)
        target=scratch/path;source=target.read_text();assert source.count(old)==1,('mutant anchor',name);target.write_text(source.replace(old,new))
        record=run([GO,'test','-count=1','-run','^'+test+'$',package],scratch,env)
        record['name']=name;record['killed']=record['exit']==1 and diagnostic in record['output'] and '[build failed]' not in record['output']
        (out/(name+'.json')).write_text(json.dumps(record,indent=2));assert record['killed'],record
        result.append({'name':name,'killed':True,'oracle':diagnostic})
        shutil.rmtree(scratch) # only this runner's generated mutation copy
    return {'unit':'passed','mutants':result}

def imports():
    file=ROOT/'conformance/operationstore/postgresql/attempt_sessions.py'
    spec=importlib.util.spec_from_file_location('observation_sessions',file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

class LocalStand:
    """Mixin: preflight-frozen PG image ID, loopback publication, no pull fallback."""
    def script(self,database,text):
        result=super().script(database,text)
        # Bind live fixture endpoints before 007 freezes cluster provenance.
        # Accepted SQL and fixture files are used verbatim; only operator data
        # is filled at the pre-admission bootstrap phase.
        if hasattr(self,'bootstrap_pins') and 'INSERT INTO pipeline_core.cluster_identities' in text:
            endpoint,pin=self.bootstrap_pins
            super().script(database,f"UPDATE pipeline_core.cluster_identities SET endpoint_digest='{endpoint}',ca_or_spki_digest='{pin}';")
        return result
    def up(self):
        self.created=True
        self.run(['docker','run','--pull=never','--detach','--name',self.name,'--publish','127.0.0.1::5432','--label','aprime.disposable=observation','-e','POSTGRES_HOST_AUTH_METHOD=reject','-e','POSTGRES_PASSWORD=unused-fixture-password',self.image['Id']])
        deadline=time.monotonic()+45
        while time.monotonic()<deadline:
            p=subprocess.run(['docker','exec',self.name,'pg_isready','-U','postgres'],capture_output=True,timeout=5)
            logs=subprocess.run(['docker','logs',self.name],capture_output=True,text=True,timeout=5)
            if p.returncode==0 and 'PostgreSQL init process complete' in logs.stdout+logs.stderr:break
            time.sleep(.1)
        else:raise RuntimeError('owned PostgreSQL initialization timeout')
        self.version=self.script('postgres','SELECT version();').strip()
        assert 'PostgreSQL 18.' in self.version,self.version

def postgres(out,images,kind=None):
    m=imports();base=m.base
    class Stand(LocalStand,m.hygiene.Stand):
        """Combine the observation fixture's local database setup with the imported
        PostgreSQL harness.

        The enclosing helper owns the resulting disposable instance for the selected
        test profile.
        """
        pass
    stand=Stand(out);stand.image=images['postgres'];report={'accepted':False,'images':images}
    try:
        stand.up();report['postgres']=stand.version;report['image']=stand.image['Id']
        m.install(stand,'observation_before',m.MIGRATION.read_text())
        stand.script('observation_before',MIGRATION.read_text())
        c=base.Case(stand,'observation_before','observation-collection')
        try:
            c.admin.ok(f"INSERT INTO pipeline_admission.observation_principals SELECT 'opstore_witness',oid,'witness','{m.ad.SCOPE_A}','{base.KEY}' FROM pg_roles WHERE rolname='opstore_witness'; INSERT INTO pipeline_admission.observation_principals SELECT 'opstore_controller',oid,'controller','{m.ad.SCOPE_A}',NULL FROM pg_roles WHERE rolname='opstore_controller';")
            f=m.Flow(c);f.dispatch();f.step('verifying',2)
            resource=c.admin.value(f"SELECT resource_id FROM pipeline_core.effects WHERE effect_id='{f.eid}';")
            request=str(uuid.uuid4())
            nonce=c.controller.value(f"SELECT nonce FROM pipeline_api.issue_observation_request('{request}','{f.aid}','{resource}','deployment-read-v1','aprime-observation/v1',60000);")
            info=json.loads(c.witness.value(f"SELECT pipeline_api.load_observation_context('{request}','{base.KEY}');"))
            assert info['challenge']['attemptId']==f.aid
            for role in [f.worker.role,'opstore_controller']:
                c.connect(role).expect(f"SELECT pipeline_api.load_observation_context('{request}','{base.KEY}');",'42501','permission denied','non-Witness loaded collection context')
            payload=b'bounded bytes; cryptography tested by Go';envelope=b'not a DSSE signature';vid,eid=str(uuid.uuid4()),str(uuid.uuid4());h='sha256:'+hashlib.sha256(payload).hexdigest();sig='sha256:'+hashlib.sha256(b'signature').hexdigest()
            args=[request,base.KEY,vid,eid,nonce,'absent','','','sha256:'+hashlib.sha256(b'404').hexdigest()]
            def statement(values=args,v=vid,e=eid,n=nonce):
                params=[request,base.KEY,v,e,n,*values[5:]]
                return 'SELECT pipeline_api.submit_signed_observation('+','.join(m.q(x) for x in params)+",clock_timestamp(),decode('"+payload.hex()+"','hex'),decode('"+envelope.hex()+"','hex'),'"+sig+"');"
            receipt=json.loads(c.witness.value(statement()));assert receipt['verificationId']==vid
            saved=json.loads(c.controller.value(f"SELECT pipeline_api.read_signed_observation('{vid}');"));assert base64.b64decode(saved['payload'])==payload and base64.b64decode(saved['envelope'])==envelope
            assert saved['payloadDigest']==h
            # This privileged synthetic check is ONLY the SQL guard oracle. It is
            # explicitly not evidence that these intentionally invalid bytes verify.
            c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{vid}','ed25519/dsse-v1','aprime-observation/v1','{h}','{base.KEY_MATERIAL}','valid',NULL,'SQL-guard-fixture','{base.BUNDLE}');")
            before=c.admin.value(f"SELECT row_to_json(a) FROM pipeline_core.effect_attempts a WHERE attempt_id='{f.aid}';")
            c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{vid}');",'23514','collection-only observation cannot finalize','collection proof finalized through legacy API')
            assert before==c.admin.value(f"SELECT row_to_json(a) FROM pipeline_core.effect_attempts a WHERE attempt_id='{f.aid}';")
            c.witness.expect(statement(v=str(uuid.uuid4()),e=str(uuid.uuid4())),'23514','already','duplicate request admitted')
            assert c.admin.value('SELECT count(*) FROM pipeline_admission.signed_observations;')=='1'
            m.hygiene.owner_paths(c)
            report['sql_cases']=['scoped context','role ACL','saved exact bytes','payload digest','collection finalization blocked atomically','replay rollback','owner search paths']
            spec=importlib.util.spec_from_file_location('observation_sql_cases',Path(__file__).with_name('sql_cases.py'));sql_cases=importlib.util.module_from_spec(spec);spec.loader.exec_module(sql_cases)
            report['sql_cases']+=sql_cases.run(c,m,f,vid,MIGRATION.read_text())
            report['historical_profile_regression']=[]
            for verdict in ['matches','currently_absent']:
                old_case=base.Case(stand,'observation_before','legacy-'+verdict)
                try:
                    old=m.Flow(old_case);old.dispatch();old.step('verifying',2)
                    m.outcome.classify(old,verdict)
                    expected='succeeded|true|Succeeded' if verdict=='matches' else 'failed|true|ReconciledAbsent'
                    assert m.outcome.status(old)==expected
                    report['historical_profile_regression'].append({'verdict':verdict,'status':expected})
                finally:old_case.dispose()
            c2=base.Case(stand,'observation_before','actual-processes')
            try:
                spec=importlib.util.spec_from_file_location('observation_processes',Path(__file__).with_name('processes.py'));processes=importlib.util.module_from_spec(spec);spec.loader.exec_module(processes)
                report['processes']=processes.run(c2,stand,m,out,ROOT,images['process']['Id'],kind)
            finally:c2.dispose()
            report['accepted']=True
        finally:
            c.dispose();(out/'sql-transcript.json').write_text(json.dumps(c.transcript,indent=2))
    finally:
        report['cleaned']=stand.down();(out/'docker-commands.json').write_text(json.dumps(stand.commands,indent=2));(out/'postgres-report.json').write_text(json.dumps(report,indent=2))
    assert report['accepted'] and report['cleaned'],report
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);p.add_argument('--unit',action='store_true');p.add_argument('--postgres',action='store_true');p.add_argument('--kind',action='store_true');p.add_argument('--kind-bin',default='/home/pc/go/bin/kind');p.add_argument('--kubectl-bin',default='/usr/local/bin/kubectl')
    p.add_argument('--postgres-image',default='postgres:18',help='already cached PostgreSQL 18 reference; resolved once to its image ID')
    p.add_argument('--process-image',default='golang:1.26',help='already cached process container image; resolved once to its image ID')
    p.add_argument('--kind-subnet',help='explicit unused private IPv4 /24 for the owned internal Docker network')
    p.add_argument('--kind-internal-endpoint',action='store_true',help='use the owned node IP on Linux; preserve a known external kubeconfig-export failure and verify API readiness independently')
    a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    report={}
    images=None
    if a.postgres or a.kind:
        try:images=local_images(a.postgres_image,a.process_image)
        except RuntimeError as error:
            report['preparation']={'accepted':False,'reason':str(error),'download_attempted':False}
            (out/'report.json').write_text(json.dumps(report,indent=2));print(str(error));raise SystemExit(2)
        report['images']=images
    if a.unit:report['unit']=unit(out)
    kind=None
    if a.kind:
        spec=importlib.util.spec_from_file_location('owned_observation_kind',Path(__file__).with_name('kind_stand.py'));ks=importlib.util.module_from_spec(spec);spec.loader.exec_module(ks)
        kind=ks.Stand(out/'private-runtime'/'kind',a.kind_bin,a.kubectl_bin,a.kind_subnet,a.kind_internal_endpoint)
        # Preflight happens before creating PG or cluster. A missing image never
        # falls through to kind's implicit pull.
        try:kind.preflight()
        except ks.MissingPreparation as error:
            report['kind']={'tested':False,'reason':str(error),'download_attempted':False}
            (out/'report.json').write_text(json.dumps(report,indent=2));print(str(error));raise SystemExit(2)
    if a.postgres or a.kind:report['postgres']=postgres(out,images,kind)
    (out/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
