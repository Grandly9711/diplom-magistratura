# Anchor recovery registry

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The registry holds the anchor incarnation and a Create hold during recovery. Before resuming, the operator matches the journal, anchor and registry state.

**How to interpret the result**

The registry needs an independent backup lifecycle. Host-loss recovery requires infrastructure with independent storage.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [001_dispatch_continuity.sql · dispatch_continuity_core.immutable](001_dispatch_continuity.sql#L67)

Check or fixture · [002_registry_recovery.sql · dispatch_continuity_core.registry_instance](002_registry_recovery.sql#L6)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B scripts/docker-delivery/dispatch-continuity-backup.py --help
```

<a id="record"></a>

<a id="восстановление-независимого-якоря"></a>

## Restoration of the independent anchor

In the `aprime-dispatch-proxy/v3` profile, a separate PostgreSQL continuity stores the current anchor incarnation and the Create operator ban for the recovery time. The registry is kept and restored separately from the Dispatch Authority and anchor. In the operating delivery loop, floor and consumer checkpoint serve the previous protocol.

<a id="первичная-регистрация"></a>

### Primary registration

- Prepare the individual PGDATA, operator, CA and scoped mTLS LOGIN registry. Apply `001_dispatch_continuity.sql`.
- When tasks are stopped, apply [002_recoverable_incarnation.sql](../dispatchanchor/002_recoverable_incarnation.sql) at anchor and [004_recoverable_proxy.sql](../dispatchfence/004_recoverable_proxy.sql) at Dispatch Authority. Migrations withdraw previous proxy calls.
- For a valid anchor, get `dispatch_anchor_core.instance()`. It is a bundle of PostgreSQL system identifier and OID database. The operator registers the current incarnation once in `dispatch_anchor_core.incarnations` and `incarnation_heads`. The independent operator fixes the same values in `dispatch_continuity_core.incarnations` and `heads`. In `principals`, actual LOGIN/OID and exact authority, lineage and scope are recorded.
- In the v3 configuration, the `Anchor` field comprises `ID`, `Incarnation`, `Instance`, `Database` and `Continuity`. The last two fields define separate scoped PostgreSQL connections with their TLS pins. The diagrams of signed release, policy and outcome retain the previous versions.

<a id="операторское-восстановление"></a>

### Operator recovery

1. Stop the new assignments. In a separate registry, call `dispatch_continuity_core.freeze(anchor, previous, recovery)`. Make sure you confirm COMMIT. Complete or fence off the previous runtime channels and check for no active requests. The already sent POST requires a Witness check.
2. Keep the register closed. Check all scope and the latest confirmed anchor records with `dispatch_fence_core.anchor_journal(anchor)` on the preserved Dispatch Authority. Use the separately stored current `dispatch_anchor_core.checkpoint(anchor)` mark. It includes history, anchors, stops and previous recovery. When preparing a planned backup, remove this mark after the freeze and the completion of the previous channels. Record it outside of both backups.
3. Restore the `pg_dump -Fc` archive through `pg_restore --exit-on-error` to a separate database. Prepare a new incarnation, separate TLS pins and a separate fresh LOGIN/OID for each active scope. In `dispatch_continuity_core.permits`, keep the exact `anchor_id`, `recovery_id`, `next_incarnation`, `next_instance`, `checkpoint_digest`, `journal_digest` and `fence_digest`. The Digest magazine fixes a complete ordered list of scope and their marks, the digest fencing fixes verified information about disconnecting the previous channels.
4. At an isolated refurbished base, call `dispatch_anchor_core.prepare_restore(anchor, recovery, previous, candidate, instance, checkpoint, writers)`. `writers` specifies a JSON array with `authority_id`, `lineage_id`, `scope_id` and `login` fields for each operating scope. SQL verifies the full restored state with an external mark. The old lines are retained. `dispatch_anchor_core.restores` and `restore_writers` capture the plan applied and new anchorages. The Registry continues to block Create.
5. The independent operator reads the actual `restores` record and the current incarnation of the recovered base. Repeats the complete log and fencing reconciliation. It causes `dispatch_continuity_core.confirm(anchor, recovery, previous, candidate, instance, checkpoint, journal, fence)` with these observed values. The confirmed COMMIT activates the new pin. If the result is ambiguous, first count the state of `heads` and the exact string of `confirmations`. Run only new, independently authorized Work s through a fixed v3.

Runtime holds the shared lock of the registry string for the duration of anchor and Dispatch Authority transactions and until the HTTP call is completed. Freeze is waiting for withholding tolerances. When the connection is lost, the uncertainty of the call that has already begun remains, so before confirmation, the operator protects the previous channels. A copy of the logical backup receives another OID or system identifier. A physical copy with the same identity requires a separate fencing by the operator before confirmation. Protection is based on the safety of the registry and an accurate independently retained mark. For an incomplete history or unverified joint rollback, a lock is retained.

[Docker - Recovery scenario](../../conformance/dispatchanchorrestore/check.py)

<a id="бэкап-и-восстановление-самого-реестра"></a>

### Backup and Restoration of the Registry

The [002_registry_recovery.sql](002_registry_recovery.sql) migration cements the registry itself to the PostgreSQL system identifier and OID base. A staff v3 checks this binding upon obtaining a security clearance. A normal restart retains the binding. The logically restored database receives a different identifier and blocks Create even when the archive contains active anchor marks.

The operator command of the working Docker loop shoots `pg_dump -Fc` from the same read-only PostgreSQL snapshot, in which digest is calculated full state registry. The status of the anchor and Dispatch Authority is checked against all registered scopes. The receipt archive is stored in [Dispatch Authority Journal](../dispatchfence/005_registry_backups.sql) after the files are published. receipt captures the SHA-256 archive, the complete digest registry, the identity of the source base and container, the anchor mark and digest of all journal heads.

~~~sh
mkdir -p tmp/dispatch-continuity-backups
python3 -I -B scripts/docker-delivery/dispatch-continuity-backup.py \
  --install --output tmp/dispatch-continuity-backups/initial
~~~

For your next backup, use the new directory under `tmp`. Migration is established once. The archive and manifest are stored in the operator's private directory. Registry diagrams and data are included in the logical archive. The separate roles of PostgreSQL and TLS are prepared when registering a new database. An archive with an unconfirmed external receipt is not eligible for admission.

When recovering, keep the dispatch closed and run `pg_restore --exit-on-error --single-transaction` in a separate empty database. Before recovering, check the SHA-256 archive with an independent receipt. In the new PostgreSQL, pre-create ownership roles from 001 and fresh scoped LOGIN with separate certificates. Give the owner of a `EXECUTE` on a `pg_catalog.pg_control_system()` in a restored base.

The operator protects the former Docker endpoint. While PostgreSQL is available via local Docker exec, `seal_source` checks the current state with the latest receipt and records the final mark with Dispatch Authority. After a late change, first remove the new backup from the enclosed source. receipt and the final mark are kept separate from the archive. After the original stops, the confirmation uses the saved mark.

`confirm_restore` verifies the latest receipt, archive hash, candidate's full condition, fencing and live anchor and log marks. Fresh LOGIN is only allowed for scopes that the source allowed and remain valid at the anchor. The `dispatch_continuity_core.confirm_registry_restore` call cements the actual incarnation of the registry and the new LOGIN/OID. SQL list retains the previous records and pending anchor freeze. The next Create requires a new independently authorized Work and a v3 configuration with a restored base TLS-pin.

If the anchor or log state changes relative to receipt, the tolerance remains closed. If the original is lost to the final mark, the relevance is confirmed by a separate operator procedure. The described path is qualified for a logical archive in the new database.

[Real Registry Recovery Scenario in Docker](../../conformance/dispatchregistryrestore/check.py)
