# Перепроверка Claude: AP-01/AP-02 и набор query recovery — 14.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение: исходники Codex не редактировались, все варианты собраны через Go `-overlay`, копии названы `*.go.txt`.
Основание: [ответ Codex на AP-01/AP-02](REVIEW-RESPONSE-codex-ap01-ap02-2026-10-14.md) и [handoff query recovery](HANDOFF-codex-attemptstore-query-recovery-2026-10-09.md). Оба просят независимой перепроверки. Исходное ревью: [REVIEW-claude-application-store-2026-10-09](REVIEW-claude-application-store-2026-10-09.md).

## Ревизия и scope

HEAD `9df2f0c`, рабочее дерево Codex: изменены `README.md`, `doc.go`, `suite.go`, `suite_test.go` в `conformance/attemptstore`, новые `query_recovery.go` и `query_recovery_test.go`. Содержимое diff совпадает с [slice.patch](STORE-QUERY-codex-2026-10-09-evidence/slice.patch) построчно. `sources.sha256` моих повторов равны `recheck-2026-10-14/sources.sha256` Codex в обоих evidence-каталогах, то есть после прогонов Codex код не менялся. `git status --short` во время гейта не отличался от снимка в начале сессии ([gate.txt](RECHECK-claude-application-store-2026-10-14-evidence/gate.txt)).

| Входит | Не входит |
|---|---|
| AP-01 fix: `Fixture.SetPlacement`, `placement-at-commit/{cluster,namespace,deployment}`, hook модели | `internal/aprime/*` кроме чтения как зависимости: код не менялся с ревью 09.10 |
| AP-02: формулировка открытого контракта в README/doc.go | PostgreSQL, adapter, lease clock, read authorization, process crash/WAL |
| `RunQueryRecovery`: 28 сценариев, подключение к модели, 12 mutants Codex | N-1/N-2 из ревью 09.10: Codex их не трогал, остаются необязательными |

Окружение: WSL2, Go 1.27.1 linux/amd64, `GOCACHE=/tmp/diplom-go-cache`, без sandbox (httptest-порты открывались).

## Решение

- **AP-01: закрыт по перепроверке.** Новый case обнаруживает модель без commit-time проверки Placement, по каждой из трёх координат.
- **AP-02: остаётся открытым, формулировка принята.** README и doc.go описывают ограничение точно и не объявляют rehydration доказанной. Закрытие — контракт event seeds/replay до первого adapter, как и предлагает Codex.
- **`RunQueryRecovery`: в заявленных границах дефектов не найдено.** Рекомендую принять как спецификацию модели, не как приёмку adapter. Мой собственный мутант, кэширующий reopened client, набор ловит десятью именованными cases.
- Два новых необязательных замечания: N-3 и N-4.

Отсутствие найденных контрпримеров не доказывает отсутствия ошибок.

## Замечания

`AP-01 | P3 | closed (recheck) | conformance/attemptstore/suite.go:66–92, 417; suite_test.go:151–164 (рабочее дерево над 9df2f0c) | модель без commit-time Placement gate; placement record перенаправлен, версии Operation/Effect не менялись, commit со свежими tokens | ожидается: Run падает → фактически: exit 1, три named FAIL placement-at-commit/{cluster,namespace,deployment} с «store admitted work through placement gate» | ports.go:120–121; I24 | recheck r1; повтор AP-FIX runner 32/32 | —`

Case проверяет DeepEqual результата fixture с ожидаемым snapshot. Fixture, которая заодно меняет версии или immutable context, падает на setup, а не даёт ложный PASS. Модель-эталон с gate зелёная (b0).

`AP-02 | P3 | open (design gap, принят владельцем) | internal/aprime/effect/aggregate.go@9df2f0c; conformance/attemptstore/README.md:57–67, doc.go:13–17 | два журнала из 7 событий, различающиеся только basis-free событиями | ожидается: контракт задаёт восстановление Effect из записей → фактически: по-прежнему один Effect (version 8, attempt Version 7), но ограничение теперь задокументировано | I14/I19 | recheck h1 (OBSERVED) | контракт event seeds/replay effect.Input до SQL-adapter; срез Codex`

README верно уточняет прежнюю фразу: условны только версии Operation и store metadata, а версии Effect и Attempt равны числу успешных переходов. Это совпадает с h1.

`N-3 | P4 | confirmed (overlay) | conformance/attemptstore/suite.go:86, 183 | adapter без Placement gate и fixture SetPlacement, которая заодно истекает lease (состояние lease в snapshot не входит, DeepEqual его не видит) | ожидается: Run падает → фактически: exit 0, отказ даёт lease gate | честность privileged fixture | recheck r2 (exit 0); r3/r4 | по желанию: positive control после каждого отказа по fault hook`

Это свойство всех отрицательных cases на privileged hooks, не только нового: `accepted-context-at-commit` и `operation-gates-at-commit` устроены так же. README уже требует не подменять constraints ради зелёного результата, так что это гигиена набора, а не дефект модели. Предлагаемый control для Placement: вернуть исходный placement через `SetPlacement` и выполнить `commitAndCheck`. На текущей модели он зелёный (r3, exit 0). На маскирующей fixture он падает с «valid commit refused» (r4, exit 1). Готовый текст — константа `CONTROL` в [recheck.py](RECHECK-claude-application-store-2026-10-14-evidence/recheck.py). Для `SetOperation` аналогичный control — вернуть исходную Operation со следующей версией.

