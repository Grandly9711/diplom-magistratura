-- Experimental transaction checkpoint, NOT an AttemptStore writer/migration.
-- Install only over authority.sql in the runner's fresh disposable template.
-- A returned row is ephemeral metadata with locks in THIS transaction, never
-- an I/O permit, committed write, lease renewal or reusable authorization.
BEGIN;
CREATE ROLE write_context_caller NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA write_api AUTHORIZATION read_kernel_owner;
REVOKE ALL ON SCHEMA write_api FROM PUBLIC;
SET LOCAL ROLE read_kernel_owner;
CREATE TABLE read_security.write_scope_grants (
  role_oid oid NOT NULL REFERENCES read_security.principals,
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  scope_id uuid NOT NULL,
  PRIMARY KEY(role_oid,domain_id,placement_id,scope_id),
  FOREIGN KEY(domain_id,placement_id,scope_id)
    REFERENCES read_core.placements(domain_id,placement_id,scope_id)
);
COMMENT ON TABLE read_security.write_scope_grants IS
  'Operator-issued exact write-context grant. Existing read_scope grants never imply it. No runtime enrollment or grant mutation.';

-- BEGIN FUNCTIONS
CREATE OR REPLACE FUNCTION write_api.require_scope(
  p_store uuid,p_schema integer,p_canonicalization integer,
  p_domain uuid,p_placement uuid,p_scope uuid,p_cluster uuid,
  p_worker text,p_operation uuid,p_effect uuid,p_plan uuid
) RETURNS void LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $$
BEGIN
  PERFORM 1 FROM read_security.principals pr
    JOIN read_security.write_scope_grants acl ON acl.role_oid=pr.role_oid
    JOIN read_core.control_domains d ON d.domain_id=p_domain
    JOIN read_core.placements pl ON pl.domain_id=d.domain_id AND pl.placement_id=p_placement AND pl.scope_id=p_scope
    JOIN read_core.physical_clusters pc ON pc.domain_id=pl.domain_id AND pc.cluster_id=pl.cluster_id
    JOIN read_core.effects ef ON ef.domain_id=pl.domain_id AND ef.placement_id=pl.placement_id
      AND ef.operation_id=p_operation AND ef.effect_id=p_effect AND ef.plan_id=p_plan
   WHERE pr.role_oid=SESSION_USER::pg_catalog.regrole::oid AND pr.worker_id=p_worker
     AND acl.domain_id=p_domain AND acl.placement_id=p_placement AND acl.scope_id=p_scope
     AND d.store_uuid=p_store AND d.schema_version=p_schema AND d.canonicalization_version=p_canonicalization
     AND pc.cluster_id=p_cluster;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'write context key or authority rejected' USING ERRCODE='PWC02';
  END IF;
END;
$$;
COMMENT ON FUNCTION write_api.require_scope(uuid,integer,integer,uuid,uuid,uuid,uuid,text,uuid,uuid,uuid) IS
  'Private current-snapshot authorization helper. SESSION_USER and separate write grant plus full composite work path; fixed search_path. No runtime EXECUTE.';
REVOKE ALL ON FUNCTION write_api.require_scope(uuid,integer,integer,uuid,uuid,uuid,uuid,text,uuid,uuid,uuid) FROM PUBLIC;

CREATE OR REPLACE FUNCTION write_api.lock_attempt_context(
  p_store uuid,p_schema integer,p_canonicalization integer,
  p_domain uuid,p_placement uuid,p_scope uuid,p_cluster uuid,
  p_worker text,p_epoch bigint,p_operation uuid,p_effect uuid,p_plan uuid,
  p_operation_version bigint,p_effect_version bigint
) RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $$
DECLARE
  gate_row read_core.gates%ROWTYPE;
  claim_row read_core.coordination_scopes%ROWTYPE;
  operation_row read_core.operations%ROWTYPE;
  effect_row read_core.effects%ROWTYPE;
  checked_at timestamptz;
