# One-shot pinned HTTPS delivery into a fenced consumer

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-TRUST-STATE-DELIVERY.ru.md) · **English** · [简体中文](ADR-2026-11-08-TRUST-STATE-DELIVERY.zh-CN.md)

</details>

<a id="one-shot-pinned-https-delivery-into-a-fenced-consumer"></a>

This slice exposes the existing public publisher head through a separate read- only TLS process and fetches one externally selected purpose into the existing floor-fenced consumer. It supplies one transfer/adoption, not recurring polling, active-state refresh, global latest knowledge, outcome clearance or CI success.

The feed mounts only its public stream and a dedicated transport server key, explicit client CA and client leaf SPKI pin. It has no signing root, producer DB, KMS, Kubernetes or floor credentials. Each process has one exact stream route, GET-only and no cache/conditional/redirect API. Reads capture one complete atomic publisher-file version without advancing it or asserting cryptographic validity.

The fetcher gets explicit IP/port, server DNS name/CA/leaf SPKI and separate mTLS reader credentials. Its route derives from the independently enrolled purpose's snapshot ID, not body/redirect metadata. It makes one bounded HTTPS GET, with no proxy, DNS failover, redirect, decompression, connection reuse or automatic retry. Only a complete status-200 application/json body can reach actual adoption. HTTP success and publisher State/Anchor/Source hints never confer trust.

The existing core actually verifies the root envelope, stream/key/bundle/scope, epoch/revision/status and freshness under its clock. It rejects active refresh, unknown expired deny, forks and rollback, while known expired deny replay retains the exact signed bytes. Existing remote-first exact floor CAS and local fsync precede receipt. Network/storage/COMMIT uncertainty grants no result or fallback; a deny already committed is not undone. Local recovery remains an explicit separately authenticated action. Administrative fetch success exits 0, never a CI verification result; the ordinary verifier keeps absence exit 3/CISuccess=false.

Feed storage/owner and transport/root enrollment/clock remain trusted. Restored or malicious feeds can withhold newer publications; the consumer cannot infer unseen revocations from HTTPS. Active baselines do not become perpetually fresh. Recurring worker, latest/availability policy, active issuer/refresh, root rotation, HA/load and physical storage failure remain separate protocols. One developer implements the change and performs self-review. The owner deferred the general audit.

[Source document](../../../../handoff/ADR-2026-11-08-TRUST-STATE-DELIVERY.md)
