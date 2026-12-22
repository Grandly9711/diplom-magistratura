# Decoding a finalization snapshot

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../../../README.en.md) · [Module directory](../../../../docs/wiki/modules.en.md)

The decoder reads a complete store JSON document and reconstructs target, plan and attempt through their constructors. Its caller receives a coherent snapshot.

**How to interpret the result**

A missing or inconsistent precondition invalidates the document. A separate reader adapter supplies database access.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [document.go · Encode](document.go#L90)

Check or fixture · [document_test.go · TestDocumentRoundTrip](document_test.go#L173)

[Definitions](../../../../docs/wiki/entities.en.md#witness) · [Algorithm](../../../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -buildvcs=false -race -count=1 ./internal/adapters/postgresql/finalizationcodec
```

<a id="record"></a>

<a id="материализация-read-документа-v1"></a>

## Materialization of the read document v1

**AS-IS:** is pure Go codec `Encode`/`Decode`. **TESTED:** 16 fixture documents, all 13 states Attempt, 14/14 mutants, PostgreSQL 18.6 JSONB round-trip and total Go race. The SQL driver/reader factory and production writer are not available here.

`Decode` recovers `WitnessFinalizationSnapshot` from one complete document. Target passes `target.New`; Plan – `NewCreate`/`NewUpdate`, then compare the full precondition (constructor cannot hide the extra UID/binding). Effect is reproduced from the **everything** journal with exact Input/Basis/reservation and committed counters. A separate Attempts projection must match the replay. The error returns `ErrDocument` and zero snapshot, rather than a suitable prefix.

The `aprime.witness-finalization-read/v1` format contains mandatory fields:

| field | Contents |
|---|---|
| `format` | Document form version; separate from store schema/canonicalization |
| `key`, `placement`, `gate` | Full application DTO, without new permission |
| `operation` | ID/version/state/flags and independently stored Intent |
| `plan` | Identity, Intent, Kind and Full Precondition |
| `effect` | Identity, committed version, separate Attempts projection |
| `journal` | All ordered JournalEntry of all Attempts; blank list - `[]` |
| `record` | Reference WitnessFinalizationRecord or `null` |

Within DTO, **Go field names with capital letters** is retained, including the flattened fields of `effect.Binding.Identity`. All keys are required even at zero value. Unknown/repeated/re-registered keys, null scalars/arrays, non-integrated/overflow counters and trailing JSON are rejected. The Golden [v1-update-multi.json](testdata/v1-update-multi.json) captures the full wire shape: adding a field to the public DTO can't stealthily change v1.

Refs remain opaque strings: `operation/α`, UID, and `resourceVersion` do not convert to UUID or normalize. Int64 does not pass through float64. Unicode is saved without NFC; U+ FFFD, surrogate **pair** and escaped slash/backslash. NUL and invalid UTF-8 are allowed. `json.Marshal` is checked before the initial strings, otherwise it will replace the invalid UTF-8. CommittedAt - JSON is the RFC3339Nano line, not the SQL column. The experiment does not verify the alignment of nanosecond accuracy with microsecond precision PostgreSQL timestamptz; it is a separate choice for a future relational adapter.

Codec does not authenticate the source or verify accepted-context, current claim or proof/check semantics. After Decode, the caller applies the existing `WitnessFinalizationQueryService` with external pins and the original request. Tests test this pathway, including incorrect store/intent/gate/digest and actor chronology. The result is metadata, without signature verification /nonce/trust or the retry/dispatch. right, Codec performs zero DB/network calls and does not record anything.

This is **New adapter-local format**, not JSON of the former `read_api.inspect_effect`: it is not yet being built by its SQL joins. The JSONB factory stores the entire operator fixture documents in one table, rather than implementing an authoritative store. JSONB would have already slammed the re-entry keys: Decode cannot detect previously lost duplicates. Verification of the exact signed bytes/ingress to JSONB is not replaced by this format; it is not a canonical signature payload. There are no UUID aliases for the older Go fixtures.

```sh
go test -buildvcs=false -race -count=1 ./internal/adapters/postgresql/finalizationcodec
python3 -I -B conformance/finalizationstore/postgresql/materialization.py --output /tmp/aprime-codec-new
python3 -I -B scripts/check-historical-evidence.py --original-audit MATERIALIZATION
```

The latest runner requires new output and a pinned Docker image installed, creates/removes only its own container without a /ports/mounts. network By default, Go tests do without PostgreSQL; runner clearly transfers export/import fixture directories, the same Go test compares SQL output with independently built domain proposals. No variable is declared SQL PASS.

A separate [SQL projection experiment](../../../../conformance/readprojection/README.en.md) is already building this format out of scoped records and transferring it to codec/query: 7 GREEN groups, 14/14 mutants. The sequel is the real [Go DB reader](../finalizationreader/README.en.md) and the changed `conformance/finalizationstore.Run` through pgx: 10 groups / 57 PASS events. Full FZ/C5, registration and crypto are not verified.
