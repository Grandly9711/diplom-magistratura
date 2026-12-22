# Outcome authority and exact payload freeze before KMS

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.ru.md) · **English** · [简体中文](ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.zh-CN.md)

</details>

<a id="outcome-authority-and-exact-payload-freeze-before-kms"></a>

Author implementation/self-review under the owner's explicit request; general and independent audit remain deferred. Extends the accepted attestation ADRs and the preparation profile. Only observed `reconciled_absent` is supported here.

<a id="authority-and-lifecycle"></a>

## Authority and lifecycle

The outcome key belongs to `outcome_attestation`, with its own authority ID, epoch, revision, scope and revocation history. The supported public-key suite is `ecdsa-p256-sha256-asn1-der`; the future signer must sign SHA-256 of exact DSSE PAE and verify the returned ASN.1 DER signature under this P-256 SPKI. This is a chosen wire profile, not proof of a particular KMS product's interoperability.

An Ed25519 policy root outside PostgreSQL signs the canonical `aprime-outcome-authority/v1` document. Runtime verifies its actual signature, exact externally pinned envelope/root digests, one enrolled target, purpose, key/SPKI digest, status, separate epoch/revision floors and validity. The production bootstrap uses a root distinct from the Witness root and signing key. Envelope keyid is only an untrusted hint. No fetch or key discovery is performed.

`KeyRef` names an operator-approved immutable provider key/version. Actual provider identity/endpoint/credential and GetPublicKey correspondence are a future adapter gate; this stage never follows an alias or invokes a KMS API.

New 020 has an owner-enrolled scoped LOGIN/OID mapping and separate `pipeline_outcome_security` capability. Its management API records a policy mirror with revision CAS; root/envelope correspondence is checked structurally, not cryptographically by PostgreSQL. Runtime independently checks the real root signature. Rotation/scope change/revocation advances only the outcome epoch. Revoked key IDs/material cannot be restored, including under another authority ID. Witness/artifact trust state is not updated by outcome management.

<a id="exact-first-payload"></a>

## Exact first payload

Freeze takes the existing independent CI/plan/work input and qualified terminal proof. Actual root/Witness/body/currentness checks run during preflight and again under parent/Attempt/evidence/Witness/current-authority locks. Authority head SHARE persists through COMMIT, serializing rotation/revocation. Released snapshots, proposals, digest fields and historical reads are never future Sign capabilities.

The full observed-absence Statement uses the separate versioned predicate `https://example.invalid/aprime/verified-outcome/v1` and embeds exact authority envelope, policy/key/purpose/epoch, request/plan/target/OCI subject and Witness proof. The URI is a local profile identifier, not a public registry/ingestion claim. The preparation-only predicate is never signed as an outcome.

Informational `issuedAt` is chosen once from the first proposal's coherent DB time, not terminal time or a later retry clock. Commit keeps it unchanged. Once a row exists, a new process reuses its saved issuedAt but rebuilds and verifies all current proof/context/authority before comparing bytes. Two independent preflights can choose different times: one wins and the conflicting candidate fails; an explicit later read/recheck can recover the canonical payload. There is no automatic resubmission, replacement or re-plan.

Exactly one immutable payload row per Attempt and one audit event commit atomically. Both raw payload SHA-256 and SHA-256 of exact DSSE PAE are retained and independently constrained by SQL. Equal replay returns the canonical first command reference without a new event. Changed payload, authority, proof or context cannot overwrite it. A failed/lost COMMIT produces no receipt; scoped lookup by stable Attempt recovers historical exact bytes, and a missing lookup does not prove an in-flight rollback.

Payload size is bounded to 1 MiB for the existing DSSE primitive; the earlier preparation-only 3 MiB bound is not silently carried into a signing profile. Canonical vectors, payload/PAE hashes and a closed structural schema ship here.

<a id="separate-gates"></a>

## Separate gates

No KMS credential, KMS call, outcome private key, signed outcome envelope, publication or external CI success exists in this slice. A confirmed frozen row does not solve the Controller-DB-credential boundary by itself. A future signer must freshly verify the frozen exact bytes against independently retained CI and verdict-specific proof/current authority, refuse poison/mismatch/expiry, and only then use the separately scoped KMS credential. It must never regenerate the payload during retry. One accepted verified envelope per Attempt and uncertain KMS reply recovery require their own tests.

Current Witness proof must still be fresh for freeze/replay; historical reads after expiry/revocation return data only. Clock-health, root distribution beyond exact pins/floors, full DB restore fencing, multiple outcome algorithms/verdicts, KMS/provider/offline verifier interoperability and publication remain open. No new Kubernetes call, terminal transition, ownership, retry, hold release, budget refund or historical NO_EFFECT is introduced. SQL 001–019 and historical evidence are preserved.

Format references: [Statement/v1](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md) and [DSSE protocol v1.0.2](https://github.com/secure-systems-lab/dsse/blob/master/protocol.md).

[Source document](../../../../handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.md)
