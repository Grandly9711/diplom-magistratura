# Attempt-store contract

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The suite accepts a factory for an isolated store. Through one interface it exercises proposing an attempt, reading its state and recovering after an uncertain reply.

**How to interpret the result**

Compare versions and history on reread. A separate Guard decision authorizes the next action.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [ports.go · StoreIdentity](../../internal/aprime/application/ports.go#L15)

Check or fixture · [suite.go · Run](suite.go#L66)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/attemptstore
```

<a id="record"></a>

<a id="контракт-attemptstore-proposal-без-dispatch"></a>

## AttemptStore Contract: Proposal without dispatch

`Run(t, factory)` is a reusable suite for the adapter of the [`application.AttemptStore`](../../internal/aprime/application/ports.go) port. The Adapter test transmits a separate disposable storage to the factory; the packet import does not create a database, does not apply migrations, and does not run network operations. The factory is currently only available for the `suite_test.go` mutex test model. The PostgreSQL adapter, the new circuit and the real lease clock are missing.

The kit calls `CommitAttempt` directly: a successful `AttemptService` pre-test cannot hide the missing gate in the adapter. After a successful commit, an independent `Inspect` and a new runtime `LoadAttempt` are tested. The full snapshot is checked: Operation, Plan, Placement, Effect and Attempt history. Tolerable change is exactly one new `Proposed / NotCommitted` Attempt; reservation, Guard, marker and external I/O resolution do not appear.

| Scripts | Verified conduct |
|---|---|
| First proposal, Update with UID/opaque RV | Preservation of immutable context and preconditions |
| Two different magazines with equal Effect snapshots | Preserving exact events without basis, order and versions, without restoring the snapshot log |
| Detached journal inspection | Changing the returned view does not change the recordings or runtime load result. |
| A truncated journal behind a retryable projection | Load fails with zero snapshot; direct commit doesn't trust projection; log return restores load/commit |
| Valid log of the same length/version behind a retryable projection | Load returns log facts or zero failure; commit does not allow retry over outdated projection |
| Retry after cancellation before dispatch or `NO_EFFECT` | Preservation of the entire history, including the former marker and typed basis |
| Closed, unknown Operation; cancel/supersede flags | Rejection even if locally retryable child |
| Modified accepted context with current CAS | Opt-out on Target (cluster/namespace/Deployment/container) and the remaining eight intent fields |
| Redirected Placement with unchanged Operation /Effect versions | Failure by cluster/namespace/Deployment, without changing the neighbouring scope |
| Stale Operation/Effect versions | `ErrConflict` denial, no record |
| Foreign store metadata, scope, identity, worker/epoch | Load and commit failure, without altering the original records |
| Changing worker/epoch, expiration of lease | Refusal of the old owner to commit |
| Expired current claim: load, query, then commit | Reading the full story is permitted; lease does not renew; commit refuses; new live claim reads and writes, old key fails |
| Expired claim, alien worker and epoch−1 /epoch+1 | Direct load fails with zero snapshot; exact current key still reads history, expiry not removed |
| Open /UNKNOWN/current absence/other non-permissive outcomes | No blind retry. |
| False/repeated AttemptID | Refusal; uniqueness is also checked between Effect /scopes of one store |
| Two Competitive Teams of the Same Version | One CAS winner and one new Attempt |
| One AttemptID in two competitive Effect s | One owner of ID, lost entry unchanged |
| Canceled context, missing Effect | Known refusal; missing entry is not initialized |
| Two composite scopes | The domain of another is rejected; the work of one scope does not change the other. |

`Fixture` separates runtime port from setup/inspection hooks. Factory is required to isolate each subtest, prepare backing records for synthetic refs, and register cleanup via `t.Cleanup`. `Inspect` reads authoritative entries even after losing the worker claim, without returning a cached proposal. `InspectJournal` is mandatory: independently reads accurate saved records in commit order, including non-base events. The returned slice must be separated from the records; an empty slice and a nil are the same as the absence of events. `SetJournal` is mandatory for corruption fixtures RP-01: replaces only the journal, retaining the full projection, committed version and claim. This is a privileged mismatch injection, not runtime API change append-only history. `truncated-journal-at-use/{cancelled,no-effect}` removes the terminal entry behind the projection allowing retry. Runtime load must refuse with zero snapshot, direct commit - refuse without changing all /entries records, including the neighboring scope. Once the original log is returned, the load and the usual commit must pass. So the set detects an adapter that trusts projection instead of replay, and fixture that masks refusal by losing lease. If the accepted scheme excludes mismatch on construction, you need separate tests its constraint and coordination fault boundary; you can not disable constraints or imperceptibly replace the runtime model. `SetOperation` is also used for intentionally contradictory projection fixtures: it is a fault injection of context checking, not allowing runtime to change accepted intent. `SetPlacement` similarly changes only Placement projection, retaining Plan and Operation /Effect versions; hook is mandatory for all factories. This is not a decision on the permitted variability of placement in a future scheme. When integrating a real-world scheme, you need to align these fixtures s with its immutable constraints; you can’t quietly turn off the constraints or replace the real-world `CommitAttempt` with a green result. After a negative Placement case, the original Placement returns and the usual commit must pass. This positive control N-3 detects fixture, which masked the failure by expiring lease. A similar latent side effect of `SetOperation` by individual positive control is not covered. `ReplaceClaim`/`ExpireClaim` uses the lease/clock adapter. The Operation versions in seed are conditional; the Effect and its Attempt versions are derived from the successful `BeginAttempt`/`Advance`, rather than being set arbitrarily in replay. The schema/canonicalization store versions in fixtures do not choose the new SQL scheme.

`Run` does not yet contain separate negative fixtures for the internal divergence of `Operation.ID` from key and `Plan.MatchesEffect(Effect)`. The model checks them when committed, but removing these checks the current set does not detect. A true adapter requires either direct negative cases or separate checks of the immutable PK/FK circuit constraints that enable these connections.

**Event seeds/replay (AP-02) was adopted following an independent review.** Cases RP-01 for truncated journal adopted by [Independent Reviewer Reviewer](../../handoff/ARCHIVE.en.md#recheck-reviewer-rp01-2026-10-14.md). RP-02 adopted by [Independent Reviewer Reviewer](../../handoff/ARCHIVE.en.md#recheck-reviewer-rp02-2026-10-14.md). The extension N-5 is adopted by [check-up](../../handoff/ARCHIVE.en.md#recheck-reviewer-n05-2026-10-14.md). N-4 adopted by [reviewer](../../handoff/ARCHIVE.en.md#recheck-reviewer-n04-2026-10-14.md). New RP-03 case **unreviewed**; [proprietor](../../handoff/ARCHIVE.en.md#review-response-implementation-rp03-2026-10-14.md). `Factory` and `RecoveryFactory` get `[]Seed` with immutable metadata, `EffectVersion` and precise `Journal`, without the finished `Effect`. Each `effect.JournalEntry` contains the form `begin_attempt`/`advance`, AttemptID, the resultant Effect /Attempt versions and the original `effect.Input` for Advance. BeginAttempt requires an empty Input and Attempt version of 0. The order is set by the entire Effect magazine: versions must continually coincide with successful transitions.

`effect.Replay(identity, entries, committedVersion)` passes through `New`, `BeginAttempt` and `Advance`. An unknown event, an incorrect typed Basis or binding, an inadmissible /retry transition, a version violation, an omission of a record, or a truncation with an unchanged committed version give an error and a zero Effect. `Seed.Snapshot()` computes the expected projection via replay for setup; runtime `LoadAttempt` must read and replay real authoritative records. The successful `CommitAttempt` atomically adds one BeginAttempt recording along with the new /CAS version projection. Saved Inputs and old entries are immutable. `Run`, recovery and query recovery check the log's safety at commit, opt-out and subsequent readings via an independent `InspectJournal`.

RP-02: `substituted-journal-at-use/{cancelled-vs-dispatched,no-effect-vs-uncertain}` substitutes another valid log at equal length and committed version, keeping the retryable projection and adjacent scope. In the journal Attempt Executing or UNKNOWN with marker, so direct commit must refuse without entries. Load allows for two safe results: a completely zero snapshot with an error, or a snapshot with an accurate Effect from the log. Return of obsolete projection facts is prohibited even after successful validation. The original log is then returned; the load and the usual commit pass again with the former tokens. The new case checks the use of the replay result; case RP-01 checks for truncation. This is not an exhaustive proof of any method of rehydration. You can get runner RP-02 and control the permissible zero failure from the archive catalog.

```sh
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py RP02-journal-value-implementation-2026-10-14-evidence --file run-mutants.py --output tmp/RP02-journal-value-implementation-2026-10-14-evidence-runner
```

Runner uses Go overlays and does not rewrite the source code. A green base under `-race`, a specific named semantic FAIL of each of the nine mutants and an immutable source hashes are needed; build failure and data race are not considered kill.

`exact-event-seeds/{reconciled-twice,waited-twice}` scripts have the same Effect projections; substitution of one journal by another is detected by accurate Inputs even with equal versions. Snapshot still doesn’t define a magazine, but the factory no longer has to compose it. Mutex-model replay logs at load and commit and stores it in shared memory along with projection. This is not a DB-backed recovery, append-only SQL constraints or WAL durability test. Replay does not authenticate a coherently swapped log, verify signatures or derive authority from Basis metadata. Codec/canonical bytes, storage format version, schema, DB roles and independent audit integrity remain separate gates. N-4: `LoadAttempt` and `AttemptReader` allow authorized story reading after expiry as long as the full worker/epoch key remains current. Reading does not extend lease; commit requires a live claim and separately checks all gates. After `ReplaceClaim`, the old key fails with zero result, the new one reads the old story. This is the policy of the current worker recovery port, not the implementation of user status API or read rights for the auditor. /scoped grants, clock trust and expiry border authentication are not validated. Model `expired` is a statement of fixture, not an indication of the watch. Previous AP-01 and query recovery adopted by [reviewer](../../handoff/ARCHIVE.en.md#recheck-reviewer-application-store-2026-10-14.md). The new diff and evidence is in [handoff event replay](../../handoff/ARCHIVE.en.md#handoff-implementation-effect-event-replay-2026-10-14.md).

The **famous** gate denial in these scenarios should not change the entries. Loss of response after possible commit is another case: error does not prove rollback. The optional `RunCommitRecovery` below requires explicit adapter-specific fault hooks; the application no longer repeats commit automatically. The kit does not check authenticated DB role, SQL isolation/durability, clock correctness, restore, proof signatures, budgets, placement holds or Kubernetes fencing. A successful mutex model does not close these gates.

From the root of the repository:

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-CONTRACT-implementation-2026-10-08-evidence --file run-mutants.py --output tmp/STORE-CONTRACT-implementation-2026-10-08-evidence-runner
```

The runner output directory should be missing before launch. The mutants only change the test model through Go overlay; the adapter/application source is not overwritten. Compilation failure, data race and extraneous FAIL are not considered kill: runner requires specific subtest and semantic diagnostic, green base, constant source hashes and no wall/monotonic drift for more than 60 seconds. The previous contract was accepted within the stated model boundaries; event seeds/replay, Placement control N-3, RP-01/RP-02 and N-5 accepted by Reviewer. The N-4 is also adopted; the new RP-03 diff **unreviewed**. Historical evidence and limits in [handoff](../../handoff/ARCHIVE.en.md#handoff-implementation-attemptstore-contract-2026-10-08.md).

<a id="потеря-ответа-после-proposal-commit"></a>

### Loss of response after proposal commits

`RunCommitRecovery(t, recoveryFactory)` is a separate set of 18 scripts. `RecoveryFixture` complements the original `Fixture` with one-time commit/load and `Reopen` errors, which opens a new runtime client to the same authoritative records. For a real adapter these hooks must run on its actual execution path. Substituting a model for `CommitAttempt` or recreating the seed during `Reopen` is forbidden. Missing hooks or installing errors give FAIL, not SKIP.

Two predefined **test environment test** outcomes are checked: the command is not applied and the command is saved with a lost response. For both, the client receives the same transport, `context.Canceled` or `context.DeadlineExceeded` errors: the type of error does not determine rollback. This is an injection of a returned error, not a validation of a real deadline/network break. The original request context is cancelled after the response; recovery uses a new context and a newly created `AttemptService`.

In each scenario:

1. Service returns zero Effect and the error causes load/commit exactly once.
2. Privileged `Inspect` verifies the full actually saved snapshot and the immutability of the neighboring scope.
3. The first recovery load ends with an error: new recording and hidden repetition are prohibited.
4. The next load through the new runtime client reads the actual commit outcome.
5. If command is not applied, the replay explicitly requested after reading saves exactly one proposal. If command is saved, the new service rejects both the same AttemptID and the other ID for the still-open Proposed Attempt; a direct repeat of the original stale command receives `ErrConflict` without writing.

Each option is checked for an empty Effect, the previous cancellation before dispatch and typed `NO_EFFECT` with the former marker. The full story is preserved; the new Attempt does not receive Guard, reservation, command or I/O. resolution

```go
func TestDatabaseAttemptStore(t *testing.T) {
    attemptstore.Run(t, newDatabaseFixture)
    attemptstore.RunCommitRecovery(t, newDatabaseRecoveryFixture)
}
```

Both factories in the example are planned adapter-specific implementations. Neither exists at this revision. `commit_recovery_test.go` applies the set only to an existing mutex model. The `Reopen` of this model recreates the wrapper over the same memory; process crash, PostgreSQL transaction/WAL durability and real transport fault are not tested. Suite counters observe service-to-port calls; internal database statements and possible internal retries adapter require its separate tracing. The new production recovery use case has not been implemented.

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore -run '^TestReferenceModelSatisfiesCommitRecoveryContract$'
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-RECOVERY-implementation-2026-10-08-evidence --file run-mutants.py --output tmp/STORE-RECOVERY-implementation-2026-10-08-evidence-runner
```

Recovery runner uses Go overlays for 12 violations of service/model; requires specific named FAIL and diagnostic, green base, no data race, and immutable source hashes. No repository Go source is rewritten. The previous recovery set is accepted as a model specification; the conversion of factory to event seeds and journal checks is accepted by the Reviewer; the mandatory SetJournal is also adopted by RP-01 recheck. RP-02 and N-4 have also been adopted by an independent recheck; the new RP-03 case **unreviewed**. [Historical handoff and evidence](../../handoff/ARCHIVE.en.md#handoff-implementation-attemptstore-recovery-2026-10-08.md).

<a id="чтение-после-перезапуска-клиента"></a>

### Reading after the client restart

The `RunQueryRecovery(t, recoveryFactory)` connects the `AttemptQueryService` to the reopened runtime port of the same factory. This is a separate adapter contract from the 32 script (28 former and four N-4); production code query and new fixture hooks are not added. `Inspect` checks the actual records regardless of the query result.

- 18 is a combination of two proposal commit outcomes, three equally recurring errors, and three backstory variants. The first recovery load error remains an error with a completely zero result; the next load distinguishes between recorded and unwritten Attempt, preserving the context and the entire story. Reading the former Attempt and the independent neighboring scope is also checked.
- Eight changes to Operation after the first successful reading: five inactive states, unknown state, cancellation and supersession flags. The same client and the second reopened client read the new version; the old detached result does not change. UNKNOWN and `may_have_been_sent` are saved, missing ID does not delete this history.
- After changing worker/epoch, the old full key does not return usable snapshot; the fresh key reads the former UNKNOWN Attempt. This is a metadata binding test, not proof of read authorization, real lease clock or Kubernetes fencing.
- Expired current claim reads UNKNOWN, closed Operation, cancelled-child and NO_EFFECT-child via reopened client. Recorded and NotRecorded retain the full context/magazine; retryable stories commit still refuses expiry. Changing worker/epoch doesn’t change history and deprives the old key of access.
- A deliberately contradictory accepted context after an initial successful reading produces error and zero result. It uses the existing `SetOperation` privilege, with the previous limitations of fixture.

Each query performs one service-to-port load; commit no calls. Check the immutability of full saved records after reading. Internal SQL statements, intermediate entries or adapter retries require a separate tracing of the present adapter. `NotRecorded` does not allow retry and is not proof of the absence of external effect.

```go
func TestDatabaseAttemptQueries(t *testing.T) {
    attemptstore.RunQueryRecovery(t, newDatabaseRecoveryFixture)
}
```

Factory in the example is not yet available; the current run uses a mutex model and reopened wrappers over shared memory. Process crash and DB durability have not been tested. There is no implicit migration, reset seed or fallback on the model.

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore -run '^TestReferenceModelSatisfiesQueryRecoveryContract$'
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-QUERY-implementation-2026-10-09-evidence --file run-mutants.py --output tmp/store-query-runner
```

Runner verifies 12 violations of the query/runtime model through overlays: called semantic FAIL, green base, no data race and match source hashes are required. The output catalogue should be new. Previous 28 scenarios are accepted by Reviewer; a translation to event seeds/journal checks is also accepted in [AP-02 review](../../handoff/ARCHIVE.en.md#review-reviewer-effect-event-replay-2026-10-14.md). The factory extension for RP-01 is adopted by [check-up](../../handoff/ARCHIVE.en.md#recheck-reviewer-rp01-2026-10-14.md). RP-02 adopted by [check-up](../../handoff/ARCHIVE.en.md#recheck-reviewer-rp02-2026-10-14.md). Four `expired-claim/*` cases N-4 are adopted by [check-up](../../handoff/ARCHIVE.en.md#recheck-reviewer-n04-2026-10-14.md). [Historic handoff](../../handoff/ARCHIVE.en.md#handoff-implementation-attemptstore-query-recovery-2026-10-09.md).

Check the new replay and sensitivity journal oracles:

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./internal/aprime/effect ./conformance/attemptstore
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py AP02-event-replay-implementation-2026-10-14-evidence --file run-mutants.py --output tmp/AP02-event-replay-implementation-2026-10-14-evidence-runner
```
