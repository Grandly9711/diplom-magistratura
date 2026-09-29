# Черновик контракта `SecureWorkload` v1alpha1, владения полями и scope/epoch

Дата: 29.09.2026. Автор: Claude. Статус: **ЧЕРНОВИК на ревью Astra; TARGET, не реализовано, не проверено.** Основание: `ADR-2026-09-29-GITOPS-SCALE.md` (далее ADR-G), `ADR-2026-09-29-ATTESTATION-INTEROP.md` (ADR-A), `ADR.md` (28.09), `AGENT-CONTEXT.md`, инварианты `README.md` I01–I24, I28–I31, ворота P01–P09 (`POTENTIAL-BUGS-AND-GATES.md`). Документ ничего не меняет в ADR; где он делает выбор, выбор помечен **[Решение-кандидат]** и требует принятия владельцем/Astra. Вопросы — в §9.

Цель вехи ADR-G «Schema/contract review»: версионированный CRD, таблица владельцев полей, scope keys + epoch/CAS с тестами конкурентного claim, явная семантика prune — **до** фиксации новой SQL-базы.

## 1. Граница и следствие из ADR-G

ADR-G §1: Argo CD применяет **только CR**; Deployment не получает Argo tracking-метку и не является каскадно удаляемым ребёнком CR (§3). Следствие: Argo не создаёт Deployment вовсе, значит **A′ — единственный writer всего защищаемого Deployment**, а исходные данные для Create должны приходить из самого CR.

**[Решение-кандидат К1]** CR несёт ограниченный шаблон Deployment (§2.1 `spec.workload`). A′ создаёт Deployment целиком (Create, I04) и после этого обновляет **только** образ точного контейнера (owned conditional SSA, I05). Любое иное изменение шаблона в новой generation CR → `Rejected` с причиной `TemplateChangeUnsupported` (v1alpha1). Отдельный Effect `UpdateTemplate` — FUTURE.

Альтернатива К1′: Deployment создаёт Argo из Git, A′ владеет только `image`. Отвергается: Argo self-heal и A′ пишут один объект, create без `image` невозможен, а tracking-метка на Deployment прямо запрещена ADR-G §3.

## 2. Спецификация CRD

Группа `aprime.pipeline-tool.dev` (плейсхолдер, выбрать владельцу), kind `SecureWorkload`, scope `Namespaced`, одна served/storage версия `v1alpha1` (ADR-G «Незакрытое»: conversion webhook не нужен до несовместимой миграции). Status — subresource.

**[Решение-кандидат К2]** CR находится в том же namespace, что и целевой Deployment; поля `target.namespace` нет. Это даёт RBAC по namespace и исключает указание чужого namespace из CR (I01/I02). Кросс-namespace цель — FUTURE.

### 2.1 `spec`

