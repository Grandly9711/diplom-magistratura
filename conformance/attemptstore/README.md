# Контракт AttemptStore: proposal без dispatch

`Run(t, factory)` — повторно используемый набор для adapter порта
[`application.AttemptStore`](../../internal/aprime/application/ports.go).
Adapter-тест передаёт factory отдельного одноразового хранилища; импорт пакета
не создаёт БД, не применяет миграции и не запускает сетевые операции.
Сейчас factory существует только для тестовой mutex-модели в `suite_test.go`.
PostgreSQL adapter, новая схема и реальный lease clock отсутствуют.

Набор вызывает `CommitAttempt` напрямую: успешная предварительная проверка
`AttemptService` не может скрыть отсутствующий gate в adapter. После успешного
commit проверяются независимый `Inspect` и новый runtime `LoadAttempt`.
Проверяется полный снимок: Operation, Plan, Placement, Effect и история Attempt.
Допустимое изменение — ровно одна новая `Proposed / NotCommitted` Attempt;
reservation, Guard, marker и разрешение внешнего I/O не появляются.

| Сценарии | Проверяемое поведение |
|---|---|
| Первый proposal, Update с UID/opaque RV | Сохранение immutable контекста и preconditions |
| Retry после отмены до dispatch или `NO_EFFECT` | Сохранение всей истории, включая прежний marker и typed basis |
| Закрытая, неизвестная Operation; cancel/supersede flags | Отказ даже при локально retryable child |
| Изменённый accepted context с актуальными CAS | Отказ по Target (cluster/namespace/Deployment/container) и остальным восьми полям intent |
| Stale Operation/Effect versions | Отказ `ErrConflict`, без записи |
| Чужие store metadata, scope, identity, worker/epoch | Отказ load и commit, без изменения исходных записей |
| Смена worker/epoch, истечение lease | Отказ старому владельцу в commit |
| Open/UNKNOWN/current absence/прочие неразрешающие исходы | Нет blind retry |
| Неверный/повторный AttemptID | Отказ; uniqueness проверяется также между Effect/scopes одного store |
| Две конкурентные команды одной версии | Один CAS-победитель и одна новая Attempt |
| Один AttemptID в двух конкурентных Effect | Один владелец ID, проигравшая запись неизменна |
| Отменённый context, отсутствующий Effect | Известный отказ; отсутствующая запись не инициализируется |
| Два composite scope | Чужой domain отвергается; работа одного scope не меняет другой |

`Fixture` отделяет runtime port от привилегированных setup/inspection hooks.
Factory обязана изолировать каждый subtest, подготовить backing records для
synthetic refs и зарегистрировать cleanup через `t.Cleanup`. `Inspect` читает
authoritative записи даже после потери worker claim, без возврата cached proposal.
`SetOperation` нужен также для намеренно противоречивых projection fixtures:
это fault injection проверки контекста, не разрешение runtime менять accepted
intent. При интеграции реальной схемы нужно согласовать такие fixtures с её
immutable constraints; нельзя незаметно отключать constraints или подменять
реальный `CommitAttempt` моделью ради зелёного результата.
`ReplaceClaim`/`ExpireClaim` используют lease/clock самого adapter. Числа версий
в seed — условные значения, не решение о новой SQL schema/canonicalization.

Отказ по **известному** gate в этих сценариях не должен менять записи.
Потеря ответа после возможного commit — другой случай: ошибка не доказывает
rollback. Дополнительный `RunCommitRecovery` ниже требует явных adapter-specific
fault hooks; application уже не повторяет commit автоматически. Набор не проверяет
authenticated DB role, SQL isolation/durability, clock correctness, restore,
proof signatures, budgets, placement holds или Kubernetes fencing. Успешная
mutex-модель не закрывает эти gates.

Из корня репозитория:

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore
python3 handoff/STORE-CONTRACT-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-attemptstore-mutants-new
```

Выходной каталог runner должен отсутствовать до запуска. Мутанты изменяют
только тестовую модель через Go overlay; исходники adapter/application не
перезаписываются. Compilation failure, data race и посторонний FAIL не считаются
kill: runner требует конкретный subtest и semantic diagnostic, зелёную базу,
неизменные source hashes и отсутствие wall/monotonic drift больше 60 секунд.
Статус этого среза — **unreviewed**; evidence и пределы приёмки зафиксированы
в [handoff](../../handoff/HANDOFF-codex-attemptstore-contract-2026-10-08.md).

## Потеря ответа после proposal commit

`RunCommitRecovery(t, recoveryFactory)` — отдельный набор из 18 сценариев.
`RecoveryFixture` дополняет исходный `Fixture` одноразовыми ошибками commit/load
и `Reopen`, который открывает новый runtime client к тем же authoritative records.
Для реального adapter эти hooks обязаны действовать на его настоящий путь:
подмена `CommitAttempt` моделью и повторное создание seed при `Reopen` недопустимы.
Отсутствующие hooks или ошибка их установки дают FAIL, а не SKIP.

Проверяются два заранее заданных **тестовым стендом** исхода: команда не применена
и команда сохранена с потерянным ответом. Для обоих клиент получает одинаковые
ошибки transport, `context.Canceled` или `context.DeadlineExceeded`: тип ошибки
не определяет rollback. Это инъекция возвращённой ошибки, не проверка реального
deadline/сетевого разрыва. Исходный request context отменяется после ответа;
recovery использует новый context и заново созданный `AttemptService`.

В каждом сценарии:

1. Service возвращает zero Effect и ошибку, вызывает load/commit ровно по одному разу.
2. Привилегированный `Inspect` проверяет полный фактически сохранённый снимок
   и неизменность соседнего scope.
3. Первая recovery load завершается ошибкой: новая запись и скрытый повтор запрещены.
4. Следующая load через новый runtime client читает фактический исход commit.
5. Если command не применён, явно запрошенный после чтения повтор сохраняет
   ровно один proposal. Если command сохранён, новый service отвергает как тот
   же AttemptID, так и другой ID для всё ещё открытой Proposed Attempt; прямой
   повтор исходной stale command получает `ErrConflict` без записи.

Каждый вариант проверяется для пустого Effect, прежней отмены до dispatch и
typed `NO_EFFECT` с прежним marker. Полная история сохраняется; новая Attempt
не получает Guard, reservation, command или разрешение I/O.

```go
func TestDatabaseAttemptStore(t *testing.T) {
    attemptstore.Run(t, newDatabaseFixture)
    attemptstore.RunCommitRecovery(t, newDatabaseRecoveryFixture)
}
```

Обе factories в примере — будущие adapter-specific реализации, сейчас их нет.
`commit_recovery_test.go` применяет набор только к существующей mutex-модели.
`Reopen` этой модели пересоздаёт wrapper над той же памятью; process crash,
PostgreSQL transaction/WAL durability и реальный transport fault не испытаны.
Счётчики suite наблюдают service-to-port calls; внутренние database statements
и возможные внутренние retries adapter требуют его отдельного tracing.
Новый production recovery use case этим набором не реализован.

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore -run '^TestReferenceModelSatisfiesCommitRecoveryContract$'
python3 handoff/STORE-RECOVERY-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-attemptstore-recovery-mutants-new
```

Recovery runner использует Go overlays для 12 нарушений service/model;
требует конкретный named FAIL и diagnostic, зелёную базу, отсутствие data race
и неизменные source hashes. Никакие repository Go-исходники не переписываются.
Статус **unreviewed**; [отдельный handoff и evidence](../../handoff/HANDOFF-codex-attemptstore-recovery-2026-10-08.md).
