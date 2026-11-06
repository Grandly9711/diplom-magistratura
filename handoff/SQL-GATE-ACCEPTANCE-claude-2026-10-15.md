# Приёмка будущего SQL-барьера dispatch gate: опровержимые сценарии (Claude)

Дата: 15.10.2026. Автор и владелец документа: Claude. Skill: `implement-a-prime` (документ приёмки). Постановка — [задание Codex](TASK-claude-tr01-sql-gate-review-2026-10-15.md), п.2.
Статус: **TARGET. Ни один сценарий не исполнялся; PostgreSQL здесь не запускался.** Это приёмочная карта для первого SQL-среза Codex. Она не задаёт DDL, не меняет контракт, порты, спецификацию или код. Утраченный SQL v1 не используется.

Входы (SHA-256 на момент написания):

| Документ | SHA-256 |
|---|---|
| [спецификация gate/store ред. 4](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md), §§2–9 | `c3fb2d780bd1956a…` |
| [Go-порты](../internal/aprime/application/gate_ports.go) | `54d73c04e09f6c91…` |
| [контракт SecureWorkload ред. 5.10](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md), §2.1, §7 | `f249baef81b60053…` |
| [протокол смены admission ред. 5](B3-ADMISSION-CHANGE-PROTOCOL-codex-2026-10-15.md) | `a240012b4042ecb6…` |

Владение: SQL contract/schema/roles и их реализация — Codex. Этот документ и независимая проверка будущего SQL-diff — Claude. Решений о расширении доверия или включении B3 здесь нет.

## 0. Общие правила для всех сценариев

**Имена действий.** Схемы ещё нет, поэтому используются смысловые имена: `marker_commit`, `consume_use`, `refuse_unused`, `close_for_change`, `abort_change`, `enter_changing`, `replace_claim`, `change_membership`. Это не утверждение, что такие routines уже существуют. Реализация называет свои и даёт таблицу соответствия.

**Транзакцию контролирует тест.** Каждое действие — один вызов внутри транзакции, которую открыла и закрывает сама тестовая сессия: `BEGIN; <действие>; … COMMIT/ROLLBACK`. Routine не делает COMMIT сама. Только так тест удерживает блокировки между вызовом и COMMIT и ставит в эту точку барьер. Если реализация выберет процедуры с внутренним COMMIT, ей понадобится эквивалентная тестовая точка останова. Сценарии в этом случае пересматриваются.

**Ожидание подтверждается наблюдением, а не `sleep`.** Сессия B считается ждущей блокировку A, когда служебная сессия наблюдает `pg_blocking_pids(<pid B>)`, содержащий `<pid A>`, и `wait_event_type = 'Lock'` в `pg_stat_activity` для B. Опрос идёт до этого состояния с ограниченным сроком, например 10 с. Срок вышел — сценарий NOT EXERCISED, а не PASS. Только после наблюдения A делает COMMIT или ROLLBACK. Тот же приём подтверждает, что ожидания **нет** там, где его быть не должно.

**Роли — настоящие LOGIN-роли, по одной на сессию.** Смысловые роли:

| Роль | Кто | Права, которые нужно доказать |
|---|---|---|
| `owner` | миграции, NOLOGIN после миграции | владелец таблиц и routines; runtime его не получает |
| `executor` | Executor/PEP A′ | EXECUTE только `marker_commit`, `consume_use` и чтения; нет DML в таблицах gate/marker/use/hold/journal |
| `drainer` | coordinator/drainer A′ | EXECUTE `refuse_unused` и чтения; нет `consume_use` |
| `platform` | принципал смены admission вне runtime A′ (К16) | EXECUTE `close_for_change`, `abort_change`, переходов стадий; нет `marker_commit`/`consume_use` |
| `reader` | наблюдение и классификация | только чтение истории |
| `fixture` | привилегированная подготовка теста | создаёт Open(P0), claims, синтетические Guard/reservation refs; в runtime отсутствует |

