-- Enroll a separate Observe grant for each Tor Pod request. The signed
-- challenge retains one qualified endpoint digest for both Create and Observe.
BEGIN;
SET LOCAL ROLE pipeline_owner;

CREATE TABLE pipeline_admission.tor_pod_observation_pins(
 request_id UUID PRIMARY KEY REFERENCES pipeline_admission.pod_requests,
 session_id UUID NOT NULL UNIQUE REFERENCES pipeline_admission.session_grants,
 credential_digest TEXT NOT NULL CHECK(credential_digest ~ '^sha256:[0-9a-f]{64}$')
);
CREATE TRIGGER immutable_tor_pod_observation_pin BEFORE UPDATE OR DELETE OR TRUNCATE
 ON pipeline_admission.tor_pod_observation_pins FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

-- Called after the admitted parent/Attempt and request locks. Before answer,
-- renew scoped session and LOGIN/OID authority before taking Witness trust locks.
-- A terminal reader reconstructs the same route from historical enrollment.
CREATE FUNCTION pipeline_admission.pod_observation_route(req pipeline_admission.pod_requests, aid UUID,
 admitted pipeline_admission.plans, wanted TEXT) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE profile TEXT; dispatch JSONB; endpoint TEXT;
 pin pipeline_admission.tor_pod_observation_pins; grant_row pipeline_admission.session_grants;
 observed pipeline_core.kube_sessions; expires TIMESTAMPTZ;
BEGIN
 SELECT i.transport INTO profile FROM pipeline_admission.intents i
 WHERE i.intent_id=admitted.intent_id AND i.revision=admitted.revision AND i.scope_id=admitted.scope_id;
 SELECT * INTO pin FROM pipeline_admission.tor_pod_observation_pins WHERE request_id=req.request_id;
 IF profile='direct_mtls' AND NOT FOUND THEN RETURN NULL; END IF;
 IF profile IS DISTINCT FROM 'tor_exit_tls' OR NOT FOUND THEN
  RAISE EXCEPTION 'Pod Observe profile or session pin denied' USING ERRCODE='23514'; END IF;

 SELECT p.binding#>'{command,Session}' INTO dispatch FROM pipeline_admission.dispatch_preparations p
 JOIN pipeline_admission.dispatch_markers m USING(attempt_id) WHERE p.attempt_id=aid;
 endpoint:=dispatch->>'EndpointDigest';
 IF dispatch->>'Profile' IS DISTINCT FROM 'tor_exit_tls' OR endpoint IS NULL OR endpoint !~ '^sha256:[0-9a-f]{64}$' OR
  dispatch->>'ID' IS NULL OR dispatch->>'ID'=pin.session_id::TEXT OR
  dispatch->>'CredentialDigest' IS NULL OR dispatch->>'CredentialDigest'=pin.credential_digest THEN
  RAISE EXCEPTION 'Pod Observe must use the dispatched Tor route and a separate credential' USING ERRCODE='23514'; END IF;

 SELECT * INTO grant_row FROM pipeline_admission.session_grants WHERE session_id=pin.session_id;
 IF NOT FOUND OR grant_row.purpose<>'observer' OR
  ROW(grant_row.intent_id,grant_row.revision,grant_row.scope_id) IS DISTINCT FROM ROW(admitted.intent_id,admitted.revision,admitted.scope_id) THEN
  RAISE EXCEPTION 'Pod Observe grant scope or purpose denied' USING ERRCODE='42501'; END IF;
 IF req.state<>'answered' THEN
  observed:=pipeline_admission.check_session(pin.session_id,admitted.intent_id,admitted.revision,'observe');
  PERFORM 1 FROM pipeline_admission.pod_principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
  WHERE p.login=grant_row.beneficiary AND p.role_oid=grant_row.beneficiary_oid AND p.scope_id=admitted.scope_id
   AND p.purpose='witness' AND p.witness_key_id=req.witness_key_id AND r.rolcanlogin
   AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
   AND pg_has_role(r.oid,'pipeline_pod_witness','MEMBER')
   AND (wanted IS DISTINCT FROM 'witness' OR p.login=SESSION_USER)
  FOR SHARE OF p;
  IF NOT FOUND THEN RAISE EXCEPTION 'Pod Observe beneficiary LOGIN/OID/key denied' USING ERRCODE='42501'; END IF;
  SELECT expires_at INTO expires FROM pipeline_audit.observation_requests WHERE observation_request_id=req.request_id;
  IF observed.valid_until IS NULL OR expires IS NULL OR observed.valid_until<expires THEN
   RAISE EXCEPTION 'Pod Observe grant must cover the challenge' USING ERRCODE='23514'; END IF;
 ELSE
  SELECT * INTO observed FROM pipeline_core.kube_sessions WHERE kube_session_id=pin.session_id;
 END IF;
 IF observed.capability IS DISTINCT FROM 'observe' OR observed.kubeconfig_digest IS DISTINCT FROM
  'sha256:'||encode(sha256(convert_to('aprime/tor-observe-session/v1'||chr(10)||endpoint||chr(10)||pin.credential_digest,'UTF8')),'hex') THEN
  RAISE EXCEPTION 'Pod Observe route or credential differs from issued grant' USING ERRCODE='23514'; END IF;
 RETURN jsonb_build_object('EndpointDigest',endpoint,'ObserveSession',jsonb_build_object(
  'ID',pin.session_id,'Digest',observed.session_digest,'CredentialDigest',pin.credential_digest));
