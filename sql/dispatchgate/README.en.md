# SQL dispatch-gate store

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The store records participants, marker state and permit consumption. Transitions validate the participant’s scope and incarnation.

**How to interpret the result**

Match the consumption receipt to gate and journal state. The subsequent observation stage supplies evidence of the external effect.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [001_gate.sql · aprime_gate.reject_history_mutation](001_gate.sql#L210)

Check or fixture · [roles.sql](roles.sql)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/dispatchgate/postgresql/check.py --help
```

<a id="record"></a>

<a id="postgresql-изолированное-ядро-dispatch-gate"></a>

## PostgreSQL: Insulated kernel of dispatch gate

Implementation slice, 16.10.2026. SQL code performs a limited portion of [gate/store ed. 5](../../handoff/ARCHIVE.en.md#dispatch-gate-store-boundary-implementation-2026-10-15.md): total cluster parent, marker/consume/refusal, checkpoint closing and roster/incarnation transitions over K22/K23. The 38/20 slice is independently reviewed and reproduced by [Reviewer](../../handoff/ARCHIVE.en.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md), no blocking remarks, commit `0e9b83d`. SR-02... 05 below is independently rechecked by Reviewer (42/26), commit `a378206`. For SR-01, a separate suspension role was added by candidate K24: [002 migration and its acceptance](README-SUSPENDER.en.md). The basic `001_gate.sql` is described below; after 002, the suspension right gets a separate role and the platform loses it. K24 has been verified by the implementation self-reviewer on behalf of the owner; an independent reviewer is not substituted for this. This is **Executable conformance kernel with privileged fixtures**. It is not a new accepted base operation store, migration for an existing database or implementation of Go `DispatchStore`/`GateChangeStore`. CLI doesn't plug it in. Lost SQL v1 is not used. The original section was reviewed by Reviewer without blockers. The response to SG-01/02 is described in [re-checking implementation](../../handoff/ARCHIVE.en.md#review-response-implementation-sql-sg01-sg02-2026-10-16.md). SG-01/02 is closed by an independent recheck in the review above.

<a id="договор-и-authority"></a>

### Contract and authority

`roles.sql` creates a NOLOGIN owner and two NOLOGIN capability group roles. `001_gate.sql` creates individual schemas; reuse fails. Only the operator of the new disposable test environment can perform them via runner. There is no automatic runtime migration, connection to the user database and initialization of Open. The new gate bar by default is **closed**; the Open qualification (P0) here sets only fixture, not runtime API.

4.1 [Reviewer acceptance card](../../handoff/ARCHIVE.en.md#sql-gate-acceptance-reviewer-2026-10-15.md): Separate DB LOGIN on authenticated worker principal. The `principals` secure table connects `session_user` to WorkerID and purpose, and `executor_scopes` to exact store/physical cluster/domain/placement/coordination. The general group role gives EXECUTE but does not assign WorkerID/scope. `current_user` inside SECURITY DEFINER means owner, so it is not used for identity. Caller GUC, WorkerID in the argument and SET ROLE are not substitutes for `session_user`. The platform has a separate purpose and cluster authority, without the EXECUTE marker. Runtime does not receive owner, DDL or direct DML in state/history/authority tables.

SR-01: In a kernel, one platform capability group executes close/refuse/suspend/roster/generation. K24 in [contract 5.13](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) specifies a separate runtime role only for suspend_untrusted with typed surveillance, no reopen/roster/membership right and no CAS over gate_version. In the base 001, this role and verification of complete observation are not present; additive [002_suspender.sql](002_suspender.sql) introduces them separately. Current platform rights runtime NeGNU SHUE are not issued. Detector, local PEP failure and durable pending storage are not available. The 42/26 results below relate to 001; for K24 there is a separate runner 13 of the new /14 mutants /35 compatible regressions.

Physical cluster - UUID operator registration, the total FK - parent scope. Unique `(store, domain, cluster UUID, namespace, deployment)` is endpoint-independent and does not include a container. This is a key solution; real enrollment, roster/TLS verification and scope membership change are missing. The roster version change is implemented under the parent lock; the full roster and the base of the trusted platform are stored in the journal. It's not a network ID for the DB itself. The 5.11/5.12 contract’s Placement sketch is reviewed separately.

<a id="sql-api"></a>

### SQL API

| SQL API | Entry and order | Result |
|---|---|---|
| `aprime_gate_api.commit_marker` | Full StoreIdentity, physical cluster and exact scope/Attempt/worker/claim, produced by gate/admission/Operation/Effect versions, command/Guard/reservation refs | One immutable marker, initial Unused event, hold, dispatch projection and tail/ledger in a single transaction; or failure without partial records. |
| `aprime_gate_api.close_for_change` | Full StoreIdentity, cluster, expected gate/admission generation, change ID and P0/P1 refs; authenticated platform LOGIN | Quiescing, new gate version and append-only closure with current marker/scope/use checkpoints |
| `consume_dispatch_use` | Executor LOGIN, exact marker and new invocation ID scope/claim/preparation resolved from history | UseAuthorized with append-only event and ledger; replay always fails |
| `refuse_unused_dispatch` | Separate platform drainer, exact marker | Unused → Refused with store-derived proof after closing, disabling gate/roster/incarnation or relegating claim; expiry is not enough; repeat returns only history |
| `change_roster` | Platform LOGIN, expected roster/incarnation, full roster and base of the same backend without restarting | CAS roster_version under gate lock + actor/basis/digest journal; old Unused is not consumed and refuse is available; issued permits remain late |
| `suspend_untrusted` | Platform detector, exact cluster and UID/TLS/generation mismatch observation | SuspendUntrusted current gate, incident journal, loss of qualification and recheck scope; old gate CAS does not lose observation |
| `announce_generation` | Platform LOGIN, expected/new Incarnation and Recovery/Cloning Basis | Closed gate without qualification, recheck all scope; Unused → Refused: Consumed saves UseAuthorized and receives UNKNOWN classification work |

Everyone first checks UUID/schema/canonicalization under a SHARE-compatible lock store identity, then takes **exclusive row lock gate to caller COMMIT**. Marker takes claim → prepared Attempt → reservation. In this abbreviated scheme, there are no separate Operation /Effect tables of the /locks: version - synthetic preparation inputs, the full FSM/eligibility has not yet been implemented. Child keys are allowed only under the chosen parent. Lease is verified through `clock_timestamp()` after waiting for locks, not at the beginning of the transaction.

With marker commit, an existing fixture reservation only receives hold; there is no new reservation/debit. These are surrogate accounting rules, not full budget/hold/finalization rules. `bindings` is a stored immutable synthetic Plan /body/target/route snapshot. Caller does not transmit a new body or `allowed=true`, but the signatures and sufficiency of the Guard are not verified by these tables.

Return of function within `BEGIN` **Not yet confirmed by COMMIT.**. The future adapter must wait for the successful COMMIT before returning the port receipt. Error or unclear COMMIT gives zero result/error on application boundary, without blind retry. Adapter is not present in this section. Exact marker/close replay returns only the original historical record; no new ledger event/hold is created. The Replay marker also requires the current authenticated claim key. Expired lease does not prohibit this historical reading, but it does forbid the new marker.

Receipt `suspend_untrusted` separates `incident_ref`, an active incident at the time of this committed transition, and `request_id`, a new observation. The second observation does not replace the actual incident; it receives its own log string and a new gate_version. Exact replay returns the stored historical receipt and requires an authoritative read for the current state.

**Marker and its receipt don't give I/O.** Consume checks the saved roster_version/cluster_generation under the same gate lock, then current claim, lease, full use history, immutable preparation and hold. Fresh success can only serve as a resolution after a confirmed caller COMMIT; positive replay/reload is absent. Synthetic preparation is not a substitute for real Guard/trust/clock/release/ownership use-site checks: production path consumption and I/O are not connected, PEP/transport is absent.

Close and easy roster change do not revoke the permission granted. An incarnation announcement does not prove completion of the query: `unknown_outcomes` is a separate append-only classification queue, not a change in use history or previous verdict. Holds/reservations is conserved. `scopes.needs_recheck` represents a bond disability of this kernel; real Witness /authorization bindings are not yet available. Qualification by default NULL, Open with its fixture-ref is given only by the privileged test. There is no requalification or /recovery resume. An existing incident is not cleared by a generational announcement.

Changing roster is permissible only if the platform confirmed the same instances of apiserver and no restart; SQL takes its base from a separate trusted role and stores it, does not check the platform topology. Other shifts require K20/K19. Older manifest/certificate s are required to bind roster_version; their /verifier circuitry is not yet in the kernel. Retired, banning address transfer to completion late-set, canonical clusterIdentity codec and full registry are not implemented. Close does not mean Drained or the right to change admission. Abort, Changing, release and inclusion of B3 are also missing.

<a id="ошибки-и-профиль-транзакции"></a>

### Errors and transaction profile

| SQLSTATE | Meaning. |
|---|---|
| `PGA01` | Famous conflict: pin/gate/CAS/preparation/claim/lease/profile/replay mismatch or counter exhaustion |
| `PGA02` | Incomplete/unconsistent use history corrupted by preparation/hold snapshot or attempt to change append-only history |
| `PGA03` | LOGIN does not have authenticated worker/scope or platform/cluster authority. |
| `42501` | PostgreSQL grants themselves: direct DML/DDL/alien EXECUTE/role change |
| `55P03` | Platform API did not wait for lock: transition is not confirmed; for suspend there is a mandatory saving and re-observation below. |
| Others, including `57014`, `40P01`, `40001`, connection failure | Self-contained DB errors; not converted to grant or swallowed by /retry |

Future display of the first three codes – respectively `ErrGateConflict`, `ErrGateHistory`, `ErrGateAuthority`. Driver mapping isn't here. Error text is not a protocol. **challenge** tests READ COMMITTED, primary, read/write, `synchronous_commit=on`, and `fsync=on`. Caller may later change synchronous_commit in the same transaction. Delayed constraint triggers on new marker, closure, terminal use and cluster event repeat the check: post-call off usually gives COMMIT PGA01 and full rollback. The **This is a safety barrier, not a security barrier.** caller can execute the SET CONSTRAINTS ALL IMMEDIATE and switch settings after an early check. This bypass is shown by a separate PASS witness. A future trusted adapter must own the connection/transaction, not pass their caller, save the profile to confirmed COMMIT, and not run I/O in case of error/unclear outcome. Adapter has not yet been implemented. This is not a durability topology: WAL/host crash, replication/failover, backup rollback, restore interlock, encryption and mTLS require separate checks.

The first accessibility profile: real **executor LOGIN** when providing gets `idle_in_transaction_session_timeout=5s`, platform LOGIN - `lock_timeout=2s`. Defaults NOLOGIN group is not inherited as LOGIN settings. Runner specifies them in a specific LOGIN, rather than hiding them in PGOPTIONS. `close_for_change` additionally sets lock_timeout = 2s for the duration of the function, even at caller-side lock_timeout = 0. With a long wait, close returns 55P03 without Quiescing; the new call is an explicit caller solution, with no automatic retry. Idle-timeout completes the left idle transaction with rollback. Active SQL is not limited: the test client separately has statement_timeout = 15s, the production adapter must set its limit. LOGIN defaults are also USERSET and protect against an honest client, not from arbitrary SQL, turning off settings. General SLO or fencing an external request are not allowed.

All platform API can get 55P03 due to LOGIN lock_timeout, including refuse/change_roster/suspend/announce; only close further fixes the limit on features. The error does not confirm the event recording or closing of the gate. For **suspend_untrusted**, the caller must securely save the pending observation with the original request_id/payload and repeat it after a temporary failure to the confirmed COMMIT/receipt. When restarting, pending should not be lost. Until confirmed, the detector terminates its new protected activities and does not report that all workers has been stopped. Authority/payload errors require correcting the cause. timeout does not allow you to discard observation. The exact request’s ideology protects such repetition, including the unclear outcome of COMMIT. Consume/replay and the repetition of physical HTTP remain under the same single-time fresh permission agreement. The permit already issued remains late.

Runtime detector/adapter and pending queue are not implemented here. The `suspend_timeout_retry` test explicitly saves the observation in fixture, receives 55P03 without incident, releases the lock, repeats the exact request, then checks the historical replay and stored UseAuthorized. It doesn't prove durable queue.

SECURITY DEFINER functions have `search_path=pg_catalog,pg_temp`; the names of state objects are fully qualified. PUBLIC EXECUTE is withdrawn in the same migration transaction; private helpers runtime are not available. Runtime DML is closed grants; triggers further prohibit update/delete/truncate history. Owner/DB Host Compromise and DDL Disabling Signal are outside of this local protection.

The bases of SQL semantics are: [SECURITY DEFINER](https://www.postgresql.org/docs/18/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY), [session_user](https://www.postgresql.org/docs/18/functions-info.html), [READ COMMITTED waiting for row lock](https://www.postgresql.org/docs/18/transaction-iso.html#XACT-READ-COMMITTED), [pg_blocking_pids](https://www.postgresql.org/docs/18/functions-info.html), [delayed triggers](https://www.postgresql.org/docs/18/sql-createtrigger.html), [timeouts](https://www.postgresql.org/docs/18/runtime-config-client.html), [settings of LOGIN](https://www.postgresql.org/docs/18/sql-alterrole.html). They explain the mechanism chosen; the cut result is based on live tests below.

<a id="воспроизведение"></a>

### Reproduction

Python 3 stdlib and Docker are required. The image is downloaded by **separately**, the runner installs nothing and uses only digest:

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/dispatchgate/postgresql/check.py --output /tmp/aprime-sql-gate-new
```

Output should be missing. Runner does not accept DSN or the name of another container. A new container is created with a random name, `--network none`, without ports and host mounts. Each option receives a separate database; all sessions run via `docker exec psql -U <LOGIN>`. Fixture test profile uses local trust inside an isolated container: **Roles verified and SESSION_USER, not mTLS or production authentication protection**. Cleanup removes only its container with its volumes, saves command protocols and PostgreSQL log.

First, twenty-six weakened variants must break a specific oracle (RED), then the unchanged kernel passes the baseline (GREEN). Migration/setup failure, client timeout and other people's reason for failure are not considered mutant kill. Runtime sessions run BEGIN/COMMIT themselves. Test observer confirms blocker PID + `wait_event_type=Lock`; expiration of the waiting period is a failure.

Scenarios: both marker/close, rollback and backend disconnect before commit, fault on hold insert with full rollback, grants and substitution worker, stale bindings, historical replay, expiration of lease after the transaction begins, gate-before-claim, cancellation profile, two scopes of one cluster, independence of two cluster parents, transaction close, append-only/search_path and reconnect after confirmed. The latter is not issued as a loss of response to COMMIT or host crash. After SG-01/02: 21 scenario including deferred marker/closure guard, early-constraint bypass and SQL-07c (close timeout + idle executor termination). After K22/K23: **38 scenarios, 20 mutants**. Added both lock sequences roster/consume (DG-29/RG-T13), generation/consume (DG-30/RG-T14), close/consume; disposability and replay/reconnect, current LOGIN/claim/lease after waiting, roster CAS/immutable preparation, three types of mismatch after close, saving incident, loss of use history, commit-profile rollback and fault after already recorded Refused with full rollback generation/qualification /UNKNOWN.

After SR-02... 05: **42 scenario, 26 mutants**. Added post-call off for roster/incident/generation/refusal, a separate authenticated platform LOGIN just another cluster (PGA03 on all five API), suspend timeout → explicit exact retry/replay and a second observation with saved active incident. Six new mutants remove cluster commit guard, four scope checks and return to receipt ID observation instead of an active incident.

Accurate results and acceptance area are in [handoff](../../handoff/ARCHIVE.en.md#handoff-implementation-dispatch-gate-sql-2026-10-16.md) and [response SG-01/02](../../handoff/ARCHIVE.en.md#review-response-implementation-sql-sg01-sg02-2026-10-16.md) and [section K22/K23](../../handoff/ARCHIVE.en.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md). The current edit is [reply SR-02... 05](../../handoff/ARCHIVE.en.md#review-response-implementation-sql-sr02-sr05-2026-10-16.md). The usual `go test ./...` does not run this Python/PostgreSQL set.

<a id="следующая-работа"></a>

### Next job.

Independent review SQL/roles/scenarios → full immutable preparation and Operation /Effect/claim/membership/budget transactions → Go adapter with explicit semantics ambiguous COMMIT → full-fledged use-site checks and transport → the rest of DG/AC/B3 acceptance. This cut does not freeze the new SQL base or open the dispatch.
