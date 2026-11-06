-- Optional TARGET A' research logging extension for PostgreSQL 15+.
-- Apply after operation-store-target.postgresql.sql and postgres-role-bootstrap.sql.

BEGIN;

CREATE SCHEMA IF NOT EXISTS pipeline_research;

CREATE TABLE pipeline_research.experiment_manifests (
    experiment_manifest_id UUID PRIMARY KEY,
    episode_id UUID NOT NULL UNIQUE REFERENCES pipeline_core.recovery_episodes(episode_id),
    controller_build_digest TEXT NOT NULL,
    policy_assignment_digest TEXT NOT NULL,
    fault_scenario_digest TEXT NOT NULL,
    environment_digest TEXT NOT NULL,
    kubernetes_version TEXT NOT NULL,
    cohort_id TEXT NOT NULL,
    evidence_id UUID NOT NULL REFERENCES pipeline_audit.evidence_objects(evidence_id),
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE pipeline_research.planner_decisions (
    planner_decision_id UUID PRIMARY KEY,
    episode_id UUID NOT NULL REFERENCES pipeline_core.recovery_episodes(episode_id),
    observation_id UUID NOT NULL REFERENCES pipeline_audit.observations(observation_id),
    decision_no BIGINT NOT NULL CHECK (decision_no >= 0),
    requested_planner_kind TEXT NOT NULL,
    effective_planner_kind TEXT NOT NULL,
    fallback_reason TEXT,
    planner_digest TEXT NOT NULL,
    feature_extractor_digest TEXT NOT NULL,
    feature_vector_digest TEXT NOT NULL,
    candidate_generator_digest TEXT NOT NULL,
    behavior_policy_digest TEXT NOT NULL,
    random_seed BIGINT NOT NULL,
    rng_algorithm TEXT NOT NULL,
    rng_counter BIGINT NOT NULL CHECK (rng_counter >= 0),
    decided_at TIMESTAMPTZ NOT NULL,
    UNIQUE (episode_id, decision_no),
    UNIQUE (planner_decision_id, episode_id)
);

CREATE TABLE pipeline_research.planner_candidates (
    planner_decision_id UUID NOT NULL
        REFERENCES pipeline_research.planner_decisions(planner_decision_id),
    candidate_id UUID NOT NULL,
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    action TEXT NOT NULL,
    action_digest TEXT NOT NULL,
    route TEXT,
    is_masked BOOLEAN NOT NULL,
    mask_policy_digest TEXT NOT NULL,
    mask_reason TEXT,
    mask_evidence_id UUID REFERENCES pipeline_audit.evidence_objects(evidence_id),
    behavior_probability_ppm INTEGER NOT NULL
        CHECK (behavior_probability_ppm BETWEEN 0 AND 1000000),
    expected_success_ppm INTEGER
        CHECK (expected_success_ppm IS NULL OR expected_success_ppm BETWEEN 0 AND 1000000),
    expected_cost_microunits BIGINT
        CHECK (expected_cost_microunits IS NULL OR expected_cost_microunits >= 0),
    score_microunits BIGINT,
    PRIMARY KEY (planner_decision_id, candidate_id),
    UNIQUE (planner_decision_id, ordinal),
    UNIQUE (planner_decision_id, action_digest),
    CHECK (NOT is_masked OR behavior_probability_ppm = 0)
);

CREATE TABLE pipeline_research.planner_choices (
    planner_decision_id UUID PRIMARY KEY
        REFERENCES pipeline_research.planner_decisions(planner_decision_id),
    candidate_id UUID NOT NULL,
    candidate_set_digest TEXT NOT NULL,
    candidate_count INTEGER NOT NULL CHECK (candidate_count >= 1),
    probability_semantics TEXT NOT NULL CHECK (probability_semantics IN (
        'deterministic','stochastic_logged','simulator'
    )),
    choice_reason TEXT NOT NULL,
    chosen_at TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (planner_decision_id, candidate_id)
        REFERENCES pipeline_research.planner_candidates(planner_decision_id, candidate_id)
);

CREATE TABLE pipeline_research.guard_planner_bindings (
    guard_decision_id UUID PRIMARY KEY REFERENCES pipeline_audit.guard_decisions(guard_decision_id),
    planner_decision_id UUID NOT NULL UNIQUE
        REFERENCES pipeline_research.planner_choices(planner_decision_id),
    candidate_id UUID NOT NULL,
    bound_at TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (planner_decision_id, candidate_id)
        REFERENCES pipeline_research.planner_candidates(planner_decision_id, candidate_id)
);

CREATE TABLE pipeline_research.planner_outcomes (
    planner_decision_id UUID PRIMARY KEY
        REFERENCES pipeline_research.planner_choices(planner_decision_id),
    candidate_id UUID NOT NULL,
    operation_id UUID NOT NULL UNIQUE REFERENCES pipeline_core.operations(operation_id),
    terminal_outcome TEXT NOT NULL,
    success BOOLEAN NOT NULL,
    latency_ms BIGINT CHECK (latency_ms IS NULL OR latency_ms >= 0),
    observed_cost_microunits BIGINT
        CHECK (observed_cost_microunits IS NULL OR observed_cost_microunits >= 0),
    contacts_count BIGINT CHECK (contacts_count IS NULL OR contacts_count >= 0),
    leakage_units BIGINT CHECK (leakage_units IS NULL OR leakage_units >= 0),
    reward_schema_version TEXT NOT NULL,
    reward_microunits BIGINT,
    horizon_ms BIGINT NOT NULL CHECK (horizon_ms > 0),
    is_censored BOOLEAN NOT NULL,
    evidence_id UUID NOT NULL REFERENCES pipeline_audit.evidence_objects(evidence_id),
    recorded_at TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (planner_decision_id, candidate_id)
        REFERENCES pipeline_research.planner_candidates(planner_decision_id, candidate_id)
);

CREATE INDEX planner_decisions_by_episode
    ON pipeline_research.planner_decisions(episode_id, decision_no);
CREATE INDEX planner_candidates_by_action
    ON pipeline_research.planner_candidates(action_digest);

CREATE TRIGGER experiment_manifests_append_only
    BEFORE UPDATE OR DELETE ON pipeline_research.experiment_manifests
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER planner_decisions_append_only
    BEFORE UPDATE OR DELETE ON pipeline_research.planner_decisions
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER planner_candidates_append_only
    BEFORE UPDATE OR DELETE ON pipeline_research.planner_candidates
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER planner_choices_append_only
    BEFORE UPDATE OR DELETE ON pipeline_research.planner_choices
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER guard_planner_bindings_append_only
    BEFORE UPDATE OR DELETE ON pipeline_research.guard_planner_bindings
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
CREATE TRIGGER planner_outcomes_append_only
    BEFORE UPDATE OR DELETE ON pipeline_research.planner_outcomes
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();

REVOKE ALL ON SCHEMA pipeline_research FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA pipeline_research FROM PUBLIC;

ALTER SCHEMA pipeline_research OWNER TO pipeline_owner;
ALTER TABLE pipeline_research.experiment_manifests OWNER TO pipeline_owner;
ALTER TABLE pipeline_research.planner_decisions OWNER TO pipeline_owner;
ALTER TABLE pipeline_research.planner_candidates OWNER TO pipeline_owner;
ALTER TABLE pipeline_research.planner_choices OWNER TO pipeline_owner;
ALTER TABLE pipeline_research.guard_planner_bindings OWNER TO pipeline_owner;
ALTER TABLE pipeline_research.planner_outcomes OWNER TO pipeline_owner;

GRANT USAGE ON SCHEMA pipeline_research TO pipeline_writer, pipeline_auditor, pipeline_backup;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA pipeline_research TO pipeline_writer;
GRANT SELECT ON ALL TABLES IN SCHEMA pipeline_research TO pipeline_auditor, pipeline_backup;

COMMIT;

-- Conformance rule enforced by the store adapter in the same transaction that
-- inserts planner_choices: candidate_count equals the number of rows; exactly one
-- chosen candidate exists and is unmasked; post-mask probabilities sum to 1,000,000.
-- IPS/DR claims additionally require non-zero support for evaluated actions.
