# Writing uncertainty through PostgreSQL

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The adapter passes expected versions and open-work scope to SQL. The caller receives the outcome of recording the transition for that attempt.

**How to interpret the result**

A stale version must be refused. After an ambiguous response, establish the outcome by rereading state.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [writer.go · New](../../internal/adapters/postgresql/uncertaintywriter/writer.go#L54)

Check or fixture · [run.py · main](run.py#L66)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/uncertainpg/run.py --help
```

<a id="record"></a>

<a id="go-адаптер-записи-неопределённого-исхода"></a>

## Go - Record adapter uncertain outcome

**AS-IS, prototype:** `internal/adapters/postgresql/uncertaintywriter` causes the SQL `record_dispatch_uncertainty` from **5735b4f** to be fixed. Only the first Attempt is supported: Executing/v2 at Effect /v3 → Indeterminate /v3 at Effect /v4. SQL itself outputs state and journal Input. Complete `AttemptStore`, generic Advance, Controller /Executor and production composition root are not implemented.

**TESTED:** PostgreSQL 18.6, Go1.27.1, pgx5.11.0; **21 live case / 22 PASS receipts**, **5/5 live controls + 1/1 driver cleanup control**, 26 PASS receipts new root unit suite. General **16/16**, 20 tests root packages. Review by author; independent review by Reviewer to be held.

<a id="api-и-транзакция"></a>

### API and transaction

`New(*sql.DB, application.StoreIdentity)` does not execute I/O. The owner of the pool specifies real LOGIN, primary routing, TLS, deadline and pool lifecycle. `Command` is the narrow DTO of this prototype adapter, not the new consumer-owned application port: a separate application contract will be required before the process is connected.

`RecordDispatchUncertainty(ctx, Command) error` accepts full AttemptKey, GateKey, AttemptID and expected Operation /Effect/Attempt. Native lowercase UUID without aliases, positive epoch, non-empty trimmed worker, SQL integer store versions. Other store pin, unsupported versions or incorrect request are rejected to I/O. **3/2** numbers fix supported SQL prefix, do not replace CAS: SQL again compares them with saved records.

A new READ COMMITTED transaction is created for an acceptable request:

1. Explicit `SET TRANSACTION READ WRITE`, `SET LOCAL synchronous_commit=on`, `lock_timeout=4s`, `idle_in_transaction_session_timeout=10s`.
2. One fixed parameterized SELECT, **16 bindings**, without caller state, proof, event, aggregate or caller-owned transaction.
3. Check command tag: one line; then COMMIT and recheck ctx. Before the COMMIT attempt, the faulty branch is closed through rollback.

`ReadOnly:false` in the verified version of pgx inherits default access mode, so an explicit `SET TRANSACTION READ WRITE` is mandatory. Live LOGIN is specifically configured to READ ONLY/SERIALIZABLE/synchronous_commit=off. Observer reads the real **business-challenge** server profile: RW/RC/on, 4s /10s, expected SESSION_USER. SQL separately checks this profile and the actual LOGIN/scoped write authority.

Nil only confirms commit metadata. `ErrUnconfirmed` returns when the COMMIT attempt error or the cancellation is noticed after the successful COMMIT, including the conservative classification of the known deferred SQL failure. The original cause persists for `errors.Is`/`errors.As` and SQLSTATE. The remaining errors also do not contain the restored server snapshot and do not allow blind retry.

The adapter does not repeat the business call. `database/sql` can repeat obtaining the /Begin connection before it. Unit negative tests separately serve ErrBadConn to call and COMMIT; no call is duplicated. After an indefinite result, the caller uses a new scoped reading, and decides on further work separately.

<a id="что-проверено-в-postgresql"></a>

### What's tested in PostgreSQL

Each case uses a separate cloned DB and a real LOGIN. Read recovery goes through the separate role of **Only with readability.**, the existing `attemptreader.Reader` and `AttemptQueryService`. Writer pool is limited to one connection; after each branch, its availability and return of LOGIN defaults are checked. This detects the abandoned transaction and the SET LOCAL leak.

Checked Create/Update, local-ID collision of another store, closed gate, cancelled/superseded Operation, explicit replay, alien LOGIN, missing write grant, stale Operation CAS, expired/replaced claim, new recovery worker, journal INSERT error, incorrect physical parent and retired registration.

| Completion branch | Preserved condition | Adapter error |
|---|---|---|
| Normal COMMIT | Indeterminate | nil |
| Driver makes real ROLLBACK instead of COMMIT, then error | Executing | ErrUnconfirmed + injected cause |
| Driver returns error after real COMMIT | Indeterminate | ErrUnconfirmed + injected cause |
| Cancellation of ctx after present COMMIT | Indeterminate | ErrUnconfirmed + context.Canceled |
| Driver changes sync off before COMMIT, deferred trigger fails | Executing | ErrUnconfirmed + PIA04 |
| Cancellation during a confirmed parent-lock wait | Executing | context.Canceled, COMMIT not called |

Driver faults only change **real-life** pgx transaction completion, not SQL rows, credentials or proof. TCP doesn't stop. After these branches, read restores the full typed Work. Executing and Indeterminate remain non-terminal, retain MayHaveBeenSent, and prohibit same-Effect retry. A separate attempt to repeat an already saved record gets PDU02 without changing the tables. The new worker/epoch does not rewrite the previous journal prefix.

The operator independently compares the full footprint of all 16 tables: one Attempt, one Effect counter and one journal entry. All fields of the new Input are checked against the Go view, the previous prefix and neighboring entries are unchanged. The Actor is tested against the separately obtained LOGIN OID, worker, epoch and server time interval. OID in JSON PostgreSQL has a string representation; it is not an arbitrary number or value from the caller DTO.

Each PG run saves three server receipts: actual body SHA/owner/definer/volatility/search_path/EXECUTE for two uncertain functions and Attempt read API. The rest of the dependencies are secured by source SHA and template installation log.

<a id="воспроизведение"></a>

### Reproduction

From the root, with local Go/Docker and a pre-existing fixed image:

```sh
python3 -I -B conformance/uncertainpg/run.py --output /tmp/aprime-uncertain-go-new
python3 -I -B conformance/uncertainpg/run.py --variant ignore_commit_error --output /tmp/aprime-uncertain-control-new
python3 -I -B conformance/uncertainpg/review.py --output /tmp/aprime-uncertain-cleanup-new
python3 -I -B conformance/uncertainpg/verify.py --output /tmp/aprime-uncertain-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-UNCERTAINTY-WRITER
```

Output directory is always new. Runner creates/removes the pinned PG container and volumes; there is no custom endpoint, ports, mounts, network or image pull. Image: `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`. Fixture helpers are up to SQL and do not have credentials. Baseline without permission runner is not misspelled as SKIP, but ends with an error. Root tests do not run this separate module and do not download pgx; root dependencies are not modified.

Five live variants: READ ONLY inheritance, lack of sync-on, hidden COMMIT error, incorrect Attempt CAS binding, hidden cancellation after COMMIT. Controls READ ONLY, sync-on and CAS catch failure of the correct request; fault controls catch error contract violation, not invented unsafe Kubernetes effect. Cleanup control via overlay removes rollback and must fall on an open transaction. Build errors, race, panic, SKIP, timeout or the wrong cause are not considered kill.

<a id="границы-и-дальнейшая-работа"></a>

### Boundaries and further work

Go writer does not add authority to SQL and does not verify cryptography. Guard/Dispatch prefix remains operator fixture; second Attempt, generic Advance/retry, production enrollment/immutability, C5/holds, Witness /PEP, Kubernetes/Argo and HA/WAL are not verified by this slice. Local trust does not test TLS/password. Driver and composition root are trusted; the caller sets ctx/deadline, protects pool, and LOGIN.

The Deferred SQL profile guard retains the known bypass via SET CONSTRAINTS IMMEDIATE; this adapter keeps its transaction closed from the caller and does not change sync after a call. This is not a protection against a compromised driver/DB owner. The author’s review and the checksum auditor are not substitutes for independent review.

The next safe step is an application classification scenario with a consumer-owned port and the same read/error contract; the universal SQL Advance expand separately.
