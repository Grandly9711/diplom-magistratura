-- Conformance-only overlay for authority.sql; install in a NEW disposable DB.
-- Operator fixtures supply all data. This adds no runtime writer, enrollment,
-- crypto, C5 release or production migration. Scalar lifecycle/identity columns
-- and retained content subdocuments assemble the existing Go codec v1 format.
BEGIN;
SET LOCAL ROLE read_kernel_owner;
ALTER TABLE read_core.gates
  ADD COLUMN admission_epoch bigint NOT NULL DEFAULT 1,
  ADD COLUMN profile_ref text NOT NULL DEFAULT '',
  ADD COLUMN scope_set_version bigint NOT NULL DEFAULT 0,
  ADD COLUMN marker_tail bigint NOT NULL DEFAULT 0,
  ADD COLUMN use_ledger_version bigint NOT NULL DEFAULT 0,
  ADD COLUMN closure jsonb NOT NULL DEFAULT '{"ChangeID":"","BarrierVersion":0,"MarkerTail":0,"ScopeSetVersion":0,"UseLedgerVersion":0}',
  ADD COLUMN incident_ref text NOT NULL DEFAULT '';
ALTER TABLE read_core.operations
  ADD COLUMN cancel_requested boolean NOT NULL DEFAULT false,
  ADD COLUMN superseded boolean NOT NULL DEFAULT false,
  ADD COLUMN accepted_intent jsonb NOT NULL DEFAULT '{}';
ALTER TABLE read_core.attempts
  ADD COLUMN number integer NOT NULL DEFAULT 1 CHECK (number > 0),
  ADD COLUMN dispatch text NOT NULL DEFAULT 'not_committed',
  ADD COLUMN guard_basis jsonb NOT NULL DEFAULT '{}',
  ADD COLUMN reservation_ref text NOT NULL DEFAULT '',
  ADD COLUMN command_basis jsonb NOT NULL DEFAULT '{}',
  ADD COLUMN receipt_basis jsonb NOT NULL DEFAULT '{}',
  ADD COLUMN outcome_basis jsonb NOT NULL DEFAULT '{}',
  ADD CONSTRAINT projection_attempt_number_unique UNIQUE (domain_id, placement_id, operation_id, effect_id, number);
ALTER TABLE read_core.journal
  ADD COLUMN kind text NOT NULL DEFAULT '',
  ADD COLUMN attempt_version bigint NOT NULL DEFAULT 0,
  ADD COLUMN input_value jsonb NOT NULL DEFAULT '{}';

CREATE TABLE read_core.projection_verifications (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  operation_id uuid NOT NULL,
  effect_id uuid NOT NULL,
  attempt_id uuid NOT NULL,
  verification_id uuid NOT NULL,
  kind text NOT NULL,
  content_digest text NOT NULL,
  PRIMARY KEY (domain_id, placement_id, operation_id, effect_id, attempt_id, verification_id),
  FOREIGN KEY (domain_id, placement_id, operation_id, effect_id, attempt_id) REFERENCES read_core.attempts
);
COMMENT ON TABLE read_core.projection_verifications IS
  'Operator-supplied proof metadata for projection tests; no observation, nonce, key or signature is verified. Referenced facts are not dispatch/release authority.';
CREATE TABLE read_core.projection_signature_checks (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  operation_id uuid NOT NULL,
  effect_id uuid NOT NULL,
  attempt_id uuid NOT NULL,
  check_id uuid NOT NULL,
  verification_id uuid NOT NULL,
  checked_content_digest text NOT NULL,
  PRIMARY KEY (domain_id, placement_id, operation_id, effect_id, attempt_id, check_id),
  FOREIGN KEY (domain_id, placement_id, operation_id, effect_id, attempt_id, verification_id) REFERENCES read_core.projection_verifications
);
COMMENT ON TABLE read_core.projection_signature_checks IS
  'Independent retained check bindings/digest metadata; fixtures can deliberately mismatch them. A row is not Ed25519 verification.';
ALTER TABLE read_core.completions
  ADD COLUMN completion_id uuid,
  ADD COLUMN expected_operation_version bigint NOT NULL DEFAULT 0,
  ADD COLUMN expected_effect_version bigint NOT NULL DEFAULT 0,
  ADD COLUMN expected_attempt_version bigint NOT NULL DEFAULT 0,
  ADD COLUMN expected_attempt_state text NOT NULL DEFAULT '',
  ADD COLUMN verification_id uuid,
  ADD COLUMN check_id uuid,
  ADD COLUMN attempt_version bigint NOT NULL DEFAULT 0,
  ADD COLUMN state text NOT NULL DEFAULT '',
  ADD COLUMN committed_at timestamptz,
  ADD FOREIGN KEY (domain_id, placement_id, operation_id, effect_id, attempt_id, verification_id) REFERENCES read_core.projection_verifications,
  ADD FOREIGN KEY (domain_id, placement_id, operation_id, effect_id, attempt_id, check_id) REFERENCES read_core.projection_signature_checks;
