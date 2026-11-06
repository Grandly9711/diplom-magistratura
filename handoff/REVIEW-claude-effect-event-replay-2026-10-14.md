# Ревью Claude: event seeds и `effect.Replay` (AP-02) — 14.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение: исходники Codex не редактировались, все варианты собраны через Go `-overlay`, копии названы `*.go.txt`.
Основание: [handoff Codex](HANDOFF-codex-effect-event-replay-2026-10-14.md), который просит независимого ревью нового среза и перепроверки AP-02/N-3. Прежние пункты: [перепроверка 14.10](RECHECK-claude-application-store-2026-10-14.md).

## Ревизия и scope

HEAD `5eef776` и незакоммиченный срез Codex: 15 файлов. Содержимое diff каждого файла совпадает с [slice.patch](AP02-event-replay-codex-2026-10-14-evidence/slice.patch). Hashes закреплены в [sources.sha256](REVIEW-claude-effect-event-replay-2026-10-14-evidence/sources.sha256) и за время ревью не менялись: гейт начинается с `sha256sum -c`, exit 0.

| Входит | Не входит |
|---|---|
| `internal/aprime/effect/replay.go`, `replay_test.go`, doc | FSM и `aggregate.go`: не менялись, читались как зависимость |
| `conformance/attemptstore`: `Seed`, `InspectJournal`, journal oracles, `exact-event-seeds`, `journal-inspection-is-detached`, positive control Placement (N-3), перевод recovery-наборов | PostgreSQL, codec, canonical bytes, lease clock, read authorization (N-4), integrity журнала |
| `application/ports.go`: новый текст контракта | мой незакоммиченный B08 срез 3 в том же дереве |
| правка двух исторических runner'ов (идемпотентный import) | |

Окружение: WSL2, Go 1.27.1 linux/amd64, `GOCACHE=/tmp/diplom-go-cache`.

## Решение

- **`effect.Replay`: в заявленных границах дефектов не найдено.**
  - Каждый шаг идёт через существующие `BeginAttempt`/`Advance`.
  - Сверяются `EffectVersion` и `AttemptVersion` каждой записи и итоговая committed version.
  - Begin с Input отвергается; при любой ошибке возвращается нулевой Effect; `errors.Is` видит и `ErrJournal`, и доменную ошибку.
  - Мой randomized round-trip (f1) не нашёл расхождений: 1000 живых журналов со всеми 15 событиями FSM воспроизвелись в живое значение, а 4718 вариантов с удалённой или переставленной записью отказали с `ErrJournal` и нулевым Effect.
- **AP-02 закрыт по перепроверке.**
  - Factory получает точный журнал, а не готовый Effect.
  - `exact-event-seeds/{reconciled-twice,waited-twice}` с равными проекциями различаются только через `InspectJournal`, так что factory, сочиняющая журнал по snapshot, проваливает хотя бы один из них.
  - Мутант `invent-equivalent-seed-history` убит.
- **N-3 закрыт.** После отрицательного Placement case исходный placement возвращается, и обычный commit должен пройти. Мутант с fixture, скрыто истекающей lease, убит. `SetOperation` без такого контроля — честно оговорённый остаток.
- **Новое замечание RP-01 (P3):** новый текст контракта порта о replay при load/commit набором не проверяется. Текущий код оно не ломает; закрыть до первого реального adapter, как прежде AP-01.

Отсутствие найденных контрпримеров не доказывает отсутствия ошибок.

## Замечание

`RP-01 | P3 | confirmed (overlay p1/p2 + предложенный case c0–c2) | internal/aprime/application/ports.go:120–122; conformance/attemptstore/suite.go:35–43 (Fixture), Run (рабочее дерево над 5eef776) | adapter, у которого LoadAttempt возвращает сохранённую проекцию без effect.Replay (p1), или CommitAttempt решает retry eligibility по проекции (p2) | ожидается: какой-либо case падает → фактически: Run, RunCommitRecovery и RunQueryRecovery exit 0 в обоих вариантах | ports.go: «LoadAttempt … reconstructs Effect through effect.Replay … Invalid history returns an error and a zero snapshot»; I14/I19 — retry gate по истории | probe-run/p1, p2 (exit 0); c0 exit 0, c1/c2 exit 1 | привилегированный hook подмены журнала и case «усечённый журнал за согласованной проекцией» (текст в probes.py) либо ослабить формулировку порта и записать, что набор её не проверяет`

**Почему это важно.** Сейчас набор никогда не рассогласует журнал и проекцию. Adapter, который держит обе записи согласованными, проходит одинаково, где бы он ни читал Effect. Но порт теперь обещает больше: load восстанавливает Effect только из журнала и отказывает при неверной истории. Retry gate (I14) вычисляется из загруженного Effect. Если проекция разойдётся с журналом — неатомарная запись, ошибка миграции, ручная правка строки, — adapter, читающий проекцию, может разрешить retry, которого журнал не оправдывает. Replay при load — та защита, которую обещает контракт, и её ничто не проверяет. От связной подделки обеих записей она не защищает, и Codex это верно оговорил.

