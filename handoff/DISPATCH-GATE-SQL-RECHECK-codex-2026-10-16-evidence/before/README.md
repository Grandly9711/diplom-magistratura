# PostgreSQL: изолированное ядро marker/close

Срез Codex, 16.10.2026. SQL-код выполняет ограниченную часть
[gate/store ред. 4](../../handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md):
общий cluster parent, атомарный marker и checkpoint закрытия.
Это **исполняемый conformance kernel с привилегированными fixtures**.
Он не является новой принятой базой operation store, migration для существующей
БД или реализацией Go `DispatchStore`/`GateChangeStore`. CLI его не подключает.
Утраченная SQL v1 не использована. Независимое ревью этого среза открыто.

## Договор и authority

`roles.sql` создаёт NOLOGIN owner и две NOLOGIN capability group роли.
`001_gate.sql` создаёт отдельные schemas; повторное применение отказывает.
Исполнять их следует только оператору нового одноразового стенда через runner.
Автоматической миграции runtime, подключения к пользовательской БД и
инициализации Open нет. Новая строка gate по умолчанию **closed**; квалификацию
Open(P0) здесь устанавливает только fixture, а не runtime API.

Решение по вопросу §4.1
[приёмочной карты Claude](../../handoff/SQL-GATE-ACCEPTANCE-claude-2026-10-15.md):
отдельный DB LOGIN на authenticated worker principal. Защищённая таблица
`principals` связывает `session_user` с WorkerID и purpose, а `executor_scopes`
с exact store/physical cluster/domain/placement/coordination. Общая group роль
даёт EXECUTE, но не назначает WorkerID/scope. `current_user` внутри SECURITY
DEFINER означает owner, поэтому для identity он не используется. Caller GUC,
WorkerID в аргументе и SET ROLE не заменяют `session_user`. Platform имеет
отдельный purpose и cluster authority, без EXECUTE marker. Runtime не получает
owner, DDL или прямой DML в state/history/authority таблицах.

Physical cluster — UUID операторской регистрации, общий FK-родитель scope.
Unique `(store, domain, cluster UUID, namespace, deployment)` не зависит от
строкового написания endpoint и не включает container. Это решение о ключах;
реальные enrollment, roster/TLS проверка и изменение membership отсутствуют.
Правку эскиза Placement в контракте выполняет его владелец после review.

## Две функции

| SQL API | Вход и порядок | Результат |
|---|---|---|
| `aprime_gate_api.commit_marker` | Full StoreIdentity, physical cluster и exact scope/Attempt/worker/claim, подготовленные gate/admission/Operation/Effect versions, command/Guard/reservation refs | Один immutable marker, начальный Unused event, hold, dispatch projection и tail/ledger в одной транзакции; либо отказ без частичных записей |
| `aprime_gate_api.close_for_change` | Full StoreIdentity, cluster, expected gate/admission generation, change ID и P0/P1 refs; authenticated platform LOGIN | Quiescing, новая gate version и append-only closure с текущими marker/scope/use checkpoints |

Обе сначала проверяют UUID/schema/canonicalization под совместимым SHARE lock
store identity, затем берут **exclusive row lock gate до caller COMMIT**.
Marker дальше берёт claim → prepared Attempt → reservation. В этой сокращённой
схеме нет отдельных Operation/Effect таблиц/locks: их версии — synthetic
preparation inputs, полная FSM/eligibility ещё не реализована. Child keys
разрешаются только под выбранным родителем. Lease проверяется через
`clock_timestamp()` после ожидания locks, не по началу транзакции.

При marker commit уже существующая fixture reservation только получает hold;
нового резервирования/дебета нет. Это surrogate accounting, не полноценные
budget/hold/finalization правила. `bindings` — сохранённый immutable synthetic
Plan/body/target/route snapshot. Caller не передаёт новое тело или `allowed=true`,
однако подписи и достаточность Guard этими таблицами не проверяются.

Возврат функции внутри `BEGIN` **ещё не подтверждает COMMIT**. Будущий adapter
должен дождаться успешного COMMIT, прежде чем возвращать портовый receipt.
Ошибка или неясный COMMIT даёт нулевой результат/ошибку на application boundary,
без blind retry. Adapter в этом срезе отсутствует. Exact marker/close replay
возвращает только исходную историческую запись; новый ledger event/hold не
создаётся. Replay marker также требует текущий authenticated claim key.
Истёкший lease не запрещает это историческое чтение, но запрещает новый marker.

