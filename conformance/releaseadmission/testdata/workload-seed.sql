-- The fixture operator provisions trust and logins. Release bytes, intents and
-- plans are created later through the ordinary authorizer, intake and planner APIs.
BEGIN;
INSERT INTO pipeline_audit.evidence_objects(evidence_id,evidence_kind,schema_version,content_digest,storage_ref)
VALUES ('00000000-0000-0000-0000-00000000e001','trust_policy','v1','fixture-policy','test://trust');
INSERT INTO pipeline_security.trust_epochs(previous_epoch,policy_digest,cause,actor_ref,evidence_id)
VALUES (NULL,'fixture-policy','initialization','fixture','00000000-0000-0000-0000-00000000e001');
INSERT INTO pipeline_security.trust_state(current_epoch) VALUES (1);
INSERT INTO pipeline_security.trust_policy_versions(trust_policy_id,version,trust_epoch,policy_digest,policy_ref,
    required_signatures,status,approved_by_digest,evidence_id,effective_at)
VALUES ('00000000-0000-0000-0000-000000000101',1,1,'fixture-policy','test://trust',1,'active','fixture-approval',
    '00000000-0000-0000-0000-00000000e001',clock_timestamp());
INSERT INTO pipeline_security.signer_identities(signer_id,identity_kind,issuer,subject,key_id,public_material_digest,
    status,not_before,not_after)
VALUES ('00000000-0000-0000-0000-000000000102','kms_key','fixture','release-bot','release-key',
    :'public_digest','active',:'not_before',:'not_after');
INSERT INTO pipeline_core.owner_instances(owner_instance_id,marker_version,created_at)
VALUES ('00000000-0000-0000-0000-000000000201',1,clock_timestamp());
INSERT INTO pipeline_core.store_metadata(singleton_id,store_uuid,owner_instance_id,schema_version,
    canonicalization_version,evidence_max_age_ms,initialized_at)
VALUES (true,'00000000-0000-0000-0000-000000000202','00000000-0000-0000-0000-000000000201',
    1,'canon-v1',300000,clock_timestamp());
INSERT INTO pipeline_core.executor_epochs(holder_id,lease_expires_at,state) VALUES ('fixture',clock_timestamp()+interval '1 hour','active');
INSERT INTO pipeline_core.executor_fence(current_epoch) VALUES (1);
INSERT INTO pipeline_core.cluster_identities(cluster_identity_id,identity_scheme,identity_digest,endpoint_digest,ca_or_spki_digest,first_seen_at)
VALUES ('00000000-0000-0000-0000-000000000301','fixture',:'cluster',:'endpoint',:'server_spki',clock_timestamp());
INSERT INTO pipeline_admission.scopes VALUES
    ('00000000-0000-0000-0000-000000000401','00000000-0000-0000-0000-000000000201','00000000-0000-0000-0000-000000000301','test-ns'),
    ('00000000-0000-0000-0000-000000000402','00000000-0000-0000-0000-000000000201','00000000-0000-0000-0000-000000000301','other-ns');
INSERT INTO pipeline_admission.release_domains
SELECT scope_id,'00000000-0000-0000-0000-000000000202','domain-a','https://example.invalid/release-authorization/v1',
    :'spec_profile','["https://git.example.test/config"]'::jsonb FROM pipeline_admission.scopes;
INSERT INTO pipeline_admission.release_roots
SELECT scope_id,'release_authority',1,'sha256:'||repeat('b',64),'00000000-0000-0000-0000-000000000102'::uuid,
    '00000000-0000-0000-0000-000000000101'::uuid,1 FROM pipeline_admission.scopes;
CREATE ROLE fixture_authorizer LOGIN;
CREATE ROLE fixture_authorizer_b LOGIN;
CREATE ROLE fixture_intake LOGIN;
CREATE ROLE fixture_legacy LOGIN;
CREATE ROLE fixture_planner LOGIN;
CREATE ROLE fixture_foreign LOGIN;
CREATE ROLE fixture_status LOGIN;
GRANT pipeline_authorizer TO fixture_authorizer,fixture_authorizer_b;
GRANT pipeline_secureworkload_intake TO fixture_intake,fixture_foreign;
GRANT pipeline_intake TO fixture_legacy;
GRANT pipeline_planner TO fixture_planner;
GRANT USAGE ON SCHEMA pipeline_api TO fixture_status;
INSERT INTO pipeline_admission.principals(login,role_oid,purpose,scope_id)
SELECT r.rolname,r.oid,t.purpose,t.scope::uuid FROM (VALUES
    ('fixture_authorizer','authorizer','00000000-0000-0000-0000-000000000401'),
    ('fixture_authorizer_b','authorizer','00000000-0000-0000-0000-000000000402'),
    ('fixture_intake','intake','00000000-0000-0000-0000-000000000401'),
    ('fixture_legacy','intake','00000000-0000-0000-0000-000000000401'),
    ('fixture_planner','planner','00000000-0000-0000-0000-000000000401'),
    ('fixture_foreign','intake','00000000-0000-0000-0000-000000000402')
) AS t(login,purpose,scope) JOIN pg_roles r ON r.rolname=t.login;
COMMIT;
