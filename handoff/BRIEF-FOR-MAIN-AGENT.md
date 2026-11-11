# Задание основному агенту: проверка подписи evidence и оставшиеся работы

**Уточнение 29.09.2026:** рабочая v1 от 13.09 и прежняя Git-история безвозвратно утрачены;
`diplom.zip` — последний сохранившийся архив кода. Исходный пункт 3.1 ниже о «слиянии с v1»
устарел: сначала выполнить текущий [`AGENT-KICKOFF.md`](ARCHIVE.md#agent-kickoff.md) (`03-AGENT-KICKOFF.md` в общем пакете:
красный тест → M0.2 → новый зелёный Git baseline),
потом **создать новую базовую схему** по сохранившемуся снимку 12.09 и контрактам с новыми тестами.
Точные проверки утраченной v1 нельзя восстановить сравнением файлов. Архитектурные решения ниже
сохраняются как целевые требования, а не как уже реализованные функции.

**Решение владельца 29.09 о промышленном пути:** `ADR-2026-09-29-GITOPS-SCALE.md` имеет
приоритет над старыми пометками `FUTURE/OUT` для Argo CD, CRD и горизонтального scale.
После M0.2 и baseline спроектировать `SecureWorkload`/status, единственного writer полей
Deployment, release authorization, prune/finalizer и scope keys/epoch/CAS **до** новой
базовой SQL-схемы. Дипломный one-worker профиль — параметр развёртывания. Для заявления
production-ready проверить двух Controller/worker replicas, несколько workloads,
failover после возможной отправки effect, upgrades/restore и нагрузку. Это новая цель,
а не описание готового Go или SQL. Flux и multi-cluster требуют отдельной приёмки.

**Уточнение результата и терминов 29.09:** применить
`ADR-2026-09-29-ATTESTATION-INTEROP.md` перед задачами 10–11: in-toto
Statement/v1 + DSSE для внешней аттестации; отдельный `predicateType` и схема,
неизменный payload для retry KMS, negative tests на subject/target/attempt/request.
В новом Go-коде независимый наблюдатель называется `ObservationWitness`;
исторические SQL `witness_*` не переименовывать механически. Ни обычная подпись
коммита Argo, ни tracking-метка не дают principal без release authorization.

Дата: 2026-09-28. Контекст: `AGENT-ONBOARDING-PROMPT.md`, `DELTA-BRIEF-FOR-SECOND-AGENT.md`,
`pipeline-tool-A-prime-synchronized-2026-09-28.md` (отчёт второго агента, исправленный).
Разметка: `[П]` — проверено прогоном или чтением файла, `[В]` — вывод, `[О]` — оценка.

## 1. Решение владельца (записать в ADR и AGENT-CONTEXT.md)

**Проверка подписи Witness: многоуровневая, в точке использования, против закреплённых ключей.**
Выбрана как наиболее близкая к промышленной практике: так проверяют подписи Sigstore
policy-controller, Kyverno и TUF-клиенты. Подпись проверяется там, где принимается решение, по
корню доверия, который не лежит в том же хранилище, что проверяемые данные.

1. **Корень доверия вне БД.** Открытые ключи Witness поставляются подписанным trust bundle
   (конфигурация или KMS). В `store_metadata.witness_trust_bundle_digest` хранится только его digest.
   Таблица `witness_keys` — зеркало для связей и отзыва, а не источник ключей.
2. **Controller** проверяет подпись и фиксирует результат через
   `pipeline_api.record_evidence_signature_check`. `valid` принимается, только если проверка шла
   против закреплённого bundle.
3. **БД** не допускает активный `ResourceBinding` (а в DDL v2 — и Witness-зависимый `succeeded` или наблюдённый `reconciled_absent`) без записи
   `valid` над тем же `signed_content_digest` действующим ключом текущего trust epoch и текущего bundle.
   Отзыв ключа или смена bundle снимают силу со старых проверок.
4. **Executor PEP** перед любой мутацией, опирающейся на binding, **заново** проверяет подпись
   Witness над evidence этого binding ключом из закреплённого bundle. Несовпадение — отказ до
   dispatch и security incident. Поэтому даже подделанная через утечку учётной записи Controller
   строка проверки не приводит к изменению чужого объекта.
5. **Аудитор** проверяет подписи офлайн по `signature_ref` и опубликованным тестовым векторам
   канонизации.

Отклонено: проверка Ed25519 внутри PostgreSQL. В pgcrypto Ed25519 нет. pgsodium Supabase
пометил как pending deprecation. pg_ed25519 и plpython3u — нишевое или небезопасное расширение
поверхности атаки. В управляемых PostgreSQL их часто нельзя установить, то есть такой вариант
ломает переносимость.

