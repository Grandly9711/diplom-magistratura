# Pipe-tool A′ - Consistent Architectural Report

<details>
<summary>In other languages</summary>

[Русский](ARCHITECTURE-REPORT.md) · **English** · [简体中文](ARCHITECTURE-REPORT.zh-CN.md)

</details>

<a id="pipeline-tool-a--согласованный-архитектурный-отчёт"></a>

Consolidated version: 28 September 2026 (Witness signature check add-on)<br>
Format: one Markdown file for Obsidian with built-in Mermaid diagrams 01 – 24<br>
Status: **synchronization** target model. The owner’s decisions in § 12 have been adopted; the implementation and operation issues listed there still need to be checked before running-time guarantees are announced.

**Supplement 29.09.2026 on the product:** `ADR-2026-09-29-GITOPS-SCALE.md` changes the status of Argo CD /CRD and horizontal zoom to **mandatory purpose of the product after the diploma**. This historical report and its 24 charts remain a model, not a proof of implementation. A single-node THESIS profile should not be converted into a singleton circuit invariant. § 10 below contains an outdated clause on merging with v1 from 13.09: it is irretrievably lost; the current order is given in [`AGENT-KICKOFF.md`](ARCHIVE.en.md#agent-kickoff.md).

The **Supplement 29.09.2026 on certification:** `ADR-2026-09-29-ATTESTATION-INTEROP.md` takes the in-tototo Statement/v1 + DSSE as the external `VerifiedOutcomeAttestation` format and the name `ObservationWitness`. In built-in historical Mermaid diagrams, `Witness` stands for our independent Kubernetes observer rather than the in-tototo instrument of the same name; they have not been mechanically renamed. The format does not automatically support arbitrary predicate in third-party products. The signed commit and Argo tracking tag are not a substitute for release authorization verification.

> [!important] How to read statuses
> `[П]` – the statement is verified by reading the attached file, but not by running the code. `[В]` – the output from documents, not separately verified; `[О]` - estimate. `TARGET` describes the requirement, `AS-IS` is only the confirmed state of the artifacts, and `FUTURE/OUT` is outside the diploma profile. The diagram, SQL file and the written test do not prove runtime warranty.

<a id="1-источники-и-пределы-синхронизации"></a>

## 1. Sources and Limits of Synchronization

`FINAL-ARCHITECTURE-REPORT-OBSIDIAN(1).md` (13.09), the `architecture-model-2026-09-22(1).zip` archive (`README.md`, `AGENT-CONTEXT.md`, `ALL-DIAGRAMS.md`, Mermaid-sources), `DELTA-BRIEF-FOR-SECOND-AGENT.md`, `AGENT-ONBOARDING-PROMPT.md` and the `witness-signature-check-2026-09-28(2).zip` archive with SQL, tests and a short run log are compared. v1 from 13.09 and Go source are not provided. This report distinguishes the requirements from execution on the old SQL-snapshot and from untested Go-implementation.

For diagrams 01 – 21 and 24, the archive source is used. The 22 and 23 schemas are taken from the 13.09 report, where they had the status of **FUTURE/OUT**, as there are no sources in the archive; the 29.09 solution translated their content into PRODUCT TARGET. The semantic edits made during the assembly and all unresolved issues are listed below; the embedded diagrams are an edition of this report, not a byte copy of the archive.

<a id="2-резюме-и-границы-тезиса"></a>

## 2. Summary and Boundaries of the Thesis

The purpose of A′ is to safely deliver the signed OCI artifact over digest to one precisely defined namespaced Kubernetes Deployment /container during selective network failures, loss of response and restart of components. Once the request has been submitted, timeout will not say whether Kubernetes has applied the change. The system must maintain uncertainty, receive independent observation, and then decide whether the result is confirmed or whether a new plan is needed. It does not promise exactly-once effect, causal proof of authorship of the change and fencing Kubernetes API.

The architecture follows Ports and Adapters with MAPE-K cycle. Guard is pure PDP and Executor is PEP. PostgreSQL stores authoritative operation state, budgets, epochs and evidence links. Large tracks and models can be brought to content-addressed storage with digest and a link to the database. Target action protocol:

```text
TargetSpec → KubeSession → TargetResolution → ActionPlan
  → GuardDecision → AuthorizedCommand → ExecutionReceipt
  → ObservationRequest → VerificationEvidence → Reconciler → BoundTarget

Operation → Effect(immutable ActionPlan) → EffectAttempt → Receipt / Evidence
```

<a id="гипотезы-и-заявка-на-новизну"></a>

### Hypotheses and novelty claims

- **H1, safety:** retains ownership, exact-target authorization, and blind redispatch prohibition in case of network and process failures, even if Advisor offers arbitrary action. Formal validation of the target property of `NoBlindRedispatch` must include a mutant model for which TLC finds a counterexample.
- **H2, the usefulness of learning:**’s trained time selection policy and allowable surveillance profile boosts `verified_desired_state_by_H` in the overall contact budget compared primarily to `TunedRulesPolicy`. A negative result is also acceptable if the experiment is correct.
- The possible scientific application relates to **combination** independent evidence of the condition, explicit epistemic classification of external effect, verifiable prohibition of blind retry and limited timing of observation by the model. It requires a systematic search for publications and patents; the existence of separate mechanisms does not prove novelty.
- In the transmitted onboarding Kapsel named the closest analogue: `UNKNOWN`, ban blind retry and signed receipt are not new in themselves. Do not consider a separate novelty GitOps, SSA, image signatures, Tor/I2P, PostgreSQL, role separation or application of AI in Kubernetes. Comparison with Kapsel is a statement of the context document, not an independent audit of its code.

Trained Advisor and experiment H2 are mandatory **diploma**. In a working system, Advisor is not a mandatory security dependency: in case of `ABSTAIN`, an error or absence of a model, the deterministic `RulesPolicy` acts.

<a id="3-что-создано-и-что-ещё-не-доказано"></a>

## 3. What is created and what has not yet been proven

| Level. | Observable state |
|---|---|
| `[П]` Artifacts | In the 22 archive of individual Mermaid source (01 – 21, 24), core DDL, role bootstrap, research extension, Witness migration and SQL-test. The 13.09 report contains 22/23 schemas and five later textual refinements. |
| `[В]` Old SQL - run | The 13.09 report describes the successful run of DDL v1 core, role bootstrap and research extension on PostgreSQL 18.6 with owner identity-sequence fix. There is no computer-readable log in the files provided; it is **reported**, not a re-verified fact. |
| `[П]` Witness migrations | The 28.09 archive contains the log: PostgreSQL 16.13, migrations 22.09 and 28.09 applied to **snapshot 12.09**, revision 2 migration 28.09 ran strict `run-all-strict.sh` (no error suppression, full log): 11/11 and 22/22; three mutants (no binding-gate, no quarantine at revocation key, no finality `invalid`) killed by the expected checks. v1 from 13.09 has not been tested. Ed25519 and Executor PEP are not tested in SQL. The previous `run-all.sh` with `\|\| true` has been removed from the kit. |
| `[П]` I23/I24 | `README.md` is marked as designed but not implemented in DDL. Caller in v1 can still transmit the terminal state; target `finalize_attempt(attempt_id, proof_ref)` and scope-keyed lease refer to the next migration. |
| `[П]` Not implemented in attached files | TLA +-model and its mutant, laboratory confirmation of conditional SSA, cryptographic verification of Ed25519 in Go, independent verification of Executor PEP executable by Witness /Advisor, material tracks and golden episode, original Go services and runtime verification of Tor. SQL tests check records and rights, but not signatures on bytes. |

The PostgreSQL 18.6 is the **described** version of the v1 run, not the minimum platform requirement. The indication of “15+” in the old schemes meant a claimed compatibility, which is not confirmed by testing all versions. The diagram below says, "PostgreSQL - v1 reported run: 18.6."

<a id="4-дипломный-профиль-возможности-и-доверие"></a>

## 4. Diploma Profile, Opportunities and Trust

THESIS: one ControlDomain, one verified cluster identity, one LogicalWorkload/Placement, one CoordinationScope and one active mutation writer; only one namespaced Deployment with one predefined container; pin image by digest; Kubernetes Create for missing object and owned conditional SSA update. Delete, adoption, arbitrary Kubernetes resource and hidden route fallback are not included in the profile. Kubelet receives the image in its own network way: the Controller path to Registry does not by itself confirm the success of pull on the node.

| Process | Authority and prohibition | The evidentiary boundary |
|---|---|---|
| Controller | Intent, Guard, plan, challenge, Reconciler and terminalization; reading Kubernetes, separate DB role | Do not issue a certificate instead of Witness; the signature is checked until the final decision is made. |
| Executor | Gets only `AuthorizedCommand`, a separate MutateOwned credential and a role for marker/receipt | Does not create authorization/GuardDecision resolution and does not show its result (I28) |
| Witness | Separate process, key, read-only Kubernetes credential, role of `pipeline_witness` with `submit_evidence` rights | Signs **observation** states; does not prove the causality of the change and does not select `SUCCEEDED` |
| Advisor | Isolated process, only cleared features and masked candidates; no DB/Kubernetes credentials | His arbitrary conduct must not violate safety (I30). |

OCI Signature Verification and `ArtifactAuthorization` release logically belong to a controlled authorization path prior to issuing a command, not an Executor. **Authorizer – Logical component of Controller** (ADR-2026-09-28-outcome-trust, solution 4); the removal to a separate process is FUTURE, interfaces should allow this. Such placement does not protect against the total capture of Controller. If processes are hosted on a single node, different credentials do not form an independent boundary against compromise of the entire node.

The independent `ObserveSession`, `MutateOwnedSession`, and `Bootstrap` have different credentials/RBAC s but are tied to one verified cluster identity. The name kubeconfig context is a diagnostic attribute, not a proof of identity. An existing object cannot be adopted by one owner annotation. The original `ResourceBinding` appears as **Create your own and post-effect evidence.**; Update requires the former binding, fresh UID/RV/owner/container match, server-enforced precondition, dedicated field manager, and `force=false`. `AlreadyExists` leads to re-reading and a new plan, not SSA-upsert.

<a id="транспорт"></a>

### Transportation

The final introductory context requires `direct_mtls` and one of `tor_exit_tls`/`tor_onion_mtls` for the graduate profile. `i2p_destination_tls` is only a port extensibility demonstration for I2P-native endpoint. The profile is set by the user in permission for a specific action; The Advisor does not select it, the adapter does not change the route and does not make hidden retry. **Signature of User Intent - FUTURE/OUT** (3 ADR solution): Input API authenticates and authorizes the sender and records principal, accurate revision and digest intent, transport profile and target area. The Tor profile itself does not change the source or path of the kubelet image.

<a id="5-эффект-неопределённость-и-свидетельство"></a>

## 5. Effect, Uncertainty and Evidence

`Operation` is a deduplication logic query. `Effect` is one intentional external action associated with immutable `ActionPlan`. `EffectAttempt` is a physical attempt at sending. `operation_id`, `idempotency_key` and `attempt_id` are not interchangeable. Retry of the same Effect is only possible after sufficient protocol `NO_EFFECT`; re-plan creates a new Effect within Operation.

The first transaction saves the plan, the Guard solution, the attempt and the budget reservation. Before I/O in a separate transaction, Executor rechecks lease/epoch, trust epoch, time, capability, cluster identity and preconditions, then fixes conservative `may_have_been_sent`. Only after the commit is one external attempt made. The Crash between the marker and the actual sending remains uncertain. DB and Kubernetes do not form a common transaction.

`ExecutionReceipt` indicates the response received by Executor, but does not prove the final state. Controller outputs `ObservationRequest` with nonce and server `expires_at`, Witness with its read-only credential performs an accurate reading and sends the signed observation to the database. `received_at` delivers OBD; `witness_observed_at` is informative. The receiving procedure checks the role, key status, nonce, window, connection to attempt/target and digest of the object. **PostgreSQL does not check for Ed25519 in the migrations provided.** Controller must check the canonical signed bytes on an off-DB fixed trust bundle and call `pipeline_api.record_evidence_signature_check`. The migration of 28.09 does not make binding active without the corresponding entry of `valid`; the target `finalize_attempt(attempt_id, proof_ref)` is obliged to apply the same predicate for Witness evidence-based outcomes (`succeeded`, observed by `reconciled_absent`); for `failed_no_effect`, `denied`, `cancelled` and `attention_required` it checks for a typed base that can exist without Witness verification (ADR, refinement 5). A separate Executor PEP must re-check the signature and key status at the binding mutation point. There are no Go audits in the archive; the auditor performs an independent check offline.

Since nonce is consumed when receiving evidence before cryptographic verification of Controller, a fake response may require a new challenge and exhaust the observation budget. This is a separate risk of availability. The `valid` record is a Controller statement, not a cryptographic database verification; a stolen Controller account combined with a fake evidence can create a false terminal/binding state if there are no independent use-site checks. Executor PEP must refuse **dispatch**, even if the `valid` string is false. 2 revision of 28.09 migration: `pipeline_security.revoke_witness_key` atomically transfers dependent `active` bindings to quarantine and writes the event; planned `rotate_witness_trust_bundle` quarantine does not cause - old checks lose their power, bindings fall into the `bindings_pending_signature_reverification` queue, before rechecking Executor PEP mutations on them do not perform. `unverifiable` is no longer complete. `invalid` is finished forever. [P] only on snapshot 12.09.

Three axes `VerificationEvidence`:

| Axis | Possible values | Question |
|---|---|---|
| `desired_state_status` | verified / not_verified / conflict / unavailable | Is the desired predicate fulfilled now? |
| `effect_history_status` | observed / no_effect_proven / unknown | What do we know about the history of Effect? |
| `resource_presence` | present / absent / unknown / not_applicable | Is there a resource now? |

The current `NotFound` proves only `CURRENTLY_ABSENT`: the object could have been created and then removed. It does not allow you to repeat the previous Effect. `NO_EFFECT_PROVEN` requires evidence specific to the effect (e.g., local cancellation of **before** dispatch or documented final error API); an exhaustive table of evidence sources has not yet been agreed upon. Reconciler classifies **accepted** evidence. The target `finalize_attempt(attempt_id, proof_ref)` itself deduces the terminal state from an immutable typed base. For Witness, `proof_ref` indicates `verification_id`; the final protocol proof or failure before dispatch has a different base type. Caller doesn't pass `succeeded` as an argument. While DDL v2 is not implemented, I23 is only TARGET.

<a id="6-криптография-postgresql-и-восстановление"></a>

## 6. Cryptography, PostgreSQL and Recovery

The OCI artifact is given by `repository@digest`. Signature, signer identity, policy version, deadline, trust epoch and policy-required attestations are checked. If a signatory is suspected of being compromised, new deploys are blocked, the corresponding TrustDomain epoch is raised, the old epoch solutions not yet sent are rejected by PEP, active bindings are placed in quarantine. rollback requires a separate resolution of the known digest. The signature after the private key leak does not distinguish the owner from the attacker.

PostgreSQL is a separate authoritative boundary: `store_uuid`, procedural API, limited roles, mTLS /private endpoint, locks and CAS. The target model does not give the lease as Kubernetes fencing. Runtime Roles Should Not Be Getted DDL/DELETE/TRUNCATE. revision 2 SQL Witness Migration provides grants Witness-contour; rights to other tables and compatibility with the working v1 I still need to check and check. One role announcement on the scheme is not enough.

After PITR, Kubernetes does not roll back. `continuity anchor` is an independent anchor of external history that is verified when reconstructed; it is **not Witness** observing Kubernetes. The new `ContinuityEpoch`, a ban on mutation before re-checking the target and quarantine disputed bindings, are provided. Independent WORM export and working PITR - TARGET, not confirmed by runtime in the materials provided.

<a id="7-advisor-и-исследовательские-данные"></a>

## 7. Advisor and research data

Advisor selects only `ObserveAfter(Δ, observationProfile)` from the formed and pre-call camouflaged set model; let's say `ABSTAIN` with a cause record and fallback on `RulesPolicy`. `Wait` is contained in Δ. `Reconcile` is the deterministic classification of evidence. `ESCALATE` and `ABORT` are Controller deterministic policy solutions. Replan, retry, mutation and transport profile selection are not model actions. Δ is selected by pilot quantiles rather than arbitrary brute force. Authorization of the exact decision is repeated after selection.

The main label is `y_goal`, which is associated with the final metric:

```text
Q_H(s, a; π_ref) =
  P(verified_desired_state_by_H = 1 |
    начальное состояние s, сначала выбран a,
    затем действует фиксированная политика π_ref)
```

`π_ref`, feature schema, horizon H, simulator, trace set, censoring rules and tag version are all fixed in `DatasetManifest`. `y_informative` is an auxiliary characteristic of observation. The method trains single-step deviation with continuation by `π_ref`; greedy repeated application does not guarantee global optimality and should be tested separately in a closed-loop experiment.

Prior to data accumulation, a `record_planner_decision` is needed, which stores a complete ordered set of candidates, a mask and causes, a full probability distribution, an identifier of the selected action or ABSTAIN, a digest set, a model artifact, a lineage, and an outcome. A materialized bounce path allows paired comparison of policies with state branching; one common seed does not guarantee the same flux of random events after different decisions. **Golden episode** must be fully recovered from the journal before dataset v0 is collected.

Baselines: `FixedRulesPolicy`, `RandomPolicy`, `TunedRulesPolicy`, `LearnedRecoveryPolicy`, `LearnedRecoveryPolicy + Abstain`. The main pre-recorded comparison is Learned vs. TunedRules on one budget and H. A statistically indistinguishable result does not mean “without manual adjustment”; such a conclusion is possible only by checking the A→B transfer separately without reconfiguring it to B. Unit of Independence - episode/track; sample and power are specified by pilot. For simulator, fidelity gate and allowable deviation from laboratory measurements are pre-recorded; full counterfactual ranking on a conventional holdout is not directly observed.

<a id="8-инварианты-и-доказательства"></a>

## 8. Invariants and evidence

| ID | Invariant |
|---|---|
| I01 | The mutation only affects the exact namespaced Deployment /container. |
| I02 | Foreign or Ambiguous Target is not changed. |
| I03 | Ownership tested to binding effect and fresh snapshot |
| I04 | Create race/AlreadyExists is not an update. |
| I05 | Update linked to UID/resourceVersion and owner ID server precondition |
| I06 | The name kubeconfig context is not considered a cluster identity. |
| I07 | Cluster identity is re-tested before each mutation phase. |
| I08 | Observe, MutateOwned and Bootstrap are separated by capability and credentials |
| I09 | The artifact is accepted only according to digest and current ArtifactAuthorization. |
| I10 | GuardDecision is linked to plan/policy/session/target digests precision and term |
| I11 | Executor only accepts AuthorizedCommand |
| I12 | Each external effect is reserved and logged up to I/O. |
| I13 | `operation_id` and `idempotency_key` are not mixed. |
| I14 | Unknown outcome does not allow blind retry |
| I15 | Budgets/cooldowns survives restart and is atomically reserved |
| I16 | Empty or substituted store is not considered the first launch. |
| I17 | Single writer not declared exactly-once or Kubernetes fencing |
| I18 | Receipt does not produce BoundTarget without fresh evidence |
| I19 | Each Kubernetes Effect is associated with an accurate immutable Plan. |
| I20 | Pre-effect resolution and post-effect binding are not mixed. |
| I21 | Signer Compromise Revokes Unsubmitted Authorization of Old Epoch |
| I22 | Affected workload is not automatically deleted after compromise |
| I23 | Caller does not declare evidence-dependent terminal outcome |
| I24 | Reassignment scope does not give the same right to mutate the old and new scope |
| I25–I27 | Numbers deliberately not assigned |
| I28 | The Contractor does not authorize or testify to his Effect |
| I29 | Freshness is determined by the challenge window and server `received_at`, not the Witness clock. |
| I30 | Safety does not depend on Advisor behavior. |

**I31 (adopted, ADR-2026-09-28-outcome-trust):** creation of active binding and completion of an attempt as `succeeded` require a valid signature of Witness over the evidence of the same attempt and goal; subsequent binding mutation requires re-checking its evidence against the actual fixed bundle. With revocation, the binding key is placed in quarantine, with a planned change, the bundle remains recorded, but is unsuitable for mutation until rechecked. Other terminal outcomes require proof of their type. The database confirms the presence of a record of signature verification Witness and its connections, but does not calculate Ed25519.

All of these invariants are TARGET requirements, not simultaneously verified warranties. **I23** requires DDL v2 (`finalize_attempt(attempt_id, proof_ref)` with typed proof) **I24** requires scope-keyed lease and a reassignment protocol. I25 – I27 remain empty. The I28/I29 and SQL migrations of I31 are only tested on snapshot SQL from 12.09. I30 requires a model and adversarial tests. The laboratory conditional SSA is required for I05, and the SQL run alone does not prove end-to-end.

`NoBlindRedispatch` in TLA+ prohibits the re-sending of the same Effect to sufficient protocol `NO_EFFECT` under arbitrary Advisor behavior. TLC must confirm the model invariant and find a counterexample on a specially weakened mutant model. Model, tests and traceability to DDL/Go are different kinds of evidence; zero observed disturbances in an experience is not formal proof of all implementations.

<a id="9-расширение-без-расширения-дипломного-объёма"></a>

## 9. Expansion without expansion of the diploma volume

For a single-cluster **THESIS - test profile**, the ControlDomain/Placement/CoordinationScope/worker cardinals can equal 1; circuitry and ports allow independent domains and versions of EffectProtocol from the outset. The target product includes a `SecureWorkload` CRD versioned as the Argo CD input, one A′ writer for its Deployment owned, and the Controller /worker horizontal scope scaling with the /CAS era and UNKNOWN recovery after failure. CRD, Argo Vertical and HA – **PRODUCT TARGET, not yet implemented**; diploma vertical and production gate are separated into ADR from 29.09. Flux, multi-cluster runtime, shared tenancy/RLS, Helm, adoption, industrial WORM and I2P production transport require separate decisions and inspections. The 22/23 schemas below reflect a forward-looking structure rather than a pre-built runtime.

<a id="10-порядок-работы-и-критерии-готовности"></a>

## 10. Working arrangements and preparedness criteria

1. In parallel to the code, conduct a systematic search of literature and patents with a protocol of queries and criteria; check the proximity of Kapsel.
2. After the M0.2 and the new Git baseline **create a new basic scheme** of the surviving snapshot 12.09 and contracts; the former working v1 from 13.09 is not. Prior to fixing the scheme, take into account scope keys, epoch/CAS and the `SecureWorkload` boundary from ADR from 29.09, then adapt the Witness 22/28.09, grants, `advance_dispatch`/`finalize_attempt(attempt_id, proof_ref)` migrations. Separately check `statement_timestamp()` against ClockPort.
3. Run **strict** a new full suite of conformance + Witness tests on a one-time PostgreSQL full log. The 22.09 archive test has already added an expired challenge, but the run was on the old snapshot. A `grep ... || true` script is not a sufficient gateway for migration.
4. Implement /Ed25519 canonization processes and common library with golden vectors. Controller records check, Executor independently checks signature, key, epoch and bundle before mutation. Inject the false string `valid` and prove failure before sending. SQL - part of quarantine at revocation and rechecking during rotation is done (2 revision), you need a transfer to v1 and e2e test together with PEP.
5. Write down a complete solution log, restore the golden episode, assemble TLA+ model and mutant. Conduct a conditional SSA laboratory test on supported versions of Kubernetes.
6. Make minimal direct and Tor profiles with explicit choices, measure pilot delays and budgets; only then fix H, Δ, dataset and check H2.

Protecting architecture like **target-model** and trusted runtime are different milestones. Before transferring the text to the code agent, it is necessary to eliminate not only the old contradictions, but also the questions of § 12 below.

<a id="11-что-изменено-относительно-отчёта-13-сентября"></a>

## 11. What has been changed regarding the report 13 September

| Place. | Amendment to this wording |
|---|---|
| The Evidence Boundary | Executor no longer calls for its own verification; Witness signs a separate observation. Reconciler classifies. In the 05 scheme, evidence is transferred to Witness. |
| Advisor | Only ObserveAfter/ABSTAIN; ESCALATE/ABORT is given to the Controller rules; route is not a candidate. In the 08 scheme, this is expressed separately. |
| Runtime | Four processes and different credentials; Witness is shown in its logic zone in the 11 diagram. Advisor is a mandatory diploma result, but an optional runtime-dependence. |
| Data and invariants | I28 – I30 and the 24 scheme are added. I25 – I27 is empty, I23/I24 is marked as not implemented in DDL. |
| Study | The main comparison of Learned/TunedRules, the Learned+Abstain variant, the one-step limitation of Q_H; the "no-tuning" statement removed without A→B. |
| Old unique refinements | Retained are the PG 18.6 reported run of v1 with a log clause, initial ownership after own Create, `y_goal`, formula Q_H, one-step limitation and I23/I24 on the 15 scheme. |
| Terms | `WORM witness` was renamed to `continuity anchor`. PostgreSQL 18.6 is listed as a version of the reported test, not as a test of the entire 15+ range. |
| signature verification | The 28.09 migration adds a `evidence_signature_checks` record and a binding gate. The profile selected later also requires non-DB keys and independent rechecking of Executor PEP; this is for now TARGET without a Go code. |

<a id="12-решения-владельца-и-оставшиеся-расхождения"></a>

## 12. Owner's decisions and remaining discrepancies

Adopted 28.09 (`ADR-2026-09-28-outcome-trust.md`):

1. **I31.** Active Binding and `SUCCEEDED` require a verified Witness signature. Each subsequent binding mutation requires retesting against the current bundle. Scheduled rotation blocks mutations by binding before rechecking, the revocation key sends it to quarantine.
2. **`VerifiedOutcomeAttestation`.** External Trusted Result: A KMS signed certification. To succeed, Controller re-checks the signature of Witness and the sufficiency of evidence. `ExecutionReceipt` is only the answer to API, and the `SUCCEEDED` string in the database itself is not a trusted result. CI compares signed `client_request_id` or pre-received `operation_id` with expected: one principal and digest intentions do not distinguish between the same queries. For other terminal verdicts, the attestation indicates the type of evidence concerned. `attention_required` only confirms the escalation, with no effect. The `evidence_signature_valid` requirement applies to Witness-dependent outcomes, not unconditionally to all failures.
3. **Signature of User Intent - FUTURE/OUT.** Authentication, Authorization and Principal Recording, revision and digest are required.
4. **Authorizer is a component of Controller.**

Guarantee Boundary: Theft of only a DB Controller account prevents the issuance of trusted certification and does not pass Executor PEP. Full capture of Controller along with `kms:Sign` remains outside the threat model.

Remains open:

- **Status of canonical files.** Archives `README`, `ALL-DIAGRAMS` and diagrams need to be synchronized with this report and ADR.
- **Operation report:**
  - the path of the image to the kubelet;
  - Safe `DeploymentSpec` policy;
  - Proof of `NO_EFFECT` for each EffectProtocol
  - human activity after `ATTENTION_REQUIRED`;
  - Cancel before and after dispatch;
  - conditional SSA on a real API server
  - The ratio of ClockPort and the time of the database;
  - retention and PITR.
- **The expense challenge.** Fake filing burns nonce and wastes your contact budget. This is a risk of accessibility, not security.
- **Implementation and testing:**
  - Go - signature verification and general canonization
  - Executor PEP;
  - Issue of attestation and table `outcome_attestations` with verification of evidence by type of verdict;
  - merging SQL with working v1.

<a id="13-маршрут-защиты-и-атлас"></a>

## 13. Protection route and atlas

Main route: **20 → 21 → 03 → 04 → 06 → 14 → 24 → 09 → 18 → 13 → 15**. On the defense, distinguish separately between TARGET, running the old SQL - snapshot without checking the lost v1 and missing runtime/formal certificates. The 24 diagrams are embedded below; the 22/23 diagrams are the product target according to ADR from 29.09, not the implemented scaling.


<a id="диаграмма-01--контекст-и-границы-доверия"></a>

### Diagram 01 - Context and trust boundary

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"15px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart TB
  subgraph actors["Actors"]
    direction LR
    operator["Operator/Researcher <br/> intent · policy · status"]:::actor
    ci["CI / Jenkins <br/> the same application use cases"]:::actor
    reviewer["Educator/Reviewer <br/> Read Evidence Export"]:::actor
    gitops["Argo CD / Flux<br/>driving adapter: desired state"]:::actor
    secop["SecurityOperator <br/> Declares Compromise, Launches quarantine"]:::actor
    auditor["IndependentAuditor <br/> read-only Test evidence bundle"]:::actor
  end

  subgraph trusted["TRUST BOUNDARY A — controller runtime"]
    direction LR
    system["pipeline-tool A′<br/>Guarded delivery & recovery"]:::system
    credentials["Credential Provider<br/>separate Observe / Mutate / Bootstrap handles"]:::external
    credentials --> system
  end
  subgraph advisorBoundary["UNTRUSTED is a separate Advisor process."]
    advisor["Learned Advisor <br/> diploma result, runtime fallback <br/> no credentials"]:::research
  end
  system -. sanitized features .-> advisor
  advisor -. scores only .-> system

  subgraph witnessBoundary["TRUST BOUNDARY B1 - independent Witness"]
    direction LR
    witness["WitnessService<br/>own signing key · read-only cluster credential"]:::system
    wnote["Confirms the observation of a state at a point in time. <br/> does not prove the causality of the change"]:::note
    witness --- wnote
  end

  subgraph storeBoundary["TRUST BOUNDARY B - Isolated Operation Store"]
    direction LR
    store[("PostgreSQL <br/> v1: reported run 18.6 <br/> private endpoint · store_uuid · trust_epoch")]:::target
    evidence[("Independent WORM evidence export<br/>digest + durable reference")]:::target
    store --> evidence
  end

  subgraph networkBoundary["TRUST BOUNDARY C – Unreliable and Observable Network"]
    direction LR
    fault["Fault Harness<br/>research profile only"]:::research
    network(("drop · delay · disconnect<br/>response loss")):::untrusted
    registry["OCI Registry<br/>artifact addressed by digest"]:::external
    trust["Artifact Trust Service<br/>signature / policy evidence"]:::external
    fault -. injects declared faults .-> network
    network --> registry
    network --> trust
  end

  subgraph managed["TRUST BOUNDARY D — managed Kubernetes cluster"]
    direction LR
    api["Kubernetes API<br/>pinned identity + conditional mutation"]:::external
    target["Exact namespaced Deployment/container<br/>owned or fail closed"]:::external
    api --> target
  end

  operator -->|DeploymentIntent / PolicyProfile| system
  ci -->|commands| system
  system -->|status / history| operator
  system <-->|mTLS · least-privilege DB role| store
  evidence -->|experiment manifest + evidence| reviewer
  system -->|guarded network effects| network
  system -->|Observe or conditional MutateOwned| api
  gitops -->|SecureWorkload / desired spec| system
  secop -->|declare compromise · advance trust epoch| system
  system -->|challenge-bound ObservationRequest| witness
  witness -->|read-only exact GET| api
  witness -->|signed VerificationEvidence| store
  evidence -->|offline-verifiable bundle| auditor

  classDef actor fill:#fff4cc,stroke:#8a6d1d,color:#222,stroke-width:1.5px;
  classDef system fill:#dceeff,stroke:#245b85,color:#14212b,stroke-width:2px;
  classDef target fill:#e6f1fb,stroke:#3a6b8f,color:#14212b;
  classDef external fill:#f5f5f5,stroke:#666,color:#222;
  classDef untrusted fill:#ffe0e0,stroke:#9b2c2c,color:#3b1111,stroke-width:2px;
  classDef research fill:#e8ddff,stroke:#6844a3,color:#24143b;
  classDef future fill:#eeeeee,stroke:#888,color:#333,stroke-dasharray: 5 5;
  classDef note fill:#fff8dc,stroke:#9a7a1f,color:#382e0d;
  style actors fill:#ffffff,stroke:#aaaaaa
  style trusted fill:#e7efff,stroke:#3e63a8,stroke-width:2px
  style networkBoundary fill:#fff3f3,stroke:#a33a3a
  style managed fill:#e6f7ef,stroke:#207a55
  style witnessBoundary fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
  style advisorBoundary fill:#eeeeee,stroke:#888,stroke-dasharray: 5 5
```


<a id="диаграмма-02--компоненты-порты-и-адаптеры"></a>

### Diagram 02 - Components, ports and adapters

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  subgraph driving["Driving adapters"]
    cli[CLIAdapter]
    jenkins[JenkinsAdapter]
    loop[ControllerLoop]
  end

  subgraph app["Application services"]
    intentUC[AcceptIntentUseCase]
    deployUC[DeployUseCase]
    artifactUC[GuardedArtifactAcquisitionUseCase]
    recoverUC[RecoveryUseCase]
    statusUC[StatusHistoryUseCase]
    compromiseUC[DeclareKeyCompromiseUseCase]
    bootstrapUC["BootstrapUseCase <br/> <b> clear challenge </b>"]
    coord[OperationCoordinator]
  end

  subgraph core["Pure domain core – no IO/env/system clock"]
    admission[IntentAdmission]
    resolver[TargetResolver]
    canonical[PlanCanonicalizer]
    detector[IncidentDetector]
    candidates[CandidateGenerator]
    planner{{"RecoveryPolicy<br/>&lt;&lt;Strategy&gt;&gt;"}}
    guard["GuardPDP<br/>pure policy decision"]
    fsm[EffectAttemptFSM]
    matcher[EvidenceMatcher]
    budget[BudgetPolicy]
  end

  subgraph shell["Application shell / Policy Enforcement"]
    observer[Observer]
    sessions[KubeSessionFactory]
    executor["CommandExecutor<br/>&lt;&lt;PEP&gt;&gt;"]
    reconciler["Reconciler <br/> classifies accepted evidence"]
  end

  subgraph witnessProcess["Separate Witness process — read-only"]
    witnessSvc["WitnessService<br/>own key, DB role pipeline_witness"]
  end

  subgraph ports["Consumer-owned ports"]
    storeP[[OperationStorePort]]
    trustStateP[[TrustStatePort]]
    observeP[[KubeObservePort]]
    mutateP[[KubeMutateOwnedPort]]
    bootP[[KubeBootstrapPort]]
    transportP[[TransportPort]]
    verifyP[[ArtifactVerifierPort]]
    clockP[[ClockPort]]
    advisorP[[AdvisorPort]]
    evidenceP[[EvidenceSinkPort]]
    identityP[[KubeIdentityPort]]
    credentialP[[CredentialProviderPort]]
    witnessP[[WitnessEvidencePort]]
    challengeP[[EvidenceChallengePort]]
  end

  subgraph adapters["Driven adapters"]
    postgres[(PostgreSQLOperationStore<br/>mTLS · scoped role)]
    kubeRead[KubernetesObserveAdapter]
    kubeWrite[KubernetesOwnedMutationAdapter]
    kubeBoot[KubernetesBootstrapAdapter]
    direct[DirectTransport]
    tor["TorTransport <br/> Compulsory Second Diploma Profile"]
    signature[SignatureVerifierAdapter]
    clock[SystemClock / FakeClock]
    ml["MLAdvisorIPC <br/> mandatory result, runtime fallback"]
    localEv[(LocalEvidenceSink)]
    kubeIdentity[KubeconfigSnapshot / ClusterIdentityAdapter]
    credentials[ScopedCredentialProvider]
    witnessAdapter["WitnessEvidenceAdapter<br/>DB: nonce, role, server-side expiry<br/>Controller: signature before finalize"]
    witnessKube["WitnessObserveAdapter<br/>own read-only credentials"]
  end

  cli & jenkins & loop --> intentUC
  cli & jenkins & loop --> deployUC
  deployUC --> artifactUC
  loop --> recoverUC
  cli --> statusUC
  cli --> compromiseUC
  cli --> bootstrapUC

  intentUC --> admission
  deployUC --> resolver --> canonical
  deployUC --> guard
  recoverUC --> detector --> candidates --> planner
  recoverUC --> guard
  artifactUC --> guard
  deployUC & recoverUC & artifactUC --> coord
  coord --> fsm
  coord --> executor
  coord --> reconciler
  statusUC --> storeP
  compromiseUC --> trustStateP
  bootstrapUC --> bootP
  deployUC & recoverUC --> observer
  deployUC & recoverUC --> sessions
  observer --> observeP
  coord --> challengeP
  coord --> witnessP
  reconciler --> matcher
  witnessSvc --> witnessKube
  executor --> mutateP
  executor --> transportP
  artifactUC --> verifyP
  coord --> storeP
  executor --> trustStateP
  coord --> clockP
  coord --> evidenceP
  sessions --> identityP
  sessions --> credentialP
  planner -. scoring, runtime fallback .-> advisorP
  guard --> budget

  postgres -. implements .-> storeP
  postgres -. implements .-> trustStateP
  kubeRead -. implements .-> observeP
  kubeWrite -. implements .-> mutateP
  kubeBoot -. implements .-> bootP
  direct & tor -. implement .-> transportP
  signature -. implements .-> verifyP
  clock -. implements .-> clockP
  ml -. implements .-> advisorP
  localEv -. implements .-> evidenceP
  kubeIdentity -. implements .-> identityP
  credentials -. implements .-> credentialP
  witnessAdapter -. implements .-> witnessP
  postgres -. implements .-> challengeP

  forbidden1["Prohibited by <br/> Planner → Executor"]:::forbidden
  forbidden2["Prohibited by <br/> Observe → Bootstrap"]:::forbidden
  forbidden3["Prohibited: <br/> inland retry/fallback transport"]:::forbidden
  forbidden4["Prohibited: <br/> Executor → production of VerificationEvidence"]:::forbidden
  forbidden5["Prohibited: <br/> Witness → mutate/bootstrap ports"]:::forbidden
  planner -. prohibited dependency .-> forbidden1
  observer -. prohibited dependency .-> forbidden2
  transportP -. prohibited behavior .-> forbidden3
  executor -. prohibited dependency .-> forbidden4
  witnessSvc -. prohibited dependency .-> forbidden5

  classDef forbidden fill:#ffe0e0,stroke:#a12626,color:#4d0c0c,stroke-dasharray: 4 3;
  style core fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  style app fill:#e7efff,stroke:#3e63a8
  style ports fill:#fff8dc,stroke:#9a7a1f
  style adapters fill:#f3f3f3,stroke:#777
  style shell fill:#f0e8ff,stroke:#6844a3
  style witnessProcess fill:#f0e8ff,stroke:#6844a3
```


<a id="диаграмма-03--доменная-модель-kubernetes-target"></a>

### Diagram 03 - Domain model Kubernetes target

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"}}}%%
classDiagram
  direction LR

  class DeploymentIntent {
    <<aggregate root>>
    +IntentID intentID
    +int64 revision
    +Digest payloadDigest
    +OwnerID ownerID
    +GuardPolicyRef policyRef
    +acceptedAt Time
  }
  class TargetSpec {
    <<value object>>
    +ContextRef contextRef
    +string namespace
    +GVK workloadGVK
    +string workloadName
    +string containerName
    +Digest expectedClusterFingerprint
  }
  class ArtifactRef {
    <<value object>>
    +string repository
    +Digest artifactDigest
    +ArtifactAuthorizationID authorizationID
    +TrustEpoch trustEpoch
  }
  class KubeconfigSnapshot {
    <<immutable value object>>
    +Digest snapshotDigest
    +Time capturedAt
    +string credentialRef
  }
  class ClusterIdentity {
    <<value object>>
    +Digest endpointDigest
    +Digest caOrSPKIDigest
    +string kubeSystemUID
    +fingerprint() Digest
  }
  class KubeSession {
    <<sealed runtime handle>>
    +SessionID sessionID
    +string contextLabel
    +Time openedAt
    +Time validUntil
    +assertIdentity(expected) bool
  }
  class ObserveSession
  class MutateOwnedSession
  class BootstrapSession

  class TargetResolution {
    <<sealed>>
  }
  class AbsentTarget {
    +ResourceRef exactRef
    +Freshness freshness
  }
  class OwnedTargetSnapshot {
    <<pre-effect resolution>>
    +Digest clusterFingerprint
    +GVK gvk
    +string namespace
    +string name
    +string uid
    +string resourceVersion
    +OwnerID actualOwnerID
    +string fieldManager
    +string containerName
    +Digest priorBindingDigest
    +Time observedAt
  }
  class BoundTarget {
    <<post-verification projection>>
    +BindingID bindingID
    +ResourceRef exactRef
    +Digest clusterFingerprint
    +string uid
    +string resourceVersion
    +OwnerID ownerID
    +string containerName
    +string fieldManager
    +Digest bindingDigest
    +ArtifactAuthorizationID authorizationID
    +VerificationID lastVerificationID
    +Time verifiedAt
  }
  class ForeignTarget {
    +OwnerID actualOwnerID
    +string reason
  }
  class AmbiguousTarget {
    +string reason
  }
  class UnsupportedTarget {
    +string reason
  }
  class ResourcePrecondition {
    <<sealed>>
  }
  class MustBeAbsent
  class MustBeOwned {
    +OwnerID ownerID
    +string uid
    +string resourceVersion
  }
  class MutationScope {
    <<value object>>
    +FieldPath[] allowedFields
  }
  class OwnershipProof {
    +OwnerID expectedOwnerID
    +OwnerID actualOwnerID
    +BindingID priorBindingID
    +Digest priorBindingDigest
    +string uid
    +string resourceVersion
    +Time observedAt
  }
  class MatchingVerificationEvidenceRef {
    +VerificationID verificationID
    +Digest evidenceDigest
    +ArtifactAuthorizationID authorizationID
  }

  DeploymentIntent *-- TargetSpec
  DeploymentIntent *-- ArtifactRef
  KubeSession *-- KubeconfigSnapshot
  KubeSession *-- ClusterIdentity
  KubeSession <|-- ObserveSession
  KubeSession <|-- MutateOwnedSession
  KubeSession <|-- BootstrapSession
  TargetResolution <|-- AbsentTarget
  TargetResolution <|-- OwnedTargetSnapshot
  TargetResolution <|-- ForeignTarget
  TargetResolution <|-- AmbiguousTarget
  TargetResolution <|-- UnsupportedTarget
  ResourcePrecondition <|-- MustBeAbsent
  ResourcePrecondition <|-- MustBeOwned
  OwnedTargetSnapshot *-- OwnershipProof
  OwnedTargetSnapshot --> MutationScope
  AbsentTarget --> MustBeAbsent : produces
  OwnedTargetSnapshot --> MustBeOwned : produces
  MatchingVerificationEvidenceRef --> BoundTarget : permits projection

  note for TargetSpec "Desired purpose, not proof of existence or ownership."
  note for ClusterIdentity "Context name is only a diagnostic label. Identity = endpoint + CA/SPKI + additional cluster signal."
  note for KubeSession "Observe, MutateOwned and Bootstrap are different types of handle; matching ClusterIdentity is a must."
  note for OwnedTargetSnapshot "Owner marker is insufficient: prior active ResourceBinding plus fresh match cluster/resource/UID/owner/container. is required"
  note for BoundTarget "It is created only after fresh VerificationEvidence (matches); it is not a pre-effect TargetResolution variant."
  note for MutationScope "A′: Precise container Deployment. SSA is not proof of ownership."
  note for OwnershipProof "The type exists only for successful proof; there are no conflicting boolean flags."
```


<a id="диаграмма-04--operation-effect-attempt"></a>

### Figure 04 - Operation, Effect, Attempt

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
classDiagram
  direction LR

  class RecoveryEpisode {
    <<aggregate root>>
    +EpisodeID episodeID
    +IntentID intentID
    +int64 intentRevision
    +EpisodeState state
    +Time startedAt
    +Time deadlineAt
  }
  class Observation {
    +ObservationID observationID
    +Freshness freshness
    +TargetSnapshot target
    +TransportSnapshot transport
    +BudgetSnapshot budgets
    +ClockStatus clockStatus
    +Time observedAt
  }
  class RecoveryCandidate {
    <<value object>>
    +ActionType action
    +TransportRequirement route
    +int64 expectedCost
    +BudgetDelta budgetDelta
  }
  class RecoveryPolicy {
    <<Strategy>>
    +propose(observation, candidates) ActionProposal
  }
  class FixedRetryPolicy
  class TunedRulesPolicy
  class AdvisorPolicy {
    <<optional>>
  }

  class Operation {
    <<aggregate root>>
    +OperationID operationID
    +string idempotencyVersion
    +string idempotencyKey
    +IntentID intentID
    +int64 intentRevision
    +Digest desiredEffectDigest
    +OperationState state
  }
  class Effect {
    +EffectID effectID
    +int effectNo
    +EffectType type
    +Digest effectFingerprint
    +EffectState state
  }
  class EffectAttempt {
    <<State context>>
    +AttemptID attemptID
    +int attemptNo
    +AttemptState state
    +DispatchStatus dispatchStatus
    +ObservedEffectStatus effectStatus
    +int64 executorEpoch
  }
  class ActionPlan {
    <<immutable value object>>
    +PlanID planID
    +Digest planDigest
    +ResourcePrecondition precondition
    +Digest clusterFingerprint
    +Digest artifactDigest
    +ArtifactAuthorizationID artifactAuthorizationID
    +int64 trustEpoch
    +MutationScope mutationScope
    +BudgetDelta budgetDelta
    +Time deadline
  }
  class GuardDecision {
    +DecisionID decisionID
    +Verdict verdict
    +ReasonCode[] reasons
    +Digest planDigest
    +Digest policyDigest
    +int64 executorEpoch
    +int64 trustEpoch
    +ArtifactAuthorizationID artifactAuthorizationID
    +Time validUntil
  }
  class AuthorizedCommand {
    <<Command / opaque capability>>
    -AuthorizedCommand()
    +ActionPlan plan
    +GuardDecision decision
  }
  class ExecutionReceipt {
    +ReceiptID receiptID
    +AttemptID attemptID
    +Outcome outcome
    +DispatchStatus requestStatus
    +ObservedEffectStatus effectStatus
    +string responseClass
    +string evidenceRef
  }
  class VerificationEvidence {
    +EvidenceID evidenceID
    +EvidenceVerdict verdict
    +Digest expectedDigest
    +Digest actualDigest
    +string uid
    +string resourceVersion
    +Time observedAt
  }
  class ReconciliationResult {
    +Conclusion effectObserved_currentlyAbsent_noEffectProven_unknown_conflict
    +NextAction nextAction
    +EvidenceID evidenceID
  }
  class OperationTransition {
    <<append-only>>
    +int seq
    +State from
    +State to
    +ReasonCode reason
    +int64 actorEpoch
    +Time at
  }

  RecoveryEpisode "1" *-- "0..*" Observation
  RecoveryEpisode "1" o-- "1..*" Operation
  RecoveryPolicy <|.. FixedRetryPolicy
  RecoveryPolicy <|.. TunedRulesPolicy
  RecoveryPolicy <|.. AdvisorPolicy
  RecoveryPolicy ..> RecoveryCandidate : evaluates
  Observation --> RecoveryCandidate : input to generation
  Operation "1" *-- "1..*" Effect
  Effect "1" *-- "1..*" EffectAttempt
  Effect "1" *-- "1" ActionPlan
  EffectAttempt "1" *-- "0..1" GuardDecision
  GuardDecision "1" --> "0..1" AuthorizedCommand : allow creates
  EffectAttempt "1" --> "0..*" ExecutionReceipt
  ExecutionReceipt "1" --> "0..*" VerificationEvidence
  EffectAttempt --> ReconciliationResult
  Operation "1" *-- "1..*" OperationTransition

  note for AuthorizedCommand "Executor accepts only this type, not arbitrary ActionPlan."
  note for GuardDecision "Before sending, PEP requires the current executor lease/epoch and trust epoch; the old resolution is withdrawn without mutation."
  note for EffectAttempt "Retry of Effect is allowed only after proven NO_EFFECT. Current absence requires a new plan/effect and Guard, not a blind retry."
  note for ExecutionReceipt "Receipt captures the observation, but does not prove the desired state without VerificationEvidence."
```


<a id="диаграмма-05--основной-deploy-и-независимое-свидетельство"></a>

### Chart 05 - Basic deploy and independent certificate

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  actor O as Operator / CI
  participant U as DeployUseCase
  participant IA as IntentAdmission
  participant S as OperationStore
  participant AF as GuardedArtifactAcquisition
  participant KSF as KubeSessionFactory
  participant KO as ObserveSession / Port
  participant TR as TargetResolver
  participant PB as PlanBuilder
  participant G as GuardPDP
  participant C as OperationCoordinator
  participant E as ExecutorPEP
  participant KM as MutateOwnedSession / Port
  participant W as IndependentWitness
  participant RC as Reconciler

  O->>U: submit DeploymentIntent
  U->>IA: validate syntax, thesis scope, pinned digest
  IA-->>U: admitted intent
  U->>S: acceptRevision(intentID, revision, payloadDigest)
  alt stale revision or same revision with different digest
    S-->>U: conflict / stale
    U-->>O: fail closed, no external effect
  else accepted or idempotent replay
    S-->>U: AcceptedIntent plus optional matching Operation
    alt matching terminal Operation exists
      U-->>O: return recorded result and evidence reference
    else start or resume workflow
      U->>AF: obtain ArtifactAuthorization for artifact digest
      Note over U,AF: Any outbound fetch is its own Guarded effect<br/>reserved before network contact, see diagram 18
      AF-->>U: immutable authorization(identity, policy version, trust epoch, evidence)

      U->>KSF: open capability-scoped Observe session
      KSF->>KSF: snapshot kubeconfig and derive cluster identity
      KSF-->>U: ObserveSession(identity, sessionDigest)
      U->>KO: exact GET apps/v1 Deployment/ns/name
      KO-->>U: fresh snapshot or NotFound
      U->>S: load prior active ResourceBinding for exact resource
      S-->>U: trusted binding or none
      U->>TR: classify(spec, snapshot, priorBinding)
      alt Foreign, Ambiguous or Unsupported
        TR-->>U: denied resolution
        U->>S: persist rejection reason
        U-->>O: denied before mutation
      else AbsentTarget or OwnedTargetSnapshot
        TR-->>U: resolution plus server precondition
        U->>KSF: open MutateOwned session for the same cluster identity
        KSF-->>U: MutateOwnedSession(identity, sessionDigest)
        U->>PB: canonicalPlan(intent, resolution, artifactAuthorization, mutateSession)
        PB-->>U: immutable ActionPlan plus planDigest
        U->>G: decide exact plan, policy, budgets, clock and observation
        alt Guard denies or returns NoOp
          G-->>U: Deny or NoOp
          U->>C: persistTerminalDecision(plan, decision)
          C->>S: atomic Operation + Effect + terminal Attempt + decision
          U-->>O: no mutation and no budget reservation
        else Guard allows
          G-->>U: Allow(planDigest, sessionDigest, trustEpoch, validUntil)
          U->>C: reserve(plan, decision)
          C->>S: atomic Operation + Effect(planID) + Attempt + budgets
          S-->>C: RESERVED attempt
          C->>E: execute AuthorizedCommand
          E->>E: on owned update, reverify binding evidence signature with external pinned key
          E->>KM: revalidate lease/epoch, trust epoch, expiry, clock, capability and cluster identity
          KM-->>E: valid or mismatch
          alt any PEP recheck fails
            E->>S: terminal refusal before dispatch
            E-->>U: denied / attention required
          else all PEP checks pass
            E->>S: persist EXECUTING plus may-have-been-sent marker
            E->>KM: one conditional Create or SSA request
            Note over E,KM: Update carries server-enforced UID and resourceVersion<br/>Create and update are distinct operations
            alt definitive API response
              KM-->>E: success, conflict or rejection
              E->>S: persist immutable receipt
              Note over E,S: Receipt captures that Executor observed the API response.<br/>is not in itself a proof of effect.
              E->>C: hand over to independent verification
              C->>W: Challenge-bound ObservationRequest, a protocol based on 24
              W->>S: submit_evidence(signed VerificationEvidence)
              Note over W,S: The database checks the role, key, nonce, term and binding,<br/>Ed25519 in the attached SQL migration is not checked
              alt evidence rejected or insufficient
                S-->>C: rejected
                C->>S: remain INDETERMINATE, escalate on terminal conflict or deadline
                C-->>U: attention required
              else evidence accepted
                S-->>C: stored VerificationEvidence
                C->>C: verify Witness signature over canonical evidence
                alt invalid or unverifiable signature
                  C->>S: record invalid or unverifiable check, security incident
                  C-->>U: INDETERMINATE / ATTENTION_REQUIRED, no finalization
                else valid signature against pinned bundle
                  C->>S: record_evidence_signature_check(valid, pinned bundle digest)
                  C->>RC: classify signature-checked evidence against plan, owner and predicate
                RC-->>C: verdict
                alt verdict proves expected effect on owned object
                  C->>S: finalize_attempt(attempt_id, Witness proof_ref) plus ResourceBinding
                  C-->>U: verified success
                else current absence, conflict or unavailable evidence
                  C->>S: persist exact verdict, never infer historical no-effect from GET alone
                  C-->>U: re-plan, reconcile or attention required
                end
                end
              end
            else timeout or disconnect after dispatch marker
              KM--xE: response unknown
              E->>S: INDETERMINATE, consumed contact budget retained
              E-->>U: no redispatch, Controller schedules observation or escalation
            end
          end
          U-->>O: status, receipt and evidence reference
        end
      end
    end
  end
```


<a id="диаграмма-06--ownership-при-createupdate"></a>

### Diagram 06 - Ownership at Create/Update

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant U as DeployUseCase
  participant R as TargetResolver
  participant G as GuardPDP
  participant E as ExecutorPEP
  participant K as Kubernetes API
  participant V as Verifier
  participant S as OperationStore

  Note over U,S: TARGET A′<br/>Ownership is tested before the effect of<br/>Create and Update have different protocols
  U->>K: exact GET apps/v1 Deployment/ns/name
  alt target is missing
    K-->>U: 404 NotFound
    U->>R: classify as AbsentTarget
    R-->>U: MustBeAbsent
    U->>G: authorize CreatePlan(ownerID, MustBeAbsent)
    G-->>U: Allow
    U->>S: reserve attempt + decision + budget
    U->>E: AuthorizedCreateCommand
    E->>K: CREATE object with stable owner marker
    alt created atomically
      K-->>E: 201 Created + UID/resourceVersion
      E->>S: persist immutable API receipt
      E->>V: verify expected resource, owner and artifact digests
      V->>K: fresh exact GET
      K-->>V: authoritative snapshot
      V-->>E: VerificationEvidence(matches)
      E->>S: atomic evidence + active ResourceBinding projection
    else race: another actor created same name
      K-->>E: 409 AlreadyExists
      E->>S: mark no mutation by this attempt
      E->>K: exact GET current object
      K-->>E: current owner/UID/resourceVersion
      E->>S: load prior binding and operation markers
      alt exact UID/owner/operation evidence matches trusted store
        E->>S: persist evidence and require new plan/effect plus Guard decision
      else marker-only, foreign or ambiguous
        E->>S: DENIED / ATTENTION_REQUIRED
        Note over E,K: Owner marker without trusted binding<br/>CREATE conflict never becomes SSA-upsert
      end
    end
  else The target exists and belongs to the system
    K-->>U: object + ownerID + UID + resourceVersion
    U->>S: load prior active ResourceBinding
    S-->>U: binding for same cluster/resource/UID
    U->>R: classify as OwnedTargetSnapshot
    R-->>U: MustBeOwned(ownerID, UID, resourceVersion)
    U->>G: authorize UpdatePlan(exact mutation scope)
    G-->>U: Allow
    U->>S: reserve attempt + decision + budget
    U->>E: AuthorizedUpdateCommand
    E->>K: conditional SSA with UID + resourceVersion in request, allowed fields only, force=false
    alt API accepts the exact conditional mutation
      K-->>E: success response
      E->>S: persist immutable API receipt
      E->>V: verify desired effect
      V->>K: fresh exact GET
      K-->>V: authoritative snapshot
      V-->>E: VerificationEvidence(matches/conflict)
      alt evidence matches
        E->>S: atomic evidence + refreshed ResourceBinding
      else mismatch
        E->>S: ATTENTION_REQUIRED, no binding update
      end
    else server precondition, field conflict, missing object or wrong UID
      K-->>E: 404 / 409 / 422
      E->>S: persist receipt, no mutation claim only when API semantics prove it
    else timeout or disconnect
      K--xE: response unknown
      E->>S: INDETERMINATE, reconciliation before any next effect
    end
  else target foreign / ambiguous / cluster-scoped
    K-->>U: snapshot proving unsupported ownership/scope
    U->>S: persist rejection reason
    Note over U,K: 0 mutating requests
  end
```


<a id="диаграмма-07--неизвестный-исход-и-reconciliation"></a>

### Diagram 07 - Unknown outcome and reconciliation

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant ST as Controller Startup / Tick
  participant P as PostgreSQL private endpoint
  participant S as OperationStore / TrustState
  participant KS as KubeSessionFactory
  participant R as Reconciler
  participant W as IndependentWitness
  participant M as EvidenceMatcher
  actor O as Operator

  ST->>P: mTLS connect, verify-full, certificate-mapped role
  P-->>ST: authenticated scoped session
  ST->>S: Check store UUID, schema/canonicalization version and trust state
  alt store uninitialized, UUID mismatch or emergency lockdown
    S-->>ST: fail closed
    ST-->>O: startup blocked, explicit init/runbook required
  else valid store
    S-->>ST: metadata valid
    ST->>S: lock fence row and acquire lease with new executor epoch
    S-->>ST: current epoch, lease expiry and current trust epoch
    ST->>S: LoadOpenAttempts()
    S-->>ST: PROPOSED / RESERVED / EXECUTING / VERIFYING / INDETERMINATE / RECONCILING
    loop each open attempt
      alt PROPOSED without completed decision
        ST->>S: CANCELLED, require fresh observation and Guard cycle
      else RESERVED and dispatch marker absent
        ST->>S: CANCELLED / NOT_SENT
      else dispatch may have occurred
        ST->>S: transition to INDETERMINATE
        alt authoritative protocol proof excludes effect
          ST->>S: persist immutable protocol proof for this Attempt
          ST->>S: finalize_attempt(attempt_id, protocol proof_ref) derives FAILED_NO_EFFECT
          Note over ST,S: Only this outcome allows the new Attempt of the same Effect.
        else observation required
        ST->>KS: reopen typed ObserveSession from saved binding
        KS->>KS: derive and compare cluster fingerprint
        alt cluster identity mismatch or clock untrusted
          KS-->>ST: mismatch / uncertain
          ST->>S: ATTENTION_REQUIRED
          ST-->>O: mutation and retry prohibited
        else identity matches
          KS-->>W: cluster identity confirmed for the witness session
          ST->>S: issue ObservationRequest with nonce and server-side expiry
          S-->>ST: challenge(nonce, expires_at by DB clock)
          ST->>W: ObservationRequest(attempt, exact target, nonce, predicate version)
          W->>W: exact read-only GET under its own credentials
          W-->>S: signed VerificationEvidence(nonce, snapshot, witness key id)
          alt DB role, nonce, expiry or epoch check fails
            S-->>ST: evidence rejected
            ST->>S: remain INDETERMINATE, escalate if budget or deadline exhausted
            ST-->>O: replayed, stale or misbound evidence never finalizes an attempt
          else evidence accepted
          S-->>ST: accepted VerificationEvidence
          ST->>ST: verify Witness signature before finalization
          ST->>S: record_evidence_signature_check(valid, pinned bundle)
          ST->>R: signature-checked evidence
          R->>M: compare accepted evidence with prior binding, owner, UID, operation marker, plan and artifact digests
          alt expected effect proven
            M-->>R: APPLIED
            R->>S: reconciliation receipt + finalize_attempt(attempt_id, Witness proof_ref)
          else current exact read is NotFound
            M-->>R: CURRENTLY_ABSENT, historical outcome unknown
            R->>S: RECONCILED_ABSENT
            Note over R,S: Let's assume only the new plan/effect after Guard<br/>It's not a retry of the old Effect
          else foreign owner / new UID / contradictory evidence
            M-->>R: CONFLICT
            R->>S: ATTENTION_REQUIRED
          else observation stale or insufficient
            M-->>R: STILL_UNKNOWN
            R->>S: remain INDETERMINATE, allow observation/wait, Reconciler classifies evidence
          end
          end
          Note over R,S: Reconciler classifies accepted evidence,<br/>, but does not produce it itself.
        end
        end
      end
    end
    ST-->>O: readiness only after open attempts are classified
  end
```


<a id="диаграмма-08--ограниченное-действие-advisor-в-mape-k"></a>

### Diagram 08 - Limited action of Advisor in MAPE-K

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
sequenceDiagram
  autonumber
  participant L as ControllerLoop
  participant S as OperationStore
  participant O as Observer
  participant C as CandidateGenerator
  participant G as GuardPDP
  participant P as RulesPolicy
  participant A as LearnedAdvisor
  participant W as Witness
  participant R as Reconciler

  L->>S: load episode, budgets, authorized transport
  L->>O: request current observation
  O-->>L: status / freshness
  L->>C: generate ObserveAfter(delta, allowedProfile) variants
  C-->>L: typed candidate set, transport fixed by authorization
  L->>G: mask candidates before Advisor call
  G-->>L: admissible set
  alt empty set or deterministic escalation condition
    L->>S: ESCALATE or ABORT by Controller policy
  else admissible candidates
    alt one admissible candidate
      L->>L: choose without model call
    else several candidates
      L->>A: sanitized state, masked set
      alt valid candidate
        A-->>L: ObserveAfter id, scores, full distribution
      else ABSTAIN / unavailable / invalid response
        A-->>L: ABSTAIN or rejected response
        L->>P: select deterministic fallback candidate
        P-->>L: admissible ObserveAfter id
      end
    end
    L->>S: record set, mask, scores, choice and fallback reason
    L->>G: authorize exact selected observation plan
    alt denied or changed state
      G-->>L: Deny / RequireReobserve
      L->>S: no external effect
    else allowed
      G-->>L: AuthorizedCommand
      L->>S: reserve contact budget and observation request
      L->>W: challenge-bound ObservationRequest
      W->>W: one read-only exact observation
      W-->>S: signed independent observation
      L->>R: classify accepted, signature-checked evidence
      R-->>L: state / next deterministic cycle
    end
  end
```


<a id="диаграмма-09--автомат-состояний-effectattempt"></a>

### Diagram 09 - State Automat EffectAttempt

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"}}}%%
stateDiagram-v2
  direction LR
  [*] --> Proposed

  Proposed --> Denied: GuardDeny / persist reasons, no effect
  Proposed --> NoOp: GuardNoOp / persist decision
  Proposed --> Reserved: GuardAllow [all invariants] / atomic reserve attempt + budgets

  Reserved --> Cancelled: CancelBeforeDispatch [dispatch=not_committed]
  Reserved --> Executing: Dispatch [decision valid && epoch current && clock trusted && cluster matches] / persist may-have-been-sent marker before I/O

  Executing --> Verifying: DefinitiveResponse
  Executing --> FailedNoEffect: DefinitiveRejection [protocol proves no effect]
  Executing --> Indeterminate: Timeout | Disconnect | CrashAfterDispatch

  Verifying --> Succeeded: EvidenceMatches [effect observed]
  Verifying --> FailedNoEffect: ProtocolNoEffectProof
  Verifying --> ReconciledAbsent: CurrentAbsenceObserved [historical outcome unknown]
  Verifying --> Indeterminate: EvidenceStale | EvidenceUnavailable

  Indeterminate --> Reconciling: FreshReadPossible
  Indeterminate --> Indeterminate: Observe or Wait [no dispatch]
  Reconciling --> Succeeded: EffectProven
  Reconciling --> FailedNoEffect: AuthoritativeNoEffectProof
  Reconciling --> ReconciledAbsent: CurrentAbsenceObserved [historical outcome unknown]
  Reconciling --> Indeterminate: StillUnknown [before deadline]
  Reconciling --> AttentionRequired: IdentityMismatch | ForeignOwner | UIDConflict | ClockUncertain | DeadlineExceeded

  Denied --> [*]
  NoOp --> [*]
  Cancelled --> [*]
  Succeeded --> [*]
  FailedNoEffect --> [*]
  ReconciledAbsent --> [*]
  AttentionRequired --> [*]

  note right of FailedNoEffect
    Только authoritative NO_EFFECT
    разрешает новый Attempt того же Effect.
  end note
  note right of ReconciledAbsent
    Текущая цель отсутствует, но исторический effect неизвестен.
    Разрешён только новый Plan и Effect после Guard.
  end note
  note right of Indeterminate
    Blind retry запрещён.
    Допустимы только Observe / Wait / Reconcile.
  end note
  note left of Proposed
    Guard — stateless PDP.
    Это FSM EffectAttempt,
    управляемый решениями Guard.
  end note
```


<a id="диаграмма-10--последовательность-действий-deploy"></a>

### Diagram 10 - Sequence of actions deployed

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TD
  start([Start]) --> validate[Validate and accept exact intent revision]
  validate --> store{Store UUID, schema<br/>and clock trusted?}
  store -- no --> blocked[Fail closed / operator attention] --> finish([End])
  store -- yes --> session[Capture kubeconfig snapshot, derive cluster identity<br/>and open Observe capability session]
  session --> identity{Expected identity matches?}
  identity -- no --> blocked
  identity -- yes --> artifact[Obtain VerifiedArtifactEvidence<br/>through guarded acquisition subflow]
  artifact --> preread[Exact pre-read target]
  preread --> target{Target classification}
  target -- Foreign / Ambiguous / Unsupported --> scopedeny[Persist target rejection, zero mutation] --> finish
  target -- Absent --> createplan[CreatePlan + MustBeAbsent]
  target -- OwnedTargetSnapshot --> updateplan[UpdatePlan + prior binding + MustBeOwned UID/RV/owner]
  createplan & updateplan --> mutatesession[Open separate MutateOwned session for same cluster identity]
  mutatesession --> plan[Canonical ActionPlan + plan/session digest]
  plan --> guard{Guard allows exact plan?}
  guard -- no --> guarddeny[Atomic terminal Attempt + GuardDecision<br/>without budget reservation] --> finish
  guard -- reconcile --> reconcile[Read-only reconciliation] --> verifyclass{Evidence conclusion}
  guard -- yes --> reserve[Atomic: operation/effect/attempt/decision/budgets]
  reserve --> pep{PEP rechecks epoch, expiry,<br/>clock, capability and cluster identity}
  pep -- fail --> noeffect[Terminal without effect] --> finish
  pep -- pass --> marker[Persist EXECUTING + may-have-been-sent marker]
  marker --> execute[Execute one conditional Create or SSA effect<br/>with server-enforced UID/resourceVersion for update]
  execute --> response{Response class}
  response -- rejection that proves no effect --> noeffect
  response -- timeout / disconnect --> indeterminate[Persist INDETERMINATE] --> reconcile
  response -- definitive response --> verify[Fresh exact verification read]
  verify --> verifyclass
  verifyclass -- desired effect proven --> success[Atomic receipt + evidence + ResourceBinding + SUCCEEDED] --> finish
  verifyclass -- authoritative no-effect proof --> failed[FAILED_NO_EFFECT<br/>same-Effect retry may be proposed] --> finish
  verifyclass -- currently absent only --> absent[RECONCILED_ABSENT<br/>historical outcome unknown, new plan/effect required] --> finish
  verifyclass -- conflict --> blocked
  verifyclass -- unavailable / stale --> indeterminate

  classDef safe fill:#dff3e7,stroke:#29734a,color:#163b28;
  classDef decision fill:#fff2c7,stroke:#8f7118,color:#3c300b;
  classDef danger fill:#ffe0e0,stroke:#9b2c2c,color:#471414;
  classDef target fill:#dceeff,stroke:#245b85,color:#14212b;
  class validate,session,artifact,preread,mutatesession,plan,reserve,marker,execute,verify,reconcile target;
  class store,identity,target,guard,pep,response,verifyclass decision;
  class blocked,scopedeny,guarddeny,indeterminate danger;
  class success,failed,noeffect,absent safe;
```


<a id="диаграмма-11--физическое-развёртывание-и-отдельные-credentials"></a>

### Chart 11 – Physical Deployment and Individual Credentials

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  subgraph workstation["node: Operator workstation"]
    cli["artifact: CLI"]
  end

  subgraph ci["node: CI server"]
    jenkins["artifact: Jenkins job / generated pipeline"]
  end

  subgraph management["security zone: Controller runtime"]
    subgraph pod["process: pipeline-controller — DB role pipeline_controller"]
      controller["ControllerLoop + UseCases"]
      core["GuardPDP + Planner + FSM"]
      reconciler["Reconciler – classifies accepted evidence"]
      controller --> core
      controller --> reconciler
    end

    subgraph execpod["process: pipeline-executor — DB role pipeline_executor"]
      executor["ExecutorPEP + adapters<br/>MutateOwned credential<br/>reverify Witness signature before binding-based mutation"]
    end

    subgraph bootbox["job: Bootstrap — explicit only"]
      bootstrap["separate RBAC / capability"]
    end

    tor["execution environment: Tor gateway<br/>required minimal second transport profile"]:::thesis
  end

  subgraph witnesszone["separate Witness runtime / credentials"]
    subgraph witnesspod["process: pipeline-witness — DB role pipeline_witness"]
      witness["WitnessService <br/> own signing key <br/> read-only cluster credential <br/> is only entitled to submit_evidence"]
    end
  end

  subgraph advisorzone["untrusted Advisor runtime — no credentials"]
    subgraph mlbox["process: Learned Advisor — thesis output"]
      ml["no ServiceAccount<br/>no kubeconfig<br/>no DB role<br/>sanitized features and masked candidate set only"]:::thesis
    end
  end

  subgraph dbzone["security zone: PostgreSQL operation store — isolated"]
    db[("PostgreSQL <br/> v1: reported run 18.6 <br/> store_uuid · lease/epoch · trust_epoch")]
    volume[("encrypted data volume")]
    wal[("encrypted WAL archive + PITR backup")]
    db --- volume
    db --> wal
  end

  worm[("independent append-only / WORM evidence sink")]

  subgraph target["node: Managed Kubernetes cluster — identity pinned"]
    api["Kubernetes API server"]
    ns["namespace: target"]
    deploy["artifact: exact owned Deployment/container"]
    api --> ns --> deploy
  end

  witnessBundle["signed Witness trust bundle<br/>pinned outside PostgreSQL"]
  registry["node: OCI registry<br/>artifact@digest"]
  trust["node: Artifact trust service"]

  cli -->|intent / status| controller
  jenkins -->|same application API| controller
  controller <-->|private endpoint · mTLS verify-full<br/>separate certificate-mapped roles| db
  db -->|hash-chained audit export| worm
  core -. sanitized request .-> ml
  core -->|AuthorizedCommand| executor
  controller -->|challenge-bound ObservationRequest| witness
  witness -->|read-only credentials| api
  witness -->|signed evidence via submit_evidence| db
  executor -->|Observe credentials| api
  executor -->|MutateOwned credentials| api
  executor -->|receipt and dispatch marker only| db
  bootstrap -->|Bootstrap credentials| api
  executor -->|direct or explicitly selected Tor| registry
  controller -->|authorization / signature verification| trust
  witnessBundle -->|verify and record| controller
  witnessBundle -->|independent use-site check| executor
  witnessBundle -. digest pinned .-> db
  executor -. explicitly selected SOCKS .-> tor -.-> registry

  note["Deployment constraint <br/>DB has no public IP/Ingress • Default Denis • Separate admin/backup paths<br/>controller replicas 1 in thesis profile DB lease/epoch row-lock<br/><b>THESIS profile:</b> Processes can work on a single node.<br/>In this case, the division of roles protects against error. SQL And one account was leaked,<br/>but <b>It does not form independent domains of trust.</b><br/><b>Guarantee:</b> one active coordinator to available store under stated assumptions;<br/><b>not:</b> Kubernetes API fencing or exactly-once external effect"]:::note
  management --- note

  classDef future fill:#eeeeee,stroke:#888,color:#333,stroke-dasharray: 5 5;
  classDef optional fill:#eee7ff,stroke:#6c4aa0,color:#2a1640,stroke-dasharray: 5 4;
  classDef note fill:#fff8dc,stroke:#9a7a1f,color:#382e0d;
  style management fill:#e8f2ff,stroke:#245b85,stroke-width:2px
  style dbzone fill:#fff8dc,stroke:#9a7a1f,stroke-width:2px
  style target fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  classDef thesis fill:#dff3e7,stroke:#29734a,color:#163b28;
  style witnesszone fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
  style advisorzone fill:#eeeeee,stroke:#888,stroke-dasharray: 5 5
```


<a id="диаграмма-12--ядро-данных"></a>

### Diagram 12 - Data Core

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  OWNER_INSTANCES {
    UUID owner_instance_id PK
    INTEGER marker_version
    TIMESTAMPTZ created_at
    TIMESTAMPTZ retired_at
  }
  STORE_METADATA {
    BOOLEAN singleton_id PK
    UUID store_uuid UK
    UUID owner_instance_id FK
    INTEGER schema_version
    TEXT canonicalization_version
    TIMESTAMPTZ initialized_at
  }
  EXECUTOR_EPOCHS {
    BIGINT epoch PK
    TEXT holder_id
    TIMESTAMPTZ acquired_at
    TIMESTAMPTZ lease_expires_at
    TIMESTAMPTZ released_at
    TEXT state
  }
  EXECUTOR_FENCE {
    BOOLEAN singleton_id PK
    BIGINT current_epoch FK
    TIMESTAMPTZ updated_at
  }
  CONTROLLER_RUNS {
    UUID run_id PK
    UUID owner_instance_id FK
    BIGINT executor_epoch FK
    TIMESTAMPTZ started_at
    TIMESTAMPTZ ended_at
    TEXT state
  }
  CLUSTER_IDENTITIES {
    UUID cluster_identity_id PK
    TEXT identity_scheme
    TEXT identity_digest
    TEXT endpoint_digest
    TEXT ca_or_spki_digest
    TEXT kube_system_uid
    TIMESTAMPTZ first_seen_at
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
    UUID run_id FK
    UUID cluster_identity_id FK
    TEXT kubeconfig_digest
    TEXT context_label
    TEXT capability
    TEXT credential_ref
    TEXT session_digest UK
    TIMESTAMPTZ captured_at
    TIMESTAMPTZ valid_until
  }
  TRUST_EPOCHS {
    BIGINT trust_epoch PK
    BIGINT previous_epoch FK
    TEXT policy_digest
    TEXT cause
    TIMESTAMPTZ created_at
  }
  TRUST_STATE {
    BOOLEAN singleton_id PK
    BIGINT current_epoch FK
    BOOLEAN emergency_lockdown
    TIMESTAMPTZ updated_at
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    TEXT artifact_digest
    UUID trust_policy_id
    BIGINT trust_policy_version
    BIGINT trust_epoch FK
    TEXT verdict
    TIMESTAMPTZ valid_until
    TEXT authorization_digest UK
  }
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
    TEXT intent_stream_key
    UUID owner_instance_id FK
    UUID cluster_identity_id FK
    TEXT namespace
    TEXT workload_api_group
    TEXT workload_resource
    TEXT workload_name
    TEXT container_name
    TEXT payload_digest
    TEXT artifact_digest
    UUID artifact_authorization_id FK
    TEXT guard_policy_digest
    TIMESTAMPTZ accepted_at
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
    UUID cluster_identity_id FK
    TEXT api_group
    TEXT api_resource
    TEXT namespace
    TEXT name
  }
  DEPLOYMENT_PLANS {
    UUID plan_id PK
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    TEXT strategy
    TEXT canonicalization_version
    TEXT plan_digest
    TEXT inventory_digest
    TIMESTAMPTZ created_at
  }
  PLAN_RESOURCES {
    UUID plan_id PK,FK
    INTEGER ordinal PK
    UUID resource_id FK
    TEXT intended_effect
    TEXT manifest_digest
    UUID requested_owner_id FK
    TEXT field_manager
    TEXT preflight_status
    TEXT expected_uid
    TEXT expected_resource_version
    TEXT mutation_scope_digest
  }

  OWNER_INSTANCES ||--o| STORE_METADATA : "identifies"
  OWNER_INSTANCES ||--o{ CONTROLLER_RUNS : "starts"
  EXECUTOR_EPOCHS ||--o{ CONTROLLER_RUNS : "fences"
  EXECUTOR_EPOCHS ||--o| EXECUTOR_FENCE : "current"
  CONTROLLER_RUNS ||--o{ KUBE_SESSIONS : "captures"
  CLUSTER_IDENTITIES ||--o{ KUBE_SESSIONS : "verifies"
  TRUST_EPOCHS ||--o| TRUST_STATE : "current"
  TRUST_EPOCHS ||--o{ ARTIFACT_AUTHORIZATIONS : "authorizes_at"
  OWNER_INSTANCES ||--o{ ACCEPTED_INTENTS : "accepts"
  CLUSTER_IDENTITIES ||--o{ ACCEPTED_INTENTS : "targets"
  ARTIFACT_AUTHORIZATIONS ||--o{ ACCEPTED_INTENTS : "authorizes_artifact"
  CLUSTER_IDENTITIES ||--o{ RESOURCE_IDENTITIES : "contains"
  ACCEPTED_INTENTS ||--o{ DEPLOYMENT_PLANS : "exact_revision"
  KUBE_SESSIONS ||--o{ DEPLOYMENT_PLANS : "binds_session"
  DEPLOYMENT_PLANS ||--o{ PLAN_RESOURCES : "inventories"
  RESOURCE_IDENTITIES ||--o{ PLAN_RESOURCES : "addresses"
  OWNER_INSTANCES ||--o{ PLAN_RESOURCES : "requested_owner"
```


<a id="диаграмма-13--данные-эксперимента"></a>

### Diagram 13 - Experimental data

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  RECOVERY_EPISODES {
    UUID episode_id PK
  }
  OBSERVATIONS {
    UUID observation_id PK
    UUID episode_id FK
    TEXT observation_digest UK
  }
  GUARD_DECISIONS {
    UUID guard_decision_id PK
    UUID attempt_id FK,UK
    UUID observation_id FK
    TEXT action_digest
    TEXT decision_digest UK
  }
  OPERATIONS {
    UUID operation_id PK
    UUID episode_id FK
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT schema_version
    TEXT content_digest
  }
  EXPERIMENT_MANIFESTS {
    UUID experiment_manifest_id PK
    UUID episode_id FK,UK
    TEXT controller_build_digest
    TEXT policy_assignment_digest
    TEXT fault_scenario_digest
    TEXT environment_digest
    TEXT kubernetes_version
    TEXT cohort_id
    UUID evidence_id FK
    TIMESTAMPTZ created_at
  }
  PLANNER_DECISIONS {
    UUID planner_decision_id PK
    UUID episode_id FK
    UUID observation_id FK
    BIGINT decision_no
    TEXT requested_planner_kind
    TEXT effective_planner_kind
    TEXT fallback_reason
    TEXT planner_digest
    TEXT feature_extractor_digest
    TEXT feature_vector_digest
    TEXT candidate_generator_digest
    TEXT behavior_policy_digest
    BIGINT random_seed
    TEXT rng_algorithm
    BIGINT rng_counter
    TIMESTAMPTZ decided_at
  }
  PLANNER_CANDIDATES {
    UUID planner_decision_id PK,FK
    UUID candidate_id PK
    INTEGER ordinal
    TEXT action
    TEXT action_digest
    TEXT route
    BOOLEAN is_masked
    TEXT mask_policy_digest
    TEXT mask_reason
    UUID mask_evidence_id FK
    INTEGER behavior_probability_ppm
    INTEGER expected_success_ppm
    BIGINT expected_cost_microunits
    BIGINT score_microunits
  }
  PLANNER_CHOICES {
    UUID planner_decision_id PK,FK
    UUID candidate_id FK
    TEXT candidate_set_digest
    INTEGER candidate_count
    TEXT probability_semantics
    TEXT choice_reason
    TIMESTAMPTZ chosen_at
  }
  GUARD_PLANNER_BINDINGS {
    UUID guard_decision_id PK,FK
    UUID planner_decision_id FK,UK
    UUID candidate_id FK
    TIMESTAMPTZ bound_at
  }
  PLANNER_OUTCOMES {
    UUID planner_decision_id PK,FK
    UUID candidate_id FK
    UUID operation_id FK,UK
    TEXT terminal_outcome
    BOOLEAN success
    BIGINT latency_ms
    BIGINT observed_cost_microunits
    BIGINT contacts_count
    BIGINT leakage_units
    TEXT reward_schema_version
    BIGINT reward_microunits
    BIGINT horizon_ms
    BOOLEAN is_censored
    UUID evidence_id FK
    TIMESTAMPTZ recorded_at
  }

  RECOVERY_EPISODES ||--o| EXPERIMENT_MANIFESTS : "fixes_experiment"
  EVIDENCE_OBJECTS ||--o{ EXPERIMENT_MANIFESTS : "manifest_payload"
  RECOVERY_EPISODES ||--o{ OBSERVATIONS : "knowledge"
  RECOVERY_EPISODES ||--o{ PLANNER_DECISIONS : "decision_points"
  OBSERVATIONS ||--o{ PLANNER_DECISIONS : "exact_input"
  PLANNER_DECISIONS ||--o{ PLANNER_CANDIDATES : "full_distribution"
  EVIDENCE_OBJECTS o|--o{ PLANNER_CANDIDATES : "mask_evidence"
  PLANNER_DECISIONS ||--o| PLANNER_CHOICES : "finalizes_once"
  PLANNER_CANDIDATES ||--o| PLANNER_CHOICES : "chosen_candidate"
  GUARD_DECISIONS ||--o| GUARD_PLANNER_BINDINGS : "final_check"
  PLANNER_CHOICES ||--o| GUARD_PLANNER_BINDINGS : "binds_exact_choice"
  PLANNER_CHOICES ||--o| PLANNER_OUTCOMES : "observed_result"
  OPERATIONS ||--o| PLANNER_OUTCOMES : "execution"
  EVIDENCE_OBJECTS ||--o{ PLANNER_OUTCOMES : "outcome_evidence"
```


<a id="диаграмма-14--write-ahead-граница"></a>

### Diagram 14 - Write-ahead boundary

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant C as OperationCoordinator
  participant W as PostgreSQL transaction
  participant F as Executor Fence
  participant O as operations/effects
  participant A as effect_attempts
  participant G as guard_decisions
  participant B as budgets
  participant E as ExecutorPEP
  participant R as Clock / Session / Precondition Ports
  participant X as External API

  C->>W: Begin transaction and lock aggregate/fence rows FOR UPDATE
  W->>F: assert current executor lease/epoch and trust epoch
  F-->>W: current / conflict
  W->>O: lookup by (idempotency_version, idempotency_key)
  alt existing operation + same request_digest
    O-->>W: return existing operation, no new effect
    W-->>C: COMMIT idempotent result
  else existing key + different request_digest
    O-->>W: IdempotencyConflict
    W-->>C: ROLLBACK, fail closed
  else new logical request
    W->>O: insert operation + canonical effect linked to exact plan
    W->>A: assert no unresolved attempt, insert PROPOSED attempt
    W->>G: insert immutable GuardDecision bound to exact digests
    W->>B: reserve all budget dimensions conditionally
    alt any budget or epoch check fails
      B-->>W: constraint/conflict
      W-->>C: ROLLBACK, no external effect
    else all checks pass
      W->>A: transition PROPOSED → RESERVED
      W->>O: transition operation PROPOSED → ACTIVE
      W-->>C: COMMIT
      C->>E: prepare AuthorizedCommand
      E->>R: revalidate clock, decision expiry, capability,<br/>cluster identity and exact server precondition
      alt any PEP input changed
        R-->>E: mismatch / expired / uncertain
        E->>W: terminal refusal before dispatch
      else all PEP checks pass
        R-->>E: valid
        E->>W: Begin transaction and lock attempt/fence rows FOR UPDATE
        W->>F: recheck lease/epoch + current trust epoch
        W->>A: RESERVED → EXECUTING,<br/>dispatch_status=may_have_been_sent
        W-->>E: COMMIT conservative dispatch marker
        E->>X: external request only after both commits
        alt crash before external request
          Note over E,X: Store says may have been sent<br/>Outcome conservatively INDETERMINATE
        else response received
          X-->>E: response
          E->>W: persist receipt + VERIFYING/terminal transition
        else timeout/disconnect
          E->>W: persist INDETERMINATE, budget remains consumed/reserved
        end
      end
    end
  end
```


<a id="диаграмма-15--трассируемость-h1h2"></a>

### Diagram 15 - Traceability H1/H2

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart LR
  h1["H1: Guarded policy preserves<br/>safety invariants under selective failures"]:::hyp
  h2["H2: learned observation policy improves success-at-H<br/>(primary), time/cost/contacts are secondary"]:::hyp

  subgraph mechanisms["Architecture mechanisms"]
    owner["Prior trusted binding + fresh pre-read<br/>conditional create/update split"]
    cluster["Pinned cluster identity<br/>revalidated before mutation"]
    guard["Guard PDP + typed<br/>AuthorizedCommand"]
    fsm["EffectAttempt FSM<br/>current absence ≠ historical no-effect"]
    store["Write-ahead journal<br/>store_uuid + epoch"]
    budget["Persistent attempt/cost/contact budgets"]
    planner["Fixed / random / tuned rules / learned advisor<br/>same Guard and masked candidate set"]
    witness["Independent Witness<br/>ExecutorCannotAttestOwnEffect"]
    challenge["Challenge-bound evidence<br/>nonce + server-side expiry"]
  end

  subgraph evidence["Evidence and tests"]
    tOwn["Ownership/race tests<br/>foreign workload unchanged"]
    tID["Cluster substitution tests"]
    tCrash["Crash-window + reconciliation tests"]
    tBudget["Concurrent budget reservation tests"]
    model["TLA + NoBlindRedispatch <br/> in arbitrary behavior of Advisor"]
    mutant["Mutant model with weakened invariant: <br/> TLC must find a counterexample"]
    tWitness["SQL metadata tests 11/11 + 22/22 on 12.09 snapshot;<br/>Go Ed25519 vectors + forged-check PEP test pending"]
    tPEP["I31: verify at use site · revocation quarantine ·<br/>rotation blocks mutation · attestation offline check (Go pending)"]
    experiment["Paired scenarios, preregistered horizon H,<br/>episode = independent unit, seeds + ablations"]
    metrics["PRIMARY: success-at-H<br/>SECONDARY: downtime · cost · contacts · latency"]
  end

  h1 --> owner & cluster & guard & fsm & store & budget & witness & challenge
  h2 --> planner & budget & store
  owner --> tOwn
  cluster --> tID
  fsm & store --> tCrash
  budget --> tBudget
  guard & fsm --> model --> mutant
  witness & challenge --> tWitness --> tPEP
  planner & store --> experiment --> metrics

  inv["Invariants: I01-I22 · I23 caller cannot declare terminal outcome<br/>I24 scope reassignment exclusivity · I28 executor cannot authorize or attest its own effect<br/>I29 freshness by challenge window, not by presenter clock<br/>I30 safety independent of Advisor behaviour<br/>I31 signed evidence at use site<br/>NoBlindRedispatch · EvidenceRequiredForSuccess"]:::inv
  h1 --> inv
  inv --> owner & guard & fsm & witness & challenge & planner
  h1 --> claim1["Claim from stated assumptions + invariant argument and model checking<br/>zero observed violations are empirical support, not proof;<br/>refinement between TLA+, DDL and Go is asserted by traceability, not proved"]:::result
  h2 --> claim2["Claim from measured effect size + CI;<br/>negative result remains valid"]:::result
  metrics --> claim2
  tOwn & tID & tCrash & tBudget & model & mutant & tWitness --> claim1

  classDef hyp fill:#e8ddff,stroke:#6844a3,color:#24143b,stroke-width:2px;
  classDef result fill:#dff3e7,stroke:#29734a,color:#163b28,stroke-width:2px;
  classDef inv fill:#fff8dc,stroke:#9a7a1f,color:#382e0d,stroke-width:2px;
```


<a id="диаграмма-16--execution-и-audit-er"></a>

### Diagram 16 - Execution and audit ER

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
  }
  DEPLOYMENT_PLANS {
    UUID plan_id PK
  }
  RECOVERY_EPISODES {
    UUID episode_id PK
  }
  EXECUTOR_EPOCHS {
    BIGINT epoch PK
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
  }
  OBSERVATIONS {
    UUID observation_id PK
  }
  GUARD_POLICY_ARTIFACTS {
    UUID policy_id PK
    TEXT policy_digest UK
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT schema_version
    TEXT content_digest
  }
  TRUST_EPOCHS {
    BIGINT trust_epoch PK
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    BIGINT trust_epoch FK
    TEXT verdict
    TIMESTAMPTZ valid_until
  }
  OPERATIONS {
    UUID operation_id PK
    TEXT idempotency_version
    TEXT idempotency_key
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    UUID episode_id FK
    TEXT action
    TEXT request_digest
    TEXT desired_effect_digest
    TEXT state
    BIGINT created_epoch FK
  }
  OPERATION_TRANSITIONS {
    UUID operation_id PK,FK
    BIGINT seq PK
    TEXT from_state
    TEXT to_state
    TEXT event_code
    TEXT reason_code
    BIGINT actor_epoch FK
    UUID evidence_id FK
  }
  EFFECTS {
    UUID effect_id PK
    UUID operation_id FK
    UUID plan_id FK
    INTEGER effect_no
    TEXT effect_type
    UUID resource_id FK
    TEXT fingerprint_version
    TEXT effect_fingerprint
    TEXT expected_binding_digest
    TEXT expected_uid
    TEXT expected_resource_version
    TEXT state
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
    UUID effect_id FK
    INTEGER attempt_no
    BIGINT executor_epoch FK
    TEXT state
    TEXT dispatch_status
    TEXT observed_effect_status
  }
  ATTEMPT_TRANSITIONS {
    UUID attempt_id PK,FK
    BIGINT seq PK
    TEXT from_state
    TEXT to_state
    TEXT event_code
    TEXT reason_code
    BIGINT actor_epoch FK
  }
  GUARD_DECISIONS {
    UUID guard_decision_id PK
    UUID attempt_id FK,UK
    UUID observation_id FK
    UUID policy_id FK
    BIGINT trust_epoch FK
    UUID artifact_authorization_id FK
    TEXT decision
    TEXT plan_digest
    TEXT action_digest
    TEXT session_digest
    TEXT target_precondition_digest
    TEXT decision_digest UK
    BIGINT executor_epoch FK
    TIMESTAMPTZ valid_until
  }
  EFFECT_RECEIPTS {
    UUID receipt_id PK
    UUID attempt_id FK
    INTEGER ordinal
    TEXT receipt_kind
    TEXT outcome
    TEXT observed_effect_status
    TEXT target_uid
    TEXT target_resource_version
    TEXT schema_version
    TEXT envelope_digest
    UUID evidence_id FK
  }

  ACCEPTED_INTENTS ||--o{ OPERATIONS : "exact_revision"
  KUBE_SESSIONS ||--o{ OPERATIONS : "scopes"
  RECOVERY_EPISODES ||--o{ OPERATIONS : "groups"
  EXECUTOR_EPOCHS ||--o{ OPERATIONS : "creates"
  OPERATIONS ||--o{ OPERATION_TRANSITIONS : "history"
  EXECUTOR_EPOCHS ||--o{ OPERATION_TRANSITIONS : "records"
  EVIDENCE_OBJECTS o|--o{ OPERATION_TRANSITIONS : "supports"
  OPERATIONS ||--o{ EFFECTS : "consists_of"
  DEPLOYMENT_PLANS ||--o{ EFFECTS : "exact_plan"
  RESOURCE_IDENTITIES ||--o{ EFFECTS : "target"
  EFFECTS ||--o{ EFFECT_ATTEMPTS : "retries_as_attempts"
  EXECUTOR_EPOCHS ||--o{ EFFECT_ATTEMPTS : "dispatches"
  EFFECT_ATTEMPTS ||--o{ ATTEMPT_TRANSITIONS : "history"
  EXECUTOR_EPOCHS ||--o{ ATTEMPT_TRANSITIONS : "records"
  EFFECT_ATTEMPTS ||--o| GUARD_DECISIONS : "requires_before_reserve"
  OBSERVATIONS ||--o{ GUARD_DECISIONS : "exact_input"
  GUARD_POLICY_ARTIFACTS ||--o{ GUARD_DECISIONS : "evaluates_with"
  TRUST_EPOCHS ||--o{ ARTIFACT_AUTHORIZATIONS : "scopes"
  TRUST_EPOCHS ||--o{ GUARD_DECISIONS : "rechecked_before_dispatch"
  ARTIFACT_AUTHORIZATIONS o|--o{ GUARD_DECISIONS : "authorizes_artifact"
  EXECUTOR_EPOCHS ||--o{ GUARD_DECISIONS : "fences"
  EFFECT_ATTEMPTS ||--o{ EFFECT_RECEIPTS : "observations"
  EVIDENCE_OBJECTS o|--o{ EFFECT_RECEIPTS : "payload"
```


<a id="диаграмма-17--recovery-и-evidence-er"></a>

### Figure 17 - Recovery and evidence ER

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
  }
  OWNER_INSTANCES {
    UUID owner_instance_id PK
  }
  OPERATIONS {
    UUID operation_id PK
    UUID episode_id FK
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
  }
  EFFECT_RECEIPTS {
    UUID receipt_id PK
    UUID attempt_id FK
    UUID evidence_id FK
  }
  RECOVERY_EPISODES {
    UUID episode_id PK
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    TIMESTAMPTZ started_at
    TIMESTAMPTZ deadline_at
    TIMESTAMPTZ ended_at
    TEXT state
    BIGINT random_seed
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT evidence_kind
    TEXT schema_version
    TEXT content_digest
    TEXT storage_ref
    TIMESTAMPTZ created_at
    TIMESTAMPTZ retain_until
  }
  OBSERVATIONS {
    UUID observation_id PK
    UUID episode_id FK
    UUID kube_session_id FK
    UUID resource_id FK
    BIGINT sequence_no
    TEXT observation_digest UK
    TEXT freshness
    TEXT target_health
    TEXT clock_status
    UUID evidence_id FK
    TIMESTAMPTZ observed_at
    TIMESTAMPTZ stale_after
  }
  BUDGET_ACCOUNTS {
    UUID budget_id PK
    UUID episode_id FK
    TEXT budget_kind
    BIGINT limit_value
    BIGINT reserved_value
    BIGINT consumed_value
    BIGINT version
  }
  BUDGET_RESERVATIONS {
    UUID budget_reservation_id PK
    UUID budget_id FK
    UUID attempt_id FK
    BIGINT amount
    TEXT state
    TIMESTAMPTZ reserved_at
    TIMESTAMPTZ finalized_at
  }
  COOLDOWNS {
    UUID episode_id PK,FK
    TEXT action_key PK
    TIMESTAMPTZ until_at
    UUID set_by_attempt_id FK
    TEXT policy_digest
  }
  WITNESS_KEYS {
    UUID witness_key_id PK
    TEXT public_material_digest UK
    TEXT status
    BIGINT trust_epoch FK
    TIMESTAMPTZ not_before
    TIMESTAMPTZ not_after
  }
  OBSERVATION_REQUESTS {
    UUID observation_request_id PK
    UUID attempt_id FK
    UUID resource_id FK
    TEXT nonce UK
    TEXT observation_profile
    TEXT predicate_version
    BIGINT trust_epoch FK
    BIGINT continuity_epoch
    TIMESTAMPTZ issued_at
    TIMESTAMPTZ expires_at
    TEXT state
  }
  VERIFICATION_EVIDENCE {
    UUID verification_id PK
    UUID operation_id FK
    UUID receipt_id FK
    UUID resource_id FK
    UUID artifact_authorization_id FK
    UUID observation_request_id FK
    UUID witness_key_id FK
    TEXT nonce
    TEXT witness_signature_digest UK
    TEXT desired_state_status
    TEXT effect_history_status
    TEXT resource_presence
    TEXT verdict
    TEXT predicate_version
    TEXT expected_digest
    TEXT actual_digest
    TEXT target_uid
    TEXT target_resource_version
    UUID evidence_id FK
    TIMESTAMPTZ witness_observed_at
    TIMESTAMPTZ received_at
  }
  EVIDENCE_SIGNATURE_CHECKS {
    UUID verification_id PK
    UUID witness_key_id FK
    TEXT checked_content_digest
    TEXT checked_key_material_digest
    TEXT result
    TEXT canonicalization_version
    TEXT trust_bundle_digest
    BIGINT trust_epoch FK
    TIMESTAMPTZ checked_at
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    BIGINT trust_epoch FK
    TEXT verdict
  }
  RESOURCE_BINDINGS {
    UUID binding_id PK
    UUID resource_id FK
    UUID owner_instance_id FK
    UUID artifact_authorization_id FK
    TEXT uid
    TEXT resource_version
    BIGINT generation
    TEXT container_name
    TEXT owner_marker
    TEXT field_manager
    TEXT binding_digest UK
    UUID established_by_operation FK
    UUID last_verification_id FK
    TEXT state
  }

  ACCEPTED_INTENTS ||--o{ RECOVERY_EPISODES : "exact_revision"
  KUBE_SESSIONS ||--o{ RECOVERY_EPISODES : "scopes"
  RECOVERY_EPISODES o|--o{ OPERATIONS : "groups"
  RECOVERY_EPISODES o|--o{ OBSERVATIONS : "knowledge"
  KUBE_SESSIONS ||--o{ OBSERVATIONS : "captures"
  RESOURCE_IDENTITIES o|--o{ OBSERVATIONS : "describes"
  EVIDENCE_OBJECTS o|--o{ OBSERVATIONS : "payload"
  RECOVERY_EPISODES ||--o{ BUDGET_ACCOUNTS : "limits"
  BUDGET_ACCOUNTS ||--o{ BUDGET_RESERVATIONS : "ledger"
  EFFECT_ATTEMPTS ||--o{ BUDGET_RESERVATIONS : "consumes"
  RECOVERY_EPISODES ||--o{ COOLDOWNS : "persists"
  EFFECT_ATTEMPTS ||--o{ COOLDOWNS : "sets"
  EFFECT_ATTEMPTS ||--o{ EFFECT_RECEIPTS : "yields"
  EVIDENCE_OBJECTS o|--o{ EFFECT_RECEIPTS : "payload"
  OPERATIONS ||--o{ VERIFICATION_EVIDENCE : "proves"
  EFFECT_RECEIPTS o|--o{ VERIFICATION_EVIDENCE : "source"
  RESOURCE_IDENTITIES o|--o{ VERIFICATION_EVIDENCE : "verifies"
  EVIDENCE_OBJECTS ||--o{ VERIFICATION_EVIDENCE : "durable_proof"
  ARTIFACT_AUTHORIZATIONS ||--o{ VERIFICATION_EVIDENCE : "authorizes"
  EFFECT_ATTEMPTS ||--o{ OBSERVATION_REQUESTS : "challenges"
  RESOURCE_IDENTITIES ||--o{ OBSERVATION_REQUESTS : "targets"
  OBSERVATION_REQUESTS ||--|| VERIFICATION_EVIDENCE : "answered_once"
  WITNESS_KEYS ||--o{ VERIFICATION_EVIDENCE : "signs"
  VERIFICATION_EVIDENCE ||--o| EVIDENCE_SIGNATURE_CHECKS : "checked_once"
  WITNESS_KEYS ||--o{ EVIDENCE_SIGNATURE_CHECKS : "checked_key"
  RESOURCE_IDENTITIES ||--o{ RESOURCE_BINDINGS : "current_projection"
  OWNER_INSTANCES ||--o{ RESOURCE_BINDINGS : "owns"
  ARTIFACT_AUTHORIZATIONS ||--o{ RESOURCE_BINDINGS : "authorizes_artifact"
  OPERATIONS ||--o{ RESOURCE_BINDINGS : "establishes"
  VERIFICATION_EVIDENCE ||--o{ RESOURCE_BINDINGS : "last_proof"
```


<a id="диаграмма-18--guarded-artifact-acquisition"></a>

### Chart 18 - Guarded artifact acquisition

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant D as DeployUseCase
  participant A as ArtifactAcquisitionUseCase
  participant O as Observer
  participant P as PlanBuilder
  participant G as GuardPDP
  participant C as OperationCoordinator
  participant S as OperationStore
  participant E as ExecutorPEP
  participant T as TransportPort
  participant R as OCI Registry / Trust Service
  participant V as ArtifactVerifier

  D->>A: obtain evidence for repository@digest
  A->>O: observe route, clock, budgets and cached evidence
  O-->>A: fresh Observation
  A->>P: build ArtifactFetchPlan for one endpoint/route
  P-->>A: canonical plan, actionDigest and contact budget delta
  A->>G: decide exact fetch plan
  alt Deny or NoOp
    G-->>A: terminal decision
    A->>C: recordTerminalDecision
    C->>S: atomic Operation + Effect + terminal Attempt + decision
    A-->>D: denied or cache-only evidence
  else Allow
    G-->>A: Allow with session/route/expiry digests
    A->>C: reserve exact effect
    C->>S: atomic Operation + artifact_fetch Effect + Attempt + budgets + decision
    S-->>C: RESERVED
    C->>E: AuthorizedCommand
    E->>E: recheck lease/epoch, trust epoch, expiry, clock and allowed route
    alt recheck fails
      E->>S: terminal refusal before contact
      E-->>A: no network effect
    else valid
      E->>S: persist may-have-been-sent marker and consume contact budget
      E->>T: exactly one GET for pinned digest
      T->>R: one network attempt
      alt response with bytes/proof
        R-->>T: response
        T-->>E: response envelope
        E->>S: immutable receipt
        E->>V: verify digest, signer identity, issuer, policy version and transparency proof
        V-->>E: ArtifactAuthorization(allow/deny, trustEpoch, validUntil, evidence)
        E->>S: terminal transition plus immutable authorization/evidence
        E-->>A: current ArtifactAuthorization or rejection
      else timeout or disconnect
        R--xT: response unknown
        T--xE: unknown
        E->>S: INDETERMINATE, contact budget remains consumed
        E-->>A: only Observe, Wait or Reconcile
      end
    end
    A-->>D: immutable ArtifactAuthorization or non-success status
  end

  Note over E,T: Transport performs one attempt only<br/>A route change, trust-service lookup or retry is a new Guarded Effect
```


<a id="диаграмма-19--gof-state"></a>

### Figure 19 - GoF State

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"}}}%%
classDiagram
  direction LR

  class EffectAttemptContext {
    <<Context>>
    +AttemptID id
    +AttemptState state
    +DispatchStatus dispatchStatus
    +ObservedEffectStatus effectStatus
    +handle(Event, Facts) TransitionResult
  }
  class AttemptState {
    <<interface State>>
    +code() AttemptStateCode
    +handle(Event, Facts) TransitionResult
  }
  class ProposedState
  class ReservedState
  class ExecutingState
  class VerifyingState
  class IndeterminateState
  class ReconcilingState
  class TerminalState
  class TransitionResult {
    <<value object>>
    +AttemptStateCode next
    +StoreMutation[] mutations
    +bool externalEffectAllowed
    +ReasonCode reason
  }
  class Event {
    <<sealed value>>
    GuardAllow
    GuardDeny
    DispatchCommitted
    ResponseReceived
    Timeout
    EvidenceMatched
    CurrentAbsenceObserved
    NoEffectProven
  }
  class TransitionTable {
    <<domain invariant>>
    +validate(from, event, facts, to) bool
  }

  EffectAttemptContext *-- AttemptState : current
  EffectAttemptContext --> Event : receives
  AttemptState --> TransitionResult : returns
  EffectAttemptContext --> TransitionTable : validates and persists atomically
  AttemptState <|.. ProposedState
  AttemptState <|.. ReservedState
  AttemptState <|.. ExecutingState
  AttemptState <|.. VerifyingState
  AttemptState <|.. IndeterminateState
  AttemptState <|.. ReconcilingState
  AttemptState <|.. TerminalState

  note for EffectAttemptContext "GoF State is only responsible for valid transitions and recording commands. The guard remains stateless PDP."
  note for AttemptState "In Go, concrete states can be immutable singleton values; persistent state code remains canonical."
  note for TransitionResult "externalEffectAllowed =true is only possible after Allow, atomic reserve and PEP rechecks."
```


<a id="диаграмма-20--компактная-архитектура"></a>

### Diagram 20 - Compact architecture

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"15px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart TB
  input["CLI / Jenkins / Argo CD / Flux / ControllerLoop<br/>driving adapters"]

  subgraph application["Application layer — orchestration"]
    usecases["Deploy · Recover · Guarded Artifact Acquisition"]
    coordinator["OperationCoordinator<br/>write-ahead transactions"]
  end

  subgraph domain["Pure domain core"]
    target["TargetResolver<br/>Absent · OwnedSnapshot · Deny"]
    plan["ActionPlan + RecoveryPolicy<br/>&lt;&lt;Strategy&gt;&gt;"]
    guard["GuardPDP<br/>exact decision, stateless"]
    fsm["EffectAttemptContext<br/>&lt;&lt;State&gt;&gt;"]
  end

  subgraph enforcement["Policy enforcement"]
    command["AuthorizedCommand<br/>&lt;&lt;Command&gt;&gt;"]
    pep["ExecutorPEP <br/> lease/epoch · trust epoch · expiry · identity <br/> does not produce evidence"]
  end

  subgraph attestation["Independent attestation"]
    witness["WitnessService<br/>own key · read-only credential"]
    reconciler["Reconciler <br/> classifies accepted evidence"]
    witness --> reconciler
  end

  subgraph ports["Consumer-owned ports"]
    store[[OperationStore]]
    trustState[[TrustState]]
    observe[[Observe capability]]
    mutate[[MutateOwned capability]]
    transport[[Single-attempt Transport]]
    evidence[[ArtifactVerifier]]
    witnessP[[WitnessEvidence]]
  end

  subgraph adapters["Driven adapters"]
    postgres[("Isolated PostgreSQL<br/>private endpoint · mTLS · scoped roles")]
    kube["Kubernetes API adapters<br/>separate RBAC handles"]
    networkAdapter["User-selected direct/Tor adapter<br/>no hidden fallback"]
  end

  input --> usecases
  usecases --> target --> plan --> guard
  usecases --> coordinator --> fsm
  guard --> command --> pep
  coordinator --> store
  pep --> observe & mutate & transport & trustState
  usecases --> evidence
  coordinator --> witnessP --> witness
  reconciler --> coordinator
  kube -. read-only .-> witness
  postgres -. implements .-> store & trustState
  kube -. implements .-> observe & mutate
  networkAdapter -. implements .-> transport

  deny["No direct Planner→Executor<br/>No Observe→Bootstrap<br/>No hidden retry/fallback<br/>No Executor-produced evidence"]:::deny
  domain -. forbidden shortcuts .-> deny

  classDef deny fill:#ffe0e0,stroke:#9b2c2c,color:#471414,stroke-dasharray: 5 4;
  style application fill:#e7efff,stroke:#3e63a8
  style domain fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  style enforcement fill:#f0e8ff,stroke:#6844a3
  style ports fill:#fff8dc,stroke:#9a7a1f
  style adapters fill:#f3f3f3,stroke:#777
  style attestation fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
```


<a id="диаграмма-21--модель-угроз-и-отказов"></a>

### Diagram 21 - Threat and failure model

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart LR
  subgraph assumptions["Trusted assumptions"]
    host["Controller runtime and expected<br/>store_uuid are trusted"]
    database["Isolated PostgreSQL host, mTLS identity<br/>and least-privilege role behave as specified"]
    crypto["Initial trust roots and verification<br/>implementation are trusted"]
    api["Kubernetes authentication, RBAC<br/>and API-server preconditions work as specified"]
  end

  system["pipeline-tool A′<br/>safety boundary"]:::system

  subgraph faults["In scope — must fail safely"]
    net["Network drop · delay · disconnect<br/>and lost response"]
    crash["Process crash in every<br/>write-ahead / dispatch window"]
    target["Concurrent change, delete or recreate<br/>same name with new UID"]
    config["Kubeconfig context remapped<br/>to another endpoint/CA"]
    stale["Stale/unknown observation<br/>or uncertain clock"]
    artifact["Wrong digest, invalid signature<br/>or malformed artifact"]
    key["Detected signer-key compromise<br/>or signer identity revocation"]
    advisor["Advisor offers arbitrary, <br/> erroneous or hostile action"]
    evstale["Evidence is outdated, replayed by <br/> or tied to another attempt/target"]
    nonceburn["Counterfeit filings could cost nonce <br/> and re-surveillance budget"]
    wcred["DB credential Witness <br/> false evidence without valid-check does not allow binding"]
    cdb["Fake string valid via DB credential Controller <br/> PEP must refuse to mutate, false status remains a risk"]
  end

  subgraph adversary["Competing actor model"]
    writer["May change/delete/recreate workload<br/>and may copy visible owner marker"]
    protection["Marker alone never proves ownership<br/>prior trusted binding + UID/RV + fresh evidence required"]
    writer --> protection
  end

  subgraph shielded["Untrusted components inside the boundary"]
    adv2["Learned Advisor <br/>: arbitrary behavior allowed by threat model"]
    shield["Candidates disguise themselves before a call, decision rechecked Guard, <br/> terminal transition requires accepted evidence"]
    exec2["Executor <br/> can not show its own effect"]
    adv2 --> shield
    exec2 --> shield
  end

  subgraph out["Explicitly out of scope"]
    compromise["Compromised controller host, DB host/superuser<br/>or active Kubernetes credential"]
    controlplane["Compromised Kubernetes control plane<br/>or broken RBAC/admission guarantees"]
    breakcrypto["Cryptographic primitive break<br/>or compromise of every independent trust root"]
    ha["Multi-writer HA, node-loss recovery<br/>and exactly-once external effects"]
  end

  assumptions --> system
  faults --> system
  protection --> system
  shield --> system
  system --> safety["Required result<br/>foreign/replaced workload is never mutated<br/>unknown outcome is never blindly retried<br/>safety holds for any Advisor behaviour"]:::result
  out -. limits the claim .-> safety

  classDef system fill:#dceeff,stroke:#245b85,color:#14212b,stroke-width:2px;
  classDef result fill:#dff3e7,stroke:#29734a,color:#163b28,stroke-width:2px;
  style assumptions fill:#e6f7ef,stroke:#207a55
  style faults fill:#fff2c7,stroke:#8f7118
  style adversary fill:#ffe0e0,stroke:#9b2c2c
  style out fill:#eeeeee,stroke:#777,stroke-dasharray: 5 4
  style shielded fill:#f0e8ff,stroke:#6844a3
```


<a id="диаграмма-22--масштабируемый-control-plane--product-target"></a>

### Diagram 22 - Scalable control plane - PRODUCT TARGET

Source: Report 13.09; status changed ADR from 29.09 on PRODUCT TARGET. The scheme is not a verified implementation.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  clients["CLI · CI · UI"]

  subgraph edge["Versioned application boundary"]
    api["Command API<br/>ControlDomainID · WorkloadID · API version"]
    auth["Identity / domain context"]
  end

  subgraph control["Stateless control plane"]
    controller["Controller / Reconciler<br/>Rollout → Placement Operations"]
    planner["CandidateGenerator + Guard + Recovery Agent<br/>typed candidates · ABSTAIN"]
    dispatcher["Scoped Dispatcher<br/>LeasePort(scopeID)"]
  end

  subgraph data["Authoritative metadata plane"]
    postgres[("PostgreSQL<br/>domain-scoped state · scoped leases<br/>versioned effects · lineage")]
    replica[("Export / read replica<br/>research and reporting")]
  end

  subgraph payload["Content-addressed evidence plane"]
    objects[("Object storage<br/>receipts · traces · features · models")]
    worm[("Independent WORM<br/>audit anchors · continuity witness")]
  end

  subgraph workers["Horizontally scalable execution plane"]
    w1["Executor worker A<br/>advertised protocol versions"]
    w2["Executor worker B<br/>advertised protocol versions"]
    wn["Executor worker N<br/>advertised protocol versions"]
  end

  subgraph targets["Placements"]
    c1["Kubernetes cluster A<br/>scoped credentials"]
    c2["Kubernetes cluster B<br/>scoped credentials"]
    cn["Kubernetes cluster N<br/>scoped credentials"]
  end

  clients --> api
  auth --> api --> controller
  controller --> planner --> dispatcher
  controller <-->|small transactional rows| postgres
  dispatcher <-->|acquire scope lease + write-ahead| postgres
  postgres --> replica
  postgres -->|digests + refs| objects
  postgres -->|hash-chain checkpoint| worm
  dispatcher -->|AuthorizedCommand<br/>one placement + one scope| w1 & w2 & wn
  w1 --> c1
  w2 --> c2
  wn --> cn
  w1 & w2 & wn -->|receipt/evidence payload| objects
  w1 & w2 & wn -->|receipt metadata only| postgres
  w1 & w2 & wn -->|result + evidence reference| controller
  controller -->|VerificationEvidence + finalize_attempt| postgres

  thesis["THESIS profile<br/>1 domain · 1 placement · 1 scope · 1 worker"]:::thesis
  product["PRODUCT profile<br/>N domains · N placements · N scopes · N workers"]:::product
  thesis -. same contracts .-> control
  product -. same contracts .-> control

  limit["No global transaction across clusters<br/>No model-to-executor shortcut<br/>No exactly-once claim"]:::limit
  control --- limit

  classDef thesis fill:#e8f2ff,stroke:#245b85,color:#14212b;
  classDef product fill:#e6f7ef,stroke:#207a55,color:#143b29;
  classDef limit fill:#fff2c7,stroke:#8f7118,color:#382e0d;
  style control fill:#e7efff,stroke:#3e63a8,stroke-width:2px
  style data fill:#fff8dc,stroke:#9a7a1f
  style payload fill:#f3f3f3,stroke:#777
  style workers fill:#f0e8ff,stroke:#6844a3
  style targets fill:#e6f7ef,stroke:#207a55
```


<a id="диаграмма-23--er-основа-масштабирования--product-target"></a>

### Diagram 23 - ER - Scaling Basis - PRODUCT TARGET

Source: Report 13.09; status changed ADR from 29.09 on PRODUCT TARGET. The scheme is not a ready-made migration.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  CONTROL_DOMAINS {
    UUID control_domain_id PK
    TEXT domain_key UK
    TEXT isolation_profile
    TEXT state
  }
  TRUST_DOMAINS {
    UUID trust_domain_id PK
    UUID control_domain_id FK
    TEXT purpose
    TEXT policy_digest
  }
  TRUST_EPOCHS {
    UUID trust_domain_id PK,FK
    BIGINT epoch PK
    TEXT cause
    UUID evidence_id FK
  }
  OWNER_INSTANCES {
    UUID owner_instance_id PK
    UUID control_domain_id FK
    INTEGER marker_version
  }
  LOGICAL_WORKLOADS {
    UUID logical_workload_id PK
    UUID control_domain_id FK
    TEXT workload_key
    BIGINT desired_revision
  }
  CLUSTER_IDENTITIES {
    UUID cluster_identity_id PK
    TEXT identity_digest UK
  }
  PLACEMENTS {
    UUID placement_id PK
    UUID logical_workload_id FK
    UUID cluster_identity_id FK
    TEXT namespace
    TEXT placement_key
    TEXT desired_state_digest
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
    UUID placement_id FK
    TEXT api_group
    TEXT api_resource
    TEXT namespace
    TEXT name
  }
  COORDINATION_SCOPES {
    UUID coordination_scope_id PK
    UUID control_domain_id FK
    UUID cluster_identity_id FK
    TEXT shard_key
    TEXT state
  }
  EXECUTOR_LEASES {
    UUID coordination_scope_id PK,FK
    BIGINT epoch
    TEXT holder_id
    TIMESTAMPTZ lease_expires_at
    TEXT state
  }
  CONTINUITY_EPOCHS {
    UUID control_domain_id PK,FK
    BIGINT continuity_epoch PK
    TEXT checkpoint_digest
    UUID witness_evidence_id FK
  }
  ROLLOUTS {
    UUID rollout_id PK
    UUID logical_workload_id FK
    BIGINT desired_revision
    TEXT state
  }
  OPERATIONS {
    UUID operation_id PK
    UUID rollout_id FK
    UUID placement_id FK
    UUID coordination_scope_id FK
    BIGINT continuity_epoch
    TEXT state
  }
  EFFECT_PROTOCOLS {
    TEXT effect_kind PK
    TEXT protocol_version PK
    TEXT desired_state_schema
    TEXT evidence_schema
    TEXT capability
    TEXT state
  }
  EFFECTS {
    UUID effect_id PK
    UUID operation_id FK
    TEXT effect_kind FK
    TEXT protocol_version FK
    TEXT desired_predicate_digest
    TEXT request_digest
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
    UUID effect_id FK
    UUID coordination_scope_id FK
    BIGINT executor_epoch
    TEXT state
  }
  VERIFICATION_EVIDENCE {
    UUID verification_id PK
    UUID attempt_id FK
    TEXT desired_state_status
    TEXT effect_history_status
    TEXT resource_presence
    TEXT evidence_schema
    UUID payload_evidence_id FK
  }
  RETENTION_RECORDS {
    UUID record_id PK
    UUID control_domain_id FK
    TIMESTAMPTZ recorded_at PK
    TEXT retention_class
    TEXT content_digest
    TEXT archive_ref
  }

  CONTROL_DOMAINS ||--o{ TRUST_DOMAINS : "separates_trust_purpose"
  TRUST_DOMAINS ||--o{ TRUST_EPOCHS : "versions_trust"
  CONTROL_DOMAINS ||--o{ OWNER_INSTANCES : "owns_identity"
  CONTROL_DOMAINS ||--o{ LOGICAL_WORKLOADS : "contains"
  LOGICAL_WORKLOADS ||--o{ PLACEMENTS : "desired_locations"
  CLUSTER_IDENTITIES ||--o{ PLACEMENTS : "targets"
  PLACEMENTS ||--o{ RESOURCE_IDENTITIES : "exact_resources"
  CONTROL_DOMAINS ||--o{ COORDINATION_SCOPES : "shards_writes"
  CLUSTER_IDENTITIES ||--o{ COORDINATION_SCOPES : "scopes_cluster"
  COORDINATION_SCOPES ||--o| EXECUTOR_LEASES : "one_current_lease"
  CONTROL_DOMAINS ||--o{ CONTINUITY_EPOCHS : "restore_generations"
  LOGICAL_WORKLOADS ||--o{ ROLLOUTS : "revisions"
  ROLLOUTS ||--o{ OPERATIONS : "placement_saga"
  PLACEMENTS ||--o{ OPERATIONS : "one_target"
  COORDINATION_SCOPES ||--o{ OPERATIONS : "serialized_within"
  EFFECT_PROTOCOLS ||--o{ EFFECTS : "interprets"
  OPERATIONS ||--o{ EFFECTS : "consists_of"
  EFFECTS ||--o{ EFFECT_ATTEMPTS : "dispatches"
  COORDINATION_SCOPES ||--o{ EFFECT_ATTEMPTS : "fenced_by_scope"
  EFFECT_ATTEMPTS ||--o{ VERIFICATION_EVIDENCE : "terminalizes_from"
  CONTROL_DOMAINS ||--o{ RETENTION_RECORDS : "partitions_and_archives"
```


<a id="диаграмма-24--challenge-bound-witness-protocol"></a>

### Diagram 24 - Challenge-bound Witness protocol

Source: 22.09 archive, 28.09 edition. Status: TARGET, unless specified by FUTURE/OUT.

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant C as Controller
  participant S as OperationStore / pipeline_api
  participant W as WitnessService
  participant K as Kubernetes API
  participant RC as Reconciler

  Note over C,RC: Freshness is confirmed by the window between the issue of the challenge and the reception of the response,<br/>and not the Witness clock. The witness_observed_at field remains informational.

  C->>S: issue_observation_request(attempt, exact target, profile, predicate version)
  S->>S: Nonce, expires_at, and trust/continuity epoch server clocks
  S-->>C: ObservationRequest(nonce, expires_at)
  C->>W: ObservationRequest

  W->>W: check the addressee and locally refuse a clearly expired request,<br/>server time remains crucial
  W->>K: exact read-only GET with its own licenses
  alt read succeeds
    K-->>W: snapshot(uid, resourceVersion, generation, container image)
  else NotFound or unavailable
    K--xW: NotFound / unavailable
  end
  W->>W: Sign canonized observation along with nonce and predicate version
  W->>S: submit_evidence(signed VerificationEvidence)

  S->>S: received_at by server clock
  alt any inspection fails
    Note over S: DB: Wrong key/role, nonce, received_at >= expires_at,<br/>binding or epoch, Ed25519 checks Controller
    S-->>W: rejected
    S-->>C: evidence rejected
    C->>S: remain INDETERMINATE, escalate on terminal conflict or deadline
  else all the checks
    S->>S: Mark ObservationRequest as used, save evidence
    S-->>C: accepted VerificationEvidence
    C->>C: cryptographically verify Witness signature over canonical evidence
    alt signature invalid or unverifiable
      C->>S: record invalid/unverifiable check and security incident
      C->>S: invalid cannot yield success, record incident and apply escalation policy
    else valid signature
      C->>S: record_evidence_signature_check(valid, pinned bundle digest)
      S-->>C: recorded check linked to verification_id
      C->>RC: classify(desired_state_status, effect_history_status, resource_presence)
      RC-->>C: verdict by EffectProtocol
      alt The verdict is sufficient for the terminal state.
        C->>S: finalize_attempt(attempt_id, Witness proof_ref)
        Note over C,S: Caller does not transmit the terminal state, DB outputs it from proof
      else verdict insufficient
        C->>S: stay in INDETERMINATE, observation/expectation/escalation
      end
    end
  end

  Note over W,K: Witness confirms that an individual subject observed<br/>a certain state of Kubernetes API at a particular moment.<br/>It does not prove the causality of the change.
```
