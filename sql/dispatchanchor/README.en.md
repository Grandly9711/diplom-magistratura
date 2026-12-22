# Independent dispatch journal anchor

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

A separate primary stores the confirmed head of the permit journal. At the next dispatch the proxy compares that anchor with the presented state.

**How to interpret the result**

An older journal prefix requires recovery. Operational independence depends on separate storage and administration.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [001_dispatch_anchor.sql · dispatch_anchor_core.immutable](001_dispatch_anchor.sql#L54)

Check or fixture · [002_recoverable_incarnation.sql · dispatch_anchor_core.instance](002_recoverable_incarnation.sql#L50)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B scripts/docker-delivery/dispatch-anchor-local.py --help
```

<a id="record"></a>

<a id="независимый-якорь-журнала-dispatch-authority"></a>

## Independent anchor of Dispatch Authority magazine

The `aprime-dispatch-proxy/v2` profile checks the tail of the Dispatch Authority magazine against the confirmed mark in a separate PostgreSQL. rollback to the journal prefix changes mark even at the previous UUID, LOGIN, TLS and era number.

<a id="подготовка"></a>

### Preparation

1. Stop Create jobs and guard the old Kubernetes credential before switching profiles. Prepare a separate primary and PGDATA for anchor with independent operator, redundancy, CA and scoped mTLS LOGIN. Apply `001_dispatch_anchor.sql`. The LOGIN proxy only has `dispatch_anchor_api.advance` within the registered scope.
2. On Dispatch Authority, apply [003_journal_continuity.sql](../dispatchfence/003_journal_continuity.sql) after 001 and 002. Migration revokes runtime's `burn` call. The `burn_anchored` call holds the scope lock to COMMIT.
3. Check the history of shipments and outcomes for stopped tasks. The log operator calls `dispatch_fence_core.bind_anchor` with precise authority, lineage, scope and ID independent anchors. The command returns the original control mark. The anchor operator with one transaction registers the string `scopes`, the first line `history` with this mark and `principals` with the allowed LOGIN and its OID from `pg_roles`. The reference mark shall be recorded once after independent reconciliation.
4. Run tasks with the `aprime-dispatch-proxy/v2` configuration. The `Anchor` field contains `ID` from registration and `Database` with scoped PostgreSQL endpoint, LOGIN, TLS and leaf SPKI pin. Each of the four PostgreSQL endpoint s uses their own credentials. The signed release, executor and outcome profiles retain their versions.

<a id="порядок-подтверждения"></a>

### Procedure for confirmation

In one transaction, Dispatch Authority calculates the previous mark, adds a pre-Use and calculates the next mark. Proxy confirms the CAS and COMMIT independent anchor, then confirms the COMMIT journal. Only after both confirmations and verification of the current credentials is POST possible. In SQL, the former mark associates scope, era, status, last restoration ceremony and last Use with its PermitID.

When the marks diverge, the anchor fixes `journal_mismatch` and maintains a confirmed history. Proxy completes the current attempt to POST, and the pre-record Dispatch Authority rolls back. Locally consumed OperationStore can be retained. The unavailability of the anchor and the unconfirmed COMMIT also prohibit shipping. If the anchor has confirmed the transition and the log has lost the transaction, the next valid request will detect the discrepancy.

After binding, the scope stop is fixed by an independent anchor. For the operator stop, complete the assignments, call `dispatch_anchor_core.halt` and secure the previous Kubernetes channels. Local `open_scope` and `close_scope` reject the era or status of the bound scope. The stop is saved when you return the actual backup of the magazine. Incorporation after a stop requires a separately agreed reconciliation procedure and a new registration of credentials.

The boundary of this protection implies the preservation of an independent anchor. Cooperative rollback of both repositories requires external confirmation of continuity. The already sent POST is verified via Witness.

[Verification in a separate Docker circuit](../../conformance/dispatchanchor/check.py) · [Restoration of anchor in the v3 profile](../dispatchcontinuity/README.en.md)
