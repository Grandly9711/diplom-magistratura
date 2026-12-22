# CI observer permissions

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

A separate role can read the `ci-demo/app` Deployment. The check compares the permitted GET with refusals for actions outside that scope.

**How to interpret the result**

A CI read alone provides no signed NeGNU SHUE observation. Match the name, namespace, verb and actual identity.

**Objects and fields**

| Element | How to read it |
|---|---|
| Decision owner | A command receives only the authority assigned to its role. The architecture diagram locates the requester, witness and result consumer separately. |
| Revision and supporting evidence | A design decision describes a requirement. Code and a versioned protocol record establish its implementation status. |

Implementation · [observer.yaml](../../k8s/ci/observer.yaml)

Check or fixture · [check.py · main](check.py#L137)

[Definitions](../../docs/wiki/entities.en.md#identifiers) · [Algorithm](../../docs/wiki/workflows.en.md#layers)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/ciscope/check.py --help
```

<a id="record"></a>

<a id="separate-legacy-ci-observer"></a>

## Separate legacy CI observer

The operator's admin kubeconfig remains local and private. The trusted CI observer gets only `GET apps/deployments` for `ci-demo/app`, through the explicit [Role](../../k8s/ci/observer.yaml). Untrusted build processes get no observer, controller or deploy credential. This read is not NeGNU SHUE evidence or release authority.

```sh
python3 -I -B conformance/ciscope/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl --kind-subnet <owned-private-/24>
```

The existing owned kind stand requires prepared kind v0.33.0, kubectl and its pinned Debian Kubernetes v1.37.0 node image. It creates a unique internal Docker bridge/control plane, private operator/CI credentials and synthetic objects, then deletes that cluster/network. No user cluster, image pull or real rotation occurs. Only metadata-only stand commands and safe API Status/public-object metadata are archived; tokens, admin config and private keys stay in the temporary tree.

Real TokenRequest → private `tokenFile` kubeconfig → client-go GET and direct authenticated HTTPS requests exercise permission, not `auth can-i`. The exact target reads successfully; Secrets get/list, Deployment list/other name/namespace, own/foreign patch, RBAC create, foreign exec and mint-token receive Forbidden. Two temporary Role controls add Secret read or remove the target-name restriction; the same oracle detects actual access to the synthetic forbidden object. Original rules then restore Forbidden and the permitted read. Unknown/setup/transport errors cannot satisfy those named controls. Failed cleanup returns nonzero without PASS.

This qualifies one RBAC reference profile. It does not qualify Jenkins job placement, workload-creation admission, CNI NetworkPolicy, k3s installation, running application Pods or production grants. Existing group/cluster grants must be inspected separately by the operator; a narrow Role cannot subtract them.
