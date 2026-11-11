-- Install after 003 on the independent, owned floor authority.
BEGIN;
CREATE ROLE aprime_floor_delivery_enqueuer
    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA floor_api TO aprime_floor_delivery_enqueuer;
SET LOCAL ROLE aprime_floor_owner;

CREATE TABLE floor_core.delivery_enqueuers (
    service_id UUID NOT NULL, incarnation_id UUID NOT NULL,
    checkpoint_id UUID NOT NULL, enrollment_id UUID NOT NULL, purpose TEXT NOT NULL,
    login NAME NOT NULL, role_oid OID NOT NULL,
    PRIMARY KEY (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, login),
    UNIQUE (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, role_oid),
    FOREIGN KEY (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose) REFERENCES floor_core.delivery_streams
);
CREATE TRIGGER immutable_delivery_enqueuers
    BEFORE UPDATE OR DELETE OR TRUNCATE ON floor_core.delivery_enqueuers
    FOR EACH STATEMENT EXECUTE FUNCTION floor_core.immutable();

CREATE FUNCTION floor_api.enqueue_delivery_job(
    svc UUID, inc UUID, cid UUID, eid UUID, which TEXT, sid UUID, wanted BIGINT,
    pin_epoch BIGINT, pin_status TEXT, pin_digest TEXT, pin_issued TIMESTAMPTZ, pin_deadline TIMESTAMPTZ
) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    task floor_core.delivery_jobs;
    at TIMESTAMPTZ;
BEGIN
    IF current_setting('transaction_isolation') <> 'read committed'
        OR current_setting('transaction_read_only') <> 'off' OR pg_is_in_recovery() THEN
        RAISE EXCEPTION 'delivery enqueue requires writable primary READ COMMITTED' USING ERRCODE = '22023';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM floor_core.delivery_enqueuers principal
        JOIN floor_core.delivery_streams stream USING (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose)
        JOIN pg_roles r ON r.rolname = principal.login AND r.oid = principal.role_oid
        WHERE (principal.service_id, principal.incarnation_id, principal.checkpoint_id, principal.enrollment_id, principal.purpose)
            = (svc, inc, cid, eid, which)
          AND principal.login = SESSION_USER AND stream.snapshot_id = sid
          AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
          AND pg_has_role(r.oid, 'aprime_floor_delivery_enqueuer', 'MEMBER')
          AND NOT (pg_has_role(r.oid, 'aprime_floor_owner', 'MEMBER') OR
                   pg_has_role(r.oid, 'aprime_floor_delivery_worker', 'MEMBER') OR
                   pg_has_role(r.oid, 'aprime_floor_writer', 'MEMBER') OR
                   pg_has_role(r.oid, 'aprime_floor_recovery', 'MEMBER') OR
                   pg_has_role(r.oid, 'aprime_floor_restore', 'MEMBER'))
    ) THEN
        RAISE EXCEPTION 'delivery enqueue LOGIN/OID/stream denied' USING ERRCODE = '42501';
    END IF;
    PERFORM 1 FROM floor_core.service_heads h WHERE h.service_id = svc AND h.incarnation_id = inc FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'floor incarnation retired or unknown' USING ERRCODE = '23514';
    END IF;

    at := clock_timestamp();
    IF pin_issued IS NULL OR pin_deadline IS NULL OR NOT isfinite(pin_issued) OR
        pin_deadline <> pin_issued + interval '30 seconds' OR at < pin_issued OR at >= pin_deadline THEN
        RAISE EXCEPTION 'delivery enqueue outside original window' USING ERRCODE = '23514';
    END IF;
    INSERT INTO floor_core.delivery_jobs (
        service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, revision,
        epoch, deny_status, envelope_digest, issued_at, not_after, enqueued_at
    ) VALUES (svc, inc, cid, eid, which, wanted, pin_epoch, pin_status, pin_digest, pin_issued, pin_deadline, at)
    ON CONFLICT (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, revision) DO NOTHING;

    -- The immutable row may have been committed by a concurrent relay. A
    -- distinct RC statement sees it after ON CONFLICT resolves the race.
    SELECT j.* INTO STRICT task FROM floor_core.delivery_jobs j
    WHERE (j.service_id, j.incarnation_id, j.checkpoint_id, j.enrollment_id, j.purpose, j.revision)
        = (svc, inc, cid, eid, which, wanted);
    IF (task.epoch, task.deny_status, task.envelope_digest, task.issued_at, task.not_after)
        IS DISTINCT FROM (pin_epoch, pin_status, pin_digest, pin_issued, pin_deadline) THEN
        RAISE EXCEPTION 'delivery enqueue pin conflict' USING ERRCODE = '23514';
    END IF;
    at := clock_timestamp();
    IF at < task.enqueued_at OR at >= task.not_after THEN
        RAISE EXCEPTION 'delivery enqueue outside original window' USING ERRCODE = '23514';
    END IF;
    RETURN jsonb_build_object(
        'Scope', jsonb_build_object('ServiceID', svc, 'IncarnationID', inc, 'CheckpointID', cid,
            'EnrollmentID', eid, 'Purpose', which, 'SnapshotID', sid),
        'Pin', jsonb_build_object('Purpose', which, 'SnapshotID', sid, 'Revision', task.revision,
            'Epoch', task.epoch, 'Status', task.deny_status, 'EnvelopeDigest', task.envelope_digest,
            'IssuedAt', task.issued_at, 'NotAfter', task.not_after),
        'EnqueuedAt', task.enqueued_at
    );
END $$;

DO $$
DECLARE acl RECORD;
BEGIN
    FOR acl IN SELECT a.grantee FROM pg_proc p
        CROSS JOIN LATERAL aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
        WHERE p.oid = 'floor_api.enqueue_delivery_job(uuid,uuid,uuid,uuid,text,uuid,bigint,bigint,text,text,timestamptz,timestamptz)'::regprocedure
          AND a.grantee <> p.proowner
    LOOP
        EXECUTE format('REVOKE ALL ON FUNCTION floor_api.enqueue_delivery_job(uuid,uuid,uuid,uuid,text,uuid,bigint,bigint,text,text,timestamptz,timestamptz) FROM %s',
            CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
    END LOOP;
    FOR acl IN SELECT a.grantee FROM pg_class c
        CROSS JOIN LATERAL aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) a
        WHERE c.oid = 'floor_core.delivery_enqueuers'::regclass AND a.grantee <> c.relowner
    LOOP
        EXECUTE format('REVOKE ALL ON TABLE floor_core.delivery_enqueuers FROM %s',
            CASE WHEN acl.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
    END LOOP;
END $$;

GRANT EXECUTE ON FUNCTION floor_api.enqueue_delivery_job(
    UUID, UUID, UUID, UUID, TEXT, UUID, BIGINT, BIGINT, TEXT, TEXT, TIMESTAMPTZ, TIMESTAMPTZ
) TO aprime_floor_delivery_enqueuer;

COMMENT ON TABLE floor_core.delivery_enqueuers IS 'Owner enrollment of a separate actual LOGIN/OID for one current delivery stream. No floor write, claim or recovery capability.';
COMMENT ON FUNCTION floor_api.enqueue_delivery_job(UUID, UUID, UUID, UUID, TEXT, UUID, BIGINT, BIGINT, TEXT, TEXT, TIMESTAMPTZ, TIMESTAMPTZ) IS 'Queues one live administrative pin or confirms its exact replay. Conflicts and retired incarnations refuse. Consumer authentication remains at adoption.';
COMMIT;
