-- Standalone owned/quiescent floor authority, NOT an operation-store migration.
-- Install in a separate primary/storage boundary. Runtime cannot enroll/reset.
BEGIN;
CREATE ROLE aprime_floor_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE aprime_floor_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE aprime_floor_recovery NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA floor_core AUTHORIZATION aprime_floor_owner;
CREATE SCHEMA floor_api AUTHORIZATION aprime_floor_owner;
REVOKE ALL ON SCHEMA floor_core,floor_api FROM PUBLIC;
GRANT USAGE ON SCHEMA floor_api TO aprime_floor_writer,aprime_floor_recovery;
SET LOCAL ROLE aprime_floor_owner;

CREATE TABLE floor_core.services(service_id UUID NOT NULL,incarnation_id UUID NOT NULL,PRIMARY KEY(service_id,incarnation_id));
CREATE TABLE floor_core.enrollments(service_id UUID NOT NULL,incarnation_id UUID NOT NULL,checkpoint_id UUID NOT NULL,enrollment_id UUID NOT NULL,
 PRIMARY KEY(service_id,incarnation_id,checkpoint_id,enrollment_id),FOREIGN KEY(service_id,incarnation_id) REFERENCES floor_core.services);
CREATE TABLE floor_core.principals(login NAME NOT NULL,role_oid OID NOT NULL,service_id UUID NOT NULL,incarnation_id UUID NOT NULL,checkpoint_id UUID NOT NULL,enrollment_id UUID NOT NULL,
 capability TEXT NOT NULL CHECK(capability IN ('writer','recovery')),PRIMARY KEY(login,service_id,incarnation_id,checkpoint_id,enrollment_id),
 FOREIGN KEY(service_id,incarnation_id,checkpoint_id,enrollment_id) REFERENCES floor_core.enrollments);
CREATE TABLE floor_core.history(service_id UUID NOT NULL,incarnation_id UUID NOT NULL,checkpoint_id UUID NOT NULL,enrollment_id UUID NOT NULL,
 sequence BIGINT NOT NULL CHECK(sequence>0),body BYTEA NOT NULL CHECK(octet_length(body) BETWEEN 1 AND 65536),
 digest TEXT NOT NULL CHECK(digest='sha256:'||encode(sha256(body),'hex')),recorded_at TIMESTAMPTZ NOT NULL,actor NAME NOT NULL,actor_oid OID NOT NULL,
 PRIMARY KEY(service_id,incarnation_id,checkpoint_id,enrollment_id,sequence),FOREIGN KEY(service_id,incarnation_id,checkpoint_id,enrollment_id) REFERENCES floor_core.enrollments);
CREATE TABLE floor_core.heads(service_id UUID NOT NULL,incarnation_id UUID NOT NULL,checkpoint_id UUID NOT NULL,enrollment_id UUID NOT NULL,sequence BIGINT NOT NULL,
 PRIMARY KEY(service_id,incarnation_id,checkpoint_id,enrollment_id),
 FOREIGN KEY(service_id,incarnation_id,checkpoint_id,enrollment_id,sequence) REFERENCES floor_core.history);

CREATE FUNCTION floor_core.immutable() RETURNS TRIGGER LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 RAISE EXCEPTION 'floor enrollment/history is immutable' USING ERRCODE='23514'; END $$;
DO $$ DECLARE t TEXT; BEGIN FOREACH t IN ARRAY ARRAY['services','enrollments','principals','history'] LOOP
 EXECUTE format('CREATE TRIGGER immutable_floor BEFORE UPDATE OR DELETE OR TRUNCATE ON floor_core.%I FOR EACH STATEMENT EXECUTE FUNCTION floor_core.immutable()',t);
END LOOP; END $$;

CREATE FUNCTION floor_core.actor(svc UUID,inc UUID,cid UUID,eid UUID,writing BOOLEAN) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 IF current_setting('transaction_isolation')<>'read committed' OR current_setting('transaction_read_only')<>'off' OR pg_is_in_recovery() THEN
  RAISE EXCEPTION 'floor requires writable primary READ COMMITTED' USING ERRCODE='22023'; END IF;
 IF NOT EXISTS(SELECT 1 FROM floor_core.principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid AND r.rolcanlogin
  WHERE p.login=SESSION_USER AND p.service_id=svc AND p.incarnation_id=inc AND p.checkpoint_id=cid AND p.enrollment_id=eid
  AND ((p.capability='writer' AND pg_has_role(SESSION_USER,'aprime_floor_writer','MEMBER')) OR
       (NOT writing AND p.capability='recovery' AND pg_has_role(SESSION_USER,'aprime_floor_recovery','MEMBER')))) THEN
  RAISE EXCEPTION 'floor LOGIN/OID/enrollment/capability denied' USING ERRCODE='42501'; END IF;
