-- Nonterminal exact present-Pod proof selection after 024. Owner installation
-- on a disposable/quiescent store only; no old verdict/profile is broadened.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_api.read_current_pod_observation(uuid)') IS NULL THEN
  RAISE EXCEPTION 'qualified Pod selection requires 024' USING ERRCODE='23514'; END IF;
END $$;
CREATE ROLE pipeline_pod_selector NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pod_selector;

CREATE TABLE pipeline_admission.pod_selections(
 selection_id UUID PRIMARY KEY,attempt_id UUID NOT NULL REFERENCES pipeline_core.effect_attempts,
 version BIGINT NOT NULL CHECK(version>0),verification_id UUID NOT NULL REFERENCES pipeline_admission.pod_answers,
 request_id UUID NOT NULL REFERENCES pipeline_admission.pod_requests,
 kind TEXT NOT NULL CHECK(kind='qualified_present_pod/v1'),binding JSONB NOT NULL,conditions JSONB NOT NULL,
 recorded_at TIMESTAMPTZ NOT NULL,recorded_by NAME NOT NULL,recorded_role_oid OID NOT NULL,
 UNIQUE(attempt_id,version),UNIQUE(attempt_id,selection_id,version)
);
CREATE TABLE pipeline_admission.pod_selection_heads(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_core.effect_attempts,
 selection_id UUID NOT NULL,version BIGINT NOT NULL CHECK(version>0),
 FOREIGN KEY(attempt_id,selection_id,version) REFERENCES pipeline_admission.pod_selections(attempt_id,selection_id,version)
);
CREATE TRIGGER immutable_pod_selections BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.pod_selections
 FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_admission.pod_selector() RETURNS pipeline_admission.pod_principals
LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_pod_selector','MEMBER') THEN
  RAISE EXCEPTION 'Pod selection capability denied' USING ERRCODE='42501'; END IF;
 RETURN pipeline_admission.pod_actor('controller');
END $$;

