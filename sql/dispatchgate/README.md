# SQL-хранилище допуска на отправку

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Хранилище регистрирует участников, состояния маркера и расходование разрешения. Переходы проверяют область и инкарнацию участника.

**Что проверить**

Сопоставьте квитанцию расходования с состоянием gate и журнала. Доказательство эффекта предоставляет следующий этап наблюдения.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Заранее заданные параметры | Цель, digest разрешённого образа, план и полномочия участника задают область решения. Сравнивайте с запрошенной операцией до исполнения. |
| Запись допуска | Идентификатор попытки или маркера связывает решение с журналом отправки. Фактическое состояние ресурса устанавливается последующим наблюдением. |

Реализация · [001_gate.sql · aprime_gate.reject_history_mutation](001_gate.sql#L210)

Проверка или материалы · [roles.sql](roles.sql)

[Определения](../../docs/wiki/entities.ru.md#plan) · [Алгоритм](../../docs/wiki/workflows.ru.md#admission) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/dispatchgate/postgresql/check.py --help
```

<a id="record"></a>

<a id="postgresql-изолированное-ядро-dispatch-gate"></a>

## PostgreSQL: изолированное ядро dispatch gate

Срез Implementation, 16.10.2026. SQL-код выполняет ограниченную часть [gate/store ред. 5](../../handoff/ARCHIVE.md#dispatch-gate-store-boundary-implementation-2026-10-15.md): общий cluster parent, marker/consume/refusal, контрольная точка закрытия и переходы roster/incarnation по К22/К23. Срез 38/20 независимо рассмотрен и воспроизведён [Рецензент](../../handoff/ARCHIVE.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md), блокирующих замечаний нет, commit `0e9b83d`. Исправления SR-02…05 ниже независимо перепроверены Reviewer (42/26), commit `a378206`. По SR-01 отдельная роль приостановки добавлена кандидатом К24: [миграция 002 и её приёмка](README-SUSPENDER.md). Ниже описан базовый `001_gate.sql`; после 002 право suspend получает отдельная роль, а platform его теряет. К24 проверен саморевью Implementation по поручению владельца; независимое review Reviewer этим не подменяется. Это **исполняемый conformance kernel с привилегированными тестовые данные**. Он не является новой принятой базой operation store, migration для существующей БД или реализацией Go `DispatchStore`/`GateChangeStore`. CLI его не подключает. Утраченная SQL v1 не использована. Исходный срез рассмотрен Reviewer без blockers. Ответ на SG-01/02 описан в [перепроверке Implementation](../../handoff/ARCHIVE.md#review-response-implementation-sql-sg01-sg02-2026-10-16.md); SG-01/02 закрыты независимой перепроверкой в review выше.

<a id="договор-и-authority"></a>

### Договор и authority

`roles.sql` создаёт NOLOGIN owner и две NOLOGIN capability group роли. `001_gate.sql` создаёт отдельные schemas; повторное применение отказывает. Исполнять их следует только оператору нового одноразового стенда через runner. Автоматической миграции runtime, подключения к пользовательской БД и инициализации Open нет. Новая строка gate по умолчанию **закрытый**; квалификацию Open(P0) здесь устанавливает только тестовые данные, а не runtime API.

Решение по вопросу §4.1 [приёмочной карты Reviewer](../../handoff/ARCHIVE.md#sql-gate-acceptance-reviewer-2026-10-15.md): отдельный DB LOGIN на authenticated работник principal. Защищённая таблица `principals` связывает `session_user` с WorkerID и purpose, а `executor_scopes` с exact store/physical cluster/domain/placement/coordination. Общая group роль даёт EXECUTE, но не назначает WorkerID/scope. `current_user` внутри SECURITY DEFINER означает owner, поэтому для identity он не используется. Caller GUC, WorkerID в аргументе и SET ROLE не заменяют `session_user`. Platform имеет отдельный purpose и cluster authority, без EXECUTE marker. Runtime не получает owner, DDL или прямой DML в state/history/authority таблицах.

SR-01: в kernel одна платформенная capability group выполняет close/refuse/ suspend/roster/generation. К24 в [контракте 5.13](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.ru.md) задаёт отдельную runtime роль только для suspend_untrusted с типизированным наблюдением, без права reopen/roster/membership и без CAS по gate_version. В базовом 001 этой роли и проверки полного наблюдения нет; additive [002_suspender.sql](002_suspender.sql) вводит их отдельно. Текущие платформенные права среде выполнения «NeGNU SHUE» не выдаются. Detector, локальный PEP-отказ и durable pending storage отсутствуют. Результаты 42/26 ниже относятся к 001; для К24 есть отдельный runner 13 новых/14 мутантов/35 совместимых регрессий.

Physical cluster — UUID операторской регистрации, общий FK-родитель scope. Unique `(store, domain, cluster UUID, namespace, deployment)` не зависит от строкового написания конечная точка и не включает container. Это решение о ключах; реальные регистрация, roster/TLS проверка и изменение scope membership отсутствуют. Смена версии roster реализована под parent lock; full roster и основание доверенной платформы сохраняются в журнале. Это не удостоверение сети самой БД. Эскиз Placement контракта 5.11/5.12 рассмотрен отдельно.

<a id="sql-api"></a>

### SQL API

| SQL API | Вход и порядок | Результат |
|---|---|---|
| `aprime_gate_api.commit_marker` | Full StoreIdentity, physical cluster и exact scope/Attempt/worker/claim, подготовленные gate/admission/Operation/Effect versions, command/Guard/reservation refs | Один immutable marker, начальный Unused event, hold, dispatch projection и tail/ledger в одной транзакции; либо отказ без частичных записей |
| `aprime_gate_api.close_for_change` | Full StoreIdentity, cluster, expected gate/admission generation, change ID и P0/P1 refs; authenticated platform LOGIN | Quiescing, новая gate version и append-only closure с текущими marker/scope/use checkpoints |
| `consume_dispatch_use` | Executor LOGIN, exact marker и новый invocation ID; scope/claim/preparation разрешаются из истории | Единственный переход Unused → UseAuthorized с append-only event и ledger; replay всегда отказывает |
| `refuse_unused_dispatch` | Отдельный platform drainer, exact marker | Unused → Refused с store-derived proof после закрытия, инвалидации gate/roster/incarnation или вытеснения claim; expiry недостаточно; повтор возвращает только историю |
| `change_roster` | Platform LOGIN, expected roster/incarnation, полный roster и основание тех же backend без перезапуска | CAS roster_version под gate lock + actor/basis/digest journal; старый Unused не потребляется и доступен refusal; выданные permits остаются late |
| `suspend_untrusted` | Platform detector, exact cluster и UID/TLS/generation mismatch observation | SuspendUntrusted текущего gate, incident journal, утрата квалификации и recheck scope; старый gate CAS не теряет observation |
| `announce_generation` | Platform LOGIN, expected/new incarnation и основание восстановления/клонирования | Закрытый gate без квалификации, recheck всех scope; Unused → Refused, потреблённые сохраняют UseAuthorized и получают UNKNOWN classification work |

Все сначала проверяют UUID/schema/canonicalization под совместимым SHARE lock store identity, затем берут **exclusive row lock gate до caller COMMIT**. Marker дальше берёт claim → prepared Attempt → reservation. В этой сокращённой схеме нет отдельных Operation/Effect таблиц/locks: их версии — synthetic preparation inputs, полная FSM/eligibility ещё не реализована. Child keys разрешаются только под выбранным родителем. Lease проверяется через `clock_timestamp()` после ожидания locks, не по началу транзакции.

При marker commit уже существующая тестовые данные reservation только получает hold; нового резервирования/дебета нет. Это surrogate accounting, не полноценные budget/hold/finalization правила. `bindings` — сохранённый immutable synthetic Plan/body/target/route снимок. Caller не передаёт новое тело или `allowed=true`, однако подписи и достаточность Guard этими таблицами не проверяются.

Возврат функции внутри `BEGIN` **ещё не подтверждает COMMIT**. Будущий adapter должен дождаться успешного COMMIT, прежде чем возвращать портовый квитанция. Ошибка или неясный COMMIT даёт нулевой результат/ошибку на application boundary, без слепой повтор. Adapter в этом срезе отсутствует. Exact marker/close replay возвращает только исходную историческую запись; новый ledger event/hold не создаётся. Replay marker также требует текущий authenticated claim key. Истёкший аренда не запрещает это историческое чтение, но запрещает новый marker.

Receipt `suspend_untrusted` разделяет `incident_ref` — active incident на момент этого committed перехода — и `request_id` новой observation. Второе observation не заменяет действующий incident; оно получает собственную строку журнала и новую gate_version. Exact replay возвращает сохранённый исторический квитанция, для текущего состояния требуется authoritative read.

**Marker и его квитанция не дают I/O.** Consume проверяет сохранённые roster_version/cluster_generation под тем же gate lock, затем current claim, аренда, полную историю use, immutable preparation и hold. Свежий успех может служить разрешением только после подтверждённого caller COMMIT; положительный replay/reload отсутствует. Синтетическая подготовка не заменяет настоящие Guard/trust/clock/release/ownership use-site проверки: production-путь потребления и I/O не подключён, PEP/transport отсутствуют.

Close и лёгкая смена roster не отзывают выданное разрешение. Объявление инкарнации не доказывает завершение запроса: `unknown_outcomes` — отдельная append-only очередь классификации, не изменение use history или прежнего verdict. Holds/reservations сохраняются. `scopes.needs_recheck` представляет инвалидацию связей этого kernel; реальные Witness/authorization bindings пока отсутствуют. Qualification по умолчанию NULL, Open с её тестовые данные-ref задаётся только привилегированным тестом. Ни requalification, ни обычного/recovery resume нет. Существующий incident не очищается объявлением поколения.

Смена roster допустима только при подтверждённых платформой тех же экземплярах apiserver и отсутствии перезапуска; SQL принимает её основание от отдельной доверенной роли и хранит его, не проверяет платформенную топологию. Иные смены требуют К20/К19. Старые manifest/certificate обязаны связывать roster_version; их схемы/verifier в kernel ещё нет. Retired, запрет передачи адреса до completion late-set, canonical clusterIdentity codec и полный registry не реализованы. Close не означает Drained или право менять admission. Abort, Changing, release и включение B3 также отсутствуют.

<a id="ошибки-и-профиль-транзакции"></a>

### Ошибки и профиль транзакции

| SQLSTATE | Смысл |
|---|---|
| `PGA01` | Известный conflict: pin/gate/CAS/preparation/claim/lease/profile/replay mismatch или исчерпание счётчика |
| `PGA02` | Неполная/несогласованная use history, повреждённый preparation/hold снимок либо попытка изменить append-only history |
| `PGA03` | LOGIN не имеет authenticated worker/scope или platform/cluster authority |
| `42501` | Отказ самих PostgreSQL grants: прямой DML/DDL/чужой EXECUTE/смена роли |
| `55P03` | Платформенный API не дождался lock: переход не подтверждён; для suspend действует обязательное сохранение и повтор observation ниже |
| прочие, включая `57014`, `40P01`, `40001`, connection failure | Самостоятельные DB errors; не преобразуются в grant и не проглатываются/retry |

Будущее отображение первых трёх кодов — соответственно `ErrGateConflict`, `ErrGateHistory`, `ErrGateAuthority`. Драйверного mapping здесь нет. Текст ошибки не является протоколом. При **вызове** проверяются READ COMMITTED, primary, read/write, `synchronous_commit=on`, `fsync=on`. Caller может позже изменить synchronous_commit в той же транзакции. Отложенные constraint triggers на новых marker, closure, terminal use и cluster event повторяют проверку: post-call off обычно даёт COMMIT PGA01 и полный откат. **Это защита от ошибки, не граница безопасности:** caller может выполнить SET CONSTRAINTS ALL IMMEDIATE и после ранней проверки переключить настройку. Этот обход показан отдельным PASS witness. Будущий доверенный adapter должен владеть соединением/транзакцией, не передавать их caller, сохранять профиль до подтверждённого COMMIT и не запускать I/O при ошибке/неясном исходе. Adapter ещё не реализован. Это не приёмка durability topology: WAL/host crash, replication/failover, резервная копия откат, restore interlock, шифрование и mTLS требуют отдельных проверок.

Первый профиль доступности: реальные **Исполнитель LOGIN** при provisioning получают `idle_in_transaction_session_timeout=5s`, platform LOGIN — `lock_timeout=2s`. Defaults NOLOGIN group не наследуются как настройки LOGIN. Runner задаёт их конкретным LOGIN, а не скрывает в PGOPTIONS. `close_for_change` дополнительно устанавливает lock_timeout=2s на время функции, даже при caller-side lock_timeout=0. При длительном ожидании close возвращает 55P03 без Quiescing; новый вызов — явное решение caller, без автоматического retry. Idle-тайм-аут завершает оставленную idle-транзакцию с откат. Активный SQL он не ограничивает: test client отдельно имеет statement_timeout=15s, production adapter обязан задать свой предел. LOGIN defaults также USERSET и защищают от зависания честного клиента, не от произвольного SQL, выключающего настройки. Общего SLO или fencing внешнего запроса эти ограничения не дают.

Все platform API могут получить 55P03 из-за LOGIN lock_timeout, включая refuse/change_roster/suspend/announce; только close дополнительно закрепляет предел на функции. Ошибка не подтверждает запись события или закрытие gate. Для **suspend_untrusted** caller обязан надёжно сохранить pending observation с исходными request_id/payload и повторять её после временного отказа до подтверждённого COMMIT/receipt. При перезапуске pending не должен теряться. Пока подтверждения нет, detector прекращает собственные новые защищённые действия и не сообщает, что все работник остановлены. Authority/payload errors требуют исправления причины; тайм-аут не разрешает отбросить observation. Идемпотентность exact request защищает такой повтор, включая неясный исход COMMIT. Consume/replay и повтор физического HTTP остаются под прежним договором однократного свежего разрешения. Уже выданный permit остаётся late.

Runtime detector/adapter и pending queue здесь не реализованы. Тест `suspend_timeout_retry` явно сохраняет observation в тестовые данные, получает 55P03 без incident, освобождает блокировку, повторяет exact запрос, затем проверяет historical replay и сохранённый UseAuthorized. Он не доказывает durable queue.

SECURITY DEFINER функции имеют `search_path=pg_catalog,pg_temp`; имена state объектов полностью квалифицированы. PUBLIC EXECUTE отозван в той же migration transaction; частные helpers runtime недоступны. Runtime DML закрыт grants; триггеры дополнительно запрещают update/delete/truncate history. Owner/DB host компрометация и DDL-отключение trigger находятся вне этой локальной защиты.

Основания SQL-семантики: [SECURITY DEFINER](https://www.postgresql.org/docs/18/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY), [session_user](https://www.postgresql.org/docs/18/functions-info.html), [READ COMMITTED после ожидания row lock](https://www.postgresql.org/docs/18/transaction-iso.html#XACT-READ-COMMITTED), [pg_blocking_pids](https://www.postgresql.org/docs/18/functions-info.html), [отложенные triggers](https://www.postgresql.org/docs/18/sql-createtrigger.html), [тайм-аут](https://www.postgresql.org/docs/18/runtime-config-client.html), [настройки LOGIN](https://www.postgresql.org/docs/18/sql-alterrole.html). Они объясняют выбранный механизм; результат среза основан на live-тестах ниже.

<a id="воспроизведение"></a>

### Воспроизведение

Требуются Python 3 stdlib и Docker. Образ скачивается **отдельно**, runner сам ничего не устанавливает и использует только дайджест:

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/dispatchgate/postgresql/check.py --output /tmp/aprime-sql-gate-new
```

Output должен отсутствовать. Runner не принимает DSN/имя чужого контейнера. Создаётся новый контейнер со случайным именем, `--network none`, без ports и host mounts. Каждый вариант получает отдельную database; все сессии работают через `docker exec psql -U <LOGIN>`. тестовые данные test profile использует local trust внутри изолированного контейнера: **проверены роли и SESSION_USER, не mTLS или защита аутентификации production**. Cleanup удаляет только свой контейнер с его volumes, сохраняет командные протоколы и PostgreSQL log.

Сначала двадцать шесть ослабленных вариантов должны нарушить конкретный oracle (RED), затем неизменённое ядро проходит baseline (GREEN). Migration/setup failure, клиентский тайм-аут и чужая причина отказа не принимаются за mutant kill. Runtime-сессии управляют BEGIN/COMMIT сами. Тестовый observer подтверждает blocker PID + `wait_event_type=Lock`; истечение срока ожидания — провал.

Сценарии: обе очередности marker/close, откат и backend disconnect до commit, fault на hold insert с полным откат, grants и подмена работник, stale bindings, исторический replay, истечение аренда после начала транзакции, gate-before-claim, cancellation, два scope одного кластера, независимость двух cluster parents, transaction profile, append-only/search_path и reconnect после подтверждённого close. Последний не выдаётся за потерю ответа именно на COMMIT или host crash. После SG-01/02: 21 сценарий, включая deferred marker/closure guard, early-constraint bypass и SQL-07c (close тайм-аут + idle executor termination). После К22/К23: **38 сценариев, 20 мутантов**. Добавлены обе lock-очерёдности roster/consume (DG-29/RG-T13), generation/consume (DG-30/RG-T14), close/consume; одноразовость и replay/reconnect, current LOGIN/claim/lease после ожидания, roster CAS/immutable preparation, три вида mismatch после close, сохранение incident, потеря use history, commit-profile откат и fault после уже записанного Refused с полным откатом поколения/квалификации/UNKNOWN.

После SR-02…05: **42 сценария, 26 мутантов**. Добавлены post-call off для roster/incident/generation/refusal, отдельный authenticated platform LOGIN только другого кластера (PGA03 на всех пяти API), suspend тайм-аут → явный exact retry/replay и второе observation с сохранённым active incident. Шесть новых мутантов удаляют cluster commit guard, четыре scope checks и возвращают в квитанция ID observation вместо active incident.

Точные результаты и область приёмки — в [исходном handoff](../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-sql-2026-10-16.md) и [ответе SG-01/02](../../handoff/ARCHIVE.md#review-response-implementation-sql-sg01-sg02-2026-10-16.md) и [срезе К22/К23](../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md). Текущая правка — [ответ SR-02…05](../../handoff/ARCHIVE.md#review-response-implementation-sql-sr02-sr05-2026-10-16.md). Обычный `go test ./...` этот Python/PostgreSQL набор не запускает.

<a id="следующая-работа"></a>

### Следующая работа

Независимое review SQL/roles/scenarios → полноценные immutable preparation и Operation/Effect/claim/membership/budget transactions → Go adapter с явной семантикой ambiguous COMMIT → полноценные use-site проверки и transport → остальная DG/AC/B3 приёмка. Этот срез не замораживает новую SQL-базу и не открывает dispatch.
