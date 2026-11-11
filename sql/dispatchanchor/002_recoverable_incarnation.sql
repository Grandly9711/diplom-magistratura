-- Enable only with the independently pinned v3 continuity gate.
BEGIN;
GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO aprime_dispatch_anchor_owner;
SET LOCAL ROLE aprime_dispatch_anchor_owner;
CREATE TABLE dispatch_anchor_core.incarnations (
    anchor_id UUID NOT NULL,
    incarnation UUID NOT NULL,
    instance TEXT NOT NULL CHECK (instance ~ '^[0-9]{1,20}:[0-9]{1,10}$'),
    PRIMARY KEY (anchor_id, incarnation),
    UNIQUE (anchor_id, instance)
);
CREATE TABLE dispatch_anchor_core.incarnation_heads (
    anchor_id UUID PRIMARY KEY,
    incarnation UUID NOT NULL,
    FOREIGN KEY (anchor_id, incarnation) REFERENCES dispatch_anchor_core.incarnations
);
CREATE TABLE dispatch_anchor_core.restores (
    anchor_id UUID NOT NULL,
    recovery_id UUID NOT NULL UNIQUE,
    previous_incarnation UUID NOT NULL,
    incarnation UUID NOT NULL,
    checkpoint_digest TEXT NOT NULL CHECK (checkpoint_digest ~ '^sha256:[a-f0-9]{64}$'),
    PRIMARY KEY (anchor_id, incarnation),
    FOREIGN KEY (anchor_id, previous_incarnation) REFERENCES dispatch_anchor_core.incarnations,
    FOREIGN KEY (anchor_id, incarnation) REFERENCES dispatch_anchor_core.incarnations
);
CREATE TABLE dispatch_anchor_core.restore_writers (
    anchor_id UUID NOT NULL,
    incarnation UUID NOT NULL,
    authority_id UUID NOT NULL,
    lineage_id UUID NOT NULL,
    scope_id TEXT NOT NULL,
    login NAME NOT NULL,
    login_oid OID NOT NULL,
    PRIMARY KEY (anchor_id, incarnation, authority_id, lineage_id, scope_id),
    UNIQUE (anchor_id, incarnation, login),
    UNIQUE (anchor_id, incarnation, login_oid),
    FOREIGN KEY (anchor_id, incarnation) REFERENCES dispatch_anchor_core.restores,
    FOREIGN KEY (anchor_id, authority_id, lineage_id, scope_id) REFERENCES dispatch_anchor_core.scopes
);
COMMENT ON TABLE dispatch_anchor_core.restore_writers
    IS 'A distinct fresh LOGIN/OID for each previously active scope of a staged incarnation.';
CREATE TRIGGER immutable_anchor_restore_writers BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_anchor_core.restore_writers
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_anchor_core.immutable();
CREATE TRIGGER immutable_anchor_incarnations BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_anchor_core.incarnations
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_anchor_core.immutable();
CREATE TRIGGER immutable_anchor_restores BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_anchor_core.restores
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_anchor_core.immutable();

CREATE FUNCTION dispatch_anchor_core.instance() RETURNS TEXT
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
    SELECT s.system_identifier::TEXT||':'||d.oid::TEXT FROM pg_control_system() s CROSS JOIN pg_database d
    WHERE d.datname=current_database();
$$;
COMMENT ON FUNCTION dispatch_anchor_core.instance()
    IS 'Physical PostgreSQL system identity and database OID. A logical restore to another database requires explicit re-enrollment.';

