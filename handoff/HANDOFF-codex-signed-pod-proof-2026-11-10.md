# Executor v2 → signed present-Pod proof — 10.11.2026

Code: `4fce2eb72022d6858068efc6aa120929ee51a262`, base: `07272e7f`.
One Codex, self-review and local commits; general audit remains deferred.
[New evidence packet](POD-PROOF-codex-2026-11-10-evidence/README.md).

## Implemented

The qualified Executor v2 now has a separately versioned present-Pod Witness
protocol and public collector/inspector entry points. Its DSSE payload type is
`application/vnd.aprime.pod-observation.v1+json`; its closed canonical message
is `aprime-pod-observation/v1`. Old Deployment-only v1 signed frames and old
selection/finalization/outcome codecs are not extended. The new result profile
is `aprime/deployment-pod-owned-fields/v1`.

Migration024 registers explicit new-protocol requests using the existing
post-dispatch nonce/round issuer. A separate Witness LOGIN/OID claims one request
once. Eight exact next-ordinal charges must be confirmed before the fixed reads
of Namespace, ServiceAccount, Deployment, selected ReplicaSet/Pod Lists, exact
ReplicaSet/Pod and final Deployment. Lost/uncertain COMMIT grants no GET; a failed
claim cannot resume, reset or refund. Latest issued rounds block older proofs,
including while unanswered. Old collection refuses new requests before its GET,
and old signed-observation insertion has a separate blocking trigger.

The two lists are unpaginated/bounded and names cannot supply URLs/selectors.
Exact controller owner UIDs link one active ReplicaSet and one Pod to the
Deployment. Selected List/GET objects must match UID/resourceVersion and parsed
content; both Deployment reads must keep UID/resourceVersion/generation/spec.
Actual typed List items can omit both TypeMeta fields. Only this absent pair is
inherited from an already checked PodList/ReplicaSetList type; explicit partial,
null or foreign types refuse. Exact raw response bytes are still signed.

The native v2 retained body and qualified namespace/SA UIDs, PSA, immutable
image, node, security/resource fields and narrowly listed API defaults are
compared. API-reported Running/Ready/container user/image/restarts are checked.
This is a bounded read interval, not an atomic multi-resource snapshot, causal
ownership proof or hardware/runtime measurement. A correct signature over
unsafe fields yields `differs`; stale, ambiguous or untrusted evidence yields
no trusted result. Every accepted result has historical effect `unknown`.

Both processes require separate primary and independent-head credentials and
trusted retained roots/work. Each contact/admission/inspection renews current
primary scope/trust/time, exact active head and actual platform qualification
signature/time. Head reads bracket qualification verification. Inspection also
renews current primary state after crypto/projection. This is read authority
under an externally retained exact head; it neither renews the old send lease
nor re-verifies the former outer capsule or grants a new send. Head change needs
new trusted configuration. Witness alone receives Kube/signing credentials;
inspector receives neither. SQL admits metadata/bytes, without a crypto valid
flag, terminal evidence or ownership/KMS authority.

## Tested

`live-05`:14 checks PASS, cleanup/source pins true. Real001–024 OperationStore,
separate current-head PostgreSQL18.6, actual Go processes, kind0.33.0 /
Kubernetes1.37.0 / containerd2.3.4 / Cilium1.20.4. Only existing cached pinned
Docker assets were used; no Alpine, downloads, user cluster or real KMS.

- Two actual Executor Create201 receipts and40 separate Witness GET/List
  responses under its own CSR principal; five signed bundles of eight reads.
  Actual apiserver audit fixes actor, method, URI, successful response and UID.
- Real Running/Ready protected Pod matches. An actual extra toleration gives
  a newly signed `differs`; controller recreation gives a fresh matching proof
  with a different Pod UID and no causal attribution.
- Lost contact COMMIT completion: server committed charge1, client refused,
  no Kubernetes GET, no resume. Pending latest round blocks an older match.
- Exact ordinal CAS/limit8, scope, same-key sibling claim owner, raw-table/owner
  ACL and drop/recreated LOGIN/OID denials. Two owned-DB predicate removals
  produce named semantic RED, with restored refusals and positive scoped read.
- Allowed SQL metadata admission with a wrong-key signature cannot fool the
  actual inspector. An explicit fresh correct round recovers. Independent head
  revoke refuses saved proof and a new claim before GET; actual Witness key
  revocation invalidates the preceding correct signed proof.
- No ResourceBinding is created; new processes expose no terminal/KMS port.
  The separate old live regression still refuses v1 selection/outcome for v2.

Five new copied-source controls each require full GREEN → named semantic RED →
restored full GREEN: parent UID, reported Linux UID, confirmed charge, current
head, actual signature. Each green run has4 tested packages/475 test PASS.
The previous five v2 projection/outcome controls also pass the same sequence
with4 packages/451 test PASS. The old actual Kubernetes/Deployment Witness
scenario passes10 checks after024: one Create/six GETs and unchanged v1 outcome
refusal. Both live stands include their explicit server-admission scope control.
These are specific detected faults, not a coverage-completeness claim.

Full final build/vet/gofmt/race, evidence tests and five nested driver vets pass.
Root race:47 tested packages/2415 test PASS/zero FAIL; existing Groovy test SKIP.
The complete gate remains exit1 solely because the pinned historical Git tree
`45512a800a3db5471acf5e532b513176fa11b4a1` is absent. Historical packets are
unchanged. No fresh run of all five separate historical PG baselines is claimed.
An additional standalone Python PAE builder/OpenSSL3.5.7 verifies7 saved Pod
envelopes and3 trust bundles; this checks signatures without project Go code.

## Self-review and retained failures

Reviewed one-use accounting, current authority/time, exact raw-byte signature,
UID graph, explicit defaults, scoped role/OID/ACL, old-profile isolation and
credential mounts. No general/independent audit is claimed. Code/source binding
covers622 files plus3 separately recorded cached tools, verified against Git.
The packet checker rejects rehashed injected Go FAIL, cleanup=false and a wrong
source hash, with restored GREEN. Its manifest is unkeyed consistency evidence.

`live-01` and `live-02` remain false: typed List item TypeMeta was absent; the
second report locates refusal after5 charged200 reads. The exact absent-pair
fix has a positive case and signed partial/foreign/null negative cases.
`live-03` remains false because the SQL test helper expected a single-line
function definition; transfer now uses exact UTF8 hex. `live-04` remains false:
the CAS mutant was correctly detected, but its exception class came from a
different loaded module; the corrected handler also requires the named oracle
and actual SQL success. Source snapshots and all cleanup/source=true results
remain in the new packet. Initial standalone OpenSSL check also stays false:
PostgreSQL wraps outer base64 with LF; the corrected decoder permits only those
outer LF characters and leaves signed bytes exact. No red log was overwritten.

## Open / next slice

Terminal v2 Witness-to-verdict/outcome authority, versioned outcome profile,
frozen payload and KMS signing remain OPEN. Next: define and test their explicit
profile/context commitment and finalization authorization while retaining old
v1 refusal. Production qualification publication, physical root custody,
OperationStore restore protocol, broader platform/HA proof and Argo CD remain
separate open work. Current static server admission is a reference prerequisite,
not a production release-verifying admission controller.
