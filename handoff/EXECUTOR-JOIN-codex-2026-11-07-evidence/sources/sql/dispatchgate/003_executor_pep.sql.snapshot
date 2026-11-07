-- Additive Executor PEP gateway for the isolated dispatch-gate profile.
-- No implicit qualification, preparation, claim acquisition or Open transition.
-- This does not join the operationstore 001-014 kernel; preparations remain
-- operator-created until that separate bridge exists.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('aprime_gate_api.consume_dispatch_use(uuid,integer,integer,uuid,uuid,text)') IS NULL THEN
  RAISE EXCEPTION 'executor PEP requires gate kernel 001' USING ERRCODE='23514'; END IF;
END $$;
SET LOCAL ROLE aprime_gate_owner;
CREATE TABLE aprime_gate.executor_oid_pins(
 login NAME PRIMARY KEY REFERENCES aprime_gate.principals,
 role_oid OID NOT NULL UNIQUE
);
CREATE TABLE aprime_gate.executor_preparation_pins(
 store_uuid UUID NOT NULL,cluster_id UUID NOT NULL,attempt_id TEXT NOT NULL,
 login NAME NOT NULL REFERENCES aprime_gate.executor_oid_pins,
 role_oid OID NOT NULL,bindings_digest TEXT NOT NULL,
 PRIMARY KEY(store_uuid,cluster_id,attempt_id),
 FOREIGN KEY(store_uuid,cluster_id,attempt_id) REFERENCES aprime_gate.prepared_attempts
);
CREATE TRIGGER executor_preparation_pins_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON aprime_gate.executor_preparation_pins
 FOR EACH STATEMENT EXECUTE FUNCTION aprime_gate.reject_history_mutation();

CREATE FUNCTION aprime_gate.executor_snapshot(p_store UUID,p_schema INTEGER,p_canonical INTEGER,p_cluster UUID,p_marker UUID)
RETURNS JSONB LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE g aprime_gate.gates; m aprime_gate.markers; a aprime_gate.prepared_attempts;
 claim aprime_gate.claims; scope aprime_gate.scopes; actor aprime_gate.principals;
 pin aprime_gate.executor_preparation_pins; state TEXT; invocation TEXT;
