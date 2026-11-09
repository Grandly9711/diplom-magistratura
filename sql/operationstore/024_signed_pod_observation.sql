-- Explicit present-Pod collection after 023. Reuses the existing immutable
-- post-dispatch nonce/round issuer, but registers a separate signed protocol.
-- Existing collection/outcome bytes are unchanged; registered Pod requests are
-- deliberately unusable through every legacy signed-observation gateway.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_api.read_current_observation(uuid)') IS NULL OR
    to_regprocedure('pipeline_api.record_evidence_signature_check(uuid,text,text,text,text,text,text,text,text)') IS NULL THEN
  RAISE EXCEPTION 'Pod observation requires 001-023' USING ERRCODE='23514'; END IF;
END $$;
CREATE ROLE pipeline_pod_witness NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE pipeline_pod_controller NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pod_witness,pipeline_pod_controller;

CREATE TABLE pipeline_admission.pod_principals(
 login NAME PRIMARY KEY,role_oid OID NOT NULL UNIQUE,
 purpose TEXT NOT NULL CHECK(purpose IN ('witness','controller')),
 scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
 witness_key_id UUID REFERENCES pipeline_security.witness_keys,
 CHECK((purpose='witness')=(witness_key_id IS NOT NULL))
);
CREATE TABLE pipeline_admission.pod_requests(
 request_id UUID PRIMARY KEY REFERENCES pipeline_audit.observation_requests,
 witness_key_id UUID NOT NULL REFERENCES pipeline_security.witness_keys,
 state TEXT NOT NULL CHECK(state IN ('issued','collecting','answered')),
 contacts INTEGER NOT NULL CHECK(contacts BETWEEN 0 AND 8),
 claim_login NAME,claim_oid OID,
 CHECK((state='issued' AND claim_login IS NULL AND claim_oid IS NULL) OR (state<>'issued' AND claim_login IS NOT NULL AND claim_oid IS NOT NULL)),
 CHECK(state<>'answered' OR contacts=8)
);
CREATE TABLE pipeline_admission.pod_answers(
 verification_id UUID PRIMARY KEY,request_id UUID NOT NULL UNIQUE REFERENCES pipeline_admission.pod_requests,
 payload BYTEA NOT NULL CHECK(octet_length(payload) BETWEEN 1 AND 1048576),
 envelope BYTEA NOT NULL CHECK(octet_length(envelope) BETWEEN 1 AND 2097152),
 payload_digest TEXT NOT NULL CHECK(payload_digest='sha256:'||encode(sha256(payload),'hex')),
 received_at TIMESTAMPTZ NOT NULL,submitted_by NAME NOT NULL,submitted_oid OID NOT NULL
);
CREATE TRIGGER immutable_pod_answers BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.pod_answers
 FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_admission.pod_actor(wanted TEXT DEFAULT NULL)
RETURNS pipeline_admission.pod_principals LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals;
BEGIN
 IF pg_is_in_recovery() OR current_setting('transaction_isolation')<>'read committed' THEN
  RAISE EXCEPTION 'Pod observation requires primary READ COMMITTED' USING ERRCODE='25001'; END IF;
 SELECT p.* INTO actor FROM pipeline_admission.pod_principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
 WHERE p.login=SESSION_USER AND (wanted IS NULL OR p.purpose=wanted) AND r.rolcanlogin
 AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
 AND pg_has_role(SESSION_USER,CASE p.purpose WHEN 'witness' THEN 'pipeline_pod_witness' ELSE 'pipeline_pod_controller' END,'MEMBER');
 IF NOT FOUND THEN RAISE EXCEPTION 'Pod principal LOGIN/OID/purpose denied' USING ERRCODE='42501'; END IF;
 RETURN actor;
END $$;

CREATE FUNCTION pipeline_admission.pod_context(rid UUID,wanted TEXT) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals; plan pipeline_admission.plans;
 req pipeline_admission.pod_requests;a pipeline_core.effect_attempts; result JSONB; latest UUID;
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

