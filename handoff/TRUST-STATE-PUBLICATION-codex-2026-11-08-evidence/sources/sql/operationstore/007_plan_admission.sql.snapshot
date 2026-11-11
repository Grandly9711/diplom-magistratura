-- TI-01 scoped admission kernel over the historical 001-006 conformance store.
-- Install on an operator-selected disposable stand. Existing plans are never
-- auto-sealed. This metadata boundary is not release/Witness cryptography or
-- a production schema upgrade. Public entry points authenticate SESSION_USER.
BEGIN;
LOCK TABLE pipeline_core.effects, pipeline_core.effect_attempts,
    pipeline_core.accepted_intents, pipeline_core.deployment_plans,
    pipeline_core.plan_resources IN ACCESS EXCLUSIVE MODE;
DO $$ BEGIN
    IF to_regprocedure('pipeline_core.reject_effect_identity_change()') IS NULL OR
       to_regprocedure('pipeline_audit.witness_evidence_bound(uuid,uuid)') IS NULL OR NOT EXISTS(
        SELECT 1 FROM pg_proc WHERE oid=to_regprocedure('pipeline_api.finalize_witness_attempt(uuid,text,bigint,uuid)')
          AND strpos(prosrc,'IF NOT pipeline_audit.witness_evidence_bound(p_attempt_id, p_verification_id) THEN')>0) THEN
        RAISE EXCEPTION 'admission requires 004/005/006' USING ERRCODE='23514';
    END IF;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts WHERE dispatch_status<>'not_committed'
        AND state NOT IN ('succeeded','failed_no_effect','reconciled_absent','attention_required')) THEN
        RAISE EXCEPTION 'admission installation requires quiescent historical work' USING ERRCODE='23514'; END IF;
END $$;
CREATE SCHEMA pipeline_admission AUTHORIZATION pipeline_owner;
REVOKE ALL ON SCHEMA pipeline_admission FROM PUBLIC;
DO $$ DECLARE role_name TEXT; BEGIN
    FOREACH role_name IN ARRAY ARRAY['pipeline_intake','pipeline_planner','pipeline_observer','pipeline_guard'] LOOP
        IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=role_name) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',role_name);
        END IF;
        IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=role_name AND
            (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)) OR
           EXISTS(SELECT 1 FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=role_name)) THEN
            RAISE EXCEPTION 'unsafe preexisting admission role' USING ERRCODE='23514'; END IF;
        EXECUTE format('GRANT USAGE ON SCHEMA pipeline_api TO %I',role_name);
    END LOOP;
END $$;

CREATE TABLE pipeline_admission.scopes(
    scope_id UUID PRIMARY KEY,
    owner_id UUID NOT NULL REFERENCES pipeline_core.owner_instances,
    cluster_id UUID NOT NULL REFERENCES pipeline_core.cluster_identities,
    namespace TEXT NOT NULL CHECK(namespace<>''),
    UNIQUE(owner_id,cluster_id,namespace)
);
CREATE TABLE pipeline_admission.principals(
    login NAME PRIMARY KEY, purpose TEXT NOT NULL CHECK(purpose IN ('intake','planner','worker','observer','guard')),
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes
);
CREATE TABLE pipeline_admission.heads(
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
    stream TEXT NOT NULL CHECK(stream<>''),
    intent_id UUID, revision BIGINT, version BIGINT NOT NULL DEFAULT 0 CHECK(version>=0),
    PRIMARY KEY(scope_id,stream), CHECK((intent_id IS NULL)=(revision IS NULL))
);
CREATE TABLE pipeline_admission.intents(
    intent_id UUID NOT NULL, revision BIGINT NOT NULL,
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
    stream TEXT NOT NULL, principal_ref TEXT NOT NULL, request_key TEXT NOT NULL,
    transport TEXT NOT NULL CHECK(transport IN ('direct_mtls','tor_exit_tls','tor_onion_mtls')),
    content_digest TEXT NOT NULL, template BYTEA NOT NULL,
    template_digest TEXT NOT NULL,
    PRIMARY KEY(intent_id,revision), UNIQUE(scope_id,request_key), UNIQUE(intent_id,revision,scope_id),
    FOREIGN KEY(intent_id,revision) REFERENCES pipeline_core.accepted_intents,
    FOREIGN KEY(scope_id,stream) REFERENCES pipeline_admission.heads
);
ALTER TABLE pipeline_admission.heads ADD FOREIGN KEY(intent_id,revision,scope_id)
    REFERENCES pipeline_admission.intents(intent_id,revision,scope_id);
CREATE TABLE pipeline_admission.sessions(
    session_id UUID PRIMARY KEY REFERENCES pipeline_core.kube_sessions,
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes, login NAME NOT NULL
);
CREATE TABLE pipeline_admission.runs(
    run_id UUID PRIMARY KEY REFERENCES pipeline_core.controller_runs,
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes, login NAME NOT NULL
);
CREATE TABLE pipeline_admission.plans(
    plan_id UUID PRIMARY KEY REFERENCES pipeline_core.deployment_plans,
    operation_id UUID NOT NULL UNIQUE REFERENCES pipeline_core.operations,
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
    intent_id UUID NOT NULL, revision BIGINT NOT NULL, container TEXT NOT NULL,
    stage TEXT NOT NULL DEFAULT 'draft' CHECK(stage IN ('draft','sealed')),
    version BIGINT NOT NULL DEFAULT 0 CHECK(version>=0),
    UNIQUE(intent_id,revision),
    UNIQUE(plan_id,operation_id),
    FOREIGN KEY(intent_id,revision,scope_id) REFERENCES pipeline_admission.intents(intent_id,revision,scope_id)
);
CREATE TABLE pipeline_admission.items(
    plan_id UUID NOT NULL REFERENCES pipeline_admission.plans, ordinal INTEGER NOT NULL CHECK(ordinal>=0),
    container TEXT NOT NULL, body BYTEA NOT NULL CHECK(octet_length(body)>0 AND octet_length(body)<=1048576),
    binding_digest TEXT, PRIMARY KEY(plan_id,ordinal),
    FOREIGN KEY(plan_id,ordinal) REFERENCES pipeline_core.plan_resources
);
CREATE TABLE pipeline_admission.effects(
    effect_id UUID PRIMARY KEY REFERENCES pipeline_core.effects DEFERRABLE INITIALLY DEFERRED,
    plan_id UUID NOT NULL, ordinal INTEGER NOT NULL, container TEXT NOT NULL,
    action_digest TEXT NOT NULL, precondition_digest TEXT NOT NULL,
    UNIQUE(plan_id,ordinal), FOREIGN KEY(plan_id,ordinal) REFERENCES pipeline_admission.items
);
ALTER TABLE pipeline_core.effects ADD UNIQUE(effect_id,plan_id,effect_no);
ALTER TABLE pipeline_admission.effects ADD FOREIGN KEY(effect_id,plan_id,ordinal)
    REFERENCES pipeline_core.effects(effect_id,plan_id,effect_no) DEFERRABLE INITIALLY DEFERRED;
-- Do not bless preexisting historical rows. New rows must satisfy these FKs.
ALTER TABLE pipeline_core.effects ADD CONSTRAINT admitted_effect_plan_resource_fk
    FOREIGN KEY(plan_id,resource_id) REFERENCES pipeline_core.plan_resources(plan_id,resource_id) NOT VALID;
ALTER TABLE pipeline_core.effects ADD CONSTRAINT admitted_effect_plan_operation_fk
    FOREIGN KEY(plan_id,operation_id) REFERENCES pipeline_admission.plans(plan_id,operation_id) NOT VALID;
