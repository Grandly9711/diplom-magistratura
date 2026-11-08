-- TARGET A' operation store for PostgreSQL 15+.
-- Application-generated IDs are UUIDv7. Times are timestamptz.
-- Never store private keys, passwords or Kubernetes credentials here.

BEGIN;

CREATE SCHEMA IF NOT EXISTS pipeline_core;
CREATE SCHEMA IF NOT EXISTS pipeline_audit;
CREATE SCHEMA IF NOT EXISTS pipeline_security;
CREATE SCHEMA IF NOT EXISTS pipeline_api;

CREATE TABLE pipeline_audit.evidence_objects (
    evidence_id UUID PRIMARY KEY,
    evidence_kind TEXT NOT NULL CHECK (evidence_kind IN (
        'artifact_verification','target_snapshot','api_response','reconciliation',
        'experiment_manifest','key_compromise','trust_policy','audit_export'
    )),
    schema_version TEXT NOT NULL,
    content_digest TEXT NOT NULL,
    storage_ref TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    retain_until TIMESTAMPTZ,
    UNIQUE (schema_version, content_digest),
    CHECK (retain_until IS NULL OR retain_until >= created_at)
);

CREATE TABLE pipeline_security.trust_epochs (
    trust_epoch BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    previous_epoch BIGINT REFERENCES pipeline_security.trust_epochs(trust_epoch),
    policy_digest TEXT NOT NULL,
    cause TEXT NOT NULL CHECK (cause IN (
        'initialization','policy_change','key_suspected','key_revoked',
        'key_rotation','root_rotation','emergency_lockdown'
    )),
    actor_ref TEXT NOT NULL,
    evidence_id UUID REFERENCES pipeline_audit.evidence_objects(evidence_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK ((cause = 'initialization' AND previous_epoch IS NULL)
        OR (cause <> 'initialization' AND previous_epoch IS NOT NULL))
);

CREATE TABLE pipeline_security.trust_state (
    singleton_id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton_id),
    current_epoch BIGINT NOT NULL UNIQUE
        REFERENCES pipeline_security.trust_epochs(trust_epoch),
    emergency_lockdown BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE pipeline_security.trust_policy_versions (
    trust_policy_id UUID NOT NULL,
    version BIGINT NOT NULL CHECK (version >= 1),
    trust_epoch BIGINT NOT NULL REFERENCES pipeline_security.trust_epochs(trust_epoch),
    policy_digest TEXT NOT NULL UNIQUE,
    policy_ref TEXT NOT NULL,
    required_signatures INTEGER NOT NULL DEFAULT 1 CHECK (required_signatures >= 1),
    status TEXT NOT NULL CHECK (status IN ('active','superseded','emergency_denied')),
    approved_by_digest TEXT NOT NULL,
    evidence_id UUID NOT NULL REFERENCES pipeline_audit.evidence_objects(evidence_id),
    effective_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (trust_policy_id, version),
    UNIQUE (trust_policy_id, version, trust_epoch)
);

CREATE TABLE pipeline_security.signer_identities (
    signer_id UUID PRIMARY KEY,
    identity_kind TEXT NOT NULL CHECK (identity_kind IN (
        'sigstore_keyless','x509','kms_key','offline_key'
    )),
    issuer TEXT NOT NULL,
    subject TEXT NOT NULL,
    key_id TEXT NOT NULL,
    public_material_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active','suspected','revoked','retired','destroyed')),
    not_before TIMESTAMPTZ,
    not_after TIMESTAMPTZ,
    compromise_suspected_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    state_version BIGINT NOT NULL DEFAULT 0 CHECK (state_version >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (issuer, subject, key_id),
    CHECK (not_after IS NULL OR not_before IS NULL OR not_after > not_before),
    CHECK (status <> 'suspected' OR compromise_suspected_at IS NOT NULL),
    CHECK (status <> 'revoked' OR revoked_at IS NOT NULL)
);

CREATE TABLE pipeline_security.key_compromise_events (
    compromise_event_id UUID PRIMARY KEY,
    signer_id UUID NOT NULL REFERENCES pipeline_security.signer_identities(signer_id),
    event_kind TEXT NOT NULL CHECK (event_kind IN ('suspected','confirmed')),
    suspected_from TIMESTAMPTZ,
    detected_at TIMESTAMPTZ NOT NULL,
    trust_epoch BIGINT NOT NULL REFERENCES pipeline_security.trust_epochs(trust_epoch),
    reason TEXT NOT NULL,
    actor_ref TEXT NOT NULL,
    evidence_id UUID NOT NULL REFERENCES pipeline_audit.evidence_objects(evidence_id),
    replacement_signer_id UUID REFERENCES pipeline_security.signer_identities(signer_id),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (suspected_from IS NULL OR suspected_from <= detected_at),
    CHECK (replacement_signer_id IS NULL OR replacement_signer_id <> signer_id)
);

CREATE TABLE pipeline_security.artifact_signature_evidence (
    signature_evidence_id UUID PRIMARY KEY,
    artifact_digest TEXT NOT NULL,
    signer_id UUID NOT NULL REFERENCES pipeline_security.signer_identities(signer_id),
    signature_bundle_digest TEXT NOT NULL,
    signed_at TIMESTAMPTZ,
    integrated_at TIMESTAMPTZ,
    transparency_log_id TEXT,
    inclusion_proof_digest TEXT,
    evidence_id UUID NOT NULL REFERENCES pipeline_audit.evidence_objects(evidence_id),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (artifact_digest, signer_id, signature_bundle_digest),
    CHECK ((transparency_log_id IS NULL AND inclusion_proof_digest IS NULL)
        OR (transparency_log_id IS NOT NULL AND inclusion_proof_digest IS NOT NULL))
);

CREATE TABLE pipeline_security.artifact_authorizations (
    artifact_authorization_id UUID PRIMARY KEY,
    artifact_digest TEXT NOT NULL,
    trust_policy_id UUID NOT NULL,
    trust_policy_version BIGINT NOT NULL,
    trust_epoch BIGINT NOT NULL,
    signer_set_digest TEXT NOT NULL,
    signature_count INTEGER NOT NULL CHECK (signature_count >= 0),
    required_signature_count INTEGER NOT NULL CHECK (required_signature_count >= 1),
    verdict TEXT NOT NULL CHECK (verdict IN ('allow','deny','quarantined','indeterminate')),
    reason_code TEXT NOT NULL,
    evidence_id UUID NOT NULL REFERENCES pipeline_audit.evidence_objects(evidence_id),
    authorized_at TIMESTAMPTZ NOT NULL,
    valid_until TIMESTAMPTZ NOT NULL,
    authorization_digest TEXT NOT NULL UNIQUE,
    FOREIGN KEY (trust_policy_id, trust_policy_version, trust_epoch)
        REFERENCES pipeline_security.trust_policy_versions(trust_policy_id, version, trust_epoch),
    CHECK (valid_until > authorized_at),
    CHECK (verdict <> 'allow' OR signature_count >= required_signature_count)
);

CREATE TABLE pipeline_security.artifact_authorization_signatures (
    artifact_authorization_id UUID NOT NULL
        REFERENCES pipeline_security.artifact_authorizations(artifact_authorization_id),
    signature_evidence_id UUID NOT NULL
        REFERENCES pipeline_security.artifact_signature_evidence(signature_evidence_id),
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    PRIMARY KEY (artifact_authorization_id, signature_evidence_id),
    UNIQUE (artifact_authorization_id, ordinal)
);

CREATE TABLE pipeline_security.guard_policy_artifacts (
    policy_id UUID PRIMARY KEY,
    policy_version TEXT NOT NULL,
    policy_digest TEXT NOT NULL UNIQUE,
    policy_ref TEXT NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE pipeline_core.owner_instances (
    owner_instance_id UUID PRIMARY KEY,
    marker_version INTEGER NOT NULL CHECK (marker_version >= 1),
    created_at TIMESTAMPTZ NOT NULL,
    retired_at TIMESTAMPTZ,
    CHECK (retired_at IS NULL OR retired_at >= created_at)
);

CREATE TABLE pipeline_core.store_metadata (
    singleton_id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton_id),
    store_uuid UUID NOT NULL UNIQUE,
    owner_instance_id UUID NOT NULL REFERENCES pipeline_core.owner_instances(owner_instance_id),
    schema_version INTEGER NOT NULL CHECK (schema_version >= 1),
    canonicalization_version TEXT NOT NULL,
    initialized_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE pipeline_core.executor_epochs (
    epoch BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    holder_id TEXT NOT NULL,
    acquired_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    lease_expires_at TIMESTAMPTZ NOT NULL,
    released_at TIMESTAMPTZ,
    state TEXT NOT NULL CHECK (state IN ('active','released','superseded','expired')),
    CHECK (lease_expires_at > acquired_at),
    CHECK (released_at IS NULL OR released_at >= acquired_at)
);

CREATE TABLE pipeline_core.executor_fence (
    singleton_id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton_id),
    current_epoch BIGINT NOT NULL UNIQUE REFERENCES pipeline_core.executor_epochs(epoch),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE pipeline_core.controller_runs (
    run_id UUID PRIMARY KEY,
    owner_instance_id UUID NOT NULL REFERENCES pipeline_core.owner_instances(owner_instance_id),
    executor_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs(epoch),
    started_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    state TEXT NOT NULL CHECK (state IN (
        'starting','ready','draining','stopped','superseded','crashed'
    )),
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);

CREATE TABLE pipeline_core.cluster_identities (
    cluster_identity_id UUID PRIMARY KEY,
    identity_scheme TEXT NOT NULL,
    identity_digest TEXT NOT NULL,
    endpoint_digest TEXT NOT NULL,
    ca_or_spki_digest TEXT NOT NULL,
    kube_system_uid TEXT,
    first_seen_at TIMESTAMPTZ NOT NULL,
    UNIQUE (identity_scheme, identity_digest)
);

CREATE TABLE pipeline_core.kube_sessions (
    kube_session_id UUID PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES pipeline_core.controller_runs(run_id),
    cluster_identity_id UUID NOT NULL
        REFERENCES pipeline_core.cluster_identities(cluster_identity_id),
    kubeconfig_digest TEXT NOT NULL,
    context_label TEXT NOT NULL,
    capability TEXT NOT NULL CHECK (capability IN ('observe','mutate_owned','bootstrap')),
    credential_ref TEXT,
    session_digest TEXT NOT NULL UNIQUE,
    captured_at TIMESTAMPTZ NOT NULL,
    valid_until TIMESTAMPTZ,
    CHECK (valid_until IS NULL OR valid_until > captured_at)
);

CREATE TABLE pipeline_core.accepted_intents (
    intent_id UUID NOT NULL,
    revision BIGINT NOT NULL CHECK (revision >= 0),
    intent_stream_key TEXT NOT NULL,
    owner_instance_id UUID NOT NULL REFERENCES pipeline_core.owner_instances(owner_instance_id),
    cluster_identity_id UUID NOT NULL
        REFERENCES pipeline_core.cluster_identities(cluster_identity_id),
    namespace TEXT NOT NULL CHECK (namespace <> ''),
    workload_api_group TEXT NOT NULL DEFAULT 'apps',
    workload_resource TEXT NOT NULL CHECK (workload_resource = 'deployments'),
    workload_name TEXT NOT NULL CHECK (workload_name <> ''),
    container_name TEXT NOT NULL CHECK (container_name <> ''),
    payload_digest TEXT NOT NULL,
    artifact_digest TEXT NOT NULL,
    artifact_authorization_id UUID NOT NULL
        REFERENCES pipeline_security.artifact_authorizations(artifact_authorization_id),
    digest_algorithm TEXT NOT NULL DEFAULT 'sha256',
    canonicalization_version TEXT NOT NULL,
    payload_ref TEXT,
    guard_policy_digest TEXT NOT NULL,
    accepted_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (intent_id, revision),
    UNIQUE (owner_instance_id, intent_stream_key, revision),
    UNIQUE (
        owner_instance_id, cluster_identity_id, namespace, workload_api_group,
        workload_resource, workload_name, container_name, revision
    )
);

CREATE TABLE pipeline_core.resource_identities (
    resource_id UUID PRIMARY KEY,
    cluster_identity_id UUID NOT NULL
        REFERENCES pipeline_core.cluster_identities(cluster_identity_id),
    api_group TEXT NOT NULL DEFAULT 'apps',
    api_resource TEXT NOT NULL CHECK (api_resource = 'deployments'),
    namespace TEXT NOT NULL CHECK (namespace <> ''),
    name TEXT NOT NULL CHECK (name <> ''),
    UNIQUE (cluster_identity_id, api_group, api_resource, namespace, name)
);

CREATE TABLE pipeline_core.deployment_plans (
    plan_id UUID PRIMARY KEY,
    intent_id UUID NOT NULL,
    intent_revision BIGINT NOT NULL,
    kube_session_id UUID NOT NULL REFERENCES pipeline_core.kube_sessions(kube_session_id),
    strategy TEXT NOT NULL CHECK (strategy = 'kubernetes_ssa'),
    plan_digest TEXT NOT NULL,
    digest_algorithm TEXT NOT NULL DEFAULT 'sha256',
    canonicalization_version TEXT NOT NULL,
    inventory_digest TEXT NOT NULL,
    plan_ref TEXT,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (canonicalization_version, plan_digest),
    FOREIGN KEY (intent_id, intent_revision)
        REFERENCES pipeline_core.accepted_intents(intent_id, revision)
);

CREATE TABLE pipeline_core.plan_resources (
    plan_id UUID NOT NULL REFERENCES pipeline_core.deployment_plans(plan_id),
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    resource_id UUID NOT NULL REFERENCES pipeline_core.resource_identities(resource_id),
    intended_effect TEXT NOT NULL CHECK (intended_effect IN ('create','ssa_update','observe')),
    manifest_digest TEXT NOT NULL,
    requested_owner_id UUID NOT NULL REFERENCES pipeline_core.owner_instances(owner_instance_id),
    field_manager TEXT,
    preflight_status TEXT NOT NULL CHECK (preflight_status IN (
        'absent','owned','foreign','conflict','unknown'
    )),
    expected_uid TEXT,
    expected_resource_version TEXT,
    mutation_scope_digest TEXT NOT NULL,
    PRIMARY KEY (plan_id, ordinal),
    UNIQUE (plan_id, resource_id),
    CHECK (
        (intended_effect = 'create' AND preflight_status = 'absent'
            AND expected_uid IS NULL AND expected_resource_version IS NULL)
        OR
        (intended_effect = 'ssa_update' AND preflight_status = 'owned'
            AND expected_uid IS NOT NULL AND expected_resource_version IS NOT NULL
            AND field_manager IS NOT NULL)
        OR intended_effect = 'observe'
    )
);

CREATE TABLE pipeline_core.recovery_episodes (
    episode_id UUID PRIMARY KEY,
    intent_id UUID NOT NULL,
    intent_revision BIGINT NOT NULL,
    kube_session_id UUID NOT NULL REFERENCES pipeline_core.kube_sessions(kube_session_id),
    started_at TIMESTAMPTZ NOT NULL,
    deadline_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    state TEXT NOT NULL CHECK (state IN (
        'active','succeeded','failed','exhausted','attention_required'
    )),
    random_seed BIGINT,
    FOREIGN KEY (intent_id, intent_revision)
        REFERENCES pipeline_core.accepted_intents(intent_id, revision),
    CHECK (deadline_at > started_at),
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);

CREATE TABLE pipeline_audit.observations (
    observation_id UUID PRIMARY KEY,
    episode_id UUID REFERENCES pipeline_core.recovery_episodes(episode_id),
    kube_session_id UUID NOT NULL REFERENCES pipeline_core.kube_sessions(kube_session_id),
    resource_id UUID REFERENCES pipeline_core.resource_identities(resource_id),
    sequence_no BIGINT,
    schema_version TEXT NOT NULL,
    observation_digest TEXT NOT NULL UNIQUE,
    freshness TEXT NOT NULL CHECK (freshness IN ('fresh','stale','unknown')),
    target_health TEXT NOT NULL CHECK (target_health IN (
        'healthy','degraded','failed','missing','unknown'
    )),
    clock_status TEXT NOT NULL CHECK (clock_status IN ('trusted','guard_band','uncertain')),
    evidence_id UUID REFERENCES pipeline_audit.evidence_objects(evidence_id),
    observed_at TIMESTAMPTZ NOT NULL,
    stale_after TIMESTAMPTZ NOT NULL,
    UNIQUE (episode_id, sequence_no),
    UNIQUE (observation_id, episode_id),
    CHECK (stale_after >= observed_at)
);

CREATE TABLE pipeline_core.operations (
    operation_id UUID PRIMARY KEY,
    idempotency_version TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    intent_id UUID NOT NULL,
    intent_revision BIGINT NOT NULL,
    kube_session_id UUID NOT NULL REFERENCES pipeline_core.kube_sessions(kube_session_id),
    episode_id UUID REFERENCES pipeline_core.recovery_episodes(episode_id),
    action TEXT NOT NULL CHECK (action IN (
        'deploy','artifact_fetch','transport_connect','verify','reconcile',
        'observe','wait','noop','security_revalidate'
    )),
    request_digest TEXT NOT NULL,
    desired_effect_digest TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'proposed','active','succeeded','failed','indeterminate','denied',
        'noop','cancelled','superseded','attention_required'
    )),
    state_version BIGINT NOT NULL DEFAULT 0 CHECK (state_version >= 0),
    created_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs(epoch),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    terminal_at TIMESTAMPTZ,
    result_code TEXT,
    result_schema_version TEXT,
    result_digest TEXT,
    result_ref TEXT,
    UNIQUE (idempotency_version, idempotency_key),
    FOREIGN KEY (intent_id, intent_revision)
        REFERENCES pipeline_core.accepted_intents(intent_id, revision),
    CHECK (updated_at >= created_at),
    CHECK (
        (state IN ('succeeded','failed','denied','noop','cancelled',
            'superseded','attention_required') AND terminal_at IS NOT NULL)
        OR (state IN ('proposed','active','indeterminate') AND terminal_at IS NULL)
    ),
    CHECK (terminal_at IS NULL OR terminal_at >= created_at)
);

CREATE TABLE pipeline_core.effects (
    effect_id UUID PRIMARY KEY,
    operation_id UUID NOT NULL REFERENCES pipeline_core.operations(operation_id),
    plan_id UUID REFERENCES pipeline_core.deployment_plans(plan_id),
    effect_no INTEGER NOT NULL CHECK (effect_no >= 0),
    effect_type TEXT NOT NULL CHECK (effect_type IN (
        'kube_create','kube_ssa_update','transport_connect','artifact_fetch'
    )),
    resource_id UUID REFERENCES pipeline_core.resource_identities(resource_id),
    target_digest TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    fingerprint_version TEXT NOT NULL,
    effect_fingerprint TEXT NOT NULL,
    operation_marker TEXT,
    expected_binding_digest TEXT,
    expected_uid TEXT,
    expected_resource_version TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'planned','active','succeeded','failed_no_effect','reconciled_absent',
        'indeterminate','attention_required'
    )),
    state_version BIGINT NOT NULL DEFAULT 0 CHECK (state_version >= 0),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    UNIQUE (operation_id, effect_no),
    UNIQUE (fingerprint_version, effect_fingerprint),
    CHECK (updated_at >= created_at),
    CHECK (effect_type IN ('transport_connect','artifact_fetch') OR resource_id IS NOT NULL),
    CHECK (effect_type IN ('transport_connect','artifact_fetch') OR plan_id IS NOT NULL),
    CHECK (effect_type <> 'kube_ssa_update' OR (
        expected_binding_digest IS NOT NULL AND expected_uid IS NOT NULL
        AND expected_resource_version IS NOT NULL
    )),
    CHECK (effect_type <> 'kube_create' OR (
        expected_binding_digest IS NULL AND expected_uid IS NULL
        AND expected_resource_version IS NULL
    ))
);

