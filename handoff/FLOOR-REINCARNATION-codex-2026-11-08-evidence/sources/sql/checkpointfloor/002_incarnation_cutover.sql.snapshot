-- Owned/quiescent upgrade of floor authority 001; old SQL is unchanged.
-- Owner provisions current pointer, restore LOGIN/OID and exact external plan
-- permit. Restored DB data is not a source of the latest recovery floors.
BEGIN;
CREATE ROLE aprime_floor_restore NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA floor_admin AUTHORIZATION aprime_floor_owner;
REVOKE ALL ON SCHEMA floor_admin FROM PUBLIC;
GRANT USAGE ON SCHEMA floor_admin TO aprime_floor_restore;
SET LOCAL ROLE aprime_floor_owner;
CREATE TABLE floor_core.service_heads(service_id UUID PRIMARY KEY,incarnation_id UUID NOT NULL,
 FOREIGN KEY(service_id,incarnation_id) REFERENCES floor_core.services);
-- Ambiguous preexisting incarnations fail installation, never choose max/first.
INSERT INTO floor_core.service_heads SELECT service_id,incarnation_id FROM floor_core.services;
CREATE TABLE floor_core.restore_principals(login NAME NOT NULL,role_oid OID NOT NULL,service_id UUID NOT NULL REFERENCES floor_core.service_heads,
 PRIMARY KEY(login,service_id));
CREATE TABLE floor_core.restore_permits(service_id UUID NOT NULL REFERENCES floor_core.service_heads,previous_incarnation_id UUID NOT NULL,next_incarnation_id UUID NOT NULL,
 plan_digest TEXT NOT NULL CHECK(plan_digest~'^sha256:[0-9a-f]{64}$'),PRIMARY KEY(service_id,next_incarnation_id),
 CHECK(previous_incarnation_id<>next_incarnation_id));
CREATE TABLE floor_core.cutovers(service_id UUID NOT NULL,previous_incarnation_id UUID NOT NULL,incarnation_id UUID NOT NULL,
 plan_digest TEXT NOT NULL CHECK(plan_digest~'^sha256:[0-9a-f]{64}$'),enrollment_count BIGINT NOT NULL CHECK(enrollment_count BETWEEN 1 AND 16),
 recorded_at TIMESTAMPTZ NOT NULL,actor NAME NOT NULL,actor_oid OID NOT NULL,PRIMARY KEY(service_id,incarnation_id),
 FOREIGN KEY(service_id,incarnation_id) REFERENCES floor_core.services);
DO $$ DECLARE t TEXT; BEGIN FOREACH t IN ARRAY ARRAY['restore_principals','restore_permits','cutovers'] LOOP
 EXECUTE format('CREATE TRIGGER immutable_floor BEFORE UPDATE OR DELETE OR TRUNCATE ON floor_core.%I FOR EACH STATEMENT EXECUTE FUNCTION floor_core.immutable()',t);
END LOOP;END $$;

-- All runtime paths take the same shared incarnation lock BEFORE a head lock.
-- Restore takes it exclusively; no old-incarnation SQL transaction crosses it.
CREATE OR REPLACE FUNCTION floor_core.actor(svc UUID,inc UUID,cid UUID,eid UUID,writing BOOLEAN) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 IF current_setting('transaction_isolation')<>'read committed' OR current_setting('transaction_read_only')<>'off' OR pg_is_in_recovery() THEN
  RAISE EXCEPTION 'floor requires writable primary READ COMMITTED' USING ERRCODE='22023'; END IF;
 PERFORM 1 FROM floor_core.service_heads h WHERE h.service_id=svc AND h.incarnation_id=inc FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'floor incarnation retired or unknown' USING ERRCODE='23514';END IF;
 IF NOT EXISTS(SELECT 1 FROM floor_core.principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid AND r.rolcanlogin
  WHERE p.login=SESSION_USER AND p.service_id=svc AND p.incarnation_id=inc AND p.checkpoint_id=cid AND p.enrollment_id=eid
  AND ((p.capability='writer' AND pg_has_role(SESSION_USER,'aprime_floor_writer','MEMBER')) OR
       (NOT writing AND p.capability='recovery' AND pg_has_role(SESSION_USER,'aprime_floor_recovery','MEMBER')))) THEN
  RAISE EXCEPTION 'floor LOGIN/OID/enrollment/capability denied' USING ERRCODE='42501';END IF;