BEGIN
  IF pg_catalog.pg_is_in_recovery() OR
     pg_catalog.current_setting('transaction_isolation')<>'read committed' OR
     pg_catalog.current_setting('transaction_read_only')<>'off' OR
     pg_catalog.current_setting('synchronous_commit')<>'on' THEN
    RAISE EXCEPTION 'write context requires primary READ COMMITTED READ WRITE synchronous_commit=on' USING ERRCODE='PWC01';
  END IF;
  IF p_store IS NULL OR p_schema IS NULL OR p_schema<=0 OR p_canonicalization IS NULL OR p_canonicalization<=0 OR
     p_domain IS NULL OR p_placement IS NULL OR p_scope IS NULL OR p_cluster IS NULL OR
     p_worker IS NULL OR p_worker='' OR p_worker<>pg_catalog.btrim(p_worker) OR p_epoch IS NULL OR p_epoch<=0 OR
     p_operation IS NULL OR p_effect IS NULL OR p_plan IS NULL OR
     p_operation_version IS NULL OR p_operation_version<0 OR p_effect_version IS NULL OR p_effect_version<0 THEN
    RAISE EXCEPTION 'write context key or authority rejected' USING ERRCODE='PWC02';
  END IF;
  PERFORM write_api.require_scope(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_operation,p_effect,p_plan);
  -- LOCK gate: one shared parent, before any child row.
  SELECT * INTO STRICT gate_row FROM read_core.gates
    WHERE domain_id=p_domain AND cluster_id=p_cluster FOR UPDATE;
  -- LOCK claim
  SELECT * INTO STRICT claim_row FROM read_core.coordination_scopes
    WHERE domain_id=p_domain AND scope_id=p_scope FOR UPDATE;
  -- LOCK operation
  SELECT * INTO STRICT operation_row FROM read_core.operations
    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation FOR UPDATE;
  -- LOCK effect
  SELECT * INTO STRICT effect_row FROM read_core.effects
    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect FOR UPDATE;
  -- Re-resolve immutable membership and grants after waiting; never switch gate.
  PERFORM write_api.require_scope(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_operation,p_effect,p_plan);
  -- CLOCK after_locks: transaction/statement timestamps may predate lease expiry.
  checked_at:=pg_catalog.clock_timestamp();
  IF claim_row.holder_worker_id IS DISTINCT FROM p_worker OR claim_row.epoch<>p_epoch OR
     claim_row.lease_expires_at IS NULL OR claim_row.lease_expires_at<=checked_at OR
     operation_row.state<>'active' OR operation_row.version<>p_operation_version OR
     effect_row.version<>p_effect_version OR effect_row.plan_id<>p_plan OR
     NOT EXISTS(SELECT 1 FROM read_core.physical_clusters WHERE domain_id=p_domain AND cluster_id=p_cluster AND state='active') THEN
    RAISE EXCEPTION 'write context eligibility rejected' USING ERRCODE='PWC03';
  END IF;
  RETURN pg_catalog.jsonb_build_object('gate',pg_catalog.to_jsonb(gate_row),'claim',pg_catalog.to_jsonb(claim_row),
    'operation',pg_catalog.to_jsonb(operation_row),'effect',pg_catalog.to_jsonb(effect_row),'checked_at',checked_at);
EXCEPTION WHEN no_data_found THEN
  RAISE EXCEPTION 'write context key or authority rejected' USING ERRCODE='PWC02';
END;
$$;
COMMENT ON FUNCTION write_api.lock_attempt_context(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint) IS
  'Experimental pre-write checkpoint: separate LOGIN write grant, gate->claim->Operation->Effect locks, fresh lease/live holder and CAS. No write/Replay/commit/dispatch. Closed gate is metadata, not Open permission. Profile is checked at call only; caller owns tx and may invalidate it later.';
REVOKE ALL ON FUNCTION write_api.lock_attempt_context(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint) FROM PUBLIC;
GRANT USAGE ON SCHEMA write_api TO write_context_caller;
GRANT EXECUTE ON FUNCTION write_api.lock_attempt_context(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint) TO write_context_caller;
-- END FUNCTIONS
RESET ROLE;
COMMIT;
