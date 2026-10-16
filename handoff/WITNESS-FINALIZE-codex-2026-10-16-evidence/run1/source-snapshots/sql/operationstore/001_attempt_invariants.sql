-- Conformance migration over the HISTORICAL 12 September target schema and the
-- 28 September Witness package (handoff/witness-signature-check-2026-09-28/:
-- schema, role bootstrap, research logging, Witness migrations 22.09 and 28.09).
-- It is not the lost 13 September v1 and not an accepted production base.
-- The operator of a disposable database applies it once, after those files;
-- runtime roles get no DDL and no new direct write privilege from it.
-- Claude, 16.10.2026. Rules R1-R4 of handoff/WIP-claude-sql-attempt-invariants-2026-10-16.md.
BEGIN;

-- ---------------------------------------------------------------------------
-- R1. EffectAttempt state machine (ARCHITECTURE-REPORT diagram 09).
-- ---------------------------------------------------------------------------
-- Runs as the invoking role (pipeline_writer in operation) and reads only
-- OLD/NEW. Fires before the 12.09 guard/dispatch triggers by name order.
CREATE FUNCTION pipeline_core.enforce_attempt_fsm()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.state <> 'proposed' OR NEW.dispatch_status <> 'not_committed'
           OR NEW.observed_effect_status <> 'not_checked' OR NEW.state_version <> 0
           OR NEW.dispatched_at IS NOT NULL OR NEW.response_at IS NOT NULL
           OR NEW.terminal_at IS NOT NULL THEN
            RAISE EXCEPTION 'attempt must start as proposed and not dispatched'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF ROW(NEW.attempt_id, NEW.effect_id, NEW.attempt_no, NEW.created_at)
           IS DISTINCT FROM ROW(OLD.attempt_id, OLD.effect_id, OLD.attempt_no, OLD.created_at)
       OR (OLD.dispatch_status <> 'not_committed'
           AND NEW.executor_epoch IS DISTINCT FROM OLD.executor_epoch) THEN
        RAISE EXCEPTION 'attempt identity is immutable' USING ERRCODE = '23514';
    END IF;

    IF NEW.state = OLD.state THEN
        -- Without a transition only updated_at and error_code may change;
        -- a terminal attempt does not change at all.
        IF OLD.state IN ('succeeded','failed_no_effect','reconciled_absent','denied',
                         'noop','cancelled','attention_required')
           OR ROW(NEW.dispatch_status, NEW.observed_effect_status, NEW.state_version,
                  NEW.dispatched_at, NEW.response_at, NEW.terminal_at)
              IS DISTINCT FROM ROW(OLD.dispatch_status, OLD.observed_effect_status,
                  OLD.state_version, OLD.dispatched_at, OLD.response_at, OLD.terminal_at) THEN
            RAISE EXCEPTION 'attempt projection changed without a transition'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF NOT (OLD.state, NEW.state) IN (
        ('proposed','denied'), ('proposed','noop'), ('proposed','reserved'),
        ('reserved','cancelled'), ('reserved','executing'),
        ('executing','verifying'), ('executing','failed_no_effect'), ('executing','indeterminate'),
        ('verifying','succeeded'), ('verifying','failed_no_effect'),
        ('verifying','reconciled_absent'), ('verifying','indeterminate'),
        ('indeterminate','reconciling'),
        ('reconciling','succeeded'), ('reconciling','failed_no_effect'),
        ('reconciling','reconciled_absent'), ('reconciling','indeterminate'),
        ('reconciling','attention_required')) THEN
        RAISE EXCEPTION 'illegal attempt transition % -> %', OLD.state, NEW.state
            USING ERRCODE = '23514';
    END IF;
    IF NEW.state_version IS DISTINCT FROM OLD.state_version + 1 THEN
        RAISE EXCEPTION 'attempt transition must increment state_version by one'
            USING ERRCODE = '23514';
    END IF;
    -- The write-ahead marker (I12) is never withdrawn or re-dated.
    IF (CASE NEW.dispatch_status WHEN 'not_committed' THEN 0 WHEN 'may_have_been_sent' THEN 1 ELSE 2 END)
       < (CASE OLD.dispatch_status WHEN 'not_committed' THEN 0 WHEN 'may_have_been_sent' THEN 1 ELSE 2 END)
       OR (OLD.dispatched_at IS NOT NULL AND NEW.dispatched_at IS DISTINCT FROM OLD.dispatched_at)
       OR (OLD.response_at IS NOT NULL AND NEW.response_at IS DISTINCT FROM OLD.response_at) THEN
        RAISE EXCEPTION 'dispatch marker cannot be withdrawn or rewritten'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
