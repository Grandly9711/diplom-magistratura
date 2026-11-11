# Independent present-Pod v2 outcome consumer — 10.11.2026

One Codex, self-review/local commits; general audit remains deferred.
Initial implementation `c994e14a38a2a3318a4ceec34b00c74bb4a381df`, base `0003299c`;
final code `5f57b2ee3774ed233183bbd74dcbfe927b6646de` includes the additional rollback regression.

## Implemented boundary

`application/podoutcomeverify`, the explicit `DecodePodOutcome`/Pod envelope
adapter methods and `aprime-pod-outcome-verify` form a standalone consumer.
There is no operation-store accepted/status lookup, signer, private key, KMS,
Kubernetes, network fetch or ambient clock in this offline composition.
The existing payload/policy/predicate and all old signed profiles are unchanged.

It verifies the root-signed v2 outcome authority, independent Witness root/bundle
and both exact root-signed key-state snapshots. Scope/purpose/status/epoch/key/
bundle/floors/time must match external provisioning. Actual outer ECDSA over the
SAME DSSE PAE authenticates raw bytes before Statement parsing. The closed flat
v2 decoder refuses unknown/duplicate/aliased/null/noncanonical JSON and validates
the native v2 body/artifact. It never reserializes before signature verification.

CI principal/client/revision/transport/artifact, immutable subject, store/plan/
Attempt identity, terminal versions, exact target/template/node/head/qualification
must match independently retained input. No expected field or trust root is
selected from the envelope or a keyid hint. JSON-omitted Intent.Template is
restored only from retained Pod.Work.Template. Root/domain separation is explicit.

The consumer re-verifies actual nested Pod Witness DSSE and the independent
platform qualification signature, physical enrollment and bounded validity.
`podobservation.AssessAt` reuses the existing precise eight-body/UID/RS/Pod/
protected-field projection with an opaque qualification verified at EXACT AsOf.
It has no store/reader/signer and explicitly does not reload a current head.
Terminal selected binding is recomputed, including exact byte digests, UIDs,
image, node, key/bundle/epoch, head/qualification and original deadline.
Receipt/challenge/selection/qualification/root/state windows bound ValidUntil;
Controller issuedAt or fresh status snapshots cannot renew an old proof.

Only `succeeded / fields_match / unknown / unbound` is accepted. CI success means
that independently expected request's bounded observed state; it establishes no
Kubernetes causality, ownership, runtime measurement, no-effect, binding, effect
retry, refund or hold release. Existing v1 absence commands retain their separate
non-success result/exit policy and are not called by this new verifier.

## Offline and current are distinct

| Command | Assessment time and capabilities | Result |
|---|---|---|
| `aprime-pod-outcome-verify CONFIG EXPECTED ENVELOPE` | Explicit external AsOf, public files only; tested network-none after every producer service stopped | Exit0 with `CISuccess=true`, `CurrentTrust=false`; knowledge at that named time/epoch |
| `aprime-pod-outcome-current verify CONFIG EXPECTED ENVELOPE` | Process clock, mandatory fresh independent primary floor CAS and policy-head reads, Linux checkpoint persistence | Exit0 only with `Outcome.CISuccess=true`, `CurrentTrust=true` and confirmed Checkpoint receipt |
| `... adopt CONFIG PURPOSE PUBLICATION` / `... recover CONFIG` | Root-signed deny adoption / separately registered read-only floor recovery | Administrative exit0, not CI deployment success |

Current config rejects nonzero AsOf. Exact active policy head is read before and
after actual crypto and again after durable floor/checkpoint I/O. Snapshot pair
is authenticated under the checkpoint's OS lock; no cached valid flag replaces
crypto. The exact next sequence/digest must confirm, and monotonic wall-time /
exclusive validity are checked after persistence and after receipt construction.
No static-floor/offline fallback exists when either primary/head is unavailable.

`outcomecurrent.PodService` shares only private checkpoint load/adopt/receipt
primitives and the unchanged state/checkpoint protocols with v1. It never invokes
the v1 absence verifier. The private checkpoint-only bridge wires States/Store/
Clock/Codec, not legacy outcome parsing. V2 verification uses its own typed ports.
`checkpointfence.Store`, `floorstore`, `trustcheckpointfile` and `policyheadstore`
are reused unchanged; no SQL migration, old fixture or formal model is modified.

Runtime has distinct enrolled floor writer, floor recovery and policy-head reader
LOGIN/OID/mTLS capabilities, no producer DB/KMS/Kubernetes or private signing key.
Floor writer can CAS only its checkpoint/enrollment; recovery cannot advance it,
and head reader cannot write or use floor APIs. Raw tables/owner role refuse.
The cache is preprovisioned0700 with0600 lock/head files; missing state does not
initialize. Remote floor commits before local rename/fsync; an uncertain remote
acknowledgement returns zero and can leave remote ahead. Repeated verification
then refuses mismatch; explicit read-only recovery authenticates and copies the
exact retained head forward. It never resets enrollment or discards a deny.

## Tested

Final current gate:48 tested Go packages/2654 test PASS/zero FAIL and the old
Groovy runtime SKIP. Build/vet/gofmt, all five nested vets, history-policy and
source/evidence gate checks pass. Whole gate still exits1 solely because
`45512a800a3db5471acf5e532b513176fa11b4a1` is absent. It is not historical acceptance.
The first gate recorded2653 PASS before the extra two-step rollback test.
Focused unit02 recorded five packages/711 PASS; later unit03 recorded77 consumer
PASS before the final extra case. These are local real-signature/memory models,
not SQL, physical floor persistence or provider evidence.

