-- Isolated SQL kernel, NOT the reconstructed production operation store.
-- Input preparation, enrollment and claims are privileged test fixtures here.
-- No function consumes a marker, grants network I/O, reopens or changes admission.
BEGIN;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA aprime_gate AUTHORIZATION aprime_gate_owner;
CREATE SCHEMA aprime_gate_api AUTHORIZATION aprime_gate_owner;
REVOKE ALL ON SCHEMA aprime_gate, aprime_gate_api FROM PUBLIC;
SET LOCAL ROLE aprime_gate_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

CREATE TABLE aprime_gate.store_identity (
    store_uuid uuid PRIMARY KEY,
    schema_version integer NOT NULL CHECK (schema_version > 0),
    canonicalization_version integer NOT NULL CHECK (canonicalization_version > 0)
);
COMMENT ON TABLE aprime_gate.store_identity IS
'Externally pinned identity, installed by the operator. API compares all three fields under a shared lock; absence never enrolls a store.';

CREATE TABLE aprime_gate.gates (
    store_uuid uuid NOT NULL REFERENCES aprime_gate.store_identity,
    cluster_id uuid NOT NULL,
    stage text NOT NULL DEFAULT 'closed' CHECK (stage IN ('closed', 'open', 'quiescing')),
    gate_version bigint NOT NULL DEFAULT 1 CHECK (gate_version > 0),
    admission_epoch bigint NOT NULL DEFAULT 1 CHECK (admission_epoch > 0),
    profile_ref text NOT NULL CHECK (profile_ref <> ''),
    scope_set_version bigint NOT NULL CHECK (scope_set_version > 0),
    marker_tail bigint NOT NULL DEFAULT 0 CHECK (marker_tail >= 0),
    use_ledger_version bigint NOT NULL DEFAULT 0 CHECK (use_ledger_version >= 0),
    incident_ref text,
    PRIMARY KEY (store_uuid, cluster_id)
);
COMMENT ON TABLE aprime_gate.gates IS
'Common parent for all scopes of an operator-enrolled physical cluster. Defaults closed. Marker and close lock this row before children through caller COMMIT. No runtime enrollment or Open routine exists.';

CREATE TABLE aprime_gate.scopes (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    domain_id text NOT NULL CHECK (domain_id <> ''),
    placement_id text NOT NULL CHECK (placement_id <> ''),
    coordination_id text NOT NULL CHECK (coordination_id <> ''),
    namespace text NOT NULL CHECK (namespace <> ''),
    deployment text NOT NULL CHECK (deployment <> ''),
    PRIMARY KEY (store_uuid, cluster_id, domain_id, placement_id, coordination_id),
    UNIQUE (store_uuid, domain_id, cluster_id, namespace, deployment),
    FOREIGN KEY (store_uuid, cluster_id) REFERENCES aprime_gate.gates
);
COMMENT ON TABLE aprime_gate.scopes IS
'Fixture-only immutable scoped membership under one physical-cluster parent. C3 target uniqueness uses the registered cluster UUID, never a caller endpoint string. Runtime membership changes are not implemented.';

CREATE TABLE aprime_gate.principals (
    login name PRIMARY KEY,
    purpose text NOT NULL CHECK (purpose IN ('executor', 'platform')),
    worker_id text,
    CHECK ((purpose = 'executor' AND worker_id IS NOT NULL AND worker_id <> '')
        OR (purpose = 'platform' AND worker_id IS NULL))
);
CREATE TABLE aprime_gate.executor_scopes (
    login name NOT NULL REFERENCES aprime_gate.principals,
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    domain_id text NOT NULL,
    placement_id text NOT NULL,
    coordination_id text NOT NULL,
    PRIMARY KEY (login, store_uuid, cluster_id, domain_id, placement_id, coordination_id),
    FOREIGN KEY (store_uuid, cluster_id, domain_id, placement_id, coordination_id) REFERENCES aprime_gate.scopes
);
CREATE TABLE aprime_gate.platform_clusters (
    login name NOT NULL REFERENCES aprime_gate.principals,
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    PRIMARY KEY (login, store_uuid, cluster_id),
    FOREIGN KEY (store_uuid, cluster_id) REFERENCES aprime_gate.gates
);
COMMENT ON TABLE aprime_gate.principals IS
'Operator-managed binding of authenticated SESSION_USER to purpose and worker. No caller GUC, current_user under SECURITY DEFINER, actor DTO or SET ROLE changes this identity.';
COMMENT ON TABLE aprime_gate.executor_scopes IS
'Operator-issued exact scope authority for executor LOGIN principals; group membership alone does not authorize a scope or holder.';
COMMENT ON TABLE aprime_gate.platform_clusters IS
'Operator-issued cluster authority for platform LOGIN principals, separate from executor authority.';

