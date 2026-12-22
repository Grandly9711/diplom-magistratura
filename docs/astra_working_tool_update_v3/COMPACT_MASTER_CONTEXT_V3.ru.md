# COMPACT MASTER CONTEXT V3

<details>
<summary>На других языках</summary>

**Русский** · [English](COMPACT_MASTER_CONTEXT_V3.md) · [简体中文](COMPACT_MASTER_CONTEXT_V3.zh-CN.md)

</details>

<a id="compact-master-context-v3"></a>

<a id="product"></a>

## Продукт

Развивать `pipeline-tool` в self-hosted:

> Автономная безопасная инфраструктура Orchestrator

Он должен быть одновременно:
- магистерской research platform;
- практическим working tool для production/research/blue-team/sanctioned red-team/cyber-range.

<a id="milestone-order"></a>

## Орден Милестоун

```text
M0 Correctness/Security/Measurement
M1 Pure Planning/Rendering
M2 Closed Verified Deployment
M3 Durable Deterministic Recovery
M4 Tor/I2P Adapters
M5 Experimental Protocol
M6 ML Evaluation
```

<a id="compatibility"></a>

## Совместимость

Сохранять существующие CLI/Jenkins возможности.

```text
ProjectSnapshot -> PipelinePlan -> JenkinsRenderer
```

<a id="buildreleasedeploy-split"></a>

## Build/release/deploy расщепление

```text
Project -> BuildPlan -> Builder -> ArtifactDescriptor(digest)
        -> Release Authorization -> Signed DeploymentIntent
```

`DeploymentIntent` не является build recipe.

<a id="trust-model-mvp"></a>

## Модель доверия MVP

Доверенное:
- Освобождение корней доверия;
- магазин полисов;
- операционный магазин;
- контроллер;
- личность исполнителя;
- Kubernetes контрольный самолет;
- исполнительные узлы;
- Утвержден внутренний реестр.

Недоверенные:
- источники артефактов;
- сеть;
- Телеметрические входы.

Подписано! = Доброкачественно. Миграция Pod! = восстановление доверия хостов.

<a id="revision-semantics"></a>

## Пересмотр семантики

Область применения: `cluster / namespace / workload`.

```text
lower -> reject
same + same payload -> reconcile
same + different payload -> reject
higher -> validate/accept
```

Артефактная версия не зависит от пересмотра намерений. Целевой показатель откат перепроверен на текущий policy/revocation.

<a id="verified-deployment-path"></a>

## Проверенный путь развертывания

```text
untrusted source
 -> bounded quarantine
 -> verify
 -> approved OCI registry
 -> digest confirmation
 -> Kubernetes image@sha256:<verified-digest>
```

Доверие Bootstrap разделено.

<a id="working-tool-ux-direction"></a>

## Рабочий инструмент UX направление

Концептуально:

```text
inspect
plan
release
deploy
status
recover
destroy
```

Точные имена команд могут отличаться.

<a id="profiles-are-orthogonal"></a>

## Профили ортогональные

Топоры:

```text
environment
delivery_routes
service_publication
execution_restrictions
recovery_authority
lifecycle
```

`redteam-lab + onion + ttl` — допустимая комбинация.

<a id="red-teamcyber-range"></a>

## Red-team/cyber-range

Авторизованные профили первого класса.

Полезные свойства:
- быстрый бутстрап;
- изолированные среды;
- TTL;
- автоматический снос;
- Публикация Tor/I2P;
- воспроизводимые сценарии;
- самовосстановление;
- Краткосрочные полномочия.

Authorized C2/adversary-emulation components — workloads, не внутренний protocol платформы.

<a id="recovery"></a>

## Восстановление

Долгосрочный протокол:
- RecoveryEpisode;
- OperationRecord;
- Постоянный журнал SQLite;
- operation/episode IDs;
- бюджеты;
- cooldown/backoff;
- UNKNOWN;
- примирение;
- свежие доказательства;
- Безопасный режим.

Не было ни одного заявления в SQLite + Kubernetes API.

Single active execution authority требует ownership locking/fencing; `replicas:1` недостаточно.

<a id="recovery-metrics"></a>

## Метрики восстановления

```text
t_fault
t_detect
t_action_start
t_action_end
t_verified
```

Неизвестное остается неизвестным.

Основные конечные точки:
- Проверенная вероятность восстановления по фиксированному горизонту;
- полное время простоя;
- уровень нарушений policy/integrity;
- Экшн-стоимость.

<a id="kubernetes-native-vs-custom-recovery"></a>

## Kubernetes native vs. custom recovery (недоступная ссылка)

Не дублировать обычный Pod restart/reconciliation.

Первый custom action set:
- Подожди.
- повторное извлечение;
- Разрешенный переключатель source/route;
- Заморозка abort/scoped;
- Безопасный режим.

<a id="transport-layer"></a>

## Транспортный слой

M4:

```text
direct TLS/OCI -> Tor -> I2P
```

Каждый adapter проходит общий conformance suite. Route change не меняет artifact identity.

<a id="service-publication"></a>

## Публикация служебной публикации

Отдельная capability от artifact delivery:
- публичный;
- Луковая служба;
- Публикация I2P.

Проверять lifecycle, identity persistence, reachability, teardown и accidental public exposure.

<a id="transport-topology-mvp"></a>

## Транспортная топология MVP

Предпочесть dedicated lab gateway/transport service для первых Tor/I2P экспериментов; пересмотреть по измерениям.

<a id="lifecycle--ttl"></a>

## Жизненный цикл / TTL

Поддержать persistent и TTL environments.

Teardown success требует verification ресурсов, publication и временных credentials.

<a id="status--audit"></a>

## Статус/проверка

Показывать:
- принятый пересмотр намерений;
- Артефакт дайджест;
- цель;
- route/publication;
- Восстановительное состояние;
- последнее проверенное состояние;
- история операций;
- Окончательная причина.

<a id="telemetry"></a>

## телеметрия

Один normalized Observation model для:

```text
operations
recovery
audit
dataset
ML
```

<a id="ml"></a>

## ML

Система должна работать без ML.

```text
Observation -> rules baseline / ML proposal -> Guard -> Durable Recovery Protocol
```

Model failure возвращает управление rules/guard.

<a id="first-practical-vertical-slice"></a>

## Первый практический вертикальный срез

```text
signed stateless OCI workload
 -> direct TLS fetch
 -> quarantine
 -> verify
 -> approved registry
 -> K8s by digest
 -> observe
 -> source failure
 -> bounded deterministic recovery
 -> fresh verification
```

Затем Tor, затем I2P.

<a id="invariants"></a>

## Инварианты

```text
Transport != Trust
Signed Artifact != Benign Artifact
BuildPlan != DeploymentIntent
Intent Revision != Artifact Version
Anti-Replay != Disable Reconciliation
Recovery Success != Action Sent
Healthy Snapshot != Fresh Evidence
Pod Migration != Host Trust Restoration
SQLite Transaction != Distributed Transaction
AI != Root of Trust
Self-Healing != Continue at Any Cost
Working Tool != Skip Architecture Milestones
```
