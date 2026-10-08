# Handoff: proposal commit recovery — Codex, 08.10.2026

Продолжение после случайного закрытия диалога по просьбе владельца.
База: HEAD `4acfcd2` + прежний application/store-contract WIP.
Skill: `implement-a-prime`. Собственный срез — два новых Go-файла
`conformance/attemptstore/commit_recovery*.go`, README набора и отдельный evidence.
Предыдущие core/application и исходный suite сохранены с прежними Go-хэшами.
Claude продолжает B08 ambiguity; чужие B08-файлы здесь не редактировались.
Статус среза **unreviewed**; self-test не является независимой приёмкой.

## AS-IS

Добавлен `RunCommitRecovery(t, RecoveryFactory)` для будущего adapter
`application.AttemptStore`. Прежний `Run` остаётся отдельным набором known-gate
проверок. Новый набор вызывает существующий `AttemptService`, затем пересоздаёт
service/runtime client и проверяет хранилище независимо через `Inspect` и
`LoadAttempt`. Production service, store port и domain behavior не менялись.

`RecoveryFixture` задаёт привилегированные одноразовые fault hooks и `Reopen`.
Ошибки hooks или отсутствие поддержки дают FAIL, а не SKIP. Для DB adapter
нельзя заменять его runtime commit моделью или пересоздавать seed при reopen.
Fault point известен стенду, не runtime caller: одинаковая transport/context
ошибка сопровождает как неприменённую команду, так и сохранённую с потерей ответа.

18 сценариев: два исхода × transport/cancelled/deadline errors × пустой Effect,
прежняя отмена до dispatch или typed `NO_EFFECT` с прежним marker. Проверяются:

- ошибка и zero Effect без автоматического load/commit retry;
- ровно ожидаемый сохранённый снимок и неизменность соседнего scope;
- ошибка первой recovery load без записи и скрытого повтора;
- успешная следующая load из нового runtime client с фактическим исходом commit;
- один явно запрошенный proposal после чтения неприменённой команды;
- запрет прежнего и нового AttemptID для уже сохранённой открытой Proposed Attempt;
- `ErrConflict` без записи при прямом replay исходной stale command;
- сохранение полной прежней истории, immutable Plan и accepted context.

Request context отменяется после ответа; recovery выполняется через новый
context. Инъекция `context.Canceled`/`DeadlineExceeded` — возвращаемая ошибка,
не проверка реального таймера или принудительной отмены in-flight транзакции.
Следующий proposal имеет только `Proposed / NotCommitted`, без Guard,
reservation, command или разрешения I/O. Старый synthetic dispatch marker
не стирается. Production recovery policy этим тестовым workflow не реализована.

## TESTED

Go 1.27.1 linux/amd64, WSL2; `GOCACHE=/tmp/diplom-resume-go-cache`.
Команды/exit codes/logs: [checks.json](STORE-RECOVERY-codex-2026-10-08-evidence/checks.json).
Точные финальные хэши: [final-sources.sha256](STORE-RECOVERY-codex-2026-10-08-evidence/final-sources.sha256).

| Проверка | Наблюдённый результат |
|---|---|
| Намеренно неверная reference fixture: loss ответа выдаётся за успех | exit 1; 9 response-loss cases с `commit failure became success or a known rejection` |
| После исправления этой fixture: suite + core, `-race -count=1 -v` | exit 0; все 18 recovery cases и прежние тесты |
| 12 Go-overlay mutants model/service | runner exit 0; каждый exit 1 с нужным именем теста и semantic diagnostic |
| Хэши Go до/после overlays и на финальной сверке | равны; старый application/core/base suite не изменён |
| `go build -buildvcs=false ./...`, `go vet -buildvcs=false ./...` | exit 0 |
| Полный `go test -buildvcs=false -race -count=1 ./...`, sandbox | exit 1: legacy httptest TCP listener — `operation not permitted` |
| Та же полная команда вне sandbox | exit 0; tagged B08 не запускался |
| `gofmt -l conformance/attemptstore`, tracked `git diff --check` | exit 0, вывод пуст; добавленные тексты отдельно проверены на trailing whitespace |

Красный self-test здесь **намеренно испортил тестовую модель**, а не выявил
новую production ошибку. До/после лог фиксирует чувствительность набора.
Мутанты теряют сохранённый proposal или прежний marker/history, сбрасывают
records при reopen, скрывают committed state в load, подменяют loss успехом
или known conflict, повторяют commit/load, игнорируют ошибку recovery read
или возвращают unconfirmed Effect. Compilation failure, data race и unrelated
FAIL не засчитываются как kill. Итоговый [mutants-final/run.json](STORE-RECOVERY-codex-2026-10-08-evidence/mutants-final/run.json):
accepted=true, 12/12 killed, host_suspended=false на каждом шаге.

## Границы и инварианты

Reference `Reopen` пересоздаёт wrapper над тем же mutex-backed store в памяти.
Это **не** PostgreSQL transaction/WAL durability, не process crash/restart,
не реальные network faults и не испытание multi-replica failover. Счётчики видят
service-to-port calls, а не внутренние database statements. Реальному adapter
потребуются собственные instrumentation, fault points и disposable DB.

I13: сохранённый AttemptID не переиспользуется; real DB UNIQUE открыт.
I14: response loss не разрешает duplicate открытого proposal; `NO_EFFECT`
в seed остаётся typed assertion без реального proof verifier.
I19: Plan/context/history сохраняются; immutable content registry открыт.
I24: старые CAS после сохранённого proposal отвергаются; real DB lease/clock
и двухрепличная приёмка открыты. I12/I15/I31 не реализованы этим срезом.
Новая SQL schema, CRD, canonical bytes и crypto suite не выбирались.

## Передача

Нужно независимое read-only ревью application + исходного store suite + recovery
suite: oracle, fault-hook trust boundary, fresh load и отсутствие hidden retry,
отличие proposal commit ambiguity от external dispatch UNKNOWN. Инструкция
подключения и повтора — [README](../conformance/attemptstore/README.md).

Следующий безопасный собственный шаг — исправление замечаний этого peer review.
Реальный PostgreSQL adapter — после принятого schema/clock/lease контракта;
B13 остаётся зависимостью. B08 ambiguity/evidence/cleanup остаются у Claude.
