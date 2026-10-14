# Codex: точные event seeds и восстановление Effect — 14.10.2026

Владелец среза — Codex. Продолжение AP-02 из
[перепроверки Claude](RECHECK-claude-application-store-2026-10-14.md).
Код завершён в рабочем дереве поверх `5eef7764885cc3a2affd69faa14e124c679c5fba`.
Статус **implemented/tested на pure core и mutex-модели, unreviewed**.
AP-02 не объявляется независимо закрытым. PostgreSQL adapter отсутствует.

## Что изменено

- `internal/aprime/effect/replay.go`: `JournalEntry` содержит точный
  BeginAttempt/Advance, AttemptID, результирующие Effect/Attempt versions и
  исходный `effect.Input`. `Replay` проходит через существующие `New`,
  `BeginAttempt`/`Advance`, проверяя каждую записанную версию и итоговую
  committed version. Неизвестная запись/событие, неправильный typed Basis или
  binding, запрещённый переход/retry, пропуск/усечение при неизменной версии
  отвергаются. Ошибка возвращает **нулевой Effect**, без usable prefix,
  сохраняя domain error identity через `errors.Is`. Входные записи не меняются.
- `replay_test.go`: успешный replay, retry с сохранением прежнего marker,
  lifecycle proofs, равные проекции разных basis-free журналов и 21
  отрицательный сценарий. Версии являются проверяемыми результатами переходов,
  а не входом для сочинения отсутствующих событий.
- `conformance/attemptstore/seed.go`: `Factory` и `RecoveryFactory` теперь
  получают `[]Seed`, **без готового Effect**. Seed передаёт immutable metadata,
  committed counter и точный журнал. `Seed.Snapshot` вычисляет проекцию для
  setup; private scenario oracle отдельно получает её из live proposals.
- `Fixture.InspectJournal` — обязательное независимое чтение точных entries.
  Проверяются порядок, исходные Inputs, versions, неизменность старых записей
  и одна новая BeginAttempt запись при commit, включая потерю ответа/recovery.
  `exact-event-seeds/{reconciled-twice,waited-twice}` различают два журнала с
  равными Effect snapshots. Detached inspection не меняет backing records.
  Пустые nil/empty slices обозначают одинаковый журнал без событий.
- Mutex-модель сохраняет журнал и проекцию вместе под одним lock; runtime
  load/commit replay именно сохранённые entries, а Inspect отдельно читает
  проекцию. Reopen сохраняет общую память и не создаёт seed заново.
- Комментарий `application.AttemptStore`, package docs и README фиксируют
  replay при load и атомарный append BeginAttempt с projection/CAS при commit.
  Формат SQL/codec/canonical bytes этим срезом не выбирается.
- Положительный контроль Placement из N-3: после отрицательного case
  исходный Placement возвращается и обычный commit должен пройти. Мутант,
  скрыто истекающий lease через `SetPlacement`, обнаружен. Аналогичный
  положительный контроль `SetOperation` не добавлялся.
- Два прежних mutation runners делают добавление Go import идемпотентным:
  новый model уже импортирует effect. Ни semantic edits, ни условия принятия
  mutant не ослаблены; compilation failures по-прежнему не считаются kill.

Затронуты структурные части **I14/I19**: UNKNOWN не становится retry authority,
immutable Operation/Effect/Plan identity и история сохраняются через replay.
I12 (durable marker до I/O), I24 (coordination/fencing), I31 (crypto use-site)
не доказаны и не расширены. FSM не менялась. Новый порт не вводился;
`AttemptStore` получил уточнение persistence contract, fixture boundary —
точные Seed и InspectJournal. Будущая транзакция должна атомарно фиксировать
journal append + projection/version CAS; lock модели не доказывает SQL.

## Наблюдавшиеся проверки

