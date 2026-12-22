# ADR – Argo CD, Clean Architecture and A′ Scaling

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-09-29-GITOPS-SCALE.ru.md) · **English** · [简体中文](ADR-2026-09-29-GITOPS-SCALE.zh-CN.md)

</details>

<a id="adr--argo-cd-clean-architecture-и-масштабирование-a"></a>

Date: 29.09.2026. Status: **Accepted as a target product architecture; not implemented or verified**. Clarifies the former ADR from 28.09 and § 9 architectural report. Does not change I01 – I31 and the order of the initial M0.2. If the old document assigns Argo CD, CRD or scaling to `FUTURE/OUT` without reservation, apply this ADR: they are mandatory for industrial result after the diploma. A single-node diploma run is allowed as a test profile and not as a limitation of the data model.

<a id="решение-и-границы-владения"></a>

## Solution and boundaries of ownership

1. Industrial GitOps-entry - versioned Kubernetes CRD `SecureWorkload` with exact cluster/namespace/Deployment/container, digest OCI -artifact, `client_request_id`, authorized revision identifier, transport profile and reference to the verified release authorization. Argo CD applies **only CR**, and A′ Controller observes it, conducts the Guard, and entrusts Executor with a single precisely limited mutation of the target Deployment. The same Deployment fields don’t have to be controlled by Argo CD and A′ at the same time, otherwise self-heal and SSA will compete for ownership. Current CLI/Jenkins adapters are stored as separate inputs with the same domain contract; synchronous CLI can expect a separate read-only query after taking an asynchronous command.
2. `SecureWorkload.status` through status subresource reflects `observedGeneration` pegged to `operation_id`/`attempt_id`, Conditions (`Accepted`, `Progressing`, `Verified`, `AttentionRequired`, `Rejected`) and digest/link to `VerifiedOutcomeAttestation`. Custom Lua health check Argo CD for CR can display `UNKNOWN → Progressing`, `ATTENTION_REQUIRED → Degraded`, `succeeded` with the already issued certification for **current observedGeneration** → `Healthy`. `Synced` means the application of CR, not the confirmation of Deployment. Status/Argo health is a hint to the operator, not a proof of success: external CI and the auditor trust only the verified offline certification and the matching request. Older status from the previous generation does not give healthy.
3. Removing CR from Git requires a separate policy. By default, `retain` stops control and saves workload. Deployment should not be an object that is cascadingly removed from CR via ownerReference and does not receive an Argo tracking tag. If `decommission` is enabled, deletion is permitted only as a specifically authorized Effect with a confirmation protocol. Finalizer holds CR until a safe outcome is fixed. `ATTENTION_REQUIRED` requires an operator procedure and does not automatically remove finalizer. Prune cannot automatically be considered proof of the right to remove Deployment.
4. The input resolution for production GitOps must be verifiable and linked to principal/release authority, exact Git revision, digest intent, precise purpose, `client_request_id` and transport. Configured signature verification commit in Argo CD checks the source at sync, but the tracking tag reflects the application’s affiliation, not verified principal and not cryptographic binding of CR to revision. The revision information inside the CR/annotation is data until A′ associates it with a verified release authorization; Argo's access to Git and Kubernetes ServiceAccount does not in itself prove the initiator's authority over the target. A record signed by a trusted release authority is acceptable, a person's personal signature is not required; the method of obtaining and key rotation is subject to a separate protocol. For the CLI diploma, 28.09 retains its decision on authenticated, but not necessarily personally signed, user intent.

<a id="внутренняя-архитектура"></a>

## Internal architecture

The Argo/Kubernetes watch (`adapters/driving/k8soperator` as a guide) is a driving adapter. It translates the resource and its versions into asynchronous `SubmitIntent`, which returns `operation_id`, and the outcome is read separately. CLI/Jenkins causes the same application boundary. The domain defines TargetSpec, Authorization, Operation /Effect, transitions and Guard without Argo or client-go types. PostgreSQL, Kubernetes, KMS, ObservationWitness and publication status – driven adapters behind consumer-owned ports. Composition root links implementations. `spec` and `status` are not substitutes for the authoritative PostgreSQL store. For repeats from watch, the stable key is: verified cluster identity + namespace + CR UID + generation + digest spec + client_request_id; changing spec creates a new consistent Operation /Effect, and the same event does not cause a second dispatch. The status adapter mirrors the result asynchronously and can repeat the recording without re-mutation.

