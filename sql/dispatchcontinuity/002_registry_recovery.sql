-- A logical copy cannot serve the v3 gate with a copied active anchor row.
BEGIN;
GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO aprime_dispatch_continuity_owner;
SET LOCAL ROLE aprime_dispatch_continuity_owner;

CREATE FUNCTION dispatch_continuity_core.registry_instance() RETURNS TEXT
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
    SELECT s.system_identifier::TEXT||':'||d.oid::TEXT
    FROM pg_control_system() s CROSS JOIN pg_database d WHERE d.datname=current_database();
$$;

CREATE TABLE dispatch_continuity_core.registry_activations (
    recovery_id UUID PRIMARY KEY,
    backup_id UUID NOT NULL,
    previous_instance TEXT NOT NULL CHECK (previous_instance ~ '^[0-9]{1,20}:[0-9]{1,10}$'),
    instance TEXT NOT NULL UNIQUE CHECK (instance ~ '^[0-9]{1,20}:[0-9]{1,10}$'),
    archive_digest TEXT NOT NULL CHECK (archive_digest ~ '^sha256:[a-f0-9]{64}$'),
    checkpoint_digest TEXT NOT NULL CHECK (checkpoint_digest ~ '^sha256:[a-f0-9]{64}$'),
    anchor_checkpoint TEXT NOT NULL CHECK (anchor_checkpoint ~ '^sha256:[a-f0-9]{64}$'),
    journal_digest TEXT NOT NULL CHECK (journal_digest ~ '^sha256:[a-f0-9]{64}$'),
    fence_digest TEXT NOT NULL CHECK (fence_digest ~ '^sha256:[a-f0-9]{64}$'),
    confirmed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (instance<>previous_instance)
);
CREATE TABLE dispatch_continuity_core.registry_identity (
    singleton BOOLEAN PRIMARY KEY CHECK (singleton),
    registry_id UUID NOT NULL,
    instance TEXT NOT NULL CHECK (instance ~ '^[0-9]{1,20}:[0-9]{1,10}$'),
    recovery_id UUID REFERENCES dispatch_continuity_core.registry_activations
);
CREATE TABLE dispatch_continuity_core.registry_readers (
    recovery_id UUID NOT NULL REFERENCES dispatch_continuity_core.registry_activations,
    anchor_id UUID NOT NULL,
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL,
    login NAME NOT NULL,
    login_oid OID NOT NULL,
    PRIMARY KEY (recovery_id,anchor_id,authority_id,lineage_id,scope_id),
    UNIQUE (recovery_id,login),
    UNIQUE (recovery_id,login_oid),
    FOREIGN KEY (anchor_id) REFERENCES dispatch_continuity_core.heads
);
CREATE TRIGGER immutable_registry_activation BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_continuity_core.registry_activations
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_continuity_core.immutable();
CREATE TRIGGER immutable_registry_reader BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_continuity_core.registry_readers
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_continuity_core.immutable();
INSERT INTO dispatch_continuity_core.registry_identity VALUES(true,gen_random_uuid(),dispatch_continuity_core.registry_instance(),NULL);
COMMENT ON TABLE dispatch_continuity_core.registry_identity
    IS 'Exact database identity for the enrolled v3 gate. A logical restore keeps the old row and therefore refuses all runtime access.';
COMMENT ON TABLE dispatch_continuity_core.registry_readers
    IS 'Fresh scoped LOGIN/OIDs selected by the independent operator for one confirmed registry restore. Omitted scopes stay closed.';

CREATE FUNCTION dispatch_continuity_core.registry_checkpoint() RETURNS TEXT
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp SET timezone='UTC' AS $$
    SELECT 'sha256:'||encode(sha256(convert_to(jsonb_build_array(
        'aprime-dispatch-registry-checkpoint/v1',
        (SELECT to_jsonb(i) FROM dispatch_continuity_core.registry_identity i WHERE i.singleton),
        (SELECT jsonb_agg(to_jsonb(h) ORDER BY h.anchor_id) FROM dispatch_continuity_core.heads h),
        (SELECT jsonb_agg(to_jsonb(i) ORDER BY i.anchor_id,i.incarnation) FROM dispatch_continuity_core.incarnations i),
        (SELECT jsonb_agg(to_jsonb(p) ORDER BY p.anchor_id,p.authority_id,p.lineage_id,p.scope_id COLLATE "C",p.login::TEXT COLLATE "C")
         FROM dispatch_continuity_core.principals p),
        (SELECT jsonb_agg(to_jsonb(f) ORDER BY f.anchor_id,f.recovery_id) FROM dispatch_continuity_core.freezes f),
        (SELECT jsonb_agg(to_jsonb(p) ORDER BY p.anchor_id,p.recovery_id) FROM dispatch_continuity_core.permits p),
        (SELECT jsonb_agg(to_jsonb(c) ORDER BY c.anchor_id,c.recovery_id) FROM dispatch_continuity_core.confirmations c),
        (SELECT jsonb_agg(to_jsonb(a) ORDER BY a.recovery_id) FROM dispatch_continuity_core.registry_activations a),
        (SELECT jsonb_agg(to_jsonb(r) ORDER BY r.recovery_id,r.anchor_id,r.authority_id,r.lineage_id,r.scope_id COLLATE "C")
         FROM dispatch_continuity_core.registry_readers r)
    )::TEXT,'UTF8')),'hex');
