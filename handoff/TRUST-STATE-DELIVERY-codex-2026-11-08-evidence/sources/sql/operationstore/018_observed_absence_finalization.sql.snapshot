-- Qualified terminal consumer after 017, owned/quiescent installation only.
-- No historical source is edited. Only selected current absence is qualified;
-- raw collection evidence and the old generic API remain closed.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_admission.observation_selection_context(uuid)') IS NULL THEN
  RAISE EXCEPTION 'observed absence finalization requires 017' USING ERRCODE='23514'; END IF;
END $$;
SET LOCAL ROLE pipeline_owner;
CREATE TABLE pipeline_admission.observed_absence_finalizations(
 command_id UUID PRIMARY KEY,attempt_id UUID NOT NULL UNIQUE REFERENCES pipeline_core.effect_attempts,
 selection_id UUID NOT NULL UNIQUE REFERENCES pipeline_admission.observation_selections,
 selection_version BIGINT NOT NULL CHECK(selection_version>0),
 verification_id UUID NOT NULL REFERENCES pipeline_admission.observation_bodies,
 signature_check_id BIGINT NOT NULL REFERENCES pipeline_audit.evidence_signature_checks,
 from_state TEXT NOT NULL CHECK(from_state='verifying'),from_version BIGINT NOT NULL CHECK(from_version>=0),
 state_version BIGINT NOT NULL CHECK(state_version=from_version+1),
 final_state TEXT NOT NULL CHECK(final_state='reconciled_absent'),
 conditions JSONB NOT NULL,binding JSONB NOT NULL,
 finalized_at TIMESTAMPTZ NOT NULL,finalized_by NAME NOT NULL,finalized_role_oid OID NOT NULL,
 FOREIGN KEY(attempt_id,state_version) REFERENCES pipeline_audit.attempt_transitions(attempt_id,seq)
);
CREATE TRIGGER immutable_observed_absence_finalizations BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.observed_absence_finalizations
 FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_admission.observed_absence_context(aid UUID,sid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE live JSONB; selected pipeline_admission.observation_selections; head pipeline_admission.observation_selection_heads;
 b JSONB; saved JSONB; ctx JSONB; q JSONB;
BEGIN
 live:=pipeline_admission.observation_selection_context(aid); -- RC + parent/NO KEY UPDATE/evidence/trust locks
 SELECT * INTO head FROM pipeline_admission.observation_selection_heads WHERE attempt_id=aid;
 SELECT * INTO selected FROM pipeline_admission.observation_selections WHERE selection_id=sid AND attempt_id=aid;
 IF selected.selection_id IS NULL OR head.selection_id IS DISTINCT FROM sid OR head.version IS DISTINCT FROM selected.version
 OR selected.kind<>'observed_current_absence/v1' OR selected.version<>(live->'conditions'->>'SelectionVersion')::BIGINT
 OR selected.conditions->>'AttemptState' IS DISTINCT FROM live->'conditions'->>'AttemptState'
 OR selected.conditions->>'AttemptVersion' IS DISTINCT FROM live->'conditions'->>'AttemptVersion'
 OR selected.conditions->>'OperationVersion' IS DISTINCT FROM live->'conditions'->>'OperationVersion'
 OR (selected.conditions->>'SelectionVersion')::BIGINT<>selected.version-1 THEN
  RAISE EXCEPTION 'absence selection head or state CAS conflict' USING ERRCODE='40001'; END IF;
 b:=selected.binding;saved:=live->'current'->'saved';ctx:=saved->'context';q:=ctx->'challenge';
 IF ROW(b->>'StoreID',b->>'OperationID',b->>'EffectID',b->>'AttemptID',b->>'ResourceID',b->>'TargetDigest',b->>'TemplateDigest',b->>'Round',b->>'RequestID',b->>'VerificationID',b->>'PayloadDigest',b->>'SignatureDigest',b->>'ResponseDigest',b->>'KeyID',b->>'KeyDigest',b->>'BundleDigest',b->>'TrustEpoch')
 IS DISTINCT FROM ROW(q->>'storeId',q->>'operationId',q->>'effectId',aid::TEXT,q->>'resourceId',q->>'declaredTargetDigest',live->>'templateDigest',live->'current'->>'round',live->'current'->>'requestId',saved->'receipt'->>'verificationId',saved->>'payloadDigest',saved->>'signatureDigest',saved->>'actualDigest',ctx->>'keyId',ctx->>'keyDigest',ctx->>'bundleDigest',ctx->>'currentTrustEpoch')
 OR saved->>'verdict' IS DISTINCT FROM 'currently_absent' OR saved->>'presence' IS DISTINCT FROM 'absent'
 OR coalesce(saved->>'uid','')<>'' OR coalesce(saved->>'resourceVersion','')<>''
 OR ctx->>'keyStatus' IS DISTINCT FROM 'active' OR q->>'trustEpoch' IS DISTINCT FROM ctx->>'currentTrustEpoch'
 OR clock_timestamp()>=(b->>'ValidUntil')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'absence selected evidence is stale or foreign' USING ERRCODE='23514'; END IF;
 RETURN jsonb_build_object('live',live,'selected',jsonb_build_object('Binding',selected.binding,'Conditions',selected.conditions,'Version',selected.version,'RecordedAt',selected.recorded_at));
END $$;

CREATE FUNCTION pipeline_api.load_observed_absence_finalization(aid UUID,sid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN RETURN pipeline_admission.observed_absence_context(aid,sid); END $$;

-- Only the new qualified consumer can create this exact terminal proof row.
-- Raw old API calls have no qualification and still roll back atomically.
CREATE OR REPLACE FUNCTION pipeline_admission.refuse_collection_finalization() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 IF EXISTS(SELECT 1 FROM pipeline_audit.verification_evidence ve JOIN pipeline_audit.observation_requests r USING(observation_request_id)
  WHERE ve.verification_id=NEW.verification_id AND (ve.predicate_version='aprime-observation/v1' OR r.observation_profile='deployment-read-v1'))
 AND NOT EXISTS(SELECT 1 FROM pipeline_admission.observed_absence_finalizations f
  WHERE f.attempt_id=NEW.attempt_id AND f.verification_id=NEW.verification_id
  AND f.signature_check_id=NEW.signature_check_id AND f.from_state=NEW.from_state AND f.from_version=NEW.from_version
  AND f.state_version=NEW.state_version AND NEW.final_state='reconciled_absent' AND f.final_state=NEW.final_state) THEN
  RAISE EXCEPTION 'collection-only observation cannot finalize an Attempt without qualified absence consumer' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END $$;

CREATE FUNCTION pipeline_api.finalize_observed_absence(aid UUID,command JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; live JSONB; b JSONB; c JSONB; sid UUID; cid UUID; vid UUID; selected_check BIGINT;
 a pipeline_core.effect_attempts; op pipeline_core.operations; actor pipeline_admission.observation_principals; at_time TIMESTAMPTZ;
BEGIN
 IF command IS NULL OR jsonb_typeof(command) IS DISTINCT FROM 'object' OR octet_length(command::TEXT)>16384
 OR command-ARRAY['CommandID','SelectionID','Binding','Conditions']<>'{}'::JSONB OR NOT command ?& ARRAY['CommandID','SelectionID','Binding','Conditions'] THEN
  RAISE EXCEPTION 'closed observed absence command required' USING ERRCODE='22023'; END IF;
 cid:=(command->>'CommandID')::UUID;sid:=(command->>'SelectionID')::UUID;b:=command->'Binding';c:=command->'Conditions';
 IF cid IS NULL OR sid IS NULL THEN RAISE EXCEPTION 'absence command and selection IDs required' USING ERRCODE='22023'; END IF;
 info:=pipeline_admission.observed_absence_context(aid,sid);live:=info->'live';
 IF b IS DISTINCT FROM info->'selected'->'Binding' OR c IS DISTINCT FROM live->'conditions'
 OR (c->>'AttemptVersion')::BIGINT>=9223372036854775807 OR (c->>'OperationVersion')::BIGINT>=9223372036854775807 THEN
  RAISE EXCEPTION 'absence finalization CAS conflict' USING ERRCODE='40001'; END IF;
 vid:=(b->>'VerificationID')::UUID;
 IF NOT pipeline_audit.witness_evidence_bound(aid,vid) THEN
  RAISE EXCEPTION 'absence proof is not bound to target and outcome phase' USING ERRCODE='23514'; END IF;
 -- The application has just re-verified actual bytes inside these locks. Reuse
 -- a current exact valid check instead of replaying the historical write-once
 -- API; otherwise record its assertion atomically with this terminal command.
 IF NOT pipeline_audit.evidence_signature_valid(vid) THEN
  PERFORM pipeline_api.record_evidence_signature_check(vid,'ed25519/dsse-v1','aprime-observation/v1',
   b->>'PayloadDigest',b->>'KeyDigest','valid',NULL,'aprime-observed-absence/v1',b->>'BundleDigest');
 END IF;
 SELECT check_id INTO selected_check FROM pipeline_audit.evidence_signature_checks
 WHERE verification_id=vid AND result='valid' AND trust_bundle_digest=b->>'BundleDigest'
 AND trust_epoch=(b->>'TrustEpoch')::BIGINT ORDER BY check_id DESC LIMIT 1;
 IF selected_check IS NULL THEN RAISE EXCEPTION 'absence valid signature check missing' USING ERRCODE='23514'; END IF;
 at_time:=clock_timestamp();
 IF at_time>=(b->>'ValidUntil')::TIMESTAMPTZ OR at_time>=(live->>'keyNotAfter')::TIMESTAMPTZ OR at_time>=(live->>'leaseUntil')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'absence proof expired before terminal write' USING ERRCODE='23514'; END IF;
 SELECT * INTO a FROM pipeline_core.effect_attempts WHERE attempt_id=aid;
 -- Keep NO KEY UPDATE. A queued new challenge may already hold FK KEY SHARE;
 -- upgrading to UPDATE here would recreate the lock-upgrade deadlock.
 UPDATE pipeline_core.effect_attempts SET state='reconciled_absent',state_version=a.state_version+1,
 observed_effect_status='currently_absent',terminal_at=at_time,updated_at=at_time WHERE attempt_id=aid;
 actor:=pipeline_admission.observation_actor('controller');
 INSERT INTO pipeline_admission.observed_absence_finalizations VALUES(cid,aid,sid,(info->'selected'->>'Version')::BIGINT,vid,selected_check,
 a.state,a.state_version,a.state_version+1,'reconciled_absent',c,b,at_time,SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_audit.witness_finalizations(attempt_id,verification_id,signature_check_id,from_state,from_version,final_state,state_version)
 VALUES(aid,vid,selected_check,a.state,a.state_version,'reconciled_absent',a.state_version+1);
 SELECT o.* INTO op FROM pipeline_core.operations o WHERE o.operation_id=(b->>'OperationID')::UUID;
 RETURN jsonb_build_object('CommandID',cid,'SelectionID',sid,'VerificationID',vid,'State','reconciled_absent','Version',a.state_version+1,
 'OperationState',op.state,'OperationVersion',op.state_version,'FinalizedAt',at_time);
END $$;

CREATE FUNCTION pipeline_api.read_observed_absence_finalization(cid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; result JSONB;
BEGIN
 actor:=pipeline_admission.observation_actor('controller');
 SELECT jsonb_build_object('CommandID',f.command_id,'SelectionID',f.selection_id,'VerificationID',f.verification_id,
 'State',f.final_state,'Version',f.state_version,'FinalizedAt',f.finalized_at,'Binding',f.binding,'Conditions',f.conditions,'SelectionVersion',f.selection_version)
 INTO result FROM pipeline_admission.observed_absence_finalizations f JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id)
 WHERE f.command_id=cid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'observed absence completion not found in scope' USING ERRCODE='23514'; END IF;
 RETURN result;
END $$;

DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('observed_absence_context','refuse_collection_finalization')) OR
 (n.nspname='pipeline_api' AND p.proname IN ('load_observed_absence_finalization','finalize_observed_absence','read_observed_absence_finalization')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
 WHERE c.oid='pipeline_admission.observed_absence_finalizations'::regclass AND a.grantee<>c.relowner LOOP
  EXECUTE format('REVOKE ALL ON TABLE pipeline_admission.observed_absence_finalizations FROM %s',CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.load_observed_absence_finalization(UUID,UUID),pipeline_api.finalize_observed_absence(UUID,JSONB),pipeline_api.read_observed_absence_finalization(UUID) TO pipeline_controller;
COMMENT ON TABLE pipeline_admission.observed_absence_finalizations IS
'One immutable qualified selected-absence completion per Attempt/selection/command. Created after the terminal state/journal and atomically with the selected legacy proof. DB metadata is not external cryptographic authority; no retry, ownership or attestation follows.';
COMMENT ON FUNCTION pipeline_admission.observed_absence_context(UUID,UUID) IS
'Private RC locked exact current selection/head/evidence context for the scoped Controller. Reject stale selection, different Attempt/Operation versions, current-round/trust/digest drift and expiry. Retains NO KEY UPDATE through terminal write; application must verify actual bytes again.';
COMMENT ON FUNCTION pipeline_api.load_observed_absence_finalization(UUID,UUID) IS
'Scoped Controller authorization snapshot; released statement locks grant no terminal permission. Commit must reload under its own transaction and re-verify exact signature/body.';
COMMENT ON FUNCTION pipeline_api.finalize_observed_absence(UUID,JSONB) IS
'Qualified observed-absence-only metadata writer: current head/round/CAS/trust/signature-check and freshness gates, verifying -> reconciled_absent, journal/projection/typed proof/selected legacy proof in one transaction. Go performs actual crypto. No holds/budgets released, no historical no-effect, no automatic retry. Failed/lost COMMIT returns no confirmed receipt.';
COMMENT ON FUNCTION pipeline_admission.refuse_collection_finalization() IS
'Collection finalization stays closed except the exact reconciled_absent proof already qualified by the new controlled consumer in the same transaction. Old raw collection/legacy-shaped paths have no qualification; failure rolls their state/journal back. Historical profiles retain existing behavior.';
COMMENT ON FUNCTION pipeline_api.read_observed_absence_finalization(UUID) IS
'Scoped historical completion metadata lookup by stable command ID after uncertain COMMIT. Does not reauthorize stale evidence or create an external attestation; missing is not proof against an in-flight commit.';
COMMIT;
