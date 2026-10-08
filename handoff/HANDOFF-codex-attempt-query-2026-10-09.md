# Codex: read-only Attempt query — 09.10.2026

Срез `internal/aprime/application`, оставленный в checkpoint 08.10, завершён
после указания владельца «вернись к своим таскам». Общий Go-гейт снова зелёный.
Это реализация и тестирование application/port contract на fixtures; независимое
ревью собственного кода ещё не выполнено.

## Поведение и граница среза

`AttemptQueryService.ReadAttempt` выполняет ровно один read через consumer-owned
`AttemptReader`. Он проверяет externally pinned StoreIdentity, полный scoped key
(domain/placement/coordination, worker, epoch, Operation/Effect/Plan), строку
Operation и её неотрицательную версию, связь Plan/Effect, все девять полей
accepted intent и Placement относительно Target. Чужой или неполный snapshot
возвращает ошибку и полностью нулевой результат.

Вынесенный `validateAttemptSnapshot` используется и query, и `ProposeAttempt`.
Допуск нового Attempt (active Operation, без cancellation/supersession) остаётся
в proposal. Чтение закрытой Operation и исторической Attempt не возобновляет её.
Неизвестное значение OperationState также доступно для чтения: это read
projection, не реализация persistent Operation FSM.

Успешный read возвращает полный detached snapshot и точную запрошенную Attempt.
Отсутствующий ID даёт `AttemptNotRecorded` и нулевую Attempt, сохраняя всю историю.
Это не NO_EFFECT, не доказательство внешнего отсутствия и не допуск retry.
Чтение после неоднозначного CommitAttempt различает записанную и незаписанную
proposal только по следующему успешному snapshot; query не повторяет commit.
Load/cancellation errors не превращаются в отсутствие и не повторяются скрыто.
Read port не предоставляет метода записи. Basis refs не проверяются query.

Изменены собственные `attempts.go` (общий helper), `queries.go` (подключение
validation), `queries_test.go` (query contract и дополнительные negative cases),
`doc.go` (граница package). `ports.go` и `attempts_test.go` из предыдущего среза
не менялись. Application package добавляется в Git целиком; `application.patch`
в evidence содержит его полный снимок как новые файлы, а не diff к checkpoint.
Срезы Claude не редактировались Codex.

## Воспроизводимые проверки

Evidence: [APP-QUERY-codex-2026-10-09-evidence](APP-QUERY-codex-2026-10-09-evidence/README.md).
Рабочее дерево над HEAD `8bdc8acc4f0990bc9e6fbdedbbdccc18a9c23ed6`;
Go `go1.27.1 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
Exact commands, exit codes и stdout находятся в `checks.json`, отдельных логах
и `run.json` mutation runs. `-buildvcs=false` использован во всех Go checks.

| Проверка | Наблюдение |
| --- | --- |
| Red query до исправления, `-race -count=1 -v -run '^TestAttemptQuery'` | exit 1: 15 foreign-snapshot cases, 9 accepted-context cases и повторное чтение после смены epoch обнаружили отсутствующий validation gate |
| Application + весь `internal/aprime/...` + `conformance/attemptstore`, `-race -count=1 -v` | exit 0; в application 18 top-level tests и 118 подтестов, включая 9 query tests и 42 query подтеста |
| Query mutation runner, финальный прогон | exit 0, `accepted: true`, 31/31 mutants killed по named test и ожидаемой semantic diagnostic |
| Прежний proposal mutation runner на новой редакции | exit 0, `accepted: true`, 23/23 mutants killed |
| `go build ./...`, `go vet ./...`, `go vet -tags b08 ./...` | exit 0 |
| `go test -count=1 ./...`, `go test -race -count=1 ./...` | exit 0 вне sandbox, все обычные пакеты зелёные |
| `go test -tags b08 -race -count=1 -v ./conformance/b08ext ./conformance/kubernetes`, endpoint unset | exit 0: 7 top-level PASS, 51 PASS подтест, 21 top-level SKIP; это только offline checks, без живого стенда |
| `gofmt -l .`, `git diff --check` | exit 0, пустой вывод |
| Три fake-command shell checks: pipeline context, live-target helper, minikube context | exit 0 у всех; не доказательство работы с живым Kubernetes |

Первая попытка общего `go test` в sandbox дала exit 1 из-за запрещённых локальных
TCP listeners существующих httptest-тестов. Повтор вне sandbox прошёл; начальный
лог сохранён как `test-sandbox.txt`.

Первый query mutation run не принят: мутант erase-dispatch-marker менял также
нулевую Attempt у missing ID и раньше намеченной UNKNOWN-проверки попадал в другую
semantic diagnostic. Его overlay и лог сохранены в `query-mutants/`. Исправлена
конструкция мутанта (только Recorded result); код application не менялся.
В `query-mutants-final/` весь run принят. Build failure, data race и обнаруженное
расхождение wall/monotonic time не считаются убийством. SHA-256 core sources
до/после обоих принятых mutation runs совпали. Manifest 109 Go/module/shell файлов
также совпал до/после последних full-race и tagged-offline checks.

## Статус инвариантов и открытые границы

- **Implemented/tested:** точный scoped read, accepted context/Placement, закрытые
  Operation, historical ID, сохранение UNKNOWN, отсутствие hidden retry/write,
  нулевой результат при ошибке и передача точных key/context в reader.
- **Implemented/tested на port fixtures:** proposal active gate, существующие
  Effect retry restrictions и conditional commit contract после refactor.
- **Open:** production read/store adapter, SQL isolation/durability, реальные
  credentials/read authorization, B13 trusted clock/lease expiry, crypto suites,
  Guard/PEP, budget, AuthorizedCommand, dispatch и независимый witness. Ни query,
  ни fixtures их не реализуют и не доказывают. Read может устареть сразу.

Следующий безопасный шаг — независимое read-only ревью этого application package
вместе с предыдущими handoff proposal/store-contract/store-recovery. Особое
внимание: coherent foreign Plan/Effect, разделение snapshot validation и
new-work eligibility, отсутствие retry authority у NotRecorded и контракт
adapter authorization. До такого ревью срез не обозначается independently
accepted; новая SQL schema и live adapters в эту работу не входили.