| Поле | Тип | Обяз. | Изменяемость | Смысл и проверка |
|---|---|---|---|---|
| `target.clusterIdentity` | string (`sha256:<hex>`) | да | immutable | Отпечаток зарегистрированной identity кластера (endpoint + CA/SPKI digest, I06). Controller сравнивает с identity, к которой привязаны его Observe/MutateOwned сессии; несовпадение → `Rejected/ClusterMismatch`. Имя kubeconfig context сюда не входит. |
| `target.deploymentName` | DNS-1123 name | да | immutable | Точное имя apps/v1 Deployment в namespace CR. |
| `target.container` | DNS-1123 label | да | immutable | Точный контейнер; должен присутствовать в `workload.template`. |
| `artifact.image` | string без tag | да | mutable | Репозиторий OCI. |
| `artifact.digest` | `sha256:<64 hex>` | да | mutable | Pin по digest (I09). Tag запрещён схемой. |
| `workload.replicas` | int32 ≥1 | нет | immutable в v1alpha1 | Только для Create. Если в namespace есть HPA на этот Deployment, поле игнорируется при Create и никогда не пишется A′ (см. §3). |
| `workload.selector` | labelSelector (только matchLabels) | да | immutable | Селектор Deployment (Kubernetes и так делает его immutable). |
| `workload.template` | ограниченный PodTemplate | да | immutable в v1alpha1 | Разрешённое подмножество (метки, контейнеры без `image` у целевого контейнера, ресурсы, порты, probes, env без `valueFrom.secretKeyRef` на чужие Secret — точный allowlist в §9-Q3). `image` целевого контейнера подставляет A′ из `artifact`. |
| `request.clientRequestID` | string, 1–128, `[A-Za-z0-9._:-]` | да | меняется при каждом изменении spec | CI/инициатор задаёт уникальный ID (ADR 28.09 уточнение 1). Повтор того же ID с другим spec digest → `Rejected/RequestIDReuse`. |
| `release.revision` | string (Git SHA-1/SHA-256) | да | mutable | Данные для сверки, не доказательство (ADR-G §4). |
| `release.authorizationRef` | объект (см. §5) | да | mutable | Ссылка на подписанную release authorization. Без проверенной — `Rejected/Unauthorized`. |
| `transport.profile` | enum `direct_mtls` \| `tor_exit_tls` \| `tor_onion_mtls` | да | mutable | Выбор пользователя; Advisor не меняет, fallback запрещён (AGENT-CONTEXT). |
| `deletionPolicy` | enum `Retain` \| `Decommission` | нет, default `Retain` | mutable только `Decommission→Retain` | См. §6. Переход `Retain→Decommission` в существующем CR → `Rejected/PolicyEscalation` (требует нового CR и авторизации). |

Валидация CRD-схемой (OpenAPI + CEL `x-kubernetes-validations`): immutable-поля `self == oldSelf`; формат digest; `target.container` ∈ `workload.template.spec.containers[*].name`; отсутствие `image` у целевого контейнера в шаблоне. **Схема CRD — удобство и ранний отказ, а не граница доверия:** Controller повторяет все проверки над прочитанными байтами (CR может прийти от клиента с отключённой валидацией или из старой версии CRD).

**Канонический digest spec** (`specDigest`): JCS (RFC 8785) от `spec` без `release.authorizationRef`. Используется в ключе дедупликации (§4), в release authorization (§5) и в предикате аттестации (ADR-A).

### 2.2 `status` (status subresource; пишет только A′ status adapter)

| Поле | Смысл |
|---|---|
| `observedGeneration` | generation, для которой заполнены остальные поля. Health по устаревшей generation не выдаётся (ADR-G §2, P09). |
| `operationID`, `effectID`, `attemptID` | Идентификаторы из authoritative store; корреляция, не доказательство. |
| `conditions[]` | `Accepted`, `Progressing`, `Verified`, `AttentionRequired`, `Rejected` (ADR-G §2) с `observedGeneration`, `reason`, `message`. |
| `attestation.digest`, `attestation.ref` | Digest и ссылка на DSSE envelope `VerifiedOutcomeAttestation` текущей generation. |
| `boundTarget.uid` | UID Deployment из BoundTarget (после I18); отсутствует до первого verified Create. |

Argo Lua health (ADR-G §2): `Rejected` → Degraded; `AttentionRequired` → Degraded; UNKNOWN/Progressing → Progressing; `Verified=True` **и** `attestation.digest` непуст **и** `observedGeneration == metadata.generation` → Healthy; иначе Progressing. Status — подсказка оператору; CI доверяет только офлайн-проверенной аттестации (ADR-A).

## 3. Таблица владельцев полей (P01)

Field manager A′ Executor: `a-prime-executor` (единственный). Argo CD управляет только `SecureWorkload` (spec) и не имеет tracking-метки на Deployment.

