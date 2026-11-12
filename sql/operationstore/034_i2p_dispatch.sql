-- Extend the existing MutateOwned dispatch pin to the native I2P route.
-- Direct and Tor command projections retain their previous values.
BEGIN;
SET LOCAL ROLE pipeline_owner;

ALTER TABLE pipeline_admission.intents
 DROP CONSTRAINT intents_transport_check,
 ADD CONSTRAINT intents_transport_check CHECK(transport IN ('direct_mtls','tor_exit_tls','tor_onion_mtls','i2p_destination_tls'));

ALTER TABLE pipeline_admission.dispatch_session_pins RENAME COLUMN tor_endpoint_digest TO route_endpoint_digest;
ALTER TABLE pipeline_admission.dispatch_session_pins
 DROP CONSTRAINT dispatch_session_pin_route,
 ADD CONSTRAINT dispatch_session_pin_route CHECK (
  (transport_profile='direct_mtls' AND route_endpoint_digest IS NULL) OR
  (transport_profile IN ('tor_exit_tls','i2p_destination_tls') AND route_endpoint_digest IS NOT NULL
   AND route_endpoint_digest ~ '^sha256:[0-9a-f]{64}$')
 );

-- A coordinator pins its own live worker grant. Overlay routes must already
-- have been committed as config_digest at session issuance.
CREATE OR REPLACE FUNCTION pipeline_admission.register_dispatch_session_pin(sid UUID, credential TEXT, profile TEXT, route_digest TEXT)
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
 IF profile IS DISTINCT FROM admitted_profile OR profile IS NULL OR profile NOT IN ('direct_mtls','tor_exit_tls','i2p_destination_tls') OR
  (profile='direct_mtls' AND route_digest IS NOT NULL) OR
  (profile<>'direct_mtls' AND (route_digest IS NULL OR route_digest !~ '^sha256:[0-9a-f]{64}$')) THEN
  RAISE EXCEPTION 'dispatch session profile or route mismatch' USING ERRCODE='23514'; END IF;
 session:=pipeline_admission.check_session(sid,grant_row.intent_id,grant_row.revision,'mutate_owned');
 IF profile<>'direct_mtls' AND route_digest IS DISTINCT FROM session.kubeconfig_digest THEN
  RAISE EXCEPTION 'dispatch route differs from issued session' USING ERRCODE='23514'; END IF;

 INSERT INTO pipeline_admission.dispatch_session_pins(session_id,credential_digest,issuer,issuer_oid,transport_profile,route_endpoint_digest)
  VALUES(sid,credential,SESSION_USER,actor.role_oid,profile,route_digest) ON CONFLICT(session_id) DO NOTHING;
 SELECT * INTO old FROM pipeline_admission.dispatch_session_pins WHERE session_id=sid;
 IF NOT FOUND OR ROW(old.credential_digest,old.issuer,old.issuer_oid,old.transport_profile,old.route_endpoint_digest)
  IS DISTINCT FROM ROW(credential,SESSION_USER,actor.role_oid,profile,route_digest) THEN
  RAISE EXCEPTION 'dispatch session pin replay conflict' USING ERRCODE='23514'; END IF;
END $$;

CREATE FUNCTION pipeline_api.pin_i2p_dispatch_session(sid UUID, credential TEXT, route_digest TEXT) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 PERFORM pipeline_admission.register_dispatch_session_pin(sid,credential,'i2p_destination_tls',route_digest);
END $$;

-- Discard all inherited non-owner grants on the new entry point. Replacing
-- existing functions above or below keeps their original ownership and ACLs.
DO $$
DECLARE acl RECORD;
BEGIN
 FOR acl IN SELECT a.grantee FROM pg_proc p
  CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
  WHERE p.oid='pipeline_api.pin_i2p_dispatch_session(uuid,text,text)'::regprocedure AND a.grantee<>p.proowner
 LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION pipeline_api.pin_i2p_dispatch_session(uuid,text,text) FROM %s',
   CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.pin_i2p_dispatch_session(UUID,TEXT,TEXT) TO pipeline_coordinator;

-- The same binding is rebuilt at reserve, marker commit, consume and the
-- final pre-write recheck. The shared cluster identity retains its endpoint.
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
  (pin.transport_profile<>'direct_mtls' AND pin.route_endpoint_digest IS DISTINCT FROM session.kubeconfig_digest) OR
  cluster.cluster_identity_id IS DISTINCT FROM lane.cluster_id OR
  NOT EXISTS(SELECT 1 FROM aprime_gate.scopes WHERE store_uuid=lane.store_uuid AND cluster_id=lane.cluster_id AND domain_id=lane.domain_id
   AND placement_id=lane.placement_id AND coordination_id=lane.coordination_id AND namespace=accepted.namespace AND deployment=accepted.workload_name AND NOT needs_recheck) OR
  NOT EXISTS(SELECT 1 FROM pipeline_core.plan_resources r WHERE r.plan_id=p.plan_id AND r.ordinal=eff.ordinal AND r.intended_effect='create'
   AND r.preflight_status='absent' AND r.expected_uid IS NULL AND r.expected_resource_version IS NULL AND r.requested_owner_id=accepted.owner_instance_id) OR
  NOT EXISTS(SELECT 1 FROM pipeline_audit.observations WHERE observation_id=g.observation_id AND target_health='missing') THEN
  RAISE EXCEPTION 'dispatch Create target, route or precondition mismatch' USING ERRCODE='23514'; END IF;
 frozen:=pipeline_admission.release_record(accepted.artifact_authorization_id,p.scope_id);
 IF pin.transport_profile<>'direct_mtls' AND (
  frozen#>>'{expected,transportProfile}' IS DISTINCT FROM pin.transport_profile OR
  frozen#>>'{expected,canonicalizationVersion}' IS DISTINCT FROM 'aprime/deployment-template-bytes/v2') THEN
  RAISE EXCEPTION 'overlay dispatch requires a qualified v2 release' USING ERRCODE='23514'; END IF;
 captured:=jsonb_build_object('ID',session.kube_session_id,'Digest',session.session_digest,'CredentialDigest',pin.credential_digest,
  'Capability','mutate_owned','ClusterIdentity',cluster.identity_digest,
  'EndpointDigest',CASE WHEN pin.transport_profile='direct_mtls' THEN cluster.endpoint_digest ELSE pin.route_endpoint_digest END,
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

COMMENT ON COLUMN pipeline_admission.dispatch_session_pins.route_endpoint_digest IS
 'Route digest sealed at issuance for a Tor or I2P MutateOwned grant. Direct grants use the cluster endpoint.';
COMMENT ON FUNCTION pipeline_api.pin_i2p_dispatch_session(UUID,TEXT,TEXT) IS
 'Coordinator only: pin its own current I2P MutateOwned session to a credential digest and the SAM/Destination route digest already sealed at issuance. Mismatch or conflicting replay refuses.';
COMMENT ON FUNCTION pipeline_admission.dispatch_binding(UUID,UUID,UUID) IS
 'Private exact projection from admitted immutable bytes and current Guard/session/plan/target. Overlay routes require an issued route pin and qualified v2 release metadata. The PEP independently verifies signatures and TLS.';
COMMIT;
