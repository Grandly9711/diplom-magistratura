# Pod outcome for an exact image

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The check consumes a Create completion and revalidates the Pod proof and platform qualification. It binds the exact target, image and observation to the expected release.

**How to interpret the result**

The matched fields describe the observation. Image-publisher identity requires its own Kubernetes admission policy.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [service.go · Details](../../internal/aprime/application/podoutcome/service.go#L113)

Check or fixture · [check.py · main](check.py#L219)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/podoutcome
```

<a id="record"></a>

<a id="present-pod-v2-unsigned-outcome-and-pre-kms-freeze"></a>

## Present-Pod v2 unsigned outcome and pre-KMS freeze

This opt-in Create-only profile derives `succeeded / fields_match / unknown / unbound` from026 qualified completion and actually reverified exact Pod proof, physical platform qualification, fresh independent head and retained CI/plan. It grants no ResourceBinding, owned Update, effect retry, hold/budget release, KMS signature, publication or external CI success.

The v1 observed-absence payload/policy/SQL001–026 stay closed. New027 owns separate policy/event/head/payload tables, an explicit outcome capability and a terminal reader. A root-signed `aprime-outcome-authority/v2` DSSE policy authorizes only `https://example.invalid/aprime/verified-outcome/present-pod/v2`. Actual Ed25519 root verification pins a P-256 SPKI/immutable future provider version. Outcome root is independently enrolled in qualification's separate-key configuration; DB policy mirrors cannot supply a trusted root. No private outcome key is read.

Prepare builds a detached opaque candidate without writes. Freeze reloads primary RC parent/terminal/selected/latest-round/Witness trust and outcome-head locks and repeats actual verification. Exact byte pair, final journal/original receipt, Create-only body, artifact/target/physical cluster, full CI/plan and caller terminal versions must match. The original selected deadline remains an upper bound; no new send lease is granted. The exact authenticated qualification envelope is retained for the future external verifier without changing its signed format.

One unsigned Statement and DSSE PAE digest are immutable per Attempt, atomically with a mandatory audit event. First proposal fixes informational issuedAt; replay uses the stored time and canonical first command. A different candidate refuses. An uncertain COMMIT prints no receipt. A separate stable-Attempt historical reader recovers exact bytes after revocation, with no current approval or auto-resubmit.

SQL is metadata, not Ed25519. A DB-only false succeeded/wrong-key proof must fail actual preparation/freeze. An authorized SQL writer can still store semantically equal noncanonical bytes with correct new hashes; such a row remains untrusted. `VerifyFrozen` rebuilds expected bytes from fresh actual proof/policy/retained CI and refuses any poisoned byte/hash/context before a future KMS invocation. Stored digests alone never authorize signing; no Sign port exists in this slice. The upcoming KMS composition must call that guard and sign only stored exact PAE. Primary/head authorities have no distributed atomic transaction or restore fence.

```sh
aprime-pod-outcome-prepare <freeze-config.json> <retained.json> <request.json>
aprime-pod-outcome-freeze <freeze-config.json> <retained.json> <request.json>
aprime-pod-outcome-read <pod-config.json> <attempt-id>
python3 -I -B conformance/podoutcome/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.111.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podoutcome/mutate.py --output <new-controls>
```

Unit tests compose real signatures over explicit memory ledgers; no live property follows. Owned live tests compose real Executor/kind/Cilium/Pod Witness/terminal and distinct outcome/head LOGINs. Only cached pinned Debian Docker assets are used. Cleanup/source inventories are mandatory. Eight copied-source controls require full GREEN → named semantic RED → restored full GREEN. Those detections and the author packet do not constitute independent acceptance or coverage proof.

The closed statement schema and exact payload/PAE golden vector are published in this directory. The codec document comes from saved live-03 public lab data; re-encoding checks serialization only, never current qualification or acceptance. Proof windows remain bounded: an expired selected deadline refuses new freeze or future signing verification. No automatic refresh of a terminal observation, payload replacement, authority rotation rewrite or late KMS retry is enabled.

The closed v2 schema includes `i2p_destination_tls`. The encoder and independent decoder require the same recognized profile in the request and terminal contexts. In `conformance/podobservation`, the offline I2P fixture freezes the qualified route and passes the signer's exact envelope to the public-key-only consumer. The refusal cases cover mismatched profile, qualified target and signed Witness route.
