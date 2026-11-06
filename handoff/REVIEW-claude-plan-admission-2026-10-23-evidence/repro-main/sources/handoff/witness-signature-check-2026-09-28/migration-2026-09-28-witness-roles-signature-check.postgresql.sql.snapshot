-- Миграция 2026-09-28: роли Witness-контура и обязательная запись проверки подписи evidence.
-- Применяется после migration-2026-09-22-witness-freshness.postgresql.sql.
-- Решение владельца 2026-09-28 (вариант 1): PostgreSQL не проверяет Ed25519 сам. Controller
-- проверяет подпись Witness и фиксирует результат через pipeline_api; БД не допускает
-- активный ResourceBinding (а в DDL v2 — и finalize_attempt) без записи с result = 'valid'
-- для того же evidence и того же подписанного digest.
-- Инварианты: I28, I29, I22; предлагаемый I31 (см. конец файла).
-- Ревизия 2 (28.09, по ревью WITNESS-PRODUCTION-ASSURANCE-REVIEW): unverifiable не сжигает
-- evidence; отзыв ключа Witness переводит зависимые bindings в quarantine; ротация bundle
-- требует перепроверки без карантина.
--
-- Граница доверия. Запись о проверке делает Controller, поэтому гарантия опирается на
-- корректность Controller, который в модели A′ доверенный. Выигрыш — в другом: утечка
-- учётной записи pipeline_witness или ошибка кода, минующего проверку, больше не приводят
-- к активному binding на evidence с непроверенной подписью.
--
-- Разделение остальных прав pipeline_writer на controller/executor (37 таблиц) — отдельная
-- задача DDL v2. Здесь роли получают права только на объекты Witness-контура.

BEGIN;

