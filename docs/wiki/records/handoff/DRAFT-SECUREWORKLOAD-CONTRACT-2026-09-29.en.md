# Draft contract `SecureWorkload` v1alpha1, field ownership and scope/epoch

<details>
<summary>In other languages</summary>

[Русский](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.ru.md) · **English** · [简体中文](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md)

</details>

<a id="черновик-контракта-secureworkload-v1alpha1-владения-полями-и-scopeepoch"></a>

Date: 29.09.2026; editorial 2 — 01.10.2026; editorial 3 — 01.10.2026 (with point corrections on the [`REVIEW-implementation-contract-v3-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#review-implementation-contract-v3-2026-10-01.md)); editorial 4 — 01.10.2026, only §7 C5 `ReconciledAbsent` and line §8 on the question [`REVIEW-RESPONSE-implementation-adr-draft-v2-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#review-response-implementation-adr-draft-v2-2026-10-01.md)), the rationale - [`REVIEW-reviewer-adr-draft-implementation-v3-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#review-reviewer-adr-draft-implementation-v3-2026-10-01.md); editorial 5 — 01.10.2026 only the record of K1 (§ )1), new K13, line `workload.replicas` §2.1,lines Create/managedFields/image/replicas/Other fields §3 checks P01, lines §9 и §10 live-watching B08 ([`REVIEW-reviewer-b08-d1-d5-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#review-reviewer-b08-d1-d5-2026-10-01.md)); editorial 5.1 — 01.10.2026 only V5-01 ([`REVIEW-implementation-contract-v5-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#review-implementation-contract-v5-2026-10-01.md)): conditional withdrawal of replicas ownership, choice of record managedFields and the success of migration in §1 п.2 and lines §3; editorial 5.2 — 02.10.2026, only the "Rejection/Conflict" cell line `spec.replicas` §3 posture KST-02 ([`REVIEW-implementation-b08-kind-2026-10-02.md`](../../../../handoff/ARCHIVE.en.md#review-implementation-b08-kind-2026-10-02.md): server conflict is not promised, prohibition `replicas` Update is checked before dispatch; editorial 5.3 — 02.10.2026, **candidate K14, not accepted**:only a margin of validity in §6.2 п.3 and line K14 §9 by AV4-03 ([`REVIEW-reviewer-adr-v4-b3-gates-2026-10-02.md`](../../../../handoff/ARCHIVE.en.md#review-reviewer-adr-v4-b3-gates-2026-10-02.md), [`REVIEW-implementation-b08-admission-and-av4-2026-10-02.md`](../../../../handoff/ARCHIVE.en.md#review-implementation-b08-admission-and-av4-2026-10-02.md)); C5 not changing; editorial 5.4 — 08.10.2026 only **K15** (admission presupposition of the record protocol) in §1 and line K15 §9 A-06 и H-MF ([`B08-ADMISSION-reviewer-2026-10-08.md`](../../../../handoff/ARCHIVE.en.md#b08-admission-reviewer-2026-10-08.md)); editorial 5.5 — 14.10.2026, **candidate K16, not accepted**: only the second base of K15 and paragraph K16 in §1, lines K15 and K16 §9 A-07 и A-13 ([`B08-ADMISSION-4-reviewer-2026-10-14.md`](../../../../handoff/ARCHIVE.en.md#b08-admission-4-reviewer-2026-10-14.md), [`B08-ADMISSION-5-reviewer-2026-10-14.md`](../../../../handoff/ARCHIVE.en.md#b08-admission-5-reviewer-2026-10-14.md)); decision K15 unchanged; redaction 5.6 — 15.10.2026 Only the owner's decision: **K16 adopted** (§1, line K16 §9) editorial 5.7 — 15.10.2026 only the owner's decisions on the continuity of the admission profile after the mutual review ([requirements AR-01... 10](../../../../handoff/ARCHIVE.en.md#admission-continuity-reviewer-2026-10-15.md), [protocol](../../../../handoff/ARCHIVE.en.md#b3-admission-change-protocol-implementation-2026-10-15.md)): rule of inspection K15, **K18** и **K19** в §1 and lines §9; K17 candidate postponed. 5.8 — 15.10.2026 Only the owner's decision. **K20** (the procedure of change of admission) in §1 and line §9. The 5.9 edition is 15.10.2026, only the K20 reference to [ADR](ADR-2026-10-15-ADMISSION-CHANGE-GATE.en.md) with the same solution and pause mechanism. Editorial 5.10 – 15.10.2026, only the meaning of `target.clusterIdentity` in § 2.1 and the string `Placement` in § 7: the identity of the **physical** cluster instead of the fingerprint of one endpoint, by DGR-03 ([revue](../../../../handoff/ARCHIVE.en.md#review-reviewer-dispatch-gate-store-boundary-2026-10-15.md), [specification gate/store](../../../../handoff/ARCHIVE.en.md#dispatch-gate-store-boundary-implementation-2026-10-15.md) § 2); received K do not change; [revue](../../../../handoff/ARCHIVE.en.md#review-implementation-contract510-2026-10-15.md) without blocking comments. Editorial 5.11 – 16.10.2026: only the sketch of the tables § 7 – `placements` refers to the registration of a physical cluster (`physical_clusters`, UUID) instead of the string `cluster_identity`, C3 according to this UUID, as in [SQL - gate core](../../../../handoff/ARCHIVE.en.md#handoff-implementation-dispatch-gate-sql-2026-10-16.md) and 4.2 [SQL cards - acceptances](../../../../handoff/ARCHIVE.en.md#sql-gate-acceptance-reviewer-2026-10-15.md); the meaning of the fields § 2.1 and the received K do not change; [revue](../../../../handoff/ARCHIVE.en.md#review-implementation-contract511-2026-10-16.md) without blocking comments. The 5.12 edition is 16.10.2026, only the decision of the owner of **K21-K23** (registration of a physical cluster) in § 1 and the line § 9, by [registration](../../../../handoff/ARCHIVE.en.md#cluster-registration-reviewer-2026-10-16.md) ed. 3; adopted 16.10.2026 with owner's specifications; [revue](../../../../handoff/ARCHIVE.en.md#review-implementation-contract512-registration-2026-10-16.md) without blocking comments. Editorial 5.13 — 16.10.2026, [considered by the author of the protocol without blocking comments](../../../../handoff/ARCHIVE.en.md#review-implementation-contract513-registration4-2026-10-16.md):only the canonical form `target.clusterIdentity` в §2.1 (RG-02), sketch `physical_clusters` и C3 в §7 (Identity line, registration status, place of residence) `roster_version`/`cluster_generation`), border K21-K23 in §1 and paragraph 11 afterward [SQL - Gate cores](../../../../handoff/ARCHIVE.en.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md) (`0e9b83d`); owner's decisions 16.10: **K24** (Suspension of gate component) A′, SR-01) в §1 и §9, clarification K15 on sub-resources `deployments/scale` и `deployments/status`; by §6 [registration](../../../../handoff/ARCHIVE.en.md#cluster-registration-reviewer-2026-10-16.md) Ed. 4; the received Ks do not change. K13 is accepted by the owner of 01.10.2026, K15 - 08.10.2026, K16 - 15.10.2026, the rule of inspection K15, K18, K19 and K20 - 15.10.2026, K21-K24 - 16.10.2026; introduction into ADR - by the owner of ADR. **CHERNOVIC; TARGET, not implemented, not verified.** Edition 2 responds to the [`REVIEW-implementation-contract-and-matrix-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#review-implementation-contract-and-matrix-2026-10-01.md) review (SW01 – SW04), the 3 edition responds to [`REVIEW-implementation-contract-v2-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#review-implementation-contract-v2-2026-10-01.md) (V2-01 – V2-04, Q9); the answer to the points is [`REVIEW-RESPONSE-reviewer-contract-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#review-response-reviewer-contract-2026-10-01.md). Basis: `ADR-2026-09-29-GITOPS-SCALE.md` (hereinafter ADR-G), `ADR-2026-09-29-ATTESTATION-INTEROP.md` (ADR-A), `ADR.md` (28.09), `AGENT-CONTEXT.md`, invariants `README.md` I01 – I24, I28 – I31, gate P01 – P09 (`POTENTIAL-BUGS-AND-GATES.md`). The document does not change anything in ADR. Where it makes a choice, the selection is labeled **[Candidate decision Kn]** and requires acceptance by the owner/leader. Requirements already accepted are marked with a reference to ADR/invariant. Questions in § 9, case table in § 8.

The goal of the ADR-G milestone is “Schema/contract review”: a versioned CRD, a field owner table, scope keys + epoch/CAS with competitive claim tests, explicit prune-**before** semantics fixing the new SQL base.

<a id="1-граница-и-следствие-из-adr-g"></a>

## 1. Border and investigation from ADR-G

ADR-G § 1: Argo CD applies **only CR**. Deployment does not receive an Argo tracking tag and is not a cascadingly removed child of CR (§ 3). The consequence is that Argo does not create Deployment at all, which means **A′ is the only author of all protected Deployment.**, and the original data for Create must come from CR itself.

**[Candidate decision K1]** CR carries the limited Deployment pattern (§ 2.1 `spec.workload`). A′ creates the entire Deployment (Create, I04) and then updates the **only** image of the Owned Conditional SSA, I05. Any other pattern change in the new generation CR → `Rejected` with the cause of `TemplateChangeUnsupported` (v1alpha1). A separate Effect `UpdateTemplate` is FUTURE.

**[ed.] 5 ] The first profile writing protocol (Variant D1(a), selected for B08).** Observations are made on one test environment: kube-apiserver v1.37.0 without controllers. It's a candidate, not a closed gate.

1. **Create** - Kubernetes POST under manager `a-prime-executor`. Occupied name → `AlreadyExists` without writing (I04). The same goes for the belated Create A after B. SSA Apply for Create **forbidden**: On the occupied name, Apply changes an existing object, and the `resourceVersion` in the Apply body on the missing object, the server ignores and creates the object.
2. **Ownership migration [C13 Candidate Decision]** - immediately after Create, a separate Effect with its own Attempt and Guard. It's a target mutation; uncertain outcome is classified (I17) rather than repeated blindly. Body - JSON Patch:
   - `test` on `metadata.uid`, `metadata.resourceVersion` and **whole** own record managedFields **[ed.] 5.1]**. A record is selected as a single with `manager=a-prime-executor`, `operation=Update`, `apiVersion=apps/v1`, `fieldsType=FieldsV1` and without `subresource`; a fixed index is not used. No one or more of these records is Plan up to I/O.
   - `replace` of this `operation` on `Apply`;
   - `remove` her `f:spec/f:replicas` - **only if** verified entry this field contains **[ed.] 5.1]**. If ownership has already passed to another manager (e.g. scale before migration), `remove` is not included: the unconditional `remove` of the missing path gives 422 and blocks K13 (live, V5-01). Replicas ownership is not returned to A′, other people's records are not changed.

   There's no other change. Without migration, POST leaves the owner of `a-prime-executor/Update`, and any subsequent Apply of the same manager gets FieldManagerConflict with himself (D1). The explicit `managedFields` in the POST body is rewrote back to `Update`, so this is not a bypass. `test` Failure → 422 Unrecorded → `Foreign` /re-plan. Update is not planned until a successful migration. **[ed.] 5.1]** "Successful" - by FSM 09, not by HTTP 200: Attempt migration is Verifying, and `Succeeded` requires independent Witness evidence. These are the former UID, spec and protected metadata, own recording with `operation=Apply` without `f:spec/f:replicas`, and stored other people's records. uncertain outcome leaves hold C5; same-Effect retry only after protocol NO_EFFECT.
