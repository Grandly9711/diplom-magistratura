-- Executable scoped-read prototype, NOT a production migration or A' writer.
-- Install only in the runner's fresh disposable DB as its operator. All private
-- records are operator fixtures. No runtime enrollment/finalization API exists.
BEGIN;
CREATE ROLE read_kernel_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE read_kernel_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA read_core AUTHORIZATION read_kernel_owner;
CREATE SCHEMA read_security AUTHORIZATION read_kernel_owner;
CREATE SCHEMA read_api AUTHORIZATION read_kernel_owner;
REVOKE ALL ON SCHEMA read_core, read_security, read_api FROM PUBLIC;
SET LOCAL ROLE read_kernel_owner;

CREATE TABLE read_core.control_domains (
  domain_id uuid PRIMARY KEY,
  store_uuid uuid NOT NULL UNIQUE,
  schema_version integer NOT NULL CHECK (schema_version > 0),
  canonicalization_version integer NOT NULL CHECK (canonicalization_version > 0)
);
COMMENT ON TABLE read_core.control_domains IS
  'Externally pinned logical domain/store metadata; operator creates fixtures, runtime cannot enroll or discover a new pin.';
CREATE TABLE read_core.physical_clusters (
  domain_id uuid NOT NULL REFERENCES read_core.control_domains,
  cluster_id uuid NOT NULL,
  cluster_identity text NOT NULL UNIQUE CHECK (cluster_identity ~ '^sha256:[0-9a-f]{64}$'),
  state text NOT NULL CHECK (state IN ('active', 'retired')),
  PRIMARY KEY (domain_id, cluster_id)
);
COMMENT ON TABLE read_core.physical_clusters IS
  'Privileged registration metadata only; no actual TLS/UID/generation enrollment or cross-domain duplicate-cluster policy is implemented.';
CREATE TABLE read_core.gates (
  domain_id uuid NOT NULL,
  cluster_id uuid NOT NULL,
  version bigint NOT NULL CHECK (version > 0),
  stage text NOT NULL,
  PRIMARY KEY (domain_id, cluster_id),
  FOREIGN KEY (domain_id, cluster_id) REFERENCES read_core.physical_clusters
);
COMMENT ON TABLE read_core.gates IS
  'Registered immutable parent read metadata; closed stages do not erase historical access. This API grants no dispatch or change authority.';
CREATE TABLE read_core.coordination_scopes (
  domain_id uuid NOT NULL REFERENCES read_core.control_domains,
  scope_id uuid NOT NULL,
  holder_worker_id text,
  epoch bigint NOT NULL CHECK (epoch >= 0),
  lease_expires_at timestamptz,
  PRIMARY KEY (domain_id, scope_id),
  CHECK ((holder_worker_id IS NULL) = (lease_expires_at IS NULL))
);
COMMENT ON TABLE read_core.coordination_scopes IS
  'Current claim assertion from privileged setup; reads compare holder/epoch but neither filter expiry nor renew it. No claim writer is exposed.';
CREATE TABLE read_core.placements (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  scope_id uuid NOT NULL,
  cluster_id uuid NOT NULL,
  namespace text NOT NULL,
  deployment text NOT NULL,
  PRIMARY KEY (domain_id, placement_id),
  UNIQUE (domain_id, placement_id, scope_id),
  CONSTRAINT placement_scope_fk FOREIGN KEY (domain_id, scope_id) REFERENCES read_core.coordination_scopes,
  FOREIGN KEY (domain_id, cluster_id) REFERENCES read_core.physical_clusters,
  CONSTRAINT placement_target_unique UNIQUE (domain_id, cluster_id, namespace, deployment),
  CONSTRAINT placement_scope_unique UNIQUE (domain_id, scope_id)
);
COMMENT ON TABLE read_core.placements IS
  'Composite domain/scope/registered-parent bridge, C2/C3/C4 subset; fixture authority creates it, caller cluster IDs never rebind it.';
CREATE TABLE read_core.operations (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  operation_id uuid NOT NULL,
  version bigint NOT NULL CHECK (version >= 0),
  state text NOT NULL,
  PRIMARY KEY (domain_id, placement_id, operation_id),
  FOREIGN KEY (domain_id, placement_id) REFERENCES read_core.placements
);
COMMENT ON TABLE read_core.operations IS
  'Fixture accepted-work context; historical read has no Active filter and performs no lifecycle transition.';
CREATE TABLE read_core.plans (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  operation_id uuid NOT NULL,
  plan_id uuid NOT NULL,
  payload jsonb NOT NULL,
  PRIMARY KEY (domain_id, placement_id, operation_id, plan_id),
  FOREIGN KEY (domain_id, placement_id, operation_id) REFERENCES read_core.operations
);
COMMENT ON TABLE read_core.plans IS
  'Opaque retained fixture payload, not Go ActionPlan materialization or independently authorized desired state.';
