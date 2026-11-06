-- Initial-attempt-only prototype over authority.sql + projection.sql +
-- writecontext/kernel.sql. Fresh empty Attempt/journal tables only. No retry,
-- lifecycle advance, dispatch, Witness verification or production migration.
BEGIN;
CREATE ROLE initial_attempt_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
SET LOCAL ROLE read_kernel_owner;
DO $$ BEGIN
  IF EXISTS(SELECT 1 FROM read_core.attempts) OR EXISTS(SELECT 1 FROM read_core.journal) THEN
    RAISE EXCEPTION 'initial overlay requires empty Attempt and journal tables' USING ERRCODE='23514';
  END IF;
END $$;
-- A logical store maps to one domain here; another store may reuse a local ID.
ALTER TABLE read_core.attempts ADD CONSTRAINT initial_attempt_store_id_unique UNIQUE(domain_id,attempt_id);

-- BEGIN FUNCTIONS
CREATE OR REPLACE FUNCTION write_api.initial_keys(v jsonb, keys text[])
RETURNS boolean LANGUAGE sql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $$
  SELECT CASE WHEN jsonb_typeof(v)='object' THEN coalesce(v ?& keys AND v-keys='{}'::jsonb,false) ELSE false END;
$$;
CREATE OR REPLACE FUNCTION write_api.initial_ref(v jsonb)
RETURNS boolean LANGUAGE sql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $$
  -- Deliberately narrow printable-ASCII reference profile, without remapping.
  SELECT coalesce(jsonb_typeof(v)='string' AND (v#>>'{}') COLLATE "C" ~ '^[!-~]+$',false);
$$;
CREATE OR REPLACE FUNCTION write_api.initial_plan_valid(v jsonb)
RETURNS boolean LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $$
DECLARE i jsonb; t jsonb; p jsonb; k text;
BEGIN
  IF NOT write_api.initial_keys(v,ARRAY['Intent','Kind','Precondition']) THEN RETURN false; END IF;
  i:=v->'Intent'; t:=i->'Target'; p:=v->'Precondition';
  IF NOT write_api.initial_keys(i,ARRAY['Target','IntentRef','IntentRevision','PrincipalRef','ClientRequestID','Transport','OwnerRef','ArtifactAuthorizationRef','DesiredStateRef']) OR
     NOT write_api.initial_keys(t,ARRAY['ClusterIdentity','Namespace','APIVersion','Kind','Name','Container']) OR
     NOT write_api.initial_keys(p,ARRAY['Presence','ObservationRef','BindingRef','UID','ResourceVersion','OwnerRef']) THEN RETURN false; END IF;
  FOREACH k IN ARRAY ARRAY['IntentRef','PrincipalRef','ClientRequestID','Transport','OwnerRef','ArtifactAuthorizationRef','DesiredStateRef'] LOOP
    IF NOT write_api.initial_ref(i->k) THEN RETURN false; END IF;
  END LOOP;
  IF jsonb_typeof(i->'IntentRevision') IS DISTINCT FROM 'number' OR (i->>'IntentRevision')!~'^[0-9]{1,19}$' THEN RETURN false; END IF;
  IF (i->>'IntentRevision')::numeric>9223372036854775807 THEN RETURN false; END IF;
  IF i->>'Transport' NOT IN ('direct_mtls','tor_exit_tls','tor_onion_mtls') THEN RETURN false; END IF;
  FOREACH k IN ARRAY ARRAY['ClusterIdentity','Namespace','APIVersion','Kind','Name','Container'] LOOP
    IF NOT write_api.initial_ref(t->k) THEN RETURN false; END IF;
  END LOOP;
  IF t->>'APIVersion'<>'apps/v1' OR t->>'Kind'<>'Deployment' OR
     length(t->>'Namespace')>63 OR (t->>'Namespace')!~'^[a-z0-9]([-a-z0-9]*[a-z0-9])?$' OR
     length(t->>'Name')>253 OR (t->>'Name')!~'^[a-z0-9]([-a-z0-9]*[a-z0-9])?([.][a-z0-9]([-a-z0-9]*[a-z0-9])?)*$' OR
     length(t->>'Container')>63 OR (t->>'Container')!~'^[a-z0-9]([-a-z0-9]*[a-z0-9])?$' THEN RETURN false; END IF;
  FOREACH k IN ARRAY ARRAY['Presence','ObservationRef','BindingRef','UID','ResourceVersion','OwnerRef'] LOOP
    IF jsonb_typeof(p->k) IS DISTINCT FROM 'string' THEN RETURN false; END IF;
  END LOOP;
  IF NOT write_api.initial_ref(p->'ObservationRef') OR p->'OwnerRef' IS DISTINCT FROM i->'OwnerRef' THEN RETURN false; END IF;
  IF v->>'Kind'='create' THEN
    RETURN p->>'Presence'='must_be_absent' AND p->>'BindingRef'='' AND p->>'UID'='' AND p->>'ResourceVersion'='';
  ELSIF v->>'Kind'='ssa_update' THEN
    RETURN p->>'Presence'='must_be_owned' AND write_api.initial_ref(p->'BindingRef') AND write_api.initial_ref(p->'UID') AND write_api.initial_ref(p->'ResourceVersion');
  END IF;
  RETURN false;
END;
$$;

CREATE OR REPLACE FUNCTION write_api.commit_initial_attempt(
  p_store uuid,p_schema integer,p_canonicalization integer,
  p_domain uuid,p_placement uuid,p_scope uuid,p_cluster uuid,
  p_worker text,p_epoch bigint,p_operation uuid,p_effect uuid,p_plan uuid,
  p_operation_version bigint,p_effect_version bigint,p_attempt uuid
) RETURNS void LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $$
DECLARE locked jsonb; content jsonb; intent jsonb; target_value jsonb;
  zero_basis constant jsonb:='{"Kind":"","Reference":"","Binding":{"OperationID":"","EffectID":"","PlanID":"","AttemptID":""}}';
BEGIN
  IF p_attempt IS NULL OR p_effect_version IS DISTINCT FROM 0 THEN
    RAISE EXCEPTION 'initial attempt profile rejected' USING ERRCODE='PIA01';
  END IF;
  locked:=write_api.lock_attempt_context(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,p_operation_version,p_effect_version);
  SELECT pn.payload,op.accepted_intent INTO STRICT content,intent
    FROM read_core.plans pn JOIN read_core.operations op USING(domain_id,placement_id,operation_id)
   WHERE pn.domain_id=p_domain AND pn.placement_id=p_placement AND pn.operation_id=p_operation AND pn.plan_id=p_plan
     AND NOT op.cancel_requested AND NOT op.superseded;
  IF NOT write_api.initial_plan_valid(content) OR intent IS DISTINCT FROM content->'Intent' THEN
    RAISE EXCEPTION 'initial attempt stored context rejected' USING ERRCODE='PIA02';
  END IF;
  target_value:=intent->'Target';
  IF NOT EXISTS(SELECT 1 FROM read_core.placements pl JOIN read_core.physical_clusters pc USING(domain_id,cluster_id)
    WHERE pl.domain_id=p_domain AND pl.placement_id=p_placement AND pl.scope_id=p_scope AND pc.cluster_id=p_cluster
      AND pc.cluster_identity=target_value->>'ClusterIdentity' AND pl.namespace=target_value->>'Namespace' AND pl.deployment=target_value->>'Name') THEN
    RAISE EXCEPTION 'initial attempt stored context rejected' USING ERRCODE='PIA02';
  END IF;
  IF EXISTS(SELECT 1 FROM read_core.attempts WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect) OR
     EXISTS(SELECT 1 FROM read_core.journal WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect) THEN
    RAISE EXCEPTION 'initial attempt history is not empty' USING ERRCODE='PIA03';
  END IF;
  INSERT INTO read_core.attempts(domain_id,placement_id,operation_id,effect_id,attempt_id,version,state,number,dispatch,guard_basis,reservation_ref,command_basis,receipt_basis,outcome_basis)
    VALUES(p_domain,p_placement,p_operation,p_effect,p_attempt,0,'proposed',1,'not_committed',zero_basis,'',zero_basis,zero_basis,zero_basis);
  UPDATE read_core.effects SET version=version+1 WHERE domain_id=p_domain AND placement_id=p_placement AND operation_id=p_operation AND effect_id=p_effect AND version=0;
  IF NOT FOUND THEN RAISE EXCEPTION 'initial attempt conflict' USING ERRCODE='PIA03'; END IF;
  INSERT INTO read_core.journal(domain_id,placement_id,operation_id,effect_id,attempt_id,seq,payload,kind,attempt_version,input_value)
    VALUES(p_domain,p_placement,p_operation,p_effect,p_attempt,1,
      jsonb_build_object('actor_worker_id',p_worker,'actor_epoch',p_epoch,'actor_role_oid',SESSION_USER::pg_catalog.regrole::oid,'recorded_at',clock_timestamp()),
      'begin_attempt',0,jsonb_build_object('Event','','Basis',zero_basis,'ReservationRef',''));
  -- Unique-index/FK/trigger waits can occur AFTER the initial lease check.
  -- Repeat the protected checks after the last DML; an expiry rolls it ALL back.
  PERFORM write_api.lock_attempt_context(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,p_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,p_operation_version,1);
EXCEPTION WHEN no_data_found THEN
  RAISE EXCEPTION 'initial attempt stored context rejected' USING ERRCODE='PIA02';
WHEN unique_violation THEN
  RAISE EXCEPTION 'initial attempt conflict' USING ERRCODE='PIA03';
END;
$$;
COMMENT ON FUNCTION write_api.commit_initial_attempt(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint,uuid) IS
  'Initial-only scoped writer. Caller supplies key/CAS/AttemptID, never aggregate/state/Input. Derives first Proposed + zero-Input genesis + Effect v1 atomically. Return precedes caller COMMIT; no retry/dispatch/release. Printable-ASCII plan refs only.';

CREATE OR REPLACE FUNCTION write_api.initial_commit_profile_guard()
RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
  IF current_setting('synchronous_commit')<>'on' THEN
    RAISE EXCEPTION 'initial attempt commit profile rejected' USING ERRCODE='PIA04';
  END IF;
  RETURN NULL;
END;
$$;
CREATE OR REPLACE FUNCTION write_api.initial_journal_immutable()
RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
  RAISE EXCEPTION 'initial journal is append-only' USING ERRCODE='55000';
END;
$$;
REVOKE ALL ON FUNCTION write_api.initial_keys(jsonb,text[]),write_api.initial_ref(jsonb),write_api.initial_plan_valid(jsonb),
  write_api.initial_commit_profile_guard(),write_api.initial_journal_immutable(),
  write_api.commit_initial_attempt(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint,uuid) FROM PUBLIC;
GRANT USAGE ON SCHEMA write_api TO initial_attempt_writer;
GRANT EXECUTE ON FUNCTION write_api.commit_initial_attempt(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,bigint,bigint,uuid) TO initial_attempt_writer;
-- END FUNCTIONS

CREATE CONSTRAINT TRIGGER initial_commit_profile AFTER INSERT ON read_core.attempts
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION write_api.initial_commit_profile_guard();
COMMENT ON TRIGGER initial_commit_profile ON read_core.attempts IS
  'Accidental post-call profile change guard only. SET CONSTRAINTS IMMEDIATE can move this check earlier; trusted adapter must keep the profile through COMMIT.';
CREATE TRIGGER initial_journal_rows BEFORE UPDATE OR DELETE ON read_core.journal
  FOR EACH ROW EXECUTE FUNCTION write_api.initial_journal_immutable();
CREATE TRIGGER initial_journal_truncate BEFORE TRUNCATE ON read_core.journal
  FOR EACH STATEMENT EXECUTE FUNCTION write_api.initial_journal_immutable();
RESET ROLE;
COMMIT;
