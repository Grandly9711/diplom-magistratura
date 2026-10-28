# 012: second owner decision and SE-01 — verified checkpoint

Branch `codex/attempt-session-20261026`, parent `647ad1a`. Implemented and
locally tested; not accepted or merged. SE-02 from `b390687` remains open in
this checkpoint and is the next fix in this same slice. Previous `97e3a56`
first-decision evidence is preserved.

`cancel_admitted_attempt(AttemptID, expected_version, expected_epoch, reason)`
handles Proposed and Reserved under coordinator/platform authority and the same
head → Operation → plan → Attempt → fence order. The old Proposed API remains a
strict wrapper. Workers finish only saved Deny/NoOp. RecoveryBeforeDispatch is
removed; all six reasons per source state match the owner's final matrix. DB
clock, current epoch, stream head and closure establish the actual predicate;
typed proof CHECK prevents source-state relabeling. Every retry still requires
fresh Attempt/session/Guard. Go FSM, diagram 09 and SQL agree; Replay accepts
Proposed cancellation. No FSM edges beyond `97e3a56` are added.

Authorization expiry is terminal `rejected` in `pipeline_api.operation_status`.
The historical core CHECK/storage vocabulary remains `cancelled` plus the exact
AuthorizationExpiredBeforeReserve/BeforeDispatch code. Operation projection
preserves sent UNKNOWN and other classified outcomes. The proof, transition,
journal and projection are one transaction.

SE-01: actual table and column DML grants on budget_accounts,
budget_reservations, recovery_episodes and cooldowns are revoked from non-owner
runtime grantees. Worker receipts require a marker and current registered
LOGIN/OID matching the immutable Attempt session; another worker or a recreated
role cannot write them. Receipt admission takes parent locks before Attempt.
Receipts remain metadata, not independent proof of an external effect.

**Budget decision 28.10, variant 2**, recorded by the owner in `2e6c5ee`:
reservation at reserve and budget release remain TARGET. Cancelling Reserved
ends the Attempt reservation state, but a fixture budget reservation stays
`reserved` and account reserved_value is unchanged. No pipeline_* API creates
budget reservations; runtime/PUBLIC/column writes are closed. No budget-release
coverage is claimed. Future budget integration requires its own definer API,
atomic release and a mutant without release.

Observed on PostgreSQL 18.6, pinned postgres digest from the runner:

- Native full runner: exit 0; 72 cases, 12 named semantic mutants, 4 installation
  checks, 21 unchanged outcome regressions, 7 expected RED probes. 384.75 s;
  cleanup and source stability both true.
- Installation verifies direct LOGIN/column grants and late rollback of view,
  core ACLs, columns, constraints and receipt triggers, in addition to the old
  function/trigger catalogue. Mutants count only named oracle failures.
- General `check-aprime.py`: exit 0, 11/11 on Go 1.27.3; includes build/vet,
  gofmt, root race tests and pinned history. Five live PG Go suites and hosted
  GitHub CI were not rerun in this slice.

[Compressed evidence](CANCELLATION-MATRIX-codex-2026-10-28-evidence/) includes
full commands, SQL sessions, source snapshots, source hashes, mutant diffs and
SHA-256 manifests. No earlier evidence/hash is rewritten. Debug full runs 1/2
were not accepted (shared fixture LOGIN pollution and an incorrect expected
error fragment); run 3 is the stable full result.

Run `python3 -I -B conformance/operationstore/postgresql/attempt_sessions.py
--output <new-dir>`. `--only name[,name]` is a subset, never the full profile.
`--owner-baseline` reproduces the second-decision/SE-01 gaps from the pinned
97e3a56 archive. The legacy `baseline_only` report flag describes `--baseline`
only; use explicit command/counts to identify the other RED-only modes.

Open SE-02: expired authorization with no cancellable Attempt can leave an
Operation active. A technical cancellation can also bypass the final reason.
The next commit must give final reasons precedence and add coordinator cleanup
for an expired, never-dispatched Operation without a live Attempt. Until then
AD-03/AD-04/TI-01 cannot be closed. The separate accepted DSSE primitive is
`b9e5404` (Claude review `6ba8a66`); these SQL checks are not cryptography, a
unified gate ledger, scoped HA lease, TLS/PEP, kind delivery or an experiment.
