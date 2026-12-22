# PostgreSQL finalization reader

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../../../README.en.md) · [Module directory](../../../../docs/wiki/modules.en.md)

The composition root gives the reader a connection pool and expected store identity. One query reads the complete work document and passes it to the decoder.

**How to interpret the result**

Check the login scope and actual database identity. A successful read cannot finalize the attempt.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [reader.go · New](reader.go#L34)

Check or fixture · [reader_test.go · TestReadTransactionAndDetachedMetadata](reader_test.go#L139)

[Definitions](../../../../docs/wiki/entities.en.md#witness) · [Algorithm](../../../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./internal/adapters/postgresql/finalizationreader
```

<a id="record"></a>

<a id="чтение-witness-финализации-через-databasesql"></a>

## Reading Witness - finalization via database/sql

**AS-IS:** `Reader` only implements `application.WitnessFinalizationReader`. **TESTED prototype:** unchanged `conformance/finalizationstore.Run` passed through pgx and real PostgreSQL LOGIN: 10 bands, 57 PASS events with `-race`. The factory and the driver module are [finalizationpg](../../../../conformance/finalizationpg/README.en.md).

`New(db, expectedStore)` does not make I/O. Composition root owns pool, credentials, primary endpoint, TLS and closing. The port does not accept the caller's connection or transaction. This UUID-native SQL profile requires a lowercase canonical UUID and a positive PostgreSQL integer store version. Opaque refs of old fixtures are not translated into UUID and do not receive aliases.

Each `LoadWitnessFinalization` starts a fresh read-only READ COMMITTED transaction, executes one parameterized SELECT from `read_api.load_finalization_document`, verifies the uniqueness of the result, decodes the document, and applies the existing `WitnessFinalizationQueryService` to the materialized value. There is no second SQL reading to check. Only after a successful COMMIT returns the detached snapshot. The observed error, including Scan/Rows/Decode/context /COMMIT, returns zero snapshot.

There is no retry cycle in the adapter. `database/sql` can repeat obtaining a bad connection to business SELECT. Errors `driver.ErrBadConn` on the intra-transaction query and COMMIT are separately verified: there is no useful result and no repeat business SELECT. Injected COMMIT failure is a scripted driver test; the loss of TCP response to COMMIT is not reproduced by this.

SQL independently authorizes the original LOGIN OID, scoped grant and full current claim/key. Read allows expired lease and closed gate, does not renew lease, does not give permission to send. This /nonce/trust signature is not verified: only metadata validated signatures are returned.

There is no external dependence in the root Go module; a specific pgx driver is fixed only in a separate conformance module. This is the first read adapter for a separate experimental SQL projection. Production bootstrap/migrations, writer, `AttemptStore`, gate adapter, Controller /Executor/Witness and Argo CD remain TARGET. Full FZ/C5- acceptance is not declared.
