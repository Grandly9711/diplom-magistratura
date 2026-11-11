-- Independent durable primary. Its owner enrolls verified baselines with
-- dispatch quiesced. Runtime can advance or latch a stop for its own scope.
BEGIN;
CREATE ROLE aprime_dispatch_anchor_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE aprime_dispatch_anchor_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA dispatch_anchor_core AUTHORIZATION aprime_dispatch_anchor_owner;
CREATE SCHEMA dispatch_anchor_api AUTHORIZATION aprime_dispatch_anchor_owner;
REVOKE ALL ON SCHEMA dispatch_anchor_core, dispatch_anchor_api FROM PUBLIC;
GRANT USAGE ON SCHEMA dispatch_anchor_api TO aprime_dispatch_anchor_writer;
SET LOCAL ROLE aprime_dispatch_anchor_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

CREATE TABLE dispatch_anchor_core.scopes (
    anchor_id UUID NOT NULL,
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL CHECK (octet_length(scope_id) BETWEEN 1 AND 256),
    revision BIGINT NOT NULL DEFAULT 1 CHECK (revision > 0),
    halted_at TIMESTAMPTZ,
    halt_reason TEXT CHECK (halt_reason IN ('journal_mismatch', 'operator')),
    PRIMARY KEY (anchor_id, authority_id, lineage_id, scope_id),
    UNIQUE (anchor_id, authority_id, scope_id),
    CHECK ((halted_at IS NULL) = (halt_reason IS NULL))
);
CREATE TABLE dispatch_anchor_core.history (
    anchor_id UUID NOT NULL,
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL,
    revision BIGINT NOT NULL CHECK (revision > 0),
    digest TEXT NOT NULL CHECK (digest ~ '^sha256:[a-f0-9]{64}$'),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    actor NAME NOT NULL DEFAULT SESSION_USER,
    PRIMARY KEY (anchor_id, authority_id, lineage_id, scope_id, revision),
    UNIQUE (anchor_id, authority_id, lineage_id, scope_id, digest),
    FOREIGN KEY (anchor_id, authority_id, lineage_id, scope_id) REFERENCES dispatch_anchor_core.scopes
);
CREATE TABLE dispatch_anchor_core.principals (
    anchor_id UUID NOT NULL,
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL,
    login NAME NOT NULL,
    login_oid OID NOT NULL,
    PRIMARY KEY (anchor_id, authority_id, lineage_id, scope_id, login),
    UNIQUE (anchor_id, authority_id, lineage_id, scope_id, login_oid),
    FOREIGN KEY (anchor_id, authority_id, lineage_id, scope_id) REFERENCES dispatch_anchor_core.scopes
);
COMMENT ON TABLE dispatch_anchor_core.scopes
    IS 'Separately enrolled dispatch lineage. A mismatch latches a stop; there is no runtime reset or re-enrollment.';
COMMENT ON TABLE dispatch_anchor_core.history
    IS 'Append-only confirmed journal heads. A prior digest cannot become a new revision.';

CREATE FUNCTION dispatch_anchor_core.immutable() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    RAISE EXCEPTION 'dispatch anchor history and enrollment are append-only' USING ERRCODE = '55000';
END $$;
CREATE TRIGGER immutable_anchor_history BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_anchor_core.history
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_anchor_core.immutable();
CREATE TRIGGER immutable_anchor_principals BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_anchor_core.principals
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_anchor_core.immutable();

CREATE FUNCTION dispatch_anchor_core.primary_write() RETURNS VOID
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF pg_is_in_recovery() OR current_setting('transaction_read_only') <> 'off'
       OR current_setting('transaction_isolation') <> 'read committed'
       OR current_setting('synchronous_commit') <> 'on'
       OR current_setting('fsync') <> 'on' THEN
        RAISE EXCEPTION 'dispatch anchor requires durable primary READ COMMITTED' USING ERRCODE = '25001';
    END IF;
END $$;

CREATE FUNCTION dispatch_anchor_api.advance(
    anchor UUID, aid UUID, lid UUID, sid TEXT, before_digest TEXT, after_digest TEXT
) RETURNS TEXT LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    scope dispatch_anchor_core.scopes;
    retained TEXT;
