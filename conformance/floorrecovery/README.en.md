# Restoring the checkpoint authority

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

Before cutover the operator quiesces writes and matches the enrolled roster to independently retained heads and floors. The new incarnation receives its own identities.

**How to interpret the result**

Check the entire roster, incarnation and exact digests. A recovery receipt is administrative evidence and cannot certify current trust in an outcome.

**Objects and fields**

| Element | How to read it |
|---|---|
| Assessment time and purpose | Assessment time, key purpose and the status stream constrain the verdict. The same report can have different verdicts at different times. |
| Revision and checkpoint | Revision and digest jointly identify accepted state. A current-trust claim also depends on freshness and revocation status. |

Implementation · [service.go · Prepare](../../internal/aprime/application/floorrecovery/service.go#L85)

Check or fixture · [check.py · main](check.py#L201)

[Definitions](../../docs/wiki/entities.en.md#checkpoint) · [Algorithm](../../docs/wiki/workflows.en.md#trust) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -buildvcs=false -count=1 -run '^TestReincarnation' ./conformance/observationmatch
```

<a id="record"></a>

<a id="quiescent-floor-authority-backup-recovery"></a>

## Quiescent floor-authority backup recovery

This slice restores a fixed complete consumer roster from an older logical floor DB backup using independently retained exact public heads/floors, a new incarnation and fresh transport/runtime identities. It is an owner-assisted cutover. The backup does not determine which head is latest.

```sh
aprime-floor-recovery export <read-only-floor-config>
aprime-floor-recovery prepare <restore-config> <retained-records>
aprime-floor-recovery install <restore-config> <retained-records>
aprime-floor-recovery confirm <restore-config> <retained-records>
```

Exit 0 is administrative export/plan/persistence only, never outcome verification or CI success. Validation, authority and COMMIT uncertainty errors exit 1 with empty stdout; usage exits 2. Normal fenced verification still uses the existing `aprime-checkpoint-fenced` command and valid absence exit 3/CISuccess=false.

<a id="external-recovery-inputs-and-operator-sequence"></a>

### External recovery inputs and operator sequence

1. Quiesce all writers. Using each enrollment's read-only floor credential, export its current head, actually verify roots and reconfirm exact remote equality. Independently retain the complete fixed roster and exact latest `Floor` per head outside both authority and consumer rollback domains. The exported records contain public data and are not themselves signed receipts or proof of global latest state. Establishing backup/anchor completeness and operator custody is a trust assumption.
2. Fence the old primary and existing sessions. Restore only an owned/quiescent target. Install floor SQL 001 then 002, or restore a dump already at 002. The initial current pointer must be unambiguous. For a newly provisioned service after migration, the owner also provisions `service_heads`; runtime never does so. The current slice requires the enrollment set to remain fixed across the backup interval; changed/missing roster needs another protocol.
3. Provision a fresh, nonreused incarnation, CA/server SPKI and separate runtime writer/recovery LOGINs with fresh names/OIDs and client keys. Keep transport key custody outside DB backup. Remove old transport access before enabling clients. Mint no new outcome/Witness signing root and perform no active trust restoration. The owned profile uses a new CA and server/client keys.
4. Independently provision strict `bootstrap/floorrecovery.Config`: `ServiceID`, `PreviousIncarnationID`, `NextIncarnationID`, `Enrollments` and `Database`. Each enrollment has `Consumer` with original public roots/baselines and the EXACT retained `Floor`, empty `CheckpointDirectory`, and fresh `Writer` and `Recovery` names. `Database` supplies explicit IP `Address`, `Port`, `Name`, `User` and pinned `TLS` options. No DSN, password, PG environment settings, service/passfile, DNS failover or plaintext is accepted.
5. Supply a strict object `{"Version":"aprime-floor-retained/v1","Records":[...]}` containing exported `checkpointfence.Record` as `retained-records`. `prepare` needs public config/roots/records only; it opens no network, cache or private credential. It checks the complete unique set, exact external floors, actual root signatures, identity and clock, and emits `{PlanDigest, Plan}`. Entries are sorted and each Body is standard-base64 exact canonical Go head JSON. The digest hashes canonical typed Plan bytes, not pretty output JSON or the whole wrapper file.
6. The trusted owner registers the separate restore LOGIN/OID and service in `floor_core.restore_principals`, grants `aprime_floor_restore`, and inserts the prepared exact digest/old/new identities into immutable `floor_core.restore_permits`. Runtime writer/recovery and restore credentials cannot enroll themselves, mint permits, edit history or reset identity. This independently authorized digest prevents a stolen restore credential from substituting an older valid active seed. It is not a candidate flag.
7. `install` repeats actual-root/exact-floor preparation, then uses only the scoped restore mTLS credential. SQL compares the current incarnation under exclusive lock, exact permit, complete fixed set, forward sequence/time/state, exact equal-sequence bytes and fresh least-privileged runtime LOGIN/OIDs. It seeds all new-scope heads/grants, immutable cutover receipt and current pointer in one primary READ COMMITTED transaction. Old scope/history remain retained and old runtime calls refuse after the pointer switches.
8. Pin the new incarnation/transport and retained floors in current consumer configuration. If a local cache is behind, normal use refuses until explicit read-only cache recovery authenticates and installs the retained head forward. Recovery/adoption do not grant outcome freshness or CI clearance.

A lost `install` COMMIT gives no receipt and no automatic retry. A repeated install refuses once the old incarnation is retired. Explicit `confirm` prepares the SAME exact plan from external inputs and returns only its immutable cutover with matching digest and current pointer, after confirmed read COMMIT. Wrong, uncommitted or superseded plans refuse; confirmation performs no writes.

Every normal read/CAS/cache-recovery API holds a shared current-incarnation row lock to COMMIT. Cutover takes that row exclusively before child-head locks, so it cannot overtake an old SQL transaction. This is a DB transaction barrier; a consumer output remains point-in-time and may be delivered after a later cutover. Old primary/network/session fencing is an operator responsibility.

<a id="qualification"></a>

### Qualification

```sh
go test -buildvcs=false -count=1 -run '^TestReincarnation' ./conformance/observationmatch
python3 -I -B conformance/floorrecovery/mutate.py --output <new-directory>
python3 -I -B conformance/floorrecovery/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
```

The owned Docker profile reuses actual PG/kind/OpenBao outcome production and SecurityOperator events/publishers. It dumps an active five-enrollment authority with actual `pg_dump -Fc`, retains later signed deny heads, disables source DB connections/terminates its sessions, restores the old dump twice using actual `pg_restore`, and rotates transport to a new CA/server SPKI. Public-only plan preparation runs with network disabled and no client key/cache mount. Install and confirmation use separate scoped mTLS operator credentials.

Negative cases cover missing/stale exports, no exact permit, incomplete roster, old LOGIN reuse, backward/equal-sequence fork, ordinary writer restore denial, permit table access, actual late SQL failure rollback and LOGIN/OID recreation. Actual `pg_stat_activity`/`pg_blocking_pids` proves cutover waits for an old shared incarnation transaction until COMMIT. Live installed SQL removals must trigger named assertions for the exact permit and current incarnation, then restore the original functions and refuse again. A real TLS proxy loses the cutover COMMIT response; no receipt/retry occurs, and explicit exact confirmation reconciles it.

Go tests use actual root signatures and file persistence; installer reply loss, stale receipts, cancellation and clock are explicitly models. Six disposable Go controls remove service/incarnation binding, fresh incarnation, exact receipt, post-install cancellation or actual root crypto; each must fail its named semantic assertion, with baseline/restored PASS. Build/setup failures do not count as detections. No second agent/general audit is used.

<a id="limits"></a>

### Limits

The external exact floors/roster, restore permit, new incarnation/transport pins, operator/key custody, process clock and filesystem remain trusted. Restoring all of those with the DB can recreate old trust; automatic whole-world rollback recognition is impossible here. A current old-authority clone with old private keys/old config is outside the guarantee unless the operator fences it. This slice supplies a conditional controlled recovery protocol, not automatic backup freshness discovery, physical/PITR restore, multi-primary/HA failover, enrollment changes, root/key rotation, active refresh/restoration or global unseen revocation protection. Runtime SQL metadata never substitutes for actual signature checks.
