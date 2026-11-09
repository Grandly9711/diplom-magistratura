# Qualified Pod terminal consumer — 10.11.2026

Code: `bbab1875706149f3dc93494cf8d499d80cd4f441`, base: `b2371008`.
One Codex, self-review and local commits; general audit remains deferred.
[Evidence packet](POD-FINALIZATION-codex-2026-11-10-evidence/README.md).

## Implemented boundary

New026 and separate `aprime-pod-finalize` consume the selected
`qualified_present_pod/v1` proof for Create-only `verifying -> succeeded`.
This records independently verified intended state at observation. Causal
authorship remains unknown. The receipt is historical DB metadata; it grants
no active ResourceBinding, owned Update, effect retry, hold/budget release,
external CI attestation or KMS authority. Existing v1 outcome refuses v2.

Authorize compares the full independently retained CI/intake/plan/body against
immutable admission data and the exact selected head/proof. Actual Witness DSSE,
native v2 Pod projection/defaults/UID graph, key/epoch/time, current independent
head and signed platform qualification are verified. Actual qualification's
physical cluster and control domain must equal the retained CI pins. Matching
CI and DB copies alone cannot establish that physical binding. Expected prior
UID and active binding must be absent; no annotation-based adoption occurs.

Finalize uses a new primary READ COMMITTED transaction, admitted parent locks,
NO KEY UPDATE Attempt, current round/trust/store/fence/lease and selection CAS.
It repeats actual crypto/currentness and exact CI/plan checks under those locks.
The authorization privately retains the same command and proof binding. Only
the exact same still-current binding may complete. Separate primary inspector
clock and finalizer connections prevent nested ledger transactions.

A new explicit `pipeline_pod_finalizer` capability is required alongside024
Controller LOGIN/OID/purpose/scope enrollment. Existing roles receive no automatic
membership. Finalizer cannot write selections, access raw tables/owner role,
sign or mutate Kubernetes. The strict bootstrap rejects Kube/signing config.

The qualified row records the current transaction ID; a historical row cannot
authorize a later transition. Qualified proof, terminal Attempt, existing journal,
Operation projection and immutable original receipt commit together. Deferred
journal/receipt constraints prevent an orphan proof. Late receipt failure rolls
all state back. SQL001–025 files, old signed frames/goldens and formal model are
unchanged.026 replaces the004 verdict guard with its literal original body plus
one explicit preceding alternative for this exact qualified transition; the
live runner checks literal preservation of all old predicates.

Lost COMMIT acknowledgement returns no confirmed receipt. The separate
`aprime-pod-finalization-read <config> <command-id>` performs scoped stable-ID
recovery, labels the result Historical and returns the original immutable
receipt even after revocation. It does not reapprove current trust; missing
lookup does not prove rollback. No automatic resubmission/reopening is added.

## Trust limits

PostgreSQL checks metadata, tuples, currentness and privileges, not Ed25519.
The live adversarial case deliberately calls the allowed SQL API directly with
an authorized finalizer credential: it can record false DB `succeeded` for
wrong-key bytes. This is explicitly `trustedOutcome:false`, with zero binding
and zero outcome attestation. The real Go runtime and separate OpenSSL both
reject those bytes. A stored finalization row or terminal state must never
replace independent proof verification by a future external attester.

Primary and independent-head PostgreSQL authorities have no shared atomic
transaction. Checks are fresh at use, not a distributed lease against later
revocation. A future v2 outcome/freeze/sign consumer must independently resolve
and verify exact raw proof, retained CI/plan and current authority at its own
boundary. This slice does not authorize signing from the DB receipt.

## Tested

`live-02`:17 checks PASS on real001–026 OperationStore, separate policy-head
PostgreSQL18.6, kind0.33/Kubernetes1.37.0, containerd2.3.4/Cilium1.20.4, Debian
Go1.27.3 and OpenSSL3.5.7. Only cached pinned Docker assets were used. No Alpine,
download, user cluster or real KMS was used. Cleanup and source pins are true.

- Five actual Executor v2 Creates and48 independent Witness GET/List responses,
  six correct signed Pod bundles with exact byte/UID/head/qualification linkage.