CREATE TABLE pipeline_core.effect_attempts (
    attempt_id UUID PRIMARY KEY,
    effect_id UUID NOT NULL REFERENCES pipeline_core.effects(effect_id),
    attempt_no INTEGER NOT NULL CHECK (attempt_no >= 1),
    executor_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs(epoch),
    state TEXT NOT NULL CHECK (state IN (
        'proposed','reserved','executing','verifying','indeterminate','reconciling',
        'succeeded','failed_no_effect','reconciled_absent','denied','noop',
        'cancelled','attention_required'
    )),
    dispatch_status TEXT NOT NULL CHECK (dispatch_status IN (
        'not_committed','may_have_been_sent','response_received'
    )),
    observed_effect_status TEXT NOT NULL CHECK (observed_effect_status IN (
        'not_checked','effect_observed','absence_proven','currently_absent','unknown'
    )),
    state_version BIGINT NOT NULL DEFAULT 0 CHECK (state_version >= 0),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    dispatched_at TIMESTAMPTZ,
    response_at TIMESTAMPTZ,
    terminal_at TIMESTAMPTZ,
    error_code TEXT,
    UNIQUE (effect_id, attempt_no),
    CHECK (updated_at >= created_at),
    CHECK (state <> 'failed_no_effect' OR observed_effect_status = 'absence_proven'),
    CHECK (state <> 'reconciled_absent' OR observed_effect_status = 'currently_absent'),
    CHECK (state <> 'succeeded' OR observed_effect_status = 'effect_observed'),
    CHECK (state NOT IN ('succeeded','failed_no_effect','reconciled_absent','denied',
        'noop','cancelled','attention_required') OR terminal_at IS NOT NULL),
    CHECK (state NOT IN ('proposed','reserved','denied','noop','cancelled')
        OR dispatch_status = 'not_committed'),
    CHECK (state <> 'executing' OR dispatch_status = 'may_have_been_sent'),
    CHECK (state <> 'verifying' OR dispatch_status = 'response_received'),
    CHECK ((dispatch_status = 'not_committed' AND dispatched_at IS NULL)
        OR (dispatch_status <> 'not_committed' AND dispatched_at IS NOT NULL)),
    CHECK (dispatch_status <> 'response_received' OR response_at IS NOT NULL),
    CHECK (dispatched_at IS NULL OR dispatched_at >= created_at),
    CHECK (response_at IS NULL OR response_at >= dispatched_at),
    CHECK (terminal_at IS NULL OR terminal_at >= created_at)
);

