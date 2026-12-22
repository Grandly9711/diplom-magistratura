# Revocation event → signed offline trust state (8 November 2026)

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-TRUST-STATE-PUBLICATION.ru.md) · **English** · [简体中文](ADR-2026-11-08-TRUST-STATE-PUBLICATION.zh-CN.md)

</details>

<a id="revocation-event--signed-offline-trust-state-8-november-2026"></a>

Accepted implementation slice: one-shot **deny-only** publication for enrolled outcome and Witness keys. Initial active state/delegation enrollment remains an operator ceremony. This publisher cannot issue active state, restore a key, rotate a root/bundle, or grant CI success. Independent/general audit is deferred at the owner's request; this slice receives self-review and focused checks.

022 adds an atomic outbox to actual SecurityOperator event transactions. Outcome events already bind actual LOGIN/OID/scope; enrolled Witness streams additionally require an actual LOGIN/OID/key enrollment, ignoring caller-controlled actor_ref. Revoked → suspected/active downgrade is refused for enrolled Witness keys. Unsupported rotation blocks current publication. Historical bytes remain history. Publisher LOGIN/OID/stream enrollment is separate from all existing runtime and SecurityOperator roles; SQL exposes no table writes to it.

Source locks precede stream locks: outcome authority head, or Witness key and bundle/trust metadata, then stream head. This is the source transaction order. A newly committed event invalidates current delivery immediately. A previously prepared event cannot be accepted/delivered after its stream advances. The frozen canonical payload and its source provenance are immutable; confirmed freeze COMMIT precedes signing, acceptance COMMIT precedes delivery. Lost replies give no success; replay uses the same stored payload/envelope, without refreshing its lifetime.

The bounded profile signs with the domain's explicit operator Ed25519 PKCS8 root file in a separate one-shot publisher process, using its own DB mTLS credential. The actual public key must match external root pins. Controller, Witness, outcome KMS signer and offline consumer do not receive this file or role. **This is file custody by a trusted operator, not KMS/HSM protection of a root.** The root holder can sign arbitrary state outside this program; that compromise is not contained. Outcome and Witness use independent roots/process configurations.

Signed state retains the enrolled delegation bundle digest and exact target/key. Only status, source epoch, monotonic stream revision and event-time validity change. Witness's legacy revoke does not advance its epoch; the snapshot revision does. Each event has at most 30 seconds of validity; expired events cannot be renewed by replay. A refresh protocol is future work. Original delegation/root signatures are checked at use; SQL mirrors and accepted labels never replace cryptography.

Delivery installs a public envelope plus its pins/provenance in a preprovisioned owner-only directory. flock, file fsync, atomic rename and directory fsync advance the same stream monotonically; equal-revision forks and rollback refuse. Delivery holds current source locks through installation. Filesystem/owner and initial provisioning are trusted. Restoring the whole directory is not fenced.

An offline consumer must adopt the new external envelope digest and revision floor. Old distributed bytes with old pins can remain usable until their existing expiry; no instantaneous global revocation or remote distribution is claimed. Initial active publication, recurring refresh, root rotation, network distribution and a consumer's durable anti-rollback checkpoint are outside this slice.

Source provenance in the installed bundle is captured by PostgreSQL but lies outside the signed v1 KeyState; it is not an offline signed event proof. SQL acceptance verifies metadata only. A publisher DB credential without the root can poison a current row and cause denial of service, but cannot make the real publisher deliver a cryptographically invalid state. Recovery uses a new source event; accepted historical bytes are not edited.

[Source document](../../../../handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.md)
