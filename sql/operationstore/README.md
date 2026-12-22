# Цепочка миграций OperationStore

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

OperationStore хранит операции, версии попыток, доказательства, задания и регистрацию SecureWorkload. Нумерованные миграции указывают владельца записи и разрешённые переходы.

Миграции 001–013 задают журнал попыток и базовые правила допуска. В 014 сохраняется контекст выпуска, в 015 — отправка исполнителя. Цепочка 024–028 связывает Pod-свидетельство, выбор, финализацию, заморозку и классическую подпись. Миграции 029–035 добавляют публикацию состояния и профили передачи. Миграции 036–040 связывают приём SecureWorkload, попытку, закрытие плана и версию фазы финализатора. Для каждого перехода проследите LOGIN, запись и читателя до выбора роли БД.

**Что проверить**

Перед чтением результата установите версию схемы, роль и идентичность хранилища. Новая сборка должна сохранять потребляемые ранее версии и подписанные байты.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Идентичность и версия | Идентификатор операции объединяет работу, идентификатор попытки выделяет один запуск. Версия помогает отличить повторное чтение от нового перехода. |
| Журнал эффекта | Запись перехода показывает, что сохранила БД. Неопределённый внешний эффект требует сверки состояния перед следующим решением. |

Реализация · [039_secureworkload_finalizer.sql · pipeline_admission.enroll_lifecycle_before_intake](039_secureworkload_finalizer.sql#L21)

Проверка или материалы · [001_attempt_invariants.sql · pipeline_core.enforce_attempt_fsm](001_attempt_invariants.sql#L15)

[Определения](../../docs/wiki/entities.ru.md#attempt) · [Алгоритм](../../docs/wiki/workflows.ru.md#states)

**Воспроизведение из корня проекта**

Команда запускает локальную проверку. Сверьте набор выполненных случаев и сообщения о пропусках, прежде чем ссылаться на результат.

```sh
python3 -I -B conformance/operationstore/postgresql/test-receipts.py
```

<a id="record"></a>

<a id="postgresql-инварианты-попытки-свидетельства-и-журнал-поверх-снимка-1209"></a>

## PostgreSQL: инварианты попытки, свидетельства и журнал поверх снимка 12.09

Дополнение 07.11.2026: новый Create-only [`015_executor_dispatch.sql`](015_executor_dispatch.sql) соединяет admitted `001–014` с gate `001 + 003`, actual preparation/budget reservation/marker и настоящим Go Executor PEP. Это explicit disposable profile, не production upgrade; прежние SQL не менялись. [Контракт и команды](../../conformance/executorjoin/README.md), [саморевью и evidence](../../handoff/ARCHIVE.md#handoff-implementation-executor-join-2026-11-07.md).

Срез Reviewer, 16.10.2026, по поручению владельца закрыть ограничения SQL, названные в статье. Задача — [WIP](../../handoff/ARCHIVE.md#wip-reviewer-sql-attempt-invariants-2026-10-16.md).

Дополнение Implementation 16.10: после [независимого review](../../handoff/ARCHIVE.md#review-implementation-sql-attempt-invariants-2026-10-16.md) runner усилен по SAI-01/02: чужой proof не завершает absence/NO_EFFECT, terminal row не принимает диагностическое UPDATE; добавлены три mutants. Сама SQL-миграция не менялась. Фактическая приёмка дополнения — в [отчёте Implementation](../../handoff/ARCHIVE.md#handoff-implementation-sql-attempt-review-fixes-2026-10-16.md).

`001_attempt_invariants.sql` — **conformance-миграция поверх исторического входа**: целевой схемы 12.09 и пакета 28.09 из [`handoff/witness-signature-check-2026-09-28/`](../../handoff/witness-signature-check-2026-09-28). В пакет входят role bootstrap, research logging и миграции Witness 22.09 и 28.09. Это не утраченная v1 от 13.09 и не принятая база operation store. Файлы пакета не меняются. CLI и Go-код миграцию не используют.

<a id="что-закрыто"></a>

### Что закрыто

| Правило | Было в базе | Стало |
|---|---|---|
| R1. Автомат `effect_attempts` (диаграмма 09 [ARCHITECTURE-REPORT](../../handoff/ARCHITECTURE-REPORT.md)) | `pipeline_writer` с правами UPDATE и INSERT мог перевести попытку `proposed → failed_no_effect` или вставить её сразу терминальной. После этого триггер 12.09 разрешал попытку того же Effect (I14) | Триггер `effect_attempt_fsm` на INSERT и UPDATE. Попытка стартует только из `proposed` без отправки. Переходы — только по диаграмме, с `state_version + 1`. Маркер `may_have_been_sent` и его время не снимаются и не переписываются. Без перехода проекция не меняется, терминальная строка неизменна |
| R2. Вердикт с доказательством | Переход в `succeeded` не связан со свидетельством | Триггер `effect_attempt_verdict_proof`. `succeeded` требует evidence Witness этой попытки (`matches`, `verified`, `observed`, `present`) с записанной действительной проверкой подписи (`evidence_signature_valid` из 28.09). `reconciled_absent` требует такое же evidence текущего отсутствия. `failed_no_effect` требует квитанция этой попытки с `absence_proven` или evidence Witness `no_effect_proven` с действительной проверкой |
| R3. Эпоха запроса | `submit_evidence` проверял эпоха доверия ключа, но не запроса | Запрос должен быть выдан в текущем эпоха доверия |
| R4. `observation_requests` только на добавление | `state` и `answered_at` менялись UPDATE. Попутно: `UPDATE … SET state='expired'` перед `RAISE` откатывался вместе с ошибкой, и истёкший запрос навсегда выглядел `issued` | Строка запроса неизменна (UPDATE и DELETE отвергаются даже у владельца). Ответ пишется в `pipeline_audit.observation_request_answers`; первичный ключ исключает второй ответ. Статус читается из `pipeline_api.observation_request_status`: `answered` берётся из журнала, `stale_epoch` и `expired` вычисляются при чтении |

`submit_evidence` сохраняет прежние сигнатуру, владельца, права и тексты ошибок, поэтому тесты 22.09 и 28.09 применимы и после миграции.

<a id="права-и-ошибки"></a>

### Права и ошибки

- Новых прав на запись у runtime-ролей нет. Журнал ответов пишет только `submit_evidence` (`SECURITY DEFINER`, владелец `pipeline_owner`). Читают его `pipeline_auditor` и `pipeline_backup`. Представление статуса доступно Controller, auditor и резервная копия.
- Триггер R1 выполняется от вызывающей роли и читает только `OLD`/`NEW`. Триггер R2 — `SECURITY DEFINER` от `pipeline_owner`: у `pipeline_writer` нет чтения таблиц Witness, а наружу триггер отдаёт только «принять» или «отвергнуть».
- Отказ правил — SQLSTATE `23514` с текстом правила. Изменение неизменяемой строки — `55000 … is append-only`. Прямая запись runtime в новые объекты — `42501`.

<a id="002-состояние-attempt-и-журнал-в-одной-транзакции"></a>

### 002: состояние Attempt и журнал в одной транзакции

Дополнение Implementation, 16.10: [`002_attempt_journal.sql`](002_attempt_journal.sql) применяется после `001`, **до первой попытки**. Миграция берёт `ACCESS EXCLUSIVE` на Attempts и их журнал, требует обе таблицы пустыми и отказывает `23514`, если история уже есть. Backfill и обновление действующего store не реализованы; текущая строка не выдаётся за восстановленный журнал. Это тот же conformance-профиль исторического пакета, без подключения к Go CLI.

`AFTER INSERT OR UPDATE` записывает genesis с `seq=0` и каждую смену состояния в существующий `pipeline_audit.attempt_transitions`. `seq=state_version`; переход продолжает строку **этого Attempt, старой версии и старого состояния**. При ошибке записи журнала откатывается весь оператор изменения проекции. Диагностическое UPDATE без смены состояния не создаёт переход. Правила FSM, Guard, dispatch и verdict-proof по-прежнему проверяет `001` и исторический пакет; `002` не ослабляет их.

Триггер пишет от `pipeline_owner`, с фиксированным `search_path` и полными именами таблиц; прямой вызов функции закрыт. Runtime лишён INSERT/UPDATE/ DELETE/TRUNCATE журнала (`42501`); auditor и резервная копия сохраняют SELECT. Исторический append-only trigger продолжает отвергать UPDATE/DELETE даже у владельца (`55000`). Owner/superuser и независимый WORM-экспорт остаются за границей этой защиты. `actor_epoch` — epoch из проекции, а event/reason описывают изменение в БД; они не удостоверяют автора и не заменяют proof.

**Контракт транзакции:** caller выполняет UPDATE с ожидаемыми состоянием и версией, проверяет число строк и завершает COMMIT. Запись журнала следует за UPDATE автоматически; второй INSERT от caller больше не нужен и запрещён. Возврат UPDATE ещё не означает COMMIT. Для внешнего I/O остаётся прежнее обязательство сначала зафиксировать `may_have_been_sent`. Потеря ответа на COMMIT не даёт разрешения на повтор Effect; это не проверка внешнего dispatch.

Приёмка `002`: **4 ожидаемых RED, 14/14 мутантов, 18/18 GREEN**, все **15 сценариев `001` и две исторические SQL-регрессии**. Отдельные LOGIN проверяют оба исхода гонки CAS под READ COMMITTED с серверной проверкой блокировки: COMMIT победителя оставляет ожидающему 0 строк; ROLLBACK позволяет ему выполнить один переход. Проверены независимые Attempts, ROLLBACK, savepoint, сбой журнала в операторе с двумя Attempts и завершение backend до COMMIT. Это авторское саморевью Implementation; независимая перепроверка не заявляется. [Отчёт и ограничения](../../handoff/ARCHIVE.md#handoff-implementation-attempt-journal-2026-10-16.md).

<a id="003-выбранный-witness-proof-cas-и-повтор-завершения"></a>

### 003: выбранный Witness proof, CAS и повтор завершения

Дополнение Implementation: [`003_witness_finalize.sql`](003_witness_finalize.sql) ставится после `001`/`002`, до первого Attempt. Установка на непустую таблицу отвергается `23514` без оставшихся DDL/ACL. API доступен только Controller:

```sql
SELECT * FROM pipeline_api.finalize_witness_attempt(
    :attempt_id, :expected_state, :expected_version, :verification_id
);
```

Caller передаёт конкретный `verification_id`; final state не передаёт. `matches/verified/observed/present` даёт `succeeded`, `currently_absent/absent` — `reconciled_absent`. Proof должен относиться к этому Attempt и иметь текущую записанную valid-проверку. Другая valid-запись той же попытки не легитимизирует выбранный unchecked/unverifiable/invalid proof или proof другого Attempt. Проверка остаётся метаданные gate из исторического пакета, не криптографией.

| результат | Значение |
|---|---|
| `applied` | Проекция, переход журнала и выбранный proof записаны в текущей транзакции; caller ещё обязан завершить COMMIT |
| `replayed` | Те же исходные expected state/version и proof уже завершили Attempt; возвращён сохранённый исторический результат |
| `conflict` | Не совпали ожидания или уже сохранён другой proof/ожидания; изменений нет |
| `not_found` | Attempt отсутствует; изменений нет |

`witness_finalizations` неизменно связывает Attempt, его переход журнала, `verification_id` и конкретный `signature_check_id`. Сначала UPDATE создаёт переход через `002`, затем пишется proof с немедленным FK; `SET CONSTRAINTS ALL IMMEDIATE` допустим. Ошибка любого шага откатывает все три компонента. Runtime не может писать таблицу напрямую. Прямой writer-переход в эти два терминальных состояния закрыт; новый API работает от `pipeline_owner`. Owner/superuser остаются вне этой границы.

API поддерживает только **READ COMMITTED**, другие isolation levels отвергает `22023`. Он блокирует Attempt FOR UPDATE, выбранное evidence FOR UPDATE и строки trust_state, store_metadata, witness_keys FOR SHARE до COMMIT. Это согласуется с существующими блокировками записи signature check и изменениями trust метаданные: после ожидания проверка выполняется на актуальных данных. Независимые финализатор разделяют shared locks. тайм-аут/ошибка требуют завершить транзакцию и восстановить её результат; приложение должно задавать ограниченные lock/statement/idle-in-transaction тайм-аут. Промышленный профиль LOGIN этим conformance-срезом не устанавливается.

**Replay не является новым разрешением:** после revoke API по точным прежним аргументам возвращает факт состоявшегося завершения. Новые мутации и внешняя аттестация требуют своих текущих проверок. Проверено отбрасывание ответа приложением после autocommit и повтор тех же аргументов; потери сетевого пакета COMMIT и crash PostgreSQL не моделировались.

Приёмка: **2 ожидаемых RED, 14/14 mutants, 23/23 GREEN, 31/31 регрессий**: 12 совместимых сценариев `001`, 17 сценариев журнала и два исторических SQL набора. Три старых сценария с прямым writer-success/absence заменены явными API-проверками proof, binding и terminal immutability. Есть **7 серверных lock barriers** новых гонок: два порядка финализатор; изменение key/bundle/ epoch/invalid-check перед завершением; завершение перед revoke. Смена epoch — привилегированная тестовые данные, не новый SecurityOperator API. [Отчёт и evidence](../../handoff/ARCHIVE.md#handoff-implementation-witness-finalize-2026-10-16.md).

<a id="дополнение-rollback-доверия-concurrent-replay-и-check-binding"></a>

#### Дополнение: откат доверия, concurrent replay и check binding

После `fac189d` отдельный loader [`finalize_recovery.py`](../../conformance/operationstore/postgresql/finalize_recovery.py) добавляет к исходному профилю семь сценариев и два мутанта. SQL и прежние runners не меняет. Его приёмка: **2 RED, 16/16 mutants, 30/30 GREEN, 31/31 регрессий**, все прежние случаи сохранены.

Добавлены четыре pending trust-change ROLLBACK, два конкурентных identical вызова (COMMIT → replayed, ROLLBACK → applied), и проверка выбранного signature_check_id при другой действительной проверке другого Attempt. У новых сценариев шесть дополнительных серверных lock barriers. Два новых мутанта демонстрируют неверный replay result и сохранение чужого check при корректном terminal state; не утверждается, что они проходили весь прежний набор. [Увольнение](../../handoff/ARCHIVE.md#handoff-implementation-finalize-recovery-2026-10-16.md).

Отдельная [спецификация нового store](../../handoff/ARCHIVE.md#witness-finalization-store-boundary-implementation-2026-10-16.md) различает stable command, current access key и historical read, связывает Operation/Effect/Attempt CAS, scope/lease и common gate. Это TARGET без новых портов, runtime или принятой схемы. Расширенный исторический прогон не проверяет её матрицу FZ-01…20.

<a id="воспроизведение"></a>

### Воспроизведение

Нужны Python 3 и Docker. Образ — тот же закреплённый дайджест PostgreSQL 18.6, что у [SQL-ядра gate](../dispatchgate/README.md); runner его не скачивает.

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/operationstore/postgresql/check.py --output <новый каталог>
```

Для `001` + `002`, в отдельном новом каталоге:

```sh
python3 -I -B conformance/operationstore/postgresql/journal.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py ATTEMPT-JOURNAL-implementation-2026-10-16-evidence --file audit.py --output tmp/ATTEMPT-JOURNAL-implementation-2026-10-16-evidence-runner
```

Для `001` + `002` + `003`, в новом каталоге:

```sh
python3 -I -B conformance/operationstore/postgresql/finalize.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py WITNESS-FINALIZE-implementation-2026-10-16-evidence --file audit.py --output tmp/WITNESS-FINALIZE-implementation-2026-10-16-evidence-runner
```

Расширенный recovery-профиль, в новом каталоге:

```sh
python3 -I -B conformance/operationstore/postgresql/finalize_recovery.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py WITNESS-FINALIZE-RECOVERY-implementation-2026-10-16-evidence --file audit.py --output tmp/WITNESS-FINALIZE-RECOVERY-implementation-2026-10-16-evidence-runner
```

`finalize.py` использует тот же изолированный стенд, ставит три миграции перед фикстурами и снимает точные inputs. Его RED на `002` показывает прямые writer-success/absence. Установка/ACL/NULL UUID дополнительно проверены [`probe.py`](../../handoff/ARCHIVE.md#witness-finalize-implementation-2026-10-16-evidence) в отдельном контейнере. Этот скрипт использует новый фиксированный каталог `probe` рядом с собой и отказывает, если каталог уже существует; сохранённые результаты не перезаписывает.

`journal.py` переиспользует стенд и сценарии `check.py`, устанавливает миграции перед фикстурами и сохраняет точные снимки всех SQL/Python inputs. Его четыре RED на `001` показывают отсутствие genesis и переходов, прямой поддельный INSERT и независимость проекции от сбоя журнала. `--red-only` запускает только эту фазу. Мутант засчитывается по своему oracle и SQLSTATE: две усиленные проверки положительного пути называют точный отказ; тайм-аут, setup или другая ошибка не kill. `audit.py` проверяет сохранённые хэши, SQLSTATE и lock barriers, не запускает Docker и не заменяет живой прогон.

Runner `check.py` создаёт свой контейнер без сети и портов. Шаблоны баз собирает так: пакет 28.09, закоммиченные фикстуры 13.09-subset, ключ Witness, затем `001`. Каждый сценарий работает в отдельной копии шаблона через LOGIN `opstore_writer`, `opstore_controller` и `opstore_witness`. Его фазы:

1. **RED.** Для запрещённых записей база без миграции должна **принять** оператор (SQLSTATE 00000), а scenario — провалить свой oracle. `expiry_derived` проверяет другой дефект: поздний submit уже получает 23514, но после отказа request ошибочно читается как issued. RED статуса не означает принятие позднего evidence. Усиленный набор содержит 12 таких демонстраций: 11 записей и 1 неверный derived status.
2. **Мутанты.** Изменённая миграция должна провалить свой named oracle: принять запрещённую запись, отвергнуть допустимый путь либо выдать неверный статус. `no_effect_witness_ignored` делает правило строже и проверяется положительным путём. Setup/timeout или отказ по другой причине не считаются убийством мутанта.
3. **GREEN.** Все сценарии проходят на неизменённой миграции, включая положительные пути к `succeeded`, `reconciled_absent`, `failed_no_effect` и повтору после NO_EFFECT.
4. **Регрессия.** Тесты 22.09 и 28.09 проходят после миграции.

<a id="004-evidence-этого-target-и-после-dispatch"></a>

### 004: evidence этого target и после dispatch

Срез Reviewer, 22.10.2026, закрывает FW-01/FW-02 [независимого ревью](../../handoff/ARCHIVE.md#review-reviewer-journal-finalize-k24-2026-10-22.md) для триггера R2 из `001`. [`004_witness_evidence_binding.sql`](004_witness_evidence_binding.sql) ставится после `001`/`002`/`003`; существующие строки не переписываются, DDL выполняется под блокировкой `SHARE ROW EXCLUSIVE` таблицы Attempts.

Приватный предикат `pipeline_audit.witness_evidence_bound(attempt, verification)` истинен, только если evidence отвечает на challenge этой попытки, наблюдает `resource_id` её Effect, а challenge выдан **строго позже** первого перехода журнала `executing → verifying/indeterminate`. Время журнала ставит триггер `002`; `dispatched_at` от writer не используется. R2 требует предикат во всех трёх Witness-ветках. Ветка квитанция для `failed_no_effect` не изменилась.

Закрыто: Witness-ответ, полученный до отправки или во время неё, а также ответ о другом Deployment больше не закрывает попытку как `failed_no_effect`, не открывает retry того же Effect и не даёт `003` вывести `succeeded`/`reconciled_absent`.

Без `005` остаётся открытым для владельца `003`: R2 проверяет наличие **любого** привязанного proof, поэтому при втором привязанном proof того же verdict `finalize_witness_attempt` сохраняет выбранный непривязанный proof (информационный сценарий `selected_gap`). Исправление — вызвать предикат для выбранного `p_verification_id`. Не решены FW-03 (связь `expected_digest` с Effect) и FW-04 (свежесть/последний ответ). Предполагается монотонные часы БД. Отправленный запрос после таймаута indeterminate SQL не различает: нужен fencing Executor.

Runner `binding.py` проверяет: RED на `001–003` (6 сценариев), 5 мутантов, GREEN (9), регрессию всех сценариев `001`/`002`/`003` и тестов 22.09/28.09. [Отчёт](../../handoff/ARCHIVE.md#handoff-reviewer-witness-evidence-binding-2026-10-22.md).

<a id="005-привязка-именно-выбранного-proof"></a>

### 005: привязка именно выбранного proof

Дополнение Implementation к `004`: [`005_selected_witness_binding.sql`](005_selected_witness_binding.sql) устанавливается после `001–004`, до создания первого Attempt. Под `ACCESS EXCLUSIVE` проверяет наличие приватного предиката `004` и пустую таблицу Attempts; отказ — `23514`. Online upgrade и исправление прежних терминальных строк не реализованы.

В `finalize_witness_attempt` добавлен вызов `witness_evidence_bound(p_attempt_id,p_verification_id)` после получения выбранного evidence. Наличие другого подходящего proof больше не позволяет сохранить ранний proof или proof о другом Deployment. Отказ не меняет Attempt, журнал и сохранённое завершение. Остальное тело функции, владелец, права, CAS, блокировки доверия и historical replay сохранены из `003`.

Общая граница `004/005` — первый выход из executing. Evidence, запрошенное после indeterminate, может использоваться в reconciling. Это не правило «последний ответ» и не окно свежести; FW-03/FW-04 остаются открытыми. Повтор уже сохранённого завершения возвращает исторический результат и не переавторизует proof.

RT-01 закрыт дополнением `006` (`275725e`): цель и идентичность уже созданного Effect неизменяемы. Сам guard `005` требует этой защиты; на цепочке без `006` writer ещё может перенацелить Effect. Независимая приёмка — в [ревью Implementation](../../handoff/ARCHIVE.md#review-implementation-effect-identity-2026-10-22.md). TI-01 остаётся открытым: первоначальную цель и Guard пока можно записать в обход принятого намерения/плана; см. раздел `006` ниже.

```sh
python3 -I -B conformance/operationstore/postgresql/selected_binding.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py SELECTED-WITNESS-BINDING-implementation-2026-10-22-evidence --file probe.py --output tmp/SELECTED-WITNESS-BINDING-implementation-2026-10-22-evidence-runner
```

Первый runner требует отказа для выбранного непривязанного proof, когда у той же попытки уже есть другой привязанный proof того же verdict; проверяет точный SQLSTATE, диагностическое сообщение и неизменность данных. Второй проверяет отказы установки и прежние семь recovery-сценариев на `001–005`. [Отчёт и границы приёмки](../../handoff/ARCHIVE.md#handoff-implementation-selected-witness-binding-2026-10-22.md). [Независимая перепроверка `004`](../../handoff/ARCHIVE.md#review-implementation-witness-evidence-binding-2026-10-22.md).

<a id="006-неизменяемая-цель-effect"></a>

### 006: неизменяемая цель Effect

Срез Reviewer для RT-01: [`006_effect_identity_immutable.sql`](006_effect_identity_immutable.sql) устанавливается после `004` (и `005`) под `SHARE ROW EXCLUSIVE` на `effects`; без `004` отказывает с `23514` до DDL. Триггер `effect_identity_immutable` разрешает менять в `pipeline_core.effects` только `state`, `state_version` и `updated_at` (allowlist: новый столбец неизменяем, пока его не впишут). Любое другое изменение любой ролью, включая владельца и суперпользователя, отклоняется с `23514 effect identity is immutable`, а изменённые столбцы перечислены в DETAIL. Без этого writer мог перенацелить Effect, и предикат `004` вместе с guard `005` принимали proof о чужом Deployment. Подмена, закоммиченная до установки, не обнаруживается.

```sh
python3 -I -B conformance/operationstore/postgresql/effect_identity.py --output <новый каталог>
```

Runner показывает RED на `001–005` для трёх трасс RT-01, смены каждого столбца идентичности и подмены суперпользователем; убивает 5 мутантов по именованному оракулу. GREEN — на `001–006`, трассы подмены — также на `001–004+006`. В регрессию входят все сценарии `001–005`, recovery `003` и исторические тесты 22.09/28.09. Сценарии `004` идут без `005`, потому что `005` отказывает раньше и со своей диагностикой. [Отчёт](../../handoff/ARCHIVE.md#handoff-reviewer-effect-identity-2026-10-22.md). [Независимое ревью Implementation](../../handoff/ARCHIVE.md#review-implementation-effect-identity-2026-10-22.md) на `03f8675`: `006` принята для исторического профиля, RT-01 закрыт. Повтор runner'а и дополнительный probe (новый столбец, точный DETAIL, байты функции) — exit 0.

`006` закрывает только **изменение** цели. Writer по-прежнему может **создать** Effect на произвольную цель: ресурс вне плана, дописанный в принятый план или одноимённый Deployment на другом кластере. Он же может вставить решение Guard. Это TI-01 (High, владелец Implementation), см. [ревью целостности цели](../../handoff/ARCHIVE.md#review-reviewer-target-integrity-2026-10-22.md). Поэтому `004–006` доказывают «proof о записанной цели этого Effect», а не «о правильной цели». Там же — отрицательные тесты текущей цепочки: прямая запись runtime-ролей в таблицы Witness и попытки обойти триггеры (`session_replication_role`, `DISABLE TRIGGER`, `CREATE TRIGGER`) получают `42501`.

<a id="007-scoped-admission-и-печать-плана-ti-01"></a>

### 007: scoped admission и печать плана (TI-01)

[`007_plan_admission.sql`](007_plan_admission.sql) реализует узкую границу на исторической conformance-схеме `001–006`. Авторские проверки GREEN, независимое ревью реализации ожидается; TI-01 пока не закрыт. [Контракт с ответами PB-01…PB-07](../../handoff/ARCHIVE.md#plan-admission-store-boundary-implementation-2026-10-22.md), [результаты и evidence](../../handoff/ARCHIVE.md#handoff-implementation-plan-admission-2026-10-23.md). Утверждения о доступном writer обходе в предыдущих разделах относятся к профилю до `007`.

Platform регистрирует scope (owner/cluster/namespace) и реальный LOGIN с одной purpose. Новые NOLOGIN группы — `pipeline_intake`, `pipeline_planner`, `pipeline_observer`, `pipeline_guard`; работник использует `pipeline_writer`. Каждый API проверяет `SESSION_USER` по закрытому registry. Runtime лишён сырого DML в intent/plan/resource/cluster/session/run/Operation/Effect/Attempt/binding, observation и Guard. Membership, SET ROLE и GUC не заменяют registry.

API принимает intent, создаёт scoped session, готовит/дополняет/печатает план, выводит Effect из item, предлагает Attempt, записывает observation и Guard, выполняет CAS reserve/marker/classification либо отмену Operation. Head lock блокирует новую работу по старой ревизии. После seal inventory неизменен; дайджест вычисляются сервером. На item существует не более одного Effect. Правило повтора остаётся правилом новой Attempt того же Effect. Guard связан с artifact authorization и policy intent, свежей observation и вычисленными дайджест; эти связи повторно проверяются перед reserve/marker. Owned Update сохраняет container/binding/UID/RV и ждёт текущий trust/key.

```sh
python3 -I -B conformance/operationstore/postgresql/admission.py --mutants --output <новый каталог>
python3 -I -B conformance/operationstore/postgresql/admission_extra.py --output <другой новый каталог>
```

Runner сам создаёт PostgreSQL без внешних конечная точка и удаляет свой контейнер. Первый набор — 52 GREEN и 20 убитых мутантов; второй — 10 GREEN и 3 отказа установки. Предварительный probe `001–006` повторил семь ошибочных трасс и успешный легальный контроль (всего восемь доходят до executing). Положительный путь использует отдельные LOGIN/API и настоящий SQL Witness submit/check/finalize; байты подписи остаются метаданные-фикстурой. Admin используется только для bootstrap/fault injection, не вместо Guard API.

Установка только оператором на выбранном одноразовом стенде, после `006` и `005`, при остановленных прежних writers и отсутствии незавершённого исторического dispatch. Ошибка откатывает DDL и ACL. Старые планы не получают seal, старые rows не квалифицируются автоматически; FK на новые Effects добавлены `NOT VALID`, исторические строки не переписаны. Это не online upgrade. Прежние Go writer baselines используют профиль до `007`; production wiring новых API ещё отсутствует. Выбран рабочий session API worker/observer с platform-owned cluster/scope, до ответа владельца на этот вариант.

Seal и SQL-маркер не являются разрешением внешнего I/O. Настоящие release signatures, TLS pin/PEP, общая dispatch gate/hold/scoped аренда интеграция, FW-03/FW-04 и промышленная миграция остаются отдельными задачами. Старые широкие права чтения не доказывают scoped confidentiality. Глобальный fence исторической схемы не заменён scoped аренда этим срезом.

<a id="008-authorizer-и-platform-fence-ad-01ad-02"></a>

### 008: Authorizer и platform fence (AD-01/AD-02)

[`008_admission_authority.sql`](008_admission_authority.sql) устанавливается после `007`. Закрывает runtime raw DML в `pipeline_security`, `evidence_objects`, fence/epochs и доступ к sequence epoch. `pipeline_authorizer` и `pipeline_coordinator` — отдельные роли и purpose/scope в registry; лишний EXECUTE у writer не подменяет их. [Handoff и evidence](../../handoff/ARCHIVE.md#handoff-implementation-admission-authority-2026-10-23.md).

Authorizer записывает метаданные внешней DSSE-проверки по operator-owned зеркалу bundle `release_authority`: pin/version, active/current policy, один signer и ограниченный срок. Сохраняются точные envelope/payload bytes. SQL не проверяет подпись или смысл JSON; настоящий Go verifier и независимый PEP ещё TARGET. Первый профиль отклоняет multi-signer policies. Уже записанные до установки подмены не обнаруживаются. Тестовые байты не являются реальным DSSE proof.

Coordinator выполняет CAS advance/renew глобальной исторической эпохи и server-timed аренда, с атомарным stable-command квитанция. Replay не продлевает аренда. Marker сериализуется с rotation/renewal через fence/epoch locks. Это не scoped production аренда. работник A больше не управляет глобальным fence.

```sh
python3 -I -B conformance/operationstore/postgresql/admission_authority.py --output <новый каталог>
```

Авторский результат — 2 RED на `007`, 15 GREEN, 4 mutants, 55 регрессий на `008`, 1 отказ установки без `007`; все контейнеры удалены, exit 0. Независимый повтор ожидается. TI-01 остаётся открыт по AD-03…AD-05: эфемерная session ещё связана с планом в `007`, lifecycle denial/cancel/status требует следующего среза по решениям `a20c0c1`.

AD-06 остаётся границей доверия: работник вставляет окончательный no-effect квитанция и может открыть retry того же Effect. Целевой Executor выполняет условную запись: owned Update по UID/`resourceVersion`, Create только при отсутствии объекта. Этот SQL-стенд Kubernetes не вызывает и эти предусловия не доказывает. Completion proof B09 не закрыт наблюдением прежнего RV.

<a id="009-release-scopecurrent-pin-и-явный-platform-coordinator"></a>

### 009: release scope/current pin и явный platform coordinator

[`009_release_authorization_scope.sql`](009_release_authorization_scope.sql) исправляет AU-01/AU-02/AU-03 из повторного ревью `008`. Установка после `008` на остановленном disposable стенде без admitted intents. Старые core rows сохраняются; legacy authorization без release_checks не квалифицируется. Попытка установки при уже принятых intent отказывает транзакционно.

Intake выводит зарегистрированную scope из owner/cluster/namespace и требует проверку Authorizer той же области по текущему pin, policy, signer, эпоха доверия и сроку. Guard повторяет эту проверку на record/reserve/marker. Убрана произвольная 10-минутная свежесть ArtifactAuthorization: valid_until равен заявленному signed notAfter в пределах срока signer. Проверка подписи/смысла DSSE и соответствия predicate целевому intent остаётся задачей Go verifier/PEP.

Для global fence нужна отдельная operator-owned platform_coordinators запись; одной coordinator-purpose рабочей области недостаточно. Используется выделенная platform scope, scoped epochs/leases по-прежнему TARGET. Перемещённые helpers и новый registry очищаются от всех фактических ACL, включая прямые LOGIN grants и DEFAULT PRIVILEGES, затем выдаются только public API permissions.

```sh
python3 -I -B conformance/operationstore/postgresql/release_scope.py --output <новый каталог>
```

Авторский результат: 3 RED на `008`, 17 GREEN, 6 mutants, 70 регрессий на `001–009`; два дополнительных ACL RED/GREEN и два отказа установки. Общий gate 11/11; GitHub-hosted run не наблюдался из-за отсутствия доступа к API. [Handoff и доказательства](../../handoff/ARCHIVE.md#handoff-implementation-release-scope-2026-10-26.md). Независимая приёмка `009` завершена в `f0b1b1e`: AU-01…AU-03 закрыты. TI-01 остаётся открыт. AD-03/AD-04/AD-05, per-Attempt coordinator sessions и новый Operation outcome ещё не входят в этот срез.

<a id="010-закрытие-допуска-отдельно-от-исхода-operation-ad-05"></a>

### 010: закрытие допуска отдельно от исхода Operation (AD-05)

[`010_operation_outcome.sql`](010_operation_outcome.sql) устанавливается после `009` без admitted plans. Неизменяемая `operation_closures` хранит первую причину отмены/замещения. Возможно отправленная неклассифицированная Attempt оставляет публичный статус `indeterminate` без terminal_at. Selected Witness финализация атомарно обновляет исход Operation; поздняя отмена не стирает успех, а текущее отсутствие не означает историческое NO_EFFECT.

Public step/finalizer wrappers берут head → Operation → plan → Attempt; прежние implementations остаются private. Удаляются фактические прямые и default ACL, затем public API выдаются только writer/controller capability. Ошибка проекции откатывает Attempt, журнал и selected proof в одной транзакции. Отказ установки сохраняет исходные определения, OID, owner, ACL и triggers. Это offline метаданные-профиль, не production upgrade или подписанный outcome.

```sh
python3 -I -B conformance/operationstore/postgresql/operation_outcome.py --output <новый каталог>
```

Авторский итог: 2 RED на `009`, 26 GREEN, 7 мутантов поведения/прав, 85 регрессий, 3 проверки установки и 3 их мутанта; current gate 11/11, actionlint exit 0. Workflow содержит отдельный шаг runner; hosted run не выполнялся. Независимая приёмка AD-05 выполнена Reviewer в `afd1b29`. AD-03/AD-04 и FSM Attempt этим срезом не меняются. [Handoff и evidence](../../handoff/ARCHIVE.md#handoff-implementation-operation-outcome-2026-10-26.md).

<a id="011-owner-search_path-и-регистрация-роли-по-oid"></a>

### 011: owner search_path и регистрация роли по OID

[`011_authority_hygiene.sql`](011_authority_hygiene.sql) применяется после `010` без admitted plans. Оператор квалифицирует текущие principal/platform записи по role_oid; это не реконструкция отсутствующей истории. Runtime должен совпасть по SESSION_USER name и OID. Переименование закрывает доступ, пересозданная роль не наследует прежнюю запись. Platform OID проверяется отдельно, а NAME-only legacy session body закрыт private ACL.

Все функции пяти managed schemas независимо от владельца, включая invoker helpers и triggers, получают pg_catalog первым, pg_temp последним; сохраняются только доверенные managed schemas. Отзыв TEMPORARY у PUBLIC — отдельная обязанность bootstrap каждой БД. Shadow-тест намеренно возвращает TEMP для усиленного отрицательного сценария.

```sh
python3 -I -B conformance/operationstore/postgresql/authority_hygiene.py --output <новый каталог>
```

Авторский итог после поправки HY-01 (`6819f93`): 4 RED на `010`, 7 GREEN, 8 mutants (включая прежний фильтр pipeline_owner), 4 установки, 111 регрессий; общий gate 11/11, actionlint exit 0. Новая CI-ступень добавлена; hosted run не наблюдался. Независимая приёмка `011` ожидается. AD-03/AD-04, новый общий store, crypto и роль OID в отдельном gate-профиле этой миграцией не закрываются. [Handoff и evidence](../../handoff/ARCHIVE.md#handoff-implementation-authority-hygiene-2026-10-26.md).

<a id="границы"></a>

### Границы

- Receipt пишет сам `pipeline_writer`, поэтому R2 для `failed_no_effect` ловит процесс, пропустивший доказательство, а не злонамеренного writer. `evidence_signature_valid` — записанная Controller проверка, а не криптография в БД (I31).
- В `001` связь с `attempt_transitions` отсутствует; `002` закрывает state/state_version, но не полный replay всех полей Attempt, типизированных причин и доказательств.
- В `002` проверены два исхода одной гонки CAS под READ COMMITTED и независимые Attempts. CAS остаётся за вызывающим; полный набор гонок FSM, store/scope/lease контракта и других isolation levels не покрыт.
- Завершение backend до COMMIT проверено; crash PostgreSQL/хоста, WAL durability и потеря ответа на COMMIT не проверены.
- `003` реализует только два Witness verdicts. API остальных исходов, scope/store/lease авторизация, полный replay полей и промышленная миграция остаются TARGET. Набор гонок `003` ограничен перечисленными порядками, не всеми комбинациями изменений доверия.
- Отказ `003` откатывает SQL-оператор; отдельного durable журнала отказов/security incidents здесь нет.
- `reconciled_absent` в этом профиле всегда требует Witness; ненаблюдённого варианта нет.
- TRUNCATE новых и прежних журналов закрыт только правами, как в 12.09: триггеры построчные.

<a id="012-устойчивый-план-session-attempt-и-coordinator-cancellation"></a>

### 012: устойчивый план, session Attempt и coordinator cancellation

[`012_attempt_sessions.sql`](012_attempt_sessions.sql) реализует решение владельца AD-03/AD-04 от 26.10.2026 поверх принятой `011`. План v2 не содержит эфемерную session/epoch; coordinator выдаёт grant с OID issuer/beneficiary. Каждая physical Attempt имеет отдельную неизменяемую session, новый Guard и привязку к epoch. Один plan на revision сохраняется.

`cancel_admitted_attempt(uuid,bigint,bigint,text)` доступна только coordinator/platform для `proposed` и `reserved`. Совместимая `cancel_proposed_attempt` остаётся строго для `proposed`. работник завершает только записанные Deny/NoOp через `finish_admitted_attempt`; универсальная `RecoveryBeforeDispatch` удалена. Обе отмены проверяют current epoch/CAS, `not_committed`, приоритет Deny/NoOp и предикат причины по часам/эпохе/голове БД под теми же head → Operation → plan → Attempt → fence locks, что reserve.

| Исходное состояние | Технические причины | Конечные причины |
|---|---|---|
| предложенный | SessionExpiredBeforeReserve, EpochChangedBeforeReserve, GuardAllowExpiredBeforeReserve | AuthorizationExpiredBeforeReserve, OperationCancelled, OperationSuperseded |
| зарезервированный | SessionExpiredBeforeDispatch, EpochChangedBeforeDispatch, GuardAllowExpiredBeforeDispatch | AuthorizationExpiredBeforeDispatch, OperationCancelled, OperationSuperseded |

Техническая отмена позволяет fresh Attempt/session/Guard. Конечные причины новые Attempt запрещают. `OperationSuperseded` требует голову ревизии N+1; одной записи closure недостаточно. Истечение авторизации отображается как `rejected` в `pipeline_api.operation_status`; историческая строка Operation сохраняет `cancelled` с точной причиной, без изменения старого CHECK. SE-02: техническая причина отклоняется, если уже истекла авторизация, есть закрытие или голова перешла на N+1: требуется явная конечная причина. `reject_expired_operation(OperationID, expected_version, expected_epoch)` доступна coordinator/platform при истёкшей авторизации и отсутствии живой Attempt. Каждая ранее отправленная Attempt должна быть `failed_no_effect`; неопределённая или иная отправленная работа блокирует отказ. Под head → Operation → plan → fence locks она пишет immutable `operation_rejections`, closure и публичный `rejected` атомарно. Отказ до первой Attempt и отказ после технической отмены больше не требуют менять историю Attempt. Маркер у `failed_no_effect` сохраняется как история; такой отказ прекращает право на следующий reserve, не объявляет прошлую Attempt неотправленной. При смешанной истории с UNKNOWN отказ запрещён; доказанные исходы не переписываются. Это API cleanup, а не процесс, автоматически отслеживающий expiry.

Отмена, доказательство, journal и проекция атомарны. Guard не записывается после отмены. Go FSM, диаграмма 09 и SQL FSM сохраняют общие переходы; `effect.Replay` принимает `proposed → cancelled`.

SE-01: runtime лишён DML на budget_accounts, budget_reservations, recovery_episodes и cooldowns, включая прямые LOGIN/column grants. Receipt допустим только после маркера и от реального LOGIN/OID привязанного работник. Это не доказывает внешний эффект. Решение владельца от 28.10 — вариант 2: резервирование и снятие бюджета остаются TARGET. Фикстурный резерв после отмены остаётся reserved; reserved_value не уменьшается. Это не заявляется выполненной гарантией.

В CI добавлен attempt_sessions.py. Predecessor RED обоих решений читается из неизменяемых evidence-пакетов с проверкой SHA-256; Git history native runner не нужна. `--only name[,name]` запускает подмножество, не весь профиль. Наличие отдельного aprime_gate отвергается до квалифицированного связывания ledger: общей runtime-схемы, PEP/TLS/Ed25519/DSSE, scoped lease/HA эта миграция не реализует. `001–011` и прежние evidence не переписаны. [Первое решение](../../handoff/ARCHIVE.md#handoff-implementation-attempt-sessions-2026-10-26.md); [матрица и SE-01](../../handoff/ARCHIVE.md#handoff-implementation-cancellation-matrix-2026-10-28.md); [отказ Operation и SE-02](../../handoff/ARCHIVE.md#handoff-implementation-operation-expiry-2026-10-28.md).

Исторический bootstrap после `012` не перезапускать: он восстанавливает широкие права `pipeline_writer`. Native runner проверяет каталог своего одноразового стенда, включая column grants.

SE-03: [отказ после доказанного failed_no_effect](../../handoff/ARCHIVE.md#handoff-implementation-no-effect-expiry-2026-10-28.md) сохраняет прежнюю отправку и доказательство, прекращая только дальнейшую admission.


<a id="новый-runtime-collection-profile-013"></a>

### Новый runtime collection profile (013)

`013_observation_bytes.sql` добавляет после 012 scoped/OID Witness gateway и неизменяемые payload/envelope bytes для настоящих Go-процессов. Старый `submit_evidence` сохраняет исторические профили, но отказывает новому профилю `deployment-read-v1` / `aprime-observation/v1`; новый gateway проверяет nonce, DB expiry, scope/key и атомарно сохраняет bytes и proof. Терминальная финализация всего collection profile запрещена до решения FW-04, включая legacy-shaped proof без byte row. Это функциональный профиль над исторической цепочкой, не единый production installer. Сама SQL не проверяет Ed25519.

Код, проверенные границы и NOT RUN kind/govulncheck — в [время выполнения переключения](../../handoff/ARCHIVE.md#handoff-implementation-witness-runtime-2026-10-28.md); запуск — в [conformance/observation](../../conformance/observation/README.md).

<a id="captured-response-и-last-issued-inspection-016"></a>

### Captured response и last-issued inspection (016)

`016_observation_matching.sql` устанавливается после `013–015` на явно owned, quiescent store без прежних v1 collection challenges. Добавляет immutable exact response bytes с атомарной записью signed answer и scoped per-Attempt ordinal. Latest-issued read не выбирает старый favorable proof, если новый unanswered, invalid или без body. Выдача использует NO KEY UPDATE, совместимый с FK KEY SHARE; инспекция — SHARE. SQL не подменяет проверку подписи и сравнение desired fields. Запрет `013` на terminal финализация collection profile сохранён. [Профиль и воспроизведение](../../conformance/observationmatch/README.md).

<a id="typed-nonterminal-selection-017"></a>

### Типичный нетерминальный отбор (017)

`017_observation_selection.sql` после 016 добавляет immutable метаданные selection и per-Attempt head/version. Scoped Controller API повторяет latest-round, Attempt/Operation/epoch/selection CAS и freshness под parent/Attempt/evidence/ trust locks; приложение заново проверяет actual signature/body в той же транзакции. Stable ID поддерживает только для чтения recovery потерянного COMMIT reply. Это не terminal proof: Attempt/Operation, budgets/holds и ResourceBinding не меняются, запрет 013 сохранён. SQL метаданные не подменяет криптографию. [Контракт и воспроизведение](../../conformance/observationselection/README.md).

<a id="qualified-observed-absence-terminal-consumer-018"></a>

### Квалифицированный потребитель терминала наблюдаемого отсутствия (018)

`018_observed_absence_finalization.sql` после 017 разрешает только новый qualified verifying → reconciled_absent путь: exact current selection, actual application signature/body recheck и SQL currentness/CAS под одним terminal transaction. State/journal/Operation projection, signature check и оба proof records атомарны. Old raw collection API всё ещё отказывает без нового qualified record. Attempt сохраняет NO KEY UPDATE, совместимый с FK KEY SHARE queued issuer. No historical NO_EFFECT, same-Effect retry, UID binding, hold/budget refund или external attestation. Существующие SQL 001–017 sources и evidence не меняются. [Контракт и воспроизведение](../../conformance/absencefinalization/README.md).

<a id="unsigned-outcome-preparation-reader-019"></a>

### Неподписанный считыватель результатов подготовки (019)

`019_absence_outcome_read.sql` после 018 добавляет только scoped Controller RC read API для qualified reconciled_absent proof. Проверяет terminal journal, selected proof/head/latest round, текущее доверие/check/freshness и возвращает exact bytes + frozen admitted context. Actual signature и independently retained CI context заново проверяются Go consumer. SQL 001–018 sources не меняются. Нет записи состояния/аттестации, signer, KMS, retry, release hold или refund. [Контракт и воспроизведение](../../conformance/outcomepreparation/README.md).

<a id="outcome-authority-and-exact-payload-freeze-020"></a>

### Полномочия на результат и точное замораживание полезной нагрузки (020)

`020_outcome_authority_freeze.sql` добавляет отдельные outcome SecurityOperator LOGIN/OID/scope, epoch/revision/policy mirror и immutable payload + audit event на Attempt. Actual external root/Witness/CI verification выполняется Go под RC locks. SQL сверяет context/raw bytes, payload SHA-256 и exact DSSE PAE SHA-256; equal replay сохраняет первый issuedAt и canonical command, conflict отказывает. Authority rotation/revoke сериализуется через head SHARE до payload COMMIT и не меняет Witness/artifact epoch. Historical lookup после lost COMMIT не выдаёт signing permission. KMS/signed envelope/publication ещё отсутствуют. SQL 001–019 sources и historical evidence не меняются. [Контракт и воспроизведение](../../conformance/outcomefreeze/README.md).

<a id="marker-backed-outcome-kms-signing-021"></a>

### Подпись KMS с поддержкой маркера (021)

`021_outcome_kms_signing.sql` добавляет отдельную signer capability, разово финансируемый outcome SecurityOperator лимит раундов, immutable write-ahead marker с двумя возможными KMS contacts и один accepted envelope + audit event на Attempt. Подтверждённый marker COMMIT предшествует I/O; потеря ответа не возвращает лимит и не разрешает повторный I/O по тому же marker. Explicit retry может подписывать только те же frozen bytes. Go повторяет actual root/Witness/ CI/frozen-byte проверки, KMS SPKI correspondence и ECDSA/DSSE verification под RC locks до acceptance COMMIT. SQL labels не являются криптографией. Historical envelope lookup не выдаёт signing grant или текущую CI assurance. SQL 001–020 sources не меняются; offline CI consumer/publication остаются отдельным gate. [Контракт и воспроизведение](../../conformance/outcomesign/README.md).
<a id="022-trust-state-publication"></a>

## Публикация 022 Trust-state

`022_trust_state_publication.sql` добавляет встроенные в владельца неизменяемые потоки, фактическое издательство LOGIN/OID/stream регистрация, ограниченные рейверы Witness и атомную коробку событий SecurityOperator. Только revoked/suspected снимок может быть опубликован отдельным сервисом Go. Первоначальная корневая криптография, текущие проверки источников и длительная монотонная локальная доставка являются обязательными при использовании; Только этикетки SQL не подтверждают подлинность подписи. См. `conformance/truststatepublish/README.md` и `handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.md` для резервирования и лимитов.

<a id="036-первая-приёмка-secureworkload"></a>

### 036. Первая приёмка SecureWorkload

Зарегистрированный LOGIN с ролью `pipeline_secureworkload_intake` получает политику и сохранённый контекст выпуска для повторной проверки в Go. Через `pipeline_api.admit_secureworkload` он атомарно записывает принятое намерение и наблюдаемые UID и поколение. В срок жизни домена запроса пара «домен управления, clientRequestID» и конверт выпуска могут соответствовать только одной такой приёмке. Историю обычной приёмки схема сохраняет без добавления UID задним числом.

Планировщик назначает Operation ID позднее. Функция `pipeline_api.read_secureworkload_operation` читает связь по намерению и ревизии только в области вызывающей приёмки. Состав полей, положительный контроль, пересоздание CR и конкурентные повторы проверяет локальный стенд. [SQL](036_secureworkload_intake.sql) · [Команды и критерии](../../conformance/releaseadmission/README.md#первая-приёмка-secureworkload)

<a id="037-принадлежность-попытки-принятому-поколению"></a>

### 037. Принадлежность попытки принятому поколению

После создания попытки LOGIN приёмки вызывает `pipeline_api.read_secureworkload_attempt(intent_id, revision, attempt_id)`. Функция сопоставляет сохранённое происхождение CR, запечатанный план, его операцию, эффект и попытку в области приёмки. Возвращает публичную запись с этими идентификаторами, UID и поколением, идентичностью хранилища и дайджест разрешения на выпуск. Для чужой области или несовместимых ревизии и попытки возвращается `23514`.

Сохранённая связь доступна для исторической проверки после принятия следующего поколения. Выдачу подписанного результата устанавливает отдельное чтение из схемы 028 под учётной записью подписанта. У штатного издателя статуса есть файловый экспорт и права на именованный объект Kubernetes. [Миграция](037_secureworkload_attempt.sql) · [Проверка с раздельными LOGIN](../../conformance/releaseadmission/README.md#попытка-принятой-операции)

<a id="038-закрытие-допуска-при-удалении-зарегистрированного-secureworkload"></a>

### 038. Закрытие допуска при удалении зарегистрированного SecureWorkload

Оператор назначает отдельному LOGIN группу `pipeline_secureworkload_retainer` и сохраняет его имя, OID, план и группу Kubernetes API в `pipeline_admission.secureworkload_retain_principals`. У этой роли одно прикладное полномочие — вызов `pipeline_api.retain_secureworkload(store_id, plan_id, observed)`. Шлюз сопоставляет наблюдение читателя с UID и первым поколением из 036, блокирует текущую ревизию и операцию и записывает первую квитанцию одновременно с закрытием. На повторе возвращает `already_closed`. При более раннем закрытии другим путём возвращает `closed_elsewhere` с исходным авторством. Классификация попытки остаётся у существующего механизма проекции. [Миграция](038_secureworkload_retain.sql) · [Испытание и требования к учётным записям](../../conformance/releaseadmission/README.md#автоматическое-закрытие-допуска-retain)

<a id="039-финализатор-для-зарегистрированного-uid"></a>

### 039. Финализатор для зарегистрированного UID

В профиле Retain v2 оператор заранее вносит физический кластер, UID, область, пространство имён, имя и API group в `pipeline_admission.secureworkload_lifecycles`. Вставка сериализована с первой приёмкой 036. Для подписанного профиля `aprime/deployment-template-bytes/v1` используется SHA-256 точных UTF-8 байтов строки `spec.deploymentTemplate`, включая переводы строк. Для профиля, подписывающего весь `spec` в представлении Go JSON, оператор указывает его точное имя в `full_spec_profile` при регистрации UID. Шлюз сравнивает имя из неизменяемого контекста релиза и проверяет один выбранный отпечаток. При несовпадении выбирается фаза `blocked`. После создания плана оператор привязывает отдельный LOGIN и его OID к плану и API group через реестр 038 и выдаёт группу `pipeline_secureworkload_finalizer`.

Шлюз `pipeline_api.manage_secureworkload_finalizer` использует зарегистрированную первичную БД и состояние операции. В фазе `pinning` новая попытка может быть предложена. Резервирование и первый маркер отправки требуют `pinned`, зафиксированного после именованного GET исходного UID с ключом контроллера. При удалении закрывается допуск исходного плана. Существующие бюджетные резервы, приготовления к отправке, неразобранные попытки и активные или карантинные привязки требуют отдельного решения их владельца. При безопасном Retain первичная БД сохраняет причину и время в фазе `releasing`. Следующий GET без ключа исходного UID подтверждает `released`. Фазу и время можно сверить по первичным снимкам из локального опыта. [Сценарии и команды](../../conformance/releaseadmission/README.md#финализатор-retain-v2)

<a id="040-retain-phase-version"></a>

### 040. Версия фазы Retain

Перед каждым именным GET контроллер читает `phase_version` зарегистрированного плана на первичной БД. Шлюз 040 сравнивает версию под блокировкой. При смене фазы он возвращает `retry` с версиями наблюдения и текущей фазы. Контроллер заново читает обе системы. Для каждого прохода выделено до 45 секунд, один запрос решения и не более одного PATCH. Проверки UID и `resourceVersion` остаются в условном PATCH.

При обновлении примените 040 и запустите обе реплики из новой сборки. Старые процессы не могут оформить решение без версии. Если от 039 унаследована фаза `released` при установленном ключе того же удаляемого объекта, 040 может заново открыть этап снятия после проверки закрытия плана и отсутствия незавершённой работы. Первая квитанция сохраняется. Фаза `blocked` продолжает требовать решения владельца плана. [Миграция](040_secureworkload_lifecycle_version.sql)

<a id="041-secureworkload-plan"></a>

### 041. Подготовка плана SecureWorkload

Отдельный LOGIN с назначением `planner` и ролью `pipeline_secureworkload_planner` вызывает `pipeline_api.prepare_secureworkload_plan`. До приёмки функция возвращает `Pending`. Под блокировкой текущей ревизии она проверяет привязку CR, хеш конверта и актуальность политики в БД. Для одного PlanID повтор возвращает идентификатор той же активной операции. Конфликт прерывает транзакцию. Роль не может добавлять ресурсы или фиксировать состав плана. [Миграция](041_secureworkload_plan.sql) · [Запуск](../../cmd/aprime-secureworkload-intake/OPERATIONS.md#plan)