- Retained CI, plan, version, non-finalizer role, RC, raw-DML and owner refusals.
  New selection and signed round invalidate already authorized completion.
- Actual late receipt insert failure rolls proof/state/journal/projection back.
  A multi-connection PG/TLS proxy observes backend terminal COMMIT and withholds
  its completion: CLI emits no receipt, stable command lookup recovers version4,
  Operation version2, and replay cannot reopen or append another terminal event.
- Competing opaque authorizations produce exactly one proof/receipt/event. A
  queued issuer visibly waits on a server lock, then refuses the closed Attempt.
  Independent head/key revocations between Authorize and Finalize refuse writes.
- Historical scope and recreated LOGIN/OID refuse; original receipt remains
  exact after head revocation. Two SQL predicate removals produce named actual
  wrong-CI success/scope leak and restored refusal. Mutant context success is
  rolled back. The untrusted DB-only assertion is separately identified above.
- Every recorded state retains hold1 and zero ResourceBindings/outcomes.
  Two legitimate completions each have one qualification, receipt and terminal
  journal row. Refused/rolled-back cases retain verifying/version3 and
  indeterminate/version1 with none of those rows.

Five copied-source Go controls require full GREEN → named semantic RED → full
restored GREEN: retained CI, selected byte pair, locked reassessment, version
overflow and physical cluster binding. Each final GREEN has4 tested packages/
546 test PASS. Previous four selector and five Pod controls pass on the same
suite. Actual previous selection live regression also passes14 checks, two
Creates/40 reads/five bundles and seven records across two DBs6+1. These prove
the named detections, not complete coverage or independent acceptance.

Final full build/vet/gofmt/race, three evidence suites and five nested module
vets pass. Root race:47 tested packages/2486 test PASS/zero FAIL; existing Groovy
SKIP. The whole gate remains exit1 solely because historical Git tree
`45512a800a3db5471acf5e532b513176fa11b4a1` is absent. This slice does not claim
fresh execution of all historical PG baselines or real v1 KMS.

Separate Python manual DSSE PAE/OpenSSL verifies13 saved positive Pod envelopes,
three trust bundles and the wrong-key refusal using the key from the verified
trust bundle. Packet binds646 source files to the code commit plus three cached
tool inputs. The manifest is unkeyed consistency evidence, not authenticated
provenance. Checker controls inject rehashed Go FAIL, cleanup=false and wrong
source hash and require each RED followed by restored GREEN.

## Self-review and retained failures

Reviewed authority/capability separation, immutable inputs, exact byte pairing,
CI-to-qualification physical binding, currentness/deadlines, lock order and CAS,
transaction-bound proof, journal/receipt atomicity, uncertain COMMIT recovery,
old-profile refusal and the untrusted SQL boundary. No general audit is claimed.

Self-review added two adversarial cases with identically altered CI and DB
cluster/domain copies. The original implementation incorrectly authorized both.
`context-red-01` preserves those actual named failures. The fix compares the
actual verified qualification against independent retained pins; `unit-02` and
the physical-context mutation cycle establish final GREEN and named sensitivity.

`live-01` remains false with cleanup/source pins true: terminal COMMIT persisted,
but recovery failed because a SQL USING join encountered ambiguous `plan_id`.
The fix names both plan references explicitly. Four production snapshots match
that failed run; the fifth snapshot records the subsequently added context
counterexample tests. `live-02` successfully recovers the original receipt.
No failed evidence is relabeled or replaced, and no predicate/TTL is loosened.

`checker-controls-01` is also preserved false: its source-hash fault was refused
at the earlier current-gate binding check, while the helper expected the later
current-file diagnostic. Its original helper snapshot is retained. Correcting
only that expected message yields the complete `checker-controls-02` sequence.

## Next safe slice

Define an explicitly versioned v2 terminal outcome preparation/immutable payload
freeze, then KMS signing and offline/current verification. That consumer must
reverify exact selected raw Pod proof and independently retained CI/plan/current
trust, including the false DB `succeeded` case. Decide ResourceBinding/owned
Update policy separately; production qualification, restore, root custody and
the wider architecture acceptance remain open.