CREATE UNIQUE INDEX one_unresolved_attempt_per_effect
    ON pipeline_core.effect_attempts(effect_id)
    WHERE state IN ('proposed','reserved','executing','verifying','indeterminate','reconciling');

CREATE TABLE pipeline_audit.operation_transitions (
    operation_id UUID NOT NULL REFERENCES pipeline_core.operations(operation_id),
    seq BIGINT NOT NULL CHECK (seq >= 0),
    from_state TEXT,
    to_state TEXT NOT NULL,
    event_code TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    actor_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs(epoch),
    evidence_id UUID REFERENCES pipeline_audit.evidence_objects(evidence_id),
    at_time TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (operation_id, seq),
    CHECK ((seq = 0 AND from_state IS NULL) OR (seq > 0 AND from_state IS NOT NULL))
);

CREATE TABLE pipeline_audit.attempt_transitions (
    attempt_id UUID NOT NULL REFERENCES pipeline_core.effect_attempts(attempt_id),
    seq BIGINT NOT NULL CHECK (seq >= 0),
    from_state TEXT,
    to_state TEXT NOT NULL,
    event_code TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    actor_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs(epoch),
    at_time TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (attempt_id, seq),
    CHECK ((seq = 0 AND from_state IS NULL) OR (seq > 0 AND from_state IS NOT NULL))
);

