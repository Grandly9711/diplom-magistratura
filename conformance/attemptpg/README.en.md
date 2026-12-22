# Reading an attempt history from PostgreSQL

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The reader accepts a work identifier and replays the stored history. The query service returns the effect version and state of the selected attempt.

**How to interpret the result**

Check the journal sequence and store identity. An attempt ID lets a reader request history within the access rights of its database role.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [reader.go · New](../../internal/adapters/postgresql/attemptreader/reader.go#L36)

Check or fixture · [run.py · main](run.py#L69)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/attemptpg/run.py --help
```

<a id="record"></a>

<a id="postgresql-attemptreader-чтение-истории-без-gatekey"></a>

## Reading PostgreSQL attempt history without a GateKey

**Tested prototype**, 17 October 2026, based on **3564c7b**. The [`attemptreader` adapter](../../internal/adapters/postgresql/attemptreader/reader.go) implements the consumer-defined `application.AttemptReader` interface. After an unconfirmed write, `AttemptQueryService` can recover metadata with just the AttemptKey. The runtime composition root and the complete AttemptStore were still pending at this revision.

The root module uses the standard database/sql package. The separate Go module pins the existing pgx dependency to **5.11.0**. The author tested a race-enabled binary with **Go 1.27.1 and PostgreSQL 18.6**. Independent acceptance was not recorded.

<a id="read-contract"></a>

### Read contract

`attemptreader.New(pool, expectedStore)` performs no I/O. The composition root owns the pool, LOGIN, TLS configuration, primary endpoint, deadlines and lifecycle. `LoadAttempt(ctx,key)` opens a separate read-only READ COMMITTED transaction, runs one fixed parameterized SELECT, validates the document and commits. Any error, including cancellation or a COMMIT error, returns a zero snapshot without an adapter retry. Before the application query, database/sql may retry connection acquisition or Begin.

The SQL function `read_api.load_attempt_document` takes **11 arguments**. It locates the physical parent using the full domain, placement and scope tuple. The existing read function verifies the actual SESSION_USER OID, scoped grant, store/schema/canonicalization pins, entire key and current worker and epoch. History remains readable after lease expiry, Operation or gate closure, or registration retirement. Replacing a claim invalidates the old key. The new holder can read the saved history.

The SQL wrapper and underlying functions are declared STABLE. Parent lookup and projection therefore use the same statement snapshot. The concurrency test below exercises this path. [PostgreSQL 18 function volatility](https://www.postgresql.org/docs/18/xfunc-volatility.html)

The strict `aprime.witness-finalization-read/v1` envelope carries the actual Work, Gate and journal. Its **record field is always null**. The internal zero-UUID selector reserves no identifier and does not filter history. The selected completion is cleared even when zero is an actual AttemptID. The codec reconstructs the Effect through Replay and compares it with the projection. AttemptQueryService checks the key, Plan, intent and placement locally without a second database query. The adapter returns only Work.

This interface reads metadata. The stored `succeeded` state does not verify a signature, the content of a proof or a Deployment outcome. The function still uses the earlier finalization projection, including its internal SELECT on completion. The API does not validate the meaning of a completion record.

<a id="профиль-идентификаторов"></a>

### Identifier format

The SQL prototype uses native UUIDs. The store and every ID in AttemptKey must be canonical lowercase UUIDs. Versions must be positive PostgreSQL integers. The adapter performs no opaque-key conversion, uppercase aliasing or UUID mapping before accessing the database. The core keeps its general contract for opaque references. The restriction applies to this adapter profile.

`AttemptQueryService.ReadAttempt` selects the AttemptID from the complete, verified history without passing it to SQL. An absent opaque selector produces NotRecorded. This describes one scoped read. It cannot establish absence of an external effect or authorize another write.

<a id="проверка"></a>

### Verification

**Run 2 covered 21 live cases and produced 22 PASS receipts** in 19.464 s without skips or suspensions. Seven accepted PostgreSQL runs recorded **147 function receipts**, including exact server-side definition, owner, SECURITY DEFINER, search_path, execution ACL and volatility. The test containers and volumes were removed. The runner accepts no external endpoint, does not download an image, publish ports or mount host paths.

| Scenarios | Observation |
|---|---|
| Empty / Proposed / Update | Exact typed context and history, including a MaxInt64 revision and opaque UID/RV. |
| MultiUnknown | The cancelled predecessor and the new UNKNOWN were retained. Both Attempts were readable. |
| Succeeded | Metadata was readable without a finalization receipt. This did not yield a Verified verdict. |
| ZeroCompletion | A real zero-UUID Attempt and a malformed completion did not break the metadata read. |
| Expired / Closed / Completed / Retired | History remained readable. Lease, state and grants retained their values. |
| ReplacedClaim | The old key returned PRA03. The new holder could read the earlier history. |
| ForeignLOGIN / WrongScope / WrongPlan / MissingEffect | PRA03 and a zero result. A missing Effect did not become NotRecorded. |
| ForeignDomain | The other logical store, with identical local IDs, was readable only under its own actual LOGIN. |
| CorruptHistory | The codec rejected a projection without a genesis entry during Replay. It did not repair the history. |
| CommitError | A driver error after an actual read-only COMMIT returned a zero result. |
| PrivateTables | Direct SELECT/UPDATE and SET ROLE to the owner returned 42501. |
| AmbiguousWrite | The initial writer committed and the driver reported an error. The new read port recovered Proposed. |
| Snapshot | After a server-confirmed barrier the operator changed the parent and context. The ongoing read saw the entire old snapshot, the next read saw the new one. |

The ordinary cases checked all **16 underlying tables**, including neighboring rows. A pool with MaxOpenConns=1 remained usable after every outcome, with the original SERIALIZABLE and READ WRITE defaults restored. The snapshot case separately checked the state after the operator’s change and confirmed that a fresh read made no further changes.

**All six live controls behaved as expected.** READ WRITE and Repeatable Read returned PRA02. Ignoring the COMMIT error incorrectly yielded a usable result. Choosing the wrong parent returned PRA03 in ForeignDomain. Keeping the selected completion triggered a codec rejection in ZeroCompletion. Marking the wrapper VOLATILE returned PRA03 after the confirmed parent change. The latter controls detected rejection of an authorized read. The baseline and VOLATILE control both confirmed their server barriers with pg_blocking_pids.

The root reader suite produced **21 test receipts** across three top-level tests and their subtests. It covered Rows, Close, row counts, malformed documents and contexts, ErrBadConn, COMMIT and cancellation. Build, vet, gofmt, race, nested vet and nine existing checks passed **14 out of 14**. Nineteen root packages had tests. One pre-existing optional Groovy test was skipped. Packages without tests were excluded from the coverage count. No live database case was skipped.

**AR-01 | P3 | Fixture correction.** Run 1 reused Guard and reservation references for the second Attempt. The domain core rejected it before any database call. The rejected run was retained. Each Attempt now has its own references. The fault was in fixture construction.

```sh
python3 -I -B conformance/attemptpg/run.py --output /tmp/aprime-attempt-read-new
python3 -I -B conformance/attemptpg/run.py --variant volatile_wrapper --output /tmp/aprime-attempt-read-negative-new
python3 -I -B conformance/attemptpg/verify.py --output /tmp/aprime-attempt-read-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-ATTEMPT-READER
```

Other variants are read_write, repeatable_read, ignore_commit_error, wrong_parent and selected_completion. Use a fresh output directory, Docker, Go and the pinned PostgreSQL image already present locally. Setup or build failures, crashes, timeouts and skips do not count as detecting the injected fault.

The operator fixtures do not implement immutable acceptance or enrollment. Swapping the parent was an MVCC fault-injection test. Completion errors were injected in the driver after an actual COMMIT. TCP loss, crash/WAL/HA and TLS/password authentication were outside this experiment. The run did not add signature, Guard or C5 checks, separate processes or Argo. `conformance/attemptstore.Run/RunQueryRecovery` was **not run on SQL**. The complete write, retry and Advance paths and the common opaque-key profile remain target requirements.
