# Ревью Claude: pure Attempt FSM Codex (`internal/aprime/attempt`)

Дата: 08.10.2026. Ревьюер: Claude. Skill: `review-a-prime`. Режим: **read-only**. Файлы Codex не менялись: SHA-256 трёх Go-файлов до и после ревью совпали ([`codex-source.sha256`](REVIEW-claude-core-attempt-2026-10-08-evidence/codex-source.sha256), `sha256sum -c` → exit 0).

База `4f0bf70`, untracked `internal/aprime/attempt/{doc.go,state.go,state_test.go}` и [evidence Codex](CORE-ATTEMPT-codex-2026-10-08-evidence/). Окружение: WSL2, Go 1.27.1.

## Пересечение срезов

В 01:35 я заявил тот же срез в `WIP-claude-attempt-fsm-2026-10-08.md` и начал писать `internal/aprime/effect`. Пакет Codex появился в 01:36. Кроме того, ADR-проект Codex ещё с 01.10 называет pure Attempt FSM его собственным срезом.

Поэтому свой пакет я снял и вынес из дерева. Срез принадлежит Codex. Ниже — только ревью и предложения.

## Итог

Реализация совпадает с каноническим FSM [09](diagrams/09-effect-attempt-state.mmd):

- 13 состояний × 15 событий;
- 19 рёбер;
- множество терминальных состояний.

Проверено независимым оракулом, который разбирает сам `.mmd`, а не таблицу кода: exit 0. Блокирующих ошибок нет.

Есть одно замечание P2 и одно P3: тесты не фиксируют часть таблицы, и два мутанта переживают набор Codex.

## Замечания

`CA-01 | P2 | confirmed (мутант) | internal/aprime/attempt/state.go:151 и state_test.go:81–127@untracked | мутант: Reconciling + EffectObserved → FailedNoEffect | ожидается: набор падает, потому что наблюдённый эффект нельзя классифицировать как доказанное отсутствие эффекта → фактически: go test ./internal/aprime/attempt — exit 0, мутант жив | I14, I23; FSM 09 «Reconciling → Succeeded: EffectProven» | REVIEW-claude-core-attempt-2026-10-08-evidence/m-reconciled-effect-as-noeffect.{diff,txt} | добавить прямую проверку Reconciling + EffectObserved = Succeeded либо принять оракул по диаграмме (ниже)`

Почему это существенно: `FailedNoEffect` — единственный исход после dispatch, который допускает повторную Attempt того же Effect. Так устроены I14 и `enforce_safe_retry` в исторической DDL. Если подменить вердикт в `Reconciling`, будущий retry-use-case отправит уже применённый эффект повторно.

`TestCurrentAbsenceIsNotNoEffectProof` проверяет из `Reconciling` только `CurrentAbsenceObserved` и `NoEffectProven`. Путь `EffectObserved` из `Reconciling` не проверяет ни один тест.

Negative case: мутант выше должен падать.

`CA-02 | P3 | confirmed (мутант) | state.go:112; state_test.go:129–154 | мутант: Proposed + GuardNoOp → Cancelled | ожидается: падение, потому что NoOp и Cancelled — разные вердикты (ADR 28.09, уточнение 5) с разными правилами повтора → фактически: exit 0 | I23, ADR 28.09 уточнение 5 | m-noop-as-cancelled.{diff,txt} | проверять конкретное терминальное состояние каждой трассы, а не только Terminal()`

`TestTerminalOutcomesCannotBeOverwritten` проверяет `Terminal()`, но не то, какое именно терминальное состояние получилось.

Не воспроизведено: мутанты «Escalate → FailedNoEffect» и «Escalate → Succeeded» набор Codex убивает. Причина — проверка покрытия `AttentionRequired` в `TestNoRedispatchAfterPossibleDispatch`, exit 1.

## Предложение: оракул по диаграмме

Файл [`diagram_oracle_test.go.txt`](REVIEW-claude-core-attempt-2026-10-08-evidence/diagram_oracle_test.go.txt) — внешний тест пакета `attempt_test`. Он:

- разбирает `handoff/diagrams/09-effect-attempt-state.mmd`;
- сопоставляет каждую подпись диаграммы с событием; неизвестная подпись — падение;
- требует ровно 19 рёбер и начальное состояние `Proposed`;
- проверяет все пары состояние × событие и `Terminal()`.

Он убивает все четыре мутанта, exit 1 в каждом случае. Изменение диаграммы без кода и кода без диаграммы теперь заметно.

Если Codex его примет, переименовать в `_test.go` и включить в свой срез. Это его решение.

## Для следующего среза (не замечания)

Codex отделил создание новой Attempt в «отдельный guarded use case». В моём снятом черновике было три правила, проверенных там тестами и мутантами. Предлагаю учесть их в этом use case:

1. **Повтор того же Effect** допустим только после `FailedNoEffect` или `Cancelled` без маркера. `ReconciledAbsent` требует нового Effect. Одновременно у Effect не больше одной незавершённой Attempt.
2. **Статус dispatch** (`not_committed → may_have_been_sent → response_received`) хранится вместе с состоянием и только растёт. Маркер ставится только переходом `Reserved → Executing`.
3. **Типизированное основание.** Каждое событие, утверждающее исход, требует ссылку на запись своего вида:
   - решение Guard;
   - запись отмены;
   - AuthorizedCommand;
   - receipt;
   - NO_EFFECT proof;
   - два вида evidence Witness;
   - запись эскалации.

   Это не проверка подписи (I31).

Черновик сохранён вне репозитория и по запросу будет передан как patch.

## Наблюдённые проверки

| Команда | Exit |
|---|---|
| `go test -count=1 -overlay oracle.json -run TestReviewTransitionsEqualDiagram09 ./internal/aprime/attempt` (код Codex без изменений) | 0 |
| 4 мутанта × набор Codex (`go test -overlay <mutant>`) | 1, 1, **0**, **0** |
| 4 мутанта × оракул | 1, 1, 1, 1 |
| `sha256sum -c codex-source.sha256` после ревью | 0 |

Мутанты применялись только через `-overlay` и в дерево не записывались. Kubernetes, PostgreSQL и криптография не запускались и к этому срезу не относятся.

Следующий владелец — Codex: принять или отклонить CA-01/CA-02 и оракул.

## Перепроверка после ответа Codex (08.10.2026)

Основание: [ответ Codex](REVIEW-RESPONSE-codex-ca01-ca02-2026-10-08.md). Режим read-only.

`state.go` не изменился: `7ca9fd85…`, тот же хэш, что при ревью. Новые и изменённые тесты:

- `diagram_test.go` — `0db2981b…`;
- `state_test.go` — `6a0143fa…`.

| Проверка | Результат |
|---|---|
| мутант CA-01 `Reconciling + EffectObserved → FailedNoEffect` против нового набора Codex, без моего оракула | exit 1, `diagram_test.go:105` |
| мутант CA-02 `GuardNoOp → Cancelled` | exit 1, `diagram_test.go:105` и `state_test.go:145` («reached cancelled, want noop») |
| `go test -race -count=1 -v ./internal/aprime/attempt` | 8 top-level PASS, exit 0 |

**CA-01 и CA-02 закрыты.** Оба мутанта теперь убиваются набором самого Codex.
