# COMPACT MASTER CONTEXT V3

## Product

Развивать `pipeline-tool` в self-hosted:

> Autonomous Secure Infrastructure Orchestrator

Он должен быть одновременно:
- магистерской research platform;
- практическим working tool для production/research/blue-team/sanctioned red-team/cyber-range.

## Milestone order

```text
M0 Correctness/Security/Measurement
M1 Pure Planning/Rendering
M2 Closed Verified Deployment
M3 Durable Deterministic Recovery
M4 Tor/I2P Adapters
M5 Experimental Protocol
M6 ML Evaluation
```

## Compatibility

Сохранять существующие CLI/Jenkins возможности.

```text
ProjectSnapshot -> PipelinePlan -> JenkinsRenderer
```

## Build/release/deploy split

```text
Project -> BuildPlan -> Builder -> ArtifactDescriptor(digest)
        -> Release Authorization -> Signed DeploymentIntent
```

`DeploymentIntent` не является build recipe.

## Trust model MVP

Trusted:
- release trust roots;
- policy store;
- operation store;
- controller;
- executor identity;
- Kubernetes control plane;
- execution nodes;
- approved internal registry.

Untrusted:
- artifact sources;
- network;
- telemetry inputs.

Signed != benign. Pod migration != host trust restoration.

## Revision semantics

Scope: `cluster / namespace / workload`.

```text
lower -> reject
same + same payload -> reconcile
same + different payload -> reject
higher -> validate/accept
```

Artifact version independent from intent revision. Rollback target rechecked against current policy/revocation.

## Verified deployment path

```text
untrusted source
 -> bounded quarantine
 -> verify
 -> approved OCI registry
 -> digest confirmation
 -> Kubernetes image@sha256:<verified-digest>
```

Bootstrap trust is separate.

## Working-tool UX direction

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

Exact command names may differ.

## Profiles are orthogonal

Axes:

```text
environment
delivery_routes
service_publication
execution_restrictions
recovery_authority
lifecycle
```

`redteam-lab + onion + ttl` — допустимая комбинация.

## Red-team/cyber-range

First-class authorized profiles.

Полезные свойства:
- fast bootstrap;
- isolated environments;
- TTL;
- automatic teardown;
- Tor/I2P publication;
- reproducible scenarios;
- self-healing;
- short-lived credentials.

Authorized C2/adversary-emulation components — workloads, не внутренний protocol платформы.

## Recovery

Durable protocol:
- RecoveryEpisode;
- OperationRecord;
- persistent SQLite journal;
- operation/episode IDs;
- budgets;
- cooldown/backoff;
- UNKNOWN;
- reconciliation;
- fresh evidence;
- Safe Mode.

No exactly-once claim across SQLite + Kubernetes API.

Single active execution authority требует ownership locking/fencing; `replicas:1` недостаточно.

## Recovery metrics

```text
t_fault
t_detect
t_action_start
t_action_end
t_verified
```

Unknown remains unknown.

Primary endpoints:
- verified recovery probability by fixed horizon;
- total downtime;
- policy/integrity violation rate;
- action cost.

## Kubernetes native vs custom recovery

Не дублировать обычный Pod restart/reconciliation.

Первый custom action set:
- wait;
- retry fetch;
- permitted source/route switch;
- abort/scoped freeze;
- Safe Mode.

## Transport layer

M4:

```text
direct TLS/OCI -> Tor -> I2P
```

Каждый adapter проходит общий conformance suite. Route change не меняет artifact identity.

## Service publication

Отдельная capability от artifact delivery:
- public;
- Onion Service;
- I2P publication.

Проверять lifecycle, identity persistence, reachability, teardown и accidental public exposure.

## Transport topology MVP

Предпочесть dedicated lab gateway/transport service для первых Tor/I2P экспериментов; пересмотреть по измерениям.

## Lifecycle / TTL

Поддержать persistent и TTL environments.

Teardown success требует verification ресурсов, publication и временных credentials.

## Status / audit

Показывать:
- accepted intent revision;
- artifact digest;
- target;
- route/publication;
- recovery state;
- last verified state;
- operation history;
- terminal reason.

## Telemetry

Один normalized Observation model для:

```text
operations
recovery
audit
dataset
ML
```

## ML

Система должна работать без ML.

```text
Observation -> rules baseline / ML proposal -> Guard -> Durable Recovery Protocol
```

Model failure возвращает управление rules/guard.

## First practical vertical slice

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

## Invariants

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