**Записи, которые сверяет oracle**, до и после каждого шага: строка gate (stage, `gate_version`, `admission_epoch`, `marker_tail`, `use_ledger_version`, closure checkpoint, `scope_set_version`), marker (номер, generations, claim), use projection и use journal, hold/reservation, change journal, claim (holder, epoch, lease). Плюс счётчики теста: число свежих положительных ответов `consume_use` и число физических вызовов транспорта-заглушки.

**Транспорт — заглушка теста**, которая считает вызовы. Она вызывается только после подтверждённого COMMIT `consume_use` с положительным результатом. Любой путь, который зовёт её иначе, — провал.

**Ни одно ожидание не заменяется проверкой модели.** Mutex модели Go и атомарность TLA+ не доказывают SQL-сериализацию; сценарии ниже существуют именно для неё.

## 1. Сценарии

Нумерация `SQL-…`, в скобках — случаи DG из §9 спецификации. «Срез 1» — входит в первый SQL-срез Codex (marker/close); остальное — последующие SQL-срезы до полной DG-приёмки.

### SQL-01. Marker держит parent gate, close ждёт (DG-01) — срез 1

- **Исходно (fixture):** gate Open, `gate_version=v`, `admission_epoch=e`, `marker_tail=T0`, `use_ledger_version=L0`; два scope одного физического кластера; у работы W1 живой claim (holder w1, epoch 7), синтетические Guard/reservation refs.
- **Сессии:** A=`executor`, B=`platform`, C=служебная (наблюдение).
- **Порядок:**
  1. A: `BEGIN; marker_commit(W1, v, e, …)` → успешный возврат, транзакция открыта.
  2. B: `BEGIN; close_for_change(change-1, v, e, P0, P1)` → блокируется.
  3. C: наблюдает, что B ждёт A (`pg_blocking_pids`).
  4. A: `COMMIT`. B: вызов возвращается, `COMMIT`.
- **Ожидается:** marker W1 с номером `T0+1`, `marker_tail=T0+1`, use journal +1 (Unused), hold записан. Close видит Open с `gate_version=v`: Quiescing, `gate_version=v+1`, closure `marker_tail=T0+1` и `use_ledger_version=L0+1`. Marker входит в cutoff.
- **Мутант и признак:** lock gate снимается до COMMIT marker (например, отдельной транзакцией) либо close берёт cutoff до ожидания → closure `marker_tail=T0` при committed marker `T0+1`. Второй мутант: marker не блокирует gate → C не видит ожидания B, сценарий фиксирует «ожидание не наблюдалось».
- **Не доказывает:** что после COMMIT marker не будет I/O (это PEP/transport); устойчивость при crash.

### SQL-02. Close первым, marker не проходит целиком (DG-02) — срез 1

- **Исходно:** как SQL-01.
- **Порядок:**
  1. A (`executor`): в отдельной транзакции читает gate (Open, `v`) и **не** блокирует его — имитация устаревшего snapshot у caller.
  2. B (`platform`): `BEGIN; close_for_change(…); COMMIT`.
  3. A: `BEGIN; marker_commit(W1, v, e, …)`.
  4. Отдельная ветка: A начинает `marker_commit`, пока B держит lock (B вызвал close без COMMIT); C наблюдает ожидание A; B делает COMMIT.
- **Ожидается:** в обеих ветках `marker_commit` отказывает. В зависимости от уровня изоляции это отказ по закрытому gate (READ COMMITTED перечитывает строку после ожидания) или ошибка сериализации (REPEATABLE READ / SERIALIZABLE). Нет marker, use event, hold, изменения `marker_tail`/`use_ledger_version`; транспорт-заглушка не вызывался.
- **Мутант:** marker доверяет `v` из входа, не перечитав gate под lock → marker при Quiescing; признак — marker с `commitStage≠Open` или номер больше closure cutoff.
- **Зафиксировать реализацией:** уровень изоляции routines и SQLSTATE отказа «gate закрыт» отдельно от 40001/40P01 (§3).

### SQL-03. Consume, refusal и failover в обоих порядках (DG-25, DG-26, DG-28, B3-07)

