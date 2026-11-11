-- Create-only bridge from admitted 001-014 work to dispatchgate 001 + 003.
-- Install only on an owned, quiescent conformance store. Enrollment/Open and
-- external trust/session capture are explicit operator/coordinator authority.
-- No historical preparation is qualified; existing cancellation's cohosting
-- refusal remains conservative. No outcome or Kubernetes fencing is introduced.
BEGIN;
DO $$ BEGIN
 IF to_regprocedure('pipeline_admission.require_release_intent(uuid,bigint,boolean)') IS NULL OR
    to_regprocedure('aprime_gate.executor_snapshot(uuid,integer,integer,uuid,uuid)') IS NULL THEN
  RAISE EXCEPTION 'dispatch bridge requires operationstore 014 and gate 003' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM aprime_gate.prepared_attempts) OR EXISTS(SELECT 1 FROM pipeline_admission.plans) THEN
  RAISE EXCEPTION 'dispatch bridge requires no prepared or admitted work' USING ERRCODE='23514'; END IF;
END $$;
CREATE ROLE pipeline_pep_executor NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_pep_executor;
GRANT USAGE ON SCHEMA aprime_gate,aprime_gate_api TO pipeline_owner;
GRANT SELECT ON ALL TABLES IN SCHEMA aprime_gate TO pipeline_owner;
GRANT REFERENCES ON aprime_gate.scopes,aprime_gate.principals TO pipeline_owner;
GRANT INSERT ON aprime_gate.prepared_attempts,aprime_gate.reservations,aprime_gate.executor_preparation_pins TO pipeline_owner;
GRANT INSERT,UPDATE ON aprime_gate.claims TO pipeline_owner;
GRANT EXECUTE ON FUNCTION aprime_gate_api.commit_marker(UUID,INTEGER,INTEGER,UUID,TEXT,TEXT,TEXT,TEXT,TEXT,BIGINT,BIGINT,BIGINT,BIGINT,BIGINT,TEXT,TEXT,TEXT) TO pipeline_owner;
CREATE FUNCTION aprime_gate.lock_admission_bridge(store UUID,cluster UUID) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 PERFORM aprime_gate.lock_store(store,1,1);
 PERFORM 1 FROM aprime_gate.gates WHERE store_uuid=store AND cluster_id=cluster FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'dispatch gate missing' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM aprime_gate.claims WHERE store_uuid=store AND cluster_id=cluster FOR UPDATE;
END $$;
ALTER FUNCTION aprime_gate.lock_admission_bridge(UUID,UUID) OWNER TO aprime_gate_owner;
SET LOCAL ROLE pipeline_owner;

CREATE TABLE pipeline_admission.dispatch_lanes(
 lane_id UUID PRIMARY KEY,scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
 store_uuid UUID NOT NULL,cluster_id UUID NOT NULL,domain_id TEXT NOT NULL,placement_id TEXT NOT NULL,coordination_id TEXT NOT NULL,
 worker_login NAME NOT NULL REFERENCES pipeline_admission.principals,worker_oid OID NOT NULL,
 executor_login NAME NOT NULL REFERENCES aprime_gate.principals,executor_oid OID NOT NULL,
 owner_annotation TEXT NOT NULL CHECK(owner_annotation<>''),
 FOREIGN KEY(store_uuid,cluster_id,domain_id,placement_id,coordination_id) REFERENCES aprime_gate.scopes,
 UNIQUE(store_uuid,cluster_id,domain_id,placement_id,coordination_id)
);
CREATE TABLE pipeline_admission.dispatch_session_pins(
 session_id UUID PRIMARY KEY REFERENCES pipeline_admission.session_grants,
 credential_digest TEXT NOT NULL CHECK(credential_digest ~ '^sha256:[0-9a-f]{64}$'),
 issuer NAME NOT NULL,issuer_oid OID NOT NULL
);
CREATE TABLE pipeline_admission.dispatch_budgets(
 episode_id UUID PRIMARY KEY REFERENCES pipeline_core.recovery_episodes,
 intent_id UUID NOT NULL,revision BIGINT NOT NULL,session_id UUID NOT NULL REFERENCES pipeline_admission.session_grants,
 attempts_limit BIGINT NOT NULL,contacts_limit BIGINT NOT NULL,ttl_ms INTEGER NOT NULL,
 UNIQUE(intent_id,revision),FOREIGN KEY(intent_id,revision) REFERENCES pipeline_admission.intents
);
CREATE TABLE pipeline_admission.dispatch_preparations(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_core.effect_attempts,lane_id UUID NOT NULL REFERENCES pipeline_admission.dispatch_lanes,
 command_id UUID NOT NULL UNIQUE,episode_id UUID NOT NULL REFERENCES pipeline_admission.dispatch_budgets,
 reserved_version BIGINT NOT NULL,binding JSONB NOT NULL
);
CREATE TABLE pipeline_admission.dispatch_markers(
 attempt_id UUID PRIMARY KEY REFERENCES pipeline_admission.dispatch_preparations,
 marker_id UUID NOT NULL UNIQUE,executing_version BIGINT NOT NULL
);
DO $$ DECLARE tab TEXT; BEGIN
 FOREACH tab IN ARRAY ARRAY['dispatch_lanes','dispatch_session_pins','dispatch_budgets','dispatch_preparations','dispatch_markers'] LOOP
  EXECUTE format('CREATE TRIGGER immutable_dispatch BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.%I FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row()',tab);
 END LOOP;