CREATE TABLE aprime_gate.claims (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    domain_id text NOT NULL,
    placement_id text NOT NULL,
    coordination_id text NOT NULL,
    worker_id text NOT NULL,
    epoch bigint NOT NULL CHECK (epoch > 0),
    lease_until timestamptz NOT NULL,
    PRIMARY KEY (store_uuid, cluster_id, domain_id, placement_id, coordination_id),
    FOREIGN KEY (store_uuid, cluster_id, domain_id, placement_id, coordination_id) REFERENCES aprime_gate.scopes
);
COMMENT ON TABLE aprime_gate.claims IS
'Fixture-installed current holder/epoch. Marker locks after gate, checks SESSION_USER binding and clock_timestamp after waiting. Claim acquisition, replacement and trusted-clock qualification are future work.';

CREATE TABLE aprime_gate.prepared_attempts (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    attempt_id text NOT NULL CHECK (attempt_id <> ''),
    domain_id text NOT NULL,
    placement_id text NOT NULL,
    coordination_id text NOT NULL,
    operation_id text NOT NULL,
    effect_id text NOT NULL,
    worker_id text NOT NULL,
    claim_epoch bigint NOT NULL CHECK (claim_epoch > 0),
    operation_version bigint NOT NULL CHECK (operation_version > 0),
    effect_version bigint NOT NULL CHECK (effect_version > 0),
    gate_version bigint NOT NULL CHECK (gate_version > 0),
    admission_epoch bigint NOT NULL CHECK (admission_epoch > 0),
    command_ref text NOT NULL CHECK (command_ref <> ''),
    guard_ref text NOT NULL CHECK (guard_ref <> ''),
    reservation_ref text NOT NULL CHECK (reservation_ref <> ''),
    bindings jsonb NOT NULL CHECK (jsonb_typeof(bindings) = 'object'),
    dispatch_status text NOT NULL DEFAULT 'reserved' CHECK (dispatch_status IN ('reserved', 'may_have_been_sent')),
    PRIMARY KEY (store_uuid, cluster_id, attempt_id),
    FOREIGN KEY (store_uuid, cluster_id, domain_id, placement_id, coordination_id) REFERENCES aprime_gate.scopes
);
COMMENT ON TABLE aprime_gate.prepared_attempts IS
'Privileged synthetic preparation for this kernel: immutable command/body/target/route/Guard bindings and versions plus a dispatch projection. It does NOT implement the Operation/Effect FSM or cryptographic Guard/trust/release verification. Runtime cannot create or edit preparations.';

CREATE TABLE aprime_gate.reservations (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    reservation_ref text NOT NULL,
    attempt_id text NOT NULL,
    held boolean NOT NULL DEFAULT false,
    PRIMARY KEY (store_uuid, cluster_id, reservation_ref),
    UNIQUE (store_uuid, cluster_id, attempt_id),
    FOREIGN KEY (store_uuid, cluster_id, attempt_id) REFERENCES aprime_gate.prepared_attempts
);
COMMENT ON TABLE aprime_gate.reservations IS
'Fixture-created reservation accounting surrogate. Marker only attaches its hold once; no second reservation/debit occurs. Real budget accounting and release are outside this kernel.';

