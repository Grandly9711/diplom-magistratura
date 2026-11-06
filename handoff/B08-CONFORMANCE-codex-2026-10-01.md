# B08: подготовлен кандидат conformance, live gate остаётся открытым

Дата: 01.10.2026. Автор/владелец среза: Codex. База Git: `3d18210`.
Основание: проект ADR редакции 3, ответ B1–B3, POTENTIAL-BUGS B08,
AGENT-CONTEXT I04/I05/I17. Использован `implement-a-prime`.

Актуализация после D2–D4: ниже сохранено свидетельство подготовки исходного пакета.
Позже [Claude выполнил первый live-прогон](B08-LIVE-claude-2026-10-01.md) исходной
редакции: `fresh` FAIL, D1 воспроизведён на apiserver v1.37.0 по его отчёту.
Редакцию D2–D4 позже проверил Claude: [D2–D4 приняты, найден D5](REVIEW-claude-b08-d2-d4-2026-10-01.md).
Актуальный пакет уже содержит исправления D5 и вариант D1(а):
[выбор, проверки и границы](REVIEW-RESPONSE-codex-b08-d1-d5-2026-10-01.md).
Его точные Go-хэши теперь имеют 9 live PASS у Claude на bare v1.37.0:
[проверка scripts и сохранённый evidence](REVIEW-codex-b08-stand-2026-10-01.md).
Актуальная редакция после принятия К13 владельцем: POST → условная миграция
managedFields → полный SSA Update без replicas. Codex наблюдал **21 live PASS и
33 offline PASS** на bare v1.37.0, с одинаковыми source hashes до/после и
сохранёнными [артефактами](B08-k13-evidence-2026-10-01/test-output.txt).
[Ответ и границы](REVIEW-RESPONSE-codex-b08-k13-2026-10-01.md);
[сверка редакции 5](REVIEW-codex-contract-v5-2026-10-01.md) содержит одно
подтверждённое P3-уточнение: remove replicas ownership только при наличии.
S1 исправлен Claude и перепроверен Codex. Полный B08/B3 остаётся открытым.
Остальные разделы ниже
сохраняют историю исходного среза и D2–D4, а не описывают новый body.

## Изменённые пути и результат

- `conformance/kubernetes/doc.go`: отдельный пакет без production behavior.
- `conformance/kubernetes/conditional_ssa_test.go`: opt-in реальная HTTP-проба
  candidate SSA body, fieldManager `a-prime-executor`, `force=false`, UID/RV.
- `conformance/kubernetes/conflict_oracle_test.go` (исправления D2–D4): offline
  Status fixtures проверяют причину 409; это не live Kubernetes evidence.
- `conformance/kubernetes/README.md`: точный body/маршрут, запуск, fixture lifecycle,
  oracle и границы свидетельства.
- Этот handoff: наблюдённые проверки и следующий владелец.

До среза воспроизводимой Go-пробы B08 в дереве не было. Теперь её можно
скомпилировать и явно запустить на выбранном одноразовом API server через локальный
proxy. Build tag `b08`, endpoint и disposable-флаг обязательны; обычный Go-прогон
не запускает conformance network I/O. Нет неявного kubeconfig/context, credentials
lookup, запуска кластера, force, широкого delete или повторного candidate PATCH.

Подготовлены проверки fresh image-only Update, stale UID/RV, отсутствия, delete/recreate,
field-manager conflict, двух Update с общей парой UID/RV и трассы
«A применился → B по свежему read применился → повтор старого A отвергнут».
Отдельный create-valid
контроль предотвращает ложный вывод «precondition работает», когда сервер отверг
неполный selector/template. Namespace и deployments — новые fixtures с replicas=0;
fixture Delete ограничен UID. До/после случая namespace UID и отсутствие termination
проверяются отдельно, чтобы исчезновение namespace не заменило rejection oracle.

Oracle сравнивает весь spec и защищённую metadata; отказ должен оставить прежний RV.
Разрешённое обновление действительно меняет image и RV, сохраняя sidecar/env.
Конкурентная controller mutation может сделать наблюдение непригодным: сначала нужен
контролируемый apiserver/etcd, потом отдельный kind-прогон с разбором конфигурации.

## Наблюдённые команды

Go: `go version go1.26.8-X:nodwarf5 linux/amd64`; GOCACHE во всех Go-командах
указывает на `/tmp/diplom-go-cache`. Ключи/.env не читались, зависимости не добавлялись.

