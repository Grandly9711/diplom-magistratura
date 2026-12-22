-- Disposable operator enrollment for the local read-only target experiment.
-- Preparations, markers, budget charges and use events are created by their APIs.
BEGIN;
CREATE ROLE fixture_guard LOGIN;
CREATE ROLE fixture_observer LOGIN;
CREATE ROLE fixture_executor LOGIN;
GRANT pipeline_guard TO fixture_guard;
GRANT pipeline_observer TO fixture_observer;
GRANT pipeline_pep_executor, aprime_gate_executor TO fixture_executor;
INSERT INTO pipeline_admission.principals(login,role_oid,purpose,scope_id)
SELECT rolname,oid,CASE rolname WHEN 'fixture_guard' THEN 'guard' ELSE 'observer' END,:'scope'::uuid
FROM pg_roles WHERE rolname IN ('fixture_guard','fixture_observer');
INSERT INTO pipeline_security.guard_policy_artifacts(policy_id,policy_version,policy_digest,policy_ref,loaded_at)
VALUES (gen_random_uuid(),'v1','guard-policy-v1','test://retain/guard',clock_timestamp());
INSERT INTO aprime_gate.store_identity VALUES (:'store',1,1);
INSERT INTO aprime_gate.gates(store_uuid,cluster_id,stage,profile_ref,scope_set_version,qualification_ref)
VALUES (:'store',:'cluster','open','P0',1,'retain-fixture-P0');
INSERT INTO aprime_gate.scopes(store_uuid,cluster_id,domain_id,placement_id,coordination_id,namespace,deployment)
VALUES (:'store',:'cluster','domain-a','placement','coordination',:'namespace',:'deployment');
INSERT INTO aprime_gate.principals VALUES ('fixture_executor','executor','fixture-executor');
INSERT INTO aprime_gate.executor_oid_pins SELECT rolname,oid FROM pg_roles WHERE rolname='fixture_executor';
INSERT INTO aprime_gate.executor_scopes VALUES ('fixture_executor',:'store',:'cluster','domain-a','placement','coordination');
INSERT INTO pipeline_admission.dispatch_lanes
VALUES (:'lane',:'scope',:'store',:'cluster','domain-a','placement','coordination',
    'fixture_worker','fixture_worker'::regrole::oid,'fixture_executor','fixture_executor'::regrole::oid,'example.invalid/owner');
COMMIT;