CREATE TABLE pipeline_admission.observations(
    observation_id UUID PRIMARY KEY REFERENCES pipeline_audit.observations,
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes, login NAME NOT NULL
);
CREATE TABLE pipeline_admission.events(
    seq BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scope_id UUID NOT NULL REFERENCES pipeline_admission.scopes,
    intent_id UUID NOT NULL, revision BIGINT NOT NULL, object_id UUID NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('accepted','session','prepared','item','sealed','effect','guard')),
    content_digest TEXT NOT NULL, recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY(intent_id,revision) REFERENCES pipeline_admission.intents
);

-- This codec is versioned framing, not a signature verifier. All callers use a
-- fixed domain and explicit ordered fields. NULL differs from empty UTF-8 text.
CREATE FUNCTION pipeline_admission.frame(domain TEXT, fields TEXT[]) RETURNS BYTEA
LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog AS $$
DECLARE result BYTEA; field TEXT;
BEGIN
    IF domain IS NULL OR domain='' THEN RAISE EXCEPTION 'codec domain required' USING ERRCODE='22023'; END IF;
    result:=convert_to(octet_length(convert_to(domain,'UTF8'))::TEXT||':'||domain,'UTF8');
    FOREACH field IN ARRAY coalesce(fields,ARRAY[]::TEXT[]) LOOP
        result:=result||CASE WHEN field IS NULL THEN convert_to('-:','UTF8')
            ELSE convert_to(octet_length(convert_to(field,'UTF8'))::TEXT||':'||field,'UTF8') END;
    END LOOP;
    RETURN result;
END $$;
CREATE FUNCTION pipeline_admission.digest(domain TEXT, fields TEXT[]) RETURNS TEXT
LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $$
    SELECT 'sha256:'||encode(sha256(pipeline_admission.frame(domain,fields)),'hex')
$$;

-- Private authority lookup: a DTO, SET ROLE or caller-selected scope is never
-- identity. Registration is operator-only; groups merely grant API EXECUTE.
CREATE FUNCTION pipeline_admission.actor(purpose TEXT, scope UUID DEFAULT NULL)
RETURNS pipeline_admission.principals LANGUAGE plpgsql STABLE SET search_path=pg_catalog AS $$
DECLARE actor pipeline_admission.principals;
BEGIN
    IF current_setting('transaction_isolation')<>'read committed' THEN
        RAISE EXCEPTION 'admission requires READ COMMITTED' USING ERRCODE='22023'; END IF;
    SELECT p.* INTO actor FROM pipeline_admission.principals p
      WHERE p.login=SESSION_USER AND p.purpose=$1 AND ($2 IS NULL OR p.scope_id=$2);
    IF NOT FOUND THEN RAISE EXCEPTION 'admission principal/purpose/scope denied' USING ERRCODE='42501'; END IF;
    RETURN actor;
END $$;

CREATE FUNCTION pipeline_admission.lock_head(id UUID, rev BIGINT) RETURNS pipeline_admission.intents
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE intent pipeline_admission.intents; head pipeline_admission.heads;
BEGIN
    IF current_setting('transaction_isolation')<>'read committed' THEN
        RAISE EXCEPTION 'admission requires READ COMMITTED' USING ERRCODE='22023'; END IF;
    SELECT * INTO intent FROM pipeline_admission.intents i WHERE i.intent_id=id AND i.revision=rev;
    IF NOT FOUND THEN RAISE EXCEPTION 'intent is not admitted' USING ERRCODE='23514'; END IF;
    SELECT * INTO head FROM pipeline_admission.heads h
      WHERE h.scope_id=intent.scope_id AND h.stream=intent.stream FOR UPDATE;
    IF ROW(head.intent_id,head.revision) IS DISTINCT FROM ROW(id,rev) THEN
        RAISE EXCEPTION 'intent revision is not current' USING ERRCODE='23514'; END IF;
    RETURN intent;
END $$;

-- Session provenance/lifetime is repeated wherever a new right is created.
CREATE FUNCTION pipeline_admission.check_session(sid UUID, iid UUID, rev BIGINT, capability TEXT)
RETURNS pipeline_core.kube_sessions LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE session pipeline_core.kube_sessions;
BEGIN
    SELECT ks.* INTO session FROM pipeline_core.kube_sessions ks
      JOIN pipeline_admission.sessions s ON s.session_id=ks.kube_session_id
      JOIN pipeline_admission.intents i ON i.scope_id=s.scope_id AND i.intent_id=iid AND i.revision=rev
      JOIN pipeline_core.accepted_intents ai USING(intent_id,revision)
      JOIN pipeline_core.controller_runs r ON r.run_id=ks.run_id
      JOIN pipeline_core.executor_fence fence ON fence.singleton_id
      JOIN pipeline_core.executor_epochs epoch ON epoch.epoch=fence.current_epoch
     WHERE ks.kube_session_id=sid AND ks.capability=$4 AND ks.cluster_identity_id=ai.cluster_identity_id
       AND r.owner_instance_id=ai.owner_instance_id AND r.state='ready'
       AND r.executor_epoch=fence.current_epoch AND epoch.state='active' AND epoch.lease_expires_at>clock_timestamp()
       AND ks.valid_until>clock_timestamp();
    IF NOT FOUND THEN RAISE EXCEPTION 'session capability, owner or lifetime mismatch' USING ERRCODE='23514'; END IF;
    RETURN session;
END $$;

CREATE FUNCTION pipeline_admission.check_plan(pid UUID, sealed BOOLEAN DEFAULT TRUE)
RETURNS pipeline_admission.plans LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE plan pipeline_admission.plans; operation pipeline_core.operations; header pipeline_core.deployment_plans;
BEGIN
    SELECT * INTO plan FROM pipeline_admission.plans p WHERE p.plan_id=pid;
    IF NOT FOUND THEN RAISE EXCEPTION 'plan is not admitted' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.lock_head(plan.intent_id,plan.revision);
    SELECT * INTO operation FROM pipeline_core.operations o WHERE o.operation_id=plan.operation_id FOR SHARE;
    IF operation.state<>'active' OR operation.action<>'deploy' THEN
        RAISE EXCEPTION 'operation is not active deploy' USING ERRCODE='23514'; END IF;
    SELECT * INTO plan FROM pipeline_admission.plans p WHERE p.plan_id=pid FOR UPDATE;
    SELECT * INTO header FROM pipeline_core.deployment_plans WHERE plan_id=pid;
    IF ROW(header.intent_id,header.intent_revision,header.kube_session_id)
       IS DISTINCT FROM ROW(plan.intent_id,plan.revision,operation.kube_session_id) OR
       ROW(operation.intent_id,operation.intent_revision) IS DISTINCT FROM ROW(plan.intent_id,plan.revision) OR
       header.canonicalization_version<>'admission-v1' OR header.digest_algorithm<>'sha256' OR
       (plan.stage='sealed' AND operation.desired_effect_digest IS DISTINCT FROM header.plan_digest) THEN
        RAISE EXCEPTION 'plan header/operation provenance mismatch' USING ERRCODE='23514'; END IF;
    IF sealed AND plan.stage<>'sealed' THEN RAISE EXCEPTION 'plan is not sealed' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.check_session(operation.kube_session_id,plan.intent_id,plan.revision,'mutate_owned');
    PERFORM pipeline_admission.check_bindings(pid,FALSE);
    RETURN plan;
END $$;

-- Intake owns the monotonic stream head. Exact duplicate acceptance is a
-- historical read; it never moves the head back or permits new stale work.
CREATE FUNCTION pipeline_api.admit_intent(doc JSONB, expected_head BIGINT) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE a pipeline_admission.principals; s pipeline_admission.scopes;
    h pipeline_admission.heads; old pipeline_admission.intents;
    id UUID:=(doc->>'intent_id')::UUID; rev BIGINT:=(doc->>'revision')::BIGINT; content TEXT;
    template BYTEA; template_digest TEXT;
