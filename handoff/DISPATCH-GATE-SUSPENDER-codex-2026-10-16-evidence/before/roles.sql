-- Disposable gate-kernel bootstrap, run by the test operator before 001_gate.sql.
-- These NOLOGIN capability roles own no runtime credentials. Production mTLS
-- enrollment and the full operation-store migration remain separate work.
BEGIN;
CREATE ROLE aprime_gate_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE aprime_gate_executor NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE aprime_gate_platform NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
COMMIT;
