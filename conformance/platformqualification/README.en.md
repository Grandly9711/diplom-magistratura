# Platform qualification

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The operator compares a signed platform assertion with independently enrolled identities and validity. The verified binding is an input to qualified execution.

**How to interpret the result**

A successful assertion check grants no Guard permit. Cluster actions also require a valid plan.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [service.go · Valid](../../internal/aprime/application/platformqualification/service.go#L179)

Check or fixture · [check.py · main](check.py#L113)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/platformqualification
```

<a id="record"></a>

<a id="signed-platform-assertion-verifier"></a>

## Signed platform assertion verifier

`aprime-platform-verify <trusted-config.json> <envelope.json>` is a public-only operator diagnostic for the new closed `aprime-platform-qualification/v1` DSSE profile. Exit0 means that one assertion matched independent pins at the local operator clock. It is not a Guard grant, admission, deployment success or a replacement for a current platform publisher. The command has no Kubernetes, DB, network, signing or dispatch port. Production v2 dispatch remains closed.

The application verifier takes an explicit clock and real crypto port. Exact document ID/revision/payload hash and full enrollment come from separate trusted policy, never the checked assertion. The separate platform root must differ from the five configured release/artifact/executor-policy/Witness/outcome roots. The crypto adapter authenticates exact bytes and the new fixed payload type before strict DTO decoding; keyid never chooses the root. Active=false, bad purpose/epoch/scope, stale/future/overlong lease, clock regression, missing pins, unknown/null/duplicate fields and cross-protocol bytes return no verified value. Every check repeats verification and samples time again after crypto.

The new document's schema is [`protocol.schema.json`](protocol.schema.json). Every object is closed; all fields are required. The bound body profile remains `aprime/deployment-template-bytes/v2` with its unchanged frozen schema hash. The verifier compares the entire comparable enrollment, including exact image repository AND digest, namespace/ServiceAccount UID, endpoint/CA/SPKI, both admission bundles, network/RBAC/quota/runtime projections and evidence digest. Changing an admission, binding or parameter requires a new qualification pin.

The reference floor here is the **exact independently retained revision/hash**. The verifier never lowers or auto-discovers it. This is not an independently stored dynamic high-water mark: restoring/replaying the entire trusted config and clock is outside this slice. A future current publisher/capsule provider must authenticate/fence that state and persist versioned qualification bindings in the Plan/Guard/capsule. A checked result may not be cached as permission. An unseen revocation can be withheld until signed lease expiry (at most120s).

The issuer in `fixture/` is test-only: ephemeral Ed25519 keys in memory, separate public trust fixtures, no private key files or production enrollment authority. Each semantic negative has an independently verified real signature. Native Go tests cover every signed enrollment scalar and exact old/forked pins. Mutation controls require named semantic RED and restored full GREEN in isolated copies.

With cached tools/images/modules prepared as in the existing Jenkins/Pod-v2 packets, use fresh output directories and an unused owned subnet:

```sh
python3 -I -B conformance/platformqualification/mutate.py \
  --output handoff/new-platform-mutations

python3 -I -B conformance/platformqualification/check.py \
  --output handoff/new-platform-live \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.105.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
```

The live runner reuses the frozen candidate stand under distinct credentials, records public effective policy projections and actual namespace/SA UIDs, and checks the real API TLS certificate before pinning SPKI. Cluster test identity is SHA256 of compact sorted JSON `[endpoint, ca-PEM-digest, kube-system-UID]`; no existing production cluster identity is changed or automatically enrolled. Admission digest includes policy+binding+parameter+namespace projection; network digest commits the namespace policies; SA policy digest commits SA+RBAC snapshot; runtime digest commits nodeInfo+actual containerd/kubelet configs. Volatile resourceVersion/status/creation metadata is excluded. These are explicit fixture projection rules, not a generic Kubernetes canonicalizer or full admission proof.

CLI processes then run network-none with public read-only mounts. Each correctly signed foreign enrollment must fail for its named semantic reason and empty stdout. Finally the operator actually deletes/recreates the SA; fresh independent UID pins must reject the old signed assertion without re-enrollment. Candidate Running Pod/API checks qualify only their observed tuple. This experiment does not implement a production issuer, instant revocation, physical isolation, dynamic rollback-fenced publication or default-aware v2 Witness/outcome contracts. Cleanup/source drift is mandatory; no Alpine image or user cluster is used.
