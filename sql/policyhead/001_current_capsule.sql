-- Independent management primary, NOT an OperationStore migration. Install only
-- on an explicitly owned independent database. Runtime is a scoped read-only
-- mTLS LOGIN; trusted owner provisions enrollment and publishes monotonic heads.
BEGIN;
CREATE ROLE aprime_policy_head_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE aprime_policy_head_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA policy_head_core AUTHORIZATION aprime_policy_head_owner;
CREATE SCHEMA policy_head_api AUTHORIZATION aprime_policy_head_owner;
REVOKE ALL ON SCHEMA policy_head_core,policy_head_api FROM PUBLIC;
SET ROLE aprime_policy_head_owner;
ALTER DEFAULT PRIVILEGES IN SCHEMA policy_head_api REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA policy_head_core REVOKE ALL ON TABLES FROM PUBLIC;

CREATE TABLE policy_head_core.identity(
 singleton boolean PRIMARY KEY CHECK(singleton),
 schema_version integer NOT NULL CHECK(schema_version=1),
 service_id uuid NOT NULL,incarnation_id uuid NOT NULL
);
CREATE TABLE policy_head_core.enrollments(
 enrollment_id uuid PRIMARY KEY,policy_id text NOT NULL UNIQUE CHECK(length(policy_id) BETWEEN 1 AND 1024)
);
CREATE TABLE policy_head_core.history(
 enrollment_id uuid NOT NULL REFERENCES policy_head_core.enrollments,
 revision bigint NOT NULL CHECK(revision>0 AND revision<9223372036854775807),
 payload_digest text NOT NULL CHECK(payload_digest ~ '^sha256:[0-9a-f]{64}$'),
 active boolean NOT NULL,published_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(enrollment_id,revision)
);
CREATE TABLE policy_head_core.heads(
 enrollment_id uuid PRIMARY KEY REFERENCES policy_head_core.enrollments,
 revision bigint NOT NULL,
 FOREIGN KEY(enrollment_id,revision) REFERENCES policy_head_core.history
);
CREATE TABLE policy_head_core.principals(
 login_name name NOT NULL,login_oid oid NOT NULL,
 enrollment_id uuid NOT NULL REFERENCES policy_head_core.enrollments,
 purpose text NOT NULL CHECK(purpose='executor_policy_v2_reader'),
 PRIMARY KEY(login_name,enrollment_id)
);
COMMENT ON TABLE policy_head_core.history IS 'Owner-published immutable current capsule history. No keys, grant or OperationStore state; reader cannot enroll/publish/reset. Independent authority restore requires external incarnation fencing.';
COMMENT ON TABLE policy_head_core.principals IS 'Explicit operator approval of actual SESSION_USER LOGIN/OID and one enrollment. Membership/SET ROLE alone is insufficient.';

CREATE FUNCTION policy_head_api.current_head(wanted_service uuid,wanted_incarnation uuid,wanted_enrollment uuid,wanted_policy text)
RETURNS TABLE(service_id uuid,incarnation_id uuid,enrollment_id uuid,policy_id text,revision bigint,payload_digest text,active boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF pg_is_in_recovery() OR current_setting('transaction_isolation')<>'read committed' THEN
  RAISE EXCEPTION 'current policy primary READ COMMITTED required' USING ERRCODE='25001';
 END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_catalog.pg_roles r JOIN policy_head_core.principals p ON p.login_oid=r.oid AND p.login_name=r.rolname
  WHERE r.rolname=SESSION_USER AND r.rolcanlogin AND NOT r.rolsuper AND NOT r.rolcreaterole AND NOT r.rolcreatedb AND NOT r.rolreplication AND NOT r.rolbypassrls
   AND p.enrollment_id=wanted_enrollment AND p.purpose='executor_policy_v2_reader'
   AND pg_catalog.pg_has_role(SESSION_USER,'aprime_policy_head_reader','MEMBER')) THEN
  RAISE EXCEPTION 'current policy principal scope rejected' USING ERRCODE='42501';
 END IF;
 RETURN QUERY SELECT i.service_id,i.incarnation_id,e.enrollment_id,e.policy_id,h.revision,h.payload_digest,h.active
 FROM policy_head_core.identity i CROSS JOIN policy_head_core.enrollments e
 JOIN policy_head_core.heads c USING(enrollment_id) JOIN policy_head_core.history h USING(enrollment_id,revision)
 WHERE i.singleton AND i.schema_version=1 AND i.service_id=wanted_service AND i.incarnation_id=wanted_incarnation
  AND e.enrollment_id=wanted_enrollment AND e.policy_id=wanted_policy;
 IF NOT FOUND THEN RAISE EXCEPTION 'current policy identity/enrollment unavailable' USING ERRCODE='23514'; END IF;
END $$;
COMMENT ON FUNCTION policy_head_api.current_head(uuid,uuid,uuid,text) IS 'Scoped read-only runtime gateway. Actual SESSION_USER/OID/purpose, registered service incarnation, primary and RC required. No cached state or authority key selection.';

CREATE FUNCTION policy_head_api.publish(wanted_enrollment uuid,old_revision bigint,old_digest text,new_digest text,new_active boolean)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE previous policy_head_core.history%ROWTYPE;
BEGIN
 IF NOT pg_catalog.pg_has_role(SESSION_USER,'aprime_policy_head_owner','MEMBER') THEN
  RAISE EXCEPTION 'trusted policy head publisher required' USING ERRCODE='42501';
 END IF;
 IF pg_is_in_recovery() OR current_setting('transaction_isolation')<>'read committed' THEN
  RAISE EXCEPTION 'publisher primary READ COMMITTED required' USING ERRCODE='25001';
 END IF;
 PERFORM 1 FROM policy_head_core.heads c WHERE c.enrollment_id=wanted_enrollment FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'explicit enrollment required' USING ERRCODE='23514'; END IF;
 SELECT h.* INTO STRICT previous FROM policy_head_core.heads c JOIN policy_head_core.history h USING(enrollment_id,revision) WHERE c.enrollment_id=wanted_enrollment;
 IF previous.revision IS DISTINCT FROM old_revision OR previous.payload_digest IS DISTINCT FROM old_digest OR old_revision>=9223372036854775806
  OR new_digest IS NULL OR new_digest!~'^sha256:[0-9a-f]{64}$' OR new_active IS NULL THEN
  RAISE EXCEPTION 'policy head CAS rejected' USING ERRCODE='23514';
 END IF;
 INSERT INTO policy_head_core.history(enrollment_id,revision,payload_digest,active) VALUES(wanted_enrollment,old_revision+1,new_digest,new_active);
 UPDATE policy_head_core.heads SET revision=old_revision+1 WHERE enrollment_id=wanted_enrollment;
 RETURN old_revision+1;
END $$;
COMMENT ON FUNCTION policy_head_api.publish(uuid,bigint,text,text,boolean) IS 'Trusted actual SESSION_USER owner publisher only, including nested calls: locked prior revision/digest CAS, forward revision/history atomically. Runtime reader has neither EXECUTE nor data DML; accidental EXECUTE alone cannot publish.';

REVOKE ALL ON ALL TABLES IN SCHEMA policy_head_core FROM PUBLIC,aprime_policy_head_reader;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA policy_head_api FROM PUBLIC;
GRANT USAGE ON SCHEMA policy_head_api TO aprime_policy_head_reader;
GRANT EXECUTE ON FUNCTION policy_head_api.current_head(uuid,uuid,uuid,text) TO aprime_policy_head_reader;
RESET ROLE;
COMMIT;
