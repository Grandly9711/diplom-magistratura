-- Негативные тесты к migration-2026-09-22-witness-freshness.postgresql.sql.
-- Исполнен 2026-09-28 на PostgreSQL 16.13 против снимка схемы 12.09 (см. RUN-LOG). Требует фикстур conformance-test.postgresql.sql до создания attempt.
--
-- Отличия от conformance-test:
--  1) каждая проверка регистрируется в test_log, в конце — assert на точное число;
--  2) отказ проверяется по SQLSTATE И фрагменту сообщения: «отвергнуто тем самым правилом»,
--     а не «что-то отвергнуто»;
--  3) у каждой негативной проверки есть позитивный двойник.

\set ON_ERROR_STOP on

CREATE TEMP TABLE test_log(name TEXT PRIMARY KEY, ok BOOLEAN NOT NULL);
GRANT ALL ON test_log TO PUBLIC;  -- проверки под SET ROLE тоже пишут в журнал

CREATE OR REPLACE FUNCTION pg_temp.expect_fail(p_name TEXT, p_sql TEXT,
                                               p_state TEXT, p_fragment TEXT)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE v_state TEXT; v_msg TEXT;
BEGIN
    BEGIN
        EXECUTE p_sql;
        RAISE EXCEPTION 'FAIL %: statement was accepted', p_name;
    EXCEPTION WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS v_state = RETURNED_SQLSTATE, v_msg = MESSAGE_TEXT;
        IF v_msg LIKE 'FAIL %' THEN RAISE; END IF;
        IF v_state <> p_state OR position(p_fragment IN v_msg) = 0 THEN
            RAISE EXCEPTION 'FAIL %: rejected for the wrong reason: [%] %', p_name, v_state, v_msg;
        END IF;
    END;
    INSERT INTO test_log VALUES (p_name, TRUE);
END $$;

CREATE OR REPLACE FUNCTION pg_temp.expect_ok(p_name TEXT, p_sql TEXT)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE p_sql;
    INSERT INTO test_log VALUES (p_name, TRUE);
END $$;

-- ---------------------------------------------------------------------------
-- Предполагаемые фикстуры (из conformance-test): attempt ...0901, operation ...0701,
-- resource ...0402, authorization ...0104, evidence objects e005 (content_digest
-- 'evidence-match-v1'), trust epoch :initial_trust_epoch.
-- ---------------------------------------------------------------------------

INSERT INTO pipeline_security.witness_keys VALUES
  ('00000000-0000-0000-0000-00000000b0a1', 'witness-pub-v1', 'test://witness-key-1', 'active',
   :'initial_trust_epoch', statement_timestamp() - interval '1 hour',
   statement_timestamp() + interval '1 hour', statement_timestamp()),
  ('00000000-0000-0000-0000-00000000b0a2', 'witness-pub-revoked', 'test://witness-key-2', 'revoked',
   :'initial_trust_epoch', statement_timestamp() - interval '1 hour',
   statement_timestamp() + interval '1 hour', statement_timestamp());

