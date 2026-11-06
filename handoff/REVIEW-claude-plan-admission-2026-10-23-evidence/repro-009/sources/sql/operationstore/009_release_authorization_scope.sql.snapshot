-- AU-01/AU-02: a verification record must belong to the consuming scope/pin.
-- Single-signer historical metadata, not an implementation of Go DSSE checks.
BEGIN;
DO $$ BEGIN
    IF to_regprocedure('pipeline_api.record_release_authorization(uuid,text,bytea,bytea,bigint,text,timestamptz)') IS NULL THEN
        RAISE EXCEPTION 'release scope requires authority 008' USING ERRCODE='23514'; END IF;
END $$;
LOCK TABLE pipeline_admission.intents,pipeline_admission.plans,pipeline_core.accepted_intents
    IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS(SELECT 1 FROM pipeline_admission.intents) THEN
        RAISE EXCEPTION 'release scope requires no admitted intents' USING ERRCODE='23514'; END IF;
END $$;

CREATE FUNCTION pipeline_admission.require_scoped_release(id UUID, scope UUID, artifact TEXT) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE root pipeline_admission.release_roots; checked pipeline_admission.release_checks;
    approval pipeline_security.artifact_authorizations; trust pipeline_security.trust_state;
    signer pipeline_security.signer_identities; policy pipeline_security.trust_policy_versions;
BEGIN
    SELECT * INTO trust FROM pipeline_security.trust_state WHERE singleton_id FOR SHARE;
    SELECT * INTO root FROM pipeline_admission.release_roots WHERE scope_id=scope FOR SHARE;
    IF NOT FOUND OR root.purpose<>'release_authority' THEN
        RAISE EXCEPTION 'release authority root missing' USING ERRCODE='23514'; END IF;
    SELECT * INTO checked FROM pipeline_admission.release_checks WHERE authorization_id=id;
    IF NOT FOUND THEN RAISE EXCEPTION 'release verification missing' USING ERRCODE='23514'; END IF;
    IF checked.scope_id IS DISTINCT FROM scope THEN
        RAISE EXCEPTION 'release verification scope mismatch' USING ERRCODE='23514'; END IF;
    IF ROW(checked.bundle_version,checked.bundle_digest) IS DISTINCT FROM ROW(root.bundle_version,root.bundle_digest) THEN
        RAISE EXCEPTION 'release verification pin is not current' USING ERRCODE='23514'; END IF;
    SELECT * INTO approval FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id=id;
    SELECT * INTO policy FROM pipeline_security.trust_policy_versions
      WHERE trust_policy_id=root.policy_id AND version=root.policy_version FOR SHARE;
    SELECT * INTO signer FROM pipeline_security.signer_identities WHERE signer_id=root.signer_id FOR SHARE;
    IF trust.emergency_lockdown OR approval.artifact_digest IS DISTINCT FROM artifact OR
       approval.verdict IS DISTINCT FROM 'allow' OR approval.trust_epoch IS DISTINCT FROM trust.current_epoch OR
       approval.valid_until<=clock_timestamp() OR policy.status IS DISTINCT FROM 'active' OR
       policy.trust_epoch IS DISTINCT FROM trust.current_epoch OR policy.effective_at>clock_timestamp() OR
       ROW(approval.trust_policy_id,approval.trust_policy_version)
           IS DISTINCT FROM ROW(root.policy_id,root.policy_version) OR
       signer.status IS DISTINCT FROM 'active' OR (signer.not_before IS NOT NULL AND signer.not_before>clock_timestamp()) OR
       (signer.not_after IS NOT NULL AND signer.not_after<approval.valid_until) OR
       NOT EXISTS(SELECT 1 FROM pipeline_security.artifact_authorization_signatures link
         JOIN pipeline_security.artifact_signature_evidence s USING(signature_evidence_id)
         WHERE link.artifact_authorization_id=id AND s.signer_id=root.signer_id AND s.artifact_digest=artifact
           AND s.signature_bundle_digest='sha256:'||encode(sha256(checked.envelope),'hex')) THEN
        RAISE EXCEPTION 'scoped release authorization is not current' USING ERRCODE='23514'; END IF;
END $$;