CREATE FUNCTION pipeline_api.issue_pod_observation(rid UUID,aid UUID,resource UUID,kid UUID,ttl BIGINT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals;
BEGIN
 actor:=pipeline_admission.pod_actor('controller');
 IF ttl IS NULL OR ttl NOT BETWEEN 1 AND 60000 THEN RAISE EXCEPTION 'bounded Pod challenge TTL required' USING ERRCODE='22023'; END IF;
 -- The existing issuer applies admitted scope/fence/nonce/ordinal authority.
 PERFORM pipeline_api.issue_observation_request(rid,aid,resource,'deployment-read-v1','aprime-observation/v1',ttl);
 INSERT INTO pipeline_admission.pod_requests VALUES(rid,kid,'issued',0,NULL,NULL);
 RETURN pipeline_admission.pod_context(rid,'controller');
END $$;
CREATE FUNCTION pipeline_api.pod_clock() RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN
 PERFORM pipeline_admission.pod_actor(NULL);
 RETURN (SELECT jsonb_build_object('StoreID',store_uuid,'DatabaseNow',clock_timestamp()) FROM pipeline_core.store_metadata
 WHERE singleton_id AND schema_version=1 AND canonicalization_version='canon-v1');
END $$;
CREATE FUNCTION pipeline_api.claim_pod_observation(rid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE info JSONB;BEGIN
 info:=pipeline_admission.pod_context(rid,'witness');
 IF info->>'RequestState'<>'issued' THEN RAISE EXCEPTION 'Pod request already claimed' USING ERRCODE='40001'; END IF;
 UPDATE pipeline_admission.pod_requests SET state='collecting',claim_login=SESSION_USER,claim_oid=SESSION_USER::regrole::OID WHERE request_id=rid;
 RETURN pipeline_admission.pod_context(rid,'witness');
END $$;
CREATE FUNCTION pipeline_api.charge_pod_contact(rid UUID,ordinal BIGINT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE info JSONB;BEGIN
 info:=pipeline_admission.pod_context(rid,'witness');
 IF info->>'RequestState'<>'collecting' OR ordinal IS NULL OR ordinal NOT BETWEEN 1 AND 8 OR ordinal<>(info->>'ContactCount')::BIGINT+1 THEN
  RAISE EXCEPTION 'Pod contact ordinal CAS rejected' USING ERRCODE='40001'; END IF;
 UPDATE pipeline_admission.pod_requests SET contacts=ordinal WHERE request_id=rid;
 RETURN pipeline_admission.pod_context(rid,'witness');
END $$;
CREATE FUNCTION pipeline_api.load_pod_observation(rid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN
 RETURN pipeline_admission.pod_context(rid,'witness'); END $$;
CREATE FUNCTION pipeline_api.submit_pod_observation(rid UUID,vid UUID,payload BYTEA,envelope BYTEA) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE info JSONB;doc JSONB;identity JSONB;expected JSONB;received TIMESTAMPTZ;
BEGIN
 info:=pipeline_admission.pod_context(rid,'witness');
 IF info->>'RequestState'<>'collecting' OR (info->>'ContactCount')::INTEGER<>8 OR vid IS NULL
 OR payload IS NULL OR envelope IS NULL OR octet_length(payload) NOT BETWEEN 1 AND 1048576 OR octet_length(envelope) NOT BETWEEN 1 AND 2097152 THEN
  RAISE EXCEPTION 'complete bounded Pod collection required' USING ERRCODE='23514'; END IF;
 doc:=convert_from(payload,'UTF8')::JSONB;identity:=doc->'challenge'->'identity';expected:=info->'Challenge'->'identity';
 IF jsonb_typeof(doc)<>'object' OR doc->>'version' IS DISTINCT FROM 'aprime-pod-observation/v1'
 OR doc->>'keyID' IS DISTINCT FROM info->>'KeyID' OR doc->'challenge'->>'templateDigest' IS DISTINCT FROM info->'Challenge'->>'templateDigest'
 OR identity-ARRAY['issuedAt','expiresAt'] IS DISTINCT FROM expected-ARRAY['issuedAt','expiresAt']
 OR (identity->>'issuedAt')::TIMESTAMPTZ IS DISTINCT FROM (expected->>'issuedAt')::TIMESTAMPTZ
 OR (identity->>'expiresAt')::TIMESTAMPTZ IS DISTINCT FROM (expected->>'expiresAt')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'Pod signed metadata differs from challenge' USING ERRCODE='23514'; END IF;
 received:=clock_timestamp();
 IF received>=(expected->>'expiresAt')::TIMESTAMPTZ THEN RAISE EXCEPTION 'Pod challenge expired before admission' USING ERRCODE='23514'; END IF;
 INSERT INTO pipeline_admission.pod_answers VALUES(vid,rid,payload,envelope,'sha256:'||encode(sha256(payload),'hex'),received,SESSION_USER,SESSION_USER::regrole::OID);
 UPDATE pipeline_admission.pod_requests SET state='answered' WHERE request_id=rid;
 RETURN jsonb_build_object('VerificationID',vid,'ReceivedAt',received);
END $$;
CREATE FUNCTION pipeline_api.read_current_pod_observation(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.pod_principals;rid UUID;info JSONB;result JSONB;
BEGIN
 actor:=pipeline_admission.pod_actor('controller');
 SELECT r.request_id INTO rid FROM pipeline_admission.observation_rounds r WHERE r.attempt_id=aid ORDER BY r.ordinal DESC LIMIT 1;
 IF rid IS NULL THEN RAISE EXCEPTION 'no issued Pod observation' USING ERRCODE='23514'; END IF;
 info:=pipeline_admission.pod_context(rid,'controller');
 IF info->>'RequestState'<>'answered' THEN RAISE EXCEPTION 'latest Pod observation unanswered' USING ERRCODE='23514'; END IF;
 SELECT jsonb_build_object('Context',info,'Signed',jsonb_build_object('Payload',encode(a.payload,'base64'),
  'Envelope',encode(a.envelope,'base64'),'PayloadDigest',a.payload_digest),
  'Receipt',jsonb_build_object('VerificationID',a.verification_id,'ReceivedAt',a.received_at)) INTO result
 FROM pipeline_admission.pod_answers a WHERE a.request_id=rid;
 IF result IS NULL THEN RAISE EXCEPTION 'latest Pod bytes absent' USING ERRCODE='23514'; END IF;RETURN result;
END $$;
CREATE FUNCTION pipeline_admission.refuse_legacy_pod_answer() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
 IF EXISTS(SELECT 1 FROM pipeline_admission.pod_requests WHERE request_id=NEW.request_id) THEN
  RAISE EXCEPTION 'Pod request requires its separate signed protocol' USING ERRCODE='23514'; END IF;RETURN NEW;
END $$;
CREATE TRIGGER refuse_legacy_pod_answer BEFORE INSERT ON pipeline_admission.signed_observations
 FOR EACH ROW EXECUTE FUNCTION pipeline_admission.refuse_legacy_pod_answer();

-- Refuse the registered new protocol before the old collector can make its GET.
-- Ordinary legacy challenges retain the same helper, bytes and authorization.
CREATE OR REPLACE FUNCTION pipeline_api.load_observation_context(rid UUID,kid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE info JSONB;BEGIN
 info:=pipeline_admission.observation_context(rid,kid,'witness');
 IF EXISTS(SELECT 1 FROM pipeline_admission.pod_requests WHERE request_id=rid) THEN
  RAISE EXCEPTION 'Pod request requires its separate signed protocol' USING ERRCODE='23514'; END IF;
 RETURN info;
END $$;

DO $$ DECLARE obj RECORD;acl RECORD;BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('pod_actor','pod_context','refuse_legacy_pod_answer')) OR
 (n.nspname='pipeline_api' AND p.proname IN ('issue_pod_observation','pod_clock','claim_pod_observation','charge_pod_contact','load_pod_observation','submit_pod_observation','read_current_pod_observation','load_observation_context')) LOOP
  EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass name FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='pipeline_admission' AND c.relname IN ('pod_principals','pod_requests','pod_answers') LOOP
  EXECUTE format('ALTER TABLE %s OWNER TO pipeline_owner',obj.name);
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.issue_pod_observation(UUID,UUID,UUID,UUID,BIGINT),pipeline_api.read_current_pod_observation(UUID) TO pipeline_pod_controller;
GRANT EXECUTE ON FUNCTION pipeline_api.claim_pod_observation(UUID),pipeline_api.charge_pod_contact(UUID,BIGINT),pipeline_api.load_pod_observation(UUID),pipeline_api.submit_pod_observation(UUID,UUID,BYTEA,BYTEA) TO pipeline_pod_witness;
GRANT EXECUTE ON FUNCTION pipeline_api.pod_clock() TO pipeline_pod_controller,pipeline_pod_witness;
GRANT EXECUTE ON FUNCTION pipeline_api.load_observation_context(UUID,UUID) TO pipeline_witness;
COMMENT ON TABLE pipeline_admission.pod_principals IS 'Owner-enrolled actual LOGIN/OID/purpose/scope/key for a new signed Pod protocol; no implicit old-principal enrollment or runtime table ACL.';
COMMENT ON TABLE pipeline_admission.pod_requests IS 'Per existing post-dispatch nonce/round: one irreversible claim and eight conservative ordinal contact charges. Failed/lost-COMMIT work never resumes or refunds. Newer rounds block older proof.';
COMMENT ON TABLE pipeline_admission.pod_answers IS 'Immutable private exact new payload/envelope; SQL admits metadata only, never verifies a signature or issues terminal/ownership/KMS authority.';
COMMENT ON FUNCTION pipeline_admission.pod_context(UUID,TEXT) IS 'Primary RC, actual scoped LOGIN/OID, admitted-parent/Attempt then request/trust locks; latest issued, verifying/current v2 gate and exact target required through COMMIT.';
COMMENT ON FUNCTION pipeline_api.issue_pod_observation(UUID,UUID,UUID,UUID,BIGINT) IS 'Explicit enrolled Controller nonce issuance using unchanged post-dispatch issuer, with a new protocol registration that bans legacy answer admission. Bounded sixty-second TTL; no mutation grant.';
COMMENT ON FUNCTION pipeline_api.charge_pod_contact(UUID,BIGINT) IS 'Claim-owner-only exact next ordinal CAS, confirmed before each of eight bounded GETs. Ambiguous COMMIT grants no contact; no retry/reset/refund.';
COMMENT ON FUNCTION pipeline_api.submit_pod_observation(UUID,UUID,BYTEA,BYTEA) IS 'Witness claim owner admits bounded exact bytes once after all charges/current checks; must be independently re-verified, never terminal proof.';
COMMENT ON FUNCTION pipeline_api.read_current_pod_observation(UUID) IS 'Scoped Controller reads only the latest issued answered Pod frame under current primary context. Pending/non-Pod/newer rounds block all older answers; returned bytes are not trusted until actual crypto/projection/current-head checks.';
COMMIT;