CREATE FUNCTION pipeline_admission.pod_selection_context(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals; plan pipeline_admission.plans;
 a pipeline_core.effect_attempts;op pipeline_core.operations;live pipeline_core.executor_epochs;
 fence BIGINT;info JSONB;
BEGIN
 actor:=pipeline_admission.pod_selector(); -- primary RC + actual LOGIN/OID/purpose
 SELECT p.* INTO plan FROM pipeline_core.effect_attempts ea JOIN pipeline_admission.effects e USING(effect_id)
 JOIN pipeline_admission.plans p USING(plan_id) WHERE ea.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod selection scope denied' USING ERRCODE='42501'; END IF;
 PERFORM pipeline_admission.lock_operation_context(plan.plan_id);
 SELECT * INTO a FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR NO KEY UPDATE;
 IF a.state IS DISTINCT FROM 'verifying' THEN RAISE EXCEPTION 'Pod selection requires verifying Attempt' USING ERRCODE='23514'; END IF;
 SELECT * INTO op FROM pipeline_core.operations WHERE operation_id=plan.operation_id;
 -- Reuses the exact current registered Pod round, its claim and key/trust locks.
 info:=pipeline_api.read_current_pod_observation(aid);
 PERFORM 1 FROM pipeline_core.store_metadata WHERE singleton_id AND schema_version=1 AND canonicalization_version='canon-v1' FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod selection store version denied' USING ERRCODE='23514'; END IF;
 SELECT current_epoch INTO fence FROM pipeline_core.executor_fence WHERE singleton_id FOR SHARE;
 SELECT * INTO live FROM pipeline_core.executor_epochs WHERE epoch=fence FOR SHARE;
 IF live.state IS DISTINCT FROM 'active' OR live.lease_expires_at IS NULL OR live.lease_expires_at<=clock_timestamp() THEN
  RAISE EXCEPTION 'Pod selection current coordinator unavailable' USING ERRCODE='23514'; END IF;
 info:=pipeline_api.read_current_pod_observation(aid); -- refreshed primary time
 RETURN jsonb_build_object('Current',info,'LeaseUntil',live.lease_expires_at,
  'KeyNotAfter',(SELECT not_after FROM pipeline_security.witness_keys WHERE witness_key_id=(info->'Context'->>'KeyID')::UUID),'Conditions',jsonb_build_object(
  'AttemptState',a.state,'AttemptVersion',a.state_version,'OperationVersion',op.state_version,'FenceEpoch',fence,
  'SelectionVersion',coalesce((SELECT version FROM pipeline_admission.pod_selection_heads WHERE attempt_id=aid),0)));
END $$;
CREATE FUNCTION pipeline_api.load_pod_selection(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN
 RETURN pipeline_admission.pod_selection_context(aid); END $$;

CREATE FUNCTION pipeline_api.record_pod_selection(aid UUID,command JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE info JSONB;saved JSONB;ctx JSONB;q JSONB;doc JSONB;body JSONB;b JSONB;c JSONB;
 sid UUID;version BIGINT;recorded TIMESTAMPTZ;until TIMESTAMPTZ;actor pipeline_admission.pod_principals;
 required TEXT[]:=ARRAY['SelectionID','Kind','Profile','StoreID','OperationID','EffectID','AttemptID','ResourceID','TargetDigest','TemplateDigest',
 'RequestID','VerificationID','PayloadDigest','EnvelopeDigest','DeploymentUID','ReplicaSetUID','PodUID','ImageID','NodeName',
 'KeyID','KeyDigest','BundleDigest','TrustEpoch','Head','Qualification','ValidUntil'];
BEGIN
 IF command IS NULL OR jsonb_typeof(command) IS DISTINCT FROM 'object' OR octet_length(command::TEXT)>16384
 OR command-ARRAY['Binding','Conditions']<>'{}'::JSONB OR NOT command ?& ARRAY['Binding','Conditions'] THEN
  RAISE EXCEPTION 'closed bounded Pod selection command required' USING ERRCODE='22023'; END IF;
 b:=command->'Binding';c:=command->'Conditions';
 IF jsonb_typeof(b) IS DISTINCT FROM 'object' OR NOT b ?& required OR b-required<>'{}'::JSONB
 OR EXISTS(SELECT 1 FROM jsonb_each(b) WHERE value='null'::JSONB) THEN
  RAISE EXCEPTION 'closed Pod selection binding required' USING ERRCODE='22023'; END IF;
 info:=pipeline_admission.pod_selection_context(aid);saved:=info->'Current';ctx:=saved->'Context';q:=ctx->'Challenge'->'identity';
 IF c IS DISTINCT FROM info->'Conditions' OR (c->>'SelectionVersion')::BIGINT>=9223372036854775807 THEN
  RAISE EXCEPTION 'Pod selection CAS conflict' USING ERRCODE='40001'; END IF;
 SELECT convert_from(payload,'UTF8')::JSONB INTO doc FROM pipeline_admission.pod_answers
 WHERE verification_id=(saved->'Receipt'->>'VerificationID')::UUID;
 body:=convert_from(decode(doc->'responses'->>'Pod','base64'),'UTF8')::JSONB;
 IF ROW(b->>'Kind',b->>'Profile',b->>'StoreID',b->>'OperationID',b->>'EffectID',b->>'AttemptID',b->>'ResourceID',b->>'TargetDigest',b->>'TemplateDigest',
 b->>'RequestID',b->>'VerificationID',b->>'PayloadDigest',b->>'EnvelopeDigest',b->>'KeyID',b->>'KeyDigest',b->>'BundleDigest',b->>'TrustEpoch',b->>'NodeName',b->>'PodUID',b->>'ImageID')
 IS DISTINCT FROM ROW('qualified_present_pod/v1','aprime/deployment-pod-owned-fields/v1',q->>'storeId',q->>'operationId',q->>'effectId',aid::TEXT,q->>'resourceId',q->>'declaredTargetDigest',ctx->'Challenge'->>'templateDigest',
 q->>'requestId',saved->'Receipt'->>'VerificationID',saved->'Signed'->>'PayloadDigest','sha256:'||encode(sha256(decode(saved->'Signed'->>'Envelope','base64')),'hex'),
 ctx->>'KeyID',ctx->>'KeyDigest',ctx->>'BundleDigest',ctx->>'CurrentTrustEpoch',body->'spec'->>'nodeName',body->'metadata'->>'uid',body->'status'->'containerStatuses'->0->>'imageID')
 OR b->'Head' IS DISTINCT FROM doc->'head' OR b->'Qualification' IS DISTINCT FROM doc->'qualification'
 OR b->>'DeploymentUID' IS DISTINCT FROM (convert_from(decode(doc->'responses'->>'DeploymentBefore','base64'),'UTF8')::JSONB)->'metadata'->>'uid'
 OR b->>'ReplicaSetUID' IS DISTINCT FROM (convert_from(decode(doc->'responses'->>'ReplicaSet','base64'),'UTF8')::JSONB)->'metadata'->>'uid' THEN
  RAISE EXCEPTION 'Pod selection exact proof binding conflict' USING ERRCODE='23514'; END IF;
 -- These are metadata bounds, never a claim that SQL verified a signature or
 -- the Pod projection. The application callback must do both under these locks.
 until:=(b->>'ValidUntil')::TIMESTAMPTZ;recorded:=clock_timestamp();sid:=(b->>'SelectionID')::UUID;
 IF sid IS NULL OR until IS NULL OR recorded>=until OR until>(q->>'expiresAt')::TIMESTAMPTZ OR until>(info->>'LeaseUntil')::TIMESTAMPTZ OR until>(info->>'KeyNotAfter')::TIMESTAMPTZ
 OR until>(saved->'Receipt'->>'ReceivedAt')::TIMESTAMPTZ+make_interval(secs=>(ctx->>'MaxAgeMilliseconds')::BIGINT/1000.0)
 OR (saved->'Receipt'->>'ReceivedAt')::TIMESTAMPTZ<(q->>'issuedAt')::TIMESTAMPTZ
 OR (saved->'Receipt'->>'ReceivedAt')::TIMESTAMPTZ>=(q->>'expiresAt')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'Pod selection freshness refused' USING ERRCODE='23514'; END IF;
 version:=(c->>'SelectionVersion')::BIGINT+1;actor:=pipeline_admission.pod_selector();
 INSERT INTO pipeline_admission.pod_selections VALUES(sid,aid,version,(b->>'VerificationID')::UUID,(b->>'RequestID')::UUID,
  b->>'Kind',b,c,recorded,SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_admission.pod_selection_heads VALUES(aid,sid,version)
 ON CONFLICT(attempt_id) DO UPDATE SET selection_id=EXCLUDED.selection_id,version=EXCLUDED.version;
 RETURN jsonb_build_object('SelectionID',sid,'Kind',b->>'Kind','VerificationID',b->>'VerificationID','Version',version,'RecordedAt',recorded);
END $$;

CREATE FUNCTION pipeline_api.read_pod_selection(sid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals;result JSONB;
BEGIN
 actor:=pipeline_admission.pod_selector();
 SELECT jsonb_build_object('Binding',s.binding,'Conditions',s.conditions,'Version',s.version,'RecordedAt',s.recorded_at)
 INTO result FROM pipeline_admission.pod_selections s JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id)
 WHERE s.selection_id=sid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'Pod selection not found in scope' USING ERRCODE='42501'; END IF;
 RETURN result;
END $$;

DO $$ DECLARE obj RECORD;acl RECORD;BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('pod_selector','pod_selection_context')) OR
 (n.nspname='pipeline_api' AND p.proname IN ('load_pod_selection','record_pod_selection','read_pod_selection')) LOOP
  EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass name FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='pipeline_admission' AND c.relname IN ('pod_selections','pod_selection_heads') LOOP
  EXECUTE format('ALTER TABLE %s OWNER TO pipeline_owner',obj.name);
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.load_pod_selection(UUID),pipeline_api.record_pod_selection(UUID,JSONB),pipeline_api.read_pod_selection(UUID) TO pipeline_pod_selector;
COMMENT ON TABLE pipeline_admission.pod_selections IS 'Immutable exact present-Pod selection metadata. Application must verify real bytes/projection/current external authority under recording locks. This is not terminal evidence, ownership or KMS permission.';
COMMENT ON TABLE pipeline_admission.pod_selection_heads IS 'Per-Attempt version CAS and current selected reference, atomically advanced with one immutable record. Later rounds/revocations can invalidate use; the pointer itself never authenticates proof.';
COMMENT ON FUNCTION pipeline_admission.pod_selector() IS 'Explicit selector capability plus primary RC/current actual scoped Controller LOGIN/OID enrollment. Existing read-only Controller and Witness roles are not automatically granted recording.';
COMMENT ON FUNCTION pipeline_admission.pod_selection_context(UUID) IS 'Scoped admitted parent then NO KEY UPDATE Attempt/current request/key/trust/store/fence locks. Latest answered Pod round and active current coordinator lease required. Returned bytes/conditions require independent crypto; locks persist through caller COMMIT.';
COMMENT ON FUNCTION pipeline_api.record_pod_selection(UUID,JSONB) IS 'Scoped selector metadata-only writer: current round, exact byte-pair hash, UID/node/image/head/qualification references, CAS and expiry. Go repeats real crypto/default projection/current-head verification under locks. No terminal transition, binding, hold release, refund, retry or attestation.';
COMMENT ON FUNCTION pipeline_api.read_pod_selection(UUID) IS 'Scoped stable-ID historical metadata lookup after uncertain COMMIT, including expired/revoked proof. It never returns a current-use capability; absence does not prove rollback of an in-flight transaction.';
COMMIT;