SELECT nonce AS n1, expires_at AS e1 FROM pipeline_api.issue_observation_request(
  '00000000-0000-0000-0000-00000000c001', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', 'full', 'p-v1', 60000) \gset

-- Шаблон вызова submit_evidence с параметрами-заглушками
\set SUBMIT 'SELECT pipeline_api.submit_evidence(%L::uuid, %L::uuid, %L::uuid, %L, ''00000000-0000-0000-0000-000000000701'', %L::uuid, %L::uuid, ''00000000-0000-0000-0000-000000000104'', ''matches'', ''verified'', ''observed'', ''present'', %L, ''desired-v1'', ''desired-v1'', ''uid-v1'', ''rv-v1'', ''00000000-0000-0000-0000-00000000e005'', %L, %L, ''test://sig'', statement_timestamp())'

-- R2: отозванный ключ
SELECT pg_temp.expect_fail('witness_revoked_key',
  format(:'SUBMIT', gen_random_uuid(), '00000000-0000-0000-0000-00000000c001',
         '00000000-0000-0000-0000-00000000b0a2', :'n1',
         '00000000-0000-0000-0000-000000000901', '00000000-0000-0000-0000-000000000402',
         'p-v1', 'evidence-match-v1', 'sig-revoked'),
  '23514', 'witness key unknown, inactive');

-- R2: неизвестный ключ
SELECT pg_temp.expect_fail('witness_unknown_key',
  format(:'SUBMIT', gen_random_uuid(), '00000000-0000-0000-0000-00000000c001',
         gen_random_uuid(), :'n1',
         '00000000-0000-0000-0000-000000000901', '00000000-0000-0000-0000-000000000402',
         'p-v1', 'evidence-match-v1', 'sig-unknown'),
  '23514', 'witness key unknown, inactive');

-- R2: чужой nonce
SELECT pg_temp.expect_fail('witness_wrong_nonce',
  format(:'SUBMIT', gen_random_uuid(), '00000000-0000-0000-0000-00000000c001',
         '00000000-0000-0000-0000-00000000b0a1', repeat('0', 64),
         '00000000-0000-0000-0000-000000000901', '00000000-0000-0000-0000-000000000402',
         'p-v1', 'evidence-match-v1', 'sig-nonce'),
  '23514', 'nonce does not match');

-- R2: evidence для чужого target
SELECT pg_temp.expect_fail('witness_foreign_target',
  format(:'SUBMIT', gen_random_uuid(), '00000000-0000-0000-0000-00000000c001',
         '00000000-0000-0000-0000-00000000b0a1', :'n1',
         '00000000-0000-0000-0000-000000000901', gen_random_uuid(),
         'p-v1', 'evidence-match-v1', 'sig-target'),
  '23514', 'different attempt or target');

-- R2: подпись не покрывает объект доказательства
SELECT pg_temp.expect_fail('witness_content_digest_mismatch',
  format(:'SUBMIT', gen_random_uuid(), '00000000-0000-0000-0000-00000000c001',
         '00000000-0000-0000-0000-00000000b0a1', :'n1',
         '00000000-0000-0000-0000-000000000901', '00000000-0000-0000-0000-000000000402',
         'p-v1', 'forged-digest', 'sig-digest'),
  '23514', 'signed content digest does not match');

-- R2: прямая вставка в verification_evidence минуя процедуру
SET LOCAL ROLE pipeline_executor;
SELECT pg_temp.expect_fail('executor_direct_evidence_insert',
  $q$INSERT INTO pipeline_audit.verification_evidence(verification_id) VALUES (gen_random_uuid())$q$,
  '42501', 'permission denied');
RESET ROLE;

-- R2: позитивный двойник — корректное evidence принимается
SELECT pg_temp.expect_ok('witness_valid_evidence_accepted',
  format(:'SUBMIT', '00000000-0000-0000-0000-00000000d0e1', '00000000-0000-0000-0000-00000000c001',
         '00000000-0000-0000-0000-00000000b0a1', :'n1',
         '00000000-0000-0000-0000-000000000901', '00000000-0000-0000-0000-000000000402',
         'p-v1', 'evidence-match-v1', 'sig-valid'));

-- R2: received_at выставлен сервером, а не вызывающим
SELECT pg_temp.expect_ok('received_at_set_by_server',
  $q$DO $d$ BEGIN
     IF (SELECT received_at FROM pipeline_audit.verification_evidence
         WHERE verification_id = '00000000-0000-0000-0000-00000000d0e1') IS NULL THEN
       RAISE EXCEPTION 'received_at is null';
     END IF; END $d$$q$);

-- R2: повторный ответ на тот же запрос
SELECT pg_temp.expect_fail('witness_replayed_nonce',
  format(:'SUBMIT', gen_random_uuid(), '00000000-0000-0000-0000-00000000c001',
         '00000000-0000-0000-0000-00000000b0a1', :'n1',
         '00000000-0000-0000-0000-000000000901', '00000000-0000-0000-0000-000000000402',
         'p-v1', 'evidence-match-v1', 'sig-replay'),
  '23514', 'already answered or expired');

-- R2: истёкший challenge (закрывает пробел, отмеченный в ответе на ревью)
INSERT INTO pipeline_audit.evidence_objects(evidence_id, evidence_kind, schema_version, content_digest, storage_ref)
VALUES ('00000000-0000-0000-0000-00000000e0e4', 'target_snapshot', 'v1', 'evidence-late-v1', 'test://late');
SELECT nonce AS n4 FROM pipeline_api.issue_observation_request(
  '00000000-0000-0000-0000-00000000c004', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', 'full', 'p-v1', 200) \gset
SELECT pg_sleep(0.4);
SELECT pg_temp.expect_fail('witness_expired_challenge',
  format($f$SELECT pipeline_api.submit_evidence(gen_random_uuid(),
    '00000000-0000-0000-0000-00000000c004', '00000000-0000-0000-0000-00000000b0a1', %L,
    '00000000-0000-0000-0000-000000000701', '00000000-0000-0000-0000-000000000901',
    '00000000-0000-0000-0000-000000000402', '00000000-0000-0000-0000-000000000104',
    'matches', 'verified', 'observed', 'present', 'p-v1', 'desired-v1', 'desired-v1',
    'uid-v1', 'rv-v1', '00000000-0000-0000-0000-00000000e0e4', 'evidence-late-v1',
    'sig-late', 'test://sig-late', statement_timestamp())$f$, :'n4'),
  '23514', 'challenge window expired');

-- R1: binding по истёкшей authorization при last_verified_at в прошлом.
-- artifact_authorizations append-only, поэтому создаётся отдельная короткоживущая авторизация,
-- evidence по ней проходит весь путь Witness (включая запись проверки подписи от 28.09),
-- после чего авторизация истекает по серверному времени.
INSERT INTO pipeline_security.artifact_authorizations(
    artifact_authorization_id, artifact_digest, trust_policy_id, trust_policy_version,
    trust_epoch, signer_set_digest, signature_count, required_signature_count, verdict,
    reason_code, evidence_id, authorized_at, valid_until, authorization_digest)
VALUES ('00000000-0000-0000-0000-000000000105', 'sha256:artifact-v1',
    '00000000-0000-0000-0000-000000000101', 1, :'initial_trust_epoch', 'signer-set-v1', 1, 1,
    'allow', 'signature_valid', '00000000-0000-0000-0000-00000000e002',
    clock_timestamp(), clock_timestamp() + interval '300 milliseconds', 'authorization-short');

INSERT INTO pipeline_audit.evidence_objects(evidence_id, evidence_kind, schema_version, content_digest, storage_ref)
VALUES ('00000000-0000-0000-0000-00000000e0e3', 'target_snapshot', 'v1', 'evidence-short-v1', 'test://short');

SELECT nonce AS n3 FROM pipeline_api.issue_observation_request(
  '00000000-0000-0000-0000-00000000c003', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', 'full', 'p-v1', 60000) \gset
SELECT pipeline_api.submit_evidence('00000000-0000-0000-0000-00000000d0e3',
  '00000000-0000-0000-0000-00000000c003', '00000000-0000-0000-0000-00000000b0a1', :'n3',
  '00000000-0000-0000-0000-000000000701', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', '00000000-0000-0000-0000-000000000105',
  'matches', 'verified', 'observed', 'present', 'p-v1', 'desired-v1', 'desired-v1',
  'uid-v1', 'rv-v1', '00000000-0000-0000-0000-00000000e0e3', 'evidence-short-v1',
  'sig-short', 'test://sig-short', statement_timestamp());
UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest = 'bundle-v1' WHERE singleton_id;
SELECT pipeline_api.record_evidence_signature_check('00000000-0000-0000-0000-00000000d0e3',
  'ed25519/dsse-v1', 'canon-v1', 'evidence-short-v1', 'witness-pub-v1', 'valid', NULL,
  'controller-build-v1', 'bundle-v1');
SELECT pg_sleep(0.5);

SELECT pg_temp.expect_fail('binding_expired_authorization_backdated',
  $q$INSERT INTO pipeline_core.resource_bindings(
      binding_id, resource_id, owner_instance_id, artifact_authorization_id, uid,
      resource_version, container_name, owner_marker, field_manager, binding_digest,
      established_by_operation, last_verification_id, last_verified_at, state, updated_at)
    VALUES (gen_random_uuid(), '00000000-0000-0000-0000-000000000402',
      '00000000-0000-0000-0000-000000000201', '00000000-0000-0000-0000-000000000105',
      'uid-v1', 'rv-v1', 'app', 'owner-marker-v1', 'pipeline-controller-v1', 'binding-r1',
      '00000000-0000-0000-0000-000000000701', '00000000-0000-0000-0000-00000000d0e3',
      statement_timestamp() - interval '1 day', 'active', statement_timestamp())$q$,
  '23514', 'fresh witness evidence and current authorization');

-- ---------------------------------------------------------------------------
-- Итог: тест обязан падать, если какая-то проверка не выполнилась
-- ---------------------------------------------------------------------------
DO $$
DECLARE v_expected CONSTANT INT := 11; v_got INT;
BEGIN
    SELECT count(*) INTO v_got FROM test_log WHERE ok;
    IF v_got <> v_expected THEN
        RAISE EXCEPTION 'test plan mismatch: expected %, completed %', v_expected, v_got;
    END IF;
    RAISE NOTICE 'ALL % WITNESS/FRESHNESS CHECKS PASSED', v_got;
END $$;

ROLLBACK;
