# V2 trust-state publication jobs — 11 November 2026

Implementation commit `ac6a400b33d91e92f94cc56e3717271b50012589`.
[Operation and reproduction](../conformance/truststatejob/README.md).
[Saved author checks](TRUST-STATE-JOBS-codex-2026-11-11-evidence/README.md).

## Implementation

- Migration [030](../sql/operationstore/030_pod_trust_state_jobs.sql) adds
  owner-enrolled streams and append-only jobs, claims and reports. An INSERT
  into the enrolled outbox creates exactly one job in the SecurityOperator
  transaction. Each job references the original immutable stream revision.
- Scoped publisher LOGIN and OID, explicit job membership and READ COMMITTED
  govern each job gateway. Claim uses the source-before-stream lock order and
  checks the current source and exclusive 30-second event window. The worker
  starts after confirmed claim COMMIT and carries the exact event into each
  publisher attempt. The existing signed snapshot profile serves both paths.
- The same event must match at freeze, acceptance and verified installation.
  The bounded publisher can reopen its own connection within the event window.
  The job worker sends one report, bound to the original worker and token.
  A completion digest must match the accepted envelope for the current event.
- `aprime-pod-trust-state-job run CONFIG REVISION` starts the selected revision.
  `status CONFIG [REVISION]` reads administrative history without opening the
  signing key. A claimed job whose worker loses its reply stays claimed.
  Expiry projects `attention_required` with the original claim timestamp.
  After a lost report COMMIT, inspection can recover the already saved result.
  A separate consumer verifies and adopts the signed envelope with its own floor.

## Author qualification

- `live-02` passed 11 checks with 23 actual job CLI invocations on Docker
  PostgreSQL 18.6, kind/Cilium and OpenBao 2.7.2 UBI. It exercised real
  SecurityOperator Outcome and Witness events, enrollment, actual scoped LOGIN
  and stale OID refusal, private table privileges, non-RC refusal, atomic
  enqueue failure, and two concurrent claims. One Outcome worker installed
  the verified envelope and the independently configured consumer adopted the
  deny over pinned HTTPS.
- Both fault cases observed a real backend COMMIT before the proxy dropped its
  reply. Claim loss used one connection, produced zero publication attempts,
  and later projected the original claim as expired attention. Report loss
  used two connections and inspection recovered the exact completed digest.
  Repeated runs, stale and expired jobs returned failure. The producer retained
  one Create, eight independent Witness reads, one outcome and its original
  KMS and hold accounting.
- OpenSSL verified both saved publication signatures over independently assembled
  DSSE PAE. Flipping one signature byte in either envelope failed verification.
- Build, vet, gofmt, race and evidence checks passed on the final inputs in the
  cached Debian Go 1.27.3 image. Race recorded 50 test packages, 2753 PASS events,
  zero FAIL events and one existing Groovy SKIP. The source gate exited 1 on
  its historical protocol check because the checkout lacks `45512a8`.
  A separate rerun of that check passed with the original main repository's
  Git objects mounted read-only as an alternate object directory.
  Three copied-source controls followed GREEN → named RED → restored GREEN.
- `live-01` exited 1 because an absent report timestamp serialized as Go's zero
  time. The saved failed report and its changed inputs remain in the packet.
  The final CLI omits absent claim and report timestamps. Both runs passed
  cleanup and the packet records the follow-up Docker queries.

The live database profile uses separate disposable Docker tmpfs primary and
floor volumes. Its reply-loss results establish COMMIT and re-read on running
servers. Physical storage crash qualification and independently enrolled delivery
jobs are separate work. The owner selects publication revisions explicitly.
