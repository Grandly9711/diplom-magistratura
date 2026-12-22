# Bounded v2 trust-state convergence

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.ru.md) · **English** · [简体中文](ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.zh-CN.md)

</details>

<a id="bounded-v2-trust-state-convergence"></a>

Implementation contract for the next slice after [`HANDOFF-implementation-pod-trust-state-2026-11-10.md`](../../../../handoff/ARCHIVE.en.md#handoff-implementation-pod-trust-state-2026-11-10.md). Existing one-shot defaults, I01–I31, SQL001–029 and all signed profiles remain unchanged. This decision bounds one explicitly requested administrative run, not a perpetual latest-state service or architecture acceptance. Author/self-review is solo; general audit is deferred by the owner. Qualification belongs to the new run's handoff/evidence.

Keep publisher and follower processes/credentials separate. A publisher invocation may retry its existing idempotent immutable protocol after a pending source or uncertain reply: each fresh connection must reconfirm payload COMMIT before Sign, actual root/delegation/current source before acceptance/delivery, and the same source-time30-second window. No retry refreshes time or bypasses blocked sources. An invocation ends at its first confirmed deny or explicit finite limits.

A follower may retry acquisition because that phase has no floor/store side write. Every fetch remains one pinned mTLS GET with existing bounds/route rules. The floor connection opens only after complete bytes are available. Once adoption starts, any rejection, context failure or ambiguous reply ends the invocation. Remaining retry budget cannot authorize another adoption or implicit recovery. This deliberately includes configuration/crypto errors during adoption; no optimistic error classification grants a second CAS. Explicit separately enrolled read-only recovery and a new invocation are required after floor uncertainty.

Policy is operator supplied, bounded to1..16 attempts,1..5000ms delay,1..30000ms total window and1..15000ms per attempt, clamped to remaining budget. Trusted wall clock is injected in application code and sampled before/after I/O, waits and diagnostics; zero/backward/exclusively expired time refuses. Concrete ports use child context deadlines; SIGTERM/interrupt cancels waits/network calls. This is cooperative bounded scheduling, not preemption of a blocked trusted filesystem or output writer. Neither worker persists background jobs or recovers on restart.

JSON stderr progress includes rejected attempts and terminal failures. One final stdout result follows only confirmed completion. Exit0 means administrative publication/adoption only; no ready/healthy/current-outcome/CI flag is introduced. Active enrollment/refresh, periodic daemon scheduling, unseen withheld revocations, new root custody/rotation, HA and physical crash/whole-world rollback remain open. The independent current consumer still verifies exact expected CI/Pod/Witness/ qualification, active head, signed state and independent floor at use.

Acceptance: model controls must detect removed retry/deadline/expiry rules through GREEN→named semantic RED→restored GREEN. The owned cached Docker lab must show an actual SecurityOperator event arriving during a wait; feed failure/recovery before one adoption; one real publisher COMMIT loss converging via a fresh connection on the same bytes/window; one real follower CAS COMMIT loss causing exactly one adoption and requiring explicit recovery; finite exhaustion/cancellation; actual signed expiry without renewal. Old failure evidence is never rewritten to PASS.

[Source document](../../../../handoff/ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.md)
