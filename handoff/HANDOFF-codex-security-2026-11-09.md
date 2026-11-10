# Security implementation handoff — 9 November 2026

Owner task: external `security/DEVELOPER-TASK-2026-11-09.md`, based on `382a1b06`.
Work is solo with self-review/local commits. General audit remains deferred.
The prior evidence-gate work is complete in `51a6a18c`, `382a1b06`, `71b0a868`,
with its separate packet in `0461048f`; it is not counted as a security fix here.

| Finding/slice | Change | Observed test | Status |
|---|---|---|---|
| PLAT-04 admin k3s config | `a584f72c`: persistent private CLI prefix, read-only systemd/effective launch/PID and file metadata guard on fresh/re-run/skip; no admin copy to CI | 13 root/systemd/shell fixtures, real other-UID access denial, 6 baseline shell assertions, two protection-removal RED/restored GREEN controls | FIXED / TESTED supported fixture profile |
| PLAT-04 separate CI principal | Same commit: exact GET-only reference Role and private short TokenRequest/tokenFile config writer | 5 file-writer methods; actual kind API, client-go positive, 10 initial Forbidden cases, two broadened-Role semantic controls and restored denial/positive reads | FIXED / TESTED reference RBAC profile |
| PLAT-01 Jenkins capabilities | `cd53ff73`: empty controller Role; external launcher/deployer; PSA and fail-closed field admission; fresh private controller home and disposable offline build | API-05: 32 Forbidden cases and two semantic controls; runtime-01/network-01: actual Jenkins 2.580.2 builds and hardened Pods; 20 network flows with three policy removal/restoration controls; full Go build/vet/race/gofmt green | FIXED / TESTED one-node reference profile |
| SQL-01 caller scope | Confirmed on001–022; new023 owner-only historical body and SESSION_USER/OID/purpose/scoped gateway, no auto-enrollment | 6 positives/35 denials; two built-in GREEN→namedRED→restoredGREEN controls; real023 finalization/freeze/KMS regression23 cases/13 envelopes | FIXED / TESTED owned full-chain profile |
| Feed reader TLS session expiry | Adapter rechecks actual VerifiedChains before/after Reader using the same static TLS clock; expiry403+close | Real persistent leaf/CA expiry, blocked read, fresh expired handshake and same-SPKI renewal; three GREEN→namedRED→restoredGREEN controls; full Go build/vet/race/gofmt | FIXED / TESTED loopback TLS profile |
| Running Pod profile | `d52e7176`: separate native v2 body codec and explicit profile retained to transport; bootstrap/policy/transport keep v2 dispatch closed | 17 native actual-DSSE cases,16 direct-API negatives, Running candidate Pod, four named removal/restoration cycles, full Go and real v1/KMS regression | BODY PREREQUISITE IMPLEMENTED / v2 DISPATCH NOT ENABLED |
| Platform assertion verification | `0ecb43cf`: new purpose-separated DSSE document, exact independent revision/hash/enrollment and public-only CLI | 40 real CLI processes, actual SA UID recreation, three named removal/restoration cycles; full Go45 packages/2292 PASS | ASSERTION VERIFIER IMPLEMENTED / CURRENT PROVIDER AND v2 CAPSULE OPEN |
| Qualified v2 reference Executor | New dual-root capsule and explicit v2 entry, independent read-only current-head authority, source checks before/after TLS | Actual001–023 PG flow plus second PG/CA;12 loopback checks,5 Go+2 SQL controls, full Go46 packages/2328 PASS | REFERENCE DISPATCH IMPLEMENTED / REAL KUBERNETES AND v2 OUTCOME GATES OPEN |
| v2 real Kubernetes / Deployment inspection | `d11da5f1`: explicit v2 PEP with actual kind/Cilium and separate signed exact Witness GET; default-aware v2 matcher |10 live checks, one runtime Create/six Witness GETs,5 Go controls + named server scope, full Go46 packages/2364 PASS | OWNED KUBERNETES / SIGNED DEPLOYMENT INSPECTION TESTED; SIGNED POD AND TERMINAL v2 OUTCOME OPEN |
| OperationStore restore / root custody | Separate proposed ADRs and acceptance matrices; focused source/recorded lab mount inventory | No new restore/custody protocol implementation or physical isolation proof claimed | OPEN DESIGN / READY FOR OWNER DECISION |

