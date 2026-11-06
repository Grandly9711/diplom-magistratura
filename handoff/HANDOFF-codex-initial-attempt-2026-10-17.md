# Первый SQL writer: Proposed + Effect counter + journal

Codex, 17.10.2026. По слову владельца сначала зафиксирован предыдущий срез:
**66ff68c** `test(aprime): verify scoped write context before attempt writes`.
Затем выполнен этот новый срез, **пока без коммита**. Авторское ревью проведено;
независимая приёмка Claude не заявлялась. Его WIP и qodana.yaml не трогал.

## Реализация

`conformance/initialattempt/writer.sql` — экспериментальный initial-only writer
над authority/projection/writecontext schemas, не migration production store.
`commit_initial_attempt` получает original key, CAS и AttemptID; SQL сам строит
первый Proposed, Effect v1 и BeginAttempt genesis с AttemptVersion=0/zero Input.
Existing Plan/Intent/placement/Operation version, lease, grants и соседние work
records неизменны. Actor включает SESSION_USER OID, проверенные worker и epoch.
Не выдаётся ни Guard, ни reservation/dispatch/use permit.

`fixture/` — новый Go tool оператора без DB credentials, новых зависимостей и
runtime wiring. Пять UUID-native fixtures включают Create, Update, sibling,
другой gate того же store и другой store с colliding local IDs. Expected после
создания строится существующим `application.ProposeAttempt`, до SQL. Документ
после SQL read проверяется прежними codec/Replay/QueryService. No aliases.

Scope сознательно ограничен **первой попыткой пустого Effect**. Nonzero expected
Effect version, существующие Attempts/journal отвергаются. Retry/Advance и
полный `AttemptStore` не реализованы; unchanged AttemptStore Run на SQL NOT RUN.
Native UUID + printable-ASCII nonempty plan refs — явное подмножество формы v1,
не обещание совместимости со всеми opaque/Unicode inputs Go core.

## Принятая проверка

**Run6:** PostgreSQL 18.6; **26 GREEN, 20/20 mutants, 1 expected RED**,
1082 Session SQL calls, 4 подтверждённых server barriers, 376 server function
receipts, 42 вызова Go checker. 53.724 с, suspension не обнаружен. Свой
контейнер удалён с volumes. SQL setup commands и input sources закреплены.

| Сценарий | Наблюдение |
|---|---|
| Create/Update | После COMMIT exact Proposed + counter + zero-Input journal совпадают с Go proposal; MaxInt64 revision и opaque UID/RV сохранены |
| Closed gate | Записывается только Proposed, stage остаётся closed; никакого права отправки |
| Footprint | Все 16 tables сверяются; меняются только один Effect version, новая Attempt и genesis. Raw expiry/accepted metadata/grants не меняются |
| Direct authority | Чужой actual LOGIN и отсутствующий write ACL отвергнуты. Read/checkpoint groups не получают execute initial writer |
| CAS/input | Stale/NULL Operation CAS, noninitial Effect version, NULL AttemptID и stale epoch отказаны; expired lease до вызова также отказан |
| Metadata damage | Plan/Intent/placement/cancel/supersede mismatch, JSON null/array/scalar/extra keys, bad revision/target/preconditions отказаны без ремонта |
| Corrupt history | Existing number-2 Attempt с EffectVersion=0 не становится основанием нового begin; raw damage сохранён |
| Caller ROLLBACK | Return функции не равен commit: peer read до commit и read после rollback видят empty Effect |
| Journal failure | Настоящий BEFORE INSERT trigger выбрасывает PIF01. Ни Attempt, ни Effect increment не сохраняются; savepoint rollback пригоден, после удаления fault явная новая запись проходит |
| Concurrent CAS | Pending peer подтверждён pg_blocking_pids. COMMIT первого → PWC03 второму; ROLLBACK первого → peer коммитит свой ID/actor |
| Duplicate ID | Другой scope того же logical store получает PIA03; другой store может иметь тот же local ID в текущем domain/store profile |
| Late unique wait | Два разных gate, один logical store/AttemptID: peer уже держит свой Effect, ждёт unique index. Lease истекает, holder откатывается; final checkpoint откатывает все peer writes |
| Actor | Записан original LOGIN OID/worker/epoch, не definer. Recorded_at лежит в измеренном server interval; это время записи, не COMMIT timestamp |
| Append-only | UPDATE/DELETE/TRUNCATE journal получают 55000, включая operator; runtime не имеет direct DML |
| Backend termination | Завершение собственного backend после SQL return, до COMMIT оставляет empty persisted state; это не crash durability test |
| Profile | Post-call off ловится deferred PIA04 и откатывает записи. Immediate constraint check до off позволяет COMMIT — известная граница доверия к adapter |

