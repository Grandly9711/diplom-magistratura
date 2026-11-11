# Даталогическая модель operation store — TARGET A′

Названия файлов, отсутствующих в доступной истории Git, приведены без ссылки.

Версия модели: 2026-09-12. Статус: проектная PostgreSQL-схема для M2–M3, а не описание уже реализованной БД.

Связанные файлы:

- [operation-store-target.postgresql.sql](operation-store-target.postgresql.sql) — PostgreSQL DDL обязательного объёма;
- [postgres-role-bootstrap.sql](../witness-signature-check-2026-09-28/postgres-role-bootstrap.patched-12-09-snapshot.sql) (версия исторического стенда) — шаблон privilege group roles;
- [../POSTGRES-SECURITY.md](../POSTGRES-SECURITY.md) — размещение, mTLS, шифрование, роли и backup;
- [../CRYPTOGRAPHY-KEY-COMPROMISE.md](../CRYPTOGRAPHY-KEY-COMPROMISE.md) — trust epoch и compromise recovery;
- ../diagrams/12-core-data-er.mmd — identity/runtime/planning;
- ../diagrams/16-execution-audit-er.mmd — operation/effect/attempt/audit;
- ../diagrams/17-recovery-evidence-er.mmd — recovery/budgets/evidence;
- ../diagrams/13-research-data-er.mmd — опциональное исследовательское расширение.

Легенда типов: PostgreSQL DDL использует `UUID`, `BIGINT` и `TIMESTAMPTZ`. ER-представления
показывают эти же физические типы; каноническим источником составных `UNIQUE`, partial indexes,
functions и triggers остаётся PostgreSQL DDL.

## 1. Единицы идентичности

| Поле | Смысл | Что нельзя делать |
|---|---|---|
| 'owner_instance_id' | Стабильная identity одной инсталляции контроллера | Генерировать заново при каждом запуске |
| 'store_uuid' | Identity конкретного operation store | Считать отсутствующий/пустой store новым автоматически |
| 'intent_id + revision' | Точная принятая версия намерения | Ссылаться только на номер revision без intent |
| 'operation_id' | Технический идентификатор логической операции и аудита | Использовать как ключ идемпотентности |
| 'idempotency_version + idempotency_key' | Стабильный ключ логически одинакового запроса | Включать время, run ID, epoch или attempt number |
| 'effect_id' | Один канонический внешний эффект внутри operation | Создавать новый effect для обычного retry |
| 'attempt_id' | Одна физическая попытка dispatch | Повторно использовать после терминального исхода |
| 'plan_digest' | Digest канонического плана | Вычислять из нестабильной сериализации/map order |
| 'cluster_identity_id' | Identity фактического API endpoint + CA/SPKI | Использовать имя kubeconfig context как identity |
| 'resource_id' | Логическая Kubernetes-цель GVR/ns/name | Считать её доказательством ownership |
| 'binding_digest' | Доказанное соответствие resource↔UID↔owner↔container | Сохранять без свежего verification evidence |

## 2. Группы таблиц

### 2.1 Store и active mutation coordinator

| Таблица | Назначение | Изменяемость |
|---|---|---|
| 'owner_instances' | Стабильный owner ID, который помещается в marker ресурсов | Редко изменяемая |
| 'store_metadata' | Singleton: UUID, schema version, canonicalization version | Только явные миграции |
| 'executor_epochs' | История lease/epoch исполнителей | Append + завершение epoch |
| 'executor_fence' | Singleton-проекция текущего epoch | Mutable CAS |
| 'controller_runs' | Запуски процесса и их исходы | Append + terminal state |

Гарантия: PostgreSQL row lock, lease и epoch ограничивают active coordinator к доступному store.
Они не обеспечивают exactly-once Kubernetes effect и не являются fencing token, проверяемым
удалённым Kubernetes API.

### 2.2 Cluster/session

| Таблица | Назначение |
|---|---|
| 'cluster_identities' | Канонический digest API endpoint + CA/SPKI и дополнительный incarnation signal |
| 'kube_sessions' | Immutable snapshot kubeconfig, capability и identity конкретного runtime-сеанса |

'context_label' существует только для диагностики. Перед каждой мутирующей фазой исполнитель
повторно вычисляет identity и сравнивает её с 'cluster_identity_id'.

Каждая session имеет ровно одну capability:

- 'observe';
- 'mutate_owned';
- 'bootstrap'.

В реализации это разные consumer-owned ports и разные RBAC credentials.

