# PostgreSQL adapter for the first entry

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The Go adapter sends the first attempt proposal to PostgreSQL through database/sql. The fixture checks its result under a dedicated write role.

**How to interpret the result**

Compare the receipt with committed state. Permission to propose the first attempt grants no permission to repeat the external action.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [writer.go · New](../../internal/adapters/postgresql/initialwriter/writer.go#L39)

Check or fixture · [run.py · main](run.py#L60)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/initialpg/run.py --help
```

<a id="record"></a>

<a id="go--postgresql-первая-попытка"></a>

## Go → PostgreSQL: The First Attempt

**TESTED prototype, 17.10.2026, base 974b198.** The narrow adapter [`initialwriter`](../../internal/adapters/postgresql/initialwriter/writer.go) calls experimental `write_api.commit_initial_attempt` from the previous SQL slice. It only records the first Proposed empty Effect. Full `application.AttemptStore`, retry/Advance and production wiring remain TARGET.

The adapter uses standard `database/sql`; root go.mod has not changed. This standalone Go module anchors the previous pgx **v5.11.0**. Tested on Go **1.27.1**, PostgreSQL **18.6**, with `-race`.

<a id="контракт-вызова"></a>

### Contract of call

Composition root transmits the pool with these powers LOGIN and the fixed StoreIdentity in `initialwriter.New`. Lifecycle pool stays with the caller. `CommitInitialAttempt(ctx, gate, AttemptCommit)` accepts scoped key, CAS and AttemptID, without replacement aggregate/Plan/Input. Gate adds a physical parent who is not in AttemptCommit; membership checks SQL.

Each call opens its own READ COMMITTED transaction. Before data queries are explicitly executed `SET TRANSACTION READ WRITE`, then fixed `synchronous_commit=on`, `lock_timeout=3s`, `idle_in_transaction_session_timeout=10s`. One parameterized SELECT calls a writer; nil is only possible after a successful COMMIT and cancellation check. SQL builds itself Proposed /counter/genesis. This is metadata commit, not Kubernetes I/O. resolution

The explicit READ WRITE is mandatory: pgx at `ReadOnly:false` leaves access mode on LOGIN default. The original read-only LOGIN adapter received PWC01 in all 13 live cases. **GIW-01 (P3) reproduced and corrected**; this rejected run is saved, removing the fix again gives the expected failure.

Within the prototype, canonical lowercase UUID without aliases, positive PostgreSQL integer store versions, current epoch and ExpectedEffectVersion = 0 are accepted. SQL separately checks actual LOGIN/OID, write ACL, lease, CAS and retained context. WorkerID is not credential.

Any error saves the original cause. SQLSTATE is available via driver's `SQLState() string`; universal mapping in full AttemptStore error is not here. Any COMMIT error, including the known deferred refusal, receives `initialwriter.ErrUnconfirmed` as well. Cancellation after COMMIT is confirmed also returns ErrUnconfirmed. Before COMMIT, errors result in rollback; the connection is released. No automatic retry. database/sql can repeat acquisition/begin before a business call; within the transaction write is not called again.

<a id="наблюдаемые-проверки"></a>

### Observable audits

Final **run7: 13 live cases / 14 test receipts**, without SKIP. Runtime writer works through real pgx LOGINs; a separate existing Go reader restores the condition and compares it to typed `application.ProposeAttempt` built before SQL.

| Verification | Result |
|---|---|
| Create, SSA Update, closed gate | Exact Proposed + Effect v1 + genesis; closed does not issue a dispatch |
| Raw footprint | All 16 tables; one target counter, one Attempt /genesis, neighboring Effect and retained context/ACL are unchanged |
| Actual LOGIN/ACL, stale CAS, expired lease | PWC02/PWC03, no records. |
| Journal trigger failure | PIF01 and Attempt /counter are not saved |
| Successful replay | New clear challenge gets PWC03, story doesn't change |
| Driver fault to COMMIT | Actual ROLLBACK, ErrUnconfirmed, fresh read sees empty Effect |
| Driver fault after actual COMMIT | ErrUnconfirmed, fresh read sees Proposed; explicit repeat denied |
| Cancellation after COMMIT | ErrUnconfirmed + context.Canceled, recording restored |
| Deferred commit failure | PIA04 + ErrUnconfirmed, records rolled back |
| Profile/pool lifecycle | Before writing: on/READ COMMITTED/READ WRITE/3s/10s; after calling pool with only connection suitable, LOGIN defaults restored |

**Runs8–10: 3/3 live negative controls** via temporary Go overlays: removing explicit READ WRITE and shutting down synchronous_commit gives PWC01; ignoring COMMIT error mistakenly returns nil that catches AfterCommitError. **1/1 unit control** removes deferred rollback: scripted driver detects unexempt transaction. This is not SQL/authentication evidence.

Root suite contains **22 writer test receipts** (4 top-level + subtests). The Build/vet/gofmt/race, nested driver vet and eight previous packet auditors are **13/13**. Root: 18 test packages, one former optional legacy Groovy SKIP; packages without tests are not considered validated. Live cases SKIP are not available.

```sh
python3 -I -B conformance/initialpg/run.py --output /tmp/aprime-initial-go-new
python3 -I -B conformance/initialpg/run.py --variant inherit_read_only --output /tmp/aprime-initial-go-negative-new
python3 -I -B conformance/initialpg/review.py --output /tmp/aprime-initial-go-review-new
python3 -I -B conformance/initialpg/verify.py --output /tmp/aprime-initial-go-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-INITIAL-WRITER
```

Other runner options are `without_sync_profile`, `ignore_commit_error`. You need a new output, Go/Docker and the already installed pinned PostgreSQL image. Runner does not accept someone else's database, does not download image, does not publish ports, does not mount host paths. All of its containers have been removed from volumes; host suspension has not been detected.

The error after COMMIT is **Driver fault injection after real COMMIT**, not TCP. Network loss, WAL/disk crash, HA/restore, TLS/password, production connection/timeout policy are not tested. 3s /10s – Prototype settings composition root is required to set a deadline, these settings do not limit any COMMIT wait. The trusted adapter retains the profile, but SQL deferred trigger does not separately protect against a caller that changes constraints/settings. Private records creates operator fixture; immutable acceptance/enrollment has not yet been implemented. Signatures, Guard, C5/dispatch, processes and Argo are not added.

The author's review of Implementation is complete; there is no independent acceptance of Reviewer. [Report.](../../handoff/ARCHIVE.en.md#handoff-implementation-go-initial-writer-2026-10-17.md).