P1 packet: `SECURITY-K3S-codex-2026-11-09-evidence/`. The actual kind profile was
Kubernetes v1.37.0, kind v0.33.0 on the existing pinned Debian node image and an
owned internal Docker bridge (`10.239.91.0/24`); cleanup succeeded. CA/client keys,
admin config and the real short-lived token were private temporary files and were
removed. The packet contains safe API responses, public object metadata, command
metadata and source pins. Two real Role mutations are detections of those exact
errors, not completeness of the capability threat model.

The k3s installer itself was not run on a VPS or real k3s service. Its shell
branches and systemd records are explicit fixtures. Linux owner/mode, PID and
cross-UID filesystem access are real inside the disposable Debian Docker
container. Original world-readable mode and guard bypasses give six semantic
failures; the same oracles pass after the fix. The systemd JSON signature was
checked read-only on the host without logging arguments. Self-review found that
k3s hides process title: a positive counterexample is retained, and checking
`/proc/cmdline` was replaced by typed systemd ExecStart linked to MainPID. The
supported unit has literal private flags first, no conflicting drop-ins/hooks,
no pending reload, a root process and actual root:root 0600 file. Unknown profiles
refuse; the tool does not restart, chmod, copy or rotate existing credentials.

Early root-fixture setup attempts used a noexec tmpfs and a cross-filesystem
hardlink. Their failures remain in `fixture-setup-failures/`; they are not semantic
detections. The corrected fixture uses an executable private /stand and links
within the synthetic config filesystem. No TTL, timeout, authority or negative
case was relaxed to make it pass.

The reference CI Role cannot subtract external group/ClusterRoleBinding grants;
those require operator inspection on another installation. No Jenkins build
placement, workload-creation admission or NetworkPolicy enforcement is qualified
by this read-only CI slice. No production/user cluster, real credential rotation,
Go domain/application, signed profile, historical migration/evidence or golden
bytes were changed. The historical gate with its missing Git revision remains
BLOCKED / NOT REPRODUCED. The separate PLAT-01 qualification follows below.

## PLAT-01 bounded API/build/network result

The new `SECURITY-JENKINS-codex-2026-11-09-evidence/` packet records the exact tuple.
`api-05` passed with cleanup/source pins unchanged. The old Role let the same
valid controller token GET a synthetic Secret (200); applying the empty Role
changed the real response to Forbidden (403). Removing the build admission
binding let the launcher create a Pod with the foreign SA (201); restoring it
gave Forbidden and the valid positive Pod still passed. The deploy token changed
only its enrolled app template; direct foreign-target/Secret/replica/template
deviations were refused. This does not subtract unknown external grants.

`runtime-01` passed on Kubernetes 1.37.0/Cilium 1.20.4 with fresh storage and the
published Jenkins 2.580.2 Debian/JDK21 image. Operator-only core Freestyle ran on
one disposable inbound agent with one executor, no workflow/provider plugins and
controller executors=0. A real offline CLI build completed SUCCESS and archived
the binary. Runtime inspect and actual admitted Pods are recorded, with the
one-use connection value redacted. The agent had UID/GID 10001, zero effective
capabilities and no checked Kubernetes/control/cloud/DB tokens or runtime sockets.
The deploy identity stayed outside Jenkins. The whole owned cluster was removed.
This first build result by itself did not qualify NetworkPolicy enforcement.
The separate `network-01` run repeated the actual build/API checks and measured
20 real connections: six healthy/allowed replies, ten denied replies and four
named illegal successes after individually removing the three network policies.
Restoration blocked those same flows, while DNS/agent→controller and live backend
controls passed. Job→API used normal TLS and a public CA only, no job credential;
this is network evidence, separate from the actual scoped API Forbidden checks.
Seven Cilium barriers required exact policy names and realized endpoint revisions.
Cleanup and source pins passed. This qualifies only the measured one-node tuple,
not a vendor support claim for Kubernetes 1.37 or a complete containment proof.

