-- Witness evidence must be about this Effect's target and taken after the
-- dispatch outcome phase began. Closes FW-01/FW-02 of
-- handoff/REVIEW-claude-journal-finalize-k24-2026-10-22.md for the R2 trigger
-- of 001 (Claude's slice). Apply after 001/002/003 on the historical
-- conformance profile; existing rows are not rewritten. Not a production
-- store, not cryptography, not a Witness freshness or latest-answer policy.
-- Claude, 22.10.2026.
BEGIN;
-- Serialize with Attempt transitions so no verdict commits under the old rule
-- while the new one is installed.
LOCK TABLE pipeline_core.effect_attempts IN SHARE ROW EXCLUSIVE MODE;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger
                    WHERE tgname = 'effect_attempt_record_transition'
                      AND tgrelid = 'pipeline_core.effect_attempts'::regclass) THEN
        RAISE EXCEPTION 'evidence binding requires the 002 attempt journal'
            USING ERRCODE = '23514';
    END IF;
END;
$$;

-- Callers run as pipeline_owner (R2 trigger, finalize_witness_attempt); runtime
-- cannot read the Witness tables and gets no EXECUTE.
CREATE FUNCTION pipeline_audit.witness_evidence_bound(p_attempt_id UUID, p_verification_id UUID)
RETURNS BOOLEAN
LANGUAGE sql STABLE
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
          FROM pipeline_audit.verification_evidence ve
          JOIN pipeline_audit.observation_requests r
            ON r.observation_request_id = ve.observation_request_id
          JOIN pipeline_core.effect_attempts a ON a.attempt_id = r.attempt_id
          JOIN pipeline_core.effects e ON e.effect_id = a.effect_id
         WHERE ve.verification_id = p_verification_id
           AND r.attempt_id = p_attempt_id
           -- FW-02: the observed object is the Effect's own target.
           AND e.resource_id IS NOT NULL
           AND r.resource_id = e.resource_id
           AND ve.resource_id = e.resource_id
           -- FW-01: the challenge was issued after the Attempt left executing
           -- (response received or uncertainty recorded). The journal time is
           -- trigger-owned; writer-supplied dispatched_at is not trusted.
           AND r.issued_at > (
               SELECT min(t.at_time)
                 FROM pipeline_audit.attempt_transitions t
                WHERE t.attempt_id = p_attempt_id
                  AND t.from_state = 'executing'
                  AND t.to_state IN ('verifying', 'indeterminate')));
$$;
ALTER FUNCTION pipeline_audit.witness_evidence_bound(UUID, UUID) OWNER TO pipeline_owner;
REVOKE ALL ON FUNCTION pipeline_audit.witness_evidence_bound(UUID, UUID) FROM PUBLIC;
COMMENT ON FUNCTION pipeline_audit.witness_evidence_bound(UUID, UUID) IS
'True only when the evidence answers a challenge for this Attempt, observes the resource_id of its Effect, and the challenge was issued strictly after the first journal transition executing -> verifying/indeterminate. Evidence taken before or during dispatch, or about another object, cannot carry a verdict. Assumes a monotonic database clock (statement_timestamp on both sides). Says nothing about signature validity, desired-state digest, latest answer or age; callers combine it with evidence_signature_valid. An in-flight request after an indeterminate timeout is outside SQL and needs executor fencing.';

-- R2 with the binding predicate on every Witness branch. Receipt branch of
-- failed_no_effect is unchanged (writer-inserted, see the 001 comment).
CREATE OR REPLACE FUNCTION pipeline_core.require_attempt_verdict_proof()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NEW.state = OLD.state THEN
        RETURN NEW;
    END IF;
    IF NEW.state = 'succeeded' AND NOT EXISTS (
        SELECT 1
          FROM pipeline_audit.verification_evidence ve
          JOIN pipeline_audit.observation_requests r USING (observation_request_id)
         WHERE r.attempt_id = NEW.attempt_id
           AND ve.verdict = 'matches' AND ve.desired_state_status = 'verified'
           AND ve.effect_history_status = 'observed' AND ve.resource_presence = 'present'
           AND pipeline_audit.witness_evidence_bound(NEW.attempt_id, ve.verification_id)
           AND pipeline_audit.evidence_signature_valid(ve.verification_id)) THEN
        RAISE EXCEPTION 'succeeded requires valid witness evidence of this attempt'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.state = 'reconciled_absent' AND NOT EXISTS (
        SELECT 1
          FROM pipeline_audit.verification_evidence ve
          JOIN pipeline_audit.observation_requests r USING (observation_request_id)
         WHERE r.attempt_id = NEW.attempt_id
           AND ve.verdict = 'currently_absent' AND ve.resource_presence = 'absent'
           AND pipeline_audit.witness_evidence_bound(NEW.attempt_id, ve.verification_id)
           AND pipeline_audit.evidence_signature_valid(ve.verification_id)) THEN
        RAISE EXCEPTION 'reconciled_absent requires valid witness evidence of current absence'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.state = 'failed_no_effect' AND NOT EXISTS (
        SELECT 1 FROM pipeline_audit.effect_receipts rc
         WHERE rc.attempt_id = NEW.attempt_id AND rc.observed_effect_status = 'absence_proven')
       AND NOT EXISTS (
        SELECT 1
          FROM pipeline_audit.verification_evidence ve
          JOIN pipeline_audit.observation_requests r USING (observation_request_id)
         WHERE r.attempt_id = NEW.attempt_id
           AND ve.verdict = 'no_effect_proven' AND ve.effect_history_status = 'no_effect_proven'
           AND pipeline_audit.witness_evidence_bound(NEW.attempt_id, ve.verification_id)
           AND pipeline_audit.evidence_signature_valid(ve.verification_id)) THEN
        RAISE EXCEPTION 'failed_no_effect requires an absence-proven receipt or witness no-effect evidence of this attempt'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
COMMENT ON FUNCTION pipeline_core.require_attempt_verdict_proof() IS
'On a state change of effect_attempts: succeeded, reconciled_absent and Witness failed_no_effect need evidence that is witness_evidence_bound to this Attempt (its Effect target, challenge issued after the Attempt left executing) and has evidence_signature_valid. failed_no_effect alternatively accepts an absence_proven receipt of this attempt; a receipt is writer-inserted, so this catches a process that skips its proof, not a malicious writer. Existence of ANY qualifying evidence suffices here: a caller that selects one proof (finalize_witness_attempt) must apply the predicate to its selected proof. Recorded valid is not cryptography (I31).';

COMMIT;
