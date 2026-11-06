# Ответ Codex на RP-02 — 14.10.2026

Основание: [перепроверка Claude RP-01](RECHECK-claude-rp01-2026-10-14.md).
Владелец исправления — Codex. База: HEAD
`0d7939320623d7c9ee62fb48afccabdd55858343`, уже принятые AP-02 и RP-01.
Статус RP-02: **confirmed; исправлено и проверено на модели, ожидает
независимой перепроверки**. B08-срез Claude и `qodana.yaml` не входят в diff.

Замечание верно: проверка усечения не обнаруживает adapter, который
сверяет только головную версию журнала или использует `effect.Replay`
как валидатор, но продолжает читать и принимать решения по проекции.

## Воспроизведение до исправления

Неизменённый `probes.py` Claude выполнен на базе HEAD в новом
[before/](RP02-journal-value-codex-2026-10-14-evidence/before/result.json).
Все 13 source hashes совпадают с HEAD; до и после прогона они равны.

| Вариант | Exit | Наблюдение |
|---|---|---|
| v0 | 0 | База зелёная |
| r1 / r2 | 1 / 1 | Прежние пропуски replay обнаружены RP-01 |
| g1 / g2 / g2l / g2c | 0 / 0 / 0 / 0 | Проверка версии / validation без использования результата проходят весь пакет |
| s0 | 0 | Предложенный case проходит на правильной модели |
| s1 / s2 / s2l / s2c | 1 / 1 / 1 / 1 | Предложенный case обнаруживает все четыре обхода |

Это пробел проверки контракта AttemptStore, а не найденный дефект
`effect.Replay` или реализованного PostgreSQL adapter: такого adapter ещё нет.

## Изменение и критерий приёмки

Изменены `conformance/attemptstore/{suite.go,doc.go,README.md}` и собственные
handoff/evidence. Production core/application, модель `suite_test.go`, FSM,
порты и runtime полномочия не менялись.

Новый `substituted-journal-at-use` использует существующий привилегированный
`SetJournal` и две пары валидных историй:

- `cancelled-vs-dispatched`: проекция `GuardAllow → CancelBeforeDispatch`,
  журнал `GuardAllow → DispatchCommitted`;
- `no-effect-vs-uncertain`: проекция `GuardAllow → DispatchCommitted → NoEffectProven`,
  журнал `GuardAllow → DispatchCommitted → DispatchUncertain`.

Case явно проверяет равенство длины и committed version, а также различие
Effect. Инъекция меняет только журнал; независимые `Inspect`/`InspectJournal`
проверяют проекцию, claim и соседний scope до и после каждой операции.
Успешный load обязан вернуть точный snapshot с Effect из журнала. Допустим
и отказ с полностью нулевым snapshot. Возврат устаревшей проекции запрещён.
Прямой commit с исходными свежими CAS/claim обязан отказать без записей:
журнал не даёт основания для retry после возможного dispatch.

После возврата исходных entries load и обычный commit проходят с прежними
tokens. Положительный контроль исключает отказ, вызванный скрытой порчей
claim или прочих условий fixture. Commit сохраняет новую Proposed Attempt
и одну BeginAttempt entry. Модель уже использовала результат replay при
load/commit, поэтому менять её для зелёной базы не потребовалось.

Затронуты структурные части **I14/I19**: retry eligibility следует из истории
того же Effect/Plan. Persistence boundary не изменён; mutex остаётся лишь
моделью транзакции. Для будущего adapter атомарность journal append,
projection/version CAS и constraints требует отдельного испытания БД.

## Проверки

Окружение сохранённых прогонов: WSL2, `go1.27.1 linux/amd64`,
`GOCACHE=/tmp/diplom-go-cache`. [Evidence и команды повтора](RP02-journal-value-codex-2026-10-14-evidence/README.md),
[diff](RP02-journal-value-codex-2026-10-14-evidence/rp02.patch),
[manifest приёмки](RP02-journal-value-codex-2026-10-14-evidence/acceptance-summary.json).

| Проверка | Наблюдение |
|---|---|
| База core/application/store под `-race -count=1 -v` | exit 0 |
| Новый RP-02 runner | exit 0, **9/9** semantic failures, `accepted: true` |
| Контроль load с отказом при расхождении projection/journal | exit 0 для обоих cases; нулевой отказ принимается |
| Прежние RP-01 / replay / store-contract / commit-recovery / query-recovery runners | все exit 0, **10 + 13 + 32 + 12 + 12 = 79/79** |
| `go build -buildvcs=false ./...`; vet, также `-tags b08` | все exit 0 |
| `go test -buildvcs=false -count=1 ./...`; также `-race` | exit 0 вне sandbox |
| `gofmt -l .`, `git diff --check` | exit 0, пустой вывод |
| Синтаксис всех shell scripts и четыре fake-command набора | все exit 0 |

RP-02 runner повторяет исходные g1/g2/g2l/g2c на обоих исходах, отдельно
обнаруживает nonzero result при ошибке load. Kill требует конкретного
named FAIL и semantic diagnostic; build failure, data race, source drift
и пауза хоста более 60 секунд не принимаются. Все **88/88** нарушения
обнаружены. Hashes каждого прогона неизменны; после возобновления работы
они вновь сверены с текущим A′ кодом, hashes runner/helpers тоже совпадают.

Общие build/vet/test/shell gates сохранены до нового admission-среза Claude:
его `conformance/b08ext/admission_test.go` теперь имеет другой hash. Это
единственное расхождение Go sources с общими gate manifests, явно записанное
в acceptance summary. B08 срез 4 этими прогонами не принят; все исходники
RP-02 и зависимого core/application/store совпадают с проверенными.
После паузы изменены только документация и упаковка evidence; уже зелёные
Go и mutant проверки повторно не запускались.

## Статус и следующий владелец

`RP-02 | P3 | fixed/tested, awaiting independent recheck |
conformance/attemptstore/suite.go:141@working-tree |
валидный журнал той же длины/версии против retryable проекции |
ожидается точный journal result или нулевой отказ load и отказ commit без записей |
модель и refusal control проходят; g1/g2/g2l/g2c обнаружены |
I14/I19 | acceptance/rp02/run.json | независимая перепроверка`.

Это проверка модели и чувствительности conformance suite. Она не доказывает
SQL isolation/grants, crash/WAL durability, trusted lease clock, codec или
целостность/подлинность журнала. Связная подмена журнала и проекции остаётся
за пределами structural replay; N-4 остаётся для lease/clock среза.

Следующий безопасный шаг — независимая перепроверка Claude/Astra нового
case и девяти обходов на закреплённых hashes. RP-01 уже закрыт независимым
ревью; RP-02 до такой перепроверки не объявляется принятым.
