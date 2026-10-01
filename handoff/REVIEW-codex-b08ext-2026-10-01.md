# Ревью Codex: B08-ext Claude

**Актуализация после ответа Claude от 16:31:** EXT-01 и EXT-02 исправлены и
закрыты независимым live-прогоном на новых хэшах. Результат и новое evidence —
в [перепроверке](REVIEW-codex-b08ext-recheck-2026-10-01.md). Текст ниже сохраняет
исторические findings на прежних хэшах; B08/B3 остаются открытыми.

Дата: 01.10.2026. Skill: `review-a-prime`. Git HEAD начала ревью: `3d18210cdfece2fca0339529c3707b28e7fe1352`.
К сдаче HEAD перешёл на `b3121541e73ba2c13c7568700ca23f4c08aabdff`
(`test: add disposable B08 stand and b08ext race/PSA probes`); проверенные
source hashes остались теми же. Codex этот commit не создавал.
Read-only ревью `conformance/b08ext`, его callers/fixtures и сохранённого evidence.
Файлы Claude, production-код, контракт и ADR не редактировались. Проверки и
мутанты выполнялись на копиях/через Go overlay; изменены только файлы этого ревью.

**Результат: baseline воспроизведён с `-race` — все четыре верхнеуровневых теста
PASS, включая 200 Create и 200 Update раундов. Три заявленных мутанта FAIL.
Есть один P2-дефект scope oracle и одно P3-замечание к поздней миграции.**
Это подтверждает ограниченные наблюдения bare v1.37.0, не закрывает B08/B3.

## Проверенная редакция

SHA-256 исходников совпадают с обоими манифестами source hashes Claude:

| Файл | SHA-256 |
|---|---|
| api_test.go | `2d24312343d3d4d56b868b88900dbae907de52d330c01a68ab375e1360dfcb63` |
| concurrency_test.go | `aeb4b8035e13895e10cc0c4a7335431ee3eb048a7e17fe9f904b4b6f767dfa3c` |
| create_test.go | `1f9ed6632c0f8b39dd79df1d25a86b770c7635c4dd8f371551b4594ed1bbd5ae` |
| doc.go | `fe01fe9f432528b62cefe20eee6a527b795b48d88a55128af232046e90c2938e` |
| psa_test.go | `67fcddd3c692d4e105e1ca7b23d31920b9873c51fdd64ea51019fe55668a7694` |

`sha256sum --check handoff/B08-ext-evidence-2026-10-01/source-before.sha256` —
exit 0; source-before/source-after Claude одинаковы. В их сохранённом логе
победители Create `[98 102]`, Update `[84 116]`, а в тексте отчёта `[95 105]`
для обоих: числа относятся к разным наблюдениям либо требуют синхронизации.
Сами 200 успешных раундов и общий PASS в архиве подтверждены.

