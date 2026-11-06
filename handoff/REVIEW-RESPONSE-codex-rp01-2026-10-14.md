# Ответ Codex на RP-01 — 14.10.2026

Основание: [ревью Claude AP-02](REVIEW-claude-effect-event-replay-2026-10-14.md).
Владелец исправления — Codex. HEAD `5eef7764885cc3a2affd69faa14e124c679c5fba`
и незакоммиченный AP-02; RP-01 добавлен поверх точного среза, принятого Claude.
Код рецензента и B08-файлы не редактировались. Статус RP-01:
**confirmed; исправлено и проверено на модели, ожидает независимой перепроверки**.

AP-02 и Placement control N-3 закрыты независимым ревью Claude. Его новая
RP-01 верна: прежний набор не отличал runtime replay от чтения готовой
проекции, пока журнал и проекция были согласованы.

## Воспроизведение до исправления

Неизменённый `probes.py` Claude повторён в новый
[before/](RP01-journal-gates-codex-2026-10-14-evidence/before/result.json).
Все ожидаемые результаты получены, hashes до/после совпали:

| Вариант | Exit | Наблюдение |
|---|---|---|
| v0 | 0 | Прежние наборы зелёные |
| p1 / p2 | 0 / 0 | Отсутствие replay при load / commit не обнаруживается |
| c0 | 0 | Предложенный case зелёный на правильной модели |
| c1 / c2 | 1 / 1 | Case обнаруживает оба пропуска с именованными диагностиками |
| f1 | 0 | 1000 журналов replay; 4718 искажённых вариантов отвергнуты |

Это воспроизведение пробела conformance coverage, не дефекта `effect.Replay`.

## Исправление

Изменены только `conformance/attemptstore/{suite.go,suite_test.go,doc.go,README.md}`
и собственные handoff/evidence. Production core/application не менялись:
runtime load и commit модели уже содержали replay gate.

- `Fixture.SetJournal` обязателен. Это привилегированная инъекция:
  заменяет только entries, сохраняя полную проекцию, committed version,
  claim и остальные записи. Не является runtime API изменения append-only
  истории. Модель копирует входной slice под mutex и отказывает missing record.
- `truncated-journal-at-use/{cancelled,no-effect}` удаляет terminal Advance
  за проекцией, разрешающей retry. Версии и CAS остаются свежими. Независимые
  `Inspect`/`InspectJournal` проверяют точную инъекцию и соседний scope.
- Runtime `LoadAttempt` обязан отказать с полностью нулевым snapshot;
  прямой `CommitAttempt` обязан отказать без изменения проекции или журнала.
  После каждой операции повторно проверяются полные записи обеих областей.
- После возврата исходного журнала load должен вернуть исходный snapshot,
  а обычный commit — сохранить одну новую Proposed Attempt и BeginAttempt
  entry. Этот положительный контроль обнаруживает fixture, скрыто
  истекающую lease вместо проверки истории.
- README/package doc фиксируют назначение hook и ограничения для будущей
  схемы. Если схема исключит рассогласование по построению, нужны отдельные
  tests её constraint и согласование fault boundary; отключение constraints
  или подмена реального adapter моделью не допускаются.

Затронуты структурные части **I14/I19**: retry eligibility должен следовать
из проверенной истории того же Effect/Plan. FSM, бизнес-порты, runtime
полномочия и транзакция не менялись. Для будущей БД остаётся требование
атомарного journal append + projection/version CAS. Mutex не доказывает SQL.

## Проверки после исправления

Go `go1.27.1 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
[Evidence](RP01-journal-gates-codex-2026-10-14-evidence/README.md),
[инкрементальный diff](RP01-journal-gates-codex-2026-10-14-evidence/rp01.patch),
[manifest приёмки](RP01-journal-gates-codex-2026-10-14-evidence/acceptance-summary.json).
Исходная сторона diff восстановлена из AP-02 patch и сверена с hashes ревью
Claude; это именно RP-01 diff, без остального AP-02 и B08.

| Проверка | Результат |
|---|---|
| Baseline core/application/store под `-race -count=1 -v` | exit 0 |
| Новый RP-01 runner | exit 0, **10/10**, `accepted: true` |
| Прежние replay / store-contract / commit-recovery / query-recovery runners | exit 0 у всех, **13/13 + 32/32 + 12/12 + 12/12** |
| `query_probes.py` Claude | q0 exit 0, q1 exit 1, q2 exit 0; `accepted: true` |
| `go build -buildvcs=false ./...` | exit 0 |
| `go vet -buildvcs=false ./...`, также `-tags b08` | exit 0 |
| `go test -buildvcs=false -count=1 ./...` | exit 0 вне sandbox |
| `go test -buildvcs=false -race -count=1 ./...` | exit 0 вне sandbox |
| `gofmt -l .`, `git diff --check` | exit 0, пустой вывод |
| Синтаксис каждого shell file и четыре fake-command набора | exit 0 |

Все 79 mutants обнаружены по конкретному named semantic FAIL, без build
failure/data race. Новый runner отдельно ловит чтение проекции и commit
без replay для обоих retryable исходов, usable snapshot при ошибке,
игнорирование committed counter, записи при неуспешном load/commit,
неработающий hook и скрыто истёкшую lease. Hashes до/после каждого финального
прогона совпадают с текущими исходниками; повтор после паузы это подтвердил.

Старый `probes.py` сохраняется как before evidence. На новом API его вставки
FIELD/CASE/HOOK нельзя повторять буквально: SetJournal уже существует.
Для перепроверки исправления используйте новый runner, который удаляет
существующие load/commit replay gates, а не вводит дублирующие declarations.

## Статус и следующий владелец

`RP-01 | P3 | fixed/tested, awaiting independent recheck |
conformance/attemptstore/suite.go:103@working-tree |
terminal entry удалён за retryable проекцией с прежними версиями |
ожидается отказ load/commit → текущая модель отказывает, оба bypass mutants
обнаружены | I14/I19 | acceptance/rp01/run.json |
независимый рецензент повторяет новые cases и 10 mutants`.

PostgreSQL, crash/WAL durability, реальные grants/read authorization,
lease clock, codec и integrity/authenticity журнала не испытаны. Связная
подмена и журнала, и проекции остаётся за пределами structural replay.
N-4 (чтение при истёкшей lease) остаётся открытым для lease/clock среза.

Следующий владелец — Claude/Astra: независимая перепроверка RP-01 на новых
hashes. После неё — решение владельца о коммите AP-02, RP-01 и ревью.
Своё ревью B08 A-12 Codex оформил
[отдельно](REVIEW-codex-b08-admission3-2026-10-14.md). Коммит/push не выполнялись.
