# PostgreSQL read consistency

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../../README.en.md) · [Module directory](../../../docs/wiki/modules.en.md)

This reduced experiment separates reader and writer transactions and checks which combinations of versions are visible at the chosen isolation level.

**How to interpret the result**

Record the expected discrepancy in the weakened control and the successful coherent read. The Go adapter has a separate conformance stand.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [authority.sql · read_api.inspect_effect](authority.sql#L160)

Check or fixture · [authority.py · main](authority.py#L463)

[Definitions](../../../docs/wiki/entities.en.md#witness) · [Algorithm](../../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/finalizationstore/postgresql/snapshot.py --help
```

<a id="record"></a>

<a id="проба-snapshot-postgresql-перед-реализацией-read-адаптера"></a>

## snapshot PostgreSQL pre-read adapter

**TESTED:** PostgreSQL 18.6, 3 expected semantic RED weakened profiles and 7 GREEN. This is a toy MVCC experiment, not a SQL factory for the Go Run and not a new production scheme. The entire RSM/FZ matrix was not launched.

```sh
python3 -I -B conformance/finalizationstore/postgresql/snapshot.py --output /tmp/aprime-read-snapshot-new
python3 -I -B scripts/check-historical-evidence.py --original-audit READ-SNAPSHOT
```

You need Python 3, Docker and the already downloaded pinned image from `conformance/operationstore/postgresql/check.py`. Runner requires a new output, does not accept DB/container endpoint, does not download the image. Creates its own container without a network, published ports and host mounts; removes only it and volumes. Stand/psql transport is reused without edits, historical diagrams are not loaded.

The Fixture writer changes the `projection revision | history count | completion revision` triple from `1|1|0` to `2|2|2`. These are toy rows, not real Effect counters. Two runtime LOGIN s have SELECT or fixture write grants. Connections inside the container use trust: TLS/password and scoped authentication are not verified.

| Profile | Observed. | Verdict |
|---|---|---|
| Two statements READ COMMITTED | `1\|2\|2` after commit between readings | RED: hybrid |
| One VOLATILE call to the READ COMMITTED | `1\|2\|2` after server barrier | RED: hybrid |
| Old REPEATABLE READ snapshot after claim | `old-worker\|7`, primary already `new-worker\|8` | RED: stale claim |
| New REPEATABLE READ, two statement | `1\|1\|0`; fresh read `2\|2\|2` | GREEN |
| New REPEATABLE READ, VOLATILE helper | `1\|1\|0`; fresh read `2\|2\|2` | GREEN |
| READ COMMITTED, STABLE helper | `1\|1\|0`; fresh read `2\|2\|2` | GREEN |
| READ COMMITTED, one flat statement | `1\|1\|0`; fresh read `2\|2\|2` | GREEN |
| REPEATABLE READ reopened after claim | `new-worker\|8` | GREEN |
| READ COMMITTED statement after claim | `new-worker\|8` | GREEN |
| Reader is trying UPDATE | 42501; fixture unchanged | GREEN |

Advisory lock is the operator's barrier after the first part of read. pg_blocking_pids confirms the wait on the server before the writer commit. Poll sleep awaits this confirmation and does not set the order. The STABLE helper slowdown is intentionally testable; it is not a sample production function or gate lock. Read can linearize to concurrent commit and become out of date; it does not allow write/dispatch.

RED is named OracleFailure after the successful SQL, not setup/timeout/SQL error. All seven positive controls s are required to pass. Auditor checks the fixed run1: 125 SQL calls, the only expected 42501, four barriers, three input SHA and snapshots, Docker lifecycle/cleanup. It does not run Docker; another output requires a separate reconciliation of its transcript, without overwriting run1.

[Report.](../../../handoff/ARCHIVE.en.md#handoff-implementation-read-snapshot-2026-10-17.md) describes the boundaries. Go driver/adapter, scoped FK/locks, proof/check, lease/clock and C5 are still TARGET. The behavior of the entire NeGNU SHUE circuit from toy snapshot does not follow.

[scoped read authority](AUTHORITY.en.md) is a separate executable raw SQL prototype with real LOGIN/OID grants and composite FK. Run3: 21 GREEN, 26/26 mutants; this is not yet a SQL factory to Go Run and not a full authoritative store.

The next separate [Go codec experiment](../../../handoff/ARCHIVE.en.md#handoff-implementation-materialization-2026-10-17.md): 16 Typed documents were passed JSONB domain materialization, 14/14 mutants. The `materialization.py` script runs it on the same disposable image. Documents are stored in their entirety as privileged fixtures; joins from scoped rows and Go DB reader to reusable Run are not yet available.

[scoped SQL projection](../../readprojection/README.en.md): projection.sql and projection.py collect the same v1 from separate records. Run3: 7 GREEN groups, 1 expected RED, 14/14 mutants; actual LOGIN, 22 server API receipts, Go codec/query. The experiment itself is not yet Go database/sql adapter or factory to reusable Run. Later, a separate [Go reader / PostgreSQL factory](../../finalizationpg/README.en.md) was implemented: 10 groups / 57 PASS events via pgx and real LOGIN with `-race`.