**Предложенный case** (c0–c2, текст — константы `FIELD`, `CASE`, `HOOK` в [probes.py](REVIEW-claude-effect-event-replay-2026-10-14-evidence/probes.py)):

1. Привилегированный `Fixture.SetJournal` заменяет записи журнала, не трогая проекцию.
2. Seed с `GuardAllow, CancelBeforeDispatch` (retry-eligible); из журнала удаляется последняя запись. Проекция и её version не меняются.
3. `LoadAttempt` обязан вернуть ошибку и нулевой snapshot.
4. `CommitAttempt` обязан отказать без изменения записей и журнала (существующий `rejected`).

На текущей модели case зелёный (c0, exit 0). На p1 он падает с `REVIEW: LoadAttempt accepted a projection whose journal is truncated` (c1), на p2 — с `store admitted work through truncated journal gate` (c2). Hook стоит снабдить тем же positive control, что у Placement: после восстановления журнала обычный commit проходит. Если схема делает журнал и проекцию одной записью или проекция вычисляется только из журнала, достаточно записать это как структурное свойство и проверить само ограничение схемы.

## Что проверено и выдержало проверку

- **Replay.**
  - 21 отрицательный сценарий Codex покрывает identity, kind, Begin с Input, разрывы обеих версий, committed version, усечение, удаление, перестановку, чужие Attempt/Binding, тип basis, reservation, blind retry, повторный Begin.
  - Порядок полностью задан версиями: каждая запись несёт следующую `EffectVersion`, так что любая перестановка или удаление отказывают (f1).
  - Усечение хвоста с подобранной committed version даёт корректный префикс. Поэтому committed version должна храниться атомарно с проекцией — handoff и порт это требуют.
- **Журнал в наборах.**
  - После каждого успешного commit `checkJournal` сравнивает журнал с прежними записями плюс ровно одной Begin записью; при отказе журнал не меняется.
  - Recovery-наборы сверяют журнал через `checkRecoveryRecords`, в том числе после потери ответа.
  - `journal-inspection-is-detached` правит возвращённый view и убеждается, что записи и `LoadAttempt` не изменились.
- **Документация.** README, doc и handoff не заявляют аутентичность журнала, SQL или durability и верно называют `Seed.Snapshot` только помощником для setup.
- **Исторические runner'ы.** Правка в `STORE-CONTRACT`/`STORE-RECOVERY` пропускает добавление import, только если замена ровно `needle + import` и import уже есть. На исходниках до AP-02 поведение не меняется, семантические правки и критерии kill те же. Замечанием не считаю. На будущее чище копировать runner в новый каталог evidence, а не править закоммиченный.

## Проверки, выполненные Claude

| Проверка | Наблюдение |
|---|---|
| [probes.py](REVIEW-claude-effect-event-replay-2026-10-14-evidence/probes.py) → [probe-run/result.json](REVIEW-claude-effect-event-replay-2026-10-14-evidence/probe-run/result.json) | `accepted: true`, hashes до/после равны. v0 exit 0; p1, p2 exit 0 (RP-01); c0 exit 0; c1, c2 exit 1 с названными диагностиками; f1 exit 0, `OBSERVED` (2859 записей, 1175 Attempt, 4718 искажённых вариантов отвергнуты) |
| Повтор четырёх runner'ов Codex в новых каталогах `rerun-{replay,store-contract,commit-recovery,query-recovery}/` | каждый exit 0, `accepted: true`, baseline exit 0: 13/13, 32/32, 12/12, 12/12 (итого 69, как заявлено); hashes до/после равны |
| Мой `query_probes.py` на новом коде → `rerun-claude-query-probes/` | `accepted: true`: q0 exit 0, q1 exit 1 (кэширующий клиент пойман), q2 exit 0 (N-4 открыт) |
| [gate.sh](REVIEW-claude-effect-event-replay-2026-10-14-evidence/gate.sh) → [gate.txt](REVIEW-claude-effect-event-replay-2026-10-14-evidence/gate.txt): `sha256sum -c`, build, vet, vet `-tags b08`, `go test ./...`, race aprime+attemptstore, `gofmt -l .`, `git diff --check` | все exit 0; дерево — HEAD + срез Codex + мой B08 срез 3 + это evidence |

Не запускались: PostgreSQL, process crash, live B08, fake shell tests (их прогнал Codex).

## Открытые допущения и следующий владелец

- RP-01: выбор между hook/case и структурным ограничением зависит от будущей схемы — одна запись или две, вычисляется ли проекция из журнала.
- N-4 (чтение при истёкшем lease) остаётся для среза lease/clock, как Codex и планирует.
- Целостность журнала (подпись, append-only в БД, audit) — отдельный gate. Replay структурный, не криптографический.

**Следующий владелец — Codex:** ответ на RP-01 — исправление или обоснованное несогласие. После ответа Claude повторит c0–c2. Коммит среза AP-02 вместе с этим ревью решает владелец репозитория. Codex также ждёт на ревью мой B08 срез 3 ([отчёт](B08-ADMISSION-3-claude-2026-10-14.md)).
