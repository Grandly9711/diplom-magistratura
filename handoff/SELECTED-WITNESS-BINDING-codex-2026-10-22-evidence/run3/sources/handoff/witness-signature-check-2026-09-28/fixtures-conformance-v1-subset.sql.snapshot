-- Подмножество фикстур conformance-test v1 (13.09), совместимое со снимком схемы 12.09.
-- Исключены: проверка capability (в снимке её нет) и budget_accounts (leakage_units в снимке нет).
-- Destructive-free smoke/conformance test for a disposable PostgreSQL database.
-- Prerequisites: apply operation-store-target.postgresql.sql and
-- postgres-role-bootstrap.sql first. All fixture rows are rolled back.

\set ON_ERROR_STOP on

BEGIN;

INSERT INTO pipeline_audit.evidence_objects(
    evidence_id, evidence_kind, schema_version, content_digest, storage_ref
) VALUES
    ('00000000-0000-0000-0000-00000000e001', 'trust_policy', 'v1', 'evidence-trust-v1', 'test://trust'),
    ('00000000-0000-0000-0000-00000000e002', 'artifact_verification', 'v1', 'evidence-signature-v1', 'test://signature'),
    ('00000000-0000-0000-0000-00000000e003', 'target_snapshot', 'v1', 'evidence-observation-v1', 'test://observation'),
    ('00000000-0000-0000-0000-00000000e004', 'api_response', 'v1', 'evidence-response-v1', 'test://response'),
    ('00000000-0000-0000-0000-00000000e005', 'artifact_verification', 'v1', 'evidence-match-v1', 'test://match'),
    ('00000000-0000-0000-0000-00000000e006', 'reconciliation', 'v1', 'evidence-stale-v1', 'test://stale'),
    ('00000000-0000-0000-0000-00000000e007', 'key_compromise', 'v1', 'evidence-compromise-v1', 'test://compromise');

INSERT INTO pipeline_security.trust_epochs(
    previous_epoch, policy_digest, cause, actor_ref, evidence_id
) VALUES (
    NULL, 'trust-policy-v1', 'initialization', 'conformance-test',
    '00000000-0000-0000-0000-00000000e001'
) RETURNING trust_epoch AS initial_trust_epoch \gset

INSERT INTO pipeline_security.trust_state(current_epoch)
VALUES (:'initial_trust_epoch');

INSERT INTO pipeline_security.trust_policy_versions(
    trust_policy_id, version, trust_epoch, policy_digest, policy_ref,
    required_signatures, status, approved_by_digest, evidence_id, effective_at
) VALUES (
    '00000000-0000-0000-0000-000000000101', 1, :'initial_trust_epoch',
    'trust-policy-v1', 'test://trust-policy', 1, 'active', 'approval-v1',
    '00000000-0000-0000-0000-00000000e001', statement_timestamp()
);

INSERT INTO pipeline_security.signer_identities(
    signer_id, identity_kind, issuer, subject, key_id, public_material_digest,
    status, not_before, not_after
) VALUES (
    '00000000-0000-0000-0000-000000000102', 'kms_key', 'test-issuer',
    'test-subject', 'test-key-1', 'public-key-v1', 'active',
    statement_timestamp() - interval '1 hour', statement_timestamp() + interval '1 hour'
);

INSERT INTO pipeline_security.artifact_signature_evidence(
    signature_evidence_id, artifact_digest, signer_id, signature_bundle_digest,
    signed_at, evidence_id
) VALUES (
    '00000000-0000-0000-0000-000000000103', 'sha256:artifact-v1',
    '00000000-0000-0000-0000-000000000102', 'signature-bundle-v1',
    statement_timestamp(), '00000000-0000-0000-0000-00000000e002'
);

INSERT INTO pipeline_security.artifact_authorizations(
    artifact_authorization_id, artifact_digest, trust_policy_id,
    trust_policy_version, trust_epoch, signer_set_digest, signature_count,
    required_signature_count, verdict, reason_code, evidence_id,
    authorized_at, valid_until, authorization_digest
) VALUES (
    '00000000-0000-0000-0000-000000000104', 'sha256:artifact-v1',
    '00000000-0000-0000-0000-000000000101', 1, :'initial_trust_epoch',
    'signer-set-v1', 1, 1, 'allow', 'signature_valid',
    '00000000-0000-0000-0000-00000000e002', statement_timestamp(),
    statement_timestamp() + interval '1 hour', 'authorization-v1'
);

