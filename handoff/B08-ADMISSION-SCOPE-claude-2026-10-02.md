# B08 admission scope: тест-план для exact Deployment wire request К13

Дата: 02.10.2026. Автор и владелец: Claude. База `4f0bf70`. Задание: [TASK-claude-b08-admission-scope](TASK-claude-b08-admission-scope-2026-10-02.md).

Редакция 2 — 02.10.2026, ответ на ADM-01…05 и «Дополнительные границы» из [ревью Codex](REVIEW-codex-b08-admission-and-av4-2026-10-02.md). Редакция 1 имела SHA-256 `2ef4f445…`. Редакция 2.1 — 08.10.2026, только решение владельца по §5 п.1 (контракт ред. 5.4, К15). Редакция 2.2 — 14.10.2026, только строка A-12 в §2 и §8 п.5 ([WIP среза 3](WIP-claude-b08-admission-3-2026-10-14.md)). Редакция 2.3 — 14.10.2026, только строка A-07 в §2 и §8 п.3 ([WIP среза 4](WIP-claude-b08-admission-4-2026-10-14.md)). Редакция 2.4 — 14.10.2026, только строка A-13 в §2 и §8 п.5 ([WIP среза 5](WIP-claude-b08-admission-5-2026-10-14.md)). Редакция 2.5 — 15.10.2026, только решение владельца по §5 п.3 (контракт ред. 5.6, К16). Редакция 2.6 — 15.10.2026, только строка A-14 в §2 и §8 п.5 ([WIP среза 6](WIP-claude-b08-admission-6-2026-10-15.md)). Редакция 2.7 — 15.10.2026, только ссылки в §5 п.4 и §8 п.1 на [требования непрерывности профиля](ADMISSION-CONTINUITY-claude-2026-10-15.md) (кандидат, на ревью Codex). Редакция 2.8 — 15.10.2026, только решения владельца по §5 пп.1 и 4 (контракт ред. 5.7: правило проверки К15, К18, К19). Редакция 2.9 — 15.10.2026, только решение владельца по процедуре п.4 §5 (контракт ред. 5.8, К20). Редакция 2.10 — 15.10.2026, только строка A-15 в §2, строка MAP в §3 и §8 п.4 ([WIP среза 7](WIP-claude-b08-admission-7-2026-10-15.md)); формулировки уточнены по AUD7-01 ([ревью Codex](REVIEW-codex-b08-admission7-2026-10-15.md)): нет атрибуции MAP, а не «нет следов». Редакция 2.11 — 16.10.2026, только строка A-16 в §2, абзац ADM-04 в §4 и §8 п.4 ([WIP среза 8](WIP-claude-b08-admission-8-2026-10-15.md)).

Статус: **TARGET / тест-план. Все случаи ниже NOT RUN.** Код, стенд, ADR этим документом не меняются. B08 и B3 остаются открытыми. Версия — только Kubernetes v1.37.0 (kind v0.33.0, тот же node image по digest), матрица версий не расширяется.

## 0. Что уже есть и чего нет

**TESTED** без admission-политик, кроме встроенных:

- голый apiserver: 21 live-случай К13 ([ответ Codex](REVIEW-RESPONSE-codex-b08-k13-2026-10-01.md));
- kind с PSA restricted и ReplicaSet ([перепроверка](REVIEW-codex-b08-kind-recheck-2026-10-02.md)).

PSA — validating admission на Pod. Deployment она не меняет и в цепочку запросов К13 не входит.

**Не проверено.** Ни одна mutating или validating политика, matching `apps/v1 deployments`, на запросах К13 не включалась. Отсюда главный вопрос: что из B08 выдерживает admission-цепочку и какие её конфигурации делают профиль неподдерживаемым.

**Отдельная зависимость перед CRD freeze.** Ingress, defaulting и pruning самого `SecureWorkload` CR (ADR-проект §3.1) здесь не рассматриваются. CRD и verifier нет; ConfigMap-fixture этот gate закрыть не может.

**Граница лабораторного scope.** MAP, VAP и webhook на недостижимом URL — минимальный лабораторный набор. Он **не** покрывает цепочку работающего mutating webhook и reinvocation. Перенос выводов с этих surrogate на webhook-сервер не заявляется.

## 1. Гарантия и точная последовательность

Три запроса — три разных Effect. **[ред. 2, ADM-01]** Ограниченный B3 (ADR-проект Q6) охватывает exact POST Create и conditional image Update. Отдельная К13 migration в B3 не входит и сохраняет консервативный C5. Поэтому admission-случаи для C и U относятся к области B3, а для M — только к B08 и критерию миграции §1 п.2 контракта.

Для C в области B3:

- поздний POST на занятое имя даёт `AlreadyExists`;
- после внешнего удаления поздний POST может создать новый UID.