BEGIN
    a:=pipeline_admission.actor('intake');
    SELECT * INTO s FROM pipeline_admission.scopes WHERE scope_id=a.scope_id;
    IF doc IS NULL OR jsonb_typeof(doc)<>'object' OR
       doc - ARRAY['intent_id','revision','stream','request_key','principal','transport','name','container',
                   'payload_digest','artifact_digest','authorization','policy','template_hex'] <> '{}'::JSONB OR
       NOT doc ?& ARRAY['intent_id','revision','stream','request_key','principal','transport','name','container',
                         'payload_digest','artifact_digest','authorization','policy','template_hex'] OR
       EXISTS(SELECT 1 FROM jsonb_each_text(doc) e WHERE e.value IS NULL OR btrim(e.value)='') OR
       rev<1 OR expected_head<0 OR expected_head IS NULL THEN
        RAISE EXCEPTION 'invalid admission intent' USING ERRCODE='22023'; END IF;
    IF length(doc->>'template_hex')>2097152 THEN
        RAISE EXCEPTION 'intent template exceeds limit' USING ERRCODE='22023'; END IF;
    template:=decode(doc->>'template_hex','hex');
    IF octet_length(template)=0 THEN RAISE EXCEPTION 'intent template required' USING ERRCODE='22023'; END IF;
    template_digest:='sha256:'||encode(sha256(template),'hex');
    content:=pipeline_admission.digest('aprime/intent/v1',ARRAY[s.scope_id::TEXT,id::TEXT,rev::TEXT,
        doc->>'stream',doc->>'request_key',doc->>'principal',doc->>'transport',doc->>'name',doc->>'container',
        doc->>'payload_digest',template_digest,doc->>'artifact_digest',doc->>'authorization',doc->>'policy']);
    INSERT INTO pipeline_admission.heads(scope_id,stream) VALUES(a.scope_id,doc->>'stream') ON CONFLICT DO NOTHING;
    SELECT * INTO h FROM pipeline_admission.heads
      WHERE scope_id=a.scope_id AND stream=doc->>'stream' FOR UPDATE;
    SELECT * INTO old FROM pipeline_admission.intents WHERE intent_id=id AND revision=rev;
    IF FOUND THEN
        IF old.scope_id<>a.scope_id OR old.content_digest<>content THEN
            RAISE EXCEPTION 'intent replay conflict' USING ERRCODE='23514'; END IF;
        RETURN id;
    END IF;
    IF h.version<>expected_head OR rev<>h.version+1 OR (h.intent_id IS NOT NULL AND h.intent_id<>id) THEN
        RAISE EXCEPTION 'intent head conflict' USING ERRCODE='23514'; END IF;
    INSERT INTO pipeline_core.accepted_intents(intent_id,revision,intent_stream_key,owner_instance_id,
        cluster_identity_id,namespace,workload_api_group,workload_resource,workload_name,container_name,
        payload_digest,artifact_digest,artifact_authorization_id,canonicalization_version,guard_policy_digest,accepted_at)
    VALUES(id,rev,doc->>'stream',s.owner_id,s.cluster_id,s.namespace,'apps','deployments',doc->>'name',doc->>'container',
        doc->>'payload_digest',doc->>'artifact_digest',(doc->>'authorization')::UUID,'admission-v1',doc->>'policy',clock_timestamp());
    INSERT INTO pipeline_admission.intents VALUES(id,rev,a.scope_id,doc->>'stream',doc->>'principal',
        doc->>'request_key',doc->>'transport',content,template,template_digest);
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
        VALUES(a.scope_id,id,rev,id,'accepted',content);
    UPDATE pipeline_admission.heads SET intent_id=id,revision=rev,version=version+1
      WHERE scope_id=a.scope_id AND stream=doc->>'stream';
    -- Do not touch Attempt/dispatch history: sent work remains classifiable.
    UPDATE pipeline_core.operations o SET state='superseded',state_version=o.state_version+1,
        updated_at=clock_timestamp(),terminal_at=clock_timestamp()
      FROM pipeline_admission.plans p JOIN pipeline_admission.intents i USING(intent_id,revision)
     WHERE o.operation_id=p.operation_id AND i.scope_id=a.scope_id AND i.stream=doc->>'stream'
       AND i.revision<rev AND o.state IN ('proposed','active','indeterminate');
    RETURN id;
END $$;

-- Cluster registration remains platform-owned. Per-run sessions are cheap
-- scoped records; caller configuration digests are data, never TLS proof.
CREATE FUNCTION pipeline_api.admit_session(iid UUID, rev BIGINT, sid UUID, rid UUID,
    ttl_ms INTEGER, config_digest TEXT, context_label TEXT) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE a pipeline_admission.principals; i pipeline_admission.intents;
    ai pipeline_core.accepted_intents; r pipeline_admission.runs; cap TEXT; until TIMESTAMPTZ;
    old pipeline_core.kube_sessions;
BEGIN
    SELECT * INTO a FROM pipeline_admission.principals p
      WHERE p.login=SESSION_USER AND p.purpose IN ('worker','observer');
    IF NOT FOUND THEN RAISE EXCEPTION 'session principal denied' USING ERRCODE='42501'; END IF;
    i:=pipeline_admission.lock_head(iid,rev);
    IF i.scope_id<>a.scope_id THEN RAISE EXCEPTION 'session scope denied' USING ERRCODE='42501'; END IF;
    IF ttl_ms IS NULL OR ttl_ms<1 OR ttl_ms>600000 OR config_digest IS NULL OR config_digest='' THEN
        RAISE EXCEPTION 'session ttl/config invalid' USING ERRCODE='22023'; END IF;
    SELECT * INTO ai FROM pipeline_core.accepted_intents WHERE intent_id=iid AND revision=rev;
    cap:=CASE a.purpose WHEN 'worker' THEN 'mutate_owned' ELSE 'observe' END;
    SELECT ks.* INTO old FROM pipeline_core.kube_sessions ks JOIN pipeline_admission.sessions origin
      ON origin.session_id=ks.kube_session_id WHERE ks.kube_session_id=sid
        AND origin.scope_id=a.scope_id AND origin.login=SESSION_USER;
    IF FOUND THEN
        IF ROW(old.run_id,old.capability,old.kubeconfig_digest,old.context_label)
           IS DISTINCT FROM ROW(rid,cap,config_digest,context_label) THEN
            RAISE EXCEPTION 'session replay conflict' USING ERRCODE='23514'; END IF;
        RETURN sid;
    END IF;
    SELECT * INTO r FROM pipeline_admission.runs WHERE run_id=rid;
    IF FOUND AND (r.scope_id<>a.scope_id OR r.login<>SESSION_USER) THEN
        RAISE EXCEPTION 'session run owner denied' USING ERRCODE='42501'; END IF;
    IF NOT FOUND THEN
        INSERT INTO pipeline_core.controller_runs(run_id,owner_instance_id,executor_epoch,started_at,state)
        SELECT rid,ai.owner_instance_id,current_epoch,clock_timestamp(),'ready' FROM pipeline_core.executor_fence;
        INSERT INTO pipeline_admission.runs VALUES(rid,a.scope_id,SESSION_USER);
    END IF;
    until:=clock_timestamp()+make_interval(secs=>ttl_ms/1000.0);
    INSERT INTO pipeline_core.kube_sessions(kube_session_id,run_id,cluster_identity_id,kubeconfig_digest,
        context_label,capability,session_digest,captured_at,valid_until)
    VALUES(sid,rid,ai.cluster_identity_id,config_digest,context_label,cap,
        pipeline_admission.digest('aprime/session/v1',ARRAY[sid::TEXT,rid::TEXT,a.scope_id::TEXT,cap,config_digest]),
        clock_timestamp(),until);
    INSERT INTO pipeline_admission.sessions VALUES(sid,a.scope_id,SESSION_USER);
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
        SELECT a.scope_id,iid,rev,sid,'session',session_digest FROM pipeline_core.kube_sessions WHERE kube_session_id=sid;
    RETURN sid;