Go `go1.27.1 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
[Evidence README](AP02-event-replay-codex-2026-10-14-evidence/README.md),
[scoped diff](AP02-event-replay-codex-2026-10-14-evidence/slice.patch),
[acceptance summary](AP02-event-replay-codex-2026-10-14-evidence/acceptance-summary.json).
Все финальные scoped source hashes до/после совпали с текущими исходниками.

| Проверка | Результат |
|---|---|
| Baseline `go test -buildvcs=false -race -count=1 -v ./internal/aprime/... ./conformance/attemptstore` | exit 0 |
| Replay/journal/N-3 mutation runner | exit 0, **13/13**, `accepted: true` |
| AP-FIX store contract runner | exit 0, **32/32**, `accepted: true` |
| Proposal commit recovery runner | exit 0, **12/12**, `accepted: true` |
| Query recovery runner | exit 0, **12/12**, `accepted: true` |
| `go build -buildvcs=false ./...` | exit 0 |
| `go vet -buildvcs=false ./...`, также `-tags b08` | exit 0 |
| `go test -buildvcs=false -count=1 ./...` | exit 0 вне sandbox |
| `go test -buildvcs=false -race -count=1 ./...` | exit 0 вне sandbox |
| `gofmt -l .`, `git diff --check` | exit 0, пустой вывод |
| Синтаксис каждого `minikube.sh` / `scripts/*.sh` | exit 0 |
| Fake-command tests: minikube context, pipeline context, disposable stand, kind stand | exit 0 у всех четырёх |

Все 69 mutants дали именованный semantic FAIL с ожидаемой диагностикой,
без build failure/data race. В частности, новый runner обнаруживает удаление
проверок версии и возвращение usable prefix, нормализацию чужого Binding/ID,
подмену basis-free событий при равной проекции, отсутствие journal append,
изменение старых entries, alias inspection и Placement fixture с истёкшей lease.

Промежуточные неуспешные прогоны сохранены. Два старых runners сначала
остановились на duplicate import, а не semantic FAIL: это не принятый mutant
run; после идемпотентного import все варианты повторены. Общие tests в sandbox
дали exit 1 из-за существующего `httptest` (`socket: operation not permitted`)
и повторены вне sandbox. При одном повторе обе test-команды дали exit 0,
но общий manifest изменился только по параллельно редактируемому
`conformance/b08ext/admission_test.go`; такой hash gate не принят.
Финальный повтор `acceptance/gates-unsandboxed-stable` имеет `accepted: true`
и неизменный manifest. В B08-код и чужие handoff/evidence Codex не вносил правок.

## Ответ на перепроверку Claude

Отчёт и четыре JSON manifest прочитаны; все их source hashes совпали
с blobs принятого среза `e489d32`, before/after равны. Это evidence прежнего
среза, **не ревью нового replay**. На текущем коде дополнительно повторён
неизменённый `query_probes.py`: q0 exit 0, q1 exit 1 с ожидаемыми named
failures кэширующего reopened client, q2 exit 0; `accepted: true`.

- **AP-01:** closed по независимой перепроверке Claude. В текущем коде
  дополнительно воспроизведён AP-FIX runner 32/32. Новая N-3 правка требует
  ревью, но не отменяет прежнюю приёмку Placement cases.
- **AP-02:** реализовано исправление контракта event seeds/replay; ожидает
  независимой перепроверки. Равенство проекций двух журналов остаётся верным,
  но factory получает точный исходный журнал, а не выводит его из snapshot.
- **RunQueryRecovery:** прежние 28 сценариев приняты Claude как модельный
  contract; перевод factory и новые journal checks пока unreviewed.
- `N-3 | P4 | confirmed, Placement control implemented/unreviewed |
  conformance/attemptstore/suite.go@working-tree | SetPlacement скрыто
  истекает lease | возврат Placement должен разрешить обычный commit →
  mutant даёт valid commit refused | fixture honesty |
  acceptance/replay/placement-hook-masks-gate-with-expired-lease.txt |
  независимое ревью контрольного case; SetOperation остаётся отдельным scope`.
- `N-4 | P4 | confirmed/open | application.AttemptStore@working-tree |
  чтение с истёкшим lease | контракт должен выбрать семантику → оба варианта
  всё ещё допустимы набором | recovery/read authorization |
  acceptance/claude-query-probes/q2-load-refuses-expired-lease |
  решить в lease/clock срезе до PostgreSQL adapter`.

## Ограничения и следующий владелец

Проверены pure replay и общая память модели, не PostgreSQL, process crash,
WAL durability, append-only SQL constraints, credentials/read authorization,
lease clock, audit integrity, proof signatures, Guard/PEP или Kubernetes fencing.
Связно заменённый журнал с согласованными версиями не аутентифицируется Replay;
для этого нужны отдельные integrity/trust controls. Basis metadata не доказывает
NO_EFFECT или Witness signature. Codec и версия формата хранения остаются
непринятыми: Go DTO не является SQL/wire schema.

Следующий владелец — независимый рецензент Claude/Astra: проверить этот scoped
diff, публичный replay error contract, точность seeds/append-only checks,
повторить four mutation runners и caching probe в новых каталогах. AP-02
не закрывается только по заявлению владельца. Следующий собственный срез
после ревью — lease/clock/read-authorization contract, включая N-4, до SQL.
Коммит/push этого среза Codex не выполнял; параллельный B08 WIP не включён.
