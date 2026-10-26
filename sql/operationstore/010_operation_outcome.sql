-- AD-05: closing admission is not proof of an external outcome.
-- Offline historical conformance upgrade after release scope admission.
BEGIN;
DO $$ BEGIN
    IF to_regprocedure('pipeline_admission.require_scoped_release(uuid,uuid,text)') IS NULL THEN
        RAISE EXCEPTION 'operation outcome requires release scope 009' USING ERRCODE='23514'; END IF;
END $$;
LOCK TABLE pipeline_admission.plans,pipeline_core.operations,pipeline_core.effect_attempts
    IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS(SELECT 1 FROM pipeline_admission.plans) THEN
        RAISE EXCEPTION 'operation outcome requires no admitted plans' USING ERRCODE='23514'; END IF;
END $$;
CREATE TABLE pipeline_admission.operation_closures(
    operation_id UUID PRIMARY KEY REFERENCES pipeline_core.operations,
    reason TEXT NOT NULL CHECK(reason IN ('superseded','cancelled')),
    requested_by NAME NOT NULL, requested_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE pipeline_admission.operation_closures OWNER TO pipeline_owner;
CREATE TRIGGER operation_closures_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.operation_closures
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_admission.operation_projection(op UUID)
RETURNS TABLE(projected_state TEXT, projected_code TEXT)
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE closed TEXT;
BEGIN
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.dispatch_status<>'not_committed'
          AND a.state IN ('executing','verifying','indeterminate','reconciling')) THEN
        RETURN QUERY SELECT 'indeterminate'::TEXT,'OutcomePendingClassification'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state='attention_required') THEN
        RETURN QUERY SELECT 'attention_required'::TEXT,'AttentionRequired'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effects WHERE operation_id=op) AND NOT EXISTS(
        SELECT 1 FROM pipeline_core.effects e WHERE e.operation_id=op AND NOT EXISTS(
            SELECT 1 FROM pipeline_core.effect_attempts a WHERE a.effect_id=e.effect_id AND a.state='succeeded')) THEN
        RETURN QUERY SELECT 'succeeded'::TEXT,'Succeeded'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state='reconciled_absent') THEN
        RETURN QUERY SELECT 'failed'::TEXT,'ReconciledAbsent'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state='denied') THEN
        RETURN QUERY SELECT 'denied'::TEXT,'GuardDenied'::TEXT; RETURN;
    END IF;
    SELECT reason INTO closed FROM pipeline_admission.operation_closures WHERE operation_id=op;
    IF FOUND THEN
        RETURN QUERY SELECT closed,'AdmissionClosedAfterClassification'::TEXT; RETURN;
    END IF;
    RETURN QUERY SELECT 'active'::TEXT,NULL::TEXT;
END $$;

-- Called under the already held Operation lock. Sent UNKNOWN takes priority
-- over admission flags; classified success/absence retains its own meaning.
CREATE FUNCTION pipeline_admission.project_operation_request() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE projected RECORD;
BEGIN
    IF NOT EXISTS(SELECT 1 FROM pipeline_admission.plans WHERE operation_id=OLD.operation_id) THEN RETURN NEW; END IF;
    IF NEW.state IN ('superseded','cancelled') THEN
        INSERT INTO pipeline_admission.operation_closures(operation_id,reason,requested_by)
          VALUES(OLD.operation_id,NEW.state,SESSION_USER) ON CONFLICT(operation_id) DO NOTHING;
        SELECT * INTO projected FROM pipeline_admission.operation_projection(OLD.operation_id);
        NEW.state:=projected.projected_state; NEW.result_code:=projected.projected_code;
        NEW.terminal_at:=CASE WHEN NEW.state IN ('active','indeterminate','proposed') THEN NULL
            ELSE coalesce(OLD.terminal_at,clock_timestamp()) END;
    ELSIF NEW.state='active' AND EXISTS(SELECT 1 FROM pipeline_admission.operation_closures WHERE operation_id=OLD.operation_id) THEN
        RAISE EXCEPTION 'operation admission is closed' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER operation_request_projection BEFORE UPDATE ON pipeline_core.operations
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.project_operation_request();

CREATE FUNCTION pipeline_admission.refresh_operation_outcome() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE op UUID; projected RECORD; terminal BOOLEAN;
BEGIN
    IF TG_OP='UPDATE' AND NEW.state IS NOT DISTINCT FROM OLD.state THEN RETURN NULL; END IF;
    SELECT p.operation_id INTO op FROM pipeline_admission.effects ae
      JOIN pipeline_admission.plans p USING(plan_id) WHERE ae.effect_id=NEW.effect_id;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT * INTO projected FROM pipeline_admission.operation_projection(op);
    terminal:=projected.projected_state NOT IN ('active','indeterminate','proposed');
    UPDATE pipeline_core.operations o SET state=projected.projected_state,
        result_code=projected.projected_code,state_version=o.state_version+1,updated_at=clock_timestamp(),
        terminal_at=CASE WHEN terminal THEN coalesce(o.terminal_at,clock_timestamp()) ELSE NULL END
      WHERE o.operation_id=op AND (ROW(o.state,o.result_code) IS DISTINCT FROM
        ROW(projected.projected_state,projected.projected_code) OR (o.terminal_at IS NOT NULL)<>terminal);
    RETURN NULL;
