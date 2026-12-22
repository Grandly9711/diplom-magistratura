# ADR - Results format and name of independent observer

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-09-29-ATTESTATION-INTEROP.ru.md) · **English** · [简体中文](ADR-2026-09-29-ATTESTATION-INTEROP.zh-CN.md)

</details>

<a id="adr--формат-результата-и-имя-независимого-наблюдателя"></a>

Date: 29.09.2026. Status: **adopted for TARGET A′; not implemented**. It specifies ADR from 28.09 and applies before writing the Go release code. Existing SQL migrations and diagrams describe the former names and are not considered to have been rewritten by this decision.

<a id="решение-1-переносимый-формат-verifiedoutcomeattestation"></a>

## 1 solution: portable format VerifiedOutcomeAttestation

The published result is an in-tototo `Statement/v1` inside the signed DSSE envelope. `predicateType` is a separate versioned URI under project management for `VerifiedOutcomeAttestation`. JSON Schema predicates, codec, golden vectors and verification rules are published together. `subject` associates the statement with at least **OCI immutable artifact by digest**; if necessary, digest of an immutable snapshot of the desired state is added. Cluster identity, namespace, Deployment UID, container, principal, Git/intent revision, `client_request_id`, `operation_id`, `effect_id`, `attempt_id`, transport, verdict, typed base, trust epochs and evidence/challenge are placed in a predicate with explicit mandatory fields. In the absence of UID prior to resource creation, the typed outcome indicates the absence rather than the fictional UID. One digest image cannot be considered as proof of a Deployment image.

DSSE signs **Precise bytes Statement and payloadType** through the mechanism provided by DSSE. `payloadType = application/vnd.in-toto+json`. The signature makes the individual `outcome_attestation` TrustDomain key via KMS. The signed payload is not reassembled by the verifier before the crypto check. For idempotent repetition after a KMS failure, the serialized Statement and digest bytes are fixed once for Attempt before Sign; time-varying fields do not create a new payload. The database stores a single accepted certification for Attempt and the associated digest, but a string without a verifiable DSSE envelope does not mean external success. The existing `signed_content_digest` Witness evidence and the I29/I31 rules are preserved: the ObservationWitness signature is verified separately over its own canonical bytes, and its proof is included in the predicate only for verdicts that rely on it.

CI /offline auditor checks DSSE, key and its purpose/epoch/revocation, `Statement._type`, `subject` and `predicateType`, then exact match expected `client_request_id`, principal, revision/digest, target and transport. For `succeeded` and observed `reconciled_absent`, it checks the signature of ObservationWitness, freshness, and exact target; for other terminal outcomes, it checks the corresponding typed base. `issued_at` Controller does not prove freshness; use DB `received_at` and the challenge window according to the former ADR. In the absence of up-to-date information about revocation, offline verification describes a state of trust for a given era, not an eternal reality.

The format simplifies **preservation and transportation** through compatible systems. This is not a promise to “get Archivista/Chainloop right” or a promise that their state policy will understand our custom predicate: first, we’ll do a real trial download, retrieval and independent verification of each product we select. Separately test KMS-compatible signature, PAE, keyid, rotation, `invalid` and negative subject/attempt/target. swap cases For Chainloop do not claim ingest of arbitrary external DSSE until it is shown by its public API and test.

<a id="решение-2-имя-компонента"></a>

## Solution 2: the name of the component

The canonical name **`ObservationWitness`** for the process and interface of independent observation of the state of Kubernetes after an attempt. `in-toto Witness` is a separate tool for attesting the steps of the supply chain. In the old diagrams and SQL `Witness`, `witness_keys`, `submit_evidence` mean our `ObservationWitness`; compatibility of migrations is more important than immediate mechanical renaming of tables. The new Go API and user documentation use the full name. Do not mix `ObservationWitness` with `VerifiedOutcomeAttestation` issued by Controller or with an independent auditor.

<a id="диагностическая-польза-и-границы-утверждений"></a>

## Diagnostic Benefits and Limits of Statements

- For blue team: The journal links **accepted** intent, Guard, Attempt, observation and signed outcome. The external signature of Git/committee is counted only when the source/release authorization is separately verified. Bypassing an alien mutation is revealed by the /audit observation policy and the UID/desired snapshot comparison; drift alone does not prove the origin of the change and does not always mean `Foreign`.
- For white team: certification can be verified without trusting the current /Argo database status, but there remains confidence in pinned key, ObservationWitness independence, type of proof, and revocation policy. It confirms the observed state of **check-in** under these conditions, not the perpetual state or causal authorship of the Kubernetes query.
- Exporting JSON/syslog to SIEM and exemplifying the audit/Falco- rule “Deployment mutation is not from Executor” are product adapters after core. Abstracts with `operation_id` and digest attestations are correlational clues, they can be forged: the rules check them against a signed payload and Kubernetes audit actor. Fields/rules and their false positive check in the test cluster.
- Scientific uniqueness and the absence of a direct analogue cannot be deduced from this map of tools. A limited * claim for the confirmed outcome of a specific authorized * response loss attempt is verified by systematic analogue search and reproducible comparison.

<a id="источники-и-приёмка"></a>

## Sources and reception

- in-toto Statement v1: https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md
- in-toto DSSE envelope: https://github.com/in-toto/attestation/blob/main/spec/v1/envelope.md
- in-toto Witness: https://github.com/in-toto/witness
- Archivista: https://github.com/in-toto/archivista
- Chainloop: https://github.com/chainloop-dev/chainloop

Acceptance: reference Statement/envelope and schema; positive/negative offline testing KMS retry gives the same payload bytes and one accepted certification; failure at incorrect subject, client request, alien Attempt, signature, and revocation; separate Archivista/Chainloop test results without promising custom predicate support in advance.

[Source document](../../../../handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md)
