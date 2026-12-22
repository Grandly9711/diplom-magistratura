# Create on disposable Kubernetes

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

This profile runs admission and the executor against a dedicated Kubernetes API and OperationStore. Observations link one executor request to the actual API response.

**How to interpret the result**

Record which cluster returned the response and which resource was read afterward. Results belong to the kind configuration exercised.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [create.go · New](../../internal/aprime/adapters/kubemutate/create.go#L54)

Check or fixture · [check.py · main](check.py#L144)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/executorkind/check.py --help
```

<a id="record"></a>

<a id="joined-executor-pep-on-owned-kind"></a>

## Joined Executor PEP on owned kind

This opt-in profile runs the existing real Go Authorizer/intake/Guard/Executor and operationstore 001–015 + dispatchgate 001/003 against a real Kubernetes API. No runtime Go or SQL is replaced. The loopback Python API from the [joined protocol](../executorjoin/README.en.md) is stopped before any workload flow; the enrolled endpoint, CA, leaf SPKI, client certificate digest and kube-system UID then come from this run's owned kind cluster.

The falsifiable criterion is one actual Deployment Create after confirmed write-ahead marker and fresh consume, with no second request on replay, no SSA fallback after 409, and retained charges/uncertainty after 403 or TLS refusal. Apiserver audit must identify the distinct mTLS runtime principal and exactly three runtime requests: Create 201, Create 409 and Create 403. A separate Observe credential reads the actual UID/owner/image. This is not signed Witness evidence, a ResourceBinding, a rollout test or a terminal deployment verdict.

<a id="authority-and-profile"></a>

### Authority and profile

The trusted stand operator creates one new internal Docker bridge and kind cluster with the pinned node image, explicit private /24 and read-only hosts mapping. A known external kubeconfig-export failure is accepted only in the explicit internal-IP profile; the real node image/label/network/state, CA/name, readiness and Kubernetes version must independently pass. Ambient kubeconfigs, external cluster URLs, automatic image pulls and Alpine are not used.

The CA private key stays in the control plane. The operator approves two short-lived client CSRs with distinct CNs and no privileged groups:

- `aprime-create-observer`: exact named Deployment GET only, no broad read/write.
- `aprime-create-executor`: namespace-scoped Deployment Create only, no GET, update, patch, delete, Pod or Secret access. No operator/Observe key is mounted in the Executor process. DB credentials are separate again.

RBAC cannot constrain a top-level Create by resource name. Therefore this qualified lab profile also installs a fail-closed ValidatingAdmissionPolicy and Deny binding for the dedicated mutator. It requires the enrolled target, registered owner annotation, exact immutable image/container and replicas=0. It is a **static lab scope policy**, not a production release-verifying admission controller or a full pod security policy. Current release/artifact verification and joined PG/PEP gates remain mandatory in the Go path. See the official [RBAC create limitation](https://kubernetes.io/docs/reference/access-authn-authz/rbac/#referring-to-resources) and [ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/).

Before the scope policy is installed, a foreign-name dry-run Create must return 201 and fail the **same named refusal oracle** later used for the enforced profile. The caught `ScopeViolation` is recorded as a semantic RED; no object is persisted. After installation, target/owner/image/replica substitutions must each return 403 with the expected policy name and specific reason. A valid dry-run Create must still return 201. Fifteen additional actual RBAC probes must return 403 for the right authorization reason, while the exact Observe GET returns 404.

Zero replicas prevent Pod execution and workload image downloads. The image digest/permission is the existing synthetic artifact fixture; no real registry provenance or runnable signed image is claimed. A fresh authentic Observe 404 feeds the test producer's SQL preflight assertion; this is still not a production ObservationWitness/challenge integration. Object defaulting means the audit requestObject is a decoded/defaulted object, not the original HTTP byte stream. Exact wire-byte behavior remains covered by the existing codec/transport tests; kind verifies method/URI/principal, projected content, actual object and response.

<a id="reproduce"></a>

### Reproduce

Prepare kind v0.33.0 and kubectl v1.37.0 from their official distributions and verify the published SHA-256 checksums. Tool downloads are separate from the runner. The runner never installs tools or pulls images. The pinned node is `kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`. Cached ordinary Debian golang/postgres images and exact go.mod/go.sum modules in `/tmp/aprime-pg-modcache` are also required. Output must be absent; private /24s must be explicitly chosen and unused.

```sh
python3 -I -B conformance/executorkind/check.py \
  --output /tmp/executor-kind-new \
  --kind /tmp/aprime-tools/kind --kubectl /tmp/aprime-tools/kubectl \
  --kind-subnet 172.30.226.0/24 --postgres-subnet 172.30.223.0/24
```

The stand uses an explicit private Docker IP for both Kube API and PostgreSQL, on separate internal networks, with the PEP process in the owned host-network test profile. It records actual network Internal/IPAM, server/node/tool versions, server audit, public requests, PG state/receipts and exact source hashes. Keys, operator kubeconfig and temporary volumes are removed. Public reports never archive arbitrary command stdout that could contain kubeconfig private keys.

The nine live checks cover CSR/RBAC/admission scope; one actual Create + exact Observe GET; historical marker/consume replay; a real absent-read → competing foreign Create race yielding 409 and preserving UID/owner/image; removal of the mutator RoleBinding yielding 403 without retry; forged Controller DB `valid`; foreign retained command; a deliberately wrong operator leaf pin; and exact server audit/no Pods. HTTP response metadata does not finalize Operation: `indeterminate`, consumed reservations/use and hold remain. Exit 0 from this developer process means it returned transport metadata, including 409/403; it does not mean a deployment succeeded.

<a id="remaining-work"></a>

### Remaining work

Production signed/current policy loading, enrollment/qualification/clock health, Controller/CRD/Argo intake, complete budgets/recovery/classification and signed Witness matching/selection remain open. The full JSON byte-hash lab profile is not SecureWorkload/JCS. Owned Update/adoption, UID/resourceVersion SSA gates and FW-03/FW-04 remain refused. There is no exactly-once guarantee or server-side revocation fence. One author implements/self-reviews this slice; independent acceptance and the general audit are deferred by the owner.