CREATE TABLE aprime_gate.markers (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    marker_id uuid NOT NULL,
    attempt_id text NOT NULL,
    number bigint NOT NULL CHECK (number > 0),
    preparation jsonb NOT NULL,
    receipt jsonb NOT NULL,
    PRIMARY KEY (store_uuid, cluster_id, marker_id),
    UNIQUE (store_uuid, cluster_id, attempt_id),
    UNIQUE (store_uuid, cluster_id, number),
    FOREIGN KEY (store_uuid, cluster_id, attempt_id) REFERENCES aprime_gate.prepared_attempts
);
CREATE TABLE aprime_gate.use_events (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    marker_id uuid NOT NULL,
    ledger_version bigint NOT NULL CHECK (ledger_version > 0),
    state text NOT NULL CHECK (state = 'unused'),
    PRIMARY KEY (store_uuid, cluster_id, marker_id),
    UNIQUE (store_uuid, cluster_id, ledger_version),
    FOREIGN KEY (store_uuid, cluster_id, marker_id) REFERENCES aprime_gate.markers
);
CREATE TABLE aprime_gate.holds (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    marker_id uuid NOT NULL,
    attempt_id text NOT NULL,
    reservation_ref text NOT NULL,
    PRIMARY KEY (store_uuid, cluster_id, marker_id),
    UNIQUE (store_uuid, cluster_id, reservation_ref),
    FOREIGN KEY (store_uuid, cluster_id, marker_id) REFERENCES aprime_gate.markers,
    FOREIGN KEY (store_uuid, cluster_id, reservation_ref) REFERENCES aprime_gate.reservations
);
COMMENT ON TABLE aprime_gate.markers IS
'Append-only physical-request marker with its full synthetic preparation snapshot. Receipt/replay is historical metadata and grants no I/O. Number, initial Unused, hold and projection commit atomically.';
COMMENT ON TABLE aprime_gate.use_events IS
'Append-only initial Unused journal and use projection in this first slice. Consume/refusal are deliberately absent; a marker cannot be sent by this SQL API.';
COMMENT ON TABLE aprime_gate.holds IS
'Retained dispatch hold tied to one reservation and marker. Runtime has no release/update/delete/truncate path.';

CREATE TABLE aprime_gate.closures (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    change_id text NOT NULL CHECK (change_id <> ''),
    expected_version bigint NOT NULL,
    expected_epoch bigint NOT NULL,
    profile_p0 text NOT NULL CHECK (profile_p0 <> ''),
    profile_p1 text NOT NULL CHECK (profile_p1 <> ''),
    actor name NOT NULL,
    receipt jsonb NOT NULL,
    PRIMARY KEY (store_uuid, cluster_id, change_id),
    FOREIGN KEY (store_uuid, cluster_id) REFERENCES aprime_gate.gates
);
COMMENT ON TABLE aprime_gate.closures IS
'Append-only closure request/event/checkpoint for one cluster. Exact replay returns the original receipt; changed payload fails. Quiescing is not drain completion or permission to modify admission.';

CREATE FUNCTION aprime_gate.reject_history_mutation() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    RAISE EXCEPTION USING ERRCODE = 'PGA02', MESSAGE = 'append-only gate history';
END $$;
COMMENT ON FUNCTION aprime_gate.reject_history_mutation() IS
'Rejects update/delete/truncate of committed history, including accidental owner-routine DML. Superuser/DDL compromise is outside this local guard.';
CREATE TRIGGER immutable_marker BEFORE UPDATE OR DELETE OR TRUNCATE ON aprime_gate.markers
FOR EACH STATEMENT EXECUTE FUNCTION aprime_gate.reject_history_mutation();
CREATE TRIGGER immutable_use BEFORE UPDATE OR DELETE OR TRUNCATE ON aprime_gate.use_events
FOR EACH STATEMENT EXECUTE FUNCTION aprime_gate.reject_history_mutation();
CREATE TRIGGER immutable_hold BEFORE UPDATE OR DELETE OR TRUNCATE ON aprime_gate.holds
FOR EACH STATEMENT EXECUTE FUNCTION aprime_gate.reject_history_mutation();
CREATE TRIGGER immutable_closure BEFORE UPDATE OR DELETE OR TRUNCATE ON aprime_gate.closures
FOR EACH STATEMENT EXECUTE FUNCTION aprime_gate.reject_history_mutation();