END $$;

-- All bridge calls use gate parent -> claim -> head/Operation/plan/Attempt ->
-- session/trust -> budgets. Existing admission functions never lock the gate;
-- existing conservative cancellation refuses cohosting and is not weakened.
CREATE FUNCTION pipeline_admission.lock_dispatch_lane(lid UUID) RETURNS pipeline_admission.dispatch_lanes
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE lane pipeline_admission.dispatch_lanes; membership aprime_gate.scopes; store pipeline_core.store_metadata;
BEGIN
 SELECT * INTO lane FROM pipeline_admission.dispatch_lanes WHERE lane_id=lid;
 IF NOT FOUND THEN RAISE EXCEPTION 'dispatch lane missing' USING ERRCODE='23514'; END IF;
 PERFORM aprime_gate.lock_admission_bridge(lane.store_uuid,lane.cluster_id);
 SELECT * INTO membership FROM aprime_gate.scopes WHERE store_uuid=lane.store_uuid AND cluster_id=lane.cluster_id
  AND domain_id=lane.domain_id AND placement_id=lane.placement_id AND coordination_id=lane.coordination_id;
 SELECT * INTO store FROM pipeline_core.store_metadata WHERE singleton_id FOR SHARE;
 IF store.store_uuid IS DISTINCT FROM lane.store_uuid OR store.schema_version IS DISTINCT FROM 1 OR store.canonicalization_version IS DISTINCT FROM 'canon-v1' OR
  NOT EXISTS(SELECT 1 FROM pipeline_admission.scopes s JOIN pipeline_admission.release_domains d USING(scope_id)
   WHERE s.scope_id=lane.scope_id AND s.cluster_id=lane.cluster_id AND s.namespace=membership.namespace AND d.control_domain_id=lane.domain_id) OR
  NOT EXISTS(SELECT 1 FROM pipeline_admission.principals WHERE login=lane.worker_login AND role_oid=lane.worker_oid AND purpose='worker' AND scope_id=lane.scope_id AND role_oid=login::regrole::OID) OR
  NOT EXISTS(SELECT 1 FROM aprime_gate.principals p JOIN aprime_gate.executor_oid_pins o USING(login)
   JOIN aprime_gate.executor_scopes s USING(login) WHERE p.login=lane.executor_login AND p.purpose='executor'
    AND o.role_oid=lane.executor_oid AND o.role_oid=p.login::regrole::OID AND s.store_uuid=lane.store_uuid AND s.cluster_id=lane.cluster_id
    AND s.domain_id=lane.domain_id AND s.placement_id=lane.placement_id AND s.coordination_id=lane.coordination_id) THEN
  RAISE EXCEPTION 'dispatch lane identity, scope or OID mismatch' USING ERRCODE='42501'; END IF;
 RETURN lane;
END $$;

CREATE FUNCTION pipeline_api.pin_dispatch_session(sid UUID, credential TEXT) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; grant_row pipeline_admission.session_grants; old pipeline_admission.dispatch_session_pins;
BEGIN
 actor:=pipeline_admission.actor('coordinator');
 SELECT * INTO grant_row FROM pipeline_admission.session_grants WHERE session_id=sid AND scope_id=actor.scope_id;
 IF NOT FOUND OR grant_row.purpose<>'worker' OR grant_row.issuer<>SESSION_USER OR grant_row.issuer_oid<>actor.role_oid OR credential IS NULL OR credential !~ '^sha256:[0-9a-f]{64}$' THEN
  RAISE EXCEPTION 'dispatch session capture denied' USING ERRCODE='42501'; END IF;
 PERFORM pipeline_admission.check_session(sid,grant_row.intent_id,grant_row.revision,'mutate_owned');
 SELECT * INTO old FROM pipeline_admission.dispatch_session_pins WHERE session_id=sid;
 IF FOUND THEN
  IF ROW(old.credential_digest,old.issuer,old.issuer_oid) IS DISTINCT FROM ROW(credential,SESSION_USER,actor.role_oid) THEN
   RAISE EXCEPTION 'dispatch session pin replay conflict' USING ERRCODE='23514'; END IF;
  RETURN;
 END IF;
 INSERT INTO pipeline_admission.dispatch_session_pins VALUES(sid,credential,SESSION_USER,actor.role_oid);
END $$;

