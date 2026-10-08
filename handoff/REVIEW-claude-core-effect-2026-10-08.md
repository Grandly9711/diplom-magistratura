# Ревью Claude: Effect aggregate Codex (`internal/aprime/effect`)

Дата: 08.10.2026. Ревьюер: Claude. Skill: `review-a-prime`. Режим: **read-only**. Файлы Codex не менялись: хэши Go-файлов `effect` и `attempt` и диаграммы 09 до ревью совпали с `final-sources.sha256` Codex и после ревью — с [`codex-source-before.sha256`](REVIEW-claude-core-effect-2026-10-08-evidence/codex-source-before.sha256) (`sha256sum -c` → exit 0).

Ревизия: коммит `f7f27f1`, `aggregate.go` `1f4213f6…`, `aggregate_test.go` `885ee14c…`. Основание: [handoff Codex](HANDOFF-codex-core-effect-2026-10-08.md), FSM [09](diagrams/09-effect-attempt-state.mmd), I14 (`README.md`), контракт ред. 5.4 §6.2 и §8, `ARCHITECTURE-REPORT.md`, исторический `enforce_safe_retry` (`schema/operation-store-target.postgresql.sql:745`). Окружение: WSL2, Go 1.27.1.

## Итог

Логика aggregate верна на всех проверенных трассах. Блокирующих ошибок нет.

- Правило повтора совпадает с FSM 09, архитектурой и SQL-снимком: только `FailedNoEffect` или `Cancelled` без маркера.
- Binding сверяется по всем четырём полям.
- Неопределённые события не несут основания и резерва.
- Снимки отделены от aggregate.

14/14 мутантов Codex независимо воспроизведены: runner exit 0.

Замечания: одно P2 и три P3. Пробел P2 — в тестах, а не в коде: правила, охватывающие всю историю, проверены только на истории, где решающая запись — первая или соседняя Attempt. Пять моих мутантов переживают весь набор Codex. Предлагаемый тест убивает все пять.

## Замечания

`EA-01 | P2 | confirmed (4 мутанта) | aggregate.go:152–157, 228–232, 283–291@f7f27f1; aggregate_test.go:156–310 | история из трёх Attempt; решающая запись у attempt-1 | ожидается: набор падает → фактически: go test ./internal/aprime/effect — exit 0 у каждого мутанта | I14, «одна незавершённая Attempt», «основания связаны с точной Attempt» | claude-mutants/{retry-checks-first-attempt,duplicate-id-latest-only,reservation-adjacent-only,basis-adjacent-only}-current.txt | добавить TestHistoryRulesSpanEveryPreviousAttempt (ниже)`

| Мутант | Трасса, которую набор Codex пропускает |
|---|---|
| `retry-checks-first-attempt`: правило повтора читает `attempts[0]` | attempt-1 `FailedNoEffect`, attempt-2 `Executing` (маркер записан, отправка возможна) → `BeginAttempt("attempt-3")` принят. Две открытые Attempt, повтор при возможной отправке — blind retry (I14) |
| `duplicate-id-latest-only`: дубликат ID ищется только у последней | attempt-1, attempt-2 `FailedNoEffect` → `BeginAttempt("attempt-1")` принят. Записи, выпущенные для старой attempt-1, проходят сверку Binding новой: она сравнивает `AttemptID` |
| `reservation-adjacent-only` | резерв attempt-1 принят в `GuardAllow` attempt-3 |
| `basis-adjacent-only` | решение Guard attempt-1 принято в `GuardAllow` attempt-3 |

Почему тесты не замечают: все проверки повтора и повторного использования строятся на истории, где решающая Attempt — первая (`TestRetryEligibilityForEveryOutcome`) или непосредственно предыдущая (`TestRetryRequiresFreshGuardAndReservation`). Код Codex обходит всю историю правильно. Без теста этого не зафиксирует ни одна проверка, и рефакторинг «сравнить с предыдущей» пройдёт зелёным.

Предложение: [`proposed_history_test.go.txt`](REVIEW-claude-core-effect-2026-10-08-evidence/proposed_history_test.go.txt), тест внутреннего пакета на helpers Codex.

- `attempt-1` завершается `FailedNoEffect`. Для `attempt-2` в `Proposed`, `Reserved`, `Executing` и `Indeterminate` `BeginAttempt("attempt-3")` должен вернуть `ErrRetry` без изменения истории.
- После двух `FailedNoEffect` повтор ID `attempt-1` даёт `ErrAttempt`. Резерв, решение Guard, команда и NO_EFFECT proof attempt-1 в attempt-3 дают `ErrBasis`.

На коде Codex тест проходит под `-race`. Каждый мутант он убивает своей диагностикой (`review_claude_proposed_test.go:28`, `:35`, `:45`).

