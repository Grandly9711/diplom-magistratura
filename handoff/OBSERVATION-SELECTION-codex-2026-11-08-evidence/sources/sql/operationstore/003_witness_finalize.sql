-- Selected Witness-proof finalization for the historical conformance profile.
-- Apply after 001/002, before creating Attempts. Not a production store/API,
-- cryptographic verifier or implementation of the other terminal verdicts.
BEGIN;
LOCK TABLE pipeline_core.effect_attempts IN ACCESS EXCLUSIVE MODE;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pipeline_core.effect_attempts) THEN
        RAISE EXCEPTION 'Witness finalization installation requires empty attempts'
            USING ERRCODE = '23514';
    END IF;
END;
$$;

CREATE TABLE pipeline_audit.witness_finalizations (
    attempt_id UUID PRIMARY KEY REFERENCES pipeline_core.effect_attempts(attempt_id),
    proof_kind TEXT NOT NULL DEFAULT 'witness_evidence' CHECK (proof_kind = 'witness_evidence'),
    verification_id UUID NOT NULL REFERENCES pipeline_audit.verification_evidence(verification_id),
    signature_check_id BIGINT NOT NULL REFERENCES pipeline_audit.evidence_signature_checks(check_id),
    from_state TEXT NOT NULL CHECK (from_state IN ('verifying','reconciling')),
    from_version BIGINT NOT NULL CHECK (from_version >= 0),
    final_state TEXT NOT NULL CHECK (final_state IN ('succeeded','reconciled_absent')),
    state_version BIGINT NOT NULL CHECK (state_version = from_version + 1),
    finalized_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    FOREIGN KEY (attempt_id, state_version) REFERENCES pipeline_audit.attempt_transitions(attempt_id, seq)
);
ALTER TABLE pipeline_audit.witness_finalizations OWNER TO pipeline_owner;
REVOKE ALL ON pipeline_audit.witness_finalizations FROM PUBLIC;
GRANT SELECT ON pipeline_audit.witness_finalizations TO pipeline_auditor, pipeline_backup;
CREATE TRIGGER witness_finalizations_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.witness_finalizations
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
COMMENT ON TABLE pipeline_audit.witness_finalizations IS
'One immutable selected Witness proof per Attempt, inserted only by finalize_witness_attempt after its state/version journal row exists, in the same caller transaction. Pins verification_id and the accepted signature_check_id. Historical replay returns this fact, not a current authorization or external attestation. Runtime has no direct write privilege; owner/superuser is outside this boundary.';

-- SECURITY INVOKER matters: a raw writer UPDATE must not acquire owner identity.
CREATE FUNCTION pipeline_core.require_witness_finalize_api()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
BEGIN
    IF NEW.state IS DISTINCT FROM OLD.state
       AND NEW.state IN ('succeeded','reconciled_absent')
       AND current_user <> 'pipeline_owner' THEN
        RAISE EXCEPTION 'Witness finalization API required' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
ALTER FUNCTION pipeline_core.require_witness_finalize_api() OWNER TO pipeline_owner;
REVOKE ALL ON FUNCTION pipeline_core.require_witness_finalize_api() FROM PUBLIC;
CREATE TRIGGER effect_attempt_witness_finalize_api
    BEFORE UPDATE OF state ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.require_witness_finalize_api();
COMMENT ON FUNCTION pipeline_core.require_witness_finalize_api() IS
'After the existing FSM/verdict checks, reject raw runtime transitions to succeeded or reconciled_absent (23514). The controlled SECURITY DEFINER API performs those updates as pipeline_owner and stores a selected proof. Other terminal verdicts retain their previous rules. Does not constrain an owner/superuser or claim that every owner-owned function is independently trusted.';

CREATE FUNCTION pipeline_api.finalize_witness_attempt(
    p_attempt_id UUID, p_expected_state TEXT, p_expected_version BIGINT, p_verification_id UUID
)
RETURNS TABLE(result TEXT, final_state TEXT, version BIGINT, proof_id UUID)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    a pipeline_core.effect_attempts%ROWTYPE;
    existing pipeline_audit.witness_finalizations%ROWTYPE;
    ve pipeline_audit.verification_evidence%ROWTYPE;
    selected_check BIGINT;
    derived_state TEXT;