CREATE FUNCTION pipeline_api.fund_dispatch_budget(ep UUID,iid UUID,rev BIGINT,sid UUID,attempts BIGINT,contacts BIGINT,ttl INTEGER) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; intent pipeline_admission.intents; old pipeline_admission.dispatch_budgets; captured TIMESTAMPTZ;
BEGIN
 actor:=pipeline_admission.actor('coordinator');intent:=pipeline_admission.lock_head(iid,rev);
 IF actor.scope_id<>intent.scope_id OR attempts IS NULL OR contacts IS NULL OR attempts<0 OR contacts<0 OR ttl IS NULL OR ttl<1 OR ttl>600000 OR ep IS NULL THEN
  RAISE EXCEPTION 'dispatch budget authority or bounds denied' USING ERRCODE='42501'; END IF;
 PERFORM pipeline_admission.check_session(sid,iid,rev,'mutate_owned');
 SELECT * INTO old FROM pipeline_admission.dispatch_budgets WHERE intent_id=iid AND revision=rev;
 IF FOUND THEN
  IF ROW(old.episode_id,old.session_id,old.attempts_limit,old.contacts_limit,old.ttl_ms) IS DISTINCT FROM ROW(ep,sid,attempts,contacts,ttl) THEN
   RAISE EXCEPTION 'dispatch budget replay conflict' USING ERRCODE='23514'; END IF;
  RETURN;
 END IF;
 captured:=clock_timestamp();
 INSERT INTO pipeline_core.recovery_episodes(episode_id,intent_id,intent_revision,kube_session_id,started_at,deadline_at,state)
  VALUES(ep,iid,rev,sid,captured,captured+make_interval(secs=>ttl/1000.0),'active');
 INSERT INTO pipeline_core.budget_accounts(budget_id,episode_id,budget_kind,limit_value,state)
  VALUES(gen_random_uuid(),ep,'attempts',attempts,'open'),(gen_random_uuid(),ep,'network_contacts',contacts,'open');
 INSERT INTO pipeline_admission.dispatch_budgets VALUES(ep,iid,rev,sid,attempts,contacts,ttl);
END $$;

-- One attempt and one Kubernetes contact per Create. Counters must equal the
-- complete reservation ledger, not caller-supplied availability or a gate bool.
CREATE FUNCTION pipeline_admission.check_dispatch_budget(ep UUID,aid UUID,expected TEXT) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE account pipeline_core.budget_accounts; n INTEGER:=0;
BEGIN
 PERFORM 1 FROM pipeline_core.recovery_episodes WHERE episode_id=ep AND state='active' AND deadline_at>clock_timestamp() FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'dispatch budget episode expired or closed' USING ERRCODE='23514'; END IF;
 IF (expected='new' AND EXISTS(SELECT 1 FROM pipeline_core.budget_reservations WHERE attempt_id=aid)) OR
  (expected<>'new' AND (SELECT count(*) FROM pipeline_core.budget_reservations WHERE attempt_id=aid)<>2) THEN
  RAISE EXCEPTION 'dispatch reservation set mismatch' USING ERRCODE='23514'; END IF;
 FOR account IN SELECT * FROM pipeline_core.budget_accounts WHERE episode_id=ep ORDER BY budget_id FOR UPDATE LOOP
  n:=n+1;
  IF account.budget_kind NOT IN ('attempts','network_contacts') OR account.state<>'open' OR
   account.limit_value IS DISTINCT FROM (SELECT CASE account.budget_kind WHEN 'attempts' THEN attempts_limit ELSE contacts_limit END FROM pipeline_admission.dispatch_budgets WHERE episode_id=ep) OR
   account.reserved_value IS DISTINCT FROM (SELECT coalesce(sum(amount),0) FROM pipeline_core.budget_reservations WHERE budget_id=account.budget_id AND state='reserved') OR
   account.consumed_value IS DISTINCT FROM (SELECT coalesce(sum(amount),0) FROM pipeline_core.budget_reservations WHERE budget_id=account.budget_id AND state='consumed') OR
   (expected='new' AND (account.limit_value-account.reserved_value-account.consumed_value<1 OR EXISTS(SELECT 1 FROM pipeline_core.budget_reservations WHERE budget_id=account.budget_id AND attempt_id=aid))) OR
   (expected<>'new' AND NOT EXISTS(SELECT 1 FROM pipeline_core.budget_reservations WHERE budget_id=account.budget_id AND attempt_id=aid AND amount=1 AND state=expected)) THEN
   RAISE EXCEPTION 'dispatch budget ledger or availability mismatch' USING ERRCODE='23514'; END IF;
 END LOOP;
 IF n<>2 OR expected NOT IN ('new','reserved','consumed') THEN RAISE EXCEPTION 'dispatch budget profile incomplete' USING ERRCODE='23514'; END IF;
END $$;

-- Existing check_guard correctly requires active admission. After the real
-- write-ahead marker, 010 projects Operation to indeterminate. Recheck that exact
-- sent Attempt without reopening active admission or weakening any old API.
CREATE FUNCTION pipeline_admission.check_dispatched_guard(aid UUID) RETURNS pipeline_admission.plans
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE p pipeline_admission.plans; at pipeline_core.effect_attempts; e pipeline_admission.effects;
 h pipeline_core.deployment_plans; op pipeline_core.operations; ai pipeline_core.accepted_intents;
 g pipeline_audit.guard_decisions; session pipeline_core.kube_sessions; observation pipeline_audit.observations;
