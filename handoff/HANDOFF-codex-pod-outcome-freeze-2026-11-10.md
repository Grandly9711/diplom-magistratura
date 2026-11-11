# Present-Pod v2 outcome and pre-KMS payload freeze — 10.11.2026

Code: `5c944fd0c579e30850d9f5ab817f6a663460ea28`, base: `77305b83`.
One Codex, self-review/local commits; general audit remains deferred.
[Author evidence](POD-OUTCOME-FREEZE-codex-2026-11-10-evidence/README.md).

## Implemented boundary

New027 and three explicit `aprime-pod-outcome-{prepare,freeze,read}` entry points
prepare and persist an **unsigned** in-toto Statement/v1 for Create-only qualified
present-Pod completion. Predicate URI is
`https://example.invalid/aprime/verified-outcome/present-pod/v2`; the claims are
`succeeded / fields_match / unknown / unbound`. The payload describes observed
intended state, not causal authorship, ownership or continuing Kubernetes state.
No KMS, external CI success, publication, ResourceBinding, owned Update, effect
retry, refund or hold release is enabled.

A separate root-signed `aprime-outcome-authority/v2` policy authenticates that
exact predicate through its own v2 DSSE media type. It binds target, purpose,
epoch/revision, P-256 SPKI and future immutable provider reference. Actual root
crypto, external bundle/root pins and floors are required. Outcome root must
match independent qualification separate-key enrollment and differ from actual
Witness/platform roots. SQL mirrors cannot select a trusted root or waive crypto.

The legacy v1 absence payload/policy/codecs remain closed. SQL001–026, formal
model, old schemas/goldens and frozen historical packets are unchanged. Existing
crypto shares only a private strict primitive behind two fixed media-type entry
points. The opaque platform verification retains a detached exact authenticated
envelope for the new consumer; its signed document and Pod frame do not change.

Prepare compares complete retained CI/intake/plan/body and terminal versions with
immutable admission, original qualified receipt, journal and current selected
proof. Actual Witness DSSE, exact payload/envelope pair, closed native v2 Pod
projection/UID lineage, physical cluster/domain, signed qualification and fresh
independent head are reverified. A DB-only false succeeded is insufficient.
The deterministic codec includes identity/target/artifact/native body, original
terminal proof, raw Witness bytes, actual qualification and outcome policy.

New027 has a separate terminal-only current reader: the original024 reader still
requires verifying and is not reopened. An explicit `pipeline_pod_outcome`
capability is required alongside actual024 Controller LOGIN/OID/purpose/scope.
This role gets no selector/finalizer/raw-table/owner/signing/Kubernetes grant.
Runtime primary/head credentials are distinct; only public signing roots and
the actor's own DB client key enter its read-only mounts.

Freeze opens primary RC, reloads admitted parents, terminal Attempt, current
selected round/request/Witness trust and outcome-head locks, then repeats actual
proof/policy/CI verification. It accepts only identical preflight payload bytes
and hashes of both payload and exact DSSE PAE. One immutable payload per Attempt
and a mandatory audit event commit atomically; a deferred reverse FK prevents an
orphan payload. Informational issuedAt is chosen once. Replay uses stored time
and canonical first command; a different byte string refuses.

Lost COMMIT acknowledgement emits no receipt, even when persisted. Scoped
stable-Attempt recovery returns Historical exact unsigned bytes after revocation;
it grants no current approval and does not automatically resubmit. Missing lookup
does not prove an in-flight transaction rolled back.

## Trust and availability limits

SQL remains metadata. The live test records both an allowed false succeeded with
wrong Witness key and an allowed SQL freeze of semantically equal JSON with an
extra trailing space and matching new hashes. The former cannot prepare/freeze
through the actual runtime. The latter cannot pass `VerifyFrozen`: that future
signer's guard freshly rebuilds expected bytes from actual proof/current policy
and independent CI, then compares exact stored bytes and digests. Its poison
refusal is exercised through a real conformance process, with no Sign port.
A row or digest must never authorize a future KMS call by itself.

Primary and external policy-head authorities have no distributed atomic
transaction or restore fence. Checks are fresh at use, not a lease against later
revocation. Original selected deadline remains an upper bound; expired proof
refuses new freeze/future signing verification. No terminal observation refresh,
late KMS retry, authority-rotation payload rewrite or automatic recovery policy
is introduced. Root custody/restore/current policy distribution remain open.
Witness facts are a bounded eight-read interval and API-reported state, not an
atomic multi-resource snapshot or independent runtime measurement.

## Tested