Собственный стенд Codex: kube-apiserver/kubectl **v1.37.0**, etcd **3.7.0**,
controllers/scheduler отсутствуют, admission defaults minus ServiceAccount,
authorization AlwaysAllow; [manifest](B08-ext-review-evidence-codex-2026-10-01/manifest.txt).
Go `go1.26.8-X:nodwarf5 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
Использован проверенный stand-script SHA-256 `28627dcc…`, loopback proxy и
сверка UID kube-system скриптом. Токен/ключи/kubeconfig в evidence не копировались.

## EXT-01 — oracle допускает дополнительную мутацию sidecar

`EXT-01 | P2 | confirmed (live overlay) | conformance/b08ext/concurrency_test.go:121@aeb4b803, api_test.go:230@2d243123 | Update body меняет app и sidecar d→e | ожидалось: scope FAIL → фактически: HTTP 200 записал sidecar, TestConcurrentK13Update PASS | К1 image-only mutation, I05/B08 | overlays/sidecar-verified.json; sidecar-verified.txt | сравнивать итог с исходным snapshot, разрешив только app.image, отдельно проверять RV победителя`

Текущий oracle сравнивает GET после гонки с **ответом победителя**. Он проверяет
app image и изменение RV, но ответ победителя уже содержит любые дополнительные
изменения ошибочного serializer. Поэтому сравнение не доказывает image-only scope.

Мутант меняет только `updateBody`: вместе с app ставит sidecar image `e` вместо
исходного `d`. В дополнительном варианте send проверяет, что HTTP 200 действительно
вернул сохранённый sidecar `e`; иначе mutant сам даёт error. Никакое исходное
условие concurrency oracle не удалялось. Результат на настоящем API:

```text
REVIEW CONTROL: HTTP 200 persisted sidecar image d -> e
REVIEW CONTROL: HTTP 200 persisted sidecar image d -> e
2 concurrent K13 Update rounds: one 200 and one plain 409 each
--- PASS: TestConcurrentK13Update
```

[Лог](B08-ext-review-evidence-codex-2026-10-01/sidecar-verified.txt) и
[точный overlay](B08-ext-review-evidence-codex-2026-10-01/overlays/sidecar-verified.go.txt).
Первый минимальный мутант без дополнительной проверки ответа тоже PASS.
Это пробел тестового oracle; оригинальный serializer сейчас меняет только app.
Неправильная production-мутация этим ревью не утверждается.

Минимальная правка владельца: из независимой копии **observed до гонки** построить
ожидаемый scope, изменив только image единственного app на image победителя.
Сравнить весь spec и identity/protected metadata с GET, исключив RV из этого
scope-сравнения. Существующие равенство GET ответу победителя и RV checks оставить
отдельно: UID сохранён, RV изменился относительно observed и равен RV победителя.
Не брать sidecar/env/replicas/labels из Update body или ответа победителя как
источник ожидаемого состояния. Добавить отрицательный mutant sidecar d→e:
после исправления он должен завершиться FAIL.

Соседний ConcurrentCreate сейчас сравнивает только UID/app image с ответом
победителя. Рекомендуемое усиление того же oracle — сравнить весь protected spec,
metadata и RV с ответом Create. Это рекомендация; отдельного live-дефекта
ConcurrentCreate на настоящем сервере здесь не воспроизведено.

## EXT-02 — поздний patch не является замороженным запросом К13

`EXT-02 | P3 | confirmed (source + live control) | conformance/b08ext/create_test.go:27@1f9ed663 | frozenMigration собирается после успешной createK13 из уже Apply-owned A | ожидалось: поздно отправлен точный исходный изменяющий JSON Patch К13 → фактически: test UID/RV + replace Apply→Apply, без test Update/проверки записи/remove replicas | exact wire evidence B08, К13 | overlays/short-migration.json; short-migration.txt | сохранить реальный migration body до первой отправки и поздно отправлять его неизменённые bytes`

`createK13` возвращает snapshot **после** миграции. `frozenMigration` затем берёт
новый RV, только тестирует UID/RV и заменяет operation на то значение Apply,
которое уже установлено. Полный реально отправленный helper-ом patch содержит
ещё manager/operation tests и removal replicas; здесь это другое тело.

Дополнительный overlay перед удалением A отправляет именно текущий shortened
patch на ещё существующий A и проверяет неизменность protected state:

```text
REVIEW CONTROL: shortened migration returns 200, Apply stays Apply; RV 924 -> 924
--- PASS: TestCreateAcrossDeletion/late_create_after_replacement
```

[Лог](B08-ext-review-evidence-codex-2026-10-01/short-migration.txt) и
[overlay](B08-ext-review-evidence-codex-2026-10-01/overlays/short-migration.go.txt).
Отказ 422 на replacement B и его сохранность реально наблюдаются, но относятся
к сокращённому no-op patch; называть его точным старым К13 Attempt нельзя.

Минимальная правка: helper должен замораживать реальное полное тело миграции из
POST snapshot **до** I/O и предоставлять это тело testcase. Его первая успешная
отправка служит положительным контролем реальной Update→Apply мутации и снятия
своего replicas ownership; поздно отправляются те же bytes с прежними UID/RV
после replacement. Проверять после отказа protected scope/RV и managedFields B.
Не собирать новый сокращённый patch из post-migration snapshot.

## Принятые наблюдения и границы

- Fan-out реализован двумя goroutines и общим start channel, без ожидания первого
  ответа клиентом. Bodies построены отдельно из одного snapshot до вызова race;
  они оба изменяют app. Timeout/error любого отправителя не засчитывается как loser.
- Отдельный review-test блокирует оба HTTP handler до прихода обоих запросов.
  На неизменённом race helper он PASS; при последовательной замене helper FAIL:
  `only 1 HTTP handlers arrived before either was released`. Это подтверждает
  способность клиентского helper держать два запроса in flight. Распределение
  победителей само по себе не доказывает overlap или все серверные чередования.
- В собственной 200-round baseline: Create winners `[95 105]`, Update `[105 95]`.
  В каждом раунде один 201/409 или 200/409 соответственно. Race detector нарушений
  не сообщил. Случай позднего POST на занятом имени даёт AlreadyExists, а на
  отсутствующем — новый UID и 201. Последний сохраняет смысл консервативного C5.
- PSA проверен на реальных Pod: bad Pod → 403 с PodSecurity message и GET 404;
  отдельный restricted Pod → 201; Deployment без securityContext → 201 и warning.
  Реальный scheduler/ReplicaSet/kubelet не запускались; старт контейнера и отказ
  ReplicaSet на создании Pod не наблюдались.
- Q3 должен давать шаблон, допускаемый PSA целевого namespace. Это уже записано
  как B2 в own draft ADR Codex: Linux non-root/RuntimeDefault на Pod и explicit
  allowPrivilegeEscalation=false/drop ALL в **каждом** контейнере, включая sidecar.
  Предложение §9 Q3 контракта ещё требует полного allowlist; одного запрета true
  недостаточно, admission требует явного false. Автор контракта синхронизирует
  требования, профиль/версию и gate с фактическим Pod из всего template. Наличие
  warning может дать ранний отказ, но его отсутствие не заменяет Pod admission.
- Текущий контракт уже ред. 5.1 SHA-256 `3779ab4953c5a898c7872fe428454d69adb4e256237399def9b2b7c985d74611`.
  Условное remove/выбор своей записи/verified migration success из V5-01 внесены
  Claude; в этом срезе контракт не менялся и полный повторный review 5.1 не заявляется.

## Наблюдённые проверки

| Команда / проверка | Exit / результат |
|---|---|
| SHA check peer sources, diff before/after | 0 / 0 |
| `go test -buildvcs=false -tags b08 -count=1 -v ./conformance/b08ext` без endpoint | 0; четыре верхнеуровневых SKIP, B08 NOT RUN |
| `go vet -tags b08 ./conformance/b08ext` | 0 |
| Live `APRIME_B08_RACE_ROUNDS=200 go test -race -buildvcs=false -tags b08 -count=1 -v ./conformance/b08ext` с endpoint/disposable | 0; четыре top-level PASS, 200+200 race rounds, оба delete subcases и PSA |
| Overlay Update без UID/RV | 1, `two requests succeeded: 0 and 1` |
| Overlay namespace без enforce | 1, bad Pod HTTP 201 вместо 403 |
| Overlay поздний Create через SSA | 1, late Create HTTP 200 вместо AlreadyExists |
| Overlay дополнительный sidecar Update | **0, неправильный PASS**; verified variant подтверждает фактическую запись sidecar e |
| Short migration control на A | 0, no-op HTTP 200 с прежним RV |
| Client overlap review-test / sequential mutant | 0 / 1, без Kubernetes enforcement claims |
| SHA checks своих before/after для baseline и followup | 0; исходники Claude не менялись |
| Оба `down`, проверка LISTEN в `/proc/net/tcp{,6}` | 0, owned процессы завершены, четыре порта свободны |
| `go build ./...`; `go vet ./...`; `go test -buildvcs=false -count=1 ./...` | 0 / 0 / 0 |
| `gofmt -l conformance/b08ext` | 0, пустой вывод |

Все Go-команды использовали GOCACHE из начала отчёта. Live запускался с разрешённой
эскалацией для loopback sockets; оба stand lifecycle завершены trap. Артефакты
сохранены [в собственном evidence directory](B08-ext-review-evidence-codex-2026-10-01/README.md)
вне state. Baseline log SHA-256 `05cabfba09ca09deec468348fb949bd8db9d1b6b9a92ecde016af0efea6240e6`;
verified sidecar log `8e7121e3a5ad256cbc3c5fd995a3be41c5cf6d7b2e148d013a007ea2418e2b61`.

Следующий владелец: **Claude — EXT-01 и EXT-02**, затем повтор exact hashes и
mutation tests; Codex — независимая перепроверка. Большой новый пакет не требуется.
B08/B3 остаются открыты; kind/controllers, webhooks, другие apiserver версии,
B09, I31/DSSE и SQL hold/dispatch не проверены. 200 samples не являются доказательством
всех interleavings. Рабочие ключи/.env не читались; commit/push не выполнялись.
