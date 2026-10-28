-- Functional collection gateway for signed ObservationWitness bytes, after 012.
-- It does not classify desired-state matches or choose/finalize a proof.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_api.reject_expired_operation(uuid,bigint,bigint)') IS NULL THEN
  RAISE EXCEPTION 'observation gateway requires 012' USING ERRCODE='23514';
 END IF;
END $$;
CREATE TABLE pipeline_admission.observation_principals(
 login NAME PRIMARY KEY, role_oid OID NOT NULL UNIQUE,
 purpose TEXT NOT NULL CHECK(purpose IN ('witness','controller')),
 scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
 witness_key_id UUID REFERENCES pipeline_security.witness_keys,
 CHECK((purpose='witness')=(witness_key_id IS NOT NULL))
);
CREATE TABLE pipeline_admission.signed_observations(
 verification_id UUID PRIMARY KEY REFERENCES pipeline_audit.verification_evidence,
 request_id UUID NOT NULL UNIQUE REFERENCES pipeline_audit.observation_requests,
 witness_key_id UUID NOT NULL REFERENCES pipeline_security.witness_keys,
 payload BYTEA NOT NULL CHECK(octet_length(payload) BETWEEN 1 AND 65536),
 envelope BYTEA NOT NULL CHECK(octet_length(envelope) BETWEEN 1 AND 131072),
 received_at TIMESTAMPTZ NOT NULL,
 submitted_by NAME NOT NULL, submitted_role_oid OID NOT NULL
);
ALTER TABLE pipeline_admission.observation_principals OWNER TO pipeline_owner;
ALTER TABLE pipeline_admission.signed_observations OWNER TO pipeline_owner;
CREATE TRIGGER signed_observations_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.signed_observations
 FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();

-- Collection v1 is deliberately unusable as a terminal proof until FW-04.
-- The AFTER state change in the old finalizer is rolled back on this error too.
CREATE FUNCTION pipeline_admission.refuse_collection_finalization() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 IF EXISTS(SELECT 1 FROM pipeline_audit.verification_evidence ve JOIN pipeline_audit.observation_requests r USING(observation_request_id)
  WHERE ve.verification_id=NEW.verification_id AND (ve.predicate_version='aprime-observation/v1' OR r.observation_profile='deployment-read-v1')) THEN
  RAISE EXCEPTION 'collection-only observation cannot finalize an Attempt' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER refuse_collection_finalization BEFORE INSERT ON pipeline_audit.witness_finalizations
 FOR EACH ROW EXECUTE FUNCTION pipeline_admission.refuse_collection_finalization();
CREATE FUNCTION pipeline_admission.observation_actor(wanted TEXT)
RETURNS pipeline_admission.observation_principals LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals;
BEGIN
 SELECT p.* INTO actor FROM pipeline_admission.observation_principals p
 JOIN pg_catalog.pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
 WHERE p.login=SESSION_USER AND p.purpose=wanted FOR SHARE OF p;
 IF NOT FOUND OR NOT pg_has_role(SESSION_USER,CASE wanted WHEN 'witness' THEN 'pipeline_witness' ELSE 'pipeline_controller' END,'MEMBER') THEN
  RAISE EXCEPTION 'observation principal denied' USING ERRCODE='42501'; END IF;
 RETURN actor;
