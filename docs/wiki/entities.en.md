# NeGNU SHUE — entity reference

<details>
<summary>In other languages</summary>

[Русский](entities.ru.md) · **English** · [简体中文](entities.zh-CN.md)

</details>

[Overview](../../README.en.md) · **Entities** · [Diagrams and algorithms](workflows.en.md) · [Module directory](modules.en.md) · [Cryptography and image admission](cryptography.en.md)

Monospace names can be found in JSON or in the Go source. A type link opens its declaration, and a method link opens the decision that uses it. The examples follow one authorized container release. [UML object relationships](workflows.en.md#objects)

**Contents**

- [Matching identifiers across records](#identifiers)
- [Deployment target — TargetSpec](#target)
- [Release intent and its origin](#intent)
- [Operation, plan and effect](#plan)
- [Attempt, Guard approval and dispatch](#attempt)
- [Platform qualification and authority](#qualification)
- [Witness challenge and signed observation](#witness)
- [Selected proof and terminal record](#selection)
- [Frozen payload, DSSE envelope and signing receipt](#envelope)
- [Who chooses a required algorithm](#signature-policy)
- [The reader’s expectations and result](#verdict)
- [OperationStore, transaction and receipt](#storage)
- [Key state, checkpoint and independent floor](#checkpoint)
- [Publication, delivery job and reporting token](#queue)
- [Reader identity and feed route](#feed)
- [Status publication and the Retain lifecycle](#gitops)
- [Journal record and terminal viewer](#viewer)

<a id="identifiers"></a>

## Matching identifiers across records

| Field | Question it answers | Where it is checked |
|---|---|---|
| `ClientRequestID` / `OperationID` | Which request was admitted / which logical operation serves it? | [releaseadmission.Context](../../internal/aprime/application/releaseadmission/service.go#L78) · [effect.Identity](../../internal/aprime/effect/aggregate.go#L15) |
| `EffectID` / `AttemptID` | Which action is intended / which attempt is under investigation? | [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [effect.AttemptSnapshot](../../internal/aprime/effect/aggregate.go#L99) |
| UID / `generation` / `resourceVersion` | Same CR instance / same generation of desired state / is the object read still usable for this write? | [releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) |
| `DeploymentUID`, `ReplicaSetUID`, `PodUID`, `ImageID` | Which resource chain and runtime image were observed? | [podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podoutcomeverify.Result](../../internal/aprime/application/podoutcomeverify/types.go#L118) |
| `SnapshotID` / `Revision` / `Sequence` | Which key-state stream / which published revision / how far has this consumer advanced? | [outcomecurrent.DeliveryPin](../../internal/aprime/application/outcomecurrent/delivery.go#L12) · [outcomecurrent.Floor](../../internal/aprime/application/outcomecurrent/types.go#L47) |

<a id="target"></a>

## Deployment target — TargetSpec

The initiator supplies a cluster identity, namespace, API version, resource kind, resource name and container name. For example, `release` in two namespaces identifies two targets. The constructor checks the supported Deployment target form and the plan retains the whole value. Platform enrollment separately establishes the physical API identity and connection credentials. [Target fields](../../internal/aprime/target/spec.go) · [target.New](../../internal/aprime/target/spec.go#L43) · [platformqualification.Target](../../internal/aprime/application/platformqualification/service.go#L59)

<a id="intent"></a>

## Release intent and its origin

A release starts with independently retained CI expectations and a signed release authorization. The admission context ties intent to the target and exact request data. The verifier checks the material against the trusted issuer, time window and expectations. Admission consumes the stored document. It issues a receipt after a confirmed transaction. A release signature alone supplies no runtime observation of the image. [releaseadmission.Context](../../internal/aprime/application/releaseadmission/service.go#L78) · [releaseauth.Service.Verify](../../internal/aprime/application/releaseauth/service.go#L193) · [Service.AdmitWorkload](../../internal/aprime/application/releaseadmission/service.go#L185)

When the source is a Kubernetes custom resource (`SecureWorkload`), `WorkloadOrigin` records its UID, generation, request ID and spec digest. A later read can then be matched to the original admission. Recreating the CR under the same name produces a new UID requiring its own binding. [Intake migration](../../sql/operationstore/036_secureworkload_intake.sql) · [releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121)

<a id="plan"></a>

## Operation, plan and effect

An **operation** groups the logical work of an admitted request. A **plan** fixes the kind of change, exact target, source references and precondition. Creating a resource requires an observation of target absence. The update model requires a matching UID, owner, observed object version and binding. The update constructor describes the domain model. Check execution coverage for the intended profile. [plan.Metadata](../../internal/aprime/plan/plan.go#L42) · [plan.NewCreate](../../internal/aprime/plan/plan.go#L162) · [plan.NewUpdate](../../internal/aprime/plan/plan.go#L182) · [Executor v2 stand](../../conformance/executorv2kind)

An **effect** is the intended action whose attempt history is tracked together. Its identity binds an operation, effect and immutable plan. Beginning an attempt or accepting an event returns a new version of the aggregate. Identity and history distinguish a first attempt, a permitted later attempt and a replay of the same command. The domain model performs no network write. [effect.Identity](../../internal/aprime/effect/aggregate.go#L15) · [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [Effect.BeginAttempt](../../internal/aprime/effect/aggregate.go#L173)

<a id="attempt"></a>

## Attempt, Guard approval and dispatch

`AttemptSnapshot` records one numbered attempt. Its state tells the reader which conclusions the protocol has established. Before dispatch, Guard matches the attempt, observation and decision. The executor checks current permissions against the exact command and records possible dispatch before calling the API. That durable marker identifies the point after which reconciliation is needed. A server response leads to verification. [effect.AttemptSnapshot](../../internal/aprime/effect/aggregate.go#L99) · [releaseadmission.GuardRequest](../../internal/aprime/application/releaseadmission/service.go#L92) · [executor.Service.Execute](../../internal/aprime/application/executor/service.go#L283) · [executor.AuthorizedCommand.Claim](../../internal/aprime/application/executor/service.go#L160)

`indeterminate` preserves uncertainty. `reconciled_absent` records absence at the time of observation. `failed_no_effect` requires proof that this attempt produced no effect. Each state supplies different grounds for subsequent action. [All transitions](workflows.en.md#states) · [uncertainty.Service.Record](../../internal/aprime/application/uncertainty/service.go#L93) · [attempt.Transition](../../internal/aprime/attempt/state.go#L106)

<a id="qualification"></a>

## Platform qualification and authority

Qualification is a signed assertion about a physical platform and the conditions under which it was assessed. It includes the API identity and server key, namespace and ServiceAccount UIDs, target container and image. An independently supplied ID, revision and digest pin the specific document. A changed key, environment or validity window requires successful re-evaluation. The witness supplies live Pod observations. [platformqualification.Target](../../internal/aprime/application/platformqualification/service.go#L59) · [platformqualification.Service.Verify](../../internal/aprime/application/platformqualification/service.go#L226) · [Qualification checks](../../conformance/platformqualification)

<a id="witness"></a>

## Witness challenge and signed observation

A `Challenge` binds the request to specific work and an expiry. A witness with read access retrieves Deployment, ReplicaSet and Pod responses. The `Bundle` carries those original responses. The signed message also binds the challenge, policy head and platform qualification. The recipient retains the original bytes and receipt time. [podobservation.Challenge](../../internal/aprime/application/podobservation/service.go#L71) · [podobservation.Bundle](../../internal/aprime/application/podobservation/service.go#L104) · [podobservation.Service.Collect](../../internal/aprime/application/podobservation/service.go#L270)

Assessment rechecks the signature and extracts the protected fields. Resource owner links, UIDs, container state and runtime `ImageID` are matched to the expectations. This identifies what was observed. Establishing that this request created those objects would require separate evidence. [podobservation.Service.Assess](../../internal/aprime/application/podobservation/service.go#L370) · [Pod projection](../../internal/aprime/adapters/observationprojection/pod.go) · [podoutcomeverify.WitnessProof](../../internal/aprime/application/podoutcomeverify/types.go#L35)

<a id="selection"></a>

## Selected proof and terminal record

`Binding` retains the selection and attempt IDs, signed-byte digests, physical UIDs, qualification and expiry. It identifies the exact proof for later use. `Completion` links it to the terminal operation and attempt record, plan data and CI context. The finalization service reassesses evidence under locks and checks expected versions. If the transaction outcome is uncertain, the caller can read the saved result by stable ID. [podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podselection.Service.Record](../../internal/aprime/application/podselection/service.go#L151) · [podfinalization.Completion](../../internal/aprime/application/podfinalization/service.go#L71) · [podfinalization.Service.Finalize](../../internal/aprime/application/podfinalization/service.go#L126)

<a id="envelope"></a>

## Frozen payload, DSSE envelope and signing receipt

After finalization the system prepares an in-toto statement about the outcome. `Freeze` fixes its exact bytes for the attempt. The signing service uses that payload, accounts for KMS contact and verifies the resulting signature. DSSE carries the payload type, the Base64-encoded bytes and the signature. Readers use keys selected by their own enrollment. A digest identifies bytes, while verification of the signature establishes authenticity. [podoutcome.Service.Freeze](../../internal/aprime/application/podoutcome/service.go#L158) · [outcomefreeze.FrozenPayload](../../internal/aprime/application/outcomefreeze/service.go#L63) · [outcomesign.PodService.Sign](../../internal/aprime/application/outcomesign/pod.go#L73) · [KMS adapter](../../internal/aprime/adapters/outcomekms/openbao.go)

The signing receipt links the issued result to its attempt and frozen bytes. The publisher additionally matches it against an independently read admission record and the target CR. A receipt for another attempt breaks that binding and must be rejected. [outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [Publication enrollment](../../conformance/podoutcomeverify/README.en.md)

<a id="signature-policy"></a>

## Who chooses a required algorithm

The operator selects the profile before reading the report. Classical mode uses the P‑256 key in the authority document. Strict mode adds an independent ML‑DSA‑44 root and its signed delegation. Both modes cover the exact bytes of one Statement. The outer envelopes have different digests. [Enrollment](../../internal/aprime/adapters/outcomehybrid/verify.go#L36) · [DelegationInput](../../internal/aprime/adapters/outcomehybrid/verify.go#L64) · [Cryptography and image admission](cryptography.en.md#signature)

<a id="verdict"></a>

## The reader’s expectations and result

A trusted party supplies `Expected` before the candidate is opened. It pins finalization, plan, versions, context and expected Pod data. The historical verifier checks the outer signature, original witness proof and qualification at an explicit `AsOf`. `EvidenceReceivedAt` dates the evidence receipt and `ValidUntil` bounds the time claim. `CISuccess` reports satisfaction of this request’s criteria. Historical verification leaves `CurrentTrust` set to `false`. [podoutcome.Expected](../../internal/aprime/application/podoutcome/service.go#L46) · [podoutcomeverify.Service.Verify](../../internal/aprime/application/podoutcomeverify/service.go#L76) · [podoutcomeverify.Result](../../internal/aprime/application/podoutcomeverify/types.go#L118)

<a id="storage"></a>

## OperationStore, transaction and receipt

OperationStore is the execution-side work ledger. It connects intake, plans, attempt versions, proof selection and signed bytes. Application code receives an interface scoped to its role. A transaction compares expected versions under lock and commits related changes together. A receipt identifies a confirmed record. If the commit acknowledgement is lost, a read by stable ID resolves what was saved. Independent verification requires the original signed bytes. [Migrations and invariants](../../sql/operationstore/README.en.md) · [Admitted attempt](../../sql/operationstore/037_secureworkload_attempt.sql) · [outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46)

In the recovery profiles, dispatch permission history, its journal anchor and the authority-incarnation registry reside in separately scoped stores. A restored copy can be compared with an independently retained anchor. The consumer has its own key-state checkpoint. These records answer different questions — whether a command may be sent and which signed key state the reader has already accepted. [Dispatch gate](../../sql/dispatchgate/README.en.md) · [Dispatch journal](../../sql/dispatchfence/README.en.md) · [Journal anchor](../../sql/dispatchanchor/README.en.md) · [Incarnation registry](../../sql/dispatchcontinuity/README.en.md) · [Consumer checkpoint](#checkpoint)

<a id="checkpoint"></a>

## Key state, checkpoint and independent floor

Outcome and witness signing authorities have separate streams. A checkpoint `Head` stores both signed states and a sequence. A `Floor` binds the sequence to a digest and consumer enrollment in a separate recovery domain. A different object, `podobservation.Head`, identifies the active executor policy. The current verifier rechecks this policy, time and committed states around checkpoint persistence. [outcomecurrent.Head](../../internal/aprime/application/outcomecurrent/types.go#L30) · [outcomecurrent.Floor](../../internal/aprime/application/outcomecurrent/types.go#L47) · [outcomecurrent.PodService.Verify](../../internal/aprime/application/outcomecurrent/pod.go#L107) · [Active policy](../../internal/aprime/application/podobservation/service.go)

Restoring an older local file leaves the independent floor able to detect a lower sequence or a different digest at the same sequence. Recovery verifies the signed state before persisting the confirmed copy. Rolling back both copies together falls outside this check’s coverage. [outcomecurrent.PodService.Adopt](../../internal/aprime/application/outcomecurrent/pod.go#L79) · [checkpointfence.Store.Update](../../internal/aprime/application/checkpointfence/fence.go#L86) · [checkpointfence.Store.Recover](../../internal/aprime/application/checkpointfence/fence.go#L127) · [Revocation experiment](../trust-revocation.en.md)

<a id="queue"></a>

## Publication, delivery job and reporting token

A `DeliveryPin` identifies the purpose, stream, revision, epoch, digest and time window of one signed denial. The relay queues that metadata for an independently enrolled consumer. `Scope` pins the service instance, checkpoint, enrollment and stream. These fields distinguish the same revision number in two different queues. [truststatepublish.Event](../../internal/aprime/application/truststatepublish/event.go#L10) · [outcomecurrent.DeliveryPin](../../internal/aprime/application/outcomecurrent/delivery.go#L12) · [deliverydispatch.Relay](../../internal/aprime/application/deliverydispatch/relay.go#L46) · [deliveryjob.Scope](../../internal/aprime/application/deliveryjob/service.go#L25)

`Status` records `queued`, `claimed`, `completed` or another processing state. Once a live job is selected, a committed `Claim` gives the worker a private reporting token. Completion requires a receipt proving that this exact consumer advanced. An `attention_required` record leaves an inspectable history. Job status and its receipt establish delivery completion. Current trust requires a separate result verification. [deliveryjob.Status](../../internal/aprime/application/deliveryjob/service.go#L49) · [deliveryjob.Claim](../../internal/aprime/application/deliveryjob/service.go#L87) · [deliveryjob.RunNext](../../internal/aprime/application/deliveryjob/next.go#L22) · [Delivery algorithm](workflows.en.md#delivery)

<a id="feed"></a>

## Reader identity and feed route

The feed configuration selects one HTTPS origin and one access method — direct mTLS, Tor via SOCKS or I2P via SAM. In the Tor profile the route digest binds the HTTPS endpoint and numeric proxy address. `CADigest` pins the CA file and `CredentialDigest` pins the reader’s own leaf certificate DER. TLS checks the pinned server key. An empty SOCKS address fails route loading before a job claim. Reader certificate validity is checked at client construction and before connecting. [PodFeedConfig.Valid](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L44) · [PodFeedConfig.Open](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L68) · [TorFeedConfig.open](../../internal/aprime/bootstrap/truststatedelivery/tor.go#L34) · [truststatehttp.NewTorExitClient](../../internal/aprime/adapters/truststatehttp/client.go#L78)

<a id="gitops"></a>

## Status publication and the Retain lifecycle

`PublicationTarget` names the cluster, resource, UID and generation for publication. The publisher matches independently supplied operation and attempt data to the signing receipt, repeats historical verification and builds a `status` update. Argo CD reads that projection. Its assessment time belongs to that particular signed result. [podoutcomeverify.PublicationTarget](../../internal/aprime/application/podoutcomeverify/publication.go#L19) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [secureworkload.PublishOnce](../../internal/aprime/adapters/secureworkload/publish.go#L36) · [Argo CD health rules](../../k8s/argocd/secureworkload-health.lua)

`Registration` binds the admitted UID to the plan, store and API group. `Observation` describes a fresh CR read, including version, deletion status and presence of the controller’s finalizer. The store returns a committed `Decision`. To update metadata the controller supplies the UID and `resourceVersion` and preserves foreign finalizers. A separate receipt attributes first closure to the plan and operation. Application availability is measured with a request to the application itself. [workloadretain.Registration](../../internal/aprime/application/workloadretain/retain.go#L18) · [workloadretain.Observation](../../internal/aprime/application/workloadretain/retain.go#L55) · [workloadretain.Decision](../../internal/aprime/application/workloadretain/retain.go#L72) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) · [Schema 039](../../sql/operationstore/039_secureworkload_finalizer.sql)

<a id="viewer"></a>

## Journal record and terminal viewer

The viewer turns JSON or JSONL input into a `Record` for the screen or plain output. Open the same saved log in either mode to match participant, event and counter. Signature, current-trust and plan-closure decisions belong to the component that issued the original report. Preserve the verifier’s exit status in CI. [Record](../../aprime-tui-cicada/aprime_tui.py#L59) · [main](../../aprime-tui-cicada/aprime_tui.py#L953) · [Sample input](../../aprime-tui-cicada/transport.jsonl)