### 2.3 Intent и plan

| Таблица | Назначение |
|---|---|
| 'accepted_intents' | Immutable revisions: target, artifact digest, ArtifactAuthorization и Guard policy digest |
| 'resource_identities' | Нормализованный namespaced Deployment по GVR/ns/name |
| 'deployment_plans' | Канонический план с inventory digest |
| 'plan_resources' | Точные intended effects и preconditions каждого ресурса |

Для A′ допустимы только:

- 'apps/deployments';
- непустой namespace;
- точное имя workload;
- точное имя container;
- 'strategy=kubernetes_ssa';
- 'create' через атомарный Kubernetes Create;
- 'ssa_update' только после `OwnedTargetSnapshot`: fresh exact-read должен совпасть с prior active
  `resource_bindings` по cluster/resource/UID/owner/container. Один owner marker недостаточен.

'AlreadyExists' после Create означает повторный read и re-plan. Он никогда не превращается в
автоматический SSA-upsert.

### 2.4 Logical operation, effect и attempt

| Таблица | Кардинальность | Назначение |
|---|---:|---|
| 'operations' | 1 на idempotency key | Логическая команда |
| 'operation_transitions' | N на operation | Append-only история агрегатного состояния |
| 'effects' | 1..N на operation | Канонические внешние эффекты |
| 'effect_attempts' | 1..N на effect | Физические dispatch attempts |
| 'attempt_transitions' | N на attempt | Append-only FSM |
| 'guard_decisions' | Ровно 1 на attempt, дошедший до решения | Привязка разрешения к exact digests |
| 'effect_receipts' | 0..N на attempt | API response, verification или reconciliation observation |
| 'verification_evidence' | 0..N на operation | Доказательство desired state/absence/conflict |
| 'resource_bindings' | 0..1 active на logical resource | Текущая проекция доказанного ownership |

Retry — это новый 'effect_attempts' той же 'effects'. Он разрешён только после того, как предыдущая
попытка завершилась 'failed_no_effect' с 'observed_effect_status=absence_proven'.

Каждый Kubernetes-effect ссылается на точный `deployment_plans.plan_id`. Re-plan создаёт новый
Effect той же логической Operation; он не подменяет plan у прежнего attempt. Физическая DDL
разрешает временные `0..N` transitions/effects/attempts внутри транзакции, тогда как доменный
агрегат после успешного reserve должен содержать соответствующие дочерние записи.

### 2.5 Recovery knowledge и budgets

| Таблица | Назначение |
|---|---|
| 'recovery_episodes' | Один ограниченный эпизод восстановления |
| 'observations' | Fresh/stale/unknown снимки target, clock и transport outcomes |
| 'budget_accounts' | Лимиты attempts, cost, contacts и leakage |
| 'budget_reservations' | Резерв/consume/release на конкретный attempt |
| 'cooldowns' | Персистентные запреты действия до wall-clock момента |

При `dispatch_status=may_have_been_sent` contact/leakage budget считается потраченным даже при
timeout. Маркер записывается до внешнего I/O и намеренно означает возможность отправки, а не
подтверждённый сетевой send.
При 'indeterminate' резерв автоматически не возвращается.

### 2.6 Evidence

'evidence_objects' хранит только schema version, digest и ссылку на durable object. Секреты,
kubeconfig и credentials в evidence/journal не записываются. Retention evidence не должен
зависеть от TTL workload.

### 2.7 Artifact trust и компрометация ключей

| Таблица | Назначение |
|---|---|
| `trust_epochs` | Append-only история изменений доверия |
| `trust_state` | Singleton текущего trust epoch и emergency lockdown |
| `trust_policy_versions` | Неизменяемые версии правил issuer/identity/threshold |
| `signer_identities` | Public identity/key metadata и текущий status |
| `key_compromise_events` | Append-only suspected/confirmed compromise |
| `artifact_signature_evidence` | Digest signature bundle, signer и transparency evidence |
| `artifact_authorizations` | Итоговый verdict для точного artifact digest при trust epoch |
| `artifact_authorization_signatures` | Полный signer set и threshold provenance |

Закрытый ключ в этих таблицах отсутствует. При compromise атомарно создаётся новый trust epoch,
signer становится `suspected/revoked`, старые разрешения перестают быть актуальными, а связанные
active ResourceBinding переводятся в `quarantined`.

## 3. Состояния EffectAttempt

