# Outcome signing: explicit OpenBao Transit profile

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-OUTCOME-KMS.ru.md) · **English** · [简体中文](ADR-2026-11-08-OUTCOME-KMS.zh-CN.md)

</details>

<a id="outcome-signing-explicit-openbao-transit-profile"></a>

08.11.2026. Implementation decision for the next bounded slice after 020; the overall A′ audit and TARGET acceptance remain deferred. This extends [the attestation contract](ADR-2026-09-29-ATTESTATION-INTEROP.en.md), without changing old migration sources, frozen payload format or historical evidence.

Use one explicit provider adapter for OpenBao Transit ECDSA P-256/SHA-256/ASN.1 DER, with a mandatory immutable key version. No generic SDK, key discovery, automatic provider fallback or local private-key path is introduced. The root policy's logical ServerID/key/version reference is mapped to a configured literal-IP HTTPS endpoint and independently pinned TLS identity by the operator. Actual versioned GetPublicKey correspondence is checked on every new round.

The tested 2.7.2 API accepts CLI-style decimal strings for `key_version`. Send a canonical positive decimal string so the provider ACL can require exactly `"1"`. Actual probes found its numeric parameter comparison rejected both equal numeric and string ACL values for a numeric JSON request. No numeric version restriction is weakened: missing/zero/other-version/wrong-encoding requests are tested denied, and runtime also checks the configured version, response prefix and actual SPKI.

The local qualification profile uses official OpenBao **2.7.2 UBI**, image ID `sha256:6a8ae589ca35518375d1ded9503c81f7888f0985162f2a6a28207055a0840b86`, repository digest `sha256:822755226a0796a2ec18a395083c92e5ad57f49bf3ce4180a413b2361fac5c22`. Version and OS are read from the actual image in evidence. The server generates the outcome key; the runtime receives public SPKI, a scoped token and separate mTLS credentials. Single-node Raft and declarative file audit follow the current 2.7 configuration. This tests a remote software KMS, not hardware isolation, HSM/FIPS, production HA, cloud KMS or provider disaster recovery.

Before provider I/O, commit a new immutable signing marker and charge two possible contacts, key metadata and Sign, against a once-funded 1..16-round budget. Reusing a marker never grants I/O. An uncertain COMMIT grants nothing. After an uncertain KMS response, a new explicit round may sign only the SAME frozen payload and exact DSSE PAE digest. Failed attempts keep charges; no refund or limit reset is provided. A cache replay uses no new marker/contact.

The signing application consumes existing actual rooted authority/Witness/body/ CI/frozen-byte checks. It holds current DB proof/authority locks through provider I/O and envelope acceptance, rechecks after both TLS handshakes before HTTP and after Sign, and verifies actual ECDSA/DSSE before a canonical envelope plus event are committed. One Attempt accepts one envelope. ECDSA nondeterminism can create different valid remote signatures across explicit rounds; later ones cannot replace the first accepted bytes. A lost acceptance acknowledgement can be recovered by stable Attempt lookup; it is never an instruction to repeat Sign.

Database signature/accepted labels cannot establish external trust. The adapter checks the same raw payload bytes authenticated by DSSE; `keyid` cannot select a key. An accepted row is actually reverified on every normal replay. SQL adds scope/LOGIN/OID, RC locking/currentness, exact-byte/hash, budget and atomicity invariants, and does not pretend to implement ECDSA. A malicious party with the KMS token outside the trusted runtime can bypass its contact protocol; token custody and real provider ACLs remain deployment trust assumptions.

The full Statement/schema remains the version frozen by 020. This slice verifies envelopes internally against freshly authenticated material and cross-checks real provider signatures with independent OpenSSL. A standalone offline verifier must add its own pinned revocation/epoch snapshot, verdict-specific Witness verification and independent CI expectations before interpreting an envelope as CI acceptance. Publication/Archivista/Chainloop interoperability and succeeded/owned Update verdicts remain separate gates. `reconciled_absent` preserves unknown effect history, consumed budgets and holds, without ownership, retry or success.

Primary provider contracts consulted:

- [2.7.2 release](https://github.com/openbao/openbao/releases/tag/v2.7.2)
- [Transit API](https://openbao.org/docs/api/secret/transit/)
- [Raft backend](https://openbao.org/docs/configuration/storage/raft/)
- [Declarative audit](https://openbao.org/docs/configuration/audit/)
- [DSSE PAE](https://github.com/secure-systems-lab/dsse/blob/master/protocol.md)

Implementation and runnable boundary: [outcomesign README](../../../../conformance/outcomesign/README.en.md).

[Source document](../../../../handoff/ADR-2026-11-08-OUTCOME-KMS.md)