| Объект / поле | Писатель | Когда | Механизм | Отказ / конфликт |
|---|---|---|---|---|
| `SecureWorkload.spec` | Argo CD (из Git) | sync | apply CR | — |
| `SecureWorkload.status` | A′ status adapter | асинхронно после store | status subresource, повторяемая запись | повтор записи не создаёт Effect |
| `SecureWorkload.metadata.finalizers[aprime…/retain-or-decommission]` | A′ Controller | при `Accepted` | patch | см. §6 |
| Deployment — весь объект при Create | A′ Executor | `AbsentTarget` | Kubernetes **Create** (не SSA), I04 | `AlreadyExists` → re-read/re-plan |
| Deployment `metadata.labels[aprime…/owner]` (stable owner marker) | A′ Executor | Create | в теле Create | маркер один не доказывает владения (I03) |
| Deployment `metadata.annotations[aprime…/operation]` | A′ Executor | Create/Update | в теле запроса | корреляция, подделываема (ADR-A) |
| `spec.template.spec.containers[name=target].image` | A′ Executor | `OwnedTargetSnapshot` | SSA, `force=false`, field manager `a-prime-executor`, UID+resourceVersion precondition (I05) | конфликт менеджеров → `Foreign`/`AttentionRequired`, без force |
| `spec.replicas` | A′ только в Create; далее — HPA или никто | Create | в теле Create | A′ никогда не включает поле в SSA Update |
| `metadata.ownerReferences` | **никто** (запрещено ставить CR владельцем) | — | — | наличие ownerReference на CR → `Foreign` (иначе GC удалит workload при удалении CR, ADR-G §3) |
| прочие поля Deployment | A′ Create; после — никто | — | — | изменение посторонним actor обнаруживается сравнением с binding (P09), не считается автоматически `Foreign` |

Проверки P01: Argo self-heal включён, A′ обновил образ → Argo не откатывает (не управляет Deployment); посторонний manager пишет `image` → A′ SSA с `force=false` получает конфликт и уходит в `AttentionRequired`, не перезаписывает.

## 4. Поток watch → Operation и дедупликация (P03, P07)

Watch adapter (driving) на каждое событие CR строит `IntentKey = (clusterIdentity, namespace, cr.uid, cr.generation, specDigest, clientRequestID)` (ADR-G «Внутренняя архитектура») и вызывает асинхронный `SubmitIntent`. Правила:

1. Тот же `IntentKey` → тот же `operation_id`; повторный event/requeue не создаёт Effect и не делает dispatch.
2. Новая generation с новым `specDigest` и новым `clientRequestID` → новый Operation/Effect (re-plan).
3. Новая generation с тем же `clientRequestID`, но другим `specDigest` → `Rejected/RequestIDReuse` (иначе аттестация одного запроса описала бы другой spec).
4. Изменение только metadata (labels/annotations CR), без изменения generation → игнорируется.
5. Recreate CR с тем же именем → новый `cr.uid` → новый Operation; прежний BoundTarget **не** наследуется автоматически: разрешение продолжать управлять тем же Deployment требует совпадения binding (I03) — **[Решение-кандидат К3]**: переход binding к новому CR только если `target.*` совпадает и старый CR был удалён с `Retain`; иначе `Foreign`.

Status adapter пишет результат по `operation_id` идемпотентно; потеря status update не меняет authoritative store.

## 5. Release authorization (P02, P08)

ADR-G §4 требует проверяемую запись, привязанную к principal/release authority, exact revision, digest намерения, точной цели, `client_request_id` и транспорту; подпись коммита и Argo tracking не являются этим доказательством.

**[Решение-кандидат К4]** Формат — in-toto Statement/v1 в DSSE (как ADR-A, но отдельный `predicateType` `…/release-authorization/v1` и отдельный TrustDomain `release_authority` со своими эпохой/ротацией/отзывом). Subject — `artifact.digest`. Предикат (обязательные поля): `principal`, `releaseAuthorityKeyID`, `revision`, `specDigest`, `clusterIdentity`, `namespace`, `deploymentName`, `container`, `clientRequestID`, `transportProfile`, `notAfter`.

