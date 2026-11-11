# PostgreSQL AttemptReader: чтение истории без GateKey

**TESTED prototype**, 17.10.2026, база **3564c7b**. Новый
[`attemptreader`](../../internal/adapters/postgresql/attemptreader/reader.go)
реализует consumer-owned `application.AttemptReader`. `AttemptQueryService`
может восстановить metadata после неподтверждённой записи, передавая только
AttemptKey. Runtime composition root и полный AttemptStore ещё не реализованы.

Root использует стандартный database/sql без новых зависимостей. Этот отдельный
Go module закрепляет прежний pgx **5.11.0**. Проверено на **Go1.27.1 / PG18.6**
с race binary. Авторская проверка Implementation; независимой приёмки Reviewer нет.

## Read contract

`attemptreader.New(pool, expectedStore)` выполняется без I/O. Pool, LOGIN, TLS,
primary endpoint, deadlines и lifecycle принадлежат composition root.
`LoadAttempt(ctx,key)` открывает собственную read-only READ COMMITTED transaction,
выполняет один fixed parameterized SELECT, проверяет документ и COMMIT. Любая
ошибка, включая COMMIT/cancellation, возвращает zero snapshot без retry.
database/sql может повторить acquisition/Begin до business query.

Новый SQL API `read_api.load_attempt_document` принимает **11 аргументов** и
разрешает физического родителя из полного domain/placement/scope tuple. Затем
существующий read kernel проверяет actual SESSION_USER OID, scoped grant,
store/schema/canonicalization pin, весь key и текущий worker/epoch. Expired lease,
closed Operation/gate и retired registration не стирают историческое чтение.
Заменённый claim отвергает старый key; новый holder читает сохранённую историю.

