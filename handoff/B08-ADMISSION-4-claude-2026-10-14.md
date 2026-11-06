# B08 admission, срез 4: A-07 — мутирующая admission снимает preconditions K13 Update (Claude), сдача на ревью

Дата: 14.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`.
База: `0d79393` и рабочее дерево, не закоммичено. Основание: [план B08 admission](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §2 строка A-07 и §8 п.3; владелец 14.10: «продолжай» после коммита среза 3. Заявка и дизайн: [WIP](WIP-claude-b08-admission-4-2026-10-14.md).

**Статус: TESTED на kind v0.33.0 / Kubernetes v1.37.0, один узел, только для этого профиля.** Ревью Codex 14.10: рекомендовано к принятию, блокирующих замечаний нет ([ревью](REVIEW-codex-b08-admission4-2026-10-14.md), независимый прогон 60 PASS, 7/7 мутантов и фикстур пойманы). Коммит по указанию владельца. **G-ADM п.3 опровергнута** для профиля с MutatingAdmissionPolicy, которая снимает `metadata.resourceVersion` или переписывает `metadata.uid`: такой профиль неподдерживаемый (fail closed). B08, B3 и B09 открыты; Guard, PEP, классификатор B09 и профиль P\* не реализуются. Mutating webhook, reinvocation и MAP для системных пользователей не покрыты.

## Главный результат

На v1.37.0 preconditions UID/RV из тела SSA Update проверяются **после** mutating admission:

- RV проверяется в `GuaranteedUpdate`. Если RV в объекте нет, Deployment допускает безусловный Update (`AllowUnconditionalUpdate`).
- UID проверяется как неизменяемое поле в `BeforeUpdate`.

Это объяснение по исходникам apiserver. Live подтверждает только поведение. Поэтому MAP с двумя операциями JSON Patch превращает каждый stale K13 Update в успешную запись поверх текущего объекта:

| K13 Update (SSA, `force=false`) | Без политики | Под политикой |
|---|---|---|
| RV до сторонней записи | 409 `the object has been modified` | **200**, `app.image` записан |
| чужой UID, свежий RV | 422 `metadata.uid … field is immutable` | **200**, `app.image` записан |
| UID/RV удалённой и пересозданной цели | 409 | **200**, записано **в новый объект** с другим UID |

Тот же stale UID/RV в операциях `test` JSON Patch вычисляется над текущим объектом **до** admission. Он отказывает и под политикой: 422 Invalid без causes, записи нет.

Следствие для A′. Precondition в теле SSA защищает от устаревшего наблюдения, только если ни одна мутирующая admission не трогает `metadata.uid`/`resourceVersion`. Такую политику может поставить любой, у кого есть право на admission-объекты. Inventory A-08 видит её, но не во время окна (ADM-04). Вывод для контракта и B3 — ниже, решает владелец контракта.

## Изменённые пути

| Путь | Что |
|---|---|
| `conformance/b08ext/admission_test.go` | `40cd0063…c2` → ``d0dbc0ba…1cee``: проба A-07, офлайн `TestJSONTestRefusalPredicate`, хелперы `a07Policy`, `a07JSONPatch`, `jsonTestRefusal`, четыре рычага мутантов, строка в шапке файла. [diff к `0d79393`](B08-admission-4-evidence-claude-2026-10-14/admission_test.diff) |
| `handoff/B08-ADMISSION-SCOPE-claude-2026-10-02.md` | ред. 2.3: строка A-07 в §2, §8 п.3. [diff](B08-admission-4-evidence-claude-2026-10-14/plan.diff) |
| [`B08-admission-4-evidence-claude-2026-10-14/`](B08-admission-4-evidence-claude-2026-10-14/) | runner, три прогона, разведка, гейт, хэши |
| этот файл, [WIP](WIP-claude-b08-admission-4-2026-10-14.md) | отчёт и заявка |

Принятый код того же файла не менялся: только добавления. Остальные файлы пакета и скрипт стенда те же: [`source.sha256`](B08-admission-4-evidence-claude-2026-10-14/source.sha256). Якоря прежних runner'ов сохранены: `anchors.py` среза 3 относительно `0d79393` даёт 32 уникальных якоря, изменённых 0. Имена новых констант не длиннее `activateFor`, выравнивание блока прежнее.

## A-07

**Разведка** — на отдельном стенде, до кода; это не evidence приёмки ([`exploration/`](B08-admission-4-evidence-claude-2026-10-14/exploration/)). Она установила две вещи. Во-первых, MAP `admissionregistration.k8s.io/v1` допускает `remove`/`replace` для `/metadata/resourceVersion` и `/metadata/uid`, и такая запись доходит до хранилища. Во-вторых, MAP только с маркером precondition не ломает. Первый запуск разведки упал на конфликте field manager: Create был через POST, а не K13. Его вывод сохранён.

**Политика** (`a07Policy`): Deployment UPDATE в namespace пробы, matchCondition `!request.userInfo.username.startsWith('system:')`, `failurePolicy: Fail`. Операции, каждая под своим рычагом:

1. `remove /metadata/resourceVersion`;
2. `replace /metadata/uid` ← `oldObject.metadata.uid`;
3. `add` аннотации-маркера `b08.aprime.test/a07`.

JSON Patch применяется целиком или никак. Поэтому маркер на записанном объекте показывает, что применены и операции 1–2.

**Подготовка.** В `withMAP` и `control` по шесть Deployments через K13: `fresh`, `stale-rv`, `stale-uid`, `recreated`, `json-rv`, `json-recreated`. Сторонняя запись (JSON Patch с `test` UID и новой аннотацией), а также удаление по UID и пересоздание выполняются **до** установки политики, так что она их не трогает.

| Шаг | Oracle |
|---|---|
| активация (факт 1) | dry-run SSA на `fresh` в `withMAP` со свежими UID/RV повторяется, пока в ответе нет маркера; иначе NOT EXERCISED |
| `fresh`, оба namespace | 200; записано ровно `app.image` + revision, в `withMAP` ещё маркер |
| SSA `stale_rv`, `stale_uid`, `recreated` в `control` | отказ проходит предикат A-09 `preconditionRefusal`; защищённые поля без изменений |
| те же в `withMAP` | **ожидается 2xx**; записанный объект = текущий + `app.image` + маркер + revision; иначе вариант попадает в список NOT REFUTED, тест падает со всем списком |
| JSON Patch `json_rv`, `json_recreated`, оба namespace | 422 Invalid без causes (`jsonTestRefusal`), не решение webhook и не denial политики; защищённые поля без изменений; 2xx → `G-ADM 3 violated for JSON Patch test` |
| matching fresh control JSON Patch | тот же patch со свежими UID/RV проходит; в `withMAP` несёт маркер, то есть политика видит и JSON Patch |
| inventory до/после | равны |

`jsonTestRefusal` проверяет только общий класс 422 — тот же, на котором `createK13` перепланирует миграцию. Отказ к операции `test` привязывает matching fresh control. Офлайн `TestJSONTestRefusalPredicate` отвергает класс stale UID (422 с cause `metadata.uid`), 409, решение webhook и denial политики с тем же кодом.

**Наблюдения, не oracle:**

- Для `recreated` под политикой записанный объект несёт UID пересозданной цели, хотя в теле был UID удалённой.
- Для `stale_uid` записанный UID — текущий: политика его подставила.
- Сообщение отказа JSON Patch `test` неинформативно (`the server rejected our request due to an error in our request`, `details` пусты). Различить отказы этого класса по содержанию нельзя.

## Результаты

Runner [`run-admission4.py`](B08-admission-4-evidence-claude-2026-10-14/run-admission4.py) получен из `run-admission3.py`. Отличаются мутанты (теперь с несколькими правками на мутант), новые тесты, порт `18004` и префиксы. Порядок тот же: новый стенд kind, весь пакет с `-race` и 20 раундами как регрессия, мутанты через `-overlay` без `-race`, снятие стенда. Мутант засчитывается, только если пакет собрался, тест упал и в выводе есть ожидаемая диагностика.

**Прогон 3 — принятый** ([`kind/`](B08-admission-4-evidence-claude-2026-10-14/kind/), [`result.json`](B08-admission-4-evidence-claude-2026-10-14/kind/result.json)). Runner `4d80be52…`, 14.10 17:46–17:57 UTC, кластер `aprime-b08k-9ec4ddb7a8e3`, node `kindest/node:v1.37.0@sha256:a1ed56cf…`.

- **База:** exit 0, весь пакет. 30 тестов верхнего уровня PASS (23 живых, 7 офлайн) и 30 подтестов PASS, 0 FAIL, 0 SKIP. Циклические ambiguity-пробы — 20 раундов, это регрессия, а не их приёмка. В A-07 все ответы такие, как в таблице «Главный результат». Matching fresh control каждого JSON Patch прошёл: 200, в `withMAP` с маркером.
- **Мутанты и фикстуры:** все семь exit 1 по ожидаемой диагностике.

| Прогон через overlay | Диагностика |
|---|---|
| a07-keeps-rv (`a07StripRV=false`) | `NOT REFUTED: under the policy the stale SSA Update was refused for [stale_rv recreated]` |
| a07-keeps-uid (`a07CopyUID=false`) | `… refused for [stale_uid recreated]` |
| a07-marker-only (оба false) | `… refused for [stale_rv stale_uid recreated]`: мутация сама по себе preconditions не снимает |
| a07-json-without-test (`a07JSONTest=false`) | `G-ADM 3 violated for JSON Patch test: A-07 json_rv in … (policy=true) returned HTTP 200` |
| a07-json-predicate-ignores-causes-offline | `stale UID by validation: jsonTestRefusal error <nil>, want accepted=false` |
| a07-json-predicate-ignores-policy-offline | `policy denial with the same code: jsonTestRefusal error <nil>, want accepted=false` |
| neg-a07-no-marker (`a07Marks=false`) | `NOT EXERCISED: A-07 policy mutates the Update not observed within 1m0s` |

- **Прочее:** 630,7 с, wall равен monotonic, сна хоста нет. Стенд снят. `conformance/b08ext/*.go` и скрипт стенда до и после те же. Минимальный `MemAvailable` 3,52 GiB.

**Прогоны 1–2 — неудачная история, сохранена.** Код теста во всех трёх прогонах один (`source-at-launch.sha256`).

- **Прогон 1** ([`kind-run1-suspended-mutant-unbuilt/`](B08-admission-4-evidence-claude-2026-10-14/kind-run1-suspended-mutant-unbuilt/)). База зелёная, 60 PASS. Шесть из семи мутантов убиты. Офлайн-мутант `ignores-causes` не собрался: моя правка в runner'е оставила неиспользованной переменную `causes`. Runner не засчитал это как kill. Исправлена только правка мутанта: runner `bd754f30…` → `4d80be52…`, им сделаны прогоны 2–3. Кроме того, хост спал во время двух мутантов (+69 с и +856 с) — это была пауза владельца.
- **Прогон 2** ([`kind-run2-suspended-at-teardown/`](B08-admission-4-evidence-claude-2026-10-14/kind-run2-suspended-at-teardown/)). База 60 PASS, все семь мутантов убиты по ожидаемой диагностике, сна во время тестов нет. Хост уснул во время `down --purge` (wall 905 с при monotonic 4,6 с). Критерий runner'а это не допускает, и после прогона я его не ослаблял, поэтому прогон повторён.

**Гейт** ([`gate.sh`](B08-admission-4-evidence-claude-2026-10-14/gate.sh) → [`gate.txt`](B08-admission-4-evidence-claude-2026-10-14/gate.txt)): все exit 0:

- `sha256sum` исходника;
- build, vet, vet `-tags b08`;
- `go test ./...`;
- офлайн `-race -tags b08` пакета;
- `gofmt -l .`, `git diff --check`;
- [`anchors4.py`](B08-admission-4-evidence-claude-2026-10-14/anchors4.py) `0d79393`.

`anchors4.py` — проверка якорей среза 3 с одним отличием: `.py` из каталога самого среза 4 не считаются прежними runner'ами. Их литералы печатаются отдельно. Два таких литерала теперь встречаются дважды, и оба не являются якорями прежних runner'ов:

- путь аннотации `advance` из скрипта разведки (A-07 повторяет операцию A-09);
- `len(causes) != 0` — аргумент `replace` в `run-admission4.py`, якорем которого служит полная уникальная строка.

Исходный `anchors.py` на том же дереве даёт exit 1 только из-за них. Для прежних runner'ов результат тот же, что до среза: 32 уникальных якоря, изменено 0.

Дерево при гейте — HEAD `0d79393`, этот срез и незакоммиченная WIP Codex в `conformance/attemptstore` (README, doc.go, suite.go) и `handoff/RP02-journal-value-codex-2026-10-14-evidence/`, видимо ответ на RP-02. Её я не читал и не проверял.

## Что это значит для контракта и B3 (предложение, не решение)

- **U с preconditions в теле SSA** гарантирует G-ADM п.3 только при профиле P без мутирующей admission на `metadata.uid`/`resourceVersion`. Профиль с такой политикой неподдерживаемый. Проверка P должна различать мутирующие политики и webhooks по тому, какие пути они трогают, а не только по их наличию. A-06 и A-10 уже показали, что любая мутация меняет намерение. A-07 добавляет, что мутация метаданных снимает и сам fencing.
- **`test` JSON Patch** выдерживает ту же политику. Это кандидат на дополнительный fencing U (например, JSON Patch `test` UID/RV перед SSA или вместо него). Но у JSON Patch другие ownership и семантика, а отказ неинформативен. Решать владельцу контракта, срез ничего не меняет.
- Право ставить MutatingAdmissionPolicy/Binding — предпосылка доверия к U. Её стоит записать рядом с RBAC-предпосылкой AV4-02.

## Границы

- **Один профиль.** kind v1.37.0 на этом хосте.
- **Только MAP.** Mutating webhook с JSONPatch, reinvocation и порядок нескольких мутаторов не испытаны.
- **Политика не трогает пользователей `system:`.** Это сделано ради детерминизма. Профиль, где такая политика действует и на контроллеры, не испытан. Там безусловными могут стать и их записи.
- **Объяснение по исходникам** (`GuaranteedUpdate`, `BeforeUpdate`, порядок `test` в JSON Patch) — гипотеза. Фактом является только наблюдаемое поведение этой версии.
- **K13 migration** (JSON Patch с `test`) здесь отдельно не проверялась: JSON Patch-варианты меняют только image.

## Следующий шаг

Ревью Codex по `review-a-prime` выполнено 14.10: [рекомендовано к принятию](REVIEW-codex-b08-admission4-2026-10-14.md). Для повторной перепроверки достаточно:

```sh
python3 -I -B handoff/B08-admission-4-evidence-claude-2026-10-14/run-admission4.py --bin-dir ~/.local/aprime-b08-bin --output <новый каталог>
```

Нужен стенд kind на этом хосте; IDE лучше закрыть (память), хост не усыплять около 11 минут. Коммит — по указанию владельца 14.10.
