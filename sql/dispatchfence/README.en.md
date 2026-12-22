# A single-use dispatch permit

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The proxy confirms a single-use permit in a separate database before sending HTTP Create. The record preserves operation identity across OperationStore recovery.

**How to interpret the result**

Permit consumption and the Kubernetes effect are separate observations. After an uncertain outcome compare the retained records.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [001_dispatch_fence.sql · dispatch_fence_core.immutable](001_dispatch_fence.sql#L87)

Check or fixture · [002_live_proxy_enrollment.sql · dispatch_fence_core.open_scope](002_live_proxy_enrollment.sql#L5)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This exercises five application executor decisions with a fixture store. Use the original protocol to test the SQL on a separate primary.

```sh
go test -count=1 -v -run '^TestProtectedDispatchConfirmsIndependentBurn$' ./internal/aprime/application/executor
```

<a id="record"></a>

<a id="независимая-защита-отправки"></a>

## Independent protection of shipment

`aprime-dispatch-proxy` serves the `aprime-dispatch-proxy/v1` profile. It uses existing v2 checks before Create and confirms a single resolution in a separate PostgreSQL before writing HTTP. The recording is undergoing a OperationStore recovery.

<a id="развёртывание"></a>

### Deployment

1. Apply `001_dispatch_fence.sql` and `002_live_proxy_enrollment.sql` in order to a separate PostgreSQL primary with its own PGDATA, TLS, backup, and operator. For the installation with the first migration, it is enough to use the second. The `aprime_dispatch_fence_proxy` role has only a `burn` call. Access to the scope management belongs to the external storage operator.
2. The operator registers `scopes` with constants `authority_id`, `lineage_id`, `scope_id`, expected `store_id` and `domain_id`. `scope_id` coincides with CoordinationID of the protected stream. The scope is closed at registration. `principals` specifies a separate LOGIN with OID from `pg_roles` and the current recovery epoch.
3. From an independent accepted request, you will receive the registration fields by the `aprime-dispatch-proxy describe-work request.json` team. The operator checks the data against the authorized release and registers `work` in the current era. The principal/request_id pair is unique within a constant scope at all epochs. CommandDigest anchors the exact command fields and digest of the original body. Set a separate WorkID in a trusted configuration.
4. The operator confirms the route limitation and history reconciliation by calling `dispatch_fence_core.open_scope` with digest confirmations. Only the proxy container receives MutateOwned credential for the protected scope. Former direct customers are revoking the right to Create and closing the way to this API. Kubernetes insulation and proxy start rights are included in the contour setting.

The proxy configuration contains `Version`, `Executor` with full trusted Executor v2 configuration, `Fence` with separate PostgreSQL mTLS connection and `Work` with fields `AuthorityID`, `LineageID`, `ScopeID`, `WorkID`, `Epoch`. Run

```sh
aprime-dispatch-proxy run trusted-proxy.json retained-request.json
```

The signed bytes of v2 capsules retain their semantics. In this profile, their verification is required along with an external registration and a newly confirmed COMMIT. A connection error unconfirmed by COMMIT, an old era, and a repeat of Work all fail to reach POST. Losing a response after sending requires independent verification.

<a id="восстановление"></a>

### Recovery

The operator closes the scope via `dispatch_fence_core.close_scope`. The era is growing, the history of permits is preserved. Before opening, the operator closes the previous routes, revokes the powers of the former proxy, completes the old connections and checks the unknown outcomes with Witness. The discovery checks that the new era record indicates a valid unprivileged PostgreSQL LOGIN with the same OID and membership as a proxy. The operator transmits digest confirmed fencing checks and reconciliations. The new work receives independent authorization and registration. The keys of the old work and the `uses` record are saved.

The recovery circuit only uses a secure proxy for Create. The regular v2 Executor remains available for its original profile. The new `aprime-dispatch-proxy/v2` profile and the independent anchor PostgreSQL are used to block Create in rollback journal. Checking fencing when changing the site requires a separate qualification. [Setting up the magazine anchor](../dispatchanchor/README.en.md)

[Working Docker - circuit](../../scripts/docker-delivery/WORK-LOCAL.en.md#защищённый-create-через-proxy) · [Verification of protection against re-sending](../../conformance/dispatchrestore/check.py) · [Testing the opening of a new era](../../conformance/dispatchrecovery/check.py)
