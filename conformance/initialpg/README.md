# Go → PostgreSQL: первая попытка

**TESTED prototype, 17.10.2026, база 974b198.** Узкий адаптер
[`initialwriter`](../../internal/adapters/postgresql/initialwriter/writer.go)
вызывает экспериментальный `write_api.commit_initial_attempt` из предыдущего
SQL-среза. Он записывает только первый Proposed пустого Effect. Полный
`application.AttemptStore`, retry/Advance и production wiring остаются TARGET.

Адаптер использует стандартный `database/sql`; root go.mod не менялся.
Этот отдельный тестовый Go module закрепляет прежний pgx **v5.11.0**.
Проверено на Go **1.27.1**, PostgreSQL **18.6**, с `-race`.

## Контракт вызова

Composition root передаёт pool с настоящими полномочиями LOGIN и закреплённый
StoreIdentity в `initialwriter.New`. Lifecycle pool остаётся у вызывающего.
`CommitInitialAttempt(ctx, gate, AttemptCommit)` принимает scoped key, CAS и
AttemptID, без replacement aggregate/Plan/Input. Gate добавляет физического
родителя, которого нет в AttemptCommit; membership проверяет SQL.

Каждый вызов открывает собственную READ COMMITTED transaction. До data queries
явно выполняется `SET TRANSACTION READ WRITE`, затем фиксируются
`synchronous_commit=on`, `lock_timeout=3s`, `idle_in_transaction_session_timeout=10s`.
Один parameterized SELECT вызывает writer; nil возможен только после успешного
COMMIT и проверки cancellation. SQL сам строит Proposed/counter/genesis.
Это metadata commit, не разрешение на Kubernetes I/O.

Явный READ WRITE обязателен: pgx при `ReadOnly:false` оставляет access mode по
LOGIN default. Исходная версия адаптера с read-only LOGIN получила PWC01 во
всех 13 live cases. **GIW-01 (P3) воспроизведён и исправлен**; этот rejected run
сохранён, удаление исправления снова даёт ожидаемый отказ.

В пределах prototype принимаются canonical lowercase UUID без aliases,
положительные PostgreSQL integer store versions, current epoch и
ExpectedEffectVersion=0. SQL отдельно проверяет actual LOGIN/OID, write ACL,
lease, CAS и retained context. WorkerID не является credential.

Любая ошибка сохраняет original cause. SQLSTATE доступен через driver's
`SQLState() string`; универсального mapping в ошибки полного AttemptStore здесь
нет. Любая ошибка COMMIT, включая известный deferred refusal, получает также
`initialwriter.ErrUnconfirmed`. Cancellation после подтверждённого COMMIT тоже
возвращает ErrUnconfirmed. Перед COMMIT ошибки приводят к rollback; соединение
освобождается. Автоматического retry нет. database/sql может повторять acquisition/
Begin до business call; внутри transaction write повторно не вызывается.

## Наблюдаемые проверки

Финальный **run7: 13 live cases / 14 test receipts**, без SKIP. Runtime writer
работает через реальные pgx LOGINs; отдельный существующий Go reader восстанавливает
состояние и сравнивает его с typed `application.ProposeAttempt`, построенным до SQL.

| Проверка | Результат |
|---|---|
| Create, SSA Update, closed gate | Exact Proposed + Effect v1 + genesis; closed не выдаёт dispatch |
| Raw footprint | Все 16 таблиц; один target counter, одна Attempt/genesis, соседние Effect и retained context/ACL неизменны |
| Actual LOGIN/ACL, stale CAS, expired lease | PWC02/PWC03, без записей |
| Journal trigger failure | PIF01, Attempt/counter не сохраняются |
| Successful replay | Новый явный вызов получает PWC03, история не меняется |
| Driver fault до COMMIT | Actual ROLLBACK, ErrUnconfirmed, fresh read видит empty Effect |
| Driver fault после actual COMMIT | ErrUnconfirmed, fresh read видит Proposed; явный повтор отказан |
| Cancellation после COMMIT | ErrUnconfirmed + context.Canceled, запись восстанавливается |
| Deferred commit failure | PIA04 + ErrUnconfirmed, записи откатились |
| Profile/pool lifecycle | Перед write: on/READ COMMITTED/READ WRITE/3s/10s; после вызова pool с единственным соединением пригоден, LOGIN defaults восстановлены |

**Runs8–10: 3/3 live negative controls** через временные Go overlays:
удаление explicit READ WRITE и выключение synchronous_commit дают PWC01;
игнорирование COMMIT error ошибочно возвращает nil, что ловит AfterCommitError.
**Ещё 1/1 unit control** удаляет deferred rollback: scripted driver обнаруживает
неосвобождённую transaction. Это не SQL/authentication evidence.

Root suite содержит **22 writer test receipts** (4 top-level + subtests).
Build/vet/gofmt/race, nested driver vet и восемь прежних packet auditors —
**13/13**. Root: 18 тестируемых packages, один прежний optional legacy Groovy
SKIP; packages без тестов не считаются проверенными. Live cases SKIP не имеют.

```sh
python3 -I -B conformance/initialpg/run.py --output /tmp/aprime-initial-go-new
python3 -I -B conformance/initialpg/run.py --variant inherit_read_only --output /tmp/aprime-initial-go-negative-new
python3 -I -B conformance/initialpg/review.py --output /tmp/aprime-initial-go-review-new
python3 -I -B conformance/initialpg/verify.py --output /tmp/aprime-initial-go-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-INITIAL-WRITER
```

Другие варианты runner: `without_sync_profile`, `ignore_commit_error`.
Нужен новый output, Go/Docker и уже установленный pinned PostgreSQL image.
Runner не принимает чужую БД, не скачивает image, не публикует ports, не монтирует
host paths. Все свои контейнеры удалены с volumes; host suspension не обнаружен.

Ошибка после COMMIT — **driver fault injection после реального COMMIT**, не
обрыв TCP. Не испытаны network loss, WAL/disk crash, HA/restore, TLS/password,
production connection/timeout policy. 3s/10s — настройки prototype; composition
root обязан задавать deadline, эти настройки не ограничивают любой COMMIT wait.
Доверенный adapter сохраняет профиль, однако SQL deferred trigger отдельно
не защищает от caller, который меняет constraints/settings. Private records
создаёт operator fixture; immutable acceptance/enrollment ещё не реализованы.
Сигнатуры, Guard, C5/dispatch, процессы и Argo этим срезом не добавлены.

Авторское ревью Implementation завершено; независимой приёмки Reviewer нет.
[Отчёт](../../handoff/ARCHIVE.md#handoff-implementation-go-initial-writer-2026-10-17.md).