END $$;
CREATE TRIGGER effect_attempt_refresh_operation AFTER INSERT OR UPDATE ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.refresh_operation_outcome();

-- Both current and historical classification lock the same parents before an
-- Attempt. This avoids Attempt -> Operation inversion in the outcome trigger.
CREATE FUNCTION pipeline_admission.lock_operation_context(pid UUID) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE p pipeline_admission.plans; intent pipeline_admission.intents;
BEGIN
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid;
    IF NOT FOUND THEN RAISE EXCEPTION 'plan is not admitted' USING ERRCODE='23514'; END IF;
    SELECT * INTO intent FROM pipeline_admission.intents WHERE intent_id=p.intent_id AND revision=p.revision;
    PERFORM 1 FROM pipeline_admission.heads WHERE scope_id=p.scope_id AND stream=intent.stream FOR UPDATE;
    PERFORM 1 FROM pipeline_core.operations WHERE operation_id=p.operation_id FOR UPDATE;
    PERFORM 1 FROM pipeline_admission.plans WHERE plan_id=pid FOR UPDATE;
END $$;
ALTER FUNCTION pipeline_api.step_admitted_attempt(UUID,BIGINT,TEXT) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.step_admitted_attempt(UUID,BIGINT,TEXT) RENAME TO step_admitted_attempt_v1;
CREATE FUNCTION pipeline_api.step_admitted_attempt(aid UUID, expected_version BIGINT, next_state TEXT) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE p pipeline_admission.plans;
BEGIN
    SELECT plan.* INTO p FROM pipeline_core.effect_attempts a
      JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans plan USING(plan_id)
      WHERE a.attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'attempt is not admitted' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.actor('worker',p.scope_id);
    PERFORM pipeline_admission.lock_operation_context(p.plan_id);
    RETURN pipeline_admission.step_admitted_attempt_v1(aid,expected_version,next_state);
END $$;

-- Preserve the exact 005 selected-proof implementation behind a wrapper that
-- takes admitted parent locks first. Legacy unqualified Attempts keep its API.
ALTER FUNCTION pipeline_api.finalize_witness_attempt(UUID,TEXT,BIGINT,UUID) SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.finalize_witness_attempt(UUID,TEXT,BIGINT,UUID) RENAME TO finalize_witness_attempt_v1;
CREATE FUNCTION pipeline_api.finalize_witness_attempt(p_attempt_id UUID,p_expected_state TEXT,
    p_expected_version BIGINT,p_verification_id UUID)
RETURNS TABLE(result TEXT,final_state TEXT,version BIGINT,proof_id UUID)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE pid UUID;
BEGIN
    SELECT e.plan_id INTO pid FROM pipeline_core.effect_attempts a
      JOIN pipeline_admission.effects e USING(effect_id) WHERE a.attempt_id=p_attempt_id;
    IF FOUND THEN PERFORM pipeline_admission.lock_operation_context(pid); END IF;
    RETURN QUERY SELECT * FROM pipeline_admission.finalize_witness_attempt_v1(
        p_attempt_id,p_expected_state,p_expected_version,p_verification_id);
END $$;

DO $$ DECLARE obj RECORD; BEGIN
    FOR obj IN SELECT p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
      WHERE (n.nspname='pipeline_admission' AND p.proname IN ('operation_projection','project_operation_request',
        'refresh_operation_outcome','lock_operation_context','step_admitted_attempt_v1','finalize_witness_attempt_v1')) OR
        (n.nspname='pipeline_api' AND p.proname IN ('step_admitted_attempt','finalize_witness_attempt')) LOOP
        EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
        EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC,pipeline_writer,pipeline_controller,pipeline_executor,
          pipeline_witness,pipeline_reader,pipeline_auditor,pipeline_backup,pipeline_incident_responder,
          pipeline_intake,pipeline_planner,pipeline_observer,pipeline_guard,pipeline_authorizer,pipeline_coordinator',obj.signature);
    END LOOP;
END $$;
REVOKE ALL ON pipeline_admission.operation_closures FROM PUBLIC,pipeline_writer,pipeline_controller,pipeline_executor,
    pipeline_witness,pipeline_reader,pipeline_auditor,pipeline_backup,pipeline_incident_responder,
    pipeline_intake,pipeline_planner,pipeline_observer,pipeline_guard,pipeline_authorizer,pipeline_coordinator;
