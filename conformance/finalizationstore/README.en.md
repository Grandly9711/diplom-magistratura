# Finalization read contract

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

One scenario suite reads saved finalizations through the application port. Different factories run the memory model and PostgreSQL against the same expectations.

**How to interpret the result**

Checks cover the proof binding and consistency of the snapshot with its receipt. Reading grants no authority to mutate the resource.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [finalization_queries.go · NewWitnessFinalizationQueryService](../../internal/aprime/application/finalization_queries.go#L25)

Check or fixture · [suite.go · Run](suite.go#L20)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/finalizationstore
```

<a id="record"></a>

<a id="чтение-сохранённого-результата-witness-финализации"></a>

## Reading the saved result Witness - finalization

**AS-IS:** reusable `Run(t, Factory)` for `application.WitnessFinalizationReader`. Connected mutex model in `model_test.go` and separate [PostgreSQL factory](../finalizationpg/README.en.md): 10 groups / 57 PASS events via real pgx LOGIN with `-race`. The package does not add writer, runtime wiring, cryptography, cluster registration or C5 retention release.

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/finalizationstore
```

Packet importing does not run checks or create data. Each adapter test must explicitly invoke `Run(t, realFactory)`. Factory creates isolated entries and cleanups via `testing.T`, receives exact log inputs and links to the original proof/check. Synthetic links are not verified signatures: a real factory must install all necessary backing records with its setup access.

`OpenReader(ctx, workerID)` is the authority of the fixture test operator to open a client for the desired account; it is not runtime authentication on the WorkerID string. When checking a real adapter, you need its real credentials. The wrapper, which itself checks the WorkerID instead of the adapter, does not check the database authorization. The old client does not get the authority of the new worker from handing over its full key.

`Inspect` independently returns all fixture-owned strings, including unexpectedly created, raw projection, ordered journal, completion record and original lease expiry. It doesn’t call runtime read, replay, or repair history. This test sees renewal even in lease, which is still alive. All eight hooks are mandatory; failing to provide them means setup error, not SKIP. `SetJournal` only changes the raw journal; projection is saved to check for discrepancies.

| Group | Verified conduct |
|---|---|
| ReopenOutcomes | Pending or completed seed, success/absence, Verifying/Reconciling; read error, new client, and missing AttemptID retain accurate context |
| CurrentClaim | Expiry does not close the read or renew; the previous epoch is rejected, the new current holder reads the previous record with the original actor. |
| ClosedWork | Cancelled /Superseded and Closed/Quiescing/Suspended gate don't hide the story; the current Operation version doesn't replace the historic CAS |
| ExactAuthority | Full store/scope/work/current key and registered parent; client principal differs from WorkerID argument |
| ReadErrors | Port error, Canceled and DeadlineExceeded give zero raw/query results; query calls the port once |
| Cancellation | Canceled context does not open read; query refuses to call port; next fresh read works |
| AuthoritativeJournal | Truncation/order error fails; coherent replacement is either rejected or returned entirely after replay, without stale projection. |
| DetachedSnapshots | Editing the returned raw journal does not change the backing data; the record/context value fields are also saved. |
| ConcurrentReads | 12 parallel calls of one query/client get accurate results and independent journals |
| MultipleAttempts | Previous Cancelled /FailedNoEffect and second pending/success/absence; both ID and missing ID retain full prefix and original counters |

All successful readings and rejections are compared to an independent state. Checks on raw port are needed separately: the application service is able to hide an adapter error, for example, populated snapshot along with an error or someone else's record for missing ID.

**TESTED after self-review:** 10 groups, 57 PASS events with parent subtests, 17/17 detected overlay variants of the model. This is a 10 scripting group, not a 57 independent invariants. [Corrections and ongoing verification](../../handoff/ARCHIVE.en.md#recheck-implementation-finalization-self-2026-10-17.md) contains commands, evidence, and output boundaries. The original 9 bands didn't notice the loss of entire previous Attempts: mutant took place in 50 PASS events. This is a validated and fixed FQR-02 space, not a defect in the PostgreSQL adapter.

`NotRecorded` semantics do not allow retry. Pending/completed states have established seeds as possible observations after unknown completion. There is no finalization writer call, COMMIT fault injection or crash durability check. The counter sees application → port call, not internal SQL/network calls.

Synthetic principals and LeaseLive/LeaseExpiresAt models verify scripts, non-credits, server clocks or real lease policy. Mutex and parallel reads do not prove transaction isolation PostgreSQL. Consistently forged valid journal requires external authenticity/integrity controls. FZ-01... 20, general production diagram, lock/FK map and real consistent reading remain TARGET.

A separate [PostgreSQL snapshot sample](postgresql/README.en.md) is tested on the toy circuit PG 18.6: 3 expected semantic RED and 7 GREEN. It investigates common snapshot and freshness, does not connect the SQL factory to this Run, and does not implement a read adapter.

[SQL scoped authority](postgresql/AUTHORITY.en.md) was tested separately: 21 GREEN and 26/26 mutants on raw metadata. A follow-up to this Go driver is described below.

[Go read codec](../../internal/adapters/postgresql/finalizationcodec/README.en.md) is tested separately: 16 documents via PostgreSQL JSONB and 14/14 mutants. It restores private Plan /Effect and exact journal, but is not yet connected to scoped relational API or this Run. This is the next step to a real read adapter.

[SQL projection](../readprojection/README.en.md) now separately assembles codec v1 from scoped records: run3 – 7 GREEN groups, 14/14 mutants and real LOGIN. Go codec/query checks the received files. The next [Go DB reader](../../internal/adapters/postgresql/finalizationreader/README.en.md) already connects the unchanged Run to the PostgreSQL via a separate driver module; full FZ/C5 is not accepted.
