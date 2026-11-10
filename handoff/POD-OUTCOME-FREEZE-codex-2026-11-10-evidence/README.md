# Present-Pod v2 pre-KMS freeze: author evidence

Code `5c944fd0c579e30850d9f5ab817f6a663460ea28`, base `77305b83`.
[Scope, limitations and next KMS task](../HANDOFF-codex-pod-outcome-freeze-2026-11-10.md).
Solo implementation/self-review; general audit deferred. This packet checks
specific author observations, not independent acceptance or coverage completeness.

```sh
python3 -I -B handoff/POD-OUTCOME-FREEZE-codex-2026-11-10-evidence/verify.py \
  --repo /home/user/Documents/diplom-magistr-main
python3 -I -B handoff/POD-OUTCOME-FREEZE-codex-2026-11-10-evidence/verify-envelopes.py \
  --output /tmp/pod-outcome-public-crypto.json
```

`verify.py` checks unkeyed manifest/file inventory, explicit FAIL absence in GREEN
Go logs, named expected RED/restorations, mandatory cleanup/source flags, recorded
actual reads, immutable bytes/PAE/accounting and optional current source hashes.
It does not replay live services or authenticate provenance. OpenSSL reconstructs
PAE separately without project Go code and verifies saved public test bytes only.

| Record | Observed result |
| --- | --- |
| `current-gate-01` | Current build/vet/gofmt/race/evidence suites pass:48 tested packages/2555 test PASS/zero FAIL, Groovy SKIP. Whole exit1 solely absent historical45512a8. |
| `unit-01`, `unit-02`, `unit-03` |591 then604 PASS over4 packages; final615 PASS over5 packages including published schema/golden and detached envelope checks. |
| `live-01` |False: issuer signed noncanonical policy. Correct-root positive also refused; strict runtime preserved. Cleanup/source conditions true. |
| `live-02` |False: SQL JSONB precedence error before actual audit insert. The final oracle requires named server trigger error. Cleanup/source conditions true. |
| `live-03`, `live-04` |22 checks each:6 Creates/48 Witness reads, exact freeze/replay, actual audit rollback/lost COMMIT, scope/OID, SQL controls, policy/head/key revocations, false DB succeeded and byte poison. |
| `mutations-01`, `mutations-02` |Initial7 controls over591 tests; final8 over615. Every control requires full GREEN → named semantic RED → restored full GREEN. |
| `terminal-regression-mutations-01` |Previous5 terminal controls pass over4 packages/605 PASS. |
| `terminal-regression-live-01` |Previous complete17-check terminal scenario passes after027, including its wrong-key/lost-COMMIT/revocation/SQL cases. |
| `openssl-verification.json` |20 correct Pod frames,5 trust bundles,3 wrong-key refusals;26 policy frames including4 expected wrong-root refusals;6 unsigned payload raw hashes/inner signatures. |
| `source-bindings.json` |667 source files bound to code commit,25 changed paths,3 cached tool input pins. |
| `cleanup-observation.json` |Owned aprime containers/networks/private runtime directories absent; private parent0700. |
| `checker-controls-01.json` |Rehashed explicit Go FAIL, cleanup=false and source-hash faults refuse; restored GREEN after each. |

The five historical payload reads per passing run cover **two legitimate** frozen
payloads plus a separately labeled **untrusted SQL byte poison**, with duplicates
only for stable recovery/replay/revocation comparisons. The wrong-key false DB
succeeded produces no v2 payload. All v2 payloads are **unsigned**; verifying
inner Witness/qualification/policy signatures is not an outcome signature.
Only future freshly verified stored exact bytes may reach KMS.

Bound `before-live-01-sources` and `before-live-03-sources` snapshots correspond
to the two failed runs. Original logs/false statuses remain. Signed profiles,
SQL001–026/formal, previous goldens and frozen evidence were not rewritten.
Current source compatibility is asserted against final `live-04`, current gate
and regressions. Earlier runs retain their own time-specific source inventories.

No binding, owned Update, retry/refund/hold release, KMS, publication, restore
fence or production root-custody acceptance follows. Primary/head are separate
authorities; bounded proof expires and cannot be automatically refreshed or
rewritten. Historical45512a8 and broader architecture gates remain open.
