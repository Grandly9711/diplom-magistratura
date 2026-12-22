# Verifying DSSE bytes

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The verifier receives an Ed25519 public key, expected type and digest from a trusted source. It authenticates the DSSE pre-authentication encoding and returns the same bytes it checked.

**How to interpret the result**

Check refusal for altered content and a foreign key. A release verdict also requires authority validation and interpretation of the statement.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [envelope.go · ValidJSONEncoding](../../internal/aprime/adapters/dsse/envelope.go#L42)

Check or fixture · [check.py · main](check.py#L23)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/dsse/check.py --help
```

<a id="record"></a>

<a id="dsse-signature-primitive-implemented-pending-peer-acceptance"></a>

## DSSE signature primitive (implemented, pending peer acceptance)

`cmd/aprime-verify` verifies exact payload bytes under an externally supplied Ed25519 public key, expected payload type and full SHA-256. It emits signature metadata only. `internal/aprime/application/signature` owns the verification port; `internal/aprime/adapters/dsse` implements signing and verification with Go's standard library. No dependency or legacy CLI behavior changes.

The public key and expected digest must come from authenticated caller configuration. Computing the expected digest from an untrusted envelope would not establish the expected request. `keyid` is an unauthenticated hint and never selects a key. The caller consumes `Verified.Payload`, the same bytes verified by the adapter, rather than parsing the envelope again. The port guarantees the cryptographic correspondence; the application checks metadata and owns buffers.

```sh
go run ./cmd/aprime-verify --envelope observation.dsse.json \
  --public-key pinned-public.pem --payload-type application/vnd.in-toto+json \
  --payload-sha256 sha256:EXPECTED_64_LOWERCASE_HEX_DIGITS
python3 -I -B conformance/dsse/check.py --output /absolute/new/evidence
```

CLI exit codes: 0 verified (or `--help`); 1 signature/binding check failed; 2 input/configuration/output failure. Verification failures emit no success JSON. PEM input accepts one PKIX Ed25519 `PUBLIC KEY`, with no headers/trailing block. Sign is an in-memory primitive, not a key-management service or KMS adapter.

Profile limits: payload 1 MiB; envelope 2 MiB; payload type 1024 UTF-8 bytes; 64 signatures; 128 fields per envelope/signature object; JSON depth 64. Standard and URL-safe Base64, padded and unpadded, are supported. Invalid UTF-8, unpaired UTF-16 surrogates, duplicate fields and case-fold aliases of known names are refused. Unrelated extension fields are ignored. Signature arrays implement 1-of-1 verification against the one pinned key, not a threshold trust policy. At most 64 Ed25519 verifications hash the bounded PAE per invocation.

The four golden vectors use the PUBLIC RFC 8032 test seed; it is not an operational key. `check.py` reconstructs PAE independently in Python, signs with OpenSSL, compares frozen signatures, builds and executes the real CLI, checks refusals, runs race/fuzz tests, and kills five semantic mutants in disposable source copies. A named test assertion must fail for each mutant; setup/compile errors do not count. Output includes commands, exit codes, logs, diffs and source hashes. Temporary private test-key files and the built binary are removed after a successful run. A failed run may leave the public-test scratch directory for diagnosis.

Relevant specifications: [DSSE protocol v1.0.2](https://github.com/secure-systems-lab/dsse/blob/v1.0.2/protocol.md), [DSSE envelope](https://github.com/secure-systems-lab/dsse/blob/v1.0.2/envelope.md), [Go Ed25519](https://pkg.go.dev/crypto/ed25519), [RFC 8032 test vectors](https://www.rfc-editor.org/rfc/rfc8032#section-7.1).

This slice does not implement the Statement/v1 predicate, challenge/target/freshness, signed trust bundle/current key purpose/revocation, independent use-site PEP, Witness process, SQL finalization or kind delivery. Those remain TARGET. A valid signature is neither a verified deployment nor a trusted outcome attestation.