CREATE TABLE pipeline_audit.guard_decisions (
    guard_decision_id UUID PRIMARY KEY,
    attempt_id UUID NOT NULL UNIQUE REFERENCES pipeline_core.effect_attempts(attempt_id),
    observation_id UUID NOT NULL REFERENCES pipeline_audit.observations(observation_id),
    policy_id UUID NOT NULL REFERENCES pipeline_security.guard_policy_artifacts(policy_id),
    trust_epoch BIGINT NOT NULL REFERENCES pipeline_security.trust_epochs(trust_epoch),
    artifact_authorization_id UUID
        REFERENCES pipeline_security.artifact_authorizations(artifact_authorization_id),
    decision TEXT NOT NULL CHECK (decision IN ('allow','deny','noop')),
    reason_code TEXT NOT NULL,
    plan_digest TEXT NOT NULL,
    action_digest TEXT NOT NULL,
    session_digest TEXT NOT NULL,
    target_precondition_digest TEXT NOT NULL,
    transport_requirement_digest TEXT,
    policy_digest TEXT NOT NULL,
    observation_digest TEXT NOT NULL,
    canonicalization_version TEXT NOT NULL,
    executor_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs(epoch),
    valid_until TIMESTAMPTZ NOT NULL,
    decision_digest TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL,
    CHECK (valid_until > created_at)
);

