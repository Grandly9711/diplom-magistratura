# Handoff: conformance-контракт AttemptStore — Codex, 08.10.2026

База HEAD `4acfcd2` + application WIP из
[предыдущего handoff](HANDOFF-codex-application-attempt-2026-10-08.md).
Skill: `implement-a-prime`. Собственный срез: `conformance/attemptstore/**`
и `STORE-CONTRACT-codex-2026-10-08-evidence/**`. Application, прежний core,
SQL, зависимости и чужие B08 admission/ambiguity не редактировались.
Статус **unreviewed**: ни этот набор, ни текущий application WIP не стали
независимо принятыми на основании self-test.

## AS-IS и изменение

Продолжен незавершённый набор conformance из рабочей копии: `Run(t, Factory)`
применим к будущему реальному `application.AttemptStore`. Набор отправляет
`AttemptCommit` прямо в store, минуя предварительный `AttemptService` gate.
После успеха полные записи читаются отдельно через привилегированный `Inspect`
и runtime `LoadAttempt`. Запись может добавить только одну Proposed Attempt;
Guard, reservation, command и dispatch marker в ней отсутствуют.

20 групп сценариев проверяют:

- первый proposal и сохранение Update preconditions (UID/opaque RV);
- retry после отмены до dispatch и после typed `NO_EFFECT`, с сохранением
  всей прежней истории и marker;
- закрытые/неизвестные Operation, cancel/supersede flags, retry restrictions
  при open/UNKNOWN/current absence/denied/noop/succeeded/attention_required;
- CAS Operation и Effect, полный store/scope/identity/worker/epoch, смену
  claim и expiry assertion, отсутствие скрытой инициализации missing Effect;
- все девять accepted-context полей при **актуальных** CAS tokens: Target
  проверяется отдельно по cluster/namespace/Deployment/container;
- invalid/duplicate AttemptID, его uniqueness между Effect/scopes одного store,
  включая двух конкурентных callers;
- единственного CAS-победителя и отсутствие изменений соседнего scope.

В исходной тестовой модели отсутствовали accepted-context gate и store-wide
AttemptID uniqueness. Новые тесты сначала воспроизвели обе ошибки с exit 1:
`store admitted work through accepted context gate` и
`store admitted work through store-wide attempt ID gate`.
[Before log](STORE-CONTRACT-codex-2026-10-08-evidence/before-new-gates.txt)
относится к промежуточному набору с одним Target case; итоговые четыре Target
cases дополнительно проверены на final hashes.

Модель исправлена независимо от `application.ProposeAttempt`: явно сравнивает
accepted metadata и проверяет уже использованные AttemptID во всех records
под тем же mutex. Она также сверяет Plan/Effect и Placement. Это test-only
reference adapter, без composition root или подключения к runtime.

## TESTED

Go 1.27.1 linux/amd64, WSL2, `GOCACHE=/tmp/diplom-resume-go-cache`.
Команды, exit codes, время и хэши:
[checks.json](STORE-CONTRACT-codex-2026-10-08-evidence/checks.json),
[mutants-final/run.json](STORE-CONTRACT-codex-2026-10-08-evidence/mutants-final/run.json).

| Проверка | Наблюдённый результат |
|---|---|
| Новые intent/AttemptID cases до исправления модели | exit 1, обе именованные semantic-причины |
| `go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore ./internal/aprime/...` | exit 0 на final Go hashes; 20 прямых групп suite |
| 28 Go-overlay mutants модели с `-race` | runner exit 0, все exit 1 с нужным subtest/diagnostic |
| Core + suite hashes до/после overlays | совпали; host_suspended=false во всех шагах |
| `go build -buildvcs=false ./...` | exit 0 |
| `go vet -buildvcs=false ./...` | exit 0 |
| `go test -buildvcs=false -race -count=1 ./...`, sandbox | exit 1: legacy httptest не смог открыть TCP socket |
| Та же команда вне sandbox | exit 0; tagged B08 не запускался |
| `gofmt -l conformance/attemptstore` | exit 0, вывод пуст |
| `git diff --check` | exit 0 для tracked diff |

Мутанты удаляют каждый из девяти context checks отдельно, store uniqueness,
gate в load, state/cancel/supersede, два CAS, worker/epoch/lease/store/Plan
identity, composite scope; также признают commit без записи, теряют историю
и разрешают blind UNKNOWN retry. Отдельный mutant воспроизводит двух владельцев
одного AttemptID при конкуренции между Effects. Compilation failures, races и
посторонние FAIL не засчитываются как kill.
Старый `mutants/` относится к прежним исходникам/15 вариантам и не служит
приёмкой итогового набора. Авторитетны `mutants-final/` и final source manifest.

## Границы утверждений

Введена спецификация проверки adapter, **не** PostgreSQL adapter, новая база
или реализация SQL isolation/durability. Mutex — модель транзакции; expired
lease — assertion. Реальное время, caller authentication, DB grants,
restore identity, immutable PlanID→content registry и невозможность подделки
basis refs остаются отдельными adapter gates.

Fault fixtures `SetOperation` намеренно создают несовпадение accepted projection
с immutable Plan. При реальной схеме следует согласовать setup с её constraints:
нельзя ради зелёного набора отключать их или заменять runtime commit моделью.
References и fixture version 1 не доказывают подписи, свежесть или существование
новой SQL v1. `NO_EFFECT` в положительном seed — типизированная assertion,
без проверки реального B09 proof.

Набор проверяет неизменность записей только после **известных gate rejections**.
Потеря ответа после возможного commit остаётся неоднозначной; error не означает
rollback. Реальные transaction/transport faults, crash/recovery и reload до
explicit retry здесь не испытаны. App-service запрет автоматического retry
проверен в его собственном наборе, не доказан для нового DB adapter.

| Инвариант | Статус этого среза |
|---|---|
| I13 | Тестовая модель отвергает duplicate AttemptID, в том числе между Effects/scopes; real DB UNIQUE открыт |
| I14 | Retry gates и сохранение старого dispatch history покрыты; proof semantics открыты |
| I16 | Сверка externally pinned store metadata покрыта; restore/actual DB identity открыты |
| I19 | Неизменность Plan/accepted context при proposal покрыта; immutable-content registry открыт |
| I24 | CAS/scope/claim/expiry проверены в модели; real lease clock и multi-replica DB gate открыты |
| I12/I15/I31 | Budgets, marker-before-I/O и криптографическая проверка не входят в срез |

## Передача и следующий безопасный шаг

Нужен независимый read-only review suite вместе с application port: проверить
точность oracle, fresh CAS в context cases, global AttemptID interpretation,
корректность fixture boundary и честность ограничения ambiguous commit.
Инструкция подключения и повтора:
[conformance/attemptstore/README.md](../conformance/attemptstore/README.md).

Следующий собственный безопасный шаг — разбор и исправление замечаний peer
review этого application/store-контракта. Реальный PostgreSQL adapter — после
принятого schema/clock/lease контракта; B13 остаётся зависимостью. Срез не
фиксирует SQL/CRD/crypto schema и не закрывает целый Э4. B08 rerun/cleanup
и его evidence остаются у Claude.

Продолжение после восстановления диалога: [proposal commit recovery suite](HANDOFF-codex-attemptstore-recovery-2026-10-08.md).
Это отдельные fault-injection проверки модели и будущего adapter; они не меняют
прежние claims о PostgreSQL/durability и не заменяют peer review.
