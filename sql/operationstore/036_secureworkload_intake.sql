-- Optional CR intake over the 035 store. Legacy admissions stay unbound.
-- Only the enrolled intake observes the CR. The release authenticates its
-- expected target, request and spec. The planner later assigns the operation.
BEGIN;
DO $$ BEGIN
    IF to_regclass('pipeline_admission.overlay_pod_observation_pins') IS NULL THEN
        RAISE EXCEPTION 'SecureWorkload intake requires OperationStore 035';
    END IF;
END $$;
CREATE ROLE pipeline_secureworkload_intake NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_secureworkload_intake;
SET LOCAL ROLE pipeline_owner;

CREATE TABLE pipeline_admission.secureworkload_intakes (
    intent_id uuid NOT NULL, revision bigint NOT NULL, scope_id uuid NOT NULL,
    control_domain_id text NOT NULL, client_request_id text NOT NULL,
    authorization_id uuid NOT NULL UNIQUE REFERENCES pipeline_admission.release_contexts,
    release_envelope_digest text NOT NULL, spec_digest text NOT NULL, principal text NOT NULL,
    cluster_identity text NOT NULL, namespace text NOT NULL, resource_name text NOT NULL,
    cr_uid text NOT NULL CHECK (octet_length(cr_uid) BETWEEN 1 AND 1024),
    first_generation bigint NOT NULL CHECK (first_generation > 0),
    accepted_by name NOT NULL, accepted_role_oid oid NOT NULL,
    PRIMARY KEY (intent_id, revision),
    FOREIGN KEY (intent_id, revision, scope_id) REFERENCES pipeline_admission.intents(intent_id, revision, scope_id),
    CONSTRAINT secureworkload_request_once UNIQUE (control_domain_id, client_request_id),
    CONSTRAINT secureworkload_release_once UNIQUE (control_domain_id, release_envelope_digest),
    CONSTRAINT secureworkload_generation_once UNIQUE (cluster_identity, cr_uid, first_generation)
);
CREATE TRIGGER immutable_secureworkload_intake BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.secureworkload_intakes
    FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_api.admit_secureworkload(auth_id uuid, expected_head bigint, pin jsonb, observed jsonb)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
    actor pipeline_admission.principals;
    release pipeline_admission.release_contexts;
    head pipeline_admission.heads;
    prior pipeline_admission.secureworkload_intakes;
    iid uuid; rev bigint; uid text := observed->>'uid'; gen bigint := (observed->>'generation')::bigint;
    accepted uuid;
BEGIN
    actor := pipeline_admission.actor('intake', (pin->>'scopeID')::uuid);
    SELECT * INTO release FROM pipeline_admission.release_contexts
        WHERE authorization_id=auth_id AND scope_id=actor.scope_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'release context missing in intake scope' USING ERRCODE='23514'; END IF;
    IF uid IS NULL OR octet_length(uid) NOT BETWEEN 1 AND 1024 OR uid<>btrim(uid) OR uid ~ '[[:cntrl:]]'
       OR gen IS NULL OR gen<1 OR observed IS DISTINCT FROM jsonb_build_object(
           'clusterIdentity',release.expected->'clusterIdentity','namespace',release.expected->'namespace',
           'name',release.expected->'resourceName','clientRequestID',release.expected->'clientRequestID',
           'specDigest',release.expected->'specDigest','uid',uid,'generation',gen) THEN
        RAISE EXCEPTION 'SecureWorkload observation differs from released work' USING ERRCODE='23514';
    END IF;
    iid := (release.document->>'intent_id')::uuid;
    rev := (release.document->>'revision')::bigint;
    -- 007 locks this same stream head before checking or inserting an intent.
    -- Holding it across both operations distinguishes first acceptance from
    -- an earlier legacy commit, including when a legacy caller wins the race.
    INSERT INTO pipeline_admission.heads(scope_id,stream) VALUES(actor.scope_id,release.document->>'stream')
        ON CONFLICT DO NOTHING;
    SELECT * INTO STRICT head FROM pipeline_admission.heads
        WHERE scope_id=actor.scope_id AND stream=release.document->>'stream' FOR UPDATE;
    -- Two streams may concurrently present the same physical UID. Serialize
    -- that decision per CR. Hash collisions only cause extra waiting: the
    -- predicate below compares the full identities stored by prior admissions.
    PERFORM pg_advisory_xact_lock(hashtextextended('aprime/secureworkload-intake/v1/'||
        (release.expected->>'clusterIdentity')||'/'||uid,0));
    IF EXISTS (SELECT FROM pipeline_admission.secureworkload_intakes b
        JOIN pipeline_admission.intents i USING(intent_id,revision,scope_id)
        WHERE b.cluster_identity=release.expected->>'clusterIdentity' AND b.cr_uid=uid
          AND (ROW(b.scope_id,b.resource_name,i.stream) IS DISTINCT FROM
               ROW(actor.scope_id,release.expected->>'resourceName',release.document->>'stream')
               OR b.first_generation>gen)) THEN
        RAISE EXCEPTION 'SecureWorkload stream changed or generation regressed' USING ERRCODE='23514';
    END IF;
    IF EXISTS (SELECT FROM pipeline_admission.intents WHERE intent_id=iid AND revision=rev) THEN
        SELECT * INTO prior FROM pipeline_admission.secureworkload_intakes WHERE intent_id=iid AND revision=rev;
        IF NOT FOUND OR ROW(prior.scope_id,prior.authorization_id,prior.cr_uid,prior.first_generation,head.intent_id,head.revision)
            IS DISTINCT FROM ROW(actor.scope_id,auth_id,uid,gen,iid,rev) THEN
            RAISE EXCEPTION 'SecureWorkload first admission differs or is no longer current' USING ERRCODE='23514';
        END IF;
    END IF;
    -- Perform 014's current authorization and policy checks even on replay.
    accepted := pipeline_api.admit_released_intent(auth_id,expected_head,pin);
    IF prior.intent_id IS NULL THEN
        INSERT INTO pipeline_admission.secureworkload_intakes
            (intent_id,revision,scope_id,control_domain_id,client_request_id,authorization_id,release_envelope_digest,
             spec_digest,principal,cluster_identity,namespace,resource_name,cr_uid,first_generation,accepted_by,accepted_role_oid)
        SELECT accepted,rev,actor.scope_id,release.expected->>'controlDomainID',release.expected->>'clientRequestID',
            auth_id,'sha256:'||encode(sha256(c.envelope),'hex'),release.expected->>'specDigest',release.document->>'principal',
            release.expected->>'clusterIdentity',release.expected->>'namespace',release.expected->>'resourceName',
            uid,gen,session_user,session_user::regrole::oid FROM pipeline_admission.release_checks c WHERE c.authorization_id=auth_id;
        IF NOT FOUND THEN RAISE EXCEPTION 'registered release envelope missing' USING ERRCODE='23514'; END IF;
    END IF;
    RETURN accepted;
