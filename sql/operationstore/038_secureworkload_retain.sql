-- Close admission on an authenticated lifecycle reader's observation of its
-- registered CR. Provision a separate LOGIN and binding after plan admission.
BEGIN;
CREATE ROLE pipeline_secureworkload_retainer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT USAGE ON SCHEMA pipeline_api TO pipeline_secureworkload_retainer;
SET LOCAL ROLE pipeline_owner;

CREATE TABLE pipeline_admission.secureworkload_retain_principals (
    login name PRIMARY KEY, role_oid oid NOT NULL UNIQUE,
    plan_id uuid NOT NULL REFERENCES pipeline_admission.plans,
    api_group text NOT NULL CHECK (octet_length(api_group) BETWEEN 1 AND 253)
);
CREATE TABLE pipeline_admission.secureworkload_retain_receipts (
    operation_id uuid PRIMARY KEY REFERENCES pipeline_admission.operation_closures,
    plan_id uuid NOT NULL UNIQUE REFERENCES pipeline_admission.plans,
    api_group text NOT NULL, generation bigint NOT NULL, resource_version text NOT NULL,
    deletion_timestamp timestamptz NOT NULL, role_oid oid NOT NULL
);
CREATE TRIGGER immutable_secureworkload_retain BEFORE UPDATE OR DELETE OR TRUNCATE ON pipeline_admission.secureworkload_retain_receipts
    FOR EACH STATEMENT EXECUTE FUNCTION pipeline_admission.immutable_row();

CREATE FUNCTION pipeline_api.retain_secureworkload(store_id uuid, pid uuid, observed jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
    principal pipeline_admission.secureworkload_retain_principals;
    p pipeline_admission.plans; intake pipeline_admission.secureworkload_intakes;
    c pipeline_admission.operation_closures; proof pipeline_admission.secureworkload_retain_receipts;
    gen bigint := (observed->>'Generation')::bigint;
    rv text := observed->>'ResourceVersion'; deletion timestamptz := (observed->>'DeletionTimestamp')::timestamptz;
    action text;
BEGIN
    IF pg_is_in_recovery() OR current_setting('transaction_read_only') <> 'off' OR current_setting('synchronous_commit') = 'off' THEN
        RAISE EXCEPTION 'Retain requires a durable writable primary' USING ERRCODE='25000';
    END IF;
    SELECT b.* INTO principal FROM pipeline_admission.secureworkload_retain_principals b
        JOIN pg_roles r ON r.oid=b.role_oid AND r.rolname=b.login AND r.rolcanlogin
        WHERE b.login=SESSION_USER AND b.plan_id=pid FOR SHARE OF b;
    IF NOT FOUND OR NOT EXISTS (SELECT FROM pipeline_core.store_metadata WHERE singleton_id AND store_uuid=store_id) THEN
        RAISE EXCEPTION 'unregistered Retain principal or plan' USING ERRCODE='42501';
    END IF;
    SELECT * INTO STRICT p FROM pipeline_admission.plans WHERE plan_id=pid;
    SELECT * INTO intake FROM pipeline_admission.secureworkload_intakes
        WHERE (intent_id,revision,scope_id)=(p.intent_id,p.revision,p.scope_id);
    IF NOT FOUND OR p.stage<>'sealed' OR gen IS NULL OR gen<intake.first_generation OR rv IS NULL
       OR octet_length(rv) NOT BETWEEN 1 AND 1024 OR rv ~ '[[:cntrl:]]' OR rv<>btrim(rv)
       OR deletion IS NULL OR NOT isfinite(deletion) OR observed IS DISTINCT FROM jsonb_build_object(
            'APIGroup',principal.api_group,'ClusterIdentity',intake.cluster_identity,'Namespace',intake.namespace,
            'Name',intake.resource_name,'UID',intake.cr_uid,'FirstGeneration',intake.first_generation,
            'Generation',gen,'ResourceVersion',rv,'DeletionTimestamp',observed->>'DeletionTimestamp') THEN
        RAISE EXCEPTION 'deletion differs from registered SecureWorkload' USING ERRCODE='23514';
    END IF;
    PERFORM pipeline_admission.lock_head(p.intent_id,p.revision);
    PERFORM FROM pipeline_core.operations WHERE operation_id=p.operation_id FOR UPDATE;
    SELECT * INTO c FROM pipeline_admission.operation_closures WHERE operation_id=p.operation_id;
    IF NOT FOUND THEN
        -- 010 writes the first closure and projects the real Attempt outcome in
        -- this transaction. It preserves an indeterminate dispatched Attempt.
        UPDATE pipeline_core.operations SET state='cancelled',state_version=state_version+1,
            terminal_at=clock_timestamp(),updated_at=clock_timestamp() WHERE operation_id=p.operation_id;
        INSERT INTO pipeline_admission.secureworkload_retain_receipts
            (operation_id,plan_id,api_group,generation,resource_version,deletion_timestamp,role_oid)
            VALUES (p.operation_id,p.plan_id,principal.api_group,gen,rv,deletion,principal.role_oid);
        action := 'closed';
    ELSE
        action := 'closed_elsewhere';
    END IF;
    SELECT * INTO proof FROM pipeline_admission.secureworkload_retain_receipts WHERE operation_id=p.operation_id;
    IF FOUND AND action='closed_elsewhere' THEN action:='already_closed'; END IF;
    SELECT * INTO STRICT c FROM pipeline_admission.operation_closures WHERE operation_id=p.operation_id;
    RETURN jsonb_build_object('Action',action,'PlanID',p.plan_id,'OperationID',p.operation_id,
        'Reason',c.reason,'RequestedBy',c.requested_by,'RequestedAt',c.requested_at,
        'FirstResourceVersion',proof.resource_version);
END $$;

-- Remove site default ACLs as well as the implicit PUBLIC function grant.
DO $$ DECLARE item record; who text; BEGIN
    FOR item IN
        SELECT 'TABLE '||c.oid::regclass AS obj, a.grantee FROM pg_class c,
            LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
            WHERE c.oid IN ('pipeline_admission.secureworkload_retain_principals'::regclass,
                            'pipeline_admission.secureworkload_retain_receipts'::regclass) AND a.grantee<>c.relowner
        UNION
        SELECT 'FUNCTION '||p.oid::regprocedure, a.grantee FROM pg_proc p,
            LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
            WHERE p.oid='pipeline_api.retain_secureworkload(uuid,uuid,jsonb)'::regprocedure AND a.grantee<>p.proowner
    LOOP
        who := CASE WHEN item.grantee=0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(item.grantee)) END;
        EXECUTE 'REVOKE ALL ON '||item.obj||' FROM '||who||' CASCADE';
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION pipeline_api.retain_secureworkload(uuid,uuid,jsonb) TO pipeline_secureworkload_retainer;
COMMENT ON TABLE pipeline_admission.secureworkload_retain_principals IS 'Operator-provisioned binding of a lifecycle LOGIN and role OID to one sealed plan and API group.';
COMMENT ON TABLE pipeline_admission.secureworkload_retain_receipts IS 'First deletion observation that closed admission, committed atomically with its immutable Operation closure.';
COMMENT ON FUNCTION pipeline_api.retain_secureworkload(uuid,uuid,jsonb) IS 'Enrolled reader reports deletion of the first-admission UID. Replay returns the first closure. A different closure retains its own attribution.';
COMMIT;