END $$;

CREATE OR REPLACE FUNCTION pipeline_admission.pod_context(rid UUID,wanted TEXT) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals; plan pipeline_admission.plans;
 req pipeline_admission.pod_requests;a pipeline_core.effect_attempts; result JSONB; latest UUID; route JSONB;
BEGIN
 actor:=pipeline_admission.pod_actor(wanted);
 SELECT p.* INTO plan FROM pipeline_audit.observation_requests r JOIN pipeline_core.effect_attempts ea ON ea.attempt_id=r.attempt_id
 JOIN pipeline_admission.effects ae USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id)
 WHERE r.observation_request_id=rid AND p.scope_id=actor.scope_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod observation scope denied' USING ERRCODE='42501'; END IF;
 PERFORM pipeline_admission.lock_operation_context(plan.plan_id);
 SELECT ea.* INTO a FROM pipeline_core.effect_attempts ea JOIN pipeline_audit.observation_requests r ON r.attempt_id=ea.attempt_id
 WHERE r.observation_request_id=rid FOR NO KEY UPDATE OF ea;
 IF a.state<>'verifying' THEN RAISE EXCEPTION 'Pod observation requires verifying Attempt' USING ERRCODE='23514'; END IF;
 SELECT request_id INTO latest FROM pipeline_admission.observation_rounds WHERE attempt_id=a.attempt_id ORDER BY ordinal DESC LIMIT 1;
 IF latest IS DISTINCT FROM rid THEN RAISE EXCEPTION 'newer issued observation blocks Pod proof' USING ERRCODE='23514'; END IF;
 SELECT * INTO req FROM pipeline_admission.pod_requests WHERE request_id=rid FOR UPDATE;
 IF NOT FOUND OR (wanted='witness' AND req.witness_key_id IS DISTINCT FROM actor.witness_key_id) THEN
  RAISE EXCEPTION 'Pod protocol/key registration denied' USING ERRCODE='42501'; END IF;
 IF wanted='witness' AND req.state<>'issued' AND ROW(req.claim_login,req.claim_oid) IS DISTINCT FROM ROW(SESSION_USER,SESSION_USER::regrole::OID) THEN
  RAISE EXCEPTION 'Pod claim belongs to another LOGIN/OID' USING ERRCODE='42501'; END IF;
 route:=pipeline_admission.pod_observation_route(req,a.attempt_id,plan,wanted);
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
   'endpointDigest',coalesce(route->>'EndpointDigest',ci.endpoint_digest),'leafSPKIDigest',ci.ca_or_spki_digest,'expectedUid',coalesce(e.expected_uid,''),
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
 IF route IS NOT NULL THEN
  RETURN result||jsonb_build_object('ObserveSession',route->'ObserveSession'); END IF;
 RETURN result;
END $$;