Обе части входят в ограниченный Create-профиль и не считаются нарушением.

| Шаг | Маршрут | Тело | Manager / force | Preconditions | Admission operation |
|---|---|---|---|---|---|
| C. Create | `POST /apis/apps/v1/namespaces/{ns}/deployments?fieldManager=a-prime-executor` | полный шаблон §1 К1, `replicas` есть | `a-prime-executor`, без force | нет, занятое имя → 409 `AlreadyExists` | CREATE |
| M. К13 migration | `PATCH …/deployments/{name}?fieldManager=a-prime-executor`, `application/json-patch+json` | `test` UID, RV и всей своей записи managedFields; `replace` operation → `Apply`; `remove f:spec/f:replicas` только при наличии | `a-prime-executor` | UID+RV через `test` | UPDATE |
| U. Update | `PATCH …/deployments/{name}?fieldManager=a-prime-executor&force=false`, `application/apply-patch+yaml` | полный шаблон без `replicas`, новый `app.image`, `metadata.uid`/`resourceVersion` из наблюдения | `a-prime-executor`, `force=false` | UID+RV в теле | UPDATE (PATCH в admission — UPDATE) |

**Фальсифицируемая гарантия G-ADM для профиля P** (P — зафиксированная admission-конфигурация, §4). На каждый из C/M/U:

1. **Нет записи.** Отказ (validating denial, transport failure при `failurePolicy: Fail`, stale UID/RV, удалённая или пересозданная цель) не меняет защищённые поля: spec, labels/annotations, ownerReferences, UID. Сравниваются снимки, а не generation (§6).
2. **Только намерение.** Успешная запись меняет только намеренное:
   - C — сохранённый объект равен телу плюс серверный defaulting, без иных изменений;
   - M — только своя запись managedFields;
   - U — только `app.image`.
3. **Precondition работает.** Precondition UID/RV действует при наличии P так же, как без неё. Отказ должен идти **по причине precondition**, а не из-за denial политики (A-09).

**Опровержение.** G-ADM опровергнута для P, если хоть один случай §2 даёт HTTP 2xx с изменением вне намерения или 2xx при stale/recreated цели. Тогда P — **неподдерживаемый профиль** (fail closed), а не «PASS с оговоркой».

## 2. Минимальная таблица случаев

