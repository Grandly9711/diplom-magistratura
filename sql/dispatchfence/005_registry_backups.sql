-- The independently retained backup receipt lives outside the registry archive.
BEGIN;
SET LOCAL ROLE aprime_dispatch_fence_owner;
CREATE TABLE dispatch_fence_core.registry_backups (
    sequence BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE,
    backup_id UUID PRIMARY KEY,
    registry_id UUID NOT NULL,
    instance TEXT NOT NULL CHECK (instance ~ '^[0-9]{1,20}:[0-9]{1,10}$'),
    source_container TEXT NOT NULL CHECK (source_container ~ '^[a-f0-9]{64}$'),
    source_database NAME NOT NULL,
    eligible_scopes JSONB NOT NULL CHECK (jsonb_typeof(eligible_scopes)='array'),
    archive_digest TEXT NOT NULL CHECK (archive_digest ~ '^sha256:[a-f0-9]{64}$'),
    checkpoint_digest TEXT NOT NULL CHECK (checkpoint_digest ~ '^sha256:[a-f0-9]{64}$'),
    anchor_id UUID NOT NULL,
    anchor_checkpoint TEXT NOT NULL CHECK (anchor_checkpoint ~ '^sha256:[a-f0-9]{64}$'),
    journal_digest TEXT NOT NULL CHECK (journal_digest ~ '^sha256:[a-f0-9]{64}$'),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX registry_backups_latest ON dispatch_fence_core.registry_backups(registry_id,sequence DESC);
CREATE TRIGGER immutable_registry_backup BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_fence_core.registry_backups
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_fence_core.immutable();
COMMENT ON TABLE dispatch_fence_core.registry_backups
    IS 'Append-only receipt held by Dispatch Authority. The recovery operator selects the latest independently known exact backup for a registry.';
CREATE TABLE dispatch_fence_core.registry_backup_fences (
    backup_id UUID PRIMARY KEY REFERENCES dispatch_fence_core.registry_backups,
    fence_digest TEXT NOT NULL CHECK (fence_digest ~ '^sha256:[a-f0-9]{64}$'),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER immutable_registry_backup_fence BEFORE UPDATE OR DELETE OR TRUNCATE ON dispatch_fence_core.registry_backup_fences
    FOR EACH STATEMENT EXECUTE FUNCTION dispatch_fence_core.immutable();
COMMENT ON TABLE dispatch_fence_core.registry_backup_fences
    IS 'Operator observed the final checkpoint on the fenced original registry. Keep separately to confirm after source shutdown or removal.';
REVOKE ALL ON TABLE dispatch_fence_core.registry_backups,dispatch_fence_core.registry_backup_fences
    FROM PUBLIC,aprime_dispatch_fence_proxy;
COMMIT;
