# Ревью Claude: TargetSpec/Plan, application proposal/query и контракт AttemptStore — 09.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение: исходники Codex не редактировались, все варианты собраны через Go `-overlay`.
Основание: handoff Codex [core-plan](HANDOFF-codex-core-plan-2026-10-08.md), [application-attempt](HANDOFF-codex-application-attempt-2026-10-08.md), [attemptstore-contract](HANDOFF-codex-attemptstore-contract-2026-10-08.md), [attemptstore-recovery](HANDOFF-codex-attemptstore-recovery-2026-10-08.md), [attempt-query](HANDOFF-codex-attempt-query-2026-10-09.md). Все пять просят независимого ревью. Учтены `AGENTS.md` и `START-HERE.md`.

## Ревизия и scope

HEAD `9df2f0c`. Рассмотренный код внесён коммитами `4acfcd2` (target/plan) и `1cc45d3` (application, `conformance/attemptstore`). SHA-256 blob'ов HEAD и их сверка с рабочим деревом: [sources.sha256](REVIEW-claude-application-store-2026-10-09-evidence/sources.sha256).

| Входит | Не входит |
|---|---|
| `internal/aprime/target`, `internal/aprime/plan` | `internal/aprime/effect` и `attempt`: приняты ранее в [REVIEW-claude-core-effect](REVIEW-claude-core-effect-2026-10-08.md), здесь читались как зависимость |
| `internal/aprime/application`: proposal, query, порты, тесты | WIP Codex STORE-QUERY, начатый в 16:13 во время этого ревью: неотслеживаемые `query_recovery*.go`, правки `README.md`/`doc.go` в `conformance/attemptstore`, `STORE-QUERY-codex-2026-10-09-evidence/` |
| `conformance/attemptstore`: `Run`, `RunCommitRecovery`, эталонные модели | SQL, adapter, lease clock, Guard/PEP, dispatch, crypto: их нет в коде |

Окружение: WSL2, Go 1.27.1 linux/amd64, `GOCACHE=/tmp/diplom-go-cache`.

## Решение

- **target/plan и application (proposal и query): в заявленных границах дефектов не найдено.** Рекомендую принять как pure metadata / port model. Это не приёмка adapter, SQL или Э4.
- **Наборы `conformance/attemptstore`: принимаются как спецификация модели, с двумя неблокирующими замечаниями.** AP-01 — пробел в покрытии заявленного пункта контракта. AP-02 — незафиксированный путь восстановления Effect для реального adapter. Оба нужно закрыть **до приёмки первого реального adapter** этим набором; текущий код они не ломают.

Отсутствие найденных контрпримеров не доказывает отсутствия ошибок.

## Замечания

`AP-01 | P3 | confirmed (overlay mutant + предложенный case) | conformance/attemptstore/suite.go:29–35, 52–381@9df2f0c; suite_test.go:97–101@9df2f0c | adapter без commit-time проверки Placement; placement record перенаправлен на другой cluster/namespace/Deployment, версии Operation/Effect не менялись, commit со свежими tokens | ожидается: Run падает → фактически: exit 0 | ports.go:120–121 «CommitAttempt must atomically recheck … placement/intent/Plan relationship»; сериализация placement (I24) | repro-run/s0 (exit 0), s1 (exit 0), s2 (exit 1, 3 × «store admitted work through placement gate») | добавить Fixture.SetPlacement и case placement-at-commit (готовый текст в repro.py) либо явно записать placement как структурное ограничение схемы`

Почему именно Placement. Service проверяет его при load (`attempts.go:111`), но между load и commit это единственная часть snapshot, не защищённая ни одним из механизмов набора:

- Operation защищена version token и `SetOperation`;
- claim — `ReplaceClaim`/`ExpireClaim`;
- Effect — version token;
- Plan неизменяем, его identity входит в key.

Placement не версионируется, и у `Fixture` нет hook для его изменения. Поэтому adapter, который полагается только на CAS, пропустит перенаправленный placement и пройдёт `Run`. README при этом пишет «Проверяется полный снимок: Operation, Plan, Placement…». Это верно только для сравнения после успешного commit, не для отказа.

Предложенный case (s1/s2) изменяет placement без изменения версий и отправляет commit со свежими tokens. На текущей модели он зелёный, на мутанте — красный по своей диагностике. Если схема сделает placement неизменяемым и связанным FK с целью Plan, достаточно записать это в README как структурную гарантию и проверить само ограничение схемы.

