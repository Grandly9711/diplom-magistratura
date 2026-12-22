# Decision and evidence catalogue

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../README.en.md) · [Module directory](../docs/wiki/modules.en.md)

The catalogue connects a date and question to a decision, report and Git snapshot. It distinguishes design requirements from measured outcomes.

**How to interpret the result**

Cite the revision and run conditions. Current commands are indexed in the workflow reference for this branch.

**Objects and fields**

| Element | How to read it |
|---|---|
| Decision owner | A command receives only the authority assigned to its role. The architecture diagram locates the requester, witness and result consumer separately. |
| Revision and supporting evidence | A design decision describes a requirement. Code and a versioned protocol record establish its implementation status. |

Implementation · [ARCHIVE.md](ARCHIVE.en.md)

Check or fixture · [INTEGRATION-all-work-2026-10-29.json](INTEGRATION-all-work-2026-10-29.json)

[Definitions](../docs/wiki/entities.en.md#identifiers) · [Algorithm](../docs/wiki/workflows.en.md#layers)

<a id="record"></a>

<a id="uml-и-даталогическая-модель-pipeline-tool-a"></a>

## UML and the pipeline-tool A′ data model

File names that are not in the available Git history are listed without reference.

Version: 2026-09-12<br>
Appointment: Demonstration to the teacher, alignment of architecture and canonical context for agents.

Quick Entry: Unified Atlas of All Charts (`ALL-DIAGRAMS.md`), Demonstration Script (`PRESENTATION-NOTES.md`), [context](../docs/wiki/records/handoff/AGENT-CONTEXT.en.md), Implementation Links (`REFERENCES.md`) and Consolidated revision of PostgreSQL/crypto/Scheme No. 03 (`ARCHITECTURE-REVISION-2026-09-12.md`).

Scientific vector:

> Method of safe recovery of delivery of signed OCI artifacts to Kubernetes
> Selective disruption of network availability.

Architectural style - Hexagonal Architecture / Ports and Adapters on top of the MAPE-K cycle. The main GoF is the pattern of the target scientific core - State; Strategy, Command and Adapter are additionally used. If only `switch` is left in the code / transition table without state objects, this should be honestly called explicit FSM, and not the implementation of GoF State.

<a id="1-статусы-модели"></a>

### 1. Model statuses

| marker | Meaning. |
|---|---|
| AS-IS | Confirmed current status. According to the source documents, M0.1, M0.3a and M0.5 were implemented |
| PROPOSED-OLD | A previously proposed solution that is not considered an implementation |
| TARGET-A′ | Mandatory Target Architecture for the A′ Thesis |
| OPTIONAL | Only if there is time and the need for experimentation. |
| FUTURE/OUT | Extension not required for protection |

All diagrams below depict TARGET-A, unless expressly stated otherwise.

Canonical 22 file `diagrams/*.mmd`. Their source code is stitched in blocks of code in [[ALL-DIAGRAMS]] and rendered by Obsidian directly from the text; there is no catalog with raster export in the repository. If necessary, SVG is collected for printing by `render-diagrams.sh` from `diagrams/*.mmd` and does not commit to the repository.

<a id="2-что-считать-канонической-архитектурой"></a>

### 2. What is considered canonical architecture?

The main typed chain:

    TargetSpec
      → KubeSession
      → TargetResolution
      → ActionPlan
      → GuardDecision
      → AuthorizedCommand
      → ExecutionReceipt
      → VerificationEvidence
      → BoundTarget

Guard — stateless Policy Decision Point. The property belongs to Operation /EffectAttempt FSM and operation store. Executor is a Policy Enforcement Point and only accepts AuthorizedCommand.

`OwnedTargetSnapshot` and `BoundTarget` are different types. The first is a pre-effectual fresh read result, coinciding with a prior trusted `ResourceBinding`; the second is a post-effect projection created only from `VerificationEvidence(matches)`.

Creation and updating have different protocols:

- AbsentTarget → Kubernetes Create with owner marker
- AlreadyExists → re-read and new plan, but not SSA-upsert
- OwnedTargetSnapshot → conditional SSA only allowed fields, dedicated field manager, `force=false`, UID and resourceVersion inside server-enforced request;
- Foreign/Ambiguous/Unsupported Fail Closed Until Mutation

Retry only creates a new EffectAttempt inside the former Operation and Effect after an authoritative `NO_EFFECT`. The current `NotFound` proves only `CURRENTLY_ABSENT`, and the continuation requires a new Plan /Effect and Guard cycle. The Indeterminate outcome always goes through read-only reconciliation first.

<a id="3-каталог-диаграмм"></a>

### 3. Diagram catalogue

<a id="31-контекст-и-компоненты"></a>

#### 3.1 Context and components

| № | Diagram | Explains |
|---:|---|---|
| 01 | System Context (`01-system-context.mmd`) | Actors, External Systems and Three trust boundary s |
| 02 | Hexagonal Components (`02-hexagonal-components.mmd`) | Driving adapters, use cases, clean kernel, PEP, ports and adapters |
| 11 | Deployment (`11-deployment.mmd`) | Runtime nodes, RBAC/capabilities, isolated PostgreSQL and optional advisor/Tor |
| 20 | Presentation architecture (`20-architecture-presentation-view.mmd`) | Compact diagram for the main slide |
| 21 | Threat and fault model (`21-threat-fault-model.mmd`) | Assumptions, scope denials, competitive actor and explicit out-of-scope |

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/01-system-context.mmd`

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/02-hexagonal-components.mmd`

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/20-architecture-presentation-view.mmd`

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/21-threat-fault-model.mmd`

<a id="32-доменная-модель"></a>

#### 3.2 Domain model

| № | Diagram | Explains |
|---:|---|---|
| 03 | Target domain classes (`03-target-domain-class.mmd`) | Intent, session, identity, target resolution and ownership proof |
| 04 | Operation domain classes (`04-operation-domain-class.mmd`) | Recovery episode, policy, operation/effect/attempt, command, receipt and evidence |
| 19 | GoF State (`19-gof-state-pattern.mmd`) | Context, State interface, concrete states and TransitionResult |

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/03-target-domain-class.mmd`

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/04-operation-domain-class.mmd`

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/19-gof-state-pattern.mmd`

<a id="33-поведение-и-отказоустойчивость"></a>

#### 3.3 Behavior and fault tolerance

| № | Diagram | Explains |
|---:|---|---|
| 05 | Main deploy sequence (`05-main-deploy-sequence.mmd`) | Complete successful/rejected deploy from intent to evidence |
| 06 | Ownership create/update (`06-ownership-create-update-sequence.mmd`) | Pre-effect ownership, create race and secure update |
| 07 | Unknown outcome reconciliation (`07-unknown-reconciliation-sequence.mmd`) | Startup, store UUID, epoch, indeterminate and reconciliation |
| 08 | Recovery MAPE-K (`08-recovery-mape-k-sequence.mmd`) | Monitor-Analyze-Plan-Execute-Knowledge and double-check Guard |
| 09 | [EffectAttempt state machine](diagrams/09-effect-attempt-state.mmd) | Full FSM and blind retry ban |
| 10 | Deploy activity (`10-deploy-activity.mmd`) | Algorithm of decision-making in one scheme |
| 14 | Write-ahead transaction (`14-write-ahead-transaction-sequence.mmd`) | Transactional Boundary to External Effect |
| 18 | Guarded artifact acquisition (`18-guarded-artifact-acquisition-sequence.mmd`) | Fetch /trust lookup as a separate effect from budget to network contact |
| 24 | Witness evidence protocol (`24-witness-evidence-protocol.mmd`) | Challenge-bound Obtaining Evidence: Nonce and Server Term, Witness Signature, Acceptance Check |

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/05-main-deploy-sequence.mmd`

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/09-effect-attempt-state.mmd`

<a id="34-данные-и-научная-трассируемость"></a>

#### 3.4 Data and scientific traceability

| № | Diagram | Explains |
|---:|---|---|
| 12 | Identity and planning ER (`12-core-data-er.mmd`) | Store identity, runtime, cluster/session, intent and immutable plan |
| 16 | Execution and audit ER (`16-execution-audit-er.mmd`) | Operation /effect/attempt, Guard, receipts and append-only audit |
| 17 | Recovery and evidence ER (`17-recovery-evidence-er.mmd`) | Episodes, budgets, observations, evidence and current binding |
| 13 | Research ER extension (`13-research-data-er.mmd`) | Manifest, full candidate set, choice, Guard binding and observed outcome |
| 15 | Research traceability (`15-research-traceability.mmd`) | Linking Hypotheses, Architectural Mechanisms and evidence/tests |

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/12-core-data-er.mmd`

See diagram in [[ALL-DIAGRAMS]] and source `diagrams/15-research-traceability.mmd`

ER diagrams 12, 16 and 17 are three representations of one physical core diagram, not three different bases. Figure 13 is a separate optional migration.

<a id="4-инварианты-target-a"></a>

### 4. Invariants TARGET-A

| ID | Invariant | Basic mechanism |
|---|---|---|
| I01 | The mutation affects only the exact namespaced Deployment /container. | TargetSpec, exact read, MutationScope |
| I02 | An alien or ambiguous object does not change. | TargetResolution=Foreign/Ambiguous → deny |
| I03 | Ownership is checked before effect | prior trusted binding + fresh pre-read + stable owner marker; marker alone insufficient |
| I04 | Create a race doesn’t change someone else’s object. | Create; AlreadyExists → re-read/re-plan |
| I05 | Update is linked to UID/resourceVersion and owner ID atomically on the server | conditional SSA request; stale UID/RV must be rejected by conformance test |
| I06 | Context name is not considered a cluster identity. | endpoint + CA/SPKI digest + incarnation signal |
| I07 | Cluster identity is checked before each mutation phase | KubeSession revalidation |
| I08 | Observe, MutateOwned and Bootstrap are different session/capability and RBAC | individual handles, ports/adapters/credentials with one cluster identity |
| I09 | Artifact is only accepted for pinned digest and unexpired ArtifactAuthorization. | Signer identity, trust-policy version, transparency evidence and current trust epoch |
| I10 | Guard decision linked to exact plan/policy/session/target digest and deadline | GuardDecision + AuthorizedCommand |
| I11 | Executor does not accept untested ActionPlan | AuthorizedCommand |
| I12 | Each external effect is reserved and logged up to I/O. | PostgreSQL transaction + row locks/CAS + may-have-been-sent marker including artifact/network contact |
| I13 | Operation ID and Idempotency Key are not mixed. | individual fields and UNIQUE `(idempotency_version, idempotency_key)` |
| I14 | Unknown outcome does not cause blind retry | `CURRENTLY_ABSENT` is not equal to `NO_EFFECT`; same-Effect retry only after authoritative proof |
| I15 | Budgets/cooldowns Receives Restart and Atomically Reserved | operation store + budget accounts |
| I16 | Empty/substituted store is not considered the first launch. | expected store UUID + explicit init |
| I17 | Single writer not declared exactly-once/fencing K8s API | fair-limit |
| I18 | Receipt does not produce BoundTarget without fresh evidence | Verifier + resource binding projection |
| I19 | Each Kubernetes Effect is associated with an accurate immutable Plan. | retry saves Effect /Plan; re-plan creates new Effect |
| I20 | Target resolution and post-effect binding are not mixed. | OwnedTargetSnapshot to effect; BoundTarget/ResourceBinding after matching evidence |
| I21 | Compromise of the signer immediately revokes authorizations that have not yet been dispatched | atomically recorded incident + trust epoch increment + PEP recheck |
| I22 | Affected working workload is not automatically deleted | quarantine, revalidation and only independently authorized rollback |
| I23 | Caller does not declare evidence-dependent terminal outcome on its own | **Designed, not implemented in DDL.** The target mechanism is the `finalize_attempt(verification_id)` procedure; prior to its occurrence, the warranty is based only on CHECK `effect_attempts` restrictions linking the terminal state to `observed_effect_status`. |
| I24 | Reassignment of CoordinationScope does not allow simultaneous mutation rights of the old and new scope | **Designed, not implemented in DDL.** The current `CoordinationScope` scheme does not have a single global `executor_fence`, so the scope reassignment is impossible to build. The invariant becomes meaningful after migrating to scope-keyed lease |
| I28 | The entity executing the external effect does not create permissions and GuardDecision, nor does it testify to its result. | separate processes and roles of Controller/Executor/Witness `VerificationEvidence` is signed by the Witness key. |
| I29 | Fresh evidence is determined by the challenge window, not the bearer clock. | nonce and `expires_at` on server clock, `received_at` on the database side; `witness_observed_at` information |
| I30 | Safety does not depend on the behavior of the trained adviser | Candidates disguise themselves as a challenge, selection rechecked by Guard, `ABSTAIN` rolls back on deterministic politics |

> Numbers I25, I26 and I27 **not used**. They were reserved by the extension of the signed
> User intent that is not included in the model. Numbers are not reused or reused.
> Renumbered so that references in the history of changes remain unambiguous.

<a id="5-gof-и-архитектурные-паттерны"></a>

### 5. GoF and architectural patterns

| Pattern. | Place. | Limitation |
|---|---|---|
| State | `EffectAttemptContext → AttemptState → ConcreteState` (19 (`19-gof-state-pattern.mmd`)) | Guard stateless; persisted state code remains canonical |
| Strategy | RecoveryPolicy and Transport | The strategy only offers; Guard allows |
| Command | AuthorizedCommand | ActionPlan — immutable value object; Executor only accepts authorized command-capability |
| Adapter | Kubernetes, PostgreSQL, transport, verifier, clock | Ports announced by the consumer |
| Decorator | Metrics/tracement /timeout one transport attempt | Retry and route switch not to hide in Decorator |
| Facade | TransportGateway / application API | Don’t put politics inside the facade |

Chain of Responsibility is not used here: the workflow stages are mandatory and create different typed results. Global init-registry is also not used. TransportCatalog is assembled by composition root and implemented via DI.

<a id="6-даталогические-артефакты"></a>

### 6. Datalogical artifacts

- [Data dictionary](schema/DATA-DICTIONARY.en.md) – values of entities, states and transactions
- [PostgreSQL reference DDL](schema/operation-store-target.postgresql.sql) is the mandatory TARGET A′.
- [PostgreSQL role bootstrap](witness-signature-check-2026-09-28/postgres-role-bootstrap.patched-12-09-snapshot.sql) (version of historic test environment), TLS/HBA (`pg_hba.conf.example`) and NetworkPolicy (`postgres-network-policy.example.yaml`) – minimum insulation
- [Research logging extension](witness-signature-check-2026-09-28/research-logging-extension.postgresql.sql) (version of historical test environment) – only if ML/off-policy remains in the experiment.
- [PostgreSQL security profile](POSTGRES-SECURITY.en.md) – trust boundary, roles, backup/PITR and checks
- [Key-compromise protocol](CRYPTOGRAPHY-KEY-COMPROMISE.en.md) – revocation signer, trust epoch, quarantine and reauthorization.

Key division of data:

    operation = logical deduplication command
    effect = canonical conceived external effect associated with exact plan
    attempt = physical attempt to send
    receipt = observed response or reconciliation result
    evidence = proof of actual state

`dispatch_status=may_have_been_sent` is a conservative write-ahead fact: it is fixed before I/O and does not claim that the network has actually received the request.

<a id="7-что-было-исправлено-относительно-старых-предложений"></a>

### 7. What has been corrected regarding the old proposals

The following provisions of the source documents are not carried over to TARGET-A:

1. D4 with application output after effect is replaced by pre-effect ownership protocol.
2. Single Target is divided into TargetSpec, KubeSession, TargetResolution and BoundTarget.
3. The Kubeconfig context and the kube-system UID are not separate cluster identities.
4. operation_id is the idempotency key.
5. Nullable namespace is forbidden; thesis scope is only namespaced.
6. Automatic transport retry/fallback as Decorator – replaced by explicit RecoveryAction.
7. Global init registry replaced by DI/composition root.
8. PostgreSQL lease/epoch is not exactly-once or Kubernetes API fencing.
9. The full create/update/delete for all strategies is shortened to Create + owned SSA Update for plain Kubernetes. The rest of FUTURE/OUT.
10. The Handoff recommendation of thesis B is replaced by the selected thesis A′.
11. Owner marker as a standalone proof - replaced by prior binding + fresh
    UID/RV/marker match.
12. Client re-read before SSA - replaced by server-enforced conditional request; support should be
    The Kubernetes conformance test is validated.
13. `NotFound ⇒ no effect` – Rejected: A separate state of `reconciled_absent` is entered.
14. Plan to Attempt /Operation – moved to Effect: retry uses the same plan, re-plan creates
    The new Effect.
15. Artifact fetch before the magazine - is allocated to a separate Guarded acquisition workflow.
16. Long-lived exported signing key - replaced by preferred keyless signing or
    non-exportable KMS/HSM key; compromise leads to trust epoch++ rather than rechecking
    same signature.

<a id="8-порядок-демонстрации-преподавателю"></a>

### 8. Procedure for demonstration to the teacher

Recommended itinerary for 10 – 12 minutes:

Route: 20 → 21 → 03 → 04 → 06 → 14 → 24 → 09 → 18 → 13 → 15.

1. 20 – Compact Target Architecture Leave 02 for questions and applications.
2. 21 - system boundaries, trust assumptions, failure and opponent model, out-of-scope.
3. 03 – 04 – Why pre-effect snapshot, post-effect binding, operation, effect, attempt, receipt and evidence cannot be combined.
4. 06 is the main safety argument: someone else’s workload does not change with race/UID replacement.
5. 14 – Transactional Boundary: Intent is fixed prior to an external call.
6. 24 - Why the performer cannot confirm its own effect and how the freshness of the evidence is arranged.
7. 09 – FSM; why current absence does not allow blind retry of the former Effect
8. 18 is a cryptographic verification of an artifact as a separate effect with a budget.
9. 13 – Journaling of Learned Policy Decisions.
10. 15 – architecture and H1/H2; zero observed violations – empirical support
    You've got proof.

<a id="9-как-передавать-контекст-агентам"></a>

### 9. How to transfer context to agents

The agent should be given:

1. [AGENT-CONTEXT.md](../docs/wiki/records/handoff/AGENT-CONTEXT.en.md);
2. one profile UML-diagram;
3. specific invariants from the I01 – I24 and I28 – I30 ranges (I25 – I27 numbers are not used);
4. a list of permitted ports;
5. expected tests/evidence;
6. the explicit mark TARGET-A′ or FUTURE/OUT.

The agent should not consider the diagram as proof of implementation. AS-IS approval requires verification of the source code and tests.

<a id="10-исходные-документы"></a>

### 10. Original documents

The model is based on:

- SESSION-HANDOFF.md is the original Hexagonal/MAPE-K frame;
- M0.2-target-scope.md — target/namespace/workload acceptance scenarios;
- ADR-0001 operation store and its updated version;
- ADR-0004 clock/time;
- selected in the dialogue of the A′ thesis and accepted corrections of the architectural review.

The original files had the status of "Proposed" and contained solutions that were later refined. Therefore, this kit is a separate target specification, not a mechanical retelling of old files.

<a id="11-что-ещё-должно-быть-подтверждено-реализацией"></a>

### 11. What else needs to be confirmed by the implementation

1. Conditional update: Kubernetes recommends that customers who are interested in finding lost update make HTTP PUT/PATCH conditional on `resourceVersion`. SSA, in the absence of an object, has a create semantics. Therefore, the payload update must contain UID/RV, and the test on the supported versions of the API server must prove that the stale UID/RV and missing object are deflected rather than creating/changing the target: [Kubernetes API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/), [Server-Side Apply](https://kubernetes.io/docs/reference/using-api/server-side-apply/).
2. Ownership threat model: matching owner annotation without prior trusted binding always yields `AmbiguousTarget`, even if the owner ID string looks familiar.
3. Reconciliation: A regular GET proves the current state, but not history. Authoritative `NO_EFFECT` is allowed only for effect-specific evidence: local cancellation to dispatch, documented definitive API rejection or trusted audit/operation proof.
4. Atomicity: Tests must inject crash before and after each commit/dispatch boundary from the 14 chart.
5. Optional off-policy conclusions are permissible only after overlap/positivity verification; on-policy/test environment comparisons remain in deterministic 0/1 policy.
6. PostgreSQL: core DDL, role bootstrap, and optional research migration must be performed on pure PostgreSQL 15+; then effective grants, DDL/DELETE/TRUNCATE ban for runtime role, PITR restore, and `store_uuid` matching are checked.
7. key compromise: The fault/race test should increase the `trust_epoch` between Guard allow and dispatch marker and confirm that an external request has not been sent and associated active bindings translated into quarantine.
