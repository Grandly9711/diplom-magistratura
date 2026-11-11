-- Keep this registry outside both Dispatch Authority and anchor backups.
BEGIN;
CREATE ROLE aprime_dispatch_continuity_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE aprime_dispatch_continuity_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA dispatch_continuity_core AUTHORIZATION aprime_dispatch_continuity_owner;
CREATE SCHEMA dispatch_continuity_api AUTHORIZATION aprime_dispatch_continuity_owner;
REVOKE ALL ON SCHEMA dispatch_continuity_core, dispatch_continuity_api FROM PUBLIC;
GRANT USAGE ON SCHEMA dispatch_continuity_api TO aprime_dispatch_continuity_reader;
SET LOCAL ROLE aprime_dispatch_continuity_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

CREATE TABLE dispatch_continuity_core.incarnations (
    anchor_id UUID NOT NULL,
    incarnation UUID NOT NULL,
    instance TEXT NOT NULL CHECK (instance ~ '^[0-9]{1,20}:[0-9]{1,10}$'),
    PRIMARY KEY (anchor_id, incarnation),
    UNIQUE (anchor_id, instance)
);
CREATE TABLE dispatch_continuity_core.heads (
    anchor_id UUID PRIMARY KEY,
    incarnation UUID NOT NULL,
    pending UUID,
    FOREIGN KEY (anchor_id, incarnation) REFERENCES dispatch_continuity_core.incarnations
);
CREATE TABLE dispatch_continuity_core.principals (
    anchor_id UUID NOT NULL REFERENCES dispatch_continuity_core.heads,
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL CHECK (octet_length(scope_id) BETWEEN 1 AND 256),
    login NAME NOT NULL,
    login_oid OID NOT NULL,
    PRIMARY KEY (anchor_id, authority_id, lineage_id, scope_id, login),
    UNIQUE (anchor_id, authority_id, lineage_id, scope_id, login_oid)
);
CREATE TABLE dispatch_continuity_core.freezes (
    anchor_id UUID NOT NULL,
    recovery_id UUID NOT NULL UNIQUE,
    previous_incarnation UUID NOT NULL,
    closed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (anchor_id, recovery_id),
    FOREIGN KEY (anchor_id, previous_incarnation) REFERENCES dispatch_continuity_core.incarnations
);
CREATE TABLE dispatch_continuity_core.permits (
    anchor_id UUID NOT NULL,
    recovery_id UUID NOT NULL,
    next_incarnation UUID NOT NULL,
    next_instance TEXT NOT NULL CHECK (next_instance ~ '^[0-9]{1,20}:[0-9]{1,10}$'),
    checkpoint_digest TEXT NOT NULL CHECK (checkpoint_digest ~ '^sha256:[a-f0-9]{64}$'),
    journal_digest TEXT NOT NULL CHECK (journal_digest ~ '^sha256:[a-f0-9]{64}$'),
    fence_digest TEXT NOT NULL CHECK (fence_digest ~ '^sha256:[a-f0-9]{64}$'),
    PRIMARY KEY (anchor_id, recovery_id),
    UNIQUE (anchor_id, next_incarnation),
    FOREIGN KEY (anchor_id, recovery_id) REFERENCES dispatch_continuity_core.freezes
);
CREATE TABLE dispatch_continuity_core.confirmations (
    anchor_id UUID NOT NULL,
    recovery_id UUID NOT NULL,
    confirmed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (anchor_id, recovery_id),
    FOREIGN KEY (anchor_id, recovery_id) REFERENCES dispatch_continuity_core.permits
);
COMMENT ON TABLE dispatch_continuity_core.permits
    IS 'Owner enters an exact plan from independently retained latest state and fencing evidence after freeze. No runtime access.';
COMMENT ON TABLE dispatch_continuity_core.heads
    IS 'External gate. Pending freezes all scopes of an anchor even if both dispatch data stores contain active rows.';

CREATE FUNCTION dispatch_continuity_core.immutable() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    RAISE EXCEPTION 'continuity records are append-only' USING ERRCODE='55000';
END $$;
DO $$
DECLARE name TEXT;
BEGIN
    FOREACH name IN ARRAY ARRAY['incarnations','principals','freezes','permits','confirmations'] LOOP
        EXECUTE format('CREATE TRIGGER immutable_continuity BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_continuity_core.%I '
                       'FOR EACH STATEMENT EXECUTE FUNCTION dispatch_continuity_core.immutable()', name);
    END LOOP;
END $$;

CREATE FUNCTION dispatch_continuity_core.primary_write() RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    IF pg_is_in_recovery() OR current_setting('transaction_read_only')<>'off'
       OR current_setting('transaction_isolation')<>'read committed'
       OR current_setting('synchronous_commit')<>'on' OR current_setting('fsync')<>'on' THEN
        RAISE EXCEPTION 'continuity requires durable primary READ COMMITTED' USING ERRCODE='25001';
    END IF;