$$;
COMMENT ON FUNCTION dispatch_continuity_core.registry_checkpoint()
    IS 'Owner hashes the complete logical registry, including pending freezes, historical grants and earlier activations.';

CREATE FUNCTION dispatch_continuity_core.backup_state() RETURNS JSONB
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
    SELECT jsonb_build_object('RegistryID',i.registry_id,'BoundInstance',i.instance,
        'Instance',dispatch_continuity_core.registry_instance(),'Checkpoint',dispatch_continuity_core.registry_checkpoint(),
        'Heads',(SELECT jsonb_agg(jsonb_build_object('AnchorID',h.anchor_id,'Incarnation',h.incarnation,
                     'Instance',a.instance,'Pending',h.pending) ORDER BY h.anchor_id)
                 FROM dispatch_continuity_core.heads h JOIN dispatch_continuity_core.incarnations a USING(anchor_id,incarnation)),
        'EligibleScopes',(SELECT COALESCE(jsonb_agg(to_jsonb(p) ORDER BY p.anchor_id,p.authority_id,p.lineage_id,p.scope_id COLLATE "C"),'[]'::JSONB)
             FROM (SELECT DISTINCT b.anchor_id,b.authority_id,b.lineage_id,b.scope_id
                   FROM dispatch_continuity_core.principals b JOIN pg_roles r ON (r.rolname,r.oid)=(b.login,b.login_oid)
                   WHERE r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
                     AND pg_has_role(r.oid,'aprime_dispatch_continuity_reader','MEMBER')
                     AND NOT pg_has_role(r.oid,'aprime_dispatch_continuity_owner','MEMBER')
                     AND (i.recovery_id IS NULL OR EXISTS (
                        SELECT 1 FROM dispatch_continuity_core.registry_readers x
                        WHERE (x.recovery_id,x.anchor_id,x.authority_id,x.lineage_id,x.scope_id,x.login,x.login_oid)=
                              (i.recovery_id,b.anchor_id,b.authority_id,b.lineage_id,b.scope_id,b.login,b.login_oid)
                     ))) p))
    FROM dispatch_continuity_core.registry_identity i WHERE i.singleton;
$$;
COMMENT ON FUNCTION dispatch_continuity_core.backup_state()
    IS 'Owner reads the exact registry fingerprint in the exported read-only pg_dump snapshot.';

ALTER FUNCTION dispatch_continuity_api.require_active(UUID,UUID,TEXT,UUID,UUID,TEXT) SET SCHEMA dispatch_continuity_core;
REVOKE EXECUTE ON FUNCTION dispatch_continuity_core.require_active(UUID,UUID,TEXT,UUID,UUID,TEXT)
    FROM PUBLIC,aprime_dispatch_continuity_reader;
CREATE FUNCTION dispatch_continuity_api.require_active(
    anchor UUID, incarnation_pin UUID, instance_pin TEXT, aid UUID, lid UUID, sid TEXT
) RETURNS BOOLEAN LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE active_recovery UUID;
BEGIN
    PERFORM dispatch_continuity_core.primary_write();
    SELECT i.recovery_id INTO active_recovery FROM dispatch_continuity_core.registry_identity i
    WHERE i.singleton AND i.instance=dispatch_continuity_core.registry_instance() FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'registry database instance requires independent confirmation' USING ERRCODE='55000';
    END IF;
    IF active_recovery IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM dispatch_continuity_core.registry_readers r
        WHERE (r.recovery_id,r.anchor_id,r.authority_id,r.lineage_id,r.scope_id)=(active_recovery,anchor,aid,lid,sid)
          AND r.login=SESSION_USER AND r.login_oid=SESSION_USER::regrole::oid
    ) THEN
        RAISE EXCEPTION 'current registry recovery LOGIN or scope denied' USING ERRCODE='42501';
    END IF;
    RETURN dispatch_continuity_core.require_active(anchor,incarnation_pin,instance_pin,aid,lid,sid);