END $$;
CREATE FUNCTION pipeline_admission.observation_context(rid UUID,kid UUID,wanted TEXT)
RETURNS JSONB LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; result JSONB;
BEGIN
 actor:=pipeline_admission.observation_actor(wanted);
 IF wanted='witness' AND actor.witness_key_id IS DISTINCT FROM kid THEN
  RAISE EXCEPTION 'witness key registration denied' USING ERRCODE='42501'; END IF;
 SELECT jsonb_build_object(
  'challenge',jsonb_build_object('version','aprime-observation/v1','storeId',sm.store_uuid,
    'requestId',r.observation_request_id,'operationId',e.operation_id,'effectId',e.effect_id,'attemptId',a.attempt_id,
    'resourceId',ri.resource_id,'clusterId',ci.cluster_identity_id,'apiGroup',ri.api_group,'apiResource',ri.api_resource,
    'container',ai.container_name,'namespace',ri.namespace,'name',ri.name,'nonce',r.nonce,
    'declaredTargetDigest',e.target_digest,'endpointDigest',ci.endpoint_digest,'leafSPKIDigest',ci.ca_or_spki_digest,
    'expectedUid',coalesce(e.expected_uid,''),'executorEpoch',a.executor_epoch,'trustEpoch',r.trust_epoch,
    'issuedAt',r.issued_at,'expiresAt',r.expires_at),
  'databaseNow',clock_timestamp(),'requestState',rs.status,'bundleDigest',sm.witness_trust_bundle_digest,
  'keyId',wk.witness_key_id,'keyDigest',wk.public_material_digest,'keyStatus',wk.status,
  'currentTrustEpoch',ts.current_epoch,'maxAgeMilliseconds',sm.evidence_max_age_ms)
 INTO result FROM pipeline_audit.observation_requests r
 JOIN pipeline_api.observation_request_status rs USING(observation_request_id)
 JOIN pipeline_core.effect_attempts a ON a.attempt_id=r.attempt_id
 JOIN pipeline_core.effects e USING(effect_id)
 JOIN pipeline_admission.effects ae USING(effect_id)
 JOIN pipeline_admission.plans p ON p.plan_id=ae.plan_id AND p.operation_id=e.operation_id
 JOIN pipeline_admission.scopes s ON s.scope_id=p.scope_id AND s.scope_id=actor.scope_id
 JOIN pipeline_core.accepted_intents ai ON ai.intent_id=p.intent_id AND ai.revision=p.revision
 JOIN pipeline_core.resource_identities ri ON ri.resource_id=e.resource_id AND ri.resource_id=r.resource_id
   AND ri.cluster_identity_id=s.cluster_id AND ri.namespace=s.namespace
 JOIN pipeline_core.cluster_identities ci ON ci.cluster_identity_id=ri.cluster_identity_id
 JOIN pipeline_core.store_metadata sm ON sm.singleton_id
 JOIN pipeline_security.trust_state ts ON ts.singleton_id AND NOT ts.emergency_lockdown
 JOIN pipeline_security.witness_keys wk ON wk.witness_key_id=kid
 WHERE r.observation_request_id=rid AND r.predicate_version='aprime-observation/v1'
 AND r.observation_profile='deployment-read-v1'
 AND EXISTS(SELECT 1 FROM pipeline_audit.attempt_transitions t WHERE t.attempt_id=a.attempt_id
   AND t.from_state='executing' AND t.to_state IN ('verifying','indeterminate') AND t.at_time<r.issued_at);
 IF result IS NULL THEN RAISE EXCEPTION 'observation request scope or phase denied' USING ERRCODE='23514'; END IF;
 RETURN result;
END $$;

-- Reserve the new collection profile for the byte-admitting gateway. Keep the
-- historical signature as a compatibility wrapper for all historical profiles.
ALTER FUNCTION pipeline_api.submit_evidence(UUID,UUID,UUID,TEXT,UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,TEXT,TEXT,TIMESTAMPTZ) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.submit_evidence(UUID,UUID,UUID,TEXT,UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,TEXT,TEXT,TIMESTAMPTZ) RENAME TO submit_legacy_evidence;
CREATE FUNCTION pipeline_api.submit_evidence(
    p_verification_id UUID,
    p_observation_request_id UUID,
    p_witness_key_id UUID,
    p_nonce TEXT,
    p_operation_id UUID,
    p_attempt_id UUID,
    p_resource_id UUID,
    p_artifact_authorization_id UUID,
    p_verdict TEXT,
    p_desired_state_status TEXT,
    p_effect_history_status TEXT,
    p_resource_presence TEXT,
    p_predicate_version TEXT,
    p_expected_digest TEXT,
    p_actual_digest TEXT,
    p_target_uid TEXT,
    p_target_resource_version TEXT,
    p_evidence_id UUID,
    p_signed_content_digest TEXT,
    p_witness_signature_digest TEXT,
    p_signature_ref TEXT,
    p_witness_observed_at TIMESTAMPTZ
)
RETURNS TIMESTAMPTZ LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF EXISTS(SELECT 1 FROM pipeline_audit.observation_requests r WHERE r.observation_request_id=p_observation_request_id
   AND (r.observation_profile='deployment-read-v1' OR r.predicate_version='aprime-observation/v1')) THEN
  RAISE EXCEPTION 'collection profile requires submit_signed_observation' USING ERRCODE='23514';
 END IF;
 RETURN pipeline_admission.submit_legacy_evidence(p_verification_id,p_observation_request_id,p_witness_key_id,p_nonce,p_operation_id,p_attempt_id,p_resource_id,p_artifact_authorization_id,p_verdict,p_desired_state_status,p_effect_history_status,p_resource_presence,p_predicate_version,p_expected_digest,p_actual_digest,p_target_uid,p_target_resource_version,p_evidence_id,p_signed_content_digest,p_witness_signature_digest,p_signature_ref,p_witness_observed_at);
END $$;

