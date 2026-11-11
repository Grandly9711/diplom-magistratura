-- Explicit v2 present-Pod marker-backed KMS signing after027. Owned/quiescent install
-- only. Historical payloads and migrations remain unchanged; no Kube effect or
-- trusted external outcome follows from SQL labels without real envelope crypto.
BEGIN;
DO $$ BEGIN IF to_regprocedure('pipeline_api.read_frozen_pod_outcome(uuid)') IS NULL THEN
 RAISE EXCEPTION 'outcome signing requires027' USING ERRCODE='23514'; END IF; END $$;
CREATE ROLE pipeline_pod_outcome_signer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pod_outcome_signer;
SET LOCAL ROLE pipeline_owner;
CREATE TABLE pipeline_admission.pod_outcome_signing_budgets(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.frozen_pod_outcome_payloads,
 rounds_limit BIGINT NOT NULL CHECK(rounds_limit BETWEEN 1 AND 16),rounds_used BIGINT NOT NULL DEFAULT 0 CHECK(rounds_used BETWEEN 0 AND rounds_limit),
 funded_at TIMESTAMPTZ NOT NULL,funded_by NAME NOT NULL,funded_role_oid OID NOT NULL
);
CREATE TABLE pipeline_admission.pod_outcome_signing_rounds(
 command_id UUID PRIMARY KEY,attempt_id UUID NOT NULL REFERENCES pipeline_admission.pod_outcome_signing_budgets,
 ordinal BIGINT NOT NULL CHECK(ordinal>0),payload_digest TEXT NOT NULL,signing_input_digest TEXT NOT NULL,
 authority_id UUID NOT NULL,authority_revision BIGINT NOT NULL,authority_epoch BIGINT NOT NULL,
 possible_contacts INTEGER NOT NULL CHECK(possible_contacts=2),state TEXT NOT NULL CHECK(state='may_have_contacted_kms'),
 marked_at TIMESTAMPTZ NOT NULL,marked_by NAME NOT NULL,marked_role_oid OID NOT NULL,
 UNIQUE(attempt_id,ordinal),FOREIGN KEY(authority_id,authority_revision) REFERENCES pipeline_admission.pod_outcome_authority_events
);
CREATE TABLE pipeline_admission.pod_outcome_attestations(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.frozen_pod_outcome_payloads,command_id UUID NOT NULL UNIQUE REFERENCES pipeline_admission.pod_outcome_signing_rounds,
 payload_digest TEXT NOT NULL,envelope BYTEA NOT NULL CHECK(octet_length(envelope) BETWEEN 1 AND 2097152),
 envelope_digest TEXT NOT NULL CHECK(envelope_digest='sha256:'||encode(sha256(envelope),'hex')),
 accepted_at TIMESTAMPTZ NOT NULL,accepted_by NAME NOT NULL,accepted_role_oid OID NOT NULL
);
CREATE TABLE pipeline_admission.pod_outcome_attestation_events(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.pod_outcome_attestations,command_id UUID NOT NULL,envelope_digest TEXT NOT NULL,
 recorded_at TIMESTAMPTZ NOT NULL,recorded_by NAME NOT NULL,recorded_role_oid OID NOT NULL
);
DO $$ DECLARE t TEXT; BEGIN FOREACH t IN ARRAY ARRAY['pod_outcome_signing_rounds','pod_outcome_attestations','pod_outcome_attestation_events'] LOOP
 EXECUTE format('CREATE TRIGGER immutable_outcome_signing BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.%I FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row()',t);
END LOOP; END $$;


CREATE FUNCTION pipeline_admission.pod_signing_actor() RETURNS pipeline_admission.pod_principals
LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_pod_outcome_signer','MEMBER')
 OR pg_has_role(SESSION_USER,'pipeline_pod_controller','USAGE') OR pg_has_role(SESSION_USER,'pipeline_pod_controller','SET') THEN
  RAISE EXCEPTION 'Pod outcome signer capability denied' USING ERRCODE='42501'; END IF;
 RETURN pipeline_admission.pod_actor('controller');
