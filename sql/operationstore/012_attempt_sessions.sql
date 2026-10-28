-- AD-03: stable planning identity, coordinator-issued per-Attempt authority.
-- Offline historical conformance profile after 011, with no admitted plans.
-- The epoch remains the historical global platform fence, not a scoped lease.
BEGIN;
DO $$ BEGIN
    IF NOT EXISTS(SELECT 1 FROM pg_catalog.pg_attribute
        WHERE attrelid=to_regclass('pipeline_admission.principals') AND attname='role_oid' AND NOT attisdropped) THEN
        RAISE EXCEPTION 'attempt sessions require authority hygiene 011' USING ERRCODE='23514'; END IF;
END $$;
LOCK TABLE pipeline_admission.plans,pipeline_core.operations,pipeline_core.deployment_plans,
    pipeline_core.effect_attempts,pipeline_audit.guard_decisions IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS(SELECT 1 FROM pipeline_admission.plans) THEN
        RAISE EXCEPTION 'attempt sessions require no admitted plans' USING ERRCODE='23514'; END IF;
END $$;

-- Legacy rows retain their original session requirement. A v2 plan/Operation
-- carries no ephemeral session, including no diagnostic FK used as authority.
ALTER TABLE pipeline_core.deployment_plans ALTER COLUMN kube_session_id DROP NOT NULL;
ALTER TABLE pipeline_core.deployment_plans ADD CONSTRAINT stable_plan_has_no_session CHECK(
    (canonicalization_version='admission-v2' AND kube_session_id IS NULL) OR
    (canonicalization_version<>'admission-v2' AND kube_session_id IS NOT NULL));
ALTER TABLE pipeline_core.operations ALTER COLUMN kube_session_id DROP NOT NULL;
ALTER TABLE pipeline_core.operations ADD CONSTRAINT stable_operation_has_no_session CHECK(
    (idempotency_version='admission-v2' AND kube_session_id IS NULL) OR
    (idempotency_version<>'admission-v2' AND kube_session_id IS NOT NULL));

CREATE TABLE pipeline_admission.session_grants(
    session_id UUID PRIMARY KEY REFERENCES pipeline_core.kube_sessions,
    intent_id UUID NOT NULL, revision BIGINT NOT NULL,
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
    beneficiary NAME NOT NULL REFERENCES pipeline_admission.principals(login),
    beneficiary_oid OID NOT NULL,
    issuer NAME NOT NULL REFERENCES pipeline_admission.principals(login),
    issuer_oid OID NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('worker','observer')),
    executor_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs,
    request_digest TEXT NOT NULL,
    FOREIGN KEY(intent_id,revision,scope_id) REFERENCES pipeline_admission.intents(intent_id,revision,scope_id)
);
CREATE TABLE pipeline_admission.attempt_sessions(
    attempt_id UUID PRIMARY KEY REFERENCES pipeline_core.effect_attempts DEFERRABLE INITIALLY DEFERRED,
    session_id UUID NOT NULL REFERENCES pipeline_admission.session_grants,
    login NAME NOT NULL REFERENCES pipeline_admission.principals,
    login_oid OID NOT NULL,
    executor_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs,
    CONSTRAINT one_attempt_per_session UNIQUE(session_id)
);
ALTER TABLE pipeline_admission.session_grants OWNER TO pipeline_owner;
ALTER TABLE pipeline_admission.attempt_sessions OWNER TO pipeline_owner;
CREATE TRIGGER session_grants_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.session_grants
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();
CREATE TRIGGER attempt_sessions_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.attempt_sessions
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_api.issue_admitted_session(iid UUID, rev BIGINT, beneficiary TEXT,
    expected_epoch BIGINT, sid UUID, rid UUID, ttl_ms INTEGER, config_digest TEXT, context_label TEXT)
RETURNS UUID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; receiver pipeline_admission.principals;
    intent pipeline_admission.intents; accepted pipeline_core.accepted_intents;
    previous pipeline_admission.session_grants; run pipeline_admission.runs;
    epoch pipeline_core.executor_epochs; current_epoch BIGINT; cap TEXT; content TEXT;
    captured TIMESTAMPTZ; expires TIMESTAMPTZ;
BEGIN
    actor:=pipeline_admission.actor('coordinator'); intent:=pipeline_admission.lock_head(iid,rev);
    IF actor.scope_id<>intent.scope_id AND NOT EXISTS(
        SELECT 1 FROM pipeline_admission.platform_coordinators WHERE login=SESSION_USER AND role_oid=actor.role_oid) THEN
        RAISE EXCEPTION 'session issuer scope denied' USING ERRCODE='42501'; END IF;
    SELECT p.* INTO receiver FROM pipeline_admission.principals p
      JOIN pg_catalog.pg_roles r ON r.rolname=p.login AND r.oid=p.role_oid
      WHERE p.login::TEXT=$3 AND p.scope_id=intent.scope_id AND p.purpose IN ('worker','observer') FOR SHARE OF p;
    IF NOT FOUND THEN RAISE EXCEPTION 'session beneficiary scope/purpose denied' USING ERRCODE='42501'; END IF;
    IF sid IS NULL OR rid IS NULL OR expected_epoch IS NULL OR expected_epoch<1 OR
       ttl_ms IS NULL OR ttl_ms<1 OR ttl_ms>600000 OR config_digest IS NULL OR btrim(config_digest)='' OR
       length(config_digest)>1024 OR length(context_label)>1024 THEN
        RAISE EXCEPTION 'invalid session grant' USING ERRCODE='22023'; END IF;
    cap:=CASE receiver.purpose WHEN 'worker' THEN 'mutate_owned' ELSE 'observe' END;
    content:=pipeline_admission.digest('aprime/session-grant/v2',ARRAY[iid::TEXT,rev::TEXT,intent.scope_id::TEXT,
        receiver.login::TEXT,receiver.role_oid::TEXT,SESSION_USER::TEXT,actor.role_oid::TEXT,
        expected_epoch::TEXT,sid::TEXT,rid::TEXT,ttl_ms::TEXT,config_digest,context_label]);
    SELECT * INTO previous FROM pipeline_admission.session_grants WHERE session_id=sid;
    IF FOUND THEN
        IF previous.request_digest IS DISTINCT FROM content THEN
            RAISE EXCEPTION 'session grant replay conflict' USING ERRCODE='23514'; END IF;
        RETURN sid; -- Historical identity only; every consumer checks current authority.
    END IF;
    SELECT f.current_epoch INTO current_epoch FROM pipeline_core.executor_fence f WHERE singleton_id FOR SHARE;
    SELECT ee.* INTO epoch FROM pipeline_core.executor_epochs ee WHERE ee.epoch=current_epoch FOR SHARE;
    IF current_epoch IS DISTINCT FROM expected_epoch OR epoch.state IS DISTINCT FROM 'active' OR
       epoch.lease_expires_at<=clock_timestamp() THEN
        RAISE EXCEPTION 'session grant epoch/lease mismatch' USING ERRCODE='23514'; END IF;
    SELECT * INTO accepted FROM pipeline_core.accepted_intents WHERE intent_id=iid AND revision=rev;
    SELECT * INTO run FROM pipeline_admission.runs WHERE run_id=rid;
    IF FOUND AND (run.scope_id<>intent.scope_id OR run.login<>receiver.login OR NOT EXISTS(
        SELECT 1 FROM pipeline_core.controller_runs r WHERE r.run_id=rid AND r.executor_epoch=current_epoch
          AND r.owner_instance_id=accepted.owner_instance_id AND r.state='ready')) THEN
        RAISE EXCEPTION 'session run beneficiary/epoch mismatch' USING ERRCODE='23514'; END IF;
    IF NOT FOUND THEN
        INSERT INTO pipeline_core.controller_runs(run_id,owner_instance_id,executor_epoch,started_at,state)
          VALUES(rid,accepted.owner_instance_id,current_epoch,clock_timestamp(),'ready');
        INSERT INTO pipeline_admission.runs VALUES(rid,intent.scope_id,receiver.login);
    END IF;
    captured:=clock_timestamp(); expires:=least(captured+make_interval(secs=>ttl_ms/1000.0),epoch.lease_expires_at);
    IF expires<=captured THEN RAISE EXCEPTION 'session grant already expired' USING ERRCODE='23514'; END IF;
    INSERT INTO pipeline_core.kube_sessions(kube_session_id,run_id,cluster_identity_id,kubeconfig_digest,
        context_label,capability,session_digest,captured_at,valid_until)
      VALUES(sid,rid,accepted.cluster_identity_id,config_digest,context_label,cap,
        pipeline_admission.digest('aprime/session/v2',ARRAY[content,accepted.cluster_identity_id::TEXT,cap]),captured,expires);
    INSERT INTO pipeline_admission.sessions VALUES(sid,intent.scope_id,receiver.login);
    INSERT INTO pipeline_admission.session_grants VALUES(sid,iid,rev,intent.scope_id,receiver.login,receiver.role_oid,
      SESSION_USER,actor.role_oid,receiver.purpose,current_epoch,content);
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
      VALUES(intent.scope_id,iid,rev,sid,'session',content);
    RETURN sid;
END $$;

CREATE OR REPLACE FUNCTION pipeline_admission.check_session(sid UUID, iid UUID, rev BIGINT, capability TEXT)
RETURNS pipeline_core.kube_sessions LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE session pipeline_core.kube_sessions; current_epoch BIGINT; live pipeline_core.executor_epochs;
BEGIN
    SELECT f.current_epoch INTO current_epoch FROM pipeline_core.executor_fence f WHERE singleton_id FOR SHARE;
    SELECT * INTO live FROM pipeline_core.executor_epochs WHERE epoch=current_epoch FOR SHARE;
    SELECT ks.* INTO session FROM pipeline_core.kube_sessions ks
      JOIN pipeline_admission.session_grants g ON g.session_id=ks.kube_session_id
      JOIN pipeline_admission.sessions s ON s.session_id=g.session_id
      JOIN pipeline_admission.principals p ON p.login=g.beneficiary AND p.role_oid=g.beneficiary_oid
        AND p.scope_id=g.scope_id AND p.purpose=g.purpose
      JOIN pg_catalog.pg_roles beneficiary_role ON beneficiary_role.rolname=p.login AND beneficiary_role.oid=p.role_oid
      JOIN pipeline_admission.principals issuer ON issuer.login=g.issuer AND issuer.role_oid=g.issuer_oid AND issuer.purpose='coordinator'
      JOIN pg_catalog.pg_roles issuer_role ON issuer_role.rolname=issuer.login AND issuer_role.oid=issuer.role_oid
      JOIN pipeline_admission.intents i ON i.intent_id=g.intent_id AND i.revision=g.revision AND i.scope_id=g.scope_id
      JOIN pipeline_core.accepted_intents ai ON ai.intent_id=i.intent_id AND ai.revision=i.revision
      JOIN pipeline_core.controller_runs r ON r.run_id=ks.run_id
      JOIN pipeline_admission.runs origin ON origin.run_id=r.run_id
     WHERE ks.kube_session_id=sid AND g.intent_id=iid AND g.revision=rev AND ks.capability=$4
       AND ks.cluster_identity_id=ai.cluster_identity_id AND r.owner_instance_id=ai.owner_instance_id
       AND r.state='ready' AND g.executor_epoch=current_epoch AND r.executor_epoch=current_epoch
       AND live.state='active' AND live.lease_expires_at>clock_timestamp() AND ks.valid_until>clock_timestamp()
       AND s.scope_id=g.scope_id AND s.login=g.beneficiary AND origin.scope_id=g.scope_id AND origin.login=g.beneficiary
       AND (issuer.scope_id=g.scope_id OR EXISTS(SELECT 1 FROM pipeline_admission.platform_coordinators pc
         WHERE pc.login=issuer.login AND pc.role_oid=issuer.role_oid))
       AND ks.capability=CASE g.purpose WHEN 'worker' THEN 'mutate_owned' ELSE 'observe' END FOR SHARE OF p,issuer;
    IF NOT FOUND THEN RAISE EXCEPTION 'session capability, beneficiary, epoch or lifetime mismatch' USING ERRCODE='23514'; END IF;
    RETURN session;
