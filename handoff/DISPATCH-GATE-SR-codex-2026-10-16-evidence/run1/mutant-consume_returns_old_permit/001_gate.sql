-- Isolated SQL kernel, NOT the reconstructed production operation store.
-- Input preparation, enrollment and claims are privileged test fixtures here.
-- Consumption is tested against those synthetic prerequisites, without runtime wiring.
-- No function reopens a gate, qualifies a cluster or changes Kubernetes admission.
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
    stage text NOT NULL DEFAULT 'closed' CHECK (stage IN ('closed', 'open', 'quiescing', 'suspended_untrusted')),
    gate_version bigint NOT NULL DEFAULT 1 CHECK (gate_version > 0),
    admission_epoch bigint NOT NULL DEFAULT 1 CHECK (admission_epoch > 0),
    profile_ref text NOT NULL CHECK (profile_ref <> ''),
    scope_set_version bigint NOT NULL CHECK (scope_set_version > 0),
    marker_tail bigint NOT NULL DEFAULT 0 CHECK (marker_tail >= 0),
    use_ledger_version bigint NOT NULL DEFAULT 0 CHECK (use_ledger_version >= 0),
    incident_ref text,
    roster_version bigint NOT NULL DEFAULT 1 CHECK (roster_version > 0),
    cluster_generation bigint NOT NULL DEFAULT 1 CHECK (cluster_generation > 0),
    qualification_ref text,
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
    needs_recheck boolean NOT NULL DEFAULT false,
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
    roster_version bigint NOT NULL DEFAULT 1 CHECK (roster_version > 0),
    cluster_generation bigint NOT NULL DEFAULT 1 CHECK (cluster_generation > 0),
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
    roster_version bigint NOT NULL CHECK (roster_version > 0),
    cluster_generation bigint NOT NULL CHECK (cluster_generation > 0),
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
    state text NOT NULL CHECK (state IN ('unused', 'use_authorized', 'refused')),
    invocation_id text,
    proof_ref text,
    CHECK ((state = 'unused' AND invocation_id IS NULL AND proof_ref IS NULL)
        OR (state = 'use_authorized' AND invocation_id IS NOT NULL AND invocation_id <> '' AND proof_ref IS NULL)
        OR (state = 'refused' AND invocation_id IS NULL AND proof_ref IS NOT NULL AND proof_ref <> '')),
    PRIMARY KEY (store_uuid, cluster_id, marker_id, ledger_version),
    UNIQUE (store_uuid, cluster_id, marker_id, state),
    UNIQUE (store_uuid, cluster_id, ledger_version),
    FOREIGN KEY (store_uuid, cluster_id, marker_id) REFERENCES aprime_gate.markers
);
CREATE UNIQUE INDEX one_terminal_use ON aprime_gate.use_events(store_uuid, cluster_id, marker_id)
    WHERE state <> 'unused';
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
'Append-only Unused then at most one UseAuthorized or Refused event, serialized by the parent gate. Replay never issues another permit. UNKNOWN is separate classification work, never a reversal of consumption.';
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
    IF a.roster_version IS DISTINCT FROM g.roster_version
       OR a.cluster_generation IS DISTINCT FROM g.cluster_generation OR g.qualification_ref IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'preparation roster or cluster generation is stale';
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
        'gate_version', a.gate_version, 'admission_epoch', a.admission_epoch,
        'roster_version', a.roster_version, 'cluster_generation', a.cluster_generation);
    INSERT INTO aprime_gate.markers VALUES (p_store, p_cluster, marker_id, p_attempt,
        g.marker_tail + 1, to_jsonb(a) - 'dispatch_status', receipt, a.roster_version, a.cluster_generation);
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

