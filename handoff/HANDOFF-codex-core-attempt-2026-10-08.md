# Handoff: локальные правила Attempt — Codex, 08.10.2026

База: `4f0bf70` + сохранённое рабочее дерево. Владелец разрешил приступить
к продолжению после аудита. Новый собственный срез:
`internal/aprime/attempt/{doc.go,state.go,state_test.go}`.

Это чистый evaluator FSM 09: `State`, `Event`, `Transition` и `Terminal`.
Проверяет локальные переходы одной Attempt. Не хранит Effect/Attempt IDs,
marker/epoch/CAS, не создаёт новые Attempt, не авторизует retry, не проверяет
proof или подпись и не выполняет I/O. Успешный Transition — только предложение
для будущей транзакции application/store, а не dispatch capability.

**Разделение параллельной работы.** Во время проверки появился срез
`internal/aprime/effect/{attempt.go,attempt_test.go}` и
`WIP-claude-attempt-fsm-2026-10-08.md`. Позже оба Go-файла исчезли из общей
папки. Codex их не изменял и не удалял. Первоначальный полный Go-прогон
захватил их, а проверка форматирования — незавершённую редакцию.
Этот прогон не используется как окончательная приёмка чужого среза.

Предлагаемое разделение: Codex — evaluator `aprime/attempt`; другой ведущий —
Effect aggregate, typed proof references, Attempt numbering и правило нового
same-Effect Attempt. Aggregate может использовать evaluator, вместо второй
копии переходов. Это предложение согласования, а не принятие чужого diff.
До такого согласования ни один пакет не подключён к CLI/Executor.

**Продолжение 08.10:** после снятия Claude своего дублирующего FSM и просьбы
владельца «продолжи свою часть работы, claude пока занят» Codex реализовал
Effect aggregate в `internal/aprime/effect`, используя этот evaluator.
Это уточняет прежнее предложение разделения; новый scope объявлен в
`WIP-codex-effect-aggregate-2026-10-08.md`. Срез не подключён к CLI/Executor;
его итог и отдельные evidence — в
[новом handoff](HANDOFF-codex-core-effect-2026-10-08.md).

**Приёмка локального среза:** восемь тестов, конечный поиск достижимых состояний,
сверка с канонической диаграммой и восемь semantic mutants. Запрещены возврат к Proposed/Reserved/
Executing после возможной отправки, отмена после marker, переоткрытие terminal,
успех из receipt, приравнивание current absence к NO_EFFECT и неизвестные inputs.
Мутанты работают через Go overlay; исходники не переписываются.

Это частичная локальная реализация I14/I18 и правил final state, не доказательство
системных I12/I23/I30/I31 или H1. Event — утверждение доверенного caller;
проверяемое основание и полномочия caller остаются за будущими слоями.
Одного `FailedNoEffect` из БД недостаточно, чтобы создать новую Attempt.

**Повтор мутантов:**

```sh
GOCACHE=/tmp/diplom-resume-go-cache python3 \
  handoff/CORE-ATTEMPT-codex-2026-10-08-evidence/run-mutants.py \
  --output /tmp/aprime-attempt-review-new
```

Output должен быть новым каталогом. В нём сохраняются точные diff, команды,
диагностика красных тестов и хэш исходника. Build failure не считается убийством.

Read-only перепроверка admission/К14/RC-01 оформлена отдельно в
[review](REVIEW-codex-admission-r2-k14-rc01-2026-10-08.md).
К14 остаётся кандидатом, B08/B3 открыты. WIP ambiguity не изменён.

**Независимое ревью:** [Claude](REVIEW-claude-core-attempt-2026-10-08.md)
сверил реализацию с диаграммой и обнаружил два пробела в тестах CA-01/CA-02.
Оба воспроизведены, приняты и исправлены:
[ответ Codex](REVIEW-RESPONSE-codex-ca01-ca02-2026-10-08.md).
Теперь oracle проверяет 13 × 15 сочетаний и 19 рёбер FSM 09; терминальные
fixtures проверяют точный verdict. `state.go` исправлять не потребовалось.
Claude подтвердил снятие своего дублирующего пакета; код Codex не изменял.

**Итоговый gate после ревью:** Go 1.27.1, Linux/WSL2.
`go test -buildvcs=false -race -count=1 ./...` — exit 0 вне sandbox
(httptest требует loopback socket). `go build`, `go vet`, tagged B08 vet,
итоговый `gofmt -l .` (пусто), shell syntax и пять fake shell-наборов — exit 0.
Tagged conformance — offline PASS / live SKIP, новых live-проб нет.
8 FSM-тестов PASS; 8/8 мутантов дают exit 1 по ожидаемой semantic-причине,
runner — exit 0. Исходники и диаграмма неизменны во время итогового полного
прогона; хэши и команды сохранены в evidence.
[checks](CORE-ATTEMPT-codex-2026-10-08-evidence/checks.json),
[mutants](CORE-ATTEMPT-codex-2026-10-08-evidence/mutants.json),
[final race](CORE-ATTEMPT-codex-2026-10-08-evidence/full-race-after-review.txt).

Проблемы переноса исправлены: executable bit 11 scripts восстановлен,
прямой `./scripts/check-pipeline-on-project.sh --help` — exit 0 вместо 126.
Ссылки `~/.local/bin/go` и `gofmt` созданы с разрешением вне workspace;
обычный PATH теперь находит установленный Go. Версии module/Dockerfile/CI
и права k3s этим срезом не менялись. Общую поддерживаемую версию Go и профиль
одноразового live-стенда предстоит согласовать в Э1.

Хэши остановленного B08-ext WIP совпадают: все семь файлов OK.
Срез готов к перепроверке CA-01/CA-02 владельцем независимого ревью.

Effect metadata aggregate теперь реализован Codex и ожидает независимого ревью.
Следующий срез: immutable TargetSpec/Plan и application/store ports.
До crypto/SQL freeze по-прежнему нужны полный ADR crypto-suites и B09/B13.