CREATE TABLE pipeline_audit.effect_receipts (
    receipt_id UUID PRIMARY KEY,
    attempt_id UUID NOT NULL REFERENCES pipeline_core.effect_attempts(attempt_id),
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    receipt_kind TEXT NOT NULL CHECK (receipt_kind IN (
        'api_response','reconciliation','verification'
    )),
    outcome TEXT NOT NULL CHECK (outcome IN (
        'accepted','rejected','conflict','not_found','already_exists',
        'expected_observed','absence_observed','different_object','unknown'
    )),
    observed_effect_status TEXT NOT NULL CHECK (observed_effect_status IN (
        'effect_observed','absence_proven','currently_absent','unknown'
    )),
    target_uid TEXT,
    target_resource_version TEXT,
    target_generation BIGINT CHECK (target_generation IS NULL OR target_generation >= 0),
    response_code TEXT,
    schema_version TEXT NOT NULL,
    envelope_digest TEXT NOT NULL,
    evidence_id UUID REFERENCES pipeline_audit.evidence_objects(evidence_id),
    observed_at TIMESTAMPTZ NOT NULL,
    UNIQUE (attempt_id, ordinal),
    UNIQUE (schema_version, envelope_digest)
);

CREATE TABLE pipeline_audit.verification_evidence (
    verification_id UUID PRIMARY KEY,
    operation_id UUID NOT NULL REFERENCES pipeline_core.operations(operation_id),
    receipt_id UUID REFERENCES pipeline_audit.effect_receipts(receipt_id),
    resource_id UUID REFERENCES pipeline_core.resource_identities(resource_id),
    artifact_authorization_id UUID NOT NULL
        REFERENCES pipeline_security.artifact_authorizations(artifact_authorization_id),
    verdict TEXT NOT NULL CHECK (verdict IN (
        'matches','currently_absent','no_effect_proven','conflict','unavailable'
    )),
    expected_digest TEXT NOT NULL,
    actual_digest TEXT,
    target_uid TEXT,
    target_resource_version TEXT,
    evidence_id UUID NOT NULL REFERENCES pipeline_audit.evidence_objects(evidence_id),
    observed_at TIMESTAMPTZ NOT NULL,
    UNIQUE (operation_id, evidence_id),
    CHECK (verdict <> 'matches' OR (
        resource_id IS NOT NULL AND actual_digest = expected_digest
        AND target_uid IS NOT NULL AND target_resource_version IS NOT NULL
    ))
);

CREATE TABLE pipeline_core.resource_bindings (
    binding_id UUID PRIMARY KEY,
    resource_id UUID NOT NULL REFERENCES pipeline_core.resource_identities(resource_id),
    owner_instance_id UUID NOT NULL REFERENCES pipeline_core.owner_instances(owner_instance_id),
    artifact_authorization_id UUID NOT NULL
        REFERENCES pipeline_security.artifact_authorizations(artifact_authorization_id),
    uid TEXT NOT NULL,
    resource_version TEXT NOT NULL,
    generation BIGINT CHECK (generation IS NULL OR generation >= 0),
    container_name TEXT NOT NULL,
    owner_marker TEXT NOT NULL,
    field_manager TEXT NOT NULL,
    binding_digest TEXT NOT NULL UNIQUE,
    established_by_operation UUID NOT NULL REFERENCES pipeline_core.operations(operation_id),
    last_verification_id UUID NOT NULL
        REFERENCES pipeline_audit.verification_evidence(verification_id),
    last_verified_at TIMESTAMPTZ NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('active','quarantined','superseded','retired')),
    state_version BIGINT NOT NULL DEFAULT 0 CHECK (state_version >= 0),
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE UNIQUE INDEX one_active_binding_per_resource
    ON pipeline_core.resource_bindings(resource_id) WHERE state = 'active';

CREATE TABLE pipeline_core.budget_accounts (
    budget_id UUID PRIMARY KEY,
    episode_id UUID NOT NULL REFERENCES pipeline_core.recovery_episodes(episode_id),
    budget_kind TEXT NOT NULL CHECK (budget_kind IN (
        'attempts','route_switches','network_contacts','elapsed_ms','cost_microunits'
    )),
    limit_value BIGINT NOT NULL CHECK (limit_value >= 0),
    reserved_value BIGINT NOT NULL DEFAULT 0 CHECK (reserved_value >= 0),
    consumed_value BIGINT NOT NULL DEFAULT 0 CHECK (consumed_value >= 0),
    state TEXT NOT NULL CHECK (state IN ('open','exhausted','closed','frozen')),
    state_version BIGINT NOT NULL DEFAULT 0 CHECK (state_version >= 0),
    UNIQUE (episode_id, budget_kind),
    CHECK (reserved_value + consumed_value <= limit_value)
);

