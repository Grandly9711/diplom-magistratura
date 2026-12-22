# Persistent consumer revocation checkpoint (8 November 2026)

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-CONSUMER-CHECKPOINT.ru.md) · **English** · [简体中文](ADR-2026-11-08-CONSUMER-CHECKPOINT.zh-CN.md)

</details>

<a id="persistent-consumer-revocation-checkpoint-8-november-2026"></a>

The next slice consumes the existing public publisher bundle in a separate public-only process. One preprovisioned checkpoint contains the outcome and Witness envelopes, an enrollment ID, sequence and last checked wall-clock time. Every use authenticates exact root signatures again; cached status/metadata do not replace crypto. Roots, exact scope, original active baseline and delegation pins come from independent operator configuration, never the bundle's Anchor.

`aprime-trust-state-adopt` explicitly selects a purpose and adopts only a fresh signed deny snapshot for that enrolled stream/key/bundle. Active refresh, restoration, new-key/root enrollment and network fetching are separate protocols. Revision/epoch cannot decrease, equal revision requires the same envelope, and revoked cannot weaken to suspected. A known deny persists beyond snapshot expiry; expiry never permits falling back to an old active baseline. Equal known deny replay reconfirms durability without renewing its signed times.

`aprime-outcome-verify-current` uses trusted process wall clock; its strict configuration has no AsOf field. Both active states, policy, nested Witness and expected CI data must pass the existing offline verifier at that time. Valid absence remains exit 3 / CISuccess=false. The historical explicit-AsOf command retains its separate point-in-time contract. Neither command grants an effect.

The store locks across processes through crypto and durable update. It uses an owner-provisioned 0700 directory, 0600 regular/no-link lock/head files, flock, file fsync, atomic rename and directory fsync. Missing state never initializes. Confirmed persistence precedes any result. Lost output/persistence uncertainty does not roll back a deny already written. Clock decrease relative to the saved last checked time refuses; time is checked again after persistence before output.

An external operator-held Floor pins checkpoint/enrollment IDs, minimum sequence and exact head digest at that sequence. Returned receipts contain the next floor. Restoring a directory below that retained floor, or an equal-sequence fork, refuses. The floor must be retained independently of the checkpoint's rollback domain. Restoring BOTH the directory and its external floor, restoring to an unseen revision above an older floor, root-holder compromise and wall-clock integrity beyond the stored high-water mark are not solved by local files.

The filesystem/owner and initial provisioning are trusted. This is a bounded Linux local profile, not TUF, HA storage, a TPM/remote monotonic authority or instantaneous global revocation. Source metadata in the publisher bundle remains unsigned transport context. Adopting a verified deny does not depend on whether an outcome candidate verifies or the other trust domain's state is fresh. A malformed/cryptographically invalid stored checkpoint refuses instead of repairing it implicitly. General and independent audit remain deferred by the owner.

[Source document](../../../../handoff/ADR-2026-11-08-CONSUMER-CHECKPOINT.md)
