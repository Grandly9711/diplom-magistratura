# ASTRA WORKING TOOL DELTA V3

<details>
<summary>In other languages</summary>

[Русский](ASTRA_WORKING_TOOL_DELTA_V3.md) · **English** · [简体中文](ASTRA_WORKING_TOOL_DELTA_V3.zh-CN.md)

</details>

<a id="astra-working-tool-delta-v3"></a>
<a id="override-к-уже-переданным-astra-mastercompact-prompt"></a>

## Override to the Astra master/compact prompt

Use this file as **Addition and Priority Override**, not as a new full master prompt. Don't retell the old prompt. Continue with the current milestone, but consider the changes below.

<a id="1-целевая-форма-продукта"></a>

## 1. Target form of the product

The target system should develop not only as a research prototype, but also as **self-hosted tool**.

> Autonomous Secure Infrastructure Orchestrator

Performance properties:
- self-hosted;
- CLI-first UX at an early stage;
- intent-driven deployment;
- reproducible lifecycle;
- verified OCI delivery;
- Kubernetes execution;
- Tor/I2P delivery and service publication;
- observability;
- deterministic self-healing;
- TTL/automatic teardown;
- production/research/blue-team/sanctioned red-team/cyber-range profiles.

Don’t do one-time research stubs if the milestone can be designed as a reusable module.

<a id="2-рабочий-инструмент-не-отменяет-m0m6"></a>

## 2. The working tool does not cancel M0 → M6

Keep order from `master-architecture-plan.md`:

```text
M0 correctness/security/measurement
M1 planning/rendering split
M2 closed verified deployment path
M3 durable deterministic recovery
M4 transport overlays
M5 experimental protocol
M6 ML usefulness
```

Do not jump to Tor/I2P/AI for visible functionality.

<a id="3-сохранять-существующий-jenkins-cli"></a>

## 3. Preserve the existing Jenkins CLI

The Bachelor’s functionality remains the compatibility path:

```text
existing CLI -> PipelinePlan -> JenkinsRenderer
```

In parallel, the runtime path appears:

```text
Signed DeploymentIntent -> Verified Artifact -> KubernetesExecutor
```

Jenkins is an adapter, but a workman.

<a id="4-ux-должен-стать-lifecycle-oriented"></a>

## 4. UX should be lifecycle-oriented

The target UX is conceptually:

```text
inspect
plan
release
deploy
status
recover
destroy
```

The exact names of the teams may vary. Do not add CLI commands before stable internal contracts.

<a id="5-buildplan--artifactdescriptor--deploymentintent"></a>

## 5. BuildPlan / ArtifactDescriptor / DeploymentIntent

Separation is mandatory:

```text
Project -> Discover -> BuildPlan -> Builder/CI
        -> ArtifactDescriptor(digest)
        -> Release Authorization
        -> Signed DeploymentIntent
```

`DeploymentIntent` is not a build recipe and does not use `latest` as an identity.

<a id="6-verified-deployment-path-должен-быть-реальным"></a>

## 6. Verified deployment path should be real

M2 shall physically provide:

```text
untrusted source
  -> bounded quarantine
  -> verify
  -> approved OCI registry
  -> digest confirmation
  -> Kubernetes image@sha256:<verified-digest>
```

Do not consider checking a local archive sufficient if runtime pulls another object.

<a id="7-approved-registry--practical-bridge"></a>

## 7. Approved registry — practical bridge

Don't write your own registry/CRI. Use of existing private OCI Registration as a trusted bridge.

Need:
- import/push verified content;
- registry digest confirmation;
- scoped credentials;
- explicit registry trust;
- failure handling;
- cleanup policy.

<a id="8-bootstrap--отдельная-процедура"></a>

## 8. Bootstrap - a separate procedure

Separately describe bootstrap:
- controller;
- policy store;
- operation store;
- release trust roots;
- approved registry;
- executor identity;
- target cluster/context;
- initial system images.

Bootstrap can automate Ansible/Terraform/OpenTofu/cloud-init/scripts, but not mix with runtime Recovery Controller.

<a id="9-профили--ортогональные-axes"></a>

## 9. Profiles - orthogonal axes

Do not use one mutually exclusive enum `production/onion/redteam/...`.

Use independent axes:

```text
environment
delivery_routes
service_publication
execution_restrictions
recovery_authority
lifecycle
```

Example:

```yaml
environment: research
delivery_routes: [tor, i2p]
service_publication: onion
lifecycle:
  mode: ttl
  ttl: 8h
recovery_authority: autonomous
```

This allows you to combine `redteam-lab + onion + ttl`, `production + tor delivery`, `blueteam + persistent`, etc.

<a id="10-red-teamcyber-range--first-class-operational-profile"></a>

## 10. Red-team/cyber-range — first-class operational profile

The platform should be convenient for authorized laboratories:
- fast bootstrap;
- isolated environment;
- TTL;
- automatic teardown;
- Tor/I2P publication;
- extended telemetry;
- recovery;
- reproducible scenario recreation.

The authorized C2/adversary-emulation component in the cyber range is seen as **workload**, not as an internal protocol platform.

Don't make it part of the core:
- infection;
- implant enrollment;
- stealth persistence;
- credential theft;
- anti-forensics;
- covert arbitrary tasking.

<a id="11-self-healing-должен-быть-эксплуатационным-контуром"></a>

