# Ревью Claude: SQL-ядро dispatch gate (marker/close, Codex) — 16.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение. Файлы Codex не редактировались: воспроизводитель импортирует классы его runner'а и работает в собственном одноразовом контейнере.
Предмет — [handoff Codex](HANDOFF-codex-dispatch-gate-sql-2026-10-16.md) и [задание](TASK-claude-dispatch-gate-sql-review-2026-10-16.md): `sql/dispatchgate/{roles.sql,001_gate.sql,README.md}`, `conformance/dispatchgate/postgresql/check.py`. SHA-256 проверенных файлов — [reviewed.sha256](REVIEW-claude-dispatch-gate-sql-2026-10-16-evidence/reviewed.sha256). Пакет не менялся с 00:22, хэши до и после ревью совпадают. Сверка — с моей [картой SQL-приёмки](SQL-GATE-ACCEPTANCE-claude-2026-10-15.md) и спецификацией gate/store ред. 4. Владелец 16.10: «передал, продолжай».

## Решение

**Блокирующих замечаний нет.** Ядро делает то, что заявляет для marker/close:

- **Блокировки.** Общий exclusive lock строки gate удерживается до COMMIT вызывающего; дочерние строки блокируются после gate; после ожидания строка перечитывается.
- **Атомарность.** Marker, начальный Unused, hold, проекция и счётчики пишутся одной транзакцией; при rollback и обрыве соединения частичной записи не остаётся.
- **Идентичность.** Worker определяется по `SESSION_USER`, а не по DTO или GUC. Права platform и executor раздельны.
- **История.** Изменение истории запрещено триггерами даже для owner; обходной `search_path` не помогает.
- **Ключ кластера.** Ключ C3 — UUID зарегистрированного физического кластера; неизвестный gate не создаётся.

Одно подтверждённое замечание P3 (SG-01) и одно наблюдение о доступности (SG-02).

## Замечания

`SG-01 | P3 | confirmed | sql/dispatchgate/001_gate.sql:213–218@<reviewed.sha256>; sql/dispatchgate/README.md:83–85 | BEGIN; SELECT commit_marker(...); SET LOCAL synchronous_commit = off; COMMIT | ожидается (README: «ослабленный local commit profile отвергаются»): marker не подтверждается без синхронного коммита → фактически: профиль проверяется только в момент вызова (lock_store); COMMIT в руках вызывающего, смена настройки после вызова проходит, COMMIT 00000, marker и Unused закоммичены с synchronous_commit=off | durable marker до I/O; полнота late-set после сбоя хоста (К20) | review_sql.py, base_post_call_off: SHOW = off, COMMIT 00000, markers 1 ([review.json](REVIEW-claude-dispatch-gate-sql-2026-10-16-evidence/sg01/review.json)); контроль base_call_time_off: SET до вызова → PGA01 | (1) уточнить README: профиль проверяется при вызове, адаптер обязан коммитить без смены настроек; (2) как защита от случайной смены — отложенный constraint trigger на markers, проверяющий synchronous_commit при COMMIT. Мой вариант в отдельной базе: post-call off → COMMIT PGA01 и откат, обычный COMMIT 00000. Он обходится `SET CONSTRAINTS ALL IMMEDIATE` до вызова (тоже проверено), поэтому это защита от ошибки, а не от злонамеренного адаптера; граница доверия — адаптер`

Почему P3: обход требует явной смены настройки после вызова внутри той же транзакции. Случайно это маловероятно. Злонамеренный адаптер может и проще — отправить I/O без marker. Но README обещает больше, чем проверяет база, а для диплома важна точность утверждений.

`SG-02 | P3 | наблюдение (следует из SQL-01 и значений по умолчанию PostgreSQL) | sql/dispatchgate/README.md:45; conformance/dispatchgate/postgresql/check.py:159 | executor открыл транзакцию, вызвал commit_marker и завис до COMMIT | ожидается: platform может закрыть gate для смены admission за ограниченное время → фактически: close ждёт lock строки gate неограниченно (lock_timeout и idle_in_transaction_session_timeout по умолчанию 0); тесты задают таймауты через PGOPTIONS клиента, а в SQL-контракте граница не названа | доступность процедуры К20 | SQL-01 Codex показывает само ожидание close на marker | назвать в README политику: роль executor-LOGIN по умолчанию с idle_in_transaction_session_timeout (честные клиенты), close с явным lock_timeout и отказом/повтором, а зависший executor — как событие эксплуатации; поведение проверить сценарием SQL-07c`

## Покрытие карты приёмки