END $$;

CREATE FUNCTION pipeline_admission.check_stable_plan(pid UUID, sealed BOOLEAN DEFAULT TRUE)
RETURNS pipeline_admission.plans LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE plan pipeline_admission.plans; operation pipeline_core.operations; header pipeline_core.deployment_plans;
BEGIN
    SELECT * INTO plan FROM pipeline_admission.plans WHERE plan_id=pid;
    IF NOT FOUND THEN RAISE EXCEPTION 'plan is not admitted' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.lock_head(plan.intent_id,plan.revision);
    SELECT * INTO operation FROM pipeline_core.operations WHERE operation_id=plan.operation_id FOR SHARE;
    IF operation.state<>'active' OR operation.action<>'deploy' THEN
        RAISE EXCEPTION 'operation is not active deploy' USING ERRCODE='23514'; END IF;
    SELECT * INTO plan FROM pipeline_admission.plans WHERE plan_id=pid FOR UPDATE;
    SELECT * INTO header FROM pipeline_core.deployment_plans WHERE plan_id=pid;
    IF ROW(header.intent_id,header.intent_revision) IS DISTINCT FROM ROW(plan.intent_id,plan.revision) OR
       ROW(operation.intent_id,operation.intent_revision) IS DISTINCT FROM ROW(plan.intent_id,plan.revision) OR
       header.kube_session_id IS NOT NULL OR operation.kube_session_id IS NOT NULL OR
       header.canonicalization_version<>'admission-v2' OR operation.idempotency_version<>'admission-v2' OR
       header.digest_algorithm<>'sha256' OR
       (plan.stage='sealed' AND operation.desired_effect_digest IS DISTINCT FROM header.plan_digest) THEN
        RAISE EXCEPTION 'stable plan header/operation provenance mismatch' USING ERRCODE='23514'; END IF;
    IF sealed AND plan.stage<>'sealed' THEN RAISE EXCEPTION 'plan is not sealed' USING ERRCODE='23514'; END IF;
    RETURN plan;
END $$;
CREATE OR REPLACE FUNCTION pipeline_admission.check_plan(pid UUID, sealed BOOLEAN DEFAULT TRUE)
RETURNS pipeline_admission.plans LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE plan pipeline_admission.plans;
BEGIN
    plan:=pipeline_admission.check_stable_plan(pid,sealed);
    PERFORM pipeline_admission.check_bindings(pid,FALSE);
    RETURN plan;
END $$;

CREATE FUNCTION pipeline_api.prepare_admitted_plan(iid UUID, rev BIGINT, pid UUID) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE actor pipeline_admission.principals; intent pipeline_admission.intents;
    accepted pipeline_core.accepted_intents; previous pipeline_admission.plans; op UUID:=gen_random_uuid();
BEGIN
    actor:=pipeline_admission.actor('planner'); intent:=pipeline_admission.lock_head(iid,rev);
    IF actor.scope_id<>intent.scope_id THEN RAISE EXCEPTION 'plan scope denied' USING ERRCODE='42501'; END IF;
    SELECT * INTO previous FROM pipeline_admission.plans WHERE plan_id=pid;
    IF FOUND THEN
        IF ROW(previous.intent_id,previous.revision,previous.scope_id) IS DISTINCT FROM ROW(iid,rev,actor.scope_id) THEN
            RAISE EXCEPTION 'plan replay conflict' USING ERRCODE='23514'; END IF;
        RETURN previous.operation_id;
    END IF;
    SELECT * INTO accepted FROM pipeline_core.accepted_intents WHERE intent_id=iid AND revision=rev;
    INSERT INTO pipeline_core.operations(operation_id,idempotency_version,idempotency_key,intent_id,intent_revision,
        kube_session_id,action,request_digest,desired_effect_digest,state,created_epoch,created_at,updated_at)
      SELECT op,'admission-v2',pid::TEXT,iid,rev,NULL,'deploy',intent.content_digest,'draft:'||pid::TEXT,'active',
        current_epoch,clock_timestamp(),clock_timestamp() FROM pipeline_core.executor_fence;
    INSERT INTO pipeline_core.deployment_plans(plan_id,intent_id,intent_revision,kube_session_id,strategy,
        plan_digest,canonicalization_version,inventory_digest,created_at)
      VALUES(pid,iid,rev,NULL,'kubernetes_ssa','draft:'||pid::TEXT,'admission-v2','draft',clock_timestamp());
    INSERT INTO pipeline_admission.plans(plan_id,operation_id,scope_id,intent_id,revision,container)
      VALUES(pid,op,actor.scope_id,iid,rev,accepted.container_name);
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
      VALUES(actor.scope_id,iid,rev,pid,'prepared',intent.content_digest);
    RETURN op;
END $$;

CREATE FUNCTION pipeline_admission.attempt_session(aid UUID, expected_epoch BIGINT, iid UUID, rev BIGINT)
RETURNS pipeline_core.kube_sessions LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE binding pipeline_admission.attempt_sessions; session pipeline_core.kube_sessions;
BEGIN
    SELECT * INTO binding FROM pipeline_admission.attempt_sessions WHERE attempt_id=aid;
    IF NOT FOUND OR binding.executor_epoch IS DISTINCT FROM expected_epoch OR NOT EXISTS(
        SELECT 1 FROM pipeline_admission.session_grants g WHERE g.session_id=binding.session_id
          AND g.beneficiary=binding.login AND g.beneficiary_oid=binding.login_oid
          AND g.purpose='worker' AND g.executor_epoch=expected_epoch) THEN
        RAISE EXCEPTION 'attempt session binding mismatch' USING ERRCODE='23514'; END IF;
    session:=pipeline_admission.check_session(binding.session_id,iid,rev,'mutate_owned');
    RETURN session;
END $$;

CREATE FUNCTION pipeline_api.propose_admitted_attempt(eid UUID, aid UUID, sid UUID) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE effect pipeline_admission.effects; plan pipeline_admission.plans;
    actor pipeline_admission.principals; grant_row pipeline_admission.session_grants;
    accepted pipeline_core.accepted_intents; session pipeline_core.kube_sessions; n INTEGER;
BEGIN
    SELECT * INTO effect FROM pipeline_admission.effects WHERE effect_id=eid;
    IF NOT FOUND THEN RAISE EXCEPTION 'effect is not admitted' USING ERRCODE='23514'; END IF;
    SELECT * INTO plan FROM pipeline_admission.plans WHERE plan_id=effect.plan_id;
    actor:=pipeline_admission.actor('worker',plan.scope_id); plan:=pipeline_admission.check_plan(plan.plan_id);
    SELECT * INTO accepted FROM pipeline_core.accepted_intents WHERE intent_id=plan.intent_id AND revision=plan.revision;
    PERFORM pipeline_admission.require_scoped_release(accepted.artifact_authorization_id,plan.scope_id,accepted.artifact_digest);
    session:=pipeline_admission.check_session(sid,plan.intent_id,plan.revision,'mutate_owned');
    SELECT * INTO grant_row FROM pipeline_admission.session_grants WHERE session_id=sid;
    IF grant_row.beneficiary IS DISTINCT FROM SESSION_USER OR grant_row.beneficiary_oid IS DISTINCT FROM actor.role_oid THEN
        RAISE EXCEPTION 'attempt session beneficiary denied' USING ERRCODE='42501'; END IF;
    PERFORM 1 FROM pipeline_core.effects WHERE effect_id=eid FOR UPDATE;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts WHERE attempt_id=aid) THEN
        IF NOT EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_admission.attempt_sessions s USING(attempt_id)
            WHERE a.attempt_id=aid AND a.effect_id=eid AND s.session_id=sid AND s.login=SESSION_USER AND s.login_oid=actor.role_oid) THEN
            RAISE EXCEPTION 'attempt replay conflict' USING ERRCODE='23514'; END IF;
        RETURN aid;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_admission.attempt_sessions WHERE session_id=sid) THEN
        RAISE EXCEPTION 'attempt session is already bound' USING ERRCODE='23514'; END IF;
    SELECT coalesce(max(attempt_no),0)+1 INTO n FROM pipeline_core.effect_attempts WHERE effect_id=eid;
    INSERT INTO pipeline_admission.attempt_sessions VALUES(aid,sid,SESSION_USER,actor.role_oid,grant_row.executor_epoch);
    INSERT INTO pipeline_core.effect_attempts(attempt_id,effect_id,attempt_no,executor_epoch,state,
        dispatch_status,observed_effect_status,created_at,updated_at)
      VALUES(aid,eid,n,grant_row.executor_epoch,'proposed','not_committed','not_checked',clock_timestamp(),clock_timestamp());
    RETURN aid;
END $$;

CREATE OR REPLACE FUNCTION pipeline_admission.check_guard(g pipeline_audit.guard_decisions) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE mapping pipeline_admission.effects; plan pipeline_admission.plans; effect pipeline_core.effects;
    accepted pipeline_core.accepted_intents; header pipeline_core.deployment_plans;
    observation pipeline_audit.observations; session pipeline_core.kube_sessions; at pipeline_core.effect_attempts;
