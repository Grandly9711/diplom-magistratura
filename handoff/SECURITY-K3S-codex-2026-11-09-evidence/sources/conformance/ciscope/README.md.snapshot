# Separate legacy CI observer

The operator's admin kubeconfig remains local and private. The trusted CI
observer gets only `GET apps/deployments` for `ci-demo/app`, through the explicit
[Role](../../k8s/ci/observer.yaml). Untrusted build processes get no observer,
controller or deploy credential. This read is not A′ evidence or release authority.

```sh
python3 -I -B conformance/ciscope/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl --kind-subnet <owned-private-/24>
```

The existing owned kind stand requires prepared kind v0.33.0, kubectl and its
pinned Debian Kubernetes v1.37.0 node image. It creates a unique internal Docker
bridge/control plane, private operator/CI credentials and synthetic objects, then
deletes that cluster/network. No user cluster, image pull or real rotation occurs.
Only metadata-only stand commands and safe API Status/public-object metadata are
archived; tokens, admin config and private keys stay in the temporary tree.

Real TokenRequest → private `tokenFile` kubeconfig → client-go GET and direct
authenticated HTTPS requests exercise permission, not `auth can-i`. The exact
target reads successfully; Secrets get/list, Deployment list/other name/namespace,
own/foreign patch, RBAC create, foreign exec and mint-token receive Forbidden.
Two temporary Role controls add Secret read or remove the target-name restriction;
the same oracle detects actual access to the synthetic forbidden object. Original
rules then restore Forbidden and the permitted read. Unknown/setup/transport errors
cannot satisfy those named controls. Failed cleanup returns nonzero without PASS.

This qualifies one RBAC reference profile. It does not qualify Jenkins job
placement, workload-creation admission, CNI NetworkPolicy, k3s installation,
running application Pods or production grants. Existing group/cluster grants must
be inspected separately by the operator; a narrow Role cannot subtract them.