3. **Update** – SSA Apply **full-fledged** template from CR (§ 2.1) with a substituted digest, without `spec.replicas`; UID + RV in the body, `force=false` (§ 3).

**[ed.] 5.4, K15 - Accepted by the owner of 08.10.2026 ] Admission-presumption protocol.** There are no mutating webhook or MutatingAdmissionPolicy, matching `apps/v1 deployments` CREATE or UPDATE policies in the namespace target. This is 1 of the profile P\* of [admission-plan](../../../../handoff/ARCHIVE.en.md#b08-admission-scope-reviewer-2026-10-02.md) § 5. The profile where the condition is violated is not maintained: the exact mutation area (I01/I02) is not stated in it. **[ed.] 5.13, clarification of the owner of 16.10.2026 ]** The condition also applies to the `deployments/scale` and `deployments/status` subresources: they write HPA and the deployment controller. Admission is applied to all user requests, including `system:` accounts and controller-manager (documentation Kubernetes; live sample was not conducted), so there is no exception for the sender.

- **Base - A- 06** (kind v0.33.0/Kubernetes v1.37.0, one node). MAP from JSONPatch to sidecar changed the saved object at both POST Create (201) and SSA Update (200). The difference with intention is exactly the sidecar image. HTTP 2xx therefore does not prove that an intention is recorded.
- **H-MF.** The implemented admission value is recorded in managedFields as the query manager field: `a-prime-executor/Update` after POST and `a-prime-executor/Apply` after SSA Update. In managedFields, the admission mutation is not detected. Detection is possible only by comparing the stored object with the invariable intended template.
- **[ed.] 5.5 ] The basis of 2 is A-07 (MutatingAdmissionPolicy ) and A-13 (mutating webhook)**, the same kind v1.37.0 profile. A mutation that removes `metadata.resourceVersion` or substitutes `metadata.uid` from `oldObject` turns Update p.3 with stale RV, an alien UID or UID/RV of a remote and recreated target into a record on top of the current object. For a recreated purpose, the recording goes to an object with another UID. Preconditions of SSA body are checked after mutating admission. So, in case of violation of K15, the fencing Update according to UID/RV is not approved (G-ADM p. 3 admission plan; binding to `boundTarget.uid`, I18 ). The configuration of webhook does not show which paths it changes, so the “harmless” mutating webhook cannot be made an exception to K15. `test` JSON Patch operations with the same UID/RV are computed before admission and denied for both mutations; in A-13, such a request did not reach the webhook. This is the data for choosing a wire protocol: the K13 protocol does not change.
- **The border.** K15 is the premise of a supported profile, not enforcement: A′ does not implement or verify it. 2 - 6 P\ * (mandatory validation, RBAC, profile stability for late-set, detectors, dry-run) remain candidates. The behavior of the next Update after the server mutation was not tested.


**[ed.] 5.5; K16 - accepted by the owner of 15.10.2026, ed. 5.6 ] Right to admission facilities.** Create, modify and delete `mutatingwebhookconfigurations`, `mutatingadmissionpolicies`, `mutatingadmissionpolicybindings`, as well as validating objects of 2 P\ *, can only be the principal outside runtime A′. No A′ identity (Controller, Executor, Authorizer) has such a right. This is 3 P\* admission plan § 5.

- **Basis.** K15 is a condition on the cluster state that A′ does not control, and inventory sees it only at snapshot moments (ADM-04, A-08). According to A-07/A-13, the violation of K15 removes the fencing Update, so the right to such objects is included in the trusted database on a par with the right to write Deployment.
- The **The border.** K16 narrows down the writer's circle, but does not exclude the A-08 route as a platform writer. The profile stability (4 P\*) remains open, and B3 is not turned on without it. A′ K16 does not test or implement.


A **[ed.] 5.7, adopted by the owner of 15.10.2026 ] Rule of verification K15 (AR-02).** Mutating object whose rules cover Deployment CREATE/UPDATE (subject to all rules and bindings, `*` and equivalent API under `matchPolicy: Equivalent`), is considered matching target namespace until it is ruled out consistently: `namespaceSelector` on the `kubernetes.io/metadata.name` label or rules without `apps`/`deployments`. **[ed.] 5.13]** Rules with `deployments/scale`, `deployments/status` or `deployments/*` are also matching. Modifiable labels namespace, `objectSelector` and expressions by identity, authorization or field of object and namespace are not considered an exception. Without this rule, the profile does not qualify (Protocol, BC-08).