SQL wrapper и прежние вложенные функции — STABLE. Parent lookup и projection
используют один statement snapshot. Принцип описан в
[документации PostgreSQL18](https://www.postgresql.org/docs/18/xfunc-volatility.html);
локальная гонка ниже проверяет именно этот путь.

Транспорт переиспользует strict `aprime.witness-finalization-read/v1` envelope:
в нём реальные Work/Gate/journal, а **record всегда null**. Внутренний zero-UUID
selector прежней projection не резервирует ID и не отбирает историю; selected
completion очищается даже тогда, когда zero UUID — настоящий AttemptID.
Существующий codec восстанавливает Effect через Replay и сравнивает projection.
Существующий AttemptQueryService проверяет key/Plan/intent/placement локально,
без второй DB query. Adapter возвращает только Work.

Это чтение metadata. `succeeded` в истории — сохранённое состояние, не проверка
подписи, содержимого proof или результата Deployment. Новая функция по-прежнему
зависит от прежней finalization projection, включая её внутренний SELECT
completion; семантическая проверка completion в этом API не выполняется.

## Профиль идентификаторов

SQL prototype использует native UUID. Store и все ID в AttemptKey должны быть
canonical lowercase UUID; versions — положительные PostgreSQL integer.
Opaque key, uppercase alias или UUID mapping перед DB не вводятся. Core сохраняет
прежний общий контракт opaque references. Это ограничение adapter profile,
а не изменение production identity policy.

AttemptID для `AttemptQueryService.ReadAttempt` не передаётся в SQL: он выбирается
из уже проверенной полной истории. Поэтому отсутствующий opaque selector тоже
даёт NotRecorded. Это только наблюдение одного scoped read, не proof отсутствия
внешнего эффекта и не разрешение повторить write.

## Проверка

**Run2: 21 live case / 22 PASS receipts**, 19.464s, без SKIP/suspend. Семь
принятых PG runs сохранили **147 function receipts**: exact server body, owner,
SECURITY DEFINER, search_path, execute ACL и volatility. Все свои контейнеры
удалены с volumes. Runner не принимает чужой endpoint, не скачивает image,
не публикует ports и не монтирует host paths.

| Сценарии | Наблюдение |
|---|---|
| Empty / Proposed / Update | Exact typed context/history, включая MaxInt64 revision и opaque UID/RV |
| MultiUnknown | Cancelled predecessor + новый UNKNOWN сохранены; доступны оба Attempt |
| Succeeded | Metadata читаются без finalization receipt; это не Verified verdict |
| ZeroCompletion | Реальный zero-UUID Attempt и malformed completion не ломают metadata read |
| Expired / Closed / Completed / Retired | История доступна; lease/state/grants не меняются |
| ReplacedClaim | Старый key PRA03, новый holder видит прежнюю историю |
| ForeignLOGIN / WrongScope / WrongPlan / MissingEffect | PRA03 и zero result; missing Effect не становится NotRecorded |
| ForeignDomain | Другой logical store с такими же local IDs читается только своим actual LOGIN |
| CorruptHistory | Projection без genesis отвергается codec/Replay, не ремонтируется |
| CommitError | Ошибка драйвера после настоящего read-only COMMIT даёт zero result |
| PrivateTables | Direct SELECT/UPDATE и SET ROLE owner получают 42501 |
| AmbiguousWrite | Настоящий initialwriter COMMIT + driver error; новый read-port восстанавливает Proposed |
| Snapshot | Parent/context меняются оператором после server-confirmed barrier; текущий read видит старый целый снимок, следующий — новый |

Для обычных cases сверяются все **16 raw tables**, включая соседние записи.
Pool с MaxOpenConns=1 пригоден после каждого outcome; исходные serializable/
READ WRITE defaults восстановлены. Snapshot case отдельно проверяет состояние
после operator change и отсутствие последующих изменений от fresh read.

**6/6 live controls:** READ WRITE и Repeatable Read → PRA02; игнорирование
COMMIT error → ошибочный usable result; неверный parent → PRA03 в ForeignDomain;
неочищенный completion → codec refusal в ZeroCompletion; VOLATILE wrapper →
PRA03 после подтверждённой parent race. Последние controls ловят отказ валидному
чтению, не успешную несанкционированную запись. Два server barriers подтверждены
pg_blocking_pids: baseline и VOLATILE control.

Root reader suite: **21 test receipts** (3 top-level + subtests), включая
Rows/Close/cardinality, malformed document/context, ErrBadConn, COMMIT и
cancellation. Общие build/vet/gofmt/race, nested vet и 9 прежних auditors:
**14/14**. 19 тестируемых root packages, один прежний optional legacy Groovy
SKIP; packages без тестов не считаются проверенными. Live SKIP отсутствуют.

**AR-01 | P3 | fixed fixture:** run1 повторно использовал Guard/reservation refs
при построении второй Attempt. Доменное ядро отказало до БД. Rejected run сохранён;
у каждой Attempt теперь свои refs. Это ошибка фикстуры, не дефект runtime reader.

```sh
python3 -I -B conformance/attemptpg/run.py --output /tmp/aprime-attempt-read-new
python3 -I -B conformance/attemptpg/run.py --variant volatile_wrapper --output /tmp/aprime-attempt-read-negative-new
python3 -I -B conformance/attemptpg/verify.py --output /tmp/aprime-attempt-read-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-ATTEMPT-READER
```

Другие variants: read_write, repeatable_read, ignore_commit_error, wrong_parent,
selected_completion. Нужны новый output, Docker/Go и заранее установленный pinned
PostgreSQL image. Setup/build/crash/timeout/SKIP не считаются mutant kill.

Operator fixtures не реализуют immutable acceptance/enrollment. Parent swap —
fault injection для MVCC, не production membership protocol. Completion errors
инъецируются в driver после actual COMMIT; реальный TCP loss, crash/WAL/HA,
TLS/password не проверялись. Подписи/Guard/C5, процессы и Argo не добавлены.
Unchanged `conformance/attemptstore.Run/RunQueryRecovery` на SQL **NOT RUN**:
полный writer/retry/Advance и общий opaque-key profile остаются TARGET.