CREATE FUNCTION aprime_gate.require_commit_profile() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF current_setting('synchronous_commit') <> 'on' THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'unsupported deferred commit profile';
    END IF;
    RETURN NULL;
END $$;
COMMENT ON FUNCTION aprime_gate.require_commit_profile() IS
'Deferred error guard for new marker/closure rows, not a security boundary: SET CONSTRAINTS can run it early. The trusted adapter must retain synchronous_commit=on through confirmed COMMIT and keep transaction controls private.';
CREATE CONSTRAINT TRIGGER marker_commit_profile AFTER INSERT ON aprime_gate.markers
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION aprime_gate.require_commit_profile();
CREATE CONSTRAINT TRIGGER closure_commit_profile AFTER INSERT ON aprime_gate.closures
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION aprime_gate.require_commit_profile();

CREATE FUNCTION aprime_gate.lock_store(p_store uuid, p_schema integer, p_canonical integer)
RETURNS void LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE s aprime_gate.store_identity%ROWTYPE;
BEGIN
    IF current_setting('transaction_isolation') <> 'read committed'
       OR current_setting('transaction_read_only') <> 'off'
       OR current_setting('synchronous_commit') <> 'on'
       OR current_setting('fsync') <> 'on' OR pg_is_in_recovery() THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'unsupported gate transaction profile';
    END IF;
    SELECT * INTO s FROM aprime_gate.store_identity WHERE store_uuid = p_store FOR SHARE;
    IF NOT FOUND OR s.schema_version IS DISTINCT FROM p_schema
       OR s.canonicalization_version IS DISTINCT FROM p_canonical THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'pinned store identity mismatch';
    END IF;
END $$;
COMMENT ON FUNCTION aprime_gate.lock_store(uuid, integer, integer) IS
'Private shared store-identity lock and full pin/profile check, called before gate locks. Only READ COMMITTED primary transactions with synchronous_commit=on/fsync=on are supported; errors grant nothing.';