Seven copied-source controls run full two-package GREEN → named semantic RED →
full restored GREEN: independent CI; actual outer P256 before parse; actual inner
Ed25519; physical qualification; current floor; post-persistence head; final
post-receipt expiry. Two compiled public-only CLI controls replace error exit1
with0, detect invalid offline/current input being promoted to CI success, then
restore the original binaries/behavior. Particular detections are not complete
coverage or independent acceptance.

Live01 composes actual qualified Executor/kind/Cilium, Pod Witness, primary PG,
independent floor/head PG and OpenBao UBI2.7.2 with a nonexportable server P256 key.
Go1.27.3/Debian13 and PostgreSQL18.6 are cached; no Alpine, new image pulls,
production credentials or user cluster are used. One real scoped Create201 and
eight independent scoped Witness GET/List reads yield one marker-backed v2 KMS
envelope. Consumer provisioning/expected input are retained before envelope
inspection; runtime KMS contacts stay exactly GET+POST and accounting stays
one round/two possible contacts/one accepted envelope+audit/hold1/zero bindings.

Fifty offline vectors (two positive,48 negative) run with public mounts only and
`--network none`; the valid baseline is also run before shutdown, giving51
consumer processes. After all PG/kind/KMS/floor/head services stop, the valid
result replays byte-identically at the SAME AsOf. Negative vectors include
foreign CI/plan/physical pins, valid outer signatures on bad subject/target/
terminal/Witness/unsafe Pod/qualification, wrong v1/media type, noncanonical/
ambiguous data, root-signed revoked/stale/foreign state and fresh states with old
proof. A false accepted DB label cannot waive actual ECDSA.

Twenty-four extra outer signatures over adversarial bytes are explicitly test
operator KMS contacts outside production marker issuance. They are not counted
as runtime signing budget or trusted publications. Standalone manual PAE/OpenSSL
checks49 mathematically valid outer records, one fake outer refusal, four valid /
two invalid distinct inner frames, plus actual authority/trust/state roots. This
shows the semantic refusals use real signatures rather than broken crypto.

Fifteen actual current processes: five successful administrative/verification
calls and ten refusals. Tested: exact current success, foreign CI, config AsOf,
unavailable floor with no fallback, actual remote COMMIT loss, no repeated CAS,
wrong recovery role, explicit read-only recovery then current verify, signed deny
adoption, old config, local rollback and recovery preserving deny, and actual
external policy-head revocation. Remote sequence2/local1 after lost COMMIT is
observed; recovery restores exact sequence2. Every failed process emits no JSON.
Producer state/effect/hold/signing accounting is unchanged by consumption.

## Self-review and retained failures

Review covered exact bytes/pre-parse authentication, roots/purpose/scope/epochs,
external CI identity, nested signatures/physical enrollment/projection, deadlines,
strict wire/config, zero-result/exit policy, current head checks, floor/acknowledgement,
role isolation and known deny persistence. No general architecture audit is claimed.

- Initial unit-red01 is a compiler failure from an unused import, retained as
  such. Unit-red02 is the initial strict-wire failure: terminal receipt fields
  are flattened in the existing payload, so a new explicit flat DTO is required.
  Neither is represented as a named security-mutant detection.
- Mutations01 detected four intended rules, then honestly FAILED because the
  one-step current-floor mutant survived its oracle. The equal-sequence digest
  check still withheld the result later. Original one-step test is preserved;
  an additional realistic two-step rollback test retains a correctly computed
  future head/floor digest and detects the missing lower-bound check. Only the
  corrected full seven-control run is acceptance evidence. The first report's
  cleanup:false remains unchanged; final independent cleanup inventory is separate.

The draft packet checker also returned FAIL after a local variable shadowed the
initial gate record; `verify-draft-01.json` preserves it. The variable was renamed
without changing any evidence input or verification oracle.

Live/initial-gate/control sources are pinned to `c994e14a` and public `.snapshot`
files. The initial compiler/wire runs retain a types snapshot and failed logs;
they are development records, not a complete captured source inventory. Final source
pins identify only the later additional test/control target. No earlier log or
historical packet is given a new hash to masquerade as final acceptance. An
unkeyed manifest checks packet consistency, not authenticated provenance. Packet
controls inject rehashed Go FAIL, failed cleanup and changed command-source pins
and require rejection/restored GREEN.

## Remaining limits and next safe slice

Offline knowledge cannot detect newer unseen snapshots or restored operator
bootstrap. Current trust means fresh KNOWN signed snapshots and fresh configured
primary/head reads, not globally latest revocation or distributed atomicity.
Original active state expires; no active refresh/restoration/new-key enrollment
protocol is added. Host clock integrity beyond tested high-water checks and the
independent authority's own whole-state restore remain assumptions/open gates.
A multi-resource Witness read bundle is a bounded interval, not an atomic snapshot.

V2 SecurityOperator-to-signed-state publication/delivery is NOT wired here; live
root-signed status inputs are explicit authorized operator fixtures. Next safe
slice is that v2 publisher integration, including actual authority/Witness revoke
events, exact scope/key/bundle/epochs and delivery into the same independently
fenced consumer checkpoint. Production root/key custody, restore fencing,
publication/retention and binding/owned Update remain separate work. General
audit remains deferred as requested.

Public consistency and saved-byte math checks:

```sh
python3 -I -B handoff/POD-OUTCOME-CONSUMER-codex-2026-11-10-evidence/verify.py --repo .
python3 -I -B handoff/POD-OUTCOME-CONSUMER-codex-2026-11-10-evidence/verify-signatures.py --output /tmp/v2-consumer-public-math.json
```

Live/mutation reproduction commands and exact provisioning are documented in
`conformance/podoutcomeverify/README.md` and the packet's command reports.
