# Bounded v2 trust-state workers — 10 November 2026

Implementation: `9e0247af68df25bac4a610b840a4d9f8121cc045` on `3c836180`.
Work/self-review: solo Codex. General/independent audit remains deferred.
Evidence: `handoff/TRUST-STATE-CYCLE-codex-2026-11-10-evidence/`.
Contract: `ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.md`.

## Implemented

Two separate finite administrative processes wrap the existing v2 protocols:
`aprime-pod-trust-state-publish-until` and `aprime-pod-trust-state-follow`.
Publisher has only its original purpose-root/source-store authority; follower
has only public inputs/feed and scoped independent floor writer credentials.
The follower obtains no head-reader, publisher/source DB, root private key,
Kubernetes, outcome KMS or recovery credential.

Publication retries reopen a connection and re-enter the unchanged immutable
freeze/confirmed COMMIT/sign/accept/install path. A pending actual source event
can arrive between attempts. A lost COMMIT can converge on the same frozen bytes
and original event-time window. Source/root/delegation/current locks are checked
on every attempt. No retry grants an effect or renews a signed lifetime.

Follower retries acquisition only, before any floor connection/adoption. Once
actual adoption starts, every error, late/uncertain result or cancellation ends
that invocation. Remaining attempts/time cannot authorize another fetch/adoption
or automatic recovery. A subsequent job is explicit; floor uncertainty requires
separately enrolled read-only recovery. Active baseline refresh remains refused.

Policy:1..16 attempts;1..5000ms delay;1..30000ms total window;1..15000ms per
attempt, clamped to remaining time. Injected wall-clock samples reject zero,
backward and exclusively expired time before/after I/O, waits and diagnostics.
Concrete ports enforce child contexts; SIGTERM/interrupt cancels waits/network
calls. This is cooperative bounded scheduling, not preemption of a blocked
trusted filesystem or output writer.

JSON stderr progress retains rejected attempts. Stdout has one final confirmed
administrative result only. Exit0 is not a ready/healthy/current-outcome/CI claim.
The independent current consumer still owns full expected CI/Pod/Witness/
qualification/head/signed-state/floor verification. One-shot defaults, SQL001–029,
signed profiles, original invariants and historical packets remain unchanged.

## Tested

- Final current gate: build/vet/gofmt/root race, evidence regressions and five
  nested PG vets pass with sources unchanged.49 passing test packages,
  2734 test PASS events,0 FAIL and one existing Groovy runtime SKIP. Initial
  focused race:3 packages/141 PASS. Overall gate remains exit1 solely for missing
  historical revision `45512a800a3db5471acf5e532b513176fa11b4a1`.
- Five copied-source controls each execute GREEN→named semantic RED→full restored
  GREEN: no adoption retry, finite attempts, original signed expiry after
  diagnostics, diagnostic completion time, and per-attempt adoption deadline.
  Two compiled CLI error-exit controls separately detect false admin success.
- Live05:10 checks,12 worker invocations (5 confirmed administrative completions,
  7 explicit refusals/cancellation), sourcesUnchanged=true and cleanup=true.
  Pending publisher converges on actual scoped SecurityOperator revoke on its
  second attempt. Follower recovers from actual feed outage on its second fetch,
  with no floor advance during transfer failures and exactly one adoption.
- Witness pending-source job exhausts3 attempts and2 waits without payload/signing
  work. A separate actual SIGTERM interrupts the first wait and exits1, with
  no final stdout or subsequent attempt.
- A real primary freeze COMMIT persists, its reply is lost, and publisher opens
  a second connection. Captured frozen payload digest/bytes and signed window
  match the successful result exactly. No new source event is invented.
- A real independent floor CAS COMMIT persists while its reply is lost. Follower
  exits1 after exactly one fetch/adoption and one floor connection, with no wait
  or second CAS. Remote2/local1 remain. A new normal invocation still refuses;
  explicit read-only recovery followed by a new job confirms the retained deny.
- Actual expiry: publisher cannot renew an expired event; first unseen expired
  deny refuses without floor advance; known deny replay preserves its envelope
  digest and remains a deny to the current outcome verifier.
