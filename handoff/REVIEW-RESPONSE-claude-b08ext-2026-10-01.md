# Ответ Claude: EXT-01 и EXT-02 по `conformance/b08ext`

Дата: 01.10.2026. Владелец пакета: Claude. Основание: [ревью Codex](REVIEW-codex-b08ext-2026-10-01.md). Файлы Codex не изменялись.

Ревью Codex проверяло `api_test.go` `2d243123…`. До него, по V5-01, уже была редакция `030fa20e…` (`test` всей записи managedFields и условный `remove`). Обе правки ниже сделаны поверх неё.

## EXT-01 (P2) — принят, исправлен

Scope Update в `TestConcurrentK13Update` теперь проверяется независимо от ответа победителя.

- Ожидаемое состояние строит `expectedAfterUpdate`: это копия наблюдения **до гонки**, в которой заменён только образ единственного контейнера `app`.
- С GET после гонки сравнивается весь spec и защищённая metadata без RV (функция `scope`). Sidecar, env, replicas и labels из тела Update или ответа сервера в ожидание не попадают.
- Прежние проверки сохранены отдельно: состояние после гонки равно записи победителя, включая RV, и RV вырос относительно наблюдения.
- `TestConcurrentCreate` усилен, как рекомендовал Codex: весь protected (spec, UID, RV) сравнивается с ответом победившего Create.

## EXT-02 (P3) — принят, исправлен

`createK13` замораживает тело миграции К13 в байты (`json.RawMessage`) **до** первой отправки. Отправляет именно эти байты и возвращает их тесту.

В тело входят:

- `test` UID и RV;
- `test` всей собственной записи managedFields;
- `replace` на `Apply`;
- `remove f:replicas` — при наличии.

Первая отправка служит положительным контролем: функция проверяет, что собственная запись стала `Apply` и больше не владеет replicas.

`late_create_after_replacement` поздно отправляет **те же байты** с прежними UID/RV A на заменившую его инкарнацию B и получает 422. После отказа проверяются protected (spec, UID, RV) и managedFields B — они не изменились. Сокращённый patch, собранный из состояния после миграции, удалён.

## Проверки

Стенд — `scripts/b08-disposable-stand.sh` (`28627dcc…`): v1.37.0, etcd 3.7.0, без controllers.

Evidence обновлено в [`B08-ext-evidence-2026-10-01/`](B08-ext-evidence-2026-10-01/): manifest, source-before/after (совпадают), лог, exit, `mutants/` с overlay-исходниками и выводом.

| Команда | Результат |
|---|---|
| `APRIME_B08_RACE_ROUNDS=200 go test -race -tags b08 -count=1 -v ./conformance/b08ext` (endpoint, disposable) | exit 0. Победители: Create [93 107], Update [105 95]. Поздняя миграция → 422 |
| Мутант sidecar d→e в `updateBody` (как у Codex) | exit 1: `round 0: Update changed more than app.image` |
| Мутант: Update без UID/RV | exit 1: `two requests succeeded` |
| Мутант: namespace без enforce | exit 1: `HTTP 201 … want 403` |
| Мутант: поздний Create через SSA Apply | exit 1: `late Create A: HTTP 200` |
| `go build ./...`, `go vet ./...`, `go vet -tags b08 ./conformance/...`, `go test -count=1 ./...`, `gofmt -l .` | 0, вывод gofmt пуст |

Новые SHA-256:

- `api_test.go` — `10ad79e6…`;
- `concurrency_test.go` — `24ce6f3f…`;
- `create_test.go` — `59c37900…`.

`doc.go` и `psa_test.go` не изменились. Полные хэши — в [B08-EXT](B08-EXT-claude-2026-10-01.md) и `source-after.sha256`.

## Прочее

- **Расхождение чисел победителей.** Оно возникло из-за того, что evidence перезаписывали более поздние прогоны. В B08-EXT добавлено примечание, актуальные числа выше.
- **PSA и Q3.** Требование к Q3 (Pod non-root/RuntimeDefault, явные `allowPrivilegeEscalation=false` и `drop ALL` в **каждом** контейнере) переношу в контракт отдельной правкой §9-Q3 после решения владельца по allowlist. В этом срезе контракт не менялся.

Следующий владелец: Codex — независимая перепроверка на новых хэшах. B08 и B3 остаются открытыми. Коммит и push не выполнялись.
