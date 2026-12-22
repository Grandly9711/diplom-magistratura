# Logical data model for the A′ operation store (target design)

<details>
<summary>In other languages</summary>

[Русский](DATA-DICTIONARY.md) · **English** · [简体中文](DATA-DICTIONARY.zh-CN.md)

</details>

<a id="даталогическая-модель-operation-store--target-a"></a>

Filenames absent from the available Git history are shown as plain text.

Model version 2026-09-12. This PostgreSQL schema describes the M2–M3 design target. Implementation status must be checked against the migrations.

Related files

- [operation-store-target.postgresql.sql](operation-store-target.postgresql.sql) – PostgreSQL DDL of mandatory volume;
- [postgres-role-bootstrap.sql](../witness-signature-check-2026-09-28/postgres-role-bootstrap.patched-12-09-snapshot.sql) (historical version of test environment) is a privilege group roles template.
- [../POSTGRES-SECURITY.md](../POSTGRES-SECURITY.en.md) – placement, mTLS, encryption, roles and backup
- [../CRYPTOGRAPHY-KEY-COMPROMISE.md](../CRYPTOGRAPHY-KEY-COMPROMISE.en.md) - trust epoch and compromise recovery
- `../diagrams/12-core-data-er.mmd` — identity, runtime and planning.
- `../diagrams/16-execution-audit-er.mmd` — operation, effect, attempt and audit.
- `../diagrams/17-recovery-evidence-er.mmd` — recovery, budgets and evidence.
- `../diagrams/13-research-data-er.mmd` — optional research extension.

The PostgreSQL DDL uses `UUID`, `BIGINT` and `TIMESTAMPTZ`. The ER diagrams show those physical types. The DDL is authoritative for composite `UNIQUE` constraints, partial indexes, functions and triggers.

<a id="1-единицы-идентичности"></a>

## 1. Identity units

| field | Meaning. | Prohibited actions |
|---|---|---|
| 'owner_instance_id' | Stable identity of one controller installation | Generate again at each launch |
| 'store_uuid' | Identity of a specific operation store | Think of the missing or empty store as new automatically. |
| 'intent_id + revision' | Accurate accepted version of intent | Refer only to the revision number without intention |
| 'operation_id' | Technical identifier of logical operation and audit | Used as a key of idempotence |
| 'idempotency_version + idempotency_key' | Stable key of logically identical request | Include time, run ID, epoch or attempt number |
| 'effect_id' | One Canon external effect within Operation | Create a new effect for regular retry |
| 'attempt_id' | One Physical Attempt at Sending | Reuse after the end result |
| 'plan_digest' | Digest Canonical Plan | Calculate from unstable serialization /map order |
| 'cluster_identity_id' | Identity of the actual API endpoint + CA/SPKI | Use the name kubeconfig context as identity |
| 'resource_id' | Logical Kubernetes - The objective of GVR/ns/name | Consider it proof of ownership. |
| 'binding_digest' | Proven compliance resource ⁇  UID  ⁇ owner ⁇ container | Save without fresh verification evidence |

<a id="2-группы-таблиц"></a>

## 2. Groups of tables

<a id="21-store-и-active-mutation-coordinator"></a>

### 2.1 Store and Active Mutation Coordinator

| Table | Purpose | Variability |
|---|---|---|
| 'owner_instances' | Stable owner ID, which is placed in the resource marker | Rarely variable |
| 'store_metadata' | Singleton: UUID, schema version, canonicalization version | Only overt migrations |
| 'executor_epochs' | History of lease/epoch performers | Append + End of Epoch |
| 'executor_fence' | Singleton projection of the current epoch | Mutable CAS |
| 'controller_runs' | Process launches and outcomes | Append + terminal state |

Warranty: PostgreSQL row lock, lease and epoch limit the active coordinator to the available store. They do not provide exactly-once Kubernetes effect and are not fencing tokens verified by remote Kubernetes API.

<a id="22-clustersession"></a>

### 2.2 Cluster/session

| Table | Purpose |
|---|---|
| 'cluster_identities' | Canonical digest API endpoint + CA/SPKI and additional incarnation signal |
| 'kube_sessions' | Immutable snapshot kubeconfig, capability and identity of a particular runtime session |

'context_label' exists only for diagnosis. Before each mutation phase, the performer recalculates the identity and compares it to 'cluster_identity_id'.

Each session has exactly one capability:

- 'observe';
- 'mutate_owned';
- 'bootstrap'.