END $$;

CREATE FUNCTION floor_core.state(doc JSONB,field TEXT) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE env BYTEA; frame JSONB; payload BYTEA; state JSONB;
BEGIN
 IF jsonb_typeof(doc->field) IS DISTINCT FROM 'string' THEN RAISE EXCEPTION 'floor envelope required' USING ERRCODE='23514'; END IF;
 env:=decode(doc->>field,'base64');IF octet_length(env) NOT BETWEEN 1 AND 16384 THEN RAISE EXCEPTION 'floor envelope bounds' USING ERRCODE='23514'; END IF;
 frame:=convert_from(env,'UTF8')::JSONB;
 IF frame->>'payloadType' IS DISTINCT FROM 'application/vnd.aprime.offline-trust-state.v1+json' THEN RAISE EXCEPTION 'floor state type' USING ERRCODE='23514'; END IF;
 payload:=decode(frame->>'payload','base64');IF payload IS NULL OR octet_length(payload) NOT BETWEEN 1 AND 8192 THEN RAISE EXCEPTION 'floor state bounds' USING ERRCODE='23514'; END IF;
 state:=convert_from(payload,'UTF8')::JSONB;
 IF state->>'version' IS DISTINCT FROM 'aprime-offline-trust-state/v1' OR state->>'status' IS NULL OR state->>'status' NOT IN ('active','suspected','revoked')
 OR coalesce((state->>'revision')::BIGINT,0)<1 OR coalesce((state->>'epoch')::BIGINT,0)<1 THEN RAISE EXCEPTION 'floor state shape' USING ERRCODE='23514'; END IF;
 RETURN state;
END $$;

CREATE FUNCTION floor_core.transition(old_blob BYTEA,new_blob BYTEA,cid UUID,eid UUID,n BIGINT) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE previous JSONB; next_doc JSONB; field TEXT; old_state JSONB; new_state JSONB; old_rank INTEGER; new_rank INTEGER; at TIMESTAMPTZ;
BEGIN
 previous:=convert_from(old_blob,'UTF8')::JSONB;next_doc:=convert_from(new_blob,'UTF8')::JSONB;at:=(next_doc->>'CheckedAt')::TIMESTAMPTZ;
 IF next_doc->>'Version' IS DISTINCT FROM 'aprime-consumer-checkpoint/v1' OR next_doc->>'CheckpointID' IS DISTINCT FROM cid::TEXT OR next_doc->>'EnrollmentID' IS DISTINCT FROM eid::TEXT
 OR (next_doc->>'Sequence')::BIGINT IS DISTINCT FROM n+1 OR at IS NULL OR at<(previous->>'CheckedAt')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'floor head transition denied' USING ERRCODE='23514'; END IF;
 FOREACH field IN ARRAY ARRAY['OutcomeEnvelope','WitnessEnvelope'] LOOP
  old_state:=floor_core.state(previous,field);new_state:=floor_core.state(next_doc,field);
  IF (old_state-ARRAY['epoch','revision','status','issuedAt','notBefore','notAfter']) IS DISTINCT FROM (new_state-ARRAY['epoch','revision','status','issuedAt','notBefore','notAfter'])
   OR (new_state->>'epoch')::BIGINT<(old_state->>'epoch')::BIGINT OR (new_state->>'revision')::BIGINT<(old_state->>'revision')::BIGINT THEN
   RAISE EXCEPTION 'floor stream identity/epoch/revision rollback' USING ERRCODE='23514'; END IF;
  old_rank:=CASE old_state->>'status' WHEN 'active' THEN 0 WHEN 'suspected' THEN 1 ELSE 2 END;
  new_rank:=CASE new_state->>'status' WHEN 'active' THEN 0 WHEN 'suspected' THEN 1 ELSE 2 END;
  IF new_rank<old_rank THEN RAISE EXCEPTION 'floor deny cannot be weakened' USING ERRCODE='23514'; END IF;
  IF (new_state->>'revision')::BIGINT=(old_state->>'revision')::BIGINT AND decode(next_doc->>field,'base64') IS DISTINCT FROM decode(previous->>field,'base64') THEN
   RAISE EXCEPTION 'floor equal revision fork' USING ERRCODE='23514'; END IF;
  IF new_state->>'status'='active' AND decode(next_doc->>field,'base64') IS DISTINCT FROM decode(previous->>field,'base64') THEN
   RAISE EXCEPTION 'floor active refresh unsupported' USING ERRCODE='23514'; END IF;
  IF (new_state->>'issuedAt')::TIMESTAMPTZ IS NULL OR (new_state->>'issuedAt')::TIMESTAMPTZ>at THEN RAISE EXCEPTION 'floor future state' USING ERRCODE='23514'; END IF;
  IF new_state->>'status'<>'active' AND ((new_state->>'notBefore')::TIMESTAMPTZ IS DISTINCT FROM (new_state->>'issuedAt')::TIMESTAMPTZ
    OR (new_state->>'notAfter')::TIMESTAMPTZ IS DISTINCT FROM (new_state->>'issuedAt')::TIMESTAMPTZ+interval '30 seconds'
    OR (field='OutcomeEnvelope' AND new_state->>'status'<>'revoked')) THEN RAISE EXCEPTION 'floor deny profile' USING ERRCODE='23514'; END IF;
 END LOOP;
