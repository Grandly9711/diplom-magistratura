-- Qualified Create-only present-Pod finalization after 025. Owner/quiescent
-- installation only. Legacy evidence/guards remain a separate unchanged branch.
BEGIN;
LOCK TABLE pipeline_core.effect_attempts IN SHARE ROW EXCLUSIVE MODE;
DO $$ BEGIN
 IF to_regprocedure('pipeline_admission.pod_selection_context(uuid)') IS NULL THEN
  RAISE EXCEPTION 'qualified Pod finalization requires 025' USING ERRCODE='23514'; END IF;
END $$;
CREATE ROLE pipeline_pod_finalizer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pod_finalizer;

CREATE TABLE pipeline_admission.pod_finalizations(
 command_id UUID PRIMARY KEY,attempt_id UUID NOT NULL UNIQUE REFERENCES pipeline_core.effect_attempts,
 selection_id UUID NOT NULL UNIQUE REFERENCES pipeline_admission.pod_selections,
 selection_version BIGINT NOT NULL CHECK(selection_version>0),
 verification_id UUID NOT NULL REFERENCES pipeline_admission.pod_answers,
 from_state TEXT NOT NULL CHECK(from_state='verifying'),from_version BIGINT NOT NULL CHECK(from_version>=0),
 state_version BIGINT NOT NULL CHECK(state_version=from_version+1),
 final_state TEXT NOT NULL CHECK(final_state='succeeded'),
 kind TEXT NOT NULL CHECK(kind='qualified_present_pod/v1'),
 conditions JSONB NOT NULL,binding JSONB NOT NULL,
 plan_id UUID NOT NULL REFERENCES pipeline_admission.plans,plan_digest TEXT NOT NULL,template_digest TEXT NOT NULL,
 context JSONB NOT NULL,finalized_at TIMESTAMPTZ NOT NULL,finalized_by NAME NOT NULL,finalized_oid OID NOT NULL,
 recording_xid XID8 NOT NULL,
 FOREIGN KEY(attempt_id,state_version) REFERENCES pipeline_audit.attempt_transitions(attempt_id,seq) DEFERRABLE INITIALLY DEFERRED
);
CREATE TRIGGER immutable_pod_finalizations BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.pod_finalizations
 FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();
CREATE TABLE pipeline_admission.pod_finalization_receipts(
 command_id UUID PRIMARY KEY REFERENCES pipeline_admission.pod_finalizations,receipt JSONB NOT NULL
);
ALTER TABLE pipeline_admission.pod_finalizations ADD CONSTRAINT pod_completion_requires_receipt
 FOREIGN KEY(command_id) REFERENCES pipeline_admission.pod_finalization_receipts DEFERRABLE INITIALLY DEFERRED;
CREATE TRIGGER immutable_pod_finalization_receipts BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.pod_finalization_receipts
 FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_admission.pod_finalizer() RETURNS pipeline_admission.pod_principals
LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_pod_finalizer','MEMBER') THEN
  RAISE EXCEPTION 'Pod finalization capability denied' USING ERRCODE='42501'; END IF;
 RETURN pipeline_admission.pod_actor('controller');
END $$;

