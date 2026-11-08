-- Snapshot probe only. The operator installs this in an isolated throwaway DB;
-- integer identities and toy revisions are not an A' production schema/FSM.
CREATE ROLE snapshot_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE snapshot_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE SCHEMA read_probe;
REVOKE ALL ON SCHEMA read_probe FROM PUBLIC;

CREATE TABLE read_probe.work (
  id integer PRIMARY KEY,
  revision integer NOT NULL,
  state text NOT NULL
);
COMMENT ON TABLE read_probe.work IS
  'Toy projection for snapshot probes; setup/writer authority only, not Effect state validation.';
CREATE TABLE read_probe.history (
  work_id integer NOT NULL REFERENCES read_probe.work,
  revision integer NOT NULL,
  state text NOT NULL,
  PRIMARY KEY (work_id, revision)
);
COMMENT ON TABLE read_probe.history IS
  'Toy ordered facts; writer appends in the same fixture transaction as projection/completion.';
CREATE TABLE read_probe.completion (
  work_id integer PRIMARY KEY REFERENCES read_probe.work,
  revision integer NOT NULL,
  state text NOT NULL
);
COMMENT ON TABLE read_probe.completion IS
  'Optional toy completion metadata; no witness, signature, release or retry authority.';
CREATE TABLE read_probe.claim (
  work_id integer PRIMARY KEY REFERENCES read_probe.work,
  holder text NOT NULL,
  epoch bigint NOT NULL
);
COMMENT ON TABLE read_probe.claim IS
  'Fixture claim for MVCC freshness only; no authenticated scope or lease algorithm.';

INSERT INTO read_probe.work VALUES (1, 1, 'pending');
INSERT INTO read_probe.history VALUES (1, 1, 'pending');
INSERT INTO read_probe.claim VALUES (1, 'old-worker', 7);

-- The advisory lock is a test barrier, never a runtime gate/dispatch lock.
-- Reader pauses after projection; operator commits the writer, then releases it.
-- SECURITY INVOKER ensures the real read LOGIN still needs SELECT privileges.
CREATE FUNCTION read_probe.load_volatile(p_barrier integer) RETURNS text
LANGUAGE plpgsql VOLATILE SECURITY INVOKER
SET search_path = pg_catalog, pg_temp AS $$
DECLARE projection integer; entries bigint; completed integer;
BEGIN
  SELECT revision INTO STRICT projection FROM read_probe.work WHERE id = 1;
  PERFORM pg_catalog.pg_advisory_xact_lock(73109, p_barrier);
  SELECT count(*) INTO entries FROM read_probe.history WHERE work_id = 1;
  SELECT coalesce(max(revision), 0) INTO completed FROM read_probe.completion WHERE work_id = 1;
  RETURN projection::text || '|' || entries::text || '|' || completed::text;
END;
$$;
COMMENT ON FUNCTION read_probe.load_volatile(integer) IS
  'Test-only split read; caller observes function snapshot behavior across a controlled concurrent commit.';

CREATE FUNCTION read_probe.load_stable(p_barrier integer) RETURNS text
LANGUAGE plpgsql STABLE SECURITY INVOKER
SET search_path = pg_catalog, pg_temp AS $$
DECLARE projection integer; entries bigint; completed integer;
BEGIN
  SELECT revision INTO STRICT projection FROM read_probe.work WHERE id = 1;
  PERFORM pg_catalog.pg_advisory_xact_lock(73109, p_barrier);
  SELECT count(*) INTO entries FROM read_probe.history WHERE work_id = 1;
  SELECT coalesce(max(revision), 0) INTO completed FROM read_probe.completion WHERE work_id = 1;
  RETURN projection::text || '|' || entries::text || '|' || completed::text;
END;
$$;
COMMENT ON FUNCTION read_probe.load_stable(integer) IS
  'Test-only comparison: shared invoking statement snapshot, not proof about an arbitrary nested helper graph.';

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA read_probe FROM PUBLIC;
GRANT USAGE ON SCHEMA read_probe TO snapshot_reader, snapshot_writer;
GRANT SELECT ON ALL TABLES IN SCHEMA read_probe TO snapshot_reader, snapshot_writer;
GRANT UPDATE ON read_probe.work, read_probe.claim TO snapshot_writer;
GRANT INSERT ON read_probe.history, read_probe.completion TO snapshot_writer;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA read_probe TO snapshot_reader;
