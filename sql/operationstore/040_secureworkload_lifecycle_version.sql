-- Compare a Kubernetes observation with the lifecycle phase that preceded its GET.
BEGIN;
SET LOCAL ROLE pipeline_owner;

ALTER TABLE pipeline_admission.secureworkload_lifecycles
    ADD COLUMN phase_version bigint NOT NULL DEFAULT 1 CHECK (phase_version > 0);

CREATE FUNCTION pipeline_admission.advance_secureworkload_phase_version() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    NEW.phase_version := OLD.phase_version + 1;
    RETURN NEW;
END $$;
CREATE TRIGGER advance_secureworkload_phase_version BEFORE UPDATE OF phase ON pipeline_admission.secureworkload_lifecycles
    FOR EACH ROW WHEN (OLD.phase IS DISTINCT FROM NEW.phase)
    EXECUTE FUNCTION pipeline_admission.advance_secureworkload_phase_version();

-- Both calls check the registered LOGIN, its incarnation and its sealed plan.
CREATE FUNCTION pipeline_admission.secureworkload_lifecycle_intake(store_id uuid, pid uuid, grp text, registered jsonb)
RETURNS pipeline_admission.secureworkload_intakes LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE i pipeline_admission.secureworkload_intakes;
BEGIN
    IF pg_is_in_recovery() OR current_setting('transaction_read_only')<>'off' OR current_setting('synchronous_commit')='off'
       OR current_setting('transaction_isolation')<>'read committed' THEN
        RAISE EXCEPTION 'lifecycle requires durable primary' USING ERRCODE='25000';
    END IF;
    PERFORM FROM pipeline_admission.secureworkload_retain_principals b
        JOIN pg_roles r ON r.rolname=b.login AND r.oid=b.role_oid AND r.rolcanlogin
        WHERE b.login=SESSION_USER AND b.plan_id=pid AND b.api_group=grp;
    IF NOT FOUND OR NOT EXISTS(SELECT FROM pipeline_core.store_metadata WHERE singleton_id AND store_uuid=store_id) THEN
        RAISE EXCEPTION 'unregistered lifecycle principal or store' USING ERRCODE='42501';
    END IF;
    SELECT b.* INTO i FROM pipeline_admission.secureworkload_intakes b
        JOIN pipeline_admission.plans p USING(intent_id,revision,scope_id)
        WHERE p.plan_id=pid AND p.stage='sealed';
    IF NOT FOUND OR registered IS DISTINCT FROM jsonb_build_object('ClusterIdentity',i.cluster_identity,
            'Namespace',i.namespace,'Name',i.resource_name,'UID',i.cr_uid,'Generation',i.first_generation) THEN
        RAISE EXCEPTION 'unregistered lifecycle target' USING ERRCODE='23514';
    END IF;
    RETURN i;
END $$;

CREATE FUNCTION pipeline_api.read_secureworkload_lifecycle_version(store_id uuid, pid uuid, grp text, registered jsonb)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE i pipeline_admission.secureworkload_intakes; v bigint;
BEGIN
    i := pipeline_admission.secureworkload_lifecycle_intake(store_id,pid,grp,registered);
    SELECT phase_version INTO v FROM pipeline_admission.secureworkload_lifecycles
        WHERE cluster_identity=i.cluster_identity AND cr_uid=i.cr_uid AND api_group=grp;
    IF NOT FOUND THEN RAISE EXCEPTION 'unregistered lifecycle enrollment' USING ERRCODE='23514'; END IF;
    RETURN v;
END $$;

