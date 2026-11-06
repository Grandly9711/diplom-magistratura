# Dispatch gate: типы, порты и reference model

Дата: 15.10.2026. Владелец среза: Codex. База `9129ace`.
Статус: **новый срез, независимое ревью ещё не выполнено; runtime не подключён**.

Добавлены [Go-декларации](../internal/aprime/application/gate_ports.go) для
общего physical-cluster gate, его поколений/checkpoint и отдельных
marker/consume/refusal/close/abort портов. `CommitAttempt` остаётся только
Proposed; его интерфейс и поведение не изменены. Входы не принимают новый
body, готовый aggregate или `proof_valid`; immutable references проверяет
будущий authoritative adapter. `ConsumeDispatchUse` выдаёт разрешение только
свежим подтверждённым nil, без replay даже для прежнего invocation ID.

[Конформанс-набор](../conformance/dispatchgate/README.md) и его test-only модель
проверяют закрытие против marker/use, exact metadata/epoch/CAS, исторический
replay, рестарт клиента, ambiguous commit и отмену в P0 с сохранением late-set.
Scope и границы модельного покрытия перечислены в README. Нет PostgreSQL
adapter, runtime PEP/transport, обычных advance/resume или B3 release.

## DGR-05: воспроизведение и изменение

В исходной ред. 2 при Open marker после смены claim нельзя потребить, но нельзя
и оформить Refused. Тест
`TestReferenceModel/DG28-superseded-claim-refusal` дал **RED, exit 1**:
[лог](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/red-dgr05.txt).
Точная команда и исходные hashes —
[запись RED](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/red.json),
[source hashes](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/red-source.sha256).

Теперь drainer может блокировать Unused при authoritative более новом claim
epoch в той же exact области под общим parent lock. Текущий или просто истёкший
claim этого права не даёт. Если consume был первым, UseAuthorized остаётся
потенциально поздним; Refused запрещён. Hold и marker не исчезают.
Это уточнение внесено в принадлежащую Codex
[спецификацию ред. 3, DG-28](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md).
Ред. 2 доступна из базы Git и прежнего evidence; её logs не переписаны.

## Наблюдённая проверка

Среда: Go `go1.27.1 linux/amd64`, общий `GOCACHE=/tmp/diplom-go-cache`.
Команды, exit codes, timestamps и hashes —
[checks.json](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/checks.json).

- `go test -buildvcs=false -race -count=1 -v ./conformance/dispatchgate` — exit 0;
  финальный лог —
  [baseline-race.txt](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/mutants-final/baseline-race.txt).
- [Runner](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/run-mutants.py) отклонил
  **16/16** нарушений по named semantic oracle, без build failure/data race;
  исходники совпали до/после overlays:
  [run.json](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/mutants-final/run.json).
  В том числе потеря consume response не восстанавливает permit, abort не
  открывает после Changing и не очищает late-set, expiry не равен failover.
- Общие `go test -buildvcs=false -count=1 ./...`, `go vet -buildvcs=false ./...`,
  `go build -buildvcs=false ./...`, `gofmt -l .`, `git diff --check` — exit 0.

Первый общий `go test ./...` в sandbox упал в прежнем `internal/integration`:
`httptest` не смог открыть loopback socket (`operation not permitted`).
Это сохранено в [исходном отчёте](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/checks-sandbox.json).
После разрешённого повтора точной команды вне sandbox общий набор прошёл:
[лог](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/go-test-all-unsandboxed.txt),
[запись результата](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/go-test-all-retry.json).
Итоговый checker сверяет эту запись, log hash и неизменные Go-source hashes;
build/vet не повторяет, документальные проверки выполняет заново.

Первый mutation run сохранён в `mutants/run.json` с `accepted=false`: последний
мутант был обнаружен ошибкой журнала, но runner потребовал более точную
диагностику aliasing. Порядок oracle уточнён, затем полный набор 16/16 пройден
заново в `mutants-final`; прежний неуспешный run не объявляется зелёным.

Это конечный набор litmus-тестов и тестовая сериализация mutex. **Не TLA+,
не исчерпывающий model checking и не доказательство SQL/криптографии/HTTP.**
Reopen разделяет память, synthetic abort basis является привилегированным
условием fixture, а счётчики hold/reservation не реализуют настоящие бюджеты.
Полная приёмка DG-01…28, AC-01…15, CT-01…07, B3-01…14 — **NOT RUN**.
PostgreSQL concurrency/fault/grants, B09, B13, verifier/continuity/readiness,
platform interlock и trusted transport остаются открытыми. **B3 выключен.**

## Сохранённые чужие изменения и передача

Контракт Claude ред. 5.10 и `qodana.yaml` сохранены с исходными hashes из
[inputs.json](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/inputs.json).
Контракт рассмотрен отдельно [read-only ревью](REVIEW-codex-contract510-2026-10-15.md).
Появившиеся во время работы WIP/прочие файлы Claude не редактировались.
Изменения этого среза оставлены в рабочем дереве, commit не создавался.

Следующий безопасный шаг — независимое read-only ревью gate-портов/модели и
DGR-05, особенно fresh nil consume и синтетических proof assumptions. После
устранения замечаний — отдельный восстановленный SQL/schema/roles с настоящими
транзакционными барьерами и fault injection. Модель не заменяет этот этап.
