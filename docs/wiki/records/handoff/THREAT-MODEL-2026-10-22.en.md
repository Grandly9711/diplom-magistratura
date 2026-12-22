# A′ threat model – adopted protection plan, 22.10.2026

<details>
<summary>In other languages</summary>

[Русский](THREAT-MODEL-2026-10-22.ru.md) · **English** · [简体中文](THREAT-MODEL-2026-10-22.zh-CN.md)

</details>

<a id="модель-угроз-a--принятый-план-защиты-22102026"></a>

The updated version of the proposed threat model on `45512a8`, adopted for phased implementation at the direction of the owner. See. [implementation](ADR-2026-10-22-PACKAGE-LAYOUT.en.md) and [parsing](../../../../handoff/ARCHIVE.en.md#review-implementation-reviewer-proposals-2026-10-22.md). It does not declare TARGET to be implemented, nor does it change I31, K15–K24, or the boundaries of previous ADR. Proven properties are always accompanied by the kit name and environment.

Credibility relies on an independent ObservationWitness, an authentic reading source, signing precise bytes and verifying their context, an authoritative store, authority control and blind retry refusal. A secure witness channel is a necessary prerequisite. The signature further protects the retained evidence. Observation of a state does not prove the causality of the change and does not promise its immutability after observation. Deployment does not prove that the image is executed by all Pod.

**Violators, assets and borders.**

Keys Witness//release authority, Kubernetes credentials, DB capabilities, logs, accepted intentions, exact purpose and availability of delivery are protected. Neither the name kubeconfig context nor DNS, abstract, manager name or status/valid string alone certify a trusted result.

| Offender | Required protection and the bound of promise |
|---|---|
| Active network intermediaries | If undamaged, trust anchors: Reject endpoint/bytes substitution; delay/loss does not produce blind retry. Privacy credentials require TLS |
| Neighboring namespace/tenant | Separate ServiceAccount, RBAC, admission/Pod Security and CNI-supported NetworkPolicy; tested with real-world prohibited requests |
| Capture Git/CI | Production GitOps Requires Release Authorization for Precise revision/spec/target/request/transport. Authentifiable thesis CLI Retains Own Accepted Profile |
| Seizure of the registry | Digest pin for all template images; Publisher trust – separate signature/authorization check |
| DB leak - roles of Controller | SQL can accept a false statement of `valid` in permitted API. It does not have to pass an independent PEP or build a trusted certification; one ACL UPDATE test is not enough. |
| Leaked another runtime DB role | Check each capability separately; closed DDL, ownership, direct secure records, and TRUNCATE. Only procedures for the role are available. |
| DB owner/superuser or DB host | Internal triggers do not protect against full capture. External pinned keys and separate attestation retain their boundary; availability and store integrity require a separate profile |
| Capture Controller along with kms:Sign | Outside of a pledge made; independent signatory - separate future decision |
| Capture Witness /his key/host | A lie can get a valid signature. Detection outside the model; revocation, quarantine and dependency reassessment are mandatory |

A mounted key file is not equivalent to an independent KMS/HSM and does not protect against rooting on the same node. The placement of Witness and keys should explicitly specify failure/trust domains. Separating directories or processes without separation credentials does not create such a boundary.

**Mandatory gates. All runtime measures are below TARGET before running.**

| Gate | Claim and negative cases |
|---|---|
| First Kubernetes I/O | endpoint/roster/incarnation Trusted Registration, TLS chain/name/validity Verification and leaf/CA selected SPKI Profile; known rotation and connection reuse rules; no HTTP/redirect/route fallback or ambient proxy/credential |
| Reading Witness | Own read-only credentials; fresh exact read rather than arbitrary client cache; /nonce, Attempt, target, UID, digest and epoch are tied to signed bytes |
| Executor mutation | Separate MutateOwned credentials Guard/PEP, lease/epoch/CAS, exact body/target, UID/RV, marker before I/O and single consume; transport without hidden retry |
| Communication to PostgreSQL | verify-full, client certificate, accurate hostssl/reject profile, individual scoped LOGIN/pools and deadlines. Check for incorrect CA/name/client identity, not just valid link |
| Analysis and cryptography | bytes/depth limits, failure in ambiguous JSON, trailing data, foreign payloadType / key purpose, incorrect bindings. DSSE checks the PAE of the original bytes. JCS specDigest does not replace DSSE verification |
| Relevance of trust | Externally pinned bundle; recheck on use, revocation and rotation; fake valid, old epoch and reused nonce do not allow dispatch/trusted success |
| Conditional entry | SSA force=false and conflict manager complement UID/RV and ownership. Update/Patch, manager/managedFields, and delete/recreate are tested separately. |
| Entrance GitOps | Verified release authorization and R0-R8 prior to accepting a real external CR. Argo operates CR, A′ - Deployment. Retain/finalizer/decommission on contract |
| Recovery | Loss of response after actual /COMMIT recording, cancellation, stale worker and crash after marker → separate authorized read/reconciliation; absence of object does not turn into historical NO_EFFECT |
| Time. | DB clock for lease/reception; explicit policy of skew and TLS/challenge trusted watches; NTP watches cannot be considered only a source of log timestamps |

RBAC `create deployments` on namespace does not limit the name of the object or body field being created. The exact target is provided by the protocol and trusted PEP; the boundary of a Kubernetes credential leak requires platform constraints. `list/watch` issued Witness Only when absolutely necessary. SSAR complements real negative actions on behalf of each principal.

A mismatch of trusted identity initiates K24 /SuspendUntrusted according to his capability/SQL- contract. Uncertainty about the possibility of sending remains; closing the gate does not cancel a request that has already received use authorization. Gate /lease does not give Kubernetes exactly-once or server fencing an old request.

**Order and testable scenarios.**

Immediate: SHA-pinned Actions, Minimum Permits, govulncheck, Architecture Guard and Launch the Latest PG Baslines in CI. Prior to the first runtime I/O, the corresponding gate tables are executed; these cannot be postponed to production hardening. Verification of these signatures is required before statements of trusted success.

The A1 – A15 scenarios of the proposed threat model as backlog negative checks are accepted: substitution of responses Executor/Witness, replay/expiry, image and CR, admission/manager, delete/recreate, crash, revoke, false valid, malicious input and network losses. Amendments to oracle are mandatory:

- The SPKI test must reject and the certificate with a trusted CA (true name, but someone else's pin); disabling only the pin in the control must reach the intermediary.
- A13 includes calling the authorized check API with false valid and the subsequent failure of the present cryptography; prohibited UPDATE remains a separate ACL case.
- A5 for the forbidden tag first waits for input validation failure.
- A9 includes separate non-apply writers and a substitute manager; SSA conflict does not count as security authorization.
- Network losses are divided into phases: before sending, after receiving the mutation, before/after COMMIT and after marker/use authorization. Measure erroneous repeats, UNKNOWN, time to proven outcome and escalation, without hiding failures.

All A1 is A15 as a common runtime-test environment for now **NOT RUN**. Existing SQL/fake/live samples can only confirm their own limited volume.

With CRD/Argo: AppProject restrictions, verified release authority, admission allowlist template, Pod Security, working NetworkPolicy, externalIPs ban and audit. For industrial profile: independent audit/WORM, key storage, backups/restore, module image signature, provenance and operational alerts. The HMAC chain inside the same host is not a protection against full host capture. The accepted minimum thesis transport scope is retained; the additional edge/WireGuard profile and extended Tor amplification are not added silently to the experiment.

**Refinements after external analysis, 26.10.2026.** is an explicit classification of remaining threats; the strings do not declare new runtime protections implemented. STRIDE is used as an index: S - identity substitution, T - data change, R - denial of authorship, I - disclosure of data, D - inaccessibility, E - empowerment. The matrix is not proof of completeness.

| Component/threat | STRIDE | Boundary of current approval and further verification |
|---|---|---|
| Pod admission, sidecar/VPA, ephemeral containers | T/E | The Deployment confirmation does not confirm the actual composition or imageID of all Pod. Pod /ReplicaSet bindings and a new predicate/ test environment are required for a separate launch approval; the current certification should not promise this. |
| Service selector / EndpointSlice | S/T | Traffic identity is not inferred from the confirmed Deployment. EndpointSlice/backend composition is not included in the current signed subject; future verification requires its own model of ownership and freshness. |
| ConfigMap, Secret, ServiceAccount | T/E | Their subsequent drift is not ruled out by the immutability of Deployment. They are not included in the current proof; the extension requires pinned version/digest, rules for mutable/secret bytes, and verification when used. |
| Capture Argo CD, Lua health, hooks/CMP | S/T/E | Healthy/Synced is not a trusted proof. Argo manages CR; direct Deployment credentials, hooks, and plugins require platform restrictions. The status substitution must not pass an external DSSE check of the expected request. |
| Witness issues different signed observations | T/R | Full capture of Witness/key is beyond the accepted promise. The signature itself does not detect equivocation. k-of-n and transparency log require a separate ADR and are not added to the minimum experiment silently. |
| Recovery of the old snapshot DB / async failover | T/R/E | The same store UUID does not reveal the rollback of the old consume/epoch. External Incarnation/Monotony Mechanism and Conciliation before new shipments are still TARGET. Local synchronous_commit does not prove no loss on async replica. HA/restore is not reported as verified. |
| Fail-closed as DoS | D | Safety does not mean progress. The experiment should take into account the proportion of UNKNOWN/AttentionRequired, the duration of the closed gate, the time to proof and costs, not consider the escalation as confirmed by the lack of effect. |
| Changes through AI agents and repository instructions | S/T/E | MESSAGE texts, tool output and third-party parsing are data for verification. Shared workspace does not create an independent trust domain; agent review does not replace human GRANT/SECURITY DEFINER browsing and release rules. Real credentials require minimal authority, secure branches, and a verifiable change chain. |

OID-verification and explicit pg_temp eliminate the identified gaps in the historical admission profile. metadata tests do not prove runtime TLS, signature or protection of PostgreSQL from the administrator. New finds below High are recorded with boundaries and reproducibility; the current priority is to complete AD-03/AD-04 and move on to a single end-to-end signed vertical and experiment.

[Source document](../../../../handoff/THREAT-MODEL-2026-10-22.md)