CREATE FUNCTION dispatch_anchor_core.checkpoint(anchor UUID) RETURNS TEXT
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp SET timezone='UTC' AS $$
    SELECT 'sha256:'||encode(sha256(convert_to(jsonb_build_array(
        'aprime-anchor-recovery-checkpoint/v1', anchor, h.incarnation,
        (SELECT jsonb_agg(to_jsonb(i) ORDER BY i.incarnation)
         FROM dispatch_anchor_core.incarnations i WHERE i.anchor_id=anchor),
        (SELECT jsonb_agg(to_jsonb(s) ORDER BY s.authority_id,s.lineage_id,s.scope_id COLLATE "C")
         FROM dispatch_anchor_core.scopes s WHERE s.anchor_id=anchor),
        (SELECT jsonb_agg(to_jsonb(e) ORDER BY e.authority_id,e.lineage_id,e.scope_id COLLATE "C",e.revision)
         FROM dispatch_anchor_core.history e WHERE e.anchor_id=anchor),
        (SELECT jsonb_agg(to_jsonb(p) ORDER BY p.authority_id,p.lineage_id,p.scope_id COLLATE "C",p.login::TEXT COLLATE "C")
         FROM dispatch_anchor_core.principals p WHERE p.anchor_id=anchor),
        (SELECT jsonb_agg(to_jsonb(r) ORDER BY r.incarnation)
         FROM dispatch_anchor_core.restores r WHERE r.anchor_id=anchor),
        (SELECT jsonb_agg(to_jsonb(w) ORDER BY w.incarnation,w.authority_id,w.lineage_id,w.scope_id COLLATE "C")
         FROM dispatch_anchor_core.restore_writers w WHERE w.anchor_id=anchor)
    )::TEXT,'UTF8')),'hex')
    FROM dispatch_anchor_core.incarnation_heads h WHERE h.anchor_id=anchor;
$$;
COMMENT ON FUNCTION dispatch_anchor_core.checkpoint(UUID)
    IS 'Owner exports a deterministic digest of the complete frozen anchor history, bindings, principals and halted scopes.';

CREATE FUNCTION dispatch_anchor_core.prepare_restore(
    anchor UUID, recovery UUID, previous UUID, candidate UUID, instance_pin TEXT, expected_checkpoint TEXT, writers JSONB
) RETURNS VOID LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE prior_instance TEXT;
        enrolled BIGINT;
BEGIN
    PERFORM dispatch_anchor_core.primary_write();
    SELECT i.instance INTO prior_instance
    FROM dispatch_anchor_core.incarnation_heads h JOIN dispatch_anchor_core.incarnations i USING(anchor_id,incarnation)
    WHERE (h.anchor_id,h.incarnation)=(anchor,previous) FOR UPDATE OF h;
    IF NOT FOUND OR instance_pin IS DISTINCT FROM dispatch_anchor_core.instance()
       OR prior_instance=instance_pin OR previous=candidate THEN
        RAISE EXCEPTION 'restored anchor does not match the independent checkpoint or instance' USING ERRCODE='55000';
    END IF;
    PERFORM 1 FROM dispatch_anchor_core.scopes s WHERE s.anchor_id=anchor FOR UPDATE;
    IF expected_checkpoint IS NULL OR expected_checkpoint IS DISTINCT FROM dispatch_anchor_core.checkpoint(anchor) THEN
        RAISE EXCEPTION 'restored anchor does not match the independent checkpoint or instance' USING ERRCODE='55000';
    END IF;
    IF jsonb_typeof(writers) IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'exact fresh writer roster required' USING ERRCODE='22023';
    END IF;
    INSERT INTO dispatch_anchor_core.incarnations VALUES(anchor,candidate,instance_pin);
    INSERT INTO dispatch_anchor_core.restores VALUES(anchor,recovery,previous,candidate,expected_checkpoint);
    INSERT INTO dispatch_anchor_core.restore_writers(anchor_id,incarnation,authority_id,lineage_id,scope_id,login,login_oid)
    SELECT s.anchor_id,candidate,s.authority_id,s.lineage_id,s.scope_id,r.rolname,r.oid
    FROM jsonb_to_recordset(writers) w(authority_id UUID,lineage_id UUID,scope_id TEXT,login TEXT)
    JOIN dispatch_anchor_core.scopes s USING(authority_id,lineage_id,scope_id)
    JOIN pg_roles r ON r.rolname::TEXT=w.login
    WHERE s.anchor_id=anchor AND s.halted_at IS NULL AND r.rolcanlogin
      AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
      AND pg_has_role(r.oid,'aprime_dispatch_anchor_writer','MEMBER')
      AND NOT pg_has_role(r.oid,'aprime_dispatch_anchor_owner','MEMBER')
      AND NOT EXISTS(SELECT 1 FROM dispatch_anchor_core.principals p
                     WHERE p.anchor_id=anchor AND (p.login=r.rolname OR p.login_oid=r.oid));
    GET DIAGNOSTICS enrolled = ROW_COUNT;
    IF enrolled<>jsonb_array_length(writers) OR enrolled<>(
        SELECT count(*) FROM dispatch_anchor_core.scopes s WHERE s.anchor_id=anchor AND s.halted_at IS NULL
    ) THEN
        RAISE EXCEPTION 'exact fresh writer roster required' USING ERRCODE='42501';
    END IF;
    INSERT INTO dispatch_anchor_core.principals(anchor_id,authority_id,lineage_id,scope_id,login,login_oid)
    SELECT w.anchor_id,w.authority_id,w.lineage_id,w.scope_id,w.login,w.login_oid
    FROM dispatch_anchor_core.restore_writers w WHERE (w.anchor_id,w.incarnation)=(anchor,candidate);
    UPDATE dispatch_anchor_core.incarnation_heads h SET incarnation=candidate WHERE h.anchor_id=anchor;
