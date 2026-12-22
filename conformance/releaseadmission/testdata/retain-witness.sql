-- Enroll the disposable Witness public key and two independently authenticated database logins.
BEGIN;
CREATE ROLE fixture_obs_witness LOGIN;
CREATE ROLE fixture_obs_controller LOGIN;
GRANT pipeline_witness TO fixture_obs_witness;
GRANT pipeline_controller TO fixture_obs_controller;
UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest=:'bundle' WHERE singleton_id;
INSERT INTO pipeline_security.witness_keys
VALUES (:'key',:'material','test://retain-witness','active',1,
        statement_timestamp()-interval '5 minutes',statement_timestamp()+interval '1 hour',statement_timestamp());
INSERT INTO pipeline_admission.observation_principals(login,role_oid,purpose,scope_id,witness_key_id)
SELECT rolname,oid,'witness',:'scope',:'key' FROM pg_roles WHERE rolname='fixture_obs_witness';
INSERT INTO pipeline_admission.observation_principals(login,role_oid,purpose,scope_id)
SELECT rolname,oid,'controller',:'scope' FROM pg_roles WHERE rolname='fixture_obs_controller';
COMMIT;