These are different consumer-owned ports and different RBAC credentials.

<a id="23-intent-и-plan"></a>

### 2.3 Intent and plan

| Table | Purpose |
|---|---|
| 'accepted_intents' | Immutable revisions: target, artifact digest, ArtifactAuthorization and Guard policy digest |
| 'resource_identities' | Normalized namespaced Deployment in GVR/ns/name |
| 'deployment_plans' | Canonical plan with inventory digest |
| 'plan_resources' | The exact intended effects and preconditions of each resource |

For A′ only:

- 'apps/deployments';
- non-empty namespace;
- the exact name of workload;
- the exact name of the container;
- 'strategy=kubernetes_ssa';
- "create" through atomic Kubernetes Create;
- 'ssa_update' only after `OwnedTargetSnapshot`: fresh exact-read must match prior active `resource_bindings` to cluster/resource/UID/owner/container. One owner marker is insufficient.

'AlreadyExists' after Create means read and re-plan. It never turns into an automatic SSA-upsert.

<a id="24-logical-operation-effect-и-attempt"></a>

### 2.4 Logical operation, effect and attempt

| Table | Cardinality | Purpose |
|---|---:|---|
| 'operations' | 1 on idempotency key | Logical team |
| 'operation_transitions' | N on operation | Append-only history of the aggregational state |
| 'effects' | 1..N on operation. | Canonical external effect |
| 'effect_attempts' | 1..N on effect. | Physical Dispatch Attempts |
| 'attempt_transitions' | N on attempt | Append-only FSM |
| 'guard_decisions' | Exactly 1 on the attempt that came to the decision | Linking permission to exact digests |
| 'effect_receipts' | 0..N on attempt. | API response, verification or reconciliation observation |
| 'verification_evidence' | 0..N on operation. | Proof of the desired state/absence/conflict |
| 'resource_bindings' | 0..1 active on logical resource | Current projection of proven ownership |

Retry is a new 'effect_attempts' of the same 'effects'. It is allowed only after the previous attempt was completed 'failed_no_effect' with 'observed_effect_status = absence_proven'.

Each Kubernetes-effect refers to an exact `deployment_plans.plan_id`. Re-plan creates a new Effect of the same logical Operation; it does not replace the plan from the previous attempt. Physical DDL allows temporary `0..N` transitions/effects/attempts within a transaction, while the domain aggregate after a successful reserve must contain the corresponding daughter entries.

<a id="25-recovery-knowledge-и-budgets"></a>

### 2.5 Recovery knowledge and budgets

| Table | Purpose |
|---|---|
| 'recovery_episodes' | One limited recovery episode |
| 'observations' | Fresh/stale/unknown snapshot target, clock and transport outcomes |
| 'budget_accounts' | Limits on attempts, cost, contacts and leakage |
| 'budget_reservations' | /consume/release reserve for a specific attempt |
| 'cooldowns' | Persistent prohibitions up to the wall-clock moment |

In `dispatch_status=may_have_been_sent`, the contact/leakage budget is considered spent even in timeout. The token is written to an external I/O and intentionally means that it can be sent, rather than a confirmed network send. In the case of ‘indeterminate’, the reserve is not automatically refunded.

<a id="26-evidence"></a>

### 2.6 Evidence

'evidence_objects' only stores schema version, digest and a reference to durable object. Secrets, kubeconfig and credentials are not recorded in evidence/journal. Retention evidence should not be dependent on TTL workload.

<a id="27-artifact-trust-и-компрометация-ключей"></a>

### 2.7 Artifact Trust and key compromise

| Table | Purpose |
|---|---|
| `trust_epochs` | Append-only History of Trust Changes |
| `trust_state` | Singleton of current trust epoch and emergency lockdown |
| `trust_policy_versions` | Immutable versions of the issuer/identity/threshold rules |
| `signer_identities` | Public identity/key metadata and current status |
| `key_compromise_events` | Append-only suspected/confirmed compromise |
| `artifact_signature_evidence` | Digest signature bundle, signer and transparency evidence |
| `artifact_authorizations` | Final verdict for accurate artifact digest at trust epoch |
| `artifact_authorization_signatures` | Signer set and threshold provenance |

private key is not present in these tables. When compromised, a new trust epoch is created, the signer becomes `suspected/revoked`, the old resolutions cease to be relevant, and the associated active ResourceBinding is translated into `quarantined`.

<a id="3-состояния-effectattempt"></a>

## 3. Conditions EffectAttempt

