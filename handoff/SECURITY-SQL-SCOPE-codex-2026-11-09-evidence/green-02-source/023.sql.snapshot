-- Scope the historical signature-result API after the full 001-022 chain.
-- Operator installs quiescently; old source/evidence/policy stays unchanged.
-- Signature metadata is still a Controller assertion, never SQL cryptography.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_api.load_trust_state_publication(uuid)') IS NULL THEN
  RAISE EXCEPTION 'scoped signature checks require 022' USING ERRCODE='23514';
 END IF;
END $$;

ALTER FUNCTION pipeline_api.record_evidence_signature_check(UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT)
 SET SCHEMA pipeline_admission;
ALTER FUNCTION pipeline_admission.record_evidence_signature_check(UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT)
 RENAME TO record_signature_check_before_scope;

CREATE FUNCTION pipeline_admission.authorize_signature_check(vid UUID) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals;
BEGIN
 -- SESSION_USER survives nested SECURITY DEFINER calls. The owner/current_user
 -- is never treated as the caller, and SET ROLE cannot choose a registry label.
 actor:=pipeline_admission.observation_actor('controller');
 PERFORM 1 FROM pipeline_audit.verification_evidence ve
 JOIN pipeline_audit.observation_requests r ON r.observation_request_id=ve.observation_request_id
 JOIN pipeline_core.effect_attempts a ON a.attempt_id=r.attempt_id
 JOIN pipeline_core.effects e ON e.effect_id=a.effect_id AND e.operation_id=ve.operation_id
   AND e.resource_id=r.resource_id AND e.resource_id=ve.resource_id
 JOIN pipeline_admission.effects ae ON ae.effect_id=e.effect_id
 JOIN pipeline_admission.plans p ON p.plan_id=ae.plan_id AND p.operation_id=e.operation_id
   AND p.scope_id=actor.scope_id
 WHERE ve.verification_id=vid FOR SHARE OF ve;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'signature check scope denied' USING ERRCODE='42501';
 END IF;
END $$;

CREATE FUNCTION pipeline_api.record_evidence_signature_check(
 p_verification_id UUID,p_signature_suite TEXT,p_canonicalization_version TEXT,
 p_checked_content_digest TEXT,p_checked_key_material_digest TEXT,p_result TEXT,
 p_failure_reason TEXT,p_verifier_build_digest TEXT,p_trust_bundle_digest TEXT
) RETURNS TIMESTAMPTZ
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 PERFORM pipeline_admission.authorize_signature_check(p_verification_id);
 RETURN pipeline_admission.record_signature_check_before_scope(p_verification_id,p_signature_suite,
  p_canonicalization_version,p_checked_content_digest,p_checked_key_material_digest,p_result,
  p_failure_reason,p_verifier_build_digest,p_trust_bundle_digest);
END $$;

-- ALTER/RENAME keeps direct LOGIN and group ACLs, while CREATE can inherit
-- default grants. Revoke every nonowner ACL on all three exact entry points.
DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('record_signature_check_before_scope','authorize_signature_check'))
 OR (n.nspname='pipeline_api' AND p.proname='record_evidence_signature_check') LOOP
  EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
  EXECUTE format('ALTER FUNCTION %s SET search_path TO pg_catalog,pg_temp',obj.signature);
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
   WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,
    CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.record_evidence_signature_check(UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT)
 TO pipeline_controller;

COMMENT ON FUNCTION pipeline_admission.authorize_signature_check(UUID) IS
'Owner-only scope guard for a signature-result write. Locks the SESSION_USER/pinned-OID controller registry and evidence row; immutable Request→Attempt→Effect→admitted Plan binding determines scope, never caller parameters or current_user. Missing registration/purpose or foreign/unadmitted evidence fails 42501 before ledger I/O; it does not reclassify evidence or authorize dispatch.';
COMMENT ON FUNCTION pipeline_api.record_evidence_signature_check(UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT) IS
'Scoped Controller assertion gateway after 022. Authenticates actual SESSION_USER and role OID even inside a qualified finalizer, then preserves the historical write-once, bundle/key/current-epoch and permanent-invalid policy. No cryptographic verification occurs in SQL. Denial changes no ledger, selection, Attempt or Operation.';
COMMENT ON FUNCTION pipeline_admission.record_signature_check_before_scope(UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT,TEXT) IS
'Retained historical signature-result implementation, owner-only after 023. Runtime PUBLIC/group/direct/default EXECUTE grants are removed; callers must enter the scoped public gateway. The historical valid/invalid/unverifiable and permanent-invalid semantics are unchanged.';
COMMIT;