COMMENT ON FUNCTION pipeline_core.enforce_attempt_fsm() IS
'Every INSERT/UPDATE of effect_attempts, by any role including the owner: start only as proposed and undispatched; change state only along diagram 09 with state_version+1; never withdraw or re-date the dispatch marker; no projection change without a transition; terminal rows immutable. Rejection is SQLSTATE 23514 and rolls back the caller statement. Does not serialize concurrent transitions: CAS on state_version stays with the caller.';
CREATE TRIGGER effect_attempt_fsm
    BEFORE INSERT OR UPDATE ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.enforce_attempt_fsm();

-- ---------------------------------------------------------------------------
-- R2. A verdict transition requires its proof for this exact attempt.
-- ---------------------------------------------------------------------------
-- SECURITY DEFINER: pipeline_writer cannot read the Witness tables created by
-- the 22.09/28.09 migrations; the owner reads them on its behalf and returns
-- nothing but accept/reject.
CREATE FUNCTION pipeline_core.require_attempt_verdict_proof()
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
           AND pipeline_audit.evidence_signature_valid(ve.verification_id)) THEN
        RAISE EXCEPTION 'failed_no_effect requires an absence-proven receipt or witness no-effect evidence of this attempt'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
COMMENT ON FUNCTION pipeline_core.require_attempt_verdict_proof() IS
'On a state change of effect_attempts: succeeded needs Witness evidence of this attempt (matches/verified/observed/present) with evidence_signature_valid; reconciled_absent needs such evidence of current absence; failed_no_effect needs an absence_proven receipt of this attempt or Witness no-effect evidence. A receipt is writer-inserted, so this catches a process that skips its proof, not a malicious writer; evidence_signature_valid is a recorded check, not cryptography in the database (I31).';
ALTER FUNCTION pipeline_core.require_attempt_verdict_proof() OWNER TO pipeline_owner;
REVOKE ALL ON FUNCTION pipeline_core.require_attempt_verdict_proof() FROM PUBLIC;
CREATE TRIGGER effect_attempt_verdict_proof
    BEFORE UPDATE OF state ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.require_attempt_verdict_proof();

-- ---------------------------------------------------------------------------
-- R4. observation_requests becomes immutable; answers go to an append-only journal.
-- ---------------------------------------------------------------------------
CREATE TABLE pipeline_audit.observation_request_answers (
    observation_request_id UUID PRIMARY KEY
        REFERENCES pipeline_audit.observation_requests(observation_request_id),
    verification_id UUID NOT NULL UNIQUE
        REFERENCES pipeline_audit.verification_evidence(verification_id),
    answered_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp()
);
COMMENT ON TABLE pipeline_audit.observation_request_answers IS
'One row per answered challenge, written only by submit_evidence in the transaction that stores the evidence. The primary key makes a second answer impossible. Expiry is not stored: it is derived from expires_at, so a rejected late answer cannot lose it.';
INSERT INTO pipeline_audit.observation_request_answers(observation_request_id, verification_id, answered_at)
SELECT r.observation_request_id, ve.verification_id, r.answered_at
  FROM pipeline_audit.observation_requests r
  JOIN pipeline_audit.verification_evidence ve USING (observation_request_id)
 WHERE r.state = 'answered';