- **Исходно:** marker M (Unused) для W1, gate Open, claim w1/7.
- **Ветка 3a, consume первым:** A=`executor`: `BEGIN; consume_use(M, w1/7, inv-1)`; B=`drainer`: `BEGIN; refuse_unused(M)` → ждёт A (наблюдение C); A COMMIT; B получает отказ «уже UseAuthorized».
  - Ожидается: ровно один свежий положительный consume; journal +1 (UseAuthorized); Refused не появляется. Hold на месте.
  - После этого `replace_claim` (fixture или будущая routine claim) до w2/8. Старый процесс **может** ещё вызвать транспорт по уже выданному разрешению (граница TR-01). Тест не требует запрета этого вызова. Он требует, чтобы marker остался UseAuthorized, `refuse_unused` по-прежнему отказывал, и запрос оставался в late-set.
- **Ветка 3b, refusal первым при закрытом gate:** close, затем `drainer` `refuse_unused(M)` COMMIT → Refused + proof; затем `executor` `consume_use(M, …)` → отказ, транспорт не вызывается.
- **Ветка 3c, failover при Open (DG-28):** `replace_claim` до w2/8 (COMMIT), затем `refuse_unused(M)` → Refused без close. Затем `consume_use(M, w1/7, …)` → отказ: старый claim вытеснен. `consume_use(M, w2/8, …)` → отказ: marker выдан другому claim.
- **Ветка 3d, только истечение lease:** lease w1 переведён fixture в прошлое без смены holder, проверяется по часам БД (§3). `refuse_unused(M)` при Open → отказ: истечение не вытеснение. `consume_use(M, w1/7, …)` → отказ: lease истёк.
- **Мутанты:** refusal не проверяет UseAuthorized (3a даёт Refused после consume); вытеснение не учитывается (3c — отказ refusal); истечение считается вытеснением (3d — Refused при текущем claim); consume не перепроверяет claim (3c — consume старым holder).
- **Не доказывает:** однократность физического вызова транспорта (это PEP/transport-тест); подлинность holder, если роль общая для всех workers (§3, открытый вопрос).

### SQL-04. Два consume и потерянный ответ на COMMIT (DG-25, DG-09/10)

- **Ветка 4a, конкуренция:** две сессии `executor` вызывают `consume_use(M, w1/7, inv-1)` и `consume_use(M, w1/7, inv-2)`. Вторая ждёт первую (наблюдение). После COMMIT первой вторая получает отказ. Ровно один свежий положительный результат, один use event.
- **Ветка 4b, потеря ответа:** нужен **инжектор отказа на соединении** (TCP-прокси или обёртка драйвера), который пропускает COMMIT к серверу и обрывает соединение до доставки ответа клиенту. Служебная сессия подтверждает, что COMMIT состоялся (marker UseAuthorized, invocation inv-1). Клиент видит ошибку соединения.
  - Ожидается: адаптер возвращает ошибку и **не** вызывает транспорт. Повтор `consume_use(M, w1/7, inv-1)` и `…inv-3` после переподключения → отказ, а не идемпотентный «успех». Чтение UseAuthorized не превращается в разрешение.
- **Ветка 4c, отказ до COMMIT:** прокси обрывает соединение до отправки COMMIT → rollback; служебная сессия видит Unused; повторный `consume_use` в новой сессии допустим, и это тот же один первый грант, а не второй.
- **Мутанты:** consume идемпотентно возвращает успех на повтор того же invocation → второй вызов транспорта; адаптер после ошибки COMMIT повторяет вызов сам; драйвер с включённым автоповтором.
- **Не доказывает:** поведение после failover primary и потери подтверждённых транзакций (отдельная DB-durability приёмка).

### SQL-05. Refusal после смены claim при записи другого scope (GR-01)

