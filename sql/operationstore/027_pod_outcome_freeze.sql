-- Separate present-Pod v2 preparation/freeze after026. Install on an owned,
-- quiescent store; no existing policy/frame/verdict API is reinterpreted.
BEGIN;
DO $$ BEGIN
 IF to_regclass('pipeline_admission.pod_finalizations') IS NULL THEN
  RAISE EXCEPTION 'Pod outcome requires026' USING ERRCODE='23514'; END IF;
END $$;
CREATE ROLE pipeline_pod_outcome NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pod_outcome;
SET LOCAL ROLE pipeline_owner;
CREATE TABLE pipeline_admission.pod_outcome_authority_events(
 authority_id UUID NOT NULL,revision BIGINT NOT NULL CHECK(revision>0),scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
 epoch BIGINT NOT NULL CHECK(epoch>0),status TEXT NOT NULL CHECK(status IN ('active','revoked')),
 definition JSONB NOT NULL,envelope BYTEA NOT NULL CHECK(octet_length(envelope) BETWEEN 1 AND 16384),
 bundle_digest TEXT NOT NULL CHECK(bundle_digest='sha256:'||encode(sha256(envelope),'hex')),
 root_key_digest TEXT NOT NULL CHECK(root_key_digest ~ '^sha256:[0-9a-f]{64}$'),
 recorded_at TIMESTAMPTZ NOT NULL,recorded_by NAME NOT NULL,recorded_role_oid OID NOT NULL,
 PRIMARY KEY(authority_id,revision)
);
CREATE TABLE pipeline_admission.pod_outcome_authority_heads(
 authority_id UUID PRIMARY KEY,scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,revision BIGINT NOT NULL,
 FOREIGN KEY(authority_id,revision) REFERENCES pipeline_admission.pod_outcome_authority_events
);
CREATE TABLE pipeline_admission.frozen_pod_outcome_payloads(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_core.effect_attempts,command_id UUID NOT NULL UNIQUE,
 finalization_id UUID NOT NULL UNIQUE REFERENCES pipeline_admission.pod_finalizations,
 authority_id UUID NOT NULL,authority_revision BIGINT NOT NULL,authority_epoch BIGINT NOT NULL,
 payload_type TEXT NOT NULL CHECK(payload_type='application/vnd.in-toto+json'),
 payload BYTEA NOT NULL CHECK(octet_length(payload) BETWEEN 1 AND 1048576),
 payload_digest TEXT NOT NULL CHECK(payload_digest='sha256:'||encode(sha256(payload),'hex')),
 signing_input_digest TEXT NOT NULL CHECK(signing_input_digest='sha256:'||encode(sha256(
  convert_to('DSSEv1 '||octet_length(convert_to(payload_type,'UTF8'))::TEXT||' '||payload_type||' '||octet_length(payload)::TEXT||' ','UTF8')||payload),'hex')),
 stored_at TIMESTAMPTZ NOT NULL,stored_by NAME NOT NULL,stored_role_oid OID NOT NULL,
 FOREIGN KEY(authority_id,authority_revision) REFERENCES pipeline_admission.pod_outcome_authority_events
);
CREATE TABLE pipeline_admission.pod_outcome_freeze_events(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.frozen_pod_outcome_payloads,command_id UUID NOT NULL,
 payload_digest TEXT NOT NULL,recorded_at TIMESTAMPTZ NOT NULL,recorded_by NAME NOT NULL,recorded_role_oid OID NOT NULL
);
DO $$ DECLARE tab TEXT; BEGIN
 FOREACH tab IN ARRAY ARRAY['pod_outcome_authority_events','frozen_pod_outcome_payloads','pod_outcome_freeze_events'] LOOP
  EXECUTE format('CREATE TRIGGER immutable_outcome BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.%I FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row()',tab);
 END LOOP;
END $$;

CREATE FUNCTION pipeline_api.set_pod_outcome_authority(expected_revision BIGINT,doc JSONB,envelope BYTEA,root_digest TEXT) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.outcome_security_principals; old pipeline_admission.pod_outcome_authority_events;
 aid UUID; sid UUID; revision BIGINT; epoch BIGINT; actual BIGINT; material JSONB; scope pipeline_admission.scopes;