COMMENT ON TABLE read_core.completions IS
  'Projection fixture completion: original actor/CAS/time are scalar facts; proof/check refs resolve separately. Runtime has no write grants or finalization API.';

-- BEGIN PROJECTION API
CREATE OR REPLACE FUNCTION read_api.load_finalization_document(
  p_store uuid, p_schema integer, p_canonicalization integer,
  p_domain uuid, p_placement uuid, p_scope uuid, p_cluster uuid,
  p_worker text, p_epoch bigint, p_operation uuid, p_effect uuid, p_plan uuid, p_attempt uuid
) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp AS $$
DECLARE doc jsonb; attempts_value jsonb; journal_value jsonb; record_value jsonb;
BEGIN
  -- Nested STABLE calls share the invoking RC statement snapshot. The original
  -- SESSION_USER reaches the existing authority/profile/current-claim checks.
  PERFORM read_api.inspect_effect(p_store,p_schema,p_canonicalization,p_domain,p_placement,p_scope,
    p_cluster,p_worker,p_epoch,p_operation,p_effect,p_plan,p_attempt);
  SELECT pg_catalog.jsonb_build_object(
    'format','aprime.witness-finalization-read/v1',
    'key',pg_catalog.jsonb_build_object(
      'Store',pg_catalog.jsonb_build_object('UUID',d.store_uuid,'SchemaVersion',d.schema_version,'CanonicalizationVersion',d.canonicalization_version),
      'Scope',pg_catalog.jsonb_build_object('ControlDomainID',pl.domain_id,'PlacementID',pl.placement_id,'CoordinationID',pl.scope_id),
      'WorkerID',cs.holder_worker_id,'Epoch',cs.epoch,
      'Identity',pg_catalog.jsonb_build_object('OperationID',e.operation_id,'EffectID',e.effect_id,'PlanID',e.plan_id)),
    'placement',pg_catalog.jsonb_build_object('ClusterIdentity',pc.cluster_identity,'Namespace',pl.namespace,'Deployment',pl.deployment),
    'operation',pg_catalog.jsonb_build_object('ID',o.operation_id,'Version',o.version,'State',o.state,
      'CancelRequested',o.cancel_requested,'Superseded',o.superseded,'Intent',o.accepted_intent),
    'plan',pg_catalog.jsonb_build_object('Identity',pg_catalog.jsonb_build_object('OperationID',pn.operation_id,'EffectID',e.effect_id,'PlanID',pn.plan_id),
      'Intent',pn.payload->'Intent','Kind',pn.payload->'Kind','Precondition',pn.payload->'Precondition'),
    'effect',pg_catalog.jsonb_build_object('Identity',pg_catalog.jsonb_build_object('OperationID',e.operation_id,'EffectID',e.effect_id,'PlanID',e.plan_id),
      'Version',e.version),
    'gate',pg_catalog.jsonb_build_object('Key',pg_catalog.jsonb_build_object(
      'Store',pg_catalog.jsonb_build_object('UUID',d.store_uuid,'SchemaVersion',d.schema_version,'CanonicalizationVersion',d.canonicalization_version),
      'Cluster',g.cluster_id), 'Generation',pg_catalog.jsonb_build_object('Version',g.version,'AdmissionEpoch',g.admission_epoch),
      'Stage',g.stage,'ProfileRef',g.profile_ref,'ScopeSetVersion',g.scope_set_version,'MarkerTail',g.marker_tail,
      'UseLedgerVersion',g.use_ledger_version,'Closure',g.closure,'IncidentRef',g.incident_ref)
    ) INTO doc
    FROM read_core.effects e
    JOIN read_core.control_domains d ON d.domain_id=e.domain_id
    JOIN read_core.placements pl ON pl.domain_id=e.domain_id AND pl.placement_id=e.placement_id
    JOIN read_core.coordination_scopes cs ON cs.domain_id=pl.domain_id AND cs.scope_id=pl.scope_id
    JOIN read_core.physical_clusters pc ON pc.domain_id=pl.domain_id AND pc.cluster_id=pl.cluster_id
    JOIN read_core.gates g ON g.domain_id=pc.domain_id AND g.cluster_id=pc.cluster_id
    JOIN read_core.operations o ON o.domain_id=e.domain_id AND o.placement_id=e.placement_id AND o.operation_id=e.operation_id
    JOIN read_core.plans pn ON pn.domain_id=e.domain_id AND pn.placement_id=e.placement_id AND pn.operation_id=e.operation_id AND pn.plan_id=e.plan_id
   WHERE e.domain_id=p_domain AND e.placement_id=p_placement AND e.operation_id=p_operation AND e.effect_id=p_effect;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'materialized context missing' USING ERRCODE='PRA04';
  END IF;
  -- TEST-HOOK projection_context: fixture copies alone inject a server barrier.
  SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
    'ID',a.attempt_id,'Number',a.number,'Version',a.version,'State',a.state,'Dispatch',a.dispatch,
    'Guard',a.guard_basis,'ReservationRef',a.reservation_ref,'Command',a.command_basis,'Receipt',a.receipt_basis,'Outcome',a.outcome_basis)
    ORDER BY a.number),'[]'::jsonb) INTO attempts_value
    FROM read_core.attempts a
   WHERE a.domain_id=p_domain AND a.placement_id=p_placement AND a.operation_id=p_operation AND a.effect_id=p_effect;
  SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
    'Kind',j.kind,'AttemptID',j.attempt_id,'EffectVersion',j.seq,'AttemptVersion',j.attempt_version,'Input',j.input_value)
    ORDER BY j.seq),'[]'::jsonb) INTO journal_value
    FROM read_core.journal j
   WHERE j.domain_id=p_domain AND j.placement_id=p_placement AND j.operation_id=p_operation AND j.effect_id=p_effect;
  SELECT pg_catalog.jsonb_build_object(
    'Command',pg_catalog.jsonb_build_object('ID',c.completion_id,'Gate',doc->'gate'->'Key','Scope',doc->'key'->'Scope',
      'Identity',doc->'effect'->'Identity','AttemptID',c.attempt_id,'ExpectedOperationVersion',c.expected_operation_version,
      'ExpectedEffectVersion',c.expected_effect_version,'ExpectedAttemptVersion',c.expected_attempt_version,
      'ExpectedAttemptState',c.expected_attempt_state,'VerificationRef',c.verification_id),
    'Outcome',pg_catalog.jsonb_build_object('Kind',v.kind,'Reference',v.verification_id,
      'Binding',pg_catalog.jsonb_build_object('OperationID',v.operation_id,'EffectID',v.effect_id,'PlanID',p_plan,'AttemptID',v.attempt_id)),
    'SignatureCheckRef',sc.check_id,'CheckedVerificationRef',sc.verification_id,
    'ContentDigest',v.content_digest,'CheckedContentDigest',sc.checked_content_digest,
    'State',c.state,'EffectVersion',c.version,'AttemptVersion',c.attempt_version,
    'WorkerID',c.actor_worker_id,'Epoch',c.actor_epoch,
    'CommittedAt',pg_catalog.to_char(c.committed_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"')) INTO record_value
    FROM read_core.completions c
    LEFT JOIN read_core.projection_verifications v ON v.domain_id=c.domain_id AND v.placement_id=c.placement_id
      AND v.operation_id=c.operation_id AND v.effect_id=c.effect_id AND v.attempt_id=c.attempt_id AND v.verification_id=c.verification_id
    LEFT JOIN read_core.projection_signature_checks sc ON sc.domain_id=c.domain_id AND sc.placement_id=c.placement_id
      AND sc.operation_id=c.operation_id AND sc.effect_id=c.effect_id AND sc.attempt_id=c.attempt_id AND sc.check_id=c.check_id
   WHERE c.domain_id=p_domain AND c.placement_id=p_placement AND c.operation_id=p_operation AND c.effect_id=p_effect AND c.attempt_id=p_attempt;
  RETURN doc || pg_catalog.jsonb_build_object('effect',(doc->'effect')||pg_catalog.jsonb_build_object('Attempts',attempts_value),
    'journal',journal_value,'record',record_value);
END;
$$;
COMMENT ON FUNCTION read_api.load_finalization_document(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,uuid) IS
  'Conformance-only v1 projection from scalar rows and retained metadata subdocuments. Existing LOGIN/scope/key/profile authority is mandatory. STABLE shares one snapshot. Missing Attempt is readable, missing context PRA04. No authenticity, crypto, writer or dispatch permission.';
REVOKE ALL ON FUNCTION read_api.load_finalization_document(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION read_api.load_finalization_document(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,uuid) TO read_kernel_reader;
-- END PROJECTION API
RESET ROLE;
COMMIT;