The **[ed.] 5.7, K18 – adopted by the owner of 15.10.2026 ] The first profile without hard-to-retain dependencies.** Admission Policies and Webhooks that act on K13 queries do not use CEL `authorizer`, `namespaceObject` and settings (`paramKind`/`paramRef`) ([AR-04 in](../../../../handoff/ARCHIVE.en.md#admission-continuity-reviewer-2026-10-15.md)) in the first profile. A profile with such policies is not maintained.

- **Basis.** Their result varies from RoleBinding, namespace fields or param resource content to the previous admission inventory (ARV-02, CT-06/07, NOT RUN). Keep these dependencies unchanged at the interval late-set first profile is not taken.
- **The border.** K18 narrows the profile, but does not ensure continuity of other dependencies. Candidate **K17** (rights to affecting dependencies - principal K16) postponed.

**[ed.] 5.7, K19 – adopted by owner 15.10.2026 ] Unplanned change of profile – incident.** A change in an effective admission profile without `change_id` and a valid drain certificate seen by A′ (fingerprint mismatch, reading error, unknown backend or dependency, lost confidence in certification) translates the area into SuspendedUntrusted ([AR-05, AR-08](../../../../handoff/ARCHIVE.en.md#admission-continuity-reviewer-2026-10-15.md); protocol):

- dispatch and B3 stopped; durable incident; previous certificates of the affected epoch are not accepted
- hold are retained, retry is not allowed; terminal verdicts and markers are not rewritable; exact scope and fencing for affected intervals are not approved;
- There is no automatic renewal: the availability of a new profile by itself does not return Open. A separate recovery procedure (C5/Q6) is needed, which is not yet available; the area remains closed until then.

Boundary: K19 is a A′ reaction, not a platform ban. Matching fingerprint does not guarantee shift detection (A-08), so continuity remains a prerequisite of trust (AR-04).


**[ed.] 5.8, K20 – accepted by the owner of 15.10.2026 ] Change of admission profile – only after completion of late-set.** In the first profile, the effective admission profile changes only in [procedure](../../../../handoff/ARCHIVE.en.md#b3-admission-change-protocol-implementation-2026-10-15.md). 3):

- gate closes new dispatch and B3 release in all areas of the A′ verified cluster.
- For every possible late request, there is a B09-proof completion manifest.
- Continuity statement for P0 from early late-set to Drained
- P1 availability is confirmed by certified roster and for each instance; old commands under P1 are not reused.

Accepted price: While at least one late UNKNOWN request, a scheduled change of admission in the cluster is not possible. Emergency platform change - incident on K19.

**[ed.] 5.9]** The author of the protocol recorded the same decision of the owner ("give it your way" in his channel) in [ADR-2026-10-15-ADMISSION-CHANGE-GATE](ADR-2026-10-15-ADMISSION-CHANGE-GATE.en.md) along with the pause mechanism: the dispatch gate to the authoritative PostgreSQL store is checked in the marker transaction and re-checked before I/O. Ed. 4 – 5 protocols only synchronize owner decisions ([revue](../../../../handoff/ARCHIVE.en.md#review-reviewer-adr-admission-change-gate-2026-10-15.md)). According to the mechanism and order, the source is ADR, under the contract - K20.

- **The border.** K20 is a design solution, not an implementation. Store, verifier drain certificate, interlock platform and recovery (C5/Q6) are not created. AC-01... 15 and CT-01... 07 - NOT RUN. The stability basis for B3 will only be accepted after implementation and acceptance; before that, B3 is turned off.

**[ed.] 5.12, K21–K23 – Accepted by owner 16.10.2026 ] Registration of a physical cluster.** `target.clusterIdentity` (§ 2.1) is allowed through certified registration; details, RG-01 requirements... 08 and RG-T1 checks... T14 is allowed in [registration requirements](../../../../handoff/ARCHIVE.en.md#cluster-registration-reviewer-2026-10-16.md).

- **K21.** In the first profile, roster is certified by a store entry under a separate platform role via `SECURITY DEFINER`, without a signature, with a log-only add (who, base, digest roster, version) under the gate lock. The platform role does not coincide with any A′ work role and is not given to them even for a procedure call (K16). The owner role and platform role are trusted; the signed roster is the candidate of the next profile.
- **K22.** The discrepancy between UID `kube-system`, TLS or generation with registration is an incident (`SuspendUntrusted`, K19). The new generation announced by the platform (etcd restoration, cloning) - gate is closed, a new qualification is needed, not resume; all active cluster bindings go for rechecking, unused old-generation markers are rejected, consumed - an unknown outcome for classification. Unannounced etcd recovery is not detected in the first profile.
- **K23.** Changing roster with the same copies of apiserver certified by the platform and without restarting them - CAS under gate lock with an increase in `roster_version`; marker with the previous version are not consumed and issued as a disabled generation; `ConsumeDispatchUse` checks `roster_version` under the same lock. When restarting, changing the set of instances or unconfirmed identity, the procedure K20, and when restarting without proven continuity, K19.
- **The border.** K21-K23 - design solutions. **[ed.] 5.13]** Isolated [SQL - Core gate](../../../../handoff/ARCHIVE.en.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md) (`0e9b83d`, [revue](../../../../handoff/ARCHIVE.en.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md)) stores `roster_version` and `cluster_generation` in preparation and marker, checks them when consumed under gate lock and passes RG-T13/RG-T14 on PostgreSQL 18.6 - on synthetic premises, without runtime. Registry of registrations, issuance of UUID and string, certificate roster/TLS, detector of mismatch, Retired and interlock addresses (RG-05) is not; RG-T1…T12 — NOT RUN. K24 is accepted by the owner; suspend-only role and typed observation are implemented in a separate conformance section `cc170b2` ([self-remark](../../../../handoff/ARCHIVE.en.md#self-review-implementation-dispatch-gate-suspender-2026-10-16.md)). In the base `0e9b83d`, rights are combined; after additive 002, the platform does not cause suspension. Detector/PEP and full registration are not implemented.

**[ed.] 5.13, K24 - Accepted by owner 16.10.2026 ] Suspension gate component A′ (SR-01).** Component A′, which sees a cluster mismatch (K22), can transfer gate to `SuspendedUntrusted`, but does not open it. A faulty stop is only worth availability, not security. The base is [SQL revue - cores](../../../../handoff/ARCHIVE.en.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md) SR-01: a mismatch first sees the component that opens the session to the cluster.

- **Role.** A separate role (e.g., `pipeline_gate_suspender`) with a single `SECURITY DEFINER` `suspend_untrusted` procedure. There's no direct DML. No rights to roster, membership, `AbortChange`, `Resume`, `admission_epoch` and `roster_version`. The procedure only raises `gate_version` and adds the `Incident` record (only for addition).
- **Entrance is a typed observation:** PhysicalClusterID, endpoint, expected and observed UID `kube-system`, SPKI, and incarnation, time, session reference. The bare "suspend" flag is deflected without observation.
- **No CAS over `gate_version`.** Obsolete snapshot detector does not discard the certificate; in case of uncertainty, the gate remains closed. Repeated call on the closed gate only adds an incident.
- **Opens only platform-role** after requalification (K19, K21). The right to close and the right to open do not converge in either role.
- **PEP Executor to be locally rejected** in case of mismatch, without waiting for a successful suspension. Suspend is a signal for the entire cluster, not a condition of that failure.
- **Accepted risk.** Captured runtime can keep the gate closed (DoS); it can do the same by simply stopping sending requests. Consequences are limited by the incident journal, manual analysis.
- The **Mandatory negative SQL tests:** role does not change the roster and does not open the gate; the call without observation is rejected; suspension with an outdated `gate_version` still closes the gate.
- **The border.** In the SQL core `0e9b83d` `suspend_untrusted`, only the `platform` role is currently available with the roster and generation change, and observation is verified only by the `mismatch` field. Additive SQL-Slice `cc170b2` implements a separate suspend-only role and typed observation, self-reviewed on behalf of the owner; this is not an independent review. Detector and PEP are not available.

Alternative to K1: Deployment creates Argo from Git, A′ owns only `image`. Rejected: Argo self-heal and A′ write the same object, create without `image` is impossible, and tracking tag on Deployment is expressly prohibited by ADR-G § 3.

<a id="2-спецификация-crd"></a>

## 2. Sheet CRD

Group `aprime.pipeline-tool.dev` (placeholder, choose owner, § 9 - Q8), kind `SecureWorkload`, scope `Namespaced`, one served/storage version of `v1alpha1` (ADR-G "Unclosed": conversion webhook is not required before incompatible migration). Status — subresource.

**[Candidate decision K2]** CR is in the same namespace as the target Deployment; there is no `target.namespace` field. This gives RBAC over namespace and eliminates the indication of an alien namespace from CR (I01/I02). Cross-namespace target - FUTURE.

<a id="21-spec"></a>

### 2.1 `spec`

| field | Type | Obligation. | Variability | Meaning and verification |
|---|---|---|---|---|
| `target.clusterIdentity` | string (`sha256:<hex>`) | yes | immutable | **[ed.] 5.10, DGR-03]** Stable fingerprint is a registered **physical** identity cluster (`PhysicalClusterID` from the certified registration platform, I06) rather than a single endpoint. Registration associates it with a full certified roster of valid endpoint/backend/route and their TLS identity (CA/SPKI), AR-06(a). Controller compares it to the identity to which its Observe/MutateOwned sessions are tied: the endpoint session must be included in the roster of this registration with an exact TLS binding. Endpoint outside roster, ambiguous binding or mismatch → `Rejected/ClusterMismatch`. Two addresses of one cluster give a single value; one address does not create a second cluster. The names kubeconfig context, URL and UID, read from unverified endpoint, are not included here. Ed. ≤ 5.9: "endpoint + CA/SPKI digest" - according to it, the aliases of one cluster would give different values, different gate and placement. **[ed.] 5.12]** Issuance, Canon Line and Roster Change – K21–K23 and [registration](../../../../handoff/ARCHIVE.en.md#cluster-registration-reviewer-2026-10-16.md) RG-01... 08. **[ed.] 5.13]** Canonical form - RG-02: `sha256:` + 64 hex-symbol in lower case from SHA-256 (`"a-prime/physical-cluster/v1\n" + store_uuid + "\n" + physical_cluster_id`), UUID in lower case with hyphens. The string is calculated once at registration and stored next to UUID (§ 7). Controller allows CR to be defined in UUID by searching the registry accurately, not by counting what is visible on the network; other spelling (e.g., hex in uppercase) is not allowed. Changing roster, certificates or addresses does not change the line. |
| `target.deploymentName` | DNS-1123 name | yes | immutable | The exact name apps/v1 Deployment in namespace CR. |
| `target.container` | DNS-1123 label | yes | immutable | Precise container; must be present in `workload.template`. |
| `artifact.image` | string without a tag | yes | mutable | OCI repository. |
| `artifact.digest` | `sha256:<64 hex>` | yes | mutable | Pin by digest (I09). Tag is forbidden by the circuit. |
| `workload.replicas` | int32 ≥1 | no | immutable in v1alpha1 | Create only (body POST). If namespace has HPA on this Deployment, the field is ignored when Create. **[ed.] 5]** Migration K13 removes A′ ownership of `spec.replicas`, if it still exists. 5.1), Update does not contain it (see § 3). |
| `workload.selector` | labelSelector (matchLabels only) | yes | immutable | The Deployment selector (Kubernetes already makes it immutable). |
| `workload.template` | limited by PodTemplate | yes | immutable in v1alpha1 | Permitted subset according to allowlist § 9 - Q3. `image` of the target container substitutes A′ from `artifact`; images of other containers must be pinned by digest (otherwise I09 bypasses sidecar). |
| `request.clientRequestID` | string, 1–128, `[A-Za-z0-9._:-]` | yes | Changes with each change in the other fields. | CI/initiator specifies a unique ID (ADR 28.09 refinement 1). Included in `specDigest`. **[K8]** is unique within ControlDomain and is used by a single Operation (§4.1). |
| `release.sourceRevision` | string (Git SHA-1/SHA-256) | yes | mutable | Auditing the source code of the application from which `artifact.digest` is assembled. Data for verification with authorization, not proof (ADR-G § 4). CR cannot specify an revision of the configuration commit containing CR itself (§ 5.1, § 9-Q9). |
| `release.authorizationLocator` | string, stable ID (`[A-Za-z0-9._:/-]`, ≤ 256) | yes | mutable | **[K12]** A stable release authorization identifier known before the commit was created and independent of the digest envelope. Envelope is located on it (§ 5.4), and its exact digest is fixed to the store at acceptance. **Not.** is part of `specDigest`. Change of locator only - § 4.3. |
| `transport.profile` | enum `direct_mtls` \| `tor_exit_tls` \| `tor_onion_mtls` | yes | mutable | User selection; Advisor does not change, fallback is prohibited (AGENT-CONTEXT). |
| `deletionPolicy` | enum `Retain` \| `Decommission` | No, default `Retain`. | mutable only `Decommission→Retain` | See § 6. Transition `Retain→Decommission` in existing CR → `Rejected/PolicyEscalation` (requires new CR and authorization). |

CRD validation (OpenAPI + CEL `x-kubernetes-validations`): immutable fields `self == oldSelf`; digest format; `target.container`  ⁇  `workload.template.spec.containers[*].name`; lack of `image` in the target container in the template. **The CRD scheme is convenience and early failure, not trust boundary.** Controller repeats all checks on the read bytes (CR can come from a client with validation disabled or from an older version of CRD).

**Canonical digest spec** (`specDigest`): JCS (RFC 8785) from `spec` without `release.authorizationLocator`. It is used in the deduplication key (§ 4), in release authorization (§ 5), and in the predicate of attestation (ADR-A). `specDigest` includes `request.clientRequestID`, so changing the ID request always changes digest.

<a id="22-status-status-subresource-пишет-только-a-status-adapter"></a>

### 2.2 `status` (status subresource; writes only A′ status adapter)

| field | Meaning. |
|---|---|
| `observedGeneration` | The generation for which the remaining fields are filled. Health is not issued for outdated generation (ADR-G § 2, P09). |
| `operationID`, `effectID`, `attemptID` | Identifiers from an authoritative store; correlation, not proof. |
| `conditions[]` | `Accepted`, `Progressing`, `Verified`, `AttentionRequired`, `Rejected` (ADR-G § 2) with `observedGeneration`, `reason`, `message`. |
| `attestation.digest`, `attestation.ref` | Digest and reference to DSSE envelope `VerifiedOutcomeAttestation` of the current generation. |
| `boundTarget.uid` | UID Deployment from BoundTarget (after I18); missing until the first verified Create. |

Argo Lua health (ADR-G §2): `Rejected` → Degraded; `AttentionRequired` → Degraded; UNKNOWN/Progressing → Progressing; `Verified=True` **and** `attestation.digest` is not empty **and** `observedGeneration == metadata.generation` → Healthy; otherwise Progressing. Status - a hint to the operator; CI trusts only offline verified certification (ADR-A).

The certification describes Operation /Attempt and that `authorizationDigest` which is recorded in Attempt at dispatch (§ 6.2) rather than generation CR.

<a id="3-таблица-владельцев-полей-p01"></a>

## 3. Table of field owners (P01)

Field Manager A′ Executor: `a-prime-executor` (single). Argo CD only controls `SecureWorkload` (spec) and does not have a tracking tag on Deployment.

| Object/field | Writer | When | Mechanism | Rejection/conflict |
|---|---|---|---|---|
| `SecureWorkload.spec` | Argo CD (from Git) | sync | apply CR | — |
| `SecureWorkload.status` | A′ status adapter | asynchronously after store | status subresource, repeatable record | Repetitive recording does not create Effect. |
| `SecureWorkload.metadata.finalizers[aprime…/lifecycle]` | A′ Controller | after recording Operation in store, prior to dispatch clearance (§ 6.1) | JSON Patch with `test` on `metadata.uid` and `resourceVersion` | see § 6.1 |
| Deployment – The entire object in Create | A′ Executor | `AbsentTarget` | Kubernetes **Create** (POST, not SSA), I04 | `AlreadyExists` → re-read/re-plan; SSA for Create is prohibited (§ 1, ed.). 5) |
| Deployment `metadata.managedFields[manager=a-prime-executor]` **[ed.] 5, K13]** | A′ Executor | Once after Create, a separate Effect | JSON Patch: `test` UID/RV /all proprietary record (choice by manager/operation/apiVersion/fieldsType / no subresource), `replace` → `Apply`, `remove` `f:spec/f:replicas` only if available (ed.) 5.1) | `test` did not pass → 422 without recording → `Foreign` /re-plan, without repeating |
| Deployment `metadata.labels[aprime…/owner]` (stable owner marker) | A′ Executor | Create | Created | Marker one does not prove ownership (I03) |
| Deployment `metadata.annotations[aprime…/operation]` | A′ Executor | Create/Update | request-body | Correlation, forged (ADR-A) |
| `spec.template.spec.containers[name=target].image` | A′ Executor | `OwnedTargetSnapshot` after K13 | **[ed.] 5]** SSA Apply **full-fledged** template CR without `spec.replicas`, with the new digest; `force=false`, field manager `a-prime-executor`, UID+resourceVersion in the body (I05). Minimum image-only body is prohibited: SSA removes possession of omitted fields (live: 422 or field removal). The remaining fields of the template are re-approved by **equally**; the full body does not give the right to change them (K1). | `Foreign`/`AttentionRequired`, without force |
| `spec.replicas` | A′ in Create only; then HPA or no one else | Create | in the body of POST Create; possession removes K13 if it is still in A′ (Ed.) 5.1) | A′ never includes a field in the SSA Update. Guard/PEP and serializer reject the Update body from `spec.replicas` to dispatch. **[ed.] 5.2]** Server conflict is not replaced by this prohibition: scale recording only transfers **existing** ownership. Live: scale to K13, while the field is A′, transfers it to scale-manager, and Update with the field gets FieldManagerConflict with `hpa-controller` (naked test environment). Scale after K13 leaves the field without an owner, and an erroneous Update with the field is taken (HTTP 200) and overwrites the number to the next sync HPA (kind v1.37.0, real HPA, `TestHPAKeepsReplicasAcrossK13Update`). Update without a field retains the current value. When the field is lowered without K13, SSA resets replicas to the default value (2 → 1, HTTP 200). |
| `metadata.ownerReferences` | **nobody** (it is forbidden to put CR by the owner) | — | — | presence of ownerReference on CR → `Foreign` (otherwise GC will remove workload when removing CR, ADR-G § 3) |
| other fields Deployment | A′ Create; after that, no one | — | **[ed.] 5]** of the CR template field A′ reasserts the same value in each Update | The field that after A′ has been changed by an outside manager gives FieldManagerConflict on the next Update without writing (live) → `AttentionRequired`; fields outside the template are detected by comparison with binding (P09) and are not automatically considered `Foreign`. |

