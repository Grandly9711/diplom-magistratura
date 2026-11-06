-- Миграция 2026-09-22: независимый Witness в физической схеме и свежесть по серверному времени.
-- Закрывает пункты R1 (BLOCKER) и R2 (MAJOR) ревью REVIEW-2026-09-22.md.
-- Инварианты: I28, I29, I30 (опосредованно), I14, I21.
--
-- ВНИМАНИЕ. Файл написан против снимка схемы от 2026-09-12. Рабочая версия схемы с тех пор
-- изменилась (процедуры pipeline_api, store_metadata.evidence_max_age_ms и др.). Раздел 1
-- ЗАМЕНЯЕТ тело pipeline_core.validate_active_binding целиком: перед применением сверить с
-- рабочей версией функции и перенести в неё проверки, добавленные после 12 сентября.
-- Разделы 2–5 аддитивны и применимы к любой версии, в которой есть перечисленные таблицы.
--
-- Исполнен 2026-09-28 на PostgreSQL 16.13 против снимка схемы 12.09 (RUN-LOG-2026-09-28.txt).
-- Исправлено при прогоне: nonce теперь из gen_random_uuid() — gen_random_bytes из pgcrypto
-- не виден при фиксированном search_path функции.
--
-- Граница честности. PostgreSQL не проверяет подпись Ed25519. БД гарантирует, что evidence
-- подано ролью pipeline_witness, с действующим ключом Witness, по неиспользованному nonce,
-- в окне challenge и для той попытки и цели, для которых выдан запрос. Криптографическая
-- проверка подписи выполняется Controller перед finalize_attempt и аудитором офлайн по
-- signature_ref. Это та же граница, что установлена для ArtifactAuthorization.

BEGIN;

-- ---------------------------------------------------------------------------
-- 0. Окно свежести. Идемпотентно для версий, где столбец уже есть.
-- ---------------------------------------------------------------------------
ALTER TABLE pipeline_core.store_metadata
    ADD COLUMN IF NOT EXISTS evidence_max_age_ms BIGINT NOT NULL DEFAULT 300000
        CHECK (evidence_max_age_ms > 0);

-- ---------------------------------------------------------------------------
-- 1. R1 — свежесть binding определяется сервером (I29)
-- ---------------------------------------------------------------------------
-- Было: сравнение с NEW.last_verified_at, которое передаёт вызывающий.
-- Стало: срок авторизации сверяется с statement_timestamp(); возраст evidence — с received_at,
-- выставленным сервером; last_verified_at перезаписывается триггером из received_at, так что
-- вызывающий не может на него повлиять. Evidence обязано прийти через Witness.
CREATE OR REPLACE FUNCTION pipeline_core.validate_active_binding()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    v_received_at TIMESTAMPTZ;
    v_max_age_ms  BIGINT;
BEGIN
    IF NEW.state <> 'active' THEN
        RETURN NEW;
    END IF;

    SELECT evidence_max_age_ms INTO v_max_age_ms
    FROM pipeline_core.store_metadata WHERE singleton_id = TRUE;
    IF v_max_age_ms IS NULL THEN
        RAISE EXCEPTION 'store metadata is not initialized' USING ERRCODE = '55000';
    END IF;

    SELECT ve.received_at INTO v_received_at
    FROM pipeline_audit.verification_evidence ve
    JOIN pipeline_security.artifact_authorizations aa
      ON aa.artifact_authorization_id = ve.artifact_authorization_id
    JOIN pipeline_security.trust_state ts ON ts.current_epoch = aa.trust_epoch
    WHERE ve.verification_id = NEW.last_verification_id
      AND ve.verdict = 'matches'
      AND ve.observation_request_id IS NOT NULL          -- только через Witness
      AND ve.resource_id = NEW.resource_id
      AND ve.operation_id = NEW.established_by_operation
      AND ve.artifact_authorization_id = NEW.artifact_authorization_id
      AND ve.target_uid = NEW.uid
      AND ve.target_resource_version = NEW.resource_version
      AND ve.received_at >= statement_timestamp()
                           - make_interval(secs => v_max_age_ms / 1000.0)
      AND aa.verdict = 'allow'
      AND aa.valid_until > statement_timestamp()          -- было: > NEW.last_verified_at
      AND ts.emergency_lockdown = FALSE;

    IF v_received_at IS NULL THEN
        RAISE EXCEPTION 'active binding requires fresh witness evidence and current authorization'
            USING ERRCODE = '23514';
    END IF;

    NEW.last_verified_at := v_received_at;                -- вызывающий не управляет этим полем
    RETURN NEW;