BEGIN
    SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=g.attempt_id;
    SELECT * INTO mapping FROM pipeline_admission.effects WHERE effect_id=at.effect_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'guard effect is not admitted' USING ERRCODE='23514'; END IF;
    plan:=pipeline_admission.check_stable_plan(mapping.plan_id);
    SELECT * INTO effect FROM pipeline_core.effects WHERE effect_id=mapping.effect_id;
    SELECT * INTO accepted FROM pipeline_core.accepted_intents WHERE intent_id=plan.intent_id AND revision=plan.revision;
    SELECT * INTO header FROM pipeline_core.deployment_plans WHERE plan_id=plan.plan_id;
    SELECT ks.* INTO session FROM pipeline_admission.attempt_sessions s JOIN pipeline_core.kube_sessions ks
      ON ks.kube_session_id=s.session_id WHERE s.attempt_id=g.attempt_id;
    IF NOT FOUND OR ROW(g.plan_digest,g.action_digest,g.target_precondition_digest,g.session_digest,g.executor_epoch)
       IS DISTINCT FROM ROW(header.plan_digest,mapping.action_digest,mapping.precondition_digest,session.session_digest,at.executor_epoch) THEN
        RAISE EXCEPTION 'guard computed digest or attempt session mismatch' USING ERRCODE='23514'; END IF;
    IF g.artifact_authorization_id IS DISTINCT FROM accepted.artifact_authorization_id OR
       g.policy_digest IS DISTINCT FROM accepted.guard_policy_digest OR NOT EXISTS(
        SELECT 1 FROM pipeline_security.guard_policy_artifacts p WHERE p.policy_id=g.policy_id AND p.policy_digest=accepted.guard_policy_digest) THEN
        RAISE EXCEPTION 'guard pinned authorization/policy mismatch' USING ERRCODE='23514'; END IF;
    SELECT ob.* INTO observation FROM pipeline_audit.observations ob JOIN pipeline_admission.observations origin USING(observation_id)
      WHERE ob.observation_id=g.observation_id AND origin.scope_id=plan.scope_id;
    IF NOT FOUND OR observation.resource_id IS DISTINCT FROM effect.resource_id OR
       observation.observation_digest IS DISTINCT FROM g.observation_digest THEN
        RAISE EXCEPTION 'guard observation target or origin mismatch' USING ERRCODE='23514'; END IF;
    -- Refusal/noop records retain their exact context without requiring a live
    -- Allow context. They cannot reserve or dispatch, even under lockdown.
    IF g.decision<>'allow' THEN RETURN; END IF;
    PERFORM pipeline_admission.check_bindings(plan.plan_id,TRUE);
    PERFORM pipeline_admission.require_scoped_release(g.artifact_authorization_id,plan.scope_id,accepted.artifact_digest);
    PERFORM 1 FROM pipeline_security.trust_state WHERE singleton_id AND current_epoch=g.trust_epoch AND NOT emergency_lockdown FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'guard trust epoch mismatch' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.attempt_session(g.attempt_id,at.executor_epoch,plan.intent_id,plan.revision);
    IF observation.freshness IS DISTINCT FROM 'fresh' OR observation.clock_status IS DISTINCT FROM 'trusted' OR
       observation.stale_after<=clock_timestamp() THEN
        RAISE EXCEPTION 'guard observation freshness mismatch' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.check_session(observation.kube_session_id,plan.intent_id,plan.revision,'observe');
    IF g.valid_until<=clock_timestamp() THEN RAISE EXCEPTION 'guard expired' USING ERRCODE='23514'; END IF;
END $$;

-- Stable plan digest excludes session identity and epoch; inventory rules stay unchanged.
CREATE OR REPLACE FUNCTION pipeline_api.seal_admitted_plan(pid UUID, expected_version BIGINT) RETURNS TEXT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE p pipeline_admission.plans; a pipeline_admission.principals; h pipeline_core.deployment_plans;
    i pipeline_admission.intents; ai pipeline_core.accepted_intents;
    fields TEXT[]; ord INTEGER; inventory BYTEA; inv TEXT; digest TEXT;
BEGIN
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid;
    a:=pipeline_admission.actor('planner',p.scope_id); p:=pipeline_admission.check_plan(pid,FALSE);
    SELECT * INTO h FROM pipeline_core.deployment_plans WHERE plan_id=pid;
    IF p.stage='sealed' THEN RETURN h.plan_digest; END IF;
    IF p.version IS DISTINCT FROM expected_version OR NOT EXISTS(
        SELECT 1 FROM pipeline_admission.items WHERE plan_id=pid) THEN
        RAISE EXCEPTION 'plan inventory version or completeness mismatch' USING ERRCODE='23514'; END IF;
    IF (SELECT count(*) FROM pipeline_core.plan_resources WHERE plan_id=pid) <>
       (SELECT count(*) FROM pipeline_admission.items WHERE plan_id=pid) OR EXISTS(
        SELECT 1 FROM pipeline_core.plan_resources r JOIN pipeline_admission.items item USING(plan_id,ordinal)
        JOIN pipeline_core.accepted_intents intent ON intent.intent_id=p.intent_id AND intent.revision=p.revision
        JOIN pipeline_core.resource_identities resource ON resource.resource_id=r.resource_id
        WHERE r.plan_id=pid AND (item.container IS DISTINCT FROM intent.container_name OR
            ROW(resource.cluster_identity_id,resource.api_group,resource.api_resource,resource.namespace,resource.name)
            IS DISTINCT FROM ROW(intent.cluster_identity_id,intent.workload_api_group,intent.workload_resource,intent.namespace,intent.workload_name)
            OR item.body IS DISTINCT FROM (SELECT template FROM pipeline_admission.intents
                WHERE intent_id=p.intent_id AND revision=p.revision)
            OR r.manifest_digest IS DISTINCT FROM 'sha256:'||encode(sha256(item.body),'hex'))) THEN
        RAISE EXCEPTION 'plan inventory content mismatch' USING ERRCODE='23514'; END IF;
    SELECT * INTO i FROM pipeline_admission.intents WHERE intent_id=p.intent_id AND revision=p.revision;
    SELECT * INTO ai FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision;
    inventory:=pipeline_admission.frame('aprime/inventory/v1',ARRAY[]::TEXT[]);
    FOR ord IN SELECT ordinal FROM pipeline_admission.items WHERE plan_id=pid ORDER BY ordinal LOOP
        inventory:=inventory||pipeline_admission.frame('aprime/item/v1',pipeline_admission.item_fields(pid,ord));
    END LOOP;
    inv:='sha256:'||encode(sha256(inventory),'hex');
    fields:=ARRAY[p.intent_id::TEXT,p.revision::TEXT,p.operation_id::TEXT,p.scope_id::TEXT,
        ai.owner_instance_id::TEXT,ai.cluster_identity_id::TEXT,h.strategy,inv,
        p.container,i.principal_ref,i.request_key,i.transport,ai.payload_digest,i.template_digest,ai.artifact_digest,
        ai.artifact_authorization_id::TEXT,ai.guard_policy_digest];
    digest:=pipeline_admission.digest('aprime/plan/v2',fields);
    UPDATE pipeline_core.deployment_plans SET inventory_digest=inv,plan_digest=digest WHERE plan_id=pid;
    UPDATE pipeline_core.operations SET desired_effect_digest=digest WHERE operation_id=p.operation_id;
    UPDATE pipeline_admission.plans SET stage='sealed',version=version+1 WHERE plan_id=pid;
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
        VALUES(p.scope_id,p.intent_id,p.revision,pid,'sealed',digest);
    RETURN digest;
END $$;

-- The recorded Guard binds the immutable per-Attempt session rather than the plan.
CREATE OR REPLACE FUNCTION pipeline_api.record_admitted_guard(aid UUID, oid UUID, gid UUID,
    verdict TEXT, reason TEXT, ttl_ms INTEGER) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE e pipeline_admission.effects; p pipeline_admission.plans; a pipeline_admission.principals;
    h pipeline_core.deployment_plans; ai pipeline_core.accepted_intents; g pipeline_audit.guard_decisions;
    existing pipeline_audit.guard_decisions; ob pipeline_audit.observations;
BEGIN
    SELECT ad.* INTO e FROM pipeline_admission.effects ad JOIN pipeline_core.effect_attempts at USING(effect_id)
      WHERE at.attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'guard effect is not admitted' USING ERRCODE='23514'; END IF;
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=e.plan_id;
    a:=pipeline_admission.actor('guard',p.scope_id); p:=pipeline_admission.check_stable_plan(p.plan_id);
    PERFORM 1 FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
    SELECT * INTO existing FROM pipeline_audit.guard_decisions WHERE attempt_id=aid;
    IF FOUND THEN
        IF ROW(existing.guard_decision_id,existing.observation_id,existing.decision,existing.reason_code)
           IS DISTINCT FROM ROW(gid,oid,verdict,reason) THEN
            RAISE EXCEPTION 'guard replay conflict' USING ERRCODE='23514'; END IF;
        RETURN gid;
    END IF;
    IF NOT EXISTS(SELECT 1 FROM pipeline_core.effect_attempts WHERE attempt_id=aid AND state='proposed') THEN
        RAISE EXCEPTION 'new Guard requires proposed Attempt' USING ERRCODE='23514'; END IF;
    IF verdict IS NULL OR verdict NOT IN ('allow','deny','noop') OR ttl_ms IS NULL OR ttl_ms<1 OR ttl_ms>600000 THEN
        RAISE EXCEPTION 'invalid guard decision/ttl' USING ERRCODE='22023'; END IF;
    SELECT * INTO h FROM pipeline_core.deployment_plans WHERE plan_id=e.plan_id;
    SELECT * INTO ai FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision;
    SELECT * INTO ob FROM pipeline_audit.observations WHERE observation_id=oid;
    g.guard_decision_id:=gid; g.attempt_id:=aid; g.observation_id:=oid;
    SELECT policy_id INTO g.policy_id FROM pipeline_security.guard_policy_artifacts WHERE policy_digest=ai.guard_policy_digest;
    SELECT current_epoch INTO g.trust_epoch FROM pipeline_security.trust_state;
    g.artifact_authorization_id:=ai.artifact_authorization_id; g.decision:=verdict; g.reason_code:=reason;
    g.plan_digest:=h.plan_digest; g.action_digest:=e.action_digest; g.target_precondition_digest:=e.precondition_digest;
    SELECT ks.session_digest INTO g.session_digest FROM pipeline_admission.attempt_sessions ctx
      JOIN pipeline_core.kube_sessions ks ON ks.kube_session_id=ctx.session_id WHERE ctx.attempt_id=aid;
    g.policy_digest:=ai.guard_policy_digest; g.observation_digest:=ob.observation_digest;
    g.canonicalization_version:='admission-v1';
    SELECT executor_epoch INTO g.executor_epoch FROM pipeline_core.effect_attempts WHERE attempt_id=aid;
    g.created_at:=clock_timestamp(); g.valid_until:=g.created_at+make_interval(secs=>ttl_ms/1000.0);
    g.decision_digest:=pipeline_admission.digest('aprime/guard/v1',ARRAY[gid::TEXT,aid::TEXT,oid::TEXT,
        g.plan_digest,g.action_digest,g.target_precondition_digest,g.policy_digest,verdict,g.trust_epoch::TEXT]);
    PERFORM pipeline_admission.check_guard(g);
    INSERT INTO pipeline_audit.guard_decisions SELECT (g).*;
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
        VALUES(p.scope_id,p.intent_id,p.revision,gid,'guard',g.decision_digest);
    RETURN gid;
END $$;

-- All steps retain 010 parent lock order. Only dispatch steps require the owning worker.
CREATE OR REPLACE FUNCTION pipeline_api.step_admitted_attempt(aid UUID, expected_version BIGINT, next_state TEXT) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE e pipeline_admission.effects; p pipeline_admission.plans; a pipeline_admission.principals;
    at pipeline_core.effect_attempts; g pipeline_audit.guard_decisions;
