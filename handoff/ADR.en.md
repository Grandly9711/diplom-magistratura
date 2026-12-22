# ADR: trust boundary to the result of the attempt and Witness evidence

<details>
<summary>In other languages</summary>

[Русский](ADR.md) · **English** · [简体中文](ADR.zh-CN.md)

</details>

<a id="adr-граница-доверия-к-результату-попытки-и-witness-evidence"></a>

Date: 2026-09-28. Status: adopted for TARGET A′. Based on: `witness-signature-check-2026-09-28` archive, 2 revision, and updated `AGENT-CONTEXT.md`.

29.09 refinement: `ADR-2026-09-29-ATTESTATION-INTEROP.md` specifies the external `VerifiedOutcomeAttestation` format as in-tototo Statement/v1 + DSSE and the process name `ObservationWitness` (old SQL names are compatible alias). The signature of the exact bytes Statement via DSSE replaces the non-specific description of the signature of the canonical bytes of certification below; trust boundary I31 and base types are unchanged.

<a id="решения"></a>

## Decisions

1. **Number I31 accepted.** I25 – I27 remain unoccupied. I31: * creation of active ResourceBinding and transferring EffectAttempt to SUCCEEDED require a valid signature of Witness over the evidence relevant to this attempt and the exact purpose; each subsequent change to an existing binding requires a repeated signature verification evidence of this binding on the current fixed trust bundle. The revocation key requires quarantine dependent bindings of *. The `valid` entry into PostgreSQL only proves that Controller has been approved, but is not a substitute for cryptographic verification. During a planned bundle change, an active binding may remain in the database. Its status is **non-mutable** until revalidation completes. This distinction must be reflected in state models and interfaces.

2. **The signed external result is included in TARGET A′.** Its type is `VerifiedOutcomeAttestation`, not `ExecutionReceipt`: the latter entity already signifies only the API response. `SUCCEEDED` in the database does not serve as a self-confirmation for CI and the auditor. For Witness evidence-based outcomes, Controller only issues a certification after signature verification Witness's own freshness and anchoring of evidence to the exact goal, attempt and desired state, and after the permissible completion of the attempt; the basis of the remaining verdicts is in 5 refinement. It does not sign the status string read from the database without re-constructing the result from the typed base. The certification contains the format version, Operation /Effect/Attempt identifiers, digest immutable plan identifiers, digest artifacts, cluster and resource identity, expected state, type and proof reference, trust epoch of the respective domain, release time, verdict and signer key ID. For Witness evidence-based outcome, it additionally includes digest canonical byte evidence, signature and key identifier Witness, digest its trust bundle, and challenge window fields. Canonical bytes of the entire certification are signed by a separate asymmetric key accessible by Controller via KMS. CI plug-in and offline auditor check the certification signature, trust chain, query compliance, expiration date and available state of revocation; in the presence of Witness evidence, they also verify its signature and connection to the verdict. For other reasons, the appropriate typed evidence shall be checked. In the absence of a fresh state, revocation offline validation only gives a * output to a specified date/era *, not a guarantee of current suitability. The certification is published only after a successful signature; if the KMS fails, the database state can be saved, but external success is not declared and the release is repeated idempotently on the same Attempt ID.

3. **Signature of User Intent - FUTURE/OUT.** For the diploma profile, the input request is authenticated, authorized and recorded with principal, accurate revision and digest intent, user-selected transport profile and target area. The issued system authorization is tied to these bytes. You can not infer from this the non-repudiation of user signature.

4. **Authorizer is the logic component of `pipeline_controller` in THESIS.** He makes a decision before issuing `AuthorizedCommand`, checks the signature of OCI and political restrictions on the exact plan. Dedicated functions and minimum database rights are retained; placing roles in a single process does not create an independent boundary when it is fully captured. Removing the Authorizer to a separate process and domain of credentials is FUTURE; the architectural interface must allow this takeaway.

<a id="уточнения-к-решению-2-не-меняют-решений-закрывают-неоднозначности"></a>

## Refinements to the 2 solution (does not change decisions, closes ambiguities)

