# Qualified Executor capsule v2 reference path — 09.11.2026

One Codex with self-review/local commits; general audit remains deferred.
Code: `095ff59e1468163c124227faf3ceb54683474d79`, base: `4361d130`. New evidence:
[`EXECUTOR-CAPSULE-V2-codex-2026-11-09-evidence/`](EXECUTOR-CAPSULE-V2-codex-2026-11-09-evidence/README.md).

## Implemented

The new closed `aprime-executor-policy/v2` capsule authenticates one exact retained
command/body and a separate platform qualification envelope under two independently
supplied roots. The old v1 document, Policy JSON, body semantics, constructors and
`aprime-executor` entry point remain v1-only. The new explicit
`aprime-executor-v2` path is selected by `aprime-executor/v2` config, never by body
shape or a fallback. Configuration/public roots come from outside both stores.

`SourceV2` checks exact service/incarnation/enrollment/current capsule revision and
payload hash, outer signature, root identity/purpose/epoch, complete frozen command,
body hash, actual captured CA/server/session, qualification root/hash/epoch,
independently retained platform enrollment, exact image reference and time. It
reads the independent head again after verification and refuses changed/inactive/
unavailable state. No local head/cache can substitute for these fresh reads.
An opaque qualification now retains its checked domain/root/separation provenance;
this changes no signed qualification or operator-result JSON bytes.

`QualifiedValidator` additionally binds that opaque proof to the command and live
gate qualification commitment, then performs the unchanged actual release/artifact
checks and final primary-clock check. The reference string is a versioned hash
over qualification ID, decimal revision and payload digest separated by NUL.
A matching database string grants nothing without both current signatures.

The separate qualified Creator requires a current authority port. It authenticates
the same frozen wire before TLS and again after handshake alongside the ordinary
PEP recheck. Default constructors retain their exact v1 guard. Copies/replay,
redirect/retry/SSA/adoption and unsupported modes still refuse. A spent use,
charges/hold and uncertain marker remain conservative after any refusal.

New `sql/policyhead/001_current_capsule.sql` is installed on an **independent**
management primary, not into OperationStore migrations. It has separately registered
service/incarnation, per-policy enrollments/history/current head and actual LOGIN/
OID/purpose scope. Runtime has only read-only `current_head` EXECUTE. Trusted-owner
publication checks the actual SESSION_USER owner membership as well as its ACL,
locks the old head, requires exact revision AND digest and appends the next head
atomically. Missing state never initializes itself. Function search paths and
object names are fixed. Reader membership or SET ROLE cannot replace enrollment.

The native reader uses explicit IP/port/LOGIN/pinned mTLS, rejects ambient PG*
configuration and has no pool/reconnect/write/retry/publisher API. Each lookup is
a fresh primary READ COMMITTED transaction; unconfirmed COMMIT returns zero.
It rechecks loaded client certificates and actual complete verified server paths
against the primary clock before/after each read, so a persistent channel does
not extend those observed certificate validity windows.

## Tested scope

Final Go build/vet/race/gofmt and evidence suites pass;46 tested packages,2328
test PASS, zero FAIL, the pre-existing Groovy test SKIP. Architecture policy
grants only the exact new driver/shared-port bridges; negative boundary cases
retain other adapter/application/subpackage restrictions. Five new Go controls
require full GREEN → named semantic RED → full restored GREEN for current-head
Active, the second head check, exact image repository, and before/after-TLS source
checks. Existing four v1/version/body controls and three platform qualification
controls still detect their original defects without weakened assertions.

`live-04` passes12 integration checks with cleanup/source pins true. Two owned
PostgreSQL18.6 instances, distinct CA/credentials/networks/data volumes and actual
001–023 producer/Guard/marker/consume APIs are used. Real Go runtime processes get
only their own read-only client/public mounts; test signing/CA/server keys remain
outside runtime mounts. No Alpine/user cluster or image pull is used.

The real reference path admits the signed v2 request, freezes the Plan/Guard,
reserves budgets, confirms marker/consume and emits exactly one byte-identical
POST over real mTLS. Replay does not send another request. Attempt remains
executing/may_have_been_sent, Operation indeterminate, use spent, budgets consumed
and hold retained. HTTP201 creates no ResourceBinding or terminal success.

