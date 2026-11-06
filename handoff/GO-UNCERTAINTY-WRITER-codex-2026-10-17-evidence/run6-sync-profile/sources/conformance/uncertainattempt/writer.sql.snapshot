-- Prototype: only the FIRST Executing Attempt with the exact three-entry
-- Begin/GuardAllow/DispatchCommitted prefix. Install on the frozen read/write
-- fixtures in a new disposable DB. No dispatch, retry, proof or hold release.
BEGIN;
CREATE ROLE uncertainty_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
SET LOCAL ROLE read_kernel_owner;

-- BEGIN FUNCTIONS
CREATE OR REPLACE FUNCTION write_api.lock_uncertainty_context(
  p_store uuid,p_schema integer,p_canonicalization integer,
  p_domain uuid,p_placement uuid,p_scope uuid,p_cluster uuid,
  p_worker text,p_epoch bigint,p_operation uuid,p_effect uuid,p_plan uuid,
  p_operation_version bigint,p_effect_version bigint
) RETURNS void LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $$
DECLARE claim_row read_core.coordination_scopes%ROWTYPE;
  operation_row read_core.operations%ROWTYPE; effect_row read_core.effects%ROWTYPE;
BEGIN
  IF pg_catalog.pg_is_in_recovery() OR current_setting('transaction_isolation')<>'read committed' OR
     current_setting('transaction_read_only')<>'off' OR current_setting('synchronous_commit')<>'on' THEN
    RAISE EXCEPTION 'uncertainty profile rejected' USING ERRCODE='PDU01';
  END IF;
  IF p_epoch IS NULL OR p_epoch<=0 OR p_operation_version IS NULL OR p_operation_version<0 OR
     p_effect_version IS NULL OR p_effect_version<0 THEN
    RAISE EXCEPTION 'uncertainty context rejected' USING ERRCODE='PDU02';
  END IF;
  PERFORM write_api.require_scope(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_operation,p_effect,p_plan);
  -- Same parent-first order as new work. Closing the gate does not ban
  -- classification, and no gate version or Open predicate is dispatch authority.
  PERFORM 1 FROM read_core.gates WHERE domain_id=p_domain AND cluster_id=p_cluster FOR UPDATE;
  IF NOT FOUND THEN RAISE no_data_found; END IF;
  SELECT * INTO STRICT claim_row FROM read_core.coordination_scopes
    WHERE domain_id=p_domain AND scope_id=p_scope FOR UPDATE;
  SELECT * INTO STRICT operation_row FROM read_core.operations
    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation FOR UPDATE;
  SELECT * INTO STRICT effect_row FROM read_core.effects
    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect FOR UPDATE;
  -- Recheck authorization and membership after waiting; never change the parent.
  PERFORM write_api.require_scope(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_operation,p_effect,p_plan);
  IF claim_row.holder_worker_id IS DISTINCT FROM p_worker OR claim_row.epoch<>p_epoch OR
     claim_row.lease_expires_at IS NULL OR claim_row.lease_expires_at<=clock_timestamp() OR
     operation_row.version<>p_operation_version OR effect_row.version<>p_effect_version OR
     operation_row.state NOT IN ('active','cancelled','superseded') OR
     NOT EXISTS(SELECT 1 FROM read_core.physical_clusters WHERE domain_id=p_domain AND cluster_id=p_cluster AND state='active') THEN
    RAISE EXCEPTION 'uncertainty context rejected' USING ERRCODE='PDU02';
  END IF;
EXCEPTION WHEN no_data_found THEN
  RAISE EXCEPTION 'uncertainty context rejected' USING ERRCODE='PDU02';
END;
$$;
COMMENT ON FUNCTION write_api.lock_uncertainty_context(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint) IS
  'Private classification checkpoint: actual LOGIN/write scope; gate->claim->Operation->Effect locks; fresh lease, claim and two CAS tokens. Allows cancelled/superseded work and closed gates, requires active registration. No renewal, send or release; runtime has no EXECUTE.';