CREATE TABLE aprime_gate.cluster_events (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    request_id text NOT NULL CHECK (request_id <> ''),
    kind text NOT NULL CHECK (kind IN ('roster', 'incident', 'generation')),
    actor name NOT NULL,
    payload jsonb NOT NULL,
    receipt jsonb NOT NULL,
    PRIMARY KEY (store_uuid, cluster_id, request_id),
    FOREIGN KEY (store_uuid, cluster_id) REFERENCES aprime_gate.gates
);
COMMENT ON TABLE aprime_gate.cluster_events IS
'Append-only platform requests and historical receipts for roster, mismatch incident and announced generation. Payload includes exact versions, full roster or observation and platform basis. No signature, TLS verifier or qualification is implemented by storing this evidence.';
CREATE TABLE aprime_gate.unknown_outcomes (
    store_uuid uuid NOT NULL,
    cluster_id uuid NOT NULL,
    request_id text NOT NULL,
    marker_id uuid NOT NULL,
    old_generation bigint NOT NULL,
    new_generation bigint NOT NULL,
    classification text NOT NULL CHECK (classification = 'unknown'),
    PRIMARY KEY (store_uuid, cluster_id, request_id, marker_id),
    FOREIGN KEY (store_uuid, cluster_id, request_id) REFERENCES aprime_gate.cluster_events,
    FOREIGN KEY (store_uuid, cluster_id, marker_id) REFERENCES aprime_gate.markers
);
COMMENT ON TABLE aprime_gate.unknown_outcomes IS
'Reclassification work after a platform-announced cluster generation. Consumption, previous evidence/verdicts and holds remain history; UNKNOWN does not prove non-delivery, revoke an issued permit or release a hold. A production classifier and active Witness bindings are not implemented here.';
CREATE TRIGGER immutable_cluster_event BEFORE UPDATE OR DELETE OR TRUNCATE ON aprime_gate.cluster_events
FOR EACH STATEMENT EXECUTE FUNCTION aprime_gate.reject_history_mutation();
CREATE TRIGGER immutable_unknown BEFORE UPDATE OR DELETE OR TRUNCATE ON aprime_gate.unknown_outcomes
FOR EACH STATEMENT EXECUTE FUNCTION aprime_gate.reject_history_mutation();
CREATE CONSTRAINT TRIGGER use_commit_profile AFTER INSERT ON aprime_gate.use_events
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.state <> 'unused')
    EXECUTE FUNCTION aprime_gate.require_commit_profile();
CREATE CONSTRAINT TRIGGER cluster_commit_profile AFTER INSERT ON aprime_gate.cluster_events
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION aprime_gate.require_commit_profile();

CREATE FUNCTION aprime_gate.require_platform(p_store uuid, p_cluster uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM aprime_gate.principals WHERE login = session_user AND purpose = 'platform')
       OR NOT EXISTS (SELECT 1 FROM aprime_gate.platform_clusters
          WHERE login = session_user AND store_uuid = p_store AND cluster_id = p_cluster) THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA03', MESSAGE = 'platform identity or cluster denied';
    END IF;
END $$;
COMMENT ON FUNCTION aprime_gate.require_platform(uuid, uuid) IS
'Private SESSION_USER cluster-scope check; no actor DTO or runtime role grants platform authority.';

CREATE FUNCTION aprime_gate.checked_use(p_store uuid, p_cluster uuid, p_marker uuid) RETURNS text
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE g aprime_gate.gates%ROWTYPE; result text;
BEGIN
    -- Caller already holds the parent lock through COMMIT. Full-history scan is
    -- intentionally simple for this bounded conformance kernel.
    SELECT * INTO g FROM aprime_gate.gates WHERE store_uuid = p_store AND cluster_id = p_cluster;
    IF NOT FOUND OR g.use_ledger_version IS DISTINCT FROM
        (SELECT count(*) FROM aprime_gate.use_events WHERE store_uuid=p_store AND cluster_id=p_cluster)
       OR g.use_ledger_version IS DISTINCT FROM
        (SELECT coalesce(max(ledger_version),0) FROM aprime_gate.use_events WHERE store_uuid=p_store AND cluster_id=p_cluster)
       OR g.marker_tail IS DISTINCT FROM
        (SELECT count(*) FROM aprime_gate.markers WHERE store_uuid=p_store AND cluster_id=p_cluster)
       OR g.marker_tail IS DISTINCT FROM
        (SELECT coalesce(max(number),0) FROM aprime_gate.markers WHERE store_uuid=p_store AND cluster_id=p_cluster)
       OR EXISTS (SELECT 1 FROM aprime_gate.markers m WHERE m.store_uuid=p_store AND m.cluster_id=p_cluster
          AND NOT EXISTS (SELECT 1 FROM aprime_gate.use_events u WHERE u.store_uuid=m.store_uuid
            AND u.cluster_id=m.cluster_id AND u.marker_id=m.marker_id AND u.state='unused'))
       OR EXISTS (SELECT 1 FROM aprime_gate.use_events u JOIN aprime_gate.use_events first
          ON first.store_uuid=u.store_uuid AND first.cluster_id=u.cluster_id AND first.marker_id=u.marker_id
          AND first.state='unused' WHERE u.store_uuid=p_store AND u.cluster_id=p_cluster
          AND u.state<>'unused' AND u.ledger_version<=first.ledger_version) THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA02', MESSAGE = 'incomplete or inconsistent use history';
    END IF;
    SELECT state INTO result FROM aprime_gate.use_events WHERE store_uuid=p_store
      AND cluster_id=p_cluster AND marker_id=p_marker ORDER BY ledger_version DESC LIMIT 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA02', MESSAGE = 'missing marker use history';
    END IF;
    RETURN result;