END $$;
COMMENT ON FUNCTION dispatch_anchor_core.prepare_restore(UUID,UUID,UUID,UUID,TEXT,TEXT,JSONB)
    IS 'Operator stages one exact external checkpoint on a distinct database with fresh scope-specific LOGIN/OIDs. External confirmation still required.';

CREATE FUNCTION dispatch_anchor_api.advance_recoverable(
    anchor UUID, aid UUID, lid UUID, sid TEXT, before_digest TEXT, after_digest TEXT, incarnation_pin UUID, instance_pin TEXT
) RETURNS TEXT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    PERFORM dispatch_anchor_core.primary_write();
    PERFORM 1 FROM dispatch_anchor_core.incarnation_heads h JOIN dispatch_anchor_core.incarnations i USING(anchor_id,incarnation)
    WHERE (h.anchor_id,h.incarnation,i.instance)=(anchor,incarnation_pin,instance_pin)
      AND i.instance=dispatch_anchor_core.instance()
      AND (NOT EXISTS(SELECT 1 FROM dispatch_anchor_core.restores r
                      WHERE (r.anchor_id,r.incarnation)=(anchor,incarnation_pin))
           OR EXISTS(SELECT 1 FROM dispatch_anchor_core.restore_writers w
                     WHERE (w.anchor_id,w.incarnation,w.authority_id,w.lineage_id,w.scope_id)=(anchor,incarnation_pin,aid,lid,sid)
                       AND w.login=SESSION_USER AND w.login_oid=SESSION_USER::regrole::oid))
    FOR SHARE OF h;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'active anchor instance, incarnation and writer required' USING ERRCODE='55000';
    END IF;
    RETURN dispatch_anchor_api.advance(anchor,aid,lid,sid,before_digest,after_digest);
END $$;
COMMENT ON FUNCTION dispatch_anchor_api.advance_recoverable(UUID,UUID,UUID,TEXT,TEXT,TEXT,UUID,TEXT)
    IS 'v3 proxy only, pinned to actual database identity and current incarnation. Restored instances require a fresh LOGIN/OID.';

REVOKE EXECUTE ON FUNCTION dispatch_anchor_api.advance(UUID,UUID,UUID,TEXT,TEXT,TEXT)
    FROM PUBLIC,aprime_dispatch_anchor_writer;
REVOKE ALL ON FUNCTION dispatch_anchor_api.advance_recoverable(UUID,UUID,UUID,TEXT,TEXT,TEXT,UUID,TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dispatch_anchor_api.advance_recoverable(UUID,UUID,UUID,TEXT,TEXT,TEXT,UUID,TEXT)
    TO aprime_dispatch_anchor_writer;
COMMIT;