END $$;

CREATE FUNCTION pipeline_api.read_secureworkload_operation(iid uuid, rev bigint)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; result jsonb;
BEGIN
    actor := pipeline_admission.actor('intake');
    SELECT jsonb_build_object('Target',jsonb_build_object('ClusterIdentity',b.cluster_identity,'Namespace',b.namespace,
            'Name',b.resource_name,'UID',b.cr_uid,'Generation',b.first_generation),
        'IntentID',b.intent_id,'Revision',b.revision,'PlanID',p.plan_id,'OperationID',p.operation_id,
        'ClientRequestID',b.client_request_id,'SpecDigest',b.spec_digest,'ReleaseEnvelopeDigest',b.release_envelope_digest,
        'Principal',b.principal) INTO result
    FROM pipeline_admission.secureworkload_intakes b JOIN pipeline_admission.plans p USING(intent_id,revision,scope_id)
    WHERE b.scope_id=actor.scope_id AND b.intent_id=iid AND b.revision=rev;
    IF result IS NULL THEN RAISE EXCEPTION 'no planned SecureWorkload in scope' USING ERRCODE='23514'; END IF;
    RETURN result;
END $$;

-- Clear any grants supplied by site-specific default ACLs on these new objects.
DO $$ DECLARE x record; grantee_sql text; BEGIN
    FOR x IN
        SELECT 'TABLE pipeline_admission.secureworkload_intakes' AS object_sql, a.grantee FROM pg_class c,
            LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
            WHERE c.oid='pipeline_admission.secureworkload_intakes'::regclass AND a.grantee<>c.relowner
        UNION
        SELECT 'FUNCTION '||p.oid::regprocedure::text,a.grantee FROM pg_proc p,
            LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
            WHERE p.oid IN ('pipeline_api.admit_secureworkload(uuid,bigint,jsonb,jsonb)'::regprocedure,
                'pipeline_api.read_secureworkload_operation(uuid,bigint)'::regprocedure) AND a.grantee<>p.proowner
    LOOP
        grantee_sql := CASE WHEN x.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(x.grantee)) END;
        EXECUTE 'REVOKE ALL ON '||x.object_sql||' FROM '||grantee_sql||' CASCADE';
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.admit_secureworkload(uuid,bigint,jsonb,jsonb),
    pipeline_api.read_secureworkload_operation(uuid,bigint),pipeline_api.release_admission_policy(text),
    pipeline_api.read_release_for_intake(uuid) TO pipeline_secureworkload_intake;
COMMENT ON TABLE pipeline_admission.secureworkload_intakes IS 'Append-only CR identity at first scoped release admission. Legacy receipts have no inferred CR.';
COMMENT ON FUNCTION pipeline_api.admit_secureworkload(uuid,bigint,jsonb,jsonb) IS 'Trusted CR intake only. Independent API observation and a reverified release identify one intent. Conflicting or late enrollment rolls back.';
COMMENT ON FUNCTION pipeline_api.read_secureworkload_operation(uuid,bigint) IS 'Scoped historical plan/CR association. Requires a committed plan. Grants no present trust or signed Pod outcome.';
COMMIT;
