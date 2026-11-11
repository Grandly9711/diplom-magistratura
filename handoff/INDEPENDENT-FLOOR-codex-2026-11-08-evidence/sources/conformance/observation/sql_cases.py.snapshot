"""Negative SQL admission and collection-proof eligibility oracles.

These are deliberately synthetic bytes/signature labels. Actual cryptography
and separate processes have their own explicitly different fixture/report.
"""
import hashlib
import time
import uuid

def run(c,m,f,vid,migration):
    key=m.base.KEY;resource=c.admin.value(f"SELECT resource_id FROM pipeline_core.effects WHERE effect_id='{f.eid}';")
    def challenge(ttl=60000,flow=f):
        rid=str(uuid.uuid4());res=c.admin.value(f"SELECT resource_id FROM pipeline_core.effects WHERE effect_id='{flow.eid}';")
        nonce=c.controller.value(f"SELECT nonce FROM pipeline_api.issue_observation_request('{rid}','{flow.aid}','{res}','deployment-read-v1','aprime-observation/v1',{ttl});")
        return rid,nonce
    def submit(rid,nonce,payload=None,envelope=b'not-crypto'):
        payload=payload or uuid.uuid4().bytes;proof,evidence=str(uuid.uuid4()),str(uuid.uuid4());sig='sha256:'+hashlib.sha256(uuid.uuid4().bytes).hexdigest();body='sha256:'+hashlib.sha256(b'404').hexdigest()
        return 'SELECT pipeline_api.submit_signed_observation('+','.join(m.q(x) for x in [rid,key,proof,evidence,nonce,'absent','','',body])+",clock_timestamp(),decode('"+payload.hex()+"','hex'),decode('"+envelope.hex()+"','hex'),"+m.q(sig)+');'
    def count():return c.admin.value("SELECT (SELECT count(*) FROM pipeline_audit.evidence_objects)||'|'||(SELECT count(*) FROM pipeline_audit.verification_evidence)||'|'||(SELECT count(*) FROM pipeline_audit.observation_request_answers)||'|'||(SELECT count(*) FROM pipeline_admission.signed_observations);")
    cases=[]
    for table in ['observation_principals','signed_observations']:
        for role in ['opstore_writer','opstore_witness','opstore_controller','admit_worker_a','admit_coordinator_a']:
            for priv in ['SELECT','INSERT','UPDATE','DELETE','TRUNCATE']:
                assert c.admin.value(f"SELECT has_table_privilege('{role}','pipeline_admission.{table}','{priv}');")=='f',(table,role,priv)
            assert c.admin.value(f"SELECT has_any_column_privilege('{role}','pipeline_admission.{table}','INSERT,UPDATE');")=='f'
        c.witness.expect(f'INSERT INTO pipeline_admission.{table} DEFAULT VALUES;','42501','permission denied','Witness wrote private table')
    cases.append('private table/column ACL across runtime roles')
    rid,nonce=challenge();before=count()
    c.witness.expect(submit(rid,'false-nonce'),'23514','nonce does not match','false nonce accepted');assert count()==before
    c.controller.expect(submit(rid,nonce),'42501','permission denied','Controller submitted Witness bytes')
    c.witness.expect(f"SELECT pipeline_api.read_signed_observation('{vid}');",'42501','permission denied','Witness read Controller gateway')
    c.witness.expect(f"SELECT pipeline_api.record_evidence_signature_check('{vid}','x','x','x','x','valid',NULL,'x','x');",'42501','permission denied','Witness recorded valid')
    c.witness.expect(submit(rid,nonce,b'x'*65537),'22023','bounded observation','oversized payload admitted');assert count()==before
    cases.extend(['false nonce rolls back all rows','role-separated submit/read/check','payload bound'])
    expired,expired_nonce=challenge(1)
    deadline=time.monotonic()+5
    while c.admin.value(f"SELECT clock_timestamp()>=expires_at FROM pipeline_audit.observation_requests WHERE observation_request_id='{expired}';")!='t':
        assert time.monotonic()<deadline,'DB clock did not expire';time.sleep(.01)
    before=count();c.witness.expect(submit(expired,expired_nonce),'23514','challenge window expired','expired request admitted');assert count()==before
    cases.append('expiry by DB clock rolls back all rows')
    # Fail after legacy proof/answer insertion to prove cross-table atomicity.
    c.admin.ok("CREATE FUNCTION public.observation_blob_fault() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'blob write fault' USING ERRCODE='23514'; END $$; CREATE TRIGGER observation_blob_fault BEFORE INSERT ON pipeline_admission.signed_observations FOR EACH ROW EXECUTE FUNCTION public.observation_blob_fault();")
    before=count();c.witness.expect(submit(rid,nonce),'23514','blob write fault','partial proof committed');assert count()==before
    c.admin.ok('DROP TRIGGER observation_blob_fault ON pipeline_admission.signed_observations;')
    cases.append('blob write failure rolls back evidence, answer and bytes')
    other=m.Flow(c,suffix='b');other.dispatch();other.step('verifying',2);foreign,_=challenge(flow=other)
    c.witness.expect(f"SELECT pipeline_api.load_observation_context('{foreign}','{key}');",'23514','scope or phase denied','Witness crossed scope')
    cases.append('foreign scope denied')
    login='observation_recreated';c.admin.ok(f"CREATE ROLE {login} LOGIN;GRANT pipeline_witness TO {login};INSERT INTO pipeline_admission.observation_principals SELECT '{login}',oid,'witness','{m.ad.SCOPE_A}','{key}' FROM pg_roles WHERE rolname='{login}';ALTER ROLE {login} RENAME TO {login}_old;CREATE ROLE {login} LOGIN;GRANT pipeline_witness TO {login};")
    c.connect(login).expect(f"SELECT pipeline_api.load_observation_context('{rid}','{key}');",'42501','principal denied','recreated role inherited authority')
    cases.append('recreated LOGIN/OID denied')
    # Reuse the previous evidence object through the public legacy path. This
    # must fail without occupying the fresh request, regardless of key activity.
    reused=c.admin.value(f"SELECT evidence_id||'|'||signed_content_digest FROM pipeline_audit.verification_evidence WHERE verification_id='{vid}';").split('|')
    rid,nonce=challenge();legacy_vid=str(uuid.uuid4())
    args=[legacy_vid,rid,key,nonce,f.op,f.aid,resource,f.doc['authorization'],'currently_absent','not_verified','unknown','absent','aprime-observation/v1',f.doc['payload_digest'],None,None,None,reused[0],reused[1],'synthetic-signature-'+legacy_vid,'synthetic://legacy',None]
    legacy='SELECT pipeline_api.submit_evidence('+','.join(m.q(v) for v in args[:-1])+',clock_timestamp());'
    c.witness.expect(legacy,'23514','collection profile requires submit_signed_observation','legacy path occupied collection request')
    assert c.admin.value(f"SELECT status FROM pipeline_api.observation_request_status WHERE observation_request_id='{rid}';")=='issued'
    cases.append('legacy submit cannot consume collection request with reused evidence')
    # Fault injection by the test operator: even a legacy-shaped new-profile
    # row without signed_observations must be ineligible for terminal selection.
    raw_evidence=str(uuid.uuid4());raw_digest='sha256:'+hashlib.sha256(uuid.uuid4().bytes).hexdigest()
    c.admin.ok(f"INSERT INTO pipeline_audit.evidence_objects(evidence_id,evidence_kind,schema_version,content_digest,storage_ref,created_at) VALUES('{raw_evidence}','target_snapshot','fixture-legacy-shaped','{raw_digest}','fixture://legacy-shaped',clock_timestamp());")
    args[17],args[18]=raw_evidence,raw_digest;reused[1]=raw_digest
    legacy='SELECT pipeline_api.submit_evidence('+','.join(m.q(v) for v in args[:-1])+',clock_timestamp());'
    c.admin.ok(legacy.replace('pipeline_api.submit_evidence','pipeline_admission.submit_legacy_evidence'))
    c.controller.ok(f"SELECT pipeline_api.record_evidence_signature_check('{legacy_vid}','ed25519/dsse-v1','aprime-observation/v1','{reused[1]}','{m.base.KEY_MATERIAL}','valid',NULL,'SQL-guard-fixture','{m.base.BUNDLE}');")
    c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{legacy_vid}');",'23514','collection-only','legacy-shaped collection proof finalized')
    cases.append('legacy-shaped new-profile proof cannot finalize without byte row')

    # Change exactly this guard's RAISE to NULL, then reach the same named
    # refusal oracle. Compilation, setup errors and a different refusal do not kill.
    start=migration.index('CREATE FUNCTION pipeline_admission.refuse_collection_finalization()');end=migration.index('END $$;',start)+len('END $$;');original=migration[start:end].replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1)
    anchor="EXISTS(SELECT 1 FROM pipeline_audit.verification_evidence ve JOIN pipeline_audit.observation_requests r USING(observation_request_id)\n  WHERE ve.verification_id=NEW.verification_id AND (ve.predicate_version='aprime-observation/v1' OR r.observation_profile='deployment-read-v1'))"
    assert original.count(anchor)==1
    c.admin.ok(original.replace(anchor,'EXISTS(SELECT 1 FROM pipeline_admission.signed_observations s WHERE s.verification_id=NEW.verification_id)'))
    killed=False;c.controller.ok('BEGIN;')
    try:
        try:c.controller.expect(f"SELECT pipeline_api.finalize_witness_attempt('{f.aid}','verifying',3,'{legacy_vid}');",'23514','collection-only','collection proof eligibility removed')
        except m.base.OracleFailure as error:
            assert 'collection proof eligibility removed' in str(error);killed=True
    finally:
        c.controller.ok('ROLLBACK;');c.admin.ok(original)
    assert killed,'collection-proof eligibility mutant survived'
    cases.append('collection-proof guard mutant killed at named oracle')
    assert c.admin.value(f"SELECT state FROM pipeline_core.effect_attempts WHERE attempt_id='{f.aid}';")=='verifying'
    return cases