Неустранимая граница: полный захват процесса Controller вместе с его ключами вне модели.
Смягчение — Executor и аудитор проверяют независимо, по закреплённым ключам.

Работоспособность: проверка Ed25519 стоит микросекунды. Отказ проверки переводит только эту
попытку в `INDETERMINATE` или `ATTENTION_REQUIRED`, система продолжает работать. Главный
эксплуатационный риск — расхождение канонизации между Witness, Controller и Executor. Его
закрывает одна общая библиотека канонизации и golden test vectors в `check`.

Принятый инвариант I31 (ADR-2026-09-28-outcome-trust; I25–I27 не использовать):
создание активного binding и `SUCCEEDED` требуют подписи Witness над evidence этой попытки и цели;
следующая мутация по binding требует повторной проверки подписи evidence привязки по актуальному
закреплённому bundle. При отзыве ключа binding уходит в карантин, при плановой ротации
остаётся в БД, но недоступен для мутаций до перепроверки.

## 2. Что уже сделано и проверено

[П] Прогон на PostgreSQL 16.13 против снимка схемы **от 12.09** (не рабочей v1 от 13.09).
Воспроизведение — `run-all-strict.sh` (подготовлен вторым агентом: без подавления ошибок, только
одноразовая БД `a_prime_test_*`, мутант засчитывается лишь по ожидаемой причине), затем
`run-mutants.sh`. Логи — `RUN-LOG-strict.txt`, `MUTANT-LOG-strict.txt`, `MUTANTS-LOG.txt`.
Прежний `run-all.sh` удалён: `grep ... || true` мог скрыть ошибку применения миграции.

| Файл | Результат |
|---|---|
| `migration-2026-09-22-witness-freshness` | применяется; впервые исполнена |
| `migration-2026-09-28-witness-roles-signature-check`, ревизия 2 | роли controller/executor/witness для Witness-контура; история `evidence_signature_checks` (`unverifiable` можно повторить, `valid`/`invalid` окончательны для bundle, `invalid` — навсегда); закреплённый digest trust bundle; предикат `evidence_signature_valid`; триггер на binding; `revoke_witness_key` с атомарным карантином; `rotate_witness_trust_bundle` без карантина и очередь `bindings_pending_signature_reverification`; журнал `witness_trust_events`; гранты |
| `test-2026-09-22-witness-freshness` | 11/11, добавлен тест истёкшего challenge |
| `test-2026-09-28-signature-check` | 22/22 |
| Мутанты | убиты все три: без binding-gate, без карантина при отзыве, без окончательности `invalid` |

Найдено и исправлено при прогоне:
- `gen_random_bytes` (pgcrypto) не виден при фиксированном `search_path` функции → nonce из
  `gen_random_uuid()`; зависимость от pgcrypto снята.
- В тесте 22.09 журнал `test_log` был недоступен под `SET ROLE`; тест R1 пытался менять
  append-only `artifact_authorizations` → переписан на короткоживущую авторизацию.
- Базовая схема допускает одну запись `verification_evidence` на пару `(operation_id, evidence_id)`:
  каждое наблюдение Witness требует собственного evidence object. Это корректно, но должно быть
  отражено в DATA-DICTIONARY.
- Bootstrap снимка 12.09 падает на смене владельца identity-sequence — это **подтверждает**
  сообщение второго агента о прогоне 13.09. Использована исправленная копия bootstrap.

## 3. Что осталось сделать, по порядку

1. **Реконструировать базовую схему после Go baseline.** Рабочая v1 от 13.09 утрачена. Использовать
   уцелевший снимок 12.09 и принятые контракты как вход, заново определить проверки владения и
   свежести в `validate_active_binding`, затем адаптировать миграции 22/28.09. Написать новый полный
   conformance suite, прогнать его вместе с Witness-тестами на одноразовой PostgreSQL и приложить лог.
   Обозначать результат новой реконструкцией, а не эквивалентной копией утраченной v1.
2. **Go: проверка в точке использования.** Общая библиотека канонизации и проверки для Witness,
   Controller и Executor. Загрузка подписанного trust bundle и сверка его digest со
   `store_metadata`. Повторная проверка в Executor PEP перед мутацией по binding. Тест: строка
   проверки подделана напрямую в БД → Executor отказывает до dispatch.