Последняя lease-проверка выполняется **после** последних DML/возможных
unique/FK/trigger waits, повторно используя protected context check. В mutant
без неё peer действительно получает 00000 COMMIT после подтверждённого expiry.
Это необходимая добавка к начальной проверке под locks, а не замена её.

## Self-review

Просмотрены actual SQL, caller transactions, private helper ACL, JSON NULL/
three-valued logic, constraints, trigger lifetime, запись original actor и
все успешные/отказанные traces. По server receipts проверяются exact body,
owner, search_path, volatility/definer и execute grants. Общий протокол всех
будущих writers не доказан этим локальным срезом.

20 variants меняют конкретные semantics. `no_effect_increment` корректно
откатывается final checkpoint, поэтому пойман как отказ валидному запросу,
не как unsafe successful write. Остальные controls проверяют сохранённый
неправильный footprint или приём входа, который обязан быть отказан. Setup,
permissions/schema/timeout/checker crash не считаются kill.

**IA-01 | P3 | исправлен, fixture.** Run2: глобальное повреждение deployment
у нескольких placements одного gate нарушило C3 раньше вызова API. Прогон
отклонён как setup error, мутант не засчитан. Изменение ограничено одним target.

**IA-02 | P3 | исправлен, mutation harness.** Run3: поиск первого history IF
зацепил bootstrap DO вместо тела writer; variant потерял function delimiter.
IndexError отклонил прогон, не kill. Якорь ограничен телом commit_initial_attempt.

**IA-03 | P3 | confirmed/fixed, checker classification.** Offline reproducer
на run5 source: checker exit 0 с неверным stdout давал OracleFailure вместо
SetupFailure. Для текущего набора negative prefixes ложного kill не было,
actual 42 checker calls корректны. Исправлена категория; frozen before даёт
11/12, current **12/12**. Подменялись только return values внешнего процесса,
не выполнялся fake SQL/Go и не проверялась authentication этим тестом.

| Run | Статус |
|---|---|
| run1 | sandbox Docker socket denied; SQL NOT RUN |
| run2 | rejected IA-01, cleanup true |
| run3 | rejected IA-02, cleanup true |
| run4 | промежуточный accepted: 23 GREEN / 19 mutants / 1 RED |
| run5 | accepted до IA-03 fix: 26 GREEN / 20 mutants / 1 RED |
| run6 | текущий accepted: 26 GREEN / 20 mutants / 1 RED |

## Общие проверки

`verify.py`: **11/11** — root build, vet, gofmt, race и семь предыдущих packet
auditors. Go 1.27.1, 17 тестируемых packages, один прежний optional legacy
Groovy SKIP. Новый fixture main package компилируется, не выдаётся за отдельный
Go unit-test suite. Live SQL scenarios SKIP не имеют.

Existing application/ports, Go adapters, production SQL, read/context sources
не менялись. Новый SQL writer и fixture tool находятся отдельно. Это сохраняет
accepted artifacts; current evidence auditor проверяет bytes и сохранённые
outcomes, не заменяет fresh DB run или независимое review.

## Открытые границы

Caller владеет транзакцией. SQL return не означает durable commit; при потере
ответа нельзя автоматически повторять. Мы проверили fresh reads после COMMIT
и rollback при backend termination до него, но **не** network COMMIT-response
loss, WAL/disk failure, HA или restore.

Deferred profile trigger — защита от ошибки. SET CONSTRAINTS ALL IMMEDIATE
позволяет сдвинуть проверку и затем выключить synchronous_commit: этот путь
воспроизведён. Будущий доверенный Go adapter должен фиксировать профиль и не
ослаблять его до COMMIT. Это не новая полная DB enforcement guarantee SG-01.
Fixture idle timeout 10s/lock_timeout 3s не защищают от caller, который изменяет
USERSET options. Production pool/timeout/auth policy не внедрена; transport —
local trust, без TLS/password verification.

Accepted immutable Plan/Intent/registration пока создаёт operator fixture,
не реализованный acceptance/enrollment use case. SQL валидирует структуру и
связи в ограниченном профиле, не signature/trust/authorization contents.
Общий immutable store, полный FSM/Advance/retry journal protocol, глобальная
registry/ID policy, C5/hold/binding/release и Argo остаются TARGET. Owner может
изменить DDL/отключить triggers; WORM/anti-tamper proof отсутствует.

Следующий срез — узкий Go transaction adapter к initial API с проверкой ошибок
COMMIT и неизменным профилем. Его нельзя назвать полным AttemptStore, пока нет
retry/history protocol и решения UUID-vs-opaque conformance inputs.

```sh
python3 -I -B conformance/initialattempt/run.py --output <новый каталог>
python3 -I -B conformance/initialattempt/review.py --output <новый каталог>
python3 -I -B conformance/initialattempt/review.py --frozen-before --output <новый каталог>
python3 -I -B handoff/INITIAL-ATTEMPT-codex-2026-10-17-evidence/audit.py
```
