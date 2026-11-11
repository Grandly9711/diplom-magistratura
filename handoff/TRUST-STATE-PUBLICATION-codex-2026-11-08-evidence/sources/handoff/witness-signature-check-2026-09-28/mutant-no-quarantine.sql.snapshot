CREATE OR REPLACE FUNCTION pipeline_security.revoke_witness_key(
    p_witness_key_id UUID,
    p_new_status TEXT,
    p_reason TEXT,
    p_actor_ref TEXT
) RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    v_count INTEGER;
BEGIN
    IF p_new_status NOT IN ('suspected','revoked') THEN
        RAISE EXCEPTION 'witness key status must be suspected or revoked' USING ERRCODE = '22023';
    END IF;
    UPDATE pipeline_security.witness_keys SET status = p_new_status
     WHERE witness_key_id = p_witness_key_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'witness key not found' USING ERRCODE = '23503';
    END IF;

    v_count := 0;

    INSERT INTO pipeline_security.witness_trust_events(
        event_kind, witness_key_id, quarantined_bindings, reason, actor_ref)
    VALUES (CASE p_new_status WHEN 'revoked' THEN 'key_revoked' ELSE 'key_suspected' END,
            p_witness_key_id, v_count, p_reason, p_actor_ref);
    RETURN v_count;
END;
$$;