BEGIN
 SELECT p.* INTO actor FROM pipeline_admission.outcome_security_principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
 WHERE p.login=SESSION_USER AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls) AND pg_has_role(SESSION_USER,'pipeline_outcome_security','MEMBER') FOR SHARE OF p;
 IF NOT FOUND THEN RAISE EXCEPTION 'outcome SecurityOperator principal denied' USING ERRCODE='42501'; END IF;
 IF expected_revision IS NULL OR expected_revision<0 OR expected_revision>=9223372036854775807 OR doc IS NULL OR jsonb_typeof(doc)<>'object' OR octet_length(doc::TEXT)>16384
 OR doc-ARRAY['version','authorityID','controlDomainID','scopeID','scope','purpose','status','epoch','revision','keyID','keyRef','algorithm','publicKeySPKI','publicKeyDigest','predicateType','issuedAt','notBefore','notAfter']<>'{}'::JSONB
 OR NOT doc ?& ARRAY['version','authorityID','controlDomainID','scopeID','scope','purpose','status','epoch','revision','keyID','keyRef','algorithm','publicKeySPKI','publicKeyDigest','predicateType','issuedAt','notBefore','notAfter']
 OR EXISTS(SELECT 1 FROM jsonb_each(doc) WHERE value='null'::JSONB) OR envelope IS NULL OR octet_length(envelope) NOT BETWEEN 1 AND 16384
 OR root_digest IS NULL OR root_digest !~ '^sha256:[0-9a-f]{64}$' THEN
  RAISE EXCEPTION 'bounded closed outcome policy required' USING ERRCODE='22023'; END IF;
 aid:=(doc->>'authorityID')::UUID;sid:=(doc->>'scopeID')::UUID;revision:=(doc->>'revision')::BIGINT;epoch:=(doc->>'epoch')::BIGINT;
 SELECT * INTO scope FROM pipeline_admission.scopes WHERE scope_id=actor.scope_id AND scope_id=sid FOR UPDATE;
 IF NOT FOUND OR doc->>'purpose' IS DISTINCT FROM 'outcome_attestation' OR doc->>'version' IS DISTINCT FROM 'aprime-outcome-authority/v2'
 OR doc->>'algorithm' IS DISTINCT FROM 'ecdsa-p256-sha256-asn1-der' OR doc->>'predicateType' IS DISTINCT FROM 'https://example.invalid/aprime/verified-outcome/present-pod/v2'
 OR doc->>'status' NOT IN ('active','revoked') OR epoch IS NULL OR epoch<1 OR revision IS DISTINCT FROM expected_revision+1
 OR doc#>>'{scope,StoreID}' IS DISTINCT FROM (SELECT store_uuid::TEXT FROM pipeline_core.store_metadata WHERE singleton_id)
 OR doc#>>'{scope,ClusterID}' IS DISTINCT FROM scope.cluster_id::TEXT OR doc#>>'{scope,Namespace}' IS DISTINCT FROM scope.namespace
 OR doc->>'controlDomainID' IS DISTINCT FROM (SELECT control_domain_id FROM pipeline_admission.release_domains WHERE scope_id=sid)
 OR (doc->>'notBefore')::TIMESTAMPTZ>clock_timestamp() OR (doc->>'notAfter')::TIMESTAMPTZ<=clock_timestamp()
 OR (doc->>'notAfter')::TIMESTAMPTZ<=(doc->>'notBefore')::TIMESTAMPTZ OR (doc->>'issuedAt')::TIMESTAMPTZ>clock_timestamp()
 OR doc->>'publicKeyDigest' IS DISTINCT FROM 'sha256:'||encode(sha256(decode(doc->>'publicKeySPKI','base64')),'hex')
 OR octet_length(decode(doc->>'publicKeySPKI','base64')) NOT BETWEEN 1 AND 1024 OR length(coalesce(doc->>'keyRef','')) NOT BETWEEN 1 AND 4096 THEN
  RAISE EXCEPTION 'outcome policy scope, purpose, time or version denied' USING ERRCODE='23514'; END IF;
 material:=convert_from(envelope,'UTF8')::JSONB;
 IF material->>'payloadType' IS DISTINCT FROM 'application/vnd.aprime.outcome-authority.v2+json'
 OR convert_from(decode(material->>'payload','base64'),'UTF8')::JSONB IS DISTINCT FROM doc THEN
  RAISE EXCEPTION 'outcome policy envelope binding mismatch' USING ERRCODE='23514'; END IF;
 SELECT h.revision INTO actual FROM pipeline_admission.pod_outcome_authority_heads h WHERE h.authority_id=aid FOR UPDATE;
 IF coalesce(actual,0)<>expected_revision THEN RAISE EXCEPTION 'outcome authority CAS conflict' USING ERRCODE='40001'; END IF;
 IF actual IS NOT NULL THEN
  SELECT * INTO old FROM pipeline_admission.pod_outcome_authority_events WHERE authority_id=aid AND pod_outcome_authority_events.revision=actual;
  IF old.scope_id<>sid OR epoch<old.epoch OR (old.status='revoked' AND doc->>'status'='active' AND epoch<=old.epoch)
  OR ((doc->>'status'='revoked' OR ROW(doc->>'keyID',doc->>'keyRef',doc->>'publicKeyDigest',root_digest,doc->'scope') IS DISTINCT FROM ROW(old.definition->>'keyID',old.definition->>'keyRef',old.definition->>'publicKeyDigest',old.root_key_digest,old.definition->'scope')) AND epoch<=old.epoch) THEN
   RAISE EXCEPTION 'outcome epoch must advance for rotation or revocation' USING ERRCODE='23514'; END IF;
 END IF;
 IF doc->>'status'='active' AND EXISTS(SELECT 1 FROM pipeline_admission.pod_outcome_authority_events e WHERE e.status='revoked'
  AND (e.definition->>'keyID'=doc->>'keyID' OR e.definition->>'publicKeyDigest'=doc->>'publicKeyDigest')) THEN
  RAISE EXCEPTION 'revoked outcome key cannot be restored' USING ERRCODE='23514'; END IF;
 INSERT INTO pipeline_admission.pod_outcome_authority_events VALUES(aid,revision,sid,epoch,doc->>'status',doc,envelope,'sha256:'||encode(sha256(envelope),'hex'),root_digest,clock_timestamp(),SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_admission.pod_outcome_authority_heads VALUES(aid,sid,revision) ON CONFLICT(authority_id) DO UPDATE SET revision=EXCLUDED.revision;
 RETURN revision;
END $$;


CREATE FUNCTION pipeline_admission.pod_outcome_actor() RETURNS pipeline_admission.pod_principals
LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_pod_outcome','MEMBER') THEN
  RAISE EXCEPTION 'Pod outcome capability denied' USING ERRCODE='42501'; END IF;
 RETURN pipeline_admission.pod_actor('controller');
END $$;
CREATE FUNCTION pipeline_admission.pod_outcome_observation(rid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE wanted TEXT:='controller'; actor pipeline_admission.pod_principals; plan pipeline_admission.plans;
 req pipeline_admission.pod_requests;a pipeline_core.effect_attempts; result JSONB; latest UUID;
BEGIN
 actor:=pipeline_admission.pod_outcome_actor();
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


-- This private terminal reader preserves024 raw bytes/current trust/gate rules
-- while requiring026 qualified completion. It does not reopen collection.
CREATE FUNCTION pipeline_admission.pod_outcome_proof(fid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals; f pipeline_admission.pod_finalizations;
 p pipeline_admission.plans;a pipeline_core.effect_attempts;op pipeline_core.operations;
 selected pipeline_admission.pod_selections;head pipeline_admission.pod_selection_heads;
 saved JSONB;ctx JSONB;completion JSONB;frozen JSONB;template BYTEA;pd TEXT;
BEGIN
 actor:=pipeline_admission.pod_outcome_actor();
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
 ctx:=pipeline_admission.pod_outcome_observation(selected.request_id);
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
CREATE FUNCTION pipeline_admission.pod_outcome_freeze_context(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE proof JSONB; actor pipeline_admission.pod_principals; a pipeline_admission.pod_outcome_authority_events; p JSONB;
BEGIN
 proof:=pipeline_admission.pod_outcome_proof(fid); -- RC + parent/Attempt/evidence/Witness locks
 actor:=pipeline_admission.pod_outcome_actor();
 SELECT e.* INTO a FROM pipeline_admission.pod_outcome_authority_heads h JOIN pipeline_admission.pod_outcome_authority_events e USING(authority_id,revision)
 WHERE h.authority_id=auth AND h.scope_id=actor.scope_id AND e.scope_id=actor.scope_id FOR SHARE OF h;
 p:=a.definition;
 IF a.authority_id IS NULL OR a.status<>'active' OR p->>'purpose'<>'outcome_attestation' OR clock_timestamp()<(p->>'notBefore')::TIMESTAMPTZ OR clock_timestamp()>=(p->>'notAfter')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'current outcome authority unavailable' USING ERRCODE='23514'; END IF;
 -- Refresh proof DB time after any wait on the authority head.
 proof:=pipeline_admission.pod_outcome_proof(fid);
 RETURN jsonb_build_object('proof',proof,'issuedAt',coalesce((SELECT convert_from(f.payload,'UTF8')::JSONB#>>'{predicate,issuedAt}' FROM pipeline_admission.frozen_pod_outcome_payloads f WHERE f.finalization_id=fid),proof#>>'{Current,Context,DatabaseNow}'),
 'registry',jsonb_build_object('AuthorityID',auth,'ScopeID',a.scope_id,'ControlDomainID',p->>'controlDomainID',
  'BundleDigest',a.bundle_digest,'RootKeyDigest',a.root_key_digest,'Purpose',p->>'purpose','Status',a.status,'KeyID',p->>'keyID','KeyRef',p->>'keyRef',
  'Algorithm',p->>'algorithm','PublicKeyDigest',p->>'publicKeyDigest','Epoch',a.epoch,'Revision',a.revision));
END $$;
CREATE FUNCTION pipeline_api.load_pod_outcome_freeze(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN RETURN pipeline_admission.pod_outcome_freeze_context(fid,auth); END $$;

CREATE FUNCTION pipeline_admission.frozen_pod_outcome_receipt(aid UUID,replay BOOLEAN) RETURNS JSONB
LANGUAGE sql SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('CommandID',command_id,'AttemptID',attempt_id,'PayloadDigest',payload_digest,'SigningInputDigest',signing_input_digest,
 'AuthorityID',authority_id,'AuthorityEpoch',authority_epoch,'AuthorityRevision',authority_revision,'StoredAt',stored_at,'Replayed',replay)
 FROM pipeline_admission.frozen_pod_outcome_payloads WHERE attempt_id=aid
$$;


CREATE FUNCTION pipeline_api.freeze_pod_outcome(fid UUID,cid UUID,auth UUID,bytes BYTEA,payload_digest TEXT,signing_digest TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB;proof JSONB;doc JSONB;p JSONB;authority pipeline_admission.pod_outcome_authority_events;
 old pipeline_admission.frozen_pod_outcome_payloads;actor pipeline_admission.pod_principals;aid UUID;now_at TIMESTAMPTZ;qe JSONB;
BEGIN
 info:=pipeline_admission.pod_outcome_freeze_context(fid,auth);proof:=info->'proof';aid:=(proof#>>'{Completion,Binding,AttemptID}')::UUID;
 actor:=pipeline_admission.pod_outcome_actor();
 SELECT e.* INTO authority FROM pipeline_admission.pod_outcome_authority_events e WHERE e.authority_id=auth AND e.revision=(info#>>'{registry,Revision}')::BIGINT;
 IF cid IS NULL OR bytes IS NULL OR octet_length(bytes) NOT BETWEEN 1 AND 1048576
 OR payload_digest IS DISTINCT FROM 'sha256:'||encode(sha256(bytes),'hex')
 OR signing_digest IS DISTINCT FROM 'sha256:'||encode(sha256(convert_to('DSSEv1 28 application/vnd.in-toto+json '||octet_length(bytes)::TEXT||' ','UTF8')||bytes),'hex') THEN
  RAISE EXCEPTION 'exact Pod outcome payload and PAE hashes required' USING ERRCODE='23514'; END IF;
 doc:=convert_from(bytes,'UTF8')::JSONB;p:=doc->'predicate';
 IF jsonb_typeof(doc) IS DISTINCT FROM 'object' OR jsonb_typeof(p) IS DISTINCT FROM 'object'
 OR doc->>'_type' IS DISTINCT FROM 'https://in-toto.io/Statement/v1'
 OR doc->>'predicateType' IS DISTINCT FROM 'https://example.invalid/aprime/verified-outcome/present-pod/v2'
 OR doc-ARRAY['_type','subject','predicateType','predicate']<>'{}'::JSONB
 OR p-ARRAY['verdict','observedState','effectHistory','ownership','request','identity','target','desired','terminal','operationVersion','witness','qualificationEnvelope','outcomeAuthority','authorityEnvelope','issuedAt']<>'{}'::JSONB
 OR NOT p ?& ARRAY['verdict','observedState','effectHistory','ownership','request','identity','target','desired','terminal','operationVersion','witness','qualificationEnvelope','outcomeAuthority','authorityEnvelope','issuedAt']
 OR EXISTS(SELECT 1 FROM jsonb_each(p) WHERE value='null'::JSONB)
 OR doc->'subject' IS DISTINCT FROM jsonb_build_array(jsonb_build_object('name','oci-artifact','digest',jsonb_build_object('sha256',substr(proof#>>'{Context,Expected,artifactDigest}',8))))
 OR p->>'verdict' IS DISTINCT FROM 'succeeded' OR p->>'observedState' IS DISTINCT FROM 'fields_match'
 OR p->>'effectHistory' IS DISTINCT FROM 'unknown' OR p->>'ownership' IS DISTINCT FROM 'unbound'
 OR p->'request' IS DISTINCT FROM proof->'Context'
 OR p->'identity' IS DISTINCT FROM jsonb_build_object('storeID',proof#>>'{Completion,Binding,StoreID}','operationID',proof#>>'{Completion,Binding,OperationID}',
 'effectID',proof#>>'{Completion,Binding,EffectID}','attemptID',aid,'planID',proof->>'PlanID','planDigest',proof->>'PlanDigest')
 OR (p->'terminal')-'FinalizedAt' IS DISTINCT FROM (proof->'Completion')-'FinalizedAt'
 OR (p#>>'{terminal,FinalizedAt}')::TIMESTAMPTZ IS DISTINCT FROM (proof#>>'{Completion,FinalizedAt}')::TIMESTAMPTZ
 OR p->>'operationVersion' IS DISTINCT FROM proof->>'OperationVersion'
 OR (p->>'issuedAt')::TIMESTAMPTZ<(proof#>>'{Completion,FinalizedAt}')::TIMESTAMPTZ OR (p->>'issuedAt')::TIMESTAMPTZ>clock_timestamp()
 OR (p->>'issuedAt')::TIMESTAMPTZ<(authority.definition->>'notBefore')::TIMESTAMPTZ
 OR (p->>'issuedAt')::TIMESTAMPTZ<(authority.definition->>'issuedAt')::TIMESTAMPTZ
 OR p#>'{outcomeAuthority,Policy}' IS DISTINCT FROM authority.definition
 OR p->'outcomeAuthority' IS DISTINCT FROM jsonb_build_object('Policy',authority.definition,'BundleDigest',authority.bundle_digest,'RootKeyDigest',authority.root_key_digest)
 OR decode(p->>'authorityEnvelope','base64') IS DISTINCT FROM authority.envelope
 OR p->'target' IS DISTINCT FROM jsonb_build_object('clusterID',proof#>>'{Current,Context,Challenge,identity,clusterId}','clusterIdentity',proof#>>'{Context,Expected,clusterIdentity}',
 'resourceID',proof#>>'{Completion,Binding,ResourceID}','namespace',proof#>>'{Current,Context,Challenge,identity,namespace}',
 'deployment',proof#>>'{Current,Context,Challenge,identity,name}','container',proof#>>'{Current,Context,Challenge,identity,container}',
 'endpointDigest',proof#>>'{Current,Context,Challenge,identity,endpointDigest}','leafSPKIDigest',proof#>>'{Current,Context,Challenge,identity,leafSPKIDigest}','presence','present')
 OR p->'desired' IS DISTINCT FROM jsonb_build_object('profile','aprime/deployment-template-bytes/v2','templateDigest',proof->>'TemplateDigest',
 'template',replace(proof->>'Template',E'\n',''),'ownerAnnotation',p#>>'{desired,ownerAnnotation}','ownerRef',p#>>'{desired,ownerRef}')
 OR p#>>'{desired,ownerRef}' IS DISTINCT FROM convert_from(decode(proof->>'Template','base64'),'UTF8')::JSONB#>>ARRAY['metadata','annotations',p#>>'{desired,ownerAnnotation}']
 OR p#>>'{witness,payloadType}' IS DISTINCT FROM 'application/vnd.aprime.pod-observation.v1+json'
 OR (p->'witness')-ARRAY['payloadType','payload','envelope','receivedAt','challengeExpiresAt','maxAgeMilliseconds']<>'{}'::JSONB
 OR decode(p#>>'{witness,payload}','base64') IS DISTINCT FROM decode(proof#>>'{Current,Signed,Payload}','base64')
 OR decode(p#>>'{witness,envelope}','base64') IS DISTINCT FROM decode(proof#>>'{Current,Signed,Envelope}','base64')
 OR (p#>>'{witness,receivedAt}')::TIMESTAMPTZ IS DISTINCT FROM (proof#>>'{Current,Receipt,ReceivedAt}')::TIMESTAMPTZ
 OR (p#>>'{witness,challengeExpiresAt}')::TIMESTAMPTZ IS DISTINCT FROM (proof#>>'{Current,Context,Challenge,identity,expiresAt}')::TIMESTAMPTZ
 OR p#>>'{witness,maxAgeMilliseconds}' IS DISTINCT FROM proof#>>'{Current,Context,MaxAgeMilliseconds}' THEN
  RAISE EXCEPTION 'Pod outcome payload context, proof or authority mismatch' USING ERRCODE='23514'; END IF;
 qe:=convert_from(decode(p->>'qualificationEnvelope','base64'),'UTF8')::JSONB;
 IF qe->>'payloadType' IS DISTINCT FROM 'application/vnd.aprime.platform-qualification.v1+json'
 OR 'sha256:'||encode(sha256(decode(qe->>'payload','base64')),'hex') IS DISTINCT FROM proof#>>'{Completion,Binding,Qualification,payloadDigest}' THEN
  RAISE EXCEPTION 'Pod outcome qualification byte binding mismatch' USING ERRCODE='23514'; END IF;
 now_at:=clock_timestamp();
 IF now_at>=(proof#>>'{Completion,Binding,ValidUntil}')::TIMESTAMPTZ OR now_at>=(authority.definition->>'notAfter')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'Pod outcome proof or authority expired before freeze' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM pipeline_admission.frozen_pod_outcome_payloads f WHERE f.command_id=cid AND f.attempt_id<>aid) THEN
  RAISE EXCEPTION 'Pod outcome command already bound to another Attempt' USING ERRCODE='23505'; END IF;
 SELECT * INTO old FROM pipeline_admission.frozen_pod_outcome_payloads f WHERE f.attempt_id=aid;
 IF FOUND THEN
  IF old.payload IS DISTINCT FROM bytes OR old.payload_digest IS DISTINCT FROM payload_digest OR old.signing_input_digest IS DISTINCT FROM signing_digest THEN
   RAISE EXCEPTION 'one immutable Pod outcome payload per Attempt' USING ERRCODE='23514'; END IF;
  RETURN pipeline_admission.frozen_pod_outcome_receipt(aid,TRUE);
 END IF;
 INSERT INTO pipeline_admission.frozen_pod_outcome_payloads VALUES(aid,cid,fid,auth,authority.revision,authority.epoch,'application/vnd.in-toto+json',bytes,payload_digest,signing_digest,now_at,SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_admission.pod_outcome_freeze_events VALUES(aid,cid,payload_digest,now_at,SESSION_USER,actor.role_oid);
 RETURN pipeline_admission.frozen_pod_outcome_receipt(aid,FALSE);
END $$;

CREATE FUNCTION pipeline_api.read_frozen_pod_outcome(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.pod_principals; result JSONB;
BEGIN
 actor:=pipeline_admission.pod_outcome_actor();
 SELECT pipeline_admission.frozen_pod_outcome_receipt(aid,TRUE)||jsonb_build_object('PayloadType',f.payload_type,'Payload',encode(f.payload,'base64')) INTO result
 FROM pipeline_admission.frozen_pod_outcome_payloads f JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id) WHERE f.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'frozen outcome not found in scope' USING ERRCODE='23514'; END IF;
 RETURN result;
END $$;


ALTER TABLE pipeline_admission.frozen_pod_outcome_payloads ADD CONSTRAINT pod_payload_requires_audit
 FOREIGN KEY(attempt_id) REFERENCES pipeline_admission.pod_outcome_freeze_events DEFERRABLE INITIALLY DEFERRED;
DO $$ DECLARE obj RECORD;acl RECORD;BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('pod_outcome_actor','pod_outcome_observation','pod_outcome_proof','pod_outcome_freeze_context','frozen_pod_outcome_receipt'))
 OR (n.nspname='pipeline_api' AND p.proname IN ('set_pod_outcome_authority','load_pod_outcome_freeze','freeze_pod_outcome','read_frozen_pod_outcome')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass name FROM pg_class c WHERE c.oid IN ('pipeline_admission.pod_outcome_authority_events'::regclass,'pipeline_admission.pod_outcome_authority_heads'::regclass,'pipeline_admission.frozen_pod_outcome_payloads'::regclass,'pipeline_admission.pod_outcome_freeze_events'::regclass) LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.set_pod_outcome_authority(BIGINT,JSONB,BYTEA,TEXT) TO pipeline_outcome_security;
GRANT EXECUTE ON FUNCTION pipeline_api.load_pod_outcome_freeze(UUID,UUID),pipeline_api.freeze_pod_outcome(UUID,UUID,UUID,BYTEA,TEXT,TEXT),pipeline_api.read_frozen_pod_outcome(UUID) TO pipeline_pod_outcome;
COMMENT ON TABLE pipeline_admission.pod_outcome_authority_events IS 'Separate immutable v2 outcome-policy mirror. Actual scoped SecurityOperator LOGIN/OID, monotonic revision/epoch, envelope metadata binding only; runtime must verify external root and exact profile.';
COMMENT ON TABLE pipeline_admission.pod_outcome_authority_heads IS 'SecurityOperator CAS head, SHARE locked through freeze COMMIT; no distribution, restore floor or root-custody guarantee.';
COMMENT ON TABLE pipeline_admission.frozen_pod_outcome_payloads IS 'One exact unsigned v2 Statement per Attempt, payload and DSSE PAE hashes, immutable authority/finalization references. A DB row grants no KMS or external trust.';
COMMENT ON TABLE pipeline_admission.pod_outcome_freeze_events IS 'One immutable audit event atomic with first payload; deferred reverse FK prevents orphan payload; exact replay adds nothing.';
COMMENT ON FUNCTION pipeline_admission.pod_outcome_actor() IS 'Explicit outcome capability plus024 primary RC LOGIN/OID/controller/scope enrollment. No automatic finalizer, selector or signer membership.';
COMMENT ON FUNCTION pipeline_admission.pod_outcome_observation(UUID) IS 'Separate terminal-only counterpart to024 current reader; preserves exact current signed bytes/profile/gate/trust/round rules without reopening verifying or collection. Private use only after026 qualified terminal lookup.';
COMMENT ON FUNCTION pipeline_admission.pod_outcome_proof(UUID) IS 'Scoped qualified terminal/journal/original receipt, latest selected Pod bytes, immutable admitted Create-only CI/plan/body under parent/Attempt/request/trust locks. SQL is metadata; actual proof re-verification is mandatory.';
COMMENT ON FUNCTION pipeline_admission.pod_outcome_freeze_context(UUID,UUID) IS 'Current primary proof plus locked active v2 outcome head; refresh time after authority waits and reuse stored informational issuedAt. No future Sign lease.';
COMMENT ON FUNCTION pipeline_admission.frozen_pod_outcome_receipt(UUID,BOOLEAN) IS 'Private historical storage receipt, never proof of signature or current authority.';
COMMENT ON FUNCTION pipeline_api.set_pod_outcome_authority(BIGINT,JSONB,BYTEA,TEXT) IS 'Outcome SecurityOperator v2-only CAS; advance epoch for rotation/revocation, never restore revoked key. No other policy profile or Witness epoch changes; application authenticates exact root signature.';
COMMENT ON FUNCTION pipeline_api.load_pod_outcome_freeze(UUID,UUID) IS 'Outcome-only current preflight read. Locked freeze must independently repeat actual Witness/platform/outcome crypto and retained CI matching.';
COMMENT ON FUNCTION pipeline_api.freeze_pod_outcome(UUID,UUID,UUID,BYTEA,TEXT,TEXT) IS 'Metadata-only v2 exact payload/PAE/CI/proof/authority checks, immutable once per Attempt with atomic audit. Actual crypto lives in application; poisoned DB metadata cannot authorize future KMS. Failed or uncertain COMMIT yields no confirmed receipt.';
COMMENT ON FUNCTION pipeline_api.read_frozen_pod_outcome(UUID) IS 'Scoped stable-Attempt historical recovery of exact unsigned bytes after uncertain COMMIT, including revocation. It deliberately grants no freshness/crypto/Sign permission; missing lookup does not prove rollback.';
COMMIT;
