-- The Tor route belongs to a MutateOwned session, not to the shared physical
-- cluster identity or the Observe endpoint. Existing pins remain direct.
BEGIN;
SET LOCAL ROLE pipeline_owner;

ALTER TABLE pipeline_admission.dispatch_session_pins
 ADD COLUMN transport_profile TEXT NOT NULL DEFAULT 'direct_mtls',
 ADD COLUMN tor_endpoint_digest TEXT,
 ADD CONSTRAINT dispatch_session_pin_route CHECK (
  (transport_profile='direct_mtls' AND tor_endpoint_digest IS NULL) OR
  (transport_profile='tor_exit_tls' AND tor_endpoint_digest IS NOT NULL AND tor_endpoint_digest ~ '^sha256:[0-9a-f]{64}$')
 );

-- Both coordinator APIs bind the actual issuer and its own current grant.
-- For Tor, issue_admitted_session must already have sealed the route digest
-- as config_digest. A pin cannot retrofit a different route onto that grant.
CREATE FUNCTION pipeline_admission.register_dispatch_session_pin(sid UUID, credential TEXT, profile TEXT, route_digest TEXT)
RETURNS VOID LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; grant_row pipeline_admission.session_grants;
 session pipeline_core.kube_sessions; admitted_profile TEXT; old pipeline_admission.dispatch_session_pins;
BEGIN
 actor:=pipeline_admission.actor('coordinator');
 SELECT * INTO grant_row FROM pipeline_admission.session_grants WHERE session_id=sid AND scope_id=actor.scope_id;
 IF NOT FOUND OR grant_row.purpose<>'worker' OR grant_row.issuer<>SESSION_USER OR grant_row.issuer_oid<>actor.role_oid OR
  credential IS NULL OR credential !~ '^sha256:[0-9a-f]{64}$' THEN
  RAISE EXCEPTION 'dispatch session capture denied' USING ERRCODE='42501'; END IF;
 SELECT i.transport INTO admitted_profile FROM pipeline_admission.intents i
  WHERE i.intent_id=grant_row.intent_id AND i.revision=grant_row.revision AND i.scope_id=grant_row.scope_id;
 IF profile IS DISTINCT FROM admitted_profile OR profile IS NULL OR profile NOT IN ('direct_mtls','tor_exit_tls') OR
  (profile='direct_mtls' AND route_digest IS NOT NULL) OR
  (profile='tor_exit_tls' AND (route_digest IS NULL OR route_digest !~ '^sha256:[0-9a-f]{64}$')) THEN
  RAISE EXCEPTION 'dispatch session profile or route mismatch' USING ERRCODE='23514'; END IF;
 session:=pipeline_admission.check_session(sid,grant_row.intent_id,grant_row.revision,'mutate_owned');
 IF profile='tor_exit_tls' AND route_digest IS DISTINCT FROM session.kubeconfig_digest THEN
  RAISE EXCEPTION 'dispatch Tor route differs from issued session' USING ERRCODE='23514'; END IF;

 INSERT INTO pipeline_admission.dispatch_session_pins(session_id,credential_digest,issuer,issuer_oid,transport_profile,tor_endpoint_digest)
  VALUES(sid,credential,SESSION_USER,actor.role_oid,profile,route_digest) ON CONFLICT(session_id) DO NOTHING;
 SELECT * INTO old FROM pipeline_admission.dispatch_session_pins WHERE session_id=sid;
 IF NOT FOUND OR ROW(old.credential_digest,old.issuer,old.issuer_oid,old.transport_profile,old.tor_endpoint_digest)
  IS DISTINCT FROM ROW(credential,SESSION_USER,actor.role_oid,profile,route_digest) THEN
  RAISE EXCEPTION 'dispatch session pin replay conflict' USING ERRCODE='23514'; END IF;
END $$;

CREATE OR REPLACE FUNCTION pipeline_api.pin_dispatch_session(sid UUID, credential TEXT) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 PERFORM pipeline_admission.register_dispatch_session_pin(sid,credential,'direct_mtls',NULL);
END $$;

CREATE FUNCTION pipeline_api.pin_tor_dispatch_session(sid UUID, credential TEXT, route_digest TEXT) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 PERFORM pipeline_admission.register_dispatch_session_pin(sid,credential,'tor_exit_tls',route_digest);
END $$;

