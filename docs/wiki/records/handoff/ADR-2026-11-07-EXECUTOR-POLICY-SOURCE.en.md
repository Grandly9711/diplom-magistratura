# Executor policy source v1 — implementation profile

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.ru.md) · **English** · [简体中文](ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.zh-CN.md)

</details>

<a id="executor-policy-source-v1--implementation-profile"></a>

Author slice under the owner's instruction to continue alone with self-review; general/independent acceptance remains deferred. This implements the existing external current-policy port, not a new trust root in PostgreSQL or full TUF.

- Bootstrap explicitly pins a separate Ed25519 `executor_policy` root, domain, policy ID and validity window outside PostgreSQL and outside request data.
- DSSE payload type `application/vnd.aprime.executor-policy.v1+json` authenticates a closed versioned document: revision, issued/expiry, active/revoked state, exact Command + body SHA-256, authority keys/permissions, profile qualification, and captured session/CA binding. Envelope keyid never selects authority.
- One capsule serves one exact command and one captured direct-mTLS session. Release, artifact and policy-root keys are distinct. The usual release/artifact signatures, SQL Guard/marker/consume and exact-body checks remain mandatory.
- Validity is at most 120 seconds under the injected primary clock, repeated at each use. Missing/malformed/expired data refuses, with no cached Allow fallback. Withholding an unseen newer revision is bounded by signed expiry; instant online revocation, clock health and authenticated distribution remain open.
- A pre-provisioned owner-only Linux checkpoint directory is outside PostgreSQL. Authenticated revision/digest advances before permission, including revocation; same-version forks and lower revisions refuse across processes/restarts. Advisory locking, file+directory fsync and atomic replacement serialize honest readers/writers. Missing state never silently initializes. Full filesystem rollback/deletion by its trusted owner is not fenced by this mechanism.
- TLS files are captured once into a sealed handle. Certificate/key/CA, endpoint, name, SPKI and client lifetime bind the source and transport to the same loaded material; request data cannot substitute credentials, routes or a new session.
- Strict bootstrap/request decoding precedes capabilities. Source preflight precedes marker; source reload/reverification also runs inside consume and after TLS. A capsule never constructs AuthorizedCommand or finalizes an outcome.

The policy authority and coordinator/enrollment procedures issuing these inputs remain explicit trusted upstream components. This profile validates their signed assertions and actual loaded credentials; it does not prove cluster qualification, replace Witness matching, implement JCS/OCI provenance, or accept owned Update.

[Source document](../../../../handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.md)