`release.authorizationRef`: `{digest: sha256:…, location: …}`. Место хранения — открытый вопрос §9-Q4 (варианты: OCI referrer к artifact digest; файл в Git на той же ревизии; Secret/ConfigMap в namespace — последний отвергается, т.к. запись в namespace ≠ полномочия).

Authorizer (логический компонент Controller, ADR 28.09 решение 4) до GuardDecision: проверяет DSSE по закреплённому bundle `release_authority`, эпоху/отзыв, `notAfter` по ClockPort, и **точное** равенство каждого поля предиката полям прочитанного CR и `IntentKey`. Любое расхождение → `Rejected/Unauthorized` до dispatch. Сохраняется в Operation как часть принятого намерения и попадает в предикат `VerifiedOutcomeAttestation`.

Негативные тесты: чужой principal; та же ревизия, другой target; тот же digest, другой `clientRequestID`; другой transport; просроченный `notAfter`; отозванный ключ release authority; подписанный Git commit без release authorization; поддельная аннотация revision.

## 6. Удаление, prune и finalizer (P04)

Finalizer `aprime.pipeline-tool.dev/lifecycle` ставится Controller при `Accepted` (после того как появился Operation), снимается только после фиксации безопасного исхода.

| `deletionPolicy` | При удалении CR (в т.ч. Argo prune) | Снятие finalizer |
|---|---|---|
| `Retain` (default) | Controller прекращает управление: в store Operation → `retained`, BoundTarget деактивируется (Deployment остаётся, owner marker остаётся). Незавершённый Attempt в UNKNOWN сначала reconciled. | После записи `retained` и завершения/классификации всех Attempt. |
| `Decommission` | Отдельный Guarded Effect `Delete` (Delete — FUTURE/OUT в THESIS, AGENT-CONTEXT) требует **отдельной** release authorization с `action=decommission`; без неё → `AttentionRequired`, Deployment не удаляется. | После verified absence (ObservationWitness) или операторской процедуры. |

Prune сам по себе полномочий не даёт (ADR-G §3). `AttentionRequired` не снимает finalizer автоматически; операторская процедура — отдельный документ (§9-Q6). Для THESIS допустим только `Retain`; `Decommission` в v1alpha1 схема принимает, но Controller всегда отвечает `AttentionRequired/DecommissionUnsupported` — **[Решение-кандидат К5]**, чтобы формат CR не менять позже.

## 7. Scope, lease, epoch, CAS (P03, I12, I17, I24)

Ключи (ADR-G «Масштабирование»; ARCHITECTURE-REPORT §4/§9):

- `ControlDomain` — административная область (одна установка A′ + её trust bundles). THESIS: 1.
- `Placement` — `(clusterIdentity, namespace, deploymentName)`; одна точная цель. Уникален в ControlDomain.
- `CoordinationScope` — единица, за которую конкурируют workers; содержит ≥1 Placement. **[Решение-кандидат К6]**: v1alpha1 — один Placement на scope (шардинг по Placement), что делает I24 простым: переназначается весь scope.

Эскиз таблиц (TARGET, не миграция; синтаксис PostgreSQL 16):

```sql
coordination_scopes(
  control_domain_id uuid, scope_id uuid primary key,
  epoch bigint not null,                -- монотонно растёт при каждом захвате
  holder_worker_id text, lease_expires_at timestamptz,  -- время БД, не worker
  version bigint not null               -- CAS
);
placements(placement_id uuid pk, scope_id uuid references coordination_scopes,
  cluster_identity text, namespace text, deployment_name text,
  unique(control_domain_id, cluster_identity, namespace, deployment_name));
```

Протокол:

1. **Claim**: `UPDATE coordination_scopes SET holder=$w, epoch=epoch+1, lease_expires_at=now()+$ttl, version=version+1 WHERE scope_id=$s AND (holder IS NULL OR lease_expires_at < now()) AND version=$v RETURNING epoch`. Нет строки → не владелец.
2. **Renew**: тот же CAS с условием `holder=$w AND epoch=$e`.
3. **Каждый переход состояния** Operation/Effect/Attempt в scope выполняется в транзакции с `SELECT … FROM coordination_scopes WHERE scope_id=$s AND holder=$w AND epoch=$e AND lease_expires_at > now() FOR SHARE`; нет строки → откат, worker прекращает работу по scope.
4. **Перед I/O**: в одной транзакции проверка п.3 + запись `may_have_been_sent` с `epoch` в строке Attempt (I12). Executor PEP повторно проверяет `epoch` непосредственно перед отправкой.
5. **Новый владелец** после захвата сначала находит Attempt с `may_have_been_sent` и без терминального исхода и классифицирует их через ObservationWitness/reconciliation; повтор того же Effect только после протокольного NO_EFFECT (I14). Blind redispatch запрещён.
6. Честная граница (I17): lease не ограждает уже отправленный Kubernetes-запрос; старый владелец мог отправить запрос до потери lease. Защита от последствий — UID/resourceVersion precondition (I05) и reconciliation, а не lease.
7. I24: переназначение scope = захват с ростом epoch; старый epoch не проходит п.3/п.4 → одновременное право мутации двух владельцев невозможно на стороне store.

Негативные тесты (кандидаты для новой SQL-базы, одноразовая PostgreSQL): два worker делают claim одновременно → ровно один; просроченный lease у живого worker → его переход отклонён; crash после `may_have_been_sent` → новый владелец не делает dispatch до классификации; повтор watch event → нет второго Operation; `now()` vs ClockPort — проверить границу (связано с B13).

## 8. Трассировка к воротам

| Ворота | Где закрывается контрактом | Чем проверять |
|---|---|---|
| P01 | §3, К1 | kind + real Argo, self-heal on |
| P02 | §5 | unit (Authorizer) + envtest |
| P03 | §4, §7 | SQL concurrency tests + envtest с двумя managers |
| P04 | §6 | envtest: delete с Retain/Decommission, prune |
| P05 | §7 (ключи), вне контракта — эксплуатация | нагрузочный профиль, после core |
| P08 | §5 | unit на каждое поле предиката |
| P09 | §2.2, §3 | envtest: stale observedGeneration; посторонний manager |
| I01–I05, I18–I20 | §2.1, §3, §4 | как в AGENT-CONTEXT |

## 9. Открытые вопросы (нужно решение до CRD-кода)

- **Q1 (К1)**: принимаем ли, что A′ владеет Deployment целиком и в v1alpha1 обновляет только образ? Если нет — как избежать двойного writer без tracking-метки?
- **Q2 (К2)**: CR в namespace цели — достаточно ли для первых сценариев?
- **Q3**: точный allowlist полей `workload.template` (Secret refs, serviceAccountName, hostPath, privileged — запретить?). Это граница мутации, решает ведущий, не Copilot.
- **Q4 (К4)**: где хранится release authorization (OCI referrer / Git / иное) и кто её выпускает в дипломном стенде?
- **Q5 (К3)**: наследование binding при recreate CR.
- **Q6**: операторская процедура снятия finalizer при `AttentionRequired`.
- **Q7 (К6)**: один Placement на scope — приемлем ли для production gate «два workloads, две реплики»?
- **Q8**: имя группы API и префикс меток/аннотаций.

## 10. Что этот документ **не** утверждает

Не описывает реализацию; никакой код, CRD или SQL из него не создан и не проверен. Не доказывает идентичность кластера (требуется enrollment по I06). Не обещает exactly-once и fencing Kubernetes API (I17). Не заменяет ADR: принятые решения-кандидаты должны быть внесены в ADR или отдельный ADR владельцем.
