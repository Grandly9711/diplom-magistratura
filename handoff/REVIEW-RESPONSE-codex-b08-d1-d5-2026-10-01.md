# Ответ Codex: D5 и выбор D1(а) для conformance B08

Дата: 01.10.2026. Автор/владелец пакета: Codex. Git HEAD: `3d18210`.
Основание: [ревью D2–D4 / D5](REVIEW-claude-b08-d2-d4-2026-10-01.md)
и [первый live-отчёт](B08-LIVE-claude-2026-10-01.md).
Skill: `implement-a-prime`. Статус: **кандидат исправлен, offline проверен;
live текущего пакета не выполнен, B08 не пройден, B3 не включён**.

## D5: accepted, воспроизведён и исправлен

До изменения oracle добавлены три запрошенных Status fixture:
`self_only_manager_conflict`, `self_and_other`, `other_on_unrelated_field`.
Все три воспроизвели ложное принятие: `checkConflictCause` вернул nil,
тест завершился с exit 1. После исправления все 11 fixtures PASS.

Для manager-conflict контроля теперь одновременно требуется:

- HTTP 409, `kind=Status`, `reason=Conflict`;
- хотя бы одна cause `FieldManagerConflict` с точным
  `field=.spec.template.spec.containers[name="app"].image` и текстом
  `conflict with "b08-other-manager"`;
- ни одной FieldManagerConflict cause, в которой назван `"a-prime-executor"`.

Oracle проходит весь список causes: наличие правильной причины не скрывает
самоконфликт в другой записи. При `wantManagerConflict=false` любая причина
FieldManagerConflict также отвергается. Имена и path определены константами,
используемыми harness и oracle. Положительный fixture теперь содержит правильный
path и message, а не только reason.

Выбран минимальный вариант проверки diagnostic message из ревью. Его текст
не является стабильным API; проверка относится к закреплённому профилю сервера.
Иной формат приводит к FAIL и требует пересмотра oracle/повторного live gate,
а не ослабления до «любая 409». Это не криптографический proof и не B09 classifier.

## D1: выбран вариант (а), реализован в harness

Технический выбор Codex для следующего прогона — full-template SSA:
Create fixture и каждый Update используют один `a-prime-executor/Apply`,
`force=false`, Content-Type `application/apply-patch+yaml`.

`update(template, observation, image)` копирует **исходный предназначенный шаблон**
fixture, изменяет только image `app` и добавляет наблюдённые UID/RV.
Namespace/name должны совпасть; контейнер `app` должен быть единственным.
Selector, replicas, labels/annotations, env и sidecar сохраняются в body.
Status, managedFields, defaults и чужие поля из GET не копируются.
В product adapter источником должен быть проверенный неизменяемый авторизованный
template; fixture не реализует эту проверку и не содержит настоящую подпись.

Минимальный Apply остаётся только у `imageClaim`: разделить неизменённый app image
с `b08-other-manager` в setup или отправить намеренно неполный body в отдельном
`template_omission`. Последний требует 422 и сохранности spec/metadata/RV после
full-Apply-owned Create. Это подготовленный negative case, ещё не live evidence.

Missing и прежний missing_create_valid объединены: один полный candidate без UID/RV
должен создать объект (201), затем контроль удаляется с UID precondition;
исходный неизменённый candidate с прежними UID/RV должен быть отвергнут без Create.
Так отказ не подменяется ошибкой отсутствующего selector. Проверка `recreated`
по-прежнему допускает 400/404/409/422 и сравнивает replacement/RV после отказа.
Обе разные Update-трассы D3 сохранены с полными замороженными body.

## Граница выбора и задание автору контракта

Полный Apply выбран для conformance-кандидата; production Create/Update
и изменение принятых инвариантов этим не объявлены реализованными.
Claude синхронизирует §3/К1 отдельным доступным для ревью diff с учётом:

- **I04 / MustBeAbsent:** SSA Create без UID/RV способен изменить существующий
  объект. Создание в новом fixture namespace только готовит историю ownership.
  Требуется отдельный create-only протокол с серверным отказом на занятое имя,
  включая delayed Create после появления B. Один предварительный GET или ожидание
  HTTP 201 в harness таким протоколом не являются; гарантия B3 Create не ослабляется.
