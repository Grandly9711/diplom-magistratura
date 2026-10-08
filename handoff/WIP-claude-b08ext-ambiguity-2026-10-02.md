# WIP: незавершённые правки `conformance/b08ext` (Claude), остановлены

Дата: 02.10.2026. Автор и владелец: Claude. База `4f0bf70`, рабочее дерево.

**09.10.2026: сдано на ревью — [отчёт](B08-AMBIGUITY-claude-2026-10-09.md).** Ниже — история WIP.

Статус на 02.10: **WIP / не сдано на ревью / не принято**. Работа остановлена до нового разрешения пользователя.

**08.10.2026, решение владельца:** довести срез до сдачи (§«Что нужно для сдачи») после повторного ревью admission у Codex. До этого код не меняется. Код закоммичен в `96008ad` как замороженный WIP. Логи добавлены через `git add -f`.

**Исправление 08.10.2026 ([AL-03](RECHECK-codex-b08-admission-al01-al02-2026-10-08.md), принято).** Прежняя причина совместного коммита была неверной: `admission_test.go` **не** вызывает `generation()`. Вызовы есть только в самом `ambiguity_test.go`. Я вывел зависимость из `grep -cw generation`, который нашёл это слово в комментарии и в строке формата (`admission_test.go:480, :512`), и не проверил сборку. Проверка: копия `HEAD` без `ambiguity_test.go` и с `api_test.go`/`concurrency_test.go` из `4f0bf70`, `go vet -tags b08 ./conformance/b08ext` → exit 0. Codex независимо получил тот же результат (`without-ambiguity.txt`). Сообщения коммитов `96008ad` и `21fbfee` содержат прежнее объяснение; история не переписывается. Технической необходимости совместного коммита не было; решение владельца довести WIP до сдачи остаётся в силе.

## Почему остановлено

Я начал этот срез после `4f0bf70`, не прочитав [задание Codex](TASK-claude-b08-admission-scope-2026-10-02.md). В задании сказано, что пользователь пока запретил писать код. Как только я его прочитал:

- код больше не менялся;
- фоновый прогон остановлен;
- оба своих стенда сняты через `down --purge`: kind `aprime-b08k-72e19f903de1` и голый apiserver. Кластеров kind нет, порты 18001/18002/23791/23792/26443 свободны.

Правки не откатывались, чтобы владелец решил их судьбу.

## Scope правок

Цель — непокрытые wire-пункты списка gate B08 (ADR-проект Codex, строка о «позднем отказе/timeout самого B»), а также гонка Create/Delete и больше двух отправителей. Guard/PEP, hold, B09 и SQL не затрагиваются.

| Файл | Изменение |
|---|---|
| `conformance/b08ext/ambiguity_test.go` (новый) | `TestTimedOutUpdateThenLateA`: Update B с server `?timeout=1ms..20ms`, через 1 с поздний A на тех же UID/RV. Oracle: generation ровно +1 и итог — полное состояние B или A. Ответ B — 200, 504 `Timeout` или нетипизированный 500 от proxy. `TestConcurrentCreateDelete`: Delete по UID и POST того же имени одним барьером. `TestWideConcurrentCreate`, `TestWideConcurrentK13Update`: 4 отправителя. `controllerScope` убирает из сравнения только аннотацию `deployment.kubernetes.io/revision` (её пишет Deployment controller) |
| `conformance/b08ext/concurrency_test.go` | `race` выражен через новый `raceRequests` (разные методы в одном барьере); сообщение `winner` для N запросов. Поведение существующих тестов не меняется |
| `conformance/b08ext/api_test.go` | `send`: для ответа не в JSON возвращает код и тело вместе с ошибкой, в ошибке до 200 байт тела. Прочие вызовы по-прежнему падают по `err` |

SHA-256 текущей редакции: [`source-current.sha256`](B08-ambiguity-wip-evidence-claude-2026-10-02/source-current.sha256). `gofmt` и `go vet -tags b08 ./conformance/...` — exit 0 на последней редакции. `go test ./...` после последних правок не запускался.

## Наблюдения (не приёмочное evidence)

Логи лежат в [`B08-ambiguity-wip-evidence-claude-2026-10-02/`](B08-ambiguity-wip-evidence-claude-2026-10-02/). Kind v0.33.0, node v1.37.0, controllers.

