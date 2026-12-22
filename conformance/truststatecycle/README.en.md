# Following signed trust-state updates

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The worker retries publication or reads within a time budget. The consumer binds the response to its enrolled stream and checks revision progress.

**How to interpret the result**

HTTP completion, adoption of a publication and issuing a current-trust verdict are separate observations.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [service.go · Valid](../../internal/aprime/application/truststatecycle/service.go#L34)

Check or fixture · [check.py · main](check.py#L157)

[Definitions](../../docs/wiki/entities.en.md#feed) · [Algorithm](../../docs/wiki/workflows.en.md#delivery) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -race -buildvcs=false -count=1 ./conformance/truststatecycle
```

<a id="record"></a>

<a id="bounded-v2-deny-convergence-workers"></a>

## Bounded v2 deny convergence workers

Two explicitly selected finite administrative workers supervise the existing v2 protocols. They are separate processes with separate credentials:

```sh
aprime-pod-trust-state-publish-until <publish-cycle-config>
aprime-pod-trust-state-follow <follow-cycle-config> <purpose>
```

`PublishConfig`: Version `aprime-pod-trust-state-publish-until/v2`, `Policy` and `Publisher` (existing `truststatepublish.PodConfig`). `FollowConfig`: Version `aprime-pod-trust-state-follow/v2`, `Policy` and `Fetch` (existing `truststatedelivery.PodFetchConfig`). Nested profiles stay explicit v2; unknown fields/implicit profile switching refuse. Policy fields are `MaxAttempts`1..16, `DelayMilliseconds`1..5000, `MaxElapsedMilliseconds`1..30000 and `AttemptMilliseconds`1..15000, no larger than the total window.

The publisher reopens one scoped mTLS connection per attempt and re-enters the original exact freeze/confirmed COMMIT/sign/accept/install protocol. Pending, blocked or unavailable state may be retried only within the invocation's finite policy. Every retry reconfirms source/root/delegation/current locks. A lost COMMIT reply can converge through the same immutable bytes, without a new source event or renewed TTL. The first confirmed current deny ends the invocation. The publisher cannot grant effects, read/write a consumer floor or issue active state. Root private files retain their existing separate operator custody.

The follower retries complete-body acquisition only. HTTP still makes one fresh pinned mTLS GET per call, no hidden retries, redirects, decompression, connection reuse or ambient authority. No floor connection is opened during transfer retries. Once a complete body reaches actual v2 adoption, every rejection, cancellation, late/uncertain result or lost COMMIT is terminal. There is no second fetch/adoption or automatic recovery in that invocation, even with remaining attempts/time. Explicit separately authenticated read-only recovery remains an operator action. An active baseline is not silently refreshed/waited through; adoption rejects it. A first unseen expired deny refuses; exact already-known deny replay retains its original signed window after expiry. A subsequent source event needs a new job.

Clock samples, per-attempt remaining budget and post-diagnostic completion times are checked exclusively. Cancellation interrupts waits and child network contexts. Ports remain cooperative; this is not a hard real-time guarantee for a blocked trusted filesystem/output writer or an external process. No background task or persistent scheduler continues after completion/failure. SIGTERM/interrupt exits without a completed result. Supervision/restart/availability policy outside one finite invocation remains deployment work.

Ordered JSON progress is advisory stderr; failed attempts remain visible if a later safe retry succeeds. Stdout contains one final confirmed administrative result only. Error exits1 with no final result; usage exits2. Exit0 never means workload readiness, globally latest trust or CI success. Root signatures, floor, original expected CI context and current-head checks remain the independent consumer's responsibility. Diagnostic failures stop work; stored denies are not rolled back if later reporting fails. The live primary and independent floor use separate owned Docker tmpfs data mounts (4GiB/1GiB limits); private runtime scratch is0700 under /tmp. Actual COMMIT/re-read across reply loss is tested, power-loss durability is not. No signed profile, SQL001–029, historical packet or one-shot default is changed.

Go tests are explicit clock/capability/uncertain-write models, not crypto/PG/TLS proof. Five controls require copied-source GREEN→named RED→restored GREEN. The live profile composes one real Executor/Witness/KMS producer and actual publisher, feed and independent floor, using cached Debian/UBI Docker assets only. It checks pending-event convergence, feed recovery before adoption, actual one-time COMMIT reply losses with a new publisher connection, terminal follower uncertainty, explicit floor recovery, cancellation/exhaustion and actual expiry. General and independent audit remain deferred; work/self-review are solo.

```sh
go test -race -buildvcs=false -count=1 ./conformance/truststatecycle
python3 -I -B conformance/truststatecycle/mutate.py --output <new-directory>
python3 -I -B conformance/truststatecycle/mutate_cli.py --output <new-directory>
python3 -I -B conformance/truststatecycle/check.py --output <new-directory> \
  --kind <cached-kind> --kubectl <cached-kubectl> \
  --kind-subnet <owned-subnet> --cilium-manifest <cached-manifest> \
  --oci-directory <cached-oci>
```