Independent head revocation during TLS completes handshake, then prevents HTTP
while preserving consumed use. A new process with restored old capsule/config
still refuses the new independent head. A separate controlled TLS PG proxy drops
the actual read-only head COMMIT completion: the runtime withholds that read and
does not create a marker/spend/use or send HTTP. Both outer/inner signature faults,
foreign command, legacy capsule and foreign service incarnation refuse before
marker. The bad-inner-signature case has a correctly re-signed outer capsule and
a matching forward-published current revision, avoiding a wrong-hash refusal.

Real LOGIN SQL tests cover own/cross enrollments, group/SET ROLE, read-only table/
publisher/enrollment privileges, wrong policy label, stale transaction isolation,
drop/recreate OID, explicit re-enrollment and exact owner publication CAS. An
intentional direct publisher EXECUTE grant still cannot replace actual owner
identity. Removing the scope predicate actually exposes a foreign head; restoring
it refuses again. Removing prior-digest CAS actually accepts stale publication
inside a transaction; rollback restores both function/data, then the same stale
call is refused. Those are two specific SQL detections, not exhaustive coverage.

## Self-review and retained failures

`live-01` is a setup failure: the new input override expected a pair, but its
parent returned a prepared dictionary. The script snapshot/report remain false.
`live-02` is an intermediate successful8-check run. `live-03` passes runtime/scope
checks but correctly fails the CAS control for a wrong reason: pg_get_functiondef
output lacked the statement terminator needed by the persistent psql fixture.
The syntax error is not counted as a mutant detection; the snapshot/false report
remain. `live-04` terminates the fixture statement correctly and adds the actual
lost-read-COMMIT test. No authority, timeout, TTL, budget or test assertion was
relaxed to make these pass.

The new packet binds599 final source files to the code commit and includes an
exact file/hash manifest. Its consistency checker passes three additional
GREEN/RED/restored-GREEN controls: rehashed explicit Go FAIL, cleanup=false and
incorrect source binding all refuse. This is recorded author consistency, not
an independent audit. Temporary containers/networks/volumes/private files are
absent after cleanup; no private-key PEM is included in the public packet.

Self-review added explicit actual publisher identity inside SECURITY DEFINER,
complete source recheck before/after TLS, exact image repository binding, opaque
token provenance and current management-channel certificate checks. Generic
accepting-checker fixtures demonstrate that the transport's own authority checks
still refuse before TLS/HTTP. The normal existing PEP recheck remains mandatory.

Related invariants: I01/I06/I08/I10/I11/I12/I14/I15/I28; existing ownership,
verdict-specific finalization and I29/I31 remain unchanged. No existing SQL001–023,
formal/FSM, dependency, original v1 golden or historical packet was rewritten.
New head publication is an independent owner transaction, not a new terminal
Operation transition. The full historical gate remains **BLOCKED / NOT REPRODUCED**
because Git tree `45512a800a3db5471acf5e532b513176fa11b4a1` is absent.

## Limits and next safe gate

**Explicit qualified v2 reference dispatch is implemented; production acceptance
is OPEN.** The successful endpoint here is loopback HTTP over real mTLS, not
Kubernetes. Namespace/SA/runtime/admission/CNI facts and qualification publication
are privileged test fixtures, not independently observed live Kubernetes facts.
Earlier candidate Pod conformance is separate and cannot replace this next gate.

Next compose the same current-head/dual-root entry point with the owned real
Kubernetes Pod-v2 stand, actual scoped Mutate credentials, server-side policies,
current qualification facts and API audit. Then add default-aware independent
Witness/Pod and outcome consumers; old v1 outcomes do not assert v2 hardening.
Automated production issuer/revocation enrollment, physical trust-domain isolation,
whole independent-authority restore/incarnation fencing and root custody remain
separate open work. Local restore protection assumes the independent authority
itself is retained; it is not a proof against rolling back that authority too.
Unpublished changes remain bounded by signed lease expiry (at most120s). Current
checks do not atomically retract an HTTP request already written to Kubernetes.
