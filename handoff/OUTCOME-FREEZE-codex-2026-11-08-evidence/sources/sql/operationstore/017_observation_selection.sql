-- Typed nonterminal selection metadata after 016. No terminal guard is relaxed.
-- Install only on an owned quiescent conformance store; no historical backfill.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_api.read_current_observation(uuid)') IS NULL THEN
  RAISE EXCEPTION 'observation selection requires 016' USING ERRCODE='23514'; END IF;
END $$;
SET LOCAL ROLE pipeline_owner;
CREATE TABLE pipeline_admission.observation_selections(
 selection_id UUID PRIMARY KEY,attempt_id UUID NOT NULL REFERENCES pipeline_core.effect_attempts,
 version BIGINT NOT NULL CHECK(version>0),
 verification_id UUID NOT NULL REFERENCES pipeline_admission.observation_bodies,
 request_id UUID NOT NULL REFERENCES pipeline_admission.observation_rounds,
 kind TEXT NOT NULL CHECK(kind='observed_current_absence/v1'),
 binding JSONB NOT NULL,conditions JSONB NOT NULL,
 recorded_at TIMESTAMPTZ NOT NULL,recorded_by NAME NOT NULL,recorded_role_oid OID NOT NULL,
 UNIQUE(attempt_id,version),UNIQUE(attempt_id,selection_id,version)
);
CREATE TABLE pipeline_admission.observation_selection_heads(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_core.effect_attempts,
 selection_id UUID NOT NULL,version BIGINT NOT NULL CHECK(version>0),
 FOREIGN KEY(attempt_id,selection_id,version) REFERENCES pipeline_admission.observation_selections(attempt_id,selection_id,version)
);
CREATE TRIGGER immutable_observation_selections BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.observation_selections
 FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_admission.observation_selection_context(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; plan pipeline_admission.plans;
 a pipeline_core.effect_attempts; op pipeline_core.operations; key pipeline_security.witness_keys;
 info JSONB; vid UUID; fence BIGINT; live_epoch pipeline_core.executor_epochs; template_digest TEXT;
BEGIN
 IF current_setting('transaction_isolation')<>'read committed' THEN
  RAISE EXCEPTION 'selection requires READ COMMITTED' USING ERRCODE='22023'; END IF;
 actor:=pipeline_admission.observation_actor('controller');
 SELECT p.* INTO plan FROM pipeline_core.effect_attempts ea JOIN pipeline_admission.effects e USING(effect_id)
 JOIN pipeline_admission.plans p USING(plan_id) WHERE ea.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'selection scope denied' USING ERRCODE='23514'; END IF;
 -- Same admitted-parent order as the existing transition/finalization wrappers.
 PERFORM pipeline_admission.lock_operation_context(plan.plan_id);
 SELECT * INTO a FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR NO KEY UPDATE;
 IF a.state<>'verifying' THEN RAISE EXCEPTION 'selection requires verifying Attempt' USING ERRCODE='23514'; END IF;
 SELECT * INTO op FROM pipeline_core.operations WHERE operation_id=plan.operation_id;
 info:=pipeline_api.read_current_observation(aid);vid:=(info->'saved'->'receipt'->>'verificationId')::UUID;
 -- Serialize invalid-check admission and trust changes through COMMIT. Labels
 -- are a refusal barrier, never a substitute for the application's verification.
 PERFORM 1 FROM pipeline_audit.verification_evidence WHERE verification_id=vid FOR UPDATE;
 SELECT k.* INTO key FROM pipeline_security.witness_keys k
 JOIN pipeline_admission.signed_observations so ON so.witness_key_id=k.witness_key_id WHERE so.verification_id=vid FOR SHARE OF k;
 PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id AND NOT emergency_lockdown FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'selection trust unavailable' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM pipeline_core.store_metadata WHERE singleton_id AND schema_version=1 AND canonicalization_version='canon-v1' FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'selection store version denied' USING ERRCODE='23514'; END IF;
 SELECT current_epoch INTO fence FROM pipeline_core.executor_fence WHERE singleton_id FOR SHARE;
 SELECT ep.* INTO live_epoch FROM pipeline_core.executor_epochs ep WHERE ep.epoch=fence FOR SHARE;
 IF live_epoch.state IS DISTINCT FROM 'active' OR live_epoch.lease_expires_at IS NULL OR live_epoch.lease_expires_at<=clock_timestamp() OR key.status IS DISTINCT FROM 'active'
 OR key.not_before IS NULL OR key.not_after IS NULL OR key.not_before>clock_timestamp() OR key.not_after<=clock_timestamp()
 OR EXISTS(SELECT 1 FROM pipeline_audit.evidence_signature_checks WHERE verification_id=vid AND result='invalid') THEN
  RAISE EXCEPTION 'selection epoch, key or signature refusal' USING ERRCODE='23514'; END IF;
 SELECT 'sha256:'||encode(sha256(i.body),'hex') INTO template_digest FROM pipeline_admission.effects e
 JOIN pipeline_admission.items i ON i.plan_id=e.plan_id AND i.ordinal=e.ordinal WHERE e.effect_id=a.effect_id;
 info:=pipeline_api.read_current_observation(aid); -- refresh DB time after locks
 RETURN jsonb_build_object('current',info,'templateDigest',template_digest,'keyNotAfter',key.not_after,'leaseUntil',live_epoch.lease_expires_at,'conditions',jsonb_build_object(
  'AttemptState',a.state,'AttemptVersion',a.state_version,'OperationVersion',op.state_version,'FenceEpoch',fence,
  'SelectionVersion',coalesce((SELECT version FROM pipeline_admission.observation_selection_heads WHERE attempt_id=aid),0)));
END $$;

CREATE FUNCTION pipeline_api.load_observation_selection(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN RETURN pipeline_admission.observation_selection_context(aid); END $$;

CREATE FUNCTION pipeline_api.record_observation_selection(aid UUID,command JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; current JSONB; saved JSONB; q JSONB; ctx JSONB; b JSONB; c JSONB;
 sid UUID; version BIGINT; recorded TIMESTAMPTZ; until TIMESTAMPTZ; actor pipeline_admission.observation_principals;
BEGIN
 IF command IS NULL OR octet_length(command::TEXT)>16384 OR jsonb_typeof(command) IS DISTINCT FROM 'object'
 OR command-ARRAY['Binding','Conditions']<>'{}'::JSONB THEN
  RAISE EXCEPTION 'bounded selection command required' USING ERRCODE='22023'; END IF;
 b:=command->'Binding';c:=command->'Conditions';
 IF jsonb_typeof(b) IS DISTINCT FROM 'object' OR jsonb_typeof(c) IS DISTINCT FROM 'object'
 OR NOT b ?& ARRAY['SelectionID','Kind','Profile','StoreID','OperationID','EffectID','AttemptID','ResourceID','TargetDigest','TemplateDigest','Round','RequestID','VerificationID','PayloadDigest','SignatureDigest','ResponseDigest','KeyID','KeyDigest','BundleDigest','TrustEpoch','ValidUntil']
 OR b-ARRAY['SelectionID','Kind','Profile','StoreID','OperationID','EffectID','AttemptID','ResourceID','TargetDigest','TemplateDigest','Round','RequestID','VerificationID','PayloadDigest','SignatureDigest','ResponseDigest','KeyID','KeyDigest','BundleDigest','TrustEpoch','ValidUntil']<>'{}'::JSONB
 OR EXISTS(SELECT 1 FROM jsonb_each(b) WHERE value='null'::JSONB) THEN
  RAISE EXCEPTION 'closed selection binding required' USING ERRCODE='22023'; END IF;
 info:=pipeline_admission.observation_selection_context(aid);current:=info->'current';saved:=current->'saved';ctx:=saved->'context';q:=ctx->'challenge';
 IF c IS DISTINCT FROM info->'conditions' OR (c->>'SelectionVersion')::BIGINT>=9223372036854775807 THEN
  RAISE EXCEPTION 'selection CAS conflict' USING ERRCODE='40001'; END IF;
 IF ROW(b->>'Kind',b->>'Profile',b->>'StoreID',b->>'OperationID',b->>'EffectID',b->>'AttemptID',b->>'ResourceID',b->>'TargetDigest',b->>'TemplateDigest',b->>'Round',b->>'RequestID',b->>'VerificationID',b->>'PayloadDigest',b->>'SignatureDigest',b->>'ResponseDigest',b->>'KeyID',b->>'KeyDigest',b->>'BundleDigest',b->>'TrustEpoch')
 IS DISTINCT FROM ROW('observed_current_absence/v1','aprime/deployment-owned-fields/v1',q->>'storeId',q->>'operationId',q->>'effectId',aid::TEXT,q->>'resourceId',q->>'declaredTargetDigest',info->>'templateDigest',current->>'round',current->>'requestId',saved->'receipt'->>'verificationId',saved->>'payloadDigest',saved->>'signatureDigest',saved->>'actualDigest',ctx->>'keyId',ctx->>'keyDigest',ctx->>'bundleDigest',ctx->>'currentTrustEpoch')
 OR saved->>'verdict' IS DISTINCT FROM 'currently_absent' OR saved->>'presence' IS DISTINCT FROM 'absent'
 OR coalesce(saved->>'uid','')<>'' OR coalesce(saved->>'resourceVersion','')<>''
 OR ctx->>'keyStatus' IS DISTINCT FROM 'active' OR q->>'trustEpoch' IS DISTINCT FROM ctx->>'currentTrustEpoch' THEN
  RAISE EXCEPTION 'selected absence binding conflict' USING ERRCODE='23514'; END IF;
 until:=(b->>'ValidUntil')::TIMESTAMPTZ;recorded:=clock_timestamp();sid:=(b->>'SelectionID')::UUID;
 IF until IS NULL OR recorded>=until OR until>(q->>'expiresAt')::TIMESTAMPTZ
 OR recorded>=(info->>'keyNotAfter')::TIMESTAMPTZ OR recorded>=(info->>'leaseUntil')::TIMESTAMPTZ
 OR until>(saved->'receipt'->>'receivedAt')::TIMESTAMPTZ+make_interval(secs=>(ctx->>'maxAgeMilliseconds')::BIGINT/1000.0)
 OR (saved->'receipt'->>'receivedAt')::TIMESTAMPTZ<(q->>'issuedAt')::TIMESTAMPTZ
 OR (saved->'receipt'->>'receivedAt')::TIMESTAMPTZ>=(q->>'expiresAt')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'selection freshness refused' USING ERRCODE='23514'; END IF;
 version:=(c->>'SelectionVersion')::BIGINT+1;actor:=pipeline_admission.observation_actor('controller');
 INSERT INTO pipeline_admission.observation_selections VALUES(sid,aid,version,(b->>'VerificationID')::UUID,(b->>'RequestID')::UUID,b->>'Kind',b,c,recorded,SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_admission.observation_selection_heads VALUES(aid,sid,version)
 ON CONFLICT(attempt_id) DO UPDATE SET selection_id=EXCLUDED.selection_id,version=EXCLUDED.version;
 RETURN jsonb_build_object('SelectionID',sid,'Kind',b->>'Kind','VerificationID',b->>'VerificationID','Version',version,'Round',(b->>'Round')::BIGINT,'RecordedAt',recorded);
END $$;

CREATE FUNCTION pipeline_api.read_observation_selection(sid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; result JSONB;
BEGIN
 actor:=pipeline_admission.observation_actor('controller');
 SELECT jsonb_build_object('Binding',s.binding,'Conditions',s.conditions,'Version',s.version,'RecordedAt',s.recorded_at)
 INTO result FROM pipeline_admission.observation_selections s JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id)
 WHERE s.selection_id=sid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'selection not found in scope' USING ERRCODE='23514'; END IF;
 RETURN result;
END $$;

DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname='observation_selection_context') OR
 (n.nspname='pipeline_api' AND p.proname IN ('load_observation_selection','record_observation_selection','read_observation_selection')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass object_name FROM pg_catalog.pg_class c WHERE c.oid IN ('pipeline_admission.observation_selections'::regclass,'pipeline_admission.observation_selection_heads'::regclass) LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.object_name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.load_observation_selection(UUID),pipeline_api.record_observation_selection(UUID,JSONB),pipeline_api.read_observation_selection(UUID) TO pipeline_controller;
COMMENT ON TABLE pipeline_admission.observation_selections IS
'Immutable typed observed-current-absence selection metadata and CAS pins. Application must re-verify exact Witness bytes under external trust; SQL asserts relationships, not cryptography. No Attempt/Operation verdict, ownership, retry permission or attestation is produced.';
COMMENT ON TABLE pipeline_admission.observation_selection_heads IS
'Owner-only per-Attempt selection version. Recording serializes under parent/Attempt locks, compares the previous version and advances with one immutable selection event atomically. Not a fence against database restore or later issued challenges.';
COMMENT ON FUNCTION pipeline_admission.observation_selection_context(UUID) IS
'Private scoped Controller context: admitted parents then NO KEY UPDATE Attempt, latest round/evidence, active key/trust/store and global coordinator fence/lease. Locks persist through caller transaction. Refuses invalid checks and returns exact body plus CAS pins; no signature label authorizes a selection.';
COMMENT ON FUNCTION pipeline_api.load_observation_selection(UUID) IS
'Scoped Controller snapshot for preparing a nonterminal absence proposal. Releases locks when its statement commits; Record must load and verify again in its own transaction.';
COMMENT ON FUNCTION pipeline_api.record_observation_selection(UUID,JSONB) IS
'Scoped Controller metadata write: reload locked context, compare versions/latest selected IDs/digests and freshness, insert immutable selection and advance head atomically. Caller supplies external cryptographic verification, never a terminal verdict. Errors/uncertain COMMIT grant no retry or confirmed receipt.';
COMMENT ON FUNCTION pipeline_api.read_observation_selection(UUID) IS
'Scoped Controller historical metadata lookup for a stable selection ID after e.g. lost COMMIT reply. Does not reauthorize old evidence or prove that a missing selection cannot still commit.';
COMMIT;
