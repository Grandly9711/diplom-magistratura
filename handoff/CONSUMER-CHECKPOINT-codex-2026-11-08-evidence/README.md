# Consumer checkpoint evidence — 08.11.2026

Base `00311300`, implementation `0c5fdf44`. One Codex, self-review only;
general/independent audit deferred by owner.

Final `live-qualified`: **10 checks PASS, cleanup=true**, **266/266** reported
source inputs match implementation Git bytes. `manifest.json` includes 338
current source snapshots (reported runtime inputs and supplementary test/Python/
historical SQL/module inputs). Source/Git pins and all packet byte hashes can be
checked without recreating the lab:

```sh
python3 -I -B handoff/CONSUMER-CHECKPOINT-codex-2026-11-08-evidence/verify-packet.py
```

This checks saved evidence, not fresh live behavior or a general audit. Full
reproduction/provisioning instructions and assumptions are in
`conformance/outcomecurrent/README.md`; the handoff is
`handoff/HANDOFF-codex-consumer-checkpoint-2026-11-08.md`.

`root-checks`: Debian Go 1.27.3 build/vet/test -race/gofmt exit 0; **43 packages
PASS / 2053 test pass events**, including **44 new current-consumer events**.
One existing Groovy runtime test SKIP. Packages with no tests are not counted.

`mutants-qualified`: baseline PASS, ten named semantic RED, restored PASS:
confirmed head, retained sequence/digest, epoch, deny weakening, revision fork,
scope, exclusive freshness, actual root signature and active-baseline fallback.
Each mutation uses a disposable copy. Build/setup failures are not detections.
The compiled CLI exit mutant separately reaches a full actual valid proof with
CISuccess=false, exits 0 and triggers `current-absence-promoted-to-CI-success`.

## Actual qualified path

Owned PostgreSQL 18.6, kind/Kubernetes 1.37, OpenBao 2.7.2 UBI produce one actual
Create 201, Witness GET 404 and production KMS outcome. Source LOGIN fixtures
drive actual outcome revoke and Witness suspect events. The existing publisher
uses separate DB mTLS and purpose-root files. Current consumers mount only public
files, their own checkpoint and dedicated binaries with `--network none`; actual
AsOf lies between host before/after timestamps.

Tests cover process restart/old config/active replay, both trust domains, actual
OS flock with a queued second consumer, actual SIGKILL **after confirmed file+
directory fsync before receipt**, retained external floor vs restored directory/
equal-sequence fork, strict config with a valid active positive control, real
30-second expiry, expired unknown snapshot refusal, known expired deny replay
without changing signed bytes, and current refusal after producer shutdown.

34 ordinary consumer processes: current verifier **4 exit 3 / 16 exit 1**;
adopter **10 administrative exit 0 / 3 exit 1**; one deliberately bad CLI mutant
exit 0 detected by the named oracle. Three paused fixtures are separate:
verify exit 3, adopter exit 0, post-persistence SIGKILL 137. Sanitized provider
audit confirms one completed production KMS Sign, no adversarial KMS re-signs.
Replicas=0, no workload Pods; image execution and rollout are not qualified.

Both-restored boundary control intentionally restores BOTH the checkpoint and
the external floor: old active data can then verify while still fresh. A local
file cannot detect this. Only the independently retained newer floor fences the
tested directory rollback. The filesystem/owner, initial provisioning, floor
retention and process clock remain trust assumptions. Current unseen revocations,
network distribution, active refresh/restoration/root rotation, an independent
monotonic floor backend, crash during rename/fsync and injected disk failure
remain outside this qualification.

## Self-review evidence

`prequalified-live`: first 10-case PASS before the stale-reply correction, kept
separately. `stale-reply-red`: actual file persistence succeeds but a model
returns the old valid head; both adopt and verify incorrectly accepted it. This
is named semantic RED, not build failure. `stale-reply-green` is the same test
after exact prepared/confirmed head digest comparison. Before service snapshot
matches the first profile's reported hash. The older test snapshot is supporting
unit context, not a reported runtime input. The qualified mutation removes the
new guard independently and reproduces the named assertion.

`cleanup.json` checks both runs: four Docker label sets (including two kind
cluster selectors), four owned networks and two actual temporary stand roots
absent. Shared tools/images/build caches remain. `public-material.json` records
actual OpenSSL PUBLIC KEY parsing of saved public PEMs and absence of live
private-key files/markers in runtime artifacts. No live private key, token,
unseal material, raw secret audit, kubeconfig or binary is included. Deterministic
unit seeds and any separately recorded malformed TEST-ONLY-SECRET source literal
are test source, not live credentials. General gate/govulncheck/independent audit
were not run. Historical migrations and packets remain unchanged.
