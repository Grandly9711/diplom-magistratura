CREATE OR REPLACE FUNCTION pipeline_api.record_evidence_signature_check(
    p_verification_id UUID,
    p_signature_suite TEXT,
    p_canonicalization_version TEXT,
    p_checked_content_digest TEXT,
    p_checked_key_material_digest TEXT,
    p_result TEXT,
    p_failure_reason TEXT,
    p_verifier_build_digest TEXT,
    p_trust_bundle_digest TEXT
) RETURNS TIMESTAMPTZ
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    ve RECORD;
    wk RECORD;
    v_epoch BIGINT;
    v_bundle TEXT;
    v_checked_at TIMESTAMPTZ;
BEGIN
    SELECT verification_id, witness_key_id, signed_content_digest
      INTO ve
      FROM pipeline_audit.verification_evidence
     WHERE verification_id = p_verification_id
       FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'verification evidence not found' USING ERRCODE = '23503';
    END IF;
    IF ve.witness_key_id IS NULL THEN
        RAISE EXCEPTION 'evidence was not submitted by a witness' USING ERRCODE = '23514';
    END IF;
    IF p_checked_content_digest IS DISTINCT FROM ve.signed_content_digest THEN
        RAISE EXCEPTION 'checked digest differs from signed content digest'
            USING ERRCODE = '23514';
    END IF;

    SELECT witness_key_id, public_material_digest, status, trust_epoch, not_before, not_after
      INTO wk
      FROM pipeline_security.witness_keys
     WHERE witness_key_id = ve.witness_key_id
       FOR SHARE;
    IF p_checked_key_material_digest IS DISTINCT FROM wk.public_material_digest THEN
        RAISE EXCEPTION 'signature checked with a key other than the registered witness key'
            USING ERRCODE = '23514';
    END IF;

    SELECT current_epoch INTO v_epoch FROM pipeline_security.trust_state;
    SELECT witness_trust_bundle_digest INTO v_bundle
      FROM pipeline_core.store_metadata WHERE singleton_id = TRUE;

    IF p_result = 'valid' AND (v_bundle IS NULL OR p_trust_bundle_digest IS DISTINCT FROM v_bundle) THEN
        RAISE EXCEPTION 'signature was not checked against the pinned witness trust bundle'
            USING ERRCODE = '23514';
    END IF;

    -- «valid» допустим только для ключа, действующего сейчас и в текущем trust epoch.
    -- «invalid» и «unverifiable» записываются всегда: это след инцидента, а не разрешение.
    IF p_result = 'valid' AND NOT (
           wk.status = 'active' AND wk.trust_epoch = v_epoch
           AND statement_timestamp() >= wk.not_before
           AND statement_timestamp() < wk.not_after) THEN
        RAISE EXCEPTION 'witness key is not active in the current trust epoch'
            USING ERRCODE = '23514';
    END IF;

    IF EXISTS (SELECT 1 FROM pipeline_audit.evidence_signature_checks
               WHERE verification_id = p_verification_id
                 AND trust_bundle_digest = p_trust_bundle_digest
                 AND result IN ('valid','invalid')) THEN
        RAISE EXCEPTION 'signature check already final for this trust bundle'
            USING ERRCODE = '23505';
    END IF;

    INSERT INTO pipeline_audit.evidence_signature_checks(
        verification_id, witness_key_id, signature_suite, canonicalization_version,
        checked_content_digest, checked_key_material_digest, result, failure_reason,
        verifier_build_digest, trust_bundle_digest, trust_epoch)
    VALUES (
        p_verification_id, ve.witness_key_id, p_signature_suite, p_canonicalization_version,
        p_checked_content_digest, p_checked_key_material_digest, p_result, p_failure_reason,
        p_verifier_build_digest, p_trust_bundle_digest, v_epoch)
    RETURNING checked_at INTO v_checked_at;

    RETURN v_checked_at;
END;
$$;