CREATE TABLE read_core.effects (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  operation_id uuid NOT NULL,
  effect_id uuid NOT NULL,
  plan_id uuid NOT NULL,
  version bigint NOT NULL CHECK (version >= 0),
  PRIMARY KEY (domain_id, placement_id, operation_id, effect_id),
  CONSTRAINT effect_plan_fk FOREIGN KEY (domain_id, placement_id, operation_id, plan_id) REFERENCES read_core.plans
);
COMMENT ON TABLE read_core.effects IS
  'Exact scoped Effect/Plan chain for read authority; global production UUID uniqueness and full immutable-content policy remain outside this prototype.';
CREATE TABLE read_core.attempts (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  operation_id uuid NOT NULL,
  effect_id uuid NOT NULL,
  attempt_id uuid NOT NULL,
  version bigint NOT NULL CHECK (version >= 0),
  state text NOT NULL,
  PRIMARY KEY (domain_id, placement_id, operation_id, effect_id, attempt_id),
  FOREIGN KEY (domain_id, placement_id, operation_id, effect_id) REFERENCES read_core.effects
);
COMMENT ON TABLE read_core.attempts IS
  'Raw fixture Attempt projection; no 13-state FSM or dispatch transition is implemented by this read prototype.';
CREATE TABLE read_core.journal (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  operation_id uuid NOT NULL,
  effect_id uuid NOT NULL,
  attempt_id uuid NOT NULL,
  seq bigint NOT NULL CHECK (seq > 0),
  payload jsonb NOT NULL,
  PRIMARY KEY (domain_id, placement_id, operation_id, effect_id, seq),
  FOREIGN KEY (domain_id, placement_id, operation_id, effect_id, attempt_id) REFERENCES read_core.attempts
);
COMMENT ON TABLE read_core.journal IS
  'Ordered raw fixture inputs across every Attempt of the Effect; read never truncates or renumbers. Domain replay and append-only writer validation are not implemented.';
CREATE TABLE read_core.completions (
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  operation_id uuid NOT NULL,
  effect_id uuid NOT NULL,
  attempt_id uuid NOT NULL,
  version bigint NOT NULL CHECK (version > 0),
  actor_worker_id text NOT NULL,
  actor_epoch bigint NOT NULL CHECK (actor_epoch > 0),
  payload jsonb NOT NULL,
  PRIMARY KEY (domain_id, placement_id, operation_id, effect_id, attempt_id),
  CONSTRAINT completion_attempt_fk FOREIGN KEY (domain_id, placement_id, operation_id, effect_id, attempt_id) REFERENCES read_core.attempts
);
COMMENT ON TABLE read_core.completions IS
  'Optional raw fixture result, not verified Witness proof/check, C5 binding or release. Original actor is never replaced by the reader.';
CREATE TABLE read_security.principals (
  role_oid oid PRIMARY KEY,
  worker_id text NOT NULL CHECK (worker_id <> '' AND worker_id = btrim(worker_id))
);
COMMENT ON TABLE read_security.principals IS
  'Operator mapping from authenticated PostgreSQL LOGIN OID to worker assertion; name reuse cannot inherit the old OID binding. No runtime write grant.';
CREATE TABLE read_security.scope_grants (
  role_oid oid NOT NULL REFERENCES read_security.principals,
  domain_id uuid NOT NULL,
  placement_id uuid NOT NULL,
  scope_id uuid NOT NULL,
  PRIMARY KEY (role_oid, domain_id, placement_id, scope_id),
  FOREIGN KEY (domain_id, placement_id, scope_id) REFERENCES read_core.placements (domain_id, placement_id, scope_id)
);
COMMENT ON TABLE read_security.scope_grants IS
  'Independent exact-scope read grant; matching WorkerID alone never grants another placement/domain. Only operator fixtures can change it.';