END $$;

CREATE FUNCTION pipeline_api.prepare_admitted_plan(iid UUID, rev BIGINT, sid UUID, pid UUID) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE a pipeline_admission.principals; i pipeline_admission.intents; ai pipeline_core.accepted_intents;
    op UUID:=gen_random_uuid(); old pipeline_admission.plans; session pipeline_core.kube_sessions;
BEGIN
    a:=pipeline_admission.actor('planner'); i:=pipeline_admission.lock_head(iid,rev);
    IF i.scope_id<>a.scope_id THEN RAISE EXCEPTION 'plan scope denied' USING ERRCODE='42501'; END IF;
    session:=pipeline_admission.check_session(sid,iid,rev,'mutate_owned');
    SELECT * INTO old FROM pipeline_admission.plans WHERE plan_id=pid;
    IF FOUND THEN
        IF ROW(old.intent_id,old.revision,old.scope_id) IS DISTINCT FROM ROW(iid,rev,a.scope_id) OR
           NOT EXISTS(SELECT 1 FROM pipeline_core.deployment_plans WHERE plan_id=pid AND kube_session_id=sid) THEN
            RAISE EXCEPTION 'plan replay conflict' USING ERRCODE='23514'; END IF;
        RETURN old.operation_id;
    END IF;
    SELECT * INTO ai FROM pipeline_core.accepted_intents WHERE intent_id=iid AND revision=rev;
    INSERT INTO pipeline_core.operations(operation_id,idempotency_version,idempotency_key,intent_id,intent_revision,
        kube_session_id,action,request_digest,desired_effect_digest,state,created_epoch,created_at,updated_at)
    SELECT op,'admission-v1',pid::TEXT,iid,rev,sid,'deploy',i.content_digest,'draft:'||pid::TEXT,'active',
        current_epoch,clock_timestamp(),clock_timestamp() FROM pipeline_core.executor_fence;
    INSERT INTO pipeline_core.deployment_plans(plan_id,intent_id,intent_revision,kube_session_id,strategy,
        plan_digest,canonicalization_version,inventory_digest,created_at)
    VALUES(pid,iid,rev,sid,'kubernetes_ssa','draft:'||pid::TEXT,'admission-v1','draft',clock_timestamp());
    INSERT INTO pipeline_admission.plans(plan_id,operation_id,scope_id,intent_id,revision,container)
      VALUES(pid,op,a.scope_id,iid,rev,ai.container_name);
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
        VALUES(a.scope_id,iid,rev,pid,'prepared',i.content_digest);
    RETURN op;
END $$;

-- Planner supplies bytes and typed preflight data; the resource/container must
-- match accepted intent. A template's actual Kubernetes meaning remains a PEP
-- check. This API never turns an observe item into a mutation.
CREATE FUNCTION pipeline_api.append_admitted_item(pid UUID, ord INTEGER, resource UUID, kind TEXT,
    container_name TEXT, body BYTEA, preflight TEXT, binding TEXT DEFAULT NULL,
    uid TEXT DEFAULT NULL, rv TEXT DEFAULT NULL, manager TEXT DEFAULT NULL) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE p pipeline_admission.plans; a pipeline_admission.principals; ai pipeline_core.accepted_intents;
    intent pipeline_admission.intents;
BEGIN
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid;
    a:=pipeline_admission.actor('planner',p.scope_id); p:=pipeline_admission.check_plan(pid,FALSE);
    IF p.stage<>'draft' THEN RAISE EXCEPTION 'sealed inventory is immutable' USING ERRCODE='23514'; END IF;
    SELECT * INTO ai FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision;
    SELECT * INTO intent FROM pipeline_admission.intents WHERE intent_id=p.intent_id AND revision=p.revision;
    IF body IS DISTINCT FROM intent.template THEN
        RAISE EXCEPTION 'plan template differs from accepted intent' USING ERRCODE='23514'; END IF;
    IF resource IS NULL THEN
        SELECT resource_id INTO resource FROM pipeline_core.resource_identities r
         WHERE r.cluster_identity_id=ai.cluster_identity_id AND r.api_group=ai.workload_api_group
           AND r.api_resource=ai.workload_resource AND r.namespace=ai.namespace AND r.name=ai.workload_name;
        IF NOT FOUND THEN
            resource:=gen_random_uuid();
            INSERT INTO pipeline_core.resource_identities(resource_id,cluster_identity_id,api_group,api_resource,namespace,name)
              VALUES(resource,ai.cluster_identity_id,ai.workload_api_group,ai.workload_resource,ai.namespace,ai.workload_name);
        END IF;
    END IF;
    IF container_name IS DISTINCT FROM ai.container_name OR NOT EXISTS(
        SELECT 1 FROM pipeline_core.resource_identities r WHERE r.resource_id=resource
          AND r.cluster_identity_id=ai.cluster_identity_id AND r.api_group=ai.workload_api_group
          AND r.api_resource=ai.workload_resource AND r.namespace=ai.namespace AND r.name=ai.workload_name) THEN
        RAISE EXCEPTION 'plan target/container mismatch' USING ERRCODE='23514'; END IF;
    IF kind='ssa_update' AND NOT EXISTS(
        SELECT 1 FROM pipeline_core.resource_bindings b WHERE b.resource_id=resource AND b.state='active'
          AND b.owner_instance_id=ai.owner_instance_id AND b.container_name=$5
          AND b.binding_digest=binding AND b.uid=$9 AND b.resource_version=$10
          AND pipeline_audit.evidence_signature_valid(b.last_verification_id)) THEN
        RAISE EXCEPTION 'owned update binding mismatch' USING ERRCODE='23514'; END IF;
    IF kind NOT IN ('create','ssa_update','observe') OR ord IS NULL OR ord<0 OR body IS NULL OR
       octet_length(body)=0 OR octet_length(body)>1048576 THEN
        RAISE EXCEPTION 'invalid plan item' USING ERRCODE='22023'; END IF;
    INSERT INTO pipeline_core.plan_resources(plan_id,ordinal,resource_id,intended_effect,manifest_digest,
        requested_owner_id,field_manager,preflight_status,expected_uid,expected_resource_version,mutation_scope_digest)
    VALUES(pid,ord,resource,kind,'sha256:'||encode(sha256(body),'hex'),ai.owner_instance_id,manager,preflight,uid,rv,
        pipeline_admission.digest('aprime/target/v1',ARRAY[ai.cluster_identity_id::TEXT,ai.namespace,ai.workload_name,container_name]));
    INSERT INTO pipeline_admission.items VALUES(pid,ord,container_name,body,binding);
    UPDATE pipeline_admission.plans SET version=version+1 WHERE plan_id=pid;
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
        VALUES(p.scope_id,p.intent_id,p.revision,pid,'item','sha256:'||encode(sha256(body),'hex'));
END $$;

CREATE FUNCTION pipeline_api.create_admitted_effect(pid UUID, ord INTEGER) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE p pipeline_admission.plans; a pipeline_admission.principals; h pipeline_core.deployment_plans;
    r pipeline_core.plan_resources; item pipeline_admission.items; eid UUID; action TEXT; pre TEXT;
