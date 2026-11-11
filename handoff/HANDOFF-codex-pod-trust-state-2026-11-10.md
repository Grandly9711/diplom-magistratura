# v2 SecurityOperator → publication → fenced consumer — 10 November 2026

Implementation commit: `34c1aab7e358b246e0fee968264529e506a82384`.
Base: `028a36de9b1c2811f573dec793df811231845e75`.
Work and self-review: solo Codex. General/independent audit remains deferred.
Evidence: `handoff/POD-TRUST-STATE-codex-2026-11-10-evidence/`.

## Implemented and qualified

The independent v2 consumer now receives deny state from actual source events,
instead of only operator-authored status fixtures. New migration029 creates
separate streams/outbox/payload/publication tables, publisher LOGIN/OID/stream
enrollment and gateways for027's v2 outcome authority and actual Witness
suspect/revoke events. Source capture is atomic with the source transaction.
Root/target changes block an existing stream; v1 authority tables/gateways cannot
satisfy it. No existing migration, invariant, golden or historical packet changed.

`aprime-pod-trust-state-publish` selects a strict explicit v2 config and original
rooted v2 delegation. It shares the deny-only publication lifecycle: exact payload
COMMIT before signing, actual root verification/current-source locks at acceptance
and installation, immutable event-time30-second validity and equal replay.
`aprime-pod-trust-state-fetch` uses the existing mTLS feed and the actual v2
consumer's independently fenced adoption. It mounts no publisher/root private,
head-reader, producer, Kubernetes or outcome KMS credentials. Publication/fetch
exit0 is an administrative receipt, never an outcome/CI clearance.

The signed KeyState remains `aprime-offline-trust-state/v1`, and checkpoints
remain `aprime-consumer-checkpoint/v1`. Their exact original v2 bundle/key/root
and independent enrollment bind their use. v1/v2 profiles never switch based on
candidate bytes or database hints. The deployment verdict/profile is unchanged.

## Observed verification

- Final current gate: build/vet/gofmt, root race, evidence regressions and all five
  nested PG module vets pass. Root race:48 passing test packages,2679 test PASS
  events,0 FAIL; one existing Groovy runtime SKIP. Targeted race:4 packages,
  717 PASS events. Whole gate exits1 only for the missing historical revision
  `45512a800a3db5471acf5e532b513176fa11b4a1`; it is not reported as green.
- Live03:16 checks pass with unchanged source inventory and cleanup=true. One
  actual scoped Executor Create201, eight independent Witness reads, one frozen
  v2 KMS envelope, one charged marker/two runtime KMS HTTP contacts. Publication,
  delivery and consumer calls leave producer accounting/effect/hold state intact.
- 22 production publisher invocations:13 success,9 refusals.21 production fetch
  invocations:9 confirmed administrative receipts,12 refusals. Eight current
  calls include the initial valid CI result, five deny refusals and two explicit
  read-only recovery receipts. Both offline runs use public inputs/network-none,
  fixed external AsOf, and return identical historical results before/after all
  live services close; these are not current-trust claims.
- Actual PostgreSQL source/outbox late-error rollback, LOGIN/OID/stream/role
  denials, replay, suspect→revoke and weakening refusal; root/target source
  changes block the stream and a later explicit matching revoke recovers it.
- Three actual publisher COMMIT replies and one actual floor CAS COMMIT reply
  are withheld after the backend confirms COMMIT. No failed call emits a receipt.
  Explicit replay preserves accepted bytes; uncertain floor requires separately
  enrolled read-only recovery. Local/feed rollback cannot clear the retained deny.
- A prepared signature loses to a new source event. Another source transaction
  actually blocks through locked file installation, then makes the older current
  publication unavailable. A first unseen expired deny refuses; known deny replay
  retains its exact original signed window after expiry.
- Five copied-source Go controls each require GREEN→named semantic RED→full
  restored GREEN: v2 delegation profile, v2 source kind, actual root signature,
  exclusive expiry and exact scope. SQL READ COMMITTED removal is installed in
  the disposable database, semantically detected, restored and refused again.
  Two compiled CLI exit controls separately detect false administrative success.
- Separate saved-byte DSSE PAE/OpenSSL math:19 checks,17 valid signatures and two
  deliberately damaged-signature refusals. Includes actual KMS outcome, original
  authority/trust, inner Witness/qualification, baselines and10 published states.
- Saved evidence checker rejects rehashed explicit Go FAIL, cleanup=false and
  source-digest tampering. It validates complete Go event lifecycles, exact
  command results, source versions and current/Git bytes; hashes/log consistency
  do not authenticate the author or establish independent architectural coverage.

The owned tool tuple is cached Debian Go1.27.3, PostgreSQL18.6, kind0.33/Kubernetes
1.37/containerd2.3.4/Cilium1.20.4, and non-dev TLS1.3/mTLS UBI OpenBao2.7.2 with a
server-generated nonexportable P256 key. No Alpine, image/dependency downloads,
production credentials or user cluster were used. Three live-run labels are
absent and the private0700 runtime root is empty.

Live01 is preserved as passed=false: the runner attempted to install029 twice
because the base installer already discovers all migrations. Live02 is preserved
as passed=false: the oracle compared PostgreSQL JSON OID text with a Go integer;
the valid published ActorOID matches after integer conversion. Neither setup nor
oracle failure counts as a security-control detection. Snapshots preserve both
runner versions. The exact-scope mutant snapshot is losslessly base64 encoded
  and checked against the tested mutant digest, preserving its trailing-space
  byte. The original consumer scenario methods and scenario sequence
remain unchanged by the extracted preparation/enrollment methods (AST checked).

## Self-review and limits

Reviewed all15 changed code/test/documentation paths, source→stream lock order,
SQL SECURITY DEFINER ACL removal, original v2 delegation/root binding, profile
selection and no-output branches. Existing v1 construction keeps its original
validation. New paths use separate029 SQL source/enrollment with no fallback.
No assertion that a database accepted a row substitutes for runtime root crypto.
Root private files remain only in separate purpose-specific publishers; fetch
performs only floor adoption and need not contact head or source services.

This qualifies a one-shot owned lab path and author checks. Active state issuance,
periodic refresh/polling, availability/backpressure policy, restoration/root
rotation, production root custody/HSM, independent administrative deployment of
feed/floor/head, physical crash/HA and whole-world rollback remain OPEN. A feed
can withhold unknown revocations; a successful current verification means fresh
known state and configured primary/head reads, not globally latest knowledge.
Production rollout, full architecture acceptance, Recovery Advisor/GitOps and the
missing historical evidence are not closed by this slice.

Next safe slice: an explicitly supervised v2 publication/delivery cycle with
bounded retries/expiry and observable failure, retaining deny-only authority,
independent floor recovery and no implicit active refresh or CI success.

## Reproduce

Use cached Docker for Go/live commands as recorded in the packet. For saved
consistency, without starting services:

```sh
python3 -I -B handoff/POD-TRUST-STATE-codex-2026-11-10-evidence/verify.py --repo .
python3 -I -B handoff/POD-TRUST-STATE-codex-2026-11-10-evidence/verify-signatures.py --output /tmp/pod-state-math.json
```

The main verifier has no write side effects. The math verifier writes only its
explicit report and disposable public scratch. Do not create bytecode inside a
sealed packet; use `-I -B`. Current/gate/live/controls commands and full observed
results, including failed drafts, are retained alongside the manifest/source pins.
