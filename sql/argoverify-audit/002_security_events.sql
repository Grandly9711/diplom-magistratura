-- Apply as administrator after 001. Existing hash-chain bytes are preserved.
BEGIN;
CREATE ROLE negnu_audit_checks NOLOGIN;
CREATE ROLE negnu_audit_cli NOLOGIN;
SET LOCAL ROLE negnu_audit_owner;
GRANT USAGE ON SCHEMA negnu_audit TO negnu_audit_checks,negnu_audit_cli;

-- Classify at the append boundary. Legacy rows use the same rules when read.
CREATE FUNCTION negnu_audit.severity(kind text, p jsonb) RETURNS text
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $$
 SELECT CASE
   WHEN kind='transport_event' AND p->>'reason' LIKE 'tls_%' THEN 'critical'
   WHEN kind='panel_event' AND (p->'recovery'->>'status'='stopped'
        OR (p->>'phase'='Degraded' AND p->>'name'='B')) THEN 'critical'
   WHEN kind IN ('observer_error','status_failed','action_error','audit_gap','transport_event')
        OR p->>'passed'='false' OR p->>'code'='1'
        OR p->>'phase'='Degraded' OR p->'status'->>'phase'='Degraded' THEN 'high'
   WHEN p->>'phase'='Progressing' OR p->'status'->>'phase'='Progressing'
        OR p->'http'->>'ok'='false' OR kind='rollback_intent'
        OR (kind='action_requested' AND p->>'case' IN ('pause','policy'))
        OR (kind='transport_check' AND p->>'case' NOT IN ('control_503','renewed_same_key'))
        OR kind='inventory' AND p->>'changed'='true' THEN 'warning'
   ELSE 'info'
 END
$$;
REVOKE ALL ON FUNCTION negnu_audit.severity(text,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION negnu_audit.severity(text,jsonb) TO negnu_audit_reader;

-- Only producers with an event key can retry the exact same event idempotently.
CREATE UNIQUE INDEX events_producer_key ON negnu_audit.events
 ((body->>'actor'), (body->'payload'->>'event_id'))
 WHERE body->'payload'->>'event_id' IS NOT NULL;

CREATE OR REPLACE FUNCTION negnu_audit.append(kind text, subject text, payload jsonb)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp SET TimeZone = 'UTC'
AS $$
DECLARE
 previous negnu_audit.head%ROWTYPE;
 duplicate negnu_audit.events%ROWTYPE;
 entry jsonb;
 digest text;
 event_key text := payload->>'event_id';
BEGIN
 IF subject IS NULL OR length(subject) NOT BETWEEN 1 AND 512
    OR payload IS NULL OR jsonb_typeof(payload)<>'object' OR octet_length(payload::text)>1048576
    OR length(event_key)>160 OR length(payload->>'trace')>160
    OR kind IS NULL OR NOT (
     (session_user='negnu_audit_observer' AND kind IN ('observation','status_confirmed','status_failed','observer_error','transport_event'))
     OR (session_user='negnu_audit_panel' AND kind IN ('panel_event','action_requested','action_error','rollback_intent','inventory','audit_gap','policy_changed','git_published'))
     OR (session_user='negnu_audit_cli' AND kind IN ('approval_result','verification_result'))
     OR (session_user='negnu_audit_checks' AND kind IN ('transport_check','availability_check','check_error'))
    ) THEN
    RAISE EXCEPTION 'audit input or principal rejected' USING ERRCODE='42501';
 END IF;
 SELECT * INTO STRICT previous FROM negnu_audit.head WHERE singleton FOR UPDATE;
 IF event_key IS NOT NULL THEN
    SELECT * INTO duplicate FROM negnu_audit.events
     WHERE body->>'actor'=session_user AND body->'payload'->>'event_id'=event_key;
    IF FOUND THEN
       IF duplicate.body->>'kind'<>kind OR duplicate.body->>'subject'<>subject OR duplicate.body->'payload'<>payload THEN
          RAISE EXCEPTION 'event id conflict' USING ERRCODE='23505';
       END IF;
       RETURN duplicate.seq;
    END IF;
 END IF;
 entry := jsonb_build_object('seq',previous.seq+1,'previous',previous.hash,
    'time',to_char(clock_timestamp(),'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    'actor',session_user,'kind',kind,'subject',subject,'payload',payload,
    'severity',negnu_audit.severity(kind,payload));
 digest := encode(sha256(convert_to(entry::text,'UTF8')),'hex');
 INSERT INTO negnu_audit.events VALUES (previous.seq+1,entry,digest);
 UPDATE negnu_audit.head SET seq=previous.seq+1,hash=digest WHERE singleton;
 RETURN previous.seq+1;
END;
$$;
REVOKE ALL ON FUNCTION negnu_audit.append(text,text,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION negnu_audit.append(text,text,jsonb) TO negnu_audit_checks,negnu_audit_cli;
CREATE VIEW negnu_audit.security_events AS
 SELECT seq,body,hash,
   coalesce(body->>'severity',negnu_audit.severity(body->>'kind',body->'payload')) AS severity,
   coalesce(nullif(body->'payload'->>'trace',''),nullif(body->'payload'->>'incident',''),
            'event-'||coalesce(body->'payload'->>'observation',seq::text)) AS trace
 FROM negnu_audit.events;
GRANT SELECT ON negnu_audit.security_events TO negnu_audit_reader;
CREATE INDEX events_severity_seq ON negnu_audit.events
 ((coalesce(body->>'severity',negnu_audit.severity(body->>'kind',body->'payload'))),seq);
CREATE INDEX events_trace_seq ON negnu_audit.events
 ((coalesce(nullif(body->'payload'->>'trace',''),nullif(body->'payload'->>'incident',''),
            'event-'||coalesce(body->'payload'->>'observation',seq::text))),seq);
COMMIT;
