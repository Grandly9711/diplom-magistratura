-- K24 addition to 001_gate.sql + SR-02…05. Isolated conformance migration;
-- no production enrollment, network detector, PEP or qualification is installed.
-- Operator first bootstraps roles_suspender.sql. Reapplication is an error.
BEGIN;
SET LOCAL ROLE aprime_gate_owner;

ALTER TABLE aprime_gate.principals DROP CONSTRAINT principals_purpose_check;
ALTER TABLE aprime_gate.principals DROP CONSTRAINT principals_check;
ALTER TABLE aprime_gate.principals ADD CONSTRAINT principals_purpose_check
    CHECK (purpose IN ('executor', 'platform', 'suspender'));
ALTER TABLE aprime_gate.principals ADD CONSTRAINT principals_check
    CHECK ((purpose = 'executor' AND worker_id IS NOT NULL AND worker_id <> '')
        OR (purpose IN ('platform', 'suspender') AND worker_id IS NULL));

CREATE TABLE aprime_gate.suspender_clusters (
    login name NOT NULL REFERENCES aprime_gate.principals,
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    PRIMARY KEY (login, store_uuid, cluster_id),
    FOREIGN KEY (store_uuid, cluster_id) REFERENCES aprime_gate.gates
);
COMMENT ON TABLE aprime_gate.suspender_clusters IS
'Operator-enrolled cluster authority for K24 suspend-only SESSION_USER principals. Group membership alone grants no cluster. No runtime DML or membership procedure is installed; future membership changes must use the gate parent lock.';
COMMENT ON TABLE aprime_gate.principals IS
'Operator-managed SESSION_USER binding to executor, platform or suspend-only purpose. The capability group supplies EXECUTE, while purpose and exact cluster/scope are checked inside API. Actor DTO, GUC and SET ROLE do not replace authenticated identity.';

CREATE FUNCTION aprime_gate.require_suspender(p_store uuid, p_cluster uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM aprime_gate.principals WHERE login=session_user AND purpose='suspender')
       OR NOT EXISTS (SELECT 1 FROM aprime_gate.suspender_clusters
          WHERE login=session_user AND store_uuid=p_store AND cluster_id=p_cluster) THEN
        RAISE EXCEPTION USING ERRCODE='PGA03', MESSAGE='suspender identity or cluster denied';
    END IF;
END $$;
COMMENT ON FUNCTION aprime_gate.require_suspender(uuid,uuid) IS
'Private K24 SESSION_USER and exact store/cluster authority check under the already locked gate. Neither executor nor platform purpose substitutes for suspend-only enrollment.';

CREATE FUNCTION aprime_gate.valid_mismatch_observation(p_cluster uuid, p_observation jsonb) RETURNS boolean
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE expected jsonb; observed jsonb; field text; unavailable boolean := false;
BEGIN
    IF jsonb_typeof(p_observation) IS DISTINCT FROM 'object'
       OR p_observation->'schema_version' IS DISTINCT FROM '1'::jsonb
       OR p_observation->>'physical_cluster_id' IS DISTINCT FROM p_cluster::text
       OR jsonb_typeof(p_observation->'physical_cluster_id') IS DISTINCT FROM 'string'
       OR coalesce(p_observation->>'mismatch','') NOT IN ('uid','tls','generation') THEN RETURN false; END IF;
    FOREACH field IN ARRAY ARRAY['endpoint','observed_at','session_ref'] LOOP
        IF jsonb_typeof(p_observation->field) IS DISTINCT FROM 'string'
           OR btrim(p_observation->>field)='' THEN RETURN false; END IF;
    END LOOP;
    -- Credential-free endpoint syntax only; this is not a network/roster verifier.
    IF p_observation->>'endpoint' !~ '^https://[^[:space:]]+$'
       OR p_observation->>'endpoint' ~ '[@?#]'
       OR p_observation->>'observed_at' !~ '^\d{4}-\d{2}-\d{2}T([01]\d|2[0-3]):[0-5]\d:[0-5]\d(\.\d{1,6})?Z$' THEN RETURN false; END IF;
    BEGIN
        PERFORM (p_observation->>'observed_at')::timestamptz;
    EXCEPTION WHEN invalid_datetime_format OR datetime_field_overflow THEN RETURN false;
    END;
    expected := p_observation->'expected'; observed := p_observation->'observed';
    IF jsonb_typeof(expected) IS DISTINCT FROM 'object' OR jsonb_typeof(observed) IS DISTINCT FROM 'object'
       OR NOT (expected ?& ARRAY['kube_system_uid','spki_sha256','incarnation'])
       OR NOT (observed ?& ARRAY['kube_system_uid','spki_sha256','incarnation','error']) THEN RETURN false; END IF;
    FOREACH field IN ARRAY ARRAY['kube_system_uid','spki_sha256','incarnation'] LOOP
        IF field='incarnation' THEN
            IF jsonb_typeof(expected->field) IS DISTINCT FROM 'number'
               OR expected->>field !~ '^[1-9][0-9]{0,18}$' THEN RETURN false; END IF;
            IF (expected->>field)::numeric > 9223372036854775807 THEN RETURN false; END IF;
        ELSIF jsonb_typeof(expected->field) IS DISTINCT FROM 'string' OR btrim(expected->>field)='' THEN RETURN false;
        END IF;
        IF observed->field = 'null'::jsonb THEN
            unavailable := true;
        ELSIF field='incarnation' THEN
            IF jsonb_typeof(observed->field) IS DISTINCT FROM 'number'
               OR observed->>field !~ '^[1-9][0-9]{0,18}$' THEN RETURN false; END IF;
            IF (observed->>field)::numeric > 9223372036854775807 THEN RETURN false; END IF;
        ELSIF jsonb_typeof(observed->field) IS DISTINCT FROM 'string' OR btrim(observed->>field)='' THEN RETURN false;
        END IF;
    END LOOP;
    IF expected->>'spki_sha256' !~ '^sha256:[0-9a-f]{64}$'
       OR (observed->'spki_sha256'<>'null'::jsonb AND observed->>'spki_sha256' !~ '^sha256:[0-9a-f]{64}$') THEN RETURN false; END IF;
    IF observed->'error'<>'null'::jsonb AND
       (jsonb_typeof(observed->'error') IS DISTINCT FROM 'string' OR btrim(observed->>'error')='') THEN RETURN false; END IF;
    IF unavailable AND observed->'error'='null'::jsonb THEN RETURN false; END IF;
    -- Old snapshots remain admissible evidence: no comparison to current gate,
    -- roster or incarnation. A typed report is not proof of network authenticity.
    CASE p_observation->>'mismatch'
      WHEN 'uid' THEN RETURN expected->'kube_system_uid' IS DISTINCT FROM observed->'kube_system_uid';
      WHEN 'generation' THEN RETURN expected->'incarnation' IS DISTINCT FROM observed->'incarnation';
      WHEN 'tls' THEN RETURN expected->'spki_sha256' IS DISTINCT FROM observed->'spki_sha256'
                            OR observed->'error'<>'null'::jsonb;
      ELSE RETURN false;
    END CASE;
