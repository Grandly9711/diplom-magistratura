# Building a SQL read projection

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

One query obtains a document from a consistent PostgreSQL snapshot. The Go decoder reconstructs the target, plan and attempt from this representation.

**How to interpret the result**

Reader access depends on its login and scope. A successful read cannot renew the work lease.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [projection.sql · read_api.load_finalization_document](../finalizationstore/postgresql/projection.sql#L78)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/finalizationstore/postgresql/projection.py --help
```

<a id="record"></a>

<a id="sql-projection--существующий-go-codecquery"></a>

## SQL projection: Existing Go codec/query

**TESTED prototype**, base 7b43290, PostgreSQL 18.6. Current run3: **7 GREEN groups, 1 expected RED, 14/14 mutants**, 232 SQL calls, 57 Go checker calls. This is a separate conformance-slice without production migration and Go DB driver.

```sh
python3 -I -B conformance/finalizationstore/postgresql/projection.py --output /tmp/aprime-projection-new
python3 -I -B scripts/check-historical-evidence.py --original-audit SQL-PROJECTION
```

You need Python 3, Go, Docker and the already installed pinned image of the former test environment. New output is mandatory. Runner does not accept endpoint, does not download the image, creates its container without a network of /ports/host mounts and removes it from volumes. First, it downloads unchanged authority.sql, then separate projection.sql. Historical production schemas/runners is not loaded or changed.

<a id="данные-и-read-path"></a>

### Data and read path

The `read_api.load_finalization_document` function calls the previous authority API: original `SESSION_USER` → LOGIN OID → worker → scoped grant → full key/current claim. Profile — primary, read-only READ COMMITTED. Nested STABLE functions use a common snapshot direct caller SELECT. Expiry/closed work does not close the historical reading; the reading itself is not renew/claim and does not issue a permit.

SQL then collects the received `aprime.witness-finalization-read/v1` from individual records. Effect/Attempt versions, state, number, dispatch, original completion actor/CAS/time — scalar columns. Accepted Intent, immutable Plan content, original journal Input and Basis metadata are retained as separate JSONB subdocuments. The complete ordered journal of all Attempts and the separate projection are verified by Go Replay. SQL does not remove one from the other and does not fix damage.

Proof/check metadata live in two additional tables with composite FK. Read returns their **independent** verification refs/digests; the discrepancy doesn't hide. Command gate/scope/identity can be resolved over a composite work chain. A real writer should provide an immutable membership/content; there is no such writer/append-only protocol. `projection_*` tables are not Witness signature verification.

`fixture/` is the local Go tool of test environment. It builds the expected snapshots through domain proposals, exports seeds and checks SQL output with existing codec + QueryService. UUIDs are born in fixture immediately; opaque application IDs are not remap. RG-02 hashes is fixture registration, not enrollment. UID and resourceVersion remain opaque strings, intent revision, and CAS reach MaxInt64. Commit time - PostgreSQL -compatible microseconds; nanos are not promised.

SQL credentials are only available for psql sessions. The Go tool receives the file after SQL read, does not connect to the database, and does not authenticate the LOGIN in the wrapper. Snapshot is compared to an independently built domain proposal. Raw inventory of all 15 tables separately fixes the immutability of rows and raw lease expiry.

<a id="принятые-сценарии"></a>

### Accepted scenarios

| Group | Checked out. |
|---|---|
| documents | pending, successful, Update after FailedNoEffect, closed/superseded/retired + absence, empty Effect, other domain; by current and missing ID - 12 views |
| authority | LOGIN/domain/scope, the infidels store/canonicalization/parent/epoch; RW/RR; direct SELECT and SET ROLE owner |
| intent_damage | Adopted Intent is query refusal; read does not fix it. |
| digest_damage | Checked digest is not a substitute for proof digest. |
| proof_damage | A separate verified verification is not a substitute for command verification |
| claim_replaced | old key/forged new holder is refused; new real holder reads original actor epoch 7 at current epoch 8 |
| completion_race | server barrier after context, atomic fixture completion full before and fresh after |

The two domains coincide with local work IDs and WorkerID, grants are different. All lease expired in 2000; the closed case simultaneously has superseded Operation, suspended gate and retired registration. This is a test of combination, not all possible combinations of lifecycle states. Missing ID retains the entire Effect journal.

Mutants remove authority/full ordering/scoped journal, replace kind, actor, flags, canonicalization and original CAS, or repair mismatched Intent/check metadata. The VOLATILE variant in the confirmed race returns the Effect v4 along with the journal length 5, successful projection and completion. Go fails, and the original STABLE read returns the agreed before; the next read is after.

Run3 reads pg_proc: exact prosrc hash, volatility, owner, SECURITY DEFINER, search_path and EXECUTE ACL match the desired API/variant. SP-01 in runner corrected: checker crash/IO failure is not considered semantic mutant kill. SQL/setup/timeout errors also interrupt the reception. Reviewer checks the saved run without Docker; new output requires its own transcript/source checks.

<a id="граница"></a>

### The border

There is no Go database/sql adapter or factory to `conformance/finalizationstore.Run`. No runtime enrollment, K22/K23 write protocol, C5/release, append-only writer, crypto, actual nonce/key/trust verification, Controller /Executor/Witness/Argo. Private writer records here creates privileged fixture, not the NeGNU SHUE module. The SQL defaults/nullability is not the final production scheme. TLS and authentication transport not tested: container transport - local trust. The UUID-native SQL profile is not yet compatible with all opaque refs of older suites. JSONB does not save original signed bytes or lost to read duplicate keys.

The sequel is implemented in a separate [read adapter / PostgreSQL factory](../finalizationpg/README.en.md): fresh read-only READ COMMITTED transaction, pgx, modified reusable Run – 10 groups / 57 PASS events with `-race`. This is a separate reading process, without a writer. Complete FZ/RSM/C5 s from these seven groups are not followed.

[Report and self-review](../../handoff/ARCHIVE.en.md#handoff-implementation-sql-projection-2026-10-17.md).
