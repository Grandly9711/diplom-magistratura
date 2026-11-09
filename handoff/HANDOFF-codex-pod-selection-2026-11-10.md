# Qualified Pod proof selection — 10.11.2026

Code: `dce355cd3ecf1823f18a9e0acde8527fa0d7f6dc`, base: `67efc0ed`.
One Codex, self-review/local commits; general audit remains deferred.
[Evidence packet](POD-SELECTION-codex-2026-11-10-evidence/README.md).

## Implemented boundary

New025 and `aprime-pod-select` record proof kind `qualified_present_pod/v1`
for a future verdict-specific outcome consumer. This is a nonterminal selection,
not `succeeded`, ResourceBinding, signed outcome, CI success or KMS permission.
SQL001–024, legacy verdict guards, old signed formats and frozen packets remain
unchanged. No `reconciled_present` state or implicit adoption rule is invented.

Caller retains exact work/head/qualification separately from candidate DB data.
A request supplies a stable selection ID and Attempt/Operation/current-fence/
selection CAS pins. Prepare requires the latest answered Pod round, real DSSE,
closed native v2 field/default projection, current key/epoch/time, fresh exact
independent head and actual qualification signature. Only `fields_match` with
unknown effect history is selectable. A proposal privately freezes work, exact
payload/envelope hashes, UIDs, node/image and trust/head/qualification references.

`podobservation.Service.Assess` shares the actual existing verification with
Inspect without loading the store. A supplied snapshot is not a currentness
assertion: each consumer must acquire its own context/locks. Inspect retains its
second current read and final authority check; its final deadline now includes
the qualification expiry. No Witness signed payload or DSSE type changes.

Record opens a new primary RC transaction and reloads admitted parents, NO KEY
UPDATE Attempt, latest request/trust, store, coordinator fence and active lease.
Actual crypto/projection/head/qualification are repeated while those locks are
held; both CAS pins and the prepared exact binding must agree. Event and head
advance commit atomically. The earliest challenge/receipt-age/key/qualification/
lease deadline is retained; the actual verification time must precede it.
The recorded byte-pair hash is computed from the exact envelope, not its hint.

A new explicit `pipeline_pod_selector` capability is required in addition to024
Controller membership and LOGIN/OID/purpose/scope enrollment. Existing Controller
read and Witness roles get no new grants. Selector receives no Kube/signing/KMS
credential or raw-table/owner rights. Recording uses a separate primary
connection, so inspector authority/clock queries cannot nest a transaction in
the ledger's active transaction. TLS/store checks cover both connections.

SQL checks exact byte/reference/UID/node/image/head/qualification metadata,
closed command shape, current scope/versions and deadline. It does not verify a
signature or provide a crypto valid flag. A DB selector credential can assert
metadata through its API; a stored assertion cannot become external trust.

An uncertain COMMIT yields no receipt, even when persisted. The separate
`aprime-pod-selection-read` performs scoped stable-ID recovery and explicitly
labels output Historical. It works after head/key revocation without treating
the old proof as usable. It grants no current permission, and a missing lookup
does not prove rollback of an in-flight write. There is no automatic resubmit.

The two PostgreSQL authorities have no shared atomic transaction. Selection is
historical metadata as of actual verification; it does not lease the external
head against subsequent change. Terminal/freeze/sign consumers must resolve and
verify the same proof under their own currentness and verdict rules again.

## Tested

`live-02`:14 checks PASS on real001–025 OperationStore and separate policy-head
PostgreSQL18.6, kind0.33/Kubernetes1.37.0, containerd2.3.4/Cilium1.20.4. Cached
pinned Docker assets only; no Alpine, downloads, user cluster or real KMS.
Cleanup and unchanged-source flags are mandatory and true.

- Two actual qualified Executor Create201 responses and40 separate Witness
  GET/List responses/five signed Pod bundles under independent mTLS principals.
- Seven immutable selections across two isolated test databases:6+1. Selection
  and historical lookups leave Attempt/verifying/version3, Operation/
  indeterminate/version1, hold1, zero bindings/outcome attestations unchanged.
- Replayed command and a prepared proposal after another selection wins refuse.
  New pending and new valid rounds cannot replace the exact prepared proof.
- Nine direct SQL substitutions (envelope/template digests, three UIDs, image,
  node, head and qualification) refuse. Scope, actual recreated LOGIN/OID,
  RC isolation and raw-table/owner privileges are checked. SQL CAS and historical
  scope removal each produce named semantic RED and restored refusal; the CAS
  mutant is rolled back, preserving the selection inventory.
- A late head-write trigger failure rolls the immutable event back. A real
  multi-connection PG/TLS proxy observes the recorder's backend COMMIT and
  withholds its completion: CLI returns no receipt, stable-ID lookup finds
  version4, and replay adds no event. Clock/inspector sessions pass separately.
- A conformance-only paused locked callback makes a new issuer visibly wait on
  a server lock; recording commits version5, then that issuer's pending round
  immediately blocks the older proof. The production process has no pause hook.
- A wrong-key frame admitted through the actual Witness metadata API cannot
  record a verified selection. Fresh correct proof recovers. Independent head
  revoke and actual Witness key revoke refuse new records; historical metadata
  remains readable. No budget/hold is released or retry/mutation enabled.

Four new copied-source controls require full GREEN → named semantic RED → full
restored GREEN: state/version CAS, matching fields, exact prepared proof and
actual live lease time. Each green has4 tested packages/506 test PASS. Previous
five Pod controls also pass with that full suite. The previous actual14-check
Pod scenario passes after025, including wrong-key, drift, replacement,
contact-COMMIT loss, SQL controls and revocation. These are specific detections,
not a completeness claim.

Final full build/vet/gofmt/race, evidence suites and five nested module vets
pass. Root race:47 tested packages/2446 test PASS/zero FAIL; existing Groovy SKIP.
The whole gate remains exit1 solely because historical Git tree
`45512a800a3db5471acf5e532b513176fa11b4a1` is absent. Fresh execution of all five
separate historical PG baselines or real v1 KMS is not claimed for this slice.
Separate Python PAE/OpenSSL3.5.7 verifies15 saved Pod envelopes and3 trust bundles
without project Go code. The packet binds634 source files to the code commit
plus3 separately recorded cached tools.

## Self-review and retained failure

Reviewed capability/credential separation, immutable proposals, deadlines,
shared Assess/Inspect behavior, primary lock order, current round/fence/CAS,
exact byte-pair commitment, atomicity, uncertain COMMIT recovery and old-profile
isolation. No independent/general audit is claimed. The evidence checker rejects
rehashed injected Go FAIL, cleanup=false and wrong-source-hash faults, each with
restored GREEN. Its manifest is unkeyed consistency evidence.

`live-01` remains false with cleanup/source pins true. Both flows completed, but
the final test assertion counted only the second isolated database and expected
the sum7 there. The second DB correctly had1; the first had6. The original
runner snapshot is hash-bound to that report. `live-02` records both inventories
and asserts their sum, adds the nine SQL substitutions and actual OID recreation.
No production rule, state, TTL or budget was loosened; no red log was replaced.

## Next safe slice

Implement the explicit terminal consumer of this selected present-Pod proof:
re-resolve head/selection/current evidence, verify exact bytes and independently
retained CI/plan context, define the accepted `succeeded` proof and binding policy
without claiming causal authorship, then atomically journal its verdict. Add a
separate versioned outcome/freeze/sign/verify profile; old v1 remains closed.
Terminal v2 outcome/KMS, production qualification publication, physical root
custody/OperationStore restore, HA and Argo CD remain OPEN.
