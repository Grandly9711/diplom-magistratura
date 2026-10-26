-- Admission authority hygiene over the historical 001-010 conformance chain.
-- Operator-owned qualification of current registry roles; not a production
-- migration, recovery of former identity history or a PostgreSQL restore fence.
BEGIN;
DO $$ BEGIN
    IF to_regprocedure('pipeline_admission.operation_projection(uuid)') IS NULL THEN
        RAISE EXCEPTION 'authority hygiene requires operation outcome 010' USING ERRCODE='23514'; END IF;
END $$;
LOCK TABLE pipeline_admission.principals,pipeline_admission.platform_coordinators,
    pipeline_admission.plans IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS(SELECT 1 FROM pipeline_admission.plans) THEN
        RAISE EXCEPTION 'authority hygiene requires no admitted plans' USING ERRCODE='23514'; END IF;
    IF EXISTS(SELECT 1 FROM pipeline_admission.principals p LEFT JOIN pg_catalog.pg_roles r ON r.rolname=p.login WHERE r.oid IS NULL) THEN
        RAISE EXCEPTION 'registered role missing during qualification' USING ERRCODE='23514'; END IF;
END $$;

-- This installation explicitly qualifies the operator's current registry.
-- A later role recreated under the same label does not acquire its OID pin.
ALTER TABLE pipeline_admission.principals ADD COLUMN role_oid OID;
UPDATE pipeline_admission.principals p SET role_oid=r.oid FROM pg_catalog.pg_roles r WHERE r.rolname=p.login;
ALTER TABLE pipeline_admission.principals ALTER COLUMN role_oid SET NOT NULL;
ALTER TABLE pipeline_admission.principals ADD UNIQUE(role_oid);
ALTER TABLE pipeline_admission.platform_coordinators ADD COLUMN role_oid OID;
UPDATE pipeline_admission.platform_coordinators p SET role_oid=r.oid FROM pg_catalog.pg_roles r WHERE r.rolname=p.login;
ALTER TABLE pipeline_admission.platform_coordinators ALTER COLUMN role_oid SET NOT NULL;
ALTER TABLE pipeline_admission.platform_coordinators ADD UNIQUE(role_oid);

CREATE OR REPLACE FUNCTION pipeline_admission.actor(purpose TEXT, scope UUID DEFAULT NULL)
RETURNS pipeline_admission.principals LANGUAGE plpgsql STABLE SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals;
BEGIN
    IF current_setting('transaction_isolation')<>'read committed' THEN
        RAISE EXCEPTION 'admission requires READ COMMITTED' USING ERRCODE='22023'; END IF;
    SELECT p.* INTO actor FROM pipeline_admission.principals p
      WHERE p.login=SESSION_USER AND p.role_oid=SESSION_USER::regrole::oid
        AND p.purpose=$1 AND ($2 IS NULL OR p.scope_id=$2);
    IF NOT FOUND THEN RAISE EXCEPTION 'admission principal/purpose/scope denied' USING ERRCODE='42501'; END IF;
    RETURN actor;
END $$;

-- 007's legacy session issuer performs its own principal lookup. Its wrapper
-- must apply the same OID barrier before delegating to that retained body.
ALTER FUNCTION pipeline_api.admit_session(UUID,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.admit_session(UUID,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT) RENAME TO admit_session_by_name;
CREATE FUNCTION pipeline_api.admit_session(iid UUID, rev BIGINT, sid UUID, rid UUID,
    ttl_ms INTEGER, config_digest TEXT, context_label TEXT) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE purpose TEXT;
BEGIN
    SELECT p.purpose INTO purpose FROM pipeline_admission.principals p
      WHERE p.login=SESSION_USER AND p.role_oid=SESSION_USER::regrole::oid AND p.purpose IN ('worker','observer');
    IF NOT FOUND THEN RAISE EXCEPTION 'admission principal session denied' USING ERRCODE='42501'; END IF;
    PERFORM pipeline_admission.actor(purpose);
    RETURN pipeline_admission.admit_session_by_name(iid,rev,sid,rid,ttl_ms,config_digest,context_label);
END $$;

ALTER FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) RENAME TO manage_admission_epoch_by_name;
CREATE FUNCTION pipeline_api.manage_admission_epoch(command UUID, expected BIGINT, kind TEXT,
    holder TEXT, ttl_ms INTEGER) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    PERFORM pipeline_admission.actor('coordinator');
    IF NOT EXISTS(SELECT 1 FROM pipeline_admission.platform_coordinators
        WHERE login=SESSION_USER AND role_oid=SESSION_USER::regrole::oid) THEN
        RAISE EXCEPTION 'global platform coordinator required' USING ERRCODE='42501'; END IF;
    RETURN pipeline_admission.manage_admission_epoch_by_name(command,expected,kind,holder,ttl_ms);
