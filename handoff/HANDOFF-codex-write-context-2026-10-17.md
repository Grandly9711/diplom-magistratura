# Подготовка write-адаптера: scoped context, locks и lease

Codex, 17.10.2026. База **b03768b**, изменения не закоммичены. Это авторская
проверка по поручению владельца продолжать самостоятельно; независимое ревью
Claude предстоит. Чужие WIP/qodana, root Go/ports, production SQL и принятые
read-срезы оставлены без изменений.

## Почему выделен этот срез

Принятый read API намеренно запрещает read-write и не проверяет live lease:
история доступна после expiry/close. Исторические `001/002/003` не несут нового
composite scope, holder и всех CAS. Нельзя выдать их за готовый AttemptStore
writer или переиспользовать read grant как право записи.

Добавлены только `conformance/writecontext/{kernel.sql,run.py,review.py,README.md}`,
новый evidence packet и этот handoff. Публичный SQL entry point
`lock_attempt_context` — экспериментальный checkpoint перед будущей записью,
не реализация `CommitAttempt`. Принятые Go interfaces не расширялись.

Критерий: actual LOGIN с отдельным exact write grant получает текущий context
под gate→claim→Operation→Effect locks; после ожидания проверены membership,
authority, серверный lease и Operation/Effect CAS. Потерянное основание даёт
отказ без готового context и без изменения raw records. Ни одного права на I/O.

## Наблюдаемый результат

**Run5 принят:** PostgreSQL 18.6, **32 GREEN, 23/23 mutants, 1 expected RED**,
1226 SQL calls, 18 server-confirmed barriers, 112 проверок function bodies/
owner/volatility/ACL/search_path. 53.993 с, host suspension не обнаружен,
собственный контейнер удалён вместе с volumes. Local trust/Unix-socket psql,
не TLS/password authentication и не Go driver. Output и команды сохранены.

| Проверка | Наблюдение |
|---|---|
| Separate authority | Один WorkerID у разных LOGIN не объединяет ACL. Read-only grant читает историю, но write checkpoint получает PWC02. Private helper/DML/owner role запрещены 42501. SET ROLE общего caller group сохраняет LOGIN identity |
| Profile | RR, RO и synchronous_commit=off получают PWC01 до locks |
| Current claim | Неверный holder/epoch, истёкший lease — PWC03; actual replacement worker с текущим epoch получает context |
| CAS | Stale и NULL Operation/Effect versions отвергнуты; отсутствие NULL guards в мутантах обходит сравнение через SQL UNKNOWN |
| Lock lifetime | Все четыре row locks видны independent NOWAIT probes до конца transaction; после ROLLBACK строки доступны |
| Order | Gate до claim, claim до Operation, Operation до Effect подтверждены waits и probes; обратные варианты пойманы |
| Time after wait | На каждом из четырёх уровней lease жив при подтверждённом barrier, истёк перед release; текущий checkpoint отказывает. transaction_timestamp/ранний clock mutants пропускают expiry |
| Changes while waiting | Claim, CAS, retirement и ACL revoke видны после ожидания; privileged parent damage не приводит к молчаливой смене gate |
| Limits | Другой gate независим; closed остаётся closed. Настроенный lock_timeout даёт 55P03 без context, свежий вызов после rollback проходит |
| Commit profile boundary | После успешного checkpoint caller может сделать SET LOCAL synchronous_commit=off; пустой COMMIT проходит. У checkpoint нет durable-write обещания |

Raw inspection независимо читает все строки всех 14 tables. Для waiting cases
ожидаемые operator changes захватываются до release, включая uncommitted
fixture state через holder session; после вызова inventory сравнивается.
Runtime API не строит expected snapshot и не исправляет raw history.

## Авторское ревью и отрицательные проверки

Читал helper/entry point, callers, grants, exception handling и фактические
transcripts. Проверил трёхзначную логику SQL, freshness после ожидания, отдельные
read/write ACL, original LOGIN при SECURITY DEFINER/SET ROLE и длительность
row locks. Полная safety proof или независимая приёмка не заявляются.