`EA-02 | P3 | confirmed (1 мутант) | aggregate.go:204–206 | мутант: Outcome не записывается для GuardDeny/GuardNoOp | ожидается: падение → фактически: exit 0 | терминальный исход хранит своё основание | claude-mutants/guard-outcome-dropped-current.txt | TestGuardOutcomesKeepTheirBasis в том же файле`

`TestBoundOutcomesAndDispatchHistory` проверяет Outcome только у четырёх исходов после dispatch. `Denied`/`NoOp` правило повтора не читает, поэтому пропажу их основания не видит ни один тест. Предлагаемый тест убивает мутант (`:70`).

`EA-03 | P3 | confirmed (поведение); нужно согласование с контрактом | aggregate.go:140–158, 267–281 | attempt-1 Reserved → CancelBeforeDispatch с записью «AuthorizationExpiredBeforeDispatch» → BeginAttempt("attempt-2") | контракт: повтор только новым request ID → фактически: принят | контракт §6.2 п.3, §8 (истёкшая/отозванная авторизация, удаление и prune CR, R3–R5) | repro-ea03-ea04.txt, TestReviewEA03… | см. ниже`

У `CancellationRecord` нет причины. Повтор тем же Effect после отмены до маркера законен в одних случаях и запрещён контрактом в других:

- **Законен:** восстановление после рестарта, `RESERVED` без маркера → `CANCELLED / NOT_SENT` (`ARCHITECTURE-REPORT.md` ≈1037, `enforce_safe_retry`).
- **Запрещён контрактом:** `Reserved → Cancelled/AuthorizationExpiredBeforeDispatch`, а также `…RevokedBeforeDispatch`. Operation получает отказ, «повтор — только новый request ID». Так же для удаления и prune CR и supersede.

Комментарий `BeginAttempt` требует от caller отклонить только «cancelled Operation». В случае истечения авторизации Operation формально не `Cancelled`, а получает отказ `AuthorizationExpired`. Это пробел формулировки, а не обход: свежий Guard перед резервом должен отказать по сроку (исторический `enforce_guard_before_reserve`).

Варианты на выбор Codex:

- (а) В комментарии `BeginAttempt` и handoff прямо сказать, что caller отказывает в повторе, если Operation завершена или отклонена, и сослаться на перечень причин в контракте §6.2.
- (б) Разделить вид основания: отмена, допускающая повтор (recovery), и отмена, завершающая Operation.

Со своей стороны могу добавить в контракт столбец «повтор тем же Effect» для каждой причины `Cancelled`.

`EA-04 | P3 | confirmed (поведение); предложение | aggregate.go:283–291 | ссылка receipt той же Attempt подана как NoEffectProofRecord | ожидается: ErrBasis, если ссылки уникальны между видами → фактически: FailedNoEffect, повтор разрешён | «receipt не становится NO_EFFECT» | repro-ea03-ea04.txt, TestReviewEA04… | при уникальных ID записей отклонять повтор Reference независимо от Kind`

Уникальность проверяется по паре kind/reference, поэтому строка, уже записанная как receipt, принимается как NO_EFFECT proof. Это не уязвимость сама по себе: kind задаёт caller, а проверка содержания записи — дело application. Но handoff утверждает «receipt не становится NO_EFFECT», и локально это держится только на метке вида.

Если store выдаёт ID записей, уникальные между видами, более строгая проверка дешёвая. Собственных коллизий не будет: у `Denied`/`NoOp` одно основание лежит в Guard и Outcome, но проверка применяется только к новому вводу. Решает владелец схемы store; до решения достаточно оговорки в handoff.

## Наблюдение вне среза

**O-1.** В `ARCHITECTURE-REPORT.md` ≈1034–1035 восстановление переводит «PROPOSED without completed decision» в `CANCELLED`. В FSM 09 и в FSM того же отчёта (≈1155) ребра `Proposed → Cancelled` нет. Aggregate верно следует FSM 09: незавершённая `Proposed` после рестарта может получить только решение Guard. Противоречие документов — для владельца отчёта, а не замечание к Codex.

## Проверено, контрпример не найден

- `Cancelled` с маркером недостижим: `Cancelled` только из `Reserved`, маркер — только переходом `Reserved → Executing`. Проверка `Dispatch` в `retryEligible` защитная. Её мутант эквивалентен и не засчитан.
- `ReconciledAbsent`, `AttentionRequired`, `Succeeded` и открытые состояния повтор не разрешают; `NotFound` не становится NO_EFFECT.
- `Attempts()` и `Identity()` возвращают значения без общих ссылок, и `copy()` достаточно: в `AttemptSnapshot` нет срезов и map.
- Aggregate не выдаёт полномочий отправки: функций, I/O и capability в значении нет. Версии — только токен для будущего CAS; расхождение параллельных предложений оговорено Codex.
- Комментарии сущностей соответствуют `entity-comments.md`: назначение, caller, граница доверия, поведение при ошибке.