P01 checks: Argo self-heal enabled, A′ updated image → Argo does not roll back (does not manage Deployment); an outside manager writes `image` → A′ SSA with `force=false` gets conflict and goes to `AttentionRequired`, does not overwrite. **[ed.] 5]** Additional: An external Update changes the template field (e.g. sidecar image) → Update A′ gets FieldManagerConflict and doesn’t roll back; a busy name when Create → `AlreadyExists` without writing; Update after K13 saves `spec.replicas` exposed via scale.

<a id="4-поток-watch--operation-и-дедупликация-p03-p07-p08"></a>

## 4. Watch stream → Operation and deduplication (P03, P07, P08)

Watch adapter (driving) for each event CR builds `IntentKey = (clusterIdentity, namespace, cr.uid, cr.generation, specDigest, clientRequestID)` (ADR-G "Inner Architecture", accepted) and causes asynchronous `SubmitIntent`. Authorization (§ 5) is verified by **before** of the accepted intent record.

<a id="41-идентичность-operation--решение-кандидат-к8"></a>

### 4.1 Identity Operation - [Candidate Decision K8]

ADR-G requires one `IntentKey` to produce one Operation. The contract adds a stronger storage rule: **`clientRequestID` is unique within ControlDomain and disposable.**. The first successful reception creates a string `accepted_intents` with `UNIQUE (control_domain_id, client_request_id)` and `UNIQUE (control_domain_id, authorization_digest)` and attaches to it `cr_uid`, `first_generation`, `spec_digest`, `principal`. All subsequent events with the same request ID are compared to this line (§ 4.2). So replay of the same pair “spec + authorization” on another CR, another namespace or after recreate is rejected by storage, not just by field comparison.

<a id="42-правила-сопоставления"></a>

### 4.2 Comparison rules

`last_accepted` is the last adopted for this `cr.uid` Operation. “Not dispatched” means that no Attempt of this Operation has a `may_have_been_sent`.

| # | Event CR | Decision | Operation / Attempt | Admission to dispatch |
|---|---|---|---|---|
| R0 | `metadata.deletionTimestamp` or `metadata.finalizers` have changed (generation may be the same) | **Priority over R1 – R8**: §6 | §6 | prohibited for non-sending |
| R1 | Repeat the same `IntentKey` (requeue, resync, restart watch) | same `operation_id` | unchanged | No change; no second Effect |
| R2 | Changed only `metadata.labels` / `metadata.annotations`, generation former, R0 not applicable | ignore | unchanged | unchanged |
| R3 | New generation, new `clientRequestID` (meaning new `specDigest`), validation | New Operation /Effect (re-plan, I19) | previous Operation: not dispatched → `Cancelled` (supersede); dispatched → classification/verification, no new Attempt received | new - after lifecycle pin (§ 6.1) **and** when Placement does not have active `placement_hold` (§ 7, C5 ) |
| R4 | New generation, same `clientRequestID`, another `specDigest` | `Rejected/RequestIDReuse` for the new generation | former Operation: not dispatched → `Cancelled` (current desired state no longer authorized intent); dispatched → classification only | forbidden |
| R5 | New generation, same `clientRequestID`, same `specDigest` (changed only `authorizationLocator`) | `Rejected/AuthorizationLocatorChanged` (§ 4.3, K7′) | Former: not dispatched → `Cancelled`; dispatched → Classification only | forbidden |
| R6 | Return to the previously used pair (A→B→A: request ID and digest of the former Operation, but `last_accepted` is different) | `Rejected/RequestIDConsumed` | Old Operation is not coming to life. `last_accepted` through R4 | forbidden |
| R7 | Same `clientRequestID` or the same authorization on another `cr.uid` (recreated, a copy of CR in another namespace) | `Rejected/AuthorizationReplay` | No new Operation is being created. | forbidden |
| R8 | Recreate CR with new ID request and new authorization | new Operation | The previous BoundTarget is not automatically inherited. K3 (§ 5.3) | K3 |

Status adapter writes `operation_id` results idempotently; loss of status update does not change the authoritative store.

<a id="43-смена-только-authorizationlocator--решение-кандидат-к7-первый-профиль"></a>

### 4.3 Change only `authorizationLocator` - [Candidate Decision K7, first profile]

The first profile adopts the strict variant proposed in the protocol: **The new authorization is the new ID request.** Generation, in which only the locator has changed, receives `Rejected/AuthorizationLocatorChanged` (R5). The previous Operation, if not dispatched, is cancelled (`Cancelled`): the current desired state CR no longer indicates the authorization under which it is accepted. Dispatched Operation is only available for classification. `notAfter` queuing out at Operation on rechecking (§ 6.2) gives Attempt `Cancelled` to the marker and Operation `AuthorizationExpired` failure; a new request is needed.

