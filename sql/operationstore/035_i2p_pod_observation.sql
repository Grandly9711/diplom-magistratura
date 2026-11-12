-- Pin the independent Observe session for a qualified I2P Pod request.
-- Existing Tor rows keep their original session and digest format.
BEGIN;
SET LOCAL ROLE pipeline_owner;

ALTER TABLE pipeline_admission.tor_pod_observation_pins RENAME TO overlay_pod_observation_pins;
ALTER TABLE pipeline_admission.overlay_pod_observation_pins
 ADD COLUMN transport_profile TEXT NOT NULL DEFAULT 'tor_exit_tls'
 CHECK(transport_profile IN ('tor_exit_tls','i2p_destination_tls'));
ALTER TABLE pipeline_admission.overlay_pod_observation_pins
 ALTER COLUMN transport_profile DROP DEFAULT;

-- The same private projection runs for claim, charge, submit and terminal
-- proof reads. Current session authority is required until the answer.
CREATE OR REPLACE FUNCTION pipeline_admission.pod_observation_route(req pipeline_admission.pod_requests, aid UUID,
 admitted pipeline_admission.plans, wanted TEXT) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE profile TEXT; dispatch JSONB; endpoint TEXT;
 pin pipeline_admission.overlay_pod_observation_pins; grant_row pipeline_admission.session_grants;
 observed pipeline_core.kube_sessions; expires TIMESTAMPTZ;
BEGIN
 SELECT i.transport INTO profile FROM pipeline_admission.intents i
 WHERE i.intent_id=admitted.intent_id AND i.revision=admitted.revision AND i.scope_id=admitted.scope_id;
 SELECT * INTO pin FROM pipeline_admission.overlay_pod_observation_pins WHERE request_id=req.request_id;
 IF profile='direct_mtls' AND NOT FOUND THEN RETURN NULL; END IF;
 IF NOT FOUND OR profile IS DISTINCT FROM pin.transport_profile THEN
  RAISE EXCEPTION 'Pod Observe profile or session pin denied' USING ERRCODE='23514'; END IF;

 SELECT p.binding#>'{command,Session}' INTO dispatch FROM pipeline_admission.dispatch_preparations p
 JOIN pipeline_admission.dispatch_markers m USING(attempt_id) WHERE p.attempt_id=aid;
 endpoint:=dispatch->>'EndpointDigest';
 IF dispatch->>'Profile' IS DISTINCT FROM profile OR endpoint IS NULL OR endpoint !~ '^sha256:[0-9a-f]{64}$' OR
  dispatch->>'ID' IS NULL OR dispatch->>'ID'=pin.session_id::TEXT OR
  dispatch->>'CredentialDigest' IS NULL OR dispatch->>'CredentialDigest'=pin.credential_digest THEN
  RAISE EXCEPTION 'Pod Observe must use the dispatched overlay route and a separate credential' USING ERRCODE='23514'; END IF;

 SELECT * INTO grant_row FROM pipeline_admission.session_grants WHERE session_id=pin.session_id;
 IF NOT FOUND OR grant_row.purpose<>'observer' OR
  ROW(grant_row.intent_id,grant_row.revision,grant_row.scope_id) IS DISTINCT FROM ROW(admitted.intent_id,admitted.revision,admitted.scope_id) THEN
  RAISE EXCEPTION 'Pod Observe grant scope or purpose denied' USING ERRCODE='42501'; END IF;
 IF req.state<>'answered' THEN
  observed:=pipeline_admission.check_session(pin.session_id,admitted.intent_id,admitted.revision,'observe');
  PERFORM 1 FROM pipeline_admission.pod_principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
  WHERE p.login=grant_row.beneficiary AND p.role_oid=grant_row.beneficiary_oid AND p.scope_id=admitted.scope_id
   AND p.purpose='witness' AND p.witness_key_id=req.witness_key_id AND r.rolcanlogin
   AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
   AND pg_has_role(r.oid,'pipeline_pod_witness','MEMBER')
   AND (wanted IS DISTINCT FROM 'witness' OR p.login=SESSION_USER)
  FOR SHARE OF p;
  IF NOT FOUND THEN RAISE EXCEPTION 'Pod Observe beneficiary LOGIN/OID/key denied' USING ERRCODE='42501'; END IF;
  SELECT expires_at INTO expires FROM pipeline_audit.observation_requests WHERE observation_request_id=req.request_id;
  IF observed.valid_until IS NULL OR expires IS NULL OR observed.valid_until<expires THEN
   RAISE EXCEPTION 'Pod Observe grant must cover the challenge' USING ERRCODE='23514'; END IF;
 ELSE
  SELECT * INTO observed FROM pipeline_core.kube_sessions WHERE kube_session_id=pin.session_id;
 END IF;
 IF observed.capability IS DISTINCT FROM 'observe' OR observed.kubeconfig_digest IS DISTINCT FROM
  'sha256:'||encode(sha256(convert_to((CASE profile
    WHEN 'tor_exit_tls' THEN 'aprime/tor-observe-session/v1'
    WHEN 'i2p_destination_tls' THEN 'aprime/i2p-observe-session/v1'
   END)||chr(10)||endpoint||chr(10)||pin.credential_digest,'UTF8')),'hex') THEN
  RAISE EXCEPTION 'Pod Observe route or credential differs from issued grant' USING ERRCODE='23514'; END IF;
 RETURN jsonb_build_object('EndpointDigest',endpoint,'ObserveSession',jsonb_build_object(
  'ID',pin.session_id,'Digest',observed.session_digest,'CredentialDigest',pin.credential_digest));