BEGIN
    IF p_attempt_id IS NULL OR p_verification_id IS NULL OR p_expected_state IS NULL
       OR p_expected_version IS NULL OR p_expected_version < 0
       OR p_expected_version = 9223372036854775807 THEN
        RAISE EXCEPTION 'non-null Attempt, state, bounded version and proof required' USING ERRCODE = '22023';
    END IF;
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Witness finalization requires READ COMMITTED' USING ERRCODE = '22023';
    END IF;

    SELECT * INTO a FROM pipeline_core.effect_attempts ea
     WHERE ea.attempt_id = p_attempt_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'not_found'::TEXT, NULL::TEXT, NULL::BIGINT, NULL::UUID;
        RETURN;
    END IF;
    SELECT * INTO existing FROM pipeline_audit.witness_finalizations f WHERE f.attempt_id = p_attempt_id;
    IF FOUND THEN
        IF ROW(existing.verification_id, existing.from_state, existing.from_version)
           IS NOT DISTINCT FROM ROW(p_verification_id, p_expected_state, p_expected_version) THEN
            IF ROW(a.state, a.state_version) IS DISTINCT FROM ROW(existing.final_state, existing.state_version) THEN
                RAISE EXCEPTION 'stored Witness finalization differs from projection' USING ERRCODE = '23514';
            END IF;
            RETURN QUERY SELECT 'replayed'::TEXT, existing.final_state, existing.state_version, existing.verification_id;
        ELSE
            RETURN QUERY SELECT 'conflict'::TEXT, a.state, a.state_version, NULL::UUID;
        END IF;
        RETURN;
    END IF;
    IF a.state IS DISTINCT FROM p_expected_state OR a.state_version IS DISTINCT FROM p_expected_version THEN
        RETURN QUERY SELECT 'conflict'::TEXT, a.state, a.state_version, NULL::UUID;
        RETURN;
    END IF;
    IF a.state NOT IN ('verifying','reconciling') THEN
        RAISE EXCEPTION 'Attempt is not ready for Witness finalization' USING ERRCODE = '23514';
    END IF;

    -- record_evidence_signature_check holds FOR SHARE on this exact evidence.
    -- FOR UPDATE serializes a new invalid check with selecting the valid one.
    SELECT ev.* INTO ve FROM pipeline_audit.verification_evidence ev
      JOIN pipeline_audit.observation_requests r USING (observation_request_id)
     WHERE ev.verification_id = p_verification_id AND r.attempt_id = p_attempt_id
     FOR UPDATE OF ev;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Witness proof is not bound to this Attempt' USING ERRCODE = '23514';
    END IF;
    -- These shared row locks allow independent finalizers but serialize trust
    -- changes through their existing UPDATE/FOR UPDATE operations until COMMIT.
    PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id FOR SHARE;
    PERFORM 1 FROM pipeline_core.store_metadata WHERE singleton_id FOR SHARE;
    PERFORM 1 FROM pipeline_security.witness_keys WHERE witness_key_id = ve.witness_key_id FOR SHARE;
    SELECT c.check_id INTO selected_check FROM pipeline_audit.evidence_signature_checks c
      JOIN pipeline_core.store_metadata sm ON sm.singleton_id
      JOIN pipeline_security.trust_state ts ON ts.singleton_id
     WHERE c.verification_id = p_verification_id AND c.result = 'valid'
       AND c.trust_bundle_digest = sm.witness_trust_bundle_digest AND c.trust_epoch = ts.current_epoch
       AND pipeline_audit.evidence_signature_valid(p_verification_id);
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Witness proof has no current valid signature check' USING ERRCODE = '23514';
    END IF;
    IF ve.verdict = 'matches' AND ve.desired_state_status = 'verified'
       AND ve.effect_history_status = 'observed' AND ve.resource_presence = 'present' THEN
        derived_state := 'succeeded';
    ELSIF ve.verdict = 'currently_absent' AND ve.resource_presence = 'absent' THEN
        derived_state := 'reconciled_absent';
    ELSE
        RAISE EXCEPTION 'Witness proof does not derive a supported final verdict' USING ERRCODE = '23514';
    END IF;

    UPDATE pipeline_core.effect_attempts ea
       SET state = derived_state, state_version = a.state_version + 1,
           observed_effect_status = CASE derived_state WHEN 'succeeded' THEN 'effect_observed' ELSE 'currently_absent' END,
           terminal_at = clock_timestamp(), updated_at = clock_timestamp()
     WHERE ea.attempt_id = p_attempt_id;
    -- 002 has already inserted the journal row, so this FK is immediate and
    -- works even when the caller used SET CONSTRAINTS ALL IMMEDIATE.
    INSERT INTO pipeline_audit.witness_finalizations(
        attempt_id, verification_id, signature_check_id, from_state, from_version, final_state, state_version)
    VALUES (p_attempt_id, p_verification_id, selected_check, a.state, a.state_version, derived_state, a.state_version + 1);
    RETURN QUERY SELECT 'applied'::TEXT, derived_state, a.state_version + 1, p_verification_id;
END;
$$;
ALTER FUNCTION pipeline_api.finalize_witness_attempt(UUID,TEXT,BIGINT,UUID) OWNER TO pipeline_owner;
REVOKE ALL ON FUNCTION pipeline_api.finalize_witness_attempt(UUID,TEXT,BIGINT,UUID) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION pipeline_api.finalize_witness_attempt(UUID,TEXT,BIGINT,UUID) TO pipeline_controller;
COMMENT ON FUNCTION pipeline_api.finalize_witness_attempt(UUID,TEXT,BIGINT,UUID) IS
'Controller-only conformance API under READ COMMITTED. Lock exact Attempt, compare state/version and derive succeeded/current absence from the selected Witness evidence and its current valid recorded check; store immutable proof and journal link atomically. Returns applied/replayed/conflict/not_found. Exact replay returns historical completion without reauthorizing the evidence; different expectations/proof never rewrite it. Evidence/trust row locks last until caller COMMIT; rollback or any error removes state, journal and proof together. Caller sets bounded lock/statement timeouts; 55P03/40001/40P01 and lost COMMIT replies require transaction recovery, never blind Effect retry. Recorded valid is not cryptography; external attestation/use-site validation, scope/lease/store identity and the other verdict APIs remain outside this slice.';

COMMIT;
