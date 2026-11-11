-- Separate outcome authority and immutable pre-KMS bytes after 019. Install on
-- an owned quiescent store. No Witness/artifact epoch, old source or terminal API
-- is rewritten; neither a mirror nor a frozen row is a signed external outcome.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_api.read_absence_outcome(uuid)') IS NULL THEN
  RAISE EXCEPTION 'outcome freeze requires 019' USING ERRCODE='23514'; END IF;
END $$;
CREATE ROLE pipeline_outcome_security NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_outcome_security;
SET LOCAL ROLE pipeline_owner;
CREATE TABLE pipeline_admission.outcome_security_principals(
 login NAME PRIMARY KEY,role_oid OID NOT NULL UNIQUE,scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes
);
CREATE TABLE pipeline_admission.outcome_authority_events(
 authority_id UUID NOT NULL,revision BIGINT NOT NULL CHECK(revision>0),scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
 epoch BIGINT NOT NULL CHECK(epoch>0),status TEXT NOT NULL CHECK(status IN ('active','revoked')),
 definition JSONB NOT NULL,envelope BYTEA NOT NULL CHECK(octet_length(envelope) BETWEEN 1 AND 16384),
 bundle_digest TEXT NOT NULL CHECK(bundle_digest='sha256:'||encode(sha256(envelope),'hex')),
 root_key_digest TEXT NOT NULL CHECK(root_key_digest ~ '^sha256:[0-9a-f]{64}$'),
 recorded_at TIMESTAMPTZ NOT NULL,recorded_by NAME NOT NULL,recorded_role_oid OID NOT NULL,
 PRIMARY KEY(authority_id,revision)
);
CREATE TABLE pipeline_admission.outcome_authority_heads(
 authority_id UUID PRIMARY KEY,scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,revision BIGINT NOT NULL,
 FOREIGN KEY(authority_id,revision) REFERENCES pipeline_admission.outcome_authority_events
);
CREATE TABLE pipeline_admission.frozen_outcome_payloads(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_core.effect_attempts,command_id UUID NOT NULL UNIQUE,
 finalization_id UUID NOT NULL UNIQUE REFERENCES pipeline_admission.observed_absence_finalizations,
 authority_id UUID NOT NULL,authority_revision BIGINT NOT NULL,authority_epoch BIGINT NOT NULL,
 payload_type TEXT NOT NULL CHECK(payload_type='application/vnd.in-toto+json'),
 payload BYTEA NOT NULL CHECK(octet_length(payload) BETWEEN 1 AND 1048576),
 payload_digest TEXT NOT NULL CHECK(payload_digest='sha256:'||encode(sha256(payload),'hex')),
 signing_input_digest TEXT NOT NULL CHECK(signing_input_digest='sha256:'||encode(sha256(
  convert_to('DSSEv1 '||octet_length(convert_to(payload_type,'UTF8'))::TEXT||' '||payload_type||' '||octet_length(payload)::TEXT||' ','UTF8')||payload),'hex')),
 stored_at TIMESTAMPTZ NOT NULL,stored_by NAME NOT NULL,stored_role_oid OID NOT NULL,
 FOREIGN KEY(authority_id,authority_revision) REFERENCES pipeline_admission.outcome_authority_events
);
CREATE TABLE pipeline_admission.outcome_freeze_events(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.frozen_outcome_payloads,command_id UUID NOT NULL,
 payload_digest TEXT NOT NULL,recorded_at TIMESTAMPTZ NOT NULL,recorded_by NAME NOT NULL,recorded_role_oid OID NOT NULL
);
DO $$ DECLARE tab TEXT; BEGIN
 FOREACH tab IN ARRAY ARRAY['outcome_authority_events','frozen_outcome_payloads','outcome_freeze_events'] LOOP
  EXECUTE format('CREATE TRIGGER immutable_outcome BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.%I FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row()',tab);
 END LOOP;