BEGIN
 SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid;
 SELECT * INTO e FROM pipeline_admission.effects WHERE effect_id=at.effect_id;
 SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=e.plan_id;
 SELECT * INTO h FROM pipeline_core.deployment_plans WHERE plan_id=p.plan_id;
 SELECT * INTO op FROM pipeline_core.operations WHERE operation_id=p.operation_id;
 SELECT * INTO ai FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision;
 SELECT * INTO g FROM pipeline_audit.guard_decisions WHERE attempt_id=aid;
 IF at.state<>'executing' OR at.dispatch_status<>'may_have_been_sent' OR p.stage<>'sealed' OR op.state<>'indeterminate' OR op.action<>'deploy' OR
  EXISTS(SELECT 1 FROM pipeline_admission.operation_closures WHERE operation_id=p.operation_id) OR
  ROW(h.intent_id,h.intent_revision,op.intent_id,op.intent_revision) IS DISTINCT FROM ROW(p.intent_id,p.revision,p.intent_id,p.revision) OR
  h.kube_session_id IS NOT NULL OR op.kube_session_id IS NOT NULL OR h.canonicalization_version<>'admission-v2' OR op.idempotency_version<>'admission-v2' OR
  h.digest_algorithm<>'sha256' OR op.desired_effect_digest IS DISTINCT FROM h.plan_digest OR g.decision IS DISTINCT FROM 'allow' THEN
  RAISE EXCEPTION 'dispatch sent plan or Operation context rejected' USING ERRCODE='23514'; END IF;
 PERFORM pipeline_admission.check_bindings(p.plan_id,TRUE);
 PERFORM pipeline_admission.require_release_intent(p.intent_id,p.revision);
 PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id AND current_epoch=g.trust_epoch AND NOT emergency_lockdown FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'dispatch current trust rejected' USING ERRCODE='23514'; END IF;
 session:=pipeline_admission.attempt_session(aid,at.executor_epoch,p.intent_id,p.revision);
 IF ROW(g.plan_digest,g.action_digest,g.target_precondition_digest,g.session_digest,g.executor_epoch,g.artifact_authorization_id,g.policy_digest) IS DISTINCT FROM
  ROW(h.plan_digest,e.action_digest,e.precondition_digest,session.session_digest,at.executor_epoch,ai.artifact_authorization_id,ai.guard_policy_digest) OR
  NOT EXISTS(SELECT 1 FROM pipeline_security.guard_policy_artifacts WHERE policy_id=g.policy_id AND policy_digest=ai.guard_policy_digest) THEN
  RAISE EXCEPTION 'dispatch current Guard context rejected' USING ERRCODE='23514'; END IF;
 SELECT ob.* INTO observation FROM pipeline_audit.observations ob JOIN pipeline_admission.observations origin USING(observation_id)
  JOIN pipeline_core.effects effect ON effect.effect_id=e.effect_id AND effect.resource_id=ob.resource_id
  WHERE ob.observation_id=g.observation_id AND origin.scope_id=p.scope_id;
 IF NOT FOUND OR observation.observation_digest IS DISTINCT FROM g.observation_digest OR observation.freshness<>'fresh' OR observation.clock_status<>'trusted' OR
  observation.stale_after<=clock_timestamp() OR g.valid_until<=clock_timestamp() THEN
  RAISE EXCEPTION 'dispatch current observation or Guard expired' USING ERRCODE='23514'; END IF;
 PERFORM pipeline_admission.check_session(observation.kube_session_id,p.intent_id,p.revision,'observe');
 RETURN p;
END $$;

-- Build from actual admitted rows only. Caller cannot replace Context/template,
-- plan/action/precondition digests, Guard, session, owner or target bindings.
CREATE FUNCTION pipeline_admission.dispatch_binding(aid UUID,lid UUID,command UUID) RETURNS JSONB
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
 IF intent.transport<>'direct_mtls' OR cluster.cluster_identity_id IS DISTINCT FROM lane.cluster_id OR
  NOT EXISTS(SELECT 1 FROM aprime_gate.scopes WHERE store_uuid=lane.store_uuid AND cluster_id=lane.cluster_id AND domain_id=lane.domain_id
   AND placement_id=lane.placement_id AND coordination_id=lane.coordination_id AND namespace=accepted.namespace AND deployment=accepted.workload_name AND NOT needs_recheck) OR
  NOT EXISTS(SELECT 1 FROM pipeline_core.plan_resources r WHERE r.plan_id=p.plan_id AND r.ordinal=eff.ordinal AND r.intended_effect='create'
   AND r.preflight_status='absent' AND r.expected_uid IS NULL AND r.expected_resource_version IS NULL AND r.requested_owner_id=accepted.owner_instance_id) OR
  NOT EXISTS(SELECT 1 FROM pipeline_audit.observations WHERE observation_id=g.observation_id AND target_health='missing') THEN
  RAISE EXCEPTION 'dispatch Create target, route or precondition mismatch' USING ERRCODE='23514'; END IF;
 frozen:=pipeline_admission.release_record(accepted.artifact_authorization_id,p.scope_id);
 captured:=jsonb_build_object('ID',session.kube_session_id,'Digest',session.session_digest,'CredentialDigest',pin.credential_digest,
  'Capability','mutate_owned','ClusterIdentity',cluster.identity_digest,'EndpointDigest',cluster.endpoint_digest,'LeafSPKIDigest',cluster.ca_or_spki_digest,'Profile',intent.transport);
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