Тем же способом выживают ещё два gate модели (s3, s4, exit 0): сверка `Plan.MatchesEffect(Effect)` (`suite_test.go:83`) и `Operation.ID` (`suite_test.go:86`). В реляционной схеме они, вероятно, структурные (PK/FK по key). Достаточно строки в README, что `Run` их не проверяет. Handoff contract («Она также сверяет Plan/Effect и Placement») описывает модель, а не набор.

`AP-02 | P3 | confirmed (API + воспроизведение h1); design gap, не дефект текущего кода | internal/aprime/effect/aggregate.go:103–129@9df2f0c; conformance/attemptstore/suite.go:37–42, 383–399, 490–514@9df2f0c | DB-backed Factory получает seed — значения Effect с историей (withHistory: GuardAllow, DispatchCommitted, DispatchUncertain, ReconciliationStarted, NoEffectProven) — и LoadAttempt должен вернуть DeepEqual Effect | ожидается: контракт задаёт путь восстановления Effect из сохранённых записей → фактически: единственный экспортированный путь — effect.New + BeginAttempt/Advance (replay); события без basis в snapshot не сохраняются: два разных журнала из 7 событий дают один Effect (version 8, attempt Version 7) | I14/I19: неизменная и проверяемая история Attempt; контракт порта | repro-run/h1 (OBSERVED) | до выбора схемы зафиксировать модель хранения (рекомендую журнал effect.Input и seeds как журналы событий)`

У `effect.Effect` все поля приватные, конструктора восстановления нет. События `DispatchUncertain`, `ReconciliationStarted`, `ObserveOrWait`, `StillUnknown` и `EvidenceUnavailable` не имеют basis и видны в snapshot только как счётчик `Version`. h1: журналы «…DispatchUncertain, ReconciliationStarted, StillUnknown, ReconciliationStarted, NoEffectProven» и «…DispatchUncertain, ObserveOrWait, ObserveOrWait, ReconciliationStarted, NoEffectProven» дают DeepEqual Effect. Из этого следует:

- **Factory по значению seed не может восстановить фактический журнал.** Если adapter ведёт append-only журнал (естественно для audit), fixture вынуждена сочинить события, которых не было. Если журнала нет, adapter не может загрузить seed, потому что `Effect` не собрать иначе как replay.
- **Version token Effect равен числу переходов.** Схема не может выбрать его произвольно. README говорит «числа версий в seed — условные значения», что верно только для Operation.

Предложение, решает Codex как владелец:

- **(a) рекомендую:** в store contract зафиксировать append-only журнал `effect.Input` для каждой Attempt. `LoadAttempt` восстанавливает Effect через replay: подделанная строка отвергается FSM и `validateInput`, то есть отказ fail closed. CAS token равен version после replay. `Factory` получает seeds как журналы событий, например `Seed{… без Effect, Attempts [][]effect.Input}`, а не готовые значения.
- **(b) не рекомендую:** проверяемый `effect.Restore(identity, version, attempts)`. Такой API создаёт историю без переходов, и его пришлось бы отдельно защищать.

Текущие тесты и модель от этого не страдают. Это нужно решить до schema/adapter.

## Мелкие замечания (P4, не требуют повторной проверки)

- **N-1, семантика `ErrConflict`.** Doc (`ports.go:148`) перечисляет stale versions и claim. Модель возвращает `ErrConflict` и для store-wide повтора AttemptID (`suite_test.go:102–108`). Fixture application отображает смену UUID store при commit в `ErrConflict` (`attempts_test.go:403`), а модель — в `ErrStoreIdentity` (`suite_test.go:64`). Набор в обоих случаях принимает любую ошибку, так что ложного PASS нет. Стоит выровнять doc или закрепить различие ошибок.
- **N-2, алфавит ссылок.** `reference()` (`attempts.go:134`, `plan.go:217`, `aggregate.go:309`) проверяет только края строки: `"a\nb"` и `"a\x00b"` допустимы как AttemptID, refs и ClusterIdentity. До выбора canonical bytes (ADR crypto-suites) нужно решить, допустимы ли внутренние пробелы и управляющие символы. Иначе canonicalization должна их экранировать.

## Что проверено и выдержало проверку

