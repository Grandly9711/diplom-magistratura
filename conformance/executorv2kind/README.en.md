# Qualified Create in kind

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

A local cluster, the PostgreSQL OperationStore and a separate current-policy source participate in one v2 executor run. Read the physical platform and component versions from the report.

**How to interpret the result**

An API request observation and an independent resource read belong to different acceptance stages.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [service.go · Valid](../../internal/aprime/application/platformqualification/service.go#L179)

Check or fixture · [check.py · main](check.py#L397)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/executorv2kind/check.py --help
```

<a id="record"></a>

<a id="qualified-executor-v2-on-an-owned-running-kubernetes-profile"></a>

## Qualified Executor v2 on an owned running Kubernetes profile

This opt-in integration composes the explicit dual-root `aprime-executor-v2`, unchanged OperationStore001–023 producer/Guard/marker/consume, separate read-only policy-head PostgreSQL and actual kind1.37/Cilium1.20.4. Prepared public images, kind/kubectl, Cilium manifest and OCI archives must match their existing locks. No pull, Alpine, external endpoint or user kubeconfig is accepted.

The new separate `aprime-observation-inspect-v2` consumes the last issued round's actual signed Witness GET with exact retained v2 body. All protected Deployment/ template fields must match. Only the closed defaults listed in `internal/aprime/adapters/observationprojection/v2.go` may extend the spec; unlisted extensions, missing fields and different defaults cannot match. The v1 codec, entry point, signed observation bytes and all terminal profiles stay unchanged. The v2 inspection output is factual, unsigned, nonterminal and unbound.

The fixture creates one fresh internal Docker network/cluster and two independent PG/PKI/storage instances. Runtime Executor gets namespace Create-only mTLS, its own DB/client mounts, both public roots and read-only head access. Witness gets another mTLS principal with exact named Deployment GET only, its own DB identity and separate signing key. Controller inspection has neither Kubernetes nor Witness signing credentials. Admin/CA/signing keys never enter Executor mounts. RBAC scope and separately named strict admission policies are exercised directly: the same foreign-name dry-run oracle fails before binding and refuses after it; unsafe API bodies and unsupported RBAC operations must receive named403.

Qualification is still an explicit privileged test issuer. It signs captured live namespace/SA UIDs, API CA/SPKI, admitted image/config/runtime/CNI/policy tuple and probe digests under the independent platform root. It is not a production qualification discovery/revocation service. Artifact/release permission signers are test authorities over the actual preloaded image digest, not a published registry provenance claim. Leases remain90s for qualification and at most30s for each capsule; old actor/TTL/budget checks are not weakened.

One actual201 Create, protected Running Pod and no replay are checked against server audit. Separate operator probes record Pod/ReplicaSet/Deployment UID lineage, effective UID/GID/capabilities and credential/socket absence. Those Pod/ runtime probes are **not signed Witness evidence**. Witness v1 signs only the exact Deployment GET bytes. The new matcher verifies that signature anew, then reports fields_match/differs/currently_absent with effect history unknown. Pending newer rounds, correctly stored wrong-key signatures with forged real Controller valid labels, and current key revocation refuse. A controlled actual default drift must differ; restoration must match.

Neither HTTP201, Running Pod, matching fields nor404 grants ResourceBinding, success, no-effect, retry, refund, terminal proof or KMS permission. Existing v1 selection/finalization/outcome refuse v2. No v2 outcome is minted or implicitly relabelled as v1. A separately versioned signed Pod observation/terminal/outcome contract with current qualification/freshness checks remains the next gate.

Run from the repository root with fresh output directories and an unused /24:

```sh
python3 -I -B conformance/executorv2kind/check.py \
  --output handoff/new-v2-kind-live \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.104.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/executorv2kind/mutate.py \
  --output handoff/new-v2-kind-mutations
```

Mutations run in source copies with full GREEN/named semantic RED/full restored GREEN. The five controls cover protected fields, unknown extensions, exact default values, v2 body validation and refusal by the old outcome profile. They prove those detections, not full requirements coverage. Both runners require cleanup and unchanged source inventories for exit0. General audit is deferred.
