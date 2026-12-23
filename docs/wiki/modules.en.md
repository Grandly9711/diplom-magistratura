# NeGNU SHUE · Module directory

<details>
<summary>In other languages</summary>

[Русский](modules.ru.md) · **English** · [简体中文](modules.zh-CN.md)

</details>

[Home](../../README.en.md) · [Cryptography and image admission](cryptography.en.md)

Choose a task by what you want to learn. Each entry explains the decision, data and limits, then links to implementation and evidence. Three hash-pinned records have companion articles.

**The primary profile uses Kubernetes and Argo CD.** Argo CD applies the Deployment and a `DeploymentVerification` request from Git. NeGNU SHUE independently checks the signed release approval, replica state and runtime image of the target container in every Pod. It writes only the request status.

[Operator guide in Russian](../../cmd/negnu/OPERATIONS.md) · [Argo CD manifests](../../k8s/argocd/negnu) · [Report checks](../../internal/aprime/application/argoverify/report.go)

**Standalone mode.** The `SecureWorkload`, Guard and Executor path handles its own deployment. Keep one owner per Deployment.

<a id="admission"></a>

## Admission and execution

- [Dispatch-permission contract](../../conformance/dispatchgate/README.en.md) — The executable contract exercises registration, marking and permission consumption through a supplied factory. Its journal records the order of permitted transitions.
- [Executing a single Create](../../conformance/executor/README.en.md) — The executor matches the expected command to the stored attempt, rechecks policy and commits permission use before writing. The transport then receives authority for a single API call.
- [Connecting admission to execution](../../conformance/executorjoin/README.en.md) — The stand carries admitted work from authorization and Guard through SQL preparation, reservation, marking and consumption. The tested Create receives the original plan and session profile.
- [Create on disposable Kubernetes](../../conformance/executorkind/README.en.md) — This profile runs admission and the executor against a dedicated Kubernetes API and OperationStore. Observations link one executor request to the actual API response.
- [Executor policy and session](../../conformance/executorpolicy/README.en.md) — The verifier reassesses the signed policy and independently enrolled session. The operator supplies endpoint identity and trusted key.
- [Executor with platform qualification](../../conformance/executorqualified/README.en.md) — The v2 executor uses independent roots for policy and physical-platform qualification. It matches the template, session and active policy for the selected route.
- [Qualified Create in kind](../../conformance/executorv2kind/README.en.md) — A local cluster, the PostgreSQL OperationStore and a separate current-policy source participate in one v2 executor run. Read the physical platform and component versions from the report.
- [Kubernetes updates and field ownership](../../conformance/kubernetes/README.en.md) — After the initial Create, the suite checks the preconditions for a Server-Side Apply update. Object identity and field-manager information constrain changes.
- [Platform qualification](../../conformance/platformqualification/README.en.md) — The operator compares a signed platform assertion with independently enrolled identities and validity. The verified binding is an input to qualified execution.
- [From release authorization to admission and Guard](../../conformance/releaseadmission/README.en.md) — The authorizer verifies the signed release and stores its context. Intake matches it against its own request. Guard rechecks the plan and attempt before issuing a permit.
- [Verifying release authorization before intake](../../conformance/releaseauth/README.en.md) — The verifier receives the frozen DSSE envelope and expected release context. It binds target and image to an independently enrolled key.
- [Allowed running-Pod v2 template](../../conformance/runningpodv2/README.en.md) — The check decodes the Create body and matches container, ServiceAccount and image fields to the versioned restrictions. Subsequent observations are compared with that template.
- [Formal dispatch-gate model](../../formal/dispatchgate/README.en.md) — Model state includes a participant, a marker and consumption of a permit. TLC explores transitions within the selected configuration bounds.
- [Running-Pod v2 proposal](archive-guides/running-pod-proposal.en.md) — The proposal specifies a resource template, container fields and ServiceAccount restrictions. Its schema and examples show the contract change under discussion at that date.
- [Independent dispatch journal anchor](../../sql/dispatchanchor/README.en.md) — A separate primary stores the confirmed head of the permit journal. At the next dispatch the proxy compares that anchor with the presented state.
- [Anchor recovery registry](../../sql/dispatchcontinuity/README.en.md) — The registry holds the anchor incarnation and a Create hold during recovery. Before resuming, the operator matches the journal, anchor and registry state.
- [A single-use dispatch permit](../../sql/dispatchfence/README.en.md) — The proxy confirms a single-use permit in a separate database before sending HTTP Create. The record preserves operation identity across OperationStore recovery.
- [Dispatch suspension role](../../sql/dispatchgate/README-SUSPENDER.en.md) — The migration adds a separate suspension role on top of the base gate. Its actions change admission state in the assigned scope.
- [SQL dispatch-gate store](../../sql/dispatchgate/README.en.md) — The store records participants, marker state and permit consumption. Transitions validate the participant’s scope and incarnation.