CREATE FUNCTION aprime_gate_api.commit_marker(
    p_store uuid, p_schema integer, p_canonical integer, p_cluster uuid,
    p_domain text, p_placement text, p_coordination text, p_attempt text,
    p_worker text, p_epoch bigint, p_gate_version bigint, p_admission_epoch bigint,
    p_operation_version bigint, p_effect_version bigint,
    p_command text, p_guard text, p_reservation text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    g aprime_gate.gates%ROWTYPE;
    c aprime_gate.claims%ROWTYPE;
    a aprime_gate.prepared_attempts%ROWTYPE;
    r aprime_gate.reservations%ROWTYPE;
    prior aprime_gate.markers%ROWTYPE;
    authenticated_worker text;
    marker_id uuid := gen_random_uuid();
    receipt jsonb;
BEGIN
    PERFORM aprime_gate.lock_store(p_store, p_schema, p_canonical);
    -- Marker parent lock precedes every claim/preparation/reservation lock.
    SELECT * INTO g FROM aprime_gate.gates
      WHERE store_uuid = p_store AND cluster_id = p_cluster FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'unknown gate';
    END IF;
    SELECT worker_id INTO authenticated_worker FROM aprime_gate.principals
      WHERE login = session_user AND purpose = 'executor';
    IF NOT FOUND OR p_worker IS DISTINCT FROM authenticated_worker OR NOT EXISTS (
        SELECT 1 FROM aprime_gate.executor_scopes WHERE login = session_user
          AND store_uuid = p_store AND cluster_id = p_cluster AND domain_id = p_domain
          AND placement_id = p_placement AND coordination_id = p_coordination
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA03', MESSAGE = 'executor identity or scope denied';
    END IF;
    SELECT * INTO c FROM aprime_gate.claims WHERE store_uuid = p_store AND cluster_id = p_cluster
      AND domain_id = p_domain AND placement_id = p_placement AND coordination_id = p_coordination FOR UPDATE;
    IF NOT FOUND OR c.worker_id IS DISTINCT FROM p_worker OR c.epoch IS DISTINCT FROM p_epoch THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'current claim mismatch';
    END IF;
    SELECT * INTO a FROM aprime_gate.prepared_attempts
      WHERE store_uuid = p_store AND cluster_id = p_cluster AND attempt_id = p_attempt FOR UPDATE;
    IF NOT FOUND OR ROW(a.domain_id, a.placement_id, a.coordination_id, a.worker_id, a.claim_epoch,
        a.gate_version, a.admission_epoch, a.operation_version, a.effect_version,
        a.command_ref, a.guard_ref, a.reservation_ref) IS DISTINCT FROM
      ROW(p_domain, p_placement, p_coordination, p_worker, p_epoch,
        p_gate_version, p_admission_epoch, p_operation_version, p_effect_version,
        p_command, p_guard, p_reservation) THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'immutable preparation mismatch';
    END IF;
    SELECT * INTO prior FROM aprime_gate.markers WHERE store_uuid = p_store
      AND cluster_id = p_cluster AND attempt_id = p_attempt;
    IF FOUND THEN
        IF prior.preparation IS DISTINCT FROM (to_jsonb(a) - 'dispatch_status') THEN
            RAISE EXCEPTION USING ERRCODE = 'PGA02', MESSAGE = 'marker preparation history mismatch';
        END IF;
        RETURN prior.receipt;
    END IF;
    IF g.stage <> 'open' OR g.gate_version IS DISTINCT FROM p_gate_version
       OR g.admission_epoch IS DISTINCT FROM p_admission_epoch OR g.incident_ref IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'gate is closed or generation is stale';
    END IF;
    SELECT * INTO r FROM aprime_gate.reservations WHERE store_uuid = p_store AND cluster_id = p_cluster
      AND reservation_ref = p_reservation FOR UPDATE;
    IF NOT FOUND OR r.attempt_id IS DISTINCT FROM p_attempt OR r.held
       OR a.dispatch_status <> 'reserved' OR c.lease_until <= clock_timestamp() THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'reservation, dispatch state or lease rejected';
    END IF;
    IF g.marker_tail = 9223372036854775807 OR g.use_ledger_version = 9223372036854775807 THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'gate counter exhausted';
    END IF;
    receipt := jsonb_build_object('marker_id', marker_id, 'number', g.marker_tail + 1,
        'gate_version', a.gate_version, 'admission_epoch', a.admission_epoch);
    INSERT INTO aprime_gate.markers VALUES (p_store, p_cluster, marker_id, p_attempt,
        g.marker_tail + 1, to_jsonb(a) - 'dispatch_status', receipt);
    INSERT INTO aprime_gate.use_events VALUES (p_store, p_cluster, marker_id, g.use_ledger_version + 1, 'unused');
    INSERT INTO aprime_gate.holds VALUES (p_store, p_cluster, marker_id, p_attempt, p_reservation);
    UPDATE aprime_gate.reservations SET held = true
      WHERE store_uuid = p_store AND cluster_id = p_cluster AND reservation_ref = p_reservation;
    UPDATE aprime_gate.prepared_attempts SET dispatch_status = 'may_have_been_sent'
      WHERE store_uuid = p_store AND cluster_id = p_cluster AND attempt_id = p_attempt;
    UPDATE aprime_gate.gates SET marker_tail = g.marker_tail + 1, use_ledger_version = g.use_ledger_version + 1
      WHERE store_uuid = p_store AND cluster_id = p_cluster;
    RETURN receipt;
END $$;
COMMENT ON FUNCTION aprime_gate_api.commit_marker(uuid, integer, integer, uuid, text, text, text, text, text, bigint, bigint, bigint, bigint, bigint, text, text, text) IS
'Executor marker request against fixture-prepared work: store SHARE -> parent UPDATE -> claim -> preparation -> reservation, held until caller COMMIT. Authenticates SESSION_USER/scope/holder and rechecks bound versions and wall-clock lease. Atomic marker/Unused/hold/projection/counters; exact replay is historical only. No runtime Guard verifier, consume or I/O permission.';

CREATE FUNCTION aprime_gate_api.close_for_change(
    p_store uuid, p_schema integer, p_canonical integer, p_cluster uuid,
    p_version bigint, p_epoch bigint, p_change text, p_p0 text, p_p1 text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET lock_timeout = '2s' AS $$
DECLARE
    g aprime_gate.gates%ROWTYPE;
    prior aprime_gate.closures%ROWTYPE;
    receipt jsonb;
BEGIN
    PERFORM aprime_gate.lock_store(p_store, p_schema, p_canonical);
    SELECT * INTO g FROM aprime_gate.gates
      WHERE store_uuid = p_store AND cluster_id = p_cluster FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'unknown gate';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM aprime_gate.principals WHERE login = session_user AND purpose = 'platform')
       OR NOT EXISTS (SELECT 1 FROM aprime_gate.platform_clusters
          WHERE login = session_user AND store_uuid = p_store AND cluster_id = p_cluster) THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA03', MESSAGE = 'platform identity or cluster denied';
    END IF;
    SELECT * INTO prior FROM aprime_gate.closures
      WHERE store_uuid = p_store AND cluster_id = p_cluster AND change_id = p_change;
    IF FOUND THEN
        IF ROW(prior.expected_version, prior.expected_epoch, prior.profile_p0, prior.profile_p1)
           IS DISTINCT FROM ROW(p_version, p_epoch, p_p0, p_p1) THEN
            RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'close replay payload mismatch';
        END IF;
        RETURN prior.receipt;
    END IF;
    IF g.stage <> 'open' OR g.gate_version IS DISTINCT FROM p_version
       OR g.admission_epoch IS DISTINCT FROM p_epoch OR g.profile_ref IS DISTINCT FROM p_p0
       OR g.incident_ref IS NOT NULL OR p_change IS NULL OR p_change = ''
       OR p_p1 IS NULL OR p_p1 = '' OR g.gate_version = 9223372036854775807 THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'close state, payload or generation rejected';
    END IF;
    receipt := jsonb_build_object('change_id', p_change, 'stage', 'quiescing',
        'gate_version', g.gate_version + 1, 'admission_epoch', g.admission_epoch,
        'barrier_version', g.gate_version + 1, 'marker_tail', g.marker_tail,
        'scope_set_version', g.scope_set_version, 'use_ledger_version', g.use_ledger_version);
    INSERT INTO aprime_gate.closures VALUES (p_store, p_cluster, p_change, p_version, p_epoch,
        p_p0, p_p1, session_user, receipt);
    UPDATE aprime_gate.gates SET stage = 'quiescing', gate_version = g.gate_version + 1
      WHERE store_uuid = p_store AND cluster_id = p_cluster;
    RETURN receipt;
END $$;
COMMENT ON FUNCTION aprime_gate_api.close_for_change(uuid, integer, integer, uuid, bigint, bigint, text, text, text) IS
'Separate platform SESSION_USER closes one enrolled cluster under the shared parent lock through caller COMMIT, capturing current committed marker/scope/use checkpoint. A lock wait over 2s raises 55P03 without closing; the caller owns recovery. Exact replay is history. No drain, Changing, abort, resume or admission authority is granted.';

REVOKE ALL ON ALL TABLES IN SCHEMA aprime_gate FROM PUBLIC, aprime_gate_executor, aprime_gate_platform;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA aprime_gate, aprime_gate_api FROM PUBLIC;
GRANT USAGE ON SCHEMA aprime_gate_api TO aprime_gate_executor, aprime_gate_platform;
GRANT EXECUTE ON FUNCTION aprime_gate_api.commit_marker(uuid, integer, integer, uuid, text, text, text, text, text, bigint, bigint, bigint, bigint, bigint, text, text, text)
    TO aprime_gate_executor;
GRANT EXECUTE ON FUNCTION aprime_gate_api.close_for_change(uuid, integer, integer, uuid, bigint, bigint, text, text, text)
    TO aprime_gate_platform;
GRANT USAGE ON SCHEMA aprime_gate TO aprime_gate_executor;
GRANT SELECT,UPDATE ON aprime_gate.gates TO aprime_gate_executor;
COMMIT;