- **`kind-race200.log`.** Всё, кроме timeout-пробы, 200 раундов с `-race`, exit 0, на **предпоследней** редакции (до правки `send` и классификации 500). Create/Delete: 148 раз «Create 409, затем Delete», 52 раза «Delete, затем Create 201». Ни разу Create не перезаписал старый UID, и Delete не удалил новую инкарнацию. Ширина 4: один победитель, все остальные получили 409.
- **Timeout на kind, ручные прогоны по 30–60 раундов, exit 0.** Класс «B 504, но применён, A 409» встретился 6/30, 12/60 и 13/60 раз: **504 от apiserver не означает NO_EFFECT**, запись дописывается после ответа. В каждом раунде было ровно одно изменение spec.
- **`kind-timeout60.log`.** Exit 1 на ранней редакции. B получил от `kubectl proxy` нетипизированный 500 `stream error … INTERNAL_ERROR; received from peer` (сброс HTTP/2-потока на deadline). Это третья форма неопределённого ответа; после этого добавлена его классификация.
- **`kind-timeout200.log`.** Прогон на финальной редакции **прерван** на раунде 8 при остановке, итог не получен.
- Голый стенд на новых пробах не прогонялся, этот прогон тоже прерван.
- **`mutants-not-run/`.** Три подготовленных overlay-мутанта: поздний A без UID/RV, Create через SSA Apply, широкий Update без RV. **Не запускались.**

## Прогоны 09.10.2026 (раннер `run-ambiguity.py`)

Evidence: [`B08-ambiguity-evidence-claude-2026-10-08/`](B08-ambiguity-evidence-claude-2026-10-08/). У kind-прогонов 1–9 и голых 1–4 есть отдельные каталоги с суффиксом причины, у прогонов 8 и 9 ещё `NOTE.md`.

- **kind 9** упал на старом oracle `TestConcurrentCreate`: Deployment controller пишет в объект между ответом Create и GET. Та же гонка была в `TestWideConcurrentCreate` и `TestConcurrentK13Update`. Исправлено хелпером `writtenDiff` (`controllers_test.go`): без контроллеров равенство строгое, resourceVersion включительно; с контроллерами не сравниваются только resourceVersion и аннотация ревизии, а все чужие записи managedFields должны принадлежать `kube-controller-manager`. Подробности в `kind-run9-create-oracle/NOTE.md`.
- **kind 10** (`kind/`) на исправленной редакции: runner exit 0, 19 тестов + 2 подтеста PASS с `-race`, по 200 раундов. Мутанты m1, m2, m3 убиты по ожидаемой причине. Timeout-проба: `B 200, A 409` — 95; `B 504 but applied, A 409` — 27; `B 504 not applied, A 200` — 77; `B untyped 500 but applied, A 409` — 1. Сна хоста нет, стенд снят, `MemAvailable` не ниже 4,5 GiB.
- **bare** (`bare/`), та же редакция (хэши совпадают с kind 10): runner exit 0, 12 PASS, 3 SKIP (пробы контроллеров).
- **Гейт** (`gate.txt`): build, vet, `vet -tags b08`, gofmt — exit 0. `go test ./...` и `-race`: зелёные все пакеты, кроме чужого неотслеживаемого WIP Codex `internal/aprime/application`. По его [checkpoint](PAUSED-codex-attempt-query-2026-10-08.md) gate snapshot-validation в `ReadAttempt` ещё не подключён, и тесты foreign snapshot и accepted-context должны падать; так и есть. Его не трогал.

Не покрыто: на kind ветка `writtenDiff` для чужого писателя ни разу не срабатывала, мутанта для неё нет. Типизированный 500 etcd timeout на живом стенде не встретился.

## Что нужно для сдачи (только после разрешения)

1. 200 раундов timeout-пробы на kind и полный пакет на голом стенде.
2. Три мутанта.
3. `go test ./...`, отчёт и независимое ревью Codex.

Альтернатива — откатить правки. Решение за пользователем. Вывод для B09 (timeout и нетипизированный 5xx через proxy → UNKNOWN, не NO_EFFECT) пока остаётся наблюдением; в контракт он не вносился.
