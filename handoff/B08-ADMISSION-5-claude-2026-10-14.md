# B08 admission, срез 5: A-13 — mutating webhook снимает preconditions K13 Update (Claude), сдача на ревью

Дата: 14.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`.
База: `b49e39f` и рабочее дерево, не закоммичено. Основание: [план B08 admission](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §8 п.5 и строка A-13 в §2 (ред. 2.4). Ревью Codex A-07 передаёт владельцу контракта уточнение admission-профиля. Владелец 14.10: «делай коммит и выполняй дальше работу». Заявка, разведка и дизайн — в [WIP](WIP-claude-b08-admission-5-2026-10-14.md).

**Статус: TESTED на kind v0.33.0 / Kubernetes v1.37.0, один узел, только для этого профиля.** Ревью Codex 14.10: рекомендовано к принятию, блокирующих замечаний нет ([ревью](REVIEW-codex-b08-admission5-2026-10-14.md), независимый прогон 61 PASS, 5/5 мутантов и фикстура пойманы); контракт 5.5 рассмотрен там же. Коммит по указанию владельца 15.10. **G-ADM п.3 опровергнута** для профиля с mutating webhook, который снимает `metadata.resourceVersion` или подменяет `metadata.uid`: такой профиль неподдерживаемый (fail closed). B08, B3 и B09 открыты; Guard, PEP, классификатор B09 и профиль P\* не реализуются. Reinvocation, порядок нескольких мутаторов и webhook для системных пользователей не покрыты.

## Главный результат

Непрозрачный mutating webhook снимает preconditions K13 так же, как MAP в A-07. Сервер в процессе теста отвечает `allowed: true` с JSON Patch, собранным по `request.oldObject`: удаляет `metadata.resourceVersion`, подменяет `metadata.uid` на UID текущего объекта и добавляет маркер. Под таким webhook:

| K13 запрос | Без webhook | Под webhook | Запрос дошёл до сервера |
|---|---|---|---|
| SSA Update, RV до сторонней записи | 409 `the object has been modified` | **200**, `app.image` записан | да |
| SSA Update, чужой UID, свежий RV | 422 `metadata.uid` | **200**, `app.image` записан | да |
| SSA Update, UID/RV удалённой и пересозданной цели | 409 | **200**, записано **в новый объект** | да |
| JSON Patch, `test` RV до сторонней записи | 422 Invalid, без записи | 422 Invalid, без записи | **нет** |
| JSON Patch, `test` UID/RV пересозданной цели | 422 | 422 | **нет** |

Это ответы принятого прогона ([`kind/baseline.txt`](B08-admission-5-evidence-claude-2026-10-14/kind/baseline.txt)). Под webhook для `stale_uid` записанный UID — текущий, а не отправленный. Для `recreated` запись ушла в объект с другим UID, чем в теле. Matching fresh control каждого JSON Patch прошёл (200) и в namespace с webhook дошёл до сервера.

**Новое по сравнению с A-07.**

- **Конфигурация не раскрывает поведение.** JSON Patch политики MAP лежит в её объекте: inventory A-08 видит его, и проверка профиля могла бы различать политики по путям. У webhook есть только URL и `caBundle`. Какие пути он меняет, по кластеру узнать нельзя, а ответ может зависеть от запроса. Значит, профиль P не может отличить вредный mutating webhook на `apps/v1 deployments` UPDATE от безвредного.
- **Порядок фаз JSON Patch теперь наблюдается.** Сервер webhook не получил ни одного запроса со stale `test`. Тот же patch со свежими UID/RV до сервера доходит. В A-07 то, что `test` вычисляется до admission, было выводом из исходников. Здесь это наблюдение на v1.37.0.

## Изменённые пути

| Путь | Что |
|---|---|
| `conformance/b08ext/admission_test.go` | `d0dbc0ba…1cee` → `7afc057e…359a`. Добавлены: проба A-13; сервер `patchingServer` с `patchCall`, `review`, `seen`, `realCalls`; конфигурация `mutatingWebhook`; три рычага мутантов; строка в шапке. Принятый код не менялся, только добавления. [diff к `b49e39f`](B08-admission-5-evidence-claude-2026-10-14/admission_test.diff) |
| `handoff/B08-ADMISSION-SCOPE-claude-2026-10-02.md` | ред. 2.4: строка A-13 в §2, §8 п.5. [diff](B08-admission-5-evidence-claude-2026-10-14/plan.diff) |
| [`B08-admission-5-evidence-claude-2026-10-14/`](B08-admission-5-evidence-claude-2026-10-14/) | runner, прогон, разведка, гейт, хэши |
| `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` | ред. 5.5, отдельно от пробы: второе основание К15, кандидат К16. [diff](B08-admission-5-evidence-claude-2026-10-14/contract-5.5.diff) |
| этот файл, [WIP](WIP-claude-b08-admission-5-2026-10-14.md) | отчёт и заявка |

## A-13

**Разведка** — на отдельном стенде, до кода; это не evidence приёмки ([`exploration/`](B08-admission-5-evidence-claude-2026-10-14/exploration/)). HTTPS-сервер на Python с CA openssl пробовал четыре режима: только маркер, `remove` RV, `replace` UID и оба. Без webhook проверялся control. Картина та же, что у MAP в A-07; таблица — в [WIP](WIP-claude-b08-admission-5-2026-10-14.md). Прогон 1 разведки не дошёл до запросов: образ `pause:3.10` на kind запускается, status Deployment менялся, и зафиксированный RV устаревал. Его вывод сохранён.

**Сервер** (`patchingServer`) устроен как сервер A-12: HTTPS в процессе теста на адресе хоста в docker-сети стенда, одноразовый CA в `caBundle`, закрывается после удаления конфигурации. Принятый `answeringServer` не менялся. Сервер отвечает `allowed: true` и JSON Patch по `request.oldObject`; каждая операция под своим рычагом:

1. `remove /metadata/resourceVersion` (`a13StripRV`);
2. `replace /metadata/uid` ← UID `oldObject` (`a13CopyUID`);
3. `add` аннотации-маркера `b08.aprime.test/a13` (`a13Marks`).

Каждый вызов записывается: dryRun, namespace/name, UID/RV запроса и `oldObject`.

**Конфигурация** (`mutatingWebhook`) — `answeringWebhook` A-12 с видом `MutatingWebhookConfiguration`, `reinvocationPolicy: Never` и matchCondition `!request.userInfo.username.startsWith('system:')`, как у `a07Policy`. Она действует на Deployment UPDATE в namespace пробы, `failurePolicy: Fail`, `sideEffects: None`.

**Подготовка, варианты и oracle записи** — как в A-07: namespaces `withHook` и `control`, по шесть Deployments через K13, все сторонние записи, удаление и пересоздание — до установки webhook. Сверх A-07 добавлен **oracle вызова** (`reached`, по записям сервера, без dry-run):

| Запрос | Требование |
|---|---|
| каждый SSA-вариант в `withHook` | хотя бы один вызов сервера (факт 2) |
| любой запрос в `control` | ни одного вызова |
| stale JSON Patch | ни одного вызова: `test` отказывает до admission |
| matching fresh control JSON Patch в `withHook` | хотя бы один вызов |

## Результаты

Runner [`run-admission5.py`](B08-admission-5-evidence-claude-2026-10-14/run-admission5.py) получен из `run-admission4.py`. Отличаются мутанты, новый тест, порт `18005` и префиксы. Порядок тот же: новый стенд kind, весь пакет с `-race` и 20 раундами как регрессия, мутанты через `-overlay` без `-race`, снятие стенда. Мутант засчитывается, только если пакет собрался, тест упал и в выводе есть ожидаемая диагностика.

**Прогон 1 — принятый** ([`kind/`](B08-admission-5-evidence-claude-2026-10-14/kind/), [`result.json`](B08-admission-5-evidence-claude-2026-10-14/kind/result.json)). Runner `c66aa06b…`, 14.10 20:06–20:17 UTC, кластер `aprime-b08k-fe4aae42bc8b`, node `kindest/node:v1.37.0@sha256:a1ed56cf…`.

- **База:** exit 0, весь пакет. 31 тест верхнего уровня PASS (из них A-13) и 30 подтестов PASS — всего 61 PASS, 0 FAIL, 0 SKIP. Циклические ambiguity-пробы — 20 раундов, это регрессия. A-07 в том же прогоне снова дал опровержение.
- **Мутанты и фикстура:** все пять exit 1 по ожидаемой диагностике.

| Прогон через overlay | Диагностика |
|---|---|
| a13-keeps-rv (`a13StripRV=false`) | `NOT REFUTED: under the webhook the stale SSA Update was refused for [stale_rv recreated]` |
| a13-keeps-uid (`a13CopyUID=false`) | `… refused for [stale_uid recreated]` |
| a13-marker-only (оба false) | `… refused for [stale_rv stale_uid recreated]`: мутация webhook сама по себе preconditions не снимает |
| a13-json-without-test (`a07JSONTest=false`) | `A-13 json_rv in … (webhook=true): the webhook server saw 1 real calls (want some: false)` |
| neg-a13-no-marker (`a13Marks=false`) | `NOT EXERCISED: A-13 webhook mutates the Update not observed within 1m0s` |

Мутант `a13-json-without-test` убивает не проверка записи, а oracle вызова: JSON Patch без `test` доходит до webhook раньше, чем записывается. Так проверяется чувствительность нового oracle. Проверку записи для JSON уже охраняет мутант A-07 `a07-json-without-test`.

- **Прочее:** 668 с, wall равен monotonic, сна хоста нет. Стенд снят, state directory удалён. `conformance/b08ext/*.go` и скрипт стенда до и после те же. Минимальный `MemAvailable` 3,03 GiB.

Неудачных прогонов приёмки нет. До запуска на стенде разведки были smoke A-13 (PASS) и ручной smoke пяти мутантов ([`exploration/`](B08-admission-5-evidence-claude-2026-10-14/exploration/)).

**Гейт** ([`gate.sh`](B08-admission-5-evidence-claude-2026-10-14/gate.sh) → [`gate.txt`](B08-admission-5-evidence-claude-2026-10-14/gate.txt)): все 9 шагов exit 0.

- `sha256sum` исходника;
- build, vet, vet `-tags b08`;
- `go test ./...`;
- офлайн `-race -tags b08` пакета;
- `gofmt -l .`, `git diff --check`;
- [`anchors5.py`](B08-admission-5-evidence-claude-2026-10-14/anchors5.py) `b49e39f`: 39 уникальных якорей прежних runner'ов, включая `run-admission4.py`; изменено 0.

**Якоря.** Первая версия сервера повторила строку `s.calls = append(s.calls, call)`, якорь мутанта runner'а среза 3. Мутант A-12 тогда перестал бы собираться. Это поймал `anchors5.py` до прогона приёмки; поле переименовано в `history`. `anchors5.py` — это `anchors4.py`, где скрипты в каталогах `exploration/` не считаются runner'ами мутантов. Их литерал `matchConditions` (ключ, теперь встречается дважды) выводится отдельно и проверку не роняет.

**Дерево при гейте:** HEAD `b49e39f`, этот срез и незакоммиченная WIP Codex по N-4: `conformance/attemptstore` (README, doc.go, query_recovery*.go, suite*.go), `internal/aprime/application` (doc.go, ports.go, queries.go), `HANDOFF-codex-expired-claim-read-2026-10-14.md` и её evidence. Её я не читал и не проверял. Прогон приёмки на kind собирал только `conformance/b08ext`.

## Что это значит для контракта и B3 (предложение, не решение)

- **К15 уже запрещает** любую mutating admission на `apps/v1 deployments` CREATE/UPDATE в целевых namespace, но обоснован только областью мутации (A-06, I01/I02). A-07 и A-13 дают второе, более сильное основание: такая admission снимает и fencing UID/RV (G-ADM п.3), в том числе для пересозданной цели.
- **Исключить «безвредный» mutating webhook нельзя.** Его конфигурация не говорит, какие пути он меняет. Поэтому К15 для webhooks должен оставаться безусловным.
- **Право создавать** `mutatingwebhookconfigurations`, `mutatingadmissionpolicies` и их bindings — часть доверенной базы, рядом с RBAC-предпосылкой AV4-02. Inventory видит такие объекты не во время окна (ADM-04, A-08).

**Правка контракта ред. 5.5** внесена отдельно, в рабочее дерево (`DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md`, мой срез). В §1 добавлено второе основание К15, само решение К15 не меняется. Там же — кандидат К16 (право на admission-объекты, п.3 P\*). В §9 — строки К15 и К16. Ревью Codex просится вместе с этим срезом; К16 принимает владелец.

## Границы

- **Один профиль.** kind v1.37.0 на этом хосте.
- **Один webhook, без reinvocation.** Порядок нескольких мутаторов, `reinvocationPolicy: IfNeeded` и сочетание с MAP не испытаны.
- **Webhook не трогает пользователей `system:`.** Профиль, где webhook действует и на контроллеры, не испытан.
- **Объяснение по исходникам** — то же, что в A-07, и сверено Codex по v1.37.0. Наблюдение «stale `test` не доходит до webhook» — факт этой версии.
- **K13 migration** (JSON Patch с `test`) отдельно не проверялась: JSON Patch-варианты меняют только image.

## Следующий шаг

Ревью Codex по `review-a-prime` выполнено 14.10: [рекомендовано к принятию](REVIEW-codex-b08-admission5-2026-10-14.md). Для повторной перепроверки достаточно:

```sh
python3 -I -B handoff/B08-admission-5-evidence-claude-2026-10-14/run-admission5.py --bin-dir ~/.local/aprime-b08-bin --output <новый каталог>
```

Нужен стенд kind на этом хосте; IDE лучше закрыть (память), хост не усыплять около 11 минут. Коммит — по указанию владельца 15.10.