**Marker и его receipt не дают I/O.** Consume, Refused, PEP и transport
отсутствуют; одноразовый fresh permit этим API не выдаётся. Close не означает
Drained, completion всего late-set или право менять admission. Abort, Changing,
resume, release и включение B3 также отсутствуют.

## Ошибки и профиль транзакции

| SQLSTATE | Смысл |
|---|---|
| `PGA01` | Известный conflict: pin/gate/CAS/preparation/claim/lease/profile/replay mismatch или исчерпание счётчика |
| `PGA02` | Повреждённый preparation snapshot исторического marker либо попытка изменить append-only history |
| `PGA03` | LOGIN не имеет authenticated worker/scope или platform/cluster authority |
| `42501` | Отказ самих PostgreSQL grants: прямой DML/DDL/чужой EXECUTE/смена роли |
| прочие, включая `57014`, `40P01`, `40001`, connection failure | Самостоятельные DB errors; не преобразуются в grant и не проглатываются/retry |

Будущее отображение первых трёх кодов — соответственно `ErrGateConflict`,
`ErrGateHistory`, `ErrGateAuthority`. Драйверного mapping здесь нет.
Текст ошибки не является протоколом. Поддерживается только READ COMMITTED,
primary, read/write, `synchronous_commit=on`, `fsync=on`. Старый snapshot,
replica и ослабленный local commit profile отвергаются. Это не приёмка
durability topology: WAL/host crash, replication/failover, backup rollback,
restore interlock, шифрование и mTLS требуют отдельных проверок.

SECURITY DEFINER функции имеют `search_path=pg_catalog,pg_temp`; имена state
объектов полностью квалифицированы. PUBLIC EXECUTE отозван в той же migration
transaction; частные helpers runtime недоступны. Runtime DML закрыт grants;
триггеры дополнительно запрещают update/delete/truncate history. Owner/DB host
компрометация и DDL-отключение trigger находятся вне этой локальной защиты.

Основания SQL-семантики:
[SECURITY DEFINER](https://www.postgresql.org/docs/18/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY),
[session_user](https://www.postgresql.org/docs/18/functions-info.html),
[READ COMMITTED после ожидания row lock](https://www.postgresql.org/docs/18/transaction-iso.html#XACT-READ-COMMITTED),
[pg_blocking_pids](https://www.postgresql.org/docs/18/functions-info.html).
Они объясняют выбранный механизм; результат среза основан на live-тестах ниже.

## Воспроизведение

Требуются Python 3 stdlib и Docker. Образ скачивается **отдельно**, runner
сам ничего не устанавливает и использует только digest:

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/dispatchgate/postgresql/check.py --output /tmp/aprime-sql-gate-new
```

Output должен отсутствовать. Runner не принимает DSN/имя чужого контейнера.
Создаётся новый контейнер со случайным именем, `--network none`, без ports и
host mounts. Каждый вариант получает отдельную database; все сессии работают
через `docker exec psql -U <LOGIN>`. Fixture test profile использует local trust
внутри изолированного контейнера: **проверены роли и SESSION_USER, не mTLS или
защита аутентификации production**. Cleanup удаляет только свой контейнер с
его volumes, сохраняет командные протоколы и PostgreSQL log.

Сначала семь ослабленных вариантов должны нарушить конкретный oracle (RED),
затем неизменённое ядро проходит baseline (GREEN). Migration/setup failure,
клиентский timeout и чужая причина отказа не принимаются за mutant kill.
Runtime-сессии управляют BEGIN/COMMIT сами. Тестовый observer подтверждает
blocker PID + `wait_event_type=Lock`; истечение срока ожидания — провал.

Сценарии: обе очередности marker/close, rollback и backend disconnect до commit,
fault на hold insert с полным rollback, grants и подмена worker, stale bindings,
исторический replay, истечение lease после начала транзакции, gate-before-claim,
cancellation, два scope одного кластера, независимость двух cluster parents,
transaction profile, append-only/search_path и reconnect после подтверждённого
close. Последний не выдаётся за потерю ответа именно на COMMIT или host crash.

Точные результаты и область приёмки — в
[handoff](../../handoff/HANDOFF-codex-dispatch-gate-sql-2026-10-16.md).
Обычный `go test ./...` этот Python/PostgreSQL набор не запускает.

## Следующая работа

Независимое review SQL/roles/scenarios → полноценные immutable preparation и
Operation/Effect/claim/membership/budget transactions → Go adapter с явной
семантикой ambiguous COMMIT → consume/refusal и transport → остальная DG/AC/B3
приёмка. Этот срез не замораживает новую SQL-базу и не открывает dispatch.