CREATE FUNCTION pipeline_admission.require_intent_release_scope() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE scope UUID;
BEGIN
    SELECT scope_id INTO scope FROM pipeline_admission.scopes WHERE owner_id=NEW.owner_instance_id
      AND cluster_id=NEW.cluster_identity_id AND namespace=NEW.namespace;
    IF scope IS NULL THEN RAISE EXCEPTION 'intent scope is not registered' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.require_scoped_release(NEW.artifact_authorization_id,scope,NEW.artifact_digest);
    RETURN NEW;
END $$;
CREATE TRIGGER admission_intent_release_scope BEFORE INSERT ON pipeline_core.accepted_intents
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.require_intent_release_scope();

ALTER FUNCTION pipeline_admission.check_guard(pipeline_audit.guard_decisions) RENAME TO check_guard_before_release_scope;
CREATE FUNCTION pipeline_admission.check_guard(g pipeline_audit.guard_decisions) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE scope UUID; artifact TEXT;
BEGIN
    -- Keep the existing typed binding diagnostics and evidence/trust lock order.
    PERFORM pipeline_admission.check_guard_before_release_scope(g);
    SELECT p.scope_id,i.artifact_digest INTO scope,artifact FROM pipeline_core.effect_attempts a
      JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id)
      JOIN pipeline_core.accepted_intents i ON i.intent_id=p.intent_id AND i.revision=p.revision
      WHERE a.attempt_id=g.attempt_id;
    PERFORM pipeline_admission.require_scoped_release(g.artifact_authorization_id,scope,artifact);
END $$;

CREATE OR REPLACE FUNCTION pipeline_api.record_release_authorization(id UUID, artifact TEXT, envelope BYTEA,
    payload BYTEA, bundle_version BIGINT, bundle_digest TEXT, not_after TIMESTAMPTZ) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE a pipeline_admission.principals; root pipeline_admission.release_roots;
    old pipeline_admission.release_checks; policy pipeline_security.trust_policy_versions;
    signer pipeline_security.signer_identities; trust pipeline_security.trust_state;
    request TEXT; envelope_hash TEXT; eid UUID; signature_id UUID:=gen_random_uuid();