- **Исходно:** M (Unused) в scope S1, W2 в scope S2 того же кластера, claim S1 заменён на w2/8.
- **Порядок:** B=`drainer` читает M (Unused) и готовит запрос. A=`executor` делает `marker_commit(W2)` в S2 и COMMIT, `use_ledger_version` растёт. B: `refuse_unused(M)` → **успех**; proof несёт текущую версию ledger, назначенную store.
- **Обязательная парная проверка:** отсутствие caller CAS не ослабляет проверки самого marker. Если между чтением B и вызовом M был потреблён (ветка с `consume_use(M, w1/7)` до вытеснения), `refuse_unused(M)` отказывает. Если claim не вытеснен и gate Open, отказ тоже.
- **Мутанты:** вернуть глобальный CAS ledger (отказ из-за чужой записи); отказ без перепроверки Unused/вытеснения под lock.

### SQL-06. Роли и routines (DG-23) — срез 1 (для marker/close)

Для каждой таблицы gate/marker/use/hold/journal/change и каждой routine:

- `executor`, `drainer`, `platform`, `reader`: прямые INSERT/UPDATE/DELETE/TRUNCATE → отказ `42501`. Проверяются и представления/последовательности, если они есть.
- `EXECUTE` на routine чужой роли → `42501` (например, `executor` → `close_for_change`, `refuse_unused`; `drainer` → `consume_use`; `platform` → `marker_commit`).
- `PUBLIC` не имеет `EXECUTE` ни на одной routine (по умолчанию PostgreSQL выдаёт его на функции; нужен явный `REVOKE`). Признак: `has_function_privilege('PUBLIC'-эквивалент роли без грантов, …)` ложно.
- `SECURITY DEFINER` routines фиксируют `search_path` (`SET search_path = pg_catalog, <схема>`), а объекты внутри адресуются с явной схемой. Тест: сессия `executor` создаёт во временной схеме объект с тем же именем, что использует routine (функцию/таблицу), ставит свой `search_path` первым и вызывает routine → результат не меняется, подмена не вызвана.
- Ни одна роль runtime не владеет объектами (`owner` у всех таблиц и routines — `owner`), иначе владелец обходит grants.
- **Подстановка личности:** `executor`, аутентифицированный как w1, передаёт в DTO `WorkerID=w2` с epoch, который совпадает с claim w2 → отказ. Это проверяемо, **только если** БД различает w1 и w2 (§3). При общей роли этот тест невозможен, и это нужно назвать открытым.
- **Мутант:** выдать `executor` UPDATE на gate; оставить EXECUTE для PUBLIC; убрать `SET search_path`.
- **Не доказывает:** защиту от компрометации роли `owner`/суперпользователя и от обходных writers вне этой БД (предпосылка первого профиля).

### SQL-07. Порядок блокировок, отмена, deadlock и отсутствие автоповтора (DG-24)

Порядок из §5 спецификации: pinned store / physical-cluster binding → gate → membership/scope/claim → Operation → Effect/Attempt → marker/use → hold/reservation/journal.

- **Ветка 7a, пары действий в противоположных точках.** Для каждой пары из `{marker_commit, consume_use, refuse_unused, close_for_change, abort_change, replace_claim, change_membership}` с общими строками: A держит самый глубокий уровень, который берёт её действие (останов теста перед COMMIT); B начинает. Ожидается ожидание B на **строке gate**, а не на дочерней строке. Проверка: при ожидании строковой блокировки B ждёт `transactionid` транзакции A, а строку обозначает блокировка `locktype='tuple'` у B в `pg_locks`; её `relation` должна быть таблицей gate. Tuple-блокировка на таблице Operation/Attempt/marker — признак нарушения порядка. Точный способ различения (tuple-блокировка или эквивалентный след в реализации) подтверждается на первом прогоне и записывается в evidence. Мутант, который берёт Operation раньше gate, даёт ожидание на Operation или deadlock.
- **Ветка 7b, искусственный deadlock.** Заведомо обратный порядок, только мутантом: ожидается `40P01` у одной стороны, полный rollback её транзакции, ноль вызовов транспорта, нет автоматического повтора отправки в адаптере. Штатный код deadlock давать не должен: в серии с барьерами нет ни одного `40P01`.
- **Ветка 7c, отмена.** `pg_cancel_backend` и `statement_timeout` во время ожидания lock (`57014`) и во время выполнения → rollback, адаптер возвращает ошибку, транспорт не вызывается, повтора нет.
- **Ветка 7d, ошибка сериализации** (если выбран REPEATABLE READ/SERIALIZABLE): `40001` → rollback; повтор допускает только **чтение и новый расчёт** caller'ом, а не повтор отправки; повтор `consume_use` после `40001` возможен только как новая попытка без выданного ранее разрешения.