END $$;

CREATE FUNCTION floor_core.restore_actor(svc UUID) RETURNS VOID LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 IF current_setting('transaction_isolation')<>'read committed' OR current_setting('transaction_read_only')<>'off' OR pg_is_in_recovery() THEN
  RAISE EXCEPTION 'restore requires writable primary READ COMMITTED' USING ERRCODE='22023';END IF;
 IF NOT EXISTS(SELECT 1 FROM floor_core.restore_principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid AND r.rolcanlogin
  WHERE p.login=SESSION_USER AND p.service_id=svc AND pg_has_role(SESSION_USER,'aprime_floor_restore','MEMBER')) THEN
  RAISE EXCEPTION 'restore LOGIN/OID/service denied' USING ERRCODE='42501';END IF;
END $$;
CREATE FUNCTION floor_core.fresh_login(svc UUID,inc UUID,who TEXT,cap TEXT) RETURNS OID LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE found_oid OID;
BEGIN
 SELECT r.oid INTO found_oid FROM pg_roles r WHERE r.rolname::TEXT=who AND r.rolcanlogin AND NOT r.rolsuper AND NOT r.rolcreatedb AND NOT r.rolcreaterole AND NOT r.rolreplication AND NOT r.rolbypassrls
 AND pg_has_role(r.oid,CASE cap WHEN 'writer' THEN 'aprime_floor_writer' ELSE 'aprime_floor_recovery' END,'MEMBER')
 AND NOT pg_has_role(r.oid,CASE cap WHEN 'writer' THEN 'aprime_floor_recovery' ELSE 'aprime_floor_writer' END,'MEMBER')
 AND NOT pg_has_role(r.oid,'aprime_floor_owner','MEMBER') AND NOT pg_has_role(r.oid,'aprime_floor_restore','MEMBER');
 IF found_oid IS NULL OR EXISTS(SELECT 1 FROM floor_core.principals p WHERE p.service_id=svc AND
   ((p.incarnation_id<>inc AND (p.login::TEXT=who OR p.role_oid=found_oid)) OR
    (p.incarnation_id=inc AND (p.login::TEXT=who OR p.role_oid=found_oid) AND p.capability<>cap))) THEN
  RAISE EXCEPTION 'fresh scoped runtime LOGIN/OID required' USING ERRCODE='23514';END IF;
 RETURN found_oid;
END $$;

-- Separate restore capability + owner-provisioned exact permit. SQL verifies
-- structural monotonicity; the tool verifies actual roots/external floors first.
CREATE FUNCTION floor_admin.reincarnate(blob BYTEA)
RETURNS TABLE(service_id TEXT,previous_incarnation_id TEXT,incarnation_id TEXT,plan_digest TEXT,enrollment_count BIGINT)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE doc JSONB;svc UUID;prior UUID;next_inc UUID;active UUID;total BIGINT;d TEXT;entry JSONB;cid UUID;eid UUID;n BIGINT;body BYTEA;
 old_row floor_core.history;head JSONB;writer_oid OID;reader_oid OID;
