# Scoped read authority: SQL prototype

<details>
<summary>In other languages</summary>

[Русский](AUTHORITY.md) · **English** · [简体中文](AUTHORITY.zh-CN.md)

</details>

<a id="scoped-read-authority-sql-прототип"></a>

**TESTED on PostgreSQL 18.6:** raw JSON API `read_api.inspect_effect`, **run3: 21 GREEN, 26/26 mutants, one pre-RED**. It is a separate executable prototype in conformance, without the Go adapter and production migration.

```sh
python3 -I -B conformance/finalizationstore/postgresql/authority.py --output /tmp/aprime-scoped-read-new
python3 -I -B scripts/check-historical-evidence.py --original-audit SCOPED-READ-AUTHORITY
```

Python 3, Docker and pinned image from check.py must be set in advance. Output is a new catalog. Runner does not accept external endpoint, does not download the image, creates only its container without a network of /ports/host mounts and removes it from volumes. Historical schemas/runners s do not change or load.

Owner – NOLOGIN, runtime has EXECUTE without core/security DML/SELECT. SECURITY DEFINER checks the original `SESSION_USER` → LOGIN OID → worker, **separate** domain/placement/scope grant and current holder/epoch. CURRENT_USER inside the definer is the owner of the function. Two LOGIN s with the same WorkerID and different grants were tested, as well as a regular DROP/CREATE name with the new OID.

The full key includes store UUID/schema/canonicalization, domain/placement/scope, registered parent, Operation /Effect/Plan and worker/epoch. PRA03 refuses without JSON rows. Missing Effect is an error, missing AttemptID saves the entire journal. Expiry/closed gate/retired registration/superseded Operation can be read without renewal. The historical completion actor is not replaced by a new holder.

Profile API: primary, read-only READ COMMITTED, STABLE function and fully qualified relationships; incorrect profile - PRA02. Source does not contain a barrier: only the test copy slows down after context SELECT. pg_blocking_pids confirms waiting until operator commit. Normal read sees the full before, next read - after. VOLATILE mutant returns the hybrid context v1/history 2.

scope/domain/worker/key failures, multiple Attempts/missing IDs, claim replacement in both orders, direct privileges/SET ROLE/session authorization, five FK/unique restrictions and temp-table attack are tested. The latter creates a fake principal/grant and SELECT for the owner: the unqualified mutant does give someone else's JSON with a SQLSTATE 00000. The correct function returns PRA03. Documentation PostgreSQL: [definer](https://www.postgresql.org/docs/18/sql-createfunction.html), [session identity](https://www.postgresql.org/docs/18/sql-set-session-authorization.html), [snapshot volatility](https://www.postgresql.org/docs/18/xfunc-volatility.html).

Go materialization/adapter, effect.Replay/FSM, Witness proof/check, release authorization, append-only writer, live enrollment/roster, lease-write clock, C5 and attestation are not implemented. Plan /events/result is a raw privileged fixture payload; synthetic events are not valid Go Effect journal. SQL UUID codec is not associated with opaque Go references. The Trust Transport Container does not verify the TLS/password. Duplicate physical registration between domains (RSM-02b) remains an open policy. Full RSM/FZ and Go conformance Run are not declared herein as PASS.

[Handoff](../../../handoff/ARCHIVE.en.md#handoff-implementation-scoped-read-authority-2026-10-17.md), [self-review](../../../handoff/ARCHIVE.en.md#review-implementation-scoped-read-authority-self-2026-10-17.md).