END $$;
COMMENT ON FUNCTION aprime_gate.checked_use(uuid, uuid, uuid) IS
'Private authoritative history check under the caller-held parent lock. Missing, gapped or reordered events reject use/refusal; a damaged projection is never treated as Unused.';

CREATE FUNCTION aprime_gate.finish_unused(p_store uuid, p_cluster uuid, p_marker uuid, p_state text, p_invocation text)
RETURNS jsonb LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE g aprime_gate.gates%ROWTYPE; proof text;
BEGIN
    IF aprime_gate.checked_use(p_store,p_cluster,p_marker) <> 'unused' OR p_state NOT IN ('use_authorized','refused') THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'permission already consumed or refused';
    END IF;
    SELECT * INTO g FROM aprime_gate.gates WHERE store_uuid=p_store AND cluster_id=p_cluster;
    IF g.use_ledger_version=9223372036854775807 THEN
        RAISE EXCEPTION USING ERRCODE = 'PGA01', MESSAGE = 'use counter exhausted';
    END IF;
    IF p_state='refused' THEN
        proof := 'never-authorized:' || p_marker::text || ':' || (g.use_ledger_version+1)::text;
    END IF;
    INSERT INTO aprime_gate.use_events VALUES
      (p_store,p_cluster,p_marker,g.use_ledger_version+1,p_state,p_invocation,proof);
    UPDATE aprime_gate.gates SET use_ledger_version=g.use_ledger_version+1
      WHERE store_uuid=p_store AND cluster_id=p_cluster;
    RETURN jsonb_build_object('marker_id',p_marker,'state',p_state,
      'use_ledger_version',g.use_ledger_version+1,'invocation_id',p_invocation,'proof_ref',proof);
END $$;
COMMENT ON FUNCTION aprime_gate.finish_unused(uuid, uuid, uuid, text, text) IS
'Private monotonic Unused terminal transition and ledger allocation, after caller authority/eligibility checks under the parent lock. Failure rolls the entire caller transaction back; a receipt before COMMIT is not durable authority.';

