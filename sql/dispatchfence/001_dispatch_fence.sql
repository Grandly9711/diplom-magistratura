-- Independent durable primary. Install separately from OperationStore,
-- policy-head and consumer floor. Its trusted operator owns recovery/enrollment.
BEGIN;
CREATE ROLE aprime_dispatch_fence_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE aprime_dispatch_fence_proxy NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA dispatch_fence_core AUTHORIZATION aprime_dispatch_fence_owner;
CREATE SCHEMA dispatch_fence_api AUTHORIZATION aprime_dispatch_fence_owner;
REVOKE ALL ON SCHEMA dispatch_fence_core, dispatch_fence_api FROM PUBLIC;
GRANT USAGE ON SCHEMA dispatch_fence_api TO aprime_dispatch_fence_proxy;
SET LOCAL ROLE aprime_dispatch_fence_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

CREATE TABLE dispatch_fence_core.scopes (
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL CHECK (octet_length(scope_id) BETWEEN 1 AND 256),
    store_id UUID NOT NULL,
    domain_id TEXT NOT NULL CHECK (octet_length(domain_id) BETWEEN 1 AND 256),
    epoch BIGINT NOT NULL DEFAULT 1 CHECK (epoch BETWEEN 1 AND 9223372036854775806),
    opened BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (authority_id, lineage_id, scope_id),
    UNIQUE (authority_id, scope_id)
);

CREATE TABLE dispatch_fence_core.principals (
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL CHECK (octet_length(scope_id) BETWEEN 1 AND 256),
    login NAME NOT NULL,
    login_oid OID NOT NULL,
    epoch BIGINT NOT NULL CHECK (epoch > 0),
    PRIMARY KEY (authority_id, lineage_id, scope_id, login),
    UNIQUE (authority_id, lineage_id, scope_id, login_oid),
    FOREIGN KEY (authority_id, lineage_id, scope_id) REFERENCES dispatch_fence_core.scopes
);

-- Registration comes from the independent accepted request and exact plan.
-- A fresh Attempt, permit ID or recovery epoch never changes this unique work key.
CREATE TABLE dispatch_fence_core.work (
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL CHECK (octet_length(scope_id) BETWEEN 1 AND 256),
    work_id UUID NOT NULL,
    epoch BIGINT NOT NULL CHECK (epoch > 0),
    principal TEXT NOT NULL CHECK (octet_length(principal) BETWEEN 1 AND 512),
    request_id TEXT NOT NULL CHECK (octet_length(request_id) BETWEEN 1 AND 512),
    command_digest TEXT NOT NULL CHECK (command_digest ~ '^sha256:[a-f0-9]{64}$'),
    PRIMARY KEY (authority_id, lineage_id, scope_id, work_id),
    CONSTRAINT one_registration_per_request UNIQUE (authority_id, lineage_id, scope_id, principal, request_id),
    FOREIGN KEY (authority_id, lineage_id, scope_id) REFERENCES dispatch_fence_core.scopes
);

CREATE TABLE dispatch_fence_core.uses (
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL CHECK (octet_length(scope_id) BETWEEN 1 AND 256),
    work_id UUID NOT NULL,
    epoch BIGINT NOT NULL,
    marker_id UUID NOT NULL,
    invocation_id TEXT NOT NULL CHECK (octet_length(invocation_id) BETWEEN 1 AND 256),
    permit_id UUID NOT NULL DEFAULT gen_random_uuid() UNIQUE,
    sequence BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE,
    command_digest TEXT NOT NULL,
    used_by NAME NOT NULL,
    used_oid OID NOT NULL,
    used_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (authority_id, lineage_id, scope_id, work_id),
    FOREIGN KEY (authority_id, lineage_id, scope_id, work_id) REFERENCES dispatch_fence_core.work
);

