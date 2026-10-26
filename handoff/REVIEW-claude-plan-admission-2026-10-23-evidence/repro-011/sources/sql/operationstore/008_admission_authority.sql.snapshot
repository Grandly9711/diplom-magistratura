-- AD-01/AD-02: capability-separated verification records and platform fencing.
-- Historical metadata profile only. SQL never verifies DSSE/signatures; an
-- Authorizer records an external verifier's result against operator-pinned
-- release_authority metadata. The independent use-site verifier remains TARGET.
BEGIN;
DO $$ BEGIN
    IF to_regprocedure('pipeline_api.record_admitted_guard(uuid,uuid,uuid,text,text,integer)') IS NULL THEN
        RAISE EXCEPTION 'authority requires admission 007' USING ERRCODE='23514'; END IF;
END $$;
LOCK TABLE pipeline_core.executor_fence,pipeline_core.executor_epochs,
    pipeline_security.artifact_authorizations,pipeline_security.artifact_signature_evidence,
    pipeline_security.artifact_authorization_signatures,pipeline_audit.evidence_objects
    IN SHARE ROW EXCLUSIVE MODE;
ALTER TABLE pipeline_admission.principals DROP CONSTRAINT principals_purpose_check;
ALTER TABLE pipeline_admission.principals ADD CONSTRAINT principals_purpose_check
    CHECK(purpose IN ('intake','planner','worker','observer','guard','authorizer','coordinator'));
DO $$ DECLARE role_name TEXT; BEGIN
    FOREACH role_name IN ARRAY ARRAY['pipeline_authorizer','pipeline_coordinator'] LOOP
        IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=role_name) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',role_name);
        END IF;
        IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=role_name AND
            (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)) OR
           EXISTS(SELECT 1 FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=role_name)) THEN
            RAISE EXCEPTION 'unsafe preexisting authority role' USING ERRCODE='23514'; END IF;
        EXECUTE format('GRANT USAGE ON SCHEMA pipeline_api TO %I',role_name);
    END LOOP;
END $$;

