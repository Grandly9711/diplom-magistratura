# Observation matching/selection implementation profile

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-OBSERVATION-MATCHING.ru.md) · **English** · [简体中文](ADR-2026-11-08-OBSERVATION-MATCHING.zh-CN.md)

</details>

<a id="observation-matchingselection-implementation-profile"></a>

Author implementation under the owner's continuation instruction; independent acceptance and the general audit remain deferred. This is a conservative FW-03 / FW-04 prerequisite, not permission to finalize the existing collection profile.

1. Preserve the exact bounded Kubernetes response separately from the unchanged observation v1 DSSE payload. Its signed responseDigest authenticates those bytes. SQL admits body + existing signed observation atomically; the consumer verifies the real signature, digest, metadata and independently retained target.
2. Desired input is the independently retained Create template and its exact template SHA-256, not the full API response hash or opaque target_digest. The latter remains a separate exact Effect scope binding. The versioned `aprime/deployment-owned-fields/v1` predicate compares every explicitly supported Create field: target, owner annotation, replicas (default 1), selector/template labels and the single exact container name/image. API-added fields are outside this predicate; no full-spec, Pod or rollout claim follows.
3. No UID is learned as ownership from a receipt, manager or timestamp. An independently expected UID must agree if supplied. Otherwise matching fields are reported with incarnation `unbound`; this cannot establish ResourceBinding or prove that this Attempt created the object. Absence is current absence only.
4. Every new collection challenge gets an immutable per-Attempt ordinal under the Attempt lock. Selection considers only the last issued challenge, even if it is unanswered, invalid, expired or lacks body bytes. No fallback to an older favorable proof; observed_at, receipt ordering and opaque RV do not order rounds.
5. A scoped Controller reads a coherent current-round snapshot. Signature and DB receipt freshness are checked at use. The result is a diagnostic snapshot, not a durable permission: a later challenge can supersede it immediately. A future finalizer must repeat selection under its own transaction/epoch locks.
6. Migration 016 adds body retention and ordering after 013–015 without editing historical migrations. Installation requires no existing v1 collection challenges; it does not assign new order or missing bytes to historical proofs. The 013 prohibition on all collection-profile terminal proofs remains intact.

Initial trust/enrollment, trusted clock health, Create incarnation/causality, full-spec canonicalization, finalization and verdict-specific attestation remain open. New readers have no Kube mutation or outcome-signing authority.

[Source document](../../../../handoff/ADR-2026-11-08-OBSERVATION-MATCHING.md)