END;
$$;

-- ---------------------------------------------------------------------------
-- 2. R2 — ключи Witness
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pipeline_security.witness_keys (
    witness_key_id UUID PRIMARY KEY,
    public_material_digest TEXT NOT NULL UNIQUE,
    key_ref TEXT NOT NULL,                                -- где лежит открытый ключ; не приватный
    status TEXT NOT NULL CHECK (status IN ('active','suspected','revoked','retired')),
    trust_epoch BIGINT NOT NULL REFERENCES pipeline_security.trust_epochs(trust_epoch),
    not_before TIMESTAMPTZ NOT NULL,
    not_after TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    CHECK (not_after > not_before)
);

-- ---------------------------------------------------------------------------
-- 3. R2 — challenge: запрос на наблюдение
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pipeline_audit.observation_requests (
    observation_request_id UUID PRIMARY KEY,
    attempt_id UUID NOT NULL REFERENCES pipeline_core.effect_attempts(attempt_id),
    resource_id UUID NOT NULL REFERENCES pipeline_core.resource_identities(resource_id),
    nonce TEXT NOT NULL UNIQUE CHECK (length(nonce) >= 32),
    observation_profile TEXT NOT NULL,
    predicate_version TEXT NOT NULL,
    trust_epoch BIGINT NOT NULL REFERENCES pipeline_security.trust_epochs(trust_epoch),
    continuity_epoch BIGINT,                              -- NOT NULL после ввода ContinuityEpoch
    issued_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    state TEXT NOT NULL DEFAULT 'issued' CHECK (state IN ('issued','answered','expired')),
    answered_at TIMESTAMPTZ,
    CHECK (expires_at > issued_at),
    CHECK ((state = 'answered') = (answered_at IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS observation_requests_open
    ON pipeline_audit.observation_requests(attempt_id) WHERE state = 'issued';

-- Выдача запроса: nonce и срок назначает сервер, вызывающий их не передаёт.
CREATE OR REPLACE FUNCTION pipeline_api.issue_observation_request(
    p_observation_request_id UUID,
    p_attempt_id UUID,
    p_resource_id UUID,
    p_observation_profile TEXT,
    p_predicate_version TEXT,
    p_ttl_ms BIGINT
)
RETURNS TABLE (nonce TEXT, expires_at TIMESTAMPTZ)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    v_nonce TEXT;
    v_epoch BIGINT;
    v_exp   TIMESTAMPTZ;
BEGIN
    IF p_ttl_ms IS NULL OR p_ttl_ms <= 0 OR p_ttl_ms > 600000 THEN
        RAISE EXCEPTION 'challenge ttl out of range' USING ERRCODE = '22023';
    END IF;
    SELECT current_epoch INTO v_epoch FROM pipeline_security.trust_state WHERE singleton_id = TRUE;
    -- 244 случайных бита из встроенного CSPRNG (pg_strong_random) без зависимости от pgcrypto:
    -- при фиксированном search_path функция не видела бы gen_random_bytes из схемы public.
    v_nonce := replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '');
    v_exp := statement_timestamp() + make_interval(secs => p_ttl_ms / 1000.0);

    INSERT INTO pipeline_audit.observation_requests(
        observation_request_id, attempt_id, resource_id, nonce, observation_profile,
        predicate_version, trust_epoch, expires_at
    ) VALUES (
        p_observation_request_id, p_attempt_id, p_resource_id, v_nonce, p_observation_profile,
        p_predicate_version, v_epoch, v_exp
    );
    RETURN QUERY SELECT v_nonce, v_exp;
END;
$$;

-- ---------------------------------------------------------------------------
-- 4. R2 — расширение verification_evidence
-- ---------------------------------------------------------------------------
-- Столбец observed_at сохранён для совместимости и трактуется как witness_observed_at
-- для строк, записанных до миграции. Новые строки пишутся только через submit_evidence.
ALTER TABLE pipeline_audit.verification_evidence
    ADD COLUMN IF NOT EXISTS observation_request_id UUID UNIQUE
        REFERENCES pipeline_audit.observation_requests(observation_request_id),
    ADD COLUMN IF NOT EXISTS witness_key_id UUID
        REFERENCES pipeline_security.witness_keys(witness_key_id),
    ADD COLUMN IF NOT EXISTS nonce TEXT UNIQUE,
    ADD COLUMN IF NOT EXISTS witness_signature_digest TEXT UNIQUE,
    ADD COLUMN IF NOT EXISTS signature_ref TEXT,
    ADD COLUMN IF NOT EXISTS signed_content_digest TEXT,
    ADD COLUMN IF NOT EXISTS predicate_version TEXT,
    ADD COLUMN IF NOT EXISTS desired_state_status TEXT
        CHECK (desired_state_status IN ('verified','not_verified','conflict','unavailable')),
    ADD COLUMN IF NOT EXISTS effect_history_status TEXT
        CHECK (effect_history_status IN ('observed','no_effect_proven','unknown')),
    ADD COLUMN IF NOT EXISTS resource_presence TEXT
        CHECK (resource_presence IN ('present','absent','unknown','not_applicable')),
    ADD COLUMN IF NOT EXISTS witness_observed_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS received_at TIMESTAMPTZ;

-- Evidence, пришедшее через Witness, обязано иметь полный набор полей.
ALTER TABLE pipeline_audit.verification_evidence
    DROP CONSTRAINT IF EXISTS witness_evidence_complete;
ALTER TABLE pipeline_audit.verification_evidence
    ADD CONSTRAINT witness_evidence_complete CHECK (
        observation_request_id IS NULL OR (
            witness_key_id IS NOT NULL AND nonce IS NOT NULL
            AND witness_signature_digest IS NOT NULL AND signature_ref IS NOT NULL
            AND signed_content_digest IS NOT NULL AND predicate_version IS NOT NULL
            AND desired_state_status IS NOT NULL AND effect_history_status IS NOT NULL
            AND resource_presence IS NOT NULL AND received_at IS NOT NULL
        )
    );

-- received_at ставит только сервер: любое переданное значение перезаписывается.
CREATE OR REPLACE FUNCTION pipeline_audit.stamp_evidence_received_at()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    NEW.received_at := statement_timestamp();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS verification_evidence_received_at ON pipeline_audit.verification_evidence;
CREATE TRIGGER verification_evidence_received_at
    BEFORE INSERT ON pipeline_audit.verification_evidence
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.stamp_evidence_received_at();

DROP TRIGGER IF EXISTS verification_evidence_append_only ON pipeline_audit.verification_evidence;
CREATE TRIGGER verification_evidence_append_only
    BEFORE UPDATE OR DELETE ON pipeline_audit.verification_evidence
    FOR EACH ROW EXECUTE FUNCTION pipeline_audit.reject_append_only_change();

-- ---------------------------------------------------------------------------
-- 5. R2 — приём evidence (I28, I29)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION pipeline_api.submit_evidence(
    p_verification_id UUID,
    p_observation_request_id UUID,
    p_witness_key_id UUID,
    p_nonce TEXT,
    p_operation_id UUID,
    p_attempt_id UUID,
    p_resource_id UUID,
    p_artifact_authorization_id UUID,
    p_verdict TEXT,
    p_desired_state_status TEXT,
    p_effect_history_status TEXT,
    p_resource_presence TEXT,
    p_predicate_version TEXT,
    p_expected_digest TEXT,
    p_actual_digest TEXT,
    p_target_uid TEXT,
    p_target_resource_version TEXT,
    p_evidence_id UUID,
    p_signed_content_digest TEXT,
    p_witness_signature_digest TEXT,
    p_signature_ref TEXT,
    p_witness_observed_at TIMESTAMPTZ
)
RETURNS TIMESTAMPTZ
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pipeline_core, pipeline_audit, pipeline_security
AS $$
DECLARE
    r RECORD;
    v_now TIMESTAMPTZ := statement_timestamp();
BEGIN
    -- ключ Witness действует в текущем trust epoch
    PERFORM 1 FROM pipeline_security.witness_keys wk
    JOIN pipeline_security.trust_state ts ON ts.singleton_id = TRUE
    WHERE wk.witness_key_id = p_witness_key_id
      AND wk.status = 'active'
      AND wk.trust_epoch = ts.current_epoch
      AND v_now BETWEEN wk.not_before AND wk.not_after
      AND ts.emergency_lockdown = FALSE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'witness key unknown, inactive or from a previous trust epoch'
            USING ERRCODE = '23514';
    END IF;

    -- запрос существует, не отвечен, адресован этой попытке и цели; блокировка на время проверки
    SELECT * INTO r FROM pipeline_audit.observation_requests
    WHERE observation_request_id = p_observation_request_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'observation request not found' USING ERRCODE = '23503';
    END IF;
    IF r.state <> 'issued' THEN
        RAISE EXCEPTION 'observation request already answered or expired' USING ERRCODE = '23514';
    END IF;
    IF r.nonce <> p_nonce THEN
        RAISE EXCEPTION 'nonce does not match observation request' USING ERRCODE = '23514';
    END IF;
    IF v_now >= r.expires_at THEN
        UPDATE pipeline_audit.observation_requests SET state = 'expired'
        WHERE observation_request_id = p_observation_request_id;
        RAISE EXCEPTION 'challenge window expired' USING ERRCODE = '23514';
    END IF;
    IF r.attempt_id <> p_attempt_id OR r.resource_id <> p_resource_id THEN
        RAISE EXCEPTION 'evidence bound to a different attempt or target' USING ERRCODE = '23514';
    END IF;
    IF r.predicate_version <> p_predicate_version THEN
        RAISE EXCEPTION 'predicate version mismatch' USING ERRCODE = '23514';
    END IF;

    -- подпись должна покрывать заявленный content digest объекта доказательства
    PERFORM 1 FROM pipeline_audit.evidence_objects eo
    WHERE eo.evidence_id = p_evidence_id AND eo.content_digest = p_signed_content_digest;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'signed content digest does not match evidence object' USING ERRCODE = '23514';
    END IF;

    -- попытка принадлежит операции
    PERFORM 1 FROM pipeline_core.effect_attempts a
    JOIN pipeline_core.effects e ON e.effect_id = a.effect_id
    WHERE a.attempt_id = p_attempt_id AND e.operation_id = p_operation_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'attempt does not belong to operation' USING ERRCODE = '23514';
    END IF;

    INSERT INTO pipeline_audit.verification_evidence(
        verification_id, operation_id, resource_id, artifact_authorization_id, verdict,
        expected_digest, actual_digest, target_uid, target_resource_version, evidence_id,
        observed_at, observation_request_id, witness_key_id, nonce, witness_signature_digest,
        signature_ref, signed_content_digest, predicate_version, desired_state_status,
        effect_history_status, resource_presence, witness_observed_at
    ) VALUES (
        p_verification_id, p_operation_id, p_resource_id, p_artifact_authorization_id, p_verdict,
        p_expected_digest, p_actual_digest, p_target_uid, p_target_resource_version, p_evidence_id,
        p_witness_observed_at, p_observation_request_id, p_witness_key_id, p_nonce,
        p_witness_signature_digest, p_signature_ref, p_signed_content_digest, p_predicate_version,
        p_desired_state_status, p_effect_history_status, p_resource_presence, p_witness_observed_at
    );

    UPDATE pipeline_audit.observation_requests
    SET state = 'answered', answered_at = v_now
    WHERE observation_request_id = p_observation_request_id;

    RETURN v_now;                                        -- received_at, выставленное сервером
END;
$$;

COMMIT;

-- ---------------------------------------------------------------------------
-- 6. Роли и права. Перенести в postgres-role-bootstrap.sql.
-- ---------------------------------------------------------------------------
-- DO $$ BEGIN
--   IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipeline_witness') THEN
--     CREATE ROLE pipeline_witness NOLOGIN;
--   END IF;
-- END $$;
--
-- REVOKE ALL ON FUNCTION pipeline_api.submit_evidence(...) FROM PUBLIC;
-- REVOKE ALL ON FUNCTION pipeline_api.issue_observation_request(...) FROM PUBLIC;
-- GRANT EXECUTE ON FUNCTION pipeline_api.submit_evidence(...) TO pipeline_witness;
-- GRANT EXECUTE ON FUNCTION pipeline_api.issue_observation_request(...) TO pipeline_controller;
--
-- Прямую вставку отозвать у всех runtime-ролей:
-- REVOKE INSERT, UPDATE, DELETE ON pipeline_audit.verification_evidence
--     FROM pipeline_writer, pipeline_controller, pipeline_executor;
-- REVOKE INSERT, UPDATE, DELETE ON pipeline_audit.observation_requests
--     FROM pipeline_writer, pipeline_controller, pipeline_executor, pipeline_witness;
-- REVOKE INSERT, UPDATE, DELETE ON pipeline_security.witness_keys
--     FROM pipeline_writer, pipeline_controller, pipeline_executor, pipeline_witness;
--
-- pipeline_witness не получает прав ни на одну таблицу напрямую.
-- Сигнатуры функций в GRANT указать полностью по фактическому определению.
