# What the Pod witness observed

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The witness follows Deployment → ReplicaSet → Pod and reads the container and image identifiers. The verifier binds those observations to the challenge and CI request.

**How to interpret the result**

Delivery route and TLS have separate checks. A GET records a read of the pinned service; independent P2P neighbors require different observations.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [service.go · Valid](../../internal/aprime/application/podobservation/service.go#L84)

Check or fixture · [check.py · main](check.py#L295)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
```

<a id="record"></a>

<a id="signed-present-pod-observation"></a>

## Signed present-Pod observation

This opt-in reference slice joins the qualified Executor v2 Create with a separate Witness/inspector. It implements collection and factual inspection; it does not enable terminal v2 finalization, ResourceBinding, outcome or KMS. Old Deployment-only frames, v1 outcome codecs and SQL001–023 stay closed.

`aprime-pod-observation/v1` uses DSSE payload type `application/vnd.aprime.pod-observation.v1+json` and result profile `aprime/deployment-pod-owned-fields/v1`. `podobservation.Message` is the closed canonical JSON wire contract. Eight byte strings retain exact successful JSON API responses; canonical re-encoding of the signed frame must match its bytes. Duplicate, unknown, aliased or null fields cannot be silently normalized. No caller can supply a URL or selector.

The Controller explicitly issues a new request through migration024. The existing nonce/round issuer supplies admitted post-dispatch identity, fence, trust epoch and time, then the new protocol registers that round. Older answers and old collectors cannot satisfy it. One Witness LOGIN/OID claims it once. Each of eight GETs requires a separately confirmed exact next ordinal charge:

1. enrolled Namespace;
2. `app-runtime` ServiceAccount;
3. exact Deployment;
4. namespace ReplicaSet List with `app=<deployment>`;
5. namespace Pod List with the same fixed selector;
6. the selected linked ReplicaSet;
7. the selected linked Pod;
8. the Deployment again.

The two lists are bounded and unpaginated. Exactly one active ReplicaSet and one Pod must link to their parents by controller owner UID. List items may omit both TypeMeta fields as actual Kubernetes typed lists do; only this pair is inherited from the checked list type. Explicit foreign/partial/null types refuse. The selected List/GET objects must agree including UID/resourceVersion and parsed content. Both Deployment reads must have the same UID/resourceVersion, generation and spec. These checks bound a read interval; they do not create an atomic Kubernetes snapshot or establish who caused the objects.

Independent retained work pins the exact v2 body, node, current policy head, qualification and Witness roots. Every charge/admission/inspection renews primary scoped context, current trust, the exact active external head and the actual platform signature/time checks. Head reads bracket qualification verification. Read authorization does not renew the former send lease or re-verify its outer capsule; it uses a trusted retained exact head commitment. Changing that head requires new trusted configuration. There is no send port.

The projection checks the qualified Namespace/SA UIDs, PSA, token settings, closed security/resource/image fields, the specific observed API defaults, enrolled node and API-reported Running/Ready/container user/image status. Supported reference tuple: Kubernetes1.37.0, containerd, Cilium1.20.4, restricted-v1.37. Other platforms/default expansions require another profile. Reported status is not hardware/runtime measurement. A correctly signed unsafe configuration returns `differs`; foreign, stale, ambiguous or unauthenticated evidence yields no trusted result. Every result has `EffectHistory=unknown`.

`aprime-pod-witness <config> <retained> <request-uuid>` has a separate scoped Kubernetes mTLS identity, signing key, primary LOGIN and head-reader LOGIN. `aprime-pod-inspect <config> <retained>` receives no Kube/signing credentials. Both use explicit files and separate read-only head credentials. Runtime roles have EXECUTE only, with no raw evidence table or owner privileges. Controller issuance additionally requires the existing Controller enrollment/capability. SQL admits byte/metadata pairs; only the process verifies cryptography. No SQL `valid` label or new terminal evidence is created. Expiry, uncertain COMMIT, revocation and unavailable prerequisites refuse. Failed collection never resumes or refunds a nonce; recovery uses an explicit new round.

Unit fixtures in `testdata/bundle.json` combine public owned-lab objects with synthetic list wrappers/Namespace/SA metadata. Memory stores and real Ed25519 exercise application/projection rules; they do not prove a live property.

Run the live opt-in against cached, pinned, owned Docker/kind/Cilium assets:

```sh
python3 -I -B conformance/podobservation/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.105.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podobservation/mutate.py --output <new-controls>
```

The live runner installs all migrations on disposable PostgreSQL, creates its own PKI/cluster, runs real binaries with separate mounts, records actual API responses, and requires cleanup and unchanged source inventories. It probes SQL scope/OID/claim/CAS and removes two predicates in that owned DB with restored refusals. The copied-source runner requires full GREEN → named semantic RED → restored full GREEN for five specific faults. Neither count proves complete coverage or independent acceptance. There are no downloads or user-cluster credentials in this workflow.
