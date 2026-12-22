-- Run only on the empty disposable store. These are three independent logins:
-- the administrator provisions one signer, the status login only gets API schema lookup.
SELECT jsonb_build_object('case','server','version',version(),'tcp_listen',current_setting('listen_addresses'));
CREATE ROLE fixture_status LOGIN;
GRANT USAGE ON SCHEMA pipeline_api TO fixture_status;
CREATE ROLE fixture_signer LOGIN;
GRANT pipeline_pod_outcome_signer TO fixture_signer;
GRANT pipeline_pod_controller TO fixture_signer WITH INHERIT FALSE, SET FALSE;
INSERT INTO pipeline_core.owner_instances(owner_instance_id,marker_version,created_at)
    VALUES ('00000000-0000-0000-0000-000000000001',1,clock_timestamp());
INSERT INTO pipeline_core.cluster_identities(cluster_identity_id,identity_scheme,identity_digest,
        endpoint_digest,ca_or_spki_digest,first_seen_at)
    VALUES ('00000000-0000-0000-0000-000000000002','fixture','sha256:'||repeat('1',64),
            'sha256:'||repeat('2',64),'sha256:'||repeat('3',64),clock_timestamp());
INSERT INTO pipeline_admission.scopes(scope_id,owner_id,cluster_id,namespace)
    VALUES ('00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000001',
            '00000000-0000-0000-0000-000000000002','test-ns');
INSERT INTO pipeline_admission.pod_principals(login,role_oid,purpose,scope_id)
    SELECT rolname,oid,'controller','00000000-0000-0000-0000-000000000003' FROM pg_roles WHERE rolname='fixture_signer';

SELECT jsonb_build_object('case','columns','relation',table_schema||'.'||table_name,
        'columns',jsonb_agg(column_name ORDER BY ordinal_position))
FROM information_schema.columns
WHERE (table_schema, table_name) IN (('pipeline_core','accepted_intents'),('pipeline_admission','intents'),
    ('pipeline_admission','release_contexts'),('pipeline_admission','pod_outcome_attestations'))
GROUP BY table_schema,table_name ORDER BY table_schema,table_name;

-- Include grants to PUBLIC even when PostgreSQL represents defaults with NULL.
CREATE TEMP TABLE read_grants AS SELECT acl.grantee,acl.is_grantable,p.proowner
FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
WHERE p.oid='pipeline_api.read_pod_outcome_attestation(uuid)'::regprocedure AND acl.privilege_type='EXECUTE';
SELECT jsonb_build_object('case','read_grants','execute_grantees',
    array_agg(CASE WHEN grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(grantee)::text END ORDER BY grantee),
    'attestations_in_fixture',(SELECT count(*) FROM pipeline_admission.pod_outcome_attestations)) FROM read_grants;
SELECT count(*) FILTER (WHERE grantee=proowner)=1
    AND count(*) FILTER (WHERE grantee='pipeline_pod_outcome_signer'::regrole AND NOT is_grantable)=1
    AND count(*)=2 AS ok FROM read_grants \gset
\if :ok
\else
    SELECT 1/0 AS unexpected_reader_grant;
\endif

-- Inspect EXECUTE separately from USAGE. Both identities open their own
-- connection below, so SECURITY DEFINER checks see the real SESSION_USER.
CREATE TEMP TABLE observed_acl AS SELECT roles.rolname AS login,
    has_function_privilege(roles.oid,'pipeline_api.read_pod_outcome_attestation(uuid)','EXECUTE') AS can_read,
    has_function_privilege(roles.oid,'pipeline_api.begin_pod_outcome_signature(uuid,uuid,uuid)','EXECUTE') AS can_begin,
    has_function_privilege(roles.oid,'pipeline_api.accept_pod_outcome_envelope(uuid,uuid,uuid,bytea,text)','EXECUTE') AS can_accept,
    has_table_privilege(roles.oid,'pipeline_admission.pod_outcome_attestations','SELECT') AS table_select
FROM pg_roles roles WHERE roles.rolname IN ('fixture_signer','fixture_status');
SELECT jsonb_build_object('case','privileges') || to_jsonb(a) FROM observed_acl a ORDER BY login;
SELECT count(*)=2 AND bool_and(can_read=(login='fixture_signer') AND can_begin=can_read
    AND can_accept=can_read AND NOT table_select) AS ok FROM observed_acl \gset
\if :ok
\else
    SELECT 1/0 AS unexpected_privileges;
\endif

\connect - fixture_status
\set ON_ERROR_STOP off
SELECT pipeline_api.read_pod_outcome_attestation('00000000-0000-0000-0000-000000000004');
\set seen :SQLSTATE
\set diagnostic :LAST_ERROR_MESSAGE
\set ON_ERROR_STOP on
SELECT jsonb_build_object('case','status_read','login',session_user,'sqlstate',:'seen','message',:'diagnostic');
SELECT session_user='fixture_status' AND :'seen'='42501'
    AND :'diagnostic'='permission denied for function read_pod_outcome_attestation' AS ok \gset
\if :ok
\else
    SELECT 1/0 AS unexpected_status_read;
\endif

\connect - fixture_signer
\set ON_ERROR_STOP off
SELECT pipeline_api.read_pod_outcome_attestation('00000000-0000-0000-0000-000000000004');
\set seen :SQLSTATE
\set diagnostic :LAST_ERROR_MESSAGE
\set ON_ERROR_STOP on
SELECT jsonb_build_object('case','signer_missing_attempt','login',session_user,'sqlstate',:'seen','message',:'diagnostic');
SELECT session_user='fixture_signer' AND :'seen'='23514'
    AND :'diagnostic'='outcome attestation not found in scope' AS ok \gset
\if :ok
\else
    SELECT 1/0 AS unexpected_empty_read;
\endif
