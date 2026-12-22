# Offline observed-absence verification at an explicit time

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.ru.md) · **English** · [简体中文](ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.zh-CN.md)

</details>

<a id="offline-observed-absence-verification-at-an-explicit-time"></a>

08.11.2026. Implementation decision after `7bce8765`, extending the accepted [attestation ADR](ADR-2026-09-29-ATTESTATION-INTEROP.en.md). Independent/general audit is deferred by the owner. This slice does not change old SQL or frozen payloads.

The standalone consumer verifies the existing `reconciled_absent` Statement/v1 and nested ObservationWitness proof from public files, without DB/KMS/Kubernetes credentials or network access. Caller-supplied expected CI/plan/work and confirmed terminal version pins are independent of the candidate. Scope, public roots, authority/bundle pins, snapshot floors, age limits and `AsOf` are trusted bootstrap. The consumer never extracts its root, target expectation or assessment clock from the envelope it is examining.

Use two canonical root-signed one-key state documents, one per trust domain. Each `aprime-offline-trust-state/v1` document binds a stable snapshot-stream ID, control domain, scope ID and exact target, purpose, domain epoch, stream revision, key ID/digest, exact authority/Witness bundle digest, status and validity/issuance times. DSSE media type is `application/vnd.aprime.offline-trust-state.v1+json`. The outcome authority root signs outcome state; the independent Witness root signs Witness state. Roots must differ. A state snapshot cannot replace an authority key or change its purpose. Only active passes; revoked/suspected/unknown, wrong scope/bundle/key, stale/future state or values below external floors fail closed. Outcome and Witness epochs remain separate. This is not a TUF implementation or threshold restoration.

Whole-envelope hashes, root hashes and minimum epoch/revision are retained outside the candidate. Automatic distribution, trusted publication of state from actual SecurityOperator events, persistent monotonic checkpointing and root rotation are follow-up protocols. The conformance operator signs snapshots with separate fixture roots; there is no private-root reader in the consumer. A caller who deliberately supplies old pins/floors and a historical assessment time gets only that historical conclusion, not current trust.

`AsOf` is explicit trusted clock input. Both state snapshots must be valid and strictly younger than the externally bounded snapshot age at `AsOf`. Root, policy and Witness validity are checked at that same time. Evidence freshness comes from KMS-authenticated DB `received_at`, the signed challenge expiry, the declared issuer age policy (which must not exceed the independent consumer policy), and the Witness trust interval. Controller `issuedAt` is informational chronology; it cannot refresh evidence. `ValidUntil` is the minimum of all proof, trust and snapshot-age bounds, exclusive. It grants no future effect capability or live Kubernetes/current-DB guarantee.

Verification order is actual root signatures and state, actual ECDSA/DSSE over the exact opaque payload, then Statement decoding/semantic checks, then actual nested Witness signature, challenge/Attempt/target, body and freshness. The same authenticated raw payload is delivered to the decoder. This profile requires its existing Go-struct canonical serialization, checked only AFTER cryptography; it is not JCS and not a restriction imposed on generic DSSE. Envelope metadata, base64 variants and multiple signatures retain the existing DSSE behavior; `keyid` never selects trust. Unknown/ambiguous/null profile fields fail closed.

The result records assessment/receipt/validity times, exact payload/envelope digests, identity, separate epochs and snapshot IDs/revisions/digests. A verified absence always has `CISuccess=false`. CLI exit **3** means a verified non-success outcome with JSON stdout; exit **1** is invalid/unavailable with empty stdout; exit **2** is usage. No supported input yields CI success exit 0 in this slice. Adding `succeeded` needs its own verdict-specific proof implementation and gate.

Offline terminal/journal metadata is an assertion of the independently verified outcome signer, not a fresh DB query. The consumer independently checks nested Witness facts but cannot establish Create causality, absence of later changes, historical NO_EFFECT, current latest round or globally unique accepted storage. It grants no ownership, effect retry, hold release, refund or publication.

Primary wire contracts:

- [DSSE 1.0.2](https://github.com/secure-systems-lab/dsse/blob/master/protocol.md)
- [in-toto Statement v1](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)

Runnable consumer/profile: [README](../../../../conformance/outcomeverify/README.en.md).

[Source document](../../../../handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.md)