CREATE TABLE dispatch_fence_core.recovery (
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL CHECK (octet_length(scope_id) BETWEEN 1 AND 256),
    epoch BIGINT NOT NULL,
    event TEXT NOT NULL CHECK (event IN ('closed', 'opened')),
    ceremony UUID NOT NULL UNIQUE,
    fence_digest TEXT CHECK (fence_digest ~ '^sha256:[a-f0-9]{64}$'),
    reconciliation_digest TEXT CHECK (reconciliation_digest ~ '^sha256:[a-f0-9]{64}$'),
    actor NAME NOT NULL DEFAULT SESSION_USER,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (authority_id, lineage_id, scope_id, epoch, event),
    CHECK ((event = 'opened') = (fence_digest IS NOT NULL AND reconciliation_digest IS NOT NULL)),
    FOREIGN KEY (authority_id, lineage_id, scope_id) REFERENCES dispatch_fence_core.scopes
);

CREATE FUNCTION dispatch_fence_core.immutable() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    RAISE EXCEPTION 'dispatch fence history is append-only' USING ERRCODE = '55000';
END $$;

CREATE TRIGGER immutable_principals BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_fence_core.principals
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_fence_core.immutable();
CREATE TRIGGER immutable_work BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_fence_core.work
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_fence_core.immutable();
CREATE TRIGGER immutable_uses BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_fence_core.uses
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_fence_core.immutable();
CREATE TRIGGER immutable_recovery BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_fence_core.recovery
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_fence_core.immutable();

CREATE FUNCTION dispatch_fence_core.primary_write() RETURNS VOID
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF pg_is_in_recovery() OR current_setting('transaction_read_only') <> 'off'
       OR current_setting('transaction_isolation') <> 'read committed'
       OR current_setting('synchronous_commit') <> 'on'
       OR current_setting('fsync') <> 'on' THEN
        RAISE EXCEPTION 'dispatch fence requires durable primary READ COMMITTED' USING ERRCODE = '25001';
    END IF;
END $$;

CREATE FUNCTION dispatch_fence_api.burn(
    aid UUID, lid UUID, sid TEXT, expected_epoch BIGINT, wid UUID, store UUID, domain TEXT,
    expected_principal TEXT, expected_request TEXT, expected_digest TEXT, marker UUID, invocation TEXT
) RETURNS dispatch_fence_core.uses
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    scope dispatch_fence_core.scopes;
    enrolled dispatch_fence_core.work;
    result dispatch_fence_core.uses;
BEGIN
    PERFORM dispatch_fence_core.primary_write();
    SELECT s.* INTO scope FROM dispatch_fence_core.scopes s
    WHERE (s.authority_id, s.lineage_id, s.scope_id) = (aid, lid, sid) FOR UPDATE;
    IF NOT FOUND OR NOT scope.opened OR scope.epoch IS DISTINCT FROM expected_epoch
       OR scope.store_id IS DISTINCT FROM store OR scope.domain_id IS DISTINCT FROM domain THEN
        RAISE EXCEPTION 'dispatch scope closed or epoch mismatch' USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM dispatch_fence_core.principals p JOIN pg_roles r ON r.rolname = p.login AND r.oid = p.login_oid
        WHERE (p.authority_id, p.lineage_id, p.scope_id, p.epoch) = (aid, lid, sid, expected_epoch)
          AND p.login = SESSION_USER AND r.rolcanlogin
          AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
          AND pg_has_role(r.oid, 'aprime_dispatch_fence_proxy', 'MEMBER')
          AND NOT pg_has_role(r.oid, 'aprime_dispatch_fence_owner', 'MEMBER')
    ) THEN
        RAISE EXCEPTION 'dispatch proxy LOGIN or epoch denied' USING ERRCODE = '42501';
    END IF;

    SELECT w.* INTO enrolled FROM dispatch_fence_core.work w
    WHERE (w.authority_id, w.lineage_id, w.scope_id, w.work_id) = (aid, lid, sid, wid);
    IF NOT FOUND OR enrolled.epoch IS DISTINCT FROM expected_epoch OR enrolled.principal IS DISTINCT FROM expected_principal
       OR enrolled.request_id IS DISTINCT FROM expected_request OR enrolled.command_digest IS DISTINCT FROM expected_digest
       OR marker IS NULL OR invocation IS NULL OR octet_length(invocation) NOT BETWEEN 1 AND 256 THEN
        RAISE EXCEPTION 'independently registered dispatch work required' USING ERRCODE = '42501';
    END IF;

    INSERT INTO dispatch_fence_core.uses(authority_id, lineage_id, scope_id, work_id, epoch,
        marker_id, invocation_id, command_digest, used_by, used_oid)
    VALUES (aid, lid, sid, wid, expected_epoch, marker, invocation, expected_digest, SESSION_USER, SESSION_USER::regrole::oid)
    ON CONFLICT (authority_id, lineage_id, scope_id, work_id) DO NOTHING RETURNING * INTO result;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'dispatch work already burned' USING ERRCODE = '55000';
    END IF;
    RETURN result;
