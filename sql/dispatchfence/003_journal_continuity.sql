-- Install only on a journal enrolled for the anchored proxy profile.
BEGIN;
SET LOCAL ROLE aprime_dispatch_fence_owner;

CREATE TABLE dispatch_fence_core.anchored_scopes (
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL,
    anchor_id UUID NOT NULL,
    PRIMARY KEY (authority_id, lineage_id, scope_id),
    FOREIGN KEY (authority_id, lineage_id, scope_id) REFERENCES dispatch_fence_core.scopes
);
COMMENT ON TABLE dispatch_fence_core.anchored_scopes
    IS 'Owner binds a quiesced scope to one independent anchor; active lifecycle is controlled at that anchor.';
CREATE TRIGGER immutable_anchor_binding BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_fence_core.anchored_scopes
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_fence_core.immutable();

CREATE FUNCTION dispatch_fence_core.anchor_controls_lifecycle() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF (OLD.epoch, OLD.opened) IS DISTINCT FROM (NEW.epoch, NEW.opened) AND EXISTS (
        SELECT 1 FROM dispatch_fence_core.anchored_scopes b
        WHERE (b.authority_id, b.lineage_id, b.scope_id) = (OLD.authority_id, OLD.lineage_id, OLD.scope_id)
    ) THEN
        RAISE EXCEPTION 'independent anchor controls this scope lifecycle' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER anchored_scope_lifecycle BEFORE UPDATE OF epoch, opened ON dispatch_fence_core.scopes
    FOR EACH ROW EXECUTE FUNCTION dispatch_fence_core.anchor_controls_lifecycle();

CREATE INDEX dispatch_uses_scope_sequence
ON dispatch_fence_core.uses(authority_id, lineage_id, scope_id, sequence DESC);

-- The journal is append-only. A prefix restore changes its last Use or
-- recovery ceremony, even when it retains the authority and scope UUIDs.
CREATE FUNCTION dispatch_fence_core.journal_head(aid UUID, lid UUID, sid TEXT)
RETURNS TEXT LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $$
    SELECT 'sha256:' || encode(sha256(convert_to(jsonb_build_array(
        'aprime-dispatch-journal/v1', s.authority_id, s.lineage_id, s.scope_id,
        s.store_id, s.domain_id, s.epoch, s.opened, b.anchor_id,
        (SELECT jsonb_build_array(r.epoch, r.event, r.ceremony, r.fence_digest, r.reconciliation_digest)
         FROM dispatch_fence_core.recovery r
         WHERE (r.authority_id, r.lineage_id, r.scope_id) = (aid, lid, sid)
         ORDER BY r.epoch DESC, (r.event = 'opened') DESC LIMIT 1),
        (SELECT jsonb_build_array(u.sequence, u.permit_id, u.work_id, u.epoch, u.marker_id,
                                  u.invocation_id, u.command_digest, u.used_by, u.used_oid)
         FROM dispatch_fence_core.uses u
         WHERE (u.authority_id, u.lineage_id, u.scope_id) = (aid, lid, sid)
         ORDER BY u.sequence DESC LIMIT 1)
    )::text, 'UTF8')), 'hex')
    FROM dispatch_fence_core.scopes s
    JOIN dispatch_fence_core.anchored_scopes b USING (authority_id, lineage_id, scope_id)
    WHERE (s.authority_id, s.lineage_id, s.scope_id) = (aid, lid, sid);
$$;
COMMENT ON FUNCTION dispatch_fence_core.journal_head(UUID, UUID, TEXT)
    IS 'Owner reads a reconciled baseline with the scope quiesced. Runtime uses this inside the same scope lock as burn.';

CREATE FUNCTION dispatch_fence_core.bind_anchor(aid UUID, lid UUID, sid TEXT, anchor UUID)
RETURNS TEXT LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    PERFORM dispatch_fence_core.primary_write();
    PERFORM 1 FROM dispatch_fence_core.scopes s
    WHERE (s.authority_id, s.lineage_id, s.scope_id) = (aid, lid, sid) AND s.opened FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'current open scope required for anchor enrollment' USING ERRCODE = '55000';
    END IF;
    INSERT INTO dispatch_fence_core.anchored_scopes VALUES (aid, lid, sid, anchor);
    RETURN dispatch_fence_core.journal_head(aid, lid, sid);
END $$;
COMMENT ON FUNCTION dispatch_fence_core.bind_anchor(UUID, UUID, TEXT, UUID)
    IS 'Owner binds one reconciled open scope under lock with dispatch quiesced. Seed this exact baseline at the independent anchor before enabling jobs.';

CREATE FUNCTION dispatch_fence_api.burn_anchored(
    aid UUID, lid UUID, sid TEXT, expected_epoch BIGINT, wid UUID, store UUID, domain TEXT,
    expected_principal TEXT, expected_request TEXT, expected_digest TEXT, marker UUID, invocation TEXT, expected_anchor UUID
) RETURNS TABLE(receipt dispatch_fence_core.uses, before_digest TEXT, after_digest TEXT)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    PERFORM dispatch_fence_core.primary_write();
    PERFORM 1 FROM dispatch_fence_core.scopes s
    WHERE (s.authority_id, s.lineage_id, s.scope_id) = (aid, lid, sid) FOR UPDATE;
    IF NOT FOUND OR NOT EXISTS (
        SELECT 1 FROM dispatch_fence_core.anchored_scopes b
        WHERE (b.authority_id, b.lineage_id, b.scope_id, b.anchor_id) = (aid, lid, sid, expected_anchor)
    ) THEN
        RAISE EXCEPTION 'bound dispatch anchor required' USING ERRCODE = '42501';
    END IF;
    before_digest := dispatch_fence_core.journal_head(aid, lid, sid);
    SELECT u.* INTO STRICT receipt
    FROM dispatch_fence_api.burn(aid, lid, sid, expected_epoch, wid, store, domain,
                                 expected_principal, expected_request, expected_digest, marker, invocation) u;
    after_digest := dispatch_fence_core.journal_head(aid, lid, sid);
    RETURN NEXT;
END $$;
COMMENT ON FUNCTION dispatch_fence_api.burn_anchored(UUID, UUID, TEXT, BIGINT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, UUID, TEXT, UUID)
    IS 'Proxy only. Holds the scope lock until COMMIT; the caller must confirm the independent anchor before committing or sending.';

REVOKE EXECUTE ON FUNCTION dispatch_fence_api.burn(UUID, UUID, TEXT, BIGINT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, UUID, TEXT)
    FROM PUBLIC, aprime_dispatch_fence_proxy;
REVOKE ALL ON FUNCTION dispatch_fence_api.burn_anchored(UUID, UUID, TEXT, BIGINT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, UUID, TEXT, UUID)
    FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dispatch_fence_api.burn_anchored(UUID, UUID, TEXT, BIGINT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, UUID, TEXT, UUID)
    TO aprime_dispatch_fence_proxy;
COMMIT;