3. **DDL v2: `advance_dispatch` и `finalize_attempt(attempt_id, proof_ref)`.** `proof_ref` указывает на неизменяемое типизированное доказательство; для Witness-наблюдения оно содержит `verification_id`. Процедура проверяет основание по
   типу вердикта (как для аттестации в п. 10): для `succeeded` и наблюдённого `reconciled_absent` —
   `pipeline_audit.evidence_signature_valid`; для `failed_no_effect` — окончательный protocol proof;
   терминальное состояние никогда не берётся из параметра вызывающего. При `invalid` попытка остаётся `INDETERMINATE`,
   событие пишется как security incident, новый ObservationRequest — через обычный цикл.
4. **Отзыв ключа и ротация bundle — SQL сделан (ревизия 2), осталось:** процедура регистрации
   ключа Witness для SecurityOperator; Controller-задача перепроверки по очереди
   `bindings_pending_signature_reverification`; Executor PEP отказывает по bindings из очереди;
   e2e-тест «отзыв при активном binding → карантин → PEP не мутирует».
5. **Разделение остальных прав `pipeline_writer`** на controller и executor для 37 таблиц.
   Миграция 28.09 разделила права только для Witness-контура.
6. **Модель угроз, схема 21.** Утечка учётной записи `pipeline_witness`: evidence принимается в
   БД, но не даёт binding без valid-проверки. Сжигание nonce: поддельная подача расходует
   challenge и контактный бюджет — это DoS, а не нарушение safety.
7. **Диаграммы:**
   - 05 и 24 — после `submit_evidence`: Controller проверяет подпись → `record_evidence_signature_check` → Reconciler; Executor PEP повторно проверяет перед мутацией;
   - 17 — ER `EVIDENCE_SIGNATURE_CHECKS`;
   - 15 — I31 и тесты;
   - 21 — см. п. 6;
   - 11 — Witness в отдельной зоне, как на схеме 01.
8. **Документы:**
   - README — I31 (принят, ADR-2026-09-28-outcome-trust) и ссылка на ADR;
   - `AGENT-CONTEXT.md` — статус Advisor (обязательный результат диплома, необязательная runtime-зависимость), I2P как демо-профиль, диапазон инвариантов;
   - DATA-DICTIONARY — новая таблица и процедура.
9. **Машинно проверяемые артефакты:** TLA+ `NoBlindRedispatch` при произвольном Advisor плюс мутант
   с контрпримером; `record_planner_decision`; золотой эпизод.

## 4. Решения владельца — приняты 28.09 (`ADR-2026-09-28-outcome-trust.md`)

- **I31 принят.** Формулировку см. в ADR.
- **`VerifiedOutcomeAttestation`.** Подпись KMS в TrustDomain `outcome_attestation`, выпуск только
  после проверки типизированного основания (включая подпись Witness для Witness-зависимых вердиктов), не более одной аттестации на Attempt. Выпуск
  идемпотентен по digest содержимого.
- **Подпись пользовательского намерения — FUTURE/OUT.** Нужны аутентификация, авторизация и запись
  principal, ревизии и digest.
- **Authorizer — логический компонент Controller.**

Добавлено к списку задач §3:

10. **Таблица `outcome_attestations` и процедура записи.** Не более одной сохранённой
    аттестации на Attempt. Процедура проверяет терминальное состояние и соответствие proof kind
    вердикту: `succeeded` и наблюдённый `reconciled_absent` требуют подходящего
    `evidence_signature_valid(verification_id)`; `failed_no_effect` может требовать окончательный
    protocol proof, `denied` — GuardDecision, `cancelled` — запись об отмене до dispatch;
    `attention_required` фиксирует только эскалацию и не утверждает NO_EFFECT. Безусловное
    требование Witness-подписи для каждого терминального вердикта ошибочно. Тесты: нельзя
    записать успех без valid evidence, доказательство чужой попытки или два разных результата
    для одного Attempt; честный отказ без Witness evidence остаётся возможен.
11. **Go: выпуск и проверка аттестации.** Каноническое содержимое по ADR (включая principal,
    digest намерения, транспорт, ожидаемый CI `client_request_id` или заранее выданный
    `operation_id`, `received_at`/`expires_at` для Witness evidence), KMS `Sign`,
    офлайн-верификатор для CI-плагина и аудитора. Проверять обе подписи там, где имеется
    Witness evidence; для иных вердиктов проверять типизированное основание и подпись Controller.
    Негативные тесты: чужая попытка, второй идентичный по digest, но чужой запрос CI,
    подложный `SUCCEEDED` без аттестации, повтор после сбоя KMS. Публикация только после
    сохранения и повторной проверки подписи; при совпавшем digest возврат тех же байтов.