CREATE OR REPLACE FUNCTION pipeline_admission.pod_outcome_observation(rid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE wanted TEXT:='controller'; actor pipeline_admission.pod_principals; plan pipeline_admission.plans;
 req pipeline_admission.pod_requests;a pipeline_core.effect_attempts; result JSONB; latest UUID; route JSONB;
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
 route:=pipeline_admission.pod_observation_route(req,a.attempt_id,plan,NULL);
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
   'endpointDigest',coalesce(route->>'EndpointDigest',ci.endpoint_digest),'leafSPKIDigest',ci.ca_or_spki_digest,'expectedUid',coalesce(e.expected_uid,''),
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

CREATE OR REPLACE FUNCTION pipeline_admission.pod_signing_observation(rid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE wanted TEXT:='controller'; actor pipeline_admission.pod_principals; plan pipeline_admission.plans;
 req pipeline_admission.pod_requests;a pipeline_core.effect_attempts; result JSONB; latest UUID; route JSONB;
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
 route:=pipeline_admission.pod_observation_route(req,a.attempt_id,plan,NULL);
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
   'endpointDigest',coalesce(route->>'EndpointDigest',ci.endpoint_digest),'leafSPKIDigest',ci.ca_or_spki_digest,'expectedUid',coalesce(e.expected_uid,''),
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

CREATE FUNCTION pipeline_api.issue_tor_pod_observation(rid UUID,aid UUID,resource UUID,kid UUID,ttl BIGINT,
 sid UUID,credential TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 PERFORM pipeline_admission.pod_actor('controller');
 IF ttl IS NULL OR ttl NOT BETWEEN 1 AND 60000 OR sid IS NULL OR credential IS NULL OR credential !~ '^sha256:[0-9a-f]{64}$' THEN
  RAISE EXCEPTION 'bounded Tor Pod challenge and Observe pin required' USING ERRCODE='22023'; END IF;
 PERFORM pipeline_api.issue_observation_request(rid,aid,resource,'deployment-read-v1','aprime-observation/v1',ttl);
 INSERT INTO pipeline_admission.pod_requests VALUES(rid,kid,'issued',0,NULL,NULL);
 INSERT INTO pipeline_admission.tor_pod_observation_pins VALUES(rid,sid,credential);
 -- A rejected context rolls back the round and the two registrations together.
 RETURN pipeline_admission.pod_context(rid,'controller');
END $$;

DO $$
DECLARE obj RECORD; acl RECORD;
BEGIN
 FOR obj IN SELECT oid,oid::regprocedure AS signature FROM pg_proc WHERE oid IN (
  'pipeline_admission.pod_observation_route(pipeline_admission.pod_requests,uuid,pipeline_admission.plans,text)'::regprocedure,
  'pipeline_api.issue_tor_pod_observation(uuid,uuid,uuid,uuid,bigint,uuid,text)'::regprocedure
 ) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p
   CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
   WHERE p.oid=obj.oid AND a.grantee<>p.proowner
  LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,
    CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR acl IN SELECT a.grantee FROM pg_class c
  CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
  WHERE c.oid='pipeline_admission.tor_pod_observation_pins'::regclass AND a.grantee<>c.relowner
 LOOP
  EXECUTE format('REVOKE ALL ON TABLE pipeline_admission.tor_pod_observation_pins FROM %s',
   CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.issue_tor_pod_observation(UUID,UUID,UUID,UUID,BIGINT,UUID,TEXT) TO pipeline_pod_controller;

COMMENT ON TABLE pipeline_admission.tor_pod_observation_pins IS
 'Immutable request-to-Observe grant and DER credential digest; each grant may serve one Tor Pod challenge.';
COMMENT ON FUNCTION pipeline_admission.pod_observation_route(pipeline_admission.pod_requests,UUID,pipeline_admission.plans,TEXT) IS
 'Private projection under Pod context locks. Checks issued Observe-only authority before answer and retains the qualified dispatch route for later proof verification.';
COMMENT ON FUNCTION pipeline_api.issue_tor_pod_observation(UUID,UUID,UUID,UUID,BIGINT,UUID,TEXT) IS
 'Enrolled Pod Controller creates a post-dispatch Tor round atomically with its independently issued Observe grant. Mismatch rolls back the round.';
COMMIT;
