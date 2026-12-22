# Freezing outcome bytes

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The controller verifies the observed-absence proof and key authority before storing the exact Statement bytes and signing-input digest. The signer reads them in a later step.

**How to interpret the result**

The receipt confirms persistence. Inspect the issued envelope to establish that signing occurred.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [service.go · Details](../../internal/aprime/application/outcomefreeze/service.go#L92)

Check or fixture · [check.py · main](check.py#L171)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/outcomefreeze/check.py --help
```

<a id="record"></a>

<a id="outcome-authority-and-payload-freeze-before-kms"></a>

## Outcome authority and payload freeze before KMS

`aprime-outcome-freeze <config.json> <request.json>` authenticates a qualified observed-absence proof and a separately rooted `outcome_attestation` authority, then freezes exact Statement bytes and payload/DSSE-PAE digests in PostgreSQL. Successful stdout is a confirmed storage receipt. It is not a signature or a permission to invoke a KMS; this binary has no KMS capability.

Install new `020_outcome_authority_freeze.sql` only after 019 on an owned, quiescent store. Older migration sources/evidence are unchanged. Owner bootstrap creates a dedicated LOGIN, grants `pipeline_outcome_security`, and enrolls its actual OID and scope in owner-only `outcome_security_principals`. Controller, Witness, Executor and historical incident responder do not gain this capability. The metadata management API is:

```sql
SELECT pipeline_api.set_outcome_authority(
  expected_revision, policy_json, exact_policy_dsse_envelope, root_public_key_digest);
```

It requires exact registered LOGIN/OID/scope and next revision CAS, enforces outcome-only epoch advance for rotation/scope change/revocation, and never restores revoked key material. The DB structurally binds policy to envelope; it does **not** verify the root signature. Runtime separately checks real DSSE under its external root. Provisioning a fake active mirror cannot waive crypto.

`observation.FreezeConfig` contains `Observation` (the existing Controller-only config, no Kube/Witness credentials) and `Authority`:

- `File`, `RootPublicKey`: exact public signed-policy and Ed25519 public-root files;
- `Anchor`: AuthorityID, ScopeID, ControlDomainID, BundleDigest, RootKeyDigest, MinimumEpoch, MinimumRevision, RootNotBefore, RootNotAfter. Root public bytes are loaded only from the pinned public-root file; database rows do not select it.

The production root must differ from the Witness root and signing key. Policy v1 contains exact target scope, purpose/status, separate epoch/revision, immutable provider key/version reference and P-256 public SPKI/digest. Supported suite is `ecdsa-p256-sha256-asn1-der`. Public SPKI is parsed and checked independently of its label. Future provider GetPublicKey/signature correspondence is not tested or implemented here. Root/envelope pins and floors are externally supplied, with no automatic fetch/rotation fallback.

The request is `outcomefreeze.Expected`: stable CommandID plus `Outcome`, the independently retained `outcomepreparation.Expected`. Retain CI/plan/work before examining a DB proof. Bootstrap restores its JSON-omitted Intent.Template from Outcome.Work.Template, not from a candidate row. Exact strict parsing rejects ambiguous/unknown/null input before creating connections.

Preflight creates a private opaque proposal. Commit reacquires RC parent/proof/ Witness/authority locks and repeats actual root/Witness/body/CI verification. It must derive identical bytes. First informational issuedAt is retained through commit; later processes reuse the saved time. Concurrent preflights may choose different times: one payload wins and conflicting bytes refuse. Re-read/recheck is explicit, with no automatic retry. Equality replay returns the canonical first CommandID without a new payload/audit event.

`read_frozen_outcome(attempt_id)` recovers exact historical bytes after a lost COMMIT reply, including after expiry/revocation. It gives no current verification or signing permission; missing does not disprove an in-flight commit. Payload, raw-payload SHA-256 and SHA-256 of exact DSSE PAE are independently constrained by SQL. The first payload and audit event are atomic and immutable per Attempt. The 1 MiB signing-profile bound is explicit; preparation-only allows larger input.

[`statement.schema.json`](statement.schema.json) defines the bounded full observed-absence predicate. Golden payload and separate payload/PAE digests are in [`../observationmatch/testdata/`](../observationmatch/testdata). Structural schema tests use the existing local keyword checker, not a full third-party JSON Schema engine. All cross-field/crypto/time/currentness rules need the actual application and PostgreSQL checks. Preparation-only golden bytes stay unchanged.

Run with cached ordinary Debian Docker, no Alpine:

```sh
python3 -I -B conformance/outcomefreeze/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/outcomefreeze/mutate.py --output /new/evidence/mutations
```

The live runner owns disposable PG/kind, distinct roles, actual signed Executor Create/Witness 404 and terminal proof. It checks fake-root active metadata, SecurityOperator scope/OID/CAS/epoch, preflight rotation, late audit rollback, genuinely blocked concurrent commits, exact replay/time, queued authority change, no regeneration, SQL semantic conflict mutant, outcome revoke/restore refusal, normal production first write and real backend COMMIT-loss recovery. Runtime table ACLs/isolation, unchanged terminal proof/use/hold/budgets and exact Kube audit are checked. Workloads use replicas=0, no Pod/image pull/rollout evidence. Only public protocol bytes/roots/logs are retained; no private key or kubeconfig.

No KMS call, signed outcome, accepted-envelope table, publication or external CI success is implemented. A future signer must independently re-verify current authority and verdict-specific proof/CI context against the saved exact bytes, never trust a DB row/receipt or regenerate payload during KMS retry. Root rotation can leave an old frozen Attempt unsigned; replacement needs a separately accepted protocol. Historical NO_EFFECT, ownership/Update, retry/refund/hold release, full FW-03/FW-04, clock health, root distribution and HA/restore remain open.

[Author decision and next boundary](../../docs/wiki/records/handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.en.md).
