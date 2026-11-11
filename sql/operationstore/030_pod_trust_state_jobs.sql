-- Install after 029 on the owned, quiescent OperationStore. Each enrolled
-- outbox event creates one publication job in the source transaction.
BEGIN;
DO $$
BEGIN
    IF to_regclass('pipeline_admission.pod_trust_state_outbox') IS NULL THEN
        RAISE EXCEPTION 'Pod trust state jobs require 029' USING ERRCODE = '23514';
    END IF;
END $$;

CREATE ROLE pipeline_pod_trust_state_job_worker
    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pod_trust_state_job_worker;
SET LOCAL ROLE pipeline_owner;

CREATE TABLE pipeline_admission.pod_trust_state_job_streams (
    snapshot_id UUID PRIMARY KEY REFERENCES pipeline_admission.pod_trust_state_streams
);
CREATE TABLE pipeline_admission.pod_trust_state_jobs (
    snapshot_id UUID NOT NULL REFERENCES pipeline_admission.pod_trust_state_job_streams,
    revision BIGINT NOT NULL,
    enqueued_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (snapshot_id, revision),
    FOREIGN KEY (snapshot_id, revision) REFERENCES pipeline_admission.pod_trust_state_outbox
);
CREATE TABLE pipeline_admission.pod_trust_state_job_claims (
    snapshot_id UUID NOT NULL,
    revision BIGINT NOT NULL,
    token UUID NOT NULL UNIQUE,
    claimed_by NAME NOT NULL,
    claimed_oid OID NOT NULL,
    claimed_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (snapshot_id, revision),
    FOREIGN KEY (snapshot_id, revision) REFERENCES pipeline_admission.pod_trust_state_jobs
);
CREATE TABLE pipeline_admission.pod_trust_state_job_reports (
    snapshot_id UUID NOT NULL,
    revision BIGINT NOT NULL,
    envelope_digest TEXT CHECK (envelope_digest ~ '^sha256:[0-9a-f]{64}$'),
    reported_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (snapshot_id, revision),
    FOREIGN KEY (snapshot_id, revision) REFERENCES pipeline_admission.pod_trust_state_job_claims
);

DO $$
DECLARE tab TEXT;
BEGIN
    FOREACH tab IN ARRAY ARRAY[
        'pod_trust_state_job_streams', 'pod_trust_state_jobs',
        'pod_trust_state_job_claims', 'pod_trust_state_job_reports'
    ] LOOP
        EXECUTE format(
            'CREATE TRIGGER immutable_job BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.%I
             FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row()', tab
        );
    END LOOP;
END $$;

CREATE FUNCTION pipeline_admission.enqueue_pod_trust_state_job() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    INSERT INTO pipeline_admission.pod_trust_state_jobs (snapshot_id, revision, enqueued_at)
    SELECT NEW.snapshot_id, NEW.revision, clock_timestamp()
    FROM pipeline_admission.pod_trust_state_job_streams
    WHERE snapshot_id = NEW.snapshot_id;
    RETURN NEW;
END $$;
CREATE TRIGGER enqueue_pod_trust_state_job
    AFTER INSERT ON pipeline_admission.pod_trust_state_outbox
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.enqueue_pod_trust_state_job();

CREATE FUNCTION pipeline_admission.require_pod_trust_state_job_worker(sid UUID) RETURNS OID
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE worker_oid OID;
BEGIN
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'trust state jobs require READ COMMITTED' USING ERRCODE = '22023';
    END IF;
    SELECT account.oid INTO worker_oid
    FROM pipeline_admission.pod_trust_state_job_streams enrolled
    JOIN pipeline_admission.pod_trust_state_publishers worker USING (snapshot_id)
    JOIN pg_roles account ON account.rolname = worker.login AND account.oid = worker.role_oid
    WHERE enrolled.snapshot_id = sid AND worker.login = SESSION_USER AND account.rolcanlogin
      AND NOT (account.rolsuper OR account.rolcreatedb OR account.rolcreaterole OR account.rolreplication OR account.rolbypassrls);
    IF worker_oid IS NULL
        OR NOT pg_has_role(worker_oid, 'pipeline_pod_trust_state_job_worker', 'MEMBER')
        OR NOT pg_has_role(worker_oid, 'pipeline_pod_trust_state_publisher', 'MEMBER') THEN
        RAISE EXCEPTION 'trust state job worker LOGIN/OID/stream denied' USING ERRCODE = '42501';
    END IF;
    RETURN worker_oid;
END $$;

