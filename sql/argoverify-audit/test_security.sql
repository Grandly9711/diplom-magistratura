-- Run as the administrator on a disposable test installation of 001 + 002.
-- No permanent test data. Check replay, producer attribution and severity.
BEGIN;
SET SESSION AUTHORIZATION negnu_audit_checks;
SELECT negnu_audit.append('transport_check','test/example/app',
    '{"trace":"sql-test","event_id":"sql-test-transport","case":"changed_SPKI","passed":true}');
SELECT negnu_audit.append('transport_check','test/example/app',
    '{"trace":"sql-test","event_id":"sql-test-transport","case":"changed_SPKI","passed":true}');
DO $$
BEGIN
 BEGIN
    PERFORM negnu_audit.append('transport_check','test/example/app',
         '{"trace":"sql-test","event_id":"sql-test-transport","case":"changed_SPKI","passed":false}');
    RAISE EXCEPTION 'conflicting replay accepted';
 EXCEPTION WHEN unique_violation THEN NULL;
 END;
 BEGIN
    PERFORM negnu_audit.append('observation','test/example/app','{}');
    RAISE EXCEPTION 'forged observation accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
END;
$$;
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION negnu_audit_observer;
SELECT negnu_audit.append('transport_event','test/example/app','{"trace":"sql-test","reason":"tls_spki","severity":"info"}');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION negnu_audit_cli;
SELECT negnu_audit.append('verification_result','test/example/app','{"trace":"sql-test","passed":false}');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION negnu_audit_panel;
SELECT negnu_audit.append('panel_event','test/example/app','{"trace":"sql-test","phase":"Verified"}');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION negnu_audit_reader;
DO $$
BEGIN
 IF (SELECT array_agg(severity ORDER BY seq) FROM negnu_audit.security_events
     WHERE trace='sql-test') IS DISTINCT FROM ARRAY['warning','critical','high','info'] THEN
   RAISE EXCEPTION 'classification or retry failure';
 END IF;
 IF (SELECT valid FROM negnu_audit.check_chain()) IS NOT TRUE THEN
   RAISE EXCEPTION 'chain invalid';
 END IF;
END;
$$;
ROLLBACK;