END $$;

-- Owner closes before recovery and permanently retires the prior epoch.
CREATE FUNCTION dispatch_fence_core.close_scope(aid UUID, lid UUID, sid TEXT, expected_epoch BIGINT, ceremony_id UUID)
RETURNS BIGINT LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE new_epoch BIGINT;
BEGIN
    PERFORM dispatch_fence_core.primary_write();
    UPDATE dispatch_fence_core.scopes SET epoch = epoch + 1, opened = FALSE
    WHERE (authority_id, lineage_id, scope_id, epoch) = (aid, lid, sid, expected_epoch) AND opened
    RETURNING epoch INTO new_epoch;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'current open dispatch scope required' USING ERRCODE = '55000';
    END IF;
    INSERT INTO dispatch_fence_core.recovery(authority_id, lineage_id, scope_id, epoch, event, ceremony)
    VALUES (aid, lid, sid, new_epoch, 'closed', ceremony_id);
    RETURN new_epoch;
END $$;

-- The operator supplies independently retained route-fence and reconciliation receipts.
-- Their digest is a recorded operator decision. Physical fencing is external.
CREATE FUNCTION dispatch_fence_core.open_scope(
    aid UUID, lid UUID, sid TEXT, expected_epoch BIGINT, ceremony_id UUID, fence TEXT, reconciliation TEXT
) RETURNS VOID LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    PERFORM dispatch_fence_core.primary_write();
    IF NOT EXISTS (
        SELECT 1 FROM dispatch_fence_core.principals p
        WHERE (p.authority_id, p.lineage_id, p.scope_id, p.epoch) = (aid, lid, sid, expected_epoch)
    ) THEN
        RAISE EXCEPTION 'fresh proxy enrollment required' USING ERRCODE = '55000';
    END IF;
    UPDATE dispatch_fence_core.scopes SET opened = TRUE
    WHERE (authority_id, lineage_id, scope_id, epoch) = (aid, lid, sid, expected_epoch) AND NOT opened;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'current closed dispatch scope required' USING ERRCODE = '55000';
    END IF;
    INSERT INTO dispatch_fence_core.recovery(authority_id, lineage_id, scope_id, epoch, event, ceremony,
        fence_digest, reconciliation_digest)
    VALUES (aid, lid, sid, expected_epoch, 'opened', ceremony_id, fence, reconciliation);
END $$;

REVOKE ALL ON ALL TABLES IN SCHEMA dispatch_fence_core FROM PUBLIC, aprime_dispatch_fence_proxy;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA dispatch_fence_core, dispatch_fence_api FROM PUBLIC, aprime_dispatch_fence_proxy;
GRANT EXECUTE ON FUNCTION dispatch_fence_api.burn(UUID, UUID, TEXT, BIGINT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, UUID, TEXT)
    TO aprime_dispatch_fence_proxy;
COMMENT ON FUNCTION dispatch_fence_api.burn(UUID, UUID, TEXT, BIGINT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, UUID, TEXT)
    IS 'Last-hop proxy only. Commit a single use of independently enrolled work before Kubernetes I/O. Every repeat or stale epoch is refused.';
RESET ROLE;
COMMIT;
