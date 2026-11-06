-- Тесты к migration-2026-09-28-witness-roles-signature-check.postgresql.sql.
-- Требует фикстур conformance-test (до создания attempt ...0901) и обеих миграций Witness.
-- Каждая проверка: SQLSTATE + фрагмент сообщения; итоговый assert на точное число проверок.

CREATE TEMP TABLE sig_log(name TEXT PRIMARY KEY);
GRANT ALL ON sig_log TO PUBLIC;

CREATE OR REPLACE FUNCTION pg_temp.sig_fail(p_name TEXT, p_sql TEXT, p_state TEXT, p_fragment TEXT)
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
            RAISE EXCEPTION 'FAIL %: wrong reason [%] %', p_name, v_state, v_msg;
        END IF;
    END;
    INSERT INTO sig_log VALUES (p_name);
END $$;

CREATE OR REPLACE FUNCTION pg_temp.sig_ok(p_name TEXT, p_sql TEXT)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE v_msg TEXT;
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS v_msg = MESSAGE_TEXT;
        RAISE EXCEPTION 'FAIL %: %', p_name, v_msg;
    END;
    INSERT INTO sig_log VALUES (p_name);
END $$;

INSERT INTO pipeline_security.witness_keys VALUES
  ('00000000-0000-0000-0000-00000000b0b1', 'witness-pub-s1', 'test://witness-key-s1', 'active',
   :'initial_trust_epoch', statement_timestamp() - interval '1 hour',
   statement_timestamp() + interval '1 hour', statement_timestamp());

INSERT INTO pipeline_audit.evidence_objects(evidence_id, evidence_kind, schema_version, content_digest, storage_ref) VALUES
  ('00000000-0000-0000-0000-00000000e0f1', 'target_snapshot', 'v1', 'evidence-s1', 'test://s1'),
  ('00000000-0000-0000-0000-00000000e0f2', 'target_snapshot', 'v1', 'evidence-s2', 'test://s2'),
  ('00000000-0000-0000-0000-00000000e0f3', 'target_snapshot', 'v1', 'evidence-s3', 'test://s3');