CREATE FUNCTION pipeline_api.reserve_admitted_dispatch(aid UUID,lid UUID,command UUID,ep UUID,expected_version BIGINT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE lane pipeline_admission.dispatch_lanes; at pipeline_core.effect_attempts; p pipeline_admission.plans;
 binding JSONB; previous pipeline_admission.dispatch_preparations; epoch pipeline_core.executor_epochs; actor pipeline_admission.principals;
BEGIN
 lane:=pipeline_admission.lock_dispatch_lane(lid);actor:=pipeline_admission.actor('worker',lane.scope_id);
 IF actor.login<>lane.worker_login OR actor.role_oid<>lane.worker_oid OR command IS NULL OR expected_version IS NULL THEN
  RAISE EXCEPTION 'dispatch preparation principal denied' USING ERRCODE='42501'; END IF;
 binding:=pipeline_admission.dispatch_binding(aid,lid,command);
 SELECT * INTO previous FROM pipeline_admission.dispatch_preparations WHERE attempt_id=aid;
 IF FOUND THEN
  IF ROW(previous.lane_id,previous.command_id,previous.episode_id,previous.reserved_version) IS DISTINCT FROM ROW(lid,command,ep,expected_version+1) OR previous.binding IS DISTINCT FROM binding THEN
   RAISE EXCEPTION 'dispatch preparation replay conflict' USING ERRCODE='23514'; END IF;
  RETURN binding->'command'; -- History only, never a physical-call capability.
 END IF;
 SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
 SELECT plan.* INTO p FROM pipeline_admission.effects e JOIN pipeline_admission.plans plan USING(plan_id) WHERE e.effect_id=at.effect_id;
 IF at.state<>'proposed' OR at.dispatch_status<>'not_committed' OR at.state_version IS DISTINCT FROM expected_version OR
  NOT EXISTS(SELECT 1 FROM pipeline_admission.dispatch_budgets WHERE episode_id=ep AND intent_id=p.intent_id AND revision=p.revision AND session_id=(binding#>>'{command,Session,ID}')::UUID) OR
  NOT EXISTS(SELECT 1 FROM aprime_gate.gates WHERE store_uuid=lane.store_uuid AND cluster_id=lane.cluster_id AND stage='open' AND incident_ref IS NULL AND qualification_ref IS NOT NULL) THEN
  RAISE EXCEPTION 'dispatch preparation state or budget provenance mismatch' USING ERRCODE='23514'; END IF;
 PERFORM pipeline_admission.check_dispatch_budget(ep,aid,'new');
 INSERT INTO pipeline_core.budget_reservations(budget_reservation_id,budget_id,attempt_id,amount,state,reserved_at)
  SELECT gen_random_uuid(),budget_id,aid,1,'reserved',clock_timestamp() FROM pipeline_core.budget_accounts WHERE episode_id=ep;
 UPDATE pipeline_core.budget_accounts SET reserved_value=reserved_value+1,state_version=state_version+1 WHERE episode_id=ep;
 UPDATE pipeline_core.effect_attempts SET state='reserved',state_version=state_version+1,updated_at=clock_timestamp() WHERE attempt_id=aid;
 SELECT ee.* INTO epoch FROM pipeline_core.executor_epochs ee WHERE ee.epoch=at.executor_epoch;
 INSERT INTO aprime_gate.claims VALUES(lane.store_uuid,lane.cluster_id,lane.domain_id,lane.placement_id,lane.coordination_id,binding#>>'{command,Key,WorkerID}',at.executor_epoch,epoch.lease_expires_at)
  ON CONFLICT(store_uuid,cluster_id,domain_id,placement_id,coordination_id) DO UPDATE SET worker_id=excluded.worker_id,epoch=excluded.epoch,lease_until=excluded.lease_until;
 INSERT INTO aprime_gate.prepared_attempts(store_uuid,cluster_id,attempt_id,domain_id,placement_id,coordination_id,operation_id,effect_id,worker_id,claim_epoch,
  operation_version,effect_version,gate_version,admission_epoch,command_ref,guard_ref,reservation_ref,bindings,roster_version,cluster_generation)
 VALUES(lane.store_uuid,lane.cluster_id,aid::TEXT,lane.domain_id,lane.placement_id,lane.coordination_id,p.operation_id::TEXT,at.effect_id::TEXT,binding#>>'{command,Key,WorkerID}',at.executor_epoch,
  (SELECT state_version+1 FROM pipeline_core.operations WHERE operation_id=p.operation_id),1,(binding#>>'{command,Generation,Version}')::BIGINT,
  (binding#>>'{command,Generation,AdmissionEpoch}')::BIGINT,command::TEXT,binding#>>'{command,GuardRef}',command::TEXT,binding,(binding#>>'{command,RosterVersion}')::BIGINT,(binding#>>'{command,ClusterGeneration}')::BIGINT);
 INSERT INTO aprime_gate.reservations VALUES(lane.store_uuid,lane.cluster_id,command::TEXT,aid::TEXT,FALSE);
 INSERT INTO aprime_gate.executor_preparation_pins VALUES(lane.store_uuid,lane.cluster_id,aid::TEXT,lane.executor_login,lane.executor_oid,'sha256:'||encode(sha256(convert_to(binding::TEXT,'UTF8')),'hex'));
 INSERT INTO pipeline_admission.dispatch_preparations VALUES(aid,lid,command,ep,expected_version+1,binding);
 RETURN binding->'command';
END $$;

CREATE FUNCTION pipeline_api.commit_admitted_dispatch(p_store UUID,p_schema INTEGER,p_canonical INTEGER,p_cluster UUID,aid UUID,expected_version BIGINT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE prep pipeline_admission.dispatch_preparations; lane pipeline_admission.dispatch_lanes; at pipeline_core.effect_attempts;
 old pipeline_admission.dispatch_markers; a aprime_gate.prepared_attempts; binding JSONB; receipt JSONB;
BEGIN
 SELECT * INTO prep FROM pipeline_admission.dispatch_preparations WHERE attempt_id=aid;
 lane:=pipeline_admission.lock_dispatch_lane(prep.lane_id);
 IF SESSION_USER<>lane.executor_login OR SESSION_USER::regrole::OID<>lane.executor_oid THEN RAISE EXCEPTION 'dispatch marker executor denied' USING ERRCODE='42501'; END IF;
 IF p_store IS DISTINCT FROM lane.store_uuid OR p_cluster IS DISTINCT FROM lane.cluster_id OR p_schema IS DISTINCT FROM 1 OR p_canonical IS DISTINCT FROM 1 THEN
  RAISE EXCEPTION 'dispatch marker external store or cluster pin mismatch' USING ERRCODE='23514'; END IF;
 binding:=pipeline_admission.dispatch_binding(aid,prep.lane_id,prep.command_id);
 IF binding IS DISTINCT FROM prep.binding OR prep.reserved_version IS DISTINCT FROM expected_version THEN
  RAISE EXCEPTION 'dispatch marker binding or version mismatch' USING ERRCODE='23514'; END IF;
 SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
 SELECT * INTO old FROM pipeline_admission.dispatch_markers WHERE attempt_id=aid;
 IF FOUND THEN
  IF at.state<>'executing' OR at.state_version<>old.executing_version OR at.dispatch_status<>'may_have_been_sent' THEN
   RAISE EXCEPTION 'dispatch marker replay state mismatch' USING ERRCODE='23514'; END IF;
  PERFORM pipeline_admission.check_dispatch_budget(prep.episode_id,aid,'consumed');
  RETURN (SELECT m.receipt FROM aprime_gate.markers m WHERE m.store_uuid=lane.store_uuid AND m.cluster_id=lane.cluster_id AND m.marker_id=old.marker_id);
 END IF;
 IF at.state<>'reserved' OR at.state_version<>expected_version OR at.dispatch_status<>'not_committed' THEN
  RAISE EXCEPTION 'dispatch marker requires reserved Attempt' USING ERRCODE='23514'; END IF;
 PERFORM pipeline_admission.check_dispatch_budget(prep.episode_id,aid,'reserved');
 UPDATE pipeline_core.budget_reservations SET state='consumed',finalized_at=clock_timestamp() WHERE attempt_id=aid;
 UPDATE pipeline_core.budget_accounts SET reserved_value=reserved_value-1,consumed_value=consumed_value+1,state_version=state_version+1 WHERE episode_id=prep.episode_id;
 UPDATE pipeline_core.effect_attempts SET state='executing',state_version=state_version+1,updated_at=clock_timestamp(),dispatch_status='may_have_been_sent',dispatched_at=clock_timestamp() WHERE attempt_id=aid;
 SELECT * INTO a FROM aprime_gate.prepared_attempts WHERE store_uuid=lane.store_uuid AND cluster_id=lane.cluster_id AND attempt_id=aid::TEXT;
 receipt:=aprime_gate_api.commit_marker(lane.store_uuid,1,1,lane.cluster_id,lane.domain_id,lane.placement_id,lane.coordination_id,aid::TEXT,a.worker_id,a.claim_epoch,
  a.gate_version,a.admission_epoch,a.operation_version,a.effect_version,a.command_ref,a.guard_ref,a.reservation_ref);
 INSERT INTO pipeline_admission.dispatch_markers VALUES(aid,(receipt->>'marker_id')::UUID,expected_version+1);
 RETURN receipt;
END $$;

CREATE FUNCTION pipeline_admission.validate_dispatch_link(store UUID,cluster UUID,marker UUID) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE prep pipeline_admission.dispatch_preparations; lane pipeline_admission.dispatch_lanes; at pipeline_core.effect_attempts; binding JSONB;
BEGIN
 SELECT p.* INTO prep FROM pipeline_admission.dispatch_markers m JOIN pipeline_admission.dispatch_preparations p USING(attempt_id)
  JOIN pipeline_admission.dispatch_lanes l USING(lane_id) WHERE m.marker_id=marker AND l.store_uuid=store AND l.cluster_id=cluster;
 IF NOT FOUND THEN RAISE EXCEPTION 'admitted dispatch link missing' USING ERRCODE='23514'; END IF;
 lane:=pipeline_admission.lock_dispatch_lane(prep.lane_id);
 IF SESSION_USER<>lane.executor_login OR SESSION_USER::regrole::OID<>lane.executor_oid THEN RAISE EXCEPTION 'dispatch consumer executor denied' USING ERRCODE='42501'; END IF;
 binding:=pipeline_admission.dispatch_binding(prep.attempt_id,prep.lane_id,prep.command_id);
 SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=prep.attempt_id;
 IF at.state<>'executing' OR at.dispatch_status<>'may_have_been_sent' OR at.state_version<>prep.reserved_version+1 OR binding IS DISTINCT FROM prep.binding OR
  NOT EXISTS(SELECT 1 FROM aprime_gate.prepared_attempts a WHERE a.store_uuid=store AND a.cluster_id=cluster AND a.attempt_id=prep.attempt_id::TEXT AND a.bindings=prep.binding) THEN
  RAISE EXCEPTION 'admitted dispatch current state or immutable binding mismatch' USING ERRCODE='23514'; END IF;
 PERFORM pipeline_admission.check_dispatch_budget(prep.episode_id,prep.attempt_id,'consumed');
END $$;

RESET ROLE;
GRANT USAGE ON SCHEMA pipeline_admission TO aprime_gate_owner;
ALTER FUNCTION aprime_gate.executor_snapshot(UUID,INTEGER,INTEGER,UUID,UUID) RENAME TO executor_snapshot_before_join;
CREATE FUNCTION aprime_gate.executor_snapshot(p_store UUID,p_schema INTEGER,p_canonical INTEGER,p_cluster UUID,p_marker UUID)
RETURNS JSONB LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE result JSONB;
BEGIN
 result:=aprime_gate.executor_snapshot_before_join(p_store,p_schema,p_canonical,p_cluster,p_marker);
 PERFORM pipeline_admission.validate_dispatch_link(p_store,p_cluster,p_marker);
 RETURN result;
END $$;
ALTER FUNCTION aprime_gate.executor_snapshot(UUID,INTEGER,INTEGER,UUID,UUID) OWNER TO aprime_gate_owner;
DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
 FOR obj IN SELECT p.oid,p.oid::regprocedure::TEXT name FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE (n.nspname IN ('pipeline_admission','pipeline_api') AND p.proname IN ('lock_dispatch_lane','pin_dispatch_session','fund_dispatch_budget','check_dispatch_budget','check_dispatched_guard','dispatch_binding','reserve_admitted_dispatch','commit_admitted_dispatch','validate_dispatch_link')) OR
   (n.nspname='aprime_gate' AND p.proname IN ('executor_snapshot','executor_snapshot_before_join','lock_admission_bridge')) LOOP
  FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
 FOR obj IN SELECT c.oid,c.oid::regclass::TEXT name FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='pipeline_admission' AND c.relname IN
  ('dispatch_lanes','dispatch_session_pins','dispatch_budgets','dispatch_preparations','dispatch_markers') LOOP
  FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
   EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.name,CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
  END LOOP;
 END LOOP;
END $$;
DO $$ DECLARE acl RECORD; BEGIN
 FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
  WHERE p.oid='aprime_gate_api.commit_marker(uuid,integer,integer,uuid,text,text,text,text,text,bigint,bigint,bigint,bigint,bigint,text,text,text)'::regprocedure
   AND a.grantee NOT IN(p.proowner,'pipeline_owner'::regrole::OID) LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION aprime_gate_api.commit_marker(uuid,integer,integer,uuid,text,text,text,text,text,bigint,bigint,bigint,bigint,bigint,text,text,text) FROM %s',
   CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.pin_dispatch_session(UUID,TEXT),pipeline_api.fund_dispatch_budget(UUID,UUID,BIGINT,UUID,BIGINT,BIGINT,INTEGER) TO pipeline_coordinator;
GRANT EXECUTE ON FUNCTION pipeline_api.reserve_admitted_dispatch(UUID,UUID,UUID,UUID,BIGINT) TO pipeline_writer;
GRANT EXECUTE ON FUNCTION pipeline_api.commit_admitted_dispatch(UUID,INTEGER,INTEGER,UUID,UUID,BIGINT) TO pipeline_pep_executor;
GRANT EXECUTE ON FUNCTION pipeline_admission.validate_dispatch_link(UUID,UUID,UUID) TO aprime_gate_owner;
GRANT EXECUTE ON FUNCTION aprime_gate.lock_admission_bridge(UUID,UUID) TO pipeline_owner;
COMMENT ON TABLE pipeline_admission.dispatch_lanes IS 'Operator-only exact mapping of registered physical cluster/target membership to admission scope, producer LOGIN/OID and distinct executor LOGIN/OID. Empty at installation; creates no enrollment, Open or qualification.';
COMMENT ON TABLE pipeline_admission.dispatch_session_pins IS 'Immutable coordinator capture assertion for an existing scoped MutateOwned session and credential digest. No secrets; independent current PEP policy and actual TLS must agree. Not a production enrollment verifier.';
COMMENT ON TABLE pipeline_admission.dispatch_budgets IS 'One coordinator-funded attempts/contact episode per admitted intent revision. Fixed Create cost one each; not elapsed/cost/route budgets or a production recovery policy.';
COMMENT ON TABLE pipeline_admission.dispatch_preparations IS 'Immutable runtime-produced reference from real admitted Attempt/Guard/session/plan and budget reservation to the gate preparation. Exact replay returns history only. No auto-qualification of old preparations.';
COMMENT ON TABLE pipeline_admission.dispatch_markers IS 'Immutable association committed atomically with real Attempt write-ahead marker, gate marker/Unused/hold and conservative attempt/contact spend. No receipt or terminal outcome.';
COMMENT ON FUNCTION pipeline_admission.lock_dispatch_lane(UUID) IS 'Private gate/store/claim-first lock and operator map validation. Requires the explicit canon-v1 to gate integer v1 conformance mapping; rejects changed scope, store or LOGIN/OID.';
COMMENT ON FUNCTION aprime_gate.lock_admission_bridge(UUID,UUID) IS 'Pipeline-owner-only bridge lock: store SHARE then enrolled cluster UPDATE then all claims in that cluster. Keeps gate ownership/UPDATE rights out of the pipeline role. Called before all admission/Attempt/budget locks and grants no work or I/O.';
COMMENT ON FUNCTION pipeline_api.pin_dispatch_session(UUID,TEXT) IS 'Coordinator only: pin its own live scoped session to a captured credential digest, once. Does not verify the physical credential; mandatory external PEP policy/TLS does that independently.';
COMMENT ON FUNCTION pipeline_api.fund_dispatch_budget(UUID,UUID,BIGINT,UUID,BIGINT,BIGINT,INTEGER) IS 'Coordinator funding authority under intent head lock; creates one bounded episode and two accounts per revision. Exact retry does not replenish or extend the deadline; workers/executors cannot fund.';
COMMENT ON FUNCTION pipeline_admission.check_dispatch_budget(UUID,UUID,TEXT) IS 'Private complete counter/reservation consistency and deadline check with deterministic account locks. Refuses missing, exhausted, foreign, released or corrupted charge; grants no I/O.';
COMMENT ON FUNCTION pipeline_admission.check_dispatched_guard(UUID) IS 'Private recheck of one executing Attempt after 010 projects its Operation indeterminate. Repeats sealed-plan, current head/closure, exact Guard/session/observation/policy/release and trust checks without reopening admission. Never used to create new work.';
COMMENT ON FUNCTION pipeline_admission.dispatch_binding(UUID,UUID,UUID) IS 'Private exact projection from admitted immutable bytes and live Guard/session/plan/target. Current release metadata pins are repeated; SQL verifies no signature. Only absent Create/direct mTLS is supported.';
COMMENT ON FUNCTION pipeline_api.reserve_admitted_dispatch(UUID,UUID,UUID,UUID,BIGINT) IS 'Producer LOGIN/OID only, gate parent before admission locks: reserve one attempt/contact and real Attempt, then freeze gate preparation and executor pin atomically. Caller supplies references, never replacement plan/body/context.';
COMMENT ON FUNCTION pipeline_api.commit_admitted_dispatch(UUID,INTEGER,INTEGER,UUID,UUID,BIGINT) IS 'Separate executor LOGIN/OID only: check external store/cluster pins, repeat real current checks, spend both reserved charges conservatively and atomically commit real executing/may_have_been_sent plus gate marker/Unused/hold. COMMIT must be confirmed by caller before subsequent use; replay receipt grants no I/O.';
COMMENT ON FUNCTION pipeline_admission.validate_dispatch_link(UUID,UUID,UUID) IS 'Gate-owner-only callback after gate parent/claim lock: authenticate actual executor, check actual admitted Attempt/Guard/session/release/head/Operation and complete consumed budgets against immutable bridge. Called again for consume and post-TLS PEP read; metadata never replaces crypto.';
COMMENT ON FUNCTION aprime_gate.executor_snapshot(UUID,INTEGER,INTEGER,UUID,UUID) IS 'Private gate snapshot extended with mandatory actual admission/budget link checks. Isolated synthetic preparations cannot pass this joined profile. No grant, retry or outcome.';
COMMIT;
