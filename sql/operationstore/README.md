# PostgreSQL: инварианты попытки, свидетельства и журнал поверх снимка 12.09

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

## 002: состояние Attempt и журнал в одной транзакции

Дополнение Codex, 16.10: [`002_attempt_journal.sql`](002_attempt_journal.sql)
применяется после `001`, **до первой попытки**. Миграция берёт
`ACCESS EXCLUSIVE` на Attempts и их журнал, требует обе таблицы пустыми и
отказывает `23514`, если история уже есть. Backfill и обновление действующего
store не реализованы; текущая строка не выдаётся за восстановленный журнал.
Это тот же conformance-профиль исторического пакета, без подключения к Go CLI.

`AFTER INSERT OR UPDATE` записывает genesis с `seq=0` и каждую смену состояния
в существующий `pipeline_audit.attempt_transitions`. `seq=state_version`;
переход продолжает строку **этого Attempt, старой версии и старого состояния**.
При ошибке записи журнала откатывается весь оператор изменения проекции.
Диагностическое UPDATE без смены состояния не создаёт переход. Правила FSM,
Guard, dispatch и verdict-proof по-прежнему проверяет `001` и исторический
пакет; `002` не ослабляет их.

Триггер пишет от `pipeline_owner`, с фиксированным `search_path` и полными
именами таблиц; прямой вызов функции закрыт. Runtime лишён INSERT/UPDATE/
DELETE/TRUNCATE журнала (`42501`); auditor и backup сохраняют SELECT.
Исторический append-only trigger продолжает отвергать UPDATE/DELETE даже
у владельца (`55000`). Owner/superuser и независимый WORM-экспорт остаются
за границей этой защиты. `actor_epoch` — epoch из проекции, а event/reason
описывают изменение в БД; они не удостоверяют автора и не заменяют proof.

**Контракт транзакции:** caller выполняет UPDATE с ожидаемыми состоянием и
версией, проверяет число строк и завершает COMMIT. Запись журнала следует за
UPDATE автоматически; второй INSERT от caller больше не нужен и запрещён.
Возврат UPDATE ещё не означает COMMIT. Для внешнего I/O остаётся прежнее
обязательство сначала зафиксировать `may_have_been_sent`. Потеря ответа на
COMMIT не даёт разрешения на повтор Effect; это не проверка внешнего dispatch.

Приёмка `002`: **4 ожидаемых RED, 14/14 мутантов, 18/18 GREEN**, все
**15 сценариев `001` и две исторические SQL-регрессии**. Отдельные LOGIN
проверяют оба исхода гонки CAS под READ COMMITTED с серверной проверкой
блокировки: COMMIT победителя оставляет ожидающему 0 строк; ROLLBACK позволяет
ему выполнить один переход. Проверены независимые Attempts, ROLLBACK,
savepoint, сбой журнала в операторе с двумя Attempts и завершение backend
до COMMIT. Это авторское саморевью Codex; независимая перепроверка не заявляется.
[Отчёт и ограничения](../../handoff/HANDOFF-codex-attempt-journal-2026-10-16.md).

## Воспроизведение

Нужны Python 3 и Docker. Образ — тот же закреплённый digest PostgreSQL 18.6, что у [SQL-ядра gate](../dispatchgate/README.md); runner его не скачивает.

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/operationstore/postgresql/check.py --output <новый каталог>
```

Для `001` + `002`, в отдельном новом каталоге:

```sh
python3 -I -B conformance/operationstore/postgresql/journal.py --output <новый каталог>
python3 -I -B handoff/ATTEMPT-JOURNAL-codex-2026-10-16-evidence/audit.py
```

`journal.py` переиспользует стенд и сценарии `check.py`, устанавливает миграции
перед фикстурами и сохраняет точные снимки всех SQL/Python inputs. Его четыре
RED на `001` показывают отсутствие genesis и переходов, прямой поддельный
INSERT и независимость проекции от сбоя журнала. `--red-only` запускает только
эту фазу. Мутант засчитывается по своему oracle и SQLSTATE: две усиленные
проверки положительного пути называют точный отказ; timeout, setup или другая
ошибка не kill. `audit.py` проверяет сохранённые хэши, SQLSTATE и lock barriers,
не запускает Docker и не заменяет живой прогон.

Runner `check.py` создаёт свой контейнер без сети и портов. Шаблоны баз собирает так: пакет 28.09, закоммиченные фикстуры 13.09-subset, ключ Witness, затем `001`. Каждый сценарий работает в отдельной копии шаблона через LOGIN `opstore_writer`, `opstore_controller` и `opstore_witness`. Его фазы:

1. **RED.** Для запрещённых записей база без миграции должна **принять** оператор (SQLSTATE 00000), а scenario — провалить свой oracle. `expiry_derived` проверяет другой дефект: поздний submit уже получает 23514, но после отказа request ошибочно читается как issued. RED статуса не означает принятие позднего evidence. Усиленный набор содержит 12 таких демонстраций: 11 записей и 1 неверный derived status.
2. **Мутанты.** Изменённая миграция должна провалить свой named oracle: принять запрещённую запись, отвергнуть допустимый путь либо выдать неверный статус. `no_effect_witness_ignored` делает правило строже и проверяется положительным путём. Setup/timeout или отказ по другой причине не считаются убийством мутанта.
3. **GREEN.** Все сценарии проходят на неизменённой миграции, включая положительные пути к `succeeded`, `reconciled_absent`, `failed_no_effect` и повтору после NO_EFFECT.
4. **Регрессия.** Тесты 22.09 и 28.09 проходят после миграции.

## Границы

- Receipt пишет сам `pipeline_writer`, поэтому R2 для `failed_no_effect` ловит процесс, пропустивший доказательство, а не злонамеренного writer. `evidence_signature_valid` — записанная Controller проверка, а не криптография в БД (I31).
- В `001` связь с `attempt_transitions` отсутствует; `002` закрывает state/state_version, но не полный replay всех полей Attempt, типизированных причин и доказательств.
- В `002` проверены два исхода одной гонки CAS под READ COMMITTED и независимые Attempts. CAS остаётся за вызывающим; полный набор гонок FSM, store/scope/lease контракта и других isolation levels не покрыт.
- Завершение backend до COMMIT проверено; crash PostgreSQL/хоста, WAL durability и потеря ответа на COMMIT не проверены.
- `reconciled_absent` в этом профиле всегда требует Witness; ненаблюдённого варианта нет.
- TRUNCATE новых и прежних журналов закрыт только правами, как в 12.09: триггеры построчные.