-- BEGIN READ API
CREATE OR REPLACE FUNCTION read_api.inspect_effect(
  p_store uuid, p_schema integer, p_canonicalization integer,
  p_domain uuid, p_placement uuid, p_scope uuid, p_cluster uuid,
  p_worker text, p_epoch bigint, p_operation uuid, p_effect uuid, p_plan uuid, p_attempt uuid
) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp AS $$
DECLARE context_value jsonb; history_value jsonb; attempt_value jsonb; completion_value jsonb;
BEGIN
  -- This single-call profile refuses caller-owned old RR snapshots. STABLE
  -- makes every internal SELECT share the fresh invoking RC statement snapshot.
  IF pg_catalog.current_setting('transaction_isolation') <> 'read committed' OR
     pg_catalog.current_setting('transaction_read_only') <> 'on' OR pg_catalog.pg_is_in_recovery() THEN
    RAISE EXCEPTION 'read profile requires primary read-only READ COMMITTED' USING ERRCODE='PRA02';
  END IF;
  IF p_store IS NULL OR p_schema IS NULL OR p_canonicalization IS NULL OR p_domain IS NULL OR
     p_placement IS NULL OR p_scope IS NULL OR p_cluster IS NULL OR p_worker IS NULL OR
     p_worker = '' OR p_worker <> pg_catalog.btrim(p_worker) OR p_epoch IS NULL OR p_epoch <= 0 OR
     p_operation IS NULL OR p_effect IS NULL OR p_plan IS NULL OR p_attempt IS NULL THEN
    RAISE EXCEPTION 'read key or authority rejected' USING ERRCODE='PRA03';
  END IF;
  SELECT pg_catalog.jsonb_build_object('domain', pg_catalog.to_jsonb(d), 'placement', pg_catalog.to_jsonb(pl),
         'claim', pg_catalog.to_jsonb(cs), 'registration', pg_catalog.to_jsonb(pc), 'gate', pg_catalog.to_jsonb(g),
         'operation', pg_catalog.to_jsonb(op), 'plan', pg_catalog.to_jsonb(pn), 'effect', pg_catalog.to_jsonb(ef))
    INTO context_value
    FROM read_security.principals pr
    JOIN read_security.scope_grants acl ON acl.role_oid = pr.role_oid
    JOIN read_core.control_domains d ON d.domain_id = p_domain
    JOIN read_core.placements pl ON pl.domain_id = d.domain_id AND pl.placement_id = p_placement AND pl.scope_id = p_scope
    JOIN read_core.coordination_scopes cs ON cs.domain_id = pl.domain_id AND cs.scope_id = pl.scope_id
    JOIN read_core.physical_clusters pc ON pc.domain_id = pl.domain_id AND pc.cluster_id = pl.cluster_id
    JOIN read_core.gates g ON g.domain_id = pc.domain_id AND g.cluster_id = pc.cluster_id
    JOIN read_core.operations op ON op.domain_id = pl.domain_id AND op.placement_id = pl.placement_id AND op.operation_id = p_operation
    JOIN read_core.effects ef ON ef.domain_id = op.domain_id AND ef.placement_id = op.placement_id AND ef.operation_id = op.operation_id AND ef.effect_id = p_effect
    JOIN read_core.plans pn ON pn.domain_id = ef.domain_id AND pn.placement_id = ef.placement_id AND pn.operation_id = ef.operation_id AND pn.plan_id = ef.plan_id
   WHERE pr.role_oid = SESSION_USER::pg_catalog.regrole::oid AND pr.worker_id = p_worker
     AND acl.domain_id = p_domain AND acl.placement_id = p_placement AND acl.scope_id = p_scope
     AND d.store_uuid = p_store AND d.schema_version = p_schema AND d.canonicalization_version = p_canonicalization
     AND pc.cluster_id = p_cluster AND cs.holder_worker_id = p_worker AND cs.epoch = p_epoch
     AND ef.plan_id = p_plan;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'read key or authority rejected' USING ERRCODE='PRA03';
  END IF;
  -- TEST-HOOK after_context: instrumentation is supplied only in test copies.
  SELECT coalesce(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(j) ORDER BY j.seq), '[]'::jsonb) INTO history_value
    FROM read_core.journal j WHERE j.domain_id = p_domain AND j.placement_id = p_placement
      AND j.operation_id = p_operation AND j.effect_id = p_effect;
  SELECT pg_catalog.to_jsonb(a) INTO attempt_value FROM read_core.attempts a
    WHERE a.domain_id = p_domain AND a.placement_id = p_placement AND a.operation_id = p_operation
      AND a.effect_id = p_effect AND a.attempt_id = p_attempt;
  SELECT pg_catalog.to_jsonb(c) INTO completion_value FROM read_core.completions c
    WHERE c.domain_id = p_domain AND c.placement_id = p_placement AND c.operation_id = p_operation
      AND c.effect_id = p_effect AND c.attempt_id = p_attempt;
  RETURN context_value || pg_catalog.jsonb_build_object('journal', history_value, 'attempt', attempt_value, 'completion', completion_value);
END;
$$;
COMMENT ON FUNCTION read_api.inspect_effect(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,uuid) IS
  'Scoped historical read prototype. SESSION_USER OID + grant + full key/current claim required; expiry/closed work remain readable. PRA02 profile or PRA03 authority errors expose no rows. No writer, retry, signature verification or release.';
REVOKE ALL ON FUNCTION read_api.inspect_effect(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,uuid) FROM PUBLIC;
GRANT USAGE ON SCHEMA read_api TO read_kernel_reader;
GRANT EXECUTE ON FUNCTION read_api.inspect_effect(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,uuid) TO read_kernel_reader;
-- END READ API
RESET ROLE;
COMMIT;