CREATE OR REPLACE FUNCTION write_api.record_dispatch_uncertainty(
  p_store uuid,p_schema integer,p_canonicalization integer,
  p_domain uuid,p_placement uuid,p_scope uuid,p_cluster uuid,
  p_worker text,p_epoch bigint,p_operation uuid,p_effect uuid,p_plan uuid,
  p_operation_version bigint,p_effect_version bigint,p_attempt uuid,p_attempt_version bigint
) RETURNS void LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $$
DECLARE a read_core.attempts%ROWTYPE; content jsonb; intent jsonb; history jsonb;
  binding jsonb; guard_value jsonb; command_value jsonb; expected_history jsonb;
  zero_basis constant jsonb:='{"Kind":"","Reference":"","Binding":{"OperationID":"","EffectID":"","PlanID":"","AttemptID":""}}';
  zero_input jsonb;
BEGIN
  IF p_attempt IS NULL OR p_attempt_version IS DISTINCT FROM 2 OR p_effect_version IS DISTINCT FROM 3 THEN
    RAISE EXCEPTION 'uncertainty prefix profile rejected' USING ERRCODE='PDU03';
  END IF;
  PERFORM write_api.lock_uncertainty_context(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,p_operation_version,p_effect_version);
  SELECT * INTO STRICT a FROM read_core.attempts WHERE domain_id=p_domain AND placement_id=p_placement
    AND operation_id=p_operation AND effect_id=p_effect AND attempt_id=p_attempt FOR UPDATE;
  IF a.version<>p_attempt_version OR a.state<>'executing' OR a.number<>1 OR a.dispatch<>'may_have_been_sent' OR
     a.receipt_basis IS DISTINCT FROM zero_basis OR a.outcome_basis IS DISTINCT FROM zero_basis OR
     (SELECT count(*) FROM read_core.attempts WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect)<>1 OR
     EXISTS(SELECT 1 FROM read_core.completions WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect) THEN
    RAISE EXCEPTION 'uncertainty prefix rejected' USING ERRCODE='PDU03';
  END IF;
  binding:=jsonb_build_object('OperationID',p_operation,'EffectID',p_effect,'PlanID',p_plan,'AttemptID',p_attempt);
  guard_value:=jsonb_build_object('Kind','guard_decision','Reference',a.guard_basis->'Reference','Binding',binding);
  command_value:=jsonb_build_object('Kind','authorized_command','Reference',a.command_basis->'Reference','Binding',binding);
  IF a.guard_basis IS DISTINCT FROM guard_value OR a.command_basis IS DISTINCT FROM command_value OR
     NOT write_api.initial_ref(a.guard_basis->'Reference') OR NOT write_api.initial_ref(a.command_basis->'Reference') OR
     NOT write_api.initial_ref(to_jsonb(a.reservation_ref)) THEN
    RAISE EXCEPTION 'uncertainty prefix rejected' USING ERRCODE='PDU03';
  END IF;
  zero_input:=jsonb_build_object('Event','','Basis',zero_basis,'ReservationRef','');
  expected_history:=jsonb_build_array(
    jsonb_build_object('Kind','begin_attempt','AttemptID',p_attempt,'EffectVersion',1,'AttemptVersion',0,'Input',zero_input),
    jsonb_build_object('Kind','advance','AttemptID',p_attempt,'EffectVersion',2,'AttemptVersion',1,
      'Input',jsonb_build_object('Event','guard_allow','Basis',guard_value,'ReservationRef',a.reservation_ref)),
    jsonb_build_object('Kind','advance','AttemptID',p_attempt,'EffectVersion',3,'AttemptVersion',2,
      'Input',jsonb_build_object('Event','dispatch_committed','Basis',command_value,'ReservationRef','')));
  SELECT jsonb_agg(jsonb_build_object('Kind',kind,'AttemptID',attempt_id,'EffectVersion',seq,
    'AttemptVersion',attempt_version,'Input',input_value) ORDER BY seq) INTO history FROM read_core.journal
    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect;
  IF history IS DISTINCT FROM expected_history THEN
    RAISE EXCEPTION 'uncertainty journal rejected' USING ERRCODE='PDU03';
  END IF;
  -- Retained content is checked, never repaired from the caller or projection.
  SELECT pn.payload,op.accepted_intent INTO STRICT content,intent
    FROM read_core.plans pn JOIN read_core.operations op USING(domain_id,placement_id,operation_id)
    WHERE pn.domain_id=p_domain AND pn.placement_id=p_placement AND pn.operation_id=p_operation AND pn.plan_id=p_plan;
  IF NOT write_api.initial_plan_valid(content) OR intent IS DISTINCT FROM content->'Intent' OR
     NOT EXISTS(SELECT 1 FROM read_core.placements pl JOIN read_core.physical_clusters pc USING(domain_id,cluster_id)
       WHERE pl.domain_id=p_domain AND pl.placement_id=p_placement AND pl.scope_id=p_scope AND pc.cluster_id=p_cluster
         AND pc.cluster_identity=intent->'Target'->>'ClusterIdentity' AND pl.namespace=intent->'Target'->>'Namespace'
         AND pl.deployment=intent->'Target'->>'Name') THEN
    RAISE EXCEPTION 'uncertainty retained context rejected' USING ERRCODE='PDU02';
  END IF;
  UPDATE read_core.attempts SET state='indeterminate',version=version+1
    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect AND attempt_id=p_attempt;
  UPDATE read_core.effects SET version=version+1
    WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect;
  INSERT INTO read_core.journal(domain_id,placement_id,operation_id,effect_id,attempt_id,seq,payload,kind,attempt_version,input_value)
    VALUES(p_domain,p_placement,p_operation,p_effect,p_attempt,4,
      jsonb_build_object('actor_worker_id',p_worker,'actor_epoch',p_epoch,'actor_role_oid',SESSION_USER::pg_catalog.regrole::oid,'recorded_at',clock_timestamp()),
      'advance',3,jsonb_build_object('Event','dispatch_uncertain','Basis',zero_basis,'ReservationRef',''));
  -- DML/trigger waits may outlive the lease. Recheck after the LAST mutation.
  PERFORM write_api.lock_uncertainty_context(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,p_operation_version,4);
