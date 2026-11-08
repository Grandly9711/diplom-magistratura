-- Read-only proof assembly after 018 on an owned/quiescent store. No old
-- phase guard is replaced, terminal writer relaxed or attestation stored.
BEGIN;
DO $$ BEGIN
 IF to_regclass('pipeline_admission.observed_absence_finalizations') IS NULL THEN
  RAISE EXCEPTION 'absence outcome reader requires 018' USING ERRCODE='23514'; END IF;
END $$;
SET LOCAL ROLE pipeline_owner;

CREATE FUNCTION pipeline_api.read_absence_outcome(cid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; f pipeline_admission.observed_absence_finalizations;
 p pipeline_admission.plans; a pipeline_core.effect_attempts; op pipeline_core.operations;
 selected pipeline_admission.observation_selections; round pipeline_admission.observation_rounds;
 key pipeline_security.witness_keys; saved JSONB; body BYTEA; template BYTEA; frozen JSONB; pd TEXT;
BEGIN
 IF current_setting('transaction_isolation')<>'read committed' THEN
  RAISE EXCEPTION 'outcome reader requires READ COMMITTED' USING ERRCODE='22023'; END IF;
 actor:=pipeline_admission.observation_actor('controller');
 SELECT proof.* INTO f FROM pipeline_admission.observed_absence_finalizations proof
 JOIN pipeline_core.effect_attempts ea USING(attempt_id) JOIN pipeline_admission.effects e USING(effect_id)
 JOIN pipeline_admission.plans plan USING(plan_id) WHERE proof.command_id=cid AND plan.scope_id=actor.scope_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'qualified absence outcome missing in scope' USING ERRCODE='23514'; END IF;
 SELECT plan.* INTO p FROM pipeline_core.effect_attempts ea JOIN pipeline_admission.effects e USING(effect_id)
 JOIN pipeline_admission.plans plan USING(plan_id) WHERE ea.attempt_id=f.attempt_id;
 -- Parent order matches terminal writers. SHARE excludes phase changes; all
 -- locks end with this read's transaction, so no future signing grant follows.
 PERFORM pipeline_admission.lock_operation_context(p.plan_id);
 SELECT * INTO a FROM pipeline_core.effect_attempts WHERE attempt_id=f.attempt_id FOR SHARE;
 SELECT * INTO op FROM pipeline_core.operations WHERE operation_id=p.operation_id;
 IF a.state IS DISTINCT FROM 'reconciled_absent' OR a.state_version IS DISTINCT FROM f.state_version
 OR op.state IS DISTINCT FROM 'failed' OR op.result_code IS DISTINCT FROM 'ReconciledAbsent'
 OR NOT EXISTS(SELECT 1 FROM pipeline_audit.attempt_transitions t WHERE t.attempt_id=a.attempt_id AND t.seq=f.state_version
   AND t.from_state=f.from_state AND t.to_state=f.final_state)
 OR NOT EXISTS(SELECT 1 FROM pipeline_audit.witness_finalizations proof WHERE proof.attempt_id=a.attempt_id
   AND proof.verification_id=f.verification_id AND proof.signature_check_id=f.signature_check_id
   AND proof.from_state=f.from_state AND proof.from_version=f.from_version AND proof.state_version=f.state_version AND proof.final_state=f.final_state) THEN
  RAISE EXCEPTION 'qualified terminal outcome or journal mismatch' USING ERRCODE='23514'; END IF;
 SELECT s.* INTO selected FROM pipeline_admission.observation_selections s
 JOIN pipeline_admission.observation_selection_heads h USING(attempt_id,selection_id,version)
 WHERE s.attempt_id=a.attempt_id AND s.selection_id=f.selection_id AND s.version=f.selection_version;
 SELECT * INTO round FROM pipeline_admission.observation_rounds WHERE attempt_id=a.attempt_id ORDER BY ordinal DESC LIMIT 1;
 IF selected.selection_id IS NULL OR selected.binding IS DISTINCT FROM f.binding OR selected.verification_id IS DISTINCT FROM f.verification_id
 OR round.request_id IS DISTINCT FROM selected.request_id OR round.ordinal IS DISTINCT FROM (f.binding->>'Round')::BIGINT THEN
  RAISE EXCEPTION 'qualified selection or latest round mismatch' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM pipeline_audit.verification_evidence WHERE verification_id=f.verification_id FOR SHARE;
 SELECT wk.* INTO key FROM pipeline_security.witness_keys wk JOIN pipeline_admission.signed_observations so ON so.witness_key_id=wk.witness_key_id
 WHERE so.verification_id=f.verification_id FOR SHARE OF wk;
 PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id AND NOT emergency_lockdown FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'outcome trust unavailable' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM pipeline_core.store_metadata WHERE singleton_id AND schema_version=1 AND canonicalization_version='canon-v1' FOR SHARE;
 IF NOT FOUND OR key.status IS DISTINCT FROM 'active' OR key.not_before IS NULL OR key.not_after IS NULL
 OR clock_timestamp()<key.not_before OR clock_timestamp()>=key.not_after
 OR EXISTS(SELECT 1 FROM pipeline_audit.evidence_signature_checks WHERE verification_id=f.verification_id AND result='invalid') THEN
  RAISE EXCEPTION 'outcome store, key or signature refusal' USING ERRCODE='23514'; END IF;
 saved:=pipeline_api.read_signed_observation(f.verification_id); -- refresh DB time after trust locks
 IF NOT pipeline_audit.evidence_signature_valid(f.verification_id) OR clock_timestamp()>=(f.binding->>'ValidUntil')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'outcome selected proof expired or lacks current check' USING ERRCODE='23514'; END IF;
 SELECT response_bytes INTO body FROM pipeline_admission.observation_bodies WHERE verification_id=f.verification_id;
 SELECT i.body INTO template FROM pipeline_admission.effects e JOIN pipeline_admission.items i USING(plan_id,ordinal) WHERE e.effect_id=a.effect_id;
 SELECT h.plan_digest INTO pd FROM pipeline_core.deployment_plans h WHERE h.plan_id=p.plan_id;
 PERFORM pipeline_admission.require_release_intent(p.intent_id,p.revision,FALSE);
 frozen:=pipeline_admission.release_record((SELECT artifact_authorization_id FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision),p.scope_id);
 IF body IS NULL OR template IS NULL OR pd IS NULL THEN RAISE EXCEPTION 'outcome exact bytes missing' USING ERRCODE='23514'; END IF;
 RETURN jsonb_build_object('completion',pipeline_api.read_observed_absence_finalization(cid),
  'selected',jsonb_build_object('Binding',selected.binding,'Conditions',selected.conditions,'Version',selected.version,'RecordedAt',selected.recorded_at),
  'current',jsonb_build_object('round',round.ordinal,'requestId',round.request_id,'saved',saved,'responseBody',encode(body,'base64')),
  'context',jsonb_build_object('Expected',frozen->'expected','Intent',(frozen->'document')-'template_hex'),
  'template',encode(template,'base64'),'templateDigest','sha256:'||encode(sha256(template),'hex'),
  'planID',p.plan_id,'planDigest',pd,'attemptState',a.state,'attemptVersion',a.state_version,
  'operationState',op.state,'operationCode',op.result_code,'operationVersion',op.state_version);
END $$;

DO $$ DECLARE acl RECORD; BEGIN
 FOR acl IN SELECT x.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) x
 WHERE p.oid='pipeline_api.read_absence_outcome(uuid)'::regprocedure AND x.grantee<>p.proowner LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION pipeline_api.read_absence_outcome(UUID) FROM %s',CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.read_absence_outcome(UUID) TO pipeline_controller;
COMMENT ON FUNCTION pipeline_api.read_absence_outcome(UUID) IS
'Scoped Controller-only RC read of one qualified reconciled_absent completion, selected proof/head/latest round, terminal journal and frozen admitted request/template. Parent/Attempt/evidence/trust locks yield a coherent current snapshot; invalid, expired, foreign or unqualified proof refuses. No data writes or new Kube/signing capability; application must re-verify exact Witness bytes and independent CI context. Result is unsigned preparation data, not attestation or CI success.';
COMMIT;
