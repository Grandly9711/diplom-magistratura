# B08 ambiguity: timeout B и поздний A, Create/Delete, ширина 4 (Claude), сдача на ревью

Дата: 09.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`.
База: `4acfcd2` и рабочее дерево, не закоммичено. Ambiguity WIP заморожен в `96008ad` и до 09.10 не проходил ревью, поэтому база дифа — `4f0bf70`, кроме `admission_test.go`, для которого база — принятая ревизия `a9dedb46…`.
Основание: [WIP 02.10](WIP-claude-b08ext-ambiguity-2026-10-02.md), §«Что нужно для сдачи», и решение владельца 08.10 довести срез до сдачи; [ревью Codex ET-01/ET-02](REVIEW-codex-b08-etcd-timeout-proposal-2026-10-08.md).

**Ред. 2.1 (09.10):** по [перепроверке Codex](RECHECK-codex-b08-ambiguity-wd01-2026-10-09.md) — код рекомендован к приёмке; уточнены только формулировки: граница офлайн-проверки typed-500 (AD-02), знаменатели перепланирований, admission-повтор без `-race`. Код и evidence не менялись.

**Ред. 2 (09.10):** [ревью Codex](REVIEW-codex-b08-ambiguity-and-written-diff-2026-10-09.md) нашло WD-01 и AD-01, [задание](TASK-claude-b08-written-diff-and-report-2026-10-09.md) перечислило неточности отчёта. Всё исправлено, подробности в [ответе](REVIEW-RESPONSE-claude-b08-ambiguity-2026-10-09.md). Кроме того, `controllerScope` перенесён в `controllers_test.go`: без этого пакет не собирался без `ambiguity_test.go` (проверка AL-03 в раннере Codex). Все прогоны повторены на новой редакции, прежние сохранены.

**Статус: TESTED на kind v0.33.0 / Kubernetes v1.37.0 (один узел, контроллеры kind по умолчанию) и на голом стенде etcd 3.7.0 + kube-apiserver v1.37.0 (без контроллеров), только для этих двух профилей.**

Codex рекомендовал код ред. 2 к приёмке как ограниченный wire-test срез на перечисленных хэшах; решение о коммите — за владельцем. B08 и B3 остаются открытыми. B09 не утверждается: «504 и нетипизированный 500 через proxy → UNKNOWN, а не NO_EFFECT» — наблюдение, в контракт оно не вносилось. Guard, PEP, hold и SQL не затрагиваются. Общий гейт репозитория красный из-за чужого незавершённого среза (см. «Гейт»), этот отчёт его не закрывает.

## Что на ревью

| Путь | База | SHA-256 | Что |
|---|---|---|---|
| `conformance/b08ext/ambiguity_test.go` | новый | `5d43f192…6672` | весь файл: `TestTimedOutUpdateThenLateA`, `TestEtcdTimeoutPredicate` (офлайн), `TestConcurrentCreateDelete`, `TestWideConcurrentCreate`, `TestWideConcurrentK13Update`; `isEtcdTimeout` |
| `conformance/b08ext/api_test.go` | `4f0bf70` | `ed38d3e1…bab` | `send` отдаёт код и тело вместе с ошибкой для не-JSON ответа; `decodeResponse`; **`createK13` перепланирует миграцию** (R1) |
| `conformance/b08ext/concurrency_test.go` | `4f0bf70` | `54574317…94cf5` | `race` через `raceRequests`; сообщение `winner` для N; oracle `TestConcurrentCreate` и `TestConcurrentK13Update` через `writtenDiff` и `controllerScope` (R3) |
| `conformance/b08ext/controllers_test.go` | `4f0bf70` | `1e1038af…b47b4d` | `controllerScope` (перенесён, R3) и `writtenDiff` (R3) |
| `conformance/b08ext/controller_oracle_test.go` | новый | `3712d1ff…c058` | офлайн `TestWrittenDiffOracle`, `TestControllerScopeRevision` и две записанные фикстуры (R3) |
| `conformance/b08ext/admission_test.go` | `a9dedb46…` (принят) | `526e53d7…131f` | **A-01: миграция строится по `settled`-объекту** (R2) |
| [`B08-ambiguity-evidence-claude-2026-10-09/`](B08-ambiguity-evidence-claude-2026-10-09/) | — | — | прогоны ред. 2, мутанты, гейт, diff к ревизии Codex |
| [`B08-ambiguity-evidence-claude-2026-10-08/`](B08-ambiguity-evidence-claude-2026-10-08/) | — | — | раннер и прогоны до ред. 2 |

Не менялись: `create_test.go`, `psa_test.go`, `doc.go`, оба скрипта стендов, `go.mod`, контракт, ADR, START-HERE. Хэши всех файлов пакета: [`source.sha256`](B08-ambiguity-evidence-claude-2026-10-09/source.sha256); те же хэши записаны в `result.json` обоих прогонов до и после. Diff к ревизии, проверенной Codex: [`wd01-fix.diff`](B08-ambiguity-evidence-claude-2026-10-09/wd01-fix.diff).

Обычный `go test ./...` пробы не запускает: файлы под build tag `b08`. С тегом и без `APRIME_B08_ENDPOINT` четыре офлайн-теста проходят, а живые дают SKIP; SKIP не является свидетельством.

## Что прошу проверить в первую очередь

**R1. `createK13` перепланирует K13-миграцию (`api_test.go`).** До ревью Codex 09.10 это нигде не было описано. Хелпер общий: им пользуются и принятые admission-пробы (A-02, A-03, A-06, A-09), и `create_test.go`, `controllers_test.go`.

На kind Deployment controller пишет status сразу после Create. Тогда `test` по resourceVersion в JSON Patch миграции устаревает, и сервер отвечает 422 `Invalid` с `details: {}` и без causes. Новая логика:

- принимается только такой ответ: 422, reason `Invalid`, ни одной cause; любой другой ответ — Fatal;
- после отказа свежий GET должен показать ту же собственную запись managedFields, тот же spec и тот же UID, иначе Fatal «refused K13 migration wrote»;
- миграция строится заново через `k13Migration` от свежего чтения, не более `k13Replans = 10` раз, то есть не более 11 запросов миграции;
- принятая миграция проверяется полным критерием `checkMigration`, возвращаются байты именно принятой миграции;
- в лог пишутся число перепланирований и чужие записи managedFields.

Это подготовка фикстуры в тесте, а не разрешение на повтор после неопределённой отправки в A′. 422 `Invalid` без causes сам по себе не доказывает причину отказа: код проверяет, что отказ ничего не записал, и пробует новый план ограниченное число раз.

Предел был 3. По сохранённым логам 08.10 ([`replan-depth.txt`](B08-ambiguity-evidence-claude-2026-10-09/replan-depth.txt)) ровно 3 перепланирования понадобились в 10 из 21 вызова **с перепланированием** (kind 2) и в 9 из 15 таких вызовов (kind 4); знаменатель — не все вызовы `createK13`, и комментарий к `k13Replans` использует те же знаменатели. Оба прогона на прежних редакциях. Это обоснование предела, а не приёмочное измерение. В kind ред. 2 — 2 вызова, с 2 и 3 перепланированиями; на голом стенде — ни одного.

**R2. A-01 после принятия (`admission_test.go:573`).** В kind 6 в control-namespace A-01 миграция, построенная из ответа Create, получила 422: контроллер успел записать status. Теперь миграция строится по `api.settled`, как уже было в A-11, а снимок перед миграцией пишется в лог через `raw`. Критерий `checkMigration` тот же, но сравнивает с `settled`-снимком, а не с ответом Create. Admission-мутанты перезапущены на новых хэшах раннером Codex: все восемь убиты, база зелёная (подробности в «Результатах»).

**R3. `controllerScope` и `writtenDiff` (`controllers_test.go`).** В kind 9 `TestConcurrentCreate` упал на раунде 2 из 200: `object differs from the winning Create (spec, UID or RV)`. Oracle сравнивал ответ Create с немедленным GET через `protected`, включая resourceVersion и аннотации. Какое поле разошлось, тест не печатал, поэтому причина — объяснение, а не доказанный факт: между Create и GET записал Deployment controller (его записи `kube-controller-manager/Update/status` сразу после Create видны в том же прогоне). Та же гонка была в `TestWideConcurrentCreate` и `TestConcurrentK13Update`.

Первое исправление (ред. 1) само содержало ошибку WD-01, найденную Codex: если контроллер добавил аннотацию ревизии к объекту без аннотаций, после её удаления сравнивались `nil` и `{}`, и допустимый переход отвергался. На двух записанных снимках kind 10 это воспроизведено; живой kind 10 был зелёным, потому что такой переход не попал между Create и GET.

Сейчас:

- `controllerScope` без `APRIME_B08_CONTROLLERS=true` возвращает `scope` без изменений, то есть на голом стенде все четыре вызова строгие (раньше аннотация ревизии отбрасывалась и там);
- с контроллерами он отбрасывает только `deployment.kubernetes.io/revision`, а пустой остаток считает отсутствующими аннотациями, с обеих сторон;
- `writtenDiff` без контроллеров — строгое равенство `protected`, resourceVersion включительно; с контроллерами — равны `controllerScope` и собственная запись managedFields, а каждая прочая запись принадлежит `kube-controller-manager`; при расхождении печатаются обе стороны;
- `TestConcurrentK13Update` сравнивает охват через `controllerScope`. Нормализация сделана в `controllerScope`, а не только в `writtenDiff`: там `observed` — ответ `createK13`, и та же пара `nil` / `{}` возможна.

Проверка: офлайн `TestWrittenDiffOracle` (17 случаев) и `TestControllerScopeRevision` (2) на записанных снимках, шесть офлайн-мутантов o0–o5 убиты, включая откат к ревизии Codex и удаление проверки чужого manager ([`oracle-mutants.txt`](B08-ambiguity-evidence-claude-2026-10-09/oracle-mutants.txt)). **Ветка «чужой manager» проверена только офлайн и мутантом; живой чужой записи не наблюдалось.** Имя manager — метка, которую записывает сервер, а не аутентифицированный автор; эта проверка не заменяет audit/provenance.

**R4. ET-01/ET-02.** Сделано по пунктам рекомендации Codex, его повторная проверка подтвердила закрытие в пределах wire-классификатора:

1. `isEtcdTimeout`: HTTP 500 без ошибки декодирования, `kind=Status`, `apiVersion=v1`, `status=Failure`, body `code` — `json.Number` `"500"`, `reason` отсутствует или равен строке `""`, `message` точно `etcdserver: request timed out`. `statusReason` для reason не используется (ET-02).
2. Предикат добавлен только в список допустимых неопределённых ответов B; дальше тот же путь: поздний A на тех же UID/RV, полный ожидаемый охват, generation +1. Вторая B не отправляется.
3. Отдельный класс `B typed 500 etcd timeout`, `t.Logf` с raw body, обновлены Fatal и NOTE.
4. `TestEtcdTimeoutPredicate`: 18 случаев через тот же `decodeResponse`, что у `send`, — 2 принимаются, 16 отвергаются. Восемь офлайн-мутантов предиката p1–p8 убиты на `5d43f192…` ([`predicate-mutants.txt`](B08-ambiguity-evidence-claude-2026-10-09/predicate-mutants.txt)).
5. Мутанты засчитываются только вместе с зелёной базой на тех же исходниках.

На живых стендах типизированный 500 не встречался ни в одном принятом прогоне. Офлайн проверены только декодирование и предикат `isEtcdTimeout` (`TestEtcdTimeoutPredicate`, мутанты p1–p8). Полный сценарий B/A с таким ответом — поздний A, GET, проверка охвата и generation — не исполнялся ни живьём, ни офлайн; этот путь есть в коде, но не проверен (AD-02).

## Как устроены пробы

У каждой пробы свой namespace, объекты удаляются по UID precondition. Тело Update — полный шаблон без replicas, с наблюдёнными UID/RV как server preconditions (контракт §1, шаг 3). Конкурентные запросы: тела запросов **собраны** до барьера, горутины ждут одного `close(start)`, а `json.Marshal` выполняется в каждом `send` уже после release (AD-01). Барьер и распределение победителей не доказывают, что запросы перекрывались на сервере, и не покрывают все interleavings.

| Проба | Раундов | Что делает | Oracle |
|---|---|---|---|
| `TestTimedOutUpdateThenLateA` | 200 | K13 Create+миграция, `settled`; B и A заморожены на одних UID/RV. B отправляется с `?timeout=` 1, 2, 5, 10 или 20 мс по кругу, через 1 с отправляется A | B: 200, 504 `Timeout`, типизированный 500 etcd или нетипизированный 500 proxy, иначе Fatal. A: 200 или 409 Conflict без causes. B 200 и A 200 вместе — Fatal. Итог: `controllerScope` равен полному намерению победителя, generation ровно +1 |
| `TestConcurrentCreateDelete` | 200 | Delete с UID precondition старой инкарнации и POST того же имени одним барьером | Delete 200/202 всегда. Create 201 → новый UID ≠ старого, GET показывает новую инкарнацию с образом B. Create 409 `AlreadyExists` → имя после Delete отсутствует (404). Иначе Fatal |
| `TestWideConcurrentCreate` | 200 | 4 POST одного имени с разными образами | один 201, три 409 `AlreadyExists`, `writtenDiff` пуст |
| `TestWideConcurrentK13Update` | 200 | 4 Update на одних UID/RV после `settled` | один 200, три 409 Conflict без causes, охват — только `app.image` победителя, generation +1 |
| `TestConcurrentCreate`, `TestConcurrentK13Update` | 200 | прежние пробы на двух отправителях | как раньше, плюс R3 |
| `TestEtcdTimeoutPredicate`, `TestWrittenDiffOracle`, `TestControllerScopeRevision` | офлайн | см. R3, R4 | — |

Остальные тесты пакета (admission, PSA, контроллеры, Create через удаление) выполняются по одному разу и здесь не менялись, кроме R1 и R2.

## Раннер

[`run-ambiguity.py`](B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py), SHA-256 `caab4157…f828`, записан в `result.json`. Для каждого прогона он:

- поднимает новый стенд, kind или голый, и всегда снимает его через `down --purge`;
- гонит весь пакет с `-race`, `APRIME_B08_RACE_ROUNDS=200`; на голом стенде с `-skip '^TestAdmission'` — шесть admission-тестов там исключены командой и не запускаются;
- на kind после базы запускает три мутанта через `go test -overlay`, по 30 раундов, без `-race`;
- сравнивает хэши исходников до и после;
- сравнивает wall-clock и monotonic время каждого шага и всего прогона: расхождение больше 60 с означает сон хоста, и прогон не принимается;
- при таймауте шага убивает группу процессов и сохраняет частичный лог; пишет память в `memory.tsv` раз в 15 с.

Мутант засчитывается, только если пакет собрался, тест упал и в выводе есть ожидаемая семантическая диагностика. Прогон принят, только если всё это выполнено и exit 0.

## Результаты ред. 2

Принятые прогоны на одних и тех же исходниках: [`kind/`](B08-ambiguity-evidence-claude-2026-10-09/kind/) и [`bare/`](B08-ambiguity-evidence-claude-2026-10-09/bare/). Go 1.27.1.

| | kind ред. 2 | bare ред. 2 |
|---|---|---|
| Старт (UTC) | 08.10 22:06:40, кластер `aprime-b08k-13a724920a9b` | 08.10 22:23:40 |
| Стенд | node `kindest/node:v1.37.0@sha256:a1ed56cf…`, kind v0.33.0, kubectl v1.37.0 | etcd 3.7.0, kube-apiserver v1.37.0, AlwaysAllow, admission по умолчанию без ServiceAccount |
| База | exit 0: 21 тест верхнего уровня PASS (17 живых и 4 офлайн) и 21 подтест (2 живых и 19 офлайн), 0 FAIL, 0 SKIP | exit 0: 12 тестов верхнего уровня PASS (8 живых и 4 офлайн) и 21 подтест (2 живых и 19 офлайн), 3 SKIP (пробы контроллеров); **6 admission-тестов исключены `-skip`**, это не полный пакет |
| Время | 1019 с, сна нет | 221 с, сна нет |
| `down --purge`, каталог стенда | exit 0, удалён | exit 0, удалён |
| Min `MemAvailable` / своп | 3,44 GiB / занято не более 3 МБ | 4,50 GiB / занято не более 3 МБ |

**Timeout-проба, 200 раундов** (класс = ответ B и A; «применён» = итог оказался состоянием B):

| Класс | kind ред. 2 | bare ред. 2 |
|---|---|---|
| B 200, A 409 | 89 | 130 |
| B 504, но применён, A 409 | 30 | 19 |
| B 504 не применён, A 200 | 80 | 44 |
| B нетипизированный 500, но применён, A 409 | 1 | 7 |
| B типизированный 500 etcd | 0 | 0 |

Ни в одном раунде B и A не применились оба, и spec каждый раз менялся ровно один раз.

**Остальные циклические пробы, 200 раундов:**

| Проба | kind ред. 2 | bare ред. 2 |
|---|---|---|
| Create/Delete: «Create AlreadyExists, затем Delete» / «Delete, затем Create» | 154 / 46 | 96 / 104 |
| Create ×4, победители по индексу | 53 52 47 48 | 56 52 49 43 |
| K13 Update ×4 | 48 59 44 49 | 59 53 40 48 |
| Create ×2 | 89 111 | 95 105 |
| K13 Update ×2 | 100 100 | 98 102 |

**Мутанты m1–m3 на kind ред. 2**, только kind, без `-race`, не более 30 раундов; все exit 1 по ожидаемой причине и раньше предела:

| Мутант | Изменение | Фактическая диагностика |
|---|---|---|
| m1-late-a-unconditional | у позднего A удалены `uid` и `resourceVersion` | раунд 2: `B and late A both succeeded on one UID/RV` |
| m2-create-as-apply | Create через SSA Apply вместо POST | раунд 0: `Create HTTP 409 reason "Conflict"` с cause `FieldManagerConflict`, `want 201 or 409 AlreadyExists` |
| m3-wide-update-no-rv | Update ×4 без `resourceVersion` | `two requests succeeded: 0 and 1` |

**Офлайн-мутанты.** o0–o5 (R3) и p1–p8 (R4): все убиты на текущих хэшах, базы зелёные, исходники не изменились.

**Admission-мутанты** (раннер Codex `run-recheck.py`, [`admission-recheck/`](B08-ambiguity-evidence-claude-2026-10-09/admission-recheck/)): 08.10 22:27–22:31 UTC, свой стенд kind `aprime-b08k-6e8c6b0531a5`, без `-race`, `accepted_checks: true`. Офлайн-предикат — exit 0; сборка пакета без `ambiguity_test.go` — exit 0; живая база шести admission-тестов — exit 0; контрпример AL-01 убит на `FAIL wrong reason … HTTP 400 reason="BadRequest"`, контрпример AL-02 — на `K13 migration left replicas ownership with the executor`; шесть авторских мутантов убиты по ожидаемой причине; стенд снят, исходники до и после те же, что в `source.sha256`.

**Гейт репозитория** ([`gate.txt`](B08-ambiguity-evidence-claude-2026-10-09/gate.txt)): `go build ./...`, `go vet ./...`, `go vet -tags b08 ./...`, `gofmt -l .` — exit 0. `go test -tags b08 -race ./conformance/b08ext` без endpoint — ok (офлайн-тесты). `go test ./...` и `go test -race ./...` — **exit 1**: падает только `internal/aprime/application`, 12 остальных пакетов ok. Это неотслеживаемый WIP Codex: по его [checkpoint](PAUSED-codex-attempt-query-2026-10-08.md) gate в `ReadAttempt` не подключён, и тесты foreign snapshot, accepted-context и detached observation должны падать. Этот срез его не исправляет и не исключает из гейта; общий гейт остаётся красным до завершения того среза.

## Непринятые и заменённые прогоны

Все каталоги сохранены.

| Каталог | Почему не принят |
|---|---|
| `…-10-08/kind-run1-failed` … `kind-run4-limit3`, `bare-run1-limit3` | ранние редакции `ambiguity_test.go`/`api_test.go` (хэши в их `result.json`); run 3 прерван; в runs 2 и 4 — exit 0, но на старой редакции, с пределом перепланирований 3 |
| `…-10-08/bare-run2-wrong-bindir` | стенд не поднялся: каталог инструментов kind вместо envtest (`missing executable …/etcd`) |
| `…-10-08/kind-run5-etcd-timeout` | раунд 102: типизированный 500 etcd timeout → ET-01 |
| `…-10-08/kind-run6-a01-race` | A-01 в control-namespace: 422 на миграции → R2 |
| `…-10-08/bare-run3-pre-a01-fix`, `bare-run4-pre-writtendiff` | exit 0, но на редакциях до R2 и R3 |
| `…-10-08/kind-run7-host-slept` | сон хоста: wall 2814 с против monotonic 423 с на шаге baseline |
| `…-10-08/kind-run8-stand-stalled` | на раунде 126 стенд перестал отвечать, затем упала WSL; `result.json` нет, см. `NOTE.md` |
| `…-10-08/kind-run9-create-oracle` | `TestConcurrentCreate`, причина не доказана → R3, см. `NOTE.md` |
| `…-10-08/kind`, `…-10-08/bare` | exit 0, приняты в ред. 1; заменены из-за WD-01 |
| `…-10-09/kind-run11-before-move`, `…-10-09/bare-before-move` | exit 0 на `de879e59…` (исправление WD-01 до переноса `controllerScope`); заменены, так как перенос изменил хэши |
| `…-10-09/admission-recheck-run1-dependency` | раннер Codex остановился на проверке «сборка без `ambiguity_test.go`»; живая часть не запускалась; причина устранена переносом |

## Наблюдения для B09 (не утверждения)

- Ответ 504 `Timeout` от apiserver не означает NO_EFFECT: в ред. 2 запись применилась после 504 в 30 из 200 раундов на kind и в 19 из 200 на голом стенде (в ред. 1 — 27 и 19). Это видно напрямую: поздний A получил 409.
- Нетипизированный 500 от `kubectl proxy` (сброс HTTP/2-потока на deadline) тоже бывает с применённой записью: 1 из 200 раундов на kind и 7 из 200 на голом стенде.
- Мутант m1 (поздний A без UID/RV) в `…-10-09/kind-run11-before-move` погиб на `generation 1 -> 3`: B получил неопределённый ответ и всё же применился, а A без preconditions применился поверх. Это прямой пример двойного применения при повторной отправке без UID/RV после UNKNOWN. В kind ред. 2 m1 погиб на «B и поздний A оба успешны».
- Пауза 1 с и успешный GET здесь только способ наблюдения, а не доказательство завершения или остановки B. Выборка подтверждает существование этих неопределённых ответов и взаимное исключение конкретных изменяющих Update на UID/RV, но не доказывает все interleavings и отсутствие любых поздних запросов.

## Не покрыто и ограничения

- Один узел, два профиля, одна версия Kubernetes. На другие версии, на HA apiserver и на другие proxy выводы не переносятся.
- Типизированный 500 etcd timeout на живом стенде в принятых прогонах не встретился. Офлайн проверен только предикат `isEtcdTimeout`; полный сценарий B/A с этим ответом не исполнялся (AD-02).
- Ветка «чужой manager» в `writtenDiff` проверена офлайн и мутантом, живой чужой записи не было.
- Мутанты m1–m3 только на kind, 30 раундов, без `-race`. m1 убивается, только если в выборке есть раунд, где B применён.
- Мутант m2 ловит подмену POST на Apply по иному ответу (409 `Conflict` с cause `FieldManagerConflict`), а не по доказанной перезаписи старого UID.
- Общий гейт репозитория красный (см. «Гейт»).

## Как воспроизвести

Из корня репозитория, каждый раз в новый каталог вывода:

```bash
O=handoff/B08-ambiguity-evidence-claude-2026-10-08
E=handoff/B08-ambiguity-evidence-claude-2026-10-09
python3 -I $O/run-ambiguity.py --stand kind --bin-dir ~/.local/aprime-b08-bin --output /path/new-kind
python3 -I $O/run-ambiguity.py --stand bare --bin-dir ~/.local/aprime-b08-envtest/k8s/1.37.0-linux-amd64 --output /path/new-bare
python3 -I handoff/RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/run-recheck.py --output /path/new-admission
python3 -I $E/oracle-mutants.py
python3 -I $O/predicate-mutants.py
python3 -I $E/replan-depth.py $O/kind-run2-unattributed/baseline.txt $O/kind-run4-limit3/baseline.txt
```

kind-прогон занимает около 17 минут, голый около 4. В WSL с лимитом 7,4 GiB запускать без IDE, отвязанно от сессии (`setsid nohup`); так запущены прогоны ред. 2 ([`run-all.sh`](B08-ambiguity-evidence-claude-2026-10-09/run-all.sh)).

## Следующий шаг

Codex перепроверил ред. 2 и рекомендовал код к приёмке ([RECHECK](RECHECK-codex-b08-ambiguity-wd01-2026-10-09.md)); AD-02 учтено в ред. 2.1. Следующий шаг — решение владельца о коммите.