Consequences: one Operation is exactly one authorization. `operation_authorizations` is not needed, `authorization_digest` fields and envelope bytes in `accepted_intents` are sufficient. An exception to the ADR-G rule of “one `IntentKey` – one Operation” is not required.

Variant K7 (proof update without new Effect, 2 edition) has been postponed. It is necessary to determine how the new envelope B receives its own GuardDecision/AuthorizedCommand instead of the solution issued by A, and prove that `Attempt.authorization_digest` does not change after the marker. Returning to it is a separate contract change.

<a id="5-release-authorization-p02-p08"></a>

## 5. Release authorization (P02, P08)

ADR-G § 4 (adopted) requires a verifiable record tied to principal/release authority, exact revision, digest intent, precise purpose, `client_request_id` and transport; the commit signature and Argo tracking do not constitute this evidence. P08 additionally requires CR UID/generation check-up to dispatch.

<a id="51-формат--решение-кандидат-к4"></a>

### 5.1 Format - [Candidate Decision K4]

in-tototo Statement/v1 in DSSE (as ADR-A, but a separate `predicateType` `…/release-authorization/v1` and a separate TrustDomain `release_authority` with its own era/rotation/revocation). Subject — `artifact.digest`. Mandatory predicate fields are: `principal`, `releaseAuthorityKeyID`, `authorizationLocator`, `sourceRevision`, `intentRevision` and `configRepository` (§ 5.1a), `specDigest`, `clusterIdentity`, `namespace`, **`resourceName`** (name CR), `deploymentName`, `container`, `clientRequestID`, `transportProfile`, `notAfter`, `action` (`deploy` | `decommission`). The optional `expectedDeploymentUID` field is only for accepting an existing Deployment (§ 5.3).

**Why UID and generation CR are not included in this signature** Selected single-step format, which is released before the application of CR. UID assigns a API server when you first create, generation when you change the spec, so they are not yet in this signature. A two-step format (the second signature after Create over the known UID) is possible, but not selected in the first profile. The binding to UID/generation is made by a trusted repository at the time of acceptance (§ 4.1), and it is rechecked before dispatch (§ 6.2).

**Principal** is taken from the key registry `release_authority`: `releaseAuthorityKeyID` is displayed on the registered principal, and the predicate field `principal` must be equal to it. Principal is not derived from ServiceAccount Argo, the author of the commit or the annotations of CR.

<a id="51a-ревизии-и-порядок-выпуска--решение-кандидат-к12"></a>

### 5.1a Audits and issuance procedures — [Candidate Decision K12]

The hash Git-committee depends on the tree, and therefore on the content of CR. Hence two self-references: CR in the R commite cannot contain R, and CR cannot pre-contain a digest envelope that signs R (the digest record changes R). Transferring the envelope to OCI does not remove the second self-link if digest is written back to CR.

Therefore:

1. `sourceRevision` - revision of the source code of the application; known before the commit, written in CR and in the predicate.
2. `intentRevision` is a committ R of the `configRepository` configuration repository containing CR. CR doesn't spell. Release authority signs his **afterward** creation R.
3. CR contains only `authorizationLocator`, a stable ID selected prior to the commit. Digest envelope is not written in CR.
4. Order: author creates R with CR → release authority gets R, independently checks CR along the way `crPath` to R, computes `specDigest` and signs R + `specDigest` + principal + exact purpose + request ID + transport → envelope published separately under `authorizationLocator` → Argo applies CR from R.
5. Authorizer (§ 5.2) verifies that the `specDigest` CR read from API is equal to the signed. This proves that authorized **content** is used, but not that Argo synchronized R: the same bytes do not prove causal origin. Argo’s synchronized revision information remains data (ADR-G § 4). Proof of the origin of a particular sync is outside the first profile.

Rejection to be confirmed by the owner: ADR-G § 1 lists in CR the “authorized revision identifier” and the “reference to verifiable authorization”. Here the first role is in `sourceRevision`, the second in `authorizationLocator`, and the revision of the R configuration is only in the signed predicate.

<a id="52-проверка-authorizer"></a>

### 5.2 Authorizer Verification

Authorizer (logical component Controller, ADR 28.09 solution 4) to GuardDecision:

1. Receives envelope bytes only through Guarded contact Effect § 5.4; direct network access Authorizer is prohibited. Envelope, whose `authorizationLocator` in the predicate did not coincide with the locator CR, → `Rejected/Unauthorized`.
2. Checks DSSE by fixed bundle `release_authority`, era and revocation key, `notAfter` by ClockPort.
3. Checks predicate fields by category rather than universal equality with CR:
   - **CR-comparable** is the exact equality of the read CR and the calculated value: `specDigest`, `namespace` (= `metadata.namespace`), `resourceName` (= `metadata.name`), `clusterIdentity`, `deploymentName`, `container`, `clientRequestID`, `transportProfile`, `sourceRevision`, `authorizationLocator`, subject = `artifact.digest`. `action=deploy` for ordinary CR;
   - **trust and time** – `principal` and `releaseAuthorityKeyID` on the key registry `release_authority` (P. 2, § 5.1), `notAfter` on ClockPort;
   - **signature-only** – `intentRevision` and `configRepository` are checked using the release protocol § 5.1a (format, `configRepository` from allowlist ControlDomain). With the CR field or the /status Argo annotation, they are **not compared** and an unsigned annotation does not replace them.
   - `expectedDeploymentUID` according to § 5.3.
4. In one transaction, the store records `accepted_intents` (§4.1) with `authorization_digest` and envelope bytes. Violation UNIQUE → R6/R7.

Any difference between `Rejected/<причина>` and dispatch. Saved envelope bytes, rather than re-downloaded via a link, are used in rechecking before dispatch and fall into the predicate `VerifiedOutcomeAttestation` as digest.

<a id="53-recreate-и-перенос-binding--решение-кандидат-к3-уточнено"></a>

### 5.3 Recreate and Linking Transfer — [Candidate Decision K3, refined]

The new `cr.uid` always gives you a new Operation and requires a new authorization (R7/R8). Continue to control Deployment tied to remote CR is allowed only at the same time:

1. former CR removed from `Retain`, store recorded `retained`, BoundTarget deactivated
2. The new authorization contains `expectedDeploymentUID` equal to UID from the deactivated binding (release authority explicitly permits acceptance of this particular object).
3. Fresh OwnedTargetSnapshot coincides with deactivated cluster identity binding, UID, owner marker and container (I03).

The target is classified as `Foreign` → `Rejected/TargetNotAdoptable`. `expectedDeploymentUID` in the absence of Deployment → `Rejected` (expected acceptance and no purpose; implicit Create prohibited).

<a id="54-получение-envelope--отдельный-guarded-contact-effect--решение-кандидат-к11"></a>

### 5.4 Obtaining an envelope - separate Guarded contact Effect - [Candidate Decision K11]

AGENT-CONTEXT (Protocol, 4): Any outbound fetch or trust lookup is a separate Guarded Effect with write-ahead Attempt and contact budget reservation to network I/O (I12, I15). Deploy Guard is waiting for authorization checks, so the fetch passes **own** minimum Guard cycle rather than deploy Guard:

1. Watch adapter registers `FetchReleaseAuthorization` with the `(control_domain_id, authorization_locator)` key in store Operation; repeating the event does not create a second.
2. Fetch Guard only allows a request if `authorization_locator` is displayed on allowlist ControlDomain to the exact location (register/repository/path) and route. The arbitrary URL from CR is not accepted. Contact budget ControlDomain and Placement are checked.
3. Attempt reserves budget and writes `may_have_been_sent` to I/O.
4. Adapter makes exactly one request. Redirect beyond allowlist, route change and hidden repetition are prohibited; any of these is a Attempt refusal. Timeout or the cliff after the marker is uncertain outcome (the request could go away): for I14 and FSM 09, the new Attempt of the same fetch Effect is permissible only after the protocol NO_EFFECT; fresh Guard and free budget do not replace it. A separate new contact Effect is based on an explicit planning rule with its own budget expenditure, without announcing the previous outcome of NO_EFFECT.
5. The resulting bytes are stored with sha256; further verification in § 5.2 goes offline. Trust bundle `release_authority` is locally fixed; its update is a separate SecurityOperator procedure, not a network lookup in this thread.

Boundary: A fetch from an unverified CR can spend a contact budget – this is an availability risk (like B12), not a security risk; a budget prevents one CR from exhausting someone else’s Placement. The local cache of the verified envelope does not prove that the original fetch was limited; therefore, the fetch Attempt log is retained. The fetch route (separate control plane route or `transport.profile` CR) is § 9 - Q11.

<a id="55-негативные-тесты-кандидаты"></a>

### 5.5 Negative tests (candidates)

Alien principal; same revision, other target; same digest, another `clientRequestID`; other transport; other name CR; expired `notAfter`; revoked release authority key; signed Git commit without release authorization; fake revision annotation. Separately by SW01: authorize CR U1/G1, present the same payload for U2/G1 → R7; for U1/G2 with another spec → R4; repeat event U1/G1 → R1, the same Operation. § 5.4:locator outside allowlist → no network request; exhausted contact budget → fetch Attempt is not reserved; redirect to another host → refusal without a second request.

<a id="6-удаление-prune-и-finalizer-p04"></a>

## 6. Removal, prune and finalizer (P04)

Finalizer `aprime.pipeline-tool.dev/lifecycle`.

<a id="61-закрепление-lifecycle-до-dispatch--решение-кандидат-к9"></a>

### 6.1 Fixing lifecycle to dispatch - [Candidate Decision K9]

Acceptance of intent and admission to dispatch are separated. Operation goes through the states of `Accepted` → `LifecyclePinned` → (Effect /Attempt over FSM 09).

