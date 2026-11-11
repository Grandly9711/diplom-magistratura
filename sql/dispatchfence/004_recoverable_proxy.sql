-- Switch the installed journal to the explicit recoverable proxy profile.
BEGIN;
SET LOCAL ROLE aprime_dispatch_fence_owner;
CREATE FUNCTION dispatch_fence_core.anchor_journal(anchor UUID) RETURNS JSONB
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
    SELECT jsonb_agg(jsonb_build_object('AuthorityID',b.authority_id,'LineageID',b.lineage_id,
        'ScopeID',b.scope_id,'Digest',dispatch_fence_core.journal_head(b.authority_id,b.lineage_id,b.scope_id))
        ORDER BY b.authority_id,b.lineage_id,b.scope_id COLLATE "C")
    FROM dispatch_fence_core.anchored_scopes b WHERE b.anchor_id=anchor;
$$;
COMMENT ON FUNCTION dispatch_fence_core.anchor_journal(UUID)
    IS 'Owner reads the complete surviving journal roster and exact heads of one independently frozen anchor.';

CREATE FUNCTION dispatch_fence_api.burn_recoverable(
    aid UUID, lid UUID, sid TEXT, expected_epoch BIGINT, wid UUID, store UUID, domain TEXT,
    expected_principal TEXT, expected_request TEXT, expected_digest TEXT, marker UUID, invocation TEXT, expected_anchor UUID
) RETURNS TABLE(receipt dispatch_fence_core.uses, before_digest TEXT, after_digest TEXT)
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    SELECT * FROM dispatch_fence_api.burn_anchored(aid,lid,sid,expected_epoch,wid,store,domain,
        expected_principal,expected_request,expected_digest,marker,invocation,expected_anchor);
$$;
COMMENT ON FUNCTION dispatch_fence_api.burn_recoverable(UUID,UUID,TEXT,BIGINT,UUID,UUID,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,UUID)
    IS 'v3 proxy only, with its independently locked continuity gate and incarnation-aware anchor.';
REVOKE EXECUTE ON FUNCTION dispatch_fence_api.burn_anchored(UUID,UUID,TEXT,BIGINT,UUID,UUID,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,UUID)
    FROM PUBLIC,aprime_dispatch_fence_proxy;
REVOKE ALL ON FUNCTION dispatch_fence_api.burn_recoverable(UUID,UUID,TEXT,BIGINT,UUID,UUID,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,UUID) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dispatch_fence_api.burn_recoverable(UUID,UUID,TEXT,BIGINT,UUID,UUID,TEXT,TEXT,TEXT,TEXT,UUID,TEXT,UUID)
    TO aprime_dispatch_fence_proxy;
COMMIT;
