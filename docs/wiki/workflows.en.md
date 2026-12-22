# NeGNU SHUE — UML and algorithms

<details>
<summary>In other languages</summary>

[Русский](workflows.ru.md) · **English** · [简体中文](workflows.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Entities](entities.en.md) · **Diagrams and algorithms** · [Module directory](modules.en.md) · [Cryptography and image admission](cryptography.en.md)

Follow one release across the system’s authority boundaries. Read sequence diagrams from top to bottom. Flowcharts show decision conditions, while the UML classes identify the data tied together by those decisions. [Field names and meanings](entities.en.md#identifiers)

**Contents**

- [Components and write boundaries](#layers)
- [UML — from request to signed outcome](#objects)
- [Admission and dispatch algorithm](#admission)
- [UML — states of one attempt](#states)
- [UML — witness collection and outcome signing](#proof)
- [Verifying an outcome and its delegation](#signature-policy)
- [Historical and current verification algorithm](#trust)
- [Delivering a signed denial and locating transport failures](#delivery)
- [Publishing a result for Argo CD](#publication)
- [Retain when a CR is deleted](#retain)
- [Command index by responsibility](#commands)

<a id="layers"></a>

## Components and write boundaries

```mermaid
flowchart TD
  CI["CI / SecureWorkload"] --> In["Admission and Guard"]
  In --> DB[(OperationStore)]
  DB --> Ex["Executor"]
  Ex -->|Create| API["Kubernetes API"]
  API -->|GET and LIST responses| W["Independent witness"]
  W --> Ev["Selection and finalization"]
  Ev --> DB
  DB --> S["Signing service"]
  K["KMS"] -->|signature| S
  S --> D["DSSE"]
  D --> V["Consumer"]
  Pol["Policy head and independent floor"] --> V
  D --> P["Status publisher"]
  P -->|/status| API
```

Arrows denote data flow. Admission, execution, witnessing, signing and status publication use separate credentials. PostgreSQL keeps transactional history. The consumer’s policy and lower-bound authorities have independent access and storage. Application services call interfaces defined for their use cases. The `bootstrap` layer supplies concrete protocol implementations. [Go layers](records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.en.md) · [Store ports and adapters](../../internal/adapters/postgresql) · [Independent floor](../../sql/checkpointfloor) · [Policy head](../../sql/policyhead)

<a id="objects"></a>

## UML — from request to signed outcome

```mermaid
classDiagram
  direction TB
  class WorkloadOrigin {
    UID
    Generation
    SpecDigest
  }
  class AdmittedOperation {
    OperationID
    PlanID
    ClientRequestID
  }
  class ActionPlan {
    Metadata()
    Precondition()
  }
  class TargetSpec {
    Fields()
  }
  class Effect {
    Identity()
    BeginAttempt()
  }
  class AttemptSnapshot {
    ID
    Number
    State
  }
  class Binding {
    SelectionID
    AttemptID
    EnvelopeDigest
    PodUID
  }
  class Completion {
    SelectionVersion
    PlanDigest
  }
  class FrozenPayload {
    Payload
  }
  class SigningResult {
    AttemptID
    EnvelopeDigest
  }
  WorkloadOrigin ..> AdmittedOperation : AdmitWorkload()
  AdmittedOperation ..> ActionPlan : PlanID
  ActionPlan --> TargetSpec : Metadata
  Effect ..> ActionPlan : PlanID
  Effect "1" *-- "0..*" AttemptSnapshot
  Binding ..> AttemptSnapshot : AttemptID
  Completion --> Binding
  Completion ..> FrozenPayload : Freeze()
  SigningResult ..> FrozenPayload : PayloadDigest
```

A solid line shows a retained value, the diamond marks the aggregate’s attempt list and a dashed arrow denotes an ID reference or processing dependency. `SigningResult` denotes `outcomesign.Result` and `Binding` is the selected Pod proof. `WorkloadOrigin` applies to CR intake. Match `OperationID`, `PlanID` and `AttemptID` in independently obtained records to check that the attempt belongs to the same plan. [releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121) · [plan.ActionPlan](../../internal/aprime/plan/plan.go#L142) · [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podfinalization.Completion](../../internal/aprime/application/podfinalization/service.go#L71) · [outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46)

<a id="admission"></a>

## Admission and dispatch algorithm

```mermaid
sequenceDiagram
  participant C as CI
  participant A as Admission / Guard
  participant B as OperationStore
  participant E as Executor
  participant K as Kubernetes API
  C->>A: Request and independent expectations
  A->>A: Verify release, target and current policy
  A->>B: Commit admission for the work
  Note over A,B: Plan and attempt exist when Guard decides
  A->>B: Allow the exact attempt
  E->>B: Check command and commit one use
  alt Use confirmed and pre-write checks passed
    E->>K: POST Deployment
    opt Response received
      K-->>E: API response
    end
  else Write authority unconfirmed
    E->>E: End invocation with error
  end
```

Release authorization is verified before admission is committed. Guard rechecks the stored context for an existing attempt. In the fenced v2 profile an independent service must also confirm consumption of authority before the write. An uncertain commit before the transport call stops dispatch. A lost reply after possible dispatch requires the journal and independent observations. [releaseauth.Service.Verify](../../internal/aprime/application/releaseauth/service.go#L193) · [Service.AdmitWorkload](../../internal/aprime/application/releaseadmission/service.go#L185) · [Service.Allow](../../internal/aprime/application/releaseadmission/service.go#L197) · [executor.Service.Execute](../../internal/aprime/application/executor/service.go#L283) · [executor.AuthorizedCommand.Claim](../../internal/aprime/application/executor/service.go#L160) · [Dispatch recovery boundary](../../sql/dispatchfence/README.en.md)

<a id="states"></a>

## UML — states of one attempt

```mermaid
stateDiagram-v2
  [*] --> proposed
  proposed --> reserved: guard_allow
  proposed --> denied: guard_deny
  proposed --> noop: guard_noop
  proposed --> cancelled: cancel_before_dispatch
  reserved --> cancelled: cancel_before_dispatch
  reserved --> executing: dispatch_committed
  executing --> verifying: response_received
  executing --> failed_no_effect: no_effect_proven
  executing --> indeterminate: dispatch_uncertain
  verifying --> succeeded: effect_observed
  verifying --> failed_no_effect: no_effect_proven
  verifying --> reconciled_absent: current_absence_observed
  verifying --> indeterminate: evidence_unavailable
  indeterminate --> indeterminate: observe_or_wait
  indeterminate --> reconciling: reconciliation_started
  reconciling --> succeeded: effect_observed
  reconciling --> failed_no_effect: no_effect_proven
  reconciling --> reconciled_absent: current_absence_observed
  reconciling --> indeterminate: still_unknown
  reconciling --> attention_required: escalate_reconciliation
```

State and event names are the protocol values. For instance, `response_received` leads to `verifying`, where evidence is still required. Nodes without outgoing edges are terminal for this `AttemptID`. Observing absence now still leaves a historical no-effect claim dependent on separate proof. Permission to start another attempt is checked independently. [attempt.Transition](../../internal/aprime/attempt/state.go#L106) · [Effect.BeginAttempt](../../internal/aprime/effect/aggregate.go#L173) · [Aggregate conditions](../../internal/aprime/effect/aggregate.go)

<a id="proof"></a>

## UML — witness collection and outcome signing

```mermaid
sequenceDiagram
  participant W as Witness
  participant K as Kubernetes API
  participant B as OperationStore
  participant F as Pod finalization
  participant S as Outcome signer
  participant M as KMS
  W->>B: Claim challenge and account for contacts
  W->>K: GET / LIST
  K-->>W: Eight original responses
  W->>W: Check projection and sign observation
  W->>B: Record verified witness bytes
  F->>B: Reload selected proof and versions
  F->>B: Commit terminal result
  Note over B,S: Freeze commits statement bytes before signing
  S->>B: Account for possible key contact
  S->>M: Sign DSSE framed data
  M-->>S: Signature
  S->>B: Verify and save envelope and receipt
```

The eight responses cover the Namespace, ServiceAccount, Deployment before the read, ReplicaSet and Pod lists, the selected ReplicaSet and Pod, and the Deployment again. They span an observation interval. Verification matches physical UIDs, owner links and the container against the pinned template. Selection, finalization, freezing and signing have distinct receipts and permissions. After a lost signing reply the reader looks up a confirmed envelope by its stable record. [podobservation.Bundle](../../internal/aprime/application/podobservation/service.go#L104) · [podobservation.Service.Assess](../../internal/aprime/application/podobservation/service.go#L370) · [podselection.Service.Record](../../internal/aprime/application/podselection/service.go#L151) · [podfinalization.Service.Finalize](../../internal/aprime/application/podfinalization/service.go#L126) · [podoutcome.Service.Freeze](../../internal/aprime/application/podoutcome/service.go#L158) · [outcomesign.PodService.Sign](../../internal/aprime/application/outcomesign/pod.go#L73)

<a id="signature-policy"></a>

## Verifying an outcome and its delegation

The reader supplies the expected release and policy. In strict mode the verifier establishes the second key’s authority, checks both signatures over one DSSE PAE and verifies the observed release. A foreign key, different scope or missing signature causes refusal.

```mermaid
sequenceDiagram
    participant O as Trusted operator
    participant V as Verifier
    participant R as Dual-signed report
    O->>V: Configuration and delegation
    O->>V: Independent expected release
    R->>V: DSSE PAE
    V->>V: Verify both signatures
    V-->>O: Historical verdict or refusal
```

[Wiring](../../internal/aprime/bootstrap/podoutcomeverify/run.go) · [AuthenticateEnvelope](../../internal/aprime/adapters/outcomehybrid/verify.go#L113) · [Cryptography and image admission](cryptography.en.md#reproduce)

<a id="trust"></a>

## Historical and current verification algorithm

```mermaid
flowchart TD
  Input["Independent expectations and envelope"] --> Mode{"Verification mode"}
  Mode -->|AsOf| H["Verify signatures and evidence at AsOf"]
  H -->|OK| Hist["CISuccess=true, CurrentTrust=false"]
  Mode -->|Current| C["Check clock, key states and active policy"]
  C --> V["Verify outcome and advance remote floor and local copy"]
  V --> Re{"Freshness and persistence confirmed?"}
  Re -->|Yes| Yes["CurrentTrust=true"]
  Re -->|No| Err["Refusal"]
  C -.-> Err
  H -.-> Err
```

For historical verification the consumer receives the time, roots and expected work independently of the candidate. Current verification uses a trusted clock. The independent authority confirms the new floor first, the local file is persisted, and confirmation is checked again. A remote floor ahead of the file requires explicit recovery. Expiry, an unavailable mandatory policy or an unconfirmed write preclude a successful current decision. [CLI modes](../../conformance/podoutcomeverify/README.en.md) · [podoutcomeverify.Service.Verify](../../internal/aprime/application/podoutcomeverify/service.go#L76) · [outcomecurrent.PodService.Verify](../../internal/aprime/application/outcomecurrent/pod.go#L107) · [checkpointfence.Store.Update](../../internal/aprime/application/checkpointfence/fence.go#L86) · [checkpointfence.Store.Recover](../../internal/aprime/application/checkpointfence/fence.go#L127)

<a id="delivery"></a>

## Delivering a signed denial and locating transport failures

```mermaid
flowchart TD
  Pub["Confirmed publication revision"] --> Relay["Relay checks stream and enqueues pin"]
  Relay --> Q[(Queue)]
  Config{"Valid route?"} -->|Yes| Select["Select a live queued job"]
  Q --> Select
  Config -->|No| Early["Refuse before Claim"]
  Select --> Claim["Confirm claim for that revision"]
  Claim --> Open{"Reader credential valid?"}
  Open -->|No| Attention["No confirmed delivery"]
  Open -->|Yes| Get["SOCKS CONNECT → mTLS → GET"]
  Get --> Adopt{"Receipt for pinned revision?"}
  Adopt -->|Yes| Done["completed"]
  Adopt -->|No| Attention
```

The SOCKS branch applies to `tor_exit_tls`. Worker profile loading catches an empty address before the queue is opened. An invalid local reader certificate fails client construction before `Fetch`, which can be after the job has been claimed. Once routing is accepted there are three sources of network observations. [Queue and consumer](entities.en.md#queue) · [deliveryjob.Run](../../internal/aprime/bootstrap/deliveryjob/run.go#L45) · [ReadFollowConfig](../../internal/aprime/bootstrap/truststatecycle/run.go#L242) · [PodFeedConfig.Valid](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L44) · [truststatehttp.NewTorExitClient](../../internal/aprime/adapters/truststatehttp/client.go#L78) · [deliveryjob.RunNext](../../internal/aprime/application/deliveryjob/next.go#L22)

| Where to look | Observation | What it establishes |
|---|---|---|
| Instrumented Go client | `DNSStart`, `ConnectStart` and address | A name lookup or an attempted connection to the proxy or a different address. |
| Local proxy | Accepted TCP connection, then parsed SOCKS CONNECT | TCP reached the listener. Identifying the requested destination also requires a parsed request. |
| HTTPS service | GET and HTTP bytes | Application data reached the handler. A pin mismatch can yield one SOCKS connection and zero GETs. |

The lab identifies the `curl/Python` and `NeGNU SHUE/Rust` participants. External clients and the Go test expose different counters, and `no_reader` uses curl. Offline Tor consensus comparison reports content agreement, freshness at `--at` and `authority_signatures_verified=false` separately. A conclusion about P2P connectivity would require application-level peer observations, operator affiliations and an independent view of availability. [TestTorOutcomePublicationRelayAndRunNext](../../conformance/podobservation/tor_delivery_test.go#L46) · [SPKI lab](../../scripts/security/testdata/spki-lab/run.py) · [Consensus comparison](../../scripts/security/tor_consensus_diff.py) · [Measurement scope](../security-local.en.md)

<a id="publication"></a>

## Publishing a result for Argo CD

**The primary profile uses Kubernetes and Argo CD.** Argo CD applies the Deployment and a `DeploymentVerification` request from Git. NeGNU SHUE independently checks the signed release approval, replica state and runtime image of the target container in every Pod. It writes only the request status.

[Operator guide in Russian](../../cmd/negnu/OPERATIONS.md) · [Argo CD manifests](../../k8s/argocd/negnu) · [Report checks](../../internal/aprime/application/argoverify/report.go)

**Standalone mode.** The `SecureWorkload`, Guard and Executor path handles its own deployment. Keep one owner per Deployment.

```mermaid
flowchart TD
  A["Admission record with UID and generation"] --> B["Match operation, attempt and envelope"]
  R["Signing receipt"] --> B
  B --> V["Historical verification"]
  V --> T{"Expected CR instance and generation?"}
  T -->|No| Stop["Stop publication"]
  T -->|Yes| S["Compare status and write if changed"]
  S --> Argo["Argo CD health"]
```

For one-shot publication, `run-once` takes an API profile and a directory of previously registered data. The publisher reads the named CR, checks the evidence and writes through the `/status` subresource. A matching projection on replay requires no further write. Argo CD’s display logic reads generation and status. Its message for a signed historical result includes the assessment time. [Command and API log](../secureworkload-status-command.en.md) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [secureworkload.PublishOnce](../../internal/aprime/adapters/secureworkload/publish.go#L36) · [secureworkload.Publisher.Reconcile](../../internal/aprime/adapters/secureworkload/status.go#L93) · [Argo CD rules](../../k8s/argocd/secureworkload-health.lua)

<a id="retain"></a>

## Retain when a CR is deleted

```mermaid
sequenceDiagram
  participant R as Retain
  participant K as Kubernetes API
  participant B as OperationStore
  R->>K: GET enrolled resource
  K-->>R: UID, resourceVersion, finalizers, deletionTimestamp
  R->>B: Registration and fresh observation
  B-->>R: Committed decision for the plan
  alt add / remove
    R->>K: PATCH with UID and resourceVersion tests
    R->>K: Fresh GET on next reconciliation
  else hold
    R->>R: Schedule another read
  end
```

The decision is scoped to one enrolled UID and plan. With a foreign finalizer still present, the next GET can show the same UID and the preserved key. After removal of the last finalizer, a GET returning NotFound confirms deletion. Authorization or network errors interrupt the read. The Retain policy preserves the Deployment. In a two-replica run, check first closures, the foreign finalizer and actual application responses separately. [workloadretain.Registration](../../internal/aprime/application/workloadretain/retain.go#L18) · [workloadretain.Decision](../../internal/aprime/application/workloadretain/retain.go#L72) · [finalizerController.Reconcile](../../internal/aprime/adapters/secureworkload/finalizer.go#L71) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) · [Two-replica setup and inputs](../../k8s/argocd/retain-pair/README.en.md)

<a id="commands"></a>

## Command index by responsibility

Each family lists its inputs or outputs and links to the actual entry points. In `main.go` find the accepted arguments and the application module that takes control. Operational examples and experiment commands are in the [runbook](../../RUNBOOK.en.md).

**Release and qualification** Check the release signature and separately signed platform qualification against explicit expectations. [aprime-release-check](../../cmd/aprime-release-check/main.go) · [aprime-platform-verify](../../cmd/aprime-platform-verify/main.go)

**Dispatch a change** The two executor profiles perform a scoped Create. Protected dispatch uses a proxy with independent enrollment. [aprime-executor](../../cmd/aprime-executor/main.go) · [aprime-executor-v2](../../cmd/aprime-executor-v2/main.go) · [aprime-dispatch-proxy](../../cmd/aprime-dispatch-proxy/main.go)

**Deployment observation** Capture the original response, check its signature and compare fields. The v2 projection accounts for permitted defaults. [aprime-witness](../../cmd/aprime-witness/main.go) · [aprime-witness-capture](../../cmd/aprime-witness-capture/main.go) · [aprime-observation-check](../../cmd/aprime-observation-check/main.go) · [aprime-observation-inspect](../../cmd/aprime-observation-inspect/main.go) · [aprime-observation-inspect-v2](../../cmd/aprime-observation-inspect-v2/main.go)

**Observed-absence verdict** Select proof and finalize observed absence. The outcome commands prepare, freeze, sign and verify that profile’s result. [aprime-observation-select](../../cmd/aprime-observation-select/main.go) · [aprime-observation-finalize](../../cmd/aprime-observation-finalize/main.go) · [aprime-outcome-prepare](../../cmd/aprime-outcome-prepare/main.go) · [aprime-outcome-freeze](../../cmd/aprime-outcome-freeze/main.go) · [aprime-outcome-sign](../../cmd/aprime-outcome-sign/main.go) · [aprime-outcome-verify](../../cmd/aprime-outcome-verify/main.go) · [aprime-outcome-verify-current](../../cmd/aprime-outcome-verify-current/main.go)

**Pod presence v2** Capture eight responses, assess them, record the selected proof and separately finalize the attempt. Read commands retrieve committed records. [aprime-pod-witness](../../cmd/aprime-pod-witness/main.go) · [aprime-pod-inspect](../../cmd/aprime-pod-inspect/main.go) · [aprime-pod-select](../../cmd/aprime-pod-select/main.go) · [aprime-pod-selection-read](../../cmd/aprime-pod-selection-read/main.go) · [aprime-pod-finalize](../../cmd/aprime-pod-finalize/main.go) · [aprime-pod-finalization-read](../../cmd/aprime-pod-finalization-read/main.go)

**Pod v2 outcome** Prepare an unsigned statement, freeze its bytes and request a signature. Reading the payload and reading the issued attestation return different artifacts. [aprime-pod-outcome-prepare](../../cmd/aprime-pod-outcome-prepare/main.go) · [aprime-pod-outcome-freeze](../../cmd/aprime-pod-outcome-freeze/main.go) · [aprime-pod-outcome-read](../../cmd/aprime-pod-outcome-read/main.go) · [aprime-pod-outcome-sign](../../cmd/aprime-pod-outcome-sign/main.go) · [aprime-pod-attestation-read](../../cmd/aprime-pod-attestation-read/main.go)

**Consumer verification** Select historical or current Pod verification. The general DSSE utility checks a signature and expected digest as a separate operation. [aprime-pod-outcome-verify](../../cmd/aprime-pod-outcome-verify/main.go) · [aprime-pod-outcome-current](../../cmd/aprime-pod-outcome-current/main.go) · [aprime-verify](../../cmd/aprime-verify/main.go)

**Trust-state distribution** A dedicated HTTPS service exposes the signed publication. Fetch and adoption advance the checkpoint for the authorized consumer. [aprime-trust-state-publish](../../cmd/aprime-trust-state-publish/main.go) · [aprime-trust-state-serve](../../cmd/aprime-trust-state-serve/main.go) · [aprime-trust-state-fetch](../../cmd/aprime-trust-state-fetch/main.go) · [aprime-trust-state-adopt](../../cmd/aprime-trust-state-adopt/main.go)

**Pod v2 publication and reading** The publisher reads a denial event, bounded loops limit repeated reads, and the consumer adopts signed state. [aprime-pod-trust-state-publish](../../cmd/aprime-pod-trust-state-publish/main.go) · [aprime-pod-trust-state-publish-until](../../cmd/aprime-pod-trust-state-publish-until/main.go) · [aprime-pod-trust-state-fetch](../../cmd/aprime-pod-trust-state-fetch/main.go) · [aprime-pod-trust-state-follow](../../cmd/aprime-pod-trust-state-follow/main.go)

**Jobs and schedule** Publisher and consumer have separate jobs. The relay transfers a pin, the worker confirms delivery, and the scheduler periodically invokes one configured worker executable. [aprime-pod-trust-state-job](../../cmd/aprime-pod-trust-state-job/main.go) · [aprime-pod-trust-state-delivery-relay](../../cmd/aprime-pod-trust-state-delivery-relay/main.go) · [aprime-pod-trust-state-delivery-job](../../cmd/aprime-pod-trust-state-delivery-job/main.go) · [aprime-v2-delivery-schedule](../../cmd/aprime-v2-delivery-schedule/main.go)

**Checkpoint and recovery** Check the independent floor, read retained state and perform a separately authorized service-incarnation cutover during recovery. [aprime-checkpoint-fenced](../../cmd/aprime-checkpoint-fenced/main.go) · [aprime-floor-recovery](../../cmd/aprime-floor-recovery/main.go)

**CR lifecycle** The publisher writes verified status. Retain reconciles the enrolled object and plan closure on deletion. [aprime-secureworkload-status](../../cmd/aprime-secureworkload-status/main.go) · [aprime-secureworkload-retain](../../cmd/aprime-secureworkload-retain/main.go)