BEGIN
    SELECT ad.* INTO e FROM pipeline_admission.effects ad JOIN pipeline_core.effect_attempts x USING(effect_id)
      WHERE x.attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'attempt is not admitted' USING ERRCODE='23514'; END IF;
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=e.plan_id;
    a:=pipeline_admission.actor('worker',p.scope_id);
    PERFORM pipeline_admission.lock_operation_context(p.plan_id);
    IF next_state IN ('reserved','executing') THEN p:=pipeline_admission.check_plan(p.plan_id); END IF;
    SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
    IF at.state_version IS DISTINCT FROM expected_version THEN RAISE EXCEPTION 'attempt version conflict' USING ERRCODE='23514'; END IF;
    IF next_state NOT IN ('reserved','executing','verifying','indeterminate','reconciling','attention_required','failed_no_effect')
       OR next_state IS NULL THEN RAISE EXCEPTION 'unsupported admission step' USING ERRCODE='22023'; END IF;
    IF next_state IN ('reserved','executing') THEN
        IF NOT EXISTS(SELECT 1 FROM pipeline_admission.attempt_sessions ctx WHERE ctx.attempt_id=aid
            AND ctx.login=SESSION_USER AND ctx.login_oid=a.role_oid) THEN
            RAISE EXCEPTION 'attempt session beneficiary denied' USING ERRCODE='42501'; END IF;
        SELECT * INTO g FROM pipeline_audit.guard_decisions WHERE attempt_id=aid;
        IF NOT FOUND OR g.decision<>'allow' THEN RAISE EXCEPTION 'admitted allow required' USING ERRCODE='23514'; END IF;
        PERFORM pipeline_admission.check_guard(g);
    END IF;
    UPDATE pipeline_core.effect_attempts SET state=next_state,state_version=state_version+1,updated_at=clock_timestamp(),
        dispatch_status=CASE next_state WHEN 'executing' THEN 'may_have_been_sent' WHEN 'verifying' THEN 'response_received' ELSE dispatch_status END,
        dispatched_at=CASE next_state WHEN 'executing' THEN clock_timestamp() ELSE dispatched_at END,
        response_at=CASE next_state WHEN 'verifying' THEN clock_timestamp() ELSE response_at END,
        terminal_at=CASE WHEN next_state IN ('attention_required','failed_no_effect') THEN clock_timestamp() ELSE terminal_at END,
        observed_effect_status=CASE next_state WHEN 'failed_no_effect' THEN 'absence_proven' ELSE observed_effect_status END
      WHERE attempt_id=aid;
    RETURN expected_version+1;
END $$;

-- An observer may use only its own coordinator-issued Observe session.
CREATE OR REPLACE FUNCTION pipeline_api.observe_admitted_item(pid UUID, ord INTEGER, sid UUID, oid UUID,
    health TEXT, clock TEXT, ttl_ms INTEGER) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE p pipeline_admission.plans; a pipeline_admission.principals; r pipeline_core.plan_resources; digest TEXT;
BEGIN
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid;
    a:=pipeline_admission.actor('observer',p.scope_id); p:=pipeline_admission.check_plan(pid);
    PERFORM pipeline_admission.check_session(sid,p.intent_id,p.revision,'observe');
    IF NOT EXISTS(SELECT 1 FROM pipeline_admission.session_grants WHERE session_id=sid AND beneficiary=SESSION_USER) THEN
        RAISE EXCEPTION 'observation session beneficiary denied' USING ERRCODE='42501'; END IF;
    IF ttl_ms IS NULL OR ttl_ms<1 OR ttl_ms>600000 OR health IS NULL OR clock IS NULL THEN
        RAISE EXCEPTION 'invalid observation context' USING ERRCODE='22023'; END IF;
    SELECT * INTO r FROM pipeline_core.plan_resources WHERE plan_id=pid AND ordinal=ord;
    IF NOT FOUND THEN RAISE EXCEPTION 'observation item missing' USING ERRCODE='23514'; END IF;
    digest:=pipeline_admission.digest('aprime/observation/v1',ARRAY[oid::TEXT,sid::TEXT,r.resource_id::TEXT,health,clock]);
    INSERT INTO pipeline_audit.observations(observation_id,kube_session_id,resource_id,schema_version,
        observation_digest,freshness,target_health,clock_status,observed_at,stale_after)
    VALUES(oid,sid,r.resource_id,'admission-v1',digest,'fresh',health,clock,clock_timestamp(),
        clock_timestamp()+make_interval(secs=>ttl_ms/1000.0));
    INSERT INTO pipeline_admission.observations VALUES(oid,p.scope_id,SESSION_USER);
    RETURN oid;
END $$;

-- A future definer error must not create an unbound Attempt or bypass the
-- per-Attempt barrier merely by skipping the public step's checks.
CREATE OR REPLACE FUNCTION pipeline_admission.attempt_row() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE pid UUID; plan pipeline_admission.plans; guard pipeline_audit.guard_decisions;
BEGIN
    IF TG_OP='INSERT' OR (NEW.state IN ('reserved','executing') AND NEW.state IS DISTINCT FROM OLD.state) THEN
        SELECT plan_id INTO pid FROM pipeline_admission.effects WHERE effect_id=NEW.effect_id;
        IF NOT FOUND THEN RAISE EXCEPTION 'effect is not admitted for new work' USING ERRCODE='23514'; END IF;
        plan:=pipeline_admission.check_plan(pid);
        PERFORM pipeline_admission.attempt_session(NEW.attempt_id,NEW.executor_epoch,plan.intent_id,plan.revision);
        IF TG_OP='UPDATE' THEN
            SELECT * INTO guard FROM pipeline_audit.guard_decisions WHERE attempt_id=NEW.attempt_id;
            IF NOT FOUND OR guard.decision<>'allow' THEN RAISE EXCEPTION 'admitted allow required' USING ERRCODE='23514'; END IF;
            PERFORM pipeline_admission.check_guard(guard);
        END IF;
    END IF;
    RETURN NEW;
END $$;

-- New unqualified Guards were already forbidden by 007. The context trigger
-- now derives session authority from the admitted Attempt, not Operation.
CREATE OR REPLACE FUNCTION pipeline_audit.validate_guard_context() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    IF NOT EXISTS(SELECT 1 FROM pipeline_core.effect_attempts WHERE attempt_id=NEW.attempt_id AND state='proposed') THEN
        RAISE EXCEPTION 'new Guard requires proposed Attempt' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.check_guard(NEW); RETURN NEW;
END $$;

-- Retired signatures cannot regain their old behavior from an accidental
-- future EXECUTE grant. Installation also revokes every actual grantee.
CREATE OR REPLACE FUNCTION pipeline_api.admit_session(iid UUID, rev BIGINT, sid UUID, rid UUID,
    ttl_ms INTEGER, config_digest TEXT, context_label TEXT) RETURNS UUID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN RAISE EXCEPTION 'permission denied: coordinator-issued sessions required' USING ERRCODE='42501'; END $$;
CREATE OR REPLACE FUNCTION pipeline_api.prepare_admitted_plan(iid UUID, rev BIGINT, sid UUID, pid UUID) RETURNS UUID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN RAISE EXCEPTION 'permission denied: stable plan API required' USING ERRCODE='42501'; END $$;
CREATE OR REPLACE FUNCTION pipeline_api.propose_admitted_attempt(eid UUID, aid UUID) RETURNS UUID
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN RAISE EXCEPTION 'permission denied: explicit attempt session required' USING ERRCODE='42501'; END $$;

-- Owner decision 26.10: one extra structural edge, no extra dispatch authority.
CREATE OR REPLACE FUNCTION pipeline_core.enforce_attempt_fsm()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.state <> 'proposed' OR NEW.dispatch_status <> 'not_committed'
           OR NEW.observed_effect_status <> 'not_checked' OR NEW.state_version <> 0
           OR NEW.dispatched_at IS NOT NULL OR NEW.response_at IS NOT NULL
           OR NEW.terminal_at IS NOT NULL THEN
            RAISE EXCEPTION 'attempt must start as proposed and not dispatched'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF ROW(NEW.attempt_id, NEW.effect_id, NEW.attempt_no, NEW.created_at)
           IS DISTINCT FROM ROW(OLD.attempt_id, OLD.effect_id, OLD.attempt_no, OLD.created_at)
       OR (OLD.dispatch_status <> 'not_committed'
           AND NEW.executor_epoch IS DISTINCT FROM OLD.executor_epoch) THEN
        RAISE EXCEPTION 'attempt identity is immutable' USING ERRCODE = '23514';
    END IF;

    IF NEW.state = OLD.state THEN
        -- Without a transition only updated_at and error_code may change;
        -- a terminal attempt does not change at all.
        IF OLD.state IN ('succeeded','failed_no_effect','reconciled_absent','denied',
                         'noop','cancelled','attention_required')
           OR ROW(NEW.dispatch_status, NEW.observed_effect_status, NEW.state_version,
                  NEW.dispatched_at, NEW.response_at, NEW.terminal_at)
              IS DISTINCT FROM ROW(OLD.dispatch_status, OLD.observed_effect_status,
                  OLD.state_version, OLD.dispatched_at, OLD.response_at, OLD.terminal_at) THEN
            RAISE EXCEPTION 'attempt projection changed without a transition'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF NOT (OLD.state, NEW.state) IN (
        ('proposed','denied'), ('proposed','noop'), ('proposed','reserved'), ('proposed','cancelled'),
        ('reserved','cancelled'), ('reserved','executing'),
        ('executing','verifying'), ('executing','failed_no_effect'), ('executing','indeterminate'),
        ('verifying','succeeded'), ('verifying','failed_no_effect'),
        ('verifying','reconciled_absent'), ('verifying','indeterminate'),
        ('indeterminate','reconciling'),
        ('reconciling','succeeded'), ('reconciling','failed_no_effect'),
        ('reconciling','reconciled_absent'), ('reconciling','indeterminate'),
        ('reconciling','attention_required')) THEN
        RAISE EXCEPTION 'illegal attempt transition % -> %', OLD.state, NEW.state
            USING ERRCODE = '23514';
    END IF;
    IF NEW.state_version IS DISTINCT FROM OLD.state_version + 1 THEN
        RAISE EXCEPTION 'attempt transition must increment state_version by one'
            USING ERRCODE = '23514';
    END IF;
    -- The write-ahead marker (I12) is never withdrawn or re-dated.
    IF (CASE NEW.dispatch_status WHEN 'not_committed' THEN 0 WHEN 'may_have_been_sent' THEN 1 ELSE 2 END)
       < (CASE OLD.dispatch_status WHEN 'not_committed' THEN 0 WHEN 'may_have_been_sent' THEN 1 ELSE 2 END)
       OR (OLD.dispatched_at IS NOT NULL AND NEW.dispatched_at IS DISTINCT FROM OLD.dispatched_at)
       OR (OLD.response_at IS NOT NULL AND NEW.response_at IS DISTINCT FROM OLD.response_at) THEN
        RAISE EXCEPTION 'dispatch marker cannot be withdrawn or rewritten'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

