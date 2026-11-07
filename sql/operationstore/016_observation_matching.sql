-- Body retention + last-issued challenge ordering for nonterminal inspection.
-- Install on an owned/quiescent 015 store before any v1 collection challenges.
-- Existing collection proof/finalization and signature gates remain unchanged.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_api.read_signed_observation(uuid)') IS NULL OR
    to_regclass('pipeline_admission.dispatch_preparations') IS NULL THEN
  RAISE EXCEPTION 'observation matching requires 013-015' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM pipeline_audit.observation_requests WHERE observation_profile='deployment-read-v1' OR predicate_version='aprime-observation/v1') THEN
  RAISE EXCEPTION 'observation matching requires no existing collection challenges' USING ERRCODE='23514'; END IF;
END $$;
SET LOCAL ROLE pipeline_owner;
CREATE TABLE pipeline_admission.observation_rounds(
 request_id UUID PRIMARY KEY REFERENCES pipeline_audit.observation_requests,
 attempt_id UUID NOT NULL REFERENCES pipeline_core.effect_attempts,
 ordinal BIGINT NOT NULL CHECK(ordinal>0),UNIQUE(attempt_id,ordinal)
);
CREATE TABLE pipeline_admission.observation_bodies(
 verification_id UUID PRIMARY KEY REFERENCES pipeline_admission.signed_observations,
 response_bytes BYTEA NOT NULL CHECK(octet_length(response_bytes) BETWEEN 1 AND 1048576),
 response_digest TEXT NOT NULL CHECK(response_digest ~ '^sha256:[0-9a-f]{64}$'),
 CHECK(response_digest='sha256:'||encode(sha256(response_bytes),'hex'))
);
CREATE TRIGGER immutable_observation_rounds BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.observation_rounds
 FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();
CREATE TRIGGER immutable_observation_bodies BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.observation_bodies
 FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_admission.order_observation_request() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; aid UUID; next_round BIGINT;
BEGIN
 IF NEW.observation_profile<>'deployment-read-v1' AND NEW.predicate_version<>'aprime-observation/v1' THEN RETURN NEW; END IF;
 IF NEW.observation_profile<>'deployment-read-v1' OR NEW.predicate_version<>'aprime-observation/v1' THEN
  RAISE EXCEPTION 'inconsistent collection profile' USING ERRCODE='23514'; END IF;
 actor:=pipeline_admission.observation_actor('controller');
 SELECT a.attempt_id INTO aid FROM pipeline_core.effect_attempts a
 JOIN pipeline_core.effects e USING(effect_id)
 JOIN pipeline_admission.effects ae USING(effect_id)
 JOIN pipeline_admission.plans p ON p.plan_id=ae.plan_id
 WHERE a.attempt_id=NEW.attempt_id AND e.resource_id=NEW.resource_id AND p.scope_id=actor.scope_id
 AND a.state IN ('verifying','indeterminate')
 -- The INSERT already owns FK KEY SHARE on this Attempt. NO KEY UPDATE
 -- serializes ordinals without mutually upgrading those FK locks to UPDATE.
 FOR NO KEY UPDATE OF a;
 IF aid IS NULL THEN RAISE EXCEPTION 'collection round scope or phase denied' USING ERRCODE='23514'; END IF;
 SELECT coalesce(max(ordinal),0)+1 INTO next_round FROM pipeline_admission.observation_rounds WHERE attempt_id=aid;
 INSERT INTO pipeline_admission.observation_rounds VALUES(NEW.observation_request_id,aid,next_round);
 RETURN NEW;
END $$;
CREATE TRIGGER order_observation_request AFTER INSERT ON pipeline_audit.observation_requests
 FOR EACH ROW EXECUTE FUNCTION pipeline_admission.order_observation_request();

CREATE FUNCTION pipeline_api.submit_captured_observation(rid UUID,kid UUID,vid UUID,eid UUID,nonce TEXT,
 presence TEXT,uid TEXT,rv TEXT,body_digest TEXT,observed_at TIMESTAMPTZ,
 payload BYTEA,envelope BYTEA,signature_digest TEXT,response_bytes BYTEA)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE receipt JSONB;
BEGIN
 IF response_bytes IS NULL OR octet_length(response_bytes) NOT BETWEEN 1 AND 1048576 OR
    body_digest IS DISTINCT FROM 'sha256:'||encode(sha256(response_bytes),'hex') OR
    NOT EXISTS(SELECT 1 FROM pipeline_admission.observation_rounds WHERE request_id=rid) THEN
  RAISE EXCEPTION 'bounded captured response and round binding required' USING ERRCODE='23514'; END IF;
 receipt:=pipeline_api.submit_signed_observation(rid,kid,vid,eid,nonce,presence,uid,rv,body_digest,observed_at,payload,envelope,signature_digest);
 INSERT INTO pipeline_admission.observation_bodies VALUES(vid,response_bytes,body_digest);
 RETURN receipt;
