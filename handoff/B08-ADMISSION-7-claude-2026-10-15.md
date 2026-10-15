# B08 admission, срез 7: A-15 — что audit показывает о MAP и webhook (Claude), сдача на ревью

Дата: 15.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`.
База: `9129ace` и рабочее дерево, не закоммичено. Основание: [план B08 admission](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §3 («для MAP их нужно проверить live») и §8 п.4. Рекомендация Codex 14.10: «Audit MAP можно оставить следующим»; владелец 15.10: «приступай». Заявка и разведка — в [WIP](WIP-claude-b08-admission-7-2026-10-15.md).

**Статус: TESTED на kind v0.33.0 / Kubernetes v1.37.0, один узел, audit backend `log`, только для этого профиля (прогон 3; прогоны 1–2 отклонены из-за сна хоста). [Ревью Codex](REVIEW-codex-b08-admission7-2026-10-15.md) 15.10: технически принято, независимый прогон 63/0/0, мутанты 3/3; формулировки уточнены по его замечанию AUD7-01 (P3) — [diff](B08-admission-7-evidence-claude-2026-10-15/aud7-01.diff), код и oracle не менялись, кроме одного комментария.** К15…К20 срез не меняет. B08, B3 и B09 открыты; Guard, PEP, классификатор B09, профиль P\* и audit-профиль A′ не реализуются.

## Главный результат

На v1.37.0 audit **не содержит атрибуции MutatingAdmissionPolicy** на запросе, который она изменила. В событии нет аннотаций, кроме `authorization.k8s.io/*`, и нигде не встречается имя политики или её binding. Сам эффект мутации виден в `responseObject` (в пробе — маркер политики `a15-map=stripped`), но событие не связывает его с какой-либо политикой; для такой связи нужны сведения о профиле. Mutating webhook на таком же запросе оставляет документированные аннотации с атрибуцией:

- `mutation.webhook.admission.k8s.io/round_0_index_N` — имена конфигурации и webhook, `mutated:true`;
- `patch.webhook.admission.k8s.io/round_0_index_N` — сам JSON Patch, включая `remove /metadata/resourceVersion`.

| K13 SSA Update | политика A-07 (снимает RV/UID) | webhook A-13 (то же) | `control` |
|---|---|---|---|
| fresh | 200; атрибуции политики нет, эффект в `responseObject` | 200; `mutation` + `patch` с `remove` RV | 200; без admission-аннотаций |
| stale RV | **200, записано**; stale RV в `requestObject`, 200, эффект в `responseObject`, атрибуции политики нет | **200, записано**; `patch` объясняет запись | 409 по precondition; без admission-аннотаций |

Это ответы и события принятого прогона 3 ([`kind/baseline.txt`](B08-admission-7-evidence-claude-2026-10-15/kind/baseline.txt), строки `RAW … audit event`). Сервер webhook получил по одному настоящему вызову на каждый запрос своего namespace и ни одного в остальных.

**Что это значит.**

- **Audit как детектор после факта называет webhook, но не MAP.** В событии stale K13 Update под MAP нет признака, что preconditions сняла политика: видны RV из запроса, 200 и записанный объект с эффектом мутации. Что RV был устаревшим, из одного события не видно: различие RV запроса и ответа бывает и при обычном успешном обновлении, нужно прежнее состояние объекта. Мутатор без заметного маркера оставляет ещё меньше. Для webhook событие само показывает, что preconditions сняты, и кем.
- **Это граница к ADM-04 (§4 плана).** Совпадение inventory не доказывает неизменности профиля между read и write (A-08). Audit конкретного запроса эту дыру для MAP не закрывает. Остаётся audit записей самих admission-объектов; он не испытан.
- **К15 не меняется.** Профиль с любой mutating admission на Deployment в целевых namespace и так неподдерживаем. Срез уточняет, чем нарушение К15 можно обнаружить после факта: для MAP — не атрибуцией в audit этого запроса. Эффект мутации там виден, но связать его с политикой можно только по сведениям о профиле.
- **Доказательство вызова MAP (§3, факт 2)** остаётся прежним: мутация в ответе или свежем GET плюс control.

## Разведка (до кода, не evidence приёмки)

Отдельный кластер kind v0.33.0 / v1.37.0, audit backend `log` в stdout apiserver, события читаются через API логов пода, proxy на порту 18009 ([`exploration/`](B08-admission-7-evidence-claude-2026-10-15/exploration/), скрипт [`explore-audit.py`](B08-admission-7-evidence-claude-2026-10-15/exploration/explore-audit.py), вывод [`run1.txt`](B08-admission-7-evidence-claude-2026-10-15/exploration/run1.txt), события этих запросов [`run1-audit-events.jsonl`](B08-admission-7-evidence-claude-2026-10-15/exploration/run1-audit-events.jsonl)). Три уровня audit по namespace: Metadata, Request, RequestResponse. Каждый сценарий — dry-run и настоящий fresh SSA U, для снятия RV и control ещё stale RV. Все 69 запросов нашли своё событие по `Audit-Id`.

| Сценарий | Ответ | Аннотации admission в audit |
|---|---|---|
| MAP JSONPatch: маркер; без изменения объекта; снятие RV (stale записан); ApplyConfiguration | 200 | **нет** ни на одном уровне |
| webhook: маркер; пустой patch | 200 | `mutation…` с `mutated:true` / `mutated:false`; `patch…` только при изменении, с уровня Request |
| webhook: снятие RV (stale записан) | 200 | `mutation…` и `patch…` с `remove /metadata/resourceVersion` |
| MAP с reinvocation + webhook (как A-14 `safe`) | 200, оба маркера | только webhook, `round_0` |
| MAP с безусловным `remove` + webhook (как A-14 `unsafe`) | 403 | только webhook; имя политики — лишь в `responseStatus.message` |
| без мутатора, stale RV | 409 | нет |

Индекс `index_N` — позиция webhook среди всех mutating webhook кластера, а не среди сработавших: в разведке пустой webhook получил `index_1`, снимающий — `index_2`. Dry-run события пишутся так же.

## Изменённые пути

| Путь | Что |
|---|---|
| `scripts/b08-kind-stand.sh` | необязательный режим audit при точном `B08_AUDIT=1`: фиксированная audit-политика (запись Deployments от `kubernetes-admin`, RequestResponse, без `RequestReceived`, без managedFields) и конфиг kind, который монтирует её в узел и передаёт apiserver `--audit-log-path=-`; хэши обоих файлов в manifest; вывод `APRIME_B08_AUDIT=true`. Другое значение и путь стенда с символами вне `[A-Za-z0-9._/+-]` — отказ до создания кластера. Без переменной стенд прежний. [diff](B08-admission-7-evidence-claude-2026-10-15/stand.diff) |
| `scripts/test-b08-kind-stand.sh` | офлайн-проверки режима audit: конфиг передан, политика смонтирована, хэши в manifest; отказы `B08_AUDIT=yes` и небезопасного пути; без переменной `--config` нет |
| `conformance/b08ext/api_test.go` | `response.audit` — заголовок `Audit-Id` ответа (2 строки) |
| `conformance/b08ext/admission_test.go` | проба A-15; `auditEvent`, `auditEvents`, `readAudit`, `webhookTrace`, `mapTrace`; рычаги `a15AuditID`, `a15Needle`; `auditFor`; строка в шапке. Принятый код и выравнивание прежних рычагов не менялись, только добавления. [diff](B08-admission-7-evidence-claude-2026-10-15/b08ext.diff) |
| `handoff/B08-ADMISSION-SCOPE-claude-2026-10-02.md` | ред. 2.10: строка A-15 в §2, строка MAP в §3, §8 п.4. [diff](B08-admission-7-evidence-claude-2026-10-15/plan.diff) |
| [`B08-admission-7-evidence-claude-2026-10-15/`](B08-admission-7-evidence-claude-2026-10-15/) | runner, прогон, разведка, гейт, хэши |
| этот файл, [WIP](WIP-claude-b08-admission-7-2026-10-15.md) | отчёт и заявка |

## A-15

**Стенд.** Политика audit фиксирована в скрипте стенда. Это инструмент пробы, а не audit-профиль A′. События идут в stdout kube-apiserver; проба читает их через API логов пода тем же proxy, от момента чуть раньше своих запросов, и сопоставляет по `Audit-Id` ответа. Стенд не проверяет доставку: если события нет, проба выдаёт NOT EXERCISED.

**Мутаторы.** Политика A-07 (`a07Policy`) и сервер webhook A-13 (`patchingServer`) без изменений, каждый в своём namespace: снимают RV, подставляют UID из `oldObject`, пишут маркер. Третий namespace — без мутатора.

| Шаг | Oracle |
|---|---|
| активация | dry-run свежего U в namespace политики и webhook даёт маркер; иначе NOT EXERCISED |
| каждый запрос | есть заголовок `Audit-Id`; ровно одно событие `ResponseComplete` с этим ID за 30 с, иначе NOT EXERCISED; уровень RequestResponse; код события равен коду ответа; RV в `requestObject` равен отправленному; webhook вызван только в своём namespace |
| webhook | `webhookTrace`: `mutation…/round_0_index_N` с именами конфигурации и webhook и `mutated:true`, `patch…/round_0_index_N` того же N с `JSONPatch`, где есть `remove /metadata/resourceVersion`; других аннотаций, кроме `authorization.k8s.io/*`, нет |
| политика | `mapTrace` пуст: нет аннотаций, кроме `authorization.k8s.io/*`, и в тексте события нет имени политики и binding. Иначе — **опровержение** «the policy left an audit trace» |
| запись | fresh и stale в namespace мутаторов записаны: записанный объект = текущий + `app.image` + маркер + revision; иначе NOT EXERCISED |
| `control` | fresh записан; stale отказывает по предикату A-09 (`preconditionRefusal`), защищённые поля без изменений; admission-аннотаций нет |
| inventory до/после | равны |

## Результаты

Runner [`run-admission7.py`](B08-admission-7-evidence-claude-2026-10-15/run-admission7.py) (`0231da9c…`) получен из `run-admission6.py`. Отличаются мутанты, новый тест, порт `18007`, префиксы и опция audit: стенд поднимается с `B08_AUDIT=1`, тесты получают `APRIME_B08_AUDIT=true`. Порядок прежний: новый стенд kind, весь пакет с `-race` и 20 раундами как регрессия, мутанты через `-overlay` без `-race`, снятие стенда. Мутант засчитывается, только если пакет собрался, тест упал и в выводе есть ожидаемая диагностика.

**Прогоны 1 и 2 — отклонены** ([`kind-run1-suspended/`](B08-admission-7-evidence-claude-2026-10-15/kind-run1-suspended/), [`kind-run2-suspended/`](B08-admission-7-evidence-claude-2026-10-15/kind-run2-suspended/)). По существу оба зелёные: 63 PASS, A-15 PASS, мутанты 3 из 3. Но хост засыпал:

- прогон 1 — дважды за время базового набора (518 и 154 с);
- прогон 2 — на 139 с во время подъёма стенда, до первого теста.

Критерий runner'а (wall против monotonic) отклоняет такой прогон, даже когда разрыв не задевает наблюдений, и я его не ослаблял.

**Прогон 3 — принятый** ([`kind/`](B08-admission-7-evidence-claude-2026-10-15/kind/), [`result.json`](B08-admission-7-evidence-claude-2026-10-15/kind/result.json)). 15.10, 15:06–15:15 UTC (18:06–18:15 MSK). Кластер `aprime-b08k-560214e39ca0`, node `kindest/node:v1.37.0@sha256:a1ed56cf…`, политика audit `3b64fc36…`. По указанию владельца («выполняй») Windows на время прогона удерживался от сна (`SetThreadExecutionState` из процесса PowerShell). После прогона процесс остановлен, скрипт удалён.

- **База:** exit 0, весь пакет. 33 теста верхнего уровня PASS (из них A-15) и 30 подтестов PASS — всего 63 PASS, 0 FAIL, 0 SKIP. A-07, A-13 и A-14 в том же прогоне снова дали свои результаты.
- **Мутанты:** все три exit 1 по ожидаемой диагностике.

| Прогон через overlay | Диагностика |
|---|---|
| neg-a15-wrong-audit-id (`a15AuditID=false`) | `NOT EXERCISED: no audit event for [<id>-other] within 30s` |
| a15-search-finds-marker (`a15Needle=true`) | `A-15 fresh in …: the policy left an audit trace: [text b08.aprime.test/a15-map]`: поиск находит строку, которая в событии есть |
| a15-hook-keeps-rv (`a13StripRV=false`) | `A-15 fresh in …: webhook audit trace: patch.webhook.admission.k8s.io/round_0_index_0 lacks remove /metadata/resourceVersion` |

- **Прочее:** 554 с, wall равен monotonic, сна хоста нет. Стенд снят, state directory удалён. `conformance/b08ext/*.go` и скрипт стенда до и после те же ([`source.sha256`](B08-admission-7-evidence-claude-2026-10-15/source.sha256)). Минимальный `MemAvailable` 2,09 GiB (открыта JetBrains IDE, около 2,7 GB RSS).

До приёмки на стенде разведки были smoke A-15 (PASS) и ручной smoke трёх мутантов ([`exploration/`](B08-admission-7-evidence-claude-2026-10-15/exploration/)).

**Гейт** ([`gate.sh`](B08-admission-7-evidence-claude-2026-10-15/gate.sh) → [`gate.txt`](B08-admission-7-evidence-claude-2026-10-15/gate.txt)): все 10 шагов exit 0, на итоговом дереве после прогона 3.

- `sha256sum` исходников;
- build, vet, vet `-tags b08`;
- `go test ./...`;
- офлайн `-race -tags b08` пакета;
- офлайн-тест скрипта стенда;
- `gofmt -l .`, `git diff --check`;
- [`anchors7.py`](B08-admission-7-evidence-claude-2026-10-15/anchors7.py) `9129ace`: 50 уникальных якорей прежних runner'ов, изменено 0.

**Дерево при гейте:** HEAD `9129ace`, этот срез и незакоммиченные работы Codex (`conformance/dispatchgate/`, `internal/aprime/application/gate_ports.go`, ред. 3 спецификации gate/store), мой контракт ред. 5.10, моё ревью модели gate и посторонний `qodana.yaml`. Код Codex в пакет `conformance/b08ext` не входит; `go test ./...` прошёл вместе с ним.

**Найдено и исправлено до приёмки:**

- первое имя рычага (`a15ByAuditID`) расширило выравнивание блока констант, и gofmt изменил бы строки, которые служат якорями всех прежних мутантов; имя сокращено, `git diff` прежних строк пуст;
- запись конфига audit в цепочке `&&` под `set -e` позволила бы стенду молча подняться без audit; теперь это явная проверка с отказом;
- `requestObject` у событий JSON Patch — массив; разбирается только у событий пробы;
- проверка audit идёт сразу после каждого запроса, иначе мутант `a15-hook-keeps-rv` упал бы раньше и ничего не доказал бы.

## Границы

- **Один профиль.** kind v1.37.0 на этом хосте, audit backend `log`, одна политика audit. Webhook backend audit, `--audit-log-mode=batch` и потеря событий не испытаны.
- **Приёмка — только уровень RequestResponse.** Metadata и Request — в разведке. По документации нижние уровни содержат подмножество данных верхнего.
- **Отсутствие атрибуции MAP — свойство этой версии.** Если будущая версия добавит аннотации MAP, проба упадёт с «the policy left an audit trace»; это и есть условие опровержения.
- **A′ не управляет audit-политикой платформы** и не может считать audit включённым, полным и доставленным. Даже для webhook audit — детектор после факта, не предотвращение.
- **Audit записей самих admission-объектов** (создание и удаление MAP вокруг записи, трасса A-08) не испытан. Как и задержка, с которой удалённая политика перестаёт действовать.
- **Мутаторы не трогают пользователей `system:`.** Политика audit пишет только запросы `kubernetes-admin`.

## Следующий шаг

Независимое ревью Codex по `review-a-prime`. Для перепроверки:

```sh
python3 -I -B handoff/B08-admission-7-evidence-claude-2026-10-15/run-admission7.py --bin-dir ~/.local/aprime-b08-bin --output <новый каталог>
```

Нужен стенд kind на этом хосте; хост не усыплять около 15 минут. Коммит — по указанию владельца.