Final `live-04`:22 checks PASS using real001–027 OperationStore, independent head
PostgreSQL18.6, kind0.33/Kubernetes1.37.0, containerd2.3.4/Cilium1.20.4, Debian
Go1.27.3/OpenSSL3.5.7. Six real Executor Creates and48 independent Witness reads/
six signed Pod bundles. Only cached pinned Docker assets; no Alpine, download,
user cluster or real KMS. Cleanup/source conditions are mandatory and true.

- A positive unsigned preparation is required before negative controls. Foreign
  CI/plan/version, old roles, raw DML/owner access and stale isolation refuse.
- Actual foreign-root policy mirrored as active cannot prepare/freeze. Policy
  change after Prepare invalidates its opaque proposal. Two different preflight
  times yield one frozen payload; another proposal cannot replace its bytes.
- Forced audit insert failure reaches the named server error and rolls payload/
  event back without changing terminal state. A PG/TLS proxy observes backend
  freeze COMMIT and withholds completion: zero CLI receipt, exact historical
  recovery and replay with a different command preserve original bytes/time/ID.
- Actual immutable-payload and historical-scope SQL predicate removals yield
  named semantic RED and restored refusal. LOGIN/OID recreation and registered
  SecurityOperator scope/OID refuse. A writer visibly waits while current
  freeze locks are held; revocation then blocks current use, while history reads.
- Independent head and Witness-key revocations after Prepare block freeze.
  False DB succeeded/wrong-key proof yields no v2 payload. Actual allowed SQL
  byte poison remains explicitly untrusted and fails future exact-byte guard.
- All recorded accounting retains hold1, zero bindings/outcome attestations and
  original succeeded Attempt/Operation. Two legitimate frozen payloads and one
  separately labeled untrusted poison row are counted per run.

Eight new copied-source controls require full GREEN → named semantic RED → full
restored GREEN: retained CI, selected byte pair, locked recheck, current outcome
policy, exact frozen bytes, physical cluster, canonical policy and root separation.
Final full suite:5 tested packages/615 test PASS. Previous five terminal controls
pass over4 packages/605 PASS, and the complete former17-check actual terminal
scenario passes after027. These prove named detections, not coverage completeness.

Full current build/vet/gofmt/race, three evidence suites and five nested module
vets pass:48 tested packages/2555 test PASS/zero FAIL, existing Groovy SKIP. Whole
gate remains exit1 solely because Git tree
`45512a800a3db5471acf5e532b513176fa11b4a1` is missing. Fresh execution of all five
historical PG baselines, v1 real KMS and independent acceptance is not claimed.

Closed v2 schema and exact payload/PAE golden vector are published under
`conformance/podoutcome`. The codec document comes from saved live-03 public lab
bytes and is a serialization fixture, not current authority. Separate manual
PAE/OpenSSL verifies20 positive Pod frames/five trust bundles, three wrong-key
refusals, and26 policy signatures including four expected wrong-root refusals.
Six saved unsigned payloads have matching exact payload/PAE hashes and correct
inner signatures; two byte-poison cases remain untrusted. There is no v2 outcome
signature. Packet binds667 files to code commit plus three cached tool inputs.

## Self-review and retained failures

Reviewed authority/profile separation, independent CI/physical binding, exact
byte pairing, detached qualification data, deadline/currentness rules, separate
connections, parent/head lock order, atomic audit, stable time/command replay,
uncertain COMMIT and actual false DB/poison boundaries. No independent audit is
claimed. Packet checks explicit Go FAIL, mandatory cleanup and source binding;
rehashed injected FAIL/cleanup=false/source-hash faults each require RED followed
by restored GREEN. Its manifest is unkeyed consistency evidence.

`live-01` remains false: the lab issuer signed noncanonical policy JSON, so even
correct-root policy refused. The fixture now serializes exact canonical bytes;
runtime strictness was preserved, a signed noncanonical-policy unit case and
semantic removal control were added, and positive preflight precedes negatives.

`live-02` remains false: JSONB operator precedence parsed the witness key literal
as JSON before the intended audit insert. Parenthesizing the extracted object
fixes it. Self-review strengthened the audit-fault oracle to require the actual
named server error; an earlier generic refusal is insufficient. Bound source
snapshots and both original failed logs remain. `live-03` and final-source
`live-04` pass all22 checks; no red evidence is rewritten or relabeled.

## Next safe slice

Wire an explicit v2 KMS signer: resolve the immutable provider version/SPKI,
read only confirmed frozen bytes, run `VerifyFrozen` over freshly locked proof/
current authority immediately before use, sign exact stored DSSE PAE, verify
the actual returned envelope and atomically admit one attestation. Test uncertain
KMS/COMMIT recovery, DB poison, wrong key, revoke/rotation and exact-byte retry.
Keep offline/current v2 verification, binding/owned Update and production
custody/restore as their own acceptance gates; do not reuse v1 implicitly.