## 11. Self-healing should be an operational circuit

After M3, the normal lifecycle is:

```text
Intent -> Deploy -> Observe -> Detect -> Plan -> Guard
       -> Execute -> Verify -> Continue / SafeMode
```

Mandatory:
- persistent operation journal;
- budgets;
- cooldown/backoff;
- UNKNOWN/indeterminate state;
- reconciliation;
- fresh post-action evidence;
- Safe Mode.

Recovery must survive the restart controller.

<a id="12-не-дублировать-kubernetes-native-healing"></a>

## 12. Do not duplicate Kubernetes native healing

Do not repeat what Kubernetes is already doing:
- replica reconciliation;
- normal Pod restart;
- Standard Deployment rollout.

First custom recovery action set:
- wait;
- retry fetch;
- Permitted change of source/route;
- abort/scoped freeze;
- verification-driven Safe Mode.

<a id="13-tori2p--рабочие-adapters-после-m3"></a>

## 13. Tor/I2P – Work adapters after M3

Each adapter passes one conformance suite:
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

Transport switch does not change the artifact identity.

<a id="14-service-publication-отделить-от-artifact-delivery"></a>

## 14. Service publication separates from artifact delivery

Do not mix `ArtifactTransport` and `ServicePublisher`.

For Onion/I2P publication, check separately:
- key/destination persistence;
- publish/unpublish;
- reachability;
- lifecycle;
- teardown;
- accidental public exposure;
- identity scope.

<a id="15-practical-transport-topology-mvp"></a>

## 15. Practical transport topology MVP

For the first test environment, choose a separate **lab gateway / transport service** over the mandatory Tor/I2P daemon on each worker.

Purpose:
- warm sessions;
- less coupling;
- Separation of identities by security domain;
- easier update/testing.

Reconsider the results of measurements.

<a id="16-ttl--teardown--обязательная-функция-временных-сред"></a>

## 16. TTL/Teardown – a mandatory function of time environments

Support:

```yaml
lifecycle:
  mode: ttl
  ttl: 8h
  destroy_after: true
```

Teardown success requires verification:
- resources removed;
- publication removed;
- temporary credentials revoked;
- partial cleanup reported.

<a id="17-status-и-audit--часть-ux"></a>

## 17. Status and audit – part of UX

The instrument must be able to show:
- accepted intent revision;
- artifact digest;
- current target;
- current delivery/publication route;
- recovery state;
- last verified state;
- operation history;
- terminal reason.

The user should not read SQLite manually for routine diagnosis.

<a id="18-operation-journal--часть-operational-model"></a>

## 18. Operation journal is part of the operational model

Keep a minimum:
- episodeID / operationID;
- intent revision;
- target UID;
- action;
- state;
- timestamps;
- evidence references;
- outcome.

After restart:
- restore the journal;
- Check ownership;
- reconcile UNKNOWN;
- do not reset budgets/cooldowns.

<a id="19-single-active-execution-authority"></a>

## 19. Single active execution authority

MVP:
- one active controller/executor;
- persistent local SQLite journal;
- Explicit ownership locking/fencing;
- no HA claim.

`replicas:1` is not enough as a guarantee.

<a id="20-telemetry-единая-для-operations-и-research"></a>

## 20. Telemetry for Operations and Research

Do not create a separate ML-only telemetry.

One normalized observation model should serve:

```text
status
recovery
audit
dataset
ML
```

Observation includes source, receive time, target UID/version, freshness, units, missing/unknown and validity window.

<a id="21-система-должна-работать-без-ml"></a>

## 21. The system should work without ML.

Prior to M6, the system must be a full-fledged working deterministic tool.

If the model is not available /timeout/incompatible:

```text
rules + guard
```

They're still workers.

ML is an advisor, not a mandatory runtime dependency.

<a id="22-первый-practical-vertical-slice"></a>

## 22. The first practical vertical slice

After M2 – M3 get:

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

Do it securely first. Then Tor. Then I2P.

<a id="23-red-team-like-operational-qualities-которые-переносим"></a>

## 23. Red-Team-like Operational Qualities

As universal infrastructure qualities:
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

Do not transfer malware-specific behavior to the core.

<a id="24-критерий-рабочего-milestone"></a>

## 24. The working milestone criterion

Each milestone should give not only interfaces, but also a script:

```text
command/config
  -> observable effect
  -> status
  -> testable failure
  -> recover/abort
  -> auditable result
```

The interface without the first user is a reason to revise the scope.

<a id="25-operational-goal-после-m4"></a>

## 25. Operational goal after M4

A system without ML must be able to:
1. accept the intention;
2. check authorization;
3. Get artifact on the authorized route;
4. check the artifact;
5. placed in an approved registry;
6. deploy to digest;
7. check the status;
8. journal;
9. survive the restart controller;
10. retry/failover within the scope of policy;
11. Go to Safe Mode;
12. Publish a workload through Tor/I2P of a separate capability.
13. Remove the ephemeral environment from TTL.
14. show the status to the operator.

This is a minimally convincing version of **self-driving tool**.

<a id="26-что-делать-astra-сейчас"></a>

## 26. What to do with Astra now

Don’t do all of this delta at the same time.

Follow `master-architecture-plan.md` and the current milestone. This delta changes the target UX, profile model, lifecycle, publication and operational requirements, but **M0-M6 does not require massive rewrite**.