1. The store transaction records Operation in `Accepted`. Such a Operation **not** can get Attempt in `Reserved`.
2. Controller puts finalizer JSON Patch with operations `test /metadata/uid` = `cr_uid` and `test /metadata/resourceVersion` = read version.
3. Patch outcome:
   - success → transaction store: `LifecyclePinned`, write `pinned_resource_version`;
   - `409 Conflict` → re-read CR; if UID and `specDigest` are former and `deletionTimestamp` are empty, repeat the patch (limited to backoff); otherwise apply R0 (priority), then R3/R4.
   - `404 NotFound` or another UID (`test` did not pass) → Operation `Cancelled` (proof: record cancellation before dispatch, no Attempt is reserved);
   - `deletionTimestamp` has already been installed (API server forbids adding new finalizer to a removable object) → `Cancelled`.
4. Serialization of pin, dispatch and cleaning is set by the string `cr_lifecycle(control_domain_id, cr_uid, state)` with state `pinning` | `pinned` | `releasing` | `released`. Pin, dispatch transaction (§ 6.2) and clearing take it `FOR UPDATE`. Dispatch requires `pinned`; pin is not possible from `releasing`/`released`.
5. Recovery after Controller failure between 1 and 3 steps (patch may have passed, `LifecyclePinned` record lost). First, the identity store (I16) is checked: if an unavailable, empty or someone else's store has no action with finalizer, finalizer remains. Then:
   - Operation for `cr_uid` in `Accepted`, finalizer is, `deletionTimestamp` is empty → write `LifecyclePinned` (resume);
   - Operation in `Accepted`, CR is deleted → one transaction: Operation `Cancelled`, `cr_lifecycle` → `releasing`; only after a commit to withdraw finalizer, then `released`;
   - Operation for `cr_uid` in the verified store really no → the transaction creates `cr_lifecycle` in `releasing` (which prohibits the subsequent pin/accept for that `cr_uid`), then finalizer is removed. Cleaning is never output from an empty sample in an untested store.

Alternatively, set finalizer before writing Operation. Rejected: finalizer may then appear in CR, which Authorizer rejects, and another cleaning branch appears.

<a id="62-транзакция-dispatch-и-отмена"></a>

### 6.2 Transaction and cancellation

Before the transaction, the dispatch Controller reads CR through the Observe session: UID = `cr_uid`, `deletionTimestamp` is empty, its own finalizer is present, `specDigest` current generation = digest Operation. Attempt `Reserved → Cancelled` does not start the dispatch. This reading is an additional check, not a serialization: the removal of CR after it is possible. The serialization between cancellation and dispatch is set only by blocking the Operation line.

The Attempt `Reserved → Executing` transition (record `may_have_been_sent`, I12) is executed in a single transaction that:

1. Takes `SELECT … FOR UPDATE` strings `cr_lifecycle` and Operation and checks: `cr_lifecycle.state = pinned`, `LifecyclePinned`, `cancel_requested = false`, Operation are not superseded.
2. checks scope/epoch/lease (§ 7, paragraph 4) and the absence of active `placement_hold` (§ 7, C5);
3. rechecks the saved envelope on current trust epoch `release_authority` and `notAfter` on ClockPort; expired → Attempt `Reserved → Cancelled/AuthorizationExpiredBeforeDispatch`, recalled → `Reserved → Cancelled/AuthorizationRevokedBeforeDispatch` (FSM 09 does not allow `Reserved → Denied`); marker is not written, Operation receives a separate `AuthorizationExpired` / `AuthorizationRevoked` refusal, repeat - only new request ID; **[ed.] 5.3, candidate K14, not accepted]** Validity reserve. Expired for this test is considered and envelope, which has `notAfter − t < validity_margin`, and GuardDecision, which has an expiration date minus `t` less than `validity_margin`. `t` is the time of ClockPort in this transaction. The outcome is the same: `Reserved → Cancelled/AuthorizationExpiredBeforeDispatch` (or GuardDecision failure according to its protocol), the marker is not written. `validity_margin` > Expected time from marker writing to use-site gate PEP (§ 6.2) and is set by a profile, not an Executor. The purpose is only **affordability**: less often there is a branch "marker recorded, PEP refused on time", after which hold on C5 to B3 to remove nothing. **not** stock excludes expiration between the marker and PEP (pause, GC, crash, clock desynchronization), **not** is proof for C5 and does not allow to remove hold by the word Executor; The PEP keeps its own deadline check with no stock. The source of `t` and the matching with the database clock is open B13; until its decision, the candidate is not accepted.
4. It then writes `may_have_been_sent` with `dispatch_epoch`, `authorization_digest` and digest AuthorizedCommand and creates `placement_hold` (§ 7). Once written, these Attempt fields are unchanged.

After writing the Executor marker, PEP performs **full use-site gate** of the accepted protocol (AGENT-CONTEXT, protocol 10, "Key compromise", signature verification Witness at PEP); I07, I09 – I11, I21, I31 ), and not just the epoch check:

- AuthorizedCommand is associated with the exact digest plan, session, precondition and `authorization_digest` of this Attempt.
- GuardDecision did not expire on ClockPort, the watch is trusted.
- MutateOwned capability and cluster identity of the session match the plan.
- scope/holder/lease/epoch is current (§ 7 § 4 without writing);
- ArtifactAuthorization and trust epoch domains `artifact`, `release_authority`, `witness` current, keys not withdrawn;
- For Update, the signature Witness evidence of existing binding is independently verified by PEP against the fixed bundle; the recording of `valid` in the database is insufficient.

If PEP fails after the marker, Attempt is not declared `FailedNoEffect` by the word Executor itself: it passes the usual classification (Verifying/Indeterminate/Reconciling) as any Attempt with `may_have_been_sent`.

Cancellation (CR, R3/R4/R5) is a transaction that takes the same lock and puts `cancel_requested = true`:

- If no Attempt has `may_have_been_sent` → Operation and Attempt in `Reserved` → `Cancelled`
- If there is a → cancellation prohibits only **new** Attempt; the current passes Verifying/Indeterminate/Reconciling over FSM 09. The Kubernetes request is not revoked retroactively. Kubernetes fencing is not promised (I17).

<a id="63-удаление-cr"></a>

### 6.3 Removal of CR

| `deletionPolicy` | Removal of CR (including: Argo prune) | Withdrawal of finalizer |
|---|---|---|
| `Retain` (default) | Cancellation under § 6.2. After classifying all Attempt: store Operation → `retained`, BoundTarget is deactivated (Deployment remains, owner marker remains). | After recording `retained` and the final outcome or `AttentionRequired` for each Attempt with `may_have_been_sent`. `AttentionRequired` does not remove finalizer automatically (§ 9-Q6). |
| `Decommission` | A separate Guarded Effect `Delete` (Delete – FUTURE/OUT in THESIS, AGENT-CONTEXT) requires **separate** release authorization with `action=decommission`; without it → `AttentionRequired`, Deployment is not deleted. | After verified absence (ObservationWitness) or operator procedure. |

The Prune does not confer authority in itself (ADR-G § 3). For THESIS, only `Retain` is allowed. The `Decommission` in v1alpha1 scheme accepts, but the Controller always answers `AttentionRequired/DecommissionUnsupported` – **[Candidate decision K5]** so that the CR format is not changed later.

Prune before fixing finalizer (API server deleted CR immediately) → watch sees the deletion or the next step gets NotFound → Operation `Cancelled` by § 6.1 p. 3. The absence of CR is not currently proof of NO_EFFECT for the already dispatched Attempt: there is no such Attempt in this scenario because the dispatch requires `LifecyclePinned`.

<a id="7-scope-lease-epoch-cas-p03-i12-i16-i17-i24--решение-кандидат-к6-уточнено"></a>

## 7. Scope, lease, epoch, CAS (P03, I12, I16, I17, I24 ) — [Candidate Decision K6, refined]

Keys (ADR-G "Scaling", accepted); ARCHITECTURE-REPORT §4/§9):

- `ControlDomain` is an administrative area: one installation of A′, its trust bundles and store UUID (I16). THESIS: 1. The Worker receives `control_domain_id` from the configuration and checks with the store at launch.
- `Placement` – `(clusterIdentity, namespace, deploymentName)`; one precise target. Unique in ControlDomain. **[ed.] 5.10]** `clusterIdentity` is a physical cluster (§2.1), so one target available at two addresses is one Placement.
- `CoordinationScope` is the unit for which workers. v1alpha1 competes: exactly one Placement per scope (K6), the entire scope is reassigned.

Sketch of tables (TARGET, not migration; syntax PostgreSQL 16):

```sql
control_domains(
  control_domain_id uuid primary key,
  store_uuid uuid not null unique);

coordination_scopes(
  control_domain_id uuid not null references control_domains,
  scope_id uuid not null,
  epoch bigint not null default 0,          -- растёт при каждом claim
  holder_worker_id text,                    -- NULL = свободен
  lease_expires_at timestamptz,             -- время БД (clock_timestamp), не worker
  version bigint not null default 0,        -- CAS
  primary key (control_domain_id, scope_id),
  check ((holder_worker_id is null) = (lease_expires_at is null)));

physical_clusters(                          -- [ред. 5.11] удостоверенная регистрация, родитель gate (§2.1)
  control_domain_id uuid not null references control_domains,
  physical_cluster_id uuid not null,        -- выдаёт регистрация; не hash endpoint/roster
  cluster_identity text not null unique,    -- [ред. 5.13] RG-02, вычисляется один раз, неизменна
  state text not null default 'active'
    check (state in ('active', 'retired')), -- [ред. 5.13] RG-08; строка не удаляется
  primary key (control_domain_id, physical_cluster_id));

placements(
  control_domain_id uuid not null,
  placement_id uuid not null,
  scope_id uuid not null,
  physical_cluster_id uuid not null,        -- [ред. 5.11] вместо cluster_identity text
  namespace text not null, deployment_name text not null,
  primary key (control_domain_id, placement_id),
  foreign key (control_domain_id, scope_id)
    references coordination_scopes (control_domain_id, scope_id),   -- C2
  foreign key (control_domain_id, physical_cluster_id)
    references physical_clusters,           -- [ред. 5.11]
  unique (control_domain_id, physical_cluster_id, namespace, deployment_name),  -- C3
  unique (control_domain_id, scope_id));    -- C4: К6, один Placement на scope
```