END $$;
CREATE FUNCTION pipeline_admission.pod_signing_observation(rid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE wanted TEXT:='controller'; actor pipeline_admission.pod_principals; plan pipeline_admission.plans;
 req pipeline_admission.pod_requests;a pipeline_core.effect_attempts; result JSONB; latest UUID;
BEGIN
 actor:=pipeline_admission.pod_signing_actor();
 SELECT p.* INTO plan FROM pipeline_audit.observation_requests r JOIN pipeline_core.effect_attempts ea ON ea.attempt_id=r.attempt_id
 JOIN pipeline_admission.effects ae USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id)
 WHERE r.observation_request_id=rid AND p.scope_id=actor.scope_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod observation scope denied' USING ERRCODE='42501'; END IF;
 PERFORM pipeline_admission.lock_operation_context(plan.plan_id);
 SELECT ea.* INTO a FROM pipeline_core.effect_attempts ea JOIN pipeline_audit.observation_requests r ON r.attempt_id=ea.attempt_id
 WHERE r.observation_request_id=rid FOR SHARE OF ea;
 IF a.state<>'succeeded' THEN RAISE EXCEPTION 'Pod observation requires succeeded Attempt' USING ERRCODE='23514'; END IF;
 SELECT request_id INTO latest FROM pipeline_admission.observation_rounds WHERE attempt_id=a.attempt_id ORDER BY ordinal DESC LIMIT 1;
 IF latest IS DISTINCT FROM rid THEN RAISE EXCEPTION 'newer issued observation blocks Pod proof' USING ERRCODE='23514'; END IF;
 SELECT * INTO req FROM pipeline_admission.pod_requests WHERE request_id=rid FOR SHARE;
 IF NOT FOUND OR (wanted='witness' AND req.witness_key_id IS DISTINCT FROM actor.witness_key_id) THEN
  RAISE EXCEPTION 'Pod protocol/key registration denied' USING ERRCODE='42501'; END IF;
 IF wanted='witness' AND req.state<>'issued' AND ROW(req.claim_login,req.claim_oid) IS DISTINCT FROM ROW(SESSION_USER,SESSION_USER::regrole::OID) THEN
  RAISE EXCEPTION 'Pod claim belongs to another LOGIN/OID' USING ERRCODE='42501'; END IF;
 PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id AND NOT emergency_lockdown FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod trust unavailable' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM pipeline_security.witness_keys WHERE witness_key_id=req.witness_key_id AND status='active'
  AND not_before<=clock_timestamp() AND not_after>clock_timestamp() FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod Witness key unavailable' USING ERRCODE='23514'; END IF;
 SELECT jsonb_build_object('Challenge',jsonb_build_object('identity',jsonb_build_object(
   'version','aprime-pod-observation/v1','storeId',sm.store_uuid,'requestId',r.observation_request_id,
   'operationId',e.operation_id,'effectId',e.effect_id,'attemptId',a.attempt_id,'resourceId',ri.resource_id,
   'clusterId',ci.cluster_identity_id,'apiGroup',ri.api_group,'apiResource',ri.api_resource,'container',ai.container_name,
   'namespace',ri.namespace,'name',ri.name,'nonce',r.nonce,'declaredTargetDigest',e.target_digest,
   'endpointDigest',ci.endpoint_digest,'leafSPKIDigest',ci.ca_or_spki_digest,'expectedUid',coalesce(e.expected_uid,''),
   'executorEpoch',a.executor_epoch,'trustEpoch',r.trust_epoch,'issuedAt',r.issued_at,'expiresAt',r.expires_at),
   'templateDigest','sha256:'||encode(sha256(item.body),'hex')),
   'DatabaseNow',clock_timestamp(),'RequestState',req.state,'ContactCount',req.contacts,
   'BundleDigest',sm.witness_trust_bundle_digest,'KeyID',wk.witness_key_id,'KeyDigest',wk.public_material_digest,
   'KeyStatus',wk.status,'CurrentTrustEpoch',ts.current_epoch,'MaxAgeMilliseconds',least(sm.evidence_max_age_ms,60000),
   'QualificationRef',g.qualification_ref)
 INTO result FROM pipeline_audit.observation_requests r
 JOIN pipeline_core.effects e ON e.effect_id=a.effect_id
 JOIN pipeline_admission.effects ae ON ae.effect_id=e.effect_id
 JOIN pipeline_admission.items item ON item.plan_id=ae.plan_id AND item.ordinal=ae.ordinal
 JOIN pipeline_core.accepted_intents ai ON ai.intent_id=plan.intent_id AND ai.revision=plan.revision
 JOIN pipeline_core.resource_identities ri ON ri.resource_id=e.resource_id AND ri.resource_id=r.resource_id
 JOIN pipeline_core.cluster_identities ci ON ci.cluster_identity_id=ri.cluster_identity_id
 JOIN pipeline_admission.scopes s ON s.scope_id=plan.scope_id AND s.cluster_id=ri.cluster_identity_id AND s.namespace=ri.namespace
 JOIN pipeline_admission.release_domains d ON d.scope_id=s.scope_id AND d.spec_version='aprime/deployment-template-bytes/v2'
 JOIN pipeline_core.store_metadata sm ON sm.singleton_id AND sm.schema_version=1 AND sm.canonicalization_version='canon-v1'
 JOIN aprime_gate.gates g ON g.store_uuid=sm.store_uuid AND g.cluster_id=ci.cluster_identity_id
   AND g.stage='open' AND g.incident_ref IS NULL AND g.profile_ref='aprime/deployment-template-bytes/v2'
 JOIN pipeline_security.trust_state ts ON ts.singleton_id AND NOT ts.emergency_lockdown
 JOIN pipeline_security.witness_keys wk ON wk.witness_key_id=req.witness_key_id
 WHERE r.observation_request_id=rid AND r.attempt_id=a.attempt_id AND r.observation_profile='deployment-read-v1'
  AND r.predicate_version='aprime-observation/v1' AND r.trust_epoch=ts.current_epoch
  AND r.expires_at>clock_timestamp() AND r.expires_at<=r.issued_at+interval '60 seconds'
  AND EXISTS(SELECT 1 FROM pipeline_audit.attempt_transitions t WHERE t.attempt_id=a.attempt_id
    AND t.from_state='executing' AND t.to_state IN ('verifying','indeterminate') AND t.at_time<r.issued_at);
 IF result IS NULL THEN RAISE EXCEPTION 'Pod scope/profile/clock/current trust denied' USING ERRCODE='23514'; END IF;
 RETURN result;
