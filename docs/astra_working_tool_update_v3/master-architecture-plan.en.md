# Pipeline-tool evolution plan after architectural audit

<details>
<summary>In other languages</summary>

[Русский](master-architecture-plan.md) · **English** · [简体中文](master-architecture-plan.zh-CN.md)

</details>

<a id="план-эволюции-pipeline-tool-после-архитектурного-аудита"></a>

Date: 2026-09-05. Status: Proposed plan, with no change in implementation.

Basis: [architectural audit](../master-architecture-audit.en.md). F01-F12 numbers refer to the audit findings. The steps below have a verifiable result; deadlines are not estimated until the available test environment and research volume are fixed.

<a id="1-решения-которые-следует-зафиксировать"></a>

## 1. Decisions to be recorded

| Decision | Proposed version | Why/When to Revise |
|---|---|---|
| Research core | Choosing recovery action for verified delivery under policy constraints | Measurable action space; does not require all security orchestration to be implemented at once |
| First workload | One stateless Deployment in a dedicated namespace | Removes as-yet-undefined semantics of persistent data rollback |
| Trust boundary | Trusted control plane/controller/store/execution nodes; untrusted upstream and telemetry inputs | Allows you to check the claimed properties without an unreasonable promise to restore a compromised host |
| CI compatibility | Current commands and Jenkins adapter are saved | Evolution of a working programme |
| Contracts | PipelinePlan separate from immutable artifact descriptor and DeploymentIntent | Digest appears after build; release authorization is a separate authority |
| OCI bridge | Existing private registry, publication of verified content graph | Container runtime gets digest reference; no need for own CRI/registry implementation |
| The first transport | OCI direct TLS, then one overlay, then the second | Each add-on adapter goes through the same conformance suite. |
| Transport lifecycle | Separate lab gateway; identities are divided by security domain | Warm sessions without common identity of all workloads; no host daemon required |
| The first persistence model | One Active Controller and Transactional SQLite Journal on Permanent Storage | A simple local prototype; HA's not coming in. The driver/version is selected and tested in the implementation |
| Several replicas/HA s | Separate stage with general store, CAS/fencing and external effects control | SQLite file is not issued as distributed storage |
| ML | First tuned rules, then simple learned policy, one temporal candidate | The value of RL is determined by the comparison. |
| API/CRD | In-process contracts in MVP; CRD if required Kubernetes -native API/lifecycle | Do not enter SQLite and CRD as competing sources of authoritative state |

These are working values for the design, not details of an existing implementation. Before M2 – M3, they are issued with short ADR with alternatives, trust assumptions and revision terms. If the mandatory subject of the master’s work requires deep learning, the temporal model becomes a mandatory comparable option, but its superiority remains a hypothesis.