Required limitations of the new scheme:

- **C1** All Operation /Effect/Attempt/binding/budget tables carry `control_domain_id` and refer to the composite FK `(control_domain_id, placement_id)`; single FK to `placement_id` or `scope_id` is prohibited.
- **C2** Composite FK `placements → coordination_scopes` does not allow Placement to refer to the scope of another ControlDomain.
- **C3** One precise goal is one Placement in ControlDomain. **[ed.] 5.11]** The target is set by the UUID of the registered physical cluster, not by the `target.clusterIdentity` string from CR: CR - the value is first allowed through a certified registration (§ 2.1), and only the result goes into the key. Otherwise, two line representations of a single cluster would give two Placements for one purpose. **[ed.] 5.13]** Canonical string – RG-02 (`physical_clusters.cluster_identity`), issuance UUID – RG-01. New work is accepted only for registration in the state of `active`; transfer to `retired` - at the closed gate and proven completion of late-set, under the lock gate (RG-08). `roster_version` and `cluster_generation` (K22/K23) are not stored here, but in the gate string of this cluster: their increase and reconciliation when consumed go under one exclusive lock of this line, as in the SQL-core gate. Full roster, base and actor - in the journal add-only (K21). Here is the immutable identity and state of registration.
- **C4** (K6) One Placement on the scope; filmed when sharding with grouping.
- **C5** **[K10]** `placement_holds(control_domain_id, placement_id, attempt_id, created_at, released_at, release_proof_ref)` with a partial unique `(control_domain_id, placement_id) WHERE released_at IS NULL` index. Hold is created in the same transaction as `may_have_been_sent` (§ 6.2 para. 4), and is not withdrawn as Attempt, but only with a typed base:
  - `Succeeded` with valid Witness evidence → hold removed; binding updated
  - `FailedNoEffect` with protocol NO_EFFECT → hold is removed; the new Attempt **equally** Effect is allowed through the new Guard.
  - `ReconciledAbsent` → is only allowed **new** Plan /Effect via Guard, same-Effect retry prohibited (FSM 09). **[ed.] 4]** One evidence of the current absence of hold **not** removes: it does not preclude later application of a request for this or earlier Attempt (I17). Hold is withdrawn in the same way as after `AttentionRequired` unless there is a separate **completion proof**. Completion proof is the verified final server response associated with this physical Attempt (B09), in the absence of other potentially late Attempt s of this Placement. `Verifying` or stored Receipt is not enough. With completion proof hold is removed after fresh Witness evidence on the new challenge, without operator interchange. The conditional rule B3 ([`DRAFT-ADR-implementation-SecureWorkload-2026-10-01.md`](../../../../handoff/ARCHIVE.en.md#draft-adr-implementation-secureworkload-2026-10-01.md)) can replace this requirement only after passing its gates, including B08.
  - `AttentionRequired` → hold **remains**. It is only recorded by the SecurityOperator operator denouement (§ 9 – Q6), containing fresh Witness evidence of the current state of the target, obtained from the new challenge after the denouement request. **[ed.] 4]** In addition, the interchange requires a reference to the completion/stop proof for all potentially late Attempt s of this Placement. Operator principle and reason are not such proofs. As long as the proof protocol is not defined and the conditional rule B3 is not included, hold is not removed. This limitation of availability is consciously accepted (Q6). The denouement does not change the Attempt verdict or turn UNKNOWN into NO_EFFECT; only the new Plan /Effect is allowed to be read fresh through Guard. The expiration of the deadline hold does not remove. It is the hold, not the list of states, that serializes R3.
- **C6** `effect_attempts.dispatch_epoch` NOT NULL at `may_have_been_sent`; epoch does not change after writing.
- **C7** `accepted_intents` UNIQUE over `(control_domain_id, client_request_id)` and `(control_domain_id, authorization_digest)` (K8).

Protocol (single field names):

1. **Claim**: `UPDATE coordination_scopes SET holder_worker_id=$w, epoch=epoch+1, lease_expires_at=clock_timestamp()+$ttl, version=version+1 WHERE control_domain_id=$d AND scope_id=$s AND version=$v AND (holder_worker_id IS NULL OR lease_expires_at <= clock_timestamp()) RETURNING epoch, version`. No string, no owner. Repeated claims by the same worker after the expiration of its own lease also gives a new epoch.
2. **Renew**: `… SET lease_expires_at=clock_timestamp()+$ttl, version=version+1 WHERE control_domain_id=$d AND scope_id=$s AND holder_worker_id=$w AND epoch=$e AND lease_expires_at > clock_timestamp()`. Epoch doesn't change. lease is lost: worker stops working on scope and can only pass the claim again. Renew each ≤ `$ttl/3`.
3. **Release**: `holder_worker_id=NULL, lease_expires_at=NULL, version=version+1` provided that it renews. Epoch doesn't change.
4. **Every transition** Operation /Effect/Attempt in scope is executed in a transaction with `SELECT … FROM coordination_scopes WHERE control_domain_id=$d AND scope_id=$s AND holder_worker_id=$w AND epoch=$e AND lease_expires_at > clock_timestamp() FOR SHARE`; no string → rollback. For the transition `Reserved → Executing` additionally `lease_expires_at - clock_timestamp() >= $dispatch_margin`, where margin is greater than the maximum time I/O request Executor (otherwise the request will leave after the expiration of lease).
5. Immediately before dispatch, **Executor PEP** performs the complete use-site check in §6.2, including the check in item 4 without writing any state.
6. **Claim.** (including a repeated claim by the same worker) the new owner first finds Attempt with `may_have_been_sent`, `dispatch_epoch < epoch` and no terminal outcome and classifies them through ObservationWitness/reconciliation; repeating the same Effect only after protocol NO_EFFECT (I14). Blind redispatch is prohibited.
7. Fair Boundary (I17): lease does not shield an already sent Kubernetes request; the old owner could send a request before losing lease. Consequence protection is UID/resourceVersion precondition (I05), C5 and reconciliation, not lease.
8. I24: reassignment scope = claim with growth epoch; old epoch does not pass 4 → simultaneous right of mutation of two owners is impossible on the store side.

lease time is taken from `clock_timestamp()`, not `now()`/`statement_timestamp()`, so that a long transaction does not verify lease at the time it starts. The divergence from ClockPort and the boundary of `expires_at` is open B13.

Negative tests (candidates for new SQL-base, disposable PostgreSQL): two worker make a claim at the same time → exactly one; outdated `version` → claim rejected; expired lease in live worker → its transition and renew rejected; repeated claim by the same worker → new epoch, former Attempt are classified; Placement with the scope of another ControlDomain → violation of FK; second dispatched Attempt to the same Placement → violation of C5; crash after `may_have_been_sent` → the new owner does not make a dispatch before classification; repeat watch event → no second Operation.

<a id="8-сводная-таблица-случаев-sw01sw04"></a>

## 8. Summary table of cases (SW01 – SW04)

The state of Attempt is according to FSM `diagrams/09-effect-attempt-state.mmd`. "Not Now" (`CurrentAbsenceObserved`) is never read as NO_EFFECT (I14).

| Chance. | Expected outcome | Operation / Attempt | Conditions for sending |
|---|---|---|---|
| Repeated event U1/G1 | same Operation (R1 ) | unchanged | former |
| Same payload on U2 (recreate/copy) | `Rejected/AuthorizationReplay` (R7) | There is no new Operation | forbidden |
| U1/G2, other spec, same request ID | `Rejected/RequestIDReuse` (R4) | Former: not dispatched → `Cancelled`; otherwise classified | forbidden |
| U1/G2, new ID request and authorization | new Operation (R3) | Previous PostPrevious Not Sended by `Cancelled` | `LifecyclePinned` + C5 + scope/epoch |
| U1/G2, only the locator has changed | `Rejected/AuthorizationLocatorChanged` (K7') | Former: not dispatched → `Cancelled`; otherwise classified | forbidden |
| Removal from the previous generation | R0 takes precedence over R2 § 6 | asymmetrically | prohibited for non-sending |
| Crash after finalizer patch to `LifecyclePinned` | renewal under § 6.1 para. 5 | Operation `Accepted`: `LifecyclePinned` or `Cancelled` | only after `pinned` |
| Two recovery worker: one pin/dispatch, the other cleanup | `cr_lifecycle FOR UPDATE` serialization | finalizer is not removed until Operation is capable of sending | `cr_lifecycle.state = pinned` |
| After the marker, the GuardDecision key/expired/fake `valid` in the database is withdrawn | PEP refuses (§ 6.2) | Attempt is classified, not `FailedNoEffect` by Executor. | zero mutations after refusal; the departed request is not withdrawn |
| A: `AttentionRequired`, then a new request B for the same Placement | B accepted, but dispatch awaits | hold A active | only after operator decoupling with fresh Witness evidence (C5) |
| A: timeout → Reconciling → `ReconciledAbsent`, then query B | B accepted, but dispatch awaits | Hold A Active: Current Absence Does Not Preclude Late Create A | After completion proof (B09) or operator denouement, then fresh Witness evidence on the new challenge (C5, ed.). 4) |
| Locator outside allowlist/budget is exhausted | Fetch is not complied with (§ 5.4) | Fetch Attempt is not reserved | deploy Operation is not created. |
| Prune before installation of finalizer | `Cancelled` (§6.1) | Attempt not reserved | never comes. |
| Prune after finalizer, Attempt in `Reserved` | `Cancelled` (§6.2) | Operation `Cancelled`, then `retained`, finalizer filmed | forbidden |
| Prune after `may_have_been_sent` | classification, then `retained` | Attempt: Verifying/Indeterminate/Reconciling → terminal or `AttentionRequired` | No new Attempt s; finalizer held to exodus |
| lease out of worker | Transitions rejected (§ 7 para. 4) | Attempt unchanged; after claim, classification according to 6 | Only after the new era and only after the classification |
| Placement/Operation of the other ControlDomain | FK C1/C2 violation, transaction failure | not created | forbidden |
| The `release_authority` key is withdrawn or `notAfter` has expired after `Reserved`. | refusal upon recheck § 6.2 para. 3 (I21) | Attempt `Reserved → Cancelled` with typed cause, no marker Operation – `AuthorizationRevoked`/`AuthorizationExpired` failure, does not come to life; repeat – new ID request (K7′) | forbidden |
| Fetch: timeout after marker | The outcome of the fetch is uncertain (§ 5.4) | The new Attempt of the same fetch Effect is not created. | Only after the NO_EFFECT protocol. |

<a id="9-рекомендации-по-решениям-и-открытые-вопросы"></a>

## 9. Decision recommendations and open questions

Accepted requirements (not resolved here): Argo applies only CR, dedup key ADR-G, release authorization ADR-G § 4, `Retain` by default, lease/epoch/CAS in PostgreSQL, FSM 09, I01 – I31.

| Decision | Recommendation | The alternative |
|---|---|---|
| K1/Q1 | Accept: A′ creates Deployment entirely and v1alpha1 updates only the image | K1′ – rejected (§ 1) |
| K2/Q2 | Adopt: CR in namespace goals | cross-namespace target - FUTURE, separate ADR |
| K3/Q5 | Adopt as amended § 5.3 (`expectedDeploymentUID`) | prohibit transfer: after recreate only manual operator procedure |
| K4/Q4 | DSSE `release-authorization/v1` in a separate repository located on `authorizationLocator` (OCI - repository or separate authorization repository); releases a separate CLI release authority with its own key (in test environment - the owner's file key, in production - KMS). OCI referrers – only transport and search, not proof | the same commit as CR is not possible (§ 5.1a) |
| K5 | Accept | — |
| K6/Q7 | Accept: one Placement on scope; production gate "two workloads, two replicas" - two scope, perform | Grouping Placement in scope with the number of purposes where the cost of claim is noticeable; then C4 is removed |
| K7'/Q10 | Adopt for the first profile (protocol recommendation): new authorization - new request ID (§ 4.3) | K7 - later a separate contract change |
| K10 | Placement hold, removed only by a typed base (§ 7, C5) | 2 Editorial State-Oriented Index – Rejected: Freed Placement in `AttentionRequired` |
| K11 | Fetch Authorization – Separate Guarded Contact Effect (§ 5.4) | Authorization is transmitted to CR inline - limited by the size of the object and re-enters the self-link |
| K12 | `sourceRevision` in CR, `intentRevision` only in signature, stable `authorizationLocator` (§ 5.1a) | Two-step signature after Create |
| K8 | Request ID once in ControlDomain | `(cr_uid, client_request_id)` uniqueness is weaker, replay on another CR is cut off only by comparison of fields |
| K9 | Operation `Accepted` → finalizer → `LifecyclePinned` → dispatch | finalizer before writing Operation – rejected (§ 6.1) |
| K14 (ed. 5.3, candidate | Validity margin envelope and GuardDecision when writing a marker (§ 6.2 para. 3); only measure of availability, no proof | without stock – each PEP refusal on time after the marker leaves hold to operator procedure with completion/stop proof |
| K13 (ed. 5) | POST Create → conditional migration of managedFields `Update→Apply` with `remove f:spec/f:replicas` only if available. 5.1 ) → full SSA Update (§ 1 ) | SSA Create – Violates I04 POST + strategic-merge PATCH – the server will not detect the owner of the field. POST + Minimum Apply - Self-Conflict (D1) |
| K15 (ed. 5.4, adopted by 08.10.2026) | In the target namespace there is no mutating admission to `apps/v1 deployments` CREATE/UPDATE, **[ed.] 5.13]** including sub-resources `scale` and `status` (§ 1); profile verification - candidates 2 - 6 P\ *; **[ed.] 5.5]** second base: violation removes and fencing Update over UID/RV (A-07, A-13). | allow mutating admission - you need a separate wire test Update after the server mutation, before it I01/I02 is not approved |
| K16 (ed. 5.5, adopted by 15.10.2026) | Mutating and Validating Admission Objects Rights – Only for Principal outside Runtime A′ (§ 1, Clause 3 P\ *) | without limitation: any cluster-scoped admission object writer stealthily for A′ captures mutation area accuracy and fencing update |
| K15, rule of verification (ed. 5.7, adopted 15.10.2026) | Mutating object on Deployment CREATE/UPDATE is excluded from target namespace only by `kubernetes.io/metadata.name` or rules without deployments (§ 1, AR-02). | without a rule, the profile does not qualify |
| K17 (candidate, postponed 15.10.2026) | Rights to affecting profile dependencies (tags namespace, params, authorization) – with the principal K16 | prior to the decision, the first profile excludes such dependencies (K18) |
| K18 (ed. 5.7, adopted by 15.10.2026) | First profile: Policies and webhook on K13 without CEL `authorizer`, `namespaceObject` and params (§ 1) | Holding these dependencies through K17 and attestation is harder to check, delayed |
| K19 (ed. 5.7, adopted by 15.10.2026) | Unscheduled change of profile - incident SuspendedUntrusted without automatic renewal (§ 1) | without the accepted reaction, the basis of stability for B3 is not accepted. |
| K20 (ed. 5.8, adopted by 15.10.2026) | Change of admission only after proven completion of late-set and with continuity statement. 3 § 1 ); with UNKNOWN, a scheduled change is not possible. | P1 compatibility with old late-set or independent stop/fencing – future options |
| K21 (ed. 5.12, adopted by 16.10.2026) | Roster - entry under a separate platform role without signature, log only for addition under gate lock; role is not issued runtime A′ | signed roster – candidate of the following profile (no key circuit, B13, I32) |
| K22 (ed. 5.12, adopted by 16.10.2026) | UID/TLS mismatch/generation – incident; announced new generation – new qualification, rechecking of bindings, failure of unused and classification of consumed marker | UID and TLS without generation from the platform do not catch etcd recovery and clones; undeclared recovery is not detected |
| K23 (ed. 5.12, adopted by 16.10.2026) | Change roster without changing and restarting instances - CAS under gate lock with `roster_version`, failure marker of the previous version, reconciliation of the version in `ConsumeDispatchUse`; otherwise K20/K19 | without reconciliation when consuming marker of the old route manage to consume before failure |
| K24 (ed. 5.13, adopted by 16.10.2026) | Component A′ in case of cluster mismatch can only suspend gate: separate role, one `suspend_untrusted` procedure, typed observation, without CAS; opens only platform role after qualification (§ 1 ) | without the right to suspend runtime, seeing a discrepancy, would have to get the role of platform with the right to change roster (violation K21) |