<a id="states"></a>

## State and recovery

- [Finalizing observed absence](../../conformance/absencefinalization/README.en.md) — The controller reassesses the selected absence proof against the current request, target and time window. Its terminal record binds the attempt to that selection.
- [Reading an attempt history from PostgreSQL](../../conformance/attemptpg/README.en.md) — The reader accepts a work identifier and replays the stored history. The query service returns the effect version and state of the selected attempt.
- [Attempt-store contract](../../conformance/attemptstore/README.en.md) — The suite accepts a factory for an isolated store. Through one interface it exercises proposing an attempt, reading its state and recovering after an uncertain reply.
- [Creating the first execution attempt](../../conformance/initialattempt/README.en.md) — The transaction owner supplies the composite work key and expected version. The SQL function creates a Proposed entry for an effect with an empty history.
- [PostgreSQL adapter for the first entry](../../conformance/initialpg/README.en.md) — The Go adapter sends the first attempt proposal to PostgreSQL through database/sql. The fixture checks its result under a dedicated write role.
- [Finalizing an attempt from Pod evidence](../../conformance/podfinalization/README.en.md) — The finalizer reads the selected Pod-presence proof and reassesses it for Create. A qualified match permits recording verifying → succeeded.
- [Recording an uncertain dispatch](../../conformance/uncertainattempt/README.en.md) — The SQL function moves the first attempt from Executing to Indeterminate and journals the transition when the external effect is still unknown.
- [Writing uncertainty through PostgreSQL](../../conformance/uncertainpg/README.en.md) — The adapter passes expected versions and open-work scope to SQL. The caller receives the outcome of recording the transition for that attempt.
- [Recovering from an ambiguous write](../../conformance/uncertaintyflowpg/README.en.md) — The application flow combines reading, a conditional write and a PostgreSQL reread. It checks both operation and attempt versions.
- [Authority to write an attempt](../../conformance/writecontext/README.en.md) — The function locks the composite-key context and checks login grants, the current lease and active operation. A subsequent write requires that confirmed context.
- [PostgreSQL audit log and external checkpoints](../../sql/argoverify-audit/README.en.md)
- [NeGNU SHUE dashboard and operator permissions](../../scripts/negnu-panel/README.en.md)
- [OperationStore migration chain](../../sql/operationstore/README.en.md) — OperationStore retains operations, attempt versions, evidence, jobs and SecureWorkload enrollment. Numbered migrations specify who can write and which transitions are permitted.

<a id="proof"></a>

## Observation and evidence

