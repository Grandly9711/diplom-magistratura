# Floor reincarnation evidence — 08.11.2026

Base `17fcc948`, implementation `411f1026`. One Codex, implementation and
self-review. General/independent audit deferred by owner.

`live-qualified`: **15 checks PASS, cleanup=true**, **284/284** reported source
inputs match the recorded implementation Git revision. The manifest snapshots
those sources plus supplementary conformance, tests and contract inputs.
`prequalified-live` is an earlier 15-check PASS before the comparator refinement;
its prior service snapshot/hash is preserved separately, not asserted identical
to final source. Historical packets/SQL were not rewritten.

```sh
python3 -I -B handoff/FLOOR-REINCARNATION-codex-2026-11-08-evidence/verify-packet.py
```

This checks saved byte hashes, Git pins and recorded oracles. It does not run a
fresh lab or general audit. Full protocol/provisioning/limits are in
`conformance/floorrecovery/README.md`; narrative and next slice are in
`handoff/HANDOFF-codex-floor-reincarnation-2026-11-08.md`.

`root-checks`: Go 1.27.3 Debian Docker build/vet/test -race/gofmt exit 0;
**43 packages PASS / 2098 test pass events**, including **23 reincarnation
events**. One existing Groovy runtime test SKIP. `mutants-qualified`: six named
semantic RED, baseline/restored PASS, using disposable sources. Service/source
incarnation, fresh incarnation, exact receipt, post-install cancellation and
actual root crypto each have a guard-removal control. Build/setup failures are
not counted as detections. Before-framing/sort unit runs remain exploratory.

## Actual qualified path

Owned PG 18.6, kind/Kubernetes 1.37 and UBI OpenBao 2.7.2 produce one authorized
Create 201, Witness GET 404 and production outcome KMS Sign. Actual owned
SecurityOperator LOGIN fixtures drive outcome revoke/Witness suspect and the
existing purpose-root publishers. External identity issuance is not qualified.
Replicas=0/no workload Pods; image execution/rollout are not qualified.

One actual active five-enrollment `pg_dump -Fc` is restored twice using actual
`pg_restore`. Later deny heads/floors are independently retained. The old source
is disabled and catalog confirms allowConnections=false/sessions=0. New CA,
server SPKI and client keys are outside backup. Public-only prepare runs network
none with no cache/client key mount; install and confirm use separate scoped mTLS.
Exact external floors/roster and owner-permitted plan digest are mandatory.

Tests cover missing/stale records, no/substituted permit, partial SQL roster,
old LOGIN reuse, backward/equal-sequence fork, runtime restore/table-access denial,
non-RC and foreign service; late SQL failure atomicity; actual service-row lock
barrier observed through pg_stat_activity/pg_blocking_pids; old-incarnation denial;
new consumer forward recovery and sticky deny; recreated runtime/operator OIDs;
actual cutover COMMIT response loss with no result/retry and explicit exact confirm.

Two live installed SQL removals produce named assertions for the exact permit
(an old active seed is accepted only under mutation) and current incarnation.
The mutant write is rolled back, original SQL restored and refusal reconfirmed.
Qualified outputs include 19 recovery tool processes and 17 fenced consumers;
all error stdout is empty, baseline valid absence remains exit 3/CISuccess=false.
Administrative exit 0 is never CI authorization. Full stage/results are in
restoreEvents, restoreFaults, controls, recoverySessions, recoveryProcesses,
fencedProcesses, final and public plan/head artifacts.

## Self-review provenance

`failed-live-1` is a test harness method/config dictionary collision;
`failed-live-2` exposed misuse of the existing strict decoder's struct-only root
contract. Both are failed runs with cleanup=true, not acceptance. Before sources
are saved. The shared decoder was not weakened: a versioned Retained object was
introduced. `framing-red` applies the old bootstrap source via overlay to the
actual public-file/root bootstrap regression; its named test fails. The SAME
regression passes in `framing-green` and final root tests; array, foreign version,
duplicate key and null refuse. This is semantic functional RED/GREEN, not a
compilation/fixture failure and not a claimed crypto vulnerability.

`framing-overlay-setup-failure` (wrong Docker mount position) and
`cutover-sql-smoke-setup-failure` (omitted explicit psql database) are retained
setup failures and never semantic detections. Corrected `sql-smoke` and
`cutover-sql-smoke` pass on owned network-none PG and remove their volumes.
These SQL smokes are not TLS/crypto assurance by themselves.

`cleanup.json` independently checks unique labels/networks and temporary stand
roots across all four live attempts and the owned SQL smokes. Shared tools/images/
Go caches remain. Public runtime PEMs are parsed by actual OpenSSL Docker commands
in `public-material.json`; no live private key/token/unseal/kubeconfig/executable
or raw secret audit is retained. Dump bytes stayed in temporary memory; their
hash/size, table-of-contents and public head snapshots are saved. Source seeds and
malformed refusal-test literals are test source, not live credentials.

The operator, exact latest external floors/complete fixed roster, permit and new
incarnation/transport pins/key custody must survive independently. Restoring all
of those alongside DB can recreate old trust. Old primary/clone fencing, physical
restore/PITR, HA/failover, changed enrollment, active restoration/root rotation,
current unseen revocations and recurring network refresh remain outside this
profile. General gate/govulncheck/general or independent audit were not run.