-- Typed termination is a local pre-dispatch fact, not an external outcome.
-- Workers finish only saved Deny/NoOp. Every cancellation uses the separate
-- coordinator-only API and validates the owner-approved source-state predicates.
CREATE TABLE pipeline_admission.attempt_terminations(
    attempt_id UUID PRIMARY KEY REFERENCES pipeline_core.effect_attempts,
    from_state TEXT NOT NULL CHECK(from_state IN ('proposed','reserved')),
    from_version BIGINT NOT NULL CHECK(from_version>=0),
    terminal_version BIGINT NOT NULL CHECK(terminal_version=from_version+1),
    state TEXT NOT NULL CHECK(state IN ('denied','noop','cancelled')),
    reason_code TEXT NOT NULL,
    guard_id UUID REFERENCES pipeline_audit.guard_decisions,
    session_id UUID NOT NULL REFERENCES pipeline_admission.session_grants,
    requested_by NAME NOT NULL, requested_role_oid OID NOT NULL,
    coordinator_epoch BIGINT REFERENCES pipeline_core.executor_epochs,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK((state='cancelled')=(coordinator_epoch IS NOT NULL)),
    CONSTRAINT termination_source_reason CHECK(
      (from_state='proposed' AND state IN ('denied','noop') AND reason_code IN ('GuardDenied','GuardNoOp')) OR
      (state='cancelled' AND (
        (from_state='proposed' AND reason_code IN ('SessionExpiredBeforeReserve','EpochChangedBeforeReserve',
          'GuardAllowExpiredBeforeReserve','AuthorizationExpiredBeforeReserve','OperationCancelled','OperationSuperseded')) OR
        (from_state='reserved' AND reason_code IN ('SessionExpiredBeforeDispatch','EpochChangedBeforeDispatch',
          'GuardAllowExpiredBeforeDispatch','AuthorizationExpiredBeforeDispatch','OperationCancelled','OperationSuperseded'))))),
    CHECK((state='denied')=(reason_code='GuardDenied')),
    CHECK((state='noop')=(reason_code='GuardNoOp')),
    CHECK(state='cancelled' OR guard_id IS NOT NULL),
    FOREIGN KEY(attempt_id,terminal_version) REFERENCES pipeline_audit.attempt_transitions(attempt_id,seq)
      DEFERRABLE INITIALLY DEFERRED
);
ALTER TABLE pipeline_admission.attempt_terminations OWNER TO pipeline_owner;
CREATE TRIGGER attempt_terminations_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.attempt_terminations
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();