CREATE FUNCTION pipeline_admission.pod_trust_state_job_status(sid UUID, wanted BIGINT) RETURNS JSONB
LANGUAGE sql SET search_path = pg_catalog, pg_temp AS $$
    SELECT jsonb_build_object(
        'Event', jsonb_build_object(
            'SnapshotID', event.snapshot_id, 'Revision', event.revision,
            'Epoch', event.epoch, 'Status', event.status,
            'IssuedAt', event.issued_at, 'NotAfter', event.not_after,
            'Source', jsonb_build_object(
                'Kind', event.source_kind, 'ID', event.source_id, 'Revision', event.source_revision,
                'Actor', event.actor, 'ActorOID', event.actor_oid::BIGINT,
                'RecordedAt', event.source_recorded_at
            )
        ),
        'EnqueuedAt', job.enqueued_at,
        'ClaimedAt', claim.claimed_at, 'Worker', coalesce(claim.claimed_by::TEXT, ''),
        'WorkerOID', coalesce(claim.claimed_oid::BIGINT, 0),
        'ReportedAt', report.reported_at, 'EnvelopeDigest', coalesce(report.envelope_digest, ''),
        'State', CASE
            WHEN report.envelope_digest IS NOT NULL THEN 'completed'
            WHEN report.reported_at IS NOT NULL THEN 'attention_required'
            WHEN claim.claimed_at IS NOT NULL AND clock_timestamp() >= event.not_after THEN 'attention_required'
            WHEN claim.claimed_at IS NOT NULL THEN 'claimed'
            WHEN head.blocked OR head.revision <> job.revision THEN 'superseded'
            WHEN clock_timestamp() >= event.not_after THEN 'expired'
            ELSE 'queued'
        END
    )
    FROM pipeline_admission.pod_trust_state_jobs job
    JOIN pipeline_admission.pod_trust_state_outbox event USING (snapshot_id, revision)
    LEFT JOIN pipeline_admission.pod_trust_state_job_claims claim USING (snapshot_id, revision)
    LEFT JOIN pipeline_admission.pod_trust_state_job_reports report USING (snapshot_id, revision)
    JOIN pipeline_admission.pod_trust_state_heads head USING (snapshot_id)
    WHERE job.snapshot_id = sid AND (wanted = 0 OR job.revision = wanted)
    ORDER BY job.revision DESC
    LIMIT 1
$$;