BEGIN
 PERFORM aprime_gate.lock_store(p_store,p_schema,p_canonical);
 SELECT * INTO g FROM aprime_gate.gates WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'unknown executor gate' USING ERRCODE='PGA01'; END IF;
 SELECT p.* INTO actor FROM aprime_gate.principals p JOIN aprime_gate.executor_oid_pins o USING(login)
  WHERE p.login=SESSION_USER AND p.purpose='executor' AND o.role_oid=SESSION_USER::regrole::OID FOR SHARE OF o;
 IF NOT FOUND THEN RAISE EXCEPTION 'executor OID denied' USING ERRCODE='PGA03'; END IF;
 SELECT * INTO m FROM aprime_gate.markers WHERE store_uuid=p_store AND cluster_id=p_cluster AND marker_id=p_marker;
 IF NOT FOUND THEN RAISE EXCEPTION 'unknown executor marker' USING ERRCODE='PGA01'; END IF;
 SELECT * INTO a FROM aprime_gate.prepared_attempts WHERE store_uuid=p_store AND cluster_id=p_cluster AND attempt_id=m.attempt_id;
 SELECT * INTO pin FROM aprime_gate.executor_preparation_pins WHERE store_uuid=p_store AND cluster_id=p_cluster AND attempt_id=m.attempt_id;
 IF NOT FOUND OR pin.login IS DISTINCT FROM SESSION_USER OR pin.role_oid IS DISTINCT FROM SESSION_USER::regrole::OID OR
  pin.bindings_digest IS DISTINCT FROM 'sha256:'||encode(sha256(convert_to(a.bindings::TEXT,'UTF8')),'hex') OR
  actor.worker_id IS DISTINCT FROM a.worker_id OR NOT EXISTS(SELECT 1 FROM aprime_gate.executor_scopes
   WHERE login=SESSION_USER AND store_uuid=p_store AND cluster_id=p_cluster AND domain_id=a.domain_id AND placement_id=a.placement_id AND coordination_id=a.coordination_id) THEN
  RAISE EXCEPTION 'executor preparation principal or scope denied' USING ERRCODE='PGA03'; END IF;
 SELECT * INTO scope FROM aprime_gate.scopes WHERE store_uuid=p_store AND cluster_id=p_cluster
  AND domain_id=a.domain_id AND placement_id=a.placement_id AND coordination_id=a.coordination_id;
 SELECT * INTO claim FROM aprime_gate.claims WHERE store_uuid=p_store AND cluster_id=p_cluster
  AND domain_id=a.domain_id AND placement_id=a.placement_id AND coordination_id=a.coordination_id FOR UPDATE;
 IF NOT FOUND OR scope.needs_recheck OR a.dispatch_status<>'may_have_been_sent' OR
  m.preparation IS DISTINCT FROM (to_jsonb(a)-'dispatch_status') OR
  a.bindings#>>'{command,Context,Expected,namespace}' IS DISTINCT FROM scope.namespace OR
  a.bindings#>>'{command,Context,Expected,deploymentName}' IS DISTINCT FROM scope.deployment OR
  ROW(a.bindings#>>'{command,AttemptID}',a.bindings#>>'{command,CommandRef}',a.bindings#>>'{command,GuardRef}',a.bindings#>>'{command,ReservationRef}',
      a.bindings#>>'{command,Key,WorkerID}',a.bindings#>>'{command,Key,Epoch}',a.bindings#>>'{command,Key,Scope,ControlDomainID}',
      a.bindings#>>'{command,Key,Scope,PlacementID}',a.bindings#>>'{command,Key,Scope,CoordinationID}',a.bindings#>>'{command,Key,Identity,OperationID}',a.bindings#>>'{command,Key,Identity,EffectID}') IS DISTINCT FROM
  ROW(a.attempt_id,a.command_ref,a.guard_ref,a.reservation_ref,a.worker_id,a.claim_epoch::TEXT,a.domain_id,a.placement_id,a.coordination_id,a.operation_id,a.effect_id) OR
  a.bindings#>>'{command,Kind}' IS DISTINCT FROM 'create' OR octet_length(a.bindings::TEXT)>3145728 THEN
  RAISE EXCEPTION 'executor immutable command mismatch' USING ERRCODE='PGA02'; END IF;
 state:=aprime_gate.checked_use(p_store,p_cluster,p_marker);
 SELECT event.invocation_id INTO invocation FROM aprime_gate.use_events event WHERE store_uuid=p_store AND cluster_id=p_cluster AND marker_id=p_marker AND event.state='use_authorized';
 RETURN jsonb_build_object('binding',a.bindings,'gateStage',g.stage,'currentGeneration',jsonb_build_object('Version',g.gate_version,'AdmissionEpoch',g.admission_epoch),
  'currentRosterVersion',g.roster_version,'currentClusterGeneration',g.cluster_generation,'currentWorker',claim.worker_id,'currentEpoch',claim.epoch,
  'profileRef',g.profile_ref,'qualificationRef',g.qualification_ref,'incidentRef',coalesce(g.incident_ref,''),'useState',state,'invocationID',coalesce(invocation,''),'leaseUntil',claim.lease_until);
END $$;

CREATE FUNCTION aprime_gate_api.read_executor_dispatch(p_store UUID,p_schema INTEGER,p_canonical INTEGER,p_cluster UUID,p_marker UUID)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN RETURN aprime_gate.executor_snapshot(p_store,p_schema,p_canonical,p_cluster,p_marker); END $$;

ALTER FUNCTION aprime_gate_api.consume_dispatch_use(UUID,INTEGER,INTEGER,UUID,UUID,TEXT) SET SCHEMA aprime_gate;
ALTER FUNCTION aprime_gate.consume_dispatch_use(UUID,INTEGER,INTEGER,UUID,UUID,TEXT) RENAME TO consume_before_pep;
CREATE FUNCTION aprime_gate_api.consume_dispatch_use(p_store UUID,p_schema INTEGER,p_canonical INTEGER,p_cluster UUID,p_marker UUID,p_invocation TEXT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE snapshot JSONB;
BEGIN
 snapshot:=aprime_gate.executor_snapshot(p_store,p_schema,p_canonical,p_cluster,p_marker);
 IF snapshot#>>'{binding,guardDecision}' IS DISTINCT FROM 'allow' OR
  snapshot#>>'{binding,guardNotAfter}' IS NULL OR snapshot#>>'{binding,sessionNotAfter}' IS NULL OR
  (snapshot#>>'{binding,guardNotAfter}')::TIMESTAMPTZ<=clock_timestamp() OR
  (snapshot#>>'{binding,sessionNotAfter}')::TIMESTAMPTZ<=clock_timestamp() THEN
  RAISE EXCEPTION 'executor Guard/session expired' USING ERRCODE='PGA01'; END IF;
 RETURN aprime_gate.consume_before_pep(p_store,p_schema,p_canonical,p_cluster,p_marker,p_invocation);
END $$;

DO $$ DECLARE obj RECORD; a RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure::TEXT name FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE (n.nspname='aprime_gate' AND p.proname IN ('executor_snapshot','consume_before_pep')) OR
   (n.nspname='aprime_gate_api' AND p.proname IN ('read_executor_dispatch','consume_dispatch_use')) LOOP
  FOR a IN SELECT acl.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl WHERE p.oid=obj.oid AND acl.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.name,CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(a.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
DO $$ DECLARE obj RECORD; a RECORD; BEGIN
 FOR obj IN SELECT c.oid,c.oid::regclass::TEXT name FROM pg_class c WHERE c.oid IN ('aprime_gate.executor_oid_pins'::regclass,'aprime_gate.executor_preparation_pins'::regclass) LOOP
  FOR a IN SELECT acl.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) acl WHERE c.oid=obj.oid AND acl.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(a.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION aprime_gate_api.read_executor_dispatch(UUID,INTEGER,INTEGER,UUID,UUID),
 aprime_gate_api.consume_dispatch_use(UUID,INTEGER,INTEGER,UUID,UUID,TEXT) TO aprime_gate_executor;
COMMENT ON TABLE aprime_gate.executor_oid_pins IS 'Operator-only binding of an existing executor LOGIN to its actual role OID. Initially empty; runtime cannot enroll or qualify identities, and name reuse fails until explicitly registered.';
COMMENT ON TABLE aprime_gate.executor_preparation_pins IS 'Operator-created immutable qualification of this isolated preparation to its actual LOGIN/OID and complete bindings digest. No runtime producer or implicit qualification of old rows.';
COMMENT ON FUNCTION aprime_gate.executor_snapshot(UUID,INTEGER,INTEGER,UUID,UUID) IS 'Private PEP projection under store/parent/claim locks. Validates actual LOGIN/OID, immutable preparation and scope before returning metadata/frozen bytes. Neither the row nor read is I/O authority or cryptographic verification.';
COMMENT ON FUNCTION aprime_gate_api.read_executor_dispatch(UUID,INTEGER,INTEGER,UUID,UUID) IS 'Executor-only scoped metadata read for in-transaction checks or post-consume recheck. Locks the primary store/parent/claim and refuses foreign LOGIN/OID/preparation. Reading never creates a send capability.';
COMMENT ON FUNCTION aprime_gate_api.consume_dispatch_use(UUID,INTEGER,INTEGER,UUID,UUID,TEXT) IS 'Executor-only fresh single consume with new OID/preparation/Guard/session gates and existing complete use history. Trusted Go owns transaction/checks; replay and lost COMMIT must never drive I/O. SQL cannot verify release/artifact signatures.';
COMMIT;