CREATE FUNCTION pipeline_admission.pod_finalization_context(aid UUID,sid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals;p pipeline_admission.plans;a pipeline_core.effect_attempts;
 op pipeline_core.operations;live pipeline_core.executor_epochs;fence BIGINT;
 selected pipeline_admission.pod_selections;head pipeline_admission.pod_selection_heads;
 saved JSONB;b JSONB;q JSONB;ctx JSONB;doc JSONB;frozen JSONB;template BYTEA;pd TEXT;
BEGIN
 actor:=pipeline_admission.pod_finalizer();
 SELECT plan.* INTO p FROM pipeline_core.effect_attempts ea JOIN pipeline_admission.effects e USING(effect_id)
 JOIN pipeline_admission.plans plan USING(plan_id) WHERE ea.attempt_id=aid AND plan.scope_id=actor.scope_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod finalization scope denied' USING ERRCODE='42501'; END IF;
 PERFORM pipeline_admission.lock_operation_context(p.plan_id);
 SELECT * INTO a FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR NO KEY UPDATE;
 IF a.state IS DISTINCT FROM 'verifying' THEN RAISE EXCEPTION 'Pod finalization requires verifying Attempt' USING ERRCODE='23514'; END IF;
 SELECT * INTO op FROM pipeline_core.operations WHERE operation_id=p.operation_id;
 saved:=pipeline_api.read_current_pod_observation(aid); -- exact latest round/trust locks
 PERFORM 1 FROM pipeline_core.store_metadata WHERE singleton_id AND schema_version=1 AND canonicalization_version='canon-v1' FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod finalization store version denied' USING ERRCODE='23514'; END IF;
 SELECT current_epoch INTO fence FROM pipeline_core.executor_fence WHERE singleton_id FOR SHARE;
 SELECT * INTO live FROM pipeline_core.executor_epochs WHERE epoch=fence FOR SHARE;
 IF live.state IS DISTINCT FROM 'active' OR live.lease_expires_at IS NULL OR live.lease_expires_at<=clock_timestamp() THEN
  RAISE EXCEPTION 'Pod finalization current coordinator unavailable' USING ERRCODE='23514'; END IF;
 SELECT * INTO head FROM pipeline_admission.pod_selection_heads WHERE attempt_id=aid;
 SELECT * INTO selected FROM pipeline_admission.pod_selections WHERE selection_id=sid AND attempt_id=aid;
 IF selected.selection_id IS NULL OR head.selection_id IS DISTINCT FROM sid OR head.version IS DISTINCT FROM selected.version
 OR selected.kind<>'qualified_present_pod/v1' OR (selected.conditions->>'SelectionVersion')::BIGINT<>selected.version-1
 OR selected.conditions->>'AttemptState' IS DISTINCT FROM a.state
 OR (selected.conditions->>'AttemptVersion')::BIGINT IS DISTINCT FROM a.state_version
 OR (selected.conditions->>'OperationVersion')::BIGINT IS DISTINCT FROM op.state_version
 OR (selected.conditions->>'FenceEpoch')::BIGINT IS DISTINCT FROM fence THEN
  RAISE EXCEPTION 'Pod finalization selection or state CAS conflict' USING ERRCODE='40001'; END IF;
 b:=selected.binding;ctx:=saved->'Context';q:=ctx->'Challenge'->'identity';
 SELECT convert_from(payload,'UTF8')::JSONB INTO doc FROM pipeline_admission.pod_answers WHERE verification_id=(saved->'Receipt'->>'VerificationID')::UUID;
 IF ROW(b->>'SelectionID',b->>'Kind',b->>'Profile',b->>'StoreID',b->>'OperationID',b->>'EffectID',b->>'AttemptID',b->>'ResourceID',b->>'TargetDigest',b->>'TemplateDigest',b->>'RequestID',b->>'VerificationID',b->>'PayloadDigest',b->>'EnvelopeDigest',b->>'KeyID',b->>'KeyDigest',b->>'BundleDigest',b->>'TrustEpoch')
 IS DISTINCT FROM ROW(sid::TEXT,'qualified_present_pod/v1','aprime/deployment-pod-owned-fields/v1',q->>'storeId',q->>'operationId',q->>'effectId',aid::TEXT,q->>'resourceId',q->>'declaredTargetDigest',ctx->'Challenge'->>'templateDigest',q->>'requestId',saved->'Receipt'->>'VerificationID',saved->'Signed'->>'PayloadDigest','sha256:'||encode(sha256(decode(saved->'Signed'->>'Envelope','base64')),'hex'),ctx->>'KeyID',ctx->>'KeyDigest',ctx->>'BundleDigest',ctx->>'CurrentTrustEpoch')
 OR b->'Head' IS DISTINCT FROM doc->'head' OR b->'Qualification' IS DISTINCT FROM doc->'qualification'
 OR selected.verification_id IS DISTINCT FROM (saved->'Receipt'->>'VerificationID')::UUID
 OR selected.request_id IS DISTINCT FROM (q->>'requestId')::UUID
 OR clock_timestamp()>=(b->>'ValidUntil')::TIMESTAMPTZ OR (b->>'ValidUntil')::TIMESTAMPTZ>live.lease_expires_at
 OR selected.recorded_at<(saved->'Receipt'->>'ReceivedAt')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'Pod finalization exact proof stale or foreign' USING ERRCODE='23514'; END IF;
 SELECT i.body INTO template FROM pipeline_admission.effects e JOIN pipeline_admission.items i USING(plan_id,ordinal)
 JOIN pipeline_core.plan_resources r ON r.plan_id=i.plan_id AND r.ordinal=i.ordinal
 JOIN pipeline_core.effects effect ON effect.effect_id=e.effect_id
 WHERE e.effect_id=a.effect_id AND r.intended_effect='create' AND r.preflight_status='absent'
 AND r.expected_uid IS NULL AND r.expected_resource_version IS NULL AND i.binding_digest IS NULL AND effect.expected_uid IS NULL;
 SELECT plan_digest INTO pd FROM pipeline_core.deployment_plans WHERE plan_id=p.plan_id;
 PERFORM pipeline_admission.require_release_intent(p.intent_id,p.revision,FALSE);
 frozen:=pipeline_admission.release_record((SELECT artifact_authorization_id FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision),p.scope_id);
 IF template IS NULL OR pd IS NULL OR frozen->'expected'->>'canonicalizationVersion' IS DISTINCT FROM 'aprime/deployment-template-bytes/v2'
 OR b->>'TemplateDigest' IS DISTINCT FROM 'sha256:'||encode(sha256(template),'hex') THEN
  RAISE EXCEPTION 'Pod finalization requires exact admitted v2 Create' USING ERRCODE='23514'; END IF;
 saved:=pipeline_api.read_current_pod_observation(aid); -- fresh time after locks
 RETURN jsonb_build_object('Selected',jsonb_build_object('Binding',selected.binding,'Conditions',selected.conditions,'Version',selected.version,'RecordedAt',selected.recorded_at),
  'Live',jsonb_build_object('Current',saved,'LeaseUntil',live.lease_expires_at,'Conditions',jsonb_build_object(
    'AttemptState',a.state,'AttemptVersion',a.state_version,'OperationVersion',op.state_version,'FenceEpoch',fence,'SelectionVersion',selected.version)),
  'Context',jsonb_build_object('Expected',frozen->'expected','Intent',(frozen->'document')-'template_hex'),
  'Template',encode(template,'base64'),'TemplateDigest','sha256:'||encode(sha256(template),'hex'),'PlanID',p.plan_id,'PlanDigest',pd);
END $$;

CREATE FUNCTION pipeline_api.load_pod_finalization(aid UUID,sid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN
 RETURN pipeline_admission.pod_finalization_context(aid,sid); END $$;

-- Only the current transaction's exact newly qualified command may supply the
-- new typed alternative to the legacy guard. Historical rows are not permits.
CREATE FUNCTION pipeline_admission.pod_terminal_bound(aid UUID,from_version BIGINT,to_version BIGINT) RETURNS BOOLEAN
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE f pipeline_admission.pod_finalizations;info JSONB;
BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_pod_finalizer','MEMBER') THEN RETURN FALSE; END IF;
 SELECT * INTO f FROM pipeline_admission.pod_finalizations WHERE attempt_id=aid AND recording_xid=pg_current_xact_id_if_assigned()
 AND from_state='verifying' AND pod_finalizations.from_version=$2 AND state_version=$3 AND final_state='succeeded' AND kind='qualified_present_pod/v1';
 IF NOT FOUND THEN RETURN FALSE; END IF;
 info:=pipeline_admission.pod_finalization_context(aid,f.selection_id);
 RETURN f.binding=info->'Selected'->'Binding' AND f.conditions=info->'Live'->'Conditions'
 AND f.selection_version=(info->'Selected'->>'Version')::BIGINT AND f.plan_id=(info->>'PlanID')::UUID
 AND f.plan_digest=info->>'PlanDigest' AND f.template_digest=info->>'TemplateDigest' AND f.context=info->'Context'
 AND f.finalized_by=SESSION_USER AND f.finalized_oid=SESSION_USER::regrole::OID
 AND f.finalized_at>=(info->'Selected'->>'RecordedAt')::TIMESTAMPTZ AND clock_timestamp()<(f.binding->>'ValidUntil')::TIMESTAMPTZ;
END $$;

CREATE FUNCTION pipeline_api.finalize_pod(aid UUID,command JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE info JSONB;b JSONB;c JSONB;sid UUID;cid UUID;a pipeline_core.effect_attempts;op pipeline_core.operations;
 actor pipeline_admission.pod_principals;at_time TIMESTAMPTZ;receipt JSONB;
BEGIN
 IF command IS NULL OR jsonb_typeof(command) IS DISTINCT FROM 'object' OR octet_length(command::TEXT)>65536
 OR command-ARRAY['CommandID','SelectionID','Binding','Conditions','PlanID','PlanDigest','Context']<>'{}'::JSONB
 OR NOT command ?& ARRAY['CommandID','SelectionID','Binding','Conditions','PlanID','PlanDigest','Context'] THEN
  RAISE EXCEPTION 'closed bounded Pod finalization command required' USING ERRCODE='22023'; END IF;
 cid:=(command->>'CommandID')::UUID;sid:=(command->>'SelectionID')::UUID;
 IF cid IS NULL OR sid IS NULL THEN RAISE EXCEPTION 'Pod finalization IDs required' USING ERRCODE='22023'; END IF;
 info:=pipeline_admission.pod_finalization_context(aid,sid);b:=command->'Binding';c:=command->'Conditions';
 IF c IS DISTINCT FROM info->'Live'->'Conditions' OR b IS DISTINCT FROM info->'Selected'->'Binding'
 OR command->>'PlanID' IS DISTINCT FROM info->>'PlanID' OR command->>'PlanDigest' IS DISTINCT FROM info->>'PlanDigest'
 OR command->'Context' IS DISTINCT FROM info->'Context'
 OR (c->>'AttemptVersion')::BIGINT>=9223372036854775807 OR (c->>'OperationVersion')::BIGINT>=9223372036854775807 THEN
  RAISE EXCEPTION 'Pod finalization retained context or CAS conflict' USING ERRCODE='40001'; END IF;
 SELECT * INTO a FROM pipeline_core.effect_attempts WHERE attempt_id=aid;
 actor:=pipeline_admission.pod_finalizer();at_time:=clock_timestamp();
 INSERT INTO pipeline_admission.pod_finalizations VALUES(cid,aid,sid,(info->'Selected'->>'Version')::BIGINT,(b->>'VerificationID')::UUID,
  a.state,a.state_version,a.state_version+1,'succeeded','qualified_present_pod/v1',c,b,(info->>'PlanID')::UUID,info->>'PlanDigest',info->>'TemplateDigest',info->'Context',at_time,SESSION_USER,actor.role_oid,pg_current_xact_id());
 IF NOT pipeline_admission.pod_terminal_bound(aid,a.state_version,a.state_version+1) THEN
  RAISE EXCEPTION 'Pod terminal qualification missing' USING ERRCODE='23514'; END IF;
 -- Retain NO KEY UPDATE: do not introduce a FK KEY SHARE -> UPDATE upgrade.
 UPDATE pipeline_core.effect_attempts SET state='succeeded',state_version=a.state_version+1,
  observed_effect_status='effect_observed',terminal_at=at_time,updated_at=at_time WHERE attempt_id=aid;
 SELECT * INTO op FROM pipeline_core.operations WHERE operation_id=(b->>'OperationID')::UUID;
 receipt:=jsonb_build_object('CommandID',cid,'SelectionID',sid,'VerificationID',b->>'VerificationID','State','succeeded','Version',a.state_version+1,
  'OperationState',op.state,'OperationVersion',op.state_version,'FinalizedAt',at_time);
 INSERT INTO pipeline_admission.pod_finalization_receipts VALUES(cid,receipt);RETURN receipt;
END $$;

CREATE FUNCTION pipeline_api.read_pod_finalization(cid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals;result JSONB;
BEGIN
 actor:=pipeline_admission.pod_finalizer();
 SELECT receipt.receipt||jsonb_build_object('Binding',f.binding,'Conditions',f.conditions,
 'SelectionVersion',f.selection_version,'PlanID',f.plan_id,'PlanDigest',f.plan_digest,'TemplateDigest',f.template_digest,'Context',f.context)
 INTO result FROM pipeline_admission.pod_finalizations f JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p ON p.plan_id=e.plan_id AND p.plan_id=f.plan_id
 JOIN pipeline_admission.pod_finalization_receipts receipt ON receipt.command_id=f.command_id
 WHERE f.command_id=cid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'Pod completion not found in scope' USING ERRCODE='42501'; END IF;RETURN result;
END $$;

DO $$ DECLARE obj RECORD;acl RECORD;BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('pod_finalizer','pod_finalization_context','pod_terminal_bound')) OR
 (n.nspname='pipeline_api' AND p.proname IN ('load_pod_finalization','finalize_pod','read_pod_finalization')) LOOP
  EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 ALTER TABLE pipeline_admission.pod_finalizations OWNER TO pipeline_owner;
 ALTER TABLE pipeline_admission.pod_finalization_receipts OWNER TO pipeline_owner;
 FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
 WHERE c.oid IN ('pipeline_admission.pod_finalizations'::regclass,'pipeline_admission.pod_finalization_receipts'::regclass) AND a.grantee<>c.relowner LOOP
  EXECUTE format('REVOKE ALL ON TABLE pipeline_admission.pod_finalizations,pipeline_admission.pod_finalization_receipts FROM %s',CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.load_pod_finalization(UUID,UUID),pipeline_api.finalize_pod(UUID,JSONB),pipeline_api.read_pod_finalization(UUID) TO pipeline_pod_finalizer;
COMMENT ON TABLE pipeline_admission.pod_finalizations IS 'One immutable qualified present-Pod completion per Attempt/selection/command. Exact current proof, retained CI/plan and CAS assertions precede state/journal in one transaction; deferred journal FK prevents orphan qualification. SQL is metadata, not crypto or external CI success. No ResourceBinding or KMS grant.';
COMMENT ON TABLE pipeline_admission.pod_finalization_receipts IS 'Immutable exact historical receipt after state/journal/projection. Deferred reverse FK makes receipt mandatory in the same commit, preventing orphan qualification; later Operation progress never rewrites this receipt.';
COMMENT ON FUNCTION pipeline_admission.pod_finalizer() IS 'Explicit separate finalizer capability plus current actual scoped Controller LOGIN/OID on primary RC. Selector/Witness/read roles receive no terminal grant.';
COMMENT ON FUNCTION pipeline_admission.pod_finalization_context(UUID,UUID) IS 'Fresh exact selected Pod head/round, admitted Create-only body/CI/plan, current trust/fence/lease and state CAS under parent/NO KEY UPDATE/request locks. Application must reverify actual bytes and independent retained inputs before terminal write.';
COMMENT ON FUNCTION pipeline_admission.pod_terminal_bound(UUID,BIGINT,BIGINT) IS 'Private exact current-transaction/new-kind alternative for the core verdict guard. Requires the same enrolled finalizer, scope, immutable selection/byte references, current context, versions and deadline; a historical completion cannot authorize another state transition. No SQL signature verification.';
COMMENT ON FUNCTION pipeline_api.load_pod_finalization(UUID,UUID) IS 'Finalizer-only authorization snapshot; locks end at COMMIT. Finalize must reload and run actual application crypto under its own locks.';
COMMENT ON FUNCTION pipeline_api.finalize_pod(UUID,JSONB) IS 'Qualified Create-only verifying to succeeded metadata writer. Actual Go verification is mandatory; typed command qualification/state/journal/projection commit atomically. No causal authorship, binding, budget/hold release, retry, attestation or KMS. Uncertain COMMIT gives no receipt.';
COMMENT ON FUNCTION pipeline_api.read_pod_finalization(UUID) IS 'Scoped stable-ID historical completion lookup after lost COMMIT, including after expiry/revocation. Neither this data nor DB succeeded is an externally trusted outcome.';
-- The additional typed branch and unchanged legacy guard follow below.
CREATE OR REPLACE FUNCTION pipeline_core.require_attempt_verdict_proof()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NEW.state = OLD.state THEN
        RETURN NEW;
    END IF;
    IF NEW.state='succeeded' AND OLD.state='verifying' AND pipeline_admission.pod_terminal_bound(NEW.attempt_id,OLD.state_version,NEW.state_version) THEN
        RETURN NEW;
    END IF;
    IF NEW.state = 'succeeded' AND NOT EXISTS (
        SELECT 1
          FROM pipeline_audit.verification_evidence ve
          JOIN pipeline_audit.observation_requests r USING (observation_request_id)
         WHERE r.attempt_id = NEW.attempt_id
           AND ve.verdict = 'matches' AND ve.desired_state_status = 'verified'
           AND ve.effect_history_status = 'observed' AND ve.resource_presence = 'present'
           AND pipeline_audit.witness_evidence_bound(NEW.attempt_id, ve.verification_id)
           AND pipeline_audit.evidence_signature_valid(ve.verification_id)) THEN
        RAISE EXCEPTION 'succeeded requires valid witness evidence of this attempt'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.state = 'reconciled_absent' AND NOT EXISTS (
        SELECT 1
          FROM pipeline_audit.verification_evidence ve
          JOIN pipeline_audit.observation_requests r USING (observation_request_id)
         WHERE r.attempt_id = NEW.attempt_id
           AND ve.verdict = 'currently_absent' AND ve.resource_presence = 'absent'
           AND pipeline_audit.witness_evidence_bound(NEW.attempt_id, ve.verification_id)
           AND pipeline_audit.evidence_signature_valid(ve.verification_id)) THEN
        RAISE EXCEPTION 'reconciled_absent requires valid witness evidence of current absence'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.state = 'failed_no_effect' AND NOT EXISTS (
        SELECT 1 FROM pipeline_audit.effect_receipts rc
         WHERE rc.attempt_id = NEW.attempt_id AND rc.observed_effect_status = 'absence_proven')
       AND NOT EXISTS (
        SELECT 1
          FROM pipeline_audit.verification_evidence ve
          JOIN pipeline_audit.observation_requests r USING (observation_request_id)
         WHERE r.attempt_id = NEW.attempt_id
           AND ve.verdict = 'no_effect_proven' AND ve.effect_history_status = 'no_effect_proven'
           AND pipeline_audit.witness_evidence_bound(NEW.attempt_id, ve.verification_id)
           AND pipeline_audit.evidence_signature_valid(ve.verification_id)) THEN
        RAISE EXCEPTION 'failed_no_effect requires an absence-proven receipt or witness no-effect evidence of this attempt'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
COMMENT ON FUNCTION pipeline_core.require_attempt_verdict_proof() IS 'Existing 004 legacy proof predicates remain literal. The separate qualified_present_pod/v1 branch admits only this transaction finalizer qualification, actual application crypto required, exact current scope/round/head/state refs and deadline. Both are metadata gates; no signature or external outcome is inferred from SQL.';
COMMIT;
