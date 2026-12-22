-- Independent local logins for the sealed plan's attempt and the existing
-- signer read. No session, operation, attempt or signed receipt is seeded.
BEGIN;
CREATE ROLE fixture_worker LOGIN;
CREATE ROLE fixture_coordinator LOGIN;
CREATE ROLE fixture_pod_reader LOGIN;
GRANT pipeline_writer TO fixture_worker;
GRANT pipeline_coordinator TO fixture_coordinator;
GRANT pipeline_pod_outcome_signer TO fixture_pod_reader;
GRANT pipeline_pod_controller TO fixture_pod_reader WITH INHERIT FALSE, SET FALSE;
INSERT INTO pipeline_admission.principals(login,role_oid,purpose,scope_id)
SELECT rolname,oid,CASE rolname WHEN 'fixture_worker' THEN 'worker' ELSE 'coordinator' END,:'scope'::uuid
FROM pg_roles WHERE rolname IN ('fixture_worker','fixture_coordinator');
INSERT INTO pipeline_admission.pod_principals(login,role_oid,purpose,scope_id)
SELECT rolname,oid,'controller',:'scope'::uuid FROM pg_roles WHERE rolname='fixture_pod_reader';
COMMIT;