### SQL-08. История Changing, abort и UNKNOWN (DG-16, DG-21, DG-27, GR-02)

- **Ветка 8a:** close → (fixture стадий) Drained → `enter_changing` (COMMIT, событие в change journal). Затем `fixture` портит **только проекцию** gate (stage=Drained, новая версия), не трогая change journal. `abort_change(change-1, …)` → отказ: в истории есть Changing. Мутант проверяет только stage.
- **Ветка 8b, гонка Abort/Changing:** A=`platform` `abort_change` без COMMIT; B=`platform` `enter_changing` ждёт; после COMMIT A → B отказывает (stage Open, новый `admission_epoch`). Обратный порядок: Changing первым → Abort отказывает. Ни в одном порядке не проходят оба.
- **Ветка 8c, abort с UNKNOWN:** до close M потреблён, и ответ на COMMIT потерян (SQL-04b). Close, abort (с синтетическим basis fixture) → Open(P0) с новыми `gate_version`/`admission_epoch`; M остаётся UseAuthorized и в late-set; hold на месте; journal без изменений, кроме change journal. Плановая смена (Drained/Changing) при незавершённом M недостижима: certificate не выдаётся.
- **Ветка 8d, повтор:** точный повтор `close_for_change`/`abort_change` с тем же ID → исторический receipt без нового события; тот же ID с другим payload → отказ; два разных активных change → второй отказ.
- **Не доказывает:** подлинность basis/certificate (синтетический fixture, не verifier) и непрерывность P0.

## 2. Матрица действий

| Действие | Уровни блокировок (по порядку) | Роль БД | DG / сценарий | Что тест не доказывает |
|---|---|---|---|---|
| `marker_commit` | binding → gate → scope/claim → Operation → Effect/Attempt → marker/use → hold/journal | `executor` | DG-01/02/07/08/10, SQL-01/02/06 | что после COMMIT не будет второго I/O; подлинность Guard/reservation (синтетические refs) |
| `consume_use` | binding → gate → scope/claim → Attempt → marker/use → journal | `executor` | DG-25/26/28, SQL-03/04 | однократность физического HTTP-вызова; fencing уже выданного разрешения |
| `refuse_unused` | binding → gate → scope/claim → marker/use → journal | `drainer` | DG-26/28, GR-01, SQL-03/05 | что Refused достаточно для B09-классификации (будущий verifier) |
| `close_for_change` | binding → gate → change journal | `platform` | DG-01/02/09/16, SQL-01/02/08 | что platform-принципал действительно вне runtime (К16 — проверка RBAC отдельно) |
| `abort_change` | binding → gate → change journal | `platform` | DG-27, GR-02, SQL-08 | непрерывность P0 и подлинность basis |
| `enter_changing` и прочие стадии | binding → gate → change journal | `platform` | DG-21/27, SQL-08 | readiness P1, platform interlock |
| `replace_claim` / lease | binding → gate → scope/claim | будущая роль claim-протокола или `fixture` | DG-07/28, SQL-03 | доверенные часы (B13), если lease решается не часами БД |
| `change_membership` | binding → gate → membership/scope | будущая роль регистрации | DG-04 | удостоверенный roster физического кластера (AR-06) |

## 3. Что реализация должна зафиксировать до приёмки