CREATE TABLE pipeline_core.budget_reservations (
    budget_reservation_id UUID PRIMARY KEY,
    budget_id UUID NOT NULL REFERENCES pipeline_core.budget_accounts(budget_id),
    attempt_id UUID NOT NULL REFERENCES pipeline_core.effect_attempts(attempt_id),
    amount BIGINT NOT NULL CHECK (amount > 0),
    state TEXT NOT NULL CHECK (state IN ('reserved','consumed','released','frozen')),
    reserved_at TIMESTAMPTZ NOT NULL,
    finalized_at TIMESTAMPTZ,
    UNIQUE (budget_id, attempt_id),
    CHECK ((state = 'reserved' AND finalized_at IS NULL)
        OR (state <> 'reserved' AND finalized_at IS NOT NULL))
);

CREATE TABLE pipeline_core.cooldowns (
    episode_id UUID NOT NULL REFERENCES pipeline_core.recovery_episodes(episode_id),
    action_key TEXT NOT NULL,
    until_time TIMESTAMPTZ NOT NULL,
    set_by_attempt_id UUID NOT NULL REFERENCES pipeline_core.effect_attempts(attempt_id),
    policy_digest TEXT NOT NULL,
    PRIMARY KEY (episode_id, action_key)
);

-- Hash chain is exported to an independent WORM sink; it does not protect
-- against a PostgreSQL superuser on its own.
CREATE TABLE pipeline_audit.audit_streams (
    stream_id TEXT PRIMARY KEY,
    head_seq BIGINT NOT NULL DEFAULT -1,
    head_hash TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK ((head_seq = -1 AND head_hash IS NULL)
        OR (head_seq >= 0 AND head_hash IS NOT NULL))
);

CREATE TABLE pipeline_audit.audit_events (
    stream_id TEXT NOT NULL REFERENCES pipeline_audit.audit_streams(stream_id),
    seq BIGINT NOT NULL CHECK (seq >= 0),
    event_kind TEXT NOT NULL,
    entity_ref TEXT NOT NULL,
    actor_ref TEXT NOT NULL,
    trust_epoch BIGINT REFERENCES pipeline_security.trust_epochs(trust_epoch),
    payload_digest TEXT NOT NULL,
    previous_hash TEXT,
    event_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (stream_id, seq),
    CHECK ((seq = 0 AND previous_hash IS NULL)
        OR (seq > 0 AND previous_hash IS NOT NULL))
);

CREATE INDEX artifact_signatures_by_signer
    ON pipeline_security.artifact_signature_evidence(signer_id, artifact_digest);
CREATE INDEX artifact_authorizations_by_digest
    ON pipeline_security.artifact_authorizations(artifact_digest, authorized_at DESC);
CREATE INDEX accepted_intents_latest
    ON pipeline_core.accepted_intents(owner_instance_id, intent_stream_key, revision DESC);
CREATE INDEX kube_sessions_by_run ON pipeline_core.kube_sessions(run_id);
CREATE INDEX plan_resources_by_resource ON pipeline_core.plan_resources(resource_id);
CREATE INDEX operations_open ON pipeline_core.operations(updated_at)
    WHERE state IN ('proposed','active','indeterminate');
CREATE INDEX operations_by_intent
    ON pipeline_core.operations(intent_id, intent_revision, created_at);
CREATE INDEX operations_by_episode
    ON pipeline_core.operations(episode_id, created_at);
CREATE INDEX effects_by_operation ON pipeline_core.effects(operation_id, effect_no);
CREATE INDEX attempts_by_epoch ON pipeline_core.effect_attempts(executor_epoch, updated_at);
CREATE INDEX receipts_by_attempt_time
    ON pipeline_audit.effect_receipts(attempt_id, observed_at);
CREATE INDEX bindings_by_owner
    ON pipeline_core.resource_bindings(owner_instance_id, state);
CREATE INDEX budget_reservations_by_attempt
    ON pipeline_core.budget_reservations(attempt_id);

CREATE OR REPLACE FUNCTION pipeline_audit.reject_append_only_change()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    RAISE EXCEPTION '% is append-only', TG_TABLE_SCHEMA || '.' || TG_TABLE_NAME
        USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER evidence_objects_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.evidence_objects
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER operation_transitions_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.operation_transitions
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER attempt_transitions_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.attempt_transitions
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER observations_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.observations
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER guard_decisions_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.guard_decisions
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER effect_receipts_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.effect_receipts
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER verification_evidence_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.verification_evidence
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER audit_events_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.audit_events
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER trust_epochs_append_only
    BEFORE UPDATE OR DELETE ON pipeline_security.trust_epochs
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER trust_policies_append_only
    BEFORE UPDATE OR DELETE ON pipeline_security.trust_policy_versions
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER compromise_events_append_only
    BEFORE UPDATE OR DELETE ON pipeline_security.key_compromise_events
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER artifact_signatures_append_only
    BEFORE UPDATE OR DELETE ON pipeline_security.artifact_signature_evidence
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER artifact_authorizations_append_only
    BEFORE UPDATE OR DELETE ON pipeline_security.artifact_authorizations
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER authorization_signatures_append_only
    BEFORE UPDATE OR DELETE ON pipeline_security.artifact_authorization_signatures
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();