CREATE TRIGGER observation_request_answers_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.observation_request_answers
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
ALTER TABLE pipeline_audit.observation_request_answers OWNER TO pipeline_owner;

DROP INDEX pipeline_audit.observation_requests_open;
ALTER TABLE pipeline_audit.observation_requests DROP COLUMN state, DROP COLUMN answered_at;
CREATE TRIGGER observation_requests_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.observation_requests
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();
COMMENT ON TABLE pipeline_audit.observation_requests IS
'Immutable challenge issued by issue_observation_request: attempt, target, server nonce, trust epoch and expiry. Status lives in observation_request_answers and pipeline_api.observation_request_status.';

CREATE VIEW pipeline_api.observation_request_status AS
SELECT r.observation_request_id, r.attempt_id, r.resource_id, r.trust_epoch,
       r.issued_at, r.expires_at, a.verification_id, a.answered_at,
       CASE
           WHEN a.observation_request_id IS NOT NULL THEN 'answered'
           WHEN r.trust_epoch <> ts.current_epoch THEN 'stale_epoch'
           WHEN statement_timestamp() >= r.expires_at THEN 'expired'
           ELSE 'issued'
       END AS status
  FROM pipeline_audit.observation_requests r
  JOIN pipeline_security.trust_state ts ON ts.singleton_id = TRUE
  LEFT JOIN pipeline_audit.observation_request_answers a USING (observation_request_id);
COMMENT ON VIEW pipeline_api.observation_request_status IS
'Read model for Controller and auditor. answered comes from the journal; stale_epoch and expired are computed at read time and are never written.';
ALTER VIEW pipeline_api.observation_request_status OWNER TO pipeline_owner;
GRANT SELECT ON pipeline_api.observation_request_status
    TO pipeline_controller, pipeline_auditor, pipeline_backup;
GRANT SELECT ON pipeline_audit.observation_request_answers TO pipeline_auditor, pipeline_backup;

-- ---------------------------------------------------------------------------
-- R3 + R4. submit_evidence: request must be from the current trust epoch; the
-- answer is journaled instead of updating the request. Same signature, owner,
-- grants and error texts as 22.09, so the 22.09/28.09 tests stay applicable.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION pipeline_api.submit_evidence(
    p_verification_id UUID,
    p_observation_request_id UUID,
    p_witness_key_id UUID,
    p_nonce TEXT,
    p_operation_id UUID,
    p_attempt_id UUID,
    p_resource_id UUID,
    p_artifact_authorization_id UUID,
    p_verdict TEXT,
    p_desired_state_status TEXT,
    p_effect_history_status TEXT,
    p_resource_presence TEXT,
    p_predicate_version TEXT,
    p_expected_digest TEXT,
    p_actual_digest TEXT,
    p_target_uid TEXT,
    p_target_resource_version TEXT,
    p_evidence_id UUID,
    p_signed_content_digest TEXT,
    p_witness_signature_digest TEXT,
    p_signature_ref TEXT,
    p_witness_observed_at TIMESTAMPTZ
)
RETURNS TIMESTAMPTZ
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    r RECORD;
    v_now TIMESTAMPTZ := statement_timestamp();
    v_epoch BIGINT;
