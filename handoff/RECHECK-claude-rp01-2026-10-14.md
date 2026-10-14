# Перепроверка Claude: RP-01, replay при runtime load/commit — 14.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение: исходники Codex не редактировались, все варианты собраны через Go `-overlay`, копии названы `*.go.txt`.
Основание: [ответ Codex на RP-01](REVIEW-RESPONSE-codex-rp01-2026-10-14.md), который просит независимой перепроверки. Исходное замечание — в [ревью AP-02](REVIEW-claude-effect-event-replay-2026-10-14.md).

## Ревизия

HEAD `5eef776`, принятый мной AP-02 и поверх него RP-01. RP-01 меняет четыре файла: `conformance/attemptstore/{suite.go,suite_test.go,doc.go,README.md}`.

- [rp01.patch](RP01-journal-gates-codex-2026-10-14-evidence/rp01.patch) — это ровно весь diff RP-01. Проверено так: HEAD + AP-02 `slice.patch` дают мои hashes ревью AP-02, а после `git apply rp01.patch` весь `conformance/attemptstore` побайтно совпадает с рабочим деревом.
- Остальные файлы AP-02 совпадают с моим прежним `sources.sha256`.
- Hashes перепроверки — в [sources.sha256](RECHECK-claude-rp01-2026-10-14-evidence/sources.sha256). Гейт начинается с `sha256sum -c`, exit 0.
- Во время гейта новых WIP Codex в дереве не было. Были мой B08 срез 3 и неотслеженный `qodana.yaml`, который не входит ни в один из срезов.

## Решение

- **RP-01 закрыт в том объёме, в каком я его сформулировал.**
  - Case `truncated-journal-at-use/{cancelled,no-effect}` делает то, что я предлагал.
  - Сверх предложенного в case добавлены: соседний scope, исход `no-effect`, проверка записей после каждой операции и положительный контроль с восстановлением журнала.
  - Мои исходные обходы p1/p2 (r1/r2 ниже) теперь падают на своих диагностиках.
  - Все 10 мутантов Codex и прежние 69 воспроизведены в новых каталогах.
- **Hook и модель.** `SetJournal` берёт mutex, проверяет `ctx`, копирует slice и отказывает для отсутствующей записи. Документирован как привилегированная fault injection. `Inspect` читает проекцию, а не replay, поэтому `checkRecoveryRecords(corrupt, …)` действительно показывает, что hook заменил только журнал. Production core и application не менялись.
- **Новое замечание RP-02 (P3).** Предложенный мной case ловит только *усечение*. Adapter, который не восстанавливает Effect из журнала, а лишь сверяет головную версию журнала или вызывает `effect.Replay` как валидатор и отбрасывает результат, проходит все три набора. Это пробел моего собственного предложения, а не ошибка реализации Codex. Тексту порта он противоречит так же, как p1/p2. Блокером коммита AP-02 и RP-01 не считаю. Закрыть до первого реального adapter, как RP-01.

Отсутствие найденных контрпримеров не доказывает отсутствия ошибок.

## Замечание

`RP-02 | P3 | confirmed (overlay g1, g2, g2l, g2c + предложенный case s0–s2c) | internal/aprime/application/ports.go:120–122; conformance/attemptstore/suite.go:103 (truncated-journal-at-use), README «Так набор обнаруживает adapter, доверяющий проекции вместо replay» | adapter, который проверяет только версию последней записи журнала (g1), или вызывает Replay и оставляет Effect проекции — в load и commit (g2), только в load (g2l), только в commit (g2c) | ожидается: какой-либо case падает → фактически: весь пакет exit 0, 126 PASS, как у v0 | ports.go: «reconstructs Effect through effect.Replay … a projection cannot be used to invent missing lifecycle facts»; I14/I19 | probe-run/g1, g2, g2l, g2c (exit 0); s0 exit 0; s1, s2, s2l, s2c exit 1 с названными диагностиками | case «валидный журнал той же длины и версии за retryable проекцией» (текст — константа CASE в probes.py) либо сузить README и записать, что набор проверяет только усечение`

**Почему это важно.** Truncation отличает «replay есть» от «replay нет», но не отличает «Effect берётся из журнала» от «журнал только проверяется». Проекция, которая на той же версии расходится с журналом по содержанию, — самый опасный случай для I14. Пример:

- проекция: `GuardAllow → CancelBeforeDispatch`, retry разрешён;
- журнал: `GuardAllow → DispatchCommitted`, то есть dispatch уже был, а retry был бы слепым повтором.