SQLite supports transactions; the suitability of a particular journal also depends on the driver, durability and storage settings. This is not a transaction along with the remote Kubernetes API: after a failure between effect and recording the result, reconciliation will be required. See. [SQLite transactions](https://www.sqlite.org/transactional.html).

To do this, MVP select a local persistent filesystem with correct locking/fsync; with WAL, all database processes are on the same host, arbitrary shared network filesystem is excluded. Node loss is not covered by the promise of controller availability. See. [SQLite WAL limitations](https://www.sqlite.org/wal.html).

The only active executor is provided by blocking the ownership of the process and the renewal procedure without overlapping the performers; the new one does not start until the termination of the old one is confirmed. `replicas: 1` alone is not sufficient for this inference at RollingUpdate. See. [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/).

Profiles are orthogonally defined as environment (`demo/research/production`), delivery routes, service publication, execution restrictions and recovery authority. `onion` and `redteam-lab` are not mutually exclusive enum levels. Combinations are verifiable by policy; a lab label does not, by itself, extend authority.

<a id="2-этапы-и-критерии-завершения"></a>

## 2. Stages and completion criteria

<a id="m0-исправить-опасную-семантику-и-измерения"></a>

### M0. Correct dangerous semantics and measurements

Work with small changes, not to combine everything into one PR.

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

The first `PipelinePlan` describes only the actually supported stages, their dependencies, execution identity, conditions, typed arguments and required tools. Do not use the universal workflow DSL. Existing composite shell scripts are separated as trusted adapter fragments; user values are always transmitted as data.

The proposed signatures are a design sketch, not finished by API:

~~~text
Discover(projectFS, options) -> ProjectSnapshot, Diagnostics
Plan(snapshot, normalizedOptions) -> PipelinePlan
RenderJenkins(plan) -> OutputBundle
Publish(bundle, outputPolicy) -> PublishedFiles
~~~

M1: the same snapshot/options gives the same plan/bundle; renderer works without a project tree; old CLI commands and supported strategies are retained, except separately documented security fixes. Public API versioning is only available for stored/transferred contracts.

<a id="m2-получить-замкнутый-verified-deployment-path"></a>

### M2. Receive a closed-loop verified deployment path

Enter artifact descriptor after assembly and signed intent after release authorization. Enter the envelope/schema signed, trust roots, expected signer/builder, anti-replay and policy update rules. Revision scoped by cluster/namespace/workload: the smaller accepted is rejected; the same with another payload is rejected; the same with the same payload allows idempotent reconciliation and necessary corrective effects within the existing envelope.

Implement direct TLS/OCI adapter, bounded quarantine storage, verifier, private registry bridge and scoped Kubernetes executor. Kubeconfig/context/cluster Identity: Explicit Dependences. The Bootstrap of the trusted test environment and initial keys/images components is executed by a separate process described; the controller must not download its trust roots through an as-yet-untested path.

Criteria M2:

- A pre-signed stateless workload is launched on digest.
- Wrong digest, wrong signer, wrong target, expired intention, revoked release, inappropriate provenance and unknown mandatory schema version do not pass.
- Manifest/config mutation after verification is detected before application; all container images are included in the check.
- With an external registry blocked, the new worker with an empty cache gets an image from the approved registry.
- Repeating an accepted intention does not create duplicates; changing the desired state requires a new revision that is allowed.
- CLI deploy path and Jenkins path lead to a comparable permitted result; this does not mean that all CI steps are automatically equal byte.

<a id="m3-deterministic-recovery-с-устойчивым-состоянием"></a>

### M3. Deterministic Recovery with a Sustainable State

Use `RecoveryPlanner`, `Guard`, narrow action executors and `PostActionVerifier`. The initial set of actions: wait, retry fetch, change the allowed source/route, abort/scoped freeze. Do not repeat restart already performed by Kubernetes.

The journal is a mandatory part of MVP. The transaction saves the operation record and reserves the budget to the effect. After ambiguous timeout, the operation becomes indeterminate; after restart, the target and previous results are reconciled. You can’t promise exactly-once side effects through API. When lost/damaged, the budget/trust history controller does not automatically start from scratch.

Recovery policy includes workload/environment scope, max attempts/window, general concurrency limit, deadline, backoff/jitter bounds, dwell/hysteresis, verification window and permissible Safe Mode transitions. 3 /10m or 60s values from the source of the CP are examples requiring tuning that are not scientifically based constants.

Criteria M3:

- Successful retry, exhausted budget, cooldown, forbidden fallback and verification failure have proven transitions.
- The controller restart does not reset budget/cooldown or repeat the non-idlepotent effect blindly.
- Two competitive solutions do not spend the same reservation twice.
- Expired approval, stale observation, and policy/target UID are all rejected.
- Ready old rollout is not considered a test of new.
- Safe Mode retains observation and evidence of cause; exit requires the preconditions described.
- There are end-to-end events of a single recovery episode, including timeout/abort and the unknown result.

<a id="m4-добавить-overlay-adapters-по-одному"></a>

### M4. Add overlay adapters one at a time

The first to implement Tor delivery adapter with the selected endpoint type and remote hostname handling; then I2P through the agreed SAM capability. Describe authentication, deadlines, reconnect, backpressure, response size, redirects, source identity, measurement windows and unknown health.

For all adapters, a single conformance suite: the same content digest, cancellation, limit exceeded, partial read, wrong origin, expired evidence, inaccessible source, forbidden direct fallback. If you do need your own chunks, authenticated chunk map should link offsets/lengths/hashes to artifact descriptor; first use OCI blobs and standard resume capabilities.

ServicePublisher is not part of this vertical. Onion/I2P publication has separate acceptance criteria for key persistence, client reachability, lifecycle and accidental public exposure prohibition.

M4 criterion: the correct route is verified by network evidence, not just enum in configuration; switching does not change the artifact identity and mandatory policy properties. Gateway outage and cold bootstrap are included in fault scenarios.

<a id="m5-экспериментальный-протокол-и-сильные-baselines"></a>

### M5. Experimental protocol and strong baselines

First, calibrate the simulator over small measurements of direct/overlay paths; the final testbed evaluation is left to the end. Telemetry schema and fault harness are needed already on M2 – M3, and not after all transports, as in § 29 of the original production.

Primary endpoint and independent evaluator implementation Compare native reference, fixed retry and telemetry-aware rules. Separate initial delivery, rollout latency and service downtime. Do not mix source failure, artifact damage and node compromise into one uninterpreted average metric.

M5: complete set of episode outcomes, no leakage splits, manifests/seeds/versions/resources, reproducible success-at-horizon analysis and uncertainty. Reruns do not require manual data editing. Real-world public overlays are characterized by stored observations rather than the promise of a fully deterministic network.

<a id="m6-проверить-полезность-ml"></a>

### M6. Check the utility of ML

Start with a simple model on the same observations and actions; then add one temporal encoder. Include RL when proven to be necessary for sequential solutions with delayed effects. Model inference – unprivileged advisor with timeout; unavailable model returns control of rules/guard.

M6: frozen test set, multiple independent training seeds, same policy envelope, separate proposal violations and executed violations, latency/resource cost, encoder ablation. In the absence of an advantage, maintain a simpler policy and describe the limits of a negative outcome.

<a id="3-минимальные-контракты-до-реализации-recovery"></a>

## 3. Minimum Contracts Prior to Recovery

| Contract | Mandatory semantics |
|---|---|
| ProjectSnapshot | Digest/revision inputs detected capabilities with evidence, diagnostics; absolute local path does not serve artifact identity |
| PipelinePlan | Schema version, deterministic steps, dependencies, execution identity, typed args, expected outputs |
| ArtifactDescriptor | Media type, size, digest, OCI graph/platform, provenance/signature references |
| DeploymentIntent | ID/revision, issuer, release digest, target cluster/namespace/workload, manifest digest, policy reference, validity |
| VerificationEvidence | Exact subjects/digests, trust/policy version, verifier identity, verified terms and expiration date |
| Observation | Resource UID/version, source and receive time, sequence, units, freshness, missing/unknown, valid window |
| RecoveryPlan | Operation /incident IDs, target UID/revision, typed action/parameters, preconditions, deadline and postconditions |
| GuardDecision | Permit/deny/reason, plan+policy digest, target binding, expiry, budget reservation reference |
| OperationRecord | Durable transitions, attempt, indeterminate outcome, execution/verification evidence and recovery after restart |
| ScanResult | Scanner/ruleset version, subject/scope, coverage, completion status and findings |
| RecoveryEpisode | Type delivery/service, artifact/workload subject, fault class, causal deployment if available, timestamps, terminal reason, measurement quality; service stability window where applicable |

The `ValidatedArtifact` as exported Go struct is not a safety boundary: it can be constructed by hand. Evidence/identifiers are transmitted between processes; a privileged executor checks their binding and relevance. Internal opaque types help to avoid errors, but do not replace authorization.

<a id="4-проверки-дающие-доказательства-архитектуры"></a>

## 4. Tests that provide evidence of architecture

| Property | Verification | She doesn't prove it. |
|---|---|---|
| Pure plan/render | Golden/semantic comparisons on fixed snapshot | Security of the subsequent project build script |
| Shell safety | Boundary tests and safe argv echo fixture; separately Groovy/Jenkins parsing | CI worker isolation from arbitrary project code |
| Artifact trust | Negative fixtures: digest/signature/issuer/provenance/expiry/replay | Absence of vulnerabilities of the signed application |
| Recovery safety | Fake clock, crash points, duplicate/stale events, concurrent reservations | Availability of control plane in case of complete failure of nodes |
| Post-action success | UID/generation evidence plus continuous service probe | Restoring trust in a compromised kernel |
| Network route | Controlled egress lock and packet/connection evidence | Absolute anonymity against any observer |
| Research effect | Matched scenarios, holdout, uncertainty, cost/latency | ML's universal superiority in all environments |

For Go changes, perform `go test ./...`, `go vet ./...` and gofmt checks. build/minimum-toolchain checks to be fixed in CI. Live Jenkins/Kubernetes and fault experiments are separate tiers with explicit target, baseline check, cleanup and isolated test resources. Text integration checks should not be renamed as a validated Jenkins pipeline execution.

<a id="5-уточнённое-задание-агенту-вместо-исходного-мастер-промпта"></a>

## 5. Refined task to the agent instead of the original master-prompt

The following text is the proposed template for a future job, not the action performed by that audit.

> Project: existing Go CLI pipeline-tool. The goal of the development is to experimentally investigate the choice of acceptable recovery action in case of delivery failures of a signed OCI artifact, preserving the working Jenkins CLI.
>
> Before each step, read the applicable AGENTS.md and current architecture audit/plan. Check source code: findings and document lines may become outdated. Separate confirmed behavior, threat model assumptions and new design solutions.
>
> Perform one clearly selected sub-step. To begin with, choose M0.1: validation and save arguments in the way of Config → shell → Groovy. generator/security, minimum validation and focused tests. Don’t start a new core, transports, controller and ML at the same time.
>
> For each change, specify a specific previous defect, new behavior, compatibility impact, files, and verification criteria. What is needed is a verifiable result, not a consumer-free interface or a general security declaration.
>
> General invariants of future architecture: build plan differs from post-build deployment intent. digest/trust policy does not depend on the route. Kubernetes receives a validated digest through a specific registry bridge; any effect passes scoped authorization; recovery budget and journal experience restart; unknown result is not repeated blindly; success is confirmed by postconditions.
>
> Save current commands and tests, except for explicitly documented security fixes. The deterministic layer is built before ML. Do not add dependency/protocol without the first working scenario and justification. Go dependencies are valid for the selected version, compatibility check and reproducible build.
>
> The scientific results are not foregone: the static telemetry-aware policy gets the same actions, telemetry, guard and budgets, as ML. Keep timeouts/abort in mind, eliminate data leakage, save versions and experimental manifests.
>
> At the end of the selected sub-step, report what has changed, what has been confirmed and what restrictions remain. Do not claim to have implemented the entire master’s platform in one adapter or passing unit tests.

<a id="6-что-требует-отдельного-решения-до-соответствующего-этапа"></a>

## 6. What requires a separate decision before the appropriate stage

Before M2: Who is authorized to authorize the release, what exactly hides the transport policy, which cluster of /namespace is the test target and which existing registry will be the bridge. Before M3: where the journal is physically stored and how a trusted state is restored after it is lost. Prior to M5: Primary Research Hypothesis and endpoint, availability of controlled overlay endpoints and portability limits of results.

These solutions do not prevent correcting confirmed defects and highlighting clean planning. They become mandatory inputs of precisely those stages, on which correctness is affected.
