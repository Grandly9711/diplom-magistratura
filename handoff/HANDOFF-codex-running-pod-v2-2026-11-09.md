# Native Pod v2 body prerequisite — 09.11.2026

Code: `d52e717632c81a31eb150d249427773cc8db2f84`, based on `610add3f`.
One Codex, self-review and local commits; general audit remains deferred.
Evidence: [`RUNNING-POD-V2-codex-2026-11-09-evidence/`](RUNNING-POD-V2-codex-2026-11-09-evidence/README.md).

## Implemented boundary

The proposed running-Pod contract now has a separate native Go body validator,
`ValidateCreateV2`, selected only by the explicit
`aprime/deployment-template-bytes/v2` discriminator. The frozen schema digest is
`sha256:b0d8adac5f4948949efaab7e7b0113496b9556eda3e6c878daf8fe03100884e7`.
The existing v1 codec/body semantics and historical signed documents/goldens are
unchanged. The validator neither rewrites the exact retained bytes nor enrolls
a platform, image repository, principal or trust root.

Every v2 object is closed and every supported field is required: exact target/
owner/labels, one immutable-digest container and replica, Recreate, explicit
`app-runtime` SA/token opt-out, UID/GID10001/nonroot, RuntimeDefault seccomp,
read-only root, no escalation, dropALL and exact CPU/memory/ephemeral-storage
requests/limits. Volumes/Secrets, host namespaces, extra/init/ephemeral containers,
command/env overrides, capabilities and unknown/null/duplicate fields refuse.
The artifact digest is bound to retained context; exact registry/repository and
actual SA UID registration still belong to the future platform authority.

The PEP copies the explicit profile from its frozen command into the opaque
single-use wire. The current bootstrap, policy and final transport remain
**v1-only**. Empty/unknown versions do not select a fallback. Bootstrap refuses
before session/credential/DB composition and the optional write-ahead marker.
Policy refuses unqualified v2 before consume. Transport repeats the explicit
version/body/session checks before TLS, even with a deliberately broken upstream
checker; an already committed use stays burned and never authorizes a retry.

**v2 production dispatch is NOT ENABLED.** A valid body, actual release signature
or matching text `QualificationRef` is insufficient. No v1 capsule/release/outcome
schema was silently extended, and no local boolean creates qualification.

## Bounded test observations

Native codec and actual release/PEP tests cover strict parsing, forbidden Pod/
container fields, scope/digest/replica/resource bounds, explicit version selection,
no body rewrite, no cross-version reinterpretation and no TLS/HTTP on unsupported
profiles. A valid v2 body is a positive control before qualification refusal.
Each adversarial release is signed with the real fixture key and independently
verified before the PEP is invoked; bad crypto is not counted as a policy denial.
Bootstrap tests independently decode their exact DTOs, require v1 to reach the
next specific session-error boundary, and require valid v2 to stop earlier.

`mutations-01` requires complete GREEN → named semantic RED → complete restored
GREEN for four isolated-copy defects: token opt-out removed, bootstrap profile
guard removed, unqualified v2 allowed to consume, and transport fallback to the
legacy v1 parser. Compile/setup/unrelated failures cannot satisfy detection.
This demonstrates those four controls, not complete requirement coverage.

`live-03` runs the real product Go codec and Go DSSE verifier over17 independently
retained-key proposal requests: one positive and16 correctly signed prohibited
bodies. Native verification occurs before issuing the candidate Mutate token.
Direct API bypass then requires403 for those16 negatives. Removing a candidate
binding gives named201; restoring it gives403 and permits the positive201.
The actual Running Pod and UID/GID10001, zero effective capabilities, checked
credential/socket/token absence and HTTP200 are recorded. Protected admitted
Pod/container fields are compared to the signed body. Cleanup and source pins
are true on Kubernetes1.37.0/Cilium1.20.4 with cached pinned Debian/scratch images.

That stand uses the frozen **proposal-only** payload type and a separate direct
API Mutate principal. It is not an enabled production release/Guard/PEP path,
independent Witness observation, complete workload containment or v2 outcome.
The production release/PEP refusal proof is in the separate Go conformance tests.

Full Go build/vet/race/gofmt pass:44 tested packages,2201 test PASS events, zero
FAIL, one pre-existing Groovy test SKIP. Architecture tests run in that suite.
The required current gate passes its current checks and all five nested-module
vets, but remains **BLOCKED / NOT REPRODUCED** at historical protocol verification:
missing Git tree `45512a800a3db5471acf5e532b513176fa11b4a1`. Exit1 is preserved.

The final `v1-live-02` selection/finalization/freeze/KMS regression passes23 cases
with13 signed envelopes, cleanup=true and sourcesUnchanged=true. It installs
unchanged001–022 plus scoped023 and keeps all existing cases, authority, timeouts
and budgets. Actual supported v1 PEP Creates, independent Witness absence,
finalization, frozen payload, UBI OpenBao signatures, explicit faults, currentness,
lost replies and concurrency pass. It does not substitute a candidate v2 direct
API call for a real supported PEP dispatch or deployment success.

## Self-review and retained failed attempts

Self-review found that a policy-only version gate would still allow bootstrap
to compose capabilities and optionally write its admitted marker. The new early
bootstrap gate closes that boundary; its removal must fail the valid-v2 test.
The final transport carries/rechecks the same frozen version instead of guessing
from Kubernetes body shape. No FSM, formal invariant, SQL migration, dependency,
historical packet, v1 signed bytes or existing golden was changed by this slice.

Early bootstrap fixtures contained nil fields, then wrong-capitalization JSON
keys. Adding independent decode and v1 positive controls exposed those mistakes;
preliminary green logs are not accepted bootstrap evidence. The named setup-red
log and snapshots are retained. The first native live fixture incorrectly passed
a map to the struct-only strict decoder; it failed before candidate Mutate use.
It was replaced by a closed typed17-case DTO without widening the decoder.

`v1-live-01` passed all23 behavioral scenarios but its mandatory source pin failed
because a README was added during the run. Its report remains `passed=false`,
`sourcesUnchanged=false`, cleanup=true. A new run is required and recorded rather
than changing that status or excluding the README from the inventory.

## Next integration gate

Implement independently authenticated current platform qualification and an
explicit versioned retained commitment to it before permitting v2 consume/send.
Bind exact API/runtime/CNI/admission/PSA/quota, target, SA UID and image enrollment,
schema/profile digests, authority scope and freshness/rollback policy. Invalid,
missing, expired, forked or stale qualification must refuse before Mutate contact.
Then implement versioned default-aware observation/outcome consumers and qualify
the actual end-to-end A′ path. No new broad Pod/Secret read capability is implied.

The original running-Pod proposal remains a frozen proposal artifact with these
unimplemented acceptance gates. OperationStore restore and root custody remain
their separate open designs; this continuation does not accept or implement all
three ADRs. Restored-primary resume and unconstrained root signing stay closed.