END $$;

CREATE FUNCTION pipeline_admission.pod_signing_proof(fid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals; f pipeline_admission.pod_finalizations;
 p pipeline_admission.plans;a pipeline_core.effect_attempts;op pipeline_core.operations;
 selected pipeline_admission.pod_selections;head pipeline_admission.pod_selection_heads;
 saved JSONB;ctx JSONB;completion JSONB;frozen JSONB;template BYTEA;pd TEXT;
BEGIN
 actor:=pipeline_admission.pod_signing_actor();
 SELECT proof.* INTO f FROM pipeline_admission.pod_finalizations proof
 JOIN pipeline_core.effect_attempts ea USING(attempt_id) JOIN pipeline_admission.effects e USING(effect_id)
 JOIN pipeline_admission.plans plan ON plan.plan_id=e.plan_id AND plan.plan_id=proof.plan_id
 WHERE proof.command_id=fid AND plan.scope_id=actor.scope_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'qualified Pod outcome not found in scope' USING ERRCODE='42501'; END IF;
 SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=f.plan_id;
 PERFORM pipeline_admission.lock_operation_context(p.plan_id);
 SELECT * INTO a FROM pipeline_core.effect_attempts WHERE attempt_id=f.attempt_id FOR SHARE;
 SELECT * INTO op FROM pipeline_core.operations WHERE operation_id=p.operation_id;
 IF a.state IS DISTINCT FROM 'succeeded' OR a.state_version IS DISTINCT FROM f.state_version
 OR op.state IS DISTINCT FROM 'succeeded' OR op.result_code IS DISTINCT FROM 'Succeeded'
 OR NOT EXISTS(SELECT 1 FROM pipeline_audit.attempt_transitions t WHERE t.attempt_id=a.attempt_id AND t.seq=f.state_version
 AND t.from_state=f.from_state AND t.to_state=f.final_state) THEN
  RAISE EXCEPTION 'qualified Pod terminal or journal mismatch' USING ERRCODE='23514'; END IF;
 SELECT * INTO head FROM pipeline_admission.pod_selection_heads WHERE attempt_id=a.attempt_id;
 SELECT * INTO selected FROM pipeline_admission.pod_selections WHERE selection_id=f.selection_id AND attempt_id=a.attempt_id;
 IF selected.selection_id IS NULL OR head.selection_id IS DISTINCT FROM f.selection_id OR head.version IS DISTINCT FROM f.selection_version
 OR selected.version IS DISTINCT FROM f.selection_version OR selected.binding IS DISTINCT FROM f.binding OR selected.conditions->>'AttemptState' IS DISTINCT FROM f.from_state
 OR selected.verification_id IS DISTINCT FROM f.verification_id OR (selected.conditions->>'AttemptVersion')::BIGINT IS DISTINCT FROM f.from_version THEN
  RAISE EXCEPTION 'qualified Pod selection mismatch' USING ERRCODE='23514'; END IF;
 ctx:=pipeline_admission.pod_signing_observation(selected.request_id);
 SELECT jsonb_build_object('Context',ctx,'Signed',jsonb_build_object('Payload',encode(ans.payload,'base64'),
 'Envelope',encode(ans.envelope,'base64'),'PayloadDigest',ans.payload_digest),
 'Receipt',jsonb_build_object('VerificationID',ans.verification_id,'ReceivedAt',ans.received_at)) INTO saved
 FROM pipeline_admission.pod_answers ans WHERE ans.request_id=selected.request_id AND ans.verification_id=f.verification_id;
 IF saved IS NULL OR ctx->>'RequestState' IS DISTINCT FROM 'answered' OR (ctx->>'ContactCount')::BIGINT<>8
 OR ctx->'Challenge'->'identity'->>'requestId' IS DISTINCT FROM f.binding->>'RequestID'
 OR clock_timestamp()>=(f.binding->>'ValidUntil')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'qualified Pod proof unavailable or expired' USING ERRCODE='23514'; END IF;
 SELECT i.body INTO template FROM pipeline_admission.effects e JOIN pipeline_admission.items i USING(plan_id,ordinal)
 JOIN pipeline_core.plan_resources r ON r.plan_id=i.plan_id AND r.ordinal=i.ordinal
 JOIN pipeline_core.effects effect ON effect.effect_id=e.effect_id
 WHERE e.effect_id=a.effect_id AND r.intended_effect='create' AND r.preflight_status='absent'
 AND r.expected_uid IS NULL AND r.expected_resource_version IS NULL AND i.binding_digest IS NULL AND effect.expected_uid IS NULL;
 SELECT plan_digest INTO pd FROM pipeline_core.deployment_plans WHERE plan_id=p.plan_id;
 PERFORM pipeline_admission.require_release_intent(p.intent_id,p.revision,FALSE);
 frozen:=pipeline_admission.release_record((SELECT artifact_authorization_id FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision),p.scope_id);
 IF template IS NULL OR pd IS DISTINCT FROM f.plan_digest OR f.template_digest IS DISTINCT FROM 'sha256:'||encode(sha256(template),'hex')
 OR f.context IS DISTINCT FROM jsonb_build_object('Expected',frozen->'expected','Intent',(frozen->'document')-'template_hex')
 OR f.context#>>'{Expected,canonicalizationVersion}' IS DISTINCT FROM 'aprime/deployment-template-bytes/v2' THEN
  RAISE EXCEPTION 'Pod outcome admitted Create/CI/plan mismatch' USING ERRCODE='23514'; END IF;
 SELECT receipt||jsonb_build_object('Binding',f.binding,'Conditions',f.conditions,'SelectionVersion',f.selection_version,
 'PlanID',f.plan_id,'PlanDigest',f.plan_digest,'TemplateDigest',f.template_digest,'Context',f.context)
 INTO completion FROM pipeline_admission.pod_finalization_receipts WHERE command_id=fid;
 IF completion IS NULL OR completion->>'CommandID' IS DISTINCT FROM fid::TEXT OR (completion->>'Version')::BIGINT IS DISTINCT FROM f.state_version THEN
  RAISE EXCEPTION 'Pod terminal original receipt mismatch' USING ERRCODE='23514'; END IF;
 RETURN jsonb_build_object('Completion',completion,'Selected',jsonb_build_object('Binding',selected.binding,'Conditions',selected.conditions,'Version',selected.version,'RecordedAt',selected.recorded_at),
 'Current',saved,'Context',f.context,'PlanID',p.plan_id,'PlanDigest',pd,'TemplateDigest',f.template_digest,'Template',encode(template,'base64'),
 'AttemptState',a.state,'AttemptVersion',a.state_version,'OperationState',op.state,'OperationCode',op.result_code,'OperationVersion',op.state_version);
END $$;

CREATE FUNCTION pipeline_admission.pod_signing_freeze_context(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE proof JSONB; actor pipeline_admission.pod_principals; a pipeline_admission.pod_outcome_authority_events; p JSONB;
BEGIN
 proof:=pipeline_admission.pod_signing_proof(fid); -- RC + parent/Attempt/evidence/Witness locks
 actor:=pipeline_admission.pod_signing_actor();
 SELECT e.* INTO a FROM pipeline_admission.pod_outcome_authority_heads h JOIN pipeline_admission.pod_outcome_authority_events e USING(authority_id,revision)
 WHERE h.authority_id=auth AND h.scope_id=actor.scope_id AND e.scope_id=actor.scope_id FOR SHARE OF h;
 p:=a.definition;
 IF a.authority_id IS NULL OR a.status<>'active' OR p->>'purpose'<>'outcome_attestation' OR clock_timestamp()<(p->>'notBefore')::TIMESTAMPTZ OR clock_timestamp()>=(p->>'notAfter')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'current outcome authority unavailable' USING ERRCODE='23514'; END IF;
 -- Refresh proof DB time after any wait on the authority head.
 proof:=pipeline_admission.pod_signing_proof(fid);
 RETURN jsonb_build_object('proof',proof,'issuedAt',coalesce((SELECT convert_from(f.payload,'UTF8')::JSONB#>>'{predicate,issuedAt}' FROM pipeline_admission.frozen_pod_outcome_payloads f WHERE f.finalization_id=fid),proof#>>'{Current,Context,DatabaseNow}'),
 'registry',jsonb_build_object('AuthorityID',auth,'ScopeID',a.scope_id,'ControlDomainID',p->>'controlDomainID',
  'BundleDigest',a.bundle_digest,'RootKeyDigest',a.root_key_digest,'Purpose',p->>'purpose','Status',a.status,'KeyID',p->>'keyID','KeyRef',p->>'keyRef',
  'Algorithm',p->>'algorithm','PublicKeyDigest',p->>'publicKeyDigest','Epoch',a.epoch,'Revision',a.revision));
END $$;

CREATE FUNCTION pipeline_admission.pod_signing_frozen(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.pod_principals; result JSONB;
BEGIN
 actor:=pipeline_admission.pod_signing_actor();
 SELECT pipeline_admission.frozen_pod_outcome_receipt(aid,TRUE)||jsonb_build_object('PayloadType',f.payload_type,'Payload',encode(f.payload,'base64')) INTO result
 FROM pipeline_admission.frozen_pod_outcome_payloads f JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id) WHERE f.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'frozen outcome not found in scope' USING ERRCODE='23514'; END IF;
 RETURN result;
END $$;

CREATE FUNCTION pipeline_api.fund_pod_outcome_signing(aid UUID,rounds BIGINT) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.outcome_security_principals; scope UUID; old BIGINT;
BEGIN
 SELECT p.* INTO actor FROM pipeline_admission.outcome_security_principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
 WHERE p.login=SESSION_USER AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls) AND pg_has_role(SESSION_USER,'pipeline_outcome_security','MEMBER') FOR SHARE OF p;
 IF NOT FOUND THEN RAISE EXCEPTION 'outcome budget SecurityOperator denied' USING ERRCODE='42501'; END IF;
 SELECT p.scope_id INTO scope FROM pipeline_admission.frozen_pod_outcome_payloads f JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id) WHERE f.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF scope IS NULL OR rounds IS NULL OR rounds NOT BETWEEN 1 AND 16 THEN RAISE EXCEPTION 'outcome budget scope or bounds denied' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM pipeline_admission.scopes WHERE scope_id=scope FOR UPDATE;
 SELECT rounds_limit INTO old FROM pipeline_admission.pod_outcome_signing_budgets WHERE attempt_id=aid;
 IF FOUND THEN IF old<>rounds THEN RAISE EXCEPTION 'outcome signing budget cannot be reset' USING ERRCODE='23514'; END IF; RETURN; END IF;
 INSERT INTO pipeline_admission.pod_outcome_signing_budgets VALUES(aid,rounds,0,clock_timestamp(),SESSION_USER,actor.role_oid);
END $$;

CREATE FUNCTION pipeline_admission.pod_outcome_signing_context(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE live JSONB; aid UUID; budget pipeline_admission.pod_outcome_signing_budgets; saved BYTEA;
BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_pod_outcome_signer','MEMBER') THEN RAISE EXCEPTION 'outcome signer capability denied' USING ERRCODE='42501'; END IF;
 live:=pipeline_admission.pod_signing_freeze_context(fid,auth);aid:=(live#>>'{proof,Completion,Binding,AttemptID}')::UUID;
 SELECT * INTO budget FROM pipeline_admission.pod_outcome_signing_budgets WHERE attempt_id=aid FOR UPDATE;
 IF NOT FOUND OR budget.rounds_used IS DISTINCT FROM (SELECT count(*) FROM pipeline_admission.pod_outcome_signing_rounds WHERE attempt_id=aid) THEN
  RAISE EXCEPTION 'outcome signing budget ledger unavailable' USING ERRCODE='23514'; END IF;
 SELECT envelope INTO saved FROM pipeline_admission.pod_outcome_attestations WHERE attempt_id=aid;
 RETURN jsonb_build_object('context',live,'frozen',pipeline_admission.pod_signing_frozen(aid),'envelope',encode(coalesce(saved,''::BYTEA),'base64'),
  'roundsUsed',budget.rounds_used,'roundsLimit',budget.rounds_limit);
END $$;
CREATE FUNCTION pipeline_api.load_pod_outcome_signing(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN RETURN pipeline_admission.pod_outcome_signing_context(fid,auth); END $$;

CREATE FUNCTION pipeline_api.begin_pod_outcome_signature(fid UUID,cid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; aid UUID; f pipeline_admission.frozen_pod_outcome_payloads; actor pipeline_admission.pod_principals; n BIGINT;
BEGIN
 info:=pipeline_admission.pod_outcome_signing_context(fid,auth);aid:=(info#>>'{frozen,AttemptID}')::UUID;
 IF info->>'envelope'<>'' THEN RETURN jsonb_build_object('New',FALSE,'CommandID',cid,'Envelope',info->>'envelope'); END IF;
 IF cid IS NULL OR EXISTS(SELECT 1 FROM pipeline_admission.pod_outcome_signing_rounds WHERE command_id=cid) THEN
  RAISE EXCEPTION 'outcome signing marker already used or absent' USING ERRCODE='23514'; END IF;
 IF (info->>'roundsUsed')::BIGINT >= (info->>'roundsLimit')::BIGINT THEN RAISE EXCEPTION 'outcome KMS contact budget exhausted' USING ERRCODE='23514'; END IF;
 SELECT * INTO f FROM pipeline_admission.frozen_pod_outcome_payloads WHERE attempt_id=aid;
 actor:=pipeline_admission.pod_signing_actor();n:=(info->>'roundsUsed')::BIGINT+1;
 INSERT INTO pipeline_admission.pod_outcome_signing_rounds VALUES(cid,aid,n,f.payload_digest,f.signing_input_digest,f.authority_id,f.authority_revision,f.authority_epoch,2,'may_have_contacted_kms',clock_timestamp(),SESSION_USER,actor.role_oid);
 UPDATE pipeline_admission.pod_outcome_signing_budgets SET rounds_used=n WHERE attempt_id=aid;
 RETURN jsonb_build_object('New',TRUE,'CommandID',cid,'Envelope','');
END $$;

CREATE FUNCTION pipeline_api.load_pod_outcome_signature_completion(fid UUID,cid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; aid UUID;
BEGIN
 info:=pipeline_admission.pod_outcome_signing_context(fid,auth);aid:=(info#>>'{frozen,AttemptID}')::UUID;
 IF info->>'envelope'='' AND NOT EXISTS(SELECT 1 FROM pipeline_admission.pod_outcome_signing_rounds r
  WHERE r.command_id=cid AND r.attempt_id=aid AND r.payload_digest=info#>>'{frozen,PayloadDigest}' AND r.signing_input_digest=info#>>'{frozen,SigningInputDigest}'
  AND r.authority_id=auth AND r.authority_revision=(info#>>'{context,registry,Revision}')::BIGINT AND r.authority_epoch=(info#>>'{context,registry,Epoch}')::BIGINT
  AND r.marked_by=SESSION_USER AND r.marked_role_oid=SESSION_USER::regrole::OID) THEN
  RAISE EXCEPTION 'new committed outcome signing marker required' USING ERRCODE='23514'; END IF;
 RETURN info;
END $$;

CREATE FUNCTION pipeline_admission.pod_outcome_attestation_result(aid UUID,replay BOOLEAN) RETURNS JSONB
LANGUAGE sql SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('CommandID',command_id,'AttemptID',attempt_id,'PayloadDigest',payload_digest,'EnvelopeDigest',envelope_digest,
  'StoredAt',accepted_at,'Replayed',replay,'Envelope',encode(envelope,'base64')) FROM pipeline_admission.pod_outcome_attestations WHERE attempt_id=aid
$$;

CREATE FUNCTION pipeline_api.accept_pod_outcome_envelope(fid UUID,cid UUID,auth UUID,blob BYTEA,env_digest TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; aid UUID; frame JSONB; old pipeline_admission.pod_outcome_attestations; actor pipeline_admission.pod_principals; now_at TIMESTAMPTZ;
BEGIN
 info:=pipeline_api.load_pod_outcome_signature_completion(fid,cid,auth);aid:=(info#>>'{frozen,AttemptID}')::UUID;
 IF blob IS NULL OR octet_length(blob) NOT BETWEEN 1 AND 2097152 OR env_digest IS DISTINCT FROM 'sha256:'||encode(sha256(blob),'hex') THEN
  RAISE EXCEPTION 'bounded exact outcome envelope required' USING ERRCODE='23514'; END IF;
 frame:=convert_from(blob,'UTF8')::JSONB;
 IF frame->>'payloadType' IS DISTINCT FROM 'application/vnd.in-toto+json' OR decode(frame->>'payload','base64') IS DISTINCT FROM decode(info#>>'{frozen,Payload}','base64')
 OR jsonb_typeof(frame->'signatures') IS DISTINCT FROM 'array' OR jsonb_array_length(frame->'signatures') NOT BETWEEN 1 AND 64 THEN
  RAISE EXCEPTION 'outcome envelope does not bind frozen payload' USING ERRCODE='23514'; END IF;
 now_at:=clock_timestamp();
 IF now_at>=(info#>>'{context,proof,Completion,Binding,ValidUntil}')::TIMESTAMPTZ OR now_at>=(SELECT (e.definition->>'notAfter')::TIMESTAMPTZ FROM pipeline_admission.pod_outcome_authority_events e WHERE e.authority_id=auth AND e.revision=(info#>>'{context,registry,Revision}')::BIGINT) THEN
  RAISE EXCEPTION 'outcome evidence or authority expired during KMS call' USING ERRCODE='23514'; END IF;
 SELECT * INTO old FROM pipeline_admission.pod_outcome_attestations WHERE attempt_id=aid;
 IF FOUND THEN RETURN pipeline_admission.pod_outcome_attestation_result(aid,TRUE); END IF;
 actor:=pipeline_admission.pod_signing_actor();
 INSERT INTO pipeline_admission.pod_outcome_attestations VALUES(aid,cid,info#>>'{frozen,PayloadDigest}',blob,env_digest,now_at,SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_admission.pod_outcome_attestation_events VALUES(aid,cid,env_digest,now_at,SESSION_USER,actor.role_oid);
 RETURN pipeline_admission.pod_outcome_attestation_result(aid,FALSE);
END $$;

CREATE FUNCTION pipeline_api.read_pod_outcome_attestation(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.pod_principals; result JSONB;
BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_pod_outcome_signer','MEMBER') THEN RAISE EXCEPTION 'outcome signer capability denied' USING ERRCODE='42501'; END IF;
 actor:=pipeline_admission.pod_signing_actor();
 SELECT pipeline_admission.pod_outcome_attestation_result(aid,TRUE) INTO result FROM pipeline_admission.pod_outcome_attestations o
 JOIN pipeline_core.effect_attempts a USING(attempt_id) JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id)
 WHERE o.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'outcome attestation not found in scope' USING ERRCODE='23514'; END IF;RETURN result;
END $$;

ALTER TABLE pipeline_admission.pod_outcome_attestations ADD CONSTRAINT pod_attestation_requires_audit FOREIGN KEY(attempt_id) REFERENCES pipeline_admission.pod_outcome_attestation_events DEFERRABLE INITIALLY DEFERRED;

DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('pod_signing_actor','pod_signing_observation','pod_signing_proof','pod_signing_freeze_context','pod_signing_frozen','pod_outcome_signing_context','pod_outcome_attestation_result')) OR
 (n.nspname='pipeline_api' AND p.proname IN ('fund_pod_outcome_signing','load_pod_outcome_signing','begin_pod_outcome_signature','load_pod_outcome_signature_completion','accept_pod_outcome_envelope','read_pod_outcome_attestation')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass name FROM pg_class c WHERE c.oid IN ('pipeline_admission.pod_outcome_signing_budgets'::regclass,'pipeline_admission.pod_outcome_signing_rounds'::regclass,'pipeline_admission.pod_outcome_attestations'::regclass,'pipeline_admission.pod_outcome_attestation_events'::regclass) LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.fund_pod_outcome_signing(UUID,BIGINT) TO pipeline_outcome_security;
-- Enrollment needs024 Controller membership for actual LOGIN/OID validation,
-- but must use WITH INHERIT FALSE, SET FALSE. Grant only its clock explicitly;
-- no collection/issuance API follows from the signing capability itself.
GRANT EXECUTE ON FUNCTION pipeline_api.pod_clock() TO pipeline_pod_outcome_signer;
GRANT EXECUTE ON FUNCTION pipeline_api.load_pod_outcome_signing(UUID,UUID),pipeline_api.begin_pod_outcome_signature(UUID,UUID,UUID),pipeline_api.load_pod_outcome_signature_completion(UUID,UUID,UUID),pipeline_api.accept_pod_outcome_envelope(UUID,UUID,UUID,BYTEA,TEXT),pipeline_api.read_pod_outcome_attestation(UUID) TO pipeline_pod_outcome_signer;
COMMENT ON TABLE pipeline_admission.pod_outcome_signing_budgets IS 'Outcome SecurityOperator-funded immutable round limit, monotonic used count matched to immutable markers. Two possible KMS contacts charged up front per round; no refund/reset after uncertainty.';
COMMENT ON TABLE pipeline_admission.pod_outcome_signing_rounds IS 'Immutable write-ahead marker per explicit signing command, two conservatively possible metadata/sign contacts before network. Replaying a marker grants no new I/O; new explicit round signs the SAME frozen payload.';
COMMENT ON TABLE pipeline_admission.pod_outcome_attestations IS 'One immutable accepted exact DSSE envelope per frozen Attempt. Go verifies actual ECDSA/root/Witness/CI/currentness; SQL metadata alone is never external cryptographic authority.';
COMMENT ON TABLE pipeline_admission.pod_outcome_attestation_events IS 'One immutable event atomically with the first accepted envelope. Late failure rolls both back; KMS marker/contact charges remain conservative.';
COMMENT ON FUNCTION pipeline_api.fund_pod_outcome_signing(UUID,BIGINT) IS 'Scoped registered outcome SecurityOperator fixes a 1..16 signing-round budget once per frozen Attempt. No runtime self-funding, reset or refund.';
COMMENT ON FUNCTION pipeline_admission.pod_outcome_signing_context(UUID,UUID) IS 'Private signer-group plus Controller LOGIN/OID/scope RC context, frozen bytes/current proof/Witness/outcome locks then budget. Validates ledger count and refreshes DB time through existing context.';
COMMENT ON FUNCTION pipeline_api.load_pod_outcome_signing(UUID,UUID) IS 'Signer read only; supplies no KMS grant or signature assurance. Actual frozen/root/Witness/CI verification is mandatory at every use.';
COMMENT ON FUNCTION pipeline_api.begin_pod_outcome_signature(UUID,UUID,UUID) IS 'Signer marker and two-contact charge COMMIT before I/O. New confirmed marker only; duplicate/uncertain marker gives no grant. Existing envelope returns stored data for actual re-verification without new contact.';
COMMENT ON FUNCTION pipeline_api.load_pod_outcome_signature_completion(UUID,UUID,UUID) IS 'Locked RC context plus exact committed marker/actual LOGIN/OID, or saved accepted envelope. Holds proof/authority through acceptance; application verifies exact bytes and rechecks after TLS.';
COMMENT ON FUNCTION pipeline_admission.pod_outcome_attestation_result(UUID,BOOLEAN) IS 'Private canonical accepted-envelope metadata, not a future KMS or CI capability.';
COMMENT ON FUNCTION pipeline_api.accept_pod_outcome_envelope(UUID,UUID,UUID,BYTEA,TEXT) IS 'Signer metadata acceptance after actual Go ECDSA/DSSE verification. Exact frozen payload/currentness/marker gates and one canonical envelope+event atomically; ECDSA retries may differ but cannot replace the first envelope. Failed/lost COMMIT gives no output.';
COMMENT ON FUNCTION pipeline_api.read_pod_outcome_attestation(UUID) IS 'Scoped historical exact-envelope recovery after uncertain COMMIT. No current signature/trust/CI guarantee; caller must verify independently. Missing does not disprove an in-flight commit.';

-- Explicit private read bridge only;027 public freeze ACLs remain unchanged.
COMMENT ON FUNCTION pipeline_admission.pod_signing_actor() IS 'Distinct signer plus024 actual Controller LOGIN/OID/purpose/scope, primary RC. No freeze, finalizer, selector or funding grant follows.';
COMMENT ON FUNCTION pipeline_admission.pod_signing_observation(UUID) IS 'Private signer-only terminal reader preserving027 exact current Pod/trust/gate/round rules. No collection, mutation or cached approval.';
COMMENT ON FUNCTION pipeline_admission.pod_signing_proof(UUID) IS 'Private signer-only qualified terminal/journal/receipt/CI/body projection with literal027 rules; runtime must reverify raw signatures and current head.';
COMMENT ON FUNCTION pipeline_admission.pod_signing_freeze_context(UUID,UUID) IS 'Private signer-only coherent proof/current outcome-head locks, stable frozen issuedAt. No implicit v1 policy or payload interpretation.';
COMMENT ON FUNCTION pipeline_admission.pod_signing_frozen(UUID) IS 'Private scoped exact unsigned frozen bytes for current signing context; hashes/rows grant no crypto trust.';
COMMIT;