-- Automatic removal is limited to settled, never-dispatched work without a managed binding.
CREATE FUNCTION pipeline_admission.secureworkload_release_settled(op uuid, pid uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
    SELECT NOT EXISTS (
        SELECT FROM pipeline_core.effects e JOIN pipeline_core.effect_attempts a USING(effect_id)
        WHERE e.operation_id=op AND (a.state NOT IN ('cancelled','noop','denied') OR
            a.dispatch_status<>'not_committed' OR EXISTS(SELECT FROM pipeline_admission.dispatch_preparations d WHERE d.attempt_id=a.attempt_id)
            OR EXISTS(SELECT FROM pipeline_core.budget_reservations b WHERE b.attempt_id=a.attempt_id)))
       AND NOT EXISTS (SELECT FROM pipeline_core.resource_bindings b WHERE b.state IN ('active','quarantined')
        AND (b.established_by_operation=op OR b.resource_id IN (
            SELECT resource_id FROM pipeline_core.plan_resources WHERE plan_id=pid)))
$$;

CREATE OR REPLACE FUNCTION pipeline_api.manage_secureworkload_finalizer(store_id uuid, pid uuid, grp text, registered jsonb, seen jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
    p pipeline_admission.plans; i pipeline_admission.secureworkload_intakes; l pipeline_admission.secureworkload_lifecycles;
    observed_version bigint;
    uid text := seen->>'UID'; rv text := seen->>'ResourceVersion'; gen bigint := (seen->>'Generation')::bigint;
    held boolean := (seen->>'Held')::boolean; deleting timestamptz := (seen->>'DeletingAt')::timestamptz;
    present boolean; reason text; action text; observed_digest text; closure pipeline_admission.operation_closures;
BEGIN
    -- The read call takes no lock across the API request. Recheck enrollment
    -- here and keep it stable until the decision commits.
    PERFORM FROM pipeline_admission.secureworkload_retain_principals
        WHERE login=SESSION_USER AND plan_id=pid AND api_group=grp FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'unregistered lifecycle principal or store' USING ERRCODE='42501';
    END IF;
    i := pipeline_admission.secureworkload_lifecycle_intake(store_id,pid,grp,registered);
    SELECT * INTO STRICT p FROM pipeline_admission.plans WHERE plan_id=pid;
    PERFORM pipeline_admission.lock_operation_context(pid);
    SELECT * INTO l FROM pipeline_admission.secureworkload_lifecycles
        WHERE cluster_identity=i.cluster_identity AND cr_uid=i.cr_uid AND api_group=grp FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'unregistered lifecycle enrollment' USING ERRCODE='23514'; END IF;
    IF jsonb_typeof(seen->'LifecycleVersion') IS DISTINCT FROM 'number' THEN
        RAISE EXCEPTION 'observation requires a lifecycle version from before the API read' USING ERRCODE='23514';
    END IF;
    observed_version := (seen->>'LifecycleVersion')::bigint;
    IF observed_version<1 OR observed_version>l.phase_version THEN
        RAISE EXCEPTION 'invalid lifecycle version' USING ERRCODE='23514';
    END IF;
    IF observed_version<l.phase_version THEN
        RETURN jsonb_build_object('Action','retry','Phase',l.phase,'PlanID',p.plan_id,'OperationID',p.operation_id,
            'ObservationVersion',observed_version,'PhaseVersion',l.phase_version);
    END IF;
    IF uid IS NULL OR held IS NULL OR rv IS NULL OR gen IS NULL OR (deleting IS NOT NULL AND NOT isfinite(deleting))
       OR (uid='' AND (seen-'LifecycleVersion') IS DISTINCT FROM '{"UID":"","ResourceVersion":"","Generation":0,"SpecDigest":"","Policy":"","Held":false,"DeletingAt":null}'::jsonb)
       OR (uid<>'' AND (gen<1 OR octet_length(rv) NOT BETWEEN 1 AND 1024 OR rv ~ '[[:cntrl:]]'
           OR (seen->>'SpecDigest') IS NULL OR (seen->>'Policy') IS NULL)) THEN
        RAISE EXCEPTION 'invalid lifecycle observation' USING ERRCODE='23514';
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
        ELSIF deleting IS NOT NULL AND seen->>'Policy'='Retain' AND l.phase_version=1 AND closure.operation_id IS NOT NULL
            AND pipeline_admission.secureworkload_release_settled(p.operation_id,p.plan_id) THEN
            -- An inherited 039 acknowledgement can precede the actual removal.
            -- Reopen only the metadata step after a fresh read of the same terminating UID.
            UPDATE pipeline_admission.secureworkload_lifecycles SET phase='releasing', released_at=NULL
                WHERE cluster_identity=l.cluster_identity AND cr_uid=l.cr_uid RETURNING * INTO l;
            action:='remove';
        ELSE action:='hold';
        END IF;
    ELSIF present AND deleting IS NULL THEN
        -- The immutable release selects one spec encoding.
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
        -- Missing or replaced UIDs close intake on the original plan without classifying an external effect.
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
        IF (present AND seen->>'Policy'<>'Retain') OR NOT pipeline_admission.secureworkload_release_settled(p.operation_id,p.plan_id) THEN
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

-- Remove PUBLIC and any site default ACLs from new functions before granting the read.
DO $$ DECLARE row record; who text; BEGIN
    FOR row IN
        SELECT p.oid::regprocedure AS fn,a.grantee FROM pg_proc p,
            LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
            WHERE p.oid IN ('pipeline_admission.advance_secureworkload_phase_version()'::regprocedure,
                'pipeline_admission.secureworkload_lifecycle_intake(uuid,uuid,text,jsonb)'::regprocedure,
                'pipeline_admission.secureworkload_release_settled(uuid,uuid)'::regprocedure,
                'pipeline_api.read_secureworkload_lifecycle_version(uuid,uuid,text,jsonb)'::regprocedure) AND a.grantee<>p.proowner
    LOOP
        who:=CASE WHEN row.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(row.grantee)) END;
        EXECUTE 'REVOKE ALL ON FUNCTION '||row.fn||' FROM '||who||' CASCADE';
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.read_secureworkload_lifecycle_version(uuid,uuid,text,jsonb) TO pipeline_secureworkload_finalizer;
COMMENT ON COLUMN pipeline_admission.secureworkload_lifecycles.phase_version IS 'The primary increments this version on every phase change. Version 1 is also the starting version for states carried over from 039.';
COMMENT ON FUNCTION pipeline_api.read_secureworkload_lifecycle_version(uuid,uuid,text,jsonb) IS 'Read the enrolled phase version on the primary before the named Kubernetes GET. The returned version confers no write authority.';
COMMENT ON FUNCTION pipeline_api.manage_secureworkload_finalizer(uuid,uuid,text,jsonb,jsonb) IS 'Check the pre-GET version under the primary lock. A superseded observation requests a fresh read without changing state or authorizing a patch.';
COMMIT;