-- A final release refusal without a cancellable Attempt has its own proof;
-- historical Attempt proofs are never rewritten into Operation-level refusals.
CREATE TABLE pipeline_admission.operation_rejections(
    operation_id UUID PRIMARY KEY REFERENCES pipeline_core.operations,
    authorization_id UUID NOT NULL REFERENCES pipeline_security.artifact_authorizations,
    reason_code TEXT NOT NULL CHECK(reason_code='AuthorizationExpiredBeforeReserve'),
    from_version BIGINT NOT NULL CHECK(from_version>=0),
    terminal_version BIGINT NOT NULL CHECK(terminal_version=from_version+1),
    requested_by NAME NOT NULL, requested_role_oid OID NOT NULL,
    coordinator_epoch BIGINT NOT NULL REFERENCES pipeline_core.executor_epochs,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE pipeline_admission.operation_rejections OWNER TO pipeline_owner;
CREATE TRIGGER operation_rejections_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.operation_rejections
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_api.finish_admitted_attempt(aid UUID, expected_version BIGINT, reason TEXT) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE plan pipeline_admission.plans; at pipeline_core.effect_attempts; actor pipeline_admission.principals;
    binding pipeline_admission.attempt_sessions; decision pipeline_audit.guard_decisions;
    previous pipeline_admission.attempt_terminations; desired TEXT;
BEGIN
    SELECT p.* INTO plan FROM pipeline_admission.plans p JOIN pipeline_admission.effects e USING(plan_id)
      JOIN pipeline_core.effect_attempts a USING(effect_id) WHERE a.attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'attempt is not admitted' USING ERRCODE='23514'; END IF;
    actor:=pipeline_admission.actor('worker',plan.scope_id);
    IF reason IS NOT NULL AND reason NOT IN ('GuardDenied','GuardNoOp') THEN
        RAISE EXCEPTION 'worker cannot cancel Attempt' USING ERRCODE='42501'; END IF;
    PERFORM pipeline_admission.lock_operation_context(plan.plan_id);
    IF expected_version IS NULL OR expected_version<0 OR expected_version=9223372036854775807 OR reason IS NULL THEN
        RAISE EXCEPTION 'bounded version and typed reason required' USING ERRCODE='22023'; END IF;
    SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
    SELECT * INTO previous FROM pipeline_admission.attempt_terminations WHERE attempt_id=aid;
    IF FOUND THEN
        IF ROW(previous.from_version,previous.reason_code) IS DISTINCT FROM ROW(expected_version,reason) OR
           ROW(at.state,at.state_version) IS DISTINCT FROM ROW(previous.state,previous.terminal_version) THEN
            RAISE EXCEPTION 'termination replay conflict' USING ERRCODE='23514'; END IF;
        RETURN previous.terminal_version;
    END IF;
    IF at.state_version IS DISTINCT FROM expected_version THEN
        RAISE EXCEPTION 'attempt version conflict' USING ERRCODE='23514'; END IF;
    IF at.dispatch_status<>'not_committed' OR at.state<>'proposed' THEN
        RAISE EXCEPTION 'worker termination requires proposed non-dispatched Attempt' USING ERRCODE='23514'; END IF;
    SELECT * INTO binding FROM pipeline_admission.attempt_sessions WHERE attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'attempt session binding missing' USING ERRCODE='23514'; END IF;
    SELECT * INTO decision FROM pipeline_audit.guard_decisions WHERE attempt_id=aid;
    IF decision.decision='deny' AND reason='GuardDenied' THEN desired:='denied';
    ELSIF decision.decision='noop' AND reason='GuardNoOp' THEN desired:='noop';
    ELSE RAISE EXCEPTION 'saved Guard verdict does not justify termination' USING ERRCODE='23514'; END IF;
    UPDATE pipeline_core.effect_attempts SET state=desired,state_version=state_version+1,
      updated_at=clock_timestamp(),terminal_at=clock_timestamp() WHERE attempt_id=aid;
    INSERT INTO pipeline_admission.attempt_terminations(attempt_id,from_state,from_version,terminal_version,state,
        reason_code,guard_id,session_id,requested_by,requested_role_oid)
      VALUES(aid,at.state,at.state_version,at.state_version+1,desired,reason,decision.guard_decision_id,binding.session_id,SESSION_USER,actor.role_oid);
    RETURN expected_version+1;
END $$;

-- Coordinator cleanup serializes with reserve and Guard creation on the exact
-- head -> Operation -> plan -> Attempt parents; fence follows Attempt as at PEP.
CREATE FUNCTION pipeline_api.cancel_admitted_attempt(aid UUID, expected_version BIGINT,
    expected_epoch BIGINT, reason TEXT) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE plan pipeline_admission.plans; at pipeline_core.effect_attempts; actor pipeline_admission.principals;
    binding pipeline_admission.attempt_sessions; decision pipeline_audit.guard_decisions;
    previous pipeline_admission.attempt_terminations; accepted pipeline_core.accepted_intents;
    current_epoch BIGINT; justified BOOLEAN:=FALSE; projected RECORD; terminal BOOLEAN;
BEGIN
    SELECT p.* INTO plan FROM pipeline_admission.plans p JOIN pipeline_admission.effects e USING(plan_id)
      JOIN pipeline_core.effect_attempts a USING(effect_id) WHERE a.attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'attempt is not admitted' USING ERRCODE='23514'; END IF;
    actor:=pipeline_admission.actor('coordinator');
    IF actor.scope_id<>plan.scope_id AND NOT EXISTS(SELECT 1 FROM pipeline_admission.platform_coordinators pc
        WHERE pc.login=SESSION_USER AND pc.role_oid=actor.role_oid) THEN
        RAISE EXCEPTION 'cancellation coordinator scope denied' USING ERRCODE='42501'; END IF;
    PERFORM pipeline_admission.lock_operation_context(plan.plan_id);
    IF expected_version IS NULL OR expected_version<0 OR expected_version=9223372036854775807 OR
       expected_epoch IS NULL OR expected_epoch<1 OR reason IS NULL THEN
        RAISE EXCEPTION 'bounded version, current epoch and typed reason required' USING ERRCODE='22023'; END IF;
    SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
    SELECT f.current_epoch INTO current_epoch FROM pipeline_core.executor_fence f WHERE singleton_id FOR SHARE;
    IF current_epoch IS DISTINCT FROM expected_epoch THEN
        RAISE EXCEPTION 'coordinator epoch conflict' USING ERRCODE='40001'; END IF;
    SELECT * INTO previous FROM pipeline_admission.attempt_terminations WHERE attempt_id=aid;
    IF FOUND THEN
        IF ROW(previous.from_version,previous.reason_code,previous.coordinator_epoch)
           IS DISTINCT FROM ROW(expected_version,reason,expected_epoch) OR
           ROW(at.state,at.state_version) IS DISTINCT FROM ROW('cancelled'::TEXT,previous.terminal_version) THEN
            RAISE EXCEPTION 'termination replay conflict' USING ERRCODE='23514'; END IF;
        RETURN previous.terminal_version;
    END IF;
    IF at.state_version IS DISTINCT FROM expected_version THEN
        RAISE EXCEPTION 'attempt version conflict' USING ERRCODE='23514'; END IF;
    IF at.state NOT IN ('proposed','reserved') THEN RAISE EXCEPTION 'cancellation requires proposed or reserved Attempt' USING ERRCODE='23514'; END IF;
    IF at.dispatch_status<>'not_committed' OR at.dispatched_at IS NOT NULL OR at.response_at IS NOT NULL THEN
        RAISE EXCEPTION 'proposed cancellation requires not_committed without marker/use' USING ERRCODE='23514'; END IF;
    IF at.state='proposed' AND (EXISTS(SELECT 1 FROM pipeline_core.budget_reservations WHERE attempt_id=aid) OR
       EXISTS(SELECT 1 FROM pipeline_audit.attempt_transitions WHERE attempt_id=aid AND to_state IN ('reserved','executing','verifying')) OR
       EXISTS(SELECT 1 FROM pipeline_audit.effect_receipts WHERE attempt_id=aid)) THEN
        RAISE EXCEPTION 'proposed cancellation has reservation/marker/use history' USING ERRCODE='23514'; END IF;
    -- The independent gate kernel has no accepted mapping to this historical
    -- store. Refuse cohosting rather than assert absence in an unjoined ledger.
    IF to_regnamespace('aprime_gate') IS NOT NULL THEN
        RAISE EXCEPTION 'proposed cancellation requires qualified gate ledger mapping' USING ERRCODE='23514'; END IF;
    SELECT * INTO decision FROM pipeline_audit.guard_decisions WHERE attempt_id=aid;
    IF decision.decision IN ('deny','noop') THEN
        RAISE EXCEPTION 'saved Deny/NoOp must finish without cancellation' USING ERRCODE='23514'; END IF;
    SELECT * INTO binding FROM pipeline_admission.attempt_sessions WHERE attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'attempt session binding missing' USING ERRCODE='23514'; END IF;
    IF (at.state='proposed' AND reason NOT IN ('SessionExpiredBeforeReserve','EpochChangedBeforeReserve',
          'GuardAllowExpiredBeforeReserve','AuthorizationExpiredBeforeReserve','OperationCancelled','OperationSuperseded')) OR
       (at.state='reserved' AND reason NOT IN ('SessionExpiredBeforeDispatch','EpochChangedBeforeDispatch',
          'GuardAllowExpiredBeforeDispatch','AuthorizationExpiredBeforeDispatch','OperationCancelled','OperationSuperseded')) THEN
        RAISE EXCEPTION 'reason does not match Attempt source state' USING ERRCODE='22023'; END IF;
    IF reason IN ('SessionExpiredBeforeReserve','EpochChangedBeforeReserve','GuardAllowExpiredBeforeReserve',
                  'SessionExpiredBeforeDispatch','EpochChangedBeforeDispatch','GuardAllowExpiredBeforeDispatch') THEN
        SELECT ai.* INTO accepted FROM pipeline_core.accepted_intents ai WHERE intent_id=plan.intent_id AND revision=plan.revision;
        IF EXISTS(SELECT 1 FROM pipeline_security.artifact_authorizations aa
             WHERE aa.artifact_authorization_id=accepted.artifact_authorization_id AND aa.valid_until<=clock_timestamp()) OR
           EXISTS(SELECT 1 FROM pipeline_admission.operation_closures WHERE operation_id=plan.operation_id) OR
           EXISTS(SELECT 1 FROM pipeline_admission.heads h JOIN pipeline_admission.intents i
             ON i.scope_id=h.scope_id AND i.stream=h.stream WHERE i.intent_id=plan.intent_id
             AND i.revision=plan.revision AND h.revision>plan.revision) THEN
            RAISE EXCEPTION 'terminal cause requires final reason' USING ERRCODE='23514'; END IF;
    END IF;
    CASE reason
      WHEN 'SessionExpiredBeforeReserve' THEN
        SELECT ks.valid_until<=clock_timestamp() INTO justified FROM pipeline_core.kube_sessions ks WHERE ks.kube_session_id=binding.session_id;
      WHEN 'EpochChangedBeforeReserve' THEN justified:=binding.executor_epoch<>current_epoch;
      WHEN 'GuardAllowExpiredBeforeReserve' THEN justified:=decision.decision='allow' AND decision.valid_until<=clock_timestamp();
      WHEN 'SessionExpiredBeforeDispatch' THEN
        SELECT ks.valid_until<=clock_timestamp() INTO justified FROM pipeline_core.kube_sessions ks WHERE ks.kube_session_id=binding.session_id;
      WHEN 'EpochChangedBeforeDispatch' THEN justified:=binding.executor_epoch<>current_epoch;
      WHEN 'GuardAllowExpiredBeforeDispatch' THEN justified:=decision.decision='allow' AND decision.valid_until<=clock_timestamp();
      WHEN 'AuthorizationExpiredBeforeReserve', 'AuthorizationExpiredBeforeDispatch' THEN
        SELECT ai.* INTO accepted FROM pipeline_core.accepted_intents ai WHERE intent_id=plan.intent_id AND revision=plan.revision;
        SELECT aa.valid_until<=clock_timestamp() INTO justified FROM pipeline_security.artifact_authorizations aa
          WHERE aa.artifact_authorization_id=accepted.artifact_authorization_id;
      WHEN 'OperationCancelled' THEN
        SELECT EXISTS(SELECT 1 FROM pipeline_admission.operation_closures c WHERE c.operation_id=plan.operation_id AND c.reason='cancelled') INTO justified;
      WHEN 'OperationSuperseded' THEN
        SELECT EXISTS(SELECT 1 FROM pipeline_admission.heads h
          JOIN pipeline_admission.intents i ON i.scope_id=h.scope_id AND i.stream=h.stream
          WHERE i.intent_id=plan.intent_id AND i.revision=plan.revision AND h.revision>plan.revision) INTO justified;
      ELSE RAISE EXCEPTION 'unsupported proposed cancellation reason' USING ERRCODE='22023';
    END CASE;
    IF justified IS DISTINCT FROM TRUE THEN
        RAISE EXCEPTION 'proposed cancellation reason is not supported by stored facts' USING ERRCODE='23514'; END IF;
    IF reason IN ('AuthorizationExpiredBeforeReserve','AuthorizationExpiredBeforeDispatch') THEN
        INSERT INTO pipeline_admission.operation_closures(operation_id,reason,requested_by)
          VALUES(plan.operation_id,'cancelled',SESSION_USER) ON CONFLICT(operation_id) DO NOTHING;
    END IF;
    UPDATE pipeline_core.effect_attempts SET state='cancelled',state_version=state_version+1,
      updated_at=clock_timestamp(),terminal_at=clock_timestamp() WHERE attempt_id=aid;
    INSERT INTO pipeline_admission.attempt_terminations(attempt_id,from_state,from_version,terminal_version,state,
        reason_code,guard_id,session_id,requested_by,requested_role_oid,coordinator_epoch)
      VALUES(aid,at.state,expected_version,expected_version+1,'cancelled',reason,decision.guard_decision_id,
        binding.session_id,SESSION_USER,actor.role_oid,current_epoch);
    IF reason IN ('AuthorizationExpiredBeforeReserve','AuthorizationExpiredBeforeDispatch') THEN
        SELECT * INTO projected FROM pipeline_admission.operation_projection(plan.operation_id);
        terminal:=projected.projected_state NOT IN ('active','indeterminate','proposed');
        UPDATE pipeline_core.operations o SET state=projected.projected_state,result_code=projected.projected_code,
          state_version=o.state_version+1,updated_at=clock_timestamp(),
          terminal_at=CASE WHEN terminal THEN coalesce(o.terminal_at,clock_timestamp()) ELSE NULL END
          WHERE o.operation_id=plan.operation_id AND ROW(o.state,o.result_code) IS DISTINCT FROM
            ROW(projected.projected_state,projected.projected_code);
    END IF;
    RETURN expected_version+1;
END $$;

-- SE-02: current coordinator can close expired admission before any Attempt,
-- after technical cancellation, or after proved no-effect. Never reclassify UNKNOWN.
CREATE FUNCTION pipeline_api.reject_expired_operation(op UUID, expected_version BIGINT, expected_epoch BIGINT)
RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE plan pipeline_admission.plans; actor pipeline_admission.principals; operation pipeline_core.operations;
    previous pipeline_admission.operation_rejections; current_epoch BIGINT; auth_id UUID;
BEGIN
    SELECT * INTO plan FROM pipeline_admission.plans WHERE operation_id=op;
    IF NOT FOUND THEN RAISE EXCEPTION 'operation is not admitted' USING ERRCODE='23514'; END IF;
    actor:=pipeline_admission.actor('coordinator');
    IF actor.scope_id<>plan.scope_id AND NOT EXISTS(SELECT 1 FROM pipeline_admission.platform_coordinators pc
        WHERE pc.login=SESSION_USER AND pc.role_oid=actor.role_oid) THEN
        RAISE EXCEPTION 'rejection coordinator scope denied' USING ERRCODE='42501'; END IF;
    PERFORM pipeline_admission.lock_operation_context(plan.plan_id);
    IF expected_version IS NULL OR expected_version<0 OR expected_version=9223372036854775807 OR
       expected_epoch IS NULL OR expected_epoch<1 THEN
        RAISE EXCEPTION 'bounded version and current epoch required' USING ERRCODE='22023'; END IF;
    SELECT * INTO operation FROM pipeline_core.operations WHERE operation_id=op FOR UPDATE;
    SELECT f.current_epoch INTO current_epoch FROM pipeline_core.executor_fence f WHERE singleton_id FOR SHARE;
    IF current_epoch IS DISTINCT FROM expected_epoch THEN
        RAISE EXCEPTION 'coordinator epoch conflict' USING ERRCODE='40001'; END IF;
    SELECT * INTO previous FROM pipeline_admission.operation_rejections WHERE operation_id=op;
    IF FOUND THEN
        IF ROW(previous.from_version,previous.coordinator_epoch) IS DISTINCT FROM ROW(expected_version,expected_epoch) OR
           ROW(operation.state,operation.result_code) IS DISTINCT FROM ROW('cancelled'::TEXT,'AuthorizationExpiredBeforeReserve'::TEXT) THEN
            RAISE EXCEPTION 'operation rejection replay conflict' USING ERRCODE='23514'; END IF;
        RETURN previous.terminal_version;
    END IF;
    IF operation.state_version IS DISTINCT FROM expected_version THEN
        RAISE EXCEPTION 'operation version conflict' USING ERRCODE='23514'; END IF;
    -- 010 permits retry after proved failed_no_effect. Refusing the next reserve
    -- on expiry preserves that sent history; every other sent Attempt blocks it.
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state<>'failed_no_effect' AND (a.dispatch_status<>'not_committed' OR a.dispatched_at IS NOT NULL OR a.response_at IS NOT NULL)) OR
       EXISTS(SELECT 1 FROM pipeline_audit.attempt_transitions t JOIN pipeline_core.effect_attempts a USING(attempt_id)
         JOIN pipeline_core.effects e USING(effect_id) WHERE e.operation_id=op AND a.state<>'failed_no_effect' AND t.to_state IN ('executing','verifying')) THEN
        RAISE EXCEPTION 'Operation rejection requires no dispatch history except failed_no_effect' USING ERRCODE='23514'; END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state NOT IN ('cancelled','denied','noop','succeeded','failed_no_effect','reconciled_absent','attention_required')) THEN
        RAISE EXCEPTION 'Operation rejection requires no live Attempt' USING ERRCODE='23514'; END IF;
    IF operation.state<>'active' OR operation.action<>'deploy' OR
       EXISTS(SELECT 1 FROM pipeline_admission.operation_closures WHERE operation_id=op) THEN
        RAISE EXCEPTION 'operation is not active deploy' USING ERRCODE='23514'; END IF;
    SELECT ai.artifact_authorization_id INTO auth_id FROM pipeline_core.accepted_intents ai
      WHERE ai.intent_id=plan.intent_id AND ai.revision=plan.revision;
    IF NOT EXISTS(SELECT 1 FROM pipeline_security.artifact_authorizations aa
        WHERE aa.artifact_authorization_id=auth_id AND aa.valid_until<=clock_timestamp()) THEN
        RAISE EXCEPTION 'authorization is not expired' USING ERRCODE='23514'; END IF;
    INSERT INTO pipeline_admission.operation_rejections(operation_id,authorization_id,reason_code,from_version,
        terminal_version,requested_by,requested_role_oid,coordinator_epoch)
      VALUES(op,auth_id,'AuthorizationExpiredBeforeReserve',expected_version,expected_version+1,SESSION_USER,actor.role_oid,current_epoch);
    INSERT INTO pipeline_admission.operation_closures(operation_id,reason,requested_by) VALUES(op,'cancelled',SESSION_USER);
    UPDATE pipeline_core.operations SET state='cancelled',result_code='AuthorizationExpiredBeforeReserve',
      state_version=state_version+1,updated_at=clock_timestamp(),terminal_at=clock_timestamp() WHERE operation_id=op;
    RETURN expected_version+1;