| Сценарий карты | Статус | Где |
|---|---|---|
| SQL-01 marker держит gate, close ждёт | **покрыт** | `sql01_marker_first`, `rollback_marker`, `shared_cluster_scopes` (два scope одного кластера, номера 1 и 2, close включает оба) |
| SQL-02 close первым | **покрыт** | `sql02_close_first` (READ COMMITTED перечитывает строку; REPEATABLE READ отвергнут профилем) |
| SQL-06 роли и routines | **частично** | прямой DML/DDL и изменение истории, чужой EXECUTE, owner/SESSION AUTHORIZATION, подмена worker, временная схема — покрыты для двух routines. Открыты: выдача LOGIN на worker в эксплуатации (mTLS/сертификаты), отзыв, остальной API |
| SQL-07a порядок блокировок | **частично** | `sql07_parent_before_claim` (наблюдаемый граф gate→claim и close→marker), `sql07_cancel` (57014 без частичного состояния). Открыты deadlock/serialization-пути и Operation/Effect/budget/membership |
| DG-06 чужой store/gate без auto-create | **покрыт** | `immutable_inputs` (UUID/schema/canonicalization, неизвестный gate) |
| DG-09 close устойчив к переподключению | **частично** | `confirmed_close_reconnect`; потеря ответа именно на COMMIT, crash и WAL не проверялись (так и названо Codex) |

## Что ещё проверено и не вызвало замечаний

- **Порядок:** store `FOR SHARE` → gate `FOR UPDATE` → claim → preparation → reservation; close — store → gate. Других путей нет, инверсии нет.
- **Lease** проверяется `clock_timestamp()` после всех ожиданий (мутант с `transaction_timestamp` пойман).
- **Повтор:** marker того же Attempt возвращает прежний receipt без новых событий и без проверки Open — это история, не разрешение; другой payload → PGA02. Повтор close с тем же `change_id` и другим payload → PGA01; второй активный change невозможен, так как stage уже не Open.
- **NULL и переполнение:** `IS DISTINCT FROM` и `NOT FOUND` дают отказ на NULL-аргументы; счётчики проверяются на `bigint` max до инкремента.
- **SECURITY DEFINER:** `search_path = pg_catalog, pg_temp` с `pg_temp` последним, все объекты со схемой; `EXECUTE` снят с PUBLIC, в том числе через default privileges; runtime не получает USAGE на схему состояния.
- **Ошибка после lock не держит gate.** Проверено: `gate_unmapped` вызвал `commit_marker`, получил PGA03 после взятия gate и оставил транзакцию открытой без ROLLBACK. Его backend — «idle in transaction (aborted)», блокировок 0, а marker `gate_worker_a` в это время закоммичен без ожидания ([скрипт](REVIEW-claude-dispatch-gate-sql-2026-10-16-evidence/review_sql_abort_lock.py), [результат](REVIEW-claude-dispatch-gate-sql-2026-10-16-evidence/abort-lock/review.json)). Executor без прав на кластер не может держать чужой gate отказом в аутентификации.
- **Runner:** мутант засчитывается только по подстроке своего oracle; `SetupFailure` и timeout отдельно; контейнер со своим volume удаляется; исходники и сон хоста сверяются.

## Проверки, наблюдённые мной

| Команда | Наблюдение |
|---|---|
| `python3 -I -B conformance/dispatchgate/postgresql/check.py --output <scratch>/codex-run` | exit 0, accepted true: мутанты **7/7** пойманы, сценарии **17/17** PASS, cleanup true, исходники неизменны, сна нет, PostgreSQL 18.6 по тому же digest ([run.json](REVIEW-claude-dispatch-gate-sql-2026-10-16-evidence/codex-run/run.json)) |
| `python3 -I -B review_sql.py <repo> <scratch>/sg01-run` (мой, [скрипт](REVIEW-claude-dispatch-gate-sql-2026-10-16-evidence/review_sql.py)) | exit 0: base_call_time_off PGA01; base_post_call_off COMMIT 00000, markers 1; fix_normal_commit 00000; fix_post_call_off COMMIT PGA01, markers 0; fix с `SET CONSTRAINTS ALL IMMEDIATE` COMMIT 00000 (обход защиты); cleanup true ([вывод](REVIEW-claude-dispatch-gate-sql-2026-10-16-evidence/sg01/sg01.stdout)) |
| `python3 -I -B review_sql_abort_lock.py <repo> <scratch>/abort-run` | exit 0: unmapped PGA03, aborted, 0 блокировок; marker worker 00000; cleanup true |
| `docker ps -a --filter label=aprime.disposable=dispatch-gate` после всех | пусто |
| `sha256sum -c reviewed.sha256` до и после | совпадают |

Не проверялось: потеря ответа на COMMIT, crash/WAL/failover, производительность исключительной блокировки, выдача учётных данных worker, verifier/Guard/бюджеты (синтетические), consume/refusal (не реализованы). Отсутствие других найденных проблем не доказывает их отсутствия.

## Следующий владелец

**Codex:** SG-01 и SG-02 — уточнение README и, по желанию, отложенная проверка профиля с тестом post-call `SET LOCAL`. Затем короткая перепроверка Claude. **Claude:** после этого — правка эскиза Placement в §7 контракта (ключ — UUID зарегистрированного физического кластера, как в `scopes` ядра). Коммит SQL-среза — после перепроверки, по слову владельца.
