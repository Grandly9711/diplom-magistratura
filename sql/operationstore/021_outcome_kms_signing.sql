-- Marker-backed, budgeted outcome KMS signing after 020. Owned/quiescent install
-- only. Historical payloads and migrations remain unchanged; no Kube effect or
-- trusted external outcome follows from SQL labels without real envelope crypto.
BEGIN;
DO $$ BEGIN IF to_regprocedure('pipeline_api.read_frozen_outcome(uuid)') IS NULL THEN
 RAISE EXCEPTION 'outcome signing requires 020' USING ERRCODE='23514'; END IF; END $$;
CREATE ROLE pipeline_outcome_signer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_outcome_signer;
SET LOCAL ROLE pipeline_owner;
CREATE TABLE pipeline_admission.outcome_signing_budgets(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.frozen_outcome_payloads,
 rounds_limit BIGINT NOT NULL CHECK(rounds_limit BETWEEN 1 AND 16),rounds_used BIGINT NOT NULL DEFAULT 0 CHECK(rounds_used BETWEEN 0 AND rounds_limit),
 funded_at TIMESTAMPTZ NOT NULL,funded_by NAME NOT NULL,funded_role_oid OID NOT NULL
);
CREATE TABLE pipeline_admission.outcome_signing_rounds(
 command_id UUID PRIMARY KEY,attempt_id UUID NOT NULL REFERENCES pipeline_admission.outcome_signing_budgets,
 ordinal BIGINT NOT NULL CHECK(ordinal>0),payload_digest TEXT NOT NULL,signing_input_digest TEXT NOT NULL,
 authority_id UUID NOT NULL,authority_revision BIGINT NOT NULL,authority_epoch BIGINT NOT NULL,
 possible_contacts INTEGER NOT NULL CHECK(possible_contacts=2),state TEXT NOT NULL CHECK(state='may_have_contacted_kms'),
 marked_at TIMESTAMPTZ NOT NULL,marked_by NAME NOT NULL,marked_role_oid OID NOT NULL,
 UNIQUE(attempt_id,ordinal),FOREIGN KEY(authority_id,authority_revision) REFERENCES pipeline_admission.outcome_authority_events
);
CREATE TABLE pipeline_admission.outcome_attestations(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.frozen_outcome_payloads,command_id UUID NOT NULL UNIQUE REFERENCES pipeline_admission.outcome_signing_rounds,
 payload_digest TEXT NOT NULL,envelope BYTEA NOT NULL CHECK(octet_length(envelope) BETWEEN 1 AND 2097152),
 envelope_digest TEXT NOT NULL CHECK(envelope_digest='sha256:'||encode(sha256(envelope),'hex')),
 accepted_at TIMESTAMPTZ NOT NULL,accepted_by NAME NOT NULL,accepted_role_oid OID NOT NULL
);
CREATE TABLE pipeline_admission.outcome_attestation_events(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.outcome_attestations,command_id UUID NOT NULL,envelope_digest TEXT NOT NULL,
 recorded_at TIMESTAMPTZ NOT NULL,recorded_by NAME NOT NULL,recorded_role_oid OID NOT NULL
);
DO $$ DECLARE t TEXT; BEGIN FOREACH t IN ARRAY ARRAY['outcome_signing_rounds','outcome_attestations','outcome_attestation_events'] LOOP
 EXECUTE format('CREATE TRIGGER immutable_outcome_signing BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.%I FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row()',t);
END LOOP; END $$;

CREATE FUNCTION pipeline_api.fund_outcome_signing(aid UUID,rounds BIGINT) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.outcome_security_principals; scope UUID; old BIGINT;
BEGIN
 SELECT p.* INTO actor FROM pipeline_admission.outcome_security_principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
 WHERE p.login=SESSION_USER AND pg_has_role(SESSION_USER,'pipeline_outcome_security','MEMBER') FOR SHARE OF p;
 IF NOT FOUND THEN RAISE EXCEPTION 'outcome budget SecurityOperator denied' USING ERRCODE='42501'; END IF;
 SELECT p.scope_id INTO scope FROM pipeline_admission.frozen_outcome_payloads f JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id) WHERE f.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF scope IS NULL OR rounds IS NULL OR rounds NOT BETWEEN 1 AND 16 THEN RAISE EXCEPTION 'outcome budget scope or bounds denied' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM pipeline_admission.scopes WHERE scope_id=scope FOR UPDATE;
 SELECT rounds_limit INTO old FROM pipeline_admission.outcome_signing_budgets WHERE attempt_id=aid;
 IF FOUND THEN IF old<>rounds THEN RAISE EXCEPTION 'outcome signing budget cannot be reset' USING ERRCODE='23514'; END IF; RETURN; END IF;
 INSERT INTO pipeline_admission.outcome_signing_budgets VALUES(aid,rounds,0,clock_timestamp(),SESSION_USER,actor.role_oid);