<a id="масштабирование-и-отказоустойчивость"></a>

## Scaling and fault tolerance

- Lay down the ControlDomain/Placement/CoordinationScope keys and protocol versions in the **new** basic scheme before implementing the first worker. All state transitions, budgets, evidence, and rights are addressed by the exact domain; do not use global singleton lines as a hidden invariant. The first working profile can have one cluster, one scope and one instance.
- Several Controller /worker replicas parse the areas by transactional claim/lease in PostgreSQL with monotonous era and CAS; each transition before the effect checks the actual epoch and scope. The Kubernetes Lease may improve leader availability, but it alone does not shield the already-sent external effect. `may_have_been_sent` is fixed to I/O; after a loss of response, the new leader first classifies uncertainty through Witness /reconciliation rather than repeating it blindly. `exactly-once` external effect is not a promise.
- Minimum industrial acceptance: two Controller replicas, two independent workload scopes and competitive worker; crash of the old owner after `may_have_been_sent`, stale epoch and repeat watch-event do not give a second blind dispatch or someone else's mutation. The horizontal increase in replicas can then be documented. Multi-cluster is supported by the key/port structure, but only declare it to work after a separate e2e on two clusters and checking the isolation.
- Additionally: reversibly updated CRD/DB schemas, delayed/repeated status update, backpressure and queue limits, UNKNOWN delay and accumulation metrics, backup/restore PostgreSQL, key rotation, incident procedure and rollback verification. The SLO and load profile are set before the "scales in sales" statement.

<a id="вехи-и-критерии"></a>

## Milestones and criteria

| Milestones | Mandatory certificate |
|---|---|
| M0.2 and baseline | Replayed red test, missing two `update-context` executables, full green Go run and new commit. |
| Schema/contract review | Versioned CRD and field ownership table; migration with scope keys, epoch/CAS and competitive claim tests; explicit prune semantics. Do it before fixing the new SQL-base. |
| Diploma GitOps - Vertical | `controller-runtime` adapter with `envtest`, then e2e in `kind` with real Argo CD: CR → Guard/Executor/ObservationWitness → DSSE attestation → status for the current generation. `UNKNOWN` remains Progressing; Argo health is not a proof. Single node profile is acceptable, restrictions are documented. |
| Production gate | Two Controller /worker replicas, race/failure, multiple workloads, revoke/rotation check, upgrade/restore and load profile. There is no double writer for Deployment. |

Evaluation [O] with one experienced Go/Kubernetes/PostgreSQL developer after the finished core: CRD + Argo vertical 3 – 6 weeks, coordination replicas/fencing 5 – 9 weeks, lifecycle / operational testing 4 – 8 weeks; work partially overlaps, benchmark **3 – 6 months over core**. A broader 1, 5-3 man-month estimate for integration is only reasonable if it involves contract, testing and operator training, rather than the entire HA production. The share of 10 – 15 % of the volume is not accepted without a measured task base. From the current legacy M0.2 to the full industrial A′, along with the ObservationWitness, SQL, formal and ML parts, the **at least 6 – 12 months** benchmark with affordable infrastructure and stable volume. It's planning, not a promise of deadline; more precisely after the green baseline and the team's assessment.

<a id="незакрытое"></a>

## Unclosed.

The specific CRD/status format, release authorization scheme, `decommission` right model, sharding method and SLO require design and testing. The first CRD can have a single served/storage version of `v1alpha1`; conversion webhook is needed for incompatible multiversion migration, not automatically from the first commit. ApplicationSet can create applications for multiple clusters, but this does not prove the multi-cluster security of A′ or the common database and operator in each cluster; topology solves the individual ADR and e2e. PreSync/PostSync hook does not perform a mutation of protected Deployment instead of Executor. Previous 22/23 schemes show direction; they do not indicate implementation. Flux support is a standalone adapter after validating the overall Argo CD contract. `cilium/ebpf` and `go-libp2p` are not part of the critical path of integration. The certification format and the new name of the process are in `ADR-2026-09-29-ATTESTATION-INTEROP.md`.

[Source document](../../../../handoff/ADR-2026-09-29-GITOPS-SCALE.md)