BEGIN
    a:=pipeline_admission.actor('authorizer');
    IF id IS NULL OR artifact IS NULL OR btrim(artifact)='' OR envelope IS NULL OR payload IS NULL OR
       octet_length(envelope) NOT BETWEEN 1 AND 1048576 OR octet_length(payload) NOT BETWEEN 1 AND 1048576 OR
       bundle_version IS NULL OR bundle_digest IS NULL OR not_after IS NULL THEN
        RAISE EXCEPTION 'invalid release verification record' USING ERRCODE='22023'; END IF;
    envelope_hash:='sha256:'||encode(sha256(envelope),'hex');
    request:=pipeline_admission.digest('aprime/release-check/v1',ARRAY[a.scope_id::TEXT,artifact,envelope_hash,
        encode(sha256(payload),'hex'),bundle_version::TEXT,bundle_digest,extract(epoch FROM not_after)::TEXT]);
    -- Serialize stable-ID retries across connections without minting another approval.
    PERFORM 1 FROM pipeline_admission.scopes WHERE scope_id=a.scope_id FOR UPDATE;
    SELECT * INTO old FROM pipeline_admission.release_checks WHERE authorization_id=id;
    IF FOUND THEN
        IF ROW(old.scope_id,old.login,old.request_digest) IS DISTINCT FROM ROW(a.scope_id,SESSION_USER,request) THEN
            RAISE EXCEPTION 'release verification replay conflict' USING ERRCODE='23514'; END IF;
        RETURN id; -- Historical result; expiry/current trust are still checked by consumers.
    END IF;
    SELECT * INTO trust FROM pipeline_security.trust_state WHERE singleton_id FOR SHARE;
    SELECT * INTO root FROM pipeline_admission.release_roots WHERE scope_id=a.scope_id FOR SHARE;
    IF NOT FOUND OR root.purpose<>'release_authority' OR
       ROW(root.bundle_version,root.bundle_digest) IS DISTINCT FROM ROW($5,$6) THEN
        RAISE EXCEPTION 'release authority pin mismatch' USING ERRCODE='23514'; END IF;
    SELECT * INTO policy FROM pipeline_security.trust_policy_versions
      WHERE trust_policy_id=root.policy_id AND version=root.policy_version FOR SHARE;
    SELECT * INTO signer FROM pipeline_security.signer_identities WHERE signer_id=root.signer_id FOR SHARE;
    IF trust.emergency_lockdown OR policy.trust_epoch IS DISTINCT FROM trust.current_epoch OR
       policy.status IS DISTINCT FROM 'active' OR policy.required_signatures IS DISTINCT FROM 1 OR
       policy.effective_at>clock_timestamp() OR signer.status IS DISTINCT FROM 'active' OR
       (signer.not_before IS NOT NULL AND signer.not_before>clock_timestamp()) OR
       (signer.not_after IS NOT NULL AND signer.not_after<not_after) OR
       not_after<=clock_timestamp() THEN
        RAISE EXCEPTION 'release verification trust or lifetime mismatch' USING ERRCODE='23514'; END IF;
    INSERT INTO pipeline_audit.evidence_objects(evidence_id,evidence_kind,schema_version,content_digest,storage_ref)
      VALUES(gen_random_uuid(),'artifact_verification','admission-authority-v1',envelope_hash,'stored:release-check')
      ON CONFLICT(schema_version,content_digest) DO NOTHING;
    SELECT evidence_id INTO eid FROM pipeline_audit.evidence_objects
      WHERE schema_version='admission-authority-v1' AND content_digest=envelope_hash AND evidence_kind='artifact_verification';
    IF eid IS NULL THEN RAISE EXCEPTION 'release evidence identity conflict' USING ERRCODE='23514'; END IF;
    INSERT INTO pipeline_security.artifact_signature_evidence(signature_evidence_id,artifact_digest,signer_id,
        signature_bundle_digest,evidence_id)
      VALUES(signature_id,artifact,signer.signer_id,envelope_hash,eid);
    INSERT INTO pipeline_security.artifact_authorizations(artifact_authorization_id,artifact_digest,trust_policy_id,
        trust_policy_version,trust_epoch,signer_set_digest,signature_count,required_signature_count,verdict,
        reason_code,evidence_id,authorized_at,valid_until,authorization_digest)
      VALUES(id,artifact,policy.trust_policy_id,policy.version,trust.current_epoch,
        pipeline_admission.digest('aprime/release-signers/v1',ARRAY[signer.signer_id::TEXT]),1,1,'allow',
        'external_release_verification',eid,clock_timestamp(),not_after,request);
    INSERT INTO pipeline_security.artifact_authorization_signatures VALUES(id,signature_id,0);
    INSERT INTO pipeline_admission.release_checks(authorization_id,scope_id,login,bundle_version,bundle_digest,
        envelope,payload,request_digest) VALUES(id,a.scope_id,SESSION_USER,$5,$6,$3,$4,request);
    RETURN id;
END $$;



-- A workload coordinator registration alone is not global platform authority.
CREATE TABLE pipeline_admission.platform_coordinators(
    login NAME PRIMARY KEY REFERENCES pipeline_admission.principals(login),
    registered_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE pipeline_admission.platform_coordinators OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) RENAME TO manage_platform_epoch_v1;
CREATE FUNCTION pipeline_api.manage_admission_epoch(command UUID,expected BIGINT,kind TEXT,holder TEXT,ttl_ms INTEGER)
RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
    PERFORM pipeline_admission.actor('coordinator');
    IF NOT EXISTS(SELECT 1 FROM pipeline_admission.platform_coordinators WHERE login=SESSION_USER) THEN
        RAISE EXCEPTION 'global platform coordinator required' USING ERRCODE='42501'; END IF;
    RETURN pipeline_admission.manage_platform_epoch_v1(command,expected,kind,holder,ttl_ms);
END $$;

DO $$ DECLARE obj RECORD; BEGIN
    FOR obj IN SELECT p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
      WHERE (n.nspname='pipeline_admission' AND p.proname IN ('require_scoped_release','require_intent_release_scope',
        'check_guard_before_release_scope','check_guard','manage_platform_epoch_v1')) OR
        (n.nspname='pipeline_api' AND p.proname IN ('record_release_authorization','manage_admission_epoch')) LOOP
        EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
        EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC,pipeline_writer,pipeline_controller,pipeline_executor,
          pipeline_witness,pipeline_reader,pipeline_auditor,pipeline_backup,pipeline_incident_responder,
          pipeline_intake,pipeline_planner,pipeline_observer,pipeline_guard,pipeline_authorizer,pipeline_coordinator',obj.signature);
    END LOOP;
