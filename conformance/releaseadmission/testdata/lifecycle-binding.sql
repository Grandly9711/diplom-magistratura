-- Fixture-owned history of a different operation on the same Deployment resource.
-- The historical Witness rows and check result are fixture inputs. All binding
-- constraints/triggers remain enabled. No Kubernetes workload is issued.
BEGIN;
CREATE ROLE fixture_prior_checker LOGIN;
GRANT pipeline_controller TO fixture_prior_checker;
INSERT INTO pipeline_admission.observation_principals(login,role_oid,purpose,scope_id)
SELECT rolname,oid,'controller',:'scope' FROM pg_roles WHERE rolname='fixture_prior_checker';
UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest='fixture-lifecycle-bundle' WHERE singleton_id;
INSERT INTO pipeline_security.witness_keys
VALUES (:'wkey','fixture-lifecycle-public','test://fixture-witness','active',1,
        statement_timestamp()-interval '1 hour',statement_timestamp()+interval '1 hour',statement_timestamp());
INSERT INTO pipeline_audit.evidence_objects(evidence_id,evidence_kind,schema_version,content_digest,storage_ref)
VALUES (:'evidence','target_snapshot','v1','fixture-lifecycle-snapshot','test://binding-history');
SELECT nonce FROM pipeline_api.issue_observation_request(:'request',:'attempt',:'resource','full','p-v1',60000) \gset
SELECT pipeline_api.submit_evidence(:'proof',:'request',:'wkey',:'nonce',:'operation',:'attempt',:'resource',:'authorization',
    'matches','verified','observed','present','p-v1','fixture-desired','fixture-desired','fixture-uid','fixture-rv',
    :'evidence','fixture-lifecycle-snapshot','fixture-signature','test://signature',clock_timestamp());
COMMIT;
\connect postgres fixture_prior_checker
SELECT pipeline_api.record_evidence_signature_check(:'proof','ed25519/dsse-v1','canon-v1','fixture-lifecycle-snapshot',
    'fixture-lifecycle-public','valid',NULL,'fixture-previous-binding','fixture-lifecycle-bundle');
\connect postgres postgres
BEGIN;
INSERT INTO pipeline_core.resource_bindings(binding_id,resource_id,owner_instance_id,artifact_authorization_id,uid,
    resource_version,generation,container_name,owner_marker,field_manager,binding_digest,established_by_operation,
    last_verification_id,last_verified_at,state,updated_at)
SELECT :'binding',:'resource',owner_instance_id,:'authorization','fixture-uid','fixture-rv',1,'app',:'operation',
    'fixture-binding','fixture-lifecycle-binding',:'operation',:'proof',clock_timestamp(),'active',clock_timestamp()
FROM pipeline_core.store_metadata WHERE singleton_id;
COMMIT;