- [Verifying DSSE bytes](../../conformance/dsse/README.en.md) — The verifier receives an Ed25519 public key, expected type and digest from a trusted source. It authenticates the DSSE pre-authentication encoding and returns the same bytes it checked.
- [Checking terminal records in PostgreSQL](../../conformance/finalizationpg/README.en.md) — The factory supplies the contract suite with a real PostgreSQL connection. The reader reconstructs the terminal record and witness information from a coherent snapshot.
- [Finalization read contract](../../conformance/finalizationstore/README.en.md) — One scenario suite reads saved finalizations through the application port. Different factories run the memory model and PostgreSQL against the same expectations.
- [PostgreSQL read consistency](../../conformance/finalizationstore/postgresql/README.en.md) — This reduced experiment separates reader and writer transactions and checks which combinations of versions are visible at the chosen isolation level.
- [Independent Deployment observation](../../conformance/observation/README.en.md) — The witness receives a challenge, reads the Deployment over mTLS and signs its snapshot. A separate process verifies the stored bytes under its own database login.
- [Matching an observation to a request](../../conformance/observationmatch/README.en.md) — The inspector reads a signed observation and an independently retained request. It matches scope, target and deadlines before classifying the response.
- [Selecting witness evidence](../../conformance/observationselection/README.en.md) — The service selects an eligible observation from inspected candidates and stores a proposal for one attempt. Subsequent readers can identify that exact selection.
- [Freezing outcome bytes](../../conformance/outcomefreeze/README.en.md) — The controller verifies the observed-absence proof and key authority before storing the exact Statement bytes and signing-input digest. The signer reads them in a later step.
- [Preparing an unsigned statement](../../conformance/outcomepreparation/README.en.md) — The service reads a qualified terminal result and rechecks the witness and original CI context. Its output includes the predicate type and proposed Statement bytes.
- [Signing an observed-absence outcome](../../conformance/outcomesign/README.en.md) — The signer loads the frozen Statement for an attempt, calls the enrolled OpenBao key version and verifies the returned ECDSA signature before persisting it.
- [What the Pod witness observed](../../conformance/podobservation/README.en.md) — The witness follows Deployment → ReplicaSet → Pod and reads the container and image identifiers. The verifier binds those observations to the challenge and CI request.
- [Pod outcome for an exact image](../../conformance/podoutcome/README.en.md) — The check consumes a Create completion and revalidates the Pod proof and platform qualification. It binds the exact target, image and observation to the expected release.
- [Signing a frozen Pod outcome](../../conformance/podoutcomesign/README.en.md) — The v2 signer verifies independent context and exact result bytes from 027. Store 028 persists the verified envelope and a receipt for rereading it.
- [Versioned Pod evidence selection](../../conformance/podselection/README.en.md) — The selector binds a qualified observation to an attempt and its selection version. The stored pointer lets the next stage reread that exact proof.
- [Building a SQL read projection](../../conformance/readprojection/README.en.md) — One query obtains a document from a consistent PostgreSQL snapshot. The Go decoder reconstructs the target, plan and attempt from this representation.
- [Decoding a finalization snapshot](../../internal/adapters/postgresql/finalizationcodec/README.en.md) — The decoder reads a complete store JSON document and reconstructs target, plan and attempt through their constructors. Its caller receives a coherent snapshot.
- [PostgreSQL finalization reader](../../internal/adapters/postgresql/finalizationreader/README.en.md) — The composition root gives the reader a connection pool and expected store identity. One query reads the complete work document and passes it to the decoder.

<a id="trust"></a>

## Trust decisions

- [Independent checkpoint floor](../../conformance/checkpointfloor/README.en.md) — The consumer compares the local checkpoint sequence and digest with a separate PostgreSQL primary. It confirms progress on both copies before releasing the result.
- [Restoring the checkpoint authority](../../conformance/floorrecovery/README.en.md) — Before cutover the operator quiesces writes and matches the enrolled roster to independently retained heads and floors. The new incarnation receives its own identities.
- [Current trust after revocation](../../conformance/outcomecurrent/README.en.md) — The consumer verifies a deny publication and persists the accepted checkpoint. For a later query it evaluates evidence age and key status at the assessment time.
- [Verifying a signed absence report](../../conformance/outcomeverify/README.en.md) — The reader supplies independent roots, an expected request and assessment time. Verification binds the outer envelope to the nested witness and scope.
- [Independent Pod-report verification](../../conformance/podoutcomeverify/README.en.md) — The reader supplies trust roots, expected work and AsOf. The hybrid profile requires P‑256 and ML‑DSA‑44 signatures on one Statement and delegation from a separate root.
- [Publishing deny events for two roles](../../conformance/podtruststate/README.en.md) — Outcome-authority and witness revocation events enter separate streams. The publication binds purpose, revision and cryptographic key identity.

