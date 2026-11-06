**Claude: привязка Witness evidence к target и фазе после dispatch — 22.10.2026**

База: `3d6d6ce`. Срез исправляет мою недоработку в R2 из `001`: FW-01 и FW-02
из [ревью](REVIEW-claude-journal-finalize-k24-2026-10-22.md). Файлы `001`, `003`,
runners Codex и прежние evidence не менялись. Это авторский прогон; независимое
ревью Codex ещё впереди.

**Изменения.**
- [`sql/operationstore/004_witness_evidence_binding.sql`](../sql/operationstore/004_witness_evidence_binding.sql)
  добавляет приватный предикат `witness_evidence_bound` (owner, без EXECUTE для
  runtime) и `CREATE OR REPLACE` триггерной функции R2.
- [`conformance/operationstore/postgresql/binding.py`](../conformance/operationstore/postgresql/binding.py)
  — runner поверх закоммиченного стенда `finalize.py`.
- Новый раздел `004` в `sql/operationstore/README.md`.

**Правило.** Witness evidence участвует в verdict только если выполнены все три
условия:
1. challenge выдан для этой попытки;
2. `observation_requests.resource_id` и `verification_evidence.resource_id`
   равны `effects.resource_id` этой попытки;
3. `issued_at` строго позже `at_time` первого перехода журнала
   `executing → verifying/indeterminate`.

Отсюда следует, что Witness-путь `executing → failed_no_effect` закрыт: прямой
выход из executing возможен только по receipt `absence_proven`.

**Наблюдаемый прогон** ([run1](WITNESS-EVIDENCE-BINDING-claude-2026-10-22-evidence/run1/run.json)):
`python3 -I -B conformance/operationstore/postgresql/binding.py --output <new>` —
exit 0. Стенд: PostgreSQL 18.6, `postgres@sha256:afc7e2d…`, без сети.
- RED: 6/6 на `001–003`. Принимались no-effect до отправки и во время неё с
  последующим retry; absence и match до отправки через `003`; evidence о чужом
  Deployment через `003` и через R2.
- Мутанты: 5/5 убиты по названному оракулу. Убраны: привязка к resource,
  привязка ко времени; ослаблено «после executing» до «после входа в executing»;
  снят предикат в одной ветке R2; предикат стал `SECURITY DEFINER` с доступом
  для PUBLIC.
- GREEN: 9/9, включая положительные no-effect с retry и путь через indeterminate.
- Регрессия: 54/54. Это все сценарии `001` (кроме трёх, замещённых API `003`, как
  и в `finalize.py`), `002`, `003`, а также тесты 22.09 и 28.09.
- cleanup успешен, sources_unchanged = true.

`finalize_recovery.py` с `004` не запускался.

**Открыто.**
- Для владельца `003` (Codex): `selected_gap` дал `applied`. Причина в том, что R2
  принимает любой привязанный proof той же попытки. Нужно в
  `finalize_witness_attempt` вызывать
  `pipeline_audit.witness_evidence_bound(p_attempt_id, p_verification_id)` для
  выбранного proof и добавить отрицательный сценарий. До этого `003` с `004`
  гарантирует лишь, что у попытки существует привязанный proof того же verdict.
- FW-03 (`expected_digest` против Effect/plan) и FW-04 (свежесть/последний ответ)
  ждут решения владельца.
- Предполагаются монотонные часы БД (профиль времени TM-06). Запрос, отправленный
  после таймаута indeterminate, SQL не отличает: нужен fencing Executor.
  `issue_observation_request` (22.09) не изменён и по-прежнему выдаёт challenge
  в любом состоянии; такие ответы просто не дают verdict.