END $$;

CREATE FUNCTION pipeline_api.set_outcome_authority(expected_revision BIGINT,doc JSONB,envelope BYTEA,root_digest TEXT) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.outcome_security_principals; old pipeline_admission.outcome_authority_events;
 aid UUID; sid UUID; revision BIGINT; epoch BIGINT; actual BIGINT; material JSONB; scope pipeline_admission.scopes;
BEGIN
 SELECT p.* INTO actor FROM pipeline_admission.outcome_security_principals p JOIN pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
 WHERE p.login=SESSION_USER AND pg_has_role(SESSION_USER,'pipeline_outcome_security','MEMBER') FOR SHARE OF p;
 IF NOT FOUND THEN RAISE EXCEPTION 'outcome SecurityOperator principal denied' USING ERRCODE='42501'; END IF;
 IF expected_revision IS NULL OR expected_revision<0 OR expected_revision>=9223372036854775807 OR doc IS NULL OR jsonb_typeof(doc)<>'object' OR octet_length(doc::TEXT)>16384
 OR doc-ARRAY['version','authorityID','controlDomainID','scopeID','scope','purpose','status','epoch','revision','keyID','keyRef','algorithm','publicKeySPKI','publicKeyDigest','predicateType','issuedAt','notBefore','notAfter']<>'{}'::JSONB
 OR NOT doc ?& ARRAY['version','authorityID','controlDomainID','scopeID','scope','purpose','status','epoch','revision','keyID','keyRef','algorithm','publicKeySPKI','publicKeyDigest','predicateType','issuedAt','notBefore','notAfter']
 OR EXISTS(SELECT 1 FROM jsonb_each(doc) WHERE value='null'::JSONB) OR envelope IS NULL OR octet_length(envelope) NOT BETWEEN 1 AND 16384
 OR root_digest IS NULL OR root_digest !~ '^sha256:[0-9a-f]{64}$' THEN
  RAISE EXCEPTION 'bounded closed outcome policy required' USING ERRCODE='22023'; END IF;
 aid:=(doc->>'authorityID')::UUID;sid:=(doc->>'scopeID')::UUID;revision:=(doc->>'revision')::BIGINT;epoch:=(doc->>'epoch')::BIGINT;
 SELECT * INTO scope FROM pipeline_admission.scopes WHERE scope_id=actor.scope_id AND scope_id=sid FOR UPDATE;
 IF NOT FOUND OR doc->>'purpose' IS DISTINCT FROM 'outcome_attestation' OR doc->>'version' IS DISTINCT FROM 'aprime-outcome-authority/v1'
 OR doc->>'algorithm' IS DISTINCT FROM 'ecdsa-p256-sha256-asn1-der' OR doc->>'predicateType' IS DISTINCT FROM 'https://example.invalid/aprime/verified-outcome/v1'
 OR doc->>'status' NOT IN ('active','revoked') OR epoch IS NULL OR epoch<1 OR revision IS DISTINCT FROM expected_revision+1
 OR doc#>>'{scope,StoreID}' IS DISTINCT FROM (SELECT store_uuid::TEXT FROM pipeline_core.store_metadata WHERE singleton_id)
 OR doc#>>'{scope,ClusterID}' IS DISTINCT FROM scope.cluster_id::TEXT OR doc#>>'{scope,Namespace}' IS DISTINCT FROM scope.namespace
 OR doc->>'controlDomainID' IS DISTINCT FROM (SELECT control_domain_id FROM pipeline_admission.release_domains WHERE scope_id=sid)
 OR (doc->>'notBefore')::TIMESTAMPTZ>clock_timestamp() OR (doc->>'notAfter')::TIMESTAMPTZ<=clock_timestamp()
 OR (doc->>'notAfter')::TIMESTAMPTZ<=(doc->>'notBefore')::TIMESTAMPTZ OR (doc->>'issuedAt')::TIMESTAMPTZ>clock_timestamp()
 OR doc->>'publicKeyDigest' IS DISTINCT FROM 'sha256:'||encode(sha256(decode(doc->>'publicKeySPKI','base64')),'hex')
 OR octet_length(decode(doc->>'publicKeySPKI','base64')) NOT BETWEEN 1 AND 1024 OR length(coalesce(doc->>'keyRef','')) NOT BETWEEN 1 AND 4096 THEN
  RAISE EXCEPTION 'outcome policy scope, purpose, time or version denied' USING ERRCODE='23514'; END IF;
 material:=convert_from(envelope,'UTF8')::JSONB;
 IF material->>'payloadType' IS DISTINCT FROM 'application/vnd.aprime.outcome-authority.v1+json'
 OR convert_from(decode(material->>'payload','base64'),'UTF8')::JSONB IS DISTINCT FROM doc THEN
  RAISE EXCEPTION 'outcome policy envelope binding mismatch' USING ERRCODE='23514'; END IF;
 SELECT h.revision INTO actual FROM pipeline_admission.outcome_authority_heads h WHERE h.authority_id=aid FOR UPDATE;
 IF coalesce(actual,0)<>expected_revision THEN RAISE EXCEPTION 'outcome authority CAS conflict' USING ERRCODE='40001'; END IF;
 IF actual IS NOT NULL THEN
  SELECT * INTO old FROM pipeline_admission.outcome_authority_events WHERE authority_id=aid AND outcome_authority_events.revision=actual;
  IF old.scope_id<>sid OR epoch<old.epoch OR (old.status='revoked' AND doc->>'status'='active' AND epoch<=old.epoch)
  OR ((doc->>'status'='revoked' OR ROW(doc->>'keyID',doc->>'keyRef',doc->>'publicKeyDigest',root_digest,doc->'scope') IS DISTINCT FROM ROW(old.definition->>'keyID',old.definition->>'keyRef',old.definition->>'publicKeyDigest',old.root_key_digest,old.definition->'scope')) AND epoch<=old.epoch) THEN
   RAISE EXCEPTION 'outcome epoch must advance for rotation or revocation' USING ERRCODE='23514'; END IF;
 END IF;
 IF doc->>'status'='active' AND EXISTS(SELECT 1 FROM pipeline_admission.outcome_authority_events e WHERE e.status='revoked'
  AND (e.definition->>'keyID'=doc->>'keyID' OR e.definition->>'publicKeyDigest'=doc->>'publicKeyDigest')) THEN
  RAISE EXCEPTION 'revoked outcome key cannot be restored' USING ERRCODE='23514'; END IF;
 INSERT INTO pipeline_admission.outcome_authority_events VALUES(aid,revision,sid,epoch,doc->>'status',doc,envelope,'sha256:'||encode(sha256(envelope),'hex'),root_digest,clock_timestamp(),SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_admission.outcome_authority_heads VALUES(aid,sid,revision) ON CONFLICT(authority_id) DO UPDATE SET revision=EXCLUDED.revision;
 RETURN revision;
END $$;

CREATE FUNCTION pipeline_admission.outcome_freeze_context(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE proof JSONB; actor pipeline_admission.observation_principals; a pipeline_admission.outcome_authority_events; p JSONB;
BEGIN
 proof:=pipeline_api.read_absence_outcome(fid); -- RC + parent/Attempt/evidence/Witness locks
 actor:=pipeline_admission.observation_actor('controller');
 SELECT e.* INTO a FROM pipeline_admission.outcome_authority_heads h JOIN pipeline_admission.outcome_authority_events e USING(authority_id,revision)
 WHERE h.authority_id=auth AND h.scope_id=actor.scope_id AND e.scope_id=actor.scope_id FOR SHARE OF h;
 p:=a.definition;
 IF a.authority_id IS NULL OR a.status<>'active' OR p->>'purpose'<>'outcome_attestation' OR clock_timestamp()<(p->>'notBefore')::TIMESTAMPTZ OR clock_timestamp()>=(p->>'notAfter')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'current outcome authority unavailable' USING ERRCODE='23514'; END IF;
 -- Refresh proof DB time after any wait on the authority head.
 proof:=pipeline_api.read_absence_outcome(fid);
 RETURN jsonb_build_object('proof',proof,'issuedAt',coalesce((SELECT convert_from(f.payload,'UTF8')::JSONB#>>'{predicate,issuedAt}' FROM pipeline_admission.frozen_outcome_payloads f WHERE f.finalization_id=fid),proof#>>'{current,saved,context,databaseNow}'),
 'registry',jsonb_build_object('AuthorityID',auth,'ScopeID',a.scope_id,'ControlDomainID',p->>'controlDomainID',
  'BundleDigest',a.bundle_digest,'RootKeyDigest',a.root_key_digest,'Purpose',p->>'purpose','Status',a.status,'KeyID',p->>'keyID','KeyRef',p->>'keyRef',
  'Algorithm',p->>'algorithm','PublicKeyDigest',p->>'publicKeyDigest','Epoch',a.epoch,'Revision',a.revision));
END $$;
CREATE FUNCTION pipeline_api.load_outcome_freeze(fid UUID,auth UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN RETURN pipeline_admission.outcome_freeze_context(fid,auth); END $$;

CREATE FUNCTION pipeline_admission.frozen_outcome_receipt(aid UUID,replay BOOLEAN) RETURNS JSONB
LANGUAGE sql SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('CommandID',command_id,'AttemptID',attempt_id,'PayloadDigest',payload_digest,'SigningInputDigest',signing_input_digest,
 'AuthorityID',authority_id,'AuthorityEpoch',authority_epoch,'AuthorityRevision',authority_revision,'StoredAt',stored_at,'Replayed',replay)
 FROM pipeline_admission.frozen_outcome_payloads WHERE attempt_id=aid
$$;

CREATE FUNCTION pipeline_api.freeze_absence_outcome(fid UUID,cid UUID,auth UUID,bytes BYTEA,payload_digest TEXT,signing_digest TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE info JSONB; proof JSONB; doc JSONB; p JSONB; authority pipeline_admission.outcome_authority_events;
 old pipeline_admission.frozen_outcome_payloads; actor pipeline_admission.observation_principals; aid UUID; now_at TIMESTAMPTZ;
BEGIN
 info:=pipeline_admission.outcome_freeze_context(fid,auth);proof:=info->'proof';aid:=(proof#>>'{completion,Binding,AttemptID}')::UUID;
 actor:=pipeline_admission.observation_actor('controller');
 SELECT e.* INTO authority FROM pipeline_admission.outcome_authority_events e WHERE e.authority_id=auth AND e.revision=(info#>>'{registry,Revision}')::BIGINT;
 IF cid IS NULL OR bytes IS NULL OR octet_length(bytes) NOT BETWEEN 1 AND 1048576
 OR payload_digest IS DISTINCT FROM 'sha256:'||encode(sha256(bytes),'hex')
 OR signing_digest IS DISTINCT FROM 'sha256:'||encode(sha256(convert_to('DSSEv1 28 application/vnd.in-toto+json '||octet_length(bytes)::TEXT||' ','UTF8')||bytes),'hex') THEN
  RAISE EXCEPTION 'exact outcome payload and DSSE signing digest required' USING ERRCODE='23514'; END IF;
 doc:=convert_from(bytes,'UTF8')::JSONB;p:=doc->'predicate';
 IF doc->>'_type' IS DISTINCT FROM 'https://in-toto.io/Statement/v1' OR doc->>'predicateType' IS DISTINCT FROM 'https://example.invalid/aprime/verified-outcome/v1'
 OR doc-ARRAY['_type','subject','predicateType','predicate']<>'{}'::JSONB OR p-ARRAY['verdict','observedState','effectHistory','request','identity','target','desired','terminal','operationVersion','witness','outcomeAuthority','authorityEnvelope','issuedAt']<>'{}'::JSONB
 OR NOT p ?& ARRAY['verdict','observedState','effectHistory','request','identity','target','desired','terminal','operationVersion','witness','outcomeAuthority','authorityEnvelope','issuedAt']
 OR EXISTS(SELECT 1 FROM jsonb_each(p) WHERE value='null'::JSONB)
 OR doc->'subject' IS DISTINCT FROM jsonb_build_array(jsonb_build_object('name','oci-artifact','digest',jsonb_build_object('sha256',substr(proof#>>'{context,Expected,artifactDigest}',8))))
 OR p->>'verdict' IS DISTINCT FROM 'reconciled_absent' OR p->>'observedState' IS DISTINCT FROM 'currently_absent' OR p->>'effectHistory' IS DISTINCT FROM 'unknown'
 OR p->'request' IS DISTINCT FROM proof->'context'
 OR p->'identity' IS DISTINCT FROM jsonb_build_object('storeID',proof#>>'{completion,Binding,StoreID}','operationID',proof#>>'{completion,Binding,OperationID}',
  'effectID',proof#>>'{completion,Binding,EffectID}','attemptID',aid,'planID',proof->>'planID','planDigest',proof->>'planDigest')
 OR (p->'terminal')-'FinalizedAt' IS DISTINCT FROM (proof->'completion')-'FinalizedAt'
 OR (p#>>'{terminal,FinalizedAt}')::TIMESTAMPTZ IS DISTINCT FROM (proof#>>'{completion,FinalizedAt}')::TIMESTAMPTZ OR p->>'operationVersion' IS DISTINCT FROM proof->>'operationVersion'
 OR (p->>'issuedAt')::TIMESTAMPTZ<(proof#>>'{completion,FinalizedAt}')::TIMESTAMPTZ OR (p->>'issuedAt')::TIMESTAMPTZ>clock_timestamp()
 OR (p->>'issuedAt')::TIMESTAMPTZ<(authority.definition->>'notBefore')::TIMESTAMPTZ OR (p->>'issuedAt')::TIMESTAMPTZ<(authority.definition->>'issuedAt')::TIMESTAMPTZ
 OR p#>'{outcomeAuthority,Policy}' IS DISTINCT FROM authority.definition OR p#>>'{outcomeAuthority,BundleDigest}' IS DISTINCT FROM authority.bundle_digest
 OR p#>>'{outcomeAuthority,RootKeyDigest}' IS DISTINCT FROM authority.root_key_digest OR decode(p->>'authorityEnvelope','base64') IS DISTINCT FROM authority.envelope
 OR p->'target' IS DISTINCT FROM jsonb_build_object('clusterID',proof#>>'{current,saved,context,challenge,clusterId}','clusterIdentity',proof#>>'{context,Expected,clusterIdentity}',
  'resourceID',proof#>>'{completion,Binding,ResourceID}','namespace',proof#>>'{current,saved,context,challenge,namespace}','deployment',proof#>>'{current,saved,context,challenge,name}',
  'container',proof#>>'{current,saved,context,challenge,container}','endpointDigest',proof#>>'{current,saved,context,challenge,endpointDigest}','leafSPKIDigest',proof#>>'{current,saved,context,challenge,leafSPKIDigest}','presence','absent')
 OR p#>>'{desired,profile}' IS DISTINCT FROM 'aprime/deployment-template-bytes/v1' OR p#>>'{desired,templateDigest}' IS DISTINCT FROM proof->>'templateDigest'
 OR decode(p#>>'{desired,template}','base64') IS DISTINCT FROM decode(proof->>'template','base64')
 OR p#>>'{witness,payloadType}' IS DISTINCT FROM 'application/vnd.aprime.observation.v1+json'
 OR decode(p#>>'{witness,payload}','base64') IS DISTINCT FROM decode(proof#>>'{current,saved,payload}','base64')
 OR decode(p#>>'{witness,envelope}','base64') IS DISTINCT FROM decode(proof#>>'{current,saved,envelope}','base64')
 OR decode(p#>>'{witness,responseBody}','base64') IS DISTINCT FROM decode(proof#>>'{current,responseBody}','base64')
 OR (p#>>'{witness,receivedAt}')::TIMESTAMPTZ IS DISTINCT FROM (proof#>>'{current,saved,receipt,receivedAt}')::TIMESTAMPTZ
 OR (p#>>'{witness,challengeExpiresAt}')::TIMESTAMPTZ IS DISTINCT FROM (proof#>>'{current,saved,context,challenge,expiresAt}')::TIMESTAMPTZ
 OR p#>>'{witness,maxAgeMilliseconds}' IS DISTINCT FROM proof#>>'{current,saved,context,maxAgeMilliseconds}' THEN
  RAISE EXCEPTION 'outcome payload context, proof or authority mismatch' USING ERRCODE='23514'; END IF;
 now_at:=clock_timestamp();
 IF now_at>=(proof#>>'{completion,Binding,ValidUntil}')::TIMESTAMPTZ OR now_at>=(authority.definition->>'notAfter')::TIMESTAMPTZ THEN
  RAISE EXCEPTION 'outcome proof or authority expired before freeze' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM pipeline_admission.frozen_outcome_payloads f WHERE f.command_id=cid AND f.attempt_id<>aid) THEN
  RAISE EXCEPTION 'outcome command ID already bound to another Attempt' USING ERRCODE='23505'; END IF;
 SELECT * INTO old FROM pipeline_admission.frozen_outcome_payloads f WHERE f.attempt_id=aid;
 IF FOUND THEN
  IF old.payload IS DISTINCT FROM bytes OR old.payload_digest IS DISTINCT FROM payload_digest OR old.signing_input_digest IS DISTINCT FROM signing_digest THEN
   RAISE EXCEPTION 'one immutable outcome payload per Attempt' USING ERRCODE='23514'; END IF;
  RETURN pipeline_admission.frozen_outcome_receipt(aid,TRUE);
 END IF;
 INSERT INTO pipeline_admission.frozen_outcome_payloads VALUES(aid,cid,fid,auth,authority.revision,authority.epoch,'application/vnd.in-toto+json',bytes,payload_digest,signing_digest,now_at,SESSION_USER,actor.role_oid);
 INSERT INTO pipeline_admission.outcome_freeze_events VALUES(aid,cid,payload_digest,now_at,SESSION_USER,actor.role_oid);
 RETURN pipeline_admission.frozen_outcome_receipt(aid,FALSE);
END $$;

CREATE FUNCTION pipeline_api.read_frozen_outcome(aid UUID) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.observation_principals; result JSONB;
BEGIN
 actor:=pipeline_admission.observation_actor('controller');
 SELECT pipeline_admission.frozen_outcome_receipt(aid,TRUE)||jsonb_build_object('PayloadType',f.payload_type,'Payload',encode(f.payload,'base64')) INTO result
 FROM pipeline_admission.frozen_outcome_payloads f JOIN pipeline_core.effect_attempts a USING(attempt_id)
 JOIN pipeline_admission.effects e USING(effect_id) JOIN pipeline_admission.plans p USING(plan_id) WHERE f.attempt_id=aid AND p.scope_id=actor.scope_id;
 IF result IS NULL THEN RAISE EXCEPTION 'frozen outcome not found in scope' USING ERRCODE='23514'; END IF;
 RETURN result;
END $$;

DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE (n.nspname='pipeline_admission' AND p.proname IN ('outcome_freeze_context','frozen_outcome_receipt')) OR
 (n.nspname='pipeline_api' AND p.proname IN ('set_outcome_authority','load_outcome_freeze','freeze_absence_outcome','read_frozen_outcome')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass name FROM pg_class c WHERE c.oid IN ('pipeline_admission.outcome_security_principals'::regclass,'pipeline_admission.outcome_authority_events'::regclass,'pipeline_admission.outcome_authority_heads'::regclass,'pipeline_admission.frozen_outcome_payloads'::regclass,'pipeline_admission.outcome_freeze_events'::regclass) LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.set_outcome_authority(BIGINT,JSONB,BYTEA,TEXT) TO pipeline_outcome_security;
GRANT EXECUTE ON FUNCTION pipeline_api.load_outcome_freeze(UUID,UUID),pipeline_api.freeze_absence_outcome(UUID,UUID,UUID,BYTEA,TEXT,TEXT),pipeline_api.read_frozen_outcome(UUID) TO pipeline_controller;
COMMENT ON TABLE pipeline_admission.outcome_security_principals IS 'Owner-enrolled outcome SecurityOperator LOGIN/OID/scope only; not Controller, Witness or the historical incident-responder capability.';
COMMENT ON TABLE pipeline_admission.outcome_authority_events IS 'Immutable outcome-purpose policy mirror/history. Separate epoch/revision, no Witness/artifact trust-state update. SQL verifies metadata/envelope binding, never root cryptography; runtime verifies external root pins.';
COMMENT ON TABLE pipeline_admission.outcome_authority_heads IS 'Current outcome policy pointer, SecurityOperator CAS only. Freeze holds SHARE through payload COMMIT; rotation/revocation waits. Not a database restore fence.';
COMMENT ON TABLE pipeline_admission.frozen_outcome_payloads IS 'Exactly one immutable unsigned Statement per Attempt, including exact policy and proof. Payload and DSSE PAE hashes are checked over raw bytes. No KMS call, signature or externally trusted result follows from a row.';
COMMENT ON TABLE pipeline_admission.outcome_freeze_events IS 'One immutable audit event atomically with the first payload insert; replay adds nothing. Failure rolls both back.';
COMMENT ON FUNCTION pipeline_api.set_outcome_authority(BIGINT,JSONB,BYTEA,TEXT) IS 'Registered outcome SecurityOperator metadata CAS; monotonic revision/epoch, advance epoch for rotation/revocation, never restore a revoked key. Root signature is verified independently by runtime; no other trust domain is changed.';
COMMENT ON FUNCTION pipeline_admission.outcome_freeze_context(UUID,UUID) IS 'Private RC scoped terminal/proof/Witness context plus current outcome-authority SHARE lock. Refresh time after waits; application must repeat actual root/Witness/CI verification under these locks.';
COMMENT ON FUNCTION pipeline_api.load_outcome_freeze(UUID,UUID) IS 'Controller preflight snapshot only; Commit reloads and verifies under its own RC transaction. A snapshot or draft is never a future signing permission.';
COMMENT ON FUNCTION pipeline_api.freeze_absence_outcome(UUID,UUID,UUID,BYTEA,TEXT,TEXT) IS 'Controller metadata writer: coherent current proof/authority, exact context and raw payload/PAE hashes; one immutable payload and audit event per Attempt. Equal replay returns canonical metadata, conflict refuses. Actual crypto is application responsibility. Lost COMMIT returns no receipt; no KMS/publication path exists here.';
COMMENT ON FUNCTION pipeline_admission.frozen_outcome_receipt(UUID,BOOLEAN) IS 'Private historical metadata projection, never a KMS/CI capability.';
COMMENT ON FUNCTION pipeline_api.read_frozen_outcome(UUID) IS 'Scoped historical exact-byte lookup by stable Attempt after uncertain COMMIT. It bypasses current freshness only to recover stored data; returns no current crypto assurance/sign permission. Missing does not prove an in-flight transaction cannot commit.';
COMMIT;