SELECT nonce AS s1 FROM pipeline_api.issue_observation_request(
  '00000000-0000-0000-0000-00000000c101', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', 'full', 'p-v1', 60000) \gset
SELECT nonce AS s2 FROM pipeline_api.issue_observation_request(
  '00000000-0000-0000-0000-00000000c102', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', 'full', 'p-v1', 60000) \gset

-- Witness подаёт evidence своей ролью, как в эксплуатации.
SELECT nonce AS s3 FROM pipeline_api.issue_observation_request(
  '00000000-0000-0000-0000-00000000c103', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', 'full', 'p-v1', 60000) \gset

SET LOCAL ROLE pipeline_witness;
SELECT pipeline_api.submit_evidence('00000000-0000-0000-0000-00000000d1e3',
  '00000000-0000-0000-0000-00000000c103', '00000000-0000-0000-0000-00000000b0b1', :'s3',
  '00000000-0000-0000-0000-000000000701', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', '00000000-0000-0000-0000-000000000104',
  'matches', 'verified', 'observed', 'present', 'p-v1', 'desired-v1', 'desired-v1',
  'uid-v1', 'rv-v1', '00000000-0000-0000-0000-00000000e0f3', 'evidence-s3',
  'sig-s3', 'test://sig-s3', statement_timestamp());
SELECT pipeline_api.submit_evidence('00000000-0000-0000-0000-00000000d1e1',
  '00000000-0000-0000-0000-00000000c101', '00000000-0000-0000-0000-00000000b0b1', :'s1',
  '00000000-0000-0000-0000-000000000701', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', '00000000-0000-0000-0000-000000000104',
  'matches', 'verified', 'observed', 'present', 'p-v1', 'desired-v1', 'desired-v1',
  'uid-v1', 'rv-v1', '00000000-0000-0000-0000-00000000e0f1', 'evidence-s1',
  'sig-s1', 'test://sig-s1', statement_timestamp());
SELECT pipeline_api.submit_evidence('00000000-0000-0000-0000-00000000d1e2',
  '00000000-0000-0000-0000-00000000c102', '00000000-0000-0000-0000-00000000b0b1', :'s2',
  '00000000-0000-0000-0000-000000000701', '00000000-0000-0000-0000-000000000901',
  '00000000-0000-0000-0000-000000000402', '00000000-0000-0000-0000-000000000104',
  'matches', 'verified', 'observed', 'present', 'p-v1', 'desired-v1', 'desired-v1',
  'uid-v1', 'rv-v1', '00000000-0000-0000-0000-00000000e0f2', 'evidence-s2',
  'sig-s2', 'test://sig-s2', statement_timestamp());
RESET ROLE;

\set BIND 'INSERT INTO pipeline_core.resource_bindings(binding_id, resource_id, owner_instance_id, artifact_authorization_id, uid, resource_version, container_name, owner_marker, field_manager, binding_digest, established_by_operation, last_verification_id, last_verified_at, state, updated_at) VALUES (gen_random_uuid(), ''00000000-0000-0000-0000-000000000402'', ''00000000-0000-0000-0000-000000000201'', ''00000000-0000-0000-0000-000000000104'', ''uid-v1'', ''rv-v1'', ''app'', ''owner-marker-v1'', ''pipeline-controller-v1'', %L, ''00000000-0000-0000-0000-000000000701'', %L, statement_timestamp(), ''active'', statement_timestamp())'
\set CHECK 'SELECT pipeline_api.record_evidence_signature_check(%L, ''ed25519/dsse-v1'', ''canon-v1'', %L, %L, %L, %L, ''controller-build-v1'', ''bundle-v1'')'
\set CHECKB 'SELECT pipeline_api.record_evidence_signature_check(%L, ''ed25519/dsse-v1'', ''canon-v1'', %L, %L, %L, %L, ''controller-build-v1'', %L)'
UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest = 'bundle-v1' WHERE singleton_id;

-- 1. Binding без записи проверки подписи
SELECT pg_temp.sig_fail('binding_without_signature_check',
  format(:'BIND', 'bind-nocheck', '00000000-0000-0000-0000-00000000d1e1'),
  '23514', 'recorded valid witness signature');

-- 2–3. Фиксировать проверку может только Controller
SET LOCAL ROLE pipeline_executor;
SELECT pg_temp.sig_fail('executor_cannot_record_check',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e1', 'evidence-s1', 'witness-pub-s1', 'valid', NULL),
  '42501', 'permission denied');
RESET ROLE;
SET LOCAL ROLE pipeline_witness;
SELECT pg_temp.sig_fail('witness_cannot_record_check',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e1', 'evidence-s1', 'witness-pub-s1', 'valid', NULL),
  '42501', 'permission denied');
RESET ROLE;

-- 4–5. Проверка над другим digest или другим ключом не принимается
SET LOCAL ROLE pipeline_controller;
SELECT pg_temp.sig_fail('check_wrong_digest',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e1', 'forged-digest', 'witness-pub-s1', 'valid', NULL),
  '23514', 'checked digest differs');
SELECT pg_temp.sig_fail('check_foreign_key_material',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e1', 'evidence-s1', 'attacker-pub', 'valid', NULL),
  '23514', 'other than the registered witness key');

-- 5a. «valid» против незакреплённого набора ключей не принимается
SELECT pg_temp.sig_fail('check_against_unpinned_bundle',
  format(:'CHECKB', '00000000-0000-0000-0000-00000000d1e1', 'evidence-s1', 'witness-pub-s1', 'valid', NULL, 'attacker-bundle'),
  '23514', 'pinned witness trust bundle');

-- 6. Неверная подпись записывается как след инцидента, но binding не допускает
SELECT pg_temp.sig_ok('check_invalid_recorded',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e2', 'evidence-s2', 'witness-pub-s1', 'invalid', 'ed25519 verify failed'));
RESET ROLE;
SELECT pg_temp.sig_fail('binding_on_invalid_signature',
  format(:'BIND', 'bind-invalid', '00000000-0000-0000-0000-00000000d1e2'),
  '23514', 'recorded valid witness signature');

-- 7. Окончательный результат по одному bundle не переписывается
SET LOCAL ROLE pipeline_controller;
SELECT pg_temp.sig_fail('final_check_not_rewritable',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e2', 'evidence-s2', 'witness-pub-s1', 'valid', NULL),
  '23505', 'already final for this trust bundle');

-- 7a. unverifiable не сжигает evidence: после него допустима проверка valid
SELECT pg_temp.sig_ok('unverifiable_recorded',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e3', 'evidence-s3', 'witness-pub-s1', 'unverifiable', 'trust bundle temporarily unavailable'));
RESET ROLE;
SELECT pg_temp.sig_fail('binding_on_unverifiable_only',
  format(:'BIND', 'bind-unverifiable', '00000000-0000-0000-0000-00000000d1e3'),
  '23514', 'recorded valid witness signature');
SET LOCAL ROLE pipeline_controller;
SELECT pg_temp.sig_ok('valid_after_unverifiable_allowed',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e3', 'evidence-s3', 'witness-pub-s1', 'valid', NULL));

-- 8. Позитивный двойник: valid → binding принимается
SELECT pg_temp.sig_ok('check_valid_recorded',
  format(:'CHECK', '00000000-0000-0000-0000-00000000d1e1', 'evidence-s1', 'witness-pub-s1', 'valid', NULL));
RESET ROLE;
SELECT pg_temp.sig_ok('binding_on_valid_signature',
  format(:'BIND', 'bind-valid', '00000000-0000-0000-0000-00000000d1e1'));

-- 9. Запись проверки неизменяема
SELECT pg_temp.sig_fail('check_append_only',
  $q$UPDATE pipeline_audit.evidence_signature_checks SET result = 'valid'
     WHERE verification_id = '00000000-0000-0000-0000-00000000d1e2'$q$,
  '55000', 'append-only');

-- 10. Ротацию bundle и отзыв ключа выполняет только SecurityOperator
SET LOCAL ROLE pipeline_controller;
SELECT pg_temp.sig_fail('controller_cannot_rotate_bundle',
  $q$SELECT pipeline_security.rotate_witness_trust_bundle('bundle-v2', 'test', 'ctrl')$q$,
  '42501', 'permission denied');
SELECT pg_temp.sig_fail('controller_cannot_revoke_witness_key',
  $q$SELECT pipeline_security.revoke_witness_key('00000000-0000-0000-0000-00000000b0b1', 'revoked', 'test', 'ctrl')$q$,
  '42501', 'permission denied');
RESET ROLE;

-- 11. Плановая ротация: старые проверки теряют силу, binding не уходит в карантин,
--     появляется в очереди перепроверки; после перепроверки по новому bundle — снова в силе
SET LOCAL ROLE pipeline_incident_responder;
SELECT pipeline_security.rotate_witness_trust_bundle('bundle-v2', 'planned rotation', 'secop-1');
RESET ROLE;
SELECT pg_temp.sig_ok('rotation_voids_old_checks_without_quarantine',
  $q$DO $d$ BEGIN
     IF pipeline_audit.evidence_signature_valid('00000000-0000-0000-0000-00000000d1e1') THEN
       RAISE EXCEPTION 'check against a superseded trust bundle is still valid'; END IF;
     IF (SELECT state FROM pipeline_core.resource_bindings WHERE binding_digest = 'bind-valid') <> 'active' THEN
       RAISE EXCEPTION 'planned rotation must not quarantine'; END IF;
     IF NOT EXISTS (SELECT 1 FROM pipeline_api.bindings_pending_signature_reverification
                     WHERE last_verification_id = '00000000-0000-0000-0000-00000000d1e1') THEN
       RAISE EXCEPTION 'binding missing from re-verification queue'; END IF;
     END $d$$q$);
SET LOCAL ROLE pipeline_controller;
SELECT pg_temp.sig_ok('reverify_under_new_bundle',
  format(:'CHECKB', '00000000-0000-0000-0000-00000000d1e1', 'evidence-s1', 'witness-pub-s1', 'valid', NULL, 'bundle-v2'));
-- 11a. invalid окончателен навсегда: после ротации valid для него не принимается
SELECT pg_temp.sig_fail('invalid_is_permanent_across_rotation',
  format(:'CHECKB', '00000000-0000-0000-0000-00000000d1e2', 'evidence-s2', 'witness-pub-s1', 'valid', NULL, 'bundle-v2'),
  '23514', 'previously failed signature verification');
RESET ROLE;
SELECT pg_temp.sig_ok('reverified_binding_leaves_queue',
  $q$DO $d$ BEGIN
     IF EXISTS (SELECT 1 FROM pipeline_api.bindings_pending_signature_reverification
                 WHERE last_verification_id = '00000000-0000-0000-0000-00000000d1e1') THEN
       RAISE EXCEPTION 're-verified binding still queued'; END IF; END $d$$q$);

-- 12. Отзыв ключа Witness: зависимый active binding атомарно уходит в quarantine
SET LOCAL ROLE pipeline_incident_responder;
SELECT pipeline_security.revoke_witness_key('00000000-0000-0000-0000-00000000b0b1',
  'revoked', 'witness key compromise drill', 'secop-1') AS quarantined \gset
RESET ROLE;
SELECT pg_temp.sig_ok('revocation_quarantines_dependent_bindings',
  format($q$DO $d$ BEGIN
     IF %s < 1 THEN RAISE EXCEPTION 'no bindings quarantined'; END IF;
     IF (SELECT state FROM pipeline_core.resource_bindings WHERE binding_digest = 'bind-valid') <> 'quarantined' THEN
       RAISE EXCEPTION 'dependent binding still active'; END IF;
     IF pipeline_audit.evidence_signature_valid('00000000-0000-0000-0000-00000000d1e1') THEN
       RAISE EXCEPTION 'evidence of a revoked witness key is still valid'; END IF;
     IF NOT EXISTS (SELECT 1 FROM pipeline_security.witness_trust_events WHERE event_kind = 'key_revoked') THEN
       RAISE EXCEPTION 'revocation event not recorded'; END IF;
     END $d$$q$, :'quarantined'));

DO $$
DECLARE v_expected CONSTANT INT := 22; v_got INT;
BEGIN
    SELECT count(*) INTO v_got FROM sig_log;
    IF v_got <> v_expected THEN
        RAISE EXCEPTION 'test plan mismatch: expected %, completed %', v_expected, v_got;
    END IF;
    RAISE NOTICE 'ALL % SIGNATURE-CHECK TESTS PASSED', v_got;
END $$;