BEGIN
    -- ключ Witness действует в текущем trust epoch
    PERFORM 1 FROM pipeline_security.witness_keys wk
    JOIN pipeline_security.trust_state ts ON ts.singleton_id = TRUE
    WHERE wk.witness_key_id = p_witness_key_id
      AND wk.status = 'active'
      AND wk.trust_epoch = ts.current_epoch
      AND v_now BETWEEN wk.not_before AND wk.not_after
      AND ts.emergency_lockdown = FALSE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'witness key unknown, inactive or from a previous trust epoch'
            USING ERRCODE = '23514';
    END IF;

    -- запрос существует и заблокирован до конца транзакции: второй ответ ждёт и видит журнал
    SELECT * INTO r FROM pipeline_audit.observation_requests
    WHERE observation_request_id = p_observation_request_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'observation request not found' USING ERRCODE = '23503';
    END IF;
    IF EXISTS (SELECT 1 FROM pipeline_audit.observation_request_answers
               WHERE observation_request_id = p_observation_request_id) THEN
        RAISE EXCEPTION 'observation request already answered or expired' USING ERRCODE = '23514';
    END IF;
    IF r.nonce <> p_nonce THEN
        RAISE EXCEPTION 'nonce does not match observation request' USING ERRCODE = '23514';
    END IF;
    -- истечение не записывается: оно выводится из expires_at
    IF v_now >= r.expires_at THEN
        RAISE EXCEPTION 'challenge window expired' USING ERRCODE = '23514';
    END IF;
    SELECT current_epoch INTO v_epoch FROM pipeline_security.trust_state WHERE singleton_id = TRUE;
    IF r.trust_epoch IS DISTINCT FROM v_epoch THEN
        RAISE EXCEPTION 'observation request was issued in a previous trust epoch'
            USING ERRCODE = '23514';
    END IF;
    IF r.attempt_id <> p_attempt_id OR r.resource_id <> p_resource_id THEN
        RAISE EXCEPTION 'evidence bound to a different attempt or target' USING ERRCODE = '23514';
    END IF;
    IF r.predicate_version <> p_predicate_version THEN
        RAISE EXCEPTION 'predicate version mismatch' USING ERRCODE = '23514';
    END IF;

    -- подпись должна покрывать заявленный content digest объекта доказательства
    PERFORM 1 FROM pipeline_audit.evidence_objects eo
    WHERE eo.evidence_id = p_evidence_id AND eo.content_digest = p_signed_content_digest;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'signed content digest does not match evidence object' USING ERRCODE = '23514';
    END IF;

    -- попытка принадлежит операции
    PERFORM 1 FROM pipeline_core.effect_attempts a
    JOIN pipeline_core.effects e ON e.effect_id = a.effect_id
    WHERE a.attempt_id = p_attempt_id AND e.operation_id = p_operation_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'attempt does not belong to operation' USING ERRCODE = '23514';
    END IF;

    INSERT INTO pipeline_audit.verification_evidence(
        verification_id, operation_id, resource_id, artifact_authorization_id, verdict,
        expected_digest, actual_digest, target_uid, target_resource_version, evidence_id,
        observed_at, observation_request_id, witness_key_id, nonce, witness_signature_digest,
        signature_ref, signed_content_digest, predicate_version, desired_state_status,
        effect_history_status, resource_presence, witness_observed_at
    ) VALUES (
        p_verification_id, p_operation_id, p_resource_id, p_artifact_authorization_id, p_verdict,
        p_expected_digest, p_actual_digest, p_target_uid, p_target_resource_version, p_evidence_id,
        p_witness_observed_at, p_observation_request_id, p_witness_key_id, p_nonce,
        p_witness_signature_digest, p_signature_ref, p_signed_content_digest, p_predicate_version,
        p_desired_state_status, p_effect_history_status, p_resource_presence, p_witness_observed_at
    );

    INSERT INTO pipeline_audit.observation_request_answers(observation_request_id, verification_id, answered_at)
    VALUES (p_observation_request_id, p_verification_id, v_now);

    RETURN v_now;                                        -- received_at, выставленное сервером
END;
$$;
COMMENT ON FUNCTION pipeline_api.submit_evidence(UUID, UUID, UUID, TEXT, UUID, UUID, UUID, UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, UUID, TEXT, TEXT, TEXT, TIMESTAMPTZ) IS
'pipeline_witness answers one challenge: key and request both from the current trust epoch, request unanswered and unexpired, bound to this attempt/target/predicate, signed digest equal to the evidence object. Evidence and the answer row commit together; any rejection leaves neither. Storing evidence is not signature verification: the Controller records that separately.';

COMMIT;
