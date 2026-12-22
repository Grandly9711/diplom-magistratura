# Signing an observed-absence outcome

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The signer loads the frozen Statement for an attempt, calls the enrolled OpenBao key version and verifies the returned ECDSA signature before persisting it.

**How to interpret the result**

A historical receipt identifies the stored envelope. It grants no authority to retry the operation or mutate the resource.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [service.go · Claim](../../internal/aprime/application/outcomesign/service.go#L100)

Check or fixture · [check.py · main](check.py#L250)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/outcomesign/check.py --help
```

<a id="record"></a>

<a id="outcome-kms-signing-and-envelope-verification"></a>

## Outcome KMS signing and envelope verification

`aprime-outcome-sign <config.json> <request.json>` signs an existing exact frozen observed-absence Statement through one explicitly configured OpenBao Transit key/version. It verifies the returned ECDSA/DSSE envelope and commits one accepted envelope plus its event per Attempt before emitting JSON. `reconciled_absent` still describes current absence and unknown effect history. It grants no effect retry, UID/ownership, refund, hold release, publication or deployment success.

This is a bounded OpenBao software KMS profile, not a hardware/HSM or cloud KMS qualification. [The profile decision](../../docs/wiki/records/handoff/ADR-2026-11-08-OUTCOME-KMS.en.md) records its trust and contact boundary. No local outcome private key or SDK credential discovery exists in the runtime process.

Install new `021_outcome_kms_signing.sql` after 020 on an owned, quiescent store. Historical migration sources remain unchanged. Owner bootstrap enrolls a new LOGIN/OID/scope in `observation_principals` with purpose `controller`, grants `pipeline_controller` for the existing proof readers and the separate `pipeline_outcome_signer` capability. Provision its own DB mTLS certificate. Old Controller, Witness and Executor credentials cannot start signing or accept an envelope. Direct access to the four new owner tables is revoked.

The independently enrolled outcome SecurityOperator funds a round limit once:

```sql
SELECT pipeline_api.fund_outcome_signing(attempt_id, rounds); -- 1..16
```

The limit cannot be raised, reset or refunded by this API. A newly confirmed round conservatively charges **two possible contacts**, metadata read and Sign, in the same transaction as an immutable `may_have_contacted_kms` marker. Marker COMMIT must acknowledge before any provider contact. Failed/uncertain attempts keep the charge. Runtime never reuses that marker for I/O, automatically retries a request, follows a redirect, falls back to another endpoint or picks `latest`. An explicit retry uses a new CommandID and the SAME stored payload/PAE digest. An already accepted envelope is reverified and returned with no new contact or round. Different valid ECDSA signatures cannot replace its canonical bytes.

`observation.SignConfig` has `Freeze` (the public rooted proof/authority config documented in [outcomefreeze](../outcomefreeze/README.en.md)) and `KMS`:

```json
{
  "Endpoint": "https://192.0.2.10:8200",
  "ServerID": "00000000-0000-0000-0000-00000000e003",
  "Mount": "outcome-transit",
  "Key": "outcome",
  "Version": 1,
  "TokenFile": "/run/outcome-kms/token",
  "TLS": {
    "CAFile": "/run/outcome-kms/ca.pem",
    "CertificateFile": "/run/outcome-kms/client.pem",
    "KeyFile": "/run/outcome-kms/client.key",
    "ServerName": "bao.example.test",
    "LeafSPKIDigest": "sha256:<64 lowercase hex digits>"
  }
}
```

Only a literal-IP HTTPS origin is accepted. Normal TLS 1.3 chain/name/time checks, an explicit leaf SPKI pin and client certificate are mandatory. The token file must be a bounded regular file with no group/other permissions; token whitespace is rejected. Provision a least-privilege token for only this key's metadata and explicit-version prehashed Sign (the tested ACL is saved in the live report). Bootstrap cannot infer the actual permissions of an arbitrary supplied token. The DB and KMS credentials are separate and never taken from the outcome bytes.

The root-signed authority must name this exact logical provider identity:

```text
openbao-transit://<ServerID>/<Mount>/keys/<Key>/versions/<Version>
```

The operator maps ServerID to the configured mTLS endpoint/pin. An envelope or provider response cannot choose that mapping. Runtime first reads `GET /v1/<Mount>/keys/<Key>`, checks the exact version's actual P-256 SPKI against the independent rooted policy, and requires nonderived/nonexportable material with plaintext backup disabled. It then sends one `POST /v1/<Mount>/sign/<Key>/sha2-256` with binary SHA-256(DSSE PAE) encoded as base64, explicit `key_version`, `prehashed=true`, `hash_algorithm=sha2-256`, `marshaling_algorithm=asn1`. A wrong version prefix/SPKI, malformed or uncertain reply yields no envelope. Secrets never appear in runtime error messages.

For the qualified 2.7.2 API, `key_version` is the canonical decimal **string** `"1"` (the server accepts CLI-style strings). This allows an exact string ACL; the observed numeric-JSON parameter comparison rejects equal numeric ACL values. The fixture proves the exact-version string succeeds, while missing/default-zero, another version, numeric encoding and wrong prehash/hash/marshaling parameters are denied. The adapter still stores/validates Version as a positive integer and accepts only the corresponding signature prefix and pinned version's SPKI.

The completion transaction holds parent/Attempt/proof/Witness/authority locks through KMS and acceptance COMMIT. Current DB time and actual root/Witness/body/ CI/frozen-byte checks repeat after each TLS handshake before HTTP bytes, and after Sign. The adapter permits at most one dial per request. A late audit error rolls back accepted envelope and event; the earlier marker/charge remains. Expiry or authority change can make an unsigned frozen payload permanently unsignable; runtime cannot regenerate it or swap its authority.

Envelope verification parses bounded DSSE framing, verifies ASN.1 DER ECDSA over the exact decoded type/payload PAE under the external policy SPKI, then compares those SAME authenticated payload bytes and both digests with the freshly verified frozen candidate. It never reserializes the Statement before crypto. Standard, URL-safe, padded and raw base64, unknown metadata and multiple signatures are supported. At least one actual signature under the external key must pass; `keyid` is an untrusted hint. Duplicate/case aliases, invalid Unicode, nulls, trailing data, wrong bytes/type/hash/key/DER refuse. Database `accepted` is not cryptographic authority, including on cached replay.

`read_outcome_attestation(attempt_id)` is a scoped historical byte lookup after uncertain acceptance COMMIT. It grants no future KMS contact or current trust/CI assurance. A missing result does not disprove an in-flight COMMIT. A later normal signing invocation still needs fresh proof/authority and verifies the saved envelope. A standalone offline CI semantic verifier, current revocation snapshot distribution and publication gate remain follow-up work; independent OpenSSL in this suite proves the envelope signature, not complete offline CI acceptance.

Run with explicit cached tools and ordinary Docker (no Alpine):

```sh
python3 -I -B conformance/outcomesign/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/outcomesign/mutate.py --output /new/evidence/mutants
```

The live fixture owns PG, kind and official OpenBao UBI containers, pins image IDs at startup and deletes them in `finally`. OpenBao 2.7.2 runs non-dev, with single-node Raft, declarative audit, TLS 1.3/mTLS and server-generated private material. Setup alone initializes/unseals and provisions tokens. Operator/root/ unseal material, raw audit secrets, binaries and kubeconfigs are not evidence. Runtime signer mounts contain public policy/trust plus its DB/KMS credentials; no Witness/outcome/root private key or Kubernetes credential. The owned fault proxy forwards to actual Transit before dropping/corrupting a Sign response; it cannot produce an outcome signature. The retained provider audit is sanitized.
