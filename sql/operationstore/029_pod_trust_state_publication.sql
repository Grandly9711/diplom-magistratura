-- Owned/quiescent install after 028. Separate v2 outcome source and enrolled
-- deny publisher streams; generic KeyState v1 remains unchanged. Runtime Go
-- authenticates the original v2 delegation and root before signing/delivery.
BEGIN;
DO $$ BEGIN IF to_regclass('pipeline_admission.pod_outcome_attestations') IS NULL THEN
 RAISE EXCEPTION 'Pod trust state publication requires028' USING ERRCODE='23514'; END IF; END $$;
CREATE ROLE pipeline_pod_trust_state_publisher NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pod_trust_state_publisher;
SET LOCAL ROLE pipeline_owner;

-- Owner provisions these immutable definitions with independently signed active
-- baseline bytes. Runtime APIs cannot enroll, change a root or reset a revision.
CREATE TABLE pipeline_admission.pod_trust_state_streams(
 snapshot_id UUID PRIMARY KEY,scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
 purpose TEXT NOT NULL CHECK(purpose IN ('outcome_attestation','observation_witness')),
 key_id UUID NOT NULL,key_digest TEXT NOT NULL CHECK(key_digest~'^sha256:[0-9a-f]{64}$'),
 bundle_digest TEXT NOT NULL CHECK(bundle_digest~'^sha256:[0-9a-f]{64}$'),
 root_key_digest TEXT NOT NULL CHECK(root_key_digest~'^sha256:[0-9a-f]{64}$'),
 authority_id UUID REFERENCES pipeline_admission.pod_outcome_authority_heads,
 initial_revision BIGINT NOT NULL CHECK(initial_revision>0),initial_epoch BIGINT NOT NULL CHECK(initial_epoch>0),
 baseline JSONB NOT NULL CHECK(jsonb_typeof(baseline)='object'),
 CHECK((purpose='outcome_attestation')=(authority_id IS NOT NULL)),
 CHECK(baseline->>'version'='aprime-offline-trust-state/v1' AND baseline->>'status'='active'
  AND baseline->>'snapshotID'=snapshot_id::TEXT AND baseline->>'scopeID'=scope_id::TEXT
  AND baseline->>'purpose'=purpose AND baseline->>'keyID'=key_id::TEXT AND baseline->>'keyDigest'=key_digest
  AND baseline->>'bundleDigest'=bundle_digest AND (baseline->>'revision')::BIGINT=initial_revision AND (baseline->>'epoch')::BIGINT=initial_epoch)
);
CREATE TABLE pipeline_admission.pod_trust_state_heads(
 snapshot_id UUID PRIMARY KEY REFERENCES pipeline_admission.pod_trust_state_streams,
 revision BIGINT NOT NULL CHECK(revision>0),blocked BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE pipeline_admission.pod_trust_state_publishers(
 login NAME NOT NULL,role_oid OID NOT NULL,snapshot_id UUID NOT NULL REFERENCES pipeline_admission.pod_trust_state_streams,
 PRIMARY KEY(login,snapshot_id),UNIQUE(role_oid,snapshot_id)
);
CREATE TABLE pipeline_admission.pod_witness_state_operators(
 login NAME NOT NULL,role_oid OID NOT NULL,key_id UUID NOT NULL REFERENCES pipeline_security.witness_keys,
 PRIMARY KEY(login,key_id),UNIQUE(role_oid,key_id)
);
CREATE TABLE pipeline_admission.pod_trust_state_outbox(
 snapshot_id UUID NOT NULL REFERENCES pipeline_admission.pod_trust_state_streams,revision BIGINT NOT NULL CHECK(revision>0),
 epoch BIGINT NOT NULL CHECK(epoch>0),status TEXT NOT NULL CHECK(status IN ('suspected','revoked')),
 source_kind TEXT NOT NULL CHECK(source_kind IN ('pod_outcome_authority','witness_key')),
 source_id TEXT NOT NULL,source_revision BIGINT NOT NULL CHECK(source_revision>0),
 source_recorded_at TIMESTAMPTZ NOT NULL,actor NAME NOT NULL,actor_oid OID NOT NULL,
 issued_at TIMESTAMPTZ NOT NULL,not_after TIMESTAMPTZ NOT NULL CHECK(not_after=issued_at+interval '30 seconds'),
 PRIMARY KEY(snapshot_id,revision),UNIQUE(snapshot_id,source_kind,source_id,source_revision)
);
CREATE TABLE pipeline_admission.pod_trust_state_payloads(
 snapshot_id UUID NOT NULL,revision BIGINT NOT NULL,payload BYTEA NOT NULL CHECK(octet_length(payload) BETWEEN 1 AND 8192),
 payload_digest TEXT NOT NULL CHECK(payload_digest='sha256:'||encode(sha256(payload),'hex')),
 frozen_at TIMESTAMPTZ NOT NULL,frozen_by NAME NOT NULL,frozen_oid OID NOT NULL,
 PRIMARY KEY(snapshot_id,revision),FOREIGN KEY(snapshot_id,revision) REFERENCES pipeline_admission.pod_trust_state_outbox
);
CREATE TABLE pipeline_admission.pod_trust_state_publications(
 snapshot_id UUID NOT NULL,revision BIGINT NOT NULL,envelope BYTEA NOT NULL CHECK(octet_length(envelope) BETWEEN 1 AND 16384),
 envelope_digest TEXT NOT NULL CHECK(envelope_digest='sha256:'||encode(sha256(envelope),'hex')),
 accepted_at TIMESTAMPTZ NOT NULL,accepted_by NAME NOT NULL,accepted_oid OID NOT NULL,
 PRIMARY KEY(snapshot_id,revision),FOREIGN KEY(snapshot_id,revision) REFERENCES pipeline_admission.pod_trust_state_payloads
);
DO $$ DECLARE t TEXT; BEGIN FOREACH t IN ARRAY ARRAY['pod_trust_state_streams','pod_trust_state_publishers','pod_witness_state_operators','pod_trust_state_outbox','pod_trust_state_payloads','pod_trust_state_publications'] LOOP
 EXECUTE format('CREATE TRIGGER immutable_trust_state BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.%I FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row()',t);
END LOOP; END $$;

CREATE FUNCTION pipeline_admission.capture_pod_outcome_trust_state() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE s pipeline_admission.pod_trust_state_streams; n BIGINT; at TIMESTAMPTZ:=clock_timestamp();
BEGIN
 FOR s IN SELECT * FROM pipeline_admission.pod_trust_state_streams WHERE authority_id=NEW.authority_id ORDER BY snapshot_id LOOP
  UPDATE pipeline_admission.pod_trust_state_heads SET revision=revision+1,
   blocked=(NEW.scope_id<>s.scope_id OR NEW.root_key_digest<>s.root_key_digest OR NEW.definition->'scope' IS DISTINCT FROM s.baseline->'scope' OR NEW.definition->>'controlDomainID' IS DISTINCT FROM s.baseline->>'controlDomainID' OR NEW.status<>'revoked' OR NEW.definition->>'keyID'<>s.key_id::TEXT OR NEW.definition->>'publicKeyDigest'<>s.key_digest OR NEW.epoch<s.initial_epoch)
   WHERE snapshot_id=s.snapshot_id RETURNING revision INTO n;
  IF n IS NULL THEN RAISE EXCEPTION 'trust stream head missing' USING ERRCODE='23514'; END IF;
  IF NEW.scope_id=s.scope_id AND NEW.root_key_digest=s.root_key_digest AND NEW.definition->'scope'=s.baseline->'scope' AND NEW.definition->>'controlDomainID'=s.baseline->>'controlDomainID' AND NEW.status='revoked' AND NEW.definition->>'keyID'=s.key_id::TEXT AND NEW.definition->>'publicKeyDigest'=s.key_digest AND NEW.epoch>=s.initial_epoch THEN
   INSERT INTO pipeline_admission.pod_trust_state_outbox VALUES(s.snapshot_id,n,NEW.epoch,'revoked','pod_outcome_authority',NEW.authority_id::TEXT,NEW.revision,NEW.recorded_at,NEW.recorded_by,NEW.recorded_role_oid,at,at+interval '30 seconds');
  END IF;
 END LOOP; RETURN NEW;
END $$;
CREATE TRIGGER capture_pod_outcome_trust_state AFTER INSERT ON pipeline_admission.pod_outcome_authority_events
 FOR EACH ROW EXECUTE FUNCTION pipeline_admission.capture_pod_outcome_trust_state();

CREATE FUNCTION pipeline_admission.capture_pod_witness_trust_state() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE s pipeline_admission.pod_trust_state_streams; n BIGINT; ep BIGINT; at TIMESTAMPTZ:=clock_timestamp();
BEGIN
 IF NEW.event_kind='bundle_rotated' THEN
  UPDATE pipeline_admission.pod_trust_state_heads h SET revision=h.revision+1,blocked=TRUE FROM pipeline_admission.pod_trust_state_streams enrolled
   WHERE enrolled.snapshot_id=h.snapshot_id AND enrolled.purpose='observation_witness'; RETURN NEW;
 END IF;
 IF EXISTS(SELECT 1 FROM pipeline_admission.pod_trust_state_streams WHERE purpose='observation_witness' AND key_id=NEW.witness_key_id) AND
 NOT EXISTS(SELECT 1 FROM pipeline_admission.pod_witness_state_operators p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid AND r.rolcanlogin
  WHERE p.login=SESSION_USER AND p.key_id=NEW.witness_key_id AND pg_has_role(SESSION_USER,'pipeline_incident_responder','MEMBER')) THEN
  RAISE EXCEPTION 'enrolled Witness SecurityOperator denied' USING ERRCODE='42501'; END IF;
 SELECT trust_epoch INTO ep FROM pipeline_security.witness_keys WHERE witness_key_id=NEW.witness_key_id;
 FOR s IN SELECT * FROM pipeline_admission.pod_trust_state_streams WHERE purpose='observation_witness' AND key_id=NEW.witness_key_id ORDER BY snapshot_id LOOP
  UPDATE pipeline_admission.pod_trust_state_heads SET revision=revision+1,blocked=(ep<s.initial_epoch) WHERE snapshot_id=s.snapshot_id RETURNING revision INTO n;
  IF n IS NULL THEN RAISE EXCEPTION 'trust stream head missing' USING ERRCODE='23514'; END IF;
  INSERT INTO pipeline_admission.pod_trust_state_outbox VALUES(s.snapshot_id,n,ep,CASE NEW.event_kind WHEN 'key_revoked' THEN 'revoked' ELSE 'suspected' END,
   'witness_key',NEW.witness_key_id::TEXT,NEW.event_id,NEW.recorded_at,SESSION_USER,SESSION_USER::regrole::OID,at,at+interval '30 seconds');
 END LOOP; RETURN NEW;
END $$;
CREATE TRIGGER capture_pod_witness_trust_state AFTER INSERT ON pipeline_security.witness_trust_events
 FOR EACH ROW EXECUTE FUNCTION pipeline_admission.capture_pod_witness_trust_state();

CREATE FUNCTION pipeline_admission.guard_pod_witness_trust_downgrade() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN
 IF EXISTS(SELECT 1 FROM pipeline_admission.pod_trust_state_streams WHERE purpose='observation_witness' AND key_id=OLD.witness_key_id)
 AND ((OLD.status='revoked' AND NEW.status<>'revoked') OR (OLD.status='suspected' AND NEW.status NOT IN ('suspected','revoked'))) THEN
  RAISE EXCEPTION 'enrolled Witness deny status cannot be weakened' USING ERRCODE='23514'; END IF;RETURN NEW;
END $$;
CREATE TRIGGER guard_pod_witness_trust_downgrade BEFORE UPDATE ON pipeline_security.witness_keys
 FOR EACH ROW EXECUTE FUNCTION pipeline_admission.guard_pod_witness_trust_downgrade();

CREATE FUNCTION pipeline_admission.pod_trust_state_context(sid UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE s pipeline_admission.pod_trust_state_streams; h pipeline_admission.pod_trust_state_heads; e pipeline_admission.pod_trust_state_outbox;
 f pipeline_admission.pod_trust_state_payloads; p pipeline_admission.pod_trust_state_publications; at TIMESTAMPTZ; src pipeline_admission.pod_outcome_authority_events; wk pipeline_security.witness_keys;
BEGIN
 IF current_setting('transaction_isolation')<>'read committed' THEN
  RAISE EXCEPTION 'trust state publication requires READ COMMITTED' USING ERRCODE='22023'; END IF;
 IF NOT EXISTS(SELECT 1 FROM pipeline_admission.pod_trust_state_publishers principal JOIN pg_roles r ON r.rolname=principal.login AND r.oid=principal.role_oid AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
  WHERE principal.login=SESSION_USER AND principal.snapshot_id=sid AND pg_has_role(SESSION_USER,'pipeline_pod_trust_state_publisher','MEMBER')) THEN
  RAISE EXCEPTION 'trust state publisher LOGIN/OID/stream denied' USING ERRCODE='42501'; END IF;
 SELECT * INTO STRICT s FROM pipeline_admission.pod_trust_state_streams WHERE snapshot_id=sid;
 -- Source-before-stream order matches Witness revoke and 027 authority CAS.
 -- V1 authority events/heads/streams cannot satisfy this gateway.
 IF s.purpose='outcome_attestation' THEN
  SELECT a.* INTO src FROM pipeline_admission.pod_outcome_authority_heads live_head JOIN pipeline_admission.pod_outcome_authority_events a USING(authority_id,revision)
   WHERE live_head.authority_id=s.authority_id FOR SHARE OF live_head;
 ELSE
  SELECT * INTO wk FROM pipeline_security.witness_keys WHERE witness_key_id=s.key_id FOR SHARE;
  PERFORM 1 FROM pipeline_core.store_metadata WHERE singleton_id FOR SHARE;
  PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id FOR SHARE;
 END IF;
 SELECT * INTO STRICT h FROM pipeline_admission.pod_trust_state_heads WHERE snapshot_id=sid FOR UPDATE;
 SELECT * INTO e FROM pipeline_admission.pod_trust_state_outbox WHERE snapshot_id=sid AND revision=h.revision;
 at:=clock_timestamp();
 IF h.blocked OR e.snapshot_id IS NULL OR at<e.issued_at OR at>=e.not_after OR e.epoch<s.initial_epoch THEN
  RAISE EXCEPTION 'current deny event unavailable or expired' USING ERRCODE='23514'; END IF;
 IF s.purpose='outcome_attestation' THEN
  IF src.scope_id IS DISTINCT FROM s.scope_id OR src.root_key_digest IS DISTINCT FROM s.root_key_digest OR src.definition->'scope' IS DISTINCT FROM s.baseline->'scope' OR src.definition->>'controlDomainID' IS DISTINCT FROM s.baseline->>'controlDomainID' OR src.revision IS DISTINCT FROM e.source_revision OR src.status<>'revoked' OR src.epoch<>e.epoch OR src.definition->>'keyID'<>s.key_id::TEXT OR src.definition->>'publicKeyDigest'<>s.key_digest THEN
   RAISE EXCEPTION 'outcome source superseded' USING ERRCODE='23514'; END IF;
 ELSE
  IF wk.status IS DISTINCT FROM e.status OR wk.trust_epoch IS DISTINCT FROM e.epoch OR wk.public_material_digest IS DISTINCT FROM s.key_digest
  OR s.bundle_digest IS DISTINCT FROM (SELECT witness_trust_bundle_digest FROM pipeline_core.store_metadata WHERE singleton_id)
  OR e.epoch IS DISTINCT FROM (SELECT current_epoch FROM pipeline_security.trust_state WHERE singleton_id) THEN
   RAISE EXCEPTION 'Witness source superseded' USING ERRCODE='23514'; END IF;
 END IF;
 SELECT * INTO f FROM pipeline_admission.pod_trust_state_payloads WHERE snapshot_id=sid AND revision=h.revision;
 SELECT * INTO p FROM pipeline_admission.pod_trust_state_publications WHERE snapshot_id=sid AND revision=h.revision;
 RETURN jsonb_build_object('Baseline',s.baseline,'RootKeyDigest',s.root_key_digest,'AuthorityID',coalesce(s.authority_id::TEXT,''),
  'Revision',e.revision,'Epoch',e.epoch,'Status',e.status,'Source',jsonb_build_object('Kind',e.source_kind,'ID',e.source_id,'Revision',e.source_revision,'RecordedAt',e.source_recorded_at,'Actor',e.actor,'ActorOID',e.actor_oid::BIGINT),
  'IssuedAt',e.issued_at,'NotAfter',e.not_after,'DatabaseNow',at,'Payload',encode(coalesce(f.payload,''::BYTEA),'base64'),'PayloadDigest',coalesce(f.payload_digest,''),
  'Envelope',encode(coalesce(p.envelope,''::BYTEA),'base64'),'EnvelopeDigest',coalesce(p.envelope_digest,''));
END $$;
CREATE FUNCTION pipeline_api.load_pod_trust_state_publication(sid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN RETURN pipeline_admission.pod_trust_state_context(sid); END $$;

CREATE FUNCTION pipeline_api.freeze_pod_trust_state(sid UUID,blob BYTEA,dgst TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; doc JSONB; want JSONB; n BIGINT;
BEGIN
 info:=pipeline_admission.pod_trust_state_context(sid);n:=(info->>'Revision')::BIGINT;
 IF blob IS NULL OR octet_length(blob) NOT BETWEEN 1 AND 8192 OR dgst IS DISTINCT FROM 'sha256:'||encode(sha256(blob),'hex') THEN
  RAISE EXCEPTION 'bounded exact trust state required' USING ERRCODE='23514'; END IF;
 doc:=convert_from(blob,'UTF8')::JSONB;
 want:=(info->'Baseline')||jsonb_build_object('revision',n,'epoch',(info->>'Epoch')::BIGINT,'status',info->>'Status','issuedAt',doc->>'issuedAt','notBefore',doc->>'notBefore','notAfter',doc->>'notAfter');
 IF doc IS DISTINCT FROM want OR (doc->>'issuedAt')::TIMESTAMPTZ IS DISTINCT FROM (info->>'IssuedAt')::TIMESTAMPTZ
 OR (doc->>'notBefore')::TIMESTAMPTZ IS DISTINCT FROM (info->>'IssuedAt')::TIMESTAMPTZ OR (doc->>'notAfter')::TIMESTAMPTZ IS DISTINCT FROM (info->>'NotAfter')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'state does not bind current source' USING ERRCODE='23514'; END IF;
 IF info->>'Payload'<>'' THEN
  IF decode(info->>'Payload','base64') IS DISTINCT FROM blob OR info->>'PayloadDigest' IS DISTINCT FROM dgst THEN RAISE EXCEPTION 'trust state payload conflict' USING ERRCODE='23514'; END IF;
 ELSE
  INSERT INTO pipeline_admission.pod_trust_state_payloads VALUES(sid,n,blob,dgst,clock_timestamp(),SESSION_USER,SESSION_USER::regrole::OID);
 END IF;
 RETURN pipeline_admission.pod_trust_state_context(sid);
END $$;
CREATE FUNCTION pipeline_api.accept_pod_trust_state(sid UUID,blob BYTEA,dgst TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; frame JSONB;
BEGIN
 info:=pipeline_admission.pod_trust_state_context(sid);
 IF info->>'Payload'='' OR blob IS NULL OR octet_length(blob) NOT BETWEEN 1 AND 16384 OR dgst IS DISTINCT FROM 'sha256:'||encode(sha256(blob),'hex') THEN
  RAISE EXCEPTION 'frozen state and bounded envelope required' USING ERRCODE='23514'; END IF;
 frame:=convert_from(blob,'UTF8')::JSONB;
 IF frame->>'payloadType' IS DISTINCT FROM 'application/vnd.aprime.offline-trust-state.v1+json' OR decode(frame->>'payload','base64') IS DISTINCT FROM decode(info->>'Payload','base64') THEN
  RAISE EXCEPTION 'envelope does not bind frozen state' USING ERRCODE='23514'; END IF;
 IF info->>'Envelope'<>'' THEN
  IF decode(info->>'Envelope','base64') IS DISTINCT FROM blob OR info->>'EnvelopeDigest' IS DISTINCT FROM dgst THEN RAISE EXCEPTION 'trust state envelope conflict' USING ERRCODE='23514'; END IF;
 ELSE
  INSERT INTO pipeline_admission.pod_trust_state_publications VALUES(sid,(info->>'Revision')::BIGINT,blob,dgst,clock_timestamp(),SESSION_USER,SESSION_USER::regrole::OID);
 END IF;RETURN pipeline_admission.pod_trust_state_context(sid);
END $$;

DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('capture_pod_outcome_trust_state','capture_pod_witness_trust_state','guard_pod_witness_trust_downgrade','pod_trust_state_context')) OR
 (n.nspname='pipeline_api' AND p.proname IN ('load_pod_trust_state_publication','freeze_pod_trust_state','accept_pod_trust_state')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass name FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='pipeline_admission' AND c.relname IN ('pod_trust_state_streams','pod_trust_state_heads','pod_trust_state_publishers','pod_witness_state_operators','pod_trust_state_outbox','pod_trust_state_payloads','pod_trust_state_publications') LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.load_pod_trust_state_publication(UUID),pipeline_api.freeze_pod_trust_state(UUID,BYTEA,TEXT),pipeline_api.accept_pod_trust_state(UUID,BYTEA,TEXT) TO pipeline_pod_trust_state_publisher;
COMMENT ON TABLE pipeline_admission.pod_trust_state_streams IS 'Owner-enrolled immutable v2 target/key/original-delegation/root baseline; no FK or fallback to v1 authority. No active issuance, reset or rotation API; Go authenticates original root delegation at every publication.';
COMMENT ON TABLE pipeline_admission.pod_trust_state_heads IS 'Mutable source-transaction head; pending/blocked/expired current revision makes older accepted bytes unavailable through current API.';
COMMENT ON TABLE pipeline_admission.pod_trust_state_publishers IS 'Owner-enrolled actual LOGIN/OID/stream publisher; separate from SecurityOperator and all existing runtime capabilities.';
COMMENT ON TABLE pipeline_admission.pod_witness_state_operators IS 'Actual LOGIN/OID/key enrollment for legacy Witness revoke on enrolled streams. actor_ref is never authorization.';
COMMENT ON TABLE pipeline_admission.pod_trust_state_outbox IS 'Immutable atomic source event provenance plus monotonic stream revision and fixed 30-second event-time validity. No event replay renewal.';
COMMENT ON TABLE pipeline_admission.pod_trust_state_payloads IS 'Immutable exact canonical payload committed before local root signing; SQL binds source metadata but verifies no root signature.';
COMMENT ON TABLE pipeline_admission.pod_trust_state_publications IS 'Immutable exact signed envelope after Go root verification; acceptance transaction does not itself publish a local file.';
COMMENT ON FUNCTION pipeline_admission.capture_pod_outcome_trust_state() IS '027 actual SecurityOperator event trigger advances enrolled heads atomically; only matching-key revoked events create deny work, other changes block.';
COMMENT ON FUNCTION pipeline_admission.capture_pod_witness_trust_state() IS 'Legacy actual LOGIN/OID/key revoke/suspect enrollment, immutable outbox atomically with source; bundle rotation blocks current delivery.';
COMMENT ON FUNCTION pipeline_admission.guard_pod_witness_trust_downgrade() IS 'Enrolled Witness deny status cannot be weakened through legacy revoke. Restoration requires a separate future protocol.';
COMMENT ON FUNCTION pipeline_admission.pod_trust_state_context(UUID) IS 'Private actual publisher enrollment check; source-before-stream RC locks and current event/expiry checks held through freeze, accept or file delivery.';
COMMENT ON FUNCTION pipeline_api.load_pod_trust_state_publication(UUID) IS 'Current locked deny context, not historical lookup or crypto authority. Pending publication has no envelope; old revisions never substitute.';
COMMENT ON FUNCTION pipeline_api.freeze_pod_trust_state(UUID,BYTEA,TEXT) IS 'Exact source-bound payload and actor atomically persisted; equal replay only, no validity refresh. Failed/lost COMMIT gives no signing grant.';
COMMENT ON FUNCTION pipeline_api.accept_pod_trust_state(UUID,BYTEA,TEXT) IS 'Exact frozen payload/current source acceptance; Go checks actual root DSSE before use. Equal replay only; failed/lost COMMIT gives no confirmed publication.';
COMMIT;