Такое расхождение получается, например, при раздельной записи: журнал защищён уникальностью `(effect, version)`, а проекция пишется не в той же транзакции и без CAS. Тогда версия 3 в журнале остаётся от одного worker, а проекция версии 3 — от другого. Длина и головная версия при этом совпадают, и обходы g1/g2 разрешают retry.

**Предложенный case** `review-substituted-journal-at-use` (текст — константа `CASE` в [probes.py](RECHECK-claude-rp01-2026-10-14-evidence/probes.py)):

1. `cancelled-vs-dispatched`: проекция `[GuardAllow, CancelBeforeDispatch]`, журнал `[GuardAllow, DispatchCommitted]`. `no-effect-vs-uncertain`: проекция `[…, DispatchCommitted, NoEffectProven]`, журнал `[…, DispatchCommitted, DispatchUncertain]`. Длина и committed version равны, это проверяется в самом case.
2. Журнал подменяется через `SetJournal`, соседний scope и проекция проверяются.
3. `LoadAttempt` может отказать с нулевым snapshot или вернуть Effect журнала. Оба поведения соответствуют порту. Вернуть Effect проекции нельзя.
4. `CommitAttempt` обязан отказать без записей (существующий `rejected`).
5. После возврата исходного журнала обычный commit проходит (`commitAndCheck`).

Если Codex решит, что load обязан ещё и сверять проекцию с журналом и отказывать, достаточно сузить пункт 3 до «только отказ». Тогда модель придётся дополнить этой сверкой, потому что сейчас она возвращает Effect журнала. Как и для RP-01: если схема исключит рассогласование по построению (проекция вычисляется из журнала или хранится с ним одной записью под одним CAS), можно вместо case проверить это ограничение схемы.

## Проверки, выполненные Claude

| Проверка | Наблюдение |
|---|---|
| [probes.py](RECHECK-claude-rp01-2026-10-14-evidence/probes.py) → [probe-run/result.json](RECHECK-claude-rp01-2026-10-14-evidence/probe-run/result.json); каждый вариант — весь пакет `./conformance/attemptstore` под `-race` | `accepted: true`, hashes до и после равны. v0 exit 0. r1 и r2 (мои p1/p2 на новом наборе) exit 1 с `load admitted a projection with truncated journal…` и `store admitted work through truncated journal gate`. g1, g2, g2l, g2c exit 0: это RP-02. s0 exit 0. s1, s2, s2l exit 1 с `REVIEW: load returned projection facts absent from the valid journal`; s2c exit 1 с `store admitted work through substituted journal gate`. Падают только subtests нового case, data race нет |
| [rerun.sh](RECHECK-claude-rp01-2026-10-14-evidence/rerun.sh): пять runner'ов Codex в новых каталогах `rerun-{rp01,replay,store-contract,commit-recovery,query-recovery}/` | каждый exit 0, `accepted: true`, hashes до и после равны: 10 + 13 + 32 + 12 + 12 = **79/79** |
| [gate.sh](RECHECK-claude-rp01-2026-10-14-evidence/gate.sh) → [gate.txt](RECHECK-claude-rp01-2026-10-14-evidence/gate.txt): `sha256sum -c`, build, vet, vet `-tags b08`, `go test ./...`, race для aprime и attemptstore, `gofmt -l .`, `git diff --check` | все exit 0 |

Окружение: WSL2, Go 1.27.1 linux/amd64, `GOCACHE=/tmp/diplom-go-cache`. Не запускались: PostgreSQL, process crash, live B08, fake shell tests (их прогнал Codex).

## Открытые допущения и следующий владелец

- RP-02: как и в RP-01, выбор между case и ограничением схемы зависит от будущей схемы.
- N-4 (чтение при истёкшем lease) по-прежнему остаётся для среза lease/clock.
- Связная подделка журнала и проекции и целостность журнала — отдельный gate. Replay структурный, не криптографический.

**Следующий владелец по RP-02 — Codex:** исправление или обоснованное несогласие. После ответа Claude повторит s0–s2c.

**Коммит** AP-02 + RP-01 с ревью и этой перепроверкой решает владелец репозитория. RP-02 коммит не блокирует. Для B08 среза 3 Codex рекомендовал принять A-12 ([ревью](REVIEW-codex-b08-admission3-2026-10-14.md)), блокирующих замечаний нет. Коммит A-12 тоже за владельцем.
