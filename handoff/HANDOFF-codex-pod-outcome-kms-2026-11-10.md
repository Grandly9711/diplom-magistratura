# Present-Pod v2 KMS signature and envelope verification — 10.11.2026

One Codex, self-review/local commits; general audit remains deferred.

## Implemented boundary

Code `11e62d2a432c6ee7c8d04b21a0e243b4100b6dcc` (initial implementation `6a938272` plus signer enrollment
hardening), base `b3e14465`.

New028, explicit `outcomesign.PodService`, `aprime-pod-outcome-sign` and
`aprime-pod-attestation-read` compose027 frozen bytes with a separate KMS
capability. The signed predicate stays the existing explicit present-Pod/v2
profile: observed `succeeded / fields_match / unknown / unbound`. No ownership,
ResourceBinding, owned Update, effect retry, refund or hold release is added.
External offline/current v2 semantic verification remains a separate consumer.

A signer has a distinct actual LOGIN/OID/controller scope and signing/history SQL
capability plus the read-only primary clock. Required024 Controller membership
uses `WITH INHERIT FALSE, SET FALSE`; signing APIs explicitly reject inherited
or SET-capable Controller membership. It receives no collection/issuer, freeze,
finalizer, selector, raw-table, owner or funding execution privilege.
New private read counterparts preserve027 terminal/round/trust/CI/body/policy
rules literally. Old SQL001–027 and public APIs are unchanged. V1 signing service,
profiles, schemas and historical packets are not reinterpreted. Only shared
strict ECDSA/contact primitives are reused behind the explicit v2 composition.

Begin freshly verifies actual Pod DSSE/projection, physical qualification/current
external head, full independent CI/plan and rooted outcome authority against
exact frozen payload/PAE. Only a confirmed new marker COMMIT grants one opaque
two-contact sequence. A separately funded fixed round budget conservatively
charges both possible contacts before I/O, and cannot reset/refund uncertainty.

Complete reloads fresh primary RC proof/authority/marker under parent/head/budget
locks. OpenBao's explicit immutable version is resolved to its actual P-256 SPKI,
then binary SHA256(DSSE PAE) is signed with prehashed/asn1. Both TLS handshakes
perform fresh use-site checks before HTTP bytes; another check follows remote
Sign. There are no redirects, fallback discovery, automatic retries or third
contact. Runtime mounts contain only actor DB/head/client TLS keys and a narrow
KMS token, never an outcome/Witness/operator private key or root token.

Returned DER is mathematically verified as an exact DSSE envelope over the SAME
frozen bytes. One canonical envelope and mandatory audit event commit atomically;
a deferred reverse FK prevents an orphan accepted row. Every failed/uncertain
marker, provider or acceptance acknowledgement returns zero current result.
Explicit retry uses a new command, the same frozen PAE and a new charged round.

Saved replay independently re-verifies current proof/policy and actual saved
ECDSA without a new provider contact. Scoped stable-Attempt history recovers
exact bytes after uncertain acceptance or revocation, labels them Historical
and grants no current crypto/KMS/CI permission. A missing lookup does not prove
an in-flight transaction cannot commit. SQL signature labels/hashes remain
untrusted; external CI must independently verify the complete v2 proof/context.

Primary and independent head have no distributed atomic transaction/restore
fence. Bounded proof/key/policy expiry refuses current signing; no terminal
observation refresh or frozen payload/authority rewrite is introduced. Production
root custody, policy distribution/restore, publication and wider architecture
acceptance remain open. Pod facts describe a bounded eight-read interval, not
an atomic multi-resource snapshot, causal authorship or runtime measurement.


## Tested

Final current source gate: `current-gate-04`, Docker Go1.27.3/Debian13,
`go build ./...`, `go vet ./...`, `gofmt`, root race and all five nested vets
pass. Root race records48 tested packages/2576 test PASS/zero FAIL; the existing
Groovy runtime SKIP remains. Current source checks, history-policy and evidence
gate self-tests pass. Whole gate still exits1 solely for absent historical
`45512a800a3db5471acf5e532b513176fa11b4a1`. This is not historical acceptance.
The earlier `current-gate-01` and03 have the same Go result;02 is a preserved
failed packaging/tool invocation, not a successful root run.

Focused actual-math unit run: five packages/636 test PASS. Five new copied-source
controls (pre-marker proof, current proof after TLS, post-Sign expiry, actual
ECDSA, exact PAE digest) each run full GREEN → named semantic RED → full restored
GREEN. Both recorded iterations pass. Previous eight v2 freeze Go controls also
repeat636-test GREEN/RED/restored GREEN without modifying the originals.
These are thirteen particular error detections, not coverage completeness.

Final `live-07`:28 checks over17 real qualified Executor Creates and136
independent Witness GET/List reads. Actual kind0.33/Kubernetes1.37/containerd2.3.4/
Cilium1.20.4, primary and independent PostgreSQL18.6, cached OpenBao UBI2.7.2
(non-dev Raft, actual server-generated nonexportable P-256 key, TLS1.3/mTLS).
No production credentials, user cluster, Alpine or image pulls are used by the
final live runner. Restricted token read/sign version1 is tested against actual
403 export, rotation, administration and parameter violations.

Real positive Sign uses binary SHA256(exact frozen DSSE PAE). Saved replay
retains canonical bytes and performs no provider I/O. Wrong SPKI, invalid DER,
wrong provider version, lost actual Sign response, read-only token and late
actual audit trigger failure retain the committed two-contact charge and emit
nothing. Same command grants no retry; explicit new command signs the SAME PAE
with another fixed-budget charge. Exhaustion/reset/refund are refused.