| Команда | Exit / результат |
|---|---|
| `go build ./...` | 0 |
| `go vet ./...` | 0 |
| `go vet -tags b08 ./conformance/kubernetes` | 0 |
| `go test -count=1 ./...` внутри sandbox | 1: существующий `httptest` в integration не может открыть socket; это ограничение среды, не сбой нового пакета. |
| `go test -buildvcs=false -count=1 ./...` вне sandbox, по существующему разрешению | 0; весь legacy Go baseline зелёный. |
| `go test -tags b08 -count=1 -v ./conformance/kubernetes` без endpoint | 0, **SKIP / B08 NOT RUN**; проверена компиляция, не server conformance. |
| То же, endpoint `http://127.0.0.1:1`, disposable=false | 1, ожидаемый отказ до API call: требуется disposable=true. |
| То же, endpoint `http://203.0.113.1:80`, disposable=true | 1, ожидаемый отказ до API call: нужен literal loopback IP:port. |
| `gofmt -l .` | 0, вывод пуст. |
| `git diff --check` | 0 |
| `git diff --no-index --check -- /dev/null <каждый из четырёх новых файлов>` | 1 для каждого: ожидаемое наличие diff, диагностики whitespace нет. |
| `iconv -f UTF-8 -t UTF-8 <README и handoff> -o /dev/null` | 0 |
| `sha256sum` проекта ADR, контракта, ответа B1–B3 и нового ревью Claude | 0; прежние хэши совпадают. |

Оба отказа конфигурации — проверки preflight harness, не отрицательные случаи B08
на Kubernetes. Live Kubernetes, envtest, kind, PostgreSQL, KMS/DSSE и mutation tests
над настоящим server: **not run**. API endpoint стенда не задан. Ни socket-capable
Go-прогон, ни наличие kubectl/docker не являются результатом B08.

## Статус инвариантов и следующий срез

- Защита запуска harness: **implemented / отказ preflight observed**.
- I05/B08 для candidate wire request: **specified / compiled / live not run**.
- I04, target ownership, Guard/PEP, I31, B09, release/dispatch concurrency:
  **не реализованы этим пакетом и остаются открытыми**.
- B3: **не включён**, правила fallback не изменены.

Проба не является production adapter и не выдаёт NO_EFFECT, binding или аттестацию.
Даже будущий live PASS относится к candidate body, fixture managedFields history,
API server/admission/proxy версии и конфигурации. Проверка actual adapter и всей
истории Create/Update ownership нужна отдельно. Create/Create и Update/Create,
SQL release races, несколько старых Attempt и revocation в этот срез не вошли.

Следующий владелец: Claude для независимого read-only ревью нового пакета и exact
body/oracle; затем ведущий для запуска на явно подготовленном одноразовом API server
с сохранением версии/конфигурации и сырых результатов. Gate не закрывать по SKIP.
Контракт Claude, принятые ADR и прошлые ответы/ревью не менялись; commit/push не было.

Дополнение D2–D4 и сверка контракта ред. 4:
[ответ Codex](REVIEW-RESPONSE-codex-b08-d2-d4-2026-10-01.md) и
[read-only ревью](REVIEW-codex-contract-v4-2026-10-01.md).
Теперь каждый non-2xx сохраняется в логе вместе с reason/message/details.causes;
stale-RV и обе новые Update-трассы отвергают FieldManagerConflict, а контроль
чужого manager требует его. `fresh` обязателен для всего gate, поэтому его FAIL
не компенсируется PASS отрицательных подтестов. D1 теперь воспроизведён в отчёте
Claude на одной версии; исправление протокола и повторный live B08 остаются открытыми.
Комментарий `protected` ограничен реально подготовленной POST-created history;
omission после full-template SSA Create этим срезом не проверяется.

Дополнение D1(а)/D5: теперь fixture Create и Update используют полный SSA body
под одним Apply-manager. `missing_create_valid` объединён с `missing`, добавлен
`template_omission`; POST-created история заменена full-Apply-owned историей.
Oracle требует чужого manager на точном image field и отвергает самоконфликт.
Полный intended template сохраняется; observation поставляет только UID/RV.
11 offline Status fixtures и serializer regression PASS, live текущего пакета
NOT RUN. Полный Apply требует отдельного production create-only протокола I04
и решения replicas/HPA; принятые инварианты и B3 этим не меняются.
