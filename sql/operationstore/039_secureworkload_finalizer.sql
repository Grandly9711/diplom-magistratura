-- Opt-in, single-admission lifecycle for one physical SecureWorkload UID.
BEGIN;
CREATE ROLE pipeline_secureworkload_finalizer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_secureworkload_finalizer;
SET LOCAL ROLE pipeline_owner;

CREATE TABLE pipeline_admission.secureworkload_lifecycles (
    cluster_identity text NOT NULL, cr_uid text NOT NULL, scope_id uuid NOT NULL REFERENCES pipeline_admission.scopes,
    namespace text NOT NULL, resource_name text NOT NULL, api_group text NOT NULL,
    full_spec_profile text CHECK (octet_length(full_spec_profile) BETWEEN 1 AND 256
        AND full_spec_profile<>'aprime/deployment-template-bytes/v1'),
    phase text NOT NULL DEFAULT 'pinning' CHECK (phase IN ('pinning','pinned','blocked','releasing','released')),
    pinned_rv text, retained_at timestamptz, release_observation text, released_at timestamptz,
    PRIMARY KEY (cluster_identity,cr_uid),
    CHECK (phase<>'pinned' OR pinned_rv IS NOT NULL),
    CHECK ((phase IN ('releasing','released'))=(retained_at IS NOT NULL)),
    CHECK ((retained_at IS NULL)=(release_observation IS NULL)),
    CHECK ((phase='released')=(released_at IS NOT NULL))
);

CREATE FUNCTION pipeline_admission.enroll_lifecycle_before_intake() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    -- 036 takes this same lock before inserting the immutable CR provenance.
    PERFORM pg_advisory_xact_lock(hashtextextended('aprime/secureworkload-intake/v1/'||NEW.cluster_identity||'/'||NEW.cr_uid,0));
    IF current_setting('transaction_isolation')<>'read committed' OR NEW.phase<>'pinning' OR NEW.pinned_rv IS NOT NULL
       OR EXISTS (SELECT FROM pipeline_admission.secureworkload_intakes WHERE cluster_identity=NEW.cluster_identity AND cr_uid=NEW.cr_uid) THEN
        RAISE EXCEPTION 'lifecycle must be enrolled before first CR intake' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER lifecycle_before_intake BEFORE INSERT ON pipeline_admission.secureworkload_lifecycles
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.enroll_lifecycle_before_intake();

CREATE FUNCTION pipeline_admission.check_lifecycle_intake() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE l pipeline_admission.secureworkload_lifecycles;
BEGIN
    SELECT * INTO l FROM pipeline_admission.secureworkload_lifecycles
        WHERE cluster_identity=NEW.cluster_identity AND cr_uid=NEW.cr_uid FOR SHARE;
    IF FOUND AND (l.phase<>'pinning' OR ROW(l.scope_id,l.namespace,l.resource_name) IS DISTINCT FROM
            ROW(NEW.scope_id,NEW.namespace,NEW.resource_name) OR EXISTS (
            SELECT FROM pipeline_admission.secureworkload_intakes WHERE cluster_identity=l.cluster_identity AND cr_uid=l.cr_uid)) THEN
        RAISE EXCEPTION 'lifecycle already owns an admission or target differs' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER check_lifecycle_intake BEFORE INSERT ON pipeline_admission.secureworkload_intakes
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.check_lifecycle_intake();

-- All existing reservation and first-marker paths update the canonical Attempt
-- in their transaction. The existing gateways lock the Operation before this row.
CREATE FUNCTION pipeline_admission.require_pinned_lifecycle() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE state_now text;
BEGIN
    IF NEW.state<>'reserved' AND NEW.dispatch_status='not_committed' THEN RETURN NEW; END IF;
    IF TG_OP='UPDATE' AND (OLD.dispatch_status<>'not_committed' OR
       (OLD.state='reserved' AND NEW.state='reserved' AND NEW.dispatch_status='not_committed')) THEN RETURN NEW; END IF;
    SELECT l.phase INTO state_now FROM pipeline_core.effects e
        JOIN pipeline_admission.plans p ON p.operation_id=e.operation_id
        JOIN pipeline_admission.secureworkload_intakes i USING(intent_id,revision,scope_id)
        JOIN pipeline_admission.secureworkload_lifecycles l USING(cluster_identity,cr_uid)
        WHERE e.effect_id=NEW.effect_id FOR SHARE OF l;
    IF FOUND AND state_now<>'pinned' THEN
        RAISE EXCEPTION 'SecureWorkload lifecycle is not pinned' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER require_pinned_lifecycle BEFORE INSERT OR UPDATE OF state,dispatch_status ON pipeline_core.effect_attempts
    FOR EACH ROW EXECUTE FUNCTION pipeline_admission.require_pinned_lifecycle();

