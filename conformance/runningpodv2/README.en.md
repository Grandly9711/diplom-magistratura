# Allowed running-Pod v2 template

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The check decodes the Create body and matches container, ServiceAccount and image fields to the versioned restrictions. Subsequent observations are compared with that template.

**How to interpret the result**

An unsupported field requires an explicit profile change. Actual execution also requires authority and an available cluster.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [check.py · main](check.py#L51)

Check or fixture · [mutate.py · main](mutate.py#L32)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/runningpodv2/check.py --help
```

<a id="record"></a>

<a id="native-running-pod-v2-body-conformance"></a>

## Native running-Pod v2 body conformance

This is a bounded prerequisite, not an enabled v2 Executor or platform authority. The product has a separate, byte-preserving Go body validator for `aprime/deployment-template-bytes/v2`. Bootstrap, policy and the current transport still refuse v2 dispatch. No production signed document version is extended.

`fixture/main.go` independently verifies the real proposal-only Ed25519 DSSE requests and exact body/profile/schema digests before calling the product codec. It has only a public key and public fixtures, no private key, DB or Kubernetes capability. A bad signature or setup error cannot satisfy a body-policy negative. The separate `conformance/executor/profile_v2_test.go` uses the existing real release-authorization signer/verifier and PEP to prove that valid release signatures and matching `QualificationRef` labels still cannot permit consume.

`check.py` builds that fixture and reuses the frozen proposal's owned Docker/kind stand, separate candidate admission policies and public image. Native verification must pass before the candidate Mutate token is issued. The same16 prohibited bodies must receive real API403 when bypassing the client. Removing/restoring one candidate admission binding is a distinct server control. The restored positive creates a Running Pod and compares the protected Pod/container fields and runtime UID/GID/capabilities/token/socket absence. This direct-API candidate experiment is not production PEP dispatch, independent Witness observation or outcome success.

Only cached, digest-pinned public Docker images/tools are used. No Alpine image or user cluster is used. Prepare the public Go module/cache, kind/kubectl, Cilium OCI directory and the sealed `aprime-running-pod-candidate:20261109-v2` probe image as recorded in the proposal bundle and Jenkins preparation lock. Do not replace a missing prerequisite with a skipped negative or broader rights. Use a fresh output path and an unused owned Docker subnet:

```sh
python3 -I -B conformance/runningpodv2/check.py \
  --output handoff/native-v2-new-run \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.103.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci

python3 -I -B conformance/runningpodv2/mutate.py \
  --output handoff/native-v2-new-mutations
```

The mutation runner changes isolated current-source copies, never the working tree. It requires a complete GREEN, a named behavioral RED, and a complete restored GREEN for each of four defects: token opt-out removed, bootstrap profile guard removed, unqualified v2 permitted to consume, and transport falling back to the v1 body parser. Setup/compile/timeout/unrelated failures are rejected. Cleanup and source drift are mandatory conditions in both runners.

Still required before v2 dispatch: separately authenticated current platform qualification, exact image/SA-UID/admission/CNI/runtime enrollment, versioned retained qualification commitment and downstream default-aware observation/ outcome contracts. The body codec binds the retained artifact digest; it does not enroll a registry/repository, inspect the platform or issue a send capability.
