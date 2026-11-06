-- Historical Attempt read overlay; install over the frozen authority/projection
-- prototype in a fresh disposable database. No new writer or enrollment path.
BEGIN;
SET LOCAL ROLE read_kernel_owner;

CREATE OR REPLACE FUNCTION read_api.load_attempt_document(
  p_store uuid, p_schema integer, p_canonicalization integer,
  p_domain uuid, p_placement uuid, p_scope uuid,
  p_worker text, p_epoch bigint, p_operation uuid, p_effect uuid, p_plan uuid
) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp AS $$
DECLARE parent_cluster uuid; doc jsonb;
BEGIN
  IF pg_catalog.current_setting('transaction_isolation') <> 'read committed' OR
     pg_catalog.current_setting('transaction_read_only') <> 'on' OR pg_catalog.pg_is_in_recovery() THEN
    RAISE EXCEPTION 'read profile requires primary read-only READ COMMITTED' USING ERRCODE='PRA02';
  END IF;
  -- Resolve only the full placement/scope tuple, within this statement snapshot.
  -- No value is returned before the nested authenticated full-key read succeeds.
  SELECT pl.cluster_id INTO parent_cluster FROM read_core.placements pl
   WHERE pl.domain_id=p_domain AND pl.placement_id=p_placement AND pl.scope_id=p_scope;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'read key or authority rejected' USING ERRCODE='PRA03';
  END IF;
  -- TEST-HOOK after_parent: a fixture copy alone adds a server barrier.
  -- Reuse the existing STABLE projection and SESSION_USER/OID authorization.
  -- Its selector is internal, not a reserved AttemptID: all Attempt/journal rows
  -- are returned regardless of it. Drop the selected completion even if the zero
  -- UUID is a real Attempt, since this endpoint reports only Attempt metadata.
  doc := read_api.load_finalization_document(p_store,p_schema,p_canonicalization,
    p_domain,p_placement,p_scope,parent_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,
    '00000000-0000-0000-0000-000000000000'::uuid);
  RETURN doc || pg_catalog.jsonb_build_object('record',NULL);
END;
$$;
COMMENT ON FUNCTION read_api.load_attempt_document(uuid,integer,integer,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid) IS
  'Historical Attempt metadata using the existing v1 codec envelope, with record always null. Resolves registered parent from the full placement key, then delegates actual LOGIN/current-claim authority to the STABLE read kernel in the same snapshot. Closed/expired work remains readable. No proof verdict, renewal, writer or dispatch permission.';
REVOKE ALL ON FUNCTION read_api.load_attempt_document(uuid,integer,integer,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION read_api.load_attempt_document(uuid,integer,integer,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid) TO read_kernel_reader;
RESET ROLE;
COMMIT;