| State | Dispatch | Effect observation | Терминальное |
|---|---|---|---|
| 'proposed' | 'not_committed' | 'not_checked' | нет |
| 'reserved' | 'not_committed' | 'not_checked' | нет |
| 'executing' | 'may_have_been_sent' | 'unknown/not_checked' | нет |
| 'verifying' | 'response_received' | 'not_checked/unknown' | нет |
| 'indeterminate' | 'may_have_been_sent/response_received' | 'unknown' | нет |
| 'reconciling' | без нового dispatch | 'unknown' | нет |
| 'succeeded' | любое подтверждённое | 'effect_observed' | да |
| 'failed_no_effect' | любое | 'absence_proven' | да |
| 'reconciled_absent' | после возможного dispatch | 'currently_absent' | да |
| 'denied' | 'not_committed' | 'not_checked' | да |
| 'noop' | 'not_committed' | 'not_checked' | да |
| 'cancelled' | 'not_committed' | 'not_checked' | да |
| 'attention_required' | не определяет | 'unknown' | да |

Timeout не является `failed_no_effect`. Fresh GET с NotFound доказывает только текущую
отсутствующую цель (`reconciled_absent`), но не историческое отсутствие эффекта. После него
разрешается только новый plan/effect и новый Guard cycle. Повтор attempt того же Effect допустим
лишь при authoritative `absence_proven` либо локальной отмене до dispatch marker.

## 4. Транзакционные протоколы

### Accept revision

В одной PostgreSQL-транзакции под lock строки intent stream:

1. прочитать максимальную revision потока;
2. меньшую revision отклонить;
3. ту же revision + тот же digest вернуть идемпотентно;
4. ту же revision + другой digest отклонить как conflict;
5. большую revision вставить.

### Reserve before effect

В одной PostgreSQL-транзакции с `SELECT ... FOR UPDATE`/version CAS:

1. проверить executor epoch и lease;
2. проверить текущий trust epoch и ArtifactAuthorization;
3. найти operation по idempotency key;
4. сравнить 'request_digest' при повторе;
5. создать operation/effect при новом запросе;
6. убедиться, что нет unresolved attempt;
7. создать 'proposed' attempt;
8. записать immutable GuardDecision;
9. атомарно зарезервировать все budgets;
10. перевести attempt в 'reserved', operation — в 'active';
11. commit.

До commit внешний вызов запрещён.

### Mark dispatch

Перед внешним I/O отдельная транзакция повторно проверяет epoch и переводит:

    reserved/not_committed → executing/may_have_been_sent

Если процесс падает после commit, outcome консервативно считается 'indeterminate'.

### Complete/reconcile

Receipt и transition записываются в одной транзакции. `resource_bindings` обновляется только
вместе с `verification_evidence(verdict=matches)`, которое совпадает по operation/resource/UID/RV.
При конфликте owner/UID/cluster identity создаётся `attention_required`; автоматический retry
запрещён.

## 5. Fail-closed startup

1. Установить mTLS-соединение с `sslmode=verify-full` под runtime role.
2. Сравнить `store_uuid` с ожидаемым значением из внешней конфигурации.
3. Проверить совместимость schema/canonicalization version.
4. Заблокировать singleton fence row и получить новый lease/epoch.
5. Проверить current trust epoch и отсутствие emergency lockdown.
6. Загрузить все unresolved attempts.
7. Attempts старого epoch после возможного dispatch перевести в `indeterminate`.
8. Выполнить read-only reconciliation.
9. Только после классификации открытых attempts включить readiness.

Создание БД выполняет отдельная команда/capability 'init-store'.

## 6. Уровни обеспечения инвариантов

Схема намеренно различает три уровня:

1. **PostgreSQL DDL** — FK/CHECK/UNIQUE, partial indexes, immutable audit rows, safe-retry,
   trust epoch, ArtifactAuthorization и соответствие
   Guard context, plan/session/episode и доказательства active binding.
2. **Store adapter transaction** — атомарность current state + transition, CAS версий, резерв всех
   budget dimensions, commit dispatch marker до I/O.
3. **Domain/Kubernetes conformance suite** — допустимость FSM-переходов, canonical byte encoding,
   свежесть и server-enforced UID/resourceVersion precondition, точный mutation scope.

### 6.1 Инварианты, которые проверяет не только SQL

Следующие свойства требуют domain validation и общего conformance suite:

- допустимость конкретного перехода FSM;
- атомарность current state + append-only transition;
- сумма `behavior_probability_ppm` по немаскированным кандидатам равна 1 000 000;
- Guard decision соответствует byte-for-byte canonical plan;
- фактический cluster fingerprint совпадает перед каждым mutation;
- Kubernetes UID/resourceVersion precondition выполнен;
- поддерживаемый API server действительно отклоняет conditional SSA при неверном UID/RV;
- mutation затрагивает только разрешённые поля целевого container;
- новый attempt отсутствует, пока предыдущий indeterminate;
- evidence является свежим и получено после effect;
- секреты отсутствуют в payload/result/evidence references.

## 7. M2/M3 и optional

Обязательный объём A′:

- store/owner/epoch metadata;
- exact accepted intent revision;
- kube session + cluster identity;
- plan и exact resource precondition;
- operation/effect/attempt;
- Guard decision;
- transitions, receipts, verification evidence;
- current resource binding;
- attempts/contacts/leakage budgets;
- unknown-outcome reconciliation.

Опциональная миграция M5–M6:

- `experiment_manifests`;
- 'planner_decisions';
- полный упорядоченный 'planner_candidates';
- финализирующий `planner_choices` с digest всего candidate set;
- post-mask behavior-policy probability каждого кандидата;
- `guard_planner_bindings` только к выбранному candidate;
- `planner_outcomes` с observed success/latency/cost/contact/leakage, horizon и censoring.

Для IPS/DR одного журнала вероятностей недостаточно. Нужны реальная exploration policy,
overlap/positivity diagnostics и ограничение target policy областью support behavior policy.
Детерминированные политики с вероятностями 0/1 допустимы для on-policy/стендового сравнения, но
не создают support для контрфактической оценки альтернатив.

За рамками защиты: multi-node/region HA PostgreSQL, shared ownership, cluster-scoped resources,
Helm/Skaffold/Kompose receipts, remote status API и multi-cluster. Backup/PITR и проверка restore
обязательны как эксплуатационная защита, но не являются самостоятельным научным тезисом.

## Witness и свежесть evidence (миграция 2026-09-22)

Источник: `schema/migration-2026-09-22-witness-freshness.postgresql.sql`. Инварианты I28, I29.

### `pipeline_security.witness_keys`

Ключи независимого свидетеля. Приватный материал не хранится.

| Поле | Назначение |
|---|---|
| `witness_key_id` | Идентификатор ключа |
| `public_material_digest` | Digest открытого ключа, UNIQUE |
| `key_ref` | Ссылка на открытый ключ для офлайн-проверки подписи |
| `status` | `active`, `suspected`, `revoked`, `retired`; принимается только `active` |
| `trust_epoch` | Эпоха доверия; ключ прошлой эпохи не принимается |
| `not_before`, `not_after` | Окно действия ключа, сверяется с серверным временем |

### `pipeline_audit.observation_requests`

Challenge на получение evidence. Nonce и срок назначает сервер.

| Поле | Назначение |
|---|---|
| `observation_request_id` | Идентификатор запроса |
| `attempt_id`, `resource_id` | Попытка и цель, для которых выдан запрос; evidence для других отвергается |
| `nonce` | 32 случайных байта от `gen_random_bytes`, UNIQUE |
| `predicate_version` | Версия проверяемого предиката |
| `issued_at`, `expires_at` | Окно challenge по серверным часам |
| `state` | `issued` → `answered` либо `expired`; ответ принимается ровно один раз |

### Расширение `pipeline_audit.verification_evidence`

| Поле | Назначение |
|---|---|
| `observation_request_id` | Связь с запросом один-к-одному; обязательна для активации binding |
| `witness_key_id`, `witness_signature_digest`, `signature_ref` | Ключ и подпись Witness |
| `signed_content_digest` | Должен совпадать с `evidence_objects.content_digest` |
| `desired_state_status`, `effect_history_status`, `resource_presence` | Три независимые оси исхода |
| `witness_observed_at` | Время по часам Witness; **информационное**, в проверках не участвует |
| `received_at` | Время приёма по часам сервера; перезаписывается триггером, передать нельзя |

Запись только через `pipeline_api.submit_evidence`. Таблица append-only.

**Граница проверки.** БД гарантирует роль отправителя, действующий ключ, неиспользованный nonce,
окно challenge и привязку к попытке и цели. Криптографическую подпись Ed25519 PostgreSQL штатно
не проверяет: её проверяет Controller перед `finalize_attempt` и аудитор офлайн по `signature_ref`.