23 variants снимают LOGIN/ACL, isolation/sync profile, holder/epoch/lease,
Operation/Effect CAS и NULL guards, lifecycle, post-wait authority, удержание
каждого row lock или порядок каждой пары. Два варианта используют старый clock.
Каждый пойман конкретным semantic oracle. Expected RED без lease проверки
прогнан первым; он не считается GREEN и не означает сбой текущего checkpoint.

**WC-01 | P3 | исправлен, runner.** В run2 mutant без LOGIN binding сначала
дошёл до другого контекста отказа: изменённый WorkerID получил PWC03 вместо
ожидаемого PWC02, хотя целевой foreign LOGIN путь мог пройти. Runner правильно
отклонил весь прогон как wrong-reason, не засчитал kill. В authority scenario
foreign LOGIN check перенесён первым. Run3…5 ловят именно его успешный обход.
Frozen source и неуспешный transcript run2 сохранены; SQL kernel не менялся.

Дополнительно после run3 усилил порядок всех соседних locks и timeout control;
после run4 — NULL CAS и повторное разрешение parent. Это покрытие конкретных
границ, не исправление обнаруженного бага текущего SQL. Offline review actual
`Session.expect` — **8/8**: целевой semantic success даёт OracleFailure, а
wrong SQLSTATE/message, permission, schema, timeout и disconnect — SetupFailure.
В offline review подменены только returned outcomes; PostgreSQL не запускался.

| Run | Статус |
|---|---|
| run1 | отклонён: sandbox не разрешил Docker socket; ни одного SQL-теста |
| run2 | отклонён: wrong-reason в раннем negative scenario, cleanup true |
| run3 | принят промежуточный source: 27 GREEN, 19 mutants, 1 RED |
| run4 | принят промежуточный source: 30 GREEN, 21 mutants, 1 RED |
| run5 | текущий source: 32 GREEN, 23 mutants, 1 RED |

Шесть аудиторов предыдущих пакетов прошли. Отдельно проверено отсутствие diff
в existing internal/sql/go.mod/read conformance paths. Go build/vet/race заново
не запускались: Go sources/module inputs не менялись; их предыдущий зелёный
результат относится к b03768b. Это не новый Go/AttemptStore PASS.

## Открыто перед writer

Checkpoint не проверяет accepted Intent/immutable Plan content, весь журнал,
retry eligibility или AttemptID uniqueness, не создаёт Proposed и не делает
append projection/journal атомарно. История текущих authority fixtures
синтетическая; она не подменяет Go Effect.Replay или законную Witness proof.

Caller владеет transaction и настройками. Подвисший после возврата process
может удержать gate; будущему adapter/LOGIN нужны bounded lock waits и
idle_in_transaction_session_timeout. Нынешний test lock_timeout — configurable
control, не запрет его отключить. Никакого COMMIT-profile enforcement на конец
транзакции/производственного durability/HA здесь нет.

Реальная запись требует отдельной согласованной scoped схемы, immutable
membership/content, общего lock map со всеми изменяющими APIs и проверки в
своей write point. Нельзя использовать JSON checkpoint как поздний bearer
permit. Междоменная registry policy и несовместимость UUID-native SQL с opaque
AttemptStore fixtures остаются открытыми; aliases для имитации suite не добавлял.
Нет crypto/C5/dispatch/Argo или runtime wiring.

Следующий срез — определить идентификаторы/схему первого writer и атомарно
создать Proposed вместе с исходным BeginAttempt journal entry, отказав stale
CAS/claim/history. До этого unchanged AttemptStore Run на PostgreSQL — NOT RUN.

```sh
python3 -I -B conformance/writecontext/run.py --output <новый каталог>
python3 -I -B conformance/writecontext/review.py --output <новый каталог>
python3 -I -B handoff/WRITE-CONTEXT-codex-2026-10-17-evidence/audit.py
```
