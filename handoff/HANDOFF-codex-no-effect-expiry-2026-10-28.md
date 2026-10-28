# 012: expired authorization after proved no-effect (SE-03)

Branch `codex/attempt-session-20261026`. Functional diff against `8fe1d64`;
the intervening merge brings Claude's review `582482d` and its evidence only.
SE-02 and the preceding scope/ACL fixes were accepted by that review. This
follow-up implements SE-03 and is locally tested, pending independent acceptance.

The 010 projection returns Operation to active after `failed_no_effect`, allowing
a safely justified retry. A later authorization expiry must be able to end that
eligibility. `reject_expired_operation` now permits sent history only when every
such Attempt is terminal `failed_no_effect`. The history/current marker checks
retain their per-Attempt condition; a no-effect Attempt cannot hide another
UNKNOWN. The existing no-live-Attempt, active Operation, DB-clock expiry,
LOGIN/OID/scope, current epoch and CAS checks remain.

The refusal closes admission for the next reserve. It does not assert that the
previous Attempt was never sent: its `failed_no_effect` state, marker, proof and
journal are retained. The reason AuthorizationExpiredBeforeReserve applies to
that next reservation. No FSM edge, dispatch authority, GRANT or migrations
001–011 change. No new migration follows 012 in this slice.

New positive paths cover the existing receipt and Witness-metadata proof routes.
Both use the real scoped SQL APIs and proof trigger. They reach active after
no-effect, refuse a new Attempt after expiry, then reach
`rejected|true|AuthorizationExpiredBeforeReserve` and reject later attempts.
The exact Attempt row/journal remain unchanged and replay returns the original
refusal version. A separate mixed-history case keeps one previous no-effect
Attempt plus a new sent UNKNOWN; the API still refuses and Operation remains
indeterminate. No Kubernetes NotFound is treated as historical no-effect.
Witness evidence/signature validity here is SQL fixture metadata, not Ed25519.

`reject_any_dispatch` reinstates the old unconditional history check in both
projection and journal branches. It fails the named positive liveness oracle.
Removing the entire history check is an equivalent safety mutant only in the
current single-Effect profile, under the remaining no-live/active-Operation
guards. A second plan item is currently rejected (probe-012d, review 0305e88).
If multi-resource plans are introduced, one Effect may already have succeeded
while another has no Attempt and Operation remains active. The history check
then becomes essential: add a two-Effect oracle that kills its removal. The
current equivalent mutant is not counted as killed by a different error message. Both receipt and Witness RED cases on the immutable
8fe1d64 snapshot fail specifically with the original dispatch-history refusal.

Observed on PostgreSQL 18.6, the runner's pinned image ending `a647c`:

- Full native runner: exit 0, **90 cases, 16 named mutant kills, 4 installation
  checks, 21 unchanged outcome regressions and 12 expected RED probes**;
  541.07 s. Cleanup and source stability true.
- Focused new/adjacent cases: 6/6, including mixed UNKNOWN and live/marked
  refusals. Baseline `--no-effect-baseline` reproduces both SE-03 paths.
- Current-source gate: **11/11**, exit 0 on Go 1.27.3. Build/vet/gofmt/race,
  diagram/Replay and pinned historical checks pass. Go code and the diagram
  are unchanged; no live Go/PG suite or hosted GitHub CI run is claimed.

Commands from the committed tree:

```sh
python3 -I -B conformance/operationstore/postgresql/attempt_sessions.py --output /absolute/new/native
python3 -I -B scripts/check-aprime.py --output /absolute/new/gate
```

[Compressed evidence](NO-EFFECT-EXPIRY-codex-2026-10-28-evidence/) includes full
SQL sessions, commands, source snapshots/hashes, mutants, results and manifests.
Its archive was reopened and every included file hash verified. Earlier archive
dependencies stay in their original packets and are referenced by SHA-256.
Earlier packets and their acceptance hashes are unchanged.

Budget remains TARGET under the owner's variant 2 (`2e6c5ee`): no reserve-time
accounting or release/decrement is implemented, and fixture reservations remain
reserved. Runtime/PUBLIC/column use-fact writes are closed. The historical
bootstrap must not be rerun after 012, since it restores broad writer grants;
the native runner checks its own disposable catalogue, not an external DB.

Scope remains the historical SQL profile. Actual Witness cryptography, runtime
Controller/Executor/ObservationWitness, TLS/PEP and the kind experiment need their
own functional validation. The DSSE primitive `b9e5404` is independently accepted.
Next: acceptance of 012, integration of accepted branches, then the independent
ObservationWitness challenge/read/sign/submit path on kind.