Real PG TLS proxies withhold an actual marker or acceptance COMMIT response.
Lost marker acknowledgement permits zero KMS HTTP bytes; a new explicit command
recovers. Lost acceptance acknowledgement preserves one exact envelope/audit and
historical recovery/current verified replay uses no further KMS call. Two actual
concurrent signer processes block and yield one canonical envelope/one provider
Sign. Primary outcome revocation blocks until acceptance COMMIT, then refuses
current replay while preserving history. Independent head revoke at first TLS,
second TLS or after Sign yields0/1/2 HTTP contacts and no accepted envelope.

Three actual SQL controls remove signer-membership, exact-payload and history-
scope predicates in the disposable database; each produces its named semantic
RED and restored refusal. Actual enrolled Controller membership with broad
inheritance is first reproduced as an overgrant, then narrowed; issuer/read/
SET ROLE are denied with42501, and inherit-only or SET-only configurations are
refused by signing APIs. Recreated LOGIN/OID and stale isolation refuse use.

Allowed SQL credentials deliberately store a fake accepted envelope with the
correct raw hash, and separately poison frozen bytes while preserving hashes.
Actual application crypto refuses the fake saved signature; frozen poison fails
before any signing marker or provider contact. Neither DB assertion is trusted.
Binding/legacy attestation counts remain0 and hold count stays1 throughout.

Previous unsigned-freeze live regression repeats all22 checks:6 Creates,
48 Witness reads, late audit rollback, actual lost-COMMIT recovery, locked
revocation, SQL controls and poisoned DB metadata. It runs against the initial
signing code before enrollment hardening; its exact source snapshot is retained.
Old027 bodies/APIs are unchanged by that later role-only hardening.

Standalone `verify-envelopes.py` rebuilds PAE independently and uses OpenSSL over
41 saved v2 KMS envelope records (including replay/partial-run duplicates),
plus two saved false DB signature refusals. This is public-byte mathematical
verification, not a complete independent v2 semantic/current consumer. Runtime
checks also verify actual Witness/qualification/root/CI; the earlier packet's
independent inner-signature results are preserved, not rewritten.

## Self-review and retained failures

Review covered exact byte authority, marker/commit uncertainty, actual TLS/SPKI/
version/provider profile, actual returned and saved ECDSA, principal/OID/scope,
current RC locks, monotonic budget, revocation, historical labels and cleanup.
Self-review found base Controller membership inherited request issuance. The
follow-up removes inherited/SET capability, grants the primary clock explicitly,
and refuses overbroad membership at every signing SQL entry. Original001–027,
v1 formats/fixtures/formal model and historical packets remain unchanged.

All failed attempts remain failed and source-pinned:

- `live-01`: setup name collision with the parent release issuer (`sign_client`
  was not yet initialized); no signature evidence.
- `live-02`: parent fixture already owned the `signer` directory; no signature
  evidence. The v2 runtime now uses a separate directory/method name.
- `live-05`: new privilege metadata queried the global `postgres` database,
  where protocol functions are absent. Corrected to `release_template`.
- `live-06`: foreign-scope signer retained broad membership and correctly failed
  the new capability guard before the intended scope check. Its enrollment was
  narrowed; the original scope oracle remains unchanged. Its two valid early
  envelope records are preserved and included in saved-byte crypto checks.
- `current-gate-02`: an erroneous host invocation also saw newly copied raw
  `.go` snapshots as incomplete packages. Snapshots now use `.snapshot` extensions;
  final checks execute in Docker. Build/vet/race failures are retained explicitly.

The draft packet checker also refused an incorrect snapshot reference for the
first mutation run; `verify-draft-01.json` preserves that refusal. Its mapping was
corrected to the actual saved source; hashes/logs and the source oracle stayed.

Successful pre-hardening `live-03` (26 checks) and04 (27 checks) remain bound to
their own sources; only final07 proves the narrower membership. No earlier log
is relabeled or given the final source hash. The public packet binds678 code
files, three prepared local inputs and12 changed implementation paths to Git.
Manifest hashes detect byte drift; they are neither authenticated provenance nor
independent acceptance. Packet checker controls rehash a false Go FAIL, failed
cleanup and a changed command-source pin and require RED/restored GREEN.

All owned Docker containers/networks and private runtime directories are removed.
Only public keys/signatures, sanitized provider facts, test commands and SQL/audit
transcripts are retained. Cleanup and unchanged source pins are mandatory.

## Reproduction and next safe slice

```sh
python3 -I -B handoff/POD-OUTCOME-KMS-codex-2026-11-10-evidence/verify.py --repo .
python3 -I -B handoff/POD-OUTCOME-KMS-codex-2026-11-10-evidence/verify-envelopes.py --output /tmp/pod-v2-kms-crypto.json
python3 -I -B conformance/podoutcomesign/check.py --output <new-directory> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet <owned-unused-subnet> \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
```

Next: an explicit independent v2 envelope consumer with independently expected
CI/plan/target pins, actual saved inner/outer signatures and separate offline
versus fresh primary/head policy checks. It must refuse foreign/v1/poisoned
profiles and rollback/expired authority without trusting accepted DB labels.
Production root/key custody, restore fences/current policy distribution and
binding/owned Update remain separate gates. General audit stays deferred.
