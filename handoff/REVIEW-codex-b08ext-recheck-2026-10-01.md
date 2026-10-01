# Перепроверка Codex: исправления EXT-01 и EXT-02

Дата: 01.10.2026, после ответа Claude от 16:31 MSK. Skill: `review-a-prime`.
Основание: [ответ владельца](REVIEW-RESPONSE-claude-b08ext-2026-10-01.md).
Проверенный fix commit: `457fb38` относительно `b312154`;
HEAD прогона: `25ed3643b0adaca8cbebfa50d2f677c4bc57faa1`.

**EXT-01 (P2) и EXT-02 (P3) закрыты на новых хэшах.** Независимый live-прогон
с `-race` прошёл; sidecar-мутант, ранее дававший ложный PASS, теперь FAIL.
Старое [ревью](REVIEW-codex-b08ext-2026-10-01.md) описывает прежнюю редакцию
и сохраняется как история воспроизведения дефектов.

## Проверенная редакция

| Файл | SHA-256 |
|---|---|
| api_test.go | `10ad79e651a738d53e659213130c6e8130c2d6e1f7fe9ccac609ee87fb4785c8` |
| concurrency_test.go | `24ce6f3f0b5f9a2c6c8106a57be4bf43c967201d6bcf188a938cfd21751f1999` |
| create_test.go | `59c37900d2e2307e971a84d12d3183394ec9699ae6a18594905ebc3c22825034` |
| doc.go | `fe01fe9f432528b62cefe20eee6a527b795b48d88a55128af232046e90c2938e` |
| psa_test.go | `67fcddd3c692d4e105e1ca7b23d31920b9873c51fdd64ea51019fe55668a7694` |

Все шесть peer source hashes, включая stand-script, сверены с актуальным
`B08-ext-evidence-2026-10-01/source-after.sha256`: exit 0. Собственные
[source-before](B08-ext-recheck-evidence-codex-2026-10-01/source-before.sha256) и
[source-after](B08-ext-recheck-evidence-codex-2026-10-01/source-after.sha256)
совпадают; финальный SHA check — exit 0.

## Закрытие замечаний

`EXT-01 | P2 | resolved (independent live recheck) | conformance/b08ext/concurrency_test.go:128@24ce6f3f, api_test.go:256@10ad79e6 | полный Update дополнительно меняет sidecar d→e | ожидалось scope FAIL → фактически FAIL: Update changed more than app.image | К1/I05/B08 | overlays/sidecar.json; sidecar.txt | исправление принято`

Ожидание теперь строится из копии наблюдения **до гонки** с заменой только
`app.image`. Сравниваются весь spec и protected metadata без RV. Равенство
GET записи победителя и продвижение RV проверяются отдельно. Ответ победителя
и Update body не поставляют sidecar/env/replicas/labels в ожидаемый scope.
ConcurrentCreate также сравнивает весь protected с ответом победившего POST.
Минимальный sidecar-мутант меняет только `updateBody`, сохраняет весь oracle
и падает на первом live-раунде: [лог](B08-ext-recheck-evidence-codex-2026-10-01/sidecar.txt).

`EXT-02 | P3 | resolved (source + independent live wire control) | conformance/b08ext/api_test.go:227@10ad79e6, create_test.go:28@59c37900 | точный исходный К13 A повторён после замены A на B | ожидалось те же bytes, 422, B без изменений → фактически подтверждено | exact request B08/К13 | overlays/wire-audit.json; wire-audit.txt; wire-match.txt | исправление принято`

`createK13` сериализует полный JSON Patch до первого I/O и возвращает именно
этот `json.RawMessage`. Он содержит тесты UID, RV и всей собственной записи
managedFields, замену Update→Apply и условное снятие владения replicas.
Первый успех проверяет Apply, отсутствие собственного владения replicas и
неизменность spec. Поздний отказ проверяет protected B, включая RV, и отдельно
полные managedFields B.

