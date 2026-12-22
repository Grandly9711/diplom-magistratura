# Authority to write an attempt

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The function locks the composite-key context and checks login grants, the current lease and active operation. A subsequent write requires that confirmed context.

**How to interpret the result**

Compare an expired-lease refusal with an active-lease control. Record the work identity in both cases.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [kernel.sql · write_api.require_scope](kernel.sql#L23)

Check or fixture · [run.py · main](run.py#L344)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/writecontext/run.py --help
```

<a id="record"></a>

<a id="write-контекст-перед-реализацией-attemptstore"></a>

## Write Context Before Implementing AttemptStore

**TESTED prototype**, 17.10.2026, base b03768b, PostgreSQL 18.6. Run5: **32 GREEN, 23/23 mutants, 1 expected RED**, 1226 SQL calls, 18 confirmed server barriers, 112 function receipts, cleanup true. Author's Verification; there is no independent acceptance of Reviewer.

This is the next prep section after the read adapter. `write_api.lock_attempt_context` checks the composite work key, individual write grants, current claim/lease, Active Operation, active registration and Operation /Effect CAS under locks. It is **Doesn't write Attempt** and does not implement `AttemptStore.CommitAttempt`, Replay, retry eligibility, Guard or dispatch.

```sh
python3 -I -B conformance/writecontext/run.py --output /tmp/aprime-write-context-new
python3 -I -B conformance/writecontext/review.py --output /tmp/aprime-write-oracle-new
python3 -I -B scripts/check-historical-evidence.py --original-audit WRITE-CONTEXT
```

You need Python 3, Docker and the already installed pinned PostgreSQL image of the former test environment. Runner does not download an image, does not accept someone else’s endpoint, creates only its own container without a network, ports and host mounts. New output is mandatory. The old package uses unchanged authority.sql, operator fixtures and transport; production SQL, core Go and received read-slices are not changed.

<a id="права-транзакция-и-блокировки"></a>

### Rights, Transaction and Blocking

`write_context_caller` gives EXECUTE only the public checkpoint function. `read_security.write_scope_grants` is a separate operator-managed ACL: an existing read grant is not automatically converted into one. In fixture, the operator explicitly issues grants and creates real LOGIN/OID mappings. Different LOGIN s with the same WorkerID remain different principals. `SET ROLE` does not change SESSION_USER. Direct DML/SELECT private tables and call private helper runtime are prohibited.

The call requires primary, READ COMMITTED READ WRITE, synchronous_commit =on. SECURITY DEFINER features are fixed search_path and full relationship names. The external key is checked before locks are captured, then exclusive row locks are taken:

```
gate → coordination claim → Operation → Effect
```

After waiting, immutable membership and write authority are allowed again; no replacement of the other gate is done. Lease is verified by **after all the locks** by `clock_timestamp()`. The deadline may expire while the request is waiting for the line. The start time of the /statement transaction and timestamp to locks is not sufficient for this verification. Time differences are described in [PostgreSQL datetime](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-CURRENT), row lock retention is described in [explicit locking](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS).

VOLATILE entry point makes fresh internal reads; private STABLE authorization helper gets snapshot of each calling statement. This is a deliberately different profile than the overall STABLE snapshot read API. The base is [function volatility](https://www.postgresql.org/docs/18/xfunc-volatility.html), the result was tested with revocation/claim/CAS/retire/parent damage.

| SQLSTATE | Meaning. |
|---|---|
| PWC01 | Current transaction profile is not appropriate |
| PWC02 | Incomplete/foreign key or authority, including NULL CAS |
| PWC03 | Holder/epoch/lease, lifecycle or CAS do not allow checkpoint |
| 55P03 | Configured lock_timeout worked; finished context not returned |

Locks are saved until the end of the caller transaction. The runner has lock_timeout 3s installed; a separate script uses 100ms and checks for recovery after failure. This is a check configured timeout, **not** forbids the user to change the settings. The future adapter/LOGIN policy should specify bounded waits and idle transaction timeout. A caller that is suspended after a successful call can still hold the gate.

<a id="что-доказывают-сценарии"></a>

### What the scripts prove

Separate nowait probes check the retention of all four rows to COMMIT/ROLLBACK. Three wait/probe scenarios check each neighboring pair in locks order. Lease expires when waiting at each level; server barrier is confirmed before expiry, then server clock confirms expiry before release. Mutants with early timestamp accept this overdue claim, the current option refuses.

Races after the initial test change claim, CAS, retirement, write ACL or placement parent. The latter is privileged damage injection, not runtime API placement reassignment. A repressed key/foreign parent does not receive a context. The NULL Operation /Effect CAS is tested separately: the SQL UNKNOWN does not bypass the comparison. The adjacent scope of the other gate works without waiting, the closed gate is saved in context as closed - checkpoint does not invent Open /dispatch authority.

Full raw inventory of all 14 tables is read by a separate operator session, without runtime filters/Replay/repair. Allowable fixture changes are captured before unlocking the pending request. Semantic mutant kill requires a specific OracleFailure; alien SQLSTATE/schema/permission/timeout/disconnect requires a setup error. Offline oracle review checks this on 8 injected outcome pairs, without a new database.

<a id="граница-перед-реальным-writer"></a>

### Frontiers of a Real Writer

Returned JSON - ephemeral context **in this transaction**, not durable receipt, ability or permission to use it later. Lease and authority can become out of date immediately; a caller can roll back a transaction or change a profile. The scenario after checkpoint changes synchronous_commit =off and successfully completes the empty transaction. There is no promise of failure in this COMMIT and there is no new SG-01 fix. A future writer must integrate checks with his or her actual writing point.

There is no actual enrollment, complete schema/append-only protocol, matching all writers/lifecycle APIs, Attempt FSM/retry/journal consistency, accepted Intent or Plan-content validation, AttemptID uniqueness, cryptography, C5/release, TLS/password auth, HA or crash durability. Older fixtures authorities have a synthetic history and are not issued as valid domain replay seeds. The first Go write adapter and the modified AttemptStore conformance remain TARGET. The UUID profile is still incompatible with the opaque fixtures without a separate solution.

[Report and self-review](../../handoff/ARCHIVE.en.md#handoff-implementation-write-context-2026-10-17.md).