BEGIN
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid;
    a:=pipeline_admission.actor('worker',p.scope_id); p:=pipeline_admission.check_plan(pid);
    SELECT effect_id INTO eid FROM pipeline_admission.effects WHERE plan_id=pid AND ordinal=ord;
    IF FOUND THEN RETURN eid; END IF; -- A different invocation cannot create another Effect.
    SELECT * INTO h FROM pipeline_core.deployment_plans WHERE plan_id=pid;
    SELECT * INTO r FROM pipeline_core.plan_resources WHERE plan_id=pid AND ordinal=ord;
    SELECT * INTO item FROM pipeline_admission.items WHERE plan_id=pid AND ordinal=ord;
    IF r.intended_effect IS NULL OR r.intended_effect NOT IN ('create','ssa_update') THEN
        RAISE EXCEPTION 'item does not permit a mutation' USING ERRCODE='23514'; END IF;
    pre:=pipeline_admission.digest('aprime/precondition/v1',ARRAY[r.resource_id::TEXT,item.container,
        r.preflight_status,item.binding_digest,r.expected_uid,r.expected_resource_version,r.field_manager]);
    action:=pipeline_admission.digest('aprime/action/v1',ARRAY[h.plan_digest,ord::TEXT,r.resource_id::TEXT,
        item.container,r.intended_effect,r.manifest_digest,pre]);
    eid:=gen_random_uuid();
    INSERT INTO pipeline_admission.effects VALUES(eid,pid,ord,item.container,action,pre);
    INSERT INTO pipeline_core.effects(effect_id,operation_id,plan_id,effect_no,effect_type,resource_id,
        target_digest,request_digest,fingerprint_version,effect_fingerprint,operation_marker,
        expected_binding_digest,expected_uid,expected_resource_version,state,created_at,updated_at)
    VALUES(eid,p.operation_id,pid,ord,CASE r.intended_effect WHEN 'create' THEN 'kube_create' ELSE 'kube_ssa_update' END,
        r.resource_id,r.mutation_scope_digest,action,'admission-v1',action,p.operation_id::TEXT,
        item.binding_digest,r.expected_uid,r.expected_resource_version,'planned',clock_timestamp(),clock_timestamp());
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
        VALUES(p.scope_id,p.intent_id,p.revision,eid,'effect',action);
    RETURN eid;
END $$;

CREATE FUNCTION pipeline_api.propose_admitted_attempt(eid UUID, aid UUID) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE e pipeline_admission.effects; p pipeline_admission.plans; a pipeline_admission.principals; n INTEGER;
BEGIN
    SELECT * INTO e FROM pipeline_admission.effects WHERE effect_id=eid;
    IF NOT FOUND THEN RAISE EXCEPTION 'effect is not admitted' USING ERRCODE='23514'; END IF;
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=e.plan_id;
    a:=pipeline_admission.actor('worker',p.scope_id); p:=pipeline_admission.check_plan(p.plan_id);
    PERFORM 1 FROM pipeline_core.effects WHERE effect_id=eid FOR UPDATE;
    IF EXISTS(SELECT 1 FROM pipeline_core.effect_attempts WHERE attempt_id=aid AND effect_id=eid) THEN RETURN aid; END IF;
    SELECT coalesce(max(attempt_no),0)+1 INTO n FROM pipeline_core.effect_attempts WHERE effect_id=eid;
    INSERT INTO pipeline_core.effect_attempts(attempt_id,effect_id,attempt_no,executor_epoch,state,
        dispatch_status,observed_effect_status,created_at,updated_at)
    SELECT aid,eid,n,current_epoch,'proposed','not_committed','not_checked',clock_timestamp(),clock_timestamp()
      FROM pipeline_core.executor_fence;
    RETURN aid;
END $$;

CREATE FUNCTION pipeline_api.observe_admitted_item(pid UUID, ord INTEGER, sid UUID, oid UUID,
    health TEXT, clock TEXT, ttl_ms INTEGER) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE p pipeline_admission.plans; a pipeline_admission.principals; r pipeline_core.plan_resources; digest TEXT;
BEGIN
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid;
    a:=pipeline_admission.actor('observer',p.scope_id); p:=pipeline_admission.check_plan(pid);
    PERFORM pipeline_admission.check_session(sid,p.intent_id,p.revision,'observe');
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

-- Validate an exact recorded Guard against live admitted context. Called by
-- recorder and again at reserve/marker; it never trusts client digest labels.
CREATE FUNCTION pipeline_admission.check_guard(g pipeline_audit.guard_decisions) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE e pipeline_admission.effects; p pipeline_admission.plans; ef pipeline_core.effects;
    ai pipeline_core.accepted_intents; h pipeline_core.deployment_plans; ob pipeline_audit.observations;
    session pipeline_core.kube_sessions;
BEGIN
    SELECT ad.* INTO e FROM pipeline_admission.effects ad JOIN pipeline_core.effect_attempts a USING(effect_id)
      WHERE a.attempt_id=g.attempt_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'guard effect is not admitted' USING ERRCODE='23514'; END IF;
    p:=pipeline_admission.check_plan(e.plan_id);
    SELECT * INTO ai FROM pipeline_core.accepted_intents WHERE intent_id=p.intent_id AND revision=p.revision;
    SELECT * INTO ef FROM pipeline_core.effects WHERE effect_id=e.effect_id;
    SELECT * INTO h FROM pipeline_core.deployment_plans WHERE plan_id=e.plan_id;
    SELECT * INTO session FROM pipeline_core.kube_sessions WHERE kube_session_id=h.kube_session_id;
    -- Match 003's evidence -> trust -> store -> key order before taking a
    -- binding lock; key revocation updates key first and then quarantines it.
    PERFORM pipeline_admission.check_bindings(p.plan_id,TRUE);
    PERFORM 1 FROM pipeline_security.trust_state FOR SHARE;
    PERFORM 1 FROM pipeline_security.artifact_authorizations WHERE artifact_authorization_id=ai.artifact_authorization_id FOR SHARE;
    IF g.artifact_authorization_id IS DISTINCT FROM ai.artifact_authorization_id OR NOT EXISTS(
        SELECT 1 FROM pipeline_security.artifact_authorizations aa JOIN pipeline_security.trust_state ts
          ON ts.current_epoch=aa.trust_epoch
         WHERE aa.artifact_authorization_id=ai.artifact_authorization_id AND aa.artifact_digest=ai.artifact_digest
           AND aa.verdict='allow' AND aa.valid_until>clock_timestamp() AND NOT ts.emergency_lockdown
           AND g.trust_epoch=ts.current_epoch) THEN
        RAISE EXCEPTION 'guard artifact authorization mismatch' USING ERRCODE='23514'; END IF;
    IF g.policy_digest IS DISTINCT FROM ai.guard_policy_digest OR NOT EXISTS(
        SELECT 1 FROM pipeline_security.guard_policy_artifacts pa WHERE pa.policy_id=g.policy_id
          AND pa.policy_digest=ai.guard_policy_digest) THEN
        RAISE EXCEPTION 'guard pinned policy mismatch' USING ERRCODE='23514'; END IF;
    IF ROW(g.plan_digest,g.action_digest,g.target_precondition_digest,g.session_digest)
       IS DISTINCT FROM ROW(h.plan_digest,e.action_digest,e.precondition_digest,session.session_digest) THEN
        RAISE EXCEPTION 'guard computed digest mismatch' USING ERRCODE='23514'; END IF;
    SELECT o.* INTO ob FROM pipeline_audit.observations o JOIN pipeline_admission.observations origin USING(observation_id)
      WHERE o.observation_id=g.observation_id AND origin.scope_id=p.scope_id;
    IF NOT FOUND OR ob.resource_id IS DISTINCT FROM ef.resource_id OR ob.freshness IS DISTINCT FROM 'fresh' OR
       ob.clock_status IS DISTINCT FROM 'trusted' OR ob.stale_after<=clock_timestamp() OR
       ob.observation_digest IS DISTINCT FROM g.observation_digest THEN
        RAISE EXCEPTION 'guard observation target, origin or freshness mismatch' USING ERRCODE='23514'; END IF;
    PERFORM pipeline_admission.check_session(ob.kube_session_id,p.intent_id,p.revision,'observe');
    IF g.valid_until<=clock_timestamp() THEN RAISE EXCEPTION 'guard expired' USING ERRCODE='23514'; END IF;
END $$;