Go qualification after adding the public fixture: build/vet/race/gofmt all exit0,
43 tested packages and 2119 test PASS events, zero FAIL events; the pre-existing
Groovy runtime test remains SKIP. Architecture checks ran within the full Go run.

Harness corrections retained as failed attempts: API-01 name conflict ran before
admission; API-02 lacked explicit Forbidden reasons (validation rules unchanged);
API-03 used an incoherent privileged/escalation combination rejected as Invalid
before admission. API-04 hit the asynchronous binding cache. API-05 uses a bounded
dry-run watch barrier, followed by the same real negative/removal/restored-positive
calls. No schema/setup refusal counts as a semantic detection, and no security
condition, authority, TTL, resource or timeout was increased to obtain PASS.

## SQL-01 confirmed and fixed

`72826219` preserves the full-chain counterexample: legitimate registered A/B
Controllers each record their own unverifiable result, then A records invalid
for B with SQLSTATE00000. Full001–022 was installed, with effective PUBLIC,
direct/default/group LOGIN ACL, membership/SET ROLE and registry/OID inventories.
This confirms the static hypothesis; no cryptographic claim is made for the
SQL metadata fixtures.

New `023_scoped_signature_checks.sql` moves the unchanged historical body to an
owner-only function, removes retained/default/direct grants, and keeps the public
API signature behind an owner-owned scoped gateway. The actual SESSION_USER,
pinned role OID, controller purpose/membership and immutable
evidence→Request→Attempt→Effect→admitted Plan scope are required before writing.
Nested SECURITY DEFINER calls do not turn current_user/owner into caller authority.
No historical migration, finalization semantics or permanent-invalid policy changed.

`green-03` and all three restored/initial green phases of `controls-02` passed
six own results and35 expected refusals. Every denial compares the full signature
ledger, selections, Attempts and Operations before/after. A/B valid, invalid and
unverifiable with correct/foreign bundles, nested calls, SET ROLE, unknown/wrong
purpose/deleted/recreated LOGINs, direct/default/private-helper access and own
write-once/permanent-invalid policy are included. The two controls each require
GREEN→named semantic RED→restored GREEN: remove scope predicate; regrant retained
helper EXECUTE to the synthetic direct LOGIN already possessing schema USAGE.

`live-01` adds022/023 to the existing real outcome-sign suite, keeping all its
positive/negative cases and budgets. Actual kind/Witness/Controller selection,
qualified absence finalization, frozen payload and UBI OpenBao KMS path passed23
cases with13 signed envelopes. Lost replies, concurrent signers, current expiry,
scope/OID, budget, actual signature and no-extra-Kubernetes-I/O tests passed.
Cleanup/source pins are true. Only public module/cache mounts were remapped from
lost `/tmp` to the persistent ignored workspace cache.

Install023 quiescently after022 as the trusted owner. Every runtime Controller
must already have an explicit operator-approved observation principal purpose,
scope and current role OID; group membership is insufficient. The migration does
not guess scopes or auto-enroll old broad LOGINs. This does not permit primary
restore or grant SQL the ability to verify DSSE.

New packet `SECURITY-SQL-SCOPE-codex-2026-11-09-evidence/` preserves setup failures:
incorrect composite nonce extraction, a duplicate authorizer fixture envelope,
an incorrect evidence column assumption and repeated target identity collision.
None counts as a scope denial. First-wrapper cleanup called the wrong method;
the failed status remains false, and the exact owned container was then manually
removed (recorded separately). Later cleanup checks the real `down()` boolean.
The first ACL mutant granted EXECUTE without schema USAGE and remained blocked;
the parent control correctly failed and did not count it as a detection. The
corrected direct-LOGIN mutant has preexisting USAGE, and both restored cycles pass.

