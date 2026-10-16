-- Additive K24 bootstrap for the disposable operator-owned kernel.
-- Apply once per test server after roles.sql, before 002_suspender.sql.
BEGIN;
CREATE ROLE aprime_gate_suspender NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
COMMIT;
