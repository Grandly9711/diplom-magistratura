-- Require a current, unprivileged proxy LOGIN before the operator opens an epoch.
BEGIN;
SET LOCAL ROLE aprime_dispatch_fence_owner;

CREATE OR REPLACE FUNCTION dispatch_fence_core.open_scope(
    aid UUID, lid UUID, sid TEXT, expected_epoch BIGINT, ceremony_id UUID, fence TEXT, reconciliation TEXT
) RETURNS VOID LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    PERFORM dispatch_fence_core.primary_write();
    IF NOT EXISTS (
        SELECT 1 FROM dispatch_fence_core.principals p
        JOIN pg_roles r ON r.rolname = p.login AND r.oid = p.login_oid
        WHERE (p.authority_id, p.lineage_id, p.scope_id, p.epoch) = (aid, lid, sid, expected_epoch)
          AND r.rolcanlogin
          AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
          AND pg_has_role(r.oid, 'aprime_dispatch_fence_proxy', 'MEMBER')
          AND NOT pg_has_role(r.oid, 'aprime_dispatch_fence_owner', 'MEMBER')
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

COMMIT;
