# Independent v2 consumer author evidence — 10.11.2026

Code `5f57b2ee3774ed233183bbd74dcbfe927b6646de`, initial `c994e14a`, base `0003299c`.
One Codex, self-review/local commits; general audit deferred. This packet checks
author evidence consistency, not independent architecture/production acceptance.

- New public-only v2 offline consumer and a separate mandatory floor/head current
  consumer. Original v1 profiles, goldens, SQL and formal model stay unchanged.
- Live01: one actual qualified Create201/eight Witness reads and one marker-backed
  KMS outcome;50 offline vectors (48 negative) plus initial baseline =51 offline
  processes,15 current processes (five successful,ten refused), eight grouped
  conformance checks plus seven inherited producer setup checks.
- Current tests include real remote floor CAS COMMIT loss, no blind repeated CAS,
  distinct recovery LOGIN, exact recovery, known deny after local rollback, and
  actual external policy-head revoke. All services close before final offline
  matrix; only public mounts and network-none are used there.
- 24 malicious outer payloads are explicitly test-operator real KMS re-signs,
  separate from runtime GET+POST accounting. Saved math:49 valid outer records,
  one fake outer refusal, six distinct inner frames (two invalid),14 root frames.
- Root final Go48 tested packages/2654 PASS/zero FAIL; old Groovy SKIP. Initial
  gate2653 predates the added two-step floor rollback case. Current build/vet/
  gofmt/evidence checks pass; whole gate exits1 for missing historical45512a8.
- Seven copied-source controls require complete two-package GREEN → named RED →
  restored GREEN, plus two compiled CLI exit-policy controls. The initial source
  control run stays FAILED: a one-step floor mutant survived its particular test.
  That test remains; an additional two-step case detects the removed lower bound.
- Initial compiler/strict-terminal-wire failures stay failed. Unit02's earlier
  tests have exact snapshots. No development failure is counted as a successful
  named security control or given a new source revision.
- 696 code inputs, three prepared local tools/inputs and18 changed paths bind to
  Git. Manifest is unkeyed byte consistency, not authenticated provenance.

Run `verify.py --repo <repository>` for file hashes, explicit Go FAIL detection,
expected named REDs, mandatory cleanup/source pins, current/historical distinction,
real Create/read/UID correlation, exact frozen/KMS bytes, consumer input/exit/
semantics, current remote-ahead/recovery/deny states and precise source versions.
`verify-signatures.py --output /tmp/pod-consumer-math.json` independently rebuilds
PAE and runs OpenSSL on saved public bytes; it does not assert semantic freshness.
`check-verifier.py` rehashes explicit Go FAIL, cleanup=false and changed command
source pins in a public copy, requires rejection, then restored GREEN.

Offline result is for explicit AsOf, with CurrentTrust=false. Current means fresh
known signed state and configured primary/head reads at the recorded time, not
unseen revocation knowledge or distributed atomicity. V2 SecurityOperator signed
publication/delivery, active refresh, whole-authority restore, production custody
and binding/owned Update remain open. See the adjacent consumer handoff for exact
provisioning, commands, assumptions and the next safe slice.