## Feed reader TLS expiry

The supplied independent probe is preserved byte-for-byte in the new TLS packet.
Its same-channel counterexample was adapted to an event-controlled trusted clock,
explicit403/close/no-snapshot and read-count assertions, avoiding sleeps and
acceptance of EOF/setup errors as a denial. Both baseline runs showed five named
HTTP200-vs403 failures: persistent leaf/CA expiry, blocked-read leaf/CA expiry and
old-channel expiry after same-SPKI certificate renewal.

The HTTP adapter now requires at least one complete actual TLS VerifiedChains
path to remain valid before Reader.Read and again after it. It uses TLS's inclusive
X.509 time bounds and the same captured trusted TLS Time function (system clock
when nil). A dynamic GetConfigForClient profile is rejected before binding so it
cannot substitute another clock/authentication config. Existing CA/clientAuth,
SPKI, exact Host/route and public read-only semantics are retained.

Expiry returns403 with Connection:close; pre-read expiry never calls Reader and
post-read expiry discards its result. Loopback tests require that exact response
before testing EOF. A fresh expired certificate is rejected specifically as
expired; a renewed certificate with the same SPKI succeeds on a new channel while
the old channel is denied. A separate predicate matrix checks missing/empty/nil,
not-yet-valid and alternate complete verified paths.

Focused delivery tests and three isolated-copy removal/restoration controls pass.
Removing the first guard permits a forbidden Reader call; removing the second
releases a snapshot after blocked-read expiry; checking only leaf misses CA expiry.
Each must fail its named semantic assertion, with the full suite green before
and after restoration. Full Go build/vet/race/gofmt and architecture checks pass;
no historical protocol/golden/schema/KMS source was changed.

## Reviewable design decisions

The [running-Pod v2 ADR](PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.md) has an exact
closed schema, structural body diff, version/signature/consumer impact and runnable
Docker probes in `PROPOSED-RUNNING-POD-v2-2026-11-09/`. Sixteen cryptographically
valid prohibited bodies fail client policy and real direct API under a separate
Mutate principal. The restored positive creates a Running hardened Pod; live-02
compares all protected Pod/container fields against the signed desired body.
The unchanged production v1 codec separately accepts its old example and rejects
the proposed v2 body. No v2 path was enabled in A′, and candidate-only signatures
are not a complete accepted release-authorization profile.

Separate [OperationStore restore](PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.md)
and [root custody](PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.md) decisions include concrete
records/lifecycle, authority/failure boundaries and future positive/negative test
matrices. Restore selects independent monotonic one-use authority, old-primary/
credential/channel fencing, re-enrollment and reconciliation; current no-resume
after rollback remains. Root proposal selects offline root, scoped delegated
deny publisher, independent semantic signing/verifier restrictions and explicit
revocation/rotation. Unconstrained HSM Sign is insufficient.

The focused `ROOT-CUSTODY-INVENTORY-2026-11-09` source/recorded-mount inventory
keeps the file-root limitation and physical trust-domain assumptions explicit.
These are owner-reviewable **open designs**, not implemented guarantees. They
remain staged after owner acceptance as requested. General audit is deferred;
the current fixes and their bounded observations do not constitute full A′
architecture/production acceptance.

## Native running-Pod body prerequisite

Continuation `d52e7176` implements only the separate v2 body validator and explicit
version/no-fallback boundaries. It grants no platform authority or v2 dispatch;
the original frozen proposal's remaining acceptance gates still apply. Current
v1 signed formats, FSM/formal/SQL and historical evidence remain unchanged.
Full Go:44 tested packages,2201 test PASS, zero FAIL, old Groovy SKIP. Final owned
v1/KMS regression:23 cases/13 envelopes with successful cleanup and source pins.
The first v1 repeat was correctly rejected for adding a README during the run;
its false status is retained, and a new fixed-source run passed. Independent
current signed platform qualification and versioned downstream consumers are
next. [New bounded handoff and evidence](HANDOFF-codex-running-pod-v2-2026-11-09.md).

