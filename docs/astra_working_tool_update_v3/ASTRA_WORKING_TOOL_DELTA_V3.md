# ASTRA WORKING TOOL DELTA V3
## Override к уже переданным Astra master/compact prompt

Используй этот файл как **добавление и приоритетный override**, а не как новый полный master prompt. Не пересказывай старый prompt. Продолжай текущий milestone, но учитывай изменения ниже.

## 1. Целевая форма продукта

Целевая система должна развиваться не только как исследовательский прототип, а как **рабочий self-hosted инструмент**:

> Autonomous Secure Infrastructure Orchestrator

Эксплуатационные свойства:
- self-hosted;
- CLI-first UX на раннем этапе;
- intent-driven deployment;
- reproducible lifecycle;
- verified OCI delivery;
- Kubernetes execution;
- Tor/I2P delivery и service publication;
- observability;
- deterministic self-healing;
- TTL/automatic teardown;
- production/research/blue-team/sanctioned red-team/cyber-range profiles.

Не делай одноразовые research stubs, если milestone можно оформить как повторно используемый модуль.

## 2. Рабочий инструмент не отменяет M0→M6

Сохранять порядок из `master-architecture-plan.md`:

```text
M0 correctness/security/measurement
M1 planning/rendering split
M2 closed verified deployment path
M3 durable deterministic recovery
M4 transport overlays
M5 experimental protocol
M6 ML usefulness
```

Не прыгать к Tor/I2P/AI ради видимого функционала.

## 3. Сохранять существующий Jenkins CLI

Бакалаврская функциональность остаётся compatibility path:

```text
existing CLI -> PipelinePlan -> JenkinsRenderer
```

Параллельно появляется runtime path:

```text
Signed DeploymentIntent -> Verified Artifact -> KubernetesExecutor
```

Jenkins — adapter, но рабочий.

## 4. UX должен стать lifecycle-oriented

Целевой UX концептуально:

```text
inspect
plan
release
deploy
status
recover
destroy
```

Точные имена команд могут отличаться. Не добавляй CLI-команды раньше устойчивых внутренних contracts.

## 5. BuildPlan / ArtifactDescriptor / DeploymentIntent

Разделение обязательно:

```text
Project -> Discover -> BuildPlan -> Builder/CI
        -> ArtifactDescriptor(digest)
        -> Release Authorization
        -> Signed DeploymentIntent
```

`DeploymentIntent` не является build recipe и не использует `latest` как identity.

## 6. Verified deployment path должен быть реальным

M2 должен физически обеспечивать:

```text
untrusted source
  -> bounded quarantine
  -> verify
  -> approved OCI registry
  -> digest confirmation
  -> Kubernetes image@sha256:<verified-digest>
```

Не считать проверку локального архива достаточной, если runtime потом pull'ит другой объект.

## 7. Approved registry — practical bridge

Не писать собственный registry/CRI. Использовать существующий private OCI registry как trusted bridge.

Нужны:
- import/push verified content;
- registry digest confirmation;
- scoped credentials;
- explicit registry trust;
- failure handling;
- cleanup policy.

## 8. Bootstrap — отдельная процедура

Отдельно описать bootstrap:
- controller;
- policy store;
- operation store;
- release trust roots;
- approved registry;
- executor identity;
- target cluster/context;
- initial system images.

Bootstrap можно автоматизировать Ansible/Terraform/OpenTofu/cloud-init/scripts, но не смешивать с runtime Recovery Controller.

## 9. Профили — ортогональные axes

Не использовать один взаимоисключающий enum `production/onion/redteam/...`.

Использовать независимые axes:

```text
environment
delivery_routes
service_publication
execution_restrictions
recovery_authority
lifecycle
```

Пример:

```yaml
environment: research
delivery_routes: [tor, i2p]
service_publication: onion
lifecycle:
  mode: ttl
  ttl: 8h
recovery_authority: autonomous
```

Это позволяет сочетать `redteam-lab + onion + ttl`, `production + tor delivery`, `blueteam + persistent` и т.д.

## 10. Red-team/cyber-range — first-class operational profile

Платформа должна быть удобна для санкционированных лабораторий:
- быстрый bootstrap;
- isolated environment;
- TTL;
- automatic teardown;
- Tor/I2P publication;
- extended telemetry;
- recovery;
- reproducible scenario recreation.

Authorized C2/adversary-emulation component в cyber range рассматривается как **workload**, а не как внутренний protocol платформы.

Не делать частью core:
- infection;
- implant enrollment;
- stealth persistence;
- credential theft;
- anti-forensics;
- covert arbitrary tasking.

## 11. Self-healing должен быть эксплуатационным контуром

После M3 нормальный lifecycle:

```text
Intent -> Deploy -> Observe -> Detect -> Plan -> Guard
       -> Execute -> Verify -> Continue / SafeMode
```

Обязательны:
- persistent operation journal;
- budgets;
- cooldown/backoff;
- UNKNOWN/indeterminate state;
- reconciliation;
- fresh post-action evidence;
- Safe Mode.

