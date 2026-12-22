# Каталог решений и исторических протоколов

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../README.md) · [Справочник модулей](../docs/wiki/modules.ru.md)

Каталог даёт маршрут от даты и вопроса до решения, отчёта и соответствующего снимка Git. Он помогает отличить проектное требование от измеренного результата.

**Что проверить**

При цитировании укажите ревизию и условия прогона. Действующие команды собраны в справочнике процессов текущей ветки.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Владелец решения | Команда получает только полномочия, предусмотренные её ролью. В архитектурной схеме отдельно показаны источник запроса, наблюдатель и потребитель результата. |
| Ревизия и подтверждение | Проектное решение описывает требование. Ссылка на код и протокол с указанной версией позволяют проверить состояние реализации. |

Реализация · [ARCHIVE.md](ARCHIVE.md)

Проверка или материалы · [INTEGRATION-all-work-2026-10-29.json](INTEGRATION-all-work-2026-10-29.json)

[Определения](../docs/wiki/entities.ru.md#identifiers) · [Алгоритм](../docs/wiki/workflows.ru.md#layers)

<a id="record"></a>

<a id="uml-и-даталогическая-модель-pipeline-tool-a"></a>

## UML и даталогическая модель pipeline-tool A′

Названия файлов, отсутствующих в доступной истории Git, приведены без ссылки.

Версия: 2026-09-12<br>
Назначение: демонстрация преподавателю, согласование архитектуры и канонический контекст для агентов.

Быстрый вход: единый атлас всех диаграмм (`ALL-DIAGRAMS.md`), сценарий демонстрации (`PRESENTATION-NOTES.md`), [контекст для агентов](../docs/wiki/records/handoff/AGENT-CONTEXT.ru.md), реализационные ссылки (`REFERENCES.md`) и сводная ревизия PostgreSQL/crypto/схемы №03 (`ARCHITECTURE-REVISION-2026-09-12.md`).

Научный вектор:

> Метод безопасного восстановления доставки подписанных OCI-артефактов в Kubernetes при
> избирательном нарушении сетевой доступности.

Архитектурный стиль — Hexagonal Architecture / Ports and Adapters поверх цикла MAPE-K. Главный GoF-паттерн целевого научного ядра — State; дополнительно применяются Strategy, Command и Adapter. Если в коде останется только `switch`/таблица переходов без объектов состояния, это нужно честно называть явной FSM, а не реализацией GoF State.

<a id="1-статусы-модели"></a>

### 1. Статусы модели

| Маркер | Значение |
|---|---|
| AS-IS | Подтверждённое текущее состояние. По исходным документам реализованы M0.1, M0.3a и M0.5 |
| PROPOSED-OLD | Ранее предложенное решение, которое не считается реализацией |
| TARGET-A′ | Обязательная целевая архитектура для тезиса A′ |
| OPTIONAL | Включается только при наличии времени и необходимости эксперимента |
| FUTURE/OUT | Известное расширение, не обязательное для защиты |

Все диаграммы ниже изображают TARGET-A′, если прямо не указано иное.

Каноничны 22 файла `diagrams/*.mmd`. Их исходники вшиты блоками кода в [[ALL-DIAGRAMS]] и рендерятся Obsidian непосредственно из текста; каталога с растровым экспортом в репозитории нет. При необходимости SVG для печати собирается `render-diagrams.sh` из `diagrams/*.mmd` и в репозиторий не коммитится.

<a id="2-что-считать-канонической-архитектурой"></a>

### 2. Что считать канонической архитектурой

Основная типизированная цепочка:

    TargetSpec
      → KubeSession
      → TargetResolution
      → ActionPlan
      → GuardDecision
      → AuthorizedCommand
      → ExecutionReceipt
      → VerificationEvidence
      → BoundTarget

Охрана — точка принятия политических решений без гражданства. Состояние принадлежит Operation/EffectAttempt FSM и operation store. Executor является Policy Enforcement Point и принимает только AuthorizedCommand.

`OwnedTargetSnapshot` и `BoundTarget` — разные типы. Первый является предэффектным результатом fresh read, совпавшим с prior trusted `ResourceBinding`; второй — постэффектная проекция, создаваемая только из `VerificationEvidence(matches)`.

Создание и обновление имеют разные протоколы:

- AbsentTarget → Kubernetes Create с owner marker;
- AlreadyExists → повторное чтение и новый plan, но не SSA-upsert;
- OwnedTargetSnapshot → conditional SSA только разрешённых полей, dedicated field manager, `force=false`, UID и resourceVersion внутри server-enforced request;
- Foreign/Ambiguous/Unsupported → fail closed до mutation.

Retry создаёт новый EffectAttempt внутри прежних Operation и Effect только после authoritative `NO_EFFECT`. Текущий `NotFound` доказывает лишь `CURRENTLY_ABSENT`; продолжение после него требует нового Plan/Effect и Guard cycle. Indeterminate outcome всегда сначала проходит только для чтения reconciliation.

<a id="3-каталог-диаграмм"></a>

### 3. Каталог диаграмм

<a id="31-контекст-и-компоненты"></a>

#### 3.1 Контекст и компоненты

| № | Диаграмма | Что объясняет |
|---:|---|---|
| 01 | Системный контекст (`01-system-context.mmd`) | Акторы, внешние системы и три граница доверия |
| 02 | Гексагональные компоненты (`02-hexagonal-components.mmd`) | Driving adapters, use cases, чистое ядро, PEP, ports и adapters |
| 11 | Deployment (`11-deployment.mmd`) | Runtime nodes, RBAC/capabilities, изолированный PostgreSQL и optional advisor/Tor |
| 20 | Архитектура презентации (`20-architecture-presentation-view.mmd`) | Компактная схема для основного слайда |
| 21 | Модель угрозы и неисправности (`21-threat-fault-model.mmd`) | Допущения, отказы в scope, competing actor и явный out-of-scope |

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/01-system-context.mmd`

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/02-hexagonal-components.mmd`

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/20-architecture-presentation-view.mmd`

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/21-threat-fault-model.mmd`

<a id="32-доменная-модель"></a>

#### 3.2 Доменная модель

| № | Диаграмма | Что объясняет |
|---:|---|---|
| 03 | Классы целевых доменов (`03-target-domain-class.mmd`) | Intent, session, identity, target resolution и ownership proof |
| 04 | Классы доменов Operation (`04-operation-domain-class.mmd`) | Recovery episode, policy, operation/effect/attempt, command, квитанция и evidence |
| 19 | GoF State (`19-gof-state-pattern.mmd`) | Context, State interface, concrete states и TransitionResult |

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/03-target-domain-class.mmd`

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/04-operation-domain-class.mmd`

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/19-gof-state-pattern.mmd`

<a id="33-поведение-и-отказоустойчивость"></a>

#### 3.3 Поведение и отказоустойчивость

| № | Диаграмма | Что объясняет |
|---:|---|---|
| 05 | Основная последовательность развертывания (`05-main-deploy-sequence.mmd`) | Полный успешный/отклонённый deploy от intent до evidence |
| 06 | Владение create/update (`06-ownership-create-update-sequence.mmd`) | Pre-effect ownership, create race и безопасный update |
| 07 | Неизвестный результат сверки (`07-unknown-reconciliation-sequence.mmd`) | Startup, store UUID, epoch, indeterminate и reconciliation |
| 08 | Восстановление MAPE-K (`08-recovery-mape-k-sequence.mmd`) | Monitor–Analyze–Plan–Execute–Knowledge и двойная проверка Guard |
| 09 | [EffectAttempt государственная машина](diagrams/09-effect-attempt-state.mmd) | Полный FSM и запрет слепой повтор |
| 10 | Активность развертывания (`10-deploy-activity.mmd`) | Алгоритм принятия решений в одной схеме |
| 14 | Сделка Write-ahead (`14-write-ahead-transaction-sequence.mmd`) | Транзакционная граница до внешнего effect |
| 18 | Охраняемый артефакт (`18-guarded-artifact-acquisition-sequence.mmd`) | Fetch/trust lookup как отдельный effect с budget до network contact |
| 24 | Протокол доказательств Witness (`24-witness-evidence-protocol.mmd`) | Challenge-bound получение evidence: nonce и срок от сервера, подпись Witness, проверка при приёме |

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/05-main-deploy-sequence.mmd`

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/09-effect-attempt-state.mmd`

<a id="34-данные-и-научная-трассируемость"></a>

#### 3.4 Данные и научная трассируемость

| № | Диаграмма | Что объясняет |
|---:|---|---|
| 12 | Идентификация и планирование ER (`12-core-data-er.mmd`) | Store identity, runtime, cluster/session, intent и immutable plan |
| 16 | Выполнение и аудит ER (`16-execution-audit-er.mmd`) | Operation/effect/attempt, Guard, квитанция и append-only audit |
| 17 | Восстановление и доказательства ER (`17-recovery-evidence-er.mmd`) | Episodes, budgets, observations, evidence и current binding |
| 13 | Расширение ER (`13-research-data-er.mmd`) | Manifest, full candidate set, choice, Guard binding и observed outcome |
| 15 | Прослеживаемость исследований (`15-research-traceability.mmd`) | Связь гипотез, архитектурных механизмов и evidence/tests |

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/12-core-data-er.mmd`

См. схему в [[ALL-DIAGRAMS]] и исходник `diagrams/15-research-traceability.mmd`

ER-диаграммы 12, 16 и 17 являются тремя представлениями одной физической core-схемы, а не тремя разными базами. Диаграмма 13 — отдельная опциональная миграция.

<a id="4-инварианты-target-a"></a>

### 4. Инварианты TARGET-A′

| ID | Инвариант | Основной механизм |
|---|---|---|
| I01 | Мутация затрагивает только точный namespaced Deployment/container | TargetSpec, читать точно, MutationScope |
| I02 | Чужой или неоднозначный объект не изменяется | TargetResolution = Foreign/Ambiguous отрицать |
| I03 | Ownership проверяется до effect | предварительное доверенное связывание + свежий предварительный прочтение + стабильный маркер владельца; одного маркера недостаточно |
| I04 | Create race не превращается в изменение чужого объекта | создавать; AlreadyExists → re-read/re-plan |
| I05 | Update связан с UID/resourceVersion и owner ID атомарно на сервере | Условный запрос SSA; несвежий UID/RV должен быть отклонен тестом соответствия |
| I06 | Context name не считается cluster identity | конечная точка + CA/SPKI дайджест + сигнал воплощения |
| I07 | Identity кластера проверяется перед каждой mutation-фазой | KubeSession ревальвация |
| I08 | Observe, MutateOwned и Bootstrap — разные session/capability и RBAC | отдельные handles, ports/adapters/credentials при одной cluster identity |
| I09 | Artifact принимается только по pinned дайджест и непросроченному ArtifactAuthorization | signer identity, trust-policy version, transparency evidence и текущий эпоха доверия |
| I10 | Guard decision связан с точным plan/policy/session/target дайджест и сроком | GuardDecision + AuthorizedCommand |
| I11 | Executor не принимает непроверенный ActionPlan | тип AuthorizedCommand |
| I12 | Каждый внешний effect резервируется и журналируется до I/O | PostgreSQL transaction + row locks/CAS + may-have-been-sent marker; включая artifact/network contact |
| I13 | operation ID и idempotency key не смешиваются | отдельные поля и UNIQUE `(idempotency_version, idempotency_key)` |
| I14 | Unknown outcome не вызывает слепой повтор | `CURRENTLY_ABSENT` не равно `NO_EFFECT`; same-Effect retry только после authoritative proof |
| I15 | Budgets/cooldowns переживают рестарт и резервируются атомарно | Операционный магазин + бюджетные счета |
| I16 | Пустой/подменённый store не считается первым запуском | ожидаемый магазин UUID + эксплицитный |
| I17 | Single writer не объявляется exactly-once/fencing K8s API | честная граница гарантии |
| I18 | Receipt без свежего evidence не создаёт BoundTarget | Верификатор + проектирование привязки ресурсов |
| I19 | Каждый Kubernetes Effect связан с точным immutable Plan | retry сохраняет Effect/Plan; re-plan создаёт новый Effect |
| I20 | Target resolution и post-effect binding не смешиваются | OwnedTargetSnapshot до effect; BoundTarget/ResourceBinding после matches evidence |
| I21 | Компрометация signer немедленно отзывает ещё не отправленные разрешения | Атомно-записанный инцидент + приращение эпоха доверия + перепроверка PEP |
| I22 | Затронутый работающий workload не удаляется автоматически | карантин, revalidation и только независимо авторизованный откат |
| I23 | Caller не объявляет evidence-зависимый терминальный исход самостоятельно | **Спроектировано, в DDL не реализовано.** Целевой механизм — процедура `finalize_attempt(verification_id)`; до её появления гарантия держится только на CHECK-ограничениях `effect_attempts`, связывающих терминальное состояние с `observed_effect_status` |
| I24 | Переназначение CoordinationScope не допускает одновременного права мутации старого и нового scope | **Спроектировано, в DDL не реализовано.** В текущей схеме `CoordinationScope` нет, действует единственный глобальный `executor_fence`, поэтому переназначение scope невозможно по построению. Инвариант становится содержательным после миграции на scope-keyed аренда |
| I28 | Субъект, выполняющий внешний effect, не создаёт разрешающих его authorization и GuardDecision и не свидетельствует его результат | раздельные процессы и роли Controller / Executor / Witness; `VerificationEvidence` подписывается ключом Witness |
| I29 | Свежесть evidence определяется окном challenge, а не часами предъявителя | nonce и `expires_at` по серверным часам, `received_at` на стороне БД; `witness_observed_at` информационное |
| I30 | Безопасность не зависит от поведения обучаемого советника | кандидаты маскируются до вызова, выбор перепроверяется Guard, `ABSTAIN` откатывает на детерминированную политику |

> Номера I25, I26 и I27 **не используются**. Они были зарезервированы расширением подписанного
> пользовательского намерения, которое не вошло в модель. Номера не переиспользуются и не
> перенумеровываются, чтобы ссылки в истории изменений оставались однозначными.

<a id="5-gof-и-архитектурные-паттерны"></a>

### 5. GoF и архитектурные паттерны

| Паттерн | Место | Ограничение |
|---|---|---|
| государство | `EffectAttemptContext → AttemptState → ConcreteState` (19 (`19-gof-state-pattern.mmd`)) | Guard сам stateless; persisted state code остаётся каноническим |
| Стратегия | RecoveryPolicy и Transport | Strategy только предлагает; Guard разрешает |
| Команда | AuthorizedCommand | ActionPlan — объект неизменяемой стоимости; Executor принимает только авторизованную Command-capability |
| Адаптер | Kubernetes, PostgreSQL, транспорт, верификатор, часы | Порты объявляет потребитель |
| Декоратор | Метрики/трассировка/timeout одной transport attempt | Retry и route switch не скрывать в Decorator |
| Фасад | TransportGateway/приложение API | Не переносить policy внутрь facade |

Chain of Responsibility здесь не используется: стадии workflow обязательны и создают разные типизированные результаты. Глобальный init-registry также не используется; TransportCatalog собирается точка сборки и внедряется через DI.

<a id="6-даталогические-артефакты"></a>

### 6. Даталогические артефакты

- [Словарь данных](schema/DATA-DICTIONARY.md) — значения сущностей, состояний и транзакций;
- [PostgreSQL ссылка на DDL](schema/operation-store-target.postgresql.sql) — обязательный TARGET A′;
- [PostgreSQL Роль бутстрапа](witness-signature-check-2026-09-28/postgres-role-bootstrap.patched-12-09-snapshot.sql) (версия исторического стенда), TLS/HBA (`pg_hba.conf.example`) и NetworkPolicy (`postgres-network-policy.example.yaml`) — минимальная изоляция;
- [Расширение научно-исследовательских журналов](witness-signature-check-2026-09-28/research-logging-extension.postgresql.sql) (версия исторического стенда) — только если ML/off-policy остаётся в эксперименте.
- [Профиль безопасности PostgreSQL](POSTGRES-SECURITY.md) — границы доверия, роли, backup/PITR и проверки;
- [Протокол компромисса ключей](CRYPTOGRAPHY-KEY-COMPROMISE.md) — отзыв signer, эпоха доверия, карантин и reauthorization.

Ключевое разделение данных:

    operation = логическая дедуплицируемая команда
    effect    = канонический задуманный внешний эффект, связанный с exact plan
    attempt   = физическая попытка dispatch
    квитанция   = наблюдаемый ответ или результат reconciliation
    evidence  = доказательство фактического состояния

`dispatch_status=may_have_been_sent` — консервативный write-ahead факт: он фиксируется до I/O и не утверждает, что сеть действительно получила запрос.

<a id="7-что-было-исправлено-относительно-старых-предложений"></a>

### 7. Что было исправлено относительно старых предложений

Следующие положения исходных документов не переносятся в TARGET-A′:

1. D4 с проверкой apply output после effect — заменено pre-effect ownership protocol.
2. Единый Target — разделён на TargetSpec, KubeSession, TargetResolution и BoundTarget.
3. Kubeconfig context и один kube-system UID — не самостоятельная cluster identity.
4. operation_id как idempotency key — разделены.
5. Nullable пространство имён в составном ключе — запрещён; thesis scope только namespaced.
6. Автоматический transport retry/fallback как Decorator — заменён явными RecoveryAction.
7. Глобальный init registry — заменён DI/composition root.
8. PostgreSQL lease/epoch — не называются exactly-once или Kubernetes API fencing.
9. Полный create/update/delete для всех стратегий — сокращён до Create + owned SSA Update для plain Kubernetes. Остальное FUTURE/OUT.
10. Handoff-рекомендация тезиса B — заменена выбранным тезисом A′.
11. Owner marker как самостоятельное доказательство — заменён сочетанием prior binding + fresh
    Матч UID/RV/marker.
12. Клиентский re-read перед SSA — заменён server-enforced conditional request; поддержка должна
    подтверждаться Kubernetes conformance test.
13. `NotFound ⇒ no effect` — отклонено: введено отдельное состояние `reconciled_absent`.
14. Plan на Attempt/Operation — перенесён на Effect: retry использует тот же plan, re-plan создаёт
    новый Effect.
15. Artifact fetch до журнала — выделен в отдельный Guarded acquisition workflow.
16. Долгоживущий экспортируемый закрытый ключ — заменён предпочтительным keyless signing либо
    non-exportable KMS/HSM key; компрометация ведёт к эпоха доверия++, а не к повторной проверке
    той же подписи.

<a id="8-порядок-демонстрации-преподавателю"></a>

### 8. Порядок демонстрации преподавателю

Рекомендуемый маршрут на 10–12 минут:

Маршрут: 20 → 21 → 03 → 04 → 06 → 14 → 24 → 09 → 18 → 13 → 15.

1. 20 — компактная целевая архитектура; 02 оставить для вопросов и приложения.
2. 21 — границы системы, trust assumptions, модель отказов и противника, out-of-scope.
3. 03–04 — почему pre-effect снимок, post-effect binding, operation, effect, attempt, квитанция и evidence нельзя объединять.
4. 06 — главный safety-аргумент: чужой workload не меняется при race/UID replacement.
5. 14 — транзакционная граница: намерение фиксируется до внешнего вызова.
6. 24 — почему исполнитель не может подтвердить собственный эффект и как устроена свежесть evidence.
7. 09 — FSM; почему current absence не разрешает слепой повтор прежнего Effect.
8. 18 — криптографическая проверка артефакта как отдельный effect с бюджетом.
9. 13 — журналирование решений обучаемой политики.
10. 15 — связь архитектуры с H1/H2; zero observed violations — empirical support, а не само по
    себе доказательство.

<a id="9-как-передавать-контекст-агентам"></a>

### 9. Как передавать контекст агентам

Агенту следует дать:

1. [AGENT-CONTEXT.md](../docs/wiki/records/handoff/AGENT-CONTEXT.ru.md);
2. одну профильную UML-диаграмму;
3. конкретные инварианты из диапазонов I01–I24 и I28–I30 (номера I25–I27 не используются);
4. список разрешённых портов;
5. ожидаемые tests/evidence;
6. явную отметку TARGET-A′ или FUTURE/OUT.

Агент не должен считать диаграмму доказательством реализации. Для утверждения AS-IS требуется проверка исходного кода и тестов.

<a id="10-исходные-документы"></a>

### 10. Исходные документы

Модель построена на основе:

- SESSION-HANDOFF.md — исходная Hexagonal/MAPE-K рамка;
- M0.2-target-scope.md — сценарии приема target/namespace/workload;
- ADR-0001 operation store и его уточнённой редакции;
- ADR-0004 clock/time;
- выбранного в диалоге тезиса A′ и принятых исправлений архитектурного ревью.

Исходные файлы имели статусы «Предложено» и содержали решения, позднее уточнённые. Поэтому этот комплект является отдельной целевой спецификацией, а не механическим пересказом старых файлов.

<a id="11-что-ещё-должно-быть-подтверждено-реализацией"></a>

### 11. Что ещё должно быть подтверждено реализацией

1. Conditional update: Kubernetes рекомендует клиентам, которым важно обнаружение lost update, делать HTTP PUT/PATCH условным по `resourceVersion`; SSA при отсутствии объекта имеет семантику create. Поэтому payload update обязан содержать UID/RV, а тест на поддерживаемых версиях API server должен доказать, что stale UID/RV и missing object отклоняются, а не создают/изменяют цель: [Концепции Kubernetes API](https://kubernetes.io/docs/reference/using-api/api-concepts/), [Серверный сервис Apply](https://kubernetes.io/docs/reference/using-api/server-side-apply/).
2. Ownership threat model: matching owner annotation без prior trusted binding всегда даёт `AmbiguousTarget`, даже если строка owner ID выглядит знакомой.
3. Reconciliation: обычный GET доказывает текущее состояние, но не историю. Authoritative `NO_EFFECT` допускается только для effect-specific evidence: локальная отмена до dispatch, документированная definitive API rejection либо доверенный audit/operation proof.
4. Atomicity: тесты должны инъецировать crash до и после каждого commit/dispatch boundary из диаграммы 14.
5. Научный журнал: optional off-policy выводы допустимы только после проверки overlap/positivity; при детерминированных 0/1 policy остаются on-policy/стендовые сравнения.
6. PostgreSQL: core DDL, role bootstrap и optional research migration должны быть выполнены на чистой PostgreSQL 15+; затем проверяются effective grants, запрет DDL/DELETE/TRUNCATE для runtime role, PITR restore и совпадение `store_uuid`.
7. Компрометация ключа: fault/race test должен увеличить `trust_epoch` между Guard allow и dispatch marker и подтвердить, что внешний запрос не отправлен, а связанные active bindings переведены в карантин.