BEGIN
 IF blob IS NULL OR octet_length(blob) NOT BETWEEN 1 AND 2097152 THEN RAISE EXCEPTION 'bounded restore plan required' USING ERRCODE='23514';END IF;
 doc:=convert_from(blob,'UTF8')::JSONB;svc:=(doc->>'ServiceID')::UUID;prior:=(doc->>'PreviousIncarnationID')::UUID;next_inc:=(doc->>'NextIncarnationID')::UUID;d:='sha256:'||encode(sha256(blob),'hex');
 PERFORM floor_core.restore_actor(svc);
 SELECT h.incarnation_id INTO active FROM floor_core.service_heads h WHERE h.service_id=svc FOR UPDATE;
 IF active IS DISTINCT FROM prior OR prior=next_inc OR next_inc IS NULL OR EXISTS(SELECT 1 FROM floor_core.services s WHERE s.service_id=svc AND s.incarnation_id=next_inc) THEN
  RAISE EXCEPTION 'restore incarnation CAS or reuse denied' USING ERRCODE='23514';END IF;
 IF NOT EXISTS(SELECT 1 FROM floor_core.restore_permits p WHERE p.service_id=svc AND p.previous_incarnation_id=prior AND p.next_incarnation_id=next_inc AND p.plan_digest=d) THEN
  RAISE EXCEPTION 'exact independent restore permit required' USING ERRCODE='42501';END IF;
 IF doc->>'Version' IS DISTINCT FROM 'aprime-floor-recovery/v1' OR jsonb_typeof(doc->'Entries') IS DISTINCT FROM 'array' THEN RAISE EXCEPTION 'restore plan profile' USING ERRCODE='23514';END IF;
 total:=jsonb_array_length(doc->'Entries');
 IF total NOT BETWEEN 1 AND 16 OR total<>(SELECT count(*) FROM floor_core.enrollments e WHERE e.service_id=svc AND e.incarnation_id=prior)
 OR total<>(SELECT count(DISTINCT (e->'Floor'->>'CheckpointID',e->'Floor'->>'EnrollmentID')) FROM jsonb_array_elements(doc->'Entries') e) THEN
  RAISE EXCEPTION 'complete unique fixed enrollment set required' USING ERRCODE='23514';END IF;
 INSERT INTO floor_core.services VALUES(svc,next_inc);
 FOR entry IN SELECT value FROM jsonb_array_elements(doc->'Entries') LOOP
  cid:=(entry->'Floor'->>'CheckpointID')::UUID;eid:=(entry->'Floor'->>'EnrollmentID')::UUID;n:=(entry->'Floor'->>'Sequence')::BIGINT;body:=decode(entry->>'Body','base64');
  SELECT e.* INTO old_row FROM floor_core.heads h JOIN floor_core.history e ON e.service_id=h.service_id AND e.incarnation_id=h.incarnation_id AND e.checkpoint_id=h.checkpoint_id AND e.enrollment_id=h.enrollment_id AND e.sequence=h.sequence
  WHERE h.service_id=svc AND h.incarnation_id=prior AND h.checkpoint_id=cid AND h.enrollment_id=eid FOR UPDATE OF h;
  IF NOT FOUND OR n IS NULL OR n<old_row.sequence OR n>=9223372036854775807 OR body IS NULL OR octet_length(body) NOT BETWEEN 1 AND 65536
   OR entry->'Floor'->>'Digest' IS DISTINCT FROM 'sha256:'||encode(sha256(body),'hex') OR (n=old_row.sequence AND body IS DISTINCT FROM old_row.body) THEN
   RAISE EXCEPTION 'restore exact head/floor rollback or fork' USING ERRCODE='23514';END IF;
  head:=convert_from(body,'UTF8')::JSONB;
  IF head->>'CheckpointID' IS DISTINCT FROM cid::TEXT OR head->>'EnrollmentID' IS DISTINCT FROM eid::TEXT OR (head->>'Sequence')::BIGINT IS DISTINCT FROM n THEN
   RAISE EXCEPTION 'restore head identity' USING ERRCODE='23514';END IF;
  IF n>old_row.sequence THEN PERFORM floor_core.transition(old_row.body,body,cid,eid,n-1);END IF;
  writer_oid:=floor_core.fresh_login(svc,next_inc,entry->>'Writer','writer');reader_oid:=floor_core.fresh_login(svc,next_inc,entry->>'Recovery','recovery');
  IF writer_oid=reader_oid THEN RAISE EXCEPTION 'distinct restore capabilities required' USING ERRCODE='23514';END IF;
  INSERT INTO floor_core.enrollments VALUES(svc,next_inc,cid,eid);
  INSERT INTO floor_core.history VALUES(svc,next_inc,cid,eid,n,body,entry->'Floor'->>'Digest',clock_timestamp(),SESSION_USER,SESSION_USER::regrole::OID);
  INSERT INTO floor_core.heads VALUES(svc,next_inc,cid,eid,n);
  INSERT INTO floor_core.principals VALUES((entry->>'Writer')::NAME,writer_oid,svc,next_inc,cid,eid,'writer'),((entry->>'Recovery')::NAME,reader_oid,svc,next_inc,cid,eid,'recovery');
 END LOOP;
 INSERT INTO floor_core.cutovers VALUES(svc,prior,next_inc,d,total,clock_timestamp(),SESSION_USER,SESSION_USER::regrole::OID);
 UPDATE floor_core.service_heads h SET incarnation_id=next_inc WHERE h.service_id=svc;
 RETURN QUERY SELECT svc::TEXT,prior::TEXT,next_inc::TEXT,d,total;
