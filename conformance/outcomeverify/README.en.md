# Verifying a signed absence report

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The reader supplies independent roots, an expected request and assessment time. Verification binds the outer envelope to the nested witness and scope.

**How to interpret the result**

An authentic reconciled_absent result can emit JSON and exit 3. Read CISuccess and the outcome type separately from signature validity.

**Objects and fields**

| Element | How to read it |
|---|---|
| Assessment time and purpose | Assessment time, key purpose and the status stream constrain the verdict. The same report can have different verdicts at different times. |
| Revision and checkpoint | Revision and digest jointly identify accepted state. A current-trust claim also depends on freshness and revocation status. |

Implementation · [service.go · New](../../internal/aprime/application/outcomeverify/service.go#L57)

Check or fixture · [check.py · main](check.py#L178)

[Definitions](../../docs/wiki/entities.en.md#checkpoint) · [Algorithm](../../docs/wiki/workflows.en.md#trust) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/outcomeverify/check.py --help
```

<a id="record"></a>

<a id="standalone-offline-outcome-consumer"></a>

## Standalone offline outcome consumer

```sh
aprime-outcome-verify trust-config.json expected.json envelope.json
```

This read-only CLI checks the existing signed observed-absence profile and its nested ObservationWitness proof against independently retained CI/plan/work. It reads only bounded public files. No DB/KMS/Kubernetes credential, HTTP client, private-root signing capability or automatic root/key lookup is wired.

Exit **3** plus JSON is a valid `reconciled_absent` claim with `CISuccess=false`. Exit **1** means rejected/unavailable input and empty stdout; **2** is usage. There is no CI success exit 0 for this verdict. Use result semantics; observed absence never becomes successful deployment, historical NO_EFFECT or effect retry.

The public `bootstrap/outcomeverify.Config` has:

- `AsOf`: explicit trusted assessment time, supplied independently of the candidate;
- `Scope`: expected store/cluster/namespace/Deployment/container and endpoint/SPKI pins;
- `MaxSnapshotAgeMilliseconds` (1..86400000), `MaxEvidenceAgeMilliseconds` (1..600000);
- `Outcome`: `AuthorityFile`, `StateFile`, `RootPublicKey`, existing rooted authority `Anchor` in the `Authority` field, and `State` anchor;
- `Witness`: `TrustFile`, `TrustDigest`, `StateFile`, `RootPublicKey`, `State` anchor.

Each `State` anchor fixes `SnapshotID`, `ScopeID`, `ControlDomainID`, `Purpose`, exact `EnvelopeDigest`, `RootKeyDigest`, positive `MinimumEpoch`/`MinimumRevision`, and external `RootNotBefore`/`RootNotAfter`. Root bytes are read from the explicit PUBLIC KEY PEM file; inline root-byte fields, unknown configuration, nulls and aliases refuse. The outcome state uses its authority root; Witness uses its independent trust root. Outcome and Witness roots must differ.

[`state.schema.json`](state.schema.json) describes the public one-key state DTO. Its exact Go field-order JSON bytes are root-signed in DSSE with payloadType `application/vnd.aprime.offline-trust-state.v1+json`. The version is `aprime-offline-trust-state/v1`. `epoch` belongs to that purpose's trust domain; `revision` belongs to its snapshot stream. Status must be active at use time. Each state must name the exact external authority/Witness bundle and key digest. No key material or delegated authority is selected by an envelope hint.

Root/status publication is an independent operator responsibility. The CLI does not manufacture snapshots from DB valid/accepted rows and cannot discover unseen revocations or maintain newer floors in this read-only profile. Externally pinned hashes/floors and separate root signatures prevent a candidate from choosing its own older snapshot. Downgrading that external configuration itself is outside the consumer's guarantee. Scope/key rotation and threshold restoration require separate protocols.

`expected.json` is `outcomepreparation.Expected`: full independent CI context, work/template and confirmed terminal/plan version pins. Retain it before looking at a candidate. Bootstrap restores the JSON-omitted Intent.Template from the independent Work.Template. It never copies expected principal/client/revision/ artifact/target/transport from the outcome. The exact context, single immutable OCI subject, target, desired template/artifact, plan/Attempt identity, authority and terminal binding must all match.

The consumer authenticates raw ECDSA/DSSE bytes BEFORE parsing the Statement, then accepts only the exact current version's canonical profile. It re-verifies actual nested Witness Ed25519 under the externally rooted public trust, including the same authenticated payload, signature digest, challenge/Attempt/exact target, retained response-body digest and 404 Status semantics. The KMS-authenticated received_at and challenge window are checked at external AsOf. Informational Controller issuedAt and Witness observedAt cannot renew evidence.

The declared issuer evidence-age policy must fit the consumer's independent limit. The owned PG baseline uses 300000 ms; its one-minute challenge and the 30-second status snapshots further cap this suite's actual interval. A consumer configured with 60000 ms intentionally rejects that broader issuer policy even when the challenge is short. Choose the external policy explicitly.

Result includes `AsOf`, `EvidenceReceivedAt`, exclusive `ValidUntil`, verdict, unknown effect history, identity, payload/envelope digests and both snapshot IDs/revisions/digests/epochs. It describes trust at that named time. Replaying the same historical public inputs at the same AsOf is deterministic; this does not establish current wall-clock trust, live absence, a current latest DB round, global accepted-envelope uniqueness or Kubernetes causality. Publication and other verdicts remain separate gates.

Run in ordinary Docker without Alpine, using explicit cached tools:

```sh
python3 -I -B conformance/outcomeverify/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl \
  --build-cache /tmp/diplom-go-cache
python3 -I -B conformance/outcomeverify/mutate.py --output /new/evidence/mutants
python3 -I -B conformance/outcomeverify/mutate_cli.py \
  --output /new/evidence/cli-mutant --public /new/evidence/live/consumer
```

The lab composes the existing producer without subclassing its fixture helpers. One actual authorized Executor Create, Witness GET 404 and marker-backed KMS outcome prepare a genuine input. Its root operator then creates public snapshots and deliberately malformed **real KMS signed** vectors. These extra signatures are adversarial fixture contacts outside the production marker protocol, explicitly reported separately. No private keys or tokens enter the evidence or consumer. The first consumer run uses only public mounts and `--network none`. All producer PG/kind/OpenBao services then close before the final positive/negative consumer matrix runs. Successful verification still returns code 3, never CI success.

[Decision and boundaries](../../docs/wiki/records/handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.en.md).
