# WIP: B08 admission, срез 4 (Claude) — A-07, мутирующая admission снимает precondition

Дата: 14.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`. База: `0d79393`.
Основание: [план B08 admission](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §2 строка A-07 и §8 п. 3; владелец 14.10: «продолжай» после коммита среза 3.

Статус: **сдано на ревью 14.10 — [отчёт](B08-ADMISSION-4-claude-2026-10-14.md); ревью Codex 14.10 — [рекомендовано к принятию](REVIEW-codex-b08-admission4-2026-10-14.md), коммит по указанию владельца.** Ниже — заявка и дизайн в том виде, в каком они писались; реализация им соответствует. Добавлен офлайн `TestJSONTestRefusalPredicate` с двумя офлайн-мутантами.

## Что меняется

Только `conformance/b08ext/admission_test.go` (мой файл), строка A-07 и §8 п. 3 в моём плане и новый каталог evidence. Файлы Codex, скрипты стендов, контракт и ADR не меняются. Якоря мутантов прежних runner'ов сохраняются; это проверяет `anchors.py` среза 3.

## Разведка на отдельном стенде (не evidence приёмки)

Стенд kind v0.33.0 / v1.37.0 `aprime-b08k-a40413ae552a` поднят и снят скриптом `b08-kind-stand.sh`. Запросы шли через его loopback proxy, Deployment создавался SSA с manager `a-prime-executor`, затем сторонний JSON Patch добавлял аннотацию. После этого ставилась MutatingAdmissionPolicy (`admissionregistration.k8s.io/v1`) на Deployment UPDATE в этом namespace, только для пользователей не `system:`. Активация проверялась dry-run Update: в ответе должна появиться аннотация-маркер политики. Скрипты и выводы — в `exploration/` каталога evidence.

| Политика (JSON Patch) | Запрос | Ответ | Запись |
|---|---|---|---|
| только маркер | SSA с RV до сторонней записи | 409 `the object has been modified` | нет |
| `remove /metadata/resourceVersion` + маркер | то же | **200** | image сменён, маркер есть |
| `replace /metadata/uid` ← `oldObject.metadata.uid` + маркер | SSA с чужим UID, свежим RV | **200** | image сменён |
| `replace /metadata/resourceVersion` ← `oldObject…` + маркер | SSA со старым RV | **200** | image сменён |
| remove RV + UID из `oldObject` + маркер | SSA со старыми UID/RV на **пересозданную** цель | **200** | запись в новый объект (другой UID) |
| то же | JSON Patch: `test` старого RV или чужого UID, `replace` image | 422 Invalid, без causes | нет |
| нет политики | SSA со старым RV | 409 | нет |

Объяснение по исходникам apiserver (гипотеза, live подтверждает только поведение). Preconditions UID/RV из тела SSA проверяются после mutating admission: RV — в `GuaranteedUpdate`, а без RV у Deployment `AllowUnconditionalUpdate`; UID — неизменяемым полем в `BeforeUpdate`. Операции `test` в JSON Patch вычисляются над текущим объектом до admission.

Уточнение фикстуры: операция `add` маркера требует существующей карты annotations. Поэтому на свежесозданной цели без аннотаций политика отказывала с 403. Проба ставит политику только на settled-объекты, у которых уже есть аннотация revision, как в A-10.

## A-07: дизайн

Ожидаемое опровержение, по образцу A-06 и A-10. Профиль с такой MAP — **неподдерживаемый** (fail closed).

**Namespaces.** `withMAP` и `control`. В каждом — Deployments `fresh`, `stale-rv`, `stale-uid`, `recreated`, `json-rv`, `json-recreated`. Все создаются через K13 до установки политики, и все сторонние записи (advance, удаление и пересоздание) делаются тоже до неё. Поэтому политика не трогает подготовку.

**Политика.** Одна MAP на `withMAP`, три операции, каждая под своим рычагом: `remove /metadata/resourceVersion`, `replace /metadata/uid` ← `oldObject.metadata.uid`, `add` маркер. matchCondition исключает пользователей `system:`, чтобы собственные записи контроллеров сохраняли preconditions и проба не зависела от их гонок.

**Шаги и oracle.**

1. **Активация (факт 1).** Dry-run SSA на `fresh` в `withMAP` со свежими UID/RV повторяется, пока в ответе не появится маркер. Иначе NOT EXERCISED.
2. **Fresh control.** Настоящий SSA на `fresh` в обоих namespace даёт 200. В `withMAP` сохранено ровно `app.image` + маркер + revision. Так как JSON Patch применяется целиком или никак, маркер на записанном объекте показывает, что применены и остальные операции. В `control` маркера нет.
3. **SSA stale-варианты** (`stale_rv`, `stale_uid`, `recreated`; тела как в A-09).
   - `control`: отказ проходит `preconditionRefusal`, защищённые поля не меняются.
   - `withMAP`: ожидается 2xx, и записанный объект равен текущему + `app.image` + маркер + revision. Для `recreated` UID записанного объекта ≠ отправленного.
   - Если в `withMAP` отказ — вариант собирается в NOT REFUTED. Тест падает со списком всех таких вариантов.
4. **JSON Patch-варианты** (`json_rv`: `test` UID текущего и RV до сторонней записи; `json_recreated`: `test` старых UID/RV).
   - В обоих namespace ожидается 422 Invalid без causes, не решение webhook и не denial политики; записи нет.
   - Discriminator — matching fresh control: тот же patch со свежими UID/RV проходит. В `withMAP` он несёт маркер, то есть политика срабатывает и на JSON Patch.
   - 2xx у stale JSON Patch — «G-ADM 3 violated for JSON Patch test».
5. Inventory до и после совпадает.

**Мутанты и негативные фикстуры** (runner среза 4, по образцу среза 3):

| Рычаг | Ожидаемая диагностика |
|---|---|
| `a07StripRV=false` | `NOT REFUTED` для `stale_rv` и `recreated` |
| `a07CopyUID=false` | `NOT REFUTED` для `stale_uid` и `recreated` |
| оба false (политика только с маркером) | `NOT REFUTED` для всех трёх SSA-вариантов |
| `a07JSONTest=false` (без `test` UID/RV) | `G-ADM 3 violated for JSON Patch test` |
| `a07Marks=false` (нет маркера) | `NOT EXERCISED` при активации |

**Границы.**

- Один профиль: kind v1.37.0 на этом хосте.
- Политика ограничена пользователями не `system:`; MAP для всех пользователей, включая контроллеры, не испытывается.
- Mutating webhook (in-process сервер с JSONPatch) и reinvocation в срез не входят: только MAP.
- JSON Patch-наблюдение — данные для контракта, а не принятие другого формата U. Ownership и семантика SSA у него другие, решение за владельцем контракта.
- B08, B3 и B09 остаются открытыми.