END $$;

CREATE FUNCTION dispatch_continuity_api.require_active(
    anchor UUID, incarnation_pin UUID, instance_pin TEXT, aid UUID, lid UUID, sid TEXT
) RETURNS BOOLEAN LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    PERFORM dispatch_continuity_core.primary_write();
    IF NOT EXISTS (
        SELECT 1 FROM dispatch_continuity_core.principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.login_oid
        WHERE (p.anchor_id,p.authority_id,p.lineage_id,p.scope_id)=(anchor,aid,lid,sid)
          AND p.login=SESSION_USER AND r.rolcanlogin
          AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
          AND pg_has_role(r.oid,'aprime_dispatch_continuity_reader','MEMBER')
          AND NOT pg_has_role(r.oid,'aprime_dispatch_continuity_owner','MEMBER')
    ) THEN
        RAISE EXCEPTION 'continuity LOGIN or scope denied' USING ERRCODE='42501';
    END IF;
    PERFORM 1 FROM dispatch_continuity_core.heads h JOIN dispatch_continuity_core.incarnations i USING(anchor_id,incarnation)
    WHERE (h.anchor_id,h.incarnation,i.instance)=(anchor,incarnation_pin,instance_pin)
      AND h.pending IS NULL FOR SHARE OF h;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'anchor continuity is frozen or incarnation differs' USING ERRCODE='55000';
    END IF;
    RETURN TRUE;
END $$;
COMMENT ON FUNCTION dispatch_continuity_api.require_active(UUID,UUID,TEXT,UUID,UUID,TEXT)
    IS 'Scoped reader only. The proxy holds this head lock through its one transport call or refusal.';

CREATE FUNCTION dispatch_continuity_core.freeze(anchor UUID, previous UUID, recovery UUID)
RETURNS VOID LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    PERFORM dispatch_continuity_core.primary_write();
    UPDATE dispatch_continuity_core.heads h SET pending=recovery
    WHERE h.anchor_id=anchor AND h.incarnation=previous AND h.pending IS NULL;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'current active anchor required for freeze' USING ERRCODE='55000';
    END IF;
    INSERT INTO dispatch_continuity_core.freezes(anchor_id,recovery_id,previous_incarnation)
    VALUES(anchor,recovery,previous);
END $$;
COMMENT ON FUNCTION dispatch_continuity_core.freeze(UUID,UUID,UUID)
    IS 'Owner freezes the exact current incarnation before restore. Acknowledgement waits on surviving runtime holds. Uncertain HTTP still requires operator fencing.';

CREATE FUNCTION dispatch_continuity_core.confirm(
    anchor UUID, recovery UUID, previous UUID, candidate UUID, instance TEXT, checkpoint TEXT, journal TEXT, fence TEXT
) RETURNS VOID LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    PERFORM dispatch_continuity_core.primary_write();
    PERFORM 1 FROM dispatch_continuity_core.heads h
    WHERE (h.anchor_id,h.incarnation,h.pending)=(anchor,previous,recovery) FOR UPDATE;
    IF NOT FOUND OR NOT EXISTS (
        SELECT 1 FROM dispatch_continuity_core.permits p JOIN dispatch_continuity_core.freezes f USING(anchor_id,recovery_id)
        WHERE (p.anchor_id,p.recovery_id,f.previous_incarnation,p.next_incarnation,p.next_instance,
               p.checkpoint_digest,p.journal_digest,p.fence_digest)=(anchor,recovery,previous,candidate,instance,checkpoint,journal,fence)
    ) THEN
        RAISE EXCEPTION 'exact pending continuity permit required' USING ERRCODE='55000';
    END IF;
    INSERT INTO dispatch_continuity_core.incarnations VALUES(anchor,candidate,instance);
    INSERT INTO dispatch_continuity_core.confirmations(anchor_id,recovery_id) VALUES(anchor,recovery);
    UPDATE dispatch_continuity_core.heads h SET incarnation=candidate,pending=NULL WHERE h.anchor_id=anchor;
END $$;
COMMENT ON FUNCTION dispatch_continuity_core.confirm(UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT)
    IS 'Owner confirms a live restored-candidate receipt and freshly reconciled journal and fence against the exact frozen permit.';

REVOKE ALL ON ALL TABLES IN SCHEMA dispatch_continuity_core FROM PUBLIC,aprime_dispatch_continuity_reader;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA dispatch_continuity_core,dispatch_continuity_api FROM PUBLIC,aprime_dispatch_continuity_reader;
GRANT EXECUTE ON FUNCTION dispatch_continuity_api.require_active(UUID,UUID,TEXT,UUID,UUID,TEXT) TO aprime_dispatch_continuity_reader;
COMMIT;
