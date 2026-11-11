-- Install after 002 on the independent, owned floor authority.
BEGIN;
DO $$
BEGIN
    IF to_regclass('floor_core.service_heads') IS NULL THEN
        RAISE EXCEPTION 'delivery jobs require floor migration 002' USING ERRCODE = '23514';
    END IF;
END $$;
CREATE ROLE aprime_floor_delivery_worker
    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA floor_api TO aprime_floor_delivery_worker;
SET LOCAL ROLE aprime_floor_owner;

CREATE TABLE floor_core.delivery_streams (
    service_id UUID NOT NULL, incarnation_id UUID NOT NULL,
    checkpoint_id UUID NOT NULL, enrollment_id UUID NOT NULL,
    purpose TEXT NOT NULL CHECK (purpose IN ('outcome_attestation', 'observation_witness')),
    snapshot_id UUID NOT NULL,
    worker_login NAME NOT NULL, worker_oid OID NOT NULL,
    PRIMARY KEY (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose),
    FOREIGN KEY (service_id, incarnation_id, checkpoint_id, enrollment_id) REFERENCES floor_core.enrollments
);
CREATE TABLE floor_core.delivery_jobs (
    job_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id UUID NOT NULL, incarnation_id UUID NOT NULL,
    checkpoint_id UUID NOT NULL, enrollment_id UUID NOT NULL, purpose TEXT NOT NULL,
    revision BIGINT NOT NULL CHECK (revision > 0),
    epoch BIGINT NOT NULL CHECK (epoch > 0),
    deny_status TEXT NOT NULL CHECK (deny_status = 'revoked' OR
        (purpose = 'observation_witness' AND deny_status = 'suspected')),
    envelope_digest TEXT NOT NULL CHECK (envelope_digest ~ '^sha256:[0-9a-f]{64}$'),
    issued_at TIMESTAMPTZ NOT NULL,
    not_after TIMESTAMPTZ NOT NULL CHECK (not_after = issued_at + interval '30 seconds'),
    enqueued_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (isfinite(issued_at) AND enqueued_at >= issued_at AND enqueued_at < not_after),
    UNIQUE (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, revision),
    FOREIGN KEY (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose) REFERENCES floor_core.delivery_streams
);
CREATE TABLE floor_core.delivery_claims (
    job_id UUID PRIMARY KEY REFERENCES floor_core.delivery_jobs,
    token UUID NOT NULL UNIQUE,
    worker NAME NOT NULL, worker_oid OID NOT NULL,
    previous_sequence BIGINT NOT NULL CHECK (previous_sequence > 0),
    claimed_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE floor_core.delivery_reports (
    job_id UUID PRIMARY KEY REFERENCES floor_core.delivery_claims,
    sequence BIGINT,
    digest TEXT,
    reported_at TIMESTAMPTZ NOT NULL,
    CHECK ((sequence IS NULL AND digest IS NULL) OR
           (sequence IS NOT NULL AND sequence > 0 AND digest IS NOT NULL AND digest ~ '^sha256:[0-9a-f]{64}$'))
);
DO $$
DECLARE tab TEXT;
BEGIN
    FOREACH tab IN ARRAY ARRAY['delivery_streams', 'delivery_jobs', 'delivery_claims', 'delivery_reports'] LOOP
        EXECUTE format('CREATE TRIGGER immutable_delivery BEFORE UPDATE OR DELETE OR TRUNCATE ON floor_core.%I
            FOR EACH STATEMENT EXECUTE FUNCTION floor_core.immutable()', tab);
    END LOOP;
END $$;

CREATE FUNCTION floor_core.delivery_actor(svc UUID, inc UUID, cid UUID, eid UUID, which TEXT, sid UUID)
RETURNS floor_core.delivery_streams LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE stream floor_core.delivery_streams;
BEGIN
    -- Reuse the current-incarnation shared lock and writable primary RC fence.
    PERFORM floor_core.actor(svc, inc, cid, eid, TRUE);
    SELECT s.* INTO stream
    FROM floor_core.delivery_streams s JOIN pg_roles r ON r.rolname = s.worker_login AND r.oid = s.worker_oid
    WHERE (s.service_id, s.incarnation_id, s.checkpoint_id, s.enrollment_id, s.purpose) = (svc, inc, cid, eid, which)
      AND s.snapshot_id = sid AND s.worker_login = SESSION_USER AND r.rolcanlogin
      AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
      AND pg_has_role(r.oid, 'aprime_floor_delivery_worker', 'MEMBER')
      AND NOT (pg_has_role(r.oid, 'aprime_floor_owner', 'MEMBER') OR
               pg_has_role(r.oid, 'aprime_floor_recovery', 'MEMBER') OR
               pg_has_role(r.oid, 'aprime_floor_restore', 'MEMBER'));
    IF NOT FOUND THEN
        RAISE EXCEPTION 'delivery LOGIN/OID/stream denied' USING ERRCODE = '42501';
    END IF;
    RETURN stream;
END $$;

CREATE FUNCTION floor_core.delivery_status(svc UUID, inc UUID, cid UUID, eid UUID, which TEXT, wanted BIGINT)
RETURNS JSONB LANGUAGE sql SET search_path = pg_catalog, pg_temp AS $$
    SELECT jsonb_build_object(
        'Scope', jsonb_build_object('ServiceID', svc, 'IncarnationID', inc, 'CheckpointID', cid,
            'EnrollmentID', eid, 'Purpose', which, 'SnapshotID', stream.snapshot_id),
        'Pin', jsonb_build_object('Purpose', which, 'SnapshotID', stream.snapshot_id, 'Revision', job.revision,
            'Epoch', job.epoch, 'Status', job.deny_status, 'EnvelopeDigest', job.envelope_digest,
            'IssuedAt', job.issued_at, 'NotAfter', job.not_after),
        'EnqueuedAt', job.enqueued_at,
        'ClaimedAt', claim.claimed_at, 'Worker', coalesce(claim.worker::TEXT, ''),
        'WorkerOID', coalesce(claim.worker_oid::BIGINT, 0), 'PreviousSequence', coalesce(claim.previous_sequence, 0),
        'ReportedAt', report.reported_at,
        'Result', CASE WHEN report.sequence IS NOT NULL THEN jsonb_build_object('Sequence', report.sequence, 'Digest', report.digest) END,
        'State', CASE
            WHEN report.sequence IS NOT NULL THEN 'completed'
            WHEN report.reported_at IS NOT NULL THEN 'attention_required'
            WHEN claim.claimed_at IS NOT NULL AND clock_timestamp() >= job.not_after THEN 'attention_required'
            WHEN claim.claimed_at IS NOT NULL THEN 'claimed'
            WHEN clock_timestamp() >= job.not_after THEN 'expired'
            WHEN (floor_core.state(convert_from(head.body, 'UTF8')::JSONB,
                CASE which WHEN 'outcome_attestation' THEN 'OutcomeEnvelope' ELSE 'WitnessEnvelope' END)->>'revision')::BIGINT
                >= job.revision THEN 'superseded'
            ELSE 'queued'
        END
    )
    FROM floor_core.delivery_jobs job
    JOIN floor_core.delivery_streams stream USING (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose)
    LEFT JOIN floor_core.delivery_claims claim USING (job_id)
    LEFT JOIN floor_core.delivery_reports report USING (job_id)
    JOIN floor_core.heads pointer USING (service_id, incarnation_id, checkpoint_id, enrollment_id)
    JOIN floor_core.history head ON (head.service_id, head.incarnation_id, head.checkpoint_id, head.enrollment_id, head.sequence)
        = (pointer.service_id, pointer.incarnation_id, pointer.checkpoint_id, pointer.enrollment_id, pointer.sequence)
    WHERE (job.service_id, job.incarnation_id, job.checkpoint_id, job.enrollment_id, job.purpose) = (svc, inc, cid, eid, which)
      AND (wanted = 0 OR job.revision = wanted)
    ORDER BY job.revision DESC LIMIT 1
$$;

CREATE FUNCTION floor_api.read_delivery_job(svc UUID, inc UUID, cid UUID, eid UUID, which TEXT, sid UUID, wanted BIGINT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    PERFORM floor_core.delivery_actor(svc, inc, cid, eid, which, sid);
    RETURN floor_core.delivery_status(svc, inc, cid, eid, which, wanted);
END $$;

CREATE FUNCTION floor_api.claim_delivery_job(svc UUID, inc UUID, cid UUID, eid UUID, which TEXT, sid UUID, wanted BIGINT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    stream floor_core.delivery_streams;
    task floor_core.delivery_jobs;
    head floor_core.history;
    old_state JSONB;
    claimed TIMESTAMPTZ;
    claim_token UUID := gen_random_uuid();
BEGIN
    stream := floor_core.delivery_actor(svc, inc, cid, eid, which, sid);
    SELECT j.* INTO task FROM floor_core.delivery_jobs j
    WHERE (j.service_id, j.incarnation_id, j.checkpoint_id, j.enrollment_id, j.purpose, j.revision) = (svc, inc, cid, eid, which, wanted);
    SELECT h.* INTO head FROM floor_core.heads p JOIN floor_core.history h
      ON (h.service_id, h.incarnation_id, h.checkpoint_id, h.enrollment_id, h.sequence)
       = (p.service_id, p.incarnation_id, p.checkpoint_id, p.enrollment_id, p.sequence)
    WHERE (p.service_id, p.incarnation_id, p.checkpoint_id, p.enrollment_id) = (svc, inc, cid, eid) FOR SHARE OF p;
    claimed := clock_timestamp();
    IF task.job_id IS NULL OR head.sequence IS NULL OR claimed < task.enqueued_at OR claimed >= task.not_after THEN
        RAISE EXCEPTION 'current delivery job unavailable' USING ERRCODE = '23514';
    END IF;
    old_state := floor_core.state(convert_from(head.body, 'UTF8')::JSONB,
        CASE which WHEN 'outcome_attestation' THEN 'OutcomeEnvelope' ELSE 'WitnessEnvelope' END);
    IF old_state->>'snapshotID' IS DISTINCT FROM stream.snapshot_id::TEXT OR old_state->>'purpose' IS DISTINCT FROM which
        OR wanted <= (old_state->>'revision')::BIGINT THEN
        RAISE EXCEPTION 'delivery job stream superseded or foreign' USING ERRCODE = '23514';
    END IF;
    INSERT INTO floor_core.delivery_claims VALUES (task.job_id, claim_token, SESSION_USER, stream.worker_oid, head.sequence, claimed)
    ON CONFLICT (job_id) DO NOTHING;
    IF NOT FOUND THEN RAISE EXCEPTION 'delivery job already claimed' USING ERRCODE = '55000'; END IF;
    RETURN jsonb_build_object('Job', floor_core.delivery_status(svc, inc, cid, eid, which, wanted), 'Token', claim_token);
END $$;

CREATE FUNCTION floor_api.report_delivery_job(svc UUID, inc UUID, cid UUID, eid UUID, which TEXT, sid UUID, wanted BIGINT,
    claim_token UUID, saved_sequence BIGINT, saved_digest TEXT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    stream floor_core.delivery_streams;
    task floor_core.delivery_jobs;
    claim floor_core.delivery_claims;
    retained floor_core.history;
    previous_body BYTEA;
    doc JSONB;
    state JSONB;
    field TEXT := CASE which WHEN 'outcome_attestation' THEN 'OutcomeEnvelope' ELSE 'WitnessEnvelope' END;
    reported TIMESTAMPTZ;
BEGIN
    stream := floor_core.delivery_actor(svc, inc, cid, eid, which, sid);
    SELECT j.* INTO task FROM floor_core.delivery_jobs j
    WHERE (j.service_id, j.incarnation_id, j.checkpoint_id, j.enrollment_id, j.purpose, j.revision) = (svc, inc, cid, eid, which, wanted);
    SELECT c.* INTO claim FROM floor_core.delivery_claims c
    WHERE c.job_id = task.job_id AND c.token = claim_token AND c.worker = SESSION_USER AND c.worker_oid = stream.worker_oid;
    IF NOT FOUND THEN RAISE EXCEPTION 'delivery job claim denied' USING ERRCODE = '42501'; END IF;

    IF saved_sequence IS NULL OR saved_digest IS NULL OR
        (saved_sequence = 0 AND saved_digest <> '') OR
        (saved_sequence <> 0 AND (saved_sequence <= claim.previous_sequence OR saved_digest !~ '^sha256:[0-9a-f]{64}$')) THEN
        RAISE EXCEPTION 'invalid delivery job report' USING ERRCODE = '23514';
    END IF;
    IF saved_sequence <> 0 THEN
        SELECT h.* INTO retained FROM floor_core.history h
        WHERE (h.service_id, h.incarnation_id, h.checkpoint_id, h.enrollment_id, h.sequence) = (svc, inc, cid, eid, saved_sequence)
          AND h.digest = saved_digest AND h.actor = SESSION_USER AND h.actor_oid = claim.worker_oid
          AND h.recorded_at >= claim.claimed_at AND h.recorded_at < task.not_after;
        IF NOT FOUND THEN RAISE EXCEPTION 'delivery floor receipt mismatch' USING ERRCODE = '23514'; END IF;
        SELECT h.body INTO previous_body FROM floor_core.history h
        WHERE (h.service_id, h.incarnation_id, h.checkpoint_id, h.enrollment_id, h.sequence) = (svc, inc, cid, eid, saved_sequence - 1);
        doc := convert_from(retained.body, 'UTF8')::JSONB;
        state := floor_core.state(doc, field);
        IF previous_body IS NULL OR
            (floor_core.state(convert_from(previous_body, 'UTF8')::JSONB, field)->>'revision')::BIGINT >= wanted OR
            state->>'purpose' IS DISTINCT FROM which OR state->>'snapshotID' IS DISTINCT FROM stream.snapshot_id::TEXT OR
            (state->>'revision')::BIGINT IS DISTINCT FROM wanted OR (state->>'epoch')::BIGINT IS DISTINCT FROM task.epoch OR
            state->>'status' IS DISTINCT FROM task.deny_status OR
            (state->>'issuedAt')::TIMESTAMPTZ IS DISTINCT FROM task.issued_at OR
            (state->>'notAfter')::TIMESTAMPTZ IS DISTINCT FROM task.not_after OR
            'sha256:' || encode(sha256(decode(doc->>field, 'base64')), 'hex') IS DISTINCT FROM task.envelope_digest THEN
            RAISE EXCEPTION 'delivery floor envelope mismatch' USING ERRCODE = '23514';
        END IF;
    END IF;
    reported := clock_timestamp();
    IF reported < claim.claimed_at OR (saved_sequence <> 0 AND reported >= task.not_after) THEN
        RAISE EXCEPTION 'delivery report outside window' USING ERRCODE = '23514';
    END IF;
    INSERT INTO floor_core.delivery_reports VALUES (task.job_id, nullif(saved_sequence, 0), nullif(saved_digest, ''), reported)
    ON CONFLICT (job_id) DO NOTHING;
    IF NOT FOUND THEN RAISE EXCEPTION 'delivery job already reported' USING ERRCODE = '55000'; END IF;
    RETURN floor_core.delivery_status(svc, inc, cid, eid, which, wanted);
END $$;

-- Default grants are ambient operator state. Expose only the three gateways.
DO $$
DECLARE obj RECORD; acl RECORD;
BEGIN
    FOR obj IN SELECT p.oid, p.oid::regprocedure AS signature
        FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE (n.nspname = 'floor_core' AND p.proname IN ('delivery_actor', 'delivery_status'))
           OR (n.nspname = 'floor_api' AND p.proname IN ('read_delivery_job', 'claim_delivery_job', 'report_delivery_job'))
    LOOP
        FOR acl IN SELECT a.grantee FROM pg_proc p
            CROSS JOIN LATERAL aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
            WHERE p.oid = obj.oid AND a.grantee <> p.proowner
        LOOP
            EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s', obj.signature,
                CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
        END LOOP;
    END LOOP;
    FOR obj IN SELECT c.oid, c.oid::regclass AS name FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'floor_core' AND c.relname IN ('delivery_streams', 'delivery_jobs', 'delivery_claims', 'delivery_reports')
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
GRANT EXECUTE ON FUNCTION floor_api.read_delivery_job(UUID, UUID, UUID, UUID, TEXT, UUID, BIGINT),
    floor_api.claim_delivery_job(UUID, UUID, UUID, UUID, TEXT, UUID, BIGINT),
    floor_api.report_delivery_job(UUID, UUID, UUID, UUID, TEXT, UUID, BIGINT, UUID, BIGINT, TEXT)
TO aprime_floor_delivery_worker;

COMMENT ON TABLE floor_core.delivery_streams IS 'Owner opt-in for a checkpoint incarnation, purpose, original snapshot and actual worker LOGIN/OID.';
COMMENT ON TABLE floor_core.delivery_jobs IS 'Owner-selected immutable signed deny descriptor. Each scoped revision has one job and its original exclusive time window.';
COMMENT ON TABLE floor_core.delivery_claims IS 'One immutable worker claim with the floor sequence observed under lock. A lost COMMIT cannot authorize an automatic retry.';
COMMENT ON TABLE floor_core.delivery_reports IS 'One administrative report. Completion correlates an observed floor advance with the exact pinned envelope. NULL records attention.';
COMMENT ON FUNCTION floor_core.delivery_actor(UUID, UUID, UUID, UUID, TEXT, UUID) IS 'Private current incarnation/writable RC fence plus the opted-in stream worker LOGIN/OID and capabilities.';
COMMENT ON FUNCTION floor_core.delivery_status(UUID, UUID, UUID, UUID, TEXT, BIGINT) IS 'Private bounded history for an exact or latest scoped job. The claim token stays in the claim response.';
COMMENT ON FUNCTION floor_api.read_delivery_job(UUID, UUID, UUID, UUID, TEXT, UUID, BIGINT) IS 'Returns scoped administrative history. Zero selects the latest enrolled revision.';
COMMENT ON FUNCTION floor_api.claim_delivery_job(UUID, UUID, UUID, UUID, TEXT, UUID, BIGINT) IS 'Records one claim for a live forward revision. The worker requires confirmed COMMIT before transfer.';
COMMENT ON FUNCTION floor_api.report_delivery_job(UUID, UUID, UUID, UUID, TEXT, UUID, BIGINT, UUID, BIGINT, TEXT) IS 'Records a single token-bound result. A completed report matches retained floor bytes. Root verification and local durability belong to the consumer.';
COMMIT;
