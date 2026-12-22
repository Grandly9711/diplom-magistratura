-- Test operator enrolls one writer on the fresh, migrated floor. The worker
-- uses its own mTLS login. Only statements from that login enter the SQL audit.
BEGIN;
CREATE ROLE reader LOGIN;
GRANT aprime_floor_writer, aprime_floor_delivery_worker TO reader;
ALTER ROLE reader SET log_statement = 'all';
INSERT INTO floor_core.services VALUES ($1, $2);
INSERT INTO floor_core.service_heads VALUES ($1, $2);
INSERT INTO floor_core.enrollments VALUES ($1, $2, $3, $4);
INSERT INTO floor_core.history VALUES
    ($1, $2, $3, $4, 1, $5::bytea, 'sha256:' || encode(sha256($5::bytea), 'hex'),
     clock_timestamp(), current_user, current_user::regrole::oid);
INSERT INTO floor_core.heads VALUES ($1, $2, $3, $4, 1);
INSERT INTO floor_core.principals
    SELECT rolname, oid, $1, $2, $3, $4, 'writer' FROM pg_roles WHERE rolname = 'reader';
INSERT INTO floor_core.delivery_streams
    SELECT $1, $2, $3, $4, 'outcome_attestation', $6, rolname, oid FROM pg_roles WHERE rolname = 'reader';
COMMIT;
