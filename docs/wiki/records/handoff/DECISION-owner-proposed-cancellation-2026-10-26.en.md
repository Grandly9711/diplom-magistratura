# Owner's decision: Proposed → Cancelled

<details>
<summary>In other languages</summary>

[Русский](DECISION-owner-proposed-cancellation-2026-10-26.ru.md) · **English** · [简体中文](DECISION-owner-proposed-cancellation-2026-10-26.zh-CN.md)

</details>

<a id="решение-владельца-proposed--cancelled"></a>

Source: Direct message from the owner of 26.10.2026, AD-03/AD-04/TI-01. This is permission to change in a single slice of Go FSM, 09 and SQL FSM diagrams; historical `001` and accepted evidence packages are not rewritten.

Owner's conditions:

- `dispatch_status=not_committed` only, without reservation, marker and use; the same locks and order as reserve.
- When Guard deny/noop is saved, cancellation is prohibited: termination only in denied/noop. Cancellation is permissible without Guard or with Allow no longer valid.
- Typed causes only: `SessionExpiredBeforeReserve`, `EpochChangedBeforeReserve`, `GuardAllowExpiredBeforeReserve`, `AuthorizationExpiredBeforeDispatch`, `OperationCancelled`. Their predicates check SQL by clock/database era, not by caller statement.
- It causes coordinator/platform-capability, not worker.
- Technical reasons allow the new Attempt with fresh session and Guard. `OperationCancelled` bans the new Attempt. The old Allow isn't being reused.
- `effect.Replay` accepts the journal with a new transition.

Mandatory Owner Verification: `deny_dead_end`, `reserved_dead_end`, `allow_expired_before_reserve`, `session_expired_before_reserve`; both cancel/reserve races and cancel/record Guard in two orders; Marker failures, after deny/noop, false cause, outdated era and worker challenge; semantic mutants without `not_committed` and without prohibition after deny/noop.

Implementation in the historical operationstore is not declared a common runtime scheme. Reservation/use is checked by available budget reservations, conversion history, dispatch marker and receipts. In the presence of a separate `aprime_gate` API refuses: the verified connection of its reservation/marker/use ledger with this store is not yet available. It is a fail-closed implementation boundary, not a statement that two kernels are combined.

[Source document](../../../../handoff/DECISION-owner-proposed-cancellation-2026-10-26.md)