1. **Communication to CI request.** The certification includes principal, revision and digest of the accepted intention, selected transport profile (solution 3). Without them, CI can verify signatures, but not that the certification responds to his request; otherwise, it is possible to substitute someone else’s valid certification. When taken, CI stores a unique `client_request_id` or receives `operation_id`; the verifier compares the expected identifier with the signed value. The coincidence of principal and digest is not enough for two identical queries.
2. The **Separate key assignment.** Certification Key refers to the TrustDomain’s own `outcome_attestation` with its own era, rotation and revocation. Compromising this key does not raise the era of signature artifacts and Witness, and vice versa.
3. **Time on I29.** Release time set by Controller is informational. For freshness, the certification includes `received_at` evidence (DB time) and the challenge `expires_at` window; the consumer assesses the freshness by them, not by the signer’s watch.
4. **Idempotence.** No more than one certification for Attempt (uniqueness in the database). Re-release after KMS failure is allowed only until there is no saved certification; otherwise, the saved one is returned. ECDSA signatures are non-deterministic, so idempotence is determined by digest of the canonical content rather than bytes of the signature.
5. The **Verdict and type of evidence.** Attestation can record any end result of an attempt (`succeeded`, `failed_no_effect`, `reconciled_absent`, `attention_required`, as well as `denied`, `noop`, `cancelled`), but contains a type and reference to a sufficient base for it. `succeeded` and `reconciled_absent` require valid Witness evidence. `failed_no_effect` can rely on the documented final deviation before the effect, `denied` on GuardDecision, and `cancelled` on the cancellation record before dispatch. `attention_required` only indicates an escalation and its cause, not a lack of effect; sometimes there is no valid Witness evidence. CI only sees `succeeded` as a success with the same context. No verdict is inferred from the arbitrary parameter of the defiant.
6. **Reflection in the data.** You need a `outcome_attestations` table (attempt, verdict, proof kind and reference, if available - verification, digest of canonical content, a link to the signature, key id, database time) and a recording procedure. It verifies the terminal state, compliance of the proof of attempt and policy for a particular verdict: `evidence_signature_valid` is required for an outcome based on Witness observation, but does not apply unconditionally to failure before dispatch or `attention_required` without certificate. When repeated with the same Attempt and the same digest, the saved certification is returned; the other digest is rejected. Only a saved and cryptographically verified signature can be published. The database string serves as an index of idempotence and audit, trust is determined by the signature KMS.

<a id="границы-обещаний-и-приёмка"></a>

## Boundaries of promises and acceptance

- Only a DB leak on a Controller account may damage the strings, but should not allow you to release a trusted `VerifiedOutcomeAttestation` or re-check Executor PEP. The full takeover of Controller or its `kms:Sign` rights is beyond that promise. An independent signatory with its own policies would be needed to defend against it, too.
- KMS protects private key, but does not itself verify the meaning of the message being signed. The signature right must be separated from the DB account; the certification key algorithm is selected from the capabilities of a particular KMS and does not have to match Ed25519 Witness.
- After the revocation key, the associated active bindings go to quarantine. The scheduled rotation stops **mutations by affected bindings** before rechecking, although other system operations continue. A request that has managed to leave for Kubernetes is not revoked retroactively: before sending it, you need to check the current trust epoch / access rights, then reconciliation.
- Acceptance evidence: new basic SQL schema from the surviving snapshot 12.09 and contracts (working v1 from 13.09 lost); Go - Test of general canonization and fixed bundle in Controller and Executor; test with fake `valid` via DB-role; negative tests for someone else's target, old attempt, replay, rotation and revocation; offline verification of two signatures and rejection of fake `SUCCEEDED` without certification; idempotent release after temporary failure of KMS. PostgreSQL 16.13, 11/11 and 22/22 with three killed mutants only test migrations to snapshot schemes from 12.09, not listed Go properties.

<a id="ссылки-на-первичную-документацию"></a>

## References to primary documentation

- Sigstore policy-controller: https://docs.sigstore.dev/policy-controller/overview/
- TUF, Key Roles and revocation: https://theupdateframework.io/docs/metadata/
- KMS `Sign`, rights and external verification: https://docs.aws.amazon.com/kms/latest/APIReference/API_Sign.html
<a id="более-позднее-уточнение-29092026"></a>

# More recent clarification of 29.09.2026

The `ADR-2026-09-29-GITOPS-SCALE.md` adopts the Argo CD /CRD and scalable control plane as a postgraduate product target. Its verifiable release authorization applies to industrial GitOps input; the 3 decision above on the user's personal signature for the CLI diploma remains valid. In the event of a conflict of old `FUTURE/OUT` labels, apply the later ADR. This is a requirement, not an actual archival opportunity.
