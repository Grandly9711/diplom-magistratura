# Current trust after revocation

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The consumer verifies a deny publication and persists the accepted checkpoint. For a later query it evaluates evidence age and key status at the assessment time.

**How to interpret the result**

After restart compare the persisted revision and decision. Protection against restoring an old file requires a separately persisted floor.

**Objects and fields**

| Element | How to read it |
|---|---|
| Assessment time and purpose | Assessment time, key purpose and the status stream constrain the verdict. The same report can have different verdicts at different times. |
| Revision and checkpoint | Revision and digest jointly identify accepted state. A current-trust claim also depends on freshness and revocation status. |

Implementation · [service.go · InspectCheckpoint](../../internal/aprime/application/outcomecurrent/service.go#L27)

Check or fixture · [check.py · main](check.py#L128)

[Definitions](../../docs/wiki/entities.en.md#checkpoint) · [Algorithm](../../docs/wiki/workflows.en.md#trust) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -buildvcs=false -count=1 -run '^TestCurrent' ./conformance/observationmatch
```

<a id="record"></a>

<a id="persistent-public-consumer-checkpoint"></a>

## Persistent public consumer checkpoint

This slice adopts the existing signed deny publications and prevents a normal process restart/old caller config from discarding already accepted revocation. It uses only public files, a writable checkpoint and process wall clock. There are no DB/KMS/Kubernetes credentials, root private keys or network fetches.

`aprime-trust-state-adopt <config.json> <purpose> <publication.json>` selects `outcome_attestation` or `observation_witness` explicitly. Root/scope/key/bundle come from independent enrollment. The publication's unsigned State/Anchor/Source never select trust. Only a fresh actually signed deny may advance a stream; active refresh/restoration and new-key/root enrollment are separate protocols. Equal revision requires the same exact envelope; epoch/revision cannot decrease and revoked cannot weaken to suspected. Known deny replay after expiry confirms durability, preserving the SAME signed IssuedAt/NotAfter/envelope. It never restores active trust. Success exits 0 for administrative adoption only.

`aprime-outcome-verify-current <config.json> <expected.json> <envelope.json>` uses wall-clock samples under the checkpoint lock, actual root/outcome/Witness crypto and the existing full independent CI/subject/target/proof validation. It persists sequence/time and reconfirms the exact prepared head before output. Time is checked again after durable I/O. Valid absence gives JSON containing `Outcome.CISuccess=false`, `Outcome.AsOf`, `Outcome.ValidUntil`, plus `Checkpoint`, and exits **3**. Error exits 1 with empty stdout; usage exits 2. No supported verification input gives CI success exit 0. This is knowledge at the recorded time/checkpoint, not a globally latest trust or Kubernetes assertion.

<a id="provisioning-and-restore-boundary"></a>

### Provisioning and restore boundary

The operator first provisions two independent roots, original signed active states and authority/Witness bundles outside candidate data. Use the strict `bootstrap/outcomecurrent.Config` schema:

- `CheckpointDirectory`, `Floor`, exact `Scope`, independent maximum snapshot age (1..30000 ms) and evidence age policy;
- `Outcome`: `AuthorityFile`, `BaselineFile`, `RootPublicKey` path, independent `Authority` and `State` anchors;
- `Witness`: `TrustFile`, `TrustDigest`, `BaselineFile`, `RootPublicKey` path, independent `State` anchor.

There is **no AsOf field** or credential/endpoint discovery. Unknown fields, aliases/nulls and inline public-root bytes refuse. The explicit historical `aprime-outcome-verify` command retains its separate point-in-time contract.

Preprovision a trusted 0700 directory with 0600 regular `lock` and `head.json`, owned by the process UID, without leaf symlinks/hard links. The v1 head has fields `Version="aprime-consumer-checkpoint/v1"`, UUID `CheckpointID`, UUID `EnrollmentID`, positive `Sequence`, UTC `CheckedAt`, and standard-base64 `OutcomeEnvelope` / `WitnessEnvelope`. Initial envelopes are the independently pinned active baselines. Missing/corrupt state never initializes or repairs itself. Initial provisioning, path ancestors, filesystem and owner are trusted; only Linux is qualified.

`Floor` contains the same checkpoint/enrollment IDs, minimum `Sequence` and exact canonical `Digest` at that sequence. Use `trustcheckpointfile.Codec.HeadDigest`: Go v1 typed struct JSON with CheckedAt normalized to UTC, not JCS or raw formatted file hashing. The actual provisioning example is in `check.py`.

Retain a returned adoption `Floor` or verification `Checkpoint.Floor` independently of the checkpoint directory, then put it in trusted bootstrap for subsequent invocations. A restored head below that minimum or an equal-sequence different digest refuses. Every confirmed assessment advances the local sequence; this counter is separate from signed snapshot revision and domain epoch. Old bootstrap floors remain lower bounds and cannot clear a deny in the current directory.

Restoring BOTH the directory and its external floor cannot be detected by local files. Restoring an unseen revision above an older retained floor is also outside the guarantee. The live profile explicitly demonstrates the both-restored boundary while old active snapshots remain fresh. Keep the floor in a different rollback domain; this slice supplies a receipt, not a remote/TPM monotonic service. New enrollment/root rotation, external floor distribution and recurring refresh need their own protocol. Root-holder compromise is outside this protection.

<a id="persistence-and-failures"></a>

### Persistence and failures

Actual `flock` serializes processes through crypto and fsync/rename/directory-fsync. The prepared next head must match the store reply's digest. No result is issued after stale replies, uncertainty, backward clock or expiry during persistence. Already persisted deny is never undone because output or later verification failed. Adoption is independent of outcome validity and companion-state freshness; cryptographically invalid stored checkpoint data refuses implicit repair.

The signed state window is unchanged by replay or checkpoint CheckedAt. Every use actually authenticates stored envelopes; cached flags are not crypto assurance. An expired known deny remains denied, while an unknown expired candidate cannot be adopted. Clock integrity beyond the saved high-water mark is an assumption.

<a id="qualification"></a>

### Qualification

```sh
go test -buildvcs=false -count=1 -run '^TestCurrent' ./conformance/observationmatch
python3 -I -B conformance/outcomecurrent/mutate.py --output <new-directory>
python3 -I -B conformance/outcomecurrent/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
```

Unit tests reuse actual root/Witness/ECDSA signatures and the real file adapter. Clock/reply-loss wrappers are labeled models. Self-review's stale reply regression has an actual semantic RED before correction and GREEN afterward. Ten disposable rule controls require named semantic failures, baseline PASS and restored PASS.

The owned Docker profile produces one actual PG/kind/OpenBao outcome, drives actual SecurityOperator events and existing purpose-specific publisher processes, then runs public-only current consumers with `--network none`. It tests actual process restarts, OS flock between two consumer processes, SIGKILL **after confirmed file+directory fsync**, independent retained restore floor, strict config, actual 30-second expiry, known expired deny replay, and a compiled CLI exit-policy mutant. Producer services stop before final consumer checks. Source operator calls are owned psql LOGIN fixtures; external operator identity issuance is not qualified. Replicas=0 and no workload Pods: image execution/rollout are not qualified.

No claim covers crash/power loss during rename or fsync, actual injected disk failure, network distribution, current unseen revocations, host clock compromise or whole-state/floor rollback. The general/independent audit remains deferred.
