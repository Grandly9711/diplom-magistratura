# Handoff: application proposal gate и store port — Codex, 08.10.2026

База: `4acfcd2` (TargetSpec/Plan metadata, независимое ревью ещё ожидается).
Skill: `implement-a-prime`. Собственный срез — `internal/aprime/application`;
чужие B08 admission/ambiguity, CLI, SQL, зависимости и прежние core-пакеты
не менялись. Этот срез **unreviewed**, не полная реализация Э4.

## AS-IS

`AttemptService.BeginAttempt` через consumer-owned `AttemptStore` загружает
существующие Operation/Plan/Effect и предлагает ровно одну новую Attempt.
Вместо произвольной замены aggregate порт получает команду с отдельными
Operation/Effect expected versions и AttemptID. Adapter обязан сам вывести
переход из authoritative records в транзакции. Никаких retries внутри service.

`ProposeAttempt` проверяет:

- externally pinned UUID/schema/canonicalization metadata;
- полные ControlDomain/Placement/CoordinationScope, worker/epoch и
  Operation/Effect/Plan identity;
- совпадение Deployment tuple в scoped Placement с точной целью плана;
  контейнер не входит в Placement, но обязательно совпадает с accepted intent;
- все девять полей принятого контекста: Target, IntentRef/revision,
  PrincipalRef, ClientRequestID, Transport, OwnerRef,
  ArtifactAuthorizationRef и DesiredStateRef;
- Operation допускает новые Attempt: только `active`, без cancel_requested
  и superseded; completed/rejected/cancelled/superseded/accepted/unknown
  не допускаются, даже при локально retryable cancelled/NO_EFFECT child;
- существующие ограничения `Effect.BeginAttempt`: UNKNOWN, текущая absence,
  открытая Attempt и остальные неподходящие исходы не разрешают retry.

Результат только `Proposed / NotCommitted`: без Guard, reservation, marker,
AuthorizedCommand или разрешения I/O. Load/commit errors, в том числе потеря
ответа после возможного коммита, возвращают zero Effect и не повторяются.
Отмена context до commit не вызывает commit. Старые immutable значения и
dispatch history сохраняются.

## Границы

OperationState здесь — **read projection допуска**, не новая durable FSM.
Service не принимает intent, не устанавливает `active` и не обновляет Operation.
Adapter/профиль обязан вывести active только после своих admission/lifecycle
gates. GitOps finalizer/LifecyclePinned из непринятого целиком черновика не
реализованы и этим срезом не принимаются. Rejected может отражать отказ по
авторизации, но чтение времени, expiry/revocation и crypto verifier отсутствуют.

Scope и worker epoch — assertions от adapter. **TESTED** только сравнение
метаданных и взаимодействие service с контрактом. **TARGET** `CommitAttempt`:
повторные проверки store/active Operation/scope/lease/CAS/immutable identity,
проверка authenticated caller, уникальный AttemptID и атомарная запись.
Mutex-backed fixture — модель этого контракта, не PostgreSQL adapter и не
доказательство SQL isolation, durability, clock, безопасности credentials
или Kubernetes fencing. Адapters и composition root пока отсутствуют.

`StoreIdentity{SchemaVersion:1, CanonicalizationVersion:1}` в тестах — условные
fixture values, не выбор версии новой базы и не восстановление утраченной v1.
Canonical bytes/digests, signature suites, proof verification, Guard/PEP,
budgets, dispatch marker, placement holds и actual lease clock не реализованы.
Прежние Cancelled/NO_EFFECT basis references по-прежнему требуют независимого
разрешения и проверки: этот application срез не превращает строки refs в proof.

## TESTED

Go 1.27.1 linux/amd64; `GOCACHE=/tmp/diplom-resume-go-cache`.
Полные команды и exit codes: [checks.json](APP-ATTEMPT-codex-2026-10-08-evidence/checks.json).

| Проверка | Наблюдённый результат |
|---|---|
| Новый тест закрытой Operation, до включения gate | exit 1; именованный тест падал с `closed operation admitted new work` |
| Новый application package с `-race -count=1 -v` | exit 0; 9 top-level тестов |
| Итоговый core baseline с `-race -count=1 -v` | exit 0 на final source hashes |
| 23 Go-overlay mutants с `-race` | runner exit 0; каждый exit 1, нужный тест и semantic diagnostic; hashes до/после равны |
| `go build -buildvcs=false ./...` | exit 0 |
| `go vet -buildvcs=false ./...` | exit 0 |
| `go test -buildvcs=false -race -count=1 ./...`, sandbox | exit 1: legacy httptest не смог открыть TCP socket (`operation not permitted`) |
| Та же полная команда вне sandbox | exit 0; tagged B08 не запускался |
| `gofmt -l internal/aprime/application` | exit 0, вывод пуст |

Конкурентный тест принуждает двух callers прочитать одну версию до commit:
один победитель, один ErrConflict, одна запись. Отдельные сценарии меняют
cancel/supersede/completion/rejection, epoch, store UUID или lease assertion
между load и commit: конфликт без записи и без скрытого повторного load.
Это именно service/port-model тесты; real multi-replica gate остаётся открытым.

Итоговые [mutants/run.json](APP-ATTEMPT-codex-2026-10-08-evidence/mutants-final/run.json)
содержат команды, named diagnostics и время каждого шага. Compilation failure,
data race или unrelated failure не засчитываются как kill. Wall/monotonic drift
больше 60 с отвергает шаг; в итоговом прогоне host_suspended=false везде.
Первый mutant runner был остановлен из-за несовпадения ожидаемой диагностики
седьмого мутанта с фактической (`invalid request touched store`); `mutants/`
сохранён как непринятый запуск. После исправления matcher весь прогон повторён
в новом `mutants-final/`. Go-исходники при этом не менялись.

| Инвариант | Статус среза |
|---|---|
| I13 | Проверяется отдельная identity Operation/Effect/Attempt и ClientRequestID; admission dedup/UNIQUE ещё TARGET |
| I14 | Локальный Effect retry gate сохранён плюс закрытая Operation блокирует новые Attempt; proof verification ещё TARGET |
| I16 | Externally pinned store metadata сравниваются; actual DB identity/restore gate ещё TARGET |
| I19 | Plan/Effect/accepted context/Placement совпадают; DB immutable-content registry ещё TARGET |
| I24 | Передаются scope/worker/epoch и CAS; атомарность/lease доказаны только в fixture model, real DB gate открыт |
| I12/I15 | Reservation, persistent budgets и marker-before-I/O не входят в этот срез |

## Передача

Нужен независимый read-only review `internal/aprime/application`: active projection,
закрытые Operation с retryable child, scoped identity и девять context fields,
команда вместо replace-aggregate, CAS двух версий, отсутствие false success/retry
после ошибки commit. Портовый контракт надо проверить отдельно от fixture.

Следующий безопасный срез: спецификация conformance-тестов реального store
adapter для этого commit, затем его реализация после принятого schema/clock/lease
контракта. B13 и неизменяемый desired-template resolver остаются зависимостями
соответствующих последующих слоёв; новую SQL-базу этим срезом не фиксируем.
Продолжение 08.10: [conformance suite и его evidence готовы](HANDOFF-codex-attemptstore-contract-2026-10-08.md),
статус unreviewed, проверена только тестовая модель, без PostgreSQL adapter.
B08 ambiguity rerun/cleanup и его передача на review остаются у Claude по
указанию владельца; срез не засчитан на основании неполных kind-прогонов.