-- ---------------------------------------------------------------------------
-- 1. Роли
-- ---------------------------------------------------------------------------
DO $$
DECLARE r TEXT;
BEGIN
    FOREACH r IN ARRAY ARRAY['pipeline_controller','pipeline_executor','pipeline_witness'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN', r);
        END IF;
    END LOOP;
END $$;

-- ---------------------------------------------------------------------------
-- 1a. Закреплённый набор ключей Witness (trust bundle)
-- ---------------------------------------------------------------------------
-- Открытые ключи Witness, которыми проверяют подпись Controller и Executor, берутся из
-- подписанного trust bundle вне БД (конфигурация/KMS), а не из таблицы witness_keys.
-- БД хранит только digest действующего bundle; его меняет SecurityOperator/migrator.
-- Проверка, выполненная против другого набора ключей, не может получить result = 'valid'.
ALTER TABLE pipeline_core.store_metadata
    ADD COLUMN IF NOT EXISTS witness_trust_bundle_digest TEXT;

-- ---------------------------------------------------------------------------
-- 2. Запись проверки подписи
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pipeline_audit.evidence_signature_checks (
    check_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    verification_id UUID NOT NULL
        REFERENCES pipeline_audit.verification_evidence(verification_id),
    witness_key_id UUID NOT NULL REFERENCES pipeline_security.witness_keys(witness_key_id),
    signature_suite TEXT NOT NULL,                 -- например 'ed25519/dsse-v1'
    canonicalization_version TEXT NOT NULL,
    checked_content_digest TEXT NOT NULL,          -- digest, над которым проверена подпись
    checked_key_material_digest TEXT NOT NULL,     -- отпечаток ключа, которым проверяли
    result TEXT NOT NULL CHECK (result IN ('valid','invalid','unverifiable')),
    failure_reason TEXT,
    verifier_build_digest TEXT NOT NULL,           -- сборка Controller, выполнившая проверку
    trust_bundle_digest TEXT NOT NULL,             -- набор ключей, против которого проверяли
    trust_epoch BIGINT NOT NULL REFERENCES pipeline_security.trust_epochs(trust_epoch),
    checked_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    CHECK ((result = 'valid') = (failure_reason IS NULL))
);

-- Проверок одного evidence может быть несколько (append-only история):
--   unverifiable — временная невозможность проверить (bundle недоступен, ключа нет в bundle),
--                  допускает повторную проверку, не сжигает evidence;
--   valid/invalid — окончательный результат для данного trust bundle;
--   invalid       — окончателен навсегда: та же подпись над теми же байтами тем же ключом
--                  не может стать верной, расхождение означает ошибку verifier или атаку.
-- После смены bundle допустима новая проверка valid (плановая ротация без карантина).
CREATE UNIQUE INDEX IF NOT EXISTS evidence_signature_checks_final_per_bundle
    ON pipeline_audit.evidence_signature_checks(verification_id, trust_bundle_digest)
    WHERE result IN ('valid','invalid');
CREATE INDEX IF NOT EXISTS evidence_signature_checks_by_verification
    ON pipeline_audit.evidence_signature_checks(verification_id);

DROP TRIGGER IF EXISTS evidence_signature_checks_append_only
    ON pipeline_audit.evidence_signature_checks;
CREATE TRIGGER evidence_signature_checks_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.evidence_signature_checks
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();

-- checked_at ставит только сервер.
CREATE OR REPLACE FUNCTION pipeline_audit.stamp_signature_checked_at()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    NEW.checked_at := statement_timestamp();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS evidence_signature_checks_checked_at
    ON pipeline_audit.evidence_signature_checks;
CREATE TRIGGER evidence_signature_checks_checked_at
    BEFORE INSERT ON pipeline_audit.evidence_signature_checks
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.stamp_signature_checked_at();

-- ---------------------------------------------------------------------------
-- 3. Процедура фиксации результата (только pipeline_controller)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION pipeline_api.record_evidence_signature_check(
    p_verification_id UUID,
    p_signature_suite TEXT,
    p_canonicalization_version TEXT,
    p_checked_content_digest TEXT,
    p_checked_key_material_digest TEXT,
    p_result TEXT,
    p_failure_reason TEXT,
    p_verifier_build_digest TEXT,
    p_trust_bundle_digest TEXT
) RETURNS TIMESTAMPTZ
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    ve RECORD;
    wk RECORD;
    v_epoch BIGINT;
    v_bundle TEXT;
    v_checked_at TIMESTAMPTZ;
BEGIN
    SELECT verification_id, witness_key_id, signed_content_digest
      INTO ve
      FROM pipeline_audit.verification_evidence
     WHERE verification_id = p_verification_id
       FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'verification evidence not found' USING ERRCODE = '23503';
    END IF;
    IF ve.witness_key_id IS NULL THEN
        RAISE EXCEPTION 'evidence was not submitted by a witness' USING ERRCODE = '23514';
    END IF;
    IF p_checked_content_digest IS DISTINCT FROM ve.signed_content_digest THEN
        RAISE EXCEPTION 'checked digest differs from signed content digest'
            USING ERRCODE = '23514';
    END IF;

    SELECT witness_key_id, public_material_digest, status, trust_epoch, not_before, not_after
      INTO wk
      FROM pipeline_security.witness_keys
     WHERE witness_key_id = ve.witness_key_id
       FOR SHARE;
    IF p_checked_key_material_digest IS DISTINCT FROM wk.public_material_digest THEN
        RAISE EXCEPTION 'signature checked with a key other than the registered witness key'
            USING ERRCODE = '23514';
    END IF;

    SELECT current_epoch INTO v_epoch FROM pipeline_security.trust_state;
    SELECT witness_trust_bundle_digest INTO v_bundle
      FROM pipeline_core.store_metadata WHERE singleton_id = TRUE;

    IF p_result = 'valid' AND (v_bundle IS NULL OR p_trust_bundle_digest IS DISTINCT FROM v_bundle) THEN
        RAISE EXCEPTION 'signature was not checked against the pinned witness trust bundle'
            USING ERRCODE = '23514';
    END IF;

    -- «valid» допустим только для ключа, действующего сейчас и в текущем trust epoch.
    -- «invalid» и «unverifiable» записываются всегда: это след инцидента, а не разрешение.
    IF p_result = 'valid' AND NOT (
           wk.status = 'active' AND wk.trust_epoch = v_epoch
           AND statement_timestamp() >= wk.not_before
           AND statement_timestamp() < wk.not_after) THEN
        RAISE EXCEPTION 'witness key is not active in the current trust epoch'
            USING ERRCODE = '23514';
    END IF;

    IF EXISTS (SELECT 1 FROM pipeline_audit.evidence_signature_checks
               WHERE verification_id = p_verification_id
                 AND trust_bundle_digest = p_trust_bundle_digest
                 AND result IN ('valid','invalid')) THEN
        RAISE EXCEPTION 'signature check already final for this trust bundle'
            USING ERRCODE = '23505';
    END IF;
    IF p_result = 'valid' AND EXISTS (
           SELECT 1 FROM pipeline_audit.evidence_signature_checks
            WHERE verification_id = p_verification_id AND result = 'invalid') THEN
        RAISE EXCEPTION 'evidence previously failed signature verification'
            USING ERRCODE = '23514';
    END IF;

    INSERT INTO pipeline_audit.evidence_signature_checks(
        verification_id, witness_key_id, signature_suite, canonicalization_version,
        checked_content_digest, checked_key_material_digest, result, failure_reason,
        verifier_build_digest, trust_bundle_digest, trust_epoch)
    VALUES (
        p_verification_id, ve.witness_key_id, p_signature_suite, p_canonicalization_version,
        p_checked_content_digest, p_checked_key_material_digest, p_result, p_failure_reason,
        p_verifier_build_digest, p_trust_bundle_digest, v_epoch)
    RETURNING checked_at INTO v_checked_at;

    RETURN v_checked_at;
END;
$$;

-- ---------------------------------------------------------------------------
-- 4. Общий предикат для binding и будущего finalize_attempt
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION pipeline_audit.evidence_signature_valid(p_verification_id UUID)
RETURNS BOOLEAN
LANGUAGE sql STABLE
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
    SELECT EXISTS (
        SELECT 1
          FROM pipeline_audit.evidence_signature_checks c
          JOIN pipeline_audit.verification_evidence ve USING (verification_id)
          JOIN pipeline_security.witness_keys wk ON wk.witness_key_id = c.witness_key_id
          JOIN pipeline_security.trust_state ts ON TRUE
          JOIN pipeline_core.store_metadata sm ON sm.singleton_id
         WHERE c.verification_id = p_verification_id
           AND c.result = 'valid'
           AND c.trust_bundle_digest = sm.witness_trust_bundle_digest  -- смена bundle снимает силу
           AND c.checked_content_digest = ve.signed_content_digest
           AND wk.status = 'active'              -- ключ, отозванный после проверки,
           AND wk.trust_epoch = ts.current_epoch -- снимает силу с его evidence
    )
    AND NOT EXISTS (
        SELECT 1 FROM pipeline_audit.evidence_signature_checks bad
         WHERE bad.verification_id = p_verification_id AND bad.result = 'invalid'
    );
$$;

CREATE OR REPLACE FUNCTION pipeline_core.require_signature_checked_evidence()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pipeline_core, pipeline_audit
AS $$
BEGIN
    IF NEW.state = 'active'
       AND NOT pipeline_audit.evidence_signature_valid(NEW.last_verification_id) THEN
        RAISE EXCEPTION 'active binding requires evidence with a recorded valid witness signature'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS resource_bindings_require_signature_check
    ON pipeline_core.resource_bindings;
CREATE TRIGGER resource_bindings_require_signature_check
    BEFORE INSERT OR UPDATE ON pipeline_core.resource_bindings
    FOR EACH ROW EXECUTE FUNCTION pipeline_core.require_signature_checked_evidence();

-- ---------------------------------------------------------------------------
-- 4a. Управление доверием к Witness: отзыв ключа и ротация bundle
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pipeline_security.witness_trust_events (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_kind TEXT NOT NULL CHECK (event_kind IN ('key_suspected','key_revoked','bundle_rotated')),
    witness_key_id UUID REFERENCES pipeline_security.witness_keys(witness_key_id),
    previous_bundle_digest TEXT,
    new_bundle_digest TEXT,
    quarantined_bindings INTEGER NOT NULL DEFAULT 0 CHECK (quarantined_bindings >= 0),
    reason TEXT NOT NULL,
    actor_ref TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    CHECK ((event_kind = 'bundle_rotated') = (witness_key_id IS NULL)),
    CHECK (event_kind <> 'bundle_rotated' OR new_bundle_digest IS NOT NULL)
);
DROP TRIGGER IF EXISTS witness_trust_events_append_only ON pipeline_security.witness_trust_events;
CREATE TRIGGER witness_trust_events_append_only
    BEFORE UPDATE OR DELETE ON pipeline_security.witness_trust_events
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();

-- Отзыв (или подозрение) ключа Witness — инцидент: все active bindings, опирающиеся на
-- evidence этого ключа, атомарно уходят в quarantine. Автоудаления workload нет (I22).
CREATE OR REPLACE FUNCTION pipeline_security.revoke_witness_key(
    p_witness_key_id UUID,
    p_new_status TEXT,
    p_reason TEXT,
    p_actor_ref TEXT
) RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    v_count INTEGER;
BEGIN
    IF p_new_status NOT IN ('suspected','revoked') THEN
        RAISE EXCEPTION 'witness key status must be suspected or revoked' USING ERRCODE = '22023';
    END IF;
    UPDATE pipeline_security.witness_keys SET status = p_new_status
     WHERE witness_key_id = p_witness_key_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'witness key not found' USING ERRCODE = '23503';
    END IF;

    UPDATE pipeline_core.resource_bindings rb
       SET state = 'quarantined',
           state_version = state_version + 1,
           updated_at = clock_timestamp()
     WHERE rb.state = 'active'
       AND EXISTS (SELECT 1 FROM pipeline_audit.verification_evidence ve
                    WHERE ve.verification_id = rb.last_verification_id
                      AND ve.witness_key_id = p_witness_key_id);
    GET DIAGNOSTICS v_count = ROW_COUNT;

    INSERT INTO pipeline_security.witness_trust_events(
        event_kind, witness_key_id, quarantined_bindings, reason, actor_ref)
    VALUES (CASE p_new_status WHEN 'revoked' THEN 'key_revoked' ELSE 'key_suspected' END,
            p_witness_key_id, v_count, p_reason, p_actor_ref);
    RETURN v_count;
END;
$$;

-- Плановая ротация bundle не является инцидентом и не отправляет bindings в карантин:
-- старые проверки перестают действовать, Controller перепроверяет evidence по новому bundle
-- (новая запись valid), до этого Executor PEP не выполняет мутаций по таким bindings.
-- Если ключ исключён из bundle из-за компрометации — сначала revoke_witness_key.
CREATE OR REPLACE FUNCTION pipeline_security.rotate_witness_trust_bundle(
    p_new_bundle_digest TEXT,
    p_reason TEXT,
    p_actor_ref TEXT
) RETURNS TEXT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_security
AS $$
DECLARE
    v_old TEXT;
BEGIN
    IF p_new_bundle_digest IS NULL OR length(p_new_bundle_digest) = 0 THEN
        RAISE EXCEPTION 'bundle digest required' USING ERRCODE = '22023';
    END IF;
    SELECT witness_trust_bundle_digest INTO v_old
      FROM pipeline_core.store_metadata WHERE singleton_id FOR UPDATE;
    IF v_old IS NOT DISTINCT FROM p_new_bundle_digest THEN
        RAISE EXCEPTION 'bundle digest unchanged' USING ERRCODE = '22023';
    END IF;
    UPDATE pipeline_core.store_metadata SET witness_trust_bundle_digest = p_new_bundle_digest
     WHERE singleton_id;
    INSERT INTO pipeline_security.witness_trust_events(
        event_kind, previous_bundle_digest, new_bundle_digest, reason, actor_ref)
    VALUES ('bundle_rotated', v_old, p_new_bundle_digest, p_reason, p_actor_ref);
    RETURN v_old;
END;
$$;

-- Очередь перепроверки для Controller и стоп-лист для Executor PEP.
CREATE OR REPLACE VIEW pipeline_api.bindings_pending_signature_reverification AS
SELECT rb.binding_id, rb.resource_id, rb.last_verification_id, ve.witness_key_id
  FROM pipeline_core.resource_bindings rb
  JOIN pipeline_audit.verification_evidence ve ON ve.verification_id = rb.last_verification_id
 WHERE rb.state = 'active'
   AND NOT pipeline_audit.evidence_signature_valid(rb.last_verification_id);

-- ---------------------------------------------------------------------------
-- 5. Права Witness-контура (перенос закомментированного раздела 6 миграции 22.09)
-- ---------------------------------------------------------------------------
ALTER TABLE pipeline_audit.evidence_signature_checks OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_api.record_evidence_signature_check(
    UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT) OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_audit.evidence_signature_valid(UUID) OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_core.require_signature_checked_evidence() OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_audit.stamp_signature_checked_at() OWNER TO pipeline_owner;
ALTER TABLE pipeline_security.witness_keys OWNER TO pipeline_owner;
ALTER TABLE pipeline_audit.observation_requests OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_api.submit_evidence(
    UUID, UUID, UUID, TEXT, UUID, UUID, UUID, UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT,
    TEXT, TEXT, UUID, TEXT, TEXT, TEXT, TIMESTAMPTZ) OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_api.issue_observation_request(UUID, UUID, UUID, TEXT, TEXT, BIGINT)
    OWNER TO pipeline_owner;

REVOKE ALL ON FUNCTION pipeline_api.submit_evidence(
    UUID, UUID, UUID, TEXT, UUID, UUID, UUID, UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT,
    TEXT, TEXT, UUID, TEXT, TEXT, TEXT, TIMESTAMPTZ) FROM PUBLIC;
REVOKE ALL ON FUNCTION pipeline_api.issue_observation_request(UUID, UUID, UUID, TEXT, TEXT, BIGINT)
    FROM PUBLIC;
REVOKE ALL ON FUNCTION pipeline_api.record_evidence_signature_check(
    UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT) FROM PUBLIC;

GRANT USAGE ON SCHEMA pipeline_api TO pipeline_controller, pipeline_witness;
GRANT EXECUTE ON FUNCTION pipeline_api.submit_evidence(
    UUID, UUID, UUID, TEXT, UUID, UUID, UUID, UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT,
    TEXT, TEXT, UUID, TEXT, TEXT, TEXT, TIMESTAMPTZ) TO pipeline_witness;
GRANT EXECUTE ON FUNCTION pipeline_api.issue_observation_request(UUID, UUID, UUID, TEXT, TEXT, BIGINT)
    TO pipeline_controller;
GRANT EXECUTE ON FUNCTION pipeline_api.record_evidence_signature_check(
    UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT) TO pipeline_controller;

-- Прямая запись в объекты Witness-контура закрыта для всех runtime-ролей.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON
    pipeline_audit.verification_evidence,
    pipeline_audit.observation_requests,
    pipeline_audit.evidence_signature_checks,
    pipeline_security.witness_keys
FROM pipeline_writer, pipeline_controller, pipeline_executor, pipeline_witness;

-- Чтение для аудитора и read-only ролей.
GRANT SELECT ON pipeline_audit.evidence_signature_checks,
                pipeline_audit.observation_requests,
                pipeline_security.witness_keys
    TO pipeline_auditor, pipeline_backup;

-- Отзыв ключей и ротация bundle — только SecurityOperator (pipeline_incident_responder).
ALTER TABLE pipeline_security.witness_trust_events OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_security.revoke_witness_key(UUID, TEXT, TEXT, TEXT) OWNER TO pipeline_owner;
ALTER FUNCTION pipeline_security.rotate_witness_trust_bundle(TEXT, TEXT, TEXT) OWNER TO pipeline_owner;
ALTER VIEW pipeline_api.bindings_pending_signature_reverification OWNER TO pipeline_owner;
REVOKE ALL ON FUNCTION pipeline_security.revoke_witness_key(UUID, TEXT, TEXT, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION pipeline_security.rotate_witness_trust_bundle(TEXT, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION pipeline_security.revoke_witness_key(UUID, TEXT, TEXT, TEXT)
    TO pipeline_incident_responder;
GRANT EXECUTE ON FUNCTION pipeline_security.rotate_witness_trust_bundle(TEXT, TEXT, TEXT)
    TO pipeline_incident_responder;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON pipeline_security.witness_trust_events
    FROM pipeline_writer, pipeline_controller, pipeline_executor, pipeline_witness;
GRANT SELECT ON pipeline_security.witness_trust_events TO pipeline_auditor, pipeline_backup;
GRANT SELECT ON pipeline_api.bindings_pending_signature_reverification
    TO pipeline_controller, pipeline_executor, pipeline_auditor;
-- Регистрация новых ключей Witness — миграцией/владельцем, процедура в эту миграцию не входит.

COMMIT;

-- ---------------------------------------------------------------------------
-- Предлагаемый инвариант (номер назначает владелец; I25–I27 не использовать)
-- Проверка «в точке использования» (вне SQL, обязательна для Go-кода):
--   Executor PEP перед любой мутацией, опирающейся на ResourceBinding, повторно проверяет
--   подпись Witness над evidence этого binding ключом из закреплённого trust bundle.
--   Несовпадение — отказ до dispatch и security incident. Так подделанная строка
--   evidence_signature_checks (утечка учётной записи Controller) не приводит к мутации.
-- I31. Evidence участвует в активном ResourceBinding и в terminalization только при наличии
--      записи проверки подписи с result = 'valid' над тем же signed_content_digest ключом,
--      действующим в текущем trust epoch. Отзыв ключа Witness снимает силу с его evidence.
--
-- Требование к DDL v2: finalize_attempt(verification_id) обязан вызывать
-- pipeline_audit.evidence_signature_valid(verification_id); при result = 'invalid'
-- попытка остаётся INDETERMINATE, событие фиксируется как security incident.
-- ---------------------------------------------------------------------------
