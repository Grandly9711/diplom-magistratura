# Checking terminal records in PostgreSQL

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The factory supplies the contract suite with a real PostgreSQL connection. The reader reconstructs the terminal record and witness information from a coherent snapshot.

**How to interpret the result**

Compare exact fields and versions with the expected record. A read failure yields no partial result for CI.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [reader.go · New](../../internal/adapters/postgresql/finalizationreader/reader.go#L34)

Check or fixture · [run.py · main](run.py#L59)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/finalizationpg/run.py --help
```

<a id="record"></a>

<a id="реальная-postgresql-factory-для-read-conformance"></a>

## The real PostgreSQL factory to read conformance

**TESTED prototype, 17.10.2026:** Go 1.27.1, PostgreSQL 18.6, pgx v5.11.0. Run4: unchanged `finalizationstore.Run`, **10 groups / 57 PASS events** with `-race`, no SKIP; container removed. Parents and sub-cases are included in 57, not 57 independent invariants. Two live profile mutants give the expected `PRA02`; four units mutants are detected. There is no independent reviewer yet.

This is a separate Go module with `replace pipeline-tool => ../..`: the root module retains the standard library without the pgx dependency. Normal root `go test ./...` does not run this directory. [pgx stdlib](https://pkg.go.dev/github.com/jackc/pgx/v5@v5.11.0/stdlib) is used through a true connector; there is no wrapper in the runtime reader that resolves WorkerID instead of the database.

```sh
python3 -I -B conformance/finalizationpg/run.py --output /tmp/aprime-fz-new
python3 -I -B conformance/finalizationpg/run.py --variant without_read_only --output /tmp/aprime-fz-rw-new
python3 -I -B conformance/finalizationpg/run.py --variant repeatable_read --output /tmp/aprime-fz-rr-new
python3 -I -B conformance/finalizationpg/review.py --output /tmp/aprime-fz-unit-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-PG-READER
```

You need Python 3, Go with race/cgo, Docker and the already installed pinned image `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`. Runner does not download the image or accept the user's endpoint. Output should be missing. The `go test -c -race` binary is assembled on a host and copied into its own container without a network, ports or host mounts. The ABI host libc should fit the image. A launch error does not count as a passed test.

In the empty template DB, the former authority.sql, projection.sql and local schema.sql are loaded sequentially. The latter shares persisted journal ordinal and the original EffectVersion: damage hook saves permutation, does not fix counter, and does not change a separate Attempts projection. Wire format v1 is the same. Historical production SQL/002/003/K24 is not loaded or changed.

Factory clones a new database for each case, creates a real LOGIN on worker, registers OID and grants by the operator. Defaults LOGIN is intentionally incorrect: read-write + SERIALIZABLE. Only an explicit adapter profile allows you to read. The pgx pool uses Unix socket inside the container, local trust. TLS, passwords and remote authentication are not tested. Disposable token is verified to DDL.

Operator hooks are the only place fixture writes and inject errors. Suite transport error is entered once at the driver BeginTx level, not by substituting query, results or SQL authorization. It's not a network fault test. Claims/lease/Operation/gate/journal is changed by SQL recordings; the new worker reads through another real LOGIN. For the same worker, the same LOGIN remains.

`Inspect` reads all the lines of all 15 tables regardless of runtime API, including lease expiry, scope grants and proof/check metadata. Before each allowed hook and inspection, the full raw inventory is compared with the previous baseline: runtime writes, added and deleted lines are not hidden. Private Plan and Effect are taken from typed setup anchors **afterward** accurate comparison of raw Plan content and scalar Attempts projection; journal returns from raw rows without Replay. Unrepresentable/unexpected data is an error, not missed.

Checked reopen pending/recorded, expiry without renewal, change holder/epoch, fake full key under an alien LOGIN, closed/cancelled/superseded work, exact scoped keys, fault/cancellation, full journal, its spoilage, detached snapshots, 12 concurrent reads and several Attempts. Snapshot race with atomic fixture completion is separately verified in [SQL projection](../readprojection/README.en.md); there is no simultaneous production writer in this factory.

Unit self-review: Bypassing metadata validation, ignoring COMMIT error, last cancellation and cardinality should break specific assertions. `runner_review.py` separately checks the classification of these stored transcripts: wrong SQLSTATE, panic/race/setup/timeout/SKIP/missing test is not considered mutant kill. This transcripts check is not a new SQL run.

No production schema/writer, C5/release, crypto, registration lifecycle or runtime composition root. The UUID-native profile doesn’t promise compatibility with all of the old AttemptStore’s opaque fixtures. JSONB does not store signed bytes. Run1 is deflected to Docker due to an unavailable module inventory; run2/first negative outputs due to an incorrect runner counter. They're kept separately.

[Report, self-review and boundaries](../../handoff/ARCHIVE.en.md#handoff-implementation-go-pg-reader-2026-10-17.md).
