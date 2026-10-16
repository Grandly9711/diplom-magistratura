# PostgreSQL: инварианты попытки и свидетельства поверх снимка 12.09

Срез Claude, 16.10.2026, по поручению владельца закрыть ограничения SQL, названные в статье. Задача — [WIP](../../handoff/WIP-claude-sql-attempt-invariants-2026-10-16.md).

Дополнение Codex 16.10: после [независимого review](../../handoff/REVIEW-codex-sql-attempt-invariants-2026-10-16.md)
runner усилен по SAI-01/02: чужой proof не завершает absence/NO_EFFECT,
terminal row не принимает диагностическое UPDATE; добавлены три mutants.
Сама SQL-миграция не менялась. Фактическая приёмка дополнения — в
[отчёте Codex](../../handoff/HANDOFF-codex-sql-attempt-review-fixes-2026-10-16.md).

`001_attempt_invariants.sql` — **conformance-миграция поверх исторического входа**: целевой схемы 12.09 и пакета 28.09 из [`handoff/witness-signature-check-2026-09-28/`](../../handoff/witness-signature-check-2026-09-28/). В пакет входят role bootstrap, research logging и миграции Witness 22.09 и 28.09. Это не утраченная v1 от 13.09 и не принятая база operation store. Файлы пакета не меняются. CLI и Go-код миграцию не используют.

## Что закрыто

| Правило | Было в базе | Стало |
|---|---|---|
| R1. Автомат `effect_attempts` (диаграмма 09 [ARCHITECTURE-REPORT](../../handoff/ARCHITECTURE-REPORT.md)) | `pipeline_writer` с правами UPDATE и INSERT мог перевести попытку `proposed → failed_no_effect` или вставить её сразу терминальной. После этого триггер 12.09 разрешал попытку того же Effect (I14) | Триггер `effect_attempt_fsm` на INSERT и UPDATE. Попытка стартует только из `proposed` без отправки. Переходы — только по диаграмме, с `state_version + 1`. Маркер `may_have_been_sent` и его время не снимаются и не переписываются. Без перехода проекция не меняется, терминальная строка неизменна |
| R2. Вердикт с доказательством | Переход в `succeeded` не связан со свидетельством | Триггер `effect_attempt_verdict_proof`. `succeeded` требует evidence Witness этой попытки (`matches`, `verified`, `observed`, `present`) с записанной действительной проверкой подписи (`evidence_signature_valid` из 28.09). `reconciled_absent` требует такое же evidence текущего отсутствия. `failed_no_effect` требует receipt этой попытки с `absence_proven` или evidence Witness `no_effect_proven` с действительной проверкой |
| R3. Эпоха запроса | `submit_evidence` проверял trust epoch ключа, но не запроса | Запрос должен быть выдан в текущем trust epoch |
| R4. `observation_requests` только на добавление | `state` и `answered_at` менялись UPDATE. Попутно: `UPDATE … SET state='expired'` перед `RAISE` откатывался вместе с ошибкой, и истёкший запрос навсегда выглядел `issued` | Строка запроса неизменна (UPDATE и DELETE отвергаются даже у владельца). Ответ пишется в `pipeline_audit.observation_request_answers`; первичный ключ исключает второй ответ. Статус читается из `pipeline_api.observation_request_status`: `answered` берётся из журнала, `stale_epoch` и `expired` вычисляются при чтении |

`submit_evidence` сохраняет прежние сигнатуру, владельца, права и тексты ошибок, поэтому тесты 22.09 и 28.09 применимы и после миграции.

## Права и ошибки

- Новых прав на запись у runtime-ролей нет. Журнал ответов пишет только `submit_evidence` (`SECURITY DEFINER`, владелец `pipeline_owner`). Читают его `pipeline_auditor` и `pipeline_backup`. Представление статуса доступно Controller, auditor и backup.
- Триггер R1 выполняется от вызывающей роли и читает только `OLD`/`NEW`. Триггер R2 — `SECURITY DEFINER` от `pipeline_owner`: у `pipeline_writer` нет чтения таблиц Witness, а наружу триггер отдаёт только «принять» или «отвергнуть».
- Отказ правил — SQLSTATE `23514` с текстом правила. Изменение неизменяемой строки — `55000 … is append-only`. Прямая запись runtime в новые объекты — `42501`.

## Воспроизведение

Нужны Python 3 и Docker. Образ — тот же закреплённый digest PostgreSQL 18.6, что у [SQL-ядра gate](../dispatchgate/README.md); runner его не скачивает.

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/operationstore/postgresql/check.py --output <новый каталог>
```

Runner создаёт свой контейнер без сети и портов. Шаблоны баз собирает так: пакет 28.09, закоммиченные фикстуры 13.09-subset, ключ Witness, затем миграция. Каждый сценарий работает в отдельной копии шаблона через LOGIN `opstore_writer`, `opstore_controller` и `opstore_witness`. Фаза за фазой:

1. **RED.** Для запрещённых записей база без миграции должна **принять** оператор (SQLSTATE 00000), а scenario — провалить свой oracle. `expiry_derived` проверяет другой дефект: поздний submit уже получает 23514, но после отказа request ошибочно читается как issued. RED статуса не означает принятие позднего evidence. Усиленный набор содержит 12 таких демонстраций: 11 записей и 1 неверный derived status.
2. **Мутанты.** Изменённая миграция должна провалить свой named oracle: принять запрещённую запись, отвергнуть допустимый путь либо выдать неверный статус. `no_effect_witness_ignored` делает правило строже и проверяется положительным путём. Setup/timeout или отказ по другой причине не считаются убийством мутанта.
3. **GREEN.** Все сценарии проходят на неизменённой миграции, включая положительные пути к `succeeded`, `reconciled_absent`, `failed_no_effect` и повтору после NO_EFFECT.
4. **Регрессия.** Тесты 22.09 и 28.09 проходят после миграции.

## Границы

- Receipt пишет сам `pipeline_writer`, поэтому R2 для `failed_no_effect` ловит процесс, пропустивший доказательство, а не злонамеренного writer. `evidence_signature_valid` — записанная Controller проверка, а не криптография в БД (I31).
- Связь проекции с журналом `attempt_transitions` (каждая смена состояния — строка журнала) не проверяется.
- Гонки переходов не проверяются: правила построчные, CAS по `state_version` остаётся за вызывающим.
- `reconciled_absent` в этом профиле всегда требует Witness; ненаблюдённого варианта нет.
- TRUNCATE новых и прежних журналов закрыт только правами, как в 12.09: триггеры построчные.
