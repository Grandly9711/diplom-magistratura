-- Context-preserving release admission over the owned disposable 001-013 profile.
-- Go checks DSSE; SQL retains exact bytes/context and checks current metadata.
-- This is not SecureWorkload canonicalization, a signed trust loader or a PEP.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_api.read_signed_observation(uuid)') IS NULL THEN
  RAISE EXCEPTION 'release context requires observation profile 013' USING ERRCODE='23514'; END IF;
END $$;
LOCK TABLE pipeline_admission.intents,pipeline_admission.plans IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM pipeline_admission.intents) THEN
  RAISE EXCEPTION 'release context requires no admitted intents' USING ERRCODE='23514'; END IF;
END $$;

CREATE TABLE pipeline_admission.release_domains(
 scope_id UUID PRIMARY KEY REFERENCES pipeline_admission.scopes,
 store_uuid UUID NOT NULL REFERENCES pipeline_core.store_metadata(store_uuid),
 control_domain_id TEXT NOT NULL CHECK(control_domain_id<>''),
 predicate_type TEXT NOT NULL CHECK(predicate_type<>''),
 spec_version TEXT NOT NULL CHECK(spec_version<>''),
 config_repositories JSONB NOT NULL CHECK(jsonb_typeof(config_repositories)='array' AND jsonb_array_length(config_repositories) BETWEEN 1 AND 32)
);
CREATE TABLE pipeline_admission.release_contexts(
 authorization_id UUID PRIMARY KEY REFERENCES pipeline_admission.release_checks,
 scope_id UUID NOT NULL REFERENCES pipeline_admission.release_domains,
 document JSONB NOT NULL, expected JSONB NOT NULL, policy_pin JSONB NOT NULL,
 payload_digest TEXT NOT NULL, context_digest TEXT NOT NULL,
 recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER release_contexts_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.release_contexts
 FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_admission.release_policy(scope UUID) RETURNS JSONB
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object(
  'store',jsonb_build_object('uuid',sm.store_uuid,'schemaVersion',sm.schema_version,'canonicalizationVersion',sm.canonicalization_version),
  'scopeID',s.scope_id,'clusterIdentity',c.identity_digest,'namespace',s.namespace,
  'predicateType',d.predicate_type,'canonicalizationVersion',d.spec_version,'allowedConfigRepositories',d.config_repositories,
  'bundleVersion',r.bundle_version,'bundleDigest',r.bundle_digest,
  'authority',jsonb_build_object('controlDomainID',d.control_domain_id,'keyID',k.key_id,'principal',k.subject,
    'purpose',r.purpose,'status',k.status,'trustEpoch',t.current_epoch,'notBefore',k.not_before,'notAfter',k.not_after,'publicKeyDigest',k.public_material_digest))
 FROM pipeline_admission.scopes s JOIN pipeline_admission.release_domains d USING(scope_id)
 JOIN pipeline_core.store_metadata sm ON sm.store_uuid=d.store_uuid AND sm.singleton_id
 JOIN pipeline_core.cluster_identities c ON c.cluster_identity_id=s.cluster_id
 JOIN pipeline_admission.release_roots r USING(scope_id)
 JOIN pipeline_security.signer_identities k ON k.signer_id=r.signer_id
 CROSS JOIN pipeline_security.trust_state t WHERE s.scope_id=scope AND t.singleton_id
$$;

CREATE FUNCTION pipeline_admission.require_release_pin(pin JSONB) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE scope UUID:=(pin->>'scopeID')::UUID; actual JSONB; x JSONB; y JSONB;
BEGIN
 -- Preserve release's trust -> root -> policy -> signer order; store/domain
 -- qualification follows. Allow Guard has already taken its binding locks.
 PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id FOR SHARE;
 PERFORM 1 FROM pipeline_admission.release_roots WHERE scope_id=scope FOR SHARE;
 PERFORM 1 FROM pipeline_security.trust_policy_versions p JOIN pipeline_admission.release_roots r
  ON r.policy_id=p.trust_policy_id AND r.policy_version=p.version WHERE r.scope_id=scope FOR SHARE OF p;
 PERFORM 1 FROM pipeline_security.signer_identities k JOIN pipeline_admission.release_roots r
  ON r.signer_id=k.signer_id WHERE r.scope_id=scope FOR SHARE OF k;
 PERFORM 1 FROM pipeline_core.store_metadata WHERE singleton_id FOR SHARE;
 PERFORM 1 FROM pipeline_admission.release_domains WHERE scope_id=scope FOR SHARE;
 actual:=pipeline_admission.release_policy(scope);
 x:=jsonb_set(pin,'{authority}',(pin->'authority')-ARRAY['notBefore','notAfter']);
 y:=jsonb_set(actual,'{authority}',(actual->'authority')-ARRAY['notBefore','notAfter']);
 IF actual IS NULL OR x IS DISTINCT FROM y OR
   (pin#>>'{authority,notBefore}')::TIMESTAMPTZ IS DISTINCT FROM (actual#>>'{authority,notBefore}')::TIMESTAMPTZ OR
   (pin#>>'{authority,notAfter}')::TIMESTAMPTZ IS DISTINCT FROM (actual#>>'{authority,notAfter}')::TIMESTAMPTZ OR
   actual#>>'{authority,status}' IS DISTINCT FROM 'active' OR actual#>>'{authority,purpose}' IS DISTINCT FROM 'release_authority' OR
   actual#>>'{authority,notBefore}' IS NULL OR actual#>>'{authority,notAfter}' IS NULL OR
   clock_timestamp()<(actual#>>'{authority,notBefore}')::TIMESTAMPTZ OR clock_timestamp()>=(actual#>>'{authority,notAfter}')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'release context policy pin mismatch' USING ERRCODE='23514'; END IF;
END $$;

CREATE FUNCTION pipeline_api.release_admission_policy(purpose TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; result JSONB;
BEGIN
 IF purpose NOT IN ('authorizer','intake','guard') OR purpose IS NULL THEN
  RAISE EXCEPTION 'release policy purpose denied' USING ERRCODE='42501'; END IF;
 actor:=pipeline_admission.actor(purpose);
 result:=pipeline_admission.release_policy(actor.scope_id);
 IF result IS NULL THEN RAISE EXCEPTION 'release domain not registered' USING ERRCODE='23514'; END IF;
 RETURN result;
END $$;

-- The retained implementations are owner-only, including any direct LOGIN ACLs.
ALTER FUNCTION pipeline_api.record_release_authorization(UUID,TEXT,BYTEA,BYTEA,BIGINT,TEXT,TIMESTAMPTZ) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.record_release_authorization(UUID,TEXT,BYTEA,BYTEA,BIGINT,TEXT,TIMESTAMPTZ) RENAME TO record_release_before_context;
ALTER FUNCTION pipeline_api.admit_intent(JSONB,BIGINT) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.admit_intent(JSONB,BIGINT) RENAME TO admit_intent_before_context;
ALTER FUNCTION pipeline_api.record_admitted_guard(UUID,UUID,UUID,TEXT,TEXT,INTEGER) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.record_admitted_guard(UUID,UUID,UUID,TEXT,TEXT,INTEGER) RENAME TO record_guard_before_context;
ALTER FUNCTION pipeline_admission.check_guard(pipeline_audit.guard_decisions) RENAME TO check_guard_before_context;

CREATE FUNCTION pipeline_admission.check_release_document(doc JSONB, expected JSONB, pin JSONB) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF doc IS NULL OR jsonb_typeof(doc)<>'object' OR doc-ARRAY['intent_id','revision','stream','request_key','principal','transport','name','container','payload_digest','artifact_digest','authorization','policy','template_hex']<>'{}'::JSONB OR
  NOT doc ?& ARRAY['intent_id','revision','stream','request_key','principal','transport','name','container','payload_digest','artifact_digest','authorization','policy','template_hex'] OR
  EXISTS(SELECT 1 FROM jsonb_each_text(doc) f WHERE f.value IS NULL OR btrim(f.value)='') OR
  octet_length(doc::TEXT)>2162688 OR expected IS NULL OR jsonb_typeof(expected)<>'object' OR
  octet_length(expected::TEXT)>65536 OR octet_length(pin::TEXT)>65536 OR
  expected-ARRAY['controlDomainID','canonicalizationVersion','predicateType','artifactDigest','specDigest','clusterIdentity','namespace','resourceName','deploymentName','container','clientRequestID','sourceRevision','authorizationLocator','transportProfile','expectedDeploymentUID','allowedConfigRepositories','trustEpoch']<>'{}'::JSONB OR
  NOT expected ?& ARRAY['controlDomainID','canonicalizationVersion','predicateType','artifactDigest','specDigest','clusterIdentity','namespace','resourceName','deploymentName','container','clientRequestID','sourceRevision','authorizationLocator','transportProfile','allowedConfigRepositories','trustEpoch'] OR
  EXISTS(SELECT 1 FROM jsonb_each(expected) f WHERE f.value='null'::JSONB) OR
  coalesce(expected->>'expectedDeploymentUID','')<>'' OR
  (doc->>'revision')::BIGINT<1 OR length(doc->>'template_hex') NOT BETWEEN 2 AND 2097152 OR octet_length(decode(doc->>'template_hex','hex'))<1 OR
  ROW(doc->>'request_key',doc->>'principal',doc->>'transport',doc->>'name',doc->>'container',doc->>'payload_digest',doc->>'artifact_digest') IS DISTINCT FROM
  ROW(expected->>'clientRequestID',pin#>>'{authority,principal}',expected->>'transportProfile',expected->>'deploymentName',expected->>'container',expected->>'specDigest',expected->>'artifactDigest') OR
  ROW(expected->>'controlDomainID',expected->>'canonicalizationVersion',expected->>'predicateType',expected->>'clusterIdentity',expected->>'namespace',expected->>'trustEpoch') IS DISTINCT FROM
  ROW(pin#>>'{authority,controlDomainID}',pin->>'canonicalizationVersion',pin->>'predicateType',pin->>'clusterIdentity',pin->>'namespace',pin#>>'{authority,trustEpoch}') OR
  expected->'allowedConfigRepositories' IS DISTINCT FROM pin->'allowedConfigRepositories' THEN
  RAISE EXCEPTION 'release document context mismatch' USING ERRCODE='23514'; END IF;
END $$;

CREATE FUNCTION pipeline_api.record_contextual_release(doc JSONB, expected JSONB, envelope BYTEA, payload BYTEA,
 payload_digest TEXT, pin JSONB, not_after TIMESTAMPTZ) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; id UUID:=(doc->>'authorization')::UUID;
 digest TEXT; previous pipeline_admission.release_contexts;
BEGIN
 actor:=pipeline_admission.actor('authorizer',(pin->>'scopeID')::UUID);
 PERFORM pipeline_admission.check_release_document(doc,expected,pin);
 IF payload_digest IS DISTINCT FROM 'sha256:'||encode(sha256(payload),'hex') OR
  octet_length(payload) NOT BETWEEN 1 AND 65536 OR octet_length(envelope) NOT BETWEEN 1 AND 131072 THEN
  RAISE EXCEPTION 'release frozen bytes mismatch' USING ERRCODE='23514'; END IF;
 digest:=pipeline_admission.digest('aprime/release-context/v1',ARRAY[actor.scope_id::TEXT,doc::TEXT,expected::TEXT,
  pin::TEXT,payload_digest,'sha256:'||encode(sha256(envelope),'hex')]);
 PERFORM pipeline_admission.record_release_before_context(id,doc->>'artifact_digest',envelope,payload,
  (pin->>'bundleVersion')::BIGINT,pin->>'bundleDigest',not_after);
 PERFORM pipeline_admission.require_scoped_release(id,actor.scope_id,doc->>'artifact_digest');
 PERFORM pipeline_admission.require_release_pin(pin);
 SELECT * INTO previous FROM pipeline_admission.release_contexts WHERE authorization_id=id;
 IF FOUND THEN
  IF previous.context_digest IS DISTINCT FROM digest THEN
   RAISE EXCEPTION 'release context replay conflict' USING ERRCODE='23514'; END IF;
  RETURN id;
 END IF;
 INSERT INTO pipeline_admission.release_contexts VALUES(id,actor.scope_id,doc,expected,pin,payload_digest,digest,clock_timestamp());
 RETURN id;
END $$;

CREATE FUNCTION pipeline_admission.require_release_intent(iid UUID, rev BIGINT, current_policy BOOLEAN DEFAULT TRUE) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE ai pipeline_core.accepted_intents; i pipeline_admission.intents; r pipeline_admission.release_contexts; s pipeline_admission.scopes;
BEGIN
 SELECT * INTO ai FROM pipeline_core.accepted_intents WHERE intent_id=iid AND revision=rev;
 SELECT * INTO i FROM pipeline_admission.intents WHERE intent_id=iid AND revision=rev;
 SELECT * INTO r FROM pipeline_admission.release_contexts WHERE authorization_id=ai.artifact_authorization_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'admitted release context missing' USING ERRCODE='23514'; END IF;
 SELECT * INTO s FROM pipeline_admission.scopes WHERE scope_id=r.scope_id;
 IF r.scope_id IS DISTINCT FROM i.scope_id OR
  ROW(ai.owner_instance_id,ai.cluster_identity_id,ai.namespace) IS DISTINCT FROM ROW(s.owner_id,s.cluster_id,s.namespace) OR
  ROW(r.document->>'intent_id',r.document->>'revision',r.document->>'stream',r.document->>'request_key',r.document->>'principal',r.document->>'transport',r.document->>'name',r.document->>'container',r.document->>'payload_digest',r.document->>'artifact_digest',r.document->>'policy',r.document->>'template_hex') IS DISTINCT FROM
  ROW(ai.intent_id::TEXT,ai.revision::TEXT,i.stream,i.request_key,i.principal_ref,i.transport,ai.workload_name,ai.container_name,ai.payload_digest,ai.artifact_digest,ai.guard_policy_digest,encode(i.template,'hex')) THEN
  RAISE EXCEPTION 'admitted release context mismatch' USING ERRCODE='23514'; END IF;
 IF current_policy THEN
  PERFORM pipeline_admission.require_release_pin(r.policy_pin);
  PERFORM pipeline_admission.require_scoped_release(r.authorization_id,r.scope_id,ai.artifact_digest);
 END IF;
END $$;

CREATE FUNCTION pipeline_api.admit_released_intent(auth_id UUID, expected_head BIGINT, pin JSONB) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; r pipeline_admission.release_contexts; id UUID;
BEGIN
 actor:=pipeline_admission.actor('intake',(pin->>'scopeID')::UUID);
 SELECT * INTO r FROM pipeline_admission.release_contexts WHERE authorization_id=auth_id AND scope_id=actor.scope_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'release context missing' USING ERRCODE='23514'; END IF;
 IF r.policy_pin IS DISTINCT FROM pin THEN
  -- Time strings may use equivalent RFC3339 offsets; semantic pin comparison
  -- below is authoritative. Every other field must stay the same.
  PERFORM pipeline_admission.require_release_pin(r.policy_pin);
 END IF;
 id:=pipeline_admission.admit_intent_before_context(r.document,expected_head);
 PERFORM pipeline_admission.require_release_intent(id,(r.document->>'revision')::BIGINT);
 PERFORM pipeline_admission.require_release_pin(pin);
 RETURN id;
END $$;

CREATE FUNCTION pipeline_admission.release_record(auth_id UUID, scope UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE r pipeline_admission.release_contexts; bytes pipeline_admission.release_checks;
BEGIN
 SELECT * INTO r FROM pipeline_admission.release_contexts WHERE authorization_id=auth_id AND scope_id=scope;
 IF NOT FOUND THEN RAISE EXCEPTION 'release context missing' USING ERRCODE='23514'; END IF;
 SELECT * INTO bytes FROM pipeline_admission.release_checks WHERE authorization_id=auth_id AND scope_id=scope;
 IF NOT FOUND THEN RAISE EXCEPTION 'release frozen record missing' USING ERRCODE='23514'; END IF;
 RETURN jsonb_build_object('document',r.document,'expected',r.expected,'payload',encode(bytes.payload,'base64'),
  'envelope',encode(bytes.envelope,'base64'),'payloadDigest',r.payload_digest);
END $$;

CREATE FUNCTION pipeline_api.read_release_for_intake(auth_id UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals;
BEGIN
 actor:=pipeline_admission.actor('intake');
 RETURN pipeline_admission.release_record(auth_id,actor.scope_id);
END $$;

CREATE FUNCTION pipeline_api.read_release_for_guard(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; p pipeline_admission.plans; auth_id UUID;
BEGIN
 SELECT plan.* INTO p FROM pipeline_core.effect_attempts a JOIN pipeline_admission.effects e USING(effect_id)
  JOIN pipeline_admission.plans plan USING(plan_id) WHERE a.attempt_id=aid;
 actor:=pipeline_admission.actor('guard',p.scope_id);
 -- Projection checks structure without pre-taking trust/key locks. The final
 -- Allow keeps 012's binding -> trust/key order, then rechecks all current pins.
 PERFORM pipeline_admission.require_release_intent(p.intent_id,p.revision,FALSE);
 SELECT artifact_authorization_id INTO auth_id FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision;
 RETURN pipeline_admission.release_record(auth_id,actor.scope_id);
END $$;

CREATE FUNCTION pipeline_admission.check_guard(g pipeline_audit.guard_decisions) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE p pipeline_admission.plans;
BEGIN
 PERFORM pipeline_admission.check_guard_before_context(g);
 IF g.decision='allow' THEN
  SELECT plan.* INTO p FROM pipeline_core.effect_attempts a JOIN pipeline_admission.effects e USING(effect_id)
   JOIN pipeline_admission.plans plan USING(plan_id) WHERE a.attempt_id=g.attempt_id;
  PERFORM pipeline_admission.require_release_intent(p.intent_id,p.revision);
 END IF;
END $$;

CREATE FUNCTION pipeline_api.record_released_guard(aid UUID, oid UUID, gid UUID, reason TEXT, ttl_ms INTEGER, pin JSONB) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE result UUID;
BEGIN
 PERFORM pipeline_admission.actor('guard',(pin->>'scopeID')::UUID);
 result:=pipeline_admission.record_guard_before_context(aid,oid,gid,'allow',reason,ttl_ms);
 -- The old stable-ID replay branch returns history; re-run current checks here.
 PERFORM pipeline_admission.check_guard(g) FROM pipeline_audit.guard_decisions g WHERE guard_decision_id=result;
 PERFORM pipeline_admission.require_release_pin(pin);
 RETURN result;
END $$;

CREATE FUNCTION pipeline_api.record_admitted_guard(aid UUID, oid UUID, gid UUID, verdict TEXT, reason TEXT, ttl_ms INTEGER) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF verdict IS NULL OR verdict NOT IN ('deny','noop') THEN
  RAISE EXCEPTION 'contextual release Guard API required for Allow' USING ERRCODE='42501'; END IF;
 RETURN pipeline_admission.record_guard_before_context(aid,oid,gid,verdict,reason,ttl_ms);
END $$;

DO $$ DECLARE obj RECORD; grant_row RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure::TEXT signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE (n.nspname='pipeline_admission' AND p.proname IN ('release_policy','require_release_pin','check_release_document','record_release_before_context','admit_intent_before_context','record_guard_before_context','check_guard_before_context','require_release_intent','release_record','check_guard')) OR
  (n.nspname='pipeline_api' AND p.proname IN ('release_admission_policy','record_contextual_release','admit_released_intent','read_release_for_intake','read_release_for_guard','record_released_guard','record_admitted_guard')) LOOP
  EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
  FOR grant_row IN SELECT acl.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
   WHERE p.oid=obj.oid AND acl.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN grant_row.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(grant_row.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass::TEXT signature FROM pg_class c WHERE c.oid IN
  ('pipeline_admission.release_domains'::regclass,'pipeline_admission.release_contexts'::regclass) LOOP
  EXECUTE format('ALTER TABLE %s OWNER TO pipeline_owner',obj.signature);
  FOR grant_row IN SELECT acl.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) acl
   WHERE c.oid=obj.oid AND acl.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.signature,CASE WHEN grant_row.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(grant_row.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.release_admission_policy(TEXT) TO pipeline_authorizer,pipeline_intake,pipeline_guard;
GRANT EXECUTE ON FUNCTION pipeline_api.record_contextual_release(JSONB,JSONB,BYTEA,BYTEA,TEXT,JSONB,TIMESTAMPTZ) TO pipeline_authorizer;
GRANT EXECUTE ON FUNCTION pipeline_api.admit_released_intent(UUID,BIGINT,JSONB),pipeline_api.read_release_for_intake(UUID) TO pipeline_intake;
GRANT EXECUTE ON FUNCTION pipeline_api.read_release_for_guard(UUID),pipeline_api.record_released_guard(UUID,UUID,UUID,TEXT,INTEGER,JSONB),
 pipeline_api.record_admitted_guard(UUID,UUID,UUID,TEXT,TEXT,INTEGER) TO pipeline_guard;
COMMENT ON TABLE pipeline_admission.release_domains IS 'Operator-only registration of external store/domain/spec policy per scope. A DB mirror is not a trust anchor or a clone/restore fence.';
COMMENT ON TABLE pipeline_admission.release_contexts IS 'Authorizer append-only full intent and expected context bound to frozen release bytes and policy provenance. No runtime direct writes. This record is not DSSE verification or a reusable mutation capability.';
COMMENT ON FUNCTION pipeline_api.record_contextual_release(JSONB,JSONB,BYTEA,BYTEA,TEXT,JSONB,TIMESTAMPTZ) IS 'Separate Authorizer transaction saves verified bytes and complete independent intake context, rechecking current DB pins and signed expiry. No SQL cryptographic verification. Stable-ID conflict rolls back all evidence/check rows.';
COMMENT ON FUNCTION pipeline_api.admit_released_intent(UUID,BIGINT,JSONB) IS 'Intake consumes exactly the frozen Authorizer document, preserving locked head/replay semantics and requiring current pins even on replay. No replacement document parameter; failure rolls back head/events/acceptance.';
COMMENT ON FUNCTION pipeline_api.record_released_guard(UUID,UUID,UUID,TEXT,INTEGER,JSONB) IS 'Go Guard re-verifies exact saved bytes before this SQL Allow gateway. Repeats current context/pins and existing plan/binding/session/observation gates, including stable-ID replay. SQL metadata alone is not Executor PEP verification.';
COMMENT ON FUNCTION pipeline_admission.check_guard(pipeline_audit.guard_decisions) IS 'Private 012 Guard wrapper: Allow also requires immutable complete admitted release context under current pins at record/reserve/marker. Typed Deny/NoOp retain their existing refusal path under expiry/lockdown.';
COMMENT ON FUNCTION pipeline_api.release_admission_policy(TEXT) IS 'Scoped authorizer/intake/guard read projection authenticated by SESSION_USER and OID. Returns registry metadata and never public/private key bytes; external policy remains the trust anchor.';
COMMENT ON FUNCTION pipeline_api.read_release_for_intake(UUID) IS 'Intake-only exact frozen bytes and independent context in its registered scope. Does not create acceptance or assert a signature status; Go verifies before admission.';
COMMENT ON FUNCTION pipeline_api.read_release_for_guard(UUID) IS 'Guard-only structural projection for one admitted Attempt. Takes no premature trust/key locks; Go verifies saved bytes before final Allow repeats current pins with the established binding lock order.';
COMMENT ON FUNCTION pipeline_api.record_admitted_guard(UUID,UUID,UUID,TEXT,TEXT,INTEGER) IS 'Compatibility entry for typed Deny/NoOp only. Allow requires context-preserving Go/SQL gateway; refusal records remain available under release expiry.';
COMMIT;