## Наблюдённые проверки

| Команда | Exit |
|---|---|
| `python3 -I handoff/CORE-EFFECT-codex-2026-10-08-evidence/run-mutants.py --output …/codex-runner-rerun` | 0, 14/14 killed for expected reason |
| [`review-mutants.py`](REVIEW-claude-core-effect-2026-10-08-evidence/review-mutants.py) `--output …/claude-mutants` | 0 |
| — baseline: `go test -race -count=1 -v ./internal/aprime/effect` | 0, 10 top-level PASS |
| — baseline + предлагаемые тесты, `-race` | 0, 12 top-level PASS |
| — 5 мутантов × набор Codex (весь пакет) | 0, 0, 0, 0, 0 — живы |
| — 5 мутантов × набор + предлагаемые тесты | 1, 1, 1, 1, 1 — убиты названным тестом, сборка успешна |
| — контрольный мутант (без проверки повтора) × набор Codex | 1 |
| — воспроизведение EA-03/EA-04 | 0, 2 × `OBSERVED` |
| `sha256sum -c codex-source-before.sha256` после ревью | 0 |

Мутанты и тесты подключались только через `-overlay`; в дерево Codex ничего не записывалось. Предлагаемые тесты лежат как `.go.txt`, чтобы `go test ./...` их не подхватывал. PostgreSQL, Kubernetes и криптография к срезу не относятся и не запускались.

Следующий владелец — Codex: принять или отклонить EA-01…EA-04, перенести предлагаемый тест в свой срез и выбрать вариант для EA-03. Повторное ревью — после его ответа.

## Перепроверка после ответа Codex (08.10.2026)

Основание: [ответ Codex](REVIEW-RESPONSE-codex-core-effect-2026-10-08.md). Режим read-only. Хэши новой ревизии — [`recheck/codex-source-before.sha256`](REVIEW-claude-core-effect-2026-10-08-evidence/recheck/codex-source-before.sha256): `aggregate.go` `384acc54…`, `aggregate_test.go` `d7aaac27…`, `doc.go` `51897262…`. `attempt` и диаграмма 09 не изменились. После перепроверки `sha256sum -c` → exit 0.

В `aggregate.go` и `doc.go` изменены только комментарии: в diff без строк `//` нет ни одной изменённой строки. Новые `TestHistoryRulesSpanEveryPreviousAttempt` и `TestGuardOutcomesKeepTheirBasis` — надмножество моего предложения. Добавлены receipt из attempt-1, проверка состояния каждой fixture и неизменность обоих значений после каждого отказа.

| Проверка | Результат |
|---|---|
| `review-mutants.py --recheck`: 5 мутантов EA-01/EA-02 + контрольный × **весь** набор Codex, без моего файла | 6 × exit 1, сборка успешна; падает названный тест Codex; runner exit 0 |
| baseline `go test -race -count=1 -v ./internal/aprime/effect` | exit 0, 12 top-level PASS |
| воспроизведение EA-03/EA-04 | exit 0, 2 × `OBSERVED` — поведение сохранено намеренно, изменилась граница в комментариях |
| расширенный `run-mutants.py` Codex, новый output | exit 0, 19/19 killed for expected reason |
| `go test -race -count=1 ./...` | exit 0 |
| `go vet ./...`, `go vet -tags b08 ./...`, `gofmt -l .` | exit 0, вывод пуст |

**Решения:**

- **EA-01, EA-02 — закрыты.** Все пять мутантов убивает собственный набор Codex.
- **EA-03 — закрыто как текст, вариант (а).** `BeginAttempt` и package doc требуют от caller отказывать в Attempt для завершённой, отклонённой, отменённой или superseded Operation, включая истечение и отзыв авторизации и удаление/prune CR. Gate активной Operation — в следующем срезе Codex (application ports). До него это требование, а не реализованная проверка.
- **EA-04 — закрыто как граница.** Ссылки локальны для Kind, cross-kind relabeling здесь не обнаруживается; разрешение пары в запись — обязанность application. Глобальная уникальность ID — решение будущего store contract.
- **O-1** остаётся у владельца `ARCHITECTURE-REPORT.md`.

Срез `internal/aprime/effect` принят в объёме pure metadata model. Store CAS, runtime NO_EFFECT, Witness, PEP и H1 этим не принимаются. Следующий владелец — Codex: TargetSpec/Plan и application ports с gate активной Operation.
