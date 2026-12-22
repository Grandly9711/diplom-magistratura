-- Export the immutable CR provenance and the exact sealed-plan Attempt in one
-- scoped read. A separate signer LOGIN reads any accepted Pod attestation.
BEGIN;
SET LOCAL ROLE pipeline_owner;
CREATE FUNCTION pipeline_api.read_secureworkload_attempt(iid uuid, rev bigint, aid uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; result jsonb;
BEGIN
    actor := pipeline_admission.actor('intake');
    SELECT jsonb_build_object(
        'Operation', pipeline_api.read_secureworkload_operation(b.intent_id,b.revision),
        'StoreID',m.store_uuid,'AuthorizationID',b.authorization_id,'PlanDigest',h.plan_digest,
        'EffectID',a.effect_id,'AttemptID',a.attempt_id,'ResourceID',e.resource_id)
    INTO result
    FROM pipeline_admission.secureworkload_intakes b
    JOIN pipeline_admission.plans p USING(intent_id,revision,scope_id)
    JOIN pipeline_core.deployment_plans h ON h.plan_id=p.plan_id
    JOIN pipeline_admission.effects ae ON ae.plan_id=p.plan_id
    JOIN pipeline_core.effects e ON e.effect_id=ae.effect_id AND e.operation_id=p.operation_id
    JOIN pipeline_core.effect_attempts a ON a.effect_id=e.effect_id
    CROSS JOIN pipeline_core.store_metadata m
    WHERE b.scope_id=actor.scope_id AND b.intent_id=iid AND b.revision=rev
      AND p.stage='sealed' AND a.attempt_id=aid AND m.singleton_id;
    IF result IS NULL THEN
        RAISE EXCEPTION 'no SecureWorkload attempt in scope' USING ERRCODE='23514';
    END IF;
    RETURN result;
END $$;

-- Remove site-specific default grants as well as the default PUBLIC grant.
DO $$ DECLARE item record; grantee_sql text; BEGIN
    FOR item IN SELECT DISTINCT a.grantee FROM pg_proc p,
        LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
        WHERE p.oid='pipeline_api.read_secureworkload_attempt(uuid,bigint,uuid)'::regprocedure
          AND a.grantee<>p.proowner
    LOOP
        grantee_sql := CASE WHEN item.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(item.grantee)) END;
        EXECUTE 'REVOKE ALL ON FUNCTION pipeline_api.read_secureworkload_attempt(uuid,bigint,uuid) FROM '||grantee_sql||' CASCADE';
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.read_secureworkload_attempt(uuid,bigint,uuid) TO pipeline_secureworkload_intake;
COMMENT ON FUNCTION pipeline_api.read_secureworkload_attempt(uuid,bigint,uuid) IS
    'Scoped historical identity from first CR admission, sealed plan and its own Attempt. No claim of dispatch, signing or current trust.';
COMMIT;