BEGIN
    PERFORM dispatch_anchor_core.primary_write();
    IF before_digest IS NULL OR after_digest IS NULL OR before_digest = after_digest
       OR before_digest !~ '^sha256:[a-f0-9]{64}$' OR after_digest !~ '^sha256:[a-f0-9]{64}$' THEN
        RAISE EXCEPTION 'distinct journal digests required' USING ERRCODE = '22023';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM dispatch_anchor_core.principals p
        JOIN pg_roles r ON r.rolname = p.login AND r.oid = p.login_oid
        WHERE (p.anchor_id, p.authority_id, p.lineage_id, p.scope_id) = (anchor, aid, lid, sid)
          AND p.login = SESSION_USER AND r.rolcanlogin
          AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
          AND pg_has_role(r.oid, 'aprime_dispatch_anchor_writer', 'MEMBER')
          AND NOT pg_has_role(r.oid, 'aprime_dispatch_anchor_owner', 'MEMBER')
    ) THEN
        RAISE EXCEPTION 'dispatch anchor LOGIN or enrollment denied' USING ERRCODE = '42501';
    END IF;
    SELECT s.* INTO STRICT scope FROM dispatch_anchor_core.scopes s
    WHERE (s.anchor_id, s.authority_id, s.lineage_id, s.scope_id) = (anchor, aid, lid, sid) FOR UPDATE;
    IF scope.halted_at IS NOT NULL THEN
        RETURN 'halted';
    END IF;
    SELECT h.digest INTO STRICT retained FROM dispatch_anchor_core.history h
    WHERE (h.anchor_id, h.authority_id, h.lineage_id, h.scope_id, h.revision) = (anchor, aid, lid, sid, scope.revision);
    IF retained <> before_digest THEN
        UPDATE dispatch_anchor_core.scopes s SET halted_at = clock_timestamp(), halt_reason = 'journal_mismatch'
        WHERE (s.anchor_id, s.authority_id, s.lineage_id, s.scope_id) = (anchor, aid, lid, sid);
        RETURN 'mismatch';
    END IF;
    INSERT INTO dispatch_anchor_core.history(anchor_id, authority_id, lineage_id, scope_id, revision, digest)
    VALUES (anchor, aid, lid, sid, scope.revision + 1, after_digest);
    UPDATE dispatch_anchor_core.scopes s SET revision = scope.revision + 1
    WHERE (s.anchor_id, s.authority_id, s.lineage_id, s.scope_id) = (anchor, aid, lid, sid);
    RETURN 'advanced';
END $$;
COMMENT ON FUNCTION dispatch_anchor_api.advance(UUID, UUID, UUID, TEXT, TEXT, TEXT)
    IS 'Scoped LOGIN/OID CAS before journal COMMIT. Commit mismatch to retain the stop; only committed advanced permits journal COMMIT.';

CREATE FUNCTION dispatch_anchor_core.halt(anchor UUID, aid UUID, lid UUID, sid TEXT)
RETURNS VOID LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    PERFORM dispatch_anchor_core.primary_write();
    UPDATE dispatch_anchor_core.scopes s SET halted_at = clock_timestamp(), halt_reason = 'operator'
    WHERE (s.anchor_id, s.authority_id, s.lineage_id, s.scope_id) = (anchor, aid, lid, sid) AND s.halted_at IS NULL;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'active anchor scope required' USING ERRCODE = '55000';
    END IF;
END $$;
COMMENT ON FUNCTION dispatch_anchor_core.halt(UUID, UUID, UUID, TEXT)
    IS 'Owner closes the independent anchor before changing scope recovery state; drain and fence old Kubernetes channels separately.';

REVOKE ALL ON ALL TABLES IN SCHEMA dispatch_anchor_core FROM PUBLIC, aprime_dispatch_anchor_writer;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA dispatch_anchor_core, dispatch_anchor_api FROM PUBLIC, aprime_dispatch_anchor_writer;
GRANT EXECUTE ON FUNCTION dispatch_anchor_api.advance(UUID, UUID, UUID, TEXT, TEXT, TEXT) TO aprime_dispatch_anchor_writer;
COMMIT;