Дополнительный overlay только печатает SHA-256 и длину `data` внутри `send`
после сериализации, непосредственно перед сборкой HTTP request. В live-трассе
три JSON Patch: первый К13 A, первый К13 B, поздний К13 A. Первый и третий имеют
одинаковые SHA-256 `afcd9d696b34c21669525d19faa4bcc409ed00c5469ed1d186040112a64aa3d6`
и длину 1358 bytes; автоматическое сравнение — exit 0.
Поздний запрос получил 422, сохранность B прошла исходный oracle:
[wire log](B08-ext-recheck-evidence-codex-2026-10-01/wire-audit.txt),
[сравнение](B08-ext-recheck-evidence-codex-2026-10-01/wire-match.txt).

## Наблюдённые проверки

Одноразовый стенд: kube-apiserver/kubectl **v1.37.0**, etcd **3.7.0**, без
controllers/scheduler; admission defaults minus ServiceAccount,
authorization AlwaysAllow. [Manifest](B08-ext-recheck-evidence-codex-2026-10-01/manifest.txt)
содержит binary hashes, argv и UID kube-system. Go
`go1.26.8-X:nodwarf5 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
Live использовал явные loopback endpoint/disposable opt-ins и разрешённую
эскалацию для sockets. Fixtures и mutants выполнялись без правок файлов Claude.

| Проверка | Exit / наблюдение |
|---|---|
| `APRIME_B08_RACE_ROUNDS=200 go test -race -buildvcs=false -tags b08 -count=1 -v ./conformance/b08ext` | 0; четыре top-level PASS, оба delete subcases; Create winners `[95 105]`, Update `[99 101]` |
| Sidecar-мутант, два раунда задано | 1; первый раунд: `Update changed more than app.image` |
| Update без UID/RV | 1; `two requests succeeded: 0 and 1` |
| Namespace без PSA enforce | 1; bad Pod HTTP 201 вместо 403 |
| Поздний Create через SSA Apply | 1; late Create A HTTP 200 вместо 409 AlreadyExists |
| Wire-audit late migration, сравнение первого/третьего body | 0 / 0; одинаковые SHA-256 и длина, late 422, B сохранён |
| `go build ./...` | 0 |
| `go vet ./...`; `go vet -tags b08 ./conformance/...` | 0 / 0 |
| `go test -buildvcs=false -count=1 ./...` | 0 |
| `gofmt -l .`; `git diff --check` перед правками own docs | 0 / 0; вывод пуст |
| `down --purge`, проверка четырёх LISTEN ports | 0 / 0; три owned процесса остановлены, порты свободны |

Падения мутантов вызваны указанными проверками поведения, не ошибками сборки
или race detector. Обычный набор без тега не запускает B08. Все live logs,
exit codes и overlay sources/maps сохранены в
[новом evidence](B08-ext-recheck-evidence-codex-2026-10-01/README.md);
старые review artifacts не перезаписывались. Токены, ключи и kubeconfig в
evidence не копировались.

## Границы и следующий владелец

Приняты исправления тестового пакета на перечисленных хэшах. Это наблюдения
bare v1.37.0 и 200 образцов гонки каждого типа; распределение победителей
само по себе не доказывает overlap или все серверные interleavings.
**B08 и B3 остаются открытыми.** Kind/controllers, webhooks, другие версии,
B09, Witness/DSSE и SQL hold/dispatch этим прогоном не проверены.
Q3/PSA allowlist и синхронизация контракта остаются следующим решением
владельца контракта; контракт и production-код в этом review не менялись.

Предыдущие исправления/evidence и задания уже сохранены в `457fb38` и
`25ed364` до этой перепроверки. Own acceptance docs и новое evidence можно
коммитить отдельно. Во время работы владелец сохранил результаты Copilot,
их ревью и правки START-HERE отдельным commit `1afc055`; независимая проверка
этого среза не входит в текущую перепроверку B08-ext.