END $$;

-- Compatibility entry point keeps its Proposed-only contract under the same
-- parent/Attempt locks; it cannot turn into Reserved cancellation during a race.
CREATE FUNCTION pipeline_api.cancel_proposed_attempt(aid UUID, expected_version BIGINT,
    expected_epoch BIGINT, reason TEXT) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE pid UUID; at pipeline_core.effect_attempts;
BEGIN
    SELECT p.plan_id INTO pid FROM pipeline_admission.plans p JOIN pipeline_admission.effects e USING(plan_id)
      JOIN pipeline_core.effect_attempts a USING(effect_id) WHERE a.attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'attempt is not admitted' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.actor('coordinator');
    PERFORM pipeline_admission.lock_operation_context(pid);
    SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
    IF NOT EXISTS(SELECT 1 FROM pipeline_core.effect_attempts WHERE attempt_id=aid AND state='proposed') AND
       NOT EXISTS(SELECT 1 FROM pipeline_admission.attempt_terminations WHERE attempt_id=aid AND from_state='proposed' AND state='cancelled') THEN
        IF at.state_version IS DISTINCT FROM expected_version THEN
            RAISE EXCEPTION 'attempt version conflict' USING ERRCODE='23514'; END IF;
        RAISE EXCEPTION 'cancellation requires proposed Attempt' USING ERRCODE='23514'; END IF;
    RETURN pipeline_api.cancel_admitted_attempt(aid,expected_version,expected_epoch,reason);
END $$;

-- SE-01: only the actual immutable session beneficiary may append a receipt,
-- after a marker. Parent -> Attempt locks serialize this with cancellation.
CREATE FUNCTION pipeline_admission.validate_admitted_receipt() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE plan pipeline_admission.plans; at pipeline_core.effect_attempts;
BEGIN
    SELECT p.* INTO plan FROM pipeline_admission.plans p JOIN pipeline_admission.effects e USING(plan_id)
      JOIN pipeline_core.effect_attempts a USING(effect_id) WHERE a.attempt_id=NEW.attempt_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'receipt requires admitted Attempt' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.lock_operation_context(plan.plan_id);
    SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=NEW.attempt_id FOR UPDATE;
    IF at.dispatch_status='not_committed' THEN
        RAISE EXCEPTION 'receipt requires dispatch marker' USING ERRCODE='23514'; END IF;
    IF NOT EXISTS(SELECT 1 FROM pipeline_admission.attempt_sessions b
        JOIN pipeline_admission.principals p ON p.login=b.login AND p.role_oid=b.login_oid
        JOIN pg_catalog.pg_roles r ON r.oid=p.role_oid AND r.rolname=p.login
        WHERE b.attempt_id=NEW.attempt_id AND b.login=SESSION_USER AND p.purpose='worker' AND p.scope_id=plan.scope_id) THEN
        RAISE EXCEPTION 'receipt worker binding denied' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER receipt_admission_context BEFORE INSERT ON pipeline_audit.effect_receipts
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.validate_admitted_receipt();

-- The historical core CHECK lacks rejected. Preserve its storage vocabulary and
-- expose the owner's profile refusal in the public read model from typed code.
CREATE OR REPLACE VIEW pipeline_api.operation_status AS
SELECT operation_id,intent_id,intent_revision,action,
    CASE WHEN state='cancelled' AND result_code IN ('AuthorizationExpiredBeforeReserve','AuthorizationExpiredBeforeDispatch')
      THEN 'rejected'::TEXT ELSE state END AS state,
    created_at,updated_at,terminal_at,result_code FROM pipeline_core.operations;

CREATE OR REPLACE FUNCTION pipeline_admission.operation_projection(op UUID)
RETURNS TABLE(projected_state TEXT, projected_code TEXT)
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE closed TEXT;
BEGIN
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.dispatch_status<>'not_committed'
          AND a.state IN ('executing','verifying','indeterminate','reconciling')) THEN
        RETURN QUERY SELECT 'indeterminate'::TEXT,'OutcomePendingClassification'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state='attention_required') THEN
        RETURN QUERY SELECT 'attention_required'::TEXT,'AttentionRequired'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effects WHERE operation_id=op) AND NOT EXISTS(
        SELECT 1 FROM pipeline_core.effects e WHERE e.operation_id=op AND NOT EXISTS(
            SELECT 1 FROM pipeline_core.effect_attempts a WHERE a.effect_id=e.effect_id AND a.state='succeeded')) THEN
        RETURN QUERY SELECT 'succeeded'::TEXT,'Succeeded'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state='reconciled_absent') THEN
        RETURN QUERY SELECT 'failed'::TEXT,'ReconciledAbsent'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state='denied') THEN
        RETURN QUERY SELECT 'denied'::TEXT,'GuardDenied'::TEXT; RETURN;
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts a JOIN pipeline_core.effects e USING(effect_id)
        WHERE e.operation_id=op AND a.state='noop') THEN
        RETURN QUERY SELECT 'noop'::TEXT,'GuardNoOp'::TEXT; RETURN;
    END IF;
    SELECT reason INTO closed FROM pipeline_admission.operation_closures WHERE operation_id=op;
    IF FOUND THEN
        IF closed='cancelled' AND EXISTS(SELECT 1 FROM pipeline_admission.operation_rejections WHERE operation_id=op) THEN
            RETURN QUERY SELECT closed,'AuthorizationExpiredBeforeReserve'::TEXT; RETURN;
        END IF;
        IF closed='cancelled' AND EXISTS(SELECT 1 FROM pipeline_admission.attempt_terminations t
            JOIN pipeline_core.effect_attempts a USING(attempt_id) JOIN pipeline_core.effects e USING(effect_id)
            WHERE e.operation_id=op AND t.reason_code IN ('AuthorizationExpiredBeforeReserve','AuthorizationExpiredBeforeDispatch')) THEN
            RETURN QUERY SELECT closed,t.reason_code FROM pipeline_admission.attempt_terminations t
              JOIN pipeline_core.effect_attempts a USING(attempt_id) JOIN pipeline_core.effects e USING(effect_id)
              WHERE e.operation_id=op AND t.reason_code IN ('AuthorizationExpiredBeforeReserve','AuthorizationExpiredBeforeDispatch')
              ORDER BY t.recorded_at,t.attempt_id LIMIT 1; RETURN;
        END IF;
        RETURN QUERY SELECT closed,'AdmissionClosedAfterClassification'::TEXT; RETURN;
    END IF;
    RETURN QUERY SELECT 'active'::TEXT,NULL::TEXT;
END $$;

DO $$ DECLARE obj RECORD; acl RECORD; BEGIN
    FOR obj IN SELECT p.oid,p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
      WHERE (n.nspname='pipeline_admission' AND p.proname IN ('check_session','check_stable_plan','check_plan',
        'attempt_session','check_guard','attempt_row','step_admitted_attempt_v1','operation_projection','validate_admitted_receipt')) OR
        (n.nspname='pipeline_api' AND p.proname IN ('issue_admitted_session','admit_session','prepare_admitted_plan',
        'propose_admitted_attempt','seal_admitted_plan','record_admitted_guard','step_admitted_attempt','observe_admitted_item','finish_admitted_attempt','cancel_proposed_attempt','cancel_admitted_attempt','reject_expired_operation')) OR
        (n.nspname='pipeline_audit' AND p.proname='validate_guard_context') LOOP
        EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
        FOR acl IN SELECT a.grantee FROM pg_proc p CROSS JOIN LATERAL
          aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
          WHERE p.oid=obj.oid AND a.grantee<>p.proowner LOOP
            EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',obj.signature,
              CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
        END LOOP;
    END LOOP;
    FOR obj IN SELECT c.oid,c.oid::regclass object_name FROM pg_class c
      WHERE c.oid IN ('pipeline_admission.session_grants'::regclass,'pipeline_admission.attempt_sessions'::regclass,'pipeline_admission.attempt_terminations'::regclass,'pipeline_admission.operation_rejections'::regclass) LOOP
        FOR acl IN SELECT a.grantee FROM pg_class c CROSS JOIN LATERAL
          aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
          WHERE c.oid=obj.oid AND a.grantee<>c.relowner LOOP
            EXECUTE format('REVOKE ALL ON TABLE %s FROM %s',obj.object_name,
              CASE WHEN acl.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(acl.grantee)) END);
        END LOOP;
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.cancel_proposed_attempt(UUID,BIGINT,BIGINT,TEXT),
    pipeline_api.cancel_admitted_attempt(UUID,BIGINT,BIGINT,TEXT),
    pipeline_api.reject_expired_operation(UUID,BIGINT,BIGINT) TO pipeline_coordinator;
GRANT EXECUTE ON FUNCTION pipeline_api.issue_admitted_session(UUID,BIGINT,TEXT,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT)
    TO pipeline_coordinator;
GRANT EXECUTE ON FUNCTION pipeline_api.prepare_admitted_plan(UUID,BIGINT,UUID),
    pipeline_api.seal_admitted_plan(UUID,BIGINT) TO pipeline_planner;
GRANT EXECUTE ON FUNCTION pipeline_api.propose_admitted_attempt(UUID,UUID,UUID),
    pipeline_api.step_admitted_attempt(UUID,BIGINT,TEXT),pipeline_api.finish_admitted_attempt(UUID,BIGINT,TEXT) TO pipeline_writer;
GRANT EXECUTE ON FUNCTION pipeline_api.record_admitted_guard(UUID,UUID,UUID,TEXT,TEXT,INTEGER) TO pipeline_guard;
GRANT EXECUTE ON FUNCTION pipeline_api.observe_admitted_item(UUID,INTEGER,UUID,UUID,TEXT,TEXT,INTEGER) TO pipeline_observer;