CREATE FUNCTION pipeline_api.record_admitted_guard(aid UUID, oid UUID, gid UUID,
    verdict TEXT, reason TEXT, ttl_ms INTEGER) RETURNS UUID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE e pipeline_admission.effects; p pipeline_admission.plans; a pipeline_admission.principals;
    h pipeline_core.deployment_plans; ai pipeline_core.accepted_intents; g pipeline_audit.guard_decisions;
    existing pipeline_audit.guard_decisions; ob pipeline_audit.observations;
BEGIN
    SELECT ad.* INTO e FROM pipeline_admission.effects ad JOIN pipeline_core.effect_attempts at USING(effect_id)
      WHERE at.attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'guard effect is not admitted' USING ERRCODE='23514'; END IF;
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=e.plan_id;
    a:=pipeline_admission.actor('guard',p.scope_id); p:=pipeline_admission.check_plan(p.plan_id);
    PERFORM 1 FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
    SELECT * INTO existing FROM pipeline_audit.guard_decisions WHERE attempt_id=aid;
    IF FOUND THEN
        IF ROW(existing.guard_decision_id,existing.observation_id,existing.decision,existing.reason_code)
           IS DISTINCT FROM ROW(gid,oid,verdict,reason) THEN
            RAISE EXCEPTION 'guard replay conflict' USING ERRCODE='23514'; END IF;
        RETURN gid;
    END IF;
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
    SELECT session_digest INTO g.session_digest FROM pipeline_core.kube_sessions WHERE kube_session_id=h.kube_session_id;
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

CREATE FUNCTION pipeline_api.step_admitted_attempt(aid UUID, expected_version BIGINT, next_state TEXT) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE e pipeline_admission.effects; p pipeline_admission.plans; a pipeline_admission.principals;
    at pipeline_core.effect_attempts; g pipeline_audit.guard_decisions;
BEGIN
    SELECT ad.* INTO e FROM pipeline_admission.effects ad JOIN pipeline_core.effect_attempts x USING(effect_id)
      WHERE x.attempt_id=aid;
    IF NOT FOUND THEN RAISE EXCEPTION 'attempt is not admitted' USING ERRCODE='23514'; END IF;
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=e.plan_id;
    a:=pipeline_admission.actor('worker',p.scope_id);
    IF next_state IN ('reserved','executing') THEN p:=pipeline_admission.check_plan(p.plan_id); END IF;
    SELECT * INTO at FROM pipeline_core.effect_attempts WHERE attempt_id=aid FOR UPDATE;
    IF at.state_version IS DISTINCT FROM expected_version THEN RAISE EXCEPTION 'attempt version conflict' USING ERRCODE='23514'; END IF;
    IF next_state NOT IN ('reserved','executing','verifying','indeterminate','reconciling','attention_required','failed_no_effect')
       OR next_state IS NULL THEN RAISE EXCEPTION 'unsupported admission step' USING ERRCODE='22023'; END IF;
    IF next_state IN ('reserved','executing') THEN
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

CREATE FUNCTION pipeline_api.cancel_admitted_operation(pid UUID) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE p pipeline_admission.plans; a pipeline_admission.principals;
BEGIN
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid;
    a:=pipeline_admission.actor('intake',p.scope_id);
    PERFORM pipeline_admission.lock_head(p.intent_id,p.revision);
    UPDATE pipeline_core.operations SET state='cancelled',state_version=state_version+1,
        terminal_at=clock_timestamp(),updated_at=clock_timestamp() WHERE operation_id=p.operation_id;
END $$;

CREATE FUNCTION pipeline_admission.item_fields(pid UUID, ord INTEGER) RETURNS TEXT[]
LANGUAGE sql STABLE SET search_path=pg_catalog AS $$
    SELECT ARRAY[r.ordinal::TEXT,r.resource_id::TEXT,r.intended_effect,i.container,r.manifest_digest,
        r.requested_owner_id::TEXT,r.field_manager,r.preflight_status,r.expected_uid,r.expected_resource_version,
        r.mutation_scope_digest,i.binding_digest]
    FROM pipeline_core.plan_resources r JOIN pipeline_admission.items i USING(plan_id,ordinal)
    WHERE r.plan_id=pid AND r.ordinal=ord
$$;
CREATE FUNCTION pipeline_admission.check_bindings(pid UUID, hold_locks BOOLEAN) RETURNS VOID
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE item RECORD;
BEGIN
    FOR item IN SELECT r.resource_id,r.expected_uid,r.expected_resource_version,
        i.container,i.binding_digest,ai.owner_instance_id,b.binding_id,b.last_verification_id
      FROM pipeline_core.plan_resources r JOIN pipeline_admission.items i USING(plan_id,ordinal)
      JOIN pipeline_admission.plans p USING(plan_id)
      JOIN pipeline_core.accepted_intents ai ON ai.intent_id=p.intent_id AND ai.revision=p.revision
      LEFT JOIN pipeline_core.resource_bindings b ON b.binding_digest=i.binding_digest
      WHERE r.plan_id=pid AND r.intended_effect='ssa_update' ORDER BY r.ordinal LOOP
        IF hold_locks AND item.last_verification_id IS NOT NULL THEN
            PERFORM 1 FROM pipeline_audit.verification_evidence WHERE verification_id=item.last_verification_id FOR UPDATE;
            PERFORM 1 FROM pipeline_security.trust_state FOR SHARE;
            PERFORM 1 FROM pipeline_core.store_metadata FOR SHARE;
            PERFORM 1 FROM pipeline_security.witness_keys WHERE witness_key_id=(SELECT witness_key_id
                FROM pipeline_audit.verification_evidence WHERE verification_id=item.last_verification_id) FOR SHARE;
            PERFORM 1 FROM pipeline_core.resource_bindings WHERE binding_id=item.binding_id FOR SHARE;
        END IF;
        IF item.binding_id IS NULL OR NOT EXISTS(
            SELECT 1 FROM pipeline_core.resource_bindings b WHERE b.binding_id=item.binding_id
              AND b.state='active' AND b.resource_id=item.resource_id AND b.owner_instance_id=item.owner_instance_id
              AND b.container_name=item.container AND b.uid=item.expected_uid
              AND b.resource_version=item.expected_resource_version AND b.binding_digest=item.binding_digest
              AND pipeline_audit.evidence_signature_valid(b.last_verification_id)) THEN
            RAISE EXCEPTION 'owned update binding is not current' USING ERRCODE='23514'; END IF;
    END LOOP;
END $$;
CREATE FUNCTION pipeline_api.seal_admitted_plan(pid UUID, expected_version BIGINT) RETURNS TEXT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE p pipeline_admission.plans; a pipeline_admission.principals; h pipeline_core.deployment_plans;
    i pipeline_admission.intents; ai pipeline_core.accepted_intents; s pipeline_core.kube_sessions;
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
    SELECT * INTO s FROM pipeline_core.kube_sessions WHERE kube_session_id=h.kube_session_id;
    inventory:=pipeline_admission.frame('aprime/inventory/v1',ARRAY[]::TEXT[]);
    FOR ord IN SELECT ordinal FROM pipeline_admission.items WHERE plan_id=pid ORDER BY ordinal LOOP
        inventory:=inventory||pipeline_admission.frame('aprime/item/v1',pipeline_admission.item_fields(pid,ord));
    END LOOP;
    inv:='sha256:'||encode(sha256(inventory),'hex');
    fields:=ARRAY[p.intent_id::TEXT,p.revision::TEXT,p.operation_id::TEXT,p.scope_id::TEXT,
        h.kube_session_id::TEXT,s.session_digest,s.cluster_identity_id::TEXT,h.strategy,inv,
        p.container,i.principal_ref,i.request_key,i.transport,ai.payload_digest,i.template_digest,ai.artifact_digest,
        ai.artifact_authorization_id::TEXT,ai.guard_policy_digest];
    digest:=pipeline_admission.digest('aprime/plan/v1',fields);
    UPDATE pipeline_core.deployment_plans SET inventory_digest=inv,plan_digest=digest WHERE plan_id=pid;
    UPDATE pipeline_core.operations SET desired_effect_digest=digest WHERE operation_id=p.operation_id;
    UPDATE pipeline_admission.plans SET stage='sealed',version=version+1 WHERE plan_id=pid;
    INSERT INTO pipeline_admission.events(scope_id,intent_id,revision,object_id,kind,content_digest)
        VALUES(p.scope_id,p.intent_id,p.revision,pid,'sealed',digest);
    RETURN digest;