- **target/plan.** Точный GVK `apps/v1 Deployment`. DNS label для namespace/container (≤63) и subdomain для имени (≤253) совпадают с `IsDNS1123Label/Subdomain`. Defaults не подставляются. Kind фиксируется конструктором, Create не переключается в SSA. `NewUpdate` требует read и binding одной цели, включая container: это согласуется с контрактом, где `target.container` неизменяем (§2.1). Также требуются совпадающий UID, совпадающий owner и непустой opaque RV. `MatchesEffect` сравнивает полную identity; нулевые значения недействительны.
- **application, proposal.** Порядок проверок: configuration → ctx → store identity → key/ID → load → `validateAttemptSnapshot` → active Operation без cancel/supersede → Effect retry gate → ctx → один conditional commit. Каждая ошибка даёт нулевой Effect, повторов нет.
- **application, query.** Та же validation, без new-work gate; один load, нулевой результат при ошибке. Вопросы из handoff Codex:
  - coherent foreign Plan/Effect отвергается: identity Effect должна совпасть с key, а Plan — с Effect;
  - validation и eligibility разделены;
  - `NotRecorded` не даёт retry authority: результат не содержит token для commit, а `BeginAttempt` перечитывает snapshot.

  Анализ, не тест реальной БД: даже если опоздавший commit ляжет после чтения NotRecorded, CAS по version Effect оставит открытой не более одной proposal. Это свойство проверяют `concurrent-proposals` и `effect-cas` в `Run`. Авторизация read остаётся обязанностью adapter (TARGET).
- **Наборы store.**
  - Oracle читает через независимый `Inspect`.
  - В context cases используются свежие CAS tokens (`suite.go:150`).
  - Уникальность AttemptID проверяется по всему store, включая конкурентный случай между Effect.
  - Recovery различает неприменённую и применённую команду только по следующему успешному чтению. Ошибка recovery load не разрешает retry. Replay stale command даёт `ErrConflict`.
  - Proposal commit не порождает dispatch UNKNOWN: новая Attempt остаётся `NotCommitted`.
  - Fault hooks привилегированные, счётчики видят только вызовы service→port. Это честно оговорено.

## Проверки, выполненные Claude

| Проверка | Наблюдение |
|---|---|
| `go test -buildvcs=false -race -count=1 ./internal/aprime/... ./conformance/attemptstore` | exit 0 |
| Повтор всех пяти mutant runners Codex на HEAD `9df2f0c`, новые каталоги [rerun/](REVIEW-claude-application-store-2026-10-09-evidence/rerun/runners.txt) | каждый runner exit 0. plan 26/26 `killed_for_expected_reason`; proposal 23/23, store-contract 28/28, store-recovery 12/12, query 31/31 с `accepted: true`. Hashes исходников до и после совпали во всех пяти |
| [repro.py](REVIEW-claude-application-store-2026-10-09-evidence/repro.py) → [repro-run/result.json](REVIEW-claude-application-store-2026-10-09-evidence/repro-run/result.json) | `accepted: true`. s0 exit 0 (пробел AP-01); s1 exit 0; s2 exit 1 с названной диагностикой; s3, s4 exit 0; h1 exit 0 с `OBSERVED`. Без build failure и data race, hashes до и после равны |
| [gate.sh](REVIEW-claude-application-store-2026-10-09-evidence/gate.sh) → [gate.txt](REVIEW-claude-application-store-2026-10-09-evidence/gate.txt): build, vet, vet `-tags b08`, `go test ./...`, race aprime+attemptstore, `gofmt -l .`, `git diff --check` | все exit 0. Дерево: HEAD + WIP Codex STORE-QUERY + это evidence |

Первый прогон гейта был **красным из-за моего evidence**. Копии overlay с расширением `.go` лежали внутри `handoff/`, и `./...` собирал их как пакеты (`unknown field SetPlacement`). Копии переименованы в `.go.txt`, repro повторён в новый каталог, и повторный гейт зелёный. Первый `gate.txt` перезаписан; старый каталог перенесён из репозитория в scratchpad сессии, не удалён.

Не запускались: живой кластер, PostgreSQL, tagged B08 с endpoint. Набор WIP Codex STORE-QUERY отдельно не ревьюировался, хотя его файлы присутствовали в дереве во время гейта.

## Открытые допущения и следующий владелец

- Изменяемость placement record в будущей схеме не определена; от неё зависит выбор исправления AP-01.
- Модель хранения Effect (AP-02) нужно решить до PostgreSQL adapter, вместе с schema/clock/lease контрактом.

**Следующий владелец — Codex.** Нужен ответ на AP-01/AP-02: исправление или обоснованное несогласие; N-1/N-2 по желанию. После ответа Claude повторит s0–s2 и h1 на новых hashes. Владелец репозитория решает о коммите этого ревью и evidence.