INSERT INTO pipeline_security.artifact_authorization_signatures(
    artifact_authorization_id, signature_evidence_id, ordinal
) VALUES (
    '00000000-0000-0000-0000-000000000104',
    '00000000-0000-0000-0000-000000000103', 0
);

INSERT INTO pipeline_security.guard_policy_artifacts(
    policy_id, policy_version, policy_digest, policy_ref, loaded_at
) VALUES (
    '00000000-0000-0000-0000-000000000105', 'v1', 'guard-policy-v1',
    'test://guard-policy', statement_timestamp()
);

INSERT INTO pipeline_core.owner_instances(
    owner_instance_id, marker_version, created_at
) VALUES (
    '00000000-0000-0000-0000-000000000201', 1, statement_timestamp()
);

INSERT INTO pipeline_core.store_metadata(
    singleton_id, store_uuid, owner_instance_id, schema_version,
    canonicalization_version, evidence_max_age_ms, initialized_at
) VALUES (
    TRUE, '00000000-0000-0000-0000-000000000202',
    '00000000-0000-0000-0000-000000000201', 1, 'canon-v1', 300000,
    statement_timestamp()
);

INSERT INTO pipeline_core.executor_epochs(holder_id, lease_expires_at, state)
VALUES ('conformance-writer', statement_timestamp() + interval '1 hour', 'active')
RETURNING epoch AS executor_epoch \gset

INSERT INTO pipeline_core.executor_fence(current_epoch)
VALUES (:'executor_epoch');

INSERT INTO pipeline_core.cluster_identities(
    cluster_identity_id, identity_scheme, identity_digest, endpoint_digest,
    ca_or_spki_digest, first_seen_at
) VALUES (
    '00000000-0000-0000-0000-000000000301', 'endpoint+spki-v1',
    'cluster-identity-v1', 'endpoint-v1', 'spki-v1', statement_timestamp()
);

INSERT INTO pipeline_core.controller_runs(
    run_id, owner_instance_id, executor_epoch, started_at, state
) VALUES (
    '00000000-0000-0000-0000-000000000302',
    '00000000-0000-0000-0000-000000000201', :'executor_epoch',
    statement_timestamp(), 'ready'
);

INSERT INTO pipeline_core.kube_sessions(
    kube_session_id, run_id, cluster_identity_id, kubeconfig_digest,
    context_label, capability, credential_ref, session_digest,
    captured_at, valid_until
) VALUES
    ('00000000-0000-0000-0000-000000000303',
     '00000000-0000-0000-0000-000000000302',
     '00000000-0000-0000-0000-000000000301', 'kubeconfig-v1', 'test',
     'observe', 'secret://observe', 'observe-session-v1', statement_timestamp(),
     statement_timestamp() + interval '1 hour'),
    ('00000000-0000-0000-0000-000000000304',
     '00000000-0000-0000-0000-000000000302',
     '00000000-0000-0000-0000-000000000301', 'kubeconfig-v1', 'test',
     'mutate_owned', 'secret://mutate', 'mutate-session-v1', statement_timestamp(),
     statement_timestamp() + interval '1 hour');

INSERT INTO pipeline_core.accepted_intents(
    intent_id, revision, intent_stream_key, owner_instance_id,
    cluster_identity_id, namespace, workload_resource, workload_name,
    container_name, payload_digest, artifact_digest,
    artifact_authorization_id, canonicalization_version, guard_policy_digest,
    accepted_at
) VALUES (
    '00000000-0000-0000-0000-000000000401', 1, 'test-intent',
    '00000000-0000-0000-0000-000000000201',
    '00000000-0000-0000-0000-000000000301', 'test-ns', 'deployments',
    'test-app', 'app', 'payload-v1', 'sha256:artifact-v1',
    '00000000-0000-0000-0000-000000000104', 'canon-v1',
    'guard-policy-v1', statement_timestamp()
);

INSERT INTO pipeline_core.resource_identities(
    resource_id, cluster_identity_id, api_resource, namespace, name
) VALUES (
    '00000000-0000-0000-0000-000000000402',
    '00000000-0000-0000-0000-000000000301', 'deployments', 'test-ns', 'test-app'
);

INSERT INTO pipeline_core.deployment_plans(
    plan_id, intent_id, intent_revision, kube_session_id, strategy,
    plan_digest, canonicalization_version, inventory_digest, created_at
) VALUES (
    '00000000-0000-0000-0000-000000000403',
    '00000000-0000-0000-0000-000000000401', 1,
    '00000000-0000-0000-0000-000000000304', 'kubernetes_ssa',
    'plan-v1', 'canon-v1', 'inventory-v1', statement_timestamp()
);

