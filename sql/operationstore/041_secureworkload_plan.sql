-- One scoped planner can wait for CR admission and prepare its draft. Do not
-- grant this LOGIN the generic pipeline_planner inventory or sealing rights.
BEGIN;
CREATE ROLE pipeline_secureworkload_planner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_secureworkload_planner;
SET LOCAL ROLE pipeline_owner;

CREATE FUNCTION pipeline_api.prepare_secureworkload_plan(store_id uuid, scope uuid, iid uuid, rev bigint,
    auth_id uuid, envelope_digest text, pid uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
    actor pipeline_admission.principals;
    binding pipeline_admission.secureworkload_intakes;
    op uuid;
BEGIN
    IF pg_is_in_recovery() OR current_setting('transaction_read_only') <> 'off' OR current_setting('synchronous_commit') = 'off' THEN
        RAISE EXCEPTION 'planning requires durable writable primary' USING ERRCODE='25000';
    END IF;
    actor := pipeline_admission.actor('planner',scope);
    IF scope IS DISTINCT FROM actor.scope_id OR NOT EXISTS (
        SELECT FROM pipeline_core.store_metadata WHERE singleton_id AND store_uuid=store_id) THEN
        RAISE EXCEPTION 'planner store or scope mismatch' USING ERRCODE='42501';
    END IF;
    IF iid IS NULL OR rev IS NULL OR rev<1 OR auth_id IS NULL OR pid IS NULL
       OR envelope_digest IS NULL OR envelope_digest !~ '^sha256:[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'invalid plan registration' USING ERRCODE='22023';
    END IF;
    -- Nothing in this scope is visible until the entire admission commits.
    IF NOT EXISTS (SELECT FROM pipeline_admission.intents
                   WHERE scope_id=actor.scope_id AND intent_id=iid AND revision=rev) THEN
        RETURN jsonb_build_object('Pending',true);
    END IF;
    -- Serialize all preparers, including the generic API, on the stream head.
    PERFORM pipeline_admission.lock_head(iid,rev);
    SELECT * INTO binding FROM pipeline_admission.secureworkload_intakes
        WHERE scope_id=actor.scope_id AND intent_id=iid AND revision=rev
          AND authorization_id=auth_id AND release_envelope_digest=envelope_digest;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no matching SecureWorkload admission' USING ERRCODE='23514';
    END IF;
    PERFORM pipeline_admission.require_release_intent(iid,rev);
    IF EXISTS (SELECT FROM pipeline_admission.plans WHERE intent_id=iid AND revision=rev AND plan_id<>pid) THEN
        RAISE EXCEPTION 'another plan already registered' USING ERRCODE='23514';
    END IF;
    op := pipeline_api.prepare_admitted_plan(iid,rev,pid);
    IF NOT EXISTS (SELECT FROM pipeline_core.operations WHERE operation_id=op AND state='active' FOR UPDATE)
       OR EXISTS (SELECT FROM pipeline_admission.operation_closures WHERE operation_id=op) THEN
        RAISE EXCEPTION 'operation no longer active' USING ERRCODE='23514';
    END IF;
    RETURN jsonb_build_object('Request',jsonb_build_object(
        'StoreID',store_id,'ScopeID',binding.scope_id,'IntentID',binding.intent_id,'Revision',binding.revision,
        'AuthorizationID',binding.authorization_id,'ReleaseEnvelopeDigest',binding.release_envelope_digest,'PlanID',pid),
        'OperationID',op,'UID',binding.cr_uid,'Generation',binding.first_generation);
END $$;

-- Remove any site default ACLs along with the default PUBLIC execution grant.
DO $$ DECLARE entry record; fn regprocedure :=
    'pipeline_api.prepare_secureworkload_plan(uuid,uuid,uuid,bigint,uuid,text,uuid)'::regprocedure;
BEGIN
    FOR entry IN SELECT DISTINCT a.grantee FROM pg_proc p,
        LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
        WHERE p.oid=fn AND a.grantee<>p.proowner
    LOOP
        EXECUTE 'REVOKE ALL ON FUNCTION '||fn::text||' FROM '||
            CASE WHEN entry.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(entry.grantee)) END||' CASCADE';
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.prepare_secureworkload_plan(uuid,uuid,uuid,bigint,uuid,text,uuid)
    TO pipeline_secureworkload_planner;
COMMENT ON FUNCTION pipeline_api.prepare_secureworkload_plan(uuid,uuid,uuid,bigint,uuid,text,uuid) IS
    'Scoped planner only. Wait for first CR admission, then prepare or recover one active operation under the current release. Conflicts abort. No inventory, preflight or execution rights.';
COMMIT;