The next bounded continuation `0ecb43cf` verifies a separate signed platform
assertion and exact independent enrollment/reference, including namespace/SA UID,
exact image reference and policy/runtime digests. A real public-only CLI and
controlled owned-stand issuer fixture passed40 process checks and actual SA
recreation. This adds no production dispatch capability or dynamic rollback floor.
The current provider/capsule lifecycle and downstream v2 consumers remain open.
[Platform assertion handoff/evidence](HANDOFF-codex-platform-qualification-2026-11-09.md).

The subsequent [qualified capsule-v2 reference path](HANDOFF-codex-executor-capsule-v2-2026-11-09.md)
adds the separately versioned dual-root capsule and independent fresh current-head
provider. Explicit v2 dispatch now works through real PG admission/Guard/PEP and
loopback mTLS; old v1 stays separate. This is not yet the real Kubernetes/Witness/
outcome path or production qualification/publisher acceptance. Independent
authority restore/root custody remain open; no historical evidence was rewritten.

The [real Kubernetes/Witness continuation](HANDOFF-codex-executor-v2-kubernetes-2026-11-09.md)
now exercises explicit v2 Create on kind/Cilium and a separate default-aware
Deployment inspection over unchanged signed Witness bytes. Actual Pod/runtime
probes remain operator evidence; they do not silently extend the signed profile.
Old v1 terminal/outcome gates still refuse v2. Versioned signed Pod evidence and
qualified terminal/KMS/offline v2 outcomes remain the next separate slice.

10 November continuation: [signed present-Pod proof](HANDOFF-codex-signed-pod-proof-2026-11-10.md),
code `4fce2eb7`, now supplies a separate protocol/024 gateway and collector/
inspector. Actual kind/Cilium run passes14 checks: two Executor Creates,40
independent Witness reads/five signed bundles, actual drift/recreation, uncertain
charge COMMIT, scope/OID/claim/CAS/ACL and head/key revocation. Five Go and two SQL
semantic controls plus the old v2/live regression pass; full Go47 packages/2415
test PASS. Standalone PAE/OpenSSL verifies7 Pod envelopes/3 trust bundles. This
closes the reference signed-Pod collection/inspection prerequisite only. Results
remain nonterminal/history unknown; terminal v2 verdict/outcome/KMS, production
qualification, custody and restore stay open. Historical gate remains blocked
by absent45512a8. Solo self-review/local commits; general audit deferred.

The next [qualified Pod selection slice](HANDOFF-codex-pod-selection-2026-11-10.md),
`dce355cd`, adds025 and separate selector/history entry points. Real locked
crypto/currentness/CAS,7 immutable records across2 DBs, late-write rollback,
actual lost-COMMIT stable-ID recovery, queued issuer, scope/OID/ACL/RC and nine
proof substitutions pass14 checks. Four new Go/two SQL controls and the old Pod
regression pass; full Go47 packages/2446 test PASS. Selection leaves verifying/
indeterminate, hold and zero bindings/outcomes unchanged. It is historical proof
metadata, not terminal authority. Terminal v2 outcome/KMS and the previous
production custody/restore/qualification gates remain open; audit stays deferred.

The [qualified Pod terminal continuation](HANDOFF-codex-pod-finalization-2026-11-10.md),
`bbab1875`, adds026 and Create-only verifying→succeeded with exact independently
retained CI/plan/body and actual qualification physical cluster/domain binding.
Fresh locked crypto/currentness/CAS, atomic proof/state/journal/original receipt,
real lost-COMMIT recovery, competing finalizers and head/key revocation pass17
live checks. Previous selection live14 checks and9 Go controls pass; full Go47
packages/2486 test PASS. Five new Go/two SQL semantic controls pass. The allowed
SQL credential can still assert false DB succeeded without crypto; this is
explicitly tested as untrusted metadata, with no binding or attestation, and
runtime/OpenSSL/v1 outcome refusal. Future v2 outcome must independently verify
raw proof/retained CI/current authority before freeze/sign. Binding/owned Update,
external v2 outcome/KMS, production custody/restore/qualification remain open.
Historical gate stays blocked by45512a8; solo self-review, general audit deferred.