Recovery должен переживать restart controller.

## 12. Не дублировать Kubernetes native healing

Не повторять то, что Kubernetes уже делает:
- replica reconciliation;
- обычный Pod restart;
- стандартный Deployment rollout.

Первый custom recovery action set:
- wait;
- retry fetch;
- разрешённая смена source/route;
- abort/scoped freeze;
- verification-driven Safe Mode.

## 13. Tor/I2P — рабочие adapters после M3

Каждый adapter проходит один conformance suite:
- content identity;
- cancellation/deadlines;
- partial read;
- size limits;
- unavailable route;
- wrong origin;
- forbidden direct fallback;
- unknown health;
- cold bootstrap;
- gateway outage.

Transport switch не меняет artifact identity.

## 14. Service publication отделить от artifact delivery

Не смешивать `ArtifactTransport` и `ServicePublisher`.

Для Onion/I2P publication отдельно проверять:
- key/destination persistence;
- publish/unpublish;
- reachability;
- lifecycle;
- teardown;
- accidental public exposure;
- identity scope.

## 15. Practical transport topology MVP

Для первого стенда предпочесть отдельный **lab gateway / transport service** вместо обязательного Tor/I2P daemon на каждом worker.

Цель:
- warm sessions;
- меньше coupling;
- разделение identities по security domain;
- проще update/testing.

Пересмотреть по результатам измерений.

## 16. TTL / teardown — обязательная функция временных сред

Поддержать:

```yaml
lifecycle:
  mode: ttl
  ttl: 8h
  destroy_after: true
```

Teardown success требует verification:
- resources removed;
- publication removed;
- temporary credentials revoked;
- partial cleanup reported.

## 17. Status и audit — часть UX

Инструмент должен уметь показывать:
- accepted intent revision;
- artifact digest;
- current target;
- current delivery/publication route;
- recovery state;
- last verified state;
- operation history;
- terminal reason.

Пользователь не должен читать SQLite вручную для обычной диагностики.

## 18. Operation journal — часть operational model

Хранить минимум:
- episodeID / operationID;
- intent revision;
- target UID;
- action;
- state;
- timestamps;
- evidence references;
- outcome.

После restart:
- восстановить journal;
- проверить ownership;
- reconcile UNKNOWN;
- не сбрасывать budgets/cooldowns.

## 19. Single active execution authority

MVP:
- один активный controller/executor;
- persistent local SQLite journal;
- явное ownership locking/fencing;
- no HA claim.

`replicas:1` недостаточно как гарантия.

## 20. Telemetry единая для operations и research

Не создавать отдельную ML-only telemetry.

Один normalized Observation model должен обслуживать:

```text
status
recovery
audit
dataset
ML
```

Observation включает source, receive time, target UID/version, freshness, units, missing/unknown и validity window.

## 21. Система должна работать без ML

До M6 система должна быть полноценным рабочим deterministic инструментом.

Если модель недоступна/timeout/incompatible:

```text
rules + guard
```

остаются рабочими.

ML — advisor, а не обязательная runtime dependency.

## 22. Первый practical vertical slice

После M2–M3 получить:

```text
signed stateless OCI workload
  -> direct TLS/OCI fetch
  -> quarantine
  -> verify
  -> approved registry
  -> Kubernetes by digest
  -> observe
  -> source failure
  -> bounded retry / permitted source switch
  -> fresh verification
```

Сначала сделать это надёжно. Затем Tor. Затем I2P.

## 23. Red-team-like operational qualities, которые переносим

Как универсальные infrastructure qualities:
- fast bootstrap;
- self-hosted operation;
- ephemeral infrastructure;
- TTL;
- automatic teardown;
- route abstraction;
- rapid recreation;
- short-lived credentials;
- minimal manual recovery;
- isolated environments;
- reproducible scenario deployment.

Не переносить malware-specific behavior в core.

## 24. Критерий рабочего milestone

Каждый milestone должен давать не только interfaces, но и сценарий:

```text
command/config
  -> observable effect
  -> status
  -> testable failure
  -> recover/abort
  -> auditable result
```

Интерфейс без первого потребителя — повод пересмотреть scope.

## 25. Operational goal после M4

Система без ML должна уметь:
1. принять intent;
2. проверить authorization;
3. получить artifact по разрешённому route;
4. проверить artifact;
5. поместить в approved registry;
6. deploy по digest;
7. проверить состояние;
8. вести journal;
9. пережить restart controller;
10. retry/failover в пределах policy;
11. перейти в Safe Mode;
12. публиковать workload через Tor/I2P отдельной capability;
13. удалять ephemeral environment по TTL;
14. показывать status оператору.

Это минимально убедительная версия **рабочего автономного инструмента**.

## 26. Что делать Astra сейчас

Не реализовывать всё из этого delta одновременно.

Следовать `master-architecture-plan.md` и текущему milestone. Этот delta меняет target UX, profile model, lifecycle, publication и operational requirements, но **не отменяет M0–M6 и не требует massive rewrite**.