END $$;

CREATE FUNCTION floor_api.read_head(svc UUID,inc UUID,cid UUID,eid UUID)
RETURNS TABLE(service_id TEXT,incarnation_id TEXT,checkpoint_id TEXT,enrollment_id TEXT,sequence BIGINT,digest TEXT,body BYTEA)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 PERFORM floor_core.actor(svc,inc,cid,eid,FALSE);
 RETURN QUERY SELECT e.service_id::TEXT,e.incarnation_id::TEXT,e.checkpoint_id::TEXT,e.enrollment_id::TEXT,e.sequence,e.digest,e.body
 FROM floor_core.heads h JOIN floor_core.history e ON e.service_id=h.service_id AND e.incarnation_id=h.incarnation_id AND e.checkpoint_id=h.checkpoint_id AND e.enrollment_id=h.enrollment_id AND e.sequence=h.sequence
 WHERE h.service_id=svc AND h.incarnation_id=inc AND h.checkpoint_id=cid AND h.enrollment_id=eid FOR SHARE OF h;
 IF NOT FOUND THEN RAISE EXCEPTION 'floor enrollment unavailable' USING ERRCODE='23514'; END IF;
END $$;

CREATE FUNCTION floor_api.recover_head(svc UUID,inc UUID,cid UUID,eid UUID)
RETURNS TABLE(service_id TEXT,incarnation_id TEXT,checkpoint_id TEXT,enrollment_id TEXT,sequence BIGINT,digest TEXT,body BYTEA)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 PERFORM floor_core.actor(svc,inc,cid,eid,FALSE);
 IF NOT EXISTS(SELECT 1 FROM floor_core.principals p WHERE p.login=SESSION_USER AND p.role_oid=SESSION_USER::regrole::OID
 AND p.service_id=svc AND p.incarnation_id=inc AND p.checkpoint_id=cid AND p.enrollment_id=eid AND p.capability='recovery') THEN
  RAISE EXCEPTION 'independent recovery capability required' USING ERRCODE='42501'; END IF;
 RETURN QUERY SELECT * FROM floor_api.read_head(svc,inc,cid,eid);
END $$;