CREATE OR REPLACE FUNCTION pipeline_core.enforce_safe_retry()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pipeline_core
AS $$
BEGIN
    IF NEW.attempt_no > 1 AND NOT EXISTS (
        SELECT 1 FROM pipeline_core.effect_attempts previous
        WHERE previous.effect_id = NEW.effect_id
          AND previous.attempt_no = NEW.attempt_no - 1
          AND (
              previous.state = 'failed_no_effect'
              OR (previous.state = 'cancelled'
                  AND previous.dispatch_status = 'not_committed')
          )
    ) THEN
        RAISE EXCEPTION 'same-effect retry requires authoritative no-effect proof'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER retry_requires_safe_previous_attempt
    BEFORE INSERT ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.enforce_safe_retry();

CREATE OR REPLACE FUNCTION pipeline_core.enforce_guard_before_reserve()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
BEGIN
    IF NEW.state = 'reserved' AND OLD.state IS DISTINCT FROM 'reserved' AND NOT EXISTS (
        SELECT 1
        FROM pipeline_audit.guard_decisions gd
        JOIN pipeline_security.trust_state ts ON ts.singleton_id = TRUE
        LEFT JOIN pipeline_security.artifact_authorizations aa
          ON aa.artifact_authorization_id = gd.artifact_authorization_id
        WHERE gd.attempt_id = NEW.attempt_id
          AND gd.decision = 'allow'
          AND gd.executor_epoch = NEW.executor_epoch
          AND gd.trust_epoch = ts.current_epoch
          AND ts.emergency_lockdown = FALSE
          AND gd.valid_until > statement_timestamp()
          AND (
              gd.artifact_authorization_id IS NULL
              OR (aa.verdict = 'allow'
                  AND aa.trust_epoch = ts.current_epoch
                  AND aa.valid_until > statement_timestamp())
          )
    ) THEN
        RAISE EXCEPTION 'fresh GuardDecision/current trust epoch required before RESERVED'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER effect_attempt_requires_guard_before_reserve
    BEFORE UPDATE OF state ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.enforce_guard_before_reserve();

-- Last database-side barrier before the application commits the conservative
-- may_have_been_sent marker. Kubernetes does not understand this token; it is
-- still a local operation-store invariant, not remote API fencing.
CREATE OR REPLACE FUNCTION pipeline_core.enforce_dispatch_context()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
BEGIN
    IF (
        (NEW.state = 'executing' AND OLD.state IS DISTINCT FROM 'executing')
        OR
        (NEW.dispatch_status = 'may_have_been_sent'
            AND OLD.dispatch_status IS DISTINCT FROM 'may_have_been_sent')
    ) AND NOT EXISTS (
        SELECT 1
        FROM pipeline_core.executor_fence ef
        JOIN pipeline_core.executor_epochs ee
          ON ee.epoch = ef.current_epoch
        JOIN pipeline_audit.guard_decisions gd
          ON gd.attempt_id = NEW.attempt_id
        JOIN pipeline_security.trust_state ts
          ON ts.current_epoch = gd.trust_epoch
        LEFT JOIN pipeline_security.artifact_authorizations aa
          ON aa.artifact_authorization_id = gd.artifact_authorization_id
        WHERE ef.singleton_id = TRUE
          AND ef.current_epoch = NEW.executor_epoch
          AND ee.state = 'active'
          AND ee.lease_expires_at > statement_timestamp()
          AND gd.decision = 'allow'
          AND gd.executor_epoch = NEW.executor_epoch
          AND gd.valid_until > statement_timestamp()
          AND ts.emergency_lockdown = FALSE
          AND (
              gd.artifact_authorization_id IS NULL
              OR (aa.verdict = 'allow'
                  AND aa.trust_epoch = ts.current_epoch
                  AND aa.valid_until > statement_timestamp())
          )
    ) THEN
        RAISE EXCEPTION 'current lease, GuardDecision and trust epoch required before dispatch marker'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER effect_attempt_requires_current_dispatch_context
    BEFORE UPDATE OF state, dispatch_status ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.enforce_dispatch_context();

CREATE OR REPLACE FUNCTION pipeline_core.validate_intent_authorization()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pipeline_security
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pipeline_security.artifact_authorizations aa
        JOIN pipeline_security.trust_state ts ON ts.current_epoch = aa.trust_epoch
        WHERE aa.artifact_authorization_id = NEW.artifact_authorization_id
          AND aa.artifact_digest = NEW.artifact_digest
          AND aa.verdict = 'allow'
          AND aa.valid_until > NEW.accepted_at
          AND ts.emergency_lockdown = FALSE
    ) THEN
        RAISE EXCEPTION 'intent requires current allowed ArtifactAuthorization'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER accepted_intent_requires_current_artifact_authorization
    BEFORE INSERT ON pipeline_core.accepted_intents
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.validate_intent_authorization();

CREATE OR REPLACE FUNCTION pipeline_audit.validate_guard_context()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pipeline_core.effect_attempts ea
        JOIN pipeline_core.effects ef ON ef.effect_id = ea.effect_id
        JOIN pipeline_core.operations op ON op.operation_id = ef.operation_id
        JOIN pipeline_core.kube_sessions ks ON ks.kube_session_id = op.kube_session_id
        JOIN pipeline_audit.observations ob ON ob.observation_id = NEW.observation_id
        JOIN pipeline_security.guard_policy_artifacts pa ON pa.policy_id = NEW.policy_id
        JOIN pipeline_security.trust_state ts ON ts.current_epoch = NEW.trust_epoch
        WHERE ea.attempt_id = NEW.attempt_id
          AND ea.executor_epoch = NEW.executor_epoch
          AND ks.session_digest = NEW.session_digest
          AND ob.observation_digest = NEW.observation_digest
          AND pa.policy_digest = NEW.policy_digest
          AND ts.emergency_lockdown = FALSE
    ) THEN
        RAISE EXCEPTION 'Guard decision context or trust epoch mismatch'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER validate_guard_decision_context
    BEFORE INSERT ON pipeline_audit.guard_decisions
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.validate_guard_context();