END $$;
COMMENT ON FUNCTION dispatch_continuity_api.require_active(UUID,UUID,TEXT,UUID,UUID,TEXT)
    IS 'Runtime checks the actual registry instance and current scoped LOGIN before taking the existing anchor gate.';

CREATE FUNCTION dispatch_continuity_core.confirm_registry_restore(
    recovery UUID, backup UUID, previous TEXT, candidate TEXT, archive TEXT, expected_checkpoint TEXT,
    anchor_checkpoint TEXT, journal TEXT, fence TEXT, readers JSONB
) RETURNS VOID LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE enrolled BIGINT;
BEGIN
    PERFORM dispatch_continuity_core.primary_write();
    PERFORM 1 FROM dispatch_continuity_core.registry_identity i
    WHERE i.singleton AND i.instance=previous FOR UPDATE;
    IF NOT FOUND OR candidate IS DISTINCT FROM dispatch_continuity_core.registry_instance() OR candidate=previous
       OR expected_checkpoint IS DISTINCT FROM dispatch_continuity_core.registry_checkpoint() THEN
        RAISE EXCEPTION 'restored registry does not match the independent checkpoint or instance' USING ERRCODE='55000';
    END IF;
    IF jsonb_typeof(readers) IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'fresh scoped registry LOGIN roster required' USING ERRCODE='22023';
    END IF;
    INSERT INTO dispatch_continuity_core.registry_activations(
        recovery_id,backup_id,previous_instance,instance,archive_digest,checkpoint_digest,anchor_checkpoint,journal_digest,fence_digest)
    VALUES(recovery,backup,previous,candidate,archive,expected_checkpoint,anchor_checkpoint,journal,fence);
    INSERT INTO dispatch_continuity_core.registry_readers
    SELECT recovery,b.anchor_id,b.authority_id,b.lineage_id,b.scope_id,r.rolname,r.oid
    FROM jsonb_to_recordset(readers) b(anchor_id UUID,authority_id UUID,lineage_id UUID,scope_id TEXT,login TEXT)
    JOIN pg_roles r ON r.rolname::TEXT=b.login
    WHERE r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
      AND pg_has_role(r.oid,'aprime_dispatch_continuity_reader','MEMBER')
      AND NOT pg_has_role(r.oid,'aprime_dispatch_continuity_owner','MEMBER')
      AND EXISTS(SELECT 1 FROM dispatch_continuity_core.principals p
                 WHERE (p.anchor_id,p.authority_id,p.lineage_id,p.scope_id)=(b.anchor_id,b.authority_id,b.lineage_id,b.scope_id))
      AND NOT EXISTS(SELECT 1 FROM dispatch_continuity_core.principals p WHERE p.login=r.rolname OR p.login_oid=r.oid);
    GET DIAGNOSTICS enrolled=ROW_COUNT;
    IF enrolled=0 OR enrolled<>jsonb_array_length(readers) THEN
        RAISE EXCEPTION 'fresh scoped registry LOGIN roster required' USING ERRCODE='42501';
    END IF;
    INSERT INTO dispatch_continuity_core.principals
    SELECT r.anchor_id,r.authority_id,r.lineage_id,r.scope_id,r.login,r.login_oid
    FROM dispatch_continuity_core.registry_readers r WHERE r.recovery_id=recovery;
    UPDATE dispatch_continuity_core.registry_identity i
    SET instance=candidate,recovery_id=recovery WHERE i.singleton;
END $$;
COMMENT ON FUNCTION dispatch_continuity_core.confirm_registry_restore(UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,JSONB)
    IS 'Owner activates a distinct logical restore only after independently checking the exact archived state, surviving journals and old route fencing.';

REVOKE ALL ON ALL TABLES IN SCHEMA dispatch_continuity_core FROM PUBLIC,aprime_dispatch_continuity_reader;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA dispatch_continuity_core,dispatch_continuity_api FROM PUBLIC,aprime_dispatch_continuity_reader;
GRANT EXECUTE ON FUNCTION dispatch_continuity_api.require_active(UUID,UUID,TEXT,UUID,UUID,TEXT)
    TO aprime_dispatch_continuity_reader;
COMMIT;