-- Renames retain direct LOGIN grants; defaults are not limited to group names.
DO $$ DECLARE grant_row RECORD; BEGIN
    FOR grant_row IN
      SELECT 'FUNCTION'::TEXT kind,p.oid::regprocedure::TEXT object_name,acl.grantee
        FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
        WHERE acl.grantee<>p.proowner AND
          ((n.nspname='pipeline_admission' AND p.proname IN ('operation_projection','project_operation_request',
             'refresh_operation_outcome','lock_operation_context','step_admitted_attempt_v1','finalize_witness_attempt_v1')) OR
           (n.nspname='pipeline_api' AND p.proname IN ('step_admitted_attempt','finalize_witness_attempt')))
      UNION ALL
      SELECT 'TABLE'::TEXT,c.oid::regclass::TEXT,acl.grantee FROM pg_class c
        CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) acl
        WHERE c.oid='pipeline_admission.operation_closures'::regclass AND acl.grantee<>c.relowner
    LOOP
        EXECUTE format('REVOKE ALL ON %s %s FROM %s',grant_row.kind,grant_row.object_name,
          CASE WHEN grant_row.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(grant_row.grantee)) END);
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.step_admitted_attempt(UUID,BIGINT,TEXT) TO pipeline_writer;
GRANT EXECUTE ON FUNCTION pipeline_api.finalize_witness_attempt(UUID,TEXT,BIGINT,UUID) TO pipeline_controller;
COMMENT ON TABLE pipeline_admission.operation_closures IS
'Immutable first admission closure request, separate from Operation outcome. Intake supersede/cancel blocks new work while sent UNKNOWN remains indeterminate and unclassified. Owner-only trigger writes it atomically with the public projection.';
COMMENT ON FUNCTION pipeline_admission.operation_projection(UUID) IS
'Derive the historical admitted Operation outcome under its caller-held lock: sent unresolved Attempts take precedence; Witness success/current absence and escalation retain their meaning; otherwise admission may close or remain active for a safe retry. SQL metadata only, not an external attestation.';
COMMENT ON FUNCTION pipeline_admission.project_operation_request() IS
'Owner-only BEFORE UPDATE trigger for admitted Operations. Intake cancel/supersede records the first immutable admission closure under the Operation lock, then derives status from Attempts; sent UNKNOWN keeps terminal_at NULL. A closed Operation cannot be reactivated (23514); errors roll back closure and projection together.';
COMMENT ON FUNCTION pipeline_admission.refresh_operation_outcome() IS
'Owner-only AFTER INSERT/UPDATE trigger for admitted Attempts. The caller holds head, Operation and plan locks before Attempt; the same transaction derives Operation status and terminal_at. Unqualified historical Attempts are ignored. Any projection failure aborts Attempt, journal and selected finalization proof together.';
COMMENT ON FUNCTION pipeline_admission.lock_operation_context(UUID) IS
'Private wrapper helper: resolve an admitted plan, then lock stream head, Operation and plan before the caller locks Attempt. Missing plans fail 23514. Classification may acquire these locks after admission closure; lock acquisition alone authorizes neither a new Attempt nor dispatch. Runtime LOGINs have no direct EXECUTE.';
COMMENT ON FUNCTION pipeline_admission.step_admitted_attempt_v1(UUID,BIGINT,TEXT) IS
'Private retained 007 implementation, callable only behind the owner-owned parent-lock wrapper. Original worker scope, CAS, FSM and use-site Guard checks remain. Direct LOGIN grants from the former public API are removed during installation.';
COMMENT ON FUNCTION pipeline_admission.finalize_witness_attempt_v1(UUID,TEXT,BIGINT,UUID) IS
'Private retained selected-proof finalizer from 005. The public Controller wrapper first locks admitted parents; unqualified historical Attempts retain their previous behavior. Scope/trust/proof checks and replay semantics are unchanged; direct former API grants are removed.';
COMMENT ON FUNCTION pipeline_api.step_admitted_attempt(UUID,BIGINT,TEXT) IS
'Worker-only historical 007 step with consistent head -> Operation -> plan -> Attempt ordering. Original CAS/FSM/Guard checks remain unchanged; its transaction now atomically projects truthful Operation status. Classification remains allowed after admission closure, without minting another send.';
COMMENT ON FUNCTION pipeline_api.finalize_witness_attempt(UUID,TEXT,BIGINT,UUID) IS
'Controller-only wrapper around the unchanged 005 selected-proof finalizer. Admitted parent locks precede Attempt/evidence/trust locks; classification and derived Operation outcome commit or roll back together. Exact replay remains historical metadata, never external attestation or I/O permission.';
COMMIT;