Open questions (to be solved before CRD code):

- **Q3**: allowlist `workload.template`. The presenter's suggestion: allow tags/annotations pod (except the prefix A′), containers with `name`, `command`, `args`, `ports`, `resources`, probes, `env` with a value or `configMapKeyRef` / `secretKeyRef` of the same namespace, volume `configMap` / `secret` / `emptyDir`; prohibit `hostPath`, `hostNetwork` / `hostPID` / `hostIPC`, `privileged`, `allowPrivilegeEscalation: true`, added capabilities, `serviceAccountName` except as specified by policy, images without digest. This is the mutation boundary: the owner/leader decides, not the Copilot.
- **Q6**: Operator procedure for `AttentionRequired`. Sketch: Separate principal SecurityOperator, command with cause records the decision in store; finalizer only shoots Controller after this recording, never `kubectl edit`. I need a separate document.
- **Q8**: API group name and tag/annotation prefix – you need a domain owned by the project owner.
- **Q9**: confirm K12 - separation of `sourceRevision` (in CR) and `intentRevision` (in signature only) and deviation from the literal list of fields ADR-G § 1 (§ 5.1a).
- **Q10**:K7′ for the first profile (recommended by the protocol author and reviewer).
- **Q11 (new)**: fetch authorization route – a separate control plane ControlDomain route or selected `transport.profile` CR; fallback is prohibited in both cases.

<a id="10-трассировка-к-воротам"></a>

## 10. Tracking to the gate

| Gateway. | Where the contract closes | How to check |
|---|---|---|
| P01 | § 3, K1, K13 | kind + real Argo, self-heal on; B08 live (`conformance/kubernetes`, test environment `scripts/b08-disposable-stand.sh`) with isolated cases of K13 |
| P02 | §5 | unit (Authorizer) + envtest |
| P03 | § 4, § 6.2, § 7 (C5, K10) | SQL Concurrency Test + Envtest with two managers |
| P04 | §6 | envtest: delete with Retain/Decommission, prune before/after finalizer |
| P05 | § 7 (keys), out-of-contract operation | load profile, after the core |
| P08 | §4.1, §5, §5.1a | unit for each predicate field + SQL test UNIQUE K8 |
| P09 | §2.2, §3 | Envtest: stale observedGeneration; third-party manager |
| I01–I05, I18–I20 | §2.1, §3, §4, §5.3 | as in AGENT-CONTEXT |

<a id="11-что-этот-документ-не-утверждает"></a>

## 11. This **not** document states that

It does not describe an implementation; no code, CRD or SQL, has been created or verified from it. **[ed.] 5.13]** Isolated SQL-core gate (`0e9b83d`) implements part of K20-K23 according to the gate/store specification on synthetic premises; it does not implement this contract (CRD, Controller, Operation /Effect, Placement § 7). Negative scenarios are candidates who have not been tested. Behavior § 6 (finalizer, NotFound, `deletionTimestamp`, JSON Patch `test`) is a hypothesis of pre-envtest implementation. Does not prove the identity of the cluster (enrollment is required by I06). It does not promise exactly-once and fencing Kubernetes API (I17). Does not replace ADR: Candidate decisions must be submitted to ADR or a separate ADR by the owner.

[Source document](../../../../handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md)