CREATE FUNCTION aprime_gate_api.consume_dispatch_use(
    p_store uuid,p_schema integer,p_canonical integer,p_cluster uuid,p_marker uuid,p_invocation text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE g aprime_gate.gates%ROWTYPE; m aprime_gate.markers%ROWTYPE;
    a aprime_gate.prepared_attempts%ROWTYPE; claim aprime_gate.claims%ROWTYPE; worker text;
BEGIN
    PERFORM aprime_gate.lock_store(p_store,p_schema,p_canonical);
    -- Consume parent lock precedes every child check and stays through COMMIT.
    SELECT * INTO g FROM aprime_gate.gates
      WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='unknown gate'; END IF;
    SELECT * INTO m FROM aprime_gate.markers WHERE store_uuid=p_store AND cluster_id=p_cluster AND marker_id=p_marker;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='unknown marker'; END IF;
    SELECT * INTO a FROM aprime_gate.prepared_attempts WHERE store_uuid=p_store AND cluster_id=p_cluster AND attempt_id=m.attempt_id;
    SELECT worker_id INTO worker FROM aprime_gate.principals WHERE login=session_user AND purpose='executor';
    IF worker IS NULL OR worker IS DISTINCT FROM a.worker_id OR NOT EXISTS
      (SELECT 1 FROM aprime_gate.executor_scopes WHERE login=session_user AND store_uuid=p_store
        AND cluster_id=p_cluster AND domain_id=a.domain_id AND placement_id=a.placement_id AND coordination_id=a.coordination_id) THEN
        RAISE EXCEPTION USING ERRCODE='PGA03', MESSAGE='consume executor scope denied';
    END IF;
    SELECT * INTO claim FROM aprime_gate.claims WHERE store_uuid=p_store AND cluster_id=p_cluster
      AND domain_id=a.domain_id AND placement_id=a.placement_id AND coordination_id=a.coordination_id FOR UPDATE;
    IF NOT FOUND OR claim.worker_id IS DISTINCT FROM worker OR claim.epoch IS DISTINCT FROM a.claim_epoch
       OR claim.lease_until <= clock_timestamp() THEN
        RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='consume current claim or lease rejected';
    END IF;
    IF g.stage<>'open' OR g.incident_ref IS NOT NULL OR g.qualification_ref IS NULL
       OR g.gate_version IS DISTINCT FROM a.gate_version OR g.admission_epoch IS DISTINCT FROM a.admission_epoch
       OR m.cluster_generation IS DISTINCT FROM g.cluster_generation
       OR m.roster_version IS DISTINCT FROM g.roster_version THEN
        RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='consume gate, roster or generation rejected';
    END IF;
    IF m.preparation IS DISTINCT FROM (to_jsonb(a)-'dispatch_status') OR a.dispatch_status<>'may_have_been_sent'
       OR a.roster_version IS DISTINCT FROM m.roster_version OR a.cluster_generation IS DISTINCT FROM m.cluster_generation
       OR p_invocation IS NULL OR p_invocation='' OR EXISTS (SELECT 1 FROM aprime_gate.scopes
          WHERE store_uuid=p_store AND cluster_id=p_cluster AND domain_id=a.domain_id
            AND placement_id=a.placement_id AND coordination_id=a.coordination_id AND needs_recheck)
       OR NOT EXISTS (SELECT 1 FROM aprime_gate.holds h JOIN aprime_gate.reservations r
         USING (store_uuid,cluster_id,reservation_ref) WHERE h.store_uuid=p_store AND h.cluster_id=p_cluster
           AND h.marker_id=p_marker AND r.attempt_id=a.attempt_id AND r.held) THEN
        RAISE EXCEPTION USING ERRCODE='PGA02', MESSAGE='consume immutable binding or hold rejected';
    END IF;
    IF aprime_gate.checked_use(p_store,p_cluster,p_marker)='use_authorized' THEN RETURN jsonb_build_object('state','use_authorized'); END IF;
    RETURN aprime_gate.finish_unused(p_store,p_cluster,p_marker,'use_authorized',p_invocation);
END $$;
COMMENT ON FUNCTION aprime_gate_api.consume_dispatch_use(uuid,integer,integer,uuid,uuid,text) IS
'Executor consumes an exact fixture-prepared marker once under store then parent then claim locks. Rechecks roster/incarnation, Open, claim/lease, immutable preparation/hold and complete use history. Replay never succeeds. Only a fresh confirmed caller COMMIT could drive one trusted transport call; no Go adapter, Guard verifier or transport is wired.';

CREATE FUNCTION aprime_gate_api.refuse_unused_dispatch(
    p_store uuid,p_schema integer,p_canonical integer,p_cluster uuid,p_marker uuid
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE g aprime_gate.gates%ROWTYPE; m aprime_gate.markers%ROWTYPE; use_state text; prior aprime_gate.use_events%ROWTYPE;
BEGIN
    PERFORM aprime_gate.lock_store(p_store,p_schema,p_canonical);
    SELECT * INTO g FROM aprime_gate.gates WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='unknown gate'; END IF;
    PERFORM aprime_gate.require_platform(p_store,p_cluster);
    SELECT * INTO m FROM aprime_gate.markers WHERE store_uuid=p_store AND cluster_id=p_cluster AND marker_id=p_marker;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='unknown marker'; END IF;
    use_state := aprime_gate.checked_use(p_store,p_cluster,p_marker);
    IF use_state='refused' THEN
        SELECT * INTO prior FROM aprime_gate.use_events WHERE store_uuid=p_store AND cluster_id=p_cluster AND marker_id=p_marker AND state='refused';
        RETURN jsonb_build_object('marker_id',p_marker,'state','refused','use_ledger_version',prior.ledger_version,'proof_ref',prior.proof_ref,'invocation_id',NULL);
    END IF;
    IF use_state<>'unused' OR NOT (g.stage<>'open' OR g.gate_version IS DISTINCT FROM (m.preparation->>'gate_version')::bigint
       OR g.admission_epoch IS DISTINCT FROM (m.preparation->>'admission_epoch')::bigint
       OR g.roster_version IS DISTINCT FROM m.roster_version OR g.cluster_generation IS DISTINCT FROM m.cluster_generation
       OR EXISTS (SELECT 1 FROM aprime_gate.claims c WHERE c.store_uuid=p_store AND c.cluster_id=p_cluster
         AND c.domain_id=m.preparation->>'domain_id' AND c.placement_id=m.preparation->>'placement_id'
         AND c.coordination_id=m.preparation->>'coordination_id' AND c.epoch>(m.preparation->>'claim_epoch')::bigint)) THEN
        RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='refusal requires unused invalidated generation or superseded claim';
    END IF;
    RETURN aprime_gate.finish_unused(p_store,p_cluster,p_marker,'refused',NULL);
END $$;
COMMENT ON FUNCTION aprime_gate_api.refuse_unused_dispatch(uuid,integer,integer,uuid,uuid) IS
'Separately scoped platform drainer finalizes Unused after close, invalidated gate/roster/incarnation generation or authoritative claim supersession. Expiry alone is insufficient. Parent lock serializes consume/refusal; UseAuthorized never becomes Refused, hold is retained. Exact repeat is historical proof only.';

CREATE FUNCTION aprime_gate_api.change_roster(
    p_store uuid,p_schema integer,p_canonical integer,p_cluster uuid,p_request text,
    p_expected_roster bigint,p_generation bigint,p_roster jsonb,p_basis text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE g aprime_gate.gates%ROWTYPE; prior aprime_gate.cluster_events%ROWTYPE; payload jsonb; receipt jsonb;
BEGIN
    PERFORM aprime_gate.lock_store(p_store,p_schema,p_canonical);
    SELECT * INTO g FROM aprime_gate.gates WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='unknown gate'; END IF;
    PERFORM aprime_gate.require_platform(p_store,p_cluster);
    payload := jsonb_build_object('expected_roster',p_expected_roster,'generation',p_generation,'roster',p_roster,'basis',p_basis);
    SELECT * INTO prior FROM aprime_gate.cluster_events WHERE store_uuid=p_store AND cluster_id=p_cluster AND request_id=p_request;
    IF FOUND THEN
        IF prior.kind<>'roster' OR prior.payload IS DISTINCT FROM payload THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='roster replay mismatch'; END IF;
        RETURN prior.receipt;
    END IF;
    IF g.roster_version IS DISTINCT FROM p_expected_roster OR g.cluster_generation IS DISTINCT FROM p_generation
       OR g.incident_ref IS NOT NULL OR g.roster_version=9223372036854775807
       OR p_basis IS NULL OR p_basis='' OR jsonb_typeof(p_roster) IS DISTINCT FROM 'array'
       OR jsonb_array_length(p_roster)=0 THEN
        RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='roster CAS or platform basis rejected';
    END IF;
    receipt := jsonb_build_object('roster_version',g.roster_version+1,'cluster_generation',g.cluster_generation,
      'roster_digest',encode(sha256(convert_to(p_roster::text,'UTF8')),'hex'));
    INSERT INTO aprime_gate.cluster_events VALUES (p_store,p_cluster,p_request,'roster',session_user,payload,receipt);
    UPDATE aprime_gate.gates SET roster_version=g.roster_version+1 WHERE store_uuid=p_store AND cluster_id=p_cluster;
    RETURN receipt;
END $$;
COMMENT ON FUNCTION aprime_gate_api.change_roster(uuid,integer,integer,uuid,text,bigint,bigint,jsonb,text) IS
'Trusted platform attests the same apiserver instances and no restart under K23; basis and full roster are journaled with SESSION_USER and digest. Parent-lock CAS increments roster_version, invalidating old unused markers/certificates, without revoking consumed permits. Evidence storage is not TLS/route verification. Other changes require K20 or incident; no runtime role can call this function.';

CREATE FUNCTION aprime_gate_api.suspend_untrusted(
    p_store uuid,p_schema integer,p_canonical integer,p_cluster uuid,p_request text,p_observation jsonb
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE g aprime_gate.gates%ROWTYPE; prior aprime_gate.cluster_events%ROWTYPE; receipt jsonb;
BEGIN
    PERFORM aprime_gate.lock_store(p_store,p_schema,p_canonical);
    SELECT * INTO g FROM aprime_gate.gates WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='unknown gate'; END IF;
    PERFORM aprime_gate.require_platform(p_store,p_cluster);
    SELECT * INTO prior FROM aprime_gate.cluster_events WHERE store_uuid=p_store AND cluster_id=p_cluster AND request_id=p_request;
    IF FOUND THEN
        IF prior.kind<>'incident' OR prior.payload IS DISTINCT FROM p_observation THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='incident replay mismatch'; END IF;
        RETURN prior.receipt;
    END IF;
    IF coalesce(p_observation->>'mismatch','') NOT IN ('uid','tls','generation') OR g.gate_version=9223372036854775807 THEN
        RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='invalid mismatch observation';
    END IF;
    receipt := jsonb_build_object('stage','suspended_untrusted','gate_version',g.gate_version+1,
      'incident_ref',coalesce(g.incident_ref,p_request),'request_id',p_request);
    INSERT INTO aprime_gate.cluster_events VALUES (p_store,p_cluster,p_request,'incident',session_user,p_observation,receipt);
    UPDATE aprime_gate.gates SET stage='suspended_untrusted',gate_version=g.gate_version+1,
      incident_ref=coalesce(incident_ref,p_request),qualification_ref=NULL WHERE store_uuid=p_store AND cluster_id=p_cluster;
    UPDATE aprime_gate.scopes SET needs_recheck=true WHERE store_uuid=p_store AND cluster_id=p_cluster;
    RETURN receipt;
END $$;
COMMENT ON FUNCTION aprime_gate_api.suspend_untrusted(uuid,integer,integer,uuid,text,jsonb) IS
'Platform detector records UID/TLS/incarnation mismatch and suspends the current gate under the parent lock, without stale caller gate CAS discarding the incident. Receipt names the active incident at this transition and separately its observation request_id; replay is historical. No network detector is implemented here. Preserves holds/use/history, clears qualification and flags scopes for recheck; no ordinary resume exists.';

CREATE FUNCTION aprime_gate_api.announce_generation(
    p_store uuid,p_schema integer,p_canonical integer,p_cluster uuid,p_request text,
    p_expected bigint,p_new bigint,p_basis text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE g aprime_gate.gates%ROWTYPE; prior aprime_gate.cluster_events%ROWTYPE; m aprime_gate.markers%ROWTYPE;
    payload jsonb; receipt jsonb; state text; unused_count bigint; authorized_count bigint;
BEGIN
    PERFORM aprime_gate.lock_store(p_store,p_schema,p_canonical);
    SELECT * INTO g FROM aprime_gate.gates WHERE store_uuid=p_store AND cluster_id=p_cluster FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='unknown gate'; END IF;
    PERFORM aprime_gate.require_platform(p_store,p_cluster);
    payload := jsonb_build_object('expected',p_expected,'new',p_new,'basis',p_basis);
    SELECT * INTO prior FROM aprime_gate.cluster_events WHERE store_uuid=p_store AND cluster_id=p_cluster AND request_id=p_request;
    IF FOUND THEN
        IF prior.kind<>'generation' OR prior.payload IS DISTINCT FROM payload THEN RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='generation replay mismatch'; END IF;
        RETURN prior.receipt;
    END IF;
    IF g.cluster_generation IS DISTINCT FROM p_expected OR p_new IS NULL OR p_new<=g.cluster_generation
       OR p_basis IS NULL OR p_basis='' OR g.gate_version=9223372036854775807 THEN
        RAISE EXCEPTION USING ERRCODE='PGA01', MESSAGE='generation CAS or platform basis rejected';
    END IF;
    unused_count:=0; authorized_count:=0;
    FOR m IN SELECT * FROM aprime_gate.markers WHERE store_uuid=p_store AND cluster_id=p_cluster ORDER BY number LOOP
        state := aprime_gate.checked_use(p_store,p_cluster,m.marker_id);
        IF state='unused' THEN unused_count:=unused_count+1; END IF;
        IF state='use_authorized' THEN authorized_count:=authorized_count+1; END IF;
    END LOOP;
    receipt:=jsonb_build_object('cluster_generation',p_new,'needs_qualification',true,
      'refused',unused_count,'unknown',authorized_count,'use_ledger_version',g.use_ledger_version+unused_count);
    INSERT INTO aprime_gate.cluster_events VALUES (p_store,p_cluster,p_request,'generation',session_user,payload,receipt);
    UPDATE aprime_gate.gates SET stage=CASE WHEN incident_ref IS NULL THEN 'closed' ELSE 'suspended_untrusted' END,
      gate_version=g.gate_version+1,cluster_generation=p_new,qualification_ref=NULL WHERE store_uuid=p_store AND cluster_id=p_cluster;
    UPDATE aprime_gate.scopes SET needs_recheck=true WHERE store_uuid=p_store AND cluster_id=p_cluster;
    FOR m IN SELECT * FROM aprime_gate.markers WHERE store_uuid=p_store AND cluster_id=p_cluster ORDER BY number LOOP
        state := aprime_gate.checked_use(p_store,p_cluster,m.marker_id);
        IF state='unused' THEN
            PERFORM aprime_gate.finish_unused(p_store,p_cluster,m.marker_id,'refused',NULL);
        ELSIF state='use_authorized' THEN
            INSERT INTO aprime_gate.unknown_outcomes VALUES (p_store,p_cluster,p_request,m.marker_id,m.cluster_generation,p_new,'unknown');
        END IF;
    END LOOP;
    RETURN receipt;
END $$;
COMMENT ON FUNCTION aprime_gate_api.announce_generation(uuid,integer,integer,uuid,text,bigint,bigint,text) IS
'Trusted platform announces restoration/clone incarnation with CAS under the parent lock. Closes gate, clears qualification, flags all scope bindings; Unused becomes Refused, consumed remains UseAuthorized with append-only UNKNOWN classification work. Existing incident is retained. No permit revocation, verdict rewrite, requalification or resume is implemented.';

REVOKE ALL ON ALL TABLES IN SCHEMA aprime_gate FROM PUBLIC, aprime_gate_executor, aprime_gate_platform;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA aprime_gate, aprime_gate_api FROM PUBLIC;
GRANT USAGE ON SCHEMA aprime_gate_api TO aprime_gate_executor, aprime_gate_platform;
GRANT EXECUTE ON FUNCTION aprime_gate_api.commit_marker(uuid, integer, integer, uuid, text, text, text, text, text, bigint, bigint, bigint, bigint, bigint, text, text, text)
    TO aprime_gate_executor;
GRANT EXECUTE ON FUNCTION aprime_gate_api.close_for_change(uuid, integer, integer, uuid, bigint, bigint, text, text, text)
    TO aprime_gate_platform;
GRANT EXECUTE ON FUNCTION aprime_gate_api.consume_dispatch_use(uuid,integer,integer,uuid,uuid,text) TO aprime_gate_executor;
GRANT EXECUTE ON FUNCTION aprime_gate_api.refuse_unused_dispatch(uuid,integer,integer,uuid,uuid),
    aprime_gate_api.change_roster(uuid,integer,integer,uuid,text,bigint,bigint,jsonb,text),
    aprime_gate_api.suspend_untrusted(uuid,integer,integer,uuid,text,jsonb),
    aprime_gate_api.announce_generation(uuid,integer,integer,uuid,text,bigint,bigint,text) TO aprime_gate_platform;
COMMIT;