<a id="delivery"></a>

## State delivery

- [Archived server-key pinning laboratory](archive-guides/spki-bundle.en.md) — The lab presents two certificates for one name from a trusted CA. The server key changes, and the handler records decrypted HTTP bytes.
- [Archived transport-lab evidence](archive-guides/bundle-verification.en.md) — The records preserve participants, tool versions and observations from a local run against snapshot d15004d3. Each JSONL row describes one scenario.
- [Revocation delivery queue](../../conformance/deliveryjob/README.en.md) — The relay enqueues an exact revision for one consumer. The worker selects a live job and receives its reporting token only after a confirmed claim.
- [Following signed trust-state updates](../../conformance/truststatecycle/README.en.md) — The worker retries publication or reads within a time budget. The consumer binds the response to its enrolled stream and checks revision progress.
- [Delivering one signed trust state](../../conformance/truststatedelivery/README.en.md) — The profile pins the HTTPS service, server key and reader credentials. After Open, Fetch follows the selected route and hands the publication to verification.
- [A trust-state publication job](../../conformance/truststatejob/README.en.md) — An outbox event creates a job for an enrolled stream in the same transaction. The worker reads its identifier and revision to prepare publication.
- [Signed publication of a deny event](../../conformance/truststatepublish/README.en.md) — The publisher reads the SecurityOperator event and checks the stream purpose. Its signed publication binds the state to that event for an enrolled reader.
- [Isolated transport-lab design](../../handoff/TRANSPORT-LAB-2026-11-12/README.en.md) — The design assigns VM roles, Tor/I2P routes and observation points. The acceptance plan identifies client, gateway and HTTPS-service evidence.
- [Local scheduler and reader containers](../../scripts/docker-delivery/README.en.md) — Scheduler and worker receive separate profiles and explicit endpoints. One schedules delivery and the other processes the enrolled stream and recipient.
- [Local mTLS and SPKI-pinning laboratory](../../scripts/security/testdata/spki-lab/README.en.md) — The driver chooses a client and server, varies the server key while keeping the name and CA, and collects proxy and HTTPS observations. The NeGNU SHUE client also records pin refusal.

<a id="publication"></a>

## GitOps status

- [How Argo CD reads release health](../../conformance/gitopshealth/README.en.md) — SecureWorkload carries the request generation, observed generation and attestation reference. The health rule compares the object and condition generations before displaying a status.

<a id="retain"></a>

## Deletion and Retain

- [Retain build provenance](../../handoff/retain-2026-11-27/README.en.md) — The inventory links a Git snapshot, module versions, migration files and measured Retain package. Its verification report identifies a specific digest.
- [Two Retain controller replicas](../../k8s/argocd/retain-pair/README.en.md) — Two deployments use separate certificates for the same enrolled object and plan. The controller closes admission and removes its own finalizer.

<a id="layers"></a>

## Architecture and primary records

- [CI observer permissions](../../conformance/ciscope/README.en.md) — A separate role can read the `ci-demo/app` Deployment. The check compares the permitted GET with refusals for actions outside that scope.
- [Chronology of architecture decisions](../coordination/README.en.md) — The early plan records milestones, acceptance criteria and open questions at its date. Each claim can be checked against a protocol and code change.
- [Reconstructing the initial architecture](../../handoff/README-HANDOFF.en.md) — The historical guide connects the surviving CLI snapshot, database reconstruction and GitOps decisions. Its date and revision determine which commands apply.
- [Decision and evidence catalogue](../../handoff/README.en.md) — The catalogue connects a date and question to a decision, report and Git snapshot. It distinguishes design requirements from measured outcomes.

<a id="commands"></a>

## Operator tools

- [Terminal evidence viewer](../../aprime-tui-cicada/README.en.md) — The operator selects a JSONL event. The viewer displays its source, event type and original trust, transport or Retain fields. With no input it opens a demo.
