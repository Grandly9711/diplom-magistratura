-- Conformance extension after 001_attempt_invariants.sql on the historical
-- 12.09/28.09 inputs. Not the lost v1 or a production operation-store schema.
-- The disposable database operator applies this once BEFORE creating Attempts.
-- Existing history is never reconstructed from a current projection.
BEGIN;

-- Block concurrent Attempt creation/state changes and direct journal writes
-- for the entire install. A failed preflight rolls back DDL and ACL together.
LOCK TABLE pipeline_core.effect_attempts IN ACCESS EXCLUSIVE MODE;
LOCK TABLE pipeline_audit.attempt_transitions IN ACCESS EXCLUSIVE MODE;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pipeline_core.effect_attempts)
       OR EXISTS (SELECT 1 FROM pipeline_audit.attempt_transitions) THEN
        RAISE EXCEPTION 'attempt journal installation requires empty attempts and journal'
            USING ERRCODE = '23514';
    END IF;
END;
$$;

-- State/version history becomes trigger-owned. SELECT and unrelated audit
-- privileges are unchanged. No runtime role receives owner or DDL membership.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON pipeline_audit.attempt_transitions
    FROM PUBLIC, pipeline_writer, pipeline_controller, pipeline_executor, pipeline_witness;

CREATE FUNCTION pipeline_audit.record_attempt_transition()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO pipeline_audit.attempt_transitions(
            attempt_id, seq, from_state, to_state, event_code, reason_code, actor_epoch, at_time)
        VALUES (NEW.attempt_id, NEW.state_version, NULL, NEW.state,
                'attempt_created', 'projection_inserted', NEW.executor_epoch, statement_timestamp());
        RETURN NULL;
    END IF;

    -- Diagnostic updates are allowed by 001; they are not FSM transitions.
    IF NEW.state IS NOT DISTINCT FROM OLD.state THEN
        RETURN NULL;
    END IF;
    -- The UPDATE already holds this Attempt's row lock. Its predecessor is
    -- immutable for runtime; another Attempt can advance independently.
    IF NOT EXISTS (
        SELECT 1 FROM pipeline_audit.attempt_transitions previous
         WHERE previous.attempt_id = NEW.attempt_id
           AND previous.seq = OLD.state_version
           AND previous.to_state = OLD.state) THEN
        RAISE EXCEPTION 'attempt journal predecessor mismatch'
            USING ERRCODE = '23514';
    END IF;
    INSERT INTO pipeline_audit.attempt_transitions(
        attempt_id, seq, from_state, to_state, event_code, reason_code, actor_epoch, at_time)
    VALUES (NEW.attempt_id, NEW.state_version, OLD.state, NEW.state,
            'state_changed', 'projection_changed', NEW.executor_epoch, statement_timestamp());
    RETURN NULL;
END;
$$;
ALTER FUNCTION pipeline_audit.record_attempt_transition() OWNER TO pipeline_owner;
REVOKE ALL ON FUNCTION pipeline_audit.record_attempt_transition() FROM PUBLIC;
COMMENT ON FUNCTION pipeline_audit.record_attempt_transition() IS
'AFTER row trigger for effect_attempts, called automatically after 001 validates the FSM/proof. Writes genesis and each state change under pipeline_owner, in the caller transaction. seq equals state_version; the prior row must match this exact Attempt, old version and old state. Diagnostics without a state change add nothing. A failed journal write rolls back the projection statement; ROLLBACK/savepoint also remove both. event/reason describe the database change, not a typed external proof; actor_epoch is the projection executor_epoch, not authentication of its author. Runtime cannot INSERT history or disable triggers; owner/superuser is outside this boundary. Caller CAS and commit-before-I/O remain separate obligations.';
CREATE TRIGGER effect_attempt_record_transition
    AFTER INSERT OR UPDATE ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.record_attempt_transition();
COMMENT ON TABLE pipeline_audit.attempt_transitions IS
'Append-only state/version journal owned by effect_attempt_record_transition after 002. One genesis at seq=0 and one row for every state change, committed atomically with its Attempt. It does not store the full Attempt row or an independently verified typed proof. Auditor/backup retain SELECT. Runtime direct writes fail by ACL; UPDATE/DELETE by owner still fail the historical append-only trigger. TRUNCATE is prevented by runtime privileges, not a statement trigger.';

COMMIT;
