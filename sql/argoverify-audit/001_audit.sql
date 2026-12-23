-- Apply once to a dedicated database as its administrator.
BEGIN;
CREATE ROLE negnu_audit_owner NOLOGIN;
CREATE ROLE negnu_audit_observer NOLOGIN;
CREATE ROLE negnu_audit_panel NOLOGIN;
CREATE ROLE negnu_audit_reader NOLOGIN;
CREATE SCHEMA negnu_audit AUTHORIZATION negnu_audit_owner;
REVOKE ALL ON SCHEMA negnu_audit FROM PUBLIC;
SET LOCAL ROLE negnu_audit_owner;

-- The head row serializes concurrent append transactions and binds the tail.
CREATE TABLE negnu_audit.head (
    singleton boolean PRIMARY KEY CHECK (singleton),
    seq bigint NOT NULL CHECK (seq >= 0),
    hash text NOT NULL CHECK (hash ~ '^[0-9a-f]{64}$')
);
INSERT INTO negnu_audit.head VALUES (true, 0, repeat('0',64));

-- Each canonical JSON body includes sequence, preceding hash, DB principal,
-- DB time, event type, subject and application data. No runtime table writes.
CREATE TABLE negnu_audit.events (
    seq bigint PRIMARY KEY CHECK (seq > 0),
    body jsonb NOT NULL,
    hash text NOT NULL CHECK (hash ~ '^[0-9a-f]{64}$')
);
CREATE INDEX events_subject ON negnu_audit.events ((body->>'subject'),seq);
CREATE INDEX events_kind ON negnu_audit.events ((body->>'kind'),seq);
CREATE INDEX events_incident ON negnu_audit.events ((body->'payload'->>'incident'),seq);

CREATE FUNCTION negnu_audit.append(kind text, subject text, payload jsonb)
RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET TimeZone = 'UTC'
AS $$
DECLARE
    previous negnu_audit.head%ROWTYPE;
    entry jsonb;
    digest text;
BEGIN
    IF subject IS NULL OR length(subject) NOT BETWEEN 1 AND 512
       OR payload IS NULL OR jsonb_typeof(payload) <> 'object'
       OR octet_length(payload::text) > 1048576
       OR kind IS NULL OR NOT (
          (session_user = 'negnu_audit_observer' AND kind IN ('observation','status_confirmed','status_failed','observer_error'))
          OR (session_user = 'negnu_audit_panel' AND kind IN ('panel_event','action_requested','action_error','rollback_intent'))
       ) THEN
        RAISE EXCEPTION 'audit input or principal rejected' USING ERRCODE='42501';
    END IF;
    SELECT * INTO STRICT previous FROM negnu_audit.head WHERE singleton FOR UPDATE;
    entry := jsonb_build_object('seq',previous.seq+1,'previous',previous.hash,
        'time',to_char(clock_timestamp(),'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'actor',session_user,'kind',kind,'subject',subject,'payload',payload);
    digest := encode(sha256(convert_to(entry::text,'UTF8')),'hex');
    INSERT INTO negnu_audit.events VALUES (previous.seq+1,entry,digest);
    UPDATE negnu_audit.head SET seq=previous.seq+1,hash=digest WHERE singleton;
    RETURN previous.seq+1;
END;
$$;

-- Verify the entire ordered chain and the durable tail from a single snapshot.
CREATE FUNCTION negnu_audit.check_chain()
RETURNS TABLE(valid boolean, entries bigint, head_hash text)
LANGUAGE sql STABLE
SET search_path = pg_catalog, pg_temp
AS $$
    WITH ordered AS (
        SELECT seq,body,hash,row_number() OVER (ORDER BY seq) AS expected,
               lag(hash,1,repeat('0',64)) OVER (ORDER BY seq) AS previous
        FROM negnu_audit.events
    ), verdict AS (
        SELECT count(*) AS n, coalesce(bool_and(
            seq=expected AND body->>'seq'=seq::text
            AND body->>'previous'=previous
            AND hash=encode(sha256(convert_to(body::text,'UTF8')),'hex')),true)
            AND count(*) FILTER (WHERE body->>'seq' IS NULL OR body->>'previous' IS NULL)=0 AS ok
        FROM ordered
    )
    SELECT v.ok AND h.seq=v.n AND h.hash=coalesce((SELECT hash FROM ordered ORDER BY seq DESC LIMIT 1),repeat('0',64)),
           v.n,h.hash
    FROM verdict v CROSS JOIN negnu_audit.head h WHERE h.singleton;
$$;

REVOKE ALL ON ALL TABLES IN SCHEMA negnu_audit FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA negnu_audit FROM PUBLIC;
GRANT USAGE ON SCHEMA negnu_audit TO negnu_audit_observer,negnu_audit_panel,negnu_audit_reader;
GRANT EXECUTE ON FUNCTION negnu_audit.append(text,text,jsonb) TO negnu_audit_observer,negnu_audit_panel;
GRANT SELECT ON negnu_audit.events,negnu_audit.head TO negnu_audit_reader;
GRANT EXECUTE ON FUNCTION negnu_audit.check_chain() TO negnu_audit_reader;
COMMIT;