END $$;

CREATE FUNCTION pipeline_admission.outcome_signing_context(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE live JSONB; aid UUID; budget pipeline_admission.outcome_signing_budgets; saved BYTEA;
BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_outcome_signer','MEMBER') THEN RAISE EXCEPTION 'outcome signer capability denied' USING ERRCODE='42501'; END IF;
 live:=pipeline_admission.outcome_freeze_context(fid,auth);aid:=(live#>>'{proof,completion,Binding,AttemptID}')::UUID;
 SELECT * INTO budget FROM pipeline_admission.outcome_signing_budgets WHERE attempt_id=aid FOR UPDATE;
 IF NOT FOUND OR budget.rounds_used IS DISTINCT FROM (SELECT count(*) FROM pipeline_admission.outcome_signing_rounds WHERE attempt_id=aid) THEN
  RAISE EXCEPTION 'outcome signing budget ledger unavailable' USING ERRCODE='23514'; END IF;
 SELECT envelope INTO saved FROM pipeline_admission.outcome_attestations WHERE attempt_id=aid;
 RETURN jsonb_build_object('context',live,'frozen',pipeline_api.read_frozen_outcome(aid),'envelope',encode(coalesce(saved,''::BYTEA),'base64'),
  'roundsUsed',budget.rounds_used,'roundsLimit',budget.rounds_limit);
END $$;
CREATE FUNCTION pipeline_api.load_outcome_signing(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN RETURN pipeline_admission.outcome_signing_context(fid,auth); END $$;

CREATE FUNCTION pipeline_api.begin_outcome_signature(fid UUID,cid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; aid UUID; f pipeline_admission.frozen_outcome_payloads; actor pipeline_admission.observation_principals; n BIGINT;
BEGIN
 info:=pipeline_admission.outcome_signing_context(fid,auth);aid:=(info#>>'{frozen,AttemptID}')::UUID;
 IF info->>'envelope'<>'' THEN RETURN jsonb_build_object('New',FALSE,'CommandID',cid,'Envelope',info->>'envelope'); END IF;
 IF cid IS NULL OR EXISTS(SELECT 1 FROM pipeline_admission.outcome_signing_rounds WHERE command_id=cid) THEN
  RAISE EXCEPTION 'outcome signing marker already used or absent' USING ERRCODE='23514'; END IF;
 IF (info->>'roundsUsed')::BIGINT >= (info->>'roundsLimit')::BIGINT THEN RAISE EXCEPTION 'outcome KMS contact budget exhausted' USING ERRCODE='23514'; END IF;
 SELECT * INTO f FROM pipeline_admission.frozen_outcome_payloads WHERE attempt_id=aid;
 actor:=pipeline_admission.observation_actor('controller');n:=(info->>'roundsUsed')::BIGINT+1;
 INSERT INTO pipeline_admission.outcome_signing_rounds VALUES(cid,aid,n,f.payload_digest,f.signing_input_digest,f.authority_id,f.authority_revision,f.authority_epoch,2,'may_have_contacted_kms',clock_timestamp(),SESSION_USER,actor.role_oid);
 UPDATE pipeline_admission.outcome_signing_budgets SET rounds_used=n WHERE attempt_id=aid;
 RETURN jsonb_build_object('New',TRUE,'CommandID',cid,'Envelope','');
END $$;

CREATE FUNCTION pipeline_api.load_outcome_signature_completion(fid UUID,cid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; aid UUID;
BEGIN
 info:=pipeline_admission.outcome_signing_context(fid,auth);aid:=(info#>>'{frozen,AttemptID}')::UUID;
 IF info->>'envelope'='' AND NOT EXISTS(SELECT 1 FROM pipeline_admission.outcome_signing_rounds r
  WHERE r.command_id=cid AND r.attempt_id=aid AND r.payload_digest=info#>>'{frozen,PayloadDigest}' AND r.signing_input_digest=info#>>'{frozen,SigningInputDigest}'
  AND r.authority_id=auth AND r.authority_revision=(info#>>'{context,registry,Revision}')::BIGINT AND r.authority_epoch=(info#>>'{context,registry,Epoch}')::BIGINT
  AND r.marked_by=SESSION_USER AND r.marked_role_oid=SESSION_USER::regrole::OID) THEN
  RAISE EXCEPTION 'new committed outcome signing marker required' USING ERRCODE='23514'; END IF;
 RETURN info;
END $$;

CREATE FUNCTION pipeline_admission.outcome_attestation_result(aid UUID,replay BOOLEAN) RETURNS JSONB
LANGUAGE sql SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('CommandID',command_id,'AttemptID',attempt_id,'PayloadDigest',payload_digest,'EnvelopeDigest',envelope_digest,
  'StoredAt',accepted_at,'Replayed',replay,'Envelope',encode(envelope,'base64')) FROM pipeline_admission.outcome_attestations WHERE attempt_id=aid
$$;

CREATE FUNCTION pipeline_api.accept_outcome_envelope(fid UUID,cid UUID,auth UUID,blob BYTEA,env_digest TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; aid UUID; frame JSONB; old pipeline_admission.outcome_attestations; actor pipeline_admission.observation_principals; now_at TIMESTAMPTZ;
BEGIN
 info:=pipeline_api.load_outcome_signature_completion(fid,cid,auth);aid:=(info#>>'{frozen,AttemptID}')::UUID;
 IF blob IS NULL OR octet_length(blob) NOT BETWEEN 1 AND 2097152 OR env_digest IS DISTINCT FROM 'sha256:'||encode(sha256(blob),'hex') THEN
  RAISE EXCEPTION 'bounded exact outcome envelope required' USING ERRCODE='23514'; END IF;
 frame:=convert_from(blob,'UTF8')::JSONB;
 IF frame->>'payloadType' IS DISTINCT FROM 'application/vnd.in-toto+json' OR decode(frame->>'payload','base64') IS DISTINCT FROM decode(info#>>'{frozen,Payload}','base64')
 OR jsonb_typeof(frame->'signatures') IS DISTINCT FROM 'array' OR jsonb_array_length(frame->'signatures') NOT BETWEEN 1 AND 64 THEN
  RAISE EXCEPTION 'outcome envelope does not bind frozen payload' USING ERRCODE='23514'; END IF;
 now_at:=clock_timestamp();
 IF now_at>=(info#>>'{context,proof,completion,Binding,ValidUntil}')::TIMESTAMPTZ OR now_at>=(SELECT (e.definition->>'notAfter')::TIMESTAMPTZ FROM pipeline_admission.outcome_authority_events e WHERE e.authority_id=auth AND e.revision=(info#>>'{context,registry,Revision}')::BIGINT) THEN
  RAISE EXCEPTION 'outcome evidence or authority expired during KMS call' USING ERRCODE='23514'; END IF;
 SELECT * INTO old FROM pipeline_admission.outcome_attestations WHERE attempt_id=aid;
 IF FOUND THEN RETURN pipeline_admission.outcome_attestation_result(aid,TRUE); END IF;
 actor:=pipeline_admission.observation_actor('controller');
 INSERT INTO pipeline_admission.outcome_attestations VALUES(aid,cid,info#>>'{frozen,PayloadDigest}',blob,env_digest,now_at,SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_admission.outcome_attestation_events VALUES(aid,cid,env_digest,now_at,SESSION_USER,actor.role_oid);
 RETURN pipeline_admission.outcome_attestation_result(aid,FALSE);
END $$;

CREATE FUNCTION pipeline_api.read_outcome_attestation(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; result JSONB;
BEGIN
 IF NOT pg_has_role(SESSION_USER,'pipeline_outcome_signer','MEMBER') THEN RAISE EXCEPTION 'outcome signer capability denied' USING ERRCODE='42501'; END IF;
 actor:=pipeline_admission.observation_actor('controller');
 SELECT pipeline_admission.outcome_attestation_result(aid,TRUE) INTO result FROM pipeline_admission.outcome_attestations o
 JOIN pipeline_core.effect_attempts a USING(attempt_id) JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id)
 WHERE o.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'outcome attestation not found in scope' USING ERRCODE='23514'; END IF;RETURN result;
END $$;

DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('outcome_signing_context','outcome_attestation_result')) OR
 (n.nspname='pipeline_api' AND p.proname IN ('fund_outcome_signing','load_outcome_signing','begin_outcome_signature','load_outcome_signature_completion','accept_outcome_envelope','read_outcome_attestation')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass name FROM pg_class c WHERE c.oid IN ('pipeline_admission.outcome_signing_budgets'::regclass,'pipeline_admission.outcome_signing_rounds'::regclass,'pipeline_admission.outcome_attestations'::regclass,'pipeline_admission.outcome_attestation_events'::regclass) LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.fund_outcome_signing(UUID,BIGINT) TO pipeline_outcome_security;
GRANT EXECUTE ON FUNCTION pipeline_api.load_outcome_signing(UUID,UUID),pipeline_api.begin_outcome_signature(UUID,UUID,UUID),pipeline_api.load_outcome_signature_completion(UUID,UUID,UUID),pipeline_api.accept_outcome_envelope(UUID,UUID,UUID,BYTEA,TEXT),pipeline_api.read_outcome_attestation(UUID) TO pipeline_outcome_signer;
COMMENT ON TABLE pipeline_admission.outcome_signing_budgets IS 'Outcome SecurityOperator-funded immutable round limit, monotonic used count matched to immutable markers. Two possible KMS contacts charged up front per round; no refund/reset after uncertainty.';
COMMENT ON TABLE pipeline_admission.outcome_signing_rounds IS 'Immutable write-ahead marker per explicit signing command, two conservatively possible metadata/sign contacts before network. Replaying a marker grants no new I/O; new explicit round signs the SAME frozen payload.';
COMMENT ON TABLE pipeline_admission.outcome_attestations IS 'One immutable accepted exact DSSE envelope per frozen Attempt. Go verifies actual ECDSA/root/Witness/CI/currentness; SQL metadata alone is never external cryptographic authority.';
COMMENT ON TABLE pipeline_admission.outcome_attestation_events IS 'One immutable event atomically with the first accepted envelope. Late failure rolls both back; KMS marker/contact charges remain conservative.';
COMMENT ON FUNCTION pipeline_api.fund_outcome_signing(UUID,BIGINT) IS 'Scoped registered outcome SecurityOperator fixes a 1..16 signing-round budget once per frozen Attempt. No runtime self-funding, reset or refund.';
COMMENT ON FUNCTION pipeline_admission.outcome_signing_context(UUID,UUID) IS 'Private signer-group plus Controller LOGIN/OID/scope RC context, frozen bytes/current proof/Witness/outcome locks then budget. Validates ledger count and refreshes DB time through existing context.';
COMMENT ON FUNCTION pipeline_api.load_outcome_signing(UUID,UUID) IS 'Signer read only; supplies no KMS grant or signature assurance. Actual frozen/root/Witness/CI verification is mandatory at every use.';
COMMENT ON FUNCTION pipeline_api.begin_outcome_signature(UUID,UUID,UUID) IS 'Signer marker and two-contact charge COMMIT before I/O. New confirmed marker only; duplicate/uncertain marker gives no grant. Existing envelope returns stored data for actual re-verification without new contact.';
COMMENT ON FUNCTION pipeline_api.load_outcome_signature_completion(UUID,UUID,UUID) IS 'Locked RC context plus exact committed marker/actual LOGIN/OID, or saved accepted envelope. Holds proof/authority through acceptance; application verifies exact bytes and rechecks after TLS.';
COMMENT ON FUNCTION pipeline_admission.outcome_attestation_result(UUID,BOOLEAN) IS 'Private canonical accepted-envelope metadata, not a future KMS or CI capability.';
COMMENT ON FUNCTION pipeline_api.accept_outcome_envelope(UUID,UUID,UUID,BYTEA,TEXT) IS 'Signer metadata acceptance after actual Go ECDSA/DSSE verification. Exact frozen payload/currentness/marker gates and one canonical envelope+event atomically; ECDSA retries may differ but cannot replace the first envelope. Failed/lost COMMIT gives no output.';
COMMENT ON FUNCTION pipeline_api.read_outcome_attestation(UUID) IS 'Scoped historical exact-envelope recovery after uncertain COMMIT. No current signature/trust/CI guarantee; caller must verify independently. Missing does not disprove an in-flight commit.';
COMMIT;