CREATE OR REPLACE FUNCTION pipeline_core.validate_active_binding()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
BEGIN
    IF NEW.state = 'active' AND NOT EXISTS (
        SELECT 1
        FROM pipeline_audit.verification_evidence ve
        JOIN pipeline_security.artifact_authorizations aa
          ON aa.artifact_authorization_id = ve.artifact_authorization_id
        JOIN pipeline_security.trust_state ts ON ts.current_epoch = aa.trust_epoch
        WHERE ve.verification_id = NEW.last_verification_id
          AND ve.verdict = 'matches'
          AND ve.resource_id = NEW.resource_id
          AND ve.operation_id = NEW.established_by_operation
          AND ve.artifact_authorization_id = NEW.artifact_authorization_id
          AND ve.target_uid = NEW.uid
          AND ve.target_resource_version = NEW.resource_version
          AND ve.observed_at <= NEW.last_verified_at
          AND aa.verdict = 'allow'
          AND aa.valid_until > NEW.last_verified_at
          AND ts.emergency_lockdown = FALSE
    ) THEN
        RAISE EXCEPTION 'active binding requires matching evidence and current authorization'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER validate_active_binding_insert
    BEFORE INSERT ON pipeline_core.resource_bindings
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.validate_active_binding();
CREATE TRIGGER validate_active_binding_update
    BEFORE UPDATE ON pipeline_core.resource_bindings
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.validate_active_binding();

-- Atomic containment. Restoring trust is deliberately a separate dual-control action.
CREATE OR REPLACE FUNCTION pipeline_security.declare_key_compromise(
    p_event_id UUID,
    p_signer_id UUID,
    p_event_kind TEXT,
    p_suspected_from TIMESTAMPTZ,
    p_detected_at TIMESTAMPTZ,
    p_reason TEXT,
    p_actor_ref TEXT,
    p_evidence_id UUID,
    p_new_policy_digest TEXT
)
RETURNS BIGINT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    v_previous_epoch BIGINT;
    v_new_epoch BIGINT;
BEGIN
    IF p_event_kind NOT IN ('suspected','confirmed') THEN
        RAISE EXCEPTION 'invalid compromise event kind' USING ERRCODE = '22023';
    END IF;

    SELECT current_epoch INTO v_previous_epoch
    FROM pipeline_security.trust_state
    WHERE singleton_id = TRUE
    FOR UPDATE;

    IF v_previous_epoch IS NULL THEN
        RAISE EXCEPTION 'trust state is not initialized' USING ERRCODE = '55000';
    END IF;

    INSERT INTO pipeline_security.trust_epochs(
        previous_epoch, policy_digest, cause, actor_ref, evidence_id
    ) VALUES (
        v_previous_epoch,
        p_new_policy_digest,
        CASE WHEN p_event_kind = 'confirmed' THEN 'key_revoked' ELSE 'key_suspected' END,
        p_actor_ref,
        p_evidence_id
    ) RETURNING trust_epoch INTO v_new_epoch;

    UPDATE pipeline_security.trust_state
    SET current_epoch = v_new_epoch, updated_at = clock_timestamp()
    WHERE singleton_id = TRUE;

    UPDATE pipeline_security.signer_identities
    SET status = CASE WHEN p_event_kind = 'confirmed' THEN 'revoked' ELSE 'suspected' END,
        compromise_suspected_at = COALESCE(p_suspected_from, p_detected_at),
        revoked_at = CASE WHEN p_event_kind = 'confirmed' THEN p_detected_at ELSE revoked_at END,
        state_version = state_version + 1,
        updated_at = clock_timestamp()
    WHERE signer_id = p_signer_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'unknown signer' USING ERRCODE = '23503';
    END IF;

    INSERT INTO pipeline_security.key_compromise_events(
        compromise_event_id, signer_id, event_kind, suspected_from, detected_at,
        trust_epoch, reason, actor_ref, evidence_id
    ) VALUES (
        p_event_id, p_signer_id, p_event_kind, p_suspected_from, p_detected_at,
        v_new_epoch, p_reason, p_actor_ref, p_evidence_id
    );

    UPDATE pipeline_core.resource_bindings rb
    SET state = 'quarantined',
        state_version = state_version + 1,
        updated_at = clock_timestamp()
    WHERE rb.state = 'active'
      AND EXISTS (
          SELECT 1
          FROM pipeline_security.artifact_authorization_signatures aas
          JOIN pipeline_security.artifact_signature_evidence ase
            ON ase.signature_evidence_id = aas.signature_evidence_id
          WHERE aas.artifact_authorization_id = rb.artifact_authorization_id
            AND ase.signer_id = p_signer_id
      );

    RETURN v_new_epoch;
END;
$$;

CREATE VIEW pipeline_api.operation_status AS
SELECT operation_id, intent_id, intent_revision, action, state,
       created_at, updated_at, terminal_at, result_code
FROM pipeline_core.operations;

CREATE VIEW pipeline_api.binding_status AS
SELECT rb.binding_id, rb.resource_id, ri.cluster_identity_id,
       ri.namespace, ri.name, rb.container_name, rb.uid,
       rb.artifact_authorization_id, rb.last_verified_at, rb.state
FROM pipeline_core.resource_bindings rb
JOIN pipeline_core.resource_identities ri ON ri.resource_id = rb.resource_id;

CREATE VIEW pipeline_api.security_incident_status AS
SELECT ce.compromise_event_id, ce.signer_id, si.issuer, si.subject, si.key_id,
       ce.event_kind, ce.suspected_from, ce.detected_at, ce.trust_epoch,
       ce.reason, ce.recorded_at
FROM pipeline_security.key_compromise_events ce
JOIN pipeline_security.signer_identities si ON si.signer_id = ce.signer_id;

REVOKE ALL ON SCHEMA pipeline_core, pipeline_audit, pipeline_security, pipeline_api FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA
    pipeline_core, pipeline_audit, pipeline_security, pipeline_api FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA
    pipeline_core, pipeline_audit, pipeline_security, pipeline_api FROM PUBLIC;

COMMIT;