END $$;

-- Defense in depth for a bug in a definer caller: the selected row must still
-- satisfy every authoritative binding, not only the old session/digest labels.
CREATE FUNCTION pipeline_admission.guard_row() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN PERFORM pipeline_admission.check_guard(NEW); RETURN NEW; END $$;
CREATE TRIGGER admission_guard_context BEFORE INSERT ON pipeline_audit.guard_decisions
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.guard_row();

CREATE FUNCTION pipeline_admission.attempt_row() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE pid UUID;
BEGIN
    IF TG_OP='INSERT' OR (NEW.state IN ('reserved','executing') AND NEW.state IS DISTINCT FROM OLD.state) THEN
        SELECT plan_id INTO pid FROM pipeline_admission.effects WHERE effect_id=NEW.effect_id;
        IF NOT FOUND THEN RAISE EXCEPTION 'effect is not admitted for new work' USING ERRCODE='23514'; END IF;
        PERFORM pipeline_admission.check_plan(pid);
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER admission_attempt_context BEFORE INSERT OR UPDATE ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.attempt_row();

-- All child writers serialize on the same parent as seal. Runtime has no raw
-- DML, but these checks also catch an accidentally broadened definer caller.
CREATE FUNCTION pipeline_admission.plan_row() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE pid UUID; p pipeline_admission.plans;
BEGIN
    IF TG_OP='INSERT' THEN pid:=NEW.plan_id; ELSE pid:=OLD.plan_id; END IF;
    SELECT * INTO p FROM pipeline_admission.plans WHERE plan_id=pid FOR UPDATE;
    IF FOUND AND p.stage='sealed' THEN
        RAISE EXCEPTION 'sealed plan is immutable' USING ERRCODE='23514'; END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; END IF;
    IF TG_OP='UPDATE' AND NEW.plan_id IS DISTINCT FROM OLD.plan_id THEN
        RAISE EXCEPTION 'plan identity is immutable' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER admission_inventory_immutable BEFORE INSERT OR UPDATE OR DELETE ON pipeline_core.plan_resources
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.plan_row();
CREATE TRIGGER admission_header_immutable BEFORE UPDATE OR DELETE ON pipeline_core.deployment_plans
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.plan_row();

CREATE FUNCTION pipeline_admission.operation_row() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE mutable TEXT[]:=ARRAY['state','state_version','updated_at','terminal_at','result_code',
    'result_schema_version','result_digest','result_ref'];
BEGIN
    IF EXISTS(SELECT 1 FROM pipeline_admission.plans p WHERE p.operation_id=OLD.operation_id AND p.stage='draft') THEN
        mutable:=mutable||'desired_effect_digest'::TEXT;
    END IF;
    IF (to_jsonb(OLD)-mutable) IS DISTINCT FROM (to_jsonb(NEW)-mutable) THEN
        RAISE EXCEPTION 'operation provenance is immutable' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER admission_operation_identity BEFORE UPDATE ON pipeline_core.operations
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.operation_row();

-- Private rows carry authoritative relationships. Only the declared APIs may
-- mutate them; immutable intent/session/identity rows cannot be reassigned.
CREATE FUNCTION pipeline_admission.immutable_row() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
BEGIN RAISE EXCEPTION 'admission provenance is immutable' USING ERRCODE='55000'; END $$;
DO $$ DECLARE table_name TEXT; BEGIN
    FOREACH table_name IN ARRAY ARRAY['accepted_intents','cluster_identities','resource_identities','kube_sessions'] LOOP
        EXECUTE format('CREATE TRIGGER admission_provenance_immutable BEFORE UPDATE OR DELETE ON pipeline_core.%I '
            'FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row()',table_name);
    END LOOP;
    FOREACH table_name IN ARRAY ARRAY['intents','sessions','runs','items','effects','observations','events'] LOOP
        EXECUTE format('CREATE TRIGGER admission_row_immutable BEFORE UPDATE OR DELETE ON pipeline_admission.%I '
            'FOR EACH ROW EXECUTE FUNCTION pipeline_admission.immutable_row()',table_name);
    END LOOP;
END $$;