CREATE FUNCTION floor_api.advance_head(svc UUID,inc UUID,cid UUID,eid UUID,expected BIGINT,previous_digest TEXT,blob BYTEA,blob_digest TEXT)
RETURNS TABLE(service_id TEXT,incarnation_id TEXT,checkpoint_id TEXT,enrollment_id TEXT,sequence BIGINT,digest TEXT,body BYTEA)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE old_row floor_core.history;
BEGIN
 PERFORM floor_core.actor(svc,inc,cid,eid,TRUE);
 SELECT e.* INTO old_row FROM floor_core.heads h JOIN floor_core.history e ON e.service_id=h.service_id AND e.incarnation_id=h.incarnation_id AND e.checkpoint_id=h.checkpoint_id AND e.enrollment_id=h.enrollment_id AND e.sequence=h.sequence
 WHERE h.service_id=svc AND h.incarnation_id=inc AND h.checkpoint_id=cid AND h.enrollment_id=eid FOR UPDATE OF h;
 IF NOT FOUND OR old_row.sequence IS DISTINCT FROM expected OR old_row.digest IS DISTINCT FROM previous_digest THEN RAISE EXCEPTION 'floor CAS conflict' USING ERRCODE='23514'; END IF;
 IF blob IS NULL OR octet_length(blob) NOT BETWEEN 1 AND 65536 OR blob_digest IS DISTINCT FROM 'sha256:'||encode(sha256(blob),'hex') OR expected>=9223372036854775806 THEN
  RAISE EXCEPTION 'floor bounded exact next head required' USING ERRCODE='23514'; END IF;
 PERFORM floor_core.transition(old_row.body,blob,cid,eid,expected);
 INSERT INTO floor_core.history VALUES(svc,inc,cid,eid,expected+1,blob,blob_digest,clock_timestamp(),SESSION_USER,SESSION_USER::regrole::OID);
 UPDATE floor_core.heads h SET sequence=expected+1 WHERE h.service_id=svc AND h.incarnation_id=inc AND h.checkpoint_id=cid AND h.enrollment_id=eid;
 RETURN QUERY SELECT * FROM floor_api.read_head(svc,inc,cid,eid);
END $$;

REVOKE ALL ON ALL TABLES IN SCHEMA floor_core FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA floor_core,floor_api FROM PUBLIC;
GRANT EXECUTE ON FUNCTION floor_api.read_head(UUID,UUID,UUID,UUID) TO aprime_floor_writer;
GRANT EXECUTE ON FUNCTION floor_api.recover_head(UUID,UUID,UUID,UUID) TO aprime_floor_recovery;
GRANT EXECUTE ON FUNCTION floor_api.advance_head(UUID,UUID,UUID,UUID,BIGINT,TEXT,BYTEA,TEXT) TO aprime_floor_writer;
COMMENT ON TABLE floor_core.services IS 'Independent owner-provisioned service/incarnation identity, outside consumer restore boundary. Runtime cannot reset identity; authority restore fencing remains a separate operator protocol.';
COMMENT ON TABLE floor_core.enrollments IS 'Immutable owner enrollment per consumer checkpoint/generation. No runtime enrollment, delete, requalification or reset API.';
COMMENT ON TABLE floor_core.principals IS 'Actual LOGIN/OID/enrollment-scoped writer or read-only recovery capability. Names, SET ROLE and caller labels cannot transfer enrollment.';
COMMENT ON TABLE floor_core.history IS 'Append-only exact public heads plus SHA-256, sequence and actual actor. SQL metadata is not root signature assurance; consumer verifies crypto at every use/recovery.';
COMMENT ON TABLE floor_core.heads IS 'Current authoritative primary pointer; CAS and history update atomically. Consumer must freshly read and match exactly, not treat an older floor as permission.';
COMMENT ON FUNCTION floor_core.immutable() IS 'Rejects update/delete/truncate of enrolled authority/history data; owner installs on an owned quiescent database.';
COMMENT ON FUNCTION floor_core.actor(UUID,UUID,UUID,UUID,BOOLEAN) IS 'Private primary/RC and actual SESSION_USER/OID/scope/group check; reader cannot advance. No GUC selects identity.';
COMMENT ON FUNCTION floor_core.state(JSONB,TEXT) IS 'Private bounded envelope/payload structural projection only. Verifies no signature; canonical/actual crypto remains required by Go.';
COMMENT ON FUNCTION floor_core.transition(BYTEA,BYTEA,UUID,UUID,BIGINT) IS 'Private metadata defense against sequence/time/stream/epoch/revision/status rollback and active refresh. Forged root bytes can deny availability but never replace consumer crypto.';
COMMENT ON FUNCTION floor_api.read_head(UUID,UUID,UUID,UUID) IS 'Fresh scoped read on a writable RC primary, with exact service/incarnation/enrollment and public body. Confirmed COMMIT required before consumer output.';
COMMENT ON FUNCTION floor_api.recover_head(UUID,UUID,UUID,UUID) IS 'Separate read-only recovery LOGIN/OID/enrollment capability; writer cannot invoke recovery. Only public bytes, no CAS or authority reset.';
COMMENT ON FUNCTION floor_api.advance_head(UUID,UUID,UUID,UUID,BIGINT,TEXT,BYTEA,TEXT) IS 'Scoped writer CAS under head lock, immutable history+pointer atomically. Remote commit precedes local fsync; lost COMMIT gives no result and requires read-only recovery.';
COMMIT;
