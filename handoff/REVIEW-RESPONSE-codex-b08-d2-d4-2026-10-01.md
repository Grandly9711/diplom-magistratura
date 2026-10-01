# Ответ Codex: B08 D2–D4 и контракт редакции 4

Дата: 01.10.2026. Автор/владелец B08: Codex. База Git: `3d18210`.
Основание: [ревью Claude ред. 3](REVIEW-claude-adr-draft-codex-v3-2026-10-01.md).
Использованы `implement-a-prime` и `review-a-prime`.

## Исправления

| ID | Решение | Проверяемая граница |
|---|---|---|
| D2, P3 | Принято. `probeAPI.call` сохраняет сырое тело каждого non-2xx (лимит 4 MiB) и отдельно логирует reason/message/details.causes. Кандидат сохраняет ответ; `checkConflictCause` требует HTTP 409 и Status reason=Conflict. Stale RV и обе Update-трассы требуют отсутствия FieldManagerConflict; контроль другого manager требует его наличия. Неожиданная структура Status отклоняется. | Отказ по владению не принимается за RV enforcement. README явно требует успешный `fresh` для всего набора, независимо от исхода отдельных отрицательных подтестов. Это harness oracle, не B09 classifier. |
| D3, P3 | Принято. Дубли old_first/new_first заменены на `same_snapshot_updates` и `applied_then_fresh_then_replay`. | Первый случай замораживает два изменяющих Update на одном UID/RV. Второй применяет A, затем B по свежему GET, затем повторяет неизменённый body A. Обе успешные мутации проверяют image-only scope и изменение RV; отказ сохраняет состояние B/RV. Это две разные трассы, ещё не live evidence. |
| D4, P3 | Принято, выбран вариант исправления комментария. `protected` описывает сохранность spec/metadata POST-created fixture и прямо исключает проверку omission после full-template Apply ownership; сообщение `assertImageOnly` также уточнено. | Live случай «полный SSA Create → минимальный Update» в этот срез не добавлен. Его PASS не заявляется. |

Изменены `conformance/kubernetes/conditional_ssa_test.go`, README и B08 handoff;
добавлен `conformance/kubernetes/conflict_oracle_test.go` с восемью offline Status
fixtures. Production Go, FSM, CRD/SQL, зависимости, принятые ADR и файлы Claude
не менялись. Контракт ред. 4 проверен read-only:
[заключение](REVIEW-codex-contract-v4-2026-10-01.md).

## Наблюдённые проверки

Go: `go1.26.8-X:nodwarf5 linux/amd64`; во всех Go-командах
`GOCACHE=/tmp/diplom-go-cache`. API endpoint стенда не задан.

| Команда / условие | Exit / наблюдение |
|---|---|
| `go test -tags b08 -count=1 -v ./conformance/kubernetes -run '^TestConflictCauseOracle$'` после выделения прежнего oracle «409 достаточно», до проверки тела | 1: шесть отрицательных fixtures ложно приняты; воспроизведён D2 на уровне harness. |
| `go test -tags b08 -count=1 -v ./conformance/kubernetes` после исправления | 0: восемь offline cases PASS; `TestB08ConditionalSSA` **SKIP / B08 NOT RUN**. |
| `go build ./...` | 0 |
| `go vet ./...` | 0 |
| `go vet -tags b08 ./conformance/kubernetes` | 0 |
| `go test -buildvcs=false -count=1 ./...` | 0: весь обычный Go-набор; build tag b08 сюда не входит. |
| `gofmt -l .` | 0, вывод пуст |
| `git diff --check` | 0 |
| Проверка whitespace всех шести файлов через `git diff --no-index --check`, UTF-8 четырёх Markdown-файлов через `iconv`, существования локальных ссылок через `test -f` | 0, диагностики нет |

Восемь fixtures проверяют два допустимых Conflict, подмену RV conflict на manager
conflict, обратную подмену, чужой Status reason, отсутствие kind=Status и две
невалидные структуры causes. Это не fake Kubernetes conformance: ни один fixture
не делает сетевой запрос и не моделирует серверные записи.

SHA-256 после правок:

- `conditional_ssa_test.go`: `fbe9f2e4544428c208ea54336ae9f63dcff91c22e0ab4da61c7e18ba224d224c`;
- `conflict_oracle_test.go`: `ae02fbcf48f22db41e8c9631dd45c12d8bed6b8085a3eef05f37b544ddc37919`;
- контракт ред. 4 (не изменён): `131418bd9876457dd9c9563654dbb7ddef271bf65cc9e2a805700a40c39d7abd`.

## Открытое и следующий владелец

Во время работы появился [первый live-отчёт Claude](B08-LIVE-claude-2026-10-01.md).
Он сообщает **D1 reproduced** на apiserver v1.37.0: POST → image-only Apply того же
manager даёт FieldManagerConflict в `fresh`. SHA-256 исходного пакета в отчёте
совпадает со снимком Codex до правок: `e49bcd7b3058c12130482c4e5bd7ce85a9389b02c947fcfbac2b0e16d2a229a1`.
Отчёт прочитан, но live-прогон не повторялся Codex; текущая редакция D2–D4 на нём
не запускалась. Отрицательные PASS исходного прогона B08 не закрывают.

Первый профиль теперь требует отдельного выбора Create/Update protocol и синхронизации
§3/К1 автором контракта. Claude рекомендует полный SSA template для Create и Update;
это ещё не выбранный протокол данного пакета. D2–D4 сохраняют исходный кандидат
для диагностики, без force=true или fallback. Новый протокол в этот срез не входит.

I05/B08: **prepared / compiled, live not run**. D2 oracle:
**implemented / offline tested**. D3 trace и D4 граница fixture:
**исправлены в пакете, live not run**. I04/I31, B09, hold release/dispatch concurrency,
PostgreSQL, envtest/kind, DSSE/KMS — **не проверялись**. B3 не включён.
Ред. 4 согласована с консервативным C5 на уровне текста; это не приёмка реализации.

Следующий владелец: Claude для read-only перепроверки diff D2–D4;
ведущий для первого прогона на одноразовом apiserver+etcd с сохранением версии,
admission/proxy конфигурации и полного verbose лога **исправленного по D1 протокола**.
Этот следующий прогон не подменяется первым неуспешным прогоном Claude.
Ключи/.env не читались,
commit/push не выполнялись.