END $$;
REVOKE ALL ON pipeline_admission.platform_coordinators FROM PUBLIC,pipeline_writer,pipeline_controller,pipeline_executor,
    pipeline_witness,pipeline_reader,pipeline_auditor,pipeline_backup,pipeline_incident_responder,
    pipeline_intake,pipeline_planner,pipeline_observer,pipeline_guard,pipeline_authorizer,pipeline_coordinator;
-- ACL_OWNER_ONLY_BEGIN: renaming preserves direct grants; defaults can name a
-- LOGIN rather than one of the standard groups. Retain only object ownership.
DO $$ DECLARE grant_row RECORD; BEGIN
    FOR grant_row IN
      SELECT 'FUNCTION'::TEXT kind,p.oid::regprocedure::TEXT object_name,acl.grantee
        FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
        WHERE acl.grantee<>p.proowner AND
          ((n.nspname='pipeline_admission' AND p.proname IN ('require_scoped_release','require_intent_release_scope',
             'check_guard_before_release_scope','check_guard','manage_platform_epoch_v1')) OR
           (n.nspname='pipeline_api' AND p.proname IN ('record_release_authorization','manage_admission_epoch')))
      UNION ALL
      SELECT 'TABLE'::TEXT,c.oid::regclass::TEXT,acl.grantee FROM pg_class c
        CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) acl
        WHERE c.oid='pipeline_admission.platform_coordinators'::regclass AND acl.grantee<>c.relowner
    LOOP
        EXECUTE format('REVOKE ALL ON %s %s FROM %s',grant_row.kind,grant_row.object_name,
          CASE WHEN grant_row.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(grant_row.grantee)) END);
    END LOOP;
END $$;
-- ACL_OWNER_ONLY_END
GRANT EXECUTE ON FUNCTION pipeline_api.record_release_authorization(UUID,TEXT,BYTEA,BYTEA,BIGINT,TEXT,TIMESTAMPTZ) TO pipeline_authorizer;
GRANT EXECUTE ON FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) TO pipeline_coordinator;
COMMENT ON FUNCTION pipeline_admission.require_scoped_release(UUID,UUID,TEXT) IS
'Intake/Guard/use-site metadata barrier: authorization must have an immutable Authorizer check in the consuming scope under its current release_authority pin, policy, signer, trust epoch and signed notAfter. No legacy auto-qualification, JSON/DSSE verification or network authority.';
COMMENT ON FUNCTION pipeline_admission.require_intent_release_scope() IS
'BEFORE INSERT metadata check for accepted_intents: derive its registered scope from owner/cluster/namespace, require an Authorizer record valid in that scope and current pin. Failure rolls back intake/head/events; historical rows are not qualified by migration.';
COMMENT ON FUNCTION pipeline_admission.check_guard(pipeline_audit.guard_decisions) IS
'Private wrapper preserves 007 Guard checks and adds scoped current release verification on recording and reserve/marker. Evidence/trust locks precede release root/policy/signer locks. Runtime cannot call the pre-scope helper; SQL metadata is not a verified DSSE predicate.';
COMMENT ON TABLE pipeline_admission.platform_coordinators IS
'Operator-only explicit global coordinator authority. A coordinator-purpose LOGIN of one workload scope alone cannot rotate the historical global fence. Use a dedicated platform scope for these principals; per-scope production epochs remain TARGET.';
COMMENT ON FUNCTION pipeline_api.record_release_authorization(UUID,TEXT,BYTEA,BYTEA,BIGINT,TEXT,TIMESTAMPTZ) IS
'Scoped Authorizer records externally verified release metadata. Validity is the supplied signed notAfter bounded by signer validity, without an arbitrary 10-minute cache lifetime. Exact retry is historical, different record is not a way to extend a signed expiry. SQL does not verify the envelope or its predicate; Go verifier and PEP remain mandatory TARGET.';
COMMENT ON FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) IS
'Only an operator-registered global platform coordinator may call the unchanged 008 CAS advance/renew implementation. Workload scope membership alone is insufficient. Global fencing metadata only, not scoped leases or a Kubernetes permit.';
COMMIT;
