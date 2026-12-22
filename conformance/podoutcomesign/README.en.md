# Signing a frozen Pod outcome

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The v2 signer verifies independent context and exact result bytes from 027. Store 028 persists the verified envelope and a receipt for rereading it.

**How to interpret the result**

The base receipt identifies the P‑256 envelope. Adding ML‑DSA produces a separate outer envelope with its own digest.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [sign.go · WithSigner](../../internal/aprime/bootstrap/podoutcome/sign.go#L34)

Check or fixture · [check.py · main](check.py#L234)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/podoutcomesign/check.py --help
```

<a id="record"></a>

<a id="present-pod-v2-kms-signing"></a>

## Present-Pod v2 KMS signing

This opt-in stage signs only the exact027 frozen v2 Statement after fresh actual Pod/qualification/current head/outcome authority and retained CI verification. It adds028 and separate signer/funding capabilities. No implicit v1 policy, ResourceBinding, owned Update, effect retry, refund or hold release is enabled. External offline/current v2 acceptance remains a separate consumer gate.

A distinct signer LOGIN/OID/purpose/scope gets only signing/history APIs and its own primary/head credentials plus the read-only primary clock. Its required024 Controller membership must be provisioned WITH INHERIT FALSE, SET FALSE; signing APIs refuse inherited or SET-capable Controller membership. Actual LOGIN/OID enrollment remains mandatory, without inheriting request issuance or collection reads. It cannot freeze payload, finalize, self-fund or access tables/owner role. Private terminal/proof readers copy027 rules literally under the new signer capability;027 functions, APIs and profiles stay unchanged. The KMS token permits only one immutable version's read/sign profile. No private outcome/Witness/operator key enters runtime mounts. Tests use cached OpenBao UBI 2.7.2 with a server-generated nonexportable P-256 key and TLS1.3/mTLS, never Alpine or production credentials.

Begin re-verifies exact frozen bytes under RC locks, then atomically commits a new write-ahead marker and two possible contacts. Only confirmed new marker acknowledgement permits IO. Complete reloads current proof/authority and marker under parent/head/budget locks. The one-use opaque token authorizes an explicit GET key metadata then one POST Sign over binary SHA256(DSSE PAE), with the exact public SPKI and immutable version checked. Recheck runs after each TLS handshake before HTTP bytes and after remote Sign. No retry, redirect or third dial occurs.

Actual returned DER and the full DSSE envelope are cryptographically verified against the SAME frozen bytes. One canonical envelope and mandatory audit event commit atomically; deferred reverse FK prevents an orphan accepted row. Error or uncertain acceptance returns zero. Saved replay re-verifies current proof and actual ECDSA without a new provider contact. An explicit retry after uncertainty uses a new command, the same frozen PAE and another conservatively charged round. Funding cannot reset/refund the fixed 1..16 round budget.

The historical reader recovers exact bytes after lost acknowledgement/revocation and labels them Historical. SQL can still accept false signature metadata; actual saved-envelope crypto must reject it. History/DB labels alone do not establish CI success. Missing lookup does not prove rollback. Expired selected deadline refuses current signing; no terminal refresh or payload rotation rewrite exists. Primary and external head have no distributed atomic transaction/restore fence.

```sh
aprime-pod-outcome-sign <sign-config.json> <retained.json> <request.json>
aprime-pod-attestation-read <pod-config.json> <attempt-id>
python3 -I -B conformance/podoutcomesign/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.116.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
```

Unit tests use actual P-256 math over explicit memory ledgers, not real SQL or provider evidence. Live tests compose actual Executor/kind/Cilium/Pod Witness, terminal/freeze, primary/independent PG and real Transit through a controlled mTLS fault boundary. Proxy forwards to the actual provider before response faults and retains only sanitized digest/version facts. Cleanup and source pins are required. Named mutation controls prove specific detections, not complete coverage or independent acceptance. General audit, production custody/restore and publication remain open.

Five new copied-source controls require full GREEN → named semantic RED → full restored GREEN: pre-marker proof, TLS current proof, post-Sign recheck, actual ECDSA and exact PAE digest. Previous v2 freeze controls remain separate regression evidence. An allowed SQL frozen-byte poison must fail before marker or KMS IO.