-- The runtime group has no raw path around parent locks, scope or Guard/PDP.
-- Existing Witness/finalizer definer APIs retain their separate capabilities.
DO $$ DECLARE role_name TEXT; BEGIN
    FOREACH role_name IN ARRAY ARRAY['pipeline_writer','pipeline_controller','pipeline_executor','pipeline_witness',
        'pipeline_reader','pipeline_auditor','pipeline_backup','pipeline_incident_responder',
        'pipeline_intake','pipeline_planner','pipeline_observer','pipeline_guard'] LOOP
        EXECUTE format('REVOKE INSERT,UPDATE,DELETE,TRUNCATE ON pipeline_core.accepted_intents,
            pipeline_core.deployment_plans,pipeline_core.plan_resources,pipeline_core.resource_identities,
            pipeline_core.cluster_identities,pipeline_core.kube_sessions,pipeline_core.controller_runs,
            pipeline_core.operations,pipeline_core.effects,pipeline_core.effect_attempts,pipeline_core.resource_bindings,
            pipeline_audit.observations,pipeline_audit.guard_decisions FROM %I',role_name);
    END LOOP;
END $$;
DO $$ DECLARE obj RECORD; role_name TEXT; BEGIN
    FOR obj IN SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='pipeline_admission' AND c.relkind='r' LOOP
        EXECUTE format('ALTER TABLE %I.%I OWNER TO pipeline_owner',obj.nspname,obj.relname);
        EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM PUBLIC',obj.nspname,obj.relname);
        FOREACH role_name IN ARRAY ARRAY['pipeline_writer','pipeline_controller','pipeline_executor','pipeline_witness',
            'pipeline_reader','pipeline_auditor','pipeline_backup','pipeline_incident_responder',
            'pipeline_intake','pipeline_planner','pipeline_observer','pipeline_guard'] LOOP
            EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM %I',obj.nspname,obj.relname,role_name);
        END LOOP;
    END LOOP;
    FOR obj IN SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='pipeline_admission' AND c.relkind='S' LOOP
        EXECUTE format('REVOKE ALL ON SEQUENCE %I.%I FROM PUBLIC',obj.nspname,obj.relname);
        FOREACH role_name IN ARRAY ARRAY['pipeline_writer','pipeline_controller','pipeline_executor','pipeline_witness',
            'pipeline_reader','pipeline_auditor','pipeline_backup','pipeline_incident_responder',
            'pipeline_intake','pipeline_planner','pipeline_observer','pipeline_guard'] LOOP
            EXECUTE format('REVOKE ALL ON SEQUENCE %I.%I FROM %I',obj.nspname,obj.relname,role_name);
        END LOOP;
    END LOOP;
    FOR obj IN SELECT p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname='pipeline_admission' OR (n.nspname='pipeline_api' AND p.proname IN (
            'admit_intent','admit_session','prepare_admitted_plan','append_admitted_item','seal_admitted_plan',
            'create_admitted_effect','propose_admitted_attempt','observe_admitted_item','record_admitted_guard',
            'step_admitted_attempt','cancel_admitted_operation')) LOOP
        EXECUTE format('ALTER FUNCTION %s OWNER TO pipeline_owner',obj.signature);
        EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',obj.signature);
        FOREACH role_name IN ARRAY ARRAY['pipeline_writer','pipeline_controller','pipeline_executor','pipeline_witness',
            'pipeline_reader','pipeline_auditor','pipeline_backup','pipeline_incident_responder',
            'pipeline_intake','pipeline_planner','pipeline_observer','pipeline_guard'] LOOP
            EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %I',obj.signature,role_name);
        END LOOP;
    END LOOP;
    FOREACH role_name IN ARRAY ARRAY['pipeline_writer','pipeline_controller','pipeline_executor','pipeline_witness',
        'pipeline_reader','pipeline_auditor','pipeline_backup','pipeline_incident_responder',
        'pipeline_intake','pipeline_planner','pipeline_observer','pipeline_guard'] LOOP
        EXECUTE format('REVOKE ALL ON SCHEMA pipeline_admission FROM %I',role_name);
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.admit_intent(JSONB,BIGINT),pipeline_api.cancel_admitted_operation(UUID)
    TO pipeline_intake;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_writer;
GRANT EXECUTE ON FUNCTION pipeline_api.admit_session(UUID,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT) TO pipeline_writer,pipeline_observer;
GRANT EXECUTE ON FUNCTION pipeline_api.prepare_admitted_plan(UUID,BIGINT,UUID,UUID),
    pipeline_api.append_admitted_item(UUID,INTEGER,UUID,TEXT,TEXT,BYTEA,TEXT,TEXT,TEXT,TEXT,TEXT),
    pipeline_api.seal_admitted_plan(UUID,BIGINT) TO pipeline_planner;
GRANT EXECUTE ON FUNCTION pipeline_api.create_admitted_effect(UUID,INTEGER),
    pipeline_api.propose_admitted_attempt(UUID,UUID),pipeline_api.step_admitted_attempt(UUID,BIGINT,TEXT) TO pipeline_writer;
GRANT EXECUTE ON FUNCTION pipeline_api.observe_admitted_item(UUID,INTEGER,UUID,UUID,TEXT,TEXT,INTEGER) TO pipeline_observer;
GRANT EXECUTE ON FUNCTION pipeline_api.record_admitted_guard(UUID,UUID,UUID,TEXT,TEXT,INTEGER) TO pipeline_guard;
COMMENT ON SCHEMA pipeline_admission IS
'TI-01 conformance admission kernel: operator-owned scoped principals, locked monotonic heads, sealed plans, one Effect per item and capability-separated Guard inputs. SQL metadata is not a cryptographic verification or a Kubernetes dispatch capability.';
COMMENT ON TABLE pipeline_admission.principals IS
'Operator-only SESSION_USER to purpose/scope mapping. Runtime cannot register itself, change scope by SET ROLE/GUC, or own admission objects.';
COMMENT ON TABLE pipeline_admission.heads IS
'Versioned current intent head per scope/stream. Acceptance, seal, Effect, Attempt, Guard, reserve and marker take this lock before operation/plan/attempt locks; historical classification does not mint new work.';
COMMENT ON TABLE pipeline_admission.effects IS
'Immutable authoritative plan item to Effect mapping, UNIQUE(plan_id,ordinal). A new invocation cannot create a fresh Effect to evade same-Effect retry rules.';
COMMENT ON TABLE pipeline_admission.events IS
'Append-only metadata admission events in the same transaction as head/session/plan/Effect/Guard publication. Server timestamps and scoped object links are audit facts, not signatures or a tamper-proof external checkpoint.';
COMMENT ON TABLE pipeline_admission.intents IS
'Immutable accepted scope/principal/request/transport and exact template bytes/digest. Template digest is separate from spec payload_digest and artifact_digest; SQL imports these claims from Intake, external authorization still needs independent verification.';
COMMENT ON TABLE pipeline_admission.plans IS
'One admitted plan per intent revision and one Operation per plan. Draft -> sealed publishes complete inventory and server-derived plan digest atomically; no automatic qualification of historical plans.';
COMMENT ON FUNCTION pipeline_api.admit_intent(JSONB,BIGINT) IS
'Intake-only scoped acceptance with expected head version. Exact repeats are historical reads; N+1 advances the locked head and supersedes older Operations without erasing sent Attempts. Any error rolls back acceptance/head/events together. Imported metadata is not a verified external release signature.';
COMMENT ON FUNCTION pipeline_api.prepare_admitted_plan(UUID,BIGINT,UUID,UUID) IS
'Planner-only current-intent preparation creates one immutable plan/Operation relationship using a live scoped mutate session. Duplicate IDs retain meaning; different plans for one accepted revision conflict. No dispatch authority is created.';
COMMENT ON FUNCTION pipeline_api.append_admitted_item(UUID,INTEGER,UUID,TEXT,TEXT,BYTEA,TEXT,TEXT,TEXT,TEXT,TEXT) IS
'Planner-only append under current head and parent plan lock. Resource/container and exact accepted template must match; owned update requires active current checked binding. Sealed inventory rejects all further writes. Actual Kubernetes template parsing and ownership still require the independent PEP.';
COMMENT ON FUNCTION pipeline_api.seal_admitted_plan(UUID,BIGINT) IS
'Planner-only seal checks current intent, active Operation/session and complete canonical inventory. Store computes inventory/plan digests and records the immutable publication event in one transaction. Failure publishes nothing; seal/replay is not dispatch permission.';
COMMENT ON FUNCTION pipeline_api.create_admitted_effect(UUID,INTEGER) IS
'Worker-only current sealed item to Effect. Derives target, kind, container, body/precondition bindings; UNIQUE(plan_id,ordinal) is independent of invocation identity. Returns the same existing Effect, never another attempt or I/O right.';
COMMENT ON FUNCTION pipeline_api.propose_admitted_attempt(UUID,UUID) IS
'Worker-only current admitted Effect proposal under head/Operation/plan/Effect locks. Stable Attempt ID replays without new work; other IDs remain subject to the historical same-Effect NO_EFFECT retry barrier and transactional 002 journal.';
COMMENT ON FUNCTION pipeline_api.observe_admitted_item(UUID,INTEGER,UUID,UUID,TEXT,TEXT,INTEGER) IS
'Observer-only scoped metadata snapshot of the exact item using a live observe session. Server chooses times and resource; origin is recorded atomically. This metadata is not signed Witness outcome evidence.';
COMMENT ON FUNCTION pipeline_api.record_admitted_guard(UUID,UUID,UUID,TEXT,TEXT,INTEGER) IS
'Guard-only scoped PDP recording. Store derives artifact authorization/policy/canonical digests, checks admitted fresh observation origin/target and live context, and atomically stores one decision/event. Worker cannot pass allowed=true through this capability. PEP must independently verify real authorization and current trust.';
COMMENT ON FUNCTION pipeline_api.cancel_admitted_operation(UUID) IS
'Intake-only cancellation under stream head lock. New Effect/Attempt/Guard/reserve/marker is denied; previously sent work remains classifiable and no external request is revoked.';
COMMENT ON FUNCTION pipeline_api.admit_session(UUID,BIGINT,UUID,UUID,INTEGER,TEXT,TEXT) IS
'Worker or observer scoped session creation: cluster/owner copied from current accepted intent; purpose determines capability, server assigns bounded lifetime. Caller config/context digests are metadata; TLS pin verification remains the use-site responsibility.';
COMMENT ON FUNCTION pipeline_api.step_admitted_attempt(UUID,BIGINT,TEXT) IS
'Worker-only scoped CAS step. Reserve/marker lock current head before Attempt and recheck operation, sealed plan, session, Guard authorization/policy/observation/digests and live trust. Classification preserves unknown outcomes even after supersede; return is database metadata, never permission for network I/O.';
COMMIT;
