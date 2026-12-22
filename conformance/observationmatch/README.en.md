# Matching an observation to a request

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The inspector reads a signed observation and an independently retained request. It matches scope, target and deadlines before classifying the response.

**How to interpret the result**

Mismatched inputs give the next decision no qualified proof. Inspection alone cannot finalize an attempt.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [service.go · New](../../internal/aprime/application/observationmatch/service.go#L79)

Check or fixture · [check.py · main](check.py#L170)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/observationmatch
```

<a id="record"></a>

<a id="captured-observation-matching-and-latest-round-inspection"></a>

## Captured observation matching and latest-round inspection

Author implementation/self-review; independent acceptance and the general audit remain deferred. The [implementation profile](../../docs/wiki/records/handoff/ADR-2026-11-08-OBSERVATION-MATCHING.en.md) defines the deliberately nonterminal FW-03/FW-04 prerequisite.

Build the separate production entry points:

```sh
go build ./cmd/aprime-witness-capture ./cmd/aprime-observation-inspect
aprime-witness-capture /explicit/witness-config.json REQUEST_UUID
aprime-observation-inspect /explicit/controller-config.json /explicit/expected.json
```

Configuration is the existing strict ObservationWitness bootstrap schema. Witness receives only Observe credentials, its own signing key and Witness DB certificate. Controller receives its own DB certificate and externally pinned, operator-signed Witness trust; it receives no Kube credential or Witness key. No environment/kubeconfig/route fallback is introduced. There is no automatic retry. The ordinary v1 collection/check entry points retain their existing APIs.

Expected is the closed schema in `internal/aprime/application/observationmatch/service.go`: independently retained Store/Operation/Effect/Attempt/resource IDs, opaque Effect TargetDigest, exact TemplateDigest + base64 Template, OwnerAnnotation/OwnerRef and optional ExpectedUID. The configured Scope fixes cluster, target and endpoint/pin. Expected is upstream authenticated intent/plan context; reconstructing it from an untrusted response would erase this boundary. TargetDigest is not the raw template or response hash.

Install `sql/operationstore/016_observation_matching.sql` after 013–015 only on an explicitly owned, quiescent store with no existing v1 collection challenges. It never backfills old order or body bytes. New collection challenges must come from the registered scoped Controller in verifying/indeterminate phase. A trigger assigns a per-Attempt ordinal under NO KEY UPDATE, compatible with the INSERT's FK KEY SHARE locks. Current reads hold SHARE, excluding new issuance for that snapshot. Runtime has no direct table ACLs. Round/body rows are immutable.

Captured Witness saves the exact <=1 MiB API response in the same transaction as the unchanged v1 payload/envelope/answer. The v1 signed ResponseDigest binds those bytes. A late body insert error rolls the whole admission back. Missing schema, body or acknowledgement never selects the older body-less gateway as fallback. Inspection re-verifies the actual signature, all challenge/context/receipt fields, current pinned trust and body hash; a DB valid label is irrelevant. The new inspector requires both an unexpired challenge and DB receipt freshness.

The latest **issued** challenge is the sole candidate. Unanswered, body-less, invalid or stale latest evidence blocks progress; an older favorable match is never substituted. Ordinal orders rounds; Witness time, receipt time and opaque resourceVersion do not. Result.AsOf is the store snapshot's DB time. A later round can immediately supersede the result, so it is not a portable selection token.

`aprime/deployment-owned-fields/v1` checks the target, explicit owner annotation, replicas (default 1), exact selector/template labels and one exact container name/image against the validated retained Create template. API-added fields are outside this predicate. An extra container fails matching. It does not validate all API-added env/volume/security fields, Pod contents, imageID or rollout. Ambiguous JSON anywhere, changed bytes or inconsistent signed metadata refuse.

Results are `fields_match`, `differs` or `currently_absent`; EffectHistory remains `unknown`. A matching present object without an independently expected UID is `unbound`, including a real delete/recreate with matching fields. A foreign UID cannot match an expected incarnation. Managers, creation time and a Create receipt never establish causality or ownership. No result authorizes ResourceBinding, terminal finalization, retry, Update/adoption or outcome attestation. The 013 collection finalization ban is preserved, even after a real valid signature check.

Run the owned cached ordinary Debian Docker profile, without Alpine:

```sh
python3 -I -B conformance/observationmatch/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/observationmatch/mutate.py --output /new/evidence/mutations
```

Output must not exist. The live profile uses actual joined signed Executor Create, separate signed Witness GET and Controller inspection, PostgreSQL admission and kind audit. It checks newer pending/invalid rounds, forged Controller valid, image drift, absence, delete/recreate, concurrent issuance, body-write rollback, ACLs and no Pods. Reversing only ordinal selection must fail the same named refusal oracle; the runner records this semantic RED and restores the function. The mutation runner requires named Go assertion failures; build errors do not count.

FW-03/FW-04 are not generally closed: this predicate is a defined field projection, and inspection does not atomically finalize an outcome. Create incarnation establishment, finalizer selection/CAS, ResourceBinding, outcome signing, clock health and full database restore fencing remain open.