CREATE FUNCTION pipeline_api.load_observation_context(rid UUID,kid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN RETURN pipeline_admission.observation_context(rid,kid,'witness'); END $$;

CREATE FUNCTION pipeline_api.submit_signed_observation(rid UUID,kid UUID,vid UUID,eid UUID,nonce TEXT,
 presence TEXT,uid TEXT,rv TEXT,body_digest TEXT,observed_at TIMESTAMPTZ,
 payload BYTEA,envelope BYTEA,signature_digest TEXT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; q JSONB; received TIMESTAMPTZ; auth UUID; actor pipeline_admission.observation_principals;
 content_digest TEXT; verdict TEXT; request pipeline_audit.observation_requests;
BEGIN
 actor:=pipeline_admission.observation_actor('witness');
 IF octet_length(payload) NOT BETWEEN 1 AND 65536 OR octet_length(envelope) NOT BETWEEN 1 AND 131072 OR
    payload IS NULL OR envelope IS NULL OR vid IS NULL OR eid IS NULL OR
    body_digest IS NULL OR body_digest !~ '^sha256:[0-9a-f]{64}$' OR
    signature_digest IS NULL OR signature_digest !~ '^sha256:[0-9a-f]{64}$' OR observed_at IS NULL THEN
  RAISE EXCEPTION 'bounded observation bytes and digest required' USING ERRCODE='22023'; END IF;
 info:=pipeline_admission.observation_context(rid,kid,'witness');q:=info->'challenge';
 -- Serialize replay/expiry admission before inserting even a content-addressed
 -- evidence object. The retained submit_evidence repeats these DB predicates.
 SELECT r.* INTO request FROM pipeline_audit.observation_requests r WHERE r.observation_request_id=rid FOR UPDATE;
 IF request.nonce IS DISTINCT FROM nonce THEN RAISE EXCEPTION 'nonce does not match observation request' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM pipeline_audit.observation_request_answers a WHERE a.observation_request_id=rid) THEN
  RAISE EXCEPTION 'observation request already answered' USING ERRCODE='23514'; END IF;
 IF clock_timestamp()>=request.expires_at THEN RAISE EXCEPTION 'challenge window expired' USING ERRCODE='23514'; END IF;

 IF presence='absent' AND coalesce(uid,'')='' AND coalesce(rv,'')='' THEN verdict:='currently_absent';
 ELSIF presence='present' AND uid IS NOT NULL AND uid<>'' AND rv IS NOT NULL AND rv<>'' AND length(uid)<=1024 AND length(rv)<=1024 THEN verdict:='unavailable';
 ELSE RAISE EXCEPTION 'invalid factual presence' USING ERRCODE='22023'; END IF;
 SELECT ai.artifact_authorization_id INTO auth FROM pipeline_core.accepted_intents ai
 JOIN pipeline_admission.plans p ON p.intent_id=ai.intent_id AND p.revision=ai.revision
 WHERE p.operation_id=(q->>'operationId')::uuid;
 content_digest:='sha256:'||encode(sha256(payload),'hex');
 INSERT INTO pipeline_audit.evidence_objects(evidence_id,evidence_kind,schema_version,content_digest,storage_ref,created_at)
 VALUES(eid,'target_snapshot','aprime-observation/v1',content_digest,'observation-db://'||vid::text,clock_timestamp());
 received:=pipeline_admission.submit_legacy_evidence(vid,rid,kid,nonce,(q->>'operationId')::uuid,(q->>'attemptId')::uuid,
  (q->>'resourceId')::uuid,auth,verdict,'not_verified','unknown',presence,'aprime-observation/v1',q->>'declaredTargetDigest',
  body_digest,nullif(uid,''),nullif(rv,''),eid,content_digest,signature_digest,'observation-db://'||vid::text,observed_at);
 INSERT INTO pipeline_admission.signed_observations VALUES(vid,rid,kid,payload,envelope,received,SESSION_USER,actor.role_oid);
 RETURN jsonb_build_object('verificationId',vid,'receivedAt',received);
END $$;
CREATE FUNCTION pipeline_api.read_signed_observation(vid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE row pipeline_admission.signed_observations; info JSONB; result JSONB;
BEGIN
 PERFORM pipeline_admission.observation_actor('controller');
 SELECT * INTO row FROM pipeline_admission.signed_observations WHERE verification_id=vid;
 IF NOT FOUND THEN RAISE EXCEPTION 'signed observation not found' USING ERRCODE='23514'; END IF;
 info:=pipeline_admission.observation_context(row.request_id,row.witness_key_id,'controller');
 SELECT jsonb_build_object('context',info,'payload',encode(row.payload,'base64'),'envelope',encode(row.envelope,'base64'),
   'payloadDigest',ve.signed_content_digest,'signatureDigest',ve.witness_signature_digest,
   'receipt',jsonb_build_object('verificationId',vid,'receivedAt',row.received_at),
   'verdict',ve.verdict,'presence',ve.resource_presence,'uid',coalesce(ve.target_uid,''),
   'resourceVersion',coalesce(ve.target_resource_version,''),'actualDigest',ve.actual_digest)
 INTO result FROM pipeline_audit.verification_evidence ve WHERE ve.verification_id=vid;
 RETURN result;
END $$;
DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_catalog.pg_proc p
 JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('observation_actor','observation_context','refuse_collection_finalization','submit_legacy_evidence')) OR
       (n.nspname='pipeline_api' AND p.proname IN ('load_observation_context','submit_signed_observation','read_signed_observation','submit_evidence')) LOOP
  EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
    WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,
    CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass object_name FROM pg_catalog.pg_class c
 WHERE c.oid IN ('pipeline_admission.observation_principals'::regclass,'pipeline_admission.signed_observations'::regclass) LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
   WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.object_name,
    CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.load_observation_context(UUID,UUID),
 pipeline_api.submit_signed_observation(UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TIMESTAMPTZ,BYTEA,BYTEA,TEXT) TO pipeline_witness;
GRANT EXECUTE ON FUNCTION pipeline_api.read_signed_observation(UUID) TO pipeline_controller;
GRANT EXECUTE ON FUNCTION pipeline_api.submit_evidence(UUID,UUID,UUID,TEXT,UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,TEXT,TEXT,TIMESTAMPTZ) TO pipeline_witness;
COMMENT ON TABLE pipeline_admission.observation_principals IS
'Operator-owned LOGIN/OID/scope registry for the observation collection gateway. Witness entries bind an active key ID; Controller entries read saved bytes only. Runtime has no direct writes; recreated role names do not regain authority.';
COMMENT ON TABLE pipeline_admission.signed_observations IS
'Immutable exact payload/envelope bytes admitted with the legacy Witness nonce/receipt in one transaction. The SQL gateway derives only unavailable/currently_absent and never matches/no_effect_proven. Controller must verify these exact bytes against external trust/context; SQL digest/valid labels are not cryptography.';
COMMENT ON FUNCTION pipeline_api.load_observation_context(UUID,UUID) IS
'Witness-only scoped LOGIN/OID/key context for an admitted post-dispatch challenge and its exact Effect resource. Returns static identity plus separate current DB time/trust metadata. Configured endpoint and external trust pins are still checked by the Go client. Error publishes no context.';
COMMENT ON FUNCTION pipeline_api.submit_signed_observation(UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TIMESTAMPTZ,BYTEA,BYTEA,TEXT) IS
'Witness-only bounded collection wrapper: require registered scope/key, derive Operation/Effect/resource/authorization from the challenge, admit the nonce through submit_evidence and store exact bytes atomically. Computes payload SHA-256; signature verification is Go. Presence only gives unavailable/currently_absent; no desired-state or historical no-effect claim. Replay/expiry/context errors roll back object, answer and bytes.';
COMMENT ON FUNCTION pipeline_api.read_signed_observation(UUID) IS
'Controller-only scoped read of immutable observation bytes plus saved summary/DB receipt and current context. A recorded valid row is not consulted. Go independently verifies signature, exact context and DB freshness before recording a check; this gateway does not select/finalize proof.';
COMMENT ON FUNCTION pipeline_admission.observation_actor(TEXT) IS
'Private actual SESSION_USER/OID, purpose, group and scope registration check. Owner APIs hold a shared registry-row lock through commit; role-name reuse alone fails 42501.';
COMMENT ON FUNCTION pipeline_admission.observation_context(UUID,UUID,TEXT) IS
'Private exact admitted Effect/resource and post-executing challenge projection for a registered observation scope. Current DB clock/key/trust are separate from the signed static challenge. No runtime EXECUTE; no API URL or credential is returned.';
COMMENT ON FUNCTION pipeline_admission.refuse_collection_finalization() IS
'Private proof-insertion guard for the collection-only profile. A signed-observation proof cannot finalize through the historical API even with a valid signature; failure rolls back the Attempt update and journal atomically. Historical proof semantics remain unchanged. FW-04 requires a separate approved selection policy.';
COMMENT ON FUNCTION pipeline_api.submit_evidence(UUID,UUID,UUID,TEXT,UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,TEXT,TEXT,TIMESTAMPTZ) IS
'Historical compatibility gateway. Reject the reserved collection profile/version before invoking the retained legacy admission; new observations must include bytes and pass the scoped LOGIN/OID/key gateway. Historical profiles retain their original predicates. Failure does not occupy a collection challenge.';
COMMENT ON FUNCTION pipeline_admission.submit_legacy_evidence(UUID,UUID,UUID,TEXT,UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,TEXT,TEXT,TIMESTAMPTZ) IS
'Private retained historical admission implementation; runtime EXECUTE removed, including inherited and direct old grants. The new collection gateway invokes it only after scope/key, bounded byte and nonce/DB-time checks. The public compatibility API refuses the collection profile.';
COMMIT;
