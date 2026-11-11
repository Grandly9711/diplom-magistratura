# Executor v2 → owned Kubernetes → signed Deployment inspection — 09.11.2026

Code: `d11da5f1de3a3ece83b117f905917c76292b454c`, base: `5ce4293e`.
One Codex, self-review and local commits; general audit remains deferred.
[New evidence packet](EXECUTOR-V2-KUBERNETES-codex-2026-11-09-evidence/README.md).

## Implemented

The explicit dual-root/current-head `aprime-executor-v2` now has an opt-in real
Kubernetes integration profile. It uses unchanged OperationStore001–023 intake,
release/artifact verification, Guard, marker, consume and post-TLS recheck,
independent policy-head PG and actual kind1.37.0/Cilium1.20.4. The successful
endpoint is this run's Kubernetes API, replacing the earlier loopback fixture.
Separate actual CSR principals have namespace Create-only and exact Deployment
GET-only rights. Static server admission and PSA constrain the owned reference
profile; they are not a production release-verifying admission controller.

The test issuer signs actual captured namespace/SA UIDs, API CA/SPKI, immutable
preloaded image, admission/RBAC/network/quota/runtime/CNI tuple and probe digests.
All runtime inputs remain externally pinned; the capsule cannot choose roots.
Qualification publication and current enrollment are still privileged operator
fixtures, not a production discovery/revocation service. Qualification leases
remain90s and capsules at most30s, bounded by the signed qualification window.

`aprime-observation-inspect-v2` is a separate public, read-only entry point.
`observationmatch.NewV2` selects `aprime/deployment-owned-fields/v2`, while old
entry points, `Assess`, selection/finalization and outcome keep v1. Its separate
`observationprojection.CodecV2` authenticates exact retained template/response
hashes and signed response metadata, validates the native v2 body and compares
every protected Deployment/template field. Only listed API defaults may extend
the spec: controller limits, template creationTimestamp, fixed DNS/restart/
scheduler/grace/service-account defaults and termination-message defaults.
Unlisted extensions, missing fields, different defaults and terminating objects
cannot match. No arbitrary field pruning or schema/body fallback is used.

The signed Witness message stays **unchanged v1**: a fresh exact Deployment GET,
bound to its latest challenge and raw response hash. Controller inspection
re-verifies actual signature, current key/epoch/time, target and round; it gets
no Witness signing or Kubernetes credential. Inspection output is unsigned,
nonterminal and unbound: fields_match/differs/currently_absent, history unknown.
This is not a signed Pod observation, rollout verdict or outcome authorization.

## Tested

`live-03` passes10 checks with cleanup/source pins true. Two PostgreSQL18.6
instances have separate storage/network/CA/credentials. The real Go processes
receive only their own read-only public/client mounts; issuer/admin/CA keys
remain outside them. Only cached pinned Debian Go1.27.3, PG and kind/probe images
are used; no pull, Alpine or user cluster is involved.

- One actual201 Deployment Create by the Executor v2 principal, confirmed
  write-ahead/consume, charged reservations/use/hold, no second POST on replay.
- A protected Running Pod; separate operator probes check actual ReplicaSet/
  Deployment UID lineage, UID/GID10001, zero effective capabilities, protected
  security/resource fields and credential/socket absence. These probes are
  separate from Witness and do not become signed Pod proof.
- Six actual signed exact Witness GETs under its different mTLS principal,
  returning200/200/200/200/404/404. Real apiserver audit fixes method/URI/actor,
  response UID and the single runtime Create. Audit objects contain API defaults,
  not the original HTTP byte stream; frozen wire bytes retain the existing PEP
  codec/transport checks.
- Correctly signed/defaulted fields match; actual controlled DNS-default drift
  differs; restoration matches. A later pending round blocks an older match.
- A well-formed wrong-key signed latest answer is admitted by the Witness
  metadata API and labelled valid through the real Controller API. Runtime
  inspection refuses it. A new correct round recovers, then actual current key
  revocation invalidates that preceding valid proof.
- Signed current404 remains unknown historical effect. Old v1 inspection,
  selection, collection finalizer and outcome preparation refuse v2; no active
  binding, terminal success, outcome bytes, KMS grant, refund or retry is issued.
- Independent head revocation makes a fresh restored-capsule invocation refuse
  before marker/spend/real Kubernetes, retaining its reserved state.

Five copied-source controls require full GREEN → named semantic RED → full
restored GREEN: protected fields, unknown extensions, exact default values,
native v2 body validation and the old outcome profile boundary. Each restored
suite has4 tested packages/451 test PASS. The server scope control separately
observes a forbidden foreign-name dry-run201 without binding and named403 with
binding. These six detections are specific cases, not exhaustive coverage.

Final current build/vet/gofmt/race, three evidence suites and five nested module
vets pass:46 tested packages,2364 test PASS, zero FAIL, the existing Groovy SKIP.
The required overall gate remains exit1/accepted=false only because historical
Git tree `45512a800a3db5471acf5e532b513176fa11b4a1` is absent. It is not green or
an independent/general audit. The new packet binds608 source files to the code
commit and records three prepared public tool/manifest hashes separately.
The packet checker also passes GREEN/rehashed named RED/restored GREEN controls
for injected Go FAIL, cleanup=false and an incorrect source hash. These are
author consistency checks, not an independent audit. No private-key PEM or
surviving private run directory/container/network/volume is observed afterward.

## Self-review and preserved failure

`live-01` is the initial successful9-check path. The expanded `live-02` correctly
remains FAIL: after deleting an admission binding, the test operator's patch
raced the API watch and received the still-enforced named403. It is neither a
product failure detection nor a successful mutant. Both exact runner snapshots,
false report, commands and cleanup/source=true are retained.

`live-03` adds a bounded foreign-name dry-run barrier after removal/restoration,
then performs each actual operator patch once. Only this exact policy's403 and
actual201 are transitional; other causes abort. Runtime Executor gains no retry.
No TTL, budget, authority or test assertion was relaxed. Self-review also checks
full protected-field matching, actual signature/current trust, explicit profile
selection, Pod-proof separation and unchanged terminal/KMS gates.

Related invariants: I01/I06/I08/I10/I11/I12/I14/I15/I28/I29/I31. Existing consumer
ports and primary confirmed reads are reused; no production state transition or
SQL migration is added. Operation remains indeterminate after the possible send;
the explicit observation workflow reaches verifying with charges/hold retained.
SQL001–023, formal/FSM, dependencies, old signed profiles/goldens and frozen
historical evidence remain unchanged.

## Open boundary and next slice

**Owned reference Kubernetes Create and signed Deployment inspection work.
Production acceptance and terminal v2 outcomes remain OPEN.** A matching
Deployment template cannot establish the security/health of the actual Pod or
its future state. The operator Pod probes here do not expand Witness's signed
schema or read privileges. Current404 cannot claim no historical effect.

Next add a separately versioned signed Pod observation with exact Deployment/
ReplicaSet/Pod UID linkage, approved default-aware projection and current
qualification checks. Then qualify verdict-specific terminal proofs and a new
explicit freeze/KMS/offline outcome profile. Existing v1 outcomes must continue
to refuse v2, including attempts to relabel its retained body as v1.
Continuous production qualification/revocation, authority restore/incarnation
fencing, physical root custody, HA and production rollout remain separate work.