-- Revoke every actual table/column grantee, including inherited group and
-- direct LOGIN grants; retain read privileges and owner-controlled future APIs.
DO $$ DECLARE grant_row RECORD;
BEGIN
    FOR grant_row IN SELECT DISTINCT c.oid::regclass object_name,acl.grantee
      FROM pg_catalog.pg_class c CROSS JOIN LATERAL
        pg_catalog.aclexplode(coalesce(c.relacl,pg_catalog.acldefault('r',c.relowner))) acl
      WHERE c.oid IN ('pipeline_core.budget_accounts'::regclass,'pipeline_core.budget_reservations'::regclass,
          'pipeline_core.recovery_episodes'::regclass,'pipeline_core.cooldowns'::regclass) AND acl.grantee NOT IN (c.relowner,'pipeline_owner'::regrole) LOOP
        EXECUTE format('REVOKE INSERT,UPDATE,DELETE,TRUNCATE ON TABLE %s FROM %s',grant_row.object_name,
          CASE WHEN grant_row.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(grant_row.grantee)) END);
    END LOOP;
    FOR grant_row IN SELECT DISTINCT c.oid::regclass object_name,a.attname,acl.grantee
      FROM pg_catalog.pg_class c JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid
      CROSS JOIN LATERAL pg_catalog.aclexplode(a.attacl) acl
      WHERE c.oid IN ('pipeline_core.budget_accounts'::regclass,'pipeline_core.budget_reservations'::regclass,
          'pipeline_core.recovery_episodes'::regclass,'pipeline_core.cooldowns'::regclass) AND acl.grantee NOT IN (c.relowner,'pipeline_owner'::regrole) LOOP
        EXECUTE format('REVOKE INSERT(%I),UPDATE(%I) ON TABLE %s FROM %s',grant_row.attname,grant_row.attname,grant_row.object_name,
          CASE WHEN grant_row.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(grant_row.grantee)) END);
    END LOOP;
END $$;
COMMENT ON FUNCTION pipeline_api.reject_expired_operation(UUID,BIGINT,BIGINT) IS
'Coordinator/platform-only CAS refusal of an admitted deploy Operation with DB-expired release authority, no live Attempt and every previously sent Attempt proved failed_no_effect. Lock head/Operation/plan then current fence; validate actual LOGIN/OID/scope/epoch. Atomic immutable proof, closure and rejected public projection; no Attempt history is rewritten. False expiry, stale CAS/epoch, active work or unresolved/other sent history fails closed. Replay returns historical version while current-epoch fenced.';
COMMENT ON TABLE pipeline_admission.operation_rejections IS
'Immutable authorization-expiry proof for one exact admitted Operation, stored release authorization, version and actual coordinator LOGIN/OID/epoch. Written only by reject_expired_operation with closure/projection in the same transaction, refusing a future reservation without a live Attempt. Earlier sent Attempts must be failed_no_effect and remain unchanged. Runtime has no direct DML; SQL expiry metadata is not cryptographic proof.';
COMMENT ON FUNCTION pipeline_api.cancel_admitted_attempt(UUID,BIGINT,BIGINT,TEXT) IS
'Coordinator/platform-only cancellation of Proposed/Reserved under head/Operation/plan/Attempt/fence locks. Current caller epoch, no marker, saved Deny/NoOp precedence, reason/source CHECK and DB time/head/epoch predicates are mandatory. Technical cancellation preserves active admission but retries need a fresh session/Guard. Authorization expiry is terminal rejected in public status; cancellation/supersede never reopen admission. Atomic proof, journal and projection.';
COMMENT ON FUNCTION pipeline_admission.validate_admitted_receipt() IS
'Owner-owned BEFORE INSERT barrier for worker receipts: lock admitted parents then Attempt, require a dispatch marker and actual LOGIN/OID matching its immutable session and current worker registration/scope. Expired sessions may record a response after sending; missing marker or foreign/recreated worker fails 23514. Receipt remains metadata, never outcome proof.';
COMMENT ON FUNCTION pipeline_api.cancel_proposed_attempt(UUID,BIGINT,BIGINT,TEXT) IS
'Coordinator/platform-only CAS cleanup before reserve under head/Operation/plan/Attempt/fence locks. Authenticate actual LOGIN/OID/scope and expected current epoch; require no reservation, marker/use or Deny/NoOp; derive a typed reason from DB time/epoch/closure. Session/epoch/Allow expiry may retry only with a fresh Attempt/session/Guard. Authorization expiry and OperationCancelled close admission. Proof, journal and outcome commit atomically. Unjoined gate ledger cohosting is refused.';
COMMENT ON FUNCTION pipeline_core.enforce_attempt_fsm() IS
'Historical attempt structural FSM plus owner-approved Proposed -> Cancelled edge. Terminal rows and durable markers stay immutable; new edge does not grant cancellation authority. Coordinator API validates current epoch, no reservation/use, Guard precedence and typed DB predicate. Unknown edges/invalid version fail 23514.';
COMMENT ON TABLE pipeline_admission.session_grants IS
'Immutable coordinator-issued session authority for one registered worker/observer, exact admitted intent/scope and historical global executor epoch. API writes it with session/run; identity replay never renews validity. Consumers check DB-clock lifetime/current epoch. Configuration labels are metadata, not TLS proof or a scoped lease.';
COMMENT ON TABLE pipeline_admission.attempt_sessions IS
'One immutable, globally single-Attempt session/worker/global-epoch binding per physical Attempt, written before its core row in the same transaction with a deferred FK. Guard binds this digest; reserve/marker require live authority and the actual worker LOGIN. Classification can continue after expiry without another send. Runtime has no direct writes.';
COMMENT ON FUNCTION pipeline_api.issue_admitted_session(UUID,BIGINT,TEXT,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT) IS
'Coordinator-only issuer for registered beneficiaries of its scope; explicitly registered platform coordinators may issue across scopes. Authenticate SESSION_USER, lock head then fence/epoch, check expected epoch/lease, bound expiry and record session/run/grant atomically. Exact replay is historical; mismatch fails without renewal. Metadata authority, not an authenticated Kubernetes connection.';
COMMENT ON FUNCTION pipeline_admission.check_session(UUID,UUID,BIGINT,TEXT) IS
'Private use-site check of coordinator provenance, beneficiary registration, intent/scope/owner/cluster/capability, run, current global epoch and DB-clock lifetime. Shared fence/epoch/beneficiary locks serialize rotation or registration change through caller commit. Expiry or mismatch raises 23514; no lease is refreshed.';
COMMENT ON FUNCTION pipeline_admission.check_stable_plan(UUID,BOOLEAN) IS
'Private stable eligibility/provenance check under head -> Operation -> plan locks. Require current admitted revision, active deploy Operation, v2 session-free header and immutable identity. No ephemeral session is checked: the Attempt owns dispatch authority. Missing/stale/closed/mismatched records fail 23514.';
COMMENT ON FUNCTION pipeline_admission.check_plan(UUID,BOOLEAN) IS
'Private new-work check combining stable plan eligibility with existing binding provenance/current validity. Session expiry or executor failover does not change the plan. Dispatch still requires current per-Attempt session, Guard and epoch; this check grants no I/O permission.';
COMMENT ON FUNCTION pipeline_api.prepare_admitted_plan(UUID,BIGINT,UUID) IS
'Planner-only atomic creation of one Operation/plan per admitted revision, bound to stable target/scope without a session. Exact plan-ID replay returns the same Operation; a different plan for the revision conflicts. No session, Guard or dispatch right is published.';
COMMENT ON FUNCTION pipeline_api.seal_admitted_plan(UUID,BIGINT) IS
'Planner-only atomic seal preserving inventory checks while computing aprime/plan/v2 from stable owner/cluster/scope and exact intent/item bytes. Session ID/digest and executor epoch are excluded. Item/plan uniqueness and CAS remain; failure publishes no partial seal.';
COMMENT ON FUNCTION pipeline_admission.attempt_session(UUID,BIGINT,UUID,BIGINT) IS
'Private check for creation, Guard and dispatch APIs/triggers: immutable worker/session/epoch relationship plus live coordinator-issued MutateOwned session of the exact intent. Mismatch/expiry raises 23514; recovery cannot rebind this record.';
COMMENT ON FUNCTION pipeline_api.propose_admitted_attempt(UUID,UUID,UUID) IS
'Worker-only proposal on a current active stable plan using its own live coordinator session. Serialize on Effect, recheck current scoped release and safe-retry rules, and store binding/Attempt/journal atomically. Replay retains session/Effect; no Guard or I/O right is minted.';
COMMENT ON FUNCTION pipeline_admission.check_guard(pipeline_audit.guard_decisions) IS
'Private derived-context barrier for recorder/triggers. Every verdict binds exact Attempt/plan/action/precondition/session, pinned policy/authorization identity and observation target/origin. Only Allow additionally needs current trust, live sessions, binding validity, freshness and expiry. Deny/noop cannot reserve or dispatch.';
COMMENT ON FUNCTION pipeline_api.record_admitted_guard(UUID,UUID,UUID,TEXT,TEXT,INTEGER) IS
'Guard-only immutable decision/event under head/Operation/plan/Attempt locks. Server derives the per-Attempt session digest and stored bindings. Deny/noop may record stale Allow context; Allow is repeated before marker. Error rolls back decision and event together.';
COMMENT ON FUNCTION pipeline_api.step_admitted_attempt(UUID,BIGINT,TEXT) IS
'Worker-only CAS/FSM step retaining 010 parent lock order and atomic outcome projection. Reserve/marker require the bound worker LOGIN and current per-Attempt Guard/session/epoch; classification remains possible by a scoped worker after expiry. No extra FSM edge or retry permission is introduced.';
COMMENT ON FUNCTION pipeline_api.observe_admitted_item(UUID,INTEGER,UUID,UUID,TEXT,TEXT,INTEGER) IS
'Observer-only scoped exact-item snapshot using its own live coordinator-issued Observe session. Caller must match beneficiary. Server records identity/time/digest plus origin/event atomically; metadata is not signed Witness outcome evidence.';
COMMENT ON FUNCTION pipeline_admission.attempt_row() IS
'Owner trigger rechecks stable plan and immutable live per-Attempt session/epoch for creation/reserve/marker, even if a definer skips its checks. Dispatch transitions also require current bound Allow. Classification retains history without session renewal; error aborts the caller transaction.';
COMMENT ON FUNCTION pipeline_audit.validate_guard_context() IS
'Guard INSERT trigger delegates to admitted per-Attempt context checks; Operation no longer supplies a session. New unqualified Guards remain refused as in 007. Historical rows are not qualified by this upgrade.';
COMMENT ON TABLE pipeline_admission.attempt_terminations IS
'Immutable pre-dispatch proof for exact Attempt/source/version/session and actual caller OID. Workers finish saved Deny/NoOp only; any cancellation requires coordinator epoch, a source-matched reason and DB predicate, never a marker. Proof, journal and projection commit together. Technical causes allow fresh authority; final reasons close admission. No cryptographic claim.';
COMMENT ON FUNCTION pipeline_api.finish_admitted_attempt(UUID,BIGINT,TEXT) IS
'Worker-only CAS completion of saved Deny/NoOp on a Proposed, non-dispatched Attempt under head/Operation/plan/Attempt locks. Cancellation reasons fail 42501; absent/mismatched Guard fails 23514. Exact replay returns historical version; failure rolls back proof/journal/projection. No worker cancellation API remains.';
COMMENT ON TABLE pipeline_admission.operation_closures IS
'Immutable first admission closure, separate from external outcome. Intake writes it through 010 projection; typed authorization expiry may write it through coordinator cancellation or reject_expired_operation. Only controlled owner APIs/triggers write it, atomically with the projected outcome. Sent UNKNOWN is never erased.';
COMMIT;