CREATE FUNCTION pipeline_api.manage_secureworkload_finalizer(store_id uuid, pid uuid, grp text, registered jsonb, seen jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
    p pipeline_admission.plans; i pipeline_admission.secureworkload_intakes; l pipeline_admission.secureworkload_lifecycles;
    uid text := seen->>'UID'; rv text := seen->>'ResourceVersion'; gen bigint := (seen->>'Generation')::bigint;
    held boolean := (seen->>'Held')::boolean; deleting timestamptz := (seen->>'DeletingAt')::timestamptz;
    present boolean; reason text; action text; observed_digest text; closure pipeline_admission.operation_closures;
BEGIN
    IF pg_is_in_recovery() OR current_setting('transaction_read_only')<>'off' OR current_setting('synchronous_commit')='off'
       OR current_setting('transaction_isolation')<>'read committed' THEN
        RAISE EXCEPTION 'lifecycle requires durable primary' USING ERRCODE='25000';
    END IF;
    PERFORM FROM pipeline_admission.secureworkload_retain_principals b
        JOIN pg_roles r ON r.rolname=b.login AND r.oid=b.role_oid AND r.rolcanlogin
        WHERE b.login=SESSION_USER AND b.plan_id=pid AND b.api_group=grp FOR SHARE OF b;
    IF NOT FOUND OR NOT EXISTS(SELECT FROM pipeline_core.store_metadata WHERE singleton_id AND store_uuid=store_id) THEN
        RAISE EXCEPTION 'unregistered lifecycle principal or store' USING ERRCODE='42501';
    END IF;
    SELECT * INTO STRICT p FROM pipeline_admission.plans WHERE plan_id=pid;
    SELECT * INTO i FROM pipeline_admission.secureworkload_intakes
        WHERE (intent_id,revision,scope_id)=(p.intent_id,p.revision,p.scope_id);
    IF NOT FOUND OR p.stage<>'sealed' OR registered IS DISTINCT FROM jsonb_build_object('ClusterIdentity',i.cluster_identity,
            'Namespace',i.namespace,'Name',i.resource_name,'UID',i.cr_uid,'Generation',i.first_generation) THEN
        RAISE EXCEPTION 'unregistered lifecycle target' USING ERRCODE='23514';
    END IF;
    PERFORM pipeline_admission.lock_operation_context(pid);
    SELECT * INTO l FROM pipeline_admission.secureworkload_lifecycles
        WHERE cluster_identity=i.cluster_identity AND cr_uid=i.cr_uid AND api_group=grp FOR UPDATE;
    IF NOT FOUND OR uid IS NULL OR held IS NULL OR rv IS NULL OR gen IS NULL OR (deleting IS NOT NULL AND NOT isfinite(deleting))
       OR (uid='' AND seen IS DISTINCT FROM '{"UID":"","ResourceVersion":"","Generation":0,"SpecDigest":"","Policy":"","Held":false,"DeletingAt":null}'::jsonb)
       OR (uid<>'' AND (gen<1 OR octet_length(rv) NOT BETWEEN 1 AND 1024 OR rv ~ '[[:cntrl:]]'
           OR (seen->>'SpecDigest') IS NULL OR (seen->>'Policy') IS NULL)) THEN
        RAISE EXCEPTION 'invalid lifecycle enrollment or observation' USING ERRCODE='23514';
    END IF;
    present := uid=i.cr_uid;
    SELECT * INTO closure FROM pipeline_admission.operation_closures WHERE operation_id=p.operation_id;
    IF l.phase IN ('releasing','released') THEN
        IF NOT present OR NOT held THEN
            IF l.phase='releasing' THEN
                UPDATE pipeline_admission.secureworkload_lifecycles SET phase='released',released_at=clock_timestamp()
                    WHERE cluster_identity=l.cluster_identity AND cr_uid=l.cr_uid RETURNING * INTO l;
            END IF;
            action:='released';
        ELSIF deleting IS NOT NULL AND seen->>'Policy'='Retain' AND l.phase='releasing' THEN action:='remove';
        ELSE action:='hold';
        END IF;
    ELSIF present AND deleting IS NULL THEN
        -- The immutable release selects the encoding. A full-spec profile
        -- requires a separate enrollment. Never try both hashes on a mismatch.
        SELECT CASE r.expected->>'canonicalizationVersion'
            WHEN 'aprime/deployment-template-bytes/v1' THEN seen->>'TemplateDigest'
            WHEN l.full_spec_profile THEN seen->>'SpecDigest' END INTO observed_digest
            FROM pipeline_admission.release_contexts r WHERE r.authorization_id=i.authorization_id;
        IF l.phase='blocked' OR closure.operation_id IS NOT NULL OR NOT EXISTS (
           SELECT FROM pipeline_admission.heads h WHERE (h.scope_id,h.intent_id,h.revision)=(p.scope_id,p.intent_id,p.revision)) OR gen<>i.first_generation OR
           observed_digest IS DISTINCT FROM i.spec_digest OR seen->>'Policy'<>'Retain' OR (l.phase='pinned' AND NOT held) THEN
            UPDATE pipeline_admission.secureworkload_lifecycles SET phase='blocked'
                WHERE cluster_identity=l.cluster_identity AND cr_uid=l.cr_uid AND phase<>'blocked';
            l.phase:='blocked'; action:='hold';
        ELSIF held THEN
            IF l.phase='pinning' THEN
                UPDATE pipeline_admission.secureworkload_lifecycles SET phase='pinned',pinned_rv=rv
                    WHERE cluster_identity=l.cluster_identity AND cr_uid=l.cr_uid RETURNING * INTO l;
            END IF;
            action:='pinned';
        ELSE action:='add';
        END IF;
    ELSE
        -- A missing or replaced UID closes intake on the original plan. This
        -- observation alone can never classify an external effect.
        IF closure.operation_id IS NULL THEN
            IF present THEN
                PERFORM pipeline_api.retain_secureworkload(store_id,pid,jsonb_build_object('APIGroup',grp,
                    'ClusterIdentity',i.cluster_identity,'Namespace',i.namespace,'Name',i.resource_name,'UID',uid,
                    'FirstGeneration',i.first_generation,'Generation',gen,'ResourceVersion',rv,'DeletionTimestamp',seen->>'DeletingAt'));
            ELSE
                UPDATE pipeline_core.operations SET state='cancelled',state_version=state_version+1,
                    terminal_at=clock_timestamp(),updated_at=clock_timestamp() WHERE operation_id=p.operation_id;
            END IF;
        END IF;
        -- Automatic Retain currently covers settled, never-dispatched work
        -- without a managed binding. Further classifications remain with their owners.
        IF (present AND seen->>'Policy'<>'Retain') OR EXISTS (
            SELECT FROM pipeline_core.effects e JOIN pipeline_core.effect_attempts a USING(effect_id)
            WHERE e.operation_id=p.operation_id AND (a.state NOT IN ('cancelled','noop','denied') OR
                a.dispatch_status<>'not_committed' OR EXISTS(SELECT FROM pipeline_admission.dispatch_preparations d WHERE d.attempt_id=a.attempt_id)
                OR EXISTS(SELECT FROM pipeline_core.budget_reservations b WHERE b.attempt_id=a.attempt_id)))
            OR EXISTS (SELECT FROM pipeline_core.resource_bindings b WHERE b.state IN ('active','quarantined')
                AND (b.established_by_operation=p.operation_id OR b.resource_id IN (
                    SELECT resource_id FROM pipeline_core.plan_resources WHERE plan_id=p.plan_id))) THEN
            UPDATE pipeline_admission.secureworkload_lifecycles SET phase='blocked'
                WHERE cluster_identity=l.cluster_identity AND cr_uid=l.cr_uid AND phase<>'blocked';
            l.phase:='blocked'; action:='hold';
        ELSE
            reason:=CASE WHEN NOT present AND uid='' THEN 'not_found' WHEN NOT present THEN 'other_uid' ELSE 'deleting' END;
            UPDATE pipeline_admission.secureworkload_lifecycles SET phase='releasing',
                retained_at=clock_timestamp(),release_observation=reason
                WHERE cluster_identity=l.cluster_identity AND cr_uid=l.cr_uid RETURNING * INTO l;
            action:=CASE WHEN present AND held THEN 'remove' ELSE 'confirm' END;
        END IF;
    END IF;
    RETURN jsonb_build_object('Action',action,'Phase',l.phase,'PlanID',p.plan_id,'OperationID',p.operation_id);
END $$;

DO $$ DECLARE row record; who text; BEGIN
    FOR row IN
        SELECT 'TABLE '||c.oid::regclass AS obj,a.grantee FROM pg_class c,
            LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
            WHERE c.oid='pipeline_admission.secureworkload_lifecycles'::regclass AND a.grantee<>c.relowner
        UNION
        SELECT 'FUNCTION '||p.oid::regprocedure,a.grantee FROM pg_proc p,
            LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
            WHERE p.oid IN ('pipeline_admission.enroll_lifecycle_before_intake()'::regprocedure,
                'pipeline_admission.check_lifecycle_intake()'::regprocedure,'pipeline_admission.require_pinned_lifecycle()'::regprocedure,
                'pipeline_api.manage_secureworkload_finalizer(uuid,uuid,text,jsonb,jsonb)'::regprocedure) AND a.grantee<>p.proowner
    LOOP
        who:=CASE WHEN row.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(row.grantee)) END;
        EXECUTE 'REVOKE ALL ON '||row.obj||' FROM '||who||' CASCADE';
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.manage_secureworkload_finalizer(uuid,uuid,text,jsonb,jsonb) TO pipeline_secureworkload_finalizer;
COMMENT ON TABLE pipeline_admission.secureworkload_lifecycles IS 'Operator enrolls one physical UID before first CR intake. Durable pin, retention and release observation are separate from Attempt classification.';
COMMENT ON FUNCTION pipeline_api.manage_secureworkload_finalizer(uuid,uuid,text,jsonb,jsonb) IS 'Authenticated lifecycle observations authorize one UID/RV-checked metadata operation only after a durable primary decision.';
COMMIT;