END $$;

CREATE FUNCTION floor_admin.confirm(blob BYTEA)
RETURNS TABLE(service_id TEXT,previous_incarnation_id TEXT,incarnation_id TEXT,plan_digest TEXT,enrollment_count BIGINT)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE doc JSONB;svc UUID;prior UUID;next_inc UUID;d TEXT;
BEGIN
 IF blob IS NULL OR octet_length(blob) NOT BETWEEN 1 AND 2097152 THEN RAISE EXCEPTION 'bounded restore plan required' USING ERRCODE='23514';END IF;
 doc:=convert_from(blob,'UTF8')::JSONB;svc:=(doc->>'ServiceID')::UUID;prior:=(doc->>'PreviousIncarnationID')::UUID;next_inc:=(doc->>'NextIncarnationID')::UUID;d:='sha256:'||encode(sha256(blob),'hex');
 PERFORM floor_core.restore_actor(svc);
 RETURN QUERY SELECT c.service_id::TEXT,c.previous_incarnation_id::TEXT,c.incarnation_id::TEXT,c.plan_digest,c.enrollment_count FROM floor_core.cutovers c JOIN floor_core.service_heads h ON h.service_id=c.service_id AND h.incarnation_id=c.incarnation_id
 WHERE c.service_id=svc AND c.previous_incarnation_id=prior AND c.incarnation_id=next_inc AND c.plan_digest=d FOR SHARE OF h;
 IF NOT FOUND THEN RAISE EXCEPTION 'exact current cutover unconfirmed' USING ERRCODE='23514';END IF;
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA floor_core FROM PUBLIC;
REVOKE ALL ON FUNCTION floor_core.restore_actor(UUID),floor_core.fresh_login(UUID,UUID,TEXT,TEXT),floor_admin.reincarnate(BYTEA),floor_admin.confirm(BYTEA) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION floor_admin.reincarnate(BYTEA),floor_admin.confirm(BYTEA) TO aprime_floor_restore;
COMMENT ON TABLE floor_core.service_heads IS 'Current owner-provisioned incarnation. Runtime holds shared row lock to COMMIT; permitted cutover holds exclusive lock and retires old scope atomically. Backup restores require independent external pins.';
COMMENT ON TABLE floor_core.restore_principals IS 'Owner-enrolled actual restore LOGIN/OID and service capability. Runtime writer/recovery cannot restore or enroll; recreated LOGIN name does not inherit this authority.';
COMMENT ON TABLE floor_core.restore_permits IS 'Owner preauthorization of exact externally validated public plan digest, previous incarnation and fresh next incarnation. Restored state/candidate/restore credential cannot mint a permit.';
COMMENT ON TABLE floor_core.cutovers IS 'Immutable exact committed cutover receipt and actual operator LOGIN/OID. Confirmation is read-only and requires this incarnation still current; no CI permission.';
COMMENT ON FUNCTION floor_core.restore_actor(UUID) IS 'Private writable-primary/READ COMMITTED and scoped SESSION_USER/OID restore registry check. Caller labels and SET ROLE do not select authority.';
COMMENT ON FUNCTION floor_core.fresh_login(UUID,UUID,TEXT,TEXT) IS 'Private actual nonprivileged LOGIN/group check plus no prior service enrollment by name or OID and no cross-capability overlap in the new scope.';
COMMENT ON FUNCTION floor_core.actor(UUID,UUID,UUID,UUID,BOOLEAN) IS 'Private fresh primary/RC, current incarnation shared lock, actual LOGIN/OID/enrollment/group check. Every old-scope runtime path is fenced after cutover COMMIT.';
COMMENT ON FUNCTION floor_admin.reincarnate(BYTEA) IS 'Separate restore capability applies one exact owner-permitted plan under exclusive current-incarnation CAS: complete fixed set, forward exact heads, fresh scoped LOGIN/OIDs, immutable cutover and atomic pointer. Actual root crypto is required in the tool.';
COMMENT ON FUNCTION floor_admin.confirm(BYTEA) IS 'Separate read-only explicit reconciliation after uncertain cutover COMMIT. Requires exact plan digest/identity and current pointer under shared lock; no retry, write or reset.';
COMMIT;
