-- Install after 030 on the owned, quiescent OperationStore.
BEGIN;
CREATE ROLE pipeline_pod_trust_state_relay_reader
    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pod_trust_state_relay_reader;
SET LOCAL ROLE pipeline_owner;

CREATE TABLE pipeline_admission.pod_trust_state_relay_readers (
    snapshot_id UUID NOT NULL REFERENCES pipeline_admission.pod_trust_state_job_streams,
    login NAME NOT NULL,
    role_oid OID NOT NULL,
    PRIMARY KEY (snapshot_id, login),
    UNIQUE (snapshot_id, role_oid)
);
CREATE TRIGGER immutable_relay_readers
    BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.pod_trust_state_relay_readers
    FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_api.read_pod_trust_state_dispatch(sid UUID, which TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    head pipeline_admission.pod_trust_state_heads;
    pin JSONB;
    at TIMESTAMPTZ;
BEGIN
    IF current_setting('transaction_isolation') <> 'read committed'
        OR current_setting('transaction_read_only') <> 'off' OR pg_is_in_recovery() THEN
        RAISE EXCEPTION 'publication dispatch requires writable primary READ COMMITTED' USING ERRCODE = '22023';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pipeline_admission.pod_trust_state_relay_readers principal
        JOIN pipeline_admission.pod_trust_state_streams stream USING (snapshot_id)
        JOIN pg_roles r ON r.rolname = principal.login AND r.oid = principal.role_oid
        WHERE principal.login = SESSION_USER AND principal.snapshot_id = sid AND stream.purpose = which
          AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
          AND pg_has_role(r.oid, 'pipeline_pod_trust_state_relay_reader', 'MEMBER')
          AND NOT (pg_has_role(r.oid, 'pipeline_owner', 'MEMBER') OR
                   pg_has_role(r.oid, 'pipeline_pod_trust_state_publisher', 'MEMBER') OR
                   pg_has_role(r.oid, 'pipeline_pod_trust_state_job_worker', 'MEMBER'))
    ) THEN
        RAISE EXCEPTION 'publication dispatch LOGIN/OID/stream denied' USING ERRCODE = '42501';
    END IF;

    -- The source transaction updates this head atomically. Take no source
    -- locks after it. The subsequent statement sees reports committed before
    -- this lock was acquired, including a report whose reply was lost.
    SELECT h.* INTO head FROM pipeline_admission.pod_trust_state_heads h
    WHERE h.snapshot_id = sid FOR SHARE;
    IF NOT FOUND OR head.blocked THEN
        RETURN NULL;
    END IF;
    at := clock_timestamp();
    SELECT jsonb_build_object(
        'Purpose', which, 'SnapshotID', event.snapshot_id, 'Revision', event.revision,
        'Epoch', event.epoch, 'Status', event.status, 'EnvelopeDigest', publication.envelope_digest,
        'IssuedAt', event.issued_at, 'NotAfter', event.not_after
    ) INTO pin
    FROM pipeline_admission.pod_trust_state_outbox event
    JOIN pipeline_admission.pod_trust_state_job_reports report USING (snapshot_id, revision)
    JOIN pipeline_admission.pod_trust_state_publications publication USING (snapshot_id, revision)
    WHERE event.snapshot_id = sid AND event.revision = head.revision
      AND report.envelope_digest = publication.envelope_digest
      AND report.reported_at >= publication.accepted_at
      AND report.reported_at >= event.issued_at AND report.reported_at < event.not_after
      AND at >= event.issued_at AND at < event.not_after;
    RETURN pin;
END $$;

-- Strip PUBLIC and every non-owner default grant before the scoped grant.
DO $$
DECLARE acl RECORD;
BEGIN
    FOR acl IN SELECT a.grantee FROM pg_proc p
        CROSS JOIN LATERAL aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
        WHERE p.oid = 'pipeline_api.read_pod_trust_state_dispatch(uuid,text)'::regprocedure AND a.grantee <> p.proowner
    LOOP
        EXECUTE format('REVOKE ALL ON FUNCTION pipeline_api.read_pod_trust_state_dispatch(uuid,text) FROM %s',
            CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
    END LOOP;
    FOR acl IN SELECT a.grantee FROM pg_class c
        CROSS JOIN LATERAL aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) a
        WHERE c.oid = 'pipeline_admission.pod_trust_state_relay_readers'::regclass AND a.grantee <> c.relowner
    LOOP
        EXECUTE format('REVOKE ALL ON TABLE pipeline_admission.pod_trust_state_relay_readers FROM %s',
            CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
    END LOOP;
END $$;

GRANT EXECUTE ON FUNCTION pipeline_api.read_pod_trust_state_dispatch(UUID, TEXT)
TO pipeline_pod_trust_state_relay_reader;

COMMENT ON TABLE pipeline_admission.pod_trust_state_relay_readers IS 'Owner enrollment of the actual LOGIN/OID for one publication job stream. This role reads administrative pins only.';
COMMENT ON FUNCTION pipeline_api.read_pod_trust_state_dispatch(UUID, TEXT) IS 'Current live pin after a completed job report matches accepted publication bytes. Unavailable pins return SQL NULL; denied authority raises an error. The consumer verifies the envelope separately.';
COMMIT;