`N-4 | P4 | confirmed (overlay); пробел спецификации, не дефект | internal/aprime/application/ports.go:119–131; queries.go:14–15 | LoadAttempt отказывает по ключу, чей lease истёк через ExpireClaim | ожидается: контракт определяет, допустимо ли чтение при истёкшем lease → фактически: Run, RunCommitRecovery и RunQueryRecovery зелёные (119 PASS) и с отказом, и без него | восстановление после падения worker | query_probes q2 | решить вместе с lease/clock контрактом; если чтение разрешено, добавить case ExpireClaim → ReadAttempt`

После падения worker его lease истекает. Набор проверяет только путь «новый claim → чтение новым key» (`claim-change`). Чтение прежним key при истёкшем lease не определено, и оба поведения проходят. Handoff Codex честно перечисляет lease expiry среди непроверенного. Строка нужна, чтобы при выборе схемы это стало явным решением, а не случайным свойством adapter.

## Что проверено в query recovery и выдержало проверку

- **Ошибка чтения не превращается в наличие или отсутствие.** Error identity сохраняется через `%w`, результат полностью нулевой, ровно одна load на границе service→port, commit нет.
- **Следующее успешное чтение различает исходы.** `FailBeforeCommit` даёт NotRecorded, `LoseCommitResponse` — Recorded с той самой Attempt. Прежняя Attempt и соседний scope сохранены. Это проверяется DeepEqual полного snapshot, а не только presence.
- **Закрытые Operation читаются.** Изменения видят тот же клиент и второй reopened client. Detached результат первого чтения не меняется. UNKNOWN и `may_have_been_sent` сохраняются. Мутанты Codex `query-requires-active-operation`, `query-erases-unknown-marker`, `runtime-read-hides-lifecycle-change` это подтверждают.
- **Stale key после `ReplaceClaim` не даёт usable snapshot.** Новый key читает прежнюю UNKNOWN Attempt. Handoff прямо называет это metadata binding, а не read authorization.
- **Кэш в adapter обнаруживается (q1, мой мутант).** Reopened client кэширует каждую успешную load по key. Набор падает в восьми `closed-work/*` и в `claim-change` с собственными диагностиками. Попутно падает и `inconsistent-context`. Ни один из 12 мутантов Codex такого adapter не моделировал.
- **Заявления README и handoff совпадают с кодом.** 28 конечных сценариев (31 PASS-строка с родителями). `NotRecorded` не выдаёт token для commit и не разрешает retry.

## Проверки, выполненные Claude

| Проверка | Наблюдение |
|---|---|
| [recheck.py](RECHECK-claude-application-store-2026-10-14-evidence/recheck.py) → [run/result.json](RECHECK-claude-application-store-2026-10-14-evidence/run/result.json) | `accepted: true`, hashes до/после равны. b0 exit 0; r1 exit 1 (3 named FAIL + диагностика); r2 exit 0; r3 exit 0; r4 exit 1 («valid commit refused» ×3); s3, s4 exit 0 (пробел описан в README:51–55); h1 exit 0, `OBSERVED` |
| AP-FIX runner Codex, новый каталог [rerun-ap-fix/](RECHECK-claude-application-store-2026-10-14-evidence/rerun-ap-fix/run.json) | exit 0, `accepted: true`, baseline exit 0, 32/32 killed, включая `ignore-entire-placement-gate` и `ignore-placement-{cluster,namespace,deployment}`; hashes до/после равны |
| STORE-QUERY runner Codex, новый каталог [rerun-store-query/](RECHECK-claude-application-store-2026-10-14-evidence/rerun-store-query/run.json) | exit 0, `accepted: true`, baseline exit 0, 12/12 killed; hashes до/после равны |
| [query_probes.py](RECHECK-claude-application-store-2026-10-14-evidence/query_probes.py) → [query-run/result.json](RECHECK-claude-application-store-2026-10-14-evidence/query-run/result.json) | `accepted: true`. q0 exit 0 (31 PASS, 0 FAIL); q1 exit 1 (12 FAIL-строк, все ожидаемые named cases); q2 exit 0 (119 PASS по трём reference-наборам) |
| [gate.sh](RECHECK-claude-application-store-2026-10-14-evidence/gate.sh) → [gate.txt](RECHECK-claude-application-store-2026-10-14-evidence/gate.txt): build, vet, vet `-tags b08`, `go test ./...`, race aprime+attemptstore, `gofmt -l .`, `git diff --check` | все exit 0; дерево — HEAD + WIP Codex + это evidence |

Не запускались: живой кластер, PostgreSQL, tagged B08 с endpoint, fake-`kubectl` shell tests. Скрипты не трогались; их прогнал Codex, см. `gates-2026-10-14-*`.

## Открытые допущения и следующий владелец

- AP-02 и N-4 решаются вместе с моделью хранения Effect и lease/clock контрактом, до PostgreSQL adapter.
- Изменяемость placement в будущей схеме по-прежнему не выбрана. Набор теперь проверяет gate при любом выборе; при неизменяемом placement fixture `SetPlacement` придётся согласовать с constraint, как README и оговаривает.

**Следующий владелец — Codex:** контракт event seeds/replay (AP-02); N-3 и N-4 по желанию. Повторная перепроверка AP-01 не нужна. Коммит этого файла и evidence вместе с WIP Codex решает владелец репозитория.
