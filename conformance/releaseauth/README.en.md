# Verifying release authorization before intake

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The verifier receives the frozen DSSE envelope and expected release context. It binds target and image to an independently enrolled key.

**How to interpret the result**

Replacing the target or key prevents acceptance. The public verifier has no capability to start a Pod.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [service.go · Valid](../../internal/aprime/application/releaseauth/service.go#L156)

Check or fixture · [check.py · main](check.py#L235)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/releaseauth/check.py --help
```

<a id="record"></a>

<a id="release-authorization-checker-prototype-profile-v1"></a>

## Release authorization checker: prototype profile v1

`cmd/aprime-release-check` verifies frozen bytes release authorization before transferring them to the future Authorizer. The component is implemented separately from Jenkins CLI, does not access the network, Kubernetes or PostgreSQL. The successful outcome is local validation, not admission, GuardDecision, AuthorizedCommand, or deployment outcome.

This is a narrow deploy-only profile for further implementation. The fields are based on [contract § 5](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) and [binding](../../handoff/ARCHIVE.en.md#draft-adr-implementation-secureworkload-2026-10-01.md). It does not imply the acceptance by the owner of the entire K4/K12, CRD or canonization project. Predicate URI and spec projection are foreign policy; the domain of the project is not invented. `example.invalid` and `example-spec/v1` in the tests are only fixture.

<a id="входы-и-граница-доверия"></a>

### Entrances and trust boundary

```bash
go build -o /tmp/aprime-release-check ./cmd/aprime-release-check
/tmp/aprime-release-check \
  --envelope /trusted/frozen/envelope.json \
  --payload /trusted/frozen/payload.json \
  --payload-sha256 sha256:PAYLOAD_HEX \
  --expected /trusted/intake/expected.json \
  --authority /trusted/policy/authority.json \
  --public-key /trusted/policy/release-public.pem
```

All paths are explicit, regular files with a limited size. Envelope is limited to 128 KiB, payload/expected to 64 KiB, authority/PEM to 16 KiB. Exit code: `0` – verified (or `--help`), `1` – failure of verification, `2` – error of arguments, files or operator configuration format. If you refuse before the output of the result, the stdout is empty.

`expected.json` comes from a trusted intake/policy provider regardless of signature. An example of this is in [fixture](../../handoff/ARCHIVE.en.md#release-verifier-implementation-2026-11-06-evidence). `controlDomainID` is taken from the verified registration of ControlDomain/store. `canonicalizationVersion` and `specDigest` are from upstream codec. This checker does not calculate them, does not check CR UID/generation and does not certify the store registration. `artifactDigest` must already be verified by a separate ArtifactAuthorization policy; the release signature does not replace it.

`authority.json` is a separate current external registry record: `controlDomainID`, `keyID`, `principal`, `purpose=release_authority`, `status=active`, `trustEpoch`, `notBefore`, `notAfter`, `publicKeyDigest`. PEM contains only PKIX Ed25519 `PUBLIC KEY`. digest refers to its **raw 32 bytes**, and it is not the PEM/DER. Caller that is responsible for the authenticity, relevance, and admissibility of this entry for a given context. CLI reads local snapshot; the downloader signed trust bundle, online revocation and proof of relevance registry are not implemented here. Envelope `keyid`, principal of CR, Git author and Argo status do not select the key.

<a id="подписанный-профиль"></a>

### Signed profile

The DSSE is checked by the existing Ed25519 backend over exact source bytes, without JSON canonicalization or payload reassembly. `payloadType` is equal to `application/vnd.in-toto+json`. One signature and `_type=https://in-toto.io/Statement/v1` are required. A single subject contains one lowercase `sha256` digest; its `name` is informational. Standard extensions of Statement/ResourceDescriptor are allowed, including `null` in an uninterpreted field. See. [in-toto Statement](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md) and [DSSE envelope](https://github.com/secure-systems-lab/dsse/blob/master/envelope.md).

| Predicate field | Verification and Independent Source of Waiting |
|---|---|
| `controlDomainID`, `canonicalizationVersion` | Exact equality with trusted intake/store policy; authority belongs to the same domain |
| `principal`, `releaseAuthorityKeyID` | Exact Equality with External Key→Principal Registry |
| `specDigest`, `clusterIdentity`, `namespace`, `resourceName`, `deploymentName`, `container` | Exact equality with expected spec/CR/target; cluster identity - `sha256:HEX`, not context name |
| `clientRequestID`, `sourceRevision`, `authorizationLocator`, `transportProfile` | Exact equality with intake; only three existing transport profiles are supported |
| `intentRevision`, `configRepository` | revision – lowercase Git hex40/hex64; repository identity – exact allowlist from policy |
| `notAfter` | Not expired on Clock; not later than key validity; hours re-read after crypto |
| `action` | Only `deploy`; `decommission` rejected |
| `expectedDeploymentUID` | Optional non-empty UID; exact equality with independent expectation; absence and meaning vary |

All fields listed, except optional UID, are mandatory. Predicate schema and operator JSON are closed: unknown fields, null, duplicate members and case/Unicode aliases are rejected. UTF-8/UTF-16, JSON depth > 64 and trailing values are rejected. `predicateType` - Exactly externally pinned absolute URI; checker does not download its contents. `sourceRevision` and `intentRevision` can be different: the configuration commit is signed after creation and is not taken from the Argo abstract. signature verification does not prove from which commit Argo sync is executed.

`Verified` stores detached bytes and claims, not exportable mutable approval. Each call re-checks crypto, trust epoch and time. CLI uses a UTC wall clock host and reports `checkedAt`; this is not proof of a trusted DB clock. The term is not cut off by artificial 10 minutes. Future admission/PEP requires a consistent clock and a fresh policy directly at the point of use.

<a id="воспроизведение"></a>

### Reproduction

Python 3 and Docker are required with the usual `golang:latest` (Go + OpenSSL) already loaded. The image is allowed in immutable image ID once per run. Pull, Go module fetch, Alpine and container access to the network are not used.

```bash
python3 -I -B conformance/releaseauth/check.py \
  --image golang:latest --output /tmp/release-check-new-run
python3 -I -B conformance/releaseauth/mutate.py \
  --image golang:latest --output /tmp/release-check-new-mutants
```

Each output must be a new directory. `check.py` collects binary in Docker, independently forms DSSE PAE in Python and signs through OpenSSL. Go only receives public inputs in a separate read-only mount, no network and private key, from non-root UID. 28 named cases include 2 positive, valid alien signatures, expiry/revocation/purpose/epoch and ambiguous JSON. The evidence remains public fixtures, hashes, commands, exit codes and stdout/stderr in JSON. Binary, build cache and signing keys are removed from the disposable directory. `mutate.py` disables 10 rules only in copies of the source code; a named semantic test must actually execute and fall. Compile error is not considered a success.

<a id="следующий-срез"></a>

### Next slice.

Link checker to context-preserving admission adapter: Atomically store verified bytes and all expected context and re-check them from Authorizer, Guard and PEP with current policy/time. SQL `008–009` while accepting metadata external validation; this CLI does not change it or issue grants automatically. Fetch remains a separate Guarded Contact Effect. FW-03/FW-04 observation matching and selection are not solved by this section.