END $$;

-- ALTER/RENAME retains old direct LOGIN grants; new functions may inherit
-- DEFAULT PRIVILEGES. Neither is an alternate entry to the old NAME lookup.
DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
    FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_catalog.pg_proc p
      JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace WHERE
      (n.nspname='pipeline_admission' AND p.proname IN ('actor','admit_session_by_name','manage_admission_epoch_by_name')) OR
      (n.nspname='pipeline_api' AND p.proname IN ('admit_session','manage_admission_epoch')) LOOP
        EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
        FOR acl IN SELECT a.grantee FROM pg_catalog.pg_proc p CROSS JOIN LATERAL
          aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
          WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
            EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,
              CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
        END LOOP;
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.admit_session(UUID,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT)
    TO pipeline_writer,pipeline_observer;
GRANT EXECUTE ON FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) TO pipeline_coordinator;

-- Invoker helpers/triggers inherit definer rights even when a different role
-- owns the function. Cover every function in these managed schemas.
-- Preserve only already trusted managed schemas, force pg_catalog first and
-- pg_temp last. Reject unexpected search paths instead of accepting public or
-- caller-writable schemas. The fixed namespace list is this profile's boundary.
DO $$ DECLARE obj RECORD; configured TEXT; trusted TEXT[]; BEGIN
    FOR obj IN SELECT p.oid::regprocedure signature,p.proconfig FROM pg_catalog.pg_proc p
      JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
      WHERE n.nspname IN
        ('pipeline_core','pipeline_audit','pipeline_security','pipeline_api','pipeline_admission') LOOP
        SELECT substr(setting,length('search_path=')+1) INTO configured FROM unnest(obj.proconfig) setting
          WHERE setting LIKE 'search_path=%';
        trusted:=string_to_array(replace(coalesce(configured,'pg_catalog'),' ',''),',');
        IF EXISTS(SELECT 1 FROM unnest(trusted) schema_name WHERE schema_name NOT IN
            ('pg_catalog','pg_temp','pipeline_core','pipeline_audit','pipeline_security','pipeline_api','pipeline_admission')) THEN
            RAISE EXCEPTION 'untrusted owner function search_path' USING ERRCODE='23514'; END IF;
        trusted:=array_remove(array_remove(trusted,'pg_catalog'),'pg_temp');
        EXECUTE format('ALTER FUNCTION %s SET search_path TO %s',obj.signature,
            array_to_string(ARRAY['pg_catalog']||trusted||ARRAY['pg_temp'],','));
    END LOOP;
END $$;

COMMENT ON COLUMN pipeline_admission.principals.role_oid IS
'Operator-qualified PostgreSQL role object identity paired with the recorded login label. SESSION_USER must match both name and OID; rename/recreation fails closed until explicit operator requalification. This local OID is not an external identity, restore epoch or permanent global identifier.';
COMMENT ON COLUMN pipeline_admission.platform_coordinators.role_oid IS
'Separate operator pin for global-fence authority. Requalifying workload/coordinator principal registration alone cannot transfer this global capability to a new role object under the same name.';
COMMENT ON FUNCTION pipeline_admission.actor(TEXT,UUID) IS
'Private runtime authority lookup using SESSION_USER name and pinned role OID, exact purpose and optional scope under READ COMMITTED. SET ROLE/GUC labels do not choose identity. Missing, renamed, recreated or mismatched principals fail 42501; registration is operator-owned.';
COMMENT ON FUNCTION pipeline_api.admit_session(UUID,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT) IS
'Legacy worker/observer issuer with an OID-checked principal wrapper around unchanged 007 semantics. Session creation/replay cannot inherit stale registration by reusing a LOGIN label. Coordinator issuance and plan/session separation remain AD-03; this API still mints historical metadata, not TLS authority.';
COMMENT ON FUNCTION pipeline_admission.admit_session_by_name(UUID,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT) IS
'Private retained legacy session body, reachable only through the owner-owned OID-checking wrapper. Direct/default EXECUTE grants are removed; it is not an alternative authority boundary.';
COMMENT ON FUNCTION pipeline_api.manage_admission_epoch(UUID,BIGINT,TEXT,TEXT,INTEGER) IS
'Platform coordinator API checking current principal OID and a separate platform-registry OID before unchanged epoch CAS/replay logic. Reusing or requalifying only a coordinator LOGIN cannot inherit the old global capability. Failure changes no fence or lease; scoped leases remain TARGET.';
COMMENT ON FUNCTION pipeline_admission.manage_admission_epoch_by_name(UUID,BIGINT,TEXT,TEXT,INTEGER) IS
'Private retained 009 global platform wrapper. The public OID barrier authenticates before delegating; direct/default grants are removed. Historical global fence semantics and transaction/lock behavior are unchanged.';
COMMIT;
