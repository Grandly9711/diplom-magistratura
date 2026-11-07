-- Effect identity is immutable after INSERT, so the 004 binding predicate
-- (and the 005 selected-proof guard built on it) reads a target that no
-- runtime role can move. Closes RT-01 of
-- handoff/REVIEW-claude-selected-witness-binding-2026-10-22.md: pipeline_writer
-- has UPDATE on pipeline_core.effects (role bootstrap 12.09) and could
-- retarget resource_id so that Witness evidence about another Deployment
-- became "bound". Apply after 004 (and 005 where installed) on the historical
-- conformance profile. A retarget committed before installation is not
-- detected; existing rows are not rewritten. Not a production store.
-- Claude, 22.10.2026.
BEGIN;
-- Serialize with Effect updates so none commits under the old rule while the
-- trigger is installed.
LOCK TABLE pipeline_core.effects IN SHARE ROW EXCLUSIVE MODE;
DO $$
BEGIN
    IF to_regprocedure('pipeline_audit.witness_evidence_bound(uuid,uuid)') IS NULL THEN
        RAISE EXCEPTION 'effect identity guard requires 004'
            USING ERRCODE = '23514';
    END IF;
END;
$$;

-- Runs as the invoking role and reads only OLD/NEW. Allowlist, not denylist:
-- a column added to effects later is immutable until it is named here.
CREATE FUNCTION pipeline_core.reject_effect_identity_change()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
DECLARE
    mutable CONSTANT TEXT[] := ARRAY['state', 'state_version', 'updated_at'];
    changed TEXT;
BEGIN
    SELECT string_agg(key, ', ' ORDER BY key) INTO changed
      FROM jsonb_each(to_jsonb(NEW) - mutable) n
      FULL JOIN jsonb_each(to_jsonb(OLD) - mutable) o USING (key)
     WHERE n.value IS DISTINCT FROM o.value;
    IF changed IS NOT NULL THEN
        RAISE EXCEPTION 'effect identity is immutable'
            USING ERRCODE = '23514', DETAIL = 'changed: ' || changed;
    END IF;
    RETURN NEW;
END;
$$;
ALTER FUNCTION pipeline_core.reject_effect_identity_change() OWNER TO pipeline_owner;
REVOKE ALL ON FUNCTION pipeline_core.reject_effect_identity_change() FROM PUBLIC;
COMMENT ON FUNCTION pipeline_core.reject_effect_identity_change() IS
'Every UPDATE of pipeline_core.effects, by any role including the owner and superuser: only state, state_version and updated_at may change; target (resource_id, effect_type, plan/operation), digests, fingerprint, marker and expected_* stay as inserted. Rejection is SQLSTATE 23514 with the changed column names in DETAIL and rolls back the caller statement. Protects the premise of witness_evidence_bound (004/005). Does not constrain Effect state transitions, INSERT, or an operator who drops or disables the trigger.';
CREATE TRIGGER effect_identity_immutable
    BEFORE UPDATE ON pipeline_core.effects
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.reject_effect_identity_change();

COMMIT;
