# Independent checkpoint floor

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The consumer compares the local checkpoint sequence and digest with a separate PostgreSQL primary. It confirms progress on both copies before releasing the result.

**How to interpret the result**

A restored older file or a different digest at the same sequence requires recovery from a confirmed record.

**Objects and fields**

| Element | How to read it |
|---|---|
| Assessment time and purpose | Assessment time, key purpose and the status stream constrain the verdict. The same report can have different verdicts at different times. |
| Revision and checkpoint | Revision and digest jointly identify accepted state. A current-trust claim also depends on freshness and revocation status. |

Implementation · [fence.go · New](../../internal/aprime/application/checkpointfence/fence.go#L76)

Check or fixture · [check.py · main](check.py#L142)

[Definitions](../../docs/wiki/entities.en.md#checkpoint) · [Algorithm](../../docs/wiki/workflows.en.md#trust) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -buildvcs=false -count=1 -run '^TestFloor' ./conformance/observationmatch
```

<a id="record"></a>

<a id="independent-consumer-floor-authority"></a>

## Independent consumer floor authority

The online `aprime-checkpoint-fenced` profile requires a fresh exact checkpoint from an independently provisioned PostgreSQL primary. The authority has separate storage, service/incarnation identity, CA and scoped client credentials from the consumer cache/config and the producer operation store. Restoring the cache and its old config together cannot restore this independent head. An older config Floor is only a minimum; equality to the freshly read head is mandatory.

```sh
aprime-checkpoint-fenced verify <config> <expected> <outcome>
aprime-checkpoint-fenced adopt <config> <purpose> <publication>
aprime-checkpoint-fenced recover <config>
```

`verify` retains the existing full root/outcome/Witness/independent expected context validation. Valid absence exits **3** with `Outcome.CISuccess=false`; `adopt` and `recover` exit 0 for administrative persistence only. Errors exit 1 with empty stdout; usage exits 2. Purpose is explicitly `outcome_attestation` or `observation_witness`. No fresh authority or no exact match means refusal.

<a id="operator-provisioning"></a>

### Operator provisioning

Use `bootstrap/checkpointfence.Config`: `Consumer` is the existing strict [outcomecurrent config](../outcomecurrent/README.en.md), and `Authority` contains UUID `ServiceID`, UUID `IncarnationID` and `Database` with explicit IP `Address`, `Port`, `Name`, `User`, and `TLS` (`CAFile`, `CertificateFile`, `KeyFile`, `ServerName`, `LeafSPKIDigest`). No DSN, password, PG environment settings, service/passfile, DNS failover or insecure fallback is accepted. The TLS client private key authorizes only its floor capability; it is not a signing root, KMS, Kubernetes or producer database credential.

Install `sql/checkpointfloor/001_independent_floor.sql` on an owned quiescent independent primary. It is not operationstore migration 023. The operator provisions a service/incarnation, an immutable checkpoint/enrollment, the initial exact canonical head/history/pointer, and separate writer and recovery LOGINs. Bind actual LOGIN name **and role OID**, service/incarnation and enrollment in `floor_core.principals`; grant the corresponding `aprime_floor_writer` or `aprime_floor_recovery` group. The fixture's `stand.py` shows the complete owned setup. Runtime has no enrollment, reset, delete or direct-table write API.

The initial public head must already be valid under independently pinned roots, stream identity and active baselines. Use `trustcheckpointfile.Codec.EncodeHead` for exact bytes (typed Go JSON with UTC CheckedAt) and SHA-256, not JSONB output, JCS or formatted-file hashing. Existing Linux cache requirements still apply: 0700 directory and 0600 regular head/lock owned by the process UID. Missing state never initializes. Enrollment, roots, clock, path ancestors and owner are trusted.

<a id="commit-and-recovery-protocol"></a>

### Commit and recovery protocol

A normal operation holds the local flock, reads the pinned writable primary in READ COMMITTED, requires exact cache sequence/digest equality, runs actual core validation, and commits a remote CAS against previous sequence **and digest**. It then persists the local head with file fsync, rename and directory fsync. The exact CAS response, saved bytes and a fresh post-persistence authority read must agree before a result. The core checks time again after I/O. Each confirmed assessment advances checkpoint sequence; signed revision/epoch remain separate.

Remote COMMIT precedes local persistence. A lost reply, process crash or local write failure may leave the authority ahead, but grants no result. Normal use refuses that gap. `recover` requires the independently enrolled recovery LOGIN; it reads public bytes, verifies actual root signatures/identity and clock through the existing core, and installs the current head forward into the existing cache. It reconfirms authority afterward. Equal-sequence forks, local-ahead heads, foreign enrollment and invalid signatures refuse. Recovery cannot advance or reset the authority, cannot restore active trust, and grants no outcome clearance.

SQL additionally enforces immutable history, CAS, stream identity, nondecreasing time/epoch/revision and deny severity, exact equal-revision envelopes and no active refresh. SQL structural checks are not signature verification. A stolen writer credential may poison availability with invalid signed data; every actual use/recovery still requires crypto. It cannot clear a retained deny by submitting an older valid active state. The authority is a fresh point-in-time fence, not a promise that no other consumer advances it after the final read.

<a id="qualification-and-limits"></a>

### Qualification and limits

```sh
go test -buildvcs=false -count=1 -run '^TestFloor' ./conformance/observationmatch
python3 -I -B conformance/checkpointfloor/mutate.py --output <new-directory>
python3 -I -B conformance/checkpointfloor/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
```

The owned Docker profile uses Debian Go/PostgreSQL and UBI OpenBao, actual PG/kind/KMS outcome production, actual SecurityOperator events and root-file publishers. Runtime floor clients mount public inputs plus only their scoped mTLS credential. A separate primary/CA/network/data volume survives producer shutdown. Replicas=0/no workload Pods; image rollout is not qualified.

Checks cover active positive controls and bad TLS/enrollment, cache rollback above an old minimum, cache plus config rollback after deny, separate recovery permissions, actual SIGKILL after remote COMMIT before local persistence, losses of all three COMMIT responses through a TLS proxy, late SQL failure rollback, recreated LOGIN/OID refusal, outage without fallback and primary restart. A live SQL CAS guard removal must trigger a named semantic failure, then restored SQL must refuse again. Six Go controls separately remove service/incarnation pins, exact cache equality, confirmed CAS response, final equality or actual recovery root verification. Build/setup errors are not semantic detections.

The Go tests use real signatures/files and explicitly modeled authority timing; the local-write failure test removes directory write permission after modeled remote COMMIT. It is not a disk or power-loss experiment. Actual SQL/driver/TLS and process-loss properties belong to the live profile.

The authority primary, storage, operator and identity are trusted independently of consumer rollback. Rollback/cloning of that authority itself is outside this profile; backup restoration needs a separately anchored incarnation protocol. No multi-host HA, recurring network publication/refresh worker, new-root/key rotation, active restoration or globally unseen revocation guarantee is supplied. Historical public-only commands keep their separate contracts. Work and self-review are by one Implementation; general/independent audit remains deferred.