| State | Dispatch | Effect observation | terminal |
|---|---|---|---|
| 'proposed' | 'not_committed' | 'not_checked' | no |
| 'reserved' | 'not_committed' | 'not_checked' | no |
| 'executing' | 'may_have_been_sent' | 'unknown/not_checked' | no |
| 'verifying' | 'response_received' | 'not_checked/unknown' | no |
| 'indeterminate' | 'may_have_been_sent/response_received' | 'unknown' | no |
| 'reconciling' | without a new dispatch | 'unknown' | no |
| 'succeeded' | confirmed | 'effect_observed' | yes |
| 'failed_no_effect' | any | 'absence_proven' | yes |
| 'reconciled_absent' | After a possible dispatch | 'currently_absent' | yes |
| 'denied' | 'not_committed' | 'not_checked' | yes |
| 'noop' | 'not_committed' | 'not_checked' | yes |
| 'cancelled' | 'not_committed' | 'not_checked' | yes |
| 'attention_required' | doesn't | 'unknown' | yes |

Timeout is not `failed_no_effect`. Fresh GET with NotFound proves only the current missing target (`reconciled_absent`), but not the historical lack of effect. Only the new plan/effect and the new Guard cycle are allowed. Repeat the attempt of the same Effect is allowed only with an authoritative `absence_proven` or local cancellation before the dispatch marker.

<a id="4-транзакционные-протоколы"></a>

## 4. Transaction protocols

<a id="accept-revision"></a>

### Accept revision

In one PostgreSQL transaction under the lock line intent stream:

1. Read the maximum revision of the stream;
2. Reject a smaller revision;
3. the same revision + the same digest return idempotently;
4. Reject the same revision + other digest as a conflict
5. Insert a large revision.

<a id="reserve-before-effect"></a>

### Reserve before effect

In one PostgreSQL transaction with `SELECT ... FOR UPDATE` /version CAS:

1. Check the executor epoch and lease.
2. Check the current trust epoch and ArtifactAuthorization.
3. Find the operation by idempotency key;
4. compare 'request_digest' when repeated;
5. Create operation/effect on a new request.
6. Ensure that there is no unresolved attempt;
7. Create a 'proposed' attempt;
8. write immutable GuardDecision;
9. Atomically reserve all budgets;
10. Translate attempt to ‘reserved’ and operation to ‘active’;
11. commit.

Prior to commit, external call is prohibited.

<a id="mark-dispatch"></a>

### Mark dispatch

Before an external I/O, a separate transaction reverts the epoch and translates:

    reserved/not_committed → executing/may_have_been_sent

If the process falls after commit, the outcome is conservatively considered 'indeterminate'.

<a id="completereconcile"></a>

### Complete/reconcile

Receipt and transition are recorded in a single transaction. `resource_bindings` is updated only with `verification_evidence(verdict=matches)`, which matches operation/resource/UID/RV. In a owner/UID/cluster identity conflict, `attention_required` is created; automatic retry is prohibited.

<a id="5-fail-closed-startup"></a>

## 5. Fail-closed startup

1. Install mTLS connection to `sslmode=verify-full` under runtime role.
2. Compare `store_uuid` to the expected value from the external configuration.
3. Check the compatibility of schema/canonicalization version.
4. Block singleton fence row and get a new lease/epoch.
5. Check current trust epoch and no emergency lockdown.
6. Download all unresolved attempts.
7. Attempts of the Old Epoch after possible dispatch transfer to `indeterminate`.
8. Perform read-only reconciliation.
9. Only after classifying open attempts to enable readiness.

The database is created by a separate /capability 'init-store' command.

<a id="6-уровни-обеспечения-инвариантов"></a>

## 6. Levels of provision of invariant

The scheme deliberately distinguishes three levels:

1. **PostgreSQL DDL** - FK/CHECK/UNIQUE, partial indexes, immutable audit rows, safe-retry, trust epoch, ArtifactAuthorization and compliance with Guard context, plan/session/episode and active binding proofs.
2. **Store adapter transaction** - current state + transition, CAS versions, reserve of all budget dimensions, commit dispatch marker to I/O.
3. **Domain/Kubernetes conformance suite** is FSM junction tolerance, canonical byte encoding, freshness and server-enforced UID/resourceVersion precondition, exact mutation scope.

<a id="61-инварианты-которые-проверяет-не-только-sql"></a>

### 6.1 Invariants that are not only tested by SQL

The following properties require domain validation and general conformance suite:

- the admissibility of a specific transition FSM;
- The current state + append-only transition
- the sum of `behavior_probability_ppm` for unmasked candidates is equal to 1 000 000;
- The guard decision is in accordance with the byte-for-byte canonical plan.
- The actual cluster fingerprint coincides before each mutation.
- Kubernetes UID/resourceVersion precondition is fulfilled
- The supported API server does reject conditional SSA when UID/RV is incorrect.
- mutation affects only the permitted fields of the target container.
- The new attempt is not available until the previous indeterminate.
- The evidence is fresh and obtained after the effect.
- There are no secrets in payload/result/evidence references.

<a id="7-m2m3-и-optional"></a>

## 7. M2/M3 and optional

Mandatory volume A′:

- store/owner/epoch metadata;
- exact accepted intent revision;
- kube session + cluster identity;
- plan and exact resource precondition;
- operation/effect/attempt;
- Guard decision;
- transitions, receipts, verification evidence;
- current resource binding;
- attempts/contacts/leakage budgets;
- unknown-outcome reconciliation.

Optional migration M5 – M6:

- `experiment_manifests`;
- 'planner_decisions';
- complete ordered 'planner_candidates';
- finalizing `planner_choices` with digest total candidate set
- post-mask behavior-policy probability of each candidate;
- `guard_planner_bindings` to the selected candidate only;
- `planner_outcomes` with observed success/latency/cost/contact/leakage, horizon and censoring.

For IPS/DR, a probability journal is not enough. We need a real exploration policy, overlap/positivity diagnostics, and target policy to be limited to support behavior policy. Deterministic policies with 0/1 probabilities are acceptable for on-policy/poster comparison, but do not provide support for counterfactual evaluation of alternatives.

Outside of protection: multi-node/region HA PostgreSQL, shared ownership, cluster-scoped resources, Helm/Skaffold/Kompose receipts, remote status API and multi-cluster. Backup/PITR and restore verification are mandatory as operational protection, but are not a stand-alone scientific thesis.

<a id="witness-и-свежесть-evidence-миграция-2026-09-22"></a>

## Witness and freshness evidence (2026-09-22 migration)

Source: `schema/migration-2026-09-22-witness-freshness.postgresql.sql`. Invariants I28, I29.

<a id="pipeline_securitywitness_keys"></a>

### `pipeline_security.witness_keys`

Keys to an independent witness. Private material is not stored.

| field | Purpose |
|---|---|
| `witness_key_id` | Key ID |
| `public_material_digest` | Digest public key, UNIQUE |
| `key_ref` | Link to public key for offline signature verification |
| `status` | `active`, `suspected`, `revoked`, `retired`; only `active` is accepted |
| `trust_epoch` | trust epoch; past era key not accepted |
| `not_before`, `not_after` | The key window is checked with server time |

<a id="pipeline_auditobservation_requests"></a>

### `pipeline_audit.observation_requests`

Challenge to get evidence. Nonce and deadlines are assigned by the server.

| field | Purpose |
|---|---|
| `observation_request_id` | Request ID |
| `attempt_id`, `resource_id` | Attempt and purpose for which the request is issued; evidence for others is rejected |
| `nonce` | 32 random bytes from `gen_random_bytes`, UNIQUE |
| `predicate_version` | Version of the verifiable predicate |
| `issued_at`, `expires_at` | Challenge window for server clocks |
| `state` | `issued` → `answered` or `expired`; the answer is received exactly once. |

<a id="расширение-pipeline_auditverification_evidence"></a>

### Expansion of `pipeline_audit.verification_evidence`

| field | Purpose |
|---|---|
| `observation_request_id` | One-to-one query connection; mandatory for binding activation |
| `witness_key_id`, `witness_signature_digest`, `signature_ref` | Key and signature Witness |
| `signed_content_digest` | Must match with `evidence_objects.content_digest`. |
| `desired_state_status`, `effect_history_status`, `resource_presence` | Three independent axes of outcome |
| `witness_observed_at` | Witness clock time; **informational** is not involved in inspections. |
| `received_at` | Reception time by server clock; overwritten by trigger, cannot be transmitted |

Recorded via `pipeline_api.submit_evidence` only. Append-only table.

The **Checking line.** database guarantees the sender role, a valid key, an unused nonce, a challenge window, and binding to the attempt and goal. The cryptographic signature Ed25519 PostgreSQL does not validate: it is checked by Controller before `finalize_attempt` and an offline auditor by `signature_ref`.