CREATE FUNCTION pipeline_api.read_pod_trust_state_job(sid UUID, wanted BIGINT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    PERFORM pipeline_admission.require_pod_trust_state_job_worker(sid);
    RETURN pipeline_admission.pod_trust_state_job_status(sid, wanted);
END $$;

CREATE FUNCTION pipeline_api.claim_pod_trust_state_job(sid UUID, wanted BIGINT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    info JSONB;
    claim_token UUID := gen_random_uuid();
    claimed TIMESTAMPTZ;
    worker_oid OID;
BEGIN
    worker_oid := pipeline_admission.require_pod_trust_state_job_worker(sid);
    -- Reuse 029's source-before-stream lock order. The locked projection
    -- also checks the original outbox window and current source enrollment.
    info := pipeline_admission.pod_trust_state_context(sid);
    claimed := clock_timestamp();
    IF wanted IS DISTINCT FROM (info->>'Revision')::BIGINT
        OR claimed < (info->>'IssuedAt')::TIMESTAMPTZ
        OR claimed >= (info->>'NotAfter')::TIMESTAMPTZ
        OR NOT EXISTS (
            SELECT 1 FROM pipeline_admission.pod_trust_state_jobs
            WHERE snapshot_id = sid AND revision = wanted AND enqueued_at <= claimed
        ) THEN
        RAISE EXCEPTION 'current trust state job unavailable' USING ERRCODE = '23514';
    END IF;

    INSERT INTO pipeline_admission.pod_trust_state_job_claims
    VALUES (sid, wanted, claim_token, SESSION_USER, worker_oid, claimed)
    ON CONFLICT (snapshot_id, revision) DO NOTHING;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'trust state job already claimed' USING ERRCODE = '55000';
    END IF;
    RETURN jsonb_build_object(
        'Job', pipeline_admission.pod_trust_state_job_status(sid, wanted), 'Token', claim_token
    );
END $$;

CREATE FUNCTION pipeline_api.report_pod_trust_state_job(
    sid UUID, wanted BIGINT, claim_token UUID, outcome_digest TEXT
) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    claim pipeline_admission.pod_trust_state_job_claims;
    info JSONB;
    reported TIMESTAMPTZ;
    worker_oid OID;
BEGIN
    worker_oid := pipeline_admission.require_pod_trust_state_job_worker(sid);
    SELECT * INTO claim FROM pipeline_admission.pod_trust_state_job_claims
    WHERE snapshot_id = sid AND revision = wanted AND token = claim_token
      AND claimed_by = SESSION_USER AND claimed_oid = worker_oid;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'trust state job claim denied' USING ERRCODE = '42501';
    END IF;
    IF outcome_digest IS NULL OR (outcome_digest <> '' AND outcome_digest !~ '^sha256:[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'invalid trust state job report' USING ERRCODE = '23514';
    END IF;
    IF outcome_digest <> '' THEN
        info := pipeline_admission.pod_trust_state_context(sid);
        IF wanted IS DISTINCT FROM (info->>'Revision')::BIGINT
            OR outcome_digest IS DISTINCT FROM info->>'EnvelopeDigest' THEN
            RAISE EXCEPTION 'trust state job publication mismatch' USING ERRCODE = '23514';
        END IF;
    END IF;
    reported := clock_timestamp();
    IF reported < claim.claimed_at
        OR (outcome_digest <> '' AND reported >= (info->>'NotAfter')::TIMESTAMPTZ) THEN
        RAISE EXCEPTION 'trust state job report outside window' USING ERRCODE = '23514';
    END IF;

    INSERT INTO pipeline_admission.pod_trust_state_job_reports
    VALUES (sid, wanted, nullif(outcome_digest, ''), reported)
    ON CONFLICT (snapshot_id, revision) DO NOTHING;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'trust state job already reported' USING ERRCODE = '55000';
    END IF;
    RETURN pipeline_admission.pod_trust_state_job_status(sid, wanted);
END $$;

-- Discard any non-owner grants inherited from ALTER DEFAULT PRIVILEGES.
DO $$
DECLARE obj RECORD; acl RECORD;
BEGIN
    FOR obj IN SELECT p.oid, p.oid::regprocedure AS signature
        FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE (n.nspname = 'pipeline_admission' AND p.proname IN (
            'enqueue_pod_trust_state_job', 'require_pod_trust_state_job_worker', 'pod_trust_state_job_status'
        )) OR (n.nspname = 'pipeline_api' AND p.proname IN (
            'read_pod_trust_state_job', 'claim_pod_trust_state_job', 'report_pod_trust_state_job'
        ))
    LOOP
        FOR acl IN SELECT a.grantee FROM pg_proc p
            CROSS JOIN LATERAL aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
            WHERE p.oid = obj.oid AND a.grantee <> p.proowner
        LOOP
            EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s', obj.signature,
                CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
        END LOOP;
    END LOOP;
    FOR obj IN SELECT c.oid, c.oid::regclass AS name
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'pipeline_admission' AND c.relname IN (
            'pod_trust_state_job_streams', 'pod_trust_state_jobs',
            'pod_trust_state_job_claims', 'pod_trust_state_job_reports'
        )
    LOOP
        FOR acl IN SELECT a.grantee FROM pg_class c
            CROSS JOIN LATERAL aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) a
            WHERE c.oid = obj.oid AND a.grantee <> c.relowner
        LOOP
            EXECUTE format('REVOKE ALL ON TABLE %s FROM %s', obj.name,
                CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
        END LOOP;
    END LOOP;
END $$;

GRANT EXECUTE ON FUNCTION pipeline_api.read_pod_trust_state_job(UUID, BIGINT),
    pipeline_api.claim_pod_trust_state_job(UUID, BIGINT),
    pipeline_api.report_pod_trust_state_job(UUID, BIGINT, UUID, TEXT)
TO pipeline_pod_trust_state_job_worker;

COMMENT ON TABLE pipeline_admission.pod_trust_state_job_streams IS 'Owner enrollment enables jobs on future outbox events for a single stream.';
COMMENT ON TABLE pipeline_admission.pod_trust_state_jobs IS 'Immutable publication work keyed by the captured outbox revision, created in the same transaction.';
COMMENT ON TABLE pipeline_admission.pod_trust_state_job_claims IS 'One immutable actual worker claim per job. Expiry leaves an attention state and preserves the claim.';
COMMENT ON TABLE pipeline_admission.pod_trust_state_job_reports IS 'One worker report per claim. A digest correlates completion with accepted publication bytes. NULL records attention required.';
COMMENT ON FUNCTION pipeline_admission.enqueue_pod_trust_state_job() IS 'Captures future enrolled events under the source transaction locks. A failed enqueue rolls back that transaction.';
COMMENT ON FUNCTION pipeline_admission.require_pod_trust_state_job_worker(UUID) IS 'Checks actual publisher LOGIN/OID, explicit job membership and stream enrollment before job access.';
COMMENT ON FUNCTION pipeline_admission.pod_trust_state_job_status(UUID, BIGINT) IS 'Private bounded status projection for an exact revision or latest job. Claim tokens stay in the claim response.';
COMMENT ON FUNCTION pipeline_api.read_pod_trust_state_job(UUID, BIGINT) IS 'Returns scoped administrative job metadata. Revision zero selects the latest job.';
COMMENT ON FUNCTION pipeline_api.claim_pod_trust_state_job(UUID, BIGINT) IS 'Records one claim for the exact current event. The worker requires confirmed COMMIT before publication.';
COMMENT ON FUNCTION pipeline_api.report_pod_trust_state_job(UUID, BIGINT, UUID, TEXT) IS 'Records one outcome from the claiming LOGIN/OID and token. Completion matches the current accepted envelope digest within the source window.';
COMMIT;