The [v2 outcome/pre-KMS freeze continuation](HANDOFF-codex-pod-outcome-freeze-2026-11-10.md),
`5c944fd0`, adds027, a separate root-signed policy/profile and unsigned exact
Statement/PAE freeze. Actual proof/current head/qualification/CI/authority checks
repeat under locks; atomic audit and stable time/command survive lost COMMIT.
False DB succeeded with wrong key cannot prepare/freeze. An allowed SQL byte
poison cannot pass the future exact-byte guard. Final22-check live,8 Go/two SQL
controls, former17-check terminal live/five controls and full Go48 packages/2555
PASS succeed. No KMS/signature/binding/retry/hold release is enabled. Expired
proof/rotation rewrite and production custody/restore/current policy distribution
remain open; historical45512a8 blocks the whole gate. Solo self-review/local
commits; broader audit stays deferred. Failed issuer/SQL runs remain preserved.

The [v2 KMS signing continuation](HANDOFF-codex-pod-outcome-kms-2026-11-10.md),
`6a938272` + `11e62d2a`, adds028 with confirmed marker/two-contact grant, exact
frozen PAE, restricted real UBI Transit nonexportable P256, actual returned/saved
DSSE verification and atomic canonical envelope/audit. Fixed round budget retains
uncertainty; actual lost marker/accept COMMIT, concurrent signers, TLS/post-Sign
revocation, DB fake envelope and frozen poison refusals pass28 live checks over
17 Creates/136 Witness reads. Self-review fixed inherited Controller issuance:
required membership keeps LOGIN/OID enrollment with INHERIT FALSE/SET FALSE,
clock granted explicitly, and signing APIs reject broad memberships. Five new
Go/three SQL controls plus eight former Go/22-check freeze regression pass.
Full Go48 packages/2576 PASS; saved-byte OpenSSL41 envelope-record checks and two
false signatures pass. Earlier failures remain failed/source-pinned, including
snapshot packaging and foreign-signer fixture errors.678 files bind to code;
cleanup/source pins true. Whole gate still blocked by45512a8. External independent
v2 consumer, production custody/restore/current policy distribution, binding and
owned Update remain open. Solo self-review/local commits; general audit deferred.

The [independent v2 consumer continuation](HANDOFF-codex-pod-outcome-consumer-2026-11-10.md),
`c994e14a` + `5f57b2ee`, adds public-only explicit-AsOf and mandatory floor/head
current consumers without changing original profiles/SQL/formal/goldens. Actual
outer ECDSA precedes parsing; independent CI/plan/physical target, both signed
key states, Witness, qualification, protected Pod projection and deadlines all
reverify. Current uses confirmed independent CAS/local persistence and repeated
active head reads, refuses config AsOf/fallback, and preserves known deny under
local rollback/recovery. Live1 Create/8 reads,50 offline vectors/15 current calls,
real lost floor COMMIT and separate recovery role pass; all services stop before
network-none offline matrix. Seven source/two CLI controls and full Go48 packages/
2654 PASS succeed. A first floor mutant survived the one-step test and remains
FAILED; an added two-step rollback test detects it without weakening the old case.
Saved-byte OpenSSL verifies actual valid/malicious signatures separately.696 code
inputs bind to Git; cleanup/source pins true. Whole historical gate still blocked
by45512a8. V2 SecurityOperator-to-signed-state publication/delivery, active refresh,
production custody/whole-authority restore, binding/owned Update remain open.
Current trust is bounded KNOWN state, not global latest or distributed atomicity.
Solo self-review/local commits; general audit stays deferred.