- Exactly one actual Executor Create201/eight independent Witness reads/one
  frozen KMS outcome. Producer accounting is unchanged:one charged marker,
  two runtime KMS HTTP contacts,one accepted outcome,hold retained,no bindings.
- Separate saved-byte DSSE PAE/OpenSSL checks:9 actual valid signatures and two
  deliberately damaged-signature controls. Root authority/trust, actual KMS
  outcome, inner Witness/qualification, baselines and two published states pass.
- Saved evidence checker validates complete Go event lifecycles, named RED,
  command exits, exact source versions and current/Git bytes. Rehashed disposable
  copies with explicit FAIL, cleanup=false or changed source digest must refuse
  and restored copies pass. This checks consistency, not author authenticity or
  independent architectural completeness.

Tool tuple remains cached Debian Go1.27.3, PostgreSQL18.6, kind0.33/Kubernetes1.37/
containerd2.3.4/Cilium1.20.4 and non-dev UBI OpenBao2.7.2 TLS1.3/mTLS/nonexportable
P256. No Alpine, image/dependency downloads, production credentials or user cluster.

## Fixture/resource scope and retained failures

Live01 and02 stopped during setup with PostgreSQL NoSpace. Shared Go build-cache
reuse reduced duplicate build products but did not resolve the Docker data-volume
limit. Live03 used primary tmpfs and exposed Docker cp's inability to reach HBA
inside that mount. Live04 installed the identical HBA bytes over exec stdin and
then hit NoSpace in the independent floor volume. All four remain passed=false,
sources unchanged and cleanup=true; no setup failure counts as a security RED.
Their exact harness/README versions are retained as snapshots.

Qualified Live05 uses separate owned Docker tmpfs data mounts:primary4GiB,
floor1GiB. Private0700 runtime scratch is under /tmp and is removed. Credentials,
roles, schemas, SQL functions, crypto, clocks and semantic assertions are unchanged.
Actual server COMMIT and re-read across network reply loss are tested while the
servers live. **Physical power-loss/storage durability, process/database restore,
HA and independent physical deployment are not qualified by this RAM-backed lab.**
The production adapters/storage contract were not changed to tmpfs.

A recorded housekeeping action evicted only old owner-owned hash-named Go build
objects from the generated cache. Dependencies/images/source/evidence were not
removed. That observation is not a security control or evidence of root-filesystem
recovery; the successful storage profile is stated above. All nine owned runtime
labels are absent, the workspace0700 runtime root is empty and the separate /tmp
private directory is gone. Public PEMs only are retained.

## Self-review and open work

Reviewed all12 changed paths: ports/import boundaries, exact replay, fresh
connections, acquisition/adoption separation, absence of recovery credentials,
remaining-time clamps, exclusive final clock checks, cancellation, diagnostics
and no-partial-result branches. Existing RunPod receives only a validated-config
entrypoint for reuse; its publication protocol and failure semantics stay intact.
Models are explicitly labeled and do not stand in for real crypto/PG/TLS tests.

This implements one explicitly bounded convergence invocation. Persistent job
queues/supervisor restart policy, automatic scheduling from events, periodic
polling/refresh, availability/backpressure/SLOs, root custody/rotation and active
issuance remain OPEN. Unseen withheld revocations are not inferred. Full A′,
production rollout, general audit, Recovery Advisor/GitOps and historical recovery
are not closed by this slice.

Next safe slice: explicit event-to-job enrollment/lifecycle and observable
completion/error state for these separate workers, retaining finite attempts,
manual floor recovery, deny-only authority and no implicit active refresh.

## Reproduction

Exact Docker commands and results are retained in the packet. Saved consistency:

```sh
python3 -I -B handoff/TRUST-STATE-CYCLE-codex-2026-11-10-evidence/verify.py --repo .
python3 -I -B handoff/TRUST-STATE-CYCLE-codex-2026-11-10-evidence/verify-signatures.py --output /tmp/cycle-math.json
```

Use `-I -B` to avoid bytecode inside the sealed packet. Source bindings include
719 code/data/contract inputs plus3 prepared tool hashes;12 changed code/contract
paths bind to the implementation commit. Hashes are consistency, not external
signatures over the evidence itself.
