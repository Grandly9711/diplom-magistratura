# Canonical agent context — pipeline-tool TARGET A′

<details>
<summary>In other languages</summary>

[Русский](AGENT-CONTEXT.ru.md) · **English** · [简体中文](AGENT-CONTEXT.zh-CN.md)

</details>

<a id="canonical-agent-context--pipeline-tool-target-a"></a>

Update 2026-09-29: The owner confirmed that `diplom.zip` is the last surviving code archive; the working 13 Sep PostgreSQL v1 and prior Git history were irretrievably lost. Any older instruction to merge migrations into that v1 is superseded by the current [`AGENT-KICKOFF.md`](../../../../handoff/ARCHIVE.en.md#agent-kickoff.md) (`03-AGENT-KICKOFF.md` in the combined package): fix the reported failing test, finish M0.2, establish a new green Git baseline, and later reconstruct a new SQL base from the surviving 12 Sep snapshot and accepted contracts. Do not claim equivalence to the lost v1.

Product requirement added 2026-09-29: read `ADR-2026-09-29-GITOPS-SCALE.md` before designing the reconstructed SQL schema or Kubernetes adapter. Production A′ must integrate with Argo CD through a versioned custom resource and scale across multiple Controller/worker replicas and independent workloads. A one-worker, one-cluster THESIS run is only a test/deployment profile; it must not hard-code singleton state in domain contracts or database tables. Argo/CRD and HA are TARGET for the product, not implemented by this archive. First finish M0.2 and the green baseline. Production GitOps also needs release authorization bound to revision, digest, principal, exact target, `client_request_id` and transport profile; this extends, but does not retroactively change, the THESIS CLI rule on personal signatures.

Outcome format and terminology decision 2026-09-29: also read `ADR-2026-09-29-ATTESTATION-INTEROP.md` before implementing attestation Go/SQL. External `VerifiedOutcomeAttestation` is in-toto Statement/v1 in a DSSE envelope with a project-controlled versioned predicate, immutable subject, exact expected request/target, and verdict-specific proofs. Persist the exact Statement bytes across KMS retry and sign them using DSSE PAE; a row in the database is not an externally verified signature. Call the independent Kubernetes observer `ObservationWitness` in new Go/API/docs; legacy SQL and diagrams saying `Witness` refer to the same component. The in-toto Witness tool is different. Off-the-shelf ingestion/semantic validation by Archivista or Chainloop is a test goal, not an implemented compatibility guarantee.

Use this file as the first context block for implementation/review agents.

Revision for repository integration: 2026-09-28. This file is a proposed update of the 2026-09-22 archive copy; it does not claim that the repository or runtime has been updated. The supplied 28 Sep SQL tests ran against the 12 Sep snapshot on PostgreSQL 16.13, not against the working 13 Sep v1. Their counts concern database metadata rules, not an actual Ed25519 verifier or the Executor's use-site check.

<a id="objective"></a>

## Objective

Implement and verify a Guard-constrained delivery/recovery workflow for a signed OCI artifact targeting exactly one owned, namespaced Kubernetes Deployment/container under selective network failures.

This is TARGET-A′, not proof of current implementation.

<a id="mandatory-vocabulary"></a>

## Mandatory vocabulary

| Term | Meaning |
|---|---|
| TargetSpec | User-requested exact target; not ownership evidence |
| KubeSession | Sealed base for distinct Observe/MutateOwned/Bootstrap handles bound to one verified cluster identity |
| TargetResolution | AbsentTarget, OwnedTargetSnapshot, Foreign, Ambiguous or Unsupported |
| OwnedTargetSnapshot | Pre-effect fresh read that also matches a prior trusted ResourceBinding |
| BoundTarget | Post-verification domain projection of an active ResourceBinding |
| ActionPlan | Canonical immutable description of one intended action |
| GuardDecision | Stateless PDP result bound to exact digests, epoch and validity interval |
| AuthorizedCommand | Opaque capability created only from an Allow decision |
| Operation | Logical deduplicated request |
| Effect | Canonical intended external side effect linked to one exact immutable ActionPlan |
| EffectAttempt | One physical dispatch of an Effect |
| Receipt | Observed API/reconciliation result; not proof by itself |
| VerificationEvidence | Fresh authoritative proof of desired effect/absence/conflict |
| ArtifactAuthorization | Immutable digest/signature/identity/trust-policy verdict at one trust epoch |

Never use operation_id, idempotency_key and attempt_id interchangeably. Retry keeps the same Effect and Plan. Re-plan creates a new Effect under the same logical Operation.

<a id="fixed-thesis-scope"></a>

## Fixed thesis scope

- one logical owner for the exact target (the product may run multiple Controller replicas);
- one verified Kubernetes cluster identity at a time **per deployment profile**, with separate capability-scoped sessions;
- namespaced apps/v1 Deployment only;
- one exact container;
- plain Kubernetes only;
- artifact pinned by digest;
- create and owned SSA update;
- stable owner marker;
- isolated PostgreSQL authoritative operation store;
- versioned artifact trust, compromise events and monotonic trust epoch;
- a trained Recovery Advisor as a mandatory thesis result, with a rule-based runtime fallback;
- `direct_mtls` and one user-selected second profile, `tor_exit_tls` or `tor_onion_mtls`;
- Guard, persistent budgets and reconciliation.

`i2p_destination_tls` is an interface extensibility demonstration for an I2P-native endpoint, not a production thesis transport. Automatic Delete, Helm, Skaffold, Kompose, multi-cluster runtime, shared ownership, production I2P transport, PQ and anonymous provenance are FUTURE/OUT unless a later accepted ADR says otherwise. The profile is selected by the user and bound to authorization. Advisor cannot select or change it; no transport adapter may silently fall back to another route. User intent is not signed in THESIS (ADR-2026-09-28-outcome-trust, decision 3): the input API authenticates and authorizes the sender and records principal, exact intent revision/digest, transport profile and target scope; signed personal user intent is FUTURE/OUT for the CLI. The later GitOps ADR requires production release authority verification and a safe deletion policy before the Argo CD path can be called production-ready. It supersedes any implication here that Argo CD/CRD or horizontal scale are permanently out of scope.

<a id="dependency-rule"></a>

## Dependency rule

    driving adapters
        → application services
            → pure domain core + consumer-owned ports
                ← driven adapters

Core/application must not directly read environment variables, filesystem, system clock or adapter packages. Time comes from Clock. Dependencies are wired in the composition root.

<a id="safety-critical-protocol"></a>

## Safety-critical protocol

1. Validate and accept exact intent revision.
2. Validate expected store UUID/schema and trusted clock.
3. Capture kubeconfig snapshot; derive cluster identity and open an Observe-only session.
4. Obtain current ArtifactAuthorization: artifact digest, signer identity, signature/transparency evidence, trust-policy version and trust epoch. Any outbound fetch or trust lookup is a separate Guarded Effect with write-ahead attempt and contact-budget reservation before network I/O.
5. Exact pre-read target and load any prior active ResourceBinding from the trusted store.
6. Classify target:
   - Absent → CreatePlan(MustBeAbsent);
   - OwnedTargetSnapshot → UpdatePlan only when fresh cluster/resource/UID/owner/container data
     matches the prior active binding;
   - Foreign/Ambiguous/Unsupported → deny before mutation.
7. Open a separate MutateOwned session for the same verified cluster identity; canonicalize the exact plan and calculate its plan/session/precondition digests.
8. Guard decides using plan, policy, budgets, clock and current state.
9. Atomically persist operation/effect/attempt/decision and reserve budgets.
10. Revalidate executor lease/epoch, trust epoch, decision expiry, clock, capability and cluster identity.
11. Persist a conservative `may_have_been_sent` dispatch marker before external I/O.
12. Execute exactly one authorized effect. Update must carry UID and resourceVersion as
    server-enforced request preconditions; a client-side re-read alone is insufficient.
13. Persist receipt.
14. Perform fresh exact verification.
15. Create/update BoundTarget/ResourceBinding only from matching VerificationEvidence, never from
    a receipt alone.

Create uses Kubernetes Create. AlreadyExists means re-read/re-plan and must never fall through to SSA. Update uses a dedicated field manager, `force=false`, exact mutation scope and UID plus resourceVersion in the conditional server request. The supported Kubernetes versions must pass a conformance test proving stale UID/RV is rejected; otherwise update fails closed.

<a id="effectattempt-rules"></a>

## EffectAttempt rules

- timeout/disconnect after possible dispatch → indeterminate;
- indeterminate allows Controller observation, waiting and deterministic reconciliation of accepted evidence; Reconcile is not an Advisor action;
- current NotFound proves only `currently_absent`, not that no historical effect occurred;
- a retry of the same Effect is forbidden until authoritative protocol evidence proves no effect;
- after `reconciled_absent`, continuation requires a new plan/effect and Guard cycle;
- a permitted same-Effect retry creates a new attempt under the same operation/effect;
- every attempt requires a fresh Guard decision and budget reservation;
- terminal state never transitions back to executing.

Canonical FSM: [09-effect-attempt-state.mmd](../../../../handoff/diagrams/09-effect-attempt-state.mmd).

<a id="capabilities"></a>

## Capabilities

- Observe: read-only Kubernetes access;
- MutateOwned: create/update only exact authorized managed objects;
- Bootstrap: separate explicit use case and RBAC.

Observe must never invoke Bootstrap. A CLI flag without credential/RBAC separation is not a capability boundary. ObserveSession and MutateOwnedSession are distinct credential-bearing handles, even though both must bind to the same cluster identity.

<a id="cluster-identity"></a>

## Cluster identity

Context name is diagnostic only. Bind at least:

- canonical API endpoint digest;
- CA certificate or SPKI digest;
- optional kube-system UID/incarnation signal.

Revalidate before every mutating phase. First enrollment is explicit; mutation may not silently trust the first cluster it sees.

<a id="store-guarantees"></a>

## Store guarantees

- expected store UUID is supplied externally;
- PostgreSQL is isolated in a management security zone with no public endpoint;
- mTLS with `verify-full`, exact `pg_hba.conf` rules and short-lived certificate-mapped principals;
- runtime role is not owner/superuser and has no DDL, DELETE or TRUNCATE rights;
- store UUID/schema/canonicalization version are checked fail closed;
- contested rows use `SELECT ... FOR UPDATE`, version CAS and partial unique indexes;
- writer coordination uses a PostgreSQL lease/epoch, but protects only the accessible store;
- private keys, passwords and Kubernetes credentials are never stored in the database;
- data volume, WAL and backups are encrypted; audit chain is exported to an independent WORM sink;
- `dispatch_status=may_have_been_sent` is committed before I/O and intentionally over-approximates whether the request reached the network;
- do not claim exactly-once effects or Kubernetes API fencing.

Reference DDL: [operation-store-target.postgresql.sql](../../../../handoff/schema/operation-store-target.postgresql.sql). Security profile: [POSTGRES-SECURITY.md](../../../../handoff/POSTGRES-SECURITY.en.md).

<a id="key-compromise"></a>

## Key compromise

- suspected and confirmed compromise both fail closed for new deploys;
- each trust change increments the monotonic trust epoch;
- stale GuardDecision/AuthorizedCommand is rejected by PEP before dispatch;
- affected active bindings are quarantined and revalidated by signer/artifact authorization;
- rollback is a new guarded plan and requires an independently authorized known-good digest;
- trust restoration requires independent/threshold approval;
- a signature made with a copied private key cannot identify whether the owner or attacker signed it.

Canonical protocol: [CRYPTOGRAPHY-KEY-COMPROMISE.md](../../../../handoff/CRYPTOGRAPHY-KEY-COMPROMISE.en.md).

<a id="recovery-planning"></a>

## Recovery planning

RecoveryPolicy is a Strategy that proposes an action. It never executes an action. Guard is called for candidate masking and again for the exact chosen plan. Executor accepts only AuthorizedCommand.

Transport performs one attempt. Automatic retry, route switch and bootstrap inside an adapter or Decorator are forbidden because they consume budgets and create observable effects.

The trained ML Advisor and its H2 experiment are mandatory thesis deliverables. The runtime remains safe without Advisor: on `ABSTAIN`, error or unavailability, deterministic RulesPolicy chooses from the same Guard-masked candidate set and the exact choice passes Guard again. Advisor is an unprivileged separate process without Kubernetes credentials or a DB role. Its action space contains only `ObserveAfter(delta, observationProfile)` and `ABSTAIN`; `ESCALATE` and `ABORT` belong to deterministic Controller policy. Reconcile, retry, re-plan, mutation and route selection are not Advisor actions. Record every candidate, Guard mask, full post-mask behavior-policy distribution, finalized candidate-set digest, chosen action, seed/RNG, schema/policy/model versions, fallback reason and observed outcome. IPS/DR claims additionally require exploration or other overlap; deterministic 0/1 probabilities do not create counterfactual support.

Controller, Executor, Witness and Advisor are separate processes. The credential-bearing Controller, Executor and Witness have distinct credentials; Advisor has none. Witness has its own signing key, read-only Kubernetes credential and `pipeline_witness` DB role restricted to `pipeline_api.submit_evidence`; it attests an observation, not causality. Executor must not create GuardDecision, ArtifactAuthorization or its own VerificationEvidence. Reconciler classifies accepted evidence; Witness does not set terminal state.

<a id="witness-signature-assurance-accepted-target-not-yet-runtime"></a>

## Witness signature assurance: accepted target, not yet runtime

- Public Witness keys come from a signed trust bundle anchored outside PostgreSQL (configuration or KMS); the DB stores its pinned digest and a mirror of key IDs/status, not the root of trust.
- Witness submits a challenge-bound signed observation. Successful `submit_evidence` is a DB admission of metadata and nonce; **it is not Ed25519 verification**.
- Controller verifies exact canonical signed bytes against the pinned bundle and records the result through `pipeline_api.record_evidence_signature_check`. The DB allows an active ResourceBinding only when a matching current `valid` record exists; target DDL v2 `finalize_attempt(attempt_id, proof_ref)` must apply that gate for Witness-based verdicts (`succeeded`, observed `reconciled_absent`); other terminal verdicts use the typed proofs listed below, never a caller-supplied state. `proof_ref` identifies an immutable typed proof; for Witness-based verdicts it resolves to `verification_id`, while protocol refusals and pre-dispatch decisions use their own proof records. This is a TARGET DDL v2 API, not current SQL.
- Executor PEP independently verifies the signature and current key status/epoch against its externally pinned bundle before every mutation that relies on a ResourceBinding. Mismatch refuses dispatch and produces a security incident. This independent use-site check is required even if a Controller DB credential can forge a `valid` row.
- Witness key revocation (`pipeline_security.revoke_witness_key`, SecurityOperator only) atomically quarantines active bindings whose evidence was signed by that key. Planned bundle rotation (`rotate_witness_trust_bundle`) invalidates old checks without quarantine; affected bindings appear in `pipeline_api.bindings_pending_signature_reverification` and PEP must not mutate through them until Controller records a new `valid` check under the current bundle.
- `unverifiable` is retryable; `valid`/`invalid` are final per bundle; `invalid` is final forever.
- A `SUCCEEDED` row in the DB is never a trusted result by itself. The externally trusted artifact is `VerifiedOutcomeAttestation` (not `ExecutionReceipt`, which only records an API response): Controller rebuilds the outcome from a verdict-specific proof and re-verifies the Witness signature when that proof is Witness evidence. It signs canonical bytes with a KMS key of TrustDomain `outcome_attestation`. It binds principal, intent revision/digest, transport profile, CI `client_request_id` (or the expected Operation ID), Operation/Effect/Attempt, plan and artifact digests, cluster/resource identity, desired state, proof kind + reference, attestation trust epoch and verdict. Witness-based outcomes additionally bind the evidence digest + signature + key id, Witness bundle digest, DB `received_at`/challenge expiry. CI and auditor verify the attestation signature, the expected CI request identity, and the proof; they verify the Witness signature only when Witness evidence is the proof. One stored attestation per Attempt; a retry returns that exact attestation if its canonical-content digest matches. The attestation policy is verdict-specific: success and observed current absence require valid Witness evidence; a definitive pre-effect rejection or a Guard denial uses its own auditable proof; `attention_required` attests escalation only and cannot claim absence of an effect. A blanket `evidence_signature_valid` gate for all terminal outcomes would reject legitimate refusal and escalation paths.
- Boundary: theft of only the Controller DB credential must not yield a trusted attestation or pass the Executor PEP. Full Controller compromise including `kms:Sign` is out of scope.
- Authorizer is a logical component inside `pipeline_controller` in THESIS; interfaces must allow moving it to a separate process later. Co-location gives no boundary against full Controller capture.
- An IndependentAuditor verifies the canonical bytes and signature offline. Witness, Controller, Executor and auditor share golden test vectors for canonicalization.

The 22 Sep migration and revision 2 of the 28 Sep migration pass 11/11 and 22/22 under `run-all-strict.sh`, plus three targeted mutants, on PostgreSQL 16.13 against the **12 Sep snapshot**; they have not been merged or run against the working 13 Sep v1. No Go implementation of the external trust bundle, cryptographic verification or Executor PEP recheck was supplied. Invariant I31 is accepted (ADR-2026-09-28-outcome-trust): only evidence with a valid signature at the point of use may establish an active binding, finalize an attempt as `succeeded` or authorize subsequent mutation through that binding. Other terminal states use verdict-specific proofs. I25–I27 remain unassigned.

<a id="required-invariants"></a>

## Required invariants

Apply I01–I24 and I28–I31 from [README.md](../../../../handoff/README.en.md). Numbers I25–I27 are intentionally unused and must not be reassigned. I23 and I24 are designed but not yet enforced by DDL — see README §4. The verdict-specific `finalize_attempt(attempt_id, proof_ref)` contract is likewise TARGET. For every code change, identify:

- affected invariant IDs;
- ports used;
- state transitions added/changed;
- transaction boundary;
- unit/fake/lab evidence;
- whether the change is TARGET-A′ or FUTURE/OUT.

<a id="expected-response-format-for-an-implementation-agent"></a>

## Expected response format for an implementation agent

    Scope:
    Invariants:
    Current evidence:
    Proposed change:
    Ports/interfaces:
    State transitions:
    Persistence transaction:
    Tests:
    Remaining limitations:

Do not infer that old Proposed ADR text is implemented. Inspect code/tests before reporting AS-IS.

[Source document](../../../../handoff/AGENT-CONTEXT.md)