END $$;

CREATE FUNCTION pipeline_api.read_current_observation(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; actual UUID;
 latest pipeline_admission.observation_rounds; vid UUID; body BYTEA; saved JSONB;
BEGIN
 actor:=pipeline_admission.observation_actor('controller');
 -- Shared lock excludes issuance's NO KEY UPDATE through this read.
 SELECT a.attempt_id INTO actual FROM pipeline_core.effect_attempts a
 JOIN pipeline_core.effects e USING(effect_id)
 JOIN pipeline_admission.effects ae USING(effect_id)
 JOIN pipeline_admission.plans p ON p.plan_id=ae.plan_id
 WHERE a.attempt_id=aid AND p.scope_id=actor.scope_id AND a.state IN ('verifying','indeterminate')
 FOR SHARE OF a;
 IF actual IS NULL THEN RAISE EXCEPTION 'current observation scope or phase denied' USING ERRCODE='23514'; END IF;
 SELECT * INTO latest FROM pipeline_admission.observation_rounds WHERE attempt_id=aid ORDER BY ordinal DESC LIMIT 1;
 IF NOT FOUND THEN RAISE EXCEPTION 'no issued observation round' USING ERRCODE='23514'; END IF;
 SELECT verification_id INTO vid FROM pipeline_audit.observation_request_answers WHERE observation_request_id=latest.request_id;
 IF vid IS NULL THEN RAISE EXCEPTION 'latest observation round unanswered' USING ERRCODE='23514'; END IF;
 SELECT response_bytes INTO body FROM pipeline_admission.observation_bodies WHERE verification_id=vid;
 IF body IS NULL THEN RAISE EXCEPTION 'latest observation round lacks captured response' USING ERRCODE='23514'; END IF;
 saved:=pipeline_api.read_signed_observation(vid);
 RETURN jsonb_build_object('round',latest.ordinal,'requestId',latest.request_id,'saved',saved,'responseBody',encode(body,'base64'));
END $$;

DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_catalog.pg_proc p
 JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname='order_observation_request') OR
 (n.nspname='pipeline_api' AND p.proname IN ('submit_captured_observation','read_current_observation')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass object_name FROM pg_catalog.pg_class c
 WHERE c.oid IN ('pipeline_admission.observation_rounds'::regclass,'pipeline_admission.observation_bodies'::regclass) LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.object_name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.submit_captured_observation(UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TIMESTAMPTZ,BYTEA,BYTEA,TEXT,BYTEA) TO pipeline_witness;
GRANT EXECUTE ON FUNCTION pipeline_api.read_current_observation(UUID) TO pipeline_controller;
COMMENT ON TABLE pipeline_admission.observation_rounds IS
'Immutable per-Attempt issuance ordinal assigned under its lock for the collection profile. Latest issued, including unanswered/invalid/body-less rounds, blocks all older candidates; no timestamp/RV ordering. This is not a terminal proof selection permission.';
COMMENT ON TABLE pipeline_admission.observation_bodies IS
'Immutable exact bounded Kubernetes response bytes, committed atomically with signed v1 observation. Hash matches the admitted summary; consumer must independently verify signature/hash/metadata. No runtime table ACL or terminal proof authority.';
COMMENT ON FUNCTION pipeline_admission.order_observation_request() IS
'Private scoped Controller LOGIN/OID trigger serializes new collection issuance under the Attempt lock. Reject foreign resources/scopes/phases and assign one next ordinal; failure rolls back request and nonce. No historical round backfill.';
COMMENT ON FUNCTION pipeline_api.submit_captured_observation(UUID,UUID,UUID,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,TIMESTAMPTZ,BYTEA,BYTEA,TEXT,BYTEA) IS
'Witness-only existing nonce/key/scope admission plus exact response bytes in one transaction. Reject missing/foreign body hash or round. SQL metadata is not signature verification; uncertain commit grants no retry or terminal verdict.';
COMMENT ON FUNCTION pipeline_api.read_current_observation(UUID) IS
'Scoped Controller coherent read under the Attempt shared lock. Return only latest issued collection answer/body; unanswered or body-less latest refuses with no older fallback. Runtime re-verifies exact signature/context/receipt freshness. Result may be superseded after read; no finalization or mutation permission.';
COMMIT;
