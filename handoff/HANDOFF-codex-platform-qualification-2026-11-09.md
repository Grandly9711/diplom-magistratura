# Signed platform assertion verifier — 09.11.2026

Code: `0ecb43cf8ebdc2197578e2d0862402f2d336658c`, base `5867d5a5`.
One Codex, self-review and local commits; general audit remains deferred.
[New author evidence](PLATFORM-QUALIFICATION-codex-2026-11-09-evidence/README.md).

## Implemented

New pure application scenario `platformqualification` and the real `platformcrypto`
adapter verify the separate closed DSSE profile `aprime-platform-qualification/v1`.
The caller supplies current root policy, an exact qualification ID/revision/
payload-digest reference and independently retained full enrollment. The checked
document never supplies its own expected platform or selects a root via keyid.
The root is purpose-scoped `platform_qualification` and must differ from all five
configured release/artifact/executor-policy/Witness/outcome roots; those roots
must also be distinct. Key/byte correspondence is checked by the crypto adapter.

The comparable enrollment includes profile/schema/policy version, endpoint/CA/
SPKI/cluster identity, namespace and SA UIDs, exact workload/owner, exact image
repository AND digest, API/CNI/runtime tuple, restricted PSA/version and hashes
of Deployment/Pod admission, namespace network policy, quota, SA/RBAC, runtime
configuration and qualification evidence. Every scalar must match. A correctly
signed assertion for another enrollment is rejected with no usable result.

Only the existing frozen running-Pod v2 schema digest is supported. Its constant
now has one application-level definition shared by the old native codec alias;
the value/body semantics are unchanged. No v1 release/policy/outcome wire was
widened. New signed document JSON fields/schema are published together.

Root purpose/status/domain/epoch, exact signed bytes/reference, Active, issuer,
lease/anchor windows, cancellation and time sampled again after crypto all gate
verification. Maximum lease is120s; expiry is exclusive. An observed backwards
clock fails. Returned `Verified` is opaque, detached and not serializable into
an Executor capability. There is no automatic root discovery, fetch or retry.

`aprime-platform-verify <trusted-config.json> <envelope.json>` is a public-only
operator diagnostic using the local composition clock. It reads bounded regular
files, refuses final symlinks/FIFOs under the Linux profile, and emits a small
reference/time projection on success. Invalid checks exit1 with empty stdout;
usage exits2. Exit0 means assertion verification, never deployment success.
The process has no Kubernetes/DB/signing/dispatch port. Future runtime callers
must use the primary clock and independently current/fenced policy.

## Tested

Final required gate `current-gate-02`: build/vet/gofmt/race, three evidence-test
suites and all five nested-module vets pass. Race:45 tested packages,2292 test
PASS, zero FAIL, one pre-existing Groovy test SKIP. The overall gate remains
exit1 / **BLOCKED / NOT REPRODUCED** only at historical protocol verification:
Git tree `45512a800a3db5471acf5e532b513176fa11b4a1` is unavailable. Source pins
remain unchanged; the historical status is not relabeled green.

Real-signature conformance changes all31 enrollment scalars while keeping the
independent expected Spec fixed. Each semantic negative pins its newly signed
payload digest so a hash/crypto failure cannot substitute for the enrollment
check. Separate old/forked-document tests keep the new independently retained
reference and refuse otherwise valid older/different bytes. Identity/revocation,
all five reused-root cases, time boundaries, final-clock expiry/backwards time,
malformed encoding and incomplete independent context are included.

`mutations-02` requires full GREEN → named semantic RED → full restored GREEN
for three isolated-copy defects: omit enrollment comparison, allow a reused
artifact root, and reuse the pre-crypto clock sample. The named assertion requires
an actually accepted forbidden result; compilation/setup/wrong-error failures
cannot count. Each full green has183 test PASS events; cleanup/source pins true.
These are three specific detections, not exhaustive coverage.

`live-02`: fresh owned Kubernetes1.37.0/Cilium1.20.4 stand, cached pinned Docker
images, no Alpine/user cluster. The frozen candidate probe repeats16 signed
direct-API Forbidden cases, admission removal/restoration and a Running hardened
Pod. A distinct test issuer captures actual namespace/SA UIDs, public effective
policy projections, node/runtime configuration and the CA-authenticated API
certificate/SPKI. Projection rules and test cluster-ID encoding are explicit in
the [conformance README](../conformance/platformqualification/README.md).

An ephemeral in-memory Ed25519 root signs39 assertions. Each signature is verified
independently before testing its semantic policy. Forty real compiled CLI
processes run network-none with public read-only mounts: one exact positive and
39 expected exit1/empty-stdout refusals, including31 foreign enrollment fields,
revocation/epoch/revision/root/time faults and actual SA recreation. The operator
really deletes/recreates `app-runtime`; a fresh independently read different UID
rejects the original valid signed assertion without automatic re-enrollment.
Positive output must match the full reference, schema and signed time window.
Binary digests, cleanup=true and sourcesUnchanged=true are recorded.

The issuer/captured facts are controlled test fixtures, not a production
qualification publisher or independent physical trust domain. Signed projections
commit the stated facts; a signature cannot itself prove a CNI/policy stayed
unchanged. No instant revocation, broad platform conformance or active v2 PEP
dispatch is claimed by this experiment.

## Self-review and preserved failures

The first development RED deliberately omitted enrollment comparison and exposed
31 correctly signed foreign Specs. That run also caught a fixture error: its
new-revision positive had not advanced its independently retained revision pin.
The old test/source and failed log remain. Corrected tests and the final three
removal/restoration cycles provide the accepted semantic controls.

The first full gate correctly rejected the new adapter's unregistered imports.
The architecture policy now grants only this exact adapter→DSSE/strictjson bridge.
New negative checks keep DB/session/policy-file/subpackage and application→adapter
imports forbidden; no generic adapter allowance or old test was weakened.
`live-01` is a successful intermediate run; final `live-02` adds binary digests
and stronger exact positive-output assertions. Both retain their original status.

No SQL, formal/FSM, dependencies, old v1 codec/goldens, historical packet,
production credentials, root-custody or restore protocol changed. Related intent:
I01/I06/I08/I10/I28 exact scope/separate authority; I11/I12/I14/I15/I21/I29/I31
remain unchanged at the existing runtime boundaries. No state transition or
production persistence transaction was added; this is an assertion verifier.

## Open / next safe integration

**Production v2 dispatch is still CLOSED.** The current bootstrap/policy/transport
remain v1-only. The exact independent revision/hash pin prevents a checked input
from selecting an older/forked head; this verifier does not persist a dynamic
high-water mark or protect restoration of the entire trusted config/clock.
Unseen revocation can be withheld until signed expiry (at most120s).

Next implement a separately versioned executor-policy capsule retaining this
qualification binding and authenticating both roots/current state. Bind its
expected platform to the exact frozen command/body, image reference and captured
session, with an independent monotonic/current provider and explicit enrollment/
revocation lifecycle. Recheck at every existing use boundary before enabling v2.
Default-aware independent observation/outcome consumers and complete A′ v2
end-to-end qualification remain separate gates. Restore/root custody stay open.