INSERT INTO pipeline_core.plan_resources(
    plan_id, ordinal, resource_id, intended_effect, manifest_digest,
    requested_owner_id, preflight_status, mutation_scope_digest
) VALUES (
    '00000000-0000-0000-0000-000000000403', 0,
    '00000000-0000-0000-0000-000000000402', 'create', 'manifest-v1',
    '00000000-0000-0000-0000-000000000201', 'absent', 'scope-v1'
);

INSERT INTO pipeline_core.recovery_episodes(
    episode_id, intent_id, intent_revision, kube_session_id,
    started_at, deadline_at, state
) VALUES
    ('00000000-0000-0000-0000-000000000501',
     '00000000-0000-0000-0000-000000000401', 1,
     '00000000-0000-0000-0000-000000000303', statement_timestamp(),
     statement_timestamp() + interval '1 hour', 'active'),
    ('00000000-0000-0000-0000-000000000502',
     '00000000-0000-0000-0000-000000000401', 1,
     '00000000-0000-0000-0000-000000000303', statement_timestamp(),
     statement_timestamp() + interval '1 hour', 'active');

INSERT INTO pipeline_audit.observations(
    observation_id, episode_id, kube_session_id, resource_id, sequence_no,
    schema_version, observation_digest, freshness, target_health, clock_status,
    evidence_id, observed_at, stale_after
) VALUES (
    '00000000-0000-0000-0000-000000000601',
    '00000000-0000-0000-0000-000000000501',
    '00000000-0000-0000-0000-000000000303',
    '00000000-0000-0000-0000-000000000402', 0, 'v1', 'observation-v1',
    'fresh', 'healthy', 'trusted', '00000000-0000-0000-0000-00000000e003',
    statement_timestamp(), statement_timestamp() + interval '20 minutes'
);


INSERT INTO pipeline_core.operations(
    operation_id, idempotency_version, idempotency_key, intent_id,
    intent_revision, kube_session_id, episode_id, action, request_digest,
    desired_effect_digest, state, created_epoch, created_at, updated_at
) VALUES (
    '00000000-0000-0000-0000-000000000701', 'v1', 'test-operation-v1',
    '00000000-0000-0000-0000-000000000401', 1,
    '00000000-0000-0000-0000-000000000304',
    '00000000-0000-0000-0000-000000000501', 'deploy', 'request-v1',
    'desired-effect-v1', 'proposed', :'executor_epoch', statement_timestamp(),
    statement_timestamp()
);

INSERT INTO pipeline_core.effects(
    effect_id, operation_id, plan_id, effect_no, effect_type, resource_id,
    target_digest, request_digest, fingerprint_version, effect_fingerprint,
    operation_marker, state, created_at, updated_at
) VALUES (
    '00000000-0000-0000-0000-000000000801',
    '00000000-0000-0000-0000-000000000701',
    '00000000-0000-0000-0000-000000000403', 0, 'kube_create',
    '00000000-0000-0000-0000-000000000402', 'target-v1', 'effect-request-v1',
    'v1', 'effect-fingerprint-v1', 'operation-marker-v1', 'planned',
    statement_timestamp(), statement_timestamp()
);

INSERT INTO pipeline_core.effect_attempts(
    attempt_id, effect_id, attempt_no, executor_epoch, state, dispatch_status,
    observed_effect_status, created_at, updated_at
) VALUES (
    '00000000-0000-0000-0000-000000000901',
    '00000000-0000-0000-0000-000000000801', 1, :'executor_epoch',
    'proposed', 'not_committed', 'not_checked', statement_timestamp(),
    statement_timestamp()
);

INSERT INTO pipeline_audit.guard_decisions(
    guard_decision_id, attempt_id, observation_id, policy_id, trust_epoch,
    artifact_authorization_id, decision, reason_code, plan_digest, action_digest,
    session_digest, target_precondition_digest, policy_digest,
    observation_digest, canonicalization_version, executor_epoch, valid_until,
    decision_digest, created_at
) VALUES (
    '00000000-0000-0000-0000-000000000a01',
    '00000000-0000-0000-0000-000000000901',
    '00000000-0000-0000-0000-000000000601',
    '00000000-0000-0000-0000-000000000105', :'initial_trust_epoch',
    '00000000-0000-0000-0000-000000000104', 'allow', 'all_invariants_hold',
    'plan-v1', 'action-v1', 'mutate-session-v1', 'precondition-v1',
    'guard-policy-v1', 'observation-v1', 'canon-v1', :'executor_epoch',
    statement_timestamp() + interval '10 minutes', 'guard-decision-v1',
    statement_timestamp()
);