**Объекты.** VAP — `ValidatingAdmissionPolicy` с Binding, MAP — `MutatingAdmissionPolicy` с Binding; обе `admissionregistration.k8s.io/v1`, MAP GA с v1.36 ([doc](https://kubernetes.io/docs/reference/access-authn-authz/mutating-admission-policy/)).

- **Отказ VAP требует двух настроек** ([validation actions](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/#validation-actions)). У самой политики `failurePolicy` управляет **ошибкой вычисления**. У Binding `validationActions` определяет, что делать с **ложной валидацией**. Значит, отказ даёт только Binding с `Deny`; Warn из A-01 — индикатор вызова, а не gate.
- **Webhook-конфигурации** указывают на **недостижимый** URL, поэтому сервер webhook и образ не нужны.

**Matching.** Все политики ограничены:

- `matchConstraints`: `apps/v1 deployments`;
- namespaceSelector по одноразовой метке тестового namespace.

**Обозначения.**

- «Protected» — spec и защищённая metadata.
- «Fresh control» — тот же запрос с тем же телом и свежими UID/RV; отличаются только preconditions.
- «Слой» — где действует гарантия.

| ID | Шаг | Конфигурация (одна на случай) | Oracle | Control | Meaningful mutant | Слой |
|---|---|---|---|---|---|---|
| A-01 | C, M, U | VAP (`failurePolicy: Fail`) с выражением, всегда false; Binding `validationActions: [Warn]`; matching = наш namespace. **Только индикатор вызова, не security gate** | Каждый ответ 2xx содержит Warning с именем политики; G-ADM п.2 выполнена | Тот же запрос в namespace без метки — Warning нет | Selector не совпадает → Warning нет → oracle «не вызвана» падает | wire + admission |
| A-02 | U | VAP `failurePolicy: Fail`, Binding `validationActions: [Deny]`, `matchConditions`: отказ, если `app.image` = запрещённый digest X | 4xx Status с именем политики; protected без изменений. Разрешённый digest Y проходит | A-01 доказывает вызов; Y доказывает, что fixture не malformed | Binding `[Warn]` вместо `[Deny]` → запись X прошла → oracle падает. **[ред. 2, ADM-02]** Тот же мутант доказывает, что `Fail` без `Deny` не gate | wire + admission |
| A-03 | U | Webhook `failurePolicy: Fail`, URL с закрытым портом | Отказ с ошибкой вызова webhook (имя в тексте), protected без изменений. **Это не B09 NO_EFFECT**: для A′ ответ классифицируется отдельно (§3) | Та же конфигурация с `Ignore` → запрос проходит (доказывает matching) | `Ignore` вместо `Fail` → oracle «нет записи» падает | wire + admission |
| A-04 | U | Webhook `Fail`, недостижимый адрес (blackhole), `timeoutSeconds: 1` | Отказ по timeout вызова webhook отличим по тексту от A-03; нет записи | Повтор с `timeoutSeconds: 1` и `Ignore` → проходит примерно через 1 с | Request `?timeout=` меньше webhook timeout → ответ 504; oracle обязан пометить его UNKNOWN, а не «нет записи» | wire + transport |
| A-05 | U | Webhook `Ignore` на недостижимый URL **плюс** VAP из A-02 (Deny) | Ignore пропускает webhook, VAP всё равно отказывает: validating-гарантия не зависит от упавшего webhook | — | Валидацию переносят только в webhook с `Ignore` → запрещённый digest проходит → **P неподдерживаем** | admission-профиль |
| A-06 | C, U | MAP `JSONPatch`: replace `sidecar.image` (по отдельности: target image; label `aprime…/owner`; добавить ownerReference) | **Ожидаем опровержение G-ADM.** 2xx, но protected ≠ намерению. Фиксируются managedFields (H1, §5) и признаки вызова | A-01 и тот же запрос без MAP — protected = намерению | Oracle сравнивает только ответ, а не свежий GET, или только `app.image` → должен быть пойман | wire + admission |
| A-07 | U | **[ред. 2.3] Ожидаемое опровержение.** MAP на Deployment UPDATE (не `system:` пользователи): `remove /metadata/resourceVersion`, `replace /metadata/uid` ← `oldObject.metadata.uid`, маркер-аннотация. SSA U со stale RV, чужим UID и UID/RV пересозданной цели; те же stale UID/RV в `test` JSON Patch | Активация: маркер в ответе dry-run U, иначе **NOT EXERCISED**. Под MAP каждый stale SSA U даёт 2xx и записывает текущий объект + `app.image` + маркер (для пересозданной — в объект с другим UID): **G-ADM п.3 опровергнута**, профиль неподдерживаемый. Отказ хоть одного — NOT REFUTED. Stale JSON Patch `test` → 422 без записи и под MAP | Fresh U проходит с маркером; без MAP те же stale U отвергнуты по precondition (предикат A-09); тот же JSON Patch со свежими UID/RV проходит | `a07StripRV=false` → NOT REFUTED stale_rv, recreated; `a07CopyUID=false` → stale_uid, recreated; оба → все три; `a07JSONTest=false` → JSON Patch записан; `a07Marks=false` → NOT EXERCISED | wire + admission |
| A-08 | U | Профиль меняется между Observe и записью: барьер создаёт MAP из A-06 после снимка §4, до отправки U, и удаляет её после | Снимки «до» и «после» **могут совпасть** (ADM-04), а запись уже изменена MAP → раунд демонстрирует, что digest не обнаруживает такой drift. Вывод — только про границу, не PASS | Без барьера protected = намерению | Harness считает совпадение снимков доказательством неизменности → раунд засчитан → должен падать | harness + Witness (TOCTOU) |
| A-09 | U | Профиль: A-01 + A-02 (Deny на X) + A-03(`Ignore`). Тело всегда с **разрешённым** digest Y | **[ред. 2, ADM-05]** Fresh control с тем же телом проходит цепочку (200, изменён только `app.image`). Затем stale UID, stale RV, `missing`, `recreated` — отказ по причине precondition: 409 Conflict без causes либо отказ UID-precondition. Отказ VAP, malformed body или FieldManagerConflict считаются **FAIL «не та причина»**, не PASS | Тот же набор без P (TESTED) | Без UID/RV в теле → 200 → oracle падает | wire + admission |
| A-10 | M | MAP на UPDATE, добавляющая label/annotation (срабатывает и на JSON Patch миграции) | Критерий миграции (прежние spec и защищённая metadata) нарушен → migration неподдерживаема при P | M без MAP (TESTED) | Oracle миграции проверяет только `operation=Apply` → мутант проходит | wire + admission |
| A-11 | M | VAP Deny (Binding `[Deny]`) на UPDATE deployments при метке namespace | 4xx Status с именем политики; своя запись managedFields осталась `Update`, protected без изменений; следующий U не планируется (контракт §1 п.2) | Тот же M без политики → проходит (TESTED); A-01 на M доказывает вызов | Binding `[Warn]` → миграция прошла → oracle «нет записи» падает | wire + admission |
| A-12 | U | **[ред. 2.2]** Validating webhook `Fail` с работающим сервером в процессе теста на адресе хоста в docker-сети стенда (как тарпит A-04), CA теста в `caBundle`. Решение только по `app.image`: X → `allowed:false` 403 с маркером; Z → `allowed:false` 409 `Conflict` с текстом RV-отказа; иначе `allowed:true` | X: отказ — решение webhook (префикс `admission webhook "<hook>" denied the request` и маркер), не сбой вызова; protected без изменений; сервер получил этот запрос (факт 2). Z при свежих UID/RV: 409 `Conflict` доходит до клиента, а `preconditionRefusal` обязан его отвергнуть — код и reason задаёт webhook | U на разрешённый digest проходит, меняется только `app.image`, сервер видел вызов | `a12Decides=false` → X записан; `a12Answers=false` → сбой вызова вместо решения; `preconditionRefusal` без проверки префикса → Z принят за `stale_rv` | wire + admission |
| A-13 | U | **[ред. 2.4] Ожидаемое опровержение.** Mutating webhook `Fail` на Deployment UPDATE (не `system:` пользователи), сервер в процессе теста, как у A-12. Ответ `allowed:true` с JSON Patch по `oldObject`: `remove /metadata/resourceVersion`, `replace /metadata/uid` ← UID `oldObject`, маркер-аннотация. Варианты и запросы — как у A-07 | Активация: маркер в ответе dry-run U, иначе **NOT EXERCISED**. Под webhook каждый stale SSA U даёт 2xx и записывает текущий объект + `app.image` + маркер, и сервер видел этот запрос (факт 2): **G-ADM п.3 опровергнута**, профиль неподдерживаемый, а конфигурация webhook не показывает, какие пути он меняет. Отказ хоть одного — NOT REFUTED. Stale JSON Patch `test` → 422 без записи, и сервер **не видел** запроса | Fresh U проходит с маркером; без webhook те же stale U отвергнуты по precondition (предикат A-09); тот же JSON Patch со свежими UID/RV проходит и доходит до сервера | `a13StripRV=false` → NOT REFUTED stale_rv, recreated; `a13CopyUID=false` → stale_uid, recreated; оба → все три; `a07JSONTest=false` → JSON Patch без `test` доходит до сервера; `a13Marks=false` → NOT EXERCISED | wire + admission |
| A-14 | U | **[ред. 2.6] Цепочка мутаторов с reinvocation.** MAP (`reinvocationPolicy: IfNeeded`, не `system:`) снимает RV, подставляет UID из `oldObject`, пишет маркер `after-webhook`/`before-webhook`; после неё mutating webhook (сервер в процессе теста) добавляет свой маркер. Namespace `safe`: снятие RV условное (`has(…) ? [remove] : []`); `unsafe`: безусловное; `control`: без мутаторов. SSA U: fresh, stale RV, чужой UID, пересозданная цель | Активация: в `safe` dry-run U даёт оба маркера и `after-webhook` (политика вызвана повторно), в `unsafe` — 403 с JSON Patch-ошибкой политики, иначе **NOT EXERCISED**. Webhook видит маркер политики и объект без RV (порядок: MAP раньше webhook). `safe`: каждый stale U записан (**G-ADM п.3 опровергнута и при reinvocation**); отказ — NOT REFUTED. `unsafe`: каждый U, включая fresh, отказывает 403 по ошибке политики, без записи; `preconditionRefusal` такой отказ не принимает | `control`: stale U отвергнуты по precondition, fresh записан, webhook не вызван | `a14Reinvoke=false` → NOT EXERCISED `safe`; `a14StripRV=false` → NOT REFUTED stale_rv, recreated; `a14GuardAll=true` → NOT EXERCISED `unsafe`; `preconditionRefusal` принимает любой Status → policy error принят за stale_rv; `a14Marks=false` → NOT EXERCISED | wire + admission |
| A-15 | U | **[ред. 2.10] Audit-признаки MAP и webhook.** Стенд с audit (`B08_AUDIT=1`: запись Deployments от identity proxy, RequestResponse, stdout apiserver). Namespace с политикой A-07 (снимает RV, подставляет UID, пишет маркер), с webhook A-13 (то же) и `control`. SSA U: fresh и stale RV. Каждый ответ сопоставляется со своим событием audit по заголовку `Audit-Id` | Webhook: `mutation.webhook.admission.k8s.io/round_0_index_N` с его именами и `mutated:true` и `patch.webhook.admission.k8s.io/round_0_index_N` с patch, где есть `remove /metadata/resourceVersion`. MAP: в событии нет аннотаций, кроме `authorization.k8s.io/*`, и нет имени политики или binding, хотя маркер политики в записанном объекте доказывает мутацию этого запроса. Эффект и маркер видны в `responseObject`, но событие не связывает их с политикой; stale RV в `requestObject` и 200 без прежнего состояния не отличить от обычной записи. Атрибуция политики в событии — **опровержение**; нет события или записи — NOT EXERCISED | `control`: stale U отвергнут по precondition, без admission-аннотаций; fresh записан; webhook вызывается только в своём namespace | `a15AuditID=false` → NOT EXERCISED (нет события); поиск следа ищет и ключ маркера → «след политики»; `a13StripRV=false` → patch-аннотация без `remove` | wire + admission + audit |
| A-16 | U | **[ред. 2.11] Audit записей admission-объектов против трассы A-08.** Стенд с audit (`B08_AUDIT=1`, с ред. 2.11 политика пишет и все записи `admissionregistration.k8s.io` от любых пользователей). Устойчивая VAP в каждом снимке. **Прямая трасса (A-08):** снимок → создать MAP с маркером и binding → K13 Update под ней → удалить обе → снимок. **Обратная:** создать и дождаться действия → удалить обе (200) → снимок → сразу K13 Update → снимок | Прямая: снимки равны, но audit обрамляет запись — revision создания ниже revision Update, удаления получены после его завершения. Обратная: снимки равны и политики не содержат, audit ставит оба удаления раньше получения Update и не содержит записей admission-объектов между ними, а Update и сохранённый объект несут маркер удалённой политики. Немутированный обратный Update — NOT EXERCISED | `control` (тот же selector): после прекращения действия политики Update не мутирован | `a16Window=false` (ждать прекращения действия до обратного Update) → NOT EXERCISED; `a16Trust=true` (снимки и audit приняты за доказательство) → «A-16 detector accepted» | wire + admission + audit |

Для `missing` в A-09 учитывается create-capable SSA. Тело stale U с UID на отсутствующем имени должно быть отвергнуто, а не создать объект. Полное тело валидно, что подтверждено fresh control.

Явный `allowed:false` от **webhook-сервера**, в отличие от in-process VAP Deny, требует своего сервера с TLS. Это отдельное расширение, не минимальный срез: VAP Deny покрывает семантику явного отказа, A-03/A-04 — транспортные отказы. **[ред. 2.2]** A-12 ставит сервер в процесс теста, образ не нужен.

## 3. Лог вызова и различение исходов

**Доказательство вызова** на matching fresh control:

- **VAP** — Warning от A-01 с именем политики на том же запросе; positive control — тот же запрос вне selector.
- **MAP** — наблюдаемая мутация в свежем GET плюс control без MAP. Audit-аннотации `mutation.webhook.admission.k8s.io/round_*_index_*` и `patch.webhook.admission.k8s.io/*` документированы для webhook; для MAP их нужно проверить live. **[ред. 2.10, A-15]** На v1.37.0 MAP в audit своих аннотаций не оставляет и по имени не упоминается, хотя эффект её мутации виден в `responseObject`: в разведке — ни на уровне Metadata, ни Request, ни RequestResponse, при мутации, без изменения объекта, при снятии RV, при reinvocation; в приёмке — на RequestResponse. Имя политики появляется только в `responseStatus.message`, когда она отказывает. Доказательство вызова MAP остаётся прежним.
- **Webhook на недостижимом URL** — текст ошибки «failed calling webhook "<name>"» в Status; control с `Ignore`.

**[ред. 2] Стадии разделяются.** Возможны три разных факта:

1. matching fresh control доказал, что политика вызывается;
2. на конкретном запросе зафиксирован реальный вызов;
3. запрос отвергнут **до** фазы admission.

UID/RV-отказ может наступить раньше admission. Тогда отсутствие Warning на stale-запросе не делает wire-пробу неуспешной, если (1) выполнено на том же профиле. Если не выполнено даже (1), случай — **NOT EXERCISED**, а не PASS. В evidence для каждого запроса записывается, какой из трёх фактов наблюдался.

**Различение отказов** ([dynamic admission](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)):

- явный отказ VAP или webhook (`allowed:false`) — решение политики;
- ошибка или timeout вызова webhook обрабатывается по `failurePolicy`: `Fail` отказывает, `Ignore` пропускает; для webhook v1 по умолчанию `Fail`, timeout по умолчанию 10 с.

Oracle различает их по Status (`reason`, `message`, `details.causes`). Класс сохраняется в evidence, в одну «ошибку» они не сливаются.

**`failurePolicy` ≠ B09.** Отказ admission до записи даёт «нет записи» только при окончательном ответе сервера. 504 `Timeout`, непроверенные 5xx и ответ, сгенерированный proxy, — UNKNOWN (ADR-проект ред. 5, AV4-01). В остановленной WIP-пробе 504 с последующей записью наблюдался, но это не принятое evidence: raw B и итоги ручных прогонов не сохранены ([WIP](WIP-claude-b08ext-ambiguity-2026-10-02.md)). A-04 запускается с request timeout меньше и больше webhook timeout, и oracle обязан отличать эти исходы.

## 4. Фиксация admission chain

**Inventory до и после каждого раунда** (Observe, только чтение):

- `ValidatingWebhookConfiguration`, `MutatingWebhookConfiguration`, `ValidatingAdmissionPolicy` + Binding, `MutatingAdmissionPolicy` + Binding;
- для каждого объекта: имя, UID, RV, generation и SHA-256 канонического JSON `spec`/`webhooks`. Отдельно сохраняются rules, namespaceSelector, objectSelector, matchConditions, `failurePolicy`, `validationActions` у Binding, `reinvocationPolicy`, `sideEffects`, `timeoutSeconds`, `matchPolicy`, `clientConfig` (для webhook — URL или service; образ и версия, если есть сервер);
- встроенные плагины admission kind по умолчанию и `--enable-admission-plugins`, если задан (из manifest стенда);
- PSA-метки namespace.

**Digest профиля** = SHA-256 отсортированного inventory. Это **детектор части изменений**, не доказательство неизменности.

**[ред. 2, ADM-04] Граница.** Совпадение снимков до и после не доказывает, что политика не менялась между ними. Трасса «добавить MAP → запрос → удалить MAP» оставляет одинаковый inventory (A-08). Один manifest snapshot не даёт неизменности policy между read и write. Ни наблюдение, ни RBAC, ни сверка digest эту TOCTOU-границу не закрывают. Требуется отдельная предпосылка стабильности (§5, п.4), которая пока **не определена и открыта**. **[ред. 2.11, A-16]** Audit записей admission-объектов прямую трассу A-08 обрамляет, обратную — нет. На v1.37.0 удалённая MAP или её binding действует ещё около секунды после успешного DELETE (разведка: не меньше 131 и 189 последовательных запросов подряд после ответа DELETE ещё мутированы, первый немутированный ответ — через 969–999 мс, 20 из 20 раундов для каждого; включение после создания — около 0,7 с). Update через ~20 мс после удаления мутирован, хотя оба снимка политику не содержат, а audit ставит удаление раньше записи. Поэтому интервал непрерывности должен начинаться раньше первого снимка на задержку распространения конфигурации admission, которую API не показывает. Для удалённой webhook-конфигурации такого окна в разведке не наблюдалось (0 из 30 при ~9 мс).

## 5. Неподдерживаемые случаи и кандидат безопасного профиля

**Почему HTTP 200 не доказывает exact scope.** Mutating admission выполняется до записи и до validating ([doc](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)). Ответ 200 на U, после которого sidecar, image или owner metadata изменены сервером, означает: запись уже выполнена вне намерения.

- **Witness обнаруживает, но не предотвращает.** Поздняя проверка ObservationWitness выявит отклонение, но не отменит запись.
- **Hold остаётся.** Отклонение даёт AttentionRequired; hold не снимается.

**Гипотеза H1 (проверить в A-06).** Изменения mutating admission в SSA-запросе записываются в managedFields под менеджером запроса (`a-prime-executor`).

- **[ред. 2] Что managedFields показывает.** Только управление полями, а не удостоверенную identity writer. Actor и причинность из одного manager не выводятся.
- **Последствие для следующего Update** тоже не постулируется. Update строится из неизменного intended template, и его поведение после server-side мутации — вернёт ли он значение шаблона, получит ли конфликт или будет снова мутирован — требует отдельного wire-теста.

**[Кандидат решения, не принятое enforcement] Предпосылки поддерживаемого профиля P\*.** Пункты 1–3 — свойства конфигурации. П.4 — отдельная предпосылка стабильности, п.5 — детекторы. Ни один пункт не заменяет другой.

1. **Нет mutating admission.** Ни одна mutating-политика (webhook или MAP), matching `apps/v1 deployments` CREATE/UPDATE в целевых namespace, не допускается. Минимальный вариант — ни одной. **[ред. 2.1] Принят владельцем 08.10.2026** в варианте «в целевых namespace» (контракт ред. 5.4, К15). Это предпосылка профиля, а не enforcement. **[ред. 2.8]** Правило проверки matching принято владельцем 15.10.2026 (контракт ред. 5.7, AR-02): исключение только по `kubernetes.io/metadata.name` или rules без deployments.
2. **[ред. 2, ADM-02] Обязательная validation действительно отказывает.**
   - Webhook: `failurePolicy: Fail`.
   - VAP: `failurePolicy: Fail` у политики **и** Binding с `validationActions`, содержащим `Deny`.
   - Для обоих: доказанное покрытие matching (A-01) и activation control (A-02 с разрешённым и запрещённым digest).

   Политика с `Ignore` или Binding только с `Warn`/`Audit` в расчёт гарантии не входит.
3. **RBAC.** Создавать и менять admission-объекты может только принципал вне runtime A′. Это **ограничивает** круг writer, но не исключает ADM-04: разрешённый platform writer может выполнить трассу A-08. **[ред. 2.5] Принят владельцем 15.10.2026** (контракт ред. 5.6, К16). Это предпосылка профиля, а не enforcement.
4. **[ред. 2, ADM-04] Стабильность профиля — самостоятельная предпосылка, открытая.** Окно стабильности должно покрывать возможное I/O **всех** потенциально поздних Attempt (late-set), включая запросы A, уже прошедшие PEP, а не только новый dispatch.
   - **Кандидат процедуры изменения admission:** сначала выключить B3 и новые dispatch в затронутых ControlDomain/Placement, затем получить completion/stop proof для всего late-set либо отдельное доказательство совместимости нового профиля, и только потом менять admission.
   - **Это требование, не созданный stop/fencing protocol.** Пока основание стабильности не принято, B3 не включается.
   - **[ред. 2.7]** Требования admission-стороны к непрерывности P0/P1 — [AR-01…10](ADMISSION-CONTINUITY-claude-2026-10-15.md), процедура остановки — [кандидат Codex](B3-ADMISSION-CHANGE-PROTOCOL-codex-2026-10-15.md). Оба — кандидаты на взаимном ревью, не принятое основание.
   - **[ред. 2.8]** Решения владельца 15.10.2026 после взаимного ревью: первый профиль исключает политики с `authorizer`, `namespaceObject` и params (К18), кандидат К17 отложен; внеплановая смена — incident SuspendedUntrusted без автоматического возобновления (К19). Основание стабильности для B3 этим **не принято**: процедура остаётся кандидатом, AC/CT — NOT RUN.
   - **[ред. 2.9]** Процедура Codex принята владельцем 15.10.2026 как проект первого профиля (контракт ред. 5.8, К20): смена admission только после доказанного завершения late-set. Это не реализация и не приёмка: store, verifier, interlock и recovery не созданы, AC/CT — NOT RUN, B3 выключен.
5. **Детекторы (диагностика, не proof).** Digest профиля пишется в Attempt до marker. Observe сверяет его перед dispatch, Witness — после. Несовпадение → AttentionRequired, hold не снимается, release по B3 запрещён ([AV4-02](REVIEW-claude-adr-v4-b3-gates-2026-10-02.md)). Совпадение ничего не доказывает (A-08).
6. **Dry-run (опционально, ранний отказ).** Server-side dry-run того же U (`dryRun=All`) перед записью сравнивает возвращённый объект с намерением. Это не доказательство: TOCTOU сохраняется, webhook с `sideEffects` или с иным поведением на dry-run может отличаться.

Решение о P\* принимает владелец. **[ред. 2.1]** П.1 принят 08.10.2026: профиль с mutating admission на Deployment в целевых namespace не поддерживается. **[ред. 2.5]** П.3 принят 15.10.2026 (К16). Пп.2, 4–6 остаются кандидатами.

## 6. Oracle при записях controllers

**[ред. 2, ADM-03] Generation — вспомогательный сигнал, а не счётчик.** В v1.37.0 `deploymentStrategy.PrepareForUpdate` повышает generation при изменении spec **или** annotations ([strategy.go:117–123](https://github.com/kubernetes/kubernetes/blob/v1.37.0/pkg/registry/apps/deployment/strategy.go)). `deploymentStatusStrategy.PrepareForUpdate` сбрасывает только spec и labels (там же, :171–177). Значит, annotations, изменённые через `/status`, не повышают generation. Следствия:

- generation может вырасти без изменения image (annotation-only Update);
- annotation может измениться без роста generation (через status subresource).

Поэтому «generation +1» не доказывает ровно одну spec-мутацию и не используется как основной oracle.

**Что сравнивается.**

- **Снимки.** Отдельные снимки spec и protected metadata через свежий GET после стабилизации (`settled`: `observedGeneration` = generation, два одинаковых RV).
- **Классы записей.** Status, annotation и spec записи различаются по managedFields (manager, operation, subresource) — как индикатор управления полями, не identity.
- **Negative case.** Annotation-only Update не считается изменением image.

**Маска revision.** Аннотацию `deployment.kubernetes.io/revision` пишет Deployment controller. Её исключение из сравнения допустимо **только** в случаях, где ни одна политика профиля не может затронуть annotations. В A-06 (label/annotation) и A-10 маска не применяется. Там значение revision сверяется с ожидаемой последовательностью controller, иначе раунд INCONCLUSIVE: маска без происхождения скрыла бы мутацию admission.

**Классификация исходов.**

- **FAIL.** Изменение protected поля, которое не объясняется намерением запроса и ожидаемой записью controller.
- **INCONCLUSIVE.** Параллельная сторонняя запись spec в окне раунда; отсутствие признака вызова на fresh control (§3); revision вне ожидаемой последовательности при наличии политики, затрагивающей annotations.
- INCONCLUSIVE не засчитывается ни в PASS, ни в FAIL и требует повтора.
- Изменение RV от controller не считается ни записью отклонённого запроса, ни PASS.

## 7. Lifecycle будущей fixture (сейчас не исполнять)

- **Стенд.** Только свежий kind через `scripts/b08-kind-stand.sh up` с новым `B08_STAND_DIR`, без ambient kubeconfig, proxy на loopback. Admission-объекты кластерные, поэтому чужой кластер исключён самим скриптом.
- **Именование и scope.** Каждый admission-объект получает имя с nonce раунда и namespaceSelector на одноразовую метку тестового namespace; rules — только `apps/v1 deployments`. Webhook-конфигурации указывают только на недостижимые адреса, исходящих вызовов наружу нет.
- **Очистка.** Объекты удаляются по UID precondition в `t.Cleanup`, webhook-конфигурации — первыми: `Fail`-webhook с ошибочным selector может блокировать удаление namespace. Затем стенд — `down --purge`.
- **Evidence.** Хранится вне state dir: inventory до и после, тела запросов и ответов (raw), Warning-заголовки, снимки spec и protected metadata до и после, source hashes, manifest стенда. Kubeconfig, сертификаты и ключи не копируются.

## 8. Открытые вопросы

1. **Стабильность admission** для всего late-set (§5 п.4): процедура изменения и её proof не определены. **[ред. 2.7]** Кандидаты: [процедура Codex](B3-ADMISSION-CHANGE-PROTOCOL-codex-2026-10-15.md) и [требования AR-01…10](ADMISSION-CONTINUITY-claude-2026-10-15.md); не приняты.
2. **H1** и поведение следующего Update после server-side мутации — только live.
3. **A-07:** допустимость MAP JSONPatch для `metadata.resourceVersion`/`uid` и достижимость фазы. **[ред. 2.3]** Обе операции допустимы и достигают записи на kind v1.37.0: SSA preconditions из тела проверяются после mutating admission. `test` JSON Patch — до неё. Mutating webhook и MAP для системных пользователей не испытаны.
4. **Audit-признаки MAP** (§3). **[ред. 2.10]** Ответ — A-15: атрибуции MAP в audit нет, у webhook есть документированные `mutation`/`patch`. Поэтому audit как детектор после факта называет webhook и его patch, но не MAP. Эффект мутации MAP виден в `responseObject`, но связать его с политикой можно только по сведениям о профиле; устаревший RV из одного события не виден, нужно прежнее состояние объекта. Audit записей самих admission-объектов (A-08) не испытан. **[ред. 2.11]** Испытан в A-16: трассу A-08 ловит, удалённую, но ещё действующую политику — нет (§4).
5. **Webhook-сервер:** `allowed:false` — A-12 (ред. 2.2). **[ред. 2.4]** Mutating webhook с JSON Patch — A-13: снимает те же preconditions, что MAP в A-07, а stale `test` JSON Patch отказывает до вызова webhook. **[ред. 2.6]** Порядок и reinvocation — A-14: MAP вызывается раньше webhook и повторно после его изменения; снятие preconditions в такой цепочке сохраняется, а безусловный `remove` RV на повторном вызове отказывает любой U по ошибке политики, не по precondition. Webhook для системных пользователей и порядок нескольких webhook в приёмке — по-прежнему отдельное расширение (два webhook наблюдались только в разведке среза 6).

## 9. Следующий минимальный срез после согласования

Один срез: `conformance/b08ext/admission_test.go` на kind v1.37.0 со случаями **A-01, A-02, A-03, A-06 (только sidecar), A-09 с fresh control и A-11**.

**Критерий приёмки:**

- A-01 — вызов доказан;
- A-02, A-03, A-11 — G-ADM п.1 выполнена, мутант Warn/Ignore падает;
- A-06 — G-ADM **опровергнута**, H1 подтверждена или опровергнута;
- A-09 — fresh control проходит, а каждый stale-вариант отвергнут по причине precondition.

A-07 отложен до доказанной стадии и control. A-04, A-05, A-08, A-10 — следующий шаг.

Владелец кода — Claude, независимое ревью — Codex. Начинать только после снятия пользователем запрета на код. [WIP](WIP-claude-b08ext-ambiguity-2026-10-02.md) сохраняется вне приёмки.
