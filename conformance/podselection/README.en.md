# Versioned Pod evidence selection

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The selector binds a qualified observation to an attempt and its selection version. The stored pointer lets the next stage reread that exact proof.

**How to interpret the result**

Check the qualified_present_pod/v1 proof kind and current selection head. Attempt finalization is a separate step.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [service.go · Details](../../internal/aprime/application/podselection/service.go#L113)

Check or fixture · [check.py · main](check.py#L207)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/podselection/check.py --help
```

<a id="record"></a>

<a id="qualified-present-pod-proof-selection"></a>

## Qualified present-Pod proof selection

This metadata-only stage follows signed Pod observation024. It introduces proof kind `qualified_present_pod/v1`, a separate selector capability, immutable records and a per-Attempt selection head/version in025. It does not enable a terminal state, ResourceBinding, outcome predicate, KMS, CI success or effect retry. Old v1/absence evidence, migration sources and frozen signed formats are unchanged.

The retained input is the existing explicit `podobservation.Expected`; the request supplies only a stable SelectionID and independent Attempt/Operation/ current-fence/selection version pins. Do not construct trusted work, roots or head pins from candidate database data. The database loads only the latest answered registered Pod round. Later pending rounds block all older proof.

Prepare verifies the actual DSSE bytes, exact body/default projection, key/epoch, receipt/challenge age, exact active independent head and actual qualification. Only `fields_match` with historical effect `unknown` is selectable. The new `podobservation.Service.Assess` shares those rules with Inspect; a supplied snapshot alone does not establish SQL currentness. The transactional ledger owns that responsibility. The external authority's verified checking time must also precede the coordinator lease; a stale snapshot timestamp cannot waive it.

The opaque proposal freezes the exact payload/envelope hashes, work/target, Deployment/ReplicaSet/Pod UIDs, node/image, Witness key/bundle/epoch and independent head/qualification references. The deadline is the earliest challenge, receipt age, key, qualification or coordinator lease bound. Record opens a new primary READ COMMITTED transaction and reloads admitted parents, NO KEY UPDATE Attempt, current request/trust/store/fence context. It repeats actual verification under those locks and requires the same binding and all CAS pins. The event and head advance commit atomically. Failed/uncertain COMMIT yields no receipt; callers recover by stable ID without blind resubmission or refund.

`pipeline_pod_selector` is an explicit additional capability. The actual LOGIN must also have024 Controller membership and current LOGIN/OID/purpose/scope enrollment. Existing read-only Controller/Witness roles receive no selection grants. Runtime has EXECUTE only; SQL validates references/versions/freshness, not cryptography. A selector credential can assert metadata through its API; a stored assertion is not an independently trusted outcome or use capability.

```sh
aprime-pod-select <config.json> <retained.json> <request.json>
aprime-pod-selection-read <config.json> <selection-uuid>
```

The existing strict Controller-only Pod config format supplies explicit primary and separate head credentials. Kube/signing fields are refused. Recording uses another primary connection so actual authority/time reads do not try to nest a transaction inside the recording transaction. Historical lookup uses only the scoped primary capability and actual TLS/store checks. It deliberately works after evidence expiry/head/key revocation and labels its output Historical; it performs no crypto/currentness approval. Missing lookup cannot prove that an in-flight write will not commit.

The independent head is freshly checked, but no atomic transaction spans both PostgreSQL authorities. A selection is historical metadata as of verification, never a lease against later head/qualification changes. A future terminal/ freeze/sign consumer must resolve the exact selection and current head again, verify bytes and retained CI/plan context at its own use site, and apply an explicit versioned verdict profile. No current v1 outcome accepts this proof.

Unit tests use real DSSE/qualification with memory stores and public fixtures; they do not prove PostgreSQL/TLS/Kubernetes. The live opt-in creates owned cached Docker/kind/Cilium/PG stands, uses separate process mounts, actual signed Pod responses, SQL predicate removal/restoration, paused conformance-only proposals, server-observed queued issuer locks, late write rollback and actual withheld COMMIT completion. The fixture pause exists only in `fixture/main.go`.

```sh
python3 -I -B conformance/podselection/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.107.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podselection/mutate.py --output <new-controls>
```

Cleanup and unchanged-source checks are mandatory. Named semantic controls require GREEN → expected RED → restored GREEN; those specific detections do not prove exhaustive coverage or independent acceptance. No user cluster, Alpine, downloads, real KMS or broader production qualification is involved.
