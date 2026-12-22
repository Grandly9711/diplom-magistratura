# Контракт хранилища попыток

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Набор проверок получает factory отдельного хранилища. Через один и тот же интерфейс он задаёт создание попытки, чтение состояния и восстановление после неопределённого ответа.

**Что проверить**

Сравнивайте версии и историю при повторном чтении. Следующее действие разрешает отдельное решение Guard.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Идентичность и версия | Идентификатор операции объединяет работу, идентификатор попытки выделяет один запуск. Версия помогает отличить повторное чтение от нового перехода. |
| Журнал эффекта | Запись перехода показывает, что сохранила БД. Неопределённый внешний эффект требует сверки состояния перед следующим решением. |

Реализация · [ports.go · StoreIdentity](../../internal/aprime/application/ports.go#L15)

Проверка или материалы · [suite.go · Run](suite.go#L66)

[Определения](../../docs/wiki/entities.ru.md#attempt) · [Алгоритм](../../docs/wiki/workflows.ru.md#states)

**Воспроизведение из корня проекта**

Команда запускает локальную проверку. Сверьте набор выполненных случаев и сообщения о пропусках, прежде чем ссылаться на результат.

```sh
go test -count=1 ./conformance/attemptstore
```

<a id="record"></a>

<a id="контракт-attemptstore-proposal-без-dispatch"></a>

## Контракт AttemptStore: proposal без dispatch

`Run(t, factory)` — повторно используемый набор для adapter порта [`application.AttemptStore`](../../internal/aprime/application/ports.go). Adapter-тест передаёт factory отдельного одноразового хранилища; импорт пакета не создаёт БД, не применяет миграции и не запускает сетевые операции. Сейчас factory существует только для тестовой mutex-модели в `suite_test.go`. PostgreSQL adapter, новая схема и реальный аренда clock отсутствуют.

Набор вызывает `CommitAttempt` напрямую: успешная предварительная проверка `AttemptService` не может скрыть отсутствующий gate в adapter. После успешного commit проверяются независимый `Inspect` и новый runtime `LoadAttempt`. Проверяется полный снимок: Operation, Plan, Placement, Effect и история Attempt. Допустимое изменение — ровно одна новая `Proposed / NotCommitted` Attempt; reservation, Guard, marker и разрешение внешнего I/O не появляются.

| Сценарии | Проверяемое поведение |
|---|---|
| Первый proposal, Update с UID/opaque RV | Сохранение immutable контекста и preconditions |
| Два разных журнала с равными Effect снимок | Сохранение точных событий без basis, их порядка и версий, без восстановления журнала из снимок |
| Отдельная инспекция журнала | Изменение возвращённого view не меняет записи или результат runtime load |
| Усечённый журнал за retryable проекцией | Load отказывает с нулевым снимок; прямой commit не доверяет проекции; возврат журнала восстанавливает load/commit |
| Валидный журнал той же длины/версии за retryable проекцией | Load возвращает факты журнала или нулевой отказ; commit не разрешает retry по устаревшей проекции |
| Retry после отмены до dispatch или `NO_EFFECT` | Сохранение всей истории, включая прежний marker и typed basis |
| Закрытая, неизвестная Operation; Флаги cancel/supersede | Отказ даже при локально retryable child |
| Изменённый accepted context с актуальными CAS | Отказ по Target (cluster/namespace/Deployment/container) и остальным восьми полям intent |
| Перенаправленный Placement при неизменных Operation/Effect versions | Отказ по cluster/namespace/Deployment, без изменения соседнего scope |
| Версии Operation /Effect | Отказ `ErrConflict`, без записи |
| Чужие store метаданные, scope, identity, worker/epoch | Отказ load и commit, без изменения исходных записей |
| Смена worker/epoch, истечение аренда | Отказ старому владельцу в commit |
| Истёкший текущий claim: load, query, затем commit | Чтение полной истории разрешено; аренда не продлевается; commit отказывает; новый живой claim читает и пишет, старый key отказывает |
| Истёкший claim, чужой работник и epoch−1/epoch+1 | Прямой load отказывает с нулевым снимок; точный текущий key по-прежнему читает историю, expiry не снимается |
| Open/UNKNOWN/current absence/прочие неразрешающие исходы | Нет слепой повтор |
| Неверный/повторный AttemptID | Отказ; uniqueness проверяется также между Effect/scopes одного store |
| Две конкурентные команды одной версии | Один CAS-победитель и одна новая Attempt |
| Один AttemptID в двух конкурентных Effect | Один владелец ID, проигравшая запись неизменна |
| Отменённый context, отсутствующий Effect | Известный отказ; отсутствующая запись не инициализируется |
| Два composite scope | Чужой domain отвергается; работа одного scope не меняет другой |

`Fixture` отделяет runtime port от привилегированных setup/inspection hooks. Factory обязана изолировать каждый subtest, подготовить backing records для synthetic refs и зарегистрировать cleanup через `t.Cleanup`. `Inspect` читает authoritative записи даже после потери работник claim, без возврата cached proposal. `InspectJournal` обязателен: независимо читает точные сохранённые записи в порядке commit, включая события без basis. Возвращённый slice должен быть отделён от записей; пустой slice и nil одинаково обозначают отсутствие событий. `SetJournal` обязателен для corruption тестовые данные RP-01: заменяет только журнал, сохраняя полную проекцию, committed version и claim. Это привилегированная инъекция рассогласования, не runtime API изменения append-only истории. `truncated-journal-at-use/{cancelled,no-effect}` удаляет terminal entry за проекцией, разрешающей retry. Runtime load должен отказать с нулевым снимок, прямой commit — отказать без изменения всех записей/entries, включая соседний scope. После возврата исходного журнала load и обычный commit должны пройти. Так набор обнаруживает adapter, доверяющий проекции вместо replay, и тестовые данные, маскирующую refusal потерей аренда. Если принятая схема исключит рассогласование по построению, нужны отдельные tests её constraint и согласование fault boundary; нельзя отключать constraints или незаметно подменять runtime model. `SetOperation` нужен также для намеренно противоречивых projection тестовые данные: это fault injection проверки контекста, не разрешение runtime менять accepted intent. `SetPlacement` аналогично меняет только Placement projection, сохраняя Plan и версии Operation/Effect; hook обязателен для всех factories. Это не решение о разрешённой изменяемости placement в будущей схеме. При интеграции реальной схемы нужно согласовать такие тестовые данные с её immutable constraints; нельзя незаметно отключать constraints или подменять реальный `CommitAttempt` моделью ради зелёного результата. После отрицательного Placement case исходный Placement возвращается, и обычный commit обязан пройти. Этот положительный контроль N-3 обнаруживает тестовые данные, которая маскировала отказ истечением аренда. Аналогичный скрытый побочный эффект `SetOperation` отдельным положительным контролем не покрыт. `ReplaceClaim`/`ExpireClaim` используют lease/clock самого adapter. Версии Operation в seed условны; версии Effect и его Attempt выводятся из числа успешных `BeginAttempt`/`Advance`, а не задаются произвольно при replay. Версии store schema/canonicalization в тестовые данные не выбирают новую SQL-схему.

`Run` пока не содержит отдельных отрицательных тестовые данные для внутреннего расхождения `Operation.ID` с key и `Plan.MatchesEffect(Effect)`. Модель проверяет их при commit, но удаление этих проверок текущий набор не обнаруживает. Для настоящего adapter нужны либо прямые отрицательные cases, либо отдельные проверки неизменяемых PK/FK ограничений схемы, обеспечивающих эти связи.

**Event seeds/replay (AP-02) принят по результатам независимого ревью.** Cases RP-01 для усечённого журнала приняты [независимой перепроверкой Reviewer](../../handoff/ARCHIVE.md#recheck-reviewer-rp01-2026-10-14.md). RP-02 принят [независимой перепроверкой Reviewer](../../handoff/ARCHIVE.md#recheck-reviewer-rp02-2026-10-14.md). Расширение N-5 принято [перепроверкой](../../handoff/ARCHIVE.md#recheck-reviewer-n05-2026-10-14.md). N-4 принят [перепроверкой Reviewer](../../handoff/ARCHIVE.md#recheck-reviewer-n04-2026-10-14.md). Новый RP-03 case **непроверенный**; [ответ владельца](../../handoff/ARCHIVE.md#review-response-implementation-rp03-2026-10-14.md). `Factory` и `RecoveryFactory` получают `[]Seed` с immutable метаданные, `EffectVersion` и точным `Journal`, без готового `Effect`. Каждый `effect.JournalEntry` содержит вид `begin_attempt` / `advance`, AttemptID, результирующие Effect/Attempt versions и исходный `effect.Input` для Advance. BeginAttempt требует пустого Input и Attempt version 0. Порядок задаёт весь журнал Effect: версии должны непрерывно совпадать с успешными переходами.

`effect.Replay(identity, entries, committedVersion)` проходит через `New`, `BeginAttempt` и `Advance`. Неизвестное событие, неправильный typed Basis или binding, недопустимый переход/retry, нарушение версии, пропуск записи либо усечение при неизменной committed version дают ошибку и нулевой Effect. `Seed.Snapshot()` вычисляет ожидаемую проекцию через replay для setup; runtime `LoadAttempt` должен читать и replay реальные authoritative записи. Успешный `CommitAttempt` атомарно добавляет одну BeginAttempt запись вместе с новой проекцией/CAS version. Сохранённые Inputs и старые entries неизменяемы. `Run`, recovery и query recovery проверяют сохранность журнала при commit, отказе и последующих чтениях через независимый `InspectJournal`.

RP-02: `substituted-journal-at-use/{cancelled-vs-dispatched,no-effect-vs-uncertain}` подставляет другой валидный журнал при равных длине и committed version, сохраняя retryable проекцию и соседний scope. В журнале Attempt Executing или UNKNOWN с marker, поэтому прямой commit обязан отказать без записей. Load допускает два безопасных результата: полностью нулевой снимок с ошибкой либо снимок с точным Effect из журнала. Возврат фактов устаревшей проекции запрещён даже после успешной validation. Исходный журнал затем возвращается; load и обычный commit снова проходят с прежними tokens. Новый кейс проверяет использование результата replay; case RP-01 проверяет усечение. Это не исчерпывающее доказательство любого способа rehydration. Получить runner RP-02 и контроль допустимого нулевого отказа можно из каталога архива.

```sh
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py RP02-journal-value-implementation-2026-10-14-evidence --file run-mutants.py --output tmp/RP02-journal-value-implementation-2026-10-14-evidence-runner
```

Runner использует Go overlays и не переписывает исходники. Нужны зелёная база под `-race`, конкретный named semantic FAIL каждого из девяти мутантов и неизменные source хеши; build failure и data race не считаются kill.

Сценарии `exact-event-seeds/{reconciled-twice,waited-twice}` имеют одинаковые Effect projections; подмена одного журнала другим обнаруживается по точным Inputs даже при равных versions. снимок по-прежнему не определяет журнал, но factory больше не должна его сочинять. Mutex-модель replay журнал при load и commit и сохраняет его в общей памяти вместе с проекцией. Это не проверка DB-backed восстановления, append-only SQL constraints или WAL durability. Replay не аутентифицирует связно подменённый журнал, не проверяет подписи и не выводит authority из Basis метаданные. Codec/canonical bytes, версия формата хранения, схема, DB роли и независимый audit integrity остаются отдельными gates. N-4: `LoadAttempt` и `AttemptReader` разрешают авторизованное чтение истории после expiry, пока полный worker/epoch key остаётся текущим. Чтение не продлевает аренда; commit требует живой claim и отдельно проверяет все gates. После `ReplaceClaim` старый key отказывает с нулевым результатом, новый читает прежнюю историю. Это политика текущего работник recovery-порта, не реализация пользовательского status API или права чтения для аудитора. Реальная аутентификация/scoped grants, clock trust и expiry boundary по времени не испытаны. Model `expired` — утверждение тестовые данные, не показание часов. Предыдущие AP-01 и query recovery приняты [перепроверкой Reviewer](../../handoff/ARCHIVE.md#recheck-reviewer-application-store-2026-10-14.md). Новый diff и evidence — в [Обновление событий Handoff](../../handoff/ARCHIVE.md#handoff-implementation-effect-event-replay-2026-10-14.md).

Отказ по **известному** gate в этих сценариях не должен менять записи. Потеря ответа после возможного commit — другой случай: ошибка не доказывает откат. Дополнительный `RunCommitRecovery` ниже требует явных adapter-specific fault hooks; application уже не повторяет commit автоматически. Набор не проверяет authenticated DB role, SQL isolation/durability, clock correctness, restore, proof signatures, budgets, placement holds или Kubernetes fencing. Успешная mutex-модель не закрывает эти gates.

Из корня репозитория:

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-CONTRACT-implementation-2026-10-08-evidence --file run-mutants.py --output tmp/STORE-CONTRACT-implementation-2026-10-08-evidence-runner
```

Выходной каталог runner должен отсутствовать до запуска. Мутанты изменяют только тестовую модель через Go overlay; исходники adapter/application не перезаписываются. Compilation failure, data race и посторонний FAIL не считаются kill: runner требует конкретный subtest и semantic diagnostic, зелёную базу, неизменные source хеши и отсутствие wall/monotonic drift больше 60 секунд. Предыдущий контракт принят в заявленных модельных границах; event seeds/replay, Placement control N-3, RP-01/RP-02 и N-5 приняты Reviewer; N-4 тоже принят; новый RP-03 diff **непроверенный**. Исторические evidence и пределы — в [передача](../../handoff/ARCHIVE.md#handoff-implementation-attemptstore-contract-2026-10-08.md).

<a id="потеря-ответа-после-proposal-commit"></a>

### Потеря ответа после proposal commit

`RunCommitRecovery(t, recoveryFactory)` — отдельный набор из 18 сценариев. `RecoveryFixture` дополняет исходный `Fixture` одноразовыми ошибками commit/load и `Reopen`, который открывает новый runtime client к тем же authoritative records. Для реального adapter эти hooks обязаны действовать на его настоящий путь: подмена `CommitAttempt` моделью и повторное создание seed при `Reopen` недопустимы. Отсутствующие hooks или ошибка их установки дают FAIL, а не SKIP.

Проверяются два заранее заданных **тестовым стендом** исхода: команда не применена и команда сохранена с потерянным ответом. Для обоих клиент получает одинаковые ошибки transport, `context.Canceled` или `context.DeadlineExceeded`: тип ошибки не определяет откат. Это инъекция возвращённой ошибки, не проверка реального deadline/сетевого разрыва. Исходный request context отменяется после ответа; recovery использует новый context и заново созданный `AttemptService`.

В каждом сценарии:

1. Service возвращает zero Effect и ошибку, вызывает load/commit ровно по одному разу.
2. Привилегированный `Inspect` проверяет полный фактически сохранённый снимок и неизменность соседнего scope.
3. Первая recovery load завершается ошибкой: новая запись и скрытый повтор запрещены.
4. Следующая load через новый runtime client читает фактический исход commit.
5. Если command не применён, явно запрошенный после чтения повтор сохраняет ровно один proposal. Если command сохранён, новый service отвергает как тот же AttemptID, так и другой ID для всё ещё открытой Proposed Attempt; прямой повтор исходной stale command получает `ErrConflict` без записи.

Каждый вариант проверяется для пустого Effect, прежней отмены до dispatch и typed `NO_EFFECT` с прежним marker. Полная история сохраняется; новая Attempt не получает Guard, reservation, command или разрешение I/O.

```go
func TestDatabaseAttemptStore(t *testing.T) {
    attemptstore.Run(t, newDatabaseFixture)
    attemptstore.RunCommitRecovery(t, newDatabaseRecoveryFixture)
}
```

Обе factories в примере — будущие adapter-specific реализации, сейчас их нет. `commit_recovery_test.go` применяет набор только к существующей mutex-модели. `Reopen` этой модели пересоздаёт wrapper над той же памятью; process crash, PostgreSQL transaction/WAL durability и реальный transport fault не испытаны. Счётчики suite наблюдают service-to-port calls; внутренние database statements и возможные внутренние retries adapter требуют его отдельного tracing. Новый production recovery use case этим набором не реализован.

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore -run '^TestReferenceModelSatisfiesCommitRecoveryContract$'
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-RECOVERY-implementation-2026-10-08-evidence --file run-mutants.py --output tmp/STORE-RECOVERY-implementation-2026-10-08-evidence-runner
```

Recovery runner использует Go overlays для 12 нарушений service/model; требует конкретный named FAIL и diagnostic, зелёную базу, отсутствие data race и неизменные source хеши. Никакие repository Go-исходники не переписываются. Предыдущий recovery набор принят как спецификация модели; перевод factory на event seeds и journal checks принят Reviewer; обязательный SetJournal тоже принят перепроверкой RP-01. RP-02 и N-4 тоже приняты независимой перепроверкой; новый RP-03 case **непроверенный**. [Исторический handoff и evidence](../../handoff/ARCHIVE.md#handoff-implementation-attemptstore-recovery-2026-10-08.md).

<a id="чтение-после-перезапуска-клиента"></a>

### Чтение после перезапуска клиента

`RunQueryRecovery(t, recoveryFactory)` подключает `AttemptQueryService` к reopened runtime port той же factory. Это отдельный adapter contract из 32 сценария (28 прежних и четыре N-4); production-код query и новые тестовые данные hooks не добавляются. `Inspect` проверяет фактические записи независимо от результата query.

- 18 комбинаций двух исходов proposal commit, трёх одинаково возвращаемых ошибок и трёх вариантов предыстории. Ошибка первой recovery load остаётся ошибкой с полностью нулевым результатом; следующая load различает записанную и незаписанную Attempt, сохраняя контекст и всю историю. Проверяется также чтение прежней Attempt и независимого соседнего scope.
- Восемь изменений Operation после первого успешного чтения: пять неактивных состояний, неизвестное состояние, cancellation и supersession flags. Тот же клиент и второй reopened client читают новую версию; старый detached результат не меняется. UNKNOWN и `may_have_been_sent` сохраняются, missing ID не удаляет эту историю.
- После смены worker/epoch старый полный key не возвращает usable снимок; свежий key читает прежнюю UNKNOWN Attempt. Это проверка метаданные binding, а не доказательство read authorization, реального аренда clock или Kubernetes fencing.
- Истёкший текущий claim читает UNKNOWN, закрытую Operation, cancelled-child и NO_EFFECT-child через reopened client. Recorded и NotRecorded сохраняют полный контекст/журнал; у retryable историй commit всё ещё отказывает по expiry. Смена worker/epoch не меняет историю и лишает старый key доступа.
- Намеренно противоречивый accepted context после первоначального успешного чтения даёт ошибку и нулевой результат. Используется уже существующий привилегированный `SetOperation`, с прежними ограничениями тестовые данные.

Каждый query выполняет одну service-to-port load; commit вызовов нет. Проверяется неизменность полных сохранённых записей после чтений. Внутренние SQL statements, промежуточные записи или adapter retries требуют отдельного tracing настоящего adapter. `NotRecorded` не разрешает retry и не является доказательством отсутствия внешнего эффекта.

```go
func TestDatabaseAttemptQueries(t *testing.T) {
    attemptstore.RunQueryRecovery(t, newDatabaseRecoveryFixture)
}
```

Factory в примере пока отсутствует; текущий прогон использует mutex-модель и переоткрытые wrappers над общей памятью. Process crash и DB durability этим не испытаны. Нет implicit migration, reset seed или fallback на модель.

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore -run '^TestReferenceModelSatisfiesQueryRecoveryContract$'
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-QUERY-implementation-2026-10-09-evidence --file run-mutants.py --output tmp/store-query-runner
```

Runner проверяет 12 нарушений query/runtime model через overlays: требуется named semantic FAIL, зелёная база, отсутствие data race и совпадение source хеши. Выходной каталог должен быть новым. Предыдущие 28 scenarios приняты Reviewer; перевод на event seeds/journal checks тоже принят в [ревью AP-02](../../handoff/ARCHIVE.md#review-reviewer-effect-event-replay-2026-10-14.md). Расширение factory для RP-01 принято [перепроверкой](../../handoff/ARCHIVE.md#recheck-reviewer-rp01-2026-10-14.md). RP-02 принят [перепроверкой](../../handoff/ARCHIVE.md#recheck-reviewer-rp02-2026-10-14.md). Четыре `expired-claim/*` cases N-4 приняты [перепроверкой](../../handoff/ARCHIVE.md#recheck-reviewer-n04-2026-10-14.md). [Исторический handoff](../../handoff/ARCHIVE.md#handoff-implementation-attemptstore-query-recovery-2026-10-09.md).

Проверка нового replay и чувствительности journal oracles:

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./internal/aprime/effect ./conformance/attemptstore
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py AP02-event-replay-implementation-2026-10-14-evidence --file run-mutants.py --output tmp/AP02-event-replay-implementation-2026-10-14-evidence-runner
```
