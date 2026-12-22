# COMPACT MASTER CONTEXT V3

<details>
<summary>In other languages</summary>

[Русский](COMPACT_MASTER_CONTEXT_V3.ru.md) · **English** · [简体中文](COMPACT_MASTER_CONTEXT_V3.zh-CN.md)

</details>

<a id="compact-master-context-v3"></a>

<a id="product"></a>

## Product

Developing `pipeline-tool` in self-hosted:

> Autonomous Secure Infrastructure Orchestrator

It shall be at the same time:
- Master's research platform;
- Practical working tool for production/research/blue-team/sanctioned red-team/cyber-range.

<a id="milestone-order"></a>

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

<a id="compatibility"></a>

## Compatibility

Preserve existing CLI/Jenkins capabilities.

```text
ProjectSnapshot -> PipelinePlan -> JenkinsRenderer
```

<a id="buildreleasedeploy-split"></a>

## Build/release/deploy split

```text
Project -> BuildPlan -> Builder -> ArtifactDescriptor(digest)
        -> Release Authorization -> Signed DeploymentIntent
```

`DeploymentIntent` is not a build recipe.

<a id="trust-model-mvp"></a>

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

<a id="revision-semantics"></a>

## Revision semantics

Scope: `cluster / namespace / workload`.

```text
lower -> reject
same + same payload -> reconcile
same + different payload -> reject
higher -> validate/accept
```

Artifact version independent from intent revision. Rollback target rechecked against current policy/revocation.

<a id="verified-deployment-path"></a>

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

<a id="working-tool-ux-direction"></a>

## Working-tool UX direction

Conceptually:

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

<a id="profiles-are-orthogonal"></a>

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

`redteam-lab + onion + ttl` is a valid combination.

<a id="red-teamcyber-range"></a>

## Red-team/cyber-range

First-class authorized profiles.

Useful properties:
- fast bootstrap;
- isolated environments;
- TTL;
- automatic teardown;
- Tor/I2P publication;
- reproducible scenarios;
- self-healing;
- short-lived credentials.

Authorized C2/adversary-emulation components are not internal protocols.

<a id="recovery"></a>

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

Single active execution authority requires ownership locking/fencing. `replicas:1` isn't enough.

<a id="recovery-metrics"></a>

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

<a id="kubernetes-native-vs-custom-recovery"></a>

## Kubernetes native vs custom recovery

Do not duplicate the usual Pod restart/reconciliation.

First custom action set:
- wait;
- retry fetch;
- permitted source/route switch;
- abort/scoped freeze;
- Safe Mode.

<a id="transport-layer"></a>

## Transport layer

M4:

```text
direct TLS/OCI -> Tor -> I2P
```

Each adapter goes through a common conformance suite. Route change does not change the artifact identity.

<a id="service-publication"></a>

## Service publication

A separate capability from artifact delivery:
- public;
- Onion Service;
- I2P publication.

Check lifecycle, identity persistence, reachability, teardown and accidental public exposure.

<a id="transport-topology-mvp"></a>

## Transport topology MVP

Prefer a dedicated lab gateway/transport service for the first Tor/I2P experiments; revisit by measurements.

<a id="lifecycle--ttl"></a>

## Lifecycle / TTL

Support persistent and TTL environments.

Teardown success requires verification resources, publication and temporary credentials.

<a id="status--audit"></a>

## Status / audit

Show:
- accepted intent revision;
- artifact digest;
- target;
- route/publication;
- recovery state;
- last verified state;
- operation history;
- terminal reason.

<a id="telemetry"></a>

## Telemetry

One normalized observation model for:

```text
operations
recovery
audit
dataset
ML
```

<a id="ml"></a>

## ML

The system must work without ML.

```text
Observation -> rules baseline / ML proposal -> Guard -> Durable Recovery Protocol
```

Model Failure Returns Control to rules/guard.

<a id="first-practical-vertical-slice"></a>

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

Then Tor, then I2P.

<a id="invariants"></a>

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
