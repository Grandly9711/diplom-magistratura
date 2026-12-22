# Pipe-tool development plan for self-hosted orchestrator

<details>
<summary>In other languages</summary>

[Русский](master-architecture-plan.md) · **English** · [简体中文](master-architecture-plan.zh-CN.md)

</details>

<a id="план-развития-pipeline-tool-в-рабочий-self-hosted-orchestrator"></a>

Created: 2026-09-05. Updated: 2026-09-09. The ASTRA WORKING TOOL DELTA V3 and the published discussion are taken into account. Status: M0 is executed; the state of the individual substeps is indicated below, M0 is not completely completed.

Reason: [architectural audit](master-architecture-audit.en.md) and [ASTRA_WORKING_TOOL_DELTA_V3.md](astra_working_tool_update_v3/ASTRA_WORKING_TOOL_DELTA_V3.en.md), taken into account at the request of the user. F01-F12 numbers refer to the audit findings. His conclusions about correctness and trust are maintained; the previous volume limit of MVP is refined by the operational target below. The timing is not estimated before the available test environment and the volume of each stage are fixed.

Additional context is available text [Discussion of architecture and Delta V3](https://chatgpt.com/share/6a9d9b23-b5d8-83ed-b1eb-7abf6074a3af). It contains the early abbreviated numbering M0 – M5; here the coordinated order M0 – M6: M4 – overlays/publication, M5 – experiments, M6 – ML operates. The attachments mentioned in the conversation are not considered read only by their names.

The target product is **Autonomous Secure Infrastructure Orchestrator**: a working self-hosted tool with CLI-first UX, intent-driven deployment, verified delivery of OCI, Kubernetes execution, observability, deterministic recovery, Tor/I2P delivery and separate service publication. Temporary environments support TTL and verifiable automatic deletion.

The research core remains narrow: a comparison of how to select acceptable recovery action. It uses a working instrument and its telemetry. By the end of M4, the tool must run a fully supported lifecycle without ML. M5 – M6 adds experimental testing and optional ML advisor. This does not remove the individual inspections of the production profile and the limitations of one active performer.

<a id="1-решения-которые-следует-зафиксировать"></a>

## 1. Decisions to be recorded

| Decision | Proposed version | Why/When to Revise |
|---|---|---|
| Form of product | Work self-hosted tool, CLI-first; reusable modules with real consumers | Each step completes a user-accessible scenario; one-time research stubs do not replace implementation. |
| Research core | Choosing recovery action for verified delivery under policy constraints | Measurable action space; does not require all security orchestration to be implemented at once |
| First workload | One stateless Deployment in a dedicated namespace | Removes as-yet-undefined semantics of persistent data rollback |
| Trust boundary | Trusted control plane/controller/store/execution nodes; untrusted upstream and telemetry inputs | Allows you to check the claimed properties without an unreasonable promise to restore a compromised host |
| CI compatibility | Current commands and Jenkins adapter are saved | Evolution of a working programme |
| Contracts | BuildPlan inside PipelinePlan, then ArtifactDescriptor and separately Signed DeploymentIntent | Recipe before assembly, digest after assembly, release authorization before intent; two competing build recipes not needed |
| OCI bridge | Existing private registry, publication of verified content graph | Container runtime gets digest reference; no need for own CRI/registry implementation |
| The first transport | OCI direct TLS, then one overlay, then the second | Each add-on adapter goes through the same conformance suite. |
| Transport lifecycle | Separate lab gateway; identities are divided by security domain | Warm sessions without common identity of all workloads; no host daemon required |
| The first persistence model | One active controller/executor and transactional SQLite journal on persistent storage | First operational configuration without HA; driver/version and upgrade procedure tested in implementation |
| Several replicas/HA s | Separate stage with general store, CAS/fencing and external effects control | SQLite file is not issued as distributed storage |
| Lifecycle | Persistent or TTL; manual destroy and durable automatic teardown | Removal, verification and recovery after partial cleanup are included in M3; publication cleanup is connected to M4 |
| Publication | Separate ServicePublisher for Onion/I2P, working to completion of M4 | Do not mix with artifact delivery; check key/destination persistence, reachability and unpublish |
| Operator UX | Status and Operation History in CLI, Normal Output and Stable JSON | You do not need to read SQLite manually for diagnosis. |
| Telemetry | One Normalized Observation Model for Status, Recovery, Audit, Dataset and ML | Research exports do not create second source of wealth |
| ML | Optional advisor; first tuned rules, then learned policy and one temporal candidate | Without a model, timeout or incompatibility remain rules + guard |
| API/CRD | In-process contracts in MVP; CRD if required Kubernetes -native API/lifecycle | Do not enter SQLite and CRD as competing sources of authoritative state |

These are working values for the design, not details of an existing implementation. Before M2 – M3, they are issued with short ADR with alternatives, trust assumptions and revision terms. If the mandatory subject of the master’s work requires deep learning, the temporal model becomes a mandatory comparable option, but its superiority remains a hypothesis.

Execution nodes are part of the original trusted database, but trust is not an indefinite property. The model allows `TRUSTED → SUSPECT → EXCLUDED` for policy and verifiable signals; a single alert does not prove compromise. Service health and node trust are stored separately. Pod restart, reschedule and reboot do not transfer the suspicious node back to TRUSTED; re-admission requires external confirmation by trust policy.

In M3, Guard is tested for synthetic suspect/excluded states: it prohibits new actions that need trust in such a target, or transfers the corresponding operation to Safe Mode. This does not add an automatic implementation of quarantine/reimage/node migration to the first custom action set; exclusion from the eligible pool is not in itself a containment. Allowed cleanup continues to be subject to a separate cleanup policy.

SQLite supports transactions; the suitability of a particular journal also depends on the driver, durability and storage settings. This is not a transaction along with the remote Kubernetes API: after a failure between effect and recording the result, reconciliation will be required. See. [SQLite transactions](https://www.sqlite.org/transactional.html).

To do this, MVP select a local persistent filesystem with correct locking/fsync; with WAL, all database processes are on the same host, arbitrary shared network filesystem is excluded. Node loss is not covered by the promise of controller availability. See. [SQLite WAL limitations](https://www.sqlite.org/wal.html).

The only active executor is provided by blocking the ownership of the process and the renewal procedure without overlapping the performers; the new one does not start until the termination of the old one is confirmed. `replicas: 1` alone is not sufficient for this inference at RollingUpdate. See. [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/).

The profiles are set by six independent axes: `environment`, `delivery_routes`, `service_publication`, `execution_restrictions`, `recovery_authority`, and `lifecycle`. Supported environments include demo, production, research, blue-team, sanctioned red-team and cyber-range. `onion` and `redteam-lab` are not mutually exclusive enum levels. Combinations are checked by policy; `autonomous` allows only pre-delegated actions, not arbitrary authority.

~~~yaml
environment: research
delivery_routes: [tor, i2p]
service_publication: onion
execution_restrictions:
  profile: isolated-stateless
recovery_authority: autonomous
lifecycle:
  mode: ttl
  ttl: 8h
  destroy_after: true
~~~

This is a target schema, not an already supported configuration file. The sanctioned red-team/cyber-range requires reproducible creation of an isolated environment, short-lived credentials, extended telemetry, TTL, teardown and recreation. An authorized C2/adversary-emulation component is considered a workload. Infection, implant enrollment, stealth persistence, credential theft, anti-forensics and covert arbitrary tasking are not included in the core platform.

Two working paths remain:

~~~text
existing CLI -> Discover -> PipelinePlan(BuildPlan) -> JenkinsRenderer -> Builder/CI
Builder/CI -> ArtifactDescriptor(digest) -> Release Authorization -> Signed DeploymentIntent
Signed DeploymentIntent -> Verified Artifact -> approved OCI registry -> KubernetesExecutor
~~~

Lifecycle UX conceptually: `inspect → plan → release → deploy → status → recover → destroy`. Precise commands appear alongside stable contracts: M1 – inspect/plan via existing analyze/generate. M2 – release/deploy and base status M3 – recover/destroy, History and TTL M4 is published as a separate capability intention. Existing Jenkins CLI commands are retained; new names do not require premature aliases or empty handlers.

<a id="2-этапы-и-критерии-завершения"></a>

## 2. Stages and completion criteria

The order is maintained: **M0 correctness/security/measurement → M1 planning/rendering → M2 verified deployment → M3 durable recovery/lifecycle → M4 overlays/publication → M5 experiments → M6 ML**. The plan update does not automatically switch the current milestone.

Each sub-step must show `command/config → observable effect → status/result → testable failure → recover/abort → audit evidence`. For M0-M1, the effect can be proven output bundle and diagnosable failure; daemon is not required before runtime contracts. For M2 – M4, real integration scenarios, re-start instructions and user diagnostics are required. An interface without a first user is not a complete milestone.

Unsupported capability/profile combinations are explicitly rejected. For example, TTL cannot be accepted as a valid lifecycle prior to the implementation of M3, and Onion/I2P publication cannot be accepted as a valid lifecycle prior to the implementation of M4 publisher. Stage report distinguishes between planned, supported and verified behaviors.

<a id="m0-исправить-опасную-семантику-и-измерения"></a>

### M0. Correct dangerous semantics and measurements

Work with small changes, not to combine everything into one PR.

Current implementation (2026-09-09):

- **M0.1 Completed Programmatically**: image/command validation, separate shell/Groovy encoding and literal Helm discovery are covered with regressions. The real Groovy/Jenkins runtime has yet to be launched.
- **M0.3a Completed Programmatically**: build/test/benchmark retains exit code; scanner lifecycle distinguishes process, findings, coverage, timeout and cleanup. **M0.3b remains in place.** for secure separation of Kubescape policy denial and runtime failure on the fixed version of CLI
- **M0.5 Completed Software After Handoff Fable and Acceptance Fixes**: Machine `unknown/not_run`, mandatory successfully assembled metrics preflight, owner chain Deployment → ReplicaSet → Pod, action-linked restart evidence, UID-conditioned deletion, atomic UID +replicas patch and bounded cleanup are coated with fake-cluster regressions. Live minikube/k3s and true fault injection have yet to start.
- **M0.2, M0.4, M0.6 and M0.7 are not completed**. The next sequential portion is M0.2 target scope.

Details and verification commands: [report by Astra](coordination/ASTRA_STATUS.en.md), [M0.5](coordination/FABLE_STATUS.en.md), [current-offering](coordination/README.en.md).

| Substage | Zone of change | Result | Verification |
|---|---|---|---|
| M0.1 Team arguments | generator, security, config validation | Correct image references, separate argv→shell and shell→Groovy encoders; secure chart paths | Quotes, backslashes, whitespace, newlines, metacharacters and option-like values do not change the structure of the team; acceptable values retain meaning. |
| M0.2 Target scope | generator, integration, domain config, CLI | Explicit cluster/context, namespace, workload and container; remove namespace -wide image rewrite; divide Observe/Bootstrap | The workload and sidecar are not changed. ambiguous/unowned target is rejected; surveillance does not trigger provisioning. namespace is also applicable to deployment. |
| M0.3 Outcomes build/test/scan | generator, security | Real failures don't mask; completion/exit/coverage scanners differ | Failed pytest/build, no tests, scanner timeout/error/incomplete and policy denial give different expected outcomes |
| M0.4 Lifecycle events | generator, dora, domain | Real started/skipped/failed/succeeded Events and Unknown Recovery, Terminal Report for Error | Branch skip not successful; failed deploy not lost BUILD_ID is not used as a date; duplicate event does not double metrics |
| M0.5 Resilience correctness | integration | UID/generation-aware verification, target health, unknown/not-run, replicas, cleanup with own deadline | Old healthy snapshot does not complete recovery; service does not distort the result; cancellation does not hide cleanup failure; original 0 replicas are retained |
| M0.6 Output files | generator publisher | Explicit output/overwrite policy, symlink containment, verifiable bundle publication | Symlink Out of Output is not overwritten; a publishing error does not return a false successful bundle |
| M0.7 Demo hardening | k8s, scripts, Dockerfile, CI | Separate hardened profile, least privilege, pinned/verifiable installs and toolchain policy | Render/schema/config inspection; live RBAC/network/storage validation by separate permitted lab run |

In M0.5, first fix the existing test utility; fault injector remains an opt-in experiment tool and is not carried inside the standalone recovery controller. A lack of selector/metrics or an unexecuted script is not considered a successful experiment.

M0 criterion: software tests pass, known F01 – F07 and F10 – F11 are closed by regressions, reports reflect actual outcomes. K8s hardening is not declared validated in runtime by one YAML review. F08 – F09 close before processing of untrusted trees in the service, F12 – until centralized collection of sensitive logs; these risks may exist in local CLI.

<a id="m1-отделить-планирование-рендеринг-и-запись"></a>

### M1. Separate planning, rendering and recording

Save `GeneratePipeline` as a compatibility wrapper. Extract normalized snapshot: project markers, build/test targets, manifest paths, and evidence. Allow environment-derived runtime once at the CLI boundary. Renderer does not read FS, clock or env.

The first `PipelinePlan` describes only the actually supported stages, their dependencies, execution identity, conditions, typed arguments and required tools. The `BuildPlan` is its recipe and expected build output unit, which is consumed by builder/CI adapters. `DeploymentIntent` is not a build recipe and does not use latest as an identity. Do not use the universal workflow DSL. Existing composite shell scripts are separated as trusted adapter fragments; user values are always transmitted as data.

The proposed signatures are a design sketch, not finished by API:

~~~text
Discover(projectFS, options) -> ProjectSnapshot, Diagnostics
Plan(snapshot, normalizedOptions) -> PipelinePlan
RenderJenkins(plan) -> OutputBundle
Publish(bundle, outputPolicy) -> PublishedFiles
~~~

M1: the same snapshot/options gives the same plan/bundle; renderer works without a project tree; old CLI commands and supported strategies are retained, except separately documented security fixes. The user receives a readable plan/result and an explainable opt-out via an existing CLI. Public API versioning is only available for stored/transferred contracts.

<a id="m2-получить-замкнутый-verified-deployment-path"></a>

### M2. Receive a closed-loop verified deployment path

Enter artifact descriptor after assembly and signed intent after release authorization. Enter the envelope/schema signed, trust roots, expected signer/builder, anti-replay and policy update rules. Revision scoped by cluster/namespace/workload: the smaller accepted is rejected; the same with another payload is rejected; the same with the same payload allows idempotent reconciliation and necessary corrective effects within the existing envelope.

Implement direct TLS/OCI adapter, bounded quarantine storage, verifier, private registry bridge and scoped Kubernetes executor. Kubeconfig/context/cluster Identity: Explicit Dependences. The Bootstrap of the trusted test environment and initial keys/images components is executed by a separate process described; the controller must not download its trust roots through an as-yet-untested path.

M2 already requires persistently accepted intent revisions, operation IDs, and inventory of created resources: anti-replay and cleanup cannot be delayed to M3. A single local repository and an explicit ownership of the performer form the basis; M3 expands it to full recovery journal, budgets and cooldowns.

Approved Registry: An existing trusted bridge. Implement import/push verified content, digest post-transfer confirmation, scoped pull/push credentials and import/confirmation. opt-out processing Until confirmation is received, deploy is not permitted. Specify cleanup/retention for quarantine and imports; the total digest used by another medium is not removed when destroying one medium.

Bootstrap procedure covers controller, policy store, operation store, release trust roots, approved registry, executor identity, target cluster/context and initial system images. Describe installation, pinning/verification, parameters, readiness, re-start, update and restore trusted state. Automation is permissible in scripts/Ansible/Terraform/OpenTofu/cloud-init, but runtime recovery Controller does not.

Basic status M2 shows accepted intention revision, artifact digest, target and phase/outcome with freshness. Observation is one for CLI, recovery, audit and future dataset. Secrets are not included in user output and events.

Criteria M2:

- A pre-signed stateless workload is launched on digest.
- Wrong digest, wrong signer, wrong target, expired intention, revoked release, inappropriate provenance and unknown mandatory schema version do not pass.
- Manifest/config mutation after verification is detected before application; all container images are included in the check.
- With an external registry blocked, the new worker with an empty cache gets an image from the approved registry.
- Repeating an accepted intention does not create duplicates; changing the desired state requires a new revision that is allowed.
- CLI deploy path and Jenkins path lead to a comparable permitted result; this does not mean that all CI steps are automatically equal byte.
- Registry import/confirmation error excludes deployment; scoped credentials and cleanup imports are verified without deleting shared content.
- There is a reproducible self-hosted bootstrap procedure and a real CLI/config script release/deploy/status; restart does not lose accepted revision and inventory.

<a id="m3-deterministic-recovery-с-устойчивым-состоянием"></a>

### M3. Deterministic Recovery with a Sustainable State

Use `RecoveryPlanner`, `Guard`, narrow action executors and `PostActionVerifier`. The initial set of actions: wait, retry fetch, change the allowed source/route, abort/scoped freeze. Do not repeat restart already performed by Kubernetes.

The journal is a mandatory part of MVP. The transaction saves the operation record and reserves the budget to the effect. After ambiguous timeout, the operation becomes indeterminate; after restart, the target and previous results are reconciled. You can’t promise exactly-once side effects through API. When lost/damaged, the budget/trust history controller does not automatically start from scratch.

Recovery policy includes workload/environment scope, max attempts/window, general concurrency limit, deadline, backoff/jitter bounds, dwell/hysteresis, verification window and permissible Safe Mode transitions. 3 /10m or 60s values from the source of the CP are examples requiring tuning that are not scientifically based constants.

After M3, a continuous `Intent → Deploy → Observe → Detect → Plan → Guard → Execute → Verify → Continue / SafeMode` cycle is operated. The operation of the supported direct routes is independent of simulator, Python or ML models. For conventional diagnosis, CLI status/history shows recovery state, last verified state, timestamps/freshness, operations, terminal reason and partial cleanup. Status reads authoritative state and observations; does not run provisioning or recovery as a hidden side effect.

TTL and manual destroy is a mandatory part of M3, separate from retry/failover policy.

1. Lifecycle policy is associated with the environment instance and authorized intent. For TTL, the countdown begins with the first instance adoption; `acceptedAt` and absolute `expiresAt` are retained. For this profile, `destroy_after: true` is mandatory; conflicting settings are rejected. Persistent mode does not receive an implicit TTL.
2. Repeated intent, recovery and restart do not extend the term. Extension requires an explicitly authorized new revision before destroying; re-creating a completed environment uses the new instance ID. Admission expiry and lifecycle expiry are different.
3. `active → destroy_requested → destroying → destroyed` and unfinished cleanup are saved. After destroy_requested, new effects of creating/restoring workload and publishing are prohibited; unpublish and other permitted cleanup actions continue. In-flight operations are cancelled or verified, their late result being included in the cleanup inventory. Tombstone does not allow the old intention to restore a remote environment.
4. Teardown removes publication, if any, removes only owned workload resources, revokes the environment’s temporary credentials, and verifies each obligation. The order of operations takes into account which credentials are still needed for cleaning. Shared gateway, registry, controller, audit and borrowed resources are not destroyed as part of the environment.
5. Cleanup, target scope and ownership evidence are predefined and do not automatically disappear with permission for new deployments. Safe Mode allows for such teardown with confirmed trust in the target; if history is lost or UID is changed, the system reports the lock rather than guessing the deletion objects.
6. The /timeout deletion error yields `partial/UNKNOWN`, not success. Journal allows you to continue after restart. Destroyed is confirmed only after all in-flight/UNKNOWN effects have been resolved and the applicable cleanup obligations have been verified. For the credential provider, the real revocation is checked; if only expiration is available, the condition remains pending until confirmed invalidity. Retention audit/evidence is independent of TTL workload.
7. Cleanup deadline, limited retry and cause of delay are retained; exhausted cleanup budget gives visible pending/blocked result. In case of unavailable controller/API, the deletion at the exact moment of TTL is not guaranteed: status shows overdue, reconciliation continues after recovery. Clock skew rules should not tacitly renew expiresAt.

For M3, this is verified on a private stateless environment and supported credential provider. In M4, real Onion/I2P publishing resources are added to the same protocol. For publication=private, the absence of publication is a not-applicable, not an imitation of successful unpublish.

Criteria M3:

- Successful retry, exhausted budget, cooldown, forbidden fallback and verification failure have proven transitions.
- The controller restart does not reset budget/cooldown or repeat the non-idlepotent effect blindly.
- Two competitive solutions do not spend the same reservation twice.
- Deploy/recovery with expired approval, stale observation, or policy/target UID are rejected. Teardown separately checks current cleanup authorization and ownership under the lifecycle policy.
- Ready old rollout is not considered a test of new.
- Safe Mode retains observation and evidence of cause; exit requires the preconditions described.
- Healthy after restart does not restore node trust: synthetic suspect/excluded target is rejected by Guard where a trusted performer is required.
- Post-action evidence associates episode/operation, target UID, intent revision, artifact digest, observed generation and observation time; fresh timestamp with old rollout does not confirm success.
- There are end-to-end events of a single recovery episode, including timeout/abort and the unknown result.
- CLI recover/destroy/status/history works without direct user access to SQLite; displays revision/digest/target, routes, freshness and last verified state.
- TTL survives restart without extension; manual destroys idempotent; stale reconciliation and late result of the operation do not resurrect the environment.
- Partial cleanup, API outage, foreign /reused UID, unrevocated credential and blocked teardown are visible in status; success requires verification of all applicable responsibilities.
- First working scenario: signed stateless artifact → direct fetch → quarantine/verify → registry digest confirmation → Kubernetes by digest → observe. A separate delivery episode with a new permitted artifact and an inaccessible source then checks bounded retry/permitted source switch and fresh verification; an existing healthy workload does not need to be broken for this test.
- After the script, the environment is removed manual destroy and a separate TTL run, with a verified result and a history saved.

<a id="m4-рабочие-overlay-adapters-и-отдельная-service-publication"></a>

### M4. Overlay adapters and separate service publication

Implement consecutively M4.1 Tor delivery, M4.2 I2P delivery, M4.3 Onion ServicePublisher, M4.4 I2P ServicePublisher, M4.5 general operational acceptance. These are individual capabilities and small changes; the M0-M6 order is maintained. Preferred topology is a separate lab gateway/transport service with warm sessions and identities over security domain.

Tor delivery uses the selected endpoint type and remote hostname handling. I2P is the agreed upon SAM capability. Describe authentication, deadlines, reconnect, backpressure, response size, redirects, source identity, measurement windows and unknown health.

For all delivery adapters, a single conformance suite is the same content digest, cancellation/deadline, size limit, partial read, wrong origin, expired evidence, unavailable route, forbidden direct fallback, unknown health, cold bootstrap and gateway outage. If you do need your own chunks, authenticated chunk map should link offsets/lengths/hashes to artifact descriptor; first use OCI blobs and standard resume capabilities.

ServicePublisher is included in the result of M4 by a separate module with a real consumer in the lifecycle controller. For each Onion/I2P publisher, check scoped identity, key/destination persistence, idempotent publish/unpublish, reachability from the relevant client network, restart gateway/controller and avoid accidental public exposure. TTL expiration removes publication binding; saving/deleting the identity key is clearly defined by its scope/retention. Shifting does not itself change the public address or service identity.

Teardown M3 expands publication inventory and verification: Losing access to the gateway does not equal successful unpublish. Preserve partial cleanup and verification responsibilities, repeat possible after recovery; shared gateway and identities of other environment are not affected.

M4 Criterion: Correct route confirmed by network evidence; switching does not change artifact identity and mandatory policy properties. Both publishing capabilities work, go through restart and teardown scenarios. All operational gates below are executed without ML.

<a id="operational-gate-после-m4"></a>

#### Operational gate after M4

1. CLI/config receives the intent and displays its accepted revision.
2. Authorization, target and policy are checked.
3. The artifact is obtained via the permitted direct/Tor/I2P route.
4. Artifact content, trust evidence and applicable policy requirements are checked.
5. Verified content is imported into the approved registry with digest confirmation.
6. Kubernetes runs the corresponding image over digest.
7. Condition checked with fresh observations/evidence.
8. The Journal retains operations, outcomes and causes.
9. Restart restores ownership, accepted state, UNKNOWN operations, budgets and cooldowns.
10. Retry/failover is limited by policy and budget.
11. Unacceptable recovery results in an observed scoped safe mode.
12. Workload is published through a separate Onion/I2P ServicePublisher according to profile.
13. Ephemeral environment is removed by TTL with resource verification, publication and temporary credentials; partial cleanup is not considered a success.
14. The operator receives status/history and lifecycle outcome via CLI.

Release evidence includes command/config examples, restart/failure/teardown results, and known deployment profile limitations. This is the criterion of the first working deterministic version, before M5 – M6.

<a id="m5-экспериментальный-протокол-и-сильные-baselines"></a>

### M5. Experimental protocol and strong baselines

First, calibrate the simulator over small measurements of direct/overlay paths; the final testbed evaluation is left to the end. Telemetry schema and fault harness are needed already on M2 – M3, and not after all transports, as in § 29 of the original production.

Dataset export uses the same Observation/event model as status, recovery and audit; training-only labels add evaluator separately. Do not create a ML-only telemetry collector. Teardown/TTL and publication scenarios test product lifecycle separately from the main delivery action selection hypothesis.

The main indicators are: probability of verified completion/recovery to horizon H, total downtime, frequency of policy/integrity violations and cost of recovery actions. Completion of initial delivery and recovery from an observed failure are calculated for different sets of episodes. Conditional MTTR only among successful recovery is secondary statistics; unsuccessful episodes are not removed from the sample.

Prior to the final runs, select H, stability window, minimally significant effect, comparison order and uncertainty analysis; evaluator is implemented independently of policy. The administrative end of observation and the terminal abort/SafeMode are accounted for separately according to the audit protocol. Compare native reference, fixed retry and telemetry-aware rules. Separate initial delivery, rollout latency and service downtime. Do not mix source failure, artifact damage and node compromise into one uninterpreted average metric.

M5: complete set of episode outcomes, no leakage splits, manifests/seeds/versions/resources, reproducible success-at-horizon analysis and uncertainty. Reruns do not require manual data editing. Real-world public overlays are characterized by stored observations rather than the promise of a fully deterministic network.

<a id="m6-проверить-полезность-ml"></a>

### M6. Check the utility of ML

Start with a simple model on the same observations and actions; then add one temporal encoder. Include RL when proven to be necessary for sequential solutions with delayed effects. Model inference – unprivileged advisor with timeout; missing, inaccessible or incompatible with feature/policy schema model returns control of rules/guard. Core lifecycle works without installation of ML runtime; fallback and reason for selection are visible in status/audit.

M6: frozen test set, multiple independent training seeds, same policy envelope, separate proposal violations and executed violations, latency/resource cost, encoder ablation. The Model missing/timeout/incompatible is tested as a rule + guard operating scenario. In the absence of an advantage, maintain a simpler policy and describe the limits of a negative outcome.

<a id="3-контракты-и-их-первые-потребители"></a>

## 3. Contracts and their first consumers

Below is the semantics of targeted contracts. They are implemented as a consumer: build/planning in M1, admission/registry/status in M2, recovery/lifecycle in M3, publication in M4. This is not a separate step in creating all interfaces in advance.

| Contract | Mandatory semantics |
|---|---|
| ProjectSnapshot | Digest/revision inputs detected capabilities with evidence, diagnostics; absolute local path does not serve artifact identity |
| BuildPlan / PipelinePlan | BuildPlan specifies the recipe and expected outputs before assembly. PipelinePlan links it to checks, dependencies, execution identities and release steps. The first consumer - Jenkins renderer/builder |
| ArtifactDescriptor | Media type, size, digest, OCI graph/platform, provenance/signature references |
| DeploymentIntent | ID/revision, environment instance ID, issuer, release digest, target cluster/namespace/workload, manifest digest, policy reference, admission validity; authorized lifecycle/publication specs |
| DeploymentProfile | Six axes: environment, delivery_routes, service_publication, execution_restrictions, recovery_authority, lifecycle; validation compatibility and available capabilities |
| VerificationEvidence | Subjects/digests, trust/policy version, verifier identity, verified terms, expiry date and binding to episode/operation and target rollout |
| Observation | Resource UID/version, source and receive time, sequence, units, freshness, missing/unknown, valid window; common input status/recovery/audit/dataset/ML |
| RecoveryPlan | Operation /incident IDs, target UID/revision, typed action/parameters, preconditions, deadline and postconditions |
| GuardDecision | Permit/deny/reason, plan+policy digest, target binding, expiry, budget reservation reference |
| OperationRecord | EpisodeID/operationID, intent revision, target UID, action/state, attempt/timestamps, evidence references, outcome/indeterminate; durable transitions and reconciliation after restart |
| LifecyclePolicy / State | Persistent/TTL mode, authorized ttl/destroy_after, acceptedAt/expiresAt, instance ID, destroy desired state/tombstone, separate cleanup authorization, overdue/partial/blocked outcomes |
| OwnedResourceInventory | Target cluster/UID/instance, resource/credential/publication references, ownership and shared/borrowed scope; used apply, recovery and teardown |
| TeardownPlan / Result | Scope and dependencies cleanup steps, idempotent operation IDs, pre/postconditions, per-resource result/evidence, outstanding obligations and retry/deadline |
| PublicationSpec / Status | Onion/I2P provider, target binding, identity scope/key reference and retention, desired publication, observed reachability/freshness, publish/unpublish outcome |
| OperatorStatus | Accepted revision, digest, target, delivery/publication routes, lifecycle/recovery state, last verified state, freshness, operation history, terminal reason and partial cleanup; human-readable and JSON output |
| ScanResult | Scanner/ruleset version, subject/scope, coverage, completion status and findings |
| RecoveryEpisode | Type delivery/service, artifact/workload subject, fault class, causal deployment if available, timestamps, terminal reason, measurement quality; service stability window where applicable |

The `ValidatedArtifact` as exported Go struct is not a safety boundary: it can be constructed by hand. Evidence/identifiers are transmitted between processes; a privileged executor checks their binding and relevance. Internal opaque types help to avoid errors, but do not replace authorization.

For rollout evidence, `episodeID, operationID, workloadID/UID, intentRevision, artifactDigest, observedGeneration, observedAt` and the verifiable relationship to the expected action of /desired state are recorded. The resource version identifier and the generation version are counted separately. For delivery-only verification, workload/generation is not-applicable; for wait/native recovery, there may be no operation of its own. Inapplicable fields are not filled with fictitious values.

Common status clearly distinguishes between desired state, observed state and last verified evidence. Missing capability or outdated observation is displayed as unsupported/unknown/stale, not success. History is available via CLI; secret values are not stored in status/journal instead of references to a credential provider.

<a id="4-проверки-дающие-доказательства-архитектуры"></a>

## 4. Tests that provide evidence of architecture

| Property | Verification | She doesn't prove it. |
|---|---|---|
| Pure plan/render | Golden/semantic comparisons on fixed snapshot | Security of the subsequent project build script |
| Shell safety | Boundary tests and safe argv echo fixture; separately Groovy/Jenkins parsing | CI worker isolation from arbitrary project code |
| Artifact trust | Negative fixtures: digest/signature/issuer/provenance/expiry/replay | Absence of vulnerabilities of the signed application |
| Recovery safety | Fake clock, crash points, duplicate/stale events, concurrent reservations | Availability of control plane in case of complete failure of nodes |
| Post-action success | UID/generation evidence plus continuous service probe | Restoring trust in a compromised kernel |
| Registry bridge | Import failure/digest mismatch, new worker with empty cache, scoped credentials and shared-content cleanup | Protection of execution on a compromised node |
| Lifecycle / teardown | TTL/restart, repeated destroy, stale reconcile, late API success, partial cleanup, credential revocation/expiry | Delete on time with unavailable controller/API |
| Publication | Key/destination persistence, publish/unpublish, client reachability, gateway outage, TTL cleanup and exposure checks | Full anonymity and availability of public overlay network |
| Status / audit | CLI human/JSON output from one Observation model stale/UNKNOWN/partial and redaction fixtures | Success of the operation only on the fact of audit recording |
| ML independence | Lifecycle without ML runtime missing/timeout/incompatible model switches to rules + guard | Excellence of the selected learned policy |
| Network route | Controlled egress lock and packet/connection evidence | Absolute anonymity against any observer |
| Research effect | Matched scenarios, holdout, uncertainty, cost/latency | ML's universal superiority in all environments |

For Go changes, perform `go test ./...`, `go vet ./...` and gofmt checks. build/minimum-toolchain checks to be fixed in CI. Live Jenkins/Kubernetes and fault experiments are separate tiers with explicit target, baseline check, cleanup and isolated test resources. Text integration checks should not be renamed as a validated Jenkins pipeline execution.

<a id="5-уточнённое-задание-агенту-с-учётом-delta-v3"></a>

## 5. Refined task for the agent with Delta V3

The following text is a template for the task to continue implementation. The actual starting point is determined by the status of the substeps above.

> Project: existing Go CLI pipeline-tool. The goal is a working self-hosted Autonomous Secure Infrastructure Orchestrator with a CLI-first lifecycle and a compatible Jenkins path. Recovery Action Choice Research uses this tool. By the end of M4, it runs without ML, supports verified OCI delivery, Kubernetes, durable recovery, status, Tor/I2P publication and verified TTL teardown.
>
> Before each step, read the applicable AGENTS.md and current architecture audit/plan. Delta V3 requirements are integrated into the plan; the new document is no reason to retell the old prompt or restart work. Check the source code: findings and lines of the document may become outdated. Separate confirmed behavior, threat model assumptions and new design solutions.
>
> Continue the current confirmed milestone by saving M0 → M6; perform one selected unfinished substep. Do not repeat the already accepted M0.1, M0.3a or the software part of M0.5 without a new defect. Don’t start all the delta requirements at the same time.
>
> For each change, specify the previous defect/missing script, new behavior, compatibility impact, files and verification criteria. Show command/config → observable effect → status/result → failure → recover/abort → audit. The module must have a first user; do not cover the milestone with interfaces or research stubs.
>
> BuildPlan/PipelinePlan precedes ArtifactDescriptor and release authorization; signed intent does not contain build recipe/latest identity. Runtime receives a confirmed registry digest. Bootstrap is separate from runtime recovery. Effects are subject to scoped authorization. journal/budgets/cooldowns is experiencing restart. UNKNOWN is checked against the actual state. Do not duplicate native Kubernetes healing.
>
> Profile has six independent axes, including lifecycle. ArtifactTransport and ServicePublisher are different capabilities; both publication implementations end in M4. TTL stores an absolute deadline, teardown confirms the deletion of owned resources/publication and invalidity of temporary credentials; partial cleanup is visible, and stale recovery does not resurrect the environment. Status and history are available without reading SQLite.
>
> Support sanctioned lab/cyber-range workloads as regular policy-constrained deployments. Isolation, short-lived credentials and reproducible recreation are platform-specific; malware-specific behavior is not included in core.
>
> Save current commands and tests, except for explicitly documented security fixes. The deterministic layer is built before ML. Do not add dependency/protocol without the first working scenario and justification. Go dependencies are valid for the selected version, compatibility check and reproducible build.
>
> One Observation model supports the status/recovery/audit/dataset/ML. Optional Adviser model. missing/timeout/incompatible retains rules + guard. The scientific results are not foregone: the static telemetry-aware policy gets the same actions, telemetry, guard and budgets, as ML. Keep timeouts/abort in mind, eliminate data leakage, save versions and experimental manifests.
>
> At the end of the selected sub-step, report what has changed, what has been confirmed and what restrictions remain. Do not claim to have implemented the entire master’s platform in one adapter or passing unit tests.

<a id="6-что-требует-отдельного-решения-до-соответствующего-этапа"></a>

## 6. What requires a separate decision before the appropriate stage

Before M2: release authority, protected transport properties, target cluster/namespace, existing registry/trust/scoped credentials, persistent store, single active executor mechanism and bootstrap/upgrade procedure. Prior to the first runtime effect, inventory and partial apply/import. processing are determined.

Before M3: crash/ownership recovery, journal/trust history recovery, selected credential provider with verifiable revocation/expiry, cleanup authority, retention, clock-skew policy and latency behavior TTL. The target point of TTL in this regard is the first acceptedAt instance; another option requires explicit ADR and an update of the criteria.

Before M4: gateway deployment, Tor/I2P-selected endpoints, publication identity scope/key storage, client reachability/unpublish validation method and cleaning rules. Before M5: horizon H and set of episodes for recorded indicators, criteria for verified success, order of statistical comparisons, availability of controlled overlay endpoints and limits of portability of results.

These solutions do not prevent correcting confirmed defects and highlighting clean planning. They become mandatory inputs of precisely those stages, on which correctness is affected.

<a id="7-где-учтены-требования-astra-working-tool-delta-v3"></a>

## 7. Where the ASTRA WORKING TOOL DELTA V3 requirements are taken into account

| Sections of delta | Modification of the general plan |
|---|---|
| 1–4 | Self-hosted product goal, working Jenkins compatibility path, lifecycle UX; order M0 – M6 is maintained |
| 5 | BuildPlan in PipelinePlan → ArtifactDescriptor → Release Authorization → Signed DeploymentIntent, M1 – M2 |
| 6–8 | Real registry bridge, digest confirmation, scoped credentials/cleanup and separate bootstrap, M2 |
| 9–10, 23 | Six profile axes, sanctioned red-team/cyber-range as work environments, core boundaries |
| 11–12 | Durable operational recovery and limited custom action set, M3 |
| 13–15 | Tor/I2P conformance suite and gateway; individual workers Onion/I2P publishers, M4 |
| 16 | Persistent TTL, verified teardown, partial cleanup and protection against resurrection, M3 + publication cleanup M4 |
| 17–20 | CLI status/history, explicit operation fields, ownership/fencing and unified Observation, M2 – M3 |
| 21 | Complete work without ML to M6 missing/timeout/incompatible fallback checked |
| 22 | Direct TLS/OCI vertical slice with new delivery episode and source failure, M2 – M3 |
| 24–25 | Common criterion of working milestone and 14 -point operational gate after M4 |
| 26 | Updated agent prompt: continue the current stage, do not start a massive rewrite |