- **SQLSTATE и типы отказов.** Нужно отображение «код → `ErrGateConflict`/`ErrGateHistory`/`ErrGateAuthority`/неясный исход» для: закрытого gate, несовпадения CAS/generation, отсутствующего или чужого gate, нарушенной истории, отказа authority, повтора с другим payload. Стандартные коды, которые встретятся в тестах: `40P01` deadlock, `40001` serialization failure, `55P03` lock not available, `57014` cancel/timeout, `42501` insufficient privilege, `23505` unique violation, `08006`/`08003` и `57P01` потеря соединения. Пользовательские отказы через `RAISE` нужно различать устойчиво (свой SQLSTATE или структурированный DETAIL), а не по тексту сообщения.
- **Уровень изоляции** каждой routine и ожидаемый исход после ожидания lock (перечитанная строка или `40001`).
- **Какие ошибки адаптер повторяет.** Ни одна ошибка `consume_use` и ни один неясный COMMIT не ведут к повторной отправке. Повтор чтения разрешён.
- **Часы lease.** Контракт §7 предлагает время БД (`clock_timestamp()`); спецификация называет B13 trusted clock. Тесты истечения меняют срок через `fixture`, без `sleep`.

## 4. Расхождения и открытые вопросы, вынесенные явно

1. **Аутентификация holder.** В портах `WorkerID/Epoch` — утверждения caller; спецификация требует, чтобы store проверял «аутентифицированного current holder». Если все Executor ходят под одной ролью `executor`, БД не может отличить w1 от w2, и SQL-06 «подстановка личности» неисполним. Нужно решение схемы: роль на worker, либо секрет claim, который выдаётся при claim и хранится в БД только хэшем, либо иное. До решения проверка holder в SQL — проверка утверждения, а не личности.
2. **Ключ кластера в эскизе контракта.** Мой контракт ред. 5.10, §7, держит `placements.cluster_identity text` свободной строкой с уникальностью в ControlDomain (C3). По ред. 5.10 §2.1 и спецификации §2 это должна быть ссылка на удостоверенную регистрацию физического кластера, то есть родителя gate. Иначе строковые варианты одной identity дадут два Placement на одну цель. Правка эскиза — моя, отдельной редакцией контракта после решения Codex о таблице регистрации; здесь только фиксирую.
3. **Сериализация всего кластера.** Первый вариант спецификации берёт один exclusive lock gate и для consume/refusal. Это корректно, но сериализует все отправки кластера. Приёмка проверяет корректность; производительность и более тонкий барьер — отдельный срез с повтором тех же сценариев.
4. **Транзакции и routines.** Сценарии предполагают, что тест управляет COMMIT (§0). Если реализация выберет иначе, нужна согласованная тестовая точка останова до коммита.

## 5. Граница первого SQL-среза

**Срез 1 (marker/close, по заданию Codex):** SQL-01, SQL-02, SQL-06 для `marker_commit`/`close_for_change`, ветка SQL-07a для пары marker/close, DG-06 (чужой store/gate без auto-create) и DG-09 (close устойчив к потере ответа). Без consume/refusal таблица use в срезе 1 нужна только как начальное событие Unused. Её неизменность при отказах проверяется уже здесь.

**Позже, до полной DG-приёмки:** SQL-03…05 (consume/refusal/claim), SQL-07b–d для всех действий, SQL-08 (стадии, abort, история Changing), DG-03 (B3 release), DG-04 (membership), DG-11…22 (PEP/transport, B09, verifier, incident, restore). Отдельно, вне SQL: durability и failover primary, восстановление из backup, криптография proof, однократный transport, platform interlock.

**Что не будет доказано ни одним SQL-тестом:** отсутствие обходных writers вне этой БД, подлинность синтетических basis/certificate, однократность HTTP-вызова, fencing уже выданного разрешения (close и смена claim его не дают — TR-01), непрерывность admission-профиля.

## 6. Следующий шаг

Codex — SQL-контракт и минимальная реализация marker/close со своими тестами по SQL-01/02/06/07a. После появления SQL-diff Claude независимо проверяет его по этой карте и воспроизводит сценарии на своей сессии PostgreSQL. Расхождения §4 — к решению Codex в SQL-контракте; п.2 — моя правка контракта после этого решения.
