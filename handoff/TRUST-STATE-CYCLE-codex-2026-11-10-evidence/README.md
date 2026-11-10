# Bounded v2 trust-state convergence evidence

Implementation `9e0247af68df25bac4a610b840a4d9f8121cc045`, base `3c836180`.
Scope, self-review and open gates:
`../HANDOFF-codex-trust-state-cycle-2026-11-10.md`.
Solo Codex author checks; general/independent audit deferred.

Qualified `live-05`:10 checks;12 finite worker invocations (5 administrative
completions/7 refusals), source inventory unchanged and cleanup=true. It uses an
actual source event, production publisher/follower, pinned feed and separate floor.
Pending publisher and recovered feed converge on their second attempts. Publisher
reopens after an observed lost freeze COMMIT with exact fixed bytes/window.
Follower stops after one uncertain adoption/CAS and requires explicit read-only
recovery. Actual cancellation/exhaustion/expiry retain deny-only semantics.
There is one real scoped Create201, eight independent Witness reads and one
KMS outcome; producer accounting and hold/effect state remain unchanged.

`current-gate-02`: current build/vet/gofmt/race/evidence checks and five nested PG
vets pass.49 passing test packages,2734 PASS events,0 FAIL and one existing Groovy
SKIP. Entire gate exits1 only for missing historical45512a8. Earlier gate01 binds
the initial fixture version. `unit-01` is the focused3-package/141-PASS race run.
`mutations-01` contains five copied-source GREEN→named RED→restored GREEN controls;
`cli-controls-01` contains two compiled false-admin-success exit controls.

Four failed setup drafts remain failed with cleanup=true: Live01/02 PostgreSQL
NoSpace, Live03 Docker cp into tmpfs, Live04 floor volume NoSpace. Harness/README
snapshots preserve their exact source versions. None is a security detection.
The qualified primary/floor data are separate Docker tmpfs mounts (4GiB/1GiB),
and private0700 scratch is under /tmp and removed. This proves COMMIT/re-read while
servers live; physical storage/power-loss durability, restore/HA and production
administrative independence remain OPEN. Production storage adapters are unchanged.
Cache housekeeping is recorded separately; it is not a security-control result.

Manual saved-byte PAE/OpenSSL verifies9 real signatures and rejects two damaged
controls. Includes original root authority/trust, actual KMS outcome, nested
Witness/qualification, active baselines and two published deny snapshots. Hashes
and logs establish saved consistency, not evidence authenticity or full coverage.
No worker administrative result is CI success or globally latest trust.

Source bindings cover719 code/data/contract inputs plus3 prepared tool hashes;
12 changed code/contract paths bind to the implementation commit. Manifest pins
the exact packet file set. The checker validates complete Go event lifecycles,
named semantic RED, observed exits, live invariants, source versions and Git/current
bytes. Disposable rehashed copies with explicit FAIL, cleanup=false and source
hash tampering must reject and restored copies must pass.

```sh
python3 -I -B handoff/TRUST-STATE-CYCLE-codex-2026-11-10-evidence/verify.py --repo .
python3 -I -B handoff/TRUST-STATE-CYCLE-codex-2026-11-10-evidence/verify-signatures.py --output /tmp/cycle-math.json
```

Use `-I -B` to avoid bytecode inside this sealed packet. Only public PEMs remain.
All nine owned labels are absent and both private scratch locations are clean.
No Alpine, downloads, user cluster or production credentials were used. Periodic
scheduler/job lifecycle, active issuer/refresh, key custody/rotation, physical
crash/HA and a general architecture audit remain separate work.
