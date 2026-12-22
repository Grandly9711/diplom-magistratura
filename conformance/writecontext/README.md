# Контекст и полномочия записи попытки

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Функция блокирует контекст составного ключа и проверяет разрешение LOGIN, актуальную аренду и активность операции. Подтверждённый контекст нужен следующей записи.

**Что проверить**

Сверяйте отказ при истекшей аренде с положительным контролем при действующей. В обоих случаях фиксируйте идентичность работы.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Идентичность и версия | Идентификатор операции объединяет работу, идентификатор попытки выделяет один запуск. Версия помогает отличить повторное чтение от нового перехода. |
| Журнал эффекта | Запись перехода показывает, что сохранила БД. Неопределённый внешний эффект требует сверки состояния перед следующим решением. |

Реализация · [kernel.sql · write_api.require_scope](kernel.sql#L23)

Проверка или материалы · [run.py · main](run.py#L344)

[Определения](../../docs/wiki/entities.ru.md#attempt) · [Алгоритм](../../docs/wiki/workflows.ru.md#states)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/writecontext/run.py --help
```

<a id="record"></a>

<a id="write-контекст-перед-реализацией-attemptstore"></a>

## Write-контекст перед реализацией AttemptStore

**прототип TESTED**, 17.10.2026, база b03768b, PostgreSQL 18.6. Run5: **32 GREEN, 23/23 мутанты, 1 ожидаемый RED**, 1226 SQL calls, 18 подтверждённых server barriers, 112 function квитанция, cleanup true. Авторская проверка; независимой приёмки Reviewer нет.

Это следующий подготовительный срез после read adapter. Функция `write_api.lock_attempt_context` проверяет составной work key, отдельные write grants, актуальный claim/lease, Active Operation, active registration и Operation/Effect CAS под блокировками. Она **не пишет Attempt** и не реализует `AttemptStore.CommitAttempt`, Replay, retry eligibility, Guard или dispatch.

```sh
python3 -I -B conformance/writecontext/run.py --output /tmp/aprime-write-context-new
python3 -I -B conformance/writecontext/review.py --output /tmp/aprime-write-oracle-new
python3 -I -B scripts/check-historical-evidence.py --original-audit WRITE-CONTEXT
```

Нужны Python 3, Docker и уже установленный pinned PostgreSQL image прежнего стенда. Runner не скачивает образ, не принимает чужой конечная точка, создаёт только собственный контейнер без сети, портов и host mounts. Новый output обязателен. Из старого пакета используются неизменённые authority.sql, operator тестовые данные и transport; production SQL, core Go и принятые read-срезы не изменены.

<a id="права-транзакция-и-блокировки"></a>

### Права, транзакция и блокировки

`write_context_caller` даёт EXECUTE только публичной контрольная точка function. `read_security.write_scope_grants` — отдельный operator-managed ACL: существующий read grant в него автоматически не превращается. В тестовые данные оператор явно выдаёт grants и создаёт реальные LOGIN/OID mappings. Разные LOGIN с одинаковым WorkerID остаются разными principals; `SET ROLE` не меняет SESSION_USER. Direct DML/SELECT private tables и вызов private helper runtime запрещены.

Вызов требует primary, READ COMMITTED READ WRITE, synchronous_commit=on. Функции SECURITY DEFINER имеют fixed search_path и полные имена relations. Внешний ключ проверяется до захвата locks, затем берутся exclusive row locks:

```
gate → coordination claim → Operation → Effect
```

После ожидания заново разрешаются immutable membership и write authority; подмена другого gate не делается. Lease проверяется **после всех locks** по `clock_timestamp()`. Срок может истечь, пока запрос ждёт строку. Время начала транзакции/statement и timestamp до locks для этой проверки недостаточны. Различия времени описаны в [PostgreSQL Дата выхода](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-CURRENT), удержание row locks — в [явная блокировка](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS).

VOLATILE entry point делает fresh internal reads; private STABLE authorization helper получает снимок каждого вызывающего statement. Это намеренно другой профиль, чем общий STABLE снимок read API. Основание — [Функция волатильности](https://www.postgresql.org/docs/18/xfunc-volatility.html), результат проверен гонками с revocation/claim/CAS/retire/parent damage.

| SQLSTATE | Значение |
|---|---|
| PWC01 | Не подходит текущий transaction profile |
| PWC02 | Неполный/чужой key или authority, в том числе NULL CAS |
| PWC03 | Holder/epoch/lease, lifecycle или CAS не допускают контрольная точка |
| 55P03 | Настроенный lock_timeout сработал; готовый context не возвращён |

Locks сохраняются до конца caller transaction. В runner установлен lock_timeout 3s; отдельный сценарий использует 100ms и проверяет восстановление после отказа. Это проверка настроенного тайм-аут, **не** запрет пользователю изменить настройки. Будущий adapter/LOGIN policy должен задавать bounded waits и idle transaction тайм-аут. Зависший после успешного вызова caller всё ещё может удерживать gate.

<a id="что-доказывают-сценарии"></a>

### Что доказывают сценарии

Отдельные nowait probes проверяют удержание всех четырёх rows до COMMIT/ROLLBACK. Три wait/probe сценария проверяют каждую соседнюю пару в порядке locks. Lease истекает при ожидании на каждом уровне; server barrier подтверждён до expiry, затем server clock подтверждает expiry до release. Мутанты с ранним timestamp принимают этот просроченный claim, текущий вариант отказывает.

Гонки после начальной проверки меняют claim, CAS, retirement, write ACL или placement parent. Последняя — privileged damage injection, не runtime API переназначения placement. Вытесненный key/чужой parent не получает context. NULL Operation/Effect CAS проверены отдельно: SQL UNKNOWN не обходит сравнение. Соседний scope другого gate работает без ожидания, closed gate сохраняется в context как closed — контрольная точка не выдумывает Open/dispatch authority.

Полный raw inventory всех 14 tables читается отдельным operator session, без runtime filters/Replay/repair. Допустимые тестовые данные changes захватываются до разблокировки ожидающего запроса. Семантический mutant kill требует конкретного OracleFailure; чужой SQLSTATE/schema/permission/timeout/disconnect — setup error. Offline oracle review проверяет это на 8 injected outcome pairs, без новой БД.

<a id="граница-перед-реальным-writer"></a>

### Граница перед реальным writer

Возвращённый JSON — ephemeral context **в этой транзакции**, не durable квитанция, capability или разрешение использовать его позже. Lease и authority могут сразу устареть; caller может откатить транзакцию или изменить profile. Сценарий после контрольная точка меняет synchronous_commit=off и успешно завершает пустую транзакцию. Здесь нет обещания отказа при таком COMMIT и нет нового SG-01 fix. Будущий writer обязан интегрировать проверки со своим реальным write point.

Нет actual регистрация, полного schema/append-only protocol, согласования всех writers/lifecycle APIs, Attempt FSM/retry/journal consistency, accepted Intent или Plan-content validation, AttemptID uniqueness, криптографии, C5/release, TLS/парольного auth, HA или crash durability. Старые authority тестовые данные имеют синтетическую историю и не выдаются за валидные domain replay seeds. Первый Go write adapter и unchanged AttemptStore conformance остаются TARGET; UUID profile всё ещё несовместим с opaque тестовые данные без отдельного решения.

[Отчёт и self-review](../../handoff/ARCHIVE.md#handoff-implementation-write-context-2026-10-17.md).