END $$;
COMMENT ON FUNCTION aprime_gate.valid_mismatch_observation(uuid,jsonb) IS
'Private structural K24 observation-v1 validator: exact physical UUID, credential-free HTTPS endpoint, expected/observed UID/SPKI/incarnation, UTC timestamp and session ref. Unavailable observed values require an explicit error. A matching report or bare flag fails. Old evidence is not rejected by gate/roster CAS or age; registry/TLS authentication and trusted-clock freshness are not implemented.';

CREATE OR REPLACE FUNCTION aprime_gate_api.suspend_untrusted(
    p_store uuid,p_schema integer,p_canonical integer,p_cluster uuid,p_request text,p_observation jsonb
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE g aprime_gate.gates%ROWTYPE; prior aprime_gate.cluster_events%ROWTYPE; receipt jsonb;
BEGIN
    PERFORM aprime_gate.lock_store(p_store,p_schema,p_canonical);
    SELECT * INTO g FROM aprime_gate.gates WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='unknown gate'; END IF;
    PERFORM aprime_gate.require_suspender(p_store,p_cluster);
    IF (p_observation->>'gate_version_observed')::bigint IS DISTINCT FROM g.gate_version
       OR NOT aprime_gate.valid_mismatch_observation(p_cluster,p_observation)
       OR p_request IS NULL OR btrim(p_request)='' THEN
        RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='invalid typed mismatch observation';
    END IF;
    SELECT * INTO prior FROM aprime_gate.cluster_events WHERE store_uuid=p_store AND cluster_id=p_cluster AND request_id=p_request;
    IF FOUND THEN
        IF prior.kind<>'incident' OR prior.payload IS DISTINCT FROM p_observation THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='incident replay mismatch'; END IF;
        RETURN prior.receipt;
    END IF;
    IF g.gate_version=9223372036854775807 THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='gate version exhausted'; END IF;
    receipt := jsonb_build_object('stage','suspended_untrusted','gate_version',g.gate_version+1,
      'incident_ref',coalesce(g.incident_ref,p_request),'request_id',p_request);
    INSERT INTO aprime_gate.cluster_events VALUES (p_store,p_cluster,p_request,'incident',session_user,p_observation,receipt);
    UPDATE aprime_gate.gates SET stage='suspended_untrusted',gate_version=g.gate_version+1,
      incident_ref=coalesce(incident_ref,p_request),qualification_ref=NULL WHERE store_uuid=p_store AND cluster_id=p_cluster;
    UPDATE aprime_gate.scopes SET needs_recheck=true WHERE store_uuid=p_store AND cluster_id=p_cluster;
    RETURN receipt;
END $$;
COMMENT ON FUNCTION aprime_gate_api.suspend_untrusted(uuid,integer,integer,uuid,text,jsonb) IS
'K24 suspend-only SESSION_USER records a typed mismatch under the gate lock through confirmed caller COMMIT. No gate-version CAS discards old observation. Preserves markers/use/holds, clears qualification and flags scope recheck. Exact replay is historical; new observation appends without replacing active incident. 55P03 requires durable pending observation and explicit retry. No qualification, resume, roster/membership write or network detector is installed.';

REVOKE ALL ON ALL TABLES IN SCHEMA aprime_gate FROM aprime_gate_suspender;
REVOKE ALL ON SCHEMA aprime_gate FROM aprime_gate_suspender;
REVOKE ALL ON FUNCTION aprime_gate.require_suspender(uuid,uuid),
    aprime_gate.valid_mismatch_observation(uuid,jsonb) FROM PUBLIC, aprime_gate_executor, aprime_gate_platform, aprime_gate_suspender;
REVOKE EXECUTE ON FUNCTION aprime_gate_api.suspend_untrusted(uuid,integer,integer,uuid,text,jsonb)
    FROM PUBLIC, aprime_gate_executor, aprime_gate_platform;
GRANT USAGE ON SCHEMA aprime_gate_api TO aprime_gate_suspender;
GRANT EXECUTE ON FUNCTION aprime_gate_api.suspend_untrusted(uuid,integer,integer,uuid,text,jsonb) TO aprime_gate_suspender;
COMMIT;