-- Discard default non-owner grants on the new entry points. Existing direct
-- pin and private binding functions keep their original ACLs and owners.
DO $$
DECLARE obj RECORD; acl RECORD;
BEGIN
 FOR obj IN SELECT oid,oid::regprocedure AS signature FROM pg_proc WHERE oid IN (
  'pipeline_admission.register_dispatch_session_pin(uuid,text,text,text)'::regprocedure,
  'pipeline_api.pin_tor_dispatch_session(uuid,text,text)'::regprocedure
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
GRANT EXECUTE ON FUNCTION pipeline_api.pin_tor_dispatch_session(UUID,TEXT,TEXT) TO pipeline_coordinator;

-- Reserve, marker commit, consume and the final post-TLS check all rebuild
-- this same binding. The Tor route replaces only the command endpoint digest.
CREATE OR REPLACE FUNCTION pipeline_admission.dispatch_binding(aid UUID,lid UUID,command UUID) RETURNS JSONB
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE lane pipeline_admission.dispatch_lanes; p pipeline_admission.plans; at pipeline_core.effect_attempts;
 eff pipeline_admission.effects; h pipeline_core.deployment_plans; g pipeline_audit.guard_decisions;
 accepted pipeline_core.accepted_intents; intent pipeline_admission.intents; session pipeline_core.kube_sessions;
 cluster pipeline_core.cluster_identities; gate aprime_gate.gates; owner TEXT; pin pipeline_admission.dispatch_session_pins; frozen JSONB; captured JSONB; result JSONB;
BEGIN
 SELECT * INTO lane FROM pipeline_admission.dispatch_lanes WHERE lane_id=lid;
 SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid;
 SELECT * INTO eff FROM pipeline_admission.effects WHERE effect_id=at.effect_id;
 PERFORM pipeline_admission.lock_operation_context(eff.plan_id);
 SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=eff.plan_id;
 PERFORM pipeline_admission.lock_head(p.intent_id,p.revision);
 IF p.scope_id IS DISTINCT FROM lane.scope_id THEN RAISE EXCEPTION 'dispatch admitted scope mismatch' USING ERRCODE='42501'; END IF;
 SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
 SELECT * INTO g FROM pipeline_audit.guard_decisions WHERE attempt_id=aid;
 IF NOT FOUND OR g.decision<>'allow' THEN RAISE EXCEPTION 'dispatch admitted Allow required' USING ERRCODE='23514'; END IF;
 IF at.state='executing' THEN
  p:=pipeline_admission.check_dispatched_guard(aid);
 ELSE
  p:=pipeline_admission.check_plan(eff.plan_id);
  PERFORM pipeline_admission.check_guard(g);
 END IF;
 session:=pipeline_admission.attempt_session(aid,at.executor_epoch,p.intent_id,p.revision);
 IF NOT EXISTS(SELECT 1 FROM pipeline_admission.attempt_sessions WHERE attempt_id=aid AND login=lane.worker_login AND login_oid=lane.worker_oid) THEN
  RAISE EXCEPTION 'dispatch beneficiary mismatch' USING ERRCODE='42501'; END IF;
 SELECT * INTO pin FROM pipeline_admission.dispatch_session_pins WHERE session_id=session.kube_session_id;
 IF NOT FOUND OR NOT EXISTS(SELECT 1 FROM pipeline_admission.principals WHERE login=pin.issuer AND role_oid=pin.issuer_oid AND purpose='coordinator' AND role_oid=login::regrole::OID) THEN
  RAISE EXCEPTION 'dispatch captured session pin missing' USING ERRCODE='23514'; END IF;
 SELECT * INTO h FROM pipeline_core.deployment_plans WHERE plan_id=p.plan_id;
 SELECT * INTO accepted FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision;
 SELECT * INTO intent FROM pipeline_admission.intents WHERE intent_id=p.intent_id AND revision=p.revision;
 SELECT * INTO cluster FROM pipeline_core.cluster_identities WHERE cluster_identity_id=accepted.cluster_identity_id;
 SELECT * INTO gate FROM aprime_gate.gates WHERE store_uuid=lane.store_uuid AND cluster_id=lane.cluster_id;
 owner:=accepted.owner_instance_id::TEXT;
 IF intent.transport IS DISTINCT FROM pin.transport_profile OR
  (pin.transport_profile='tor_exit_tls' AND pin.tor_endpoint_digest IS DISTINCT FROM session.kubeconfig_digest) OR
  cluster.cluster_identity_id IS DISTINCT FROM lane.cluster_id OR
  NOT EXISTS(SELECT 1 FROM aprime_gate.scopes WHERE store_uuid=lane.store_uuid AND cluster_id=lane.cluster_id AND domain_id=lane.domain_id
   AND placement_id=lane.placement_id AND coordination_id=lane.coordination_id AND namespace=accepted.namespace AND deployment=accepted.workload_name AND NOT needs_recheck) OR
  NOT EXISTS(SELECT 1 FROM pipeline_core.plan_resources r WHERE r.plan_id=p.plan_id AND r.ordinal=eff.ordinal AND r.intended_effect='create'
   AND r.preflight_status='absent' AND r.expected_uid IS NULL AND r.expected_resource_version IS NULL AND r.requested_owner_id=accepted.owner_instance_id) OR
  NOT EXISTS(SELECT 1 FROM pipeline_audit.observations WHERE observation_id=g.observation_id AND target_health='missing') THEN
  RAISE EXCEPTION 'dispatch Create target, route or precondition mismatch' USING ERRCODE='23514'; END IF;
 frozen:=pipeline_admission.release_record(accepted.artifact_authorization_id,p.scope_id);
 IF pin.transport_profile='tor_exit_tls' AND (
  frozen#>>'{expected,transportProfile}' IS DISTINCT FROM pin.transport_profile OR
  frozen#>>'{expected,canonicalizationVersion}' IS DISTINCT FROM 'aprime/deployment-template-bytes/v2') THEN
  RAISE EXCEPTION 'dispatch Tor requires a qualified v2 release' USING ERRCODE='23514'; END IF;
 captured:=jsonb_build_object('ID',session.kube_session_id,'Digest',session.session_digest,'CredentialDigest',pin.credential_digest,
  'Capability','mutate_owned','ClusterIdentity',cluster.identity_digest,
  'EndpointDigest',CASE WHEN pin.transport_profile='tor_exit_tls' THEN pin.tor_endpoint_digest ELSE cluster.endpoint_digest END,
  'LeafSPKIDigest',cluster.ca_or_spki_digest,'Profile',pin.transport_profile);
 result:=jsonb_build_object('Key',jsonb_build_object('Store',jsonb_build_object('UUID',lane.store_uuid,'SchemaVersion',1,'CanonicalizationVersion',1),
  'Scope',jsonb_build_object('ControlDomainID',lane.domain_id,'PlacementID',lane.placement_id,'CoordinationID',lane.coordination_id),
  'WorkerID',(SELECT worker_id FROM aprime_gate.principals WHERE login=lane.executor_login),'Epoch',at.executor_epoch,
  'Identity',jsonb_build_object('OperationID',p.operation_id,'EffectID',eff.effect_id,'PlanID',p.plan_id)),
  'AttemptID',aid,'CommandRef',command,'GuardRef',g.guard_decision_id,'ReservationRef',command,
  'Generation',jsonb_build_object('Version',gate.gate_version,'AdmissionEpoch',gate.admission_epoch),'RosterVersion',gate.roster_version,'ClusterGeneration',gate.cluster_generation,
  'PlanDigest',h.plan_digest,'ActionDigest',eff.action_digest,'PreconditionDigest',eff.precondition_digest,'Kind','create','OwnerRef',owner,'OwnerAnnotation',lane.owner_annotation,
  'Session',captured,'Context',jsonb_build_object('Expected',frozen->'expected','Intent',(frozen->'document')-'template_hex'));
 RETURN jsonb_build_object('command',result,'template',encode(intent.template,'base64'),
  'release',jsonb_build_object('Envelope',frozen->'envelope','Payload',frozen->'payload','PayloadDigest',frozen->'payloadDigest'),
  'guardDecision',g.decision,'guardNotAfter',g.valid_until,'sessionNotAfter',session.valid_until);
END $$;

COMMENT ON FUNCTION pipeline_api.pin_dispatch_session(UUID,TEXT) IS
 'Coordinator only: pin its own live direct mTLS MutateOwned session to one credential digest.';
COMMENT ON FUNCTION pipeline_api.pin_tor_dispatch_session(UUID,TEXT,TEXT) IS
 'Coordinator only: pin its own live Tor exit MutateOwned session to a credential digest and the route digest already sealed by issue_admitted_session. Actual TLS and current policy are checked at the PEP.';
COMMENT ON FUNCTION pipeline_admission.dispatch_binding(UUID,UUID,UUID) IS
 'Private exact projection from admitted immutable bytes and live Guard/session/plan/target. Supports absent Create with direct mTLS or an issued and pinned Tor exit route for a v2 release. SQL verifies no signature.';
COMMIT;
