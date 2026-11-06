-- Run as a trusted PostgreSQL administrator after creating the target database
-- and after operation-store-target.postgresql.sql.
-- These are NOLOGIN privilege groups. Create short-lived certificate-mapped
-- LOGIN principals separately and grant them membership only when needed.

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipeline_owner') THEN
        EXECUTE 'CREATE ROLE pipeline_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipeline_migrator') THEN
        EXECUTE 'CREATE ROLE pipeline_migrator NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipeline_writer') THEN
        EXECUTE 'CREATE ROLE pipeline_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipeline_reader') THEN
        EXECUTE 'CREATE ROLE pipeline_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipeline_auditor') THEN
        EXECUTE 'CREATE ROLE pipeline_auditor NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipeline_backup') THEN
        EXECUTE 'CREATE ROLE pipeline_backup NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipeline_incident_responder') THEN
        EXECUTE 'CREATE ROLE pipeline_incident_responder NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS';
    END IF;
END;
$$;

-- Make the non-login owner role the actual owner of the application schemas and
-- their objects. The administrator running this file must own those objects.
ALTER SCHEMA pipeline_core OWNER TO pipeline_owner;
ALTER SCHEMA pipeline_audit OWNER TO pipeline_owner;
ALTER SCHEMA pipeline_security OWNER TO pipeline_owner;
ALTER SCHEMA pipeline_api OWNER TO pipeline_owner;

DO $$
DECLARE
    application_object RECORD;
BEGIN
    FOR application_object IN
        SELECT n.nspname, c.relname, c.relkind
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname IN (
            'pipeline_core','pipeline_audit','pipeline_security','pipeline_api'
        )
          AND c.relkind IN ('r','p','f','S','v','m')
          AND NOT (c.relkind = 'S' AND EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass AND d.objid=c.oid AND d.deptype IN ('a','i')))
    LOOP
        IF application_object.relkind = 'S' THEN
            EXECUTE format(
                'ALTER SEQUENCE %I.%I OWNER TO pipeline_owner',
                application_object.nspname, application_object.relname
            );
        ELSIF application_object.relkind = 'v' THEN
            EXECUTE format(
                'ALTER VIEW %I.%I OWNER TO pipeline_owner',
                application_object.nspname, application_object.relname
            );
        ELSIF application_object.relkind = 'm' THEN
            EXECUTE format(
                'ALTER MATERIALIZED VIEW %I.%I OWNER TO pipeline_owner',
                application_object.nspname, application_object.relname
            );
        ELSE
            EXECUTE format(
                'ALTER TABLE %I.%I OWNER TO pipeline_owner',
                application_object.nspname, application_object.relname
            );
        END IF;
    END LOOP;

    FOR application_object IN
        SELECT n.nspname,
               p.proname,
               pg_get_function_identity_arguments(p.oid) AS identity_arguments
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname IN (
            'pipeline_core','pipeline_audit','pipeline_security','pipeline_api'
        )
          AND p.prokind = 'f'
    LOOP
        EXECUTE format(
            'ALTER FUNCTION %I.%I(%s) OWNER TO pipeline_owner',
            application_object.nspname,
            application_object.proname,
            application_object.identity_arguments
        );
    END LOOP;
END;
$$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA pipeline_core, pipeline_audit, pipeline_security, pipeline_api FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA
    pipeline_core, pipeline_audit, pipeline_security, pipeline_api FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA
    pipeline_core, pipeline_audit, pipeline_security, pipeline_api FROM PUBLIC;

GRANT USAGE ON SCHEMA pipeline_core, pipeline_audit, pipeline_security
    TO pipeline_writer;
GRANT SELECT ON ALL TABLES IN SCHEMA pipeline_core
    TO pipeline_writer;
GRANT INSERT ON pipeline_core.executor_epochs,
                pipeline_core.controller_runs,
                pipeline_core.cluster_identities,
                pipeline_core.kube_sessions,
                pipeline_core.accepted_intents,
                pipeline_core.resource_identities,
                pipeline_core.deployment_plans,
                pipeline_core.plan_resources,
                pipeline_core.recovery_episodes,
                pipeline_core.operations,
                pipeline_core.effects,
                pipeline_core.effect_attempts,
                pipeline_core.resource_bindings,
                pipeline_core.budget_accounts,
                pipeline_core.budget_reservations,
                pipeline_core.cooldowns
    TO pipeline_writer;
GRANT UPDATE ON pipeline_core.executor_epochs,
                pipeline_core.executor_fence,
                pipeline_core.controller_runs,
                pipeline_core.recovery_episodes,
                pipeline_core.operations,
                pipeline_core.effects,
                pipeline_core.effect_attempts,
                pipeline_core.resource_bindings,
                pipeline_core.budget_accounts,
                pipeline_core.budget_reservations,
                pipeline_core.cooldowns
    TO pipeline_writer;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA pipeline_audit
    TO pipeline_writer;
GRANT UPDATE ON pipeline_audit.audit_streams TO pipeline_writer;
GRANT SELECT ON ALL TABLES IN SCHEMA pipeline_security
    TO pipeline_writer;
GRANT INSERT ON pipeline_security.artifact_signature_evidence,
                pipeline_security.artifact_authorizations,
                pipeline_security.artifact_authorization_signatures
    TO pipeline_writer;
GRANT USAGE, SELECT ON SEQUENCE pipeline_core.executor_epochs_epoch_seq
    TO pipeline_writer;

GRANT USAGE ON SCHEMA pipeline_api TO pipeline_reader;
GRANT SELECT ON pipeline_api.operation_status, pipeline_api.binding_status
    TO pipeline_reader;

GRANT USAGE ON SCHEMA pipeline_api, pipeline_audit, pipeline_security
    TO pipeline_auditor;
GRANT SELECT ON ALL TABLES IN SCHEMA pipeline_audit, pipeline_security
    TO pipeline_auditor;
GRANT SELECT ON pipeline_api.operation_status,
                pipeline_api.binding_status,
                pipeline_api.security_incident_status
    TO pipeline_auditor;

GRANT USAGE ON SCHEMA pipeline_core, pipeline_audit, pipeline_security
    TO pipeline_backup;
GRANT SELECT ON ALL TABLES IN SCHEMA pipeline_core, pipeline_audit, pipeline_security
    TO pipeline_backup;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA pipeline_core, pipeline_security
    TO pipeline_backup;

GRANT USAGE ON SCHEMA pipeline_security TO pipeline_incident_responder;
GRANT EXECUTE ON FUNCTION pipeline_security.declare_key_compromise(
    UUID, UUID, TEXT, TIMESTAMPTZ, TIMESTAMPTZ, TEXT, TEXT, UUID, TEXT
) TO pipeline_incident_responder;

-- No runtime group receives DELETE, TRUNCATE, DDL, role-management or schema ownership.
-- pipeline_migrator receives no standing object privileges. During an approved window,
-- grant pipeline_owner to pipeline_migrator, let the short-lived LOGIN use SET ROLE,
-- and revoke that membership immediately after the signed migration.
-- Database CONNECT grants and certificate-mapped LOGIN roles are deployment-specific
-- and must be restricted in pg_hba.conf.

COMMIT;