EXCEPTION WHEN no_data_found THEN
  RAISE EXCEPTION 'uncertainty prefix rejected' USING ERRCODE='PDU03';
END;
$$;
COMMENT ON FUNCTION write_api.record_dispatch_uncertainty(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint,uuid,bigint) IS
  'Narrow first-Attempt Executing->Indeterminate writer. Requires exact retained three-entry prefix; derives basis-free Advance, Attempt v3/Effect v4 atomically. Actual LOGIN scoped grant and live claim/CAS; no dispatch/NO_EFFECT/hold release. Return precedes caller COMMIT; ambiguity requires reload, never automatic retry.';
REVOKE ALL ON FUNCTION write_api.lock_uncertainty_context(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint),
  write_api.record_dispatch_uncertainty(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint,uuid,bigint) FROM PUBLIC;
GRANT USAGE ON SCHEMA write_api TO uncertainty_writer;
GRANT EXECUTE ON FUNCTION write_api.record_dispatch_uncertainty(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint,uuid,bigint) TO uncertainty_writer;
-- END FUNCTIONS
CREATE CONSTRAINT TRIGGER uncertainty_commit_profile AFTER UPDATE ON read_core.attempts
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION write_api.initial_commit_profile_guard();
COMMENT ON TRIGGER uncertainty_commit_profile ON read_core.attempts IS
  'Accidental post-call sync-off guard only; SET CONSTRAINTS IMMEDIATE bypass is unchanged. Trusted caller must preserve profile until COMMIT.';
RESET ROLE;
COMMIT;