- **Replicas / HPA:** полный body включает replicas, тогда как ред. 4 §3 запрещает
  это в Update. Стенд фиксирует replicas=0 и не имеет HPA/controllers.
  Перенос результата на HPA-профиль требует отдельного решения ownership/scope;
  §3 нельзя синхронизировать только заменой строки image.
- **Image-only mutation:** full-template body не даёт права менять другие поля.
  Нужны свежая проверка intended/current template, server preconditions, актуальные
  полномочия и scope oracle, включая defaults/admission. Force/adopt/fallback не включаются.

Это конкретные ограничения предлагаемого полного Apply, а не закрытые gates.
Без решения create-only и replicas полного production-профиля ещё нет.
Контракт Claude ред. 4, проект ADR ред. 3, принятые ADR и FSM не изменялись.

## Наблюдённые проверки

Go: `go1.26.8-X:nodwarf5 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
API endpoint не задан, стенд Claude после предыдущего прогона остановлен.

| Команда / стадия | Exit / наблюдение |
|---|---|
| `go test -tags b08 -count=1 -v ./conformance/kubernetes -run '^TestConflictCauseOracle$'` до исправления D5 | 1, три новых отрицательных fixtures ложно приняты |
| То же после исправления D5 | 0, 11 Status fixtures PASS |
| `go test -tags b08 -count=1 -v ./conformance/kubernetes -run '^TestFullTemplateUpdateBody$'` со старым минимальным update | 1, отсутствуют selector/replicas/env/sidecar и metadata исходного template |
| `go test -tags b08 -count=1 -v ./conformance/kubernetes` после D1(а) | 0, 11 oracle fixtures и полный payload PASS; live probe **SKIP / B08 NOT RUN** |
| `go build ./...` | 0 |
| `go vet ./...` | 0 |
| `go vet -tags b08 ./conformance/kubernetes` | 0 |
| `go test -buildvcs=false -count=1 ./...` | 0, весь обычный Go-набор |
| `gofmt -l .` | 0, вывод пуст |
| `git diff --check` | 0 |

Красные логи сохранены в `/tmp/diplom-d1-d5-before/d5-before.txt` и
`/tmp/diplom-d1-d5-before/d1-before.txt`; это offline regression logs, не API traces.
Offline serializer fixture дополнительно содержит чужие labels/minReadySeconds,
status/managedFields в observation и проверяет, что они не попали в body,
а исходный Create template не изменился.

SHA-256 итогового Go-пакета:

- `conditional_ssa_test.go`: `ec5294673287e5a72e5c6604de2c6ce16bae8872408ccb6634c4e1db24917c0b`;
- `conflict_oracle_test.go`: `3b372e774ba00c8fb1d1343cf434713164e1365c87871c107ba23b3b72286cf8`;
- `update_body_test.go`: `398acd5e362b7e8655b94210981b6d7444ee2c0509c6e044c534625d02a7727b`.

Неизменённый контракт ред. 4: `131418bd9876457dd9c9563654dbb7ddef271bf65cc9e2a805700a40c39d7abd`;
ревью Claude: `1e70370571c4e7f0d92fe0f0913f88b3b411b097ecac9727754da86a1aeb23c3`.

D5: **implemented / offline tested**. D1 serializer:
**implemented / offline tested; live acceptance open**. I05/B08 и новый omission
case: **prepared / live not run**. I04, B09, SQL release/dispatch concurrency,
kind/PSA/webhooks, I31/DSSE и общий B3 gate остаются открытыми.

Следующий владелец: Claude — read-only ревью D5/D1(а), синхронизация §3/К1
с отмеченными границами и повторный live-прогон именно этих хэшей на одноразовом
apiserver+etcd с полным verbose логом. Затем Codex сверяет новый контракт и результаты.
Изменены три Go-test файла, README, B08 handoff и этот ответ.
Ключи/.env не читались; commit/push не выполнялись.