-- This is a database mirror of a separately pinned bundle, not a root of trust.
-- The first narrow profile supports a policy with exactly one release signer.
CREATE TABLE pipeline_admission.release_roots(
    scope_id UUID PRIMARY KEY REFERENCES pipeline_admission.scopes,
    purpose TEXT NOT NULL CHECK(purpose='release_authority'),
    bundle_version BIGINT NOT NULL CHECK(bundle_version>0), bundle_digest TEXT NOT NULL CHECK(bundle_digest<>''),
    signer_id UUID NOT NULL REFERENCES pipeline_security.signer_identities,
    policy_id UUID NOT NULL, policy_version BIGINT NOT NULL,
    FOREIGN KEY(policy_id,policy_version) REFERENCES pipeline_security.trust_policy_versions
);
CREATE TABLE pipeline_admission.release_checks(
    authorization_id UUID PRIMARY KEY REFERENCES pipeline_security.artifact_authorizations,
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes, login NAME NOT NULL,
    bundle_version BIGINT NOT NULL, bundle_digest TEXT NOT NULL,
    envelope BYTEA NOT NULL, payload BYTEA NOT NULL,
    request_digest TEXT NOT NULL, recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE pipeline_admission.coordinator_events(
    command_id UUID PRIMARY KEY, scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
    login NAME NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('advance','renew')),
    request_digest TEXT NOT NULL, epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs,
    lease_expires_at TIMESTAMPTZ NOT NULL, recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER release_checks_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.release_checks
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();
CREATE TRIGGER coordinator_events_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.coordinator_events
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_api.record_release_authorization(id UUID, artifact TEXT, envelope BYTEA,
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
    -- Serialize stable-ID retries across connections without minting another authorization.
    PERFORM 1 FROM pipeline_admission.scopes WHERE scope_id=a.scope_id FOR UPDATE;
    SELECT * INTO old FROM pipeline_admission.release_checks WHERE authorization_id=id;
    IF FOUND THEN
        IF ROW(old.scope_id,old.login,old.request_digest) IS DISTINCT FROM ROW(a.scope_id,SESSION_USER,request) THEN
            RAISE EXCEPTION 'release verification replay conflict' USING ERRCODE='23514'; END IF;
        RETURN id; -- Historical result; expiry/current trust are still checked by consumers.
    END IF;
    SELECT * INTO root FROM pipeline_admission.release_roots WHERE scope_id=a.scope_id FOR SHARE;
    IF NOT FOUND OR root.purpose<>'release_authority' OR
       ROW(root.bundle_version,root.bundle_digest) IS DISTINCT FROM ROW($5,$6) THEN
        RAISE EXCEPTION 'release authority pin mismatch' USING ERRCODE='23514'; END IF;
    SELECT * INTO trust FROM pipeline_security.trust_state WHERE singleton_id FOR SHARE;
    SELECT * INTO policy FROM pipeline_security.trust_policy_versions
      WHERE trust_policy_id=root.policy_id AND version=root.policy_version FOR SHARE;
    SELECT * INTO signer FROM pipeline_security.signer_identities WHERE signer_id=root.signer_id FOR SHARE;
    IF trust.emergency_lockdown OR policy.trust_epoch IS DISTINCT FROM trust.current_epoch OR
       policy.status IS DISTINCT FROM 'active' OR policy.required_signatures IS DISTINCT FROM 1 OR
       policy.effective_at>clock_timestamp() OR signer.status IS DISTINCT FROM 'active' OR
       (signer.not_before IS NOT NULL AND signer.not_before>clock_timestamp()) OR
       (signer.not_after IS NOT NULL AND signer.not_after<not_after) OR
       not_after<=clock_timestamp() OR not_after>clock_timestamp()+interval '10 minutes' THEN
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

CREATE FUNCTION pipeline_api.manage_admission_epoch(command UUID, expected BIGINT, kind TEXT,
    holder TEXT, ttl_ms INTEGER) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE a pipeline_admission.principals; old pipeline_admission.coordinator_events;
    live pipeline_core.executor_epochs; current BIGINT; new_epoch BIGINT; until TIMESTAMPTZ; request TEXT;
BEGIN
    a:=pipeline_admission.actor('coordinator');
    IF command IS NULL OR expected IS NULL OR expected<1 OR kind IS NULL OR kind NOT IN ('advance','renew') OR
       holder IS NULL OR btrim(holder)='' OR ttl_ms IS NULL OR ttl_ms<1 OR ttl_ms>600000 THEN
        RAISE EXCEPTION 'invalid coordinator command' USING ERRCODE='22023'; END IF;
    request:=pipeline_admission.digest('aprime/epoch-command/v1',ARRAY[expected::TEXT,kind,holder,ttl_ms::TEXT]);
    SELECT current_epoch INTO current FROM pipeline_core.executor_fence WHERE singleton_id FOR UPDATE;
    SELECT * INTO old FROM pipeline_admission.coordinator_events WHERE command_id=command;
    IF FOUND THEN
        IF ROW(old.scope_id,old.login,old.request_digest) IS DISTINCT FROM ROW(a.scope_id,SESSION_USER,request) THEN
            RAISE EXCEPTION 'coordinator command replay conflict' USING ERRCODE='23514'; END IF;
        RETURN old.epoch; -- Does not extend its recorded lease on replay.
    END IF;
    IF current IS DISTINCT FROM expected THEN RAISE EXCEPTION 'coordinator fence conflict' USING ERRCODE='40001'; END IF;
    SELECT * INTO live FROM pipeline_core.executor_epochs WHERE epoch=current FOR UPDATE;
    until:=clock_timestamp()+make_interval(secs=>ttl_ms/1000.0);
    IF kind='advance' THEN
        INSERT INTO pipeline_core.executor_epochs(holder_id,lease_expires_at,state)
          VALUES(holder,until,'active') RETURNING epoch INTO new_epoch;
        UPDATE pipeline_core.executor_epochs SET state='superseded',released_at=clock_timestamp() WHERE epoch=current;
        UPDATE pipeline_core.executor_fence SET current_epoch=new_epoch,updated_at=clock_timestamp() WHERE singleton_id;
    ELSE
        IF live.state<>'active' OR live.lease_expires_at<=clock_timestamp() OR live.holder_id IS DISTINCT FROM holder THEN
            RAISE EXCEPTION 'coordinator lease is not renewable' USING ERRCODE='23514'; END IF;
        new_epoch:=current;
        UPDATE pipeline_core.executor_epochs SET lease_expires_at=greatest(lease_expires_at,until) WHERE epoch=current;
    END IF;
    INSERT INTO pipeline_admission.coordinator_events(command_id,scope_id,login,kind,request_digest,epoch,lease_expires_at)
      SELECT command,a.scope_id,SESSION_USER,$3,request,new_epoch,lease_expires_at FROM pipeline_core.executor_epochs WHERE epoch=new_epoch;
    RETURN new_epoch;
END $$;

-- Coordinator rotation/renewal and a validated marker serialize on fence/epoch.
-- This is still the historical global fence, not a scoped production lease.
CREATE OR REPLACE FUNCTION pipeline_admission.check_session(sid UUID, iid UUID, rev BIGINT, capability TEXT)
RETURNS pipeline_core.kube_sessions LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE session pipeline_core.kube_sessions; current BIGINT;
BEGIN
    SELECT current_epoch INTO current FROM pipeline_core.executor_fence WHERE singleton_id FOR SHARE;
    PERFORM 1 FROM pipeline_core.executor_epochs WHERE epoch=current FOR SHARE;
    SELECT ks.* INTO session FROM pipeline_core.kube_sessions ks
      JOIN pipeline_admission.sessions s ON s.session_id=ks.kube_session_id
      JOIN pipeline_admission.intents i ON i.scope_id=s.scope_id AND i.intent_id=iid AND i.revision=rev
      JOIN pipeline_core.accepted_intents ai USING(intent_id,revision)
      JOIN pipeline_core.controller_runs r ON r.run_id=ks.run_id
      JOIN pipeline_core.executor_fence fence ON fence.singleton_id
      JOIN pipeline_core.executor_epochs epoch ON epoch.epoch=fence.current_epoch
     WHERE ks.kube_session_id=sid AND ks.capability=$4 AND ks.cluster_identity_id=ai.cluster_identity_id
       AND r.owner_instance_id=ai.owner_instance_id AND r.state='ready'
       AND r.executor_epoch=fence.current_epoch AND epoch.state='active' AND epoch.lease_expires_at>clock_timestamp()
       AND ks.valid_until>clock_timestamp();
    IF NOT FOUND THEN RAISE EXCEPTION 'session capability, owner or lifetime mismatch' USING ERRCODE='23514'; END IF;
    RETURN session;
END $$;

-- Revoke effective legacy runtime paths, including PUBLIC and named defaults.
DO $$ DECLARE role_name TEXT; obj RECORD; BEGIN
    FOR obj IN SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE c.relkind='r' AND (n.nspname='pipeline_security' OR
        (n.nspname='pipeline_core' AND c.relname IN ('executor_epochs','executor_fence')) OR
        (n.nspname='pipeline_audit' AND c.relname='evidence_objects') OR
        (n.nspname='pipeline_admission' AND c.relname IN ('release_roots','release_checks','coordinator_events'))) LOOP
        IF obj.nspname='pipeline_admission' THEN
            EXECUTE format('ALTER TABLE %I.%I OWNER TO pipeline_owner',obj.nspname,obj.relname); END IF;
        FOREACH role_name IN ARRAY ARRAY['PUBLIC','pipeline_writer','pipeline_controller','pipeline_executor',
          'pipeline_witness','pipeline_reader','pipeline_auditor','pipeline_backup','pipeline_incident_responder',
          'pipeline_intake','pipeline_planner','pipeline_observer','pipeline_guard','pipeline_authorizer','pipeline_coordinator'] LOOP
            EXECUTE format('REVOKE INSERT,UPDATE,DELETE,TRUNCATE ON %I.%I FROM %s',obj.nspname,obj.relname,
              CASE WHEN role_name='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(role_name) END);
        END LOOP;
        IF obj.nspname='pipeline_admission' THEN
            EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM PUBLIC,pipeline_writer,pipeline_controller,pipeline_executor,
                pipeline_witness,pipeline_reader,pipeline_auditor,pipeline_backup,pipeline_incident_responder,
                pipeline_intake,pipeline_planner,pipeline_observer,pipeline_guard,pipeline_authorizer,pipeline_coordinator',obj.nspname,obj.relname);
        END IF;
    END LOOP;
    FOREACH role_name IN ARRAY ARRAY['PUBLIC','pipeline_writer','pipeline_controller','pipeline_executor',
      'pipeline_witness','pipeline_reader','pipeline_auditor','pipeline_backup','pipeline_incident_responder',
      'pipeline_intake','pipeline_planner','pipeline_observer','pipeline_guard','pipeline_authorizer','pipeline_coordinator'] LOOP
        EXECUTE format('REVOKE ALL ON SEQUENCE pipeline_core.executor_epochs_epoch_seq FROM %s',
            CASE WHEN role_name='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(role_name) END);
    END LOOP;
END $$;
ALTER FUNCTION pipeline_api.record_release_authorization(UUID,TEXT,BYTEA,BYTEA,BIGINT,TEXT,TIMESTAMPTZ) OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) OWNER TO pipeline_owner;
REVOKE ALL ON FUNCTION pipeline_api.record_release_authorization(UUID,TEXT,BYTEA,BYTEA,BIGINT,TEXT,TIMESTAMPTZ),
    pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) FROM PUBLIC,pipeline_writer,pipeline_controller,
    pipeline_executor,pipeline_witness,pipeline_reader,pipeline_auditor,pipeline_backup,pipeline_incident_responder,
    pipeline_intake,pipeline_planner,pipeline_observer,pipeline_guard,pipeline_authorizer,pipeline_coordinator;
GRANT EXECUTE ON FUNCTION pipeline_api.record_release_authorization(UUID,TEXT,BYTEA,BYTEA,BIGINT,TEXT,TIMESTAMPTZ)
    TO pipeline_authorizer;
GRANT EXECUTE ON FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) TO pipeline_coordinator;
COMMENT ON TABLE pipeline_admission.release_roots IS
'Operator-only mirror of an externally pinned release_authority bundle and single-signer policy per scope. Not a cryptographic trust anchor; no runtime writes. External DSSE verification and use-site checks remain mandatory.';
COMMENT ON TABLE pipeline_admission.release_checks IS
'Immutable Authorizer verification metadata and exact externally verified envelope/payload bytes. Atomic with artifact authorization/signature rows. SQL validates pin/trust/lifetime relationships, never verifies the DSSE or its JSON meaning.';
COMMENT ON TABLE pipeline_admission.coordinator_events IS
'Coordinator-only stable command results for the historical global fence. Replay returns the original result without extending a lease. Scoped production claims and leases are a separate boundary.';
COMMENT ON FUNCTION pipeline_api.record_release_authorization(UUID,TEXT,BYTEA,BYTEA,BIGINT,TEXT,TIMESTAMPTZ) IS
'Separate scoped Authorizer records an external verifier result using the current operator-pinned release_authority bundle, active single signer/policy and bounded validity. Worker cannot mint records. Exact retries read history; conflicts/errors publish no partial evidence or authorization. This SQL metadata is not DSSE cryptography.';
COMMENT ON FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) IS
'Coordinator-only CAS advance/renew of historical global epoch and server-timed bounded lease. Locks fence then epoch; atomic stable command receipt, no auto-retry. Wrong principal/purpose denied, stale CAS conflicts, replay does not renew. Not a worker-scoped production lease or Kubernetes fencing token.';
COMMIT;
