# 012: final cause precedence and Operation rejection (SE-02)

Branch `codex/attempt-session-20261026`. Review this follow-up against
`c6c698d` (merge of owner decision/review documents); the preceding verified
matrix/SE-01 checkpoint is `6f265ec`. The complete current slice remains `012`,
not a new migration. Implemented and locally tested; peer acceptance pending.
AD-03/AD-04/TI-01 are not declared closed by author tests.

SE-02 from Claude's `b390687` is reproduced in all three reported paths:
expiry before the first Attempt; expiry after a technical cancellation;
simultaneous session and authorization expiry. Before the fix, the first two
reach missing Operation rejection API (42883), and the third accepts a technical
cause (00000). These are expected named RED oracles on the immutable `6f265ec`
SQL snapshot, not setup failures counted as successful mutation kills.

Technical cancellation now refuses with 23514 when stored authorization is
expired, admission is closed, or the stream head has advanced. The coordinator
must submit the matching final cause; SQL still checks its actual predicate.
Saved Deny/NoOp retains its higher priority. Neither this check nor Operation
cleanup rewrites an existing cancellation proof or permits reuse of an Allow.

`pipeline_api.reject_expired_operation(OperationID, expected_version,
expected_epoch)` is a coordinator/platform-only cleanup entry point. It locks
head → Operation → plan → current fence, authenticates actual LOGIN/OID/scope,
checks current epoch/CAS and DB-clock expiry of the exact stored authorization,
and requires no live Attempt and no dispatch history. It writes an immutable
`operation_rejections` record, admission closure and public `rejected` projection
in one transaction. A marked/unknown or already classified Operation cannot be
converted into a pre-dispatch refusal. Concurrent propose takes the same parent
locks; both orders and rollback/commit cases are tested. No caller chooses the
expiry timestamp, authorization identity, or outcome state.

The proof stores authorization ID, source/terminal version, caller LOGIN/OID,
coordinator epoch and DB timestamp. Runtime roles have no direct writes. Exact
replay returns its historical version; after failover an old expected epoch
fails 40001 (the same current-epoch fencing as cancellation). Core storage
retains `cancelled` plus AuthorizationExpiredBeforeReserve; public status is
`rejected`. Existing Attempt history stays immutable. No FSM edge changes in
this follow-up; the synchronized Proposed cancellation edge/Replay from the
preceding commits remains tested by the root Go gate.

Budget decision `2e6c5ee` (owner, 28.10): variant 2. Reserve-time budget
integration and budget release are TARGET. A fixture budget stays reserved and
reserved_value does not decrease after Reserved cancellation. Runtime/PUBLIC/
column writes to the four use-fact tables remain closed. No budget-release
coverage or runtime budget accounting is claimed.

Observed final verification:

- PostgreSQL 18.6, pinned image digest ending `a647c`: native runner exit 0,
  **87 cases, 15 named semantic mutants, 4 installation checks, 21 outcome
  regressions and 10 expected RED probes**, 526.95 s. Cleanup/source stability
  true. New mutants remove final-cause priority, no-live-Attempt barrier and
  actual authorization-expiry predicate; each fails its intended assertion.
- General `check-aprime.py`: exit 0, **11/11**, Go 1.27.3. Build, vet, gofmt,
  root race tests, diagram/Replay and pinned historical checks pass. The five
  live Go/PG suites and hosted GitHub CI are not rerun here.
- All native source hashes match the current files. The evidence archive was
  reopened and every included regular file checked against raw-files.json.

Run from this branch:

```sh
python3 -I -B conformance/operationstore/postgresql/attempt_sessions.py --output /absolute/new/native
python3 -I -B scripts/check-aprime.py --output /absolute/new/gate
```

`--expiry-baseline` reproduces the three SE-02 RED traces; `--only name[,name]`
is a subset, not a full run. The baseline_only flag now identifies every RED-only
mode. The native packet references immutable archive dependencies by SHA-256
instead of nesting copies of those same archives. SQL/Go/test snapshots, full
commands, sessions, diffs, reports and manifests are in
[the compressed evidence](OPERATION-EXPIRY-codex-2026-10-28-evidence/).
Earlier accepted evidence, its hashes and migrations `001–011` are unchanged.

Limits: this is an owned disposable historical SQL profile. The cleanup API is
not an implemented periodic Controller process. Unified gate/use ledger,
production installation, scoped leases/HA, Kubernetes PEP/TLS, signed Witness
outcomes and kind delivery remain TARGET. SQL signature labels do not perform
cryptography. The DSSE primitive in separate `b9e5404` was accepted by Claude
(`6ba8a66`); it still does not establish I31 end-to-end.

Next: Claude repeats the current native runner and probes on the committed tree;
after acceptance, proceed to the typed signed Witness/kind path and experiment.