END $$;

CREATE FUNCTION pipeline_admission.issue_overlay_pod_observation(rid UUID,aid UUID,resource UUID,kid UUID,ttl BIGINT,
 sid UUID,credential TEXT,profile TEXT) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 PERFORM pipeline_admission.pod_actor('controller');
 IF ttl IS NULL OR ttl NOT BETWEEN 1 AND 60000 OR sid IS NULL OR credential IS NULL OR credential !~ '^sha256:[0-9a-f]{64}$' THEN
  RAISE EXCEPTION 'bounded overlay Pod challenge and Observe pin required' USING ERRCODE='22023'; END IF;
 PERFORM pipeline_api.issue_observation_request(rid,aid,resource,'deployment-read-v1','aprime-observation/v1',ttl);
 INSERT INTO pipeline_admission.pod_requests VALUES(rid,kid,'issued',0,NULL,NULL);
 INSERT INTO pipeline_admission.overlay_pod_observation_pins(request_id,session_id,credential_digest,transport_profile)
  VALUES(rid,sid,credential,profile);
 -- A rejected context rolls back the round and both registrations together.
 RETURN pipeline_admission.pod_context(rid,'controller');
END $$;

CREATE OR REPLACE FUNCTION pipeline_api.issue_tor_pod_observation(rid UUID,aid UUID,resource UUID,kid UUID,ttl BIGINT,
 sid UUID,credential TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 RETURN pipeline_admission.issue_overlay_pod_observation(rid,aid,resource,kid,ttl,sid,credential,'tor_exit_tls');
END $$;

CREATE FUNCTION pipeline_api.issue_i2p_pod_observation(rid UUID,aid UUID,resource UUID,kid UUID,ttl BIGINT,
 sid UUID,credential TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 RETURN pipeline_admission.issue_overlay_pod_observation(rid,aid,resource,kid,ttl,sid,credential,'i2p_destination_tls');
END $$;

-- Remove inherited EXECUTE from both new functions. Existing functions and
-- the renamed table retain their original ACLs.
DO $$
DECLARE obj RECORD; acl RECORD;
BEGIN
 FOR obj IN SELECT oid,oid::regprocedure AS signature FROM pg_proc WHERE oid IN (
  'pipeline_admission.issue_overlay_pod_observation(uuid,uuid,uuid,uuid,bigint,uuid,text,text)'::regprocedure,
  'pipeline_api.issue_i2p_pod_observation(uuid,uuid,uuid,uuid,bigint,uuid,text)'::regprocedure
 ) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p
   CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
   WHERE p.oid=obj.oid AND a.grantee<>p.proowner
  LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,
    CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.issue_i2p_pod_observation(UUID,UUID,UUID,UUID,BIGINT,UUID,TEXT) TO pipeline_pod_controller;

COMMENT ON TABLE pipeline_admission.overlay_pod_observation_pins IS
 'Immutable Tor/I2P request-to-Observe grant and DER credential digest. Each separately issued grant may serve one challenge.';
COMMENT ON FUNCTION pipeline_admission.issue_overlay_pod_observation(UUID,UUID,UUID,UUID,BIGINT,UUID,TEXT,TEXT) IS
 'Private owner helper for the typed Tor and I2P issuer APIs. The locked context verifies profile, route and active Observe authority before accepting the new round.';
COMMENT ON FUNCTION pipeline_api.issue_i2p_pod_observation(UUID,UUID,UUID,UUID,BIGINT,UUID,TEXT) IS
 'Scoped Pod Controller issues one post-dispatch I2P round with its independently issued Observe grant. A foreign route, credential or session rolls back issuance.';
COMMIT;
